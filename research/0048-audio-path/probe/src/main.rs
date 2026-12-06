//! Ticket 0048's emulator probe. Two jobs:
//!
//! audio-probe mkimg --kind mp3|m4a|wav --audio <file> --ms <length> [--tracks <n>] [--add <path>=<file>]... --out <disk.img>
//!     A testlib library whose every song is <file>, so a decoder has real content to decode. --add also puts a
//!     file on the volume, such as an extension at RainbOS/ext/<name>.rbx.
//!
//! audio-probe run --firmware <file> --disk <img> --out <dir> --do <step> ...
//!     Drives the player. Steps: wait:<ms>, press:<button>, turn:<clicks>, shot:<name>, peek:<addr>:<words>,
//!     poke:<addr>:<hex bytes>, measure:<ms>:<label> (instructions per core, busy fraction and a PC histogram) and
//!     record, record-stop:<name> (a WAV of what the I2S FIFO played between them) and
//!     capture:<ms>:<label> (the PCM the output worker hands to I2S, read at 0x15a8cc after the DSP call).

use std::collections::HashMap;
use std::fmt::Write as _;
use std::path::PathBuf;

use armv4t_emu::reg;
use rainbow_emu::board::Width;
use rainbow_emu::ctx::Core;
use rainbow_emu::devices::opto::Button;
use rainbow_emu::system::{Config, Stop, System};
use testlib::{disk, itunesdb, library};

fn num(s: &str) -> u64 {
    match s.strip_prefix("0x") {
        Some(h) => u64::from_str_radix(h, 16),
        None => s.replace('_', "").parse(),
    }
    .unwrap_or_else(|_| panic!("not a number: {s}"))
}

fn mkimg(args: &[String]) {
    let (mut kind, mut audio, mut ms, mut tracks, mut out) = (None, None, None, 10usize, None);
    let mut extra: Vec<(String, Vec<u8>)> = Vec::new();
    let mut it = args.iter();
    while let Some(a) = it.next() {
        let mut val = || it.next().expect("option needs a value").clone();
        match a.as_str() {
            "--kind" => kind = Some(val()),
            "--audio" => audio = Some(val()),
            "--ms" => ms = Some(num(&val()) as u32),
            "--tracks" => tracks = num(&val()) as usize,
            "--out" => out = Some(val()),
            "--add" => {
                let v = val();
                let (path, file) = v.split_once('=').expect("--add takes <path>=<file>");
                extra.push((path.to_string(), std::fs::read(file).unwrap()));
            }
            _ => panic!("unknown option {a}"),
        }
    }
    let kind = kind.expect("--kind");
    let bytes = std::fs::read(audio.expect("--audio")).unwrap();
    let ms = ms.expect("--ms");
    let (ext, file_type, type2): (&str, &[u8; 4], u8) = match kind.as_str() {
        "mp3" => ("mp3", b"MP3 ", 1),
        "m4a" => ("m4a", b"M4A ", 0),
        "wav" => ("wav", b"WAV ", 0),
        _ => panic!("--kind is mp3, m4a or wav"),
    };
    let mut lib = library::build(&library::Options { tracks, seed: 1, audio: true, audiobooks: false });
    for t in &mut lib.tracks {
        t.length_ms = ms;
        t.size = bytes.len() as u32;
        t.bitrate_kbps = (bytes.len() as u64 * 8 / ms as u64) as u32;
        t.file_name = t.file_name.replace(".mp3", &format!(".{ext}"));
    }
    lib.song_audio = Some(bytes);
    let mut db = itunesdb::build(&lib);
    // testlib writes every song as an MP3; retype the records. The type is stored as a little-endian word.
    let mut n = 0;
    let mut i = 0;
    while let Some(p) = db[i..].windows(4).position(|w| w == b"mhit") {
        let at = i + p;
        let mut code = *file_type;
        code.reverse();
        db[at + 0x18..at + 0x1c].copy_from_slice(&code);
        db[at + 0x1d] = type2;
        n += 1;
        i = at + 4;
    }
    assert_eq!(n, tracks);
    let volume = disk::build_volume(&lib, &db, &extra, 4096, 0);
    disk::write_image(std::path::Path::new(&out.expect("--out")), &volume).unwrap();
    println!("{tracks} songs of {kind}, {ms} ms each");
}

fn button(s: &str) -> Button {
    match s {
        "select" => Button::Select,
        "menu" => Button::Menu,
        "play" => Button::Play,
        "next" => Button::Next,
        "previous" => Button::Previous,
        _ => panic!("unknown button {s}"),
    }
}

struct Probe {
    sys: System,
    out: PathBuf,
}

fn ram(addr: u32) -> u32 {
    // 3.1.1 runs from SDRAM's alias at 0; peek reads physical memory.
    if addr < 0x0200_0000 {
        addr | 0x1000_0000
    } else {
        addr
    }
}

impl Probe {
    fn run_us(&mut self, us: u64) {
        let end = self.sys.ctx.cycles + us * self.sys.ctx.cycles_per_us;
        if let Err(s) = self.sys.run_to_cycle(end) {
            panic!("stopped: {}", s.describe());
        }
    }

    fn reg(&self, core: Core, r: u8) -> u32 {
        let c = if core == Core::Cpu { &self.sys.cpu } else { &self.sys.cop };
        c.reg_get(c.mode(), r)
    }

    fn measure(&mut self, ms: u64, label: &str) {
        let start_cycles = self.sys.ctx.cycles;
        let start_retired = self.sys.retired;
        let start_frames = self.sys.board.i2s.frames_played;
        let end = start_cycles + ms * 1000 * self.sys.ctx.cycles_per_us;
        let mut hist: [HashMap<u32, u64>; 2] = [HashMap::new(), HashMap::new()];
        let mut modes: [HashMap<&'static str, u64>; 2] = [HashMap::new(), HashMap::new()];
        while self.sys.ctx.cycles < end {
            for core in [Core::Cpu, Core::Cop] {
                if self.sys.board.cpucon.is_running(core) {
                    let c = if core == Core::Cpu { &self.sys.cpu } else { &self.sys.cop };
                    let m = c.mode();
                    *hist[core.idx()].entry(c.reg_get(m, reg::PC)).or_default() += 1;
                    let name = match m {
                        armv4t_emu::Mode::Irq => "irq",
                        armv4t_emu::Mode::Fiq => "fiq",
                        armv4t_emu::Mode::Supervisor => "svc",
                        armv4t_emu::Mode::System => "sys",
                        armv4t_emu::Mode::User => "usr",
                        _ => "other",
                    };
                    *modes[core.idx()].entry(name).or_default() += 1;
                }
            }
            if let Err(s) = self.sys.step() {
                if !matches!(s, Stop::Breakpoint { .. } | Stop::Watchpoint { .. }) {
                    panic!("stopped: {}", s.describe());
                }
            }
        }
        let cycles = self.sys.ctx.cycles - start_cycles;
        let frames = self.sys.board.i2s.frames_played - start_frames;
        let mut text = format!(
            "label {label}\nvirtual_ms {}\ncycles {cycles}\ncycles_per_us {}\ni2s_frames {frames}\n",
            cycles / (1000 * self.sys.ctx.cycles_per_us),
            self.sys.ctx.cycles_per_us
        );
        for core in [Core::Cpu, Core::Cop] {
            let n = self.sys.retired[core.idx()] - start_retired[core.idx()];
            let _ = writeln!(
                text,
                "{core:?} instructions {n} busy {:.4} mips {:.2} modes {:?}",
                n as f64 / cycles as f64,
                n as f64 / (cycles as f64 / self.sys.ctx.cycles_per_us as f64),
                modes[core.idx()]
            );
        }
        print!("{text}");
        std::fs::write(self.out.join(format!("{label}.busy.txt")), &text).unwrap();
        let mut csv = String::from("core,pc,count\n");
        for core in [Core::Cpu, Core::Cop] {
            let mut v: Vec<_> = hist[core.idx()].iter().collect();
            v.sort();
            for (pc, n) in v {
                let _ = writeln!(csv, "{core:?},{pc:#x},{n}");
            }
        }
        std::fs::write(self.out.join(format!("{label}.pcs.csv")), csv).unwrap();
    }

    /// Prints registers at the next `n` hits of `addr`, within `ms` of virtual time.
    fn trace(&mut self, addr: u32, n: u64, ms: u64) {
        self.sys.add_breakpoint(addr);
        let end = self.sys.ctx.cycles + ms * 1000 * self.sys.ctx.cycles_per_us;
        let mut hits = 0;
        while hits < n {
            match self.sys.run_to_cycle(end) {
                Ok(()) => break,
                Err(Stop::Breakpoint { core, pc }) => {
                    let r: Vec<String> = (0..16).map(|i| format!("{:08x}", self.reg(core, i))).collect();
                    println!("hit {core:?} pc={pc:08x} r0-r15 {} t={}us", r.join(" "), self.sys.ctx.cycles / 80);
                    let sp = self.reg(core, 13);
                    let st: Vec<String> = (0..48)
                        .map(|k| format!("{:08x}", self.sys.board.peek(ram(sp + 4 * k), Width::W32).unwrap_or(0)))
                        .collect();
                    println!("  stack {}", st.join(" "));
                    hits += 1;
                }
                Err(s) => panic!("stopped: {}", s.describe()),
            }
        }
        self.sys.remove_breakpoint(addr);
    }

    /// Prints the writer of a word at `addr`, for the next `n` writes within `ms`.
    fn watch(&mut self, addr: u32, n: u64, ms: u64) {
        self.sys.add_watchpoint(addr, 4, rainbow_emu::board::WatchKind::Write);
        let end = self.sys.ctx.cycles + ms * 1000 * self.sys.ctx.cycles_per_us;
        let mut hits = 0;
        while hits < n {
            match self.sys.run_to_cycle(end) {
                Ok(()) => break,
                Err(Stop::Watchpoint { core, .. }) => {
                    let r: Vec<String> = (0..16).map(|i| format!("{:08x}", self.reg(core, i))).collect();
                    println!("write {core:?} r0-r15 {} t={}us", r.join(" "), self.sys.ctx.cycles / 80);
                    hits += 1;
                }
                Err(s) => panic!("stopped: {}", s.describe()),
            }
        }
        self.sys.remove_watchpoint(addr, 4, rainbow_emu::board::WatchKind::Write);
    }

    fn capture(&mut self, ms: u64, label: &str) {
        let site = 0x15a8cc;
        self.sys.add_breakpoint(site);
        let end = self.sys.ctx.cycles + ms * 1000 * self.sys.ctx.cycles_per_us;
        let mut pcm = Vec::new();
        let mut log = String::new();
        while self.sys.ctx.cycles < end {
            match self.sys.run_to_cycle(end) {
                Ok(()) => break,
                Err(Stop::Breakpoint { core, .. }) => {
                    let bytes = self.reg(core, 0);
                    let queue = self.reg(core, 4);
                    let buf = self.sys.board.peek(ram(queue + 0xdc), Width::W32).unwrap_or(0);
                    let _ = writeln!(log, "{} {core:?} buf={buf:#x} bytes={bytes}", self.sys.steps);
                    for k in 0..bytes / 2 {
                        let v = self.sys.board.peek(ram(buf + 2 * k), Width::W16).unwrap_or(0) as u16;
                        pcm.extend_from_slice(&v.to_le_bytes());
                    }
                }
                Err(s) => panic!("stopped: {}", s.describe()),
            }
        }
        self.sys.remove_breakpoint(site);
        std::fs::write(self.out.join(format!("{label}.s16le")), &pcm).unwrap();
        std::fs::write(self.out.join(format!("{label}.log")), log).unwrap();
        println!("captured {} frames to {label}.s16le", pcm.len() / 4);
    }
}

fn run(args: &[String]) {
    let (mut firmware, mut disk_path, mut out, mut steps) = (None, None, None, Vec::new());
    let mut it = args.iter();
    while let Some(a) = it.next() {
        let mut val = || it.next().expect("option needs a value").clone();
        match a.as_str() {
            "--firmware" => firmware = Some(val()),
            "--disk" => disk_path = Some(val()),
            "--out" => out = Some(PathBuf::from(val())),
            "--do" => steps.push(val()),
            _ => panic!("unknown option {a}"),
        }
    }
    let out = out.expect("--out");
    std::fs::create_dir_all(&out).unwrap();
    let firmware = std::fs::read(firmware.expect("--firmware")).unwrap();
    let disk = std::fs::read(disk_path.expect("--disk")).unwrap();
    let cfg = Config { board_rev: 0x0005_0013, ..Config::default() };
    let mut sys = System::new(&cfg, &firmware, disk).unwrap();
    sys.ctx.quiet = true;
    let mut p = Probe { sys, out };
    for s in &steps {
        let parts: Vec<&str> = s.split(':').collect();
        println!("-- {s} (step {}, {} ms)", p.sys.steps, p.sys.ctx.cycles / (1000 * p.sys.ctx.cycles_per_us));
        match parts[0] {
            "wait" => p.run_us(num(parts[1]) * 1000),
            "press" => {
                p.sys.board.set_button(button(parts[1]), true);
                p.run_us(100_000);
                p.sys.board.set_button(button(parts[1]), false);
                p.run_us(900_000);
            }
            "turn" => {
                let n: i32 = parts[1].parse().unwrap();
                for _ in 0..n.abs() {
                    p.sys.board.turn_wheel(n.signum());
                    p.run_us(10_000);
                }
                p.run_us(500_000);
            }
            "record" => p.sys.board.i2s.recording = Some(Vec::new()),
            "record-stop" => {
                std::fs::write(p.out.join(format!("{}.wav", parts[1])), p.sys.board.i2s.recording_wav().unwrap()).unwrap();
                p.sys.board.i2s.recording = None;
            }
            "down" => p.sys.board.set_button(button(parts[1]), true),
            "up" => p.sys.board.set_button(button(parts[1]), false),
            "shot" => {
                let png = rainbow_emu::screenshot_png(&p.sys);
                std::fs::write(p.out.join(format!("{}.png", parts[1])), png).unwrap();
            }
            "peek" => {
                let a = num(parts[1]) as u32;
                let words: Vec<String> = (0..num(parts[2]) as u32)
                    .map(|k| match p.sys.board.peek(ram(a + 4 * k), Width::W32) {
                        Some(v) => format!("{v:08x}"),
                        None => "--------".into(),
                    })
                    .collect();
                println!("{a:#x}: {}", words.join(" "));
            }
            "poke" => {
                let a = num(parts[1]) as u32;
                let hex = parts[2];
                for k in 0..hex.len() / 2 {
                    let b = u8::from_str_radix(&hex[2 * k..2 * k + 2], 16).unwrap();
                    assert!(p.sys.board.poke8(ram(a) + k as u32, b));
                }
            }
            "dump" => {
                let (a, n) = (num(parts[1]) as u32, num(parts[2]) as u32);
                let bytes: Vec<u8> =
                    (0..n).map(|k| p.sys.board.peek(ram(a + k), Width::W8).unwrap_or(0) as u8).collect();
                std::fs::write(p.out.join(parts[3]), bytes).unwrap();
            }
            "trace" => p.trace(num(parts[1]) as u32, num(parts[2]), parts.get(3).map(|m| num(m)).unwrap_or(4000)),
            "watch" => p.watch(num(parts[1]) as u32, num(parts[2]), num(parts[3])),
            "measure" => p.measure(num(parts[1]), parts[2]),
            "capture" => p.capture(num(parts[1]), parts[2]),
            _ => panic!("unknown step {s}"),
        }
    }
}

fn main() {
    let args: Vec<String> = std::env::args().skip(1).collect();
    match args.first().map(String::as_str) {
        Some("mkimg") => mkimg(&args[1..]),
        Some("run") => run(&args[1..]),
        _ => eprintln!("usage: audio-probe mkimg ... | run ..."),
    }
}
