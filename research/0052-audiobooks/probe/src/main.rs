//! Ticket 0052's probe: drives stock 3.1.1 in rainbow-emu through steps, like rainbow-emu's break_log, and adds
//! memory scans and write watchpoints for finding where Now Playing keeps its times.
//!
//! probe --firmware <file> --disk <img> [--save-disk out.img] --do <step> ...
//!
//! Steps: `wait:<ms>`, `press:<button>`, `turn:<clicks>`, `shot:<file.png>`, `peek:<addr>:<words>`,
//! `scan:<lo>:<hi>` (prints every SDRAM word whose value is in [lo, hi]), `break:<addr>` and `unbreak:<addr>`
//! (log registers when the address executes), `watch:<addr>` and `unwatch:<addr>` (log the pc and the new value
//! of each write to the word), `rwatch:<addr>` (log reads of the word), `max:<n>` (stop logging hits after n more), `regs:<reg>:<off>:<words>` (also print
//! memory at a register on each breakpoint hit), `down:<button>`, `up:<button>`, `until:<addr>` (run until either core reaches the address).

use armv4t_emu::{reg, Cpu};
use rainbow_emu::board::{Width, WatchKind};
use rainbow_emu::ctx::Core;
use rainbow_emu::devices::opto::Button;
use rainbow_emu::devices::ide::DiskKind;
use rainbow_emu::system::{Config, Stop, System};

fn num(s: &str) -> u64 {
    match s.strip_prefix("0x") {
        Some(h) => u64::from_str_radix(h, 16),
        None => s.replace('_', "").parse(),
    }
    .unwrap_or_else(|_| panic!("not a number: {s}"))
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

struct P {
    sys: System,
    breaks: Vec<u32>,
    watches: Vec<u32>,
    mem: Vec<(u8, u32, u32)>,
    left: u64,
}

impl P {
    fn regs(&self, core: Core) -> Vec<u32> {
        let cpu: &Cpu = if core == Core::Cpu { &self.sys.cpu } else { &self.sys.cop };
        let m = cpu.mode();
        (0..16).map(|i| cpu.reg_get(m, i)).collect()
    }

    fn line(&self, core: Core) -> String {
        let r = self.regs(core);
        let regs: Vec<String> = (0..13).map(|i| format!("r{i}={:08x}", r[i])).collect();
        format!(
            "{:?} pc={:08x} {} sp={:08x} lr={:08x} step={}",
            core,
            self.sys.pc(core),
            regs.join(" "),
            r[reg::SP as usize],
            r[reg::LR as usize],
            self.sys.steps
        )
    }

    fn peek(&mut self, a: u32) -> Option<u32> {
        self.sys.board.peek(a, Width::W32)
    }

    fn run_us(&mut self, us: u64) {
        let end = self.sys.ctx.cycles + us * self.sys.ctx.cycles_per_us;
        loop {
            match self.sys.run_to_cycle(end) {
                Ok(()) => return,
                Err(Stop::Breakpoint { .. }) => {
                    for core in [Core::Cpu, Core::Cop] {
                        let pc = self.sys.pc(core);
                        if !self.breaks.iter().any(|&b| self.sys.is_at(core, pc, b)) {
                            continue;
                        }
                        if self.left > 0 {
                            self.left -= 1;
                            println!("hit {}", self.line(core));
                            let r = self.regs(core);
                            for &(ri, off, n) in &self.mem.clone() {
                                let base = r[ri as usize].wrapping_add(off);
                                let w: Vec<String> = (0..n)
                                    .map(|k| self.peek(base + 4 * k).map_or("--------".into(), |v| format!("{v:08x}")))
                                    .collect();
                                println!("  [r{ri}+{off:#x}] @{base:08x}: {}", w.join(" "));
                            }
                        }
                    }
                }
                Err(Stop::Watchpoint { core, addr, .. }) => {
                    if self.left > 0 {
                        self.left -= 1;
                        let v = self.peek(addr & !3).unwrap_or(0);
                        println!("access {addr:08x} = {v:08x} ({v}) by {}", self.line(core));
                    }
                }
                Err(s) => panic!("stopped: {}", s.describe()),
            }
        }
    }
}

fn main() {
    let (mut firmware, mut disk, mut save, mut steps) = (None, None, None, Vec::new());
    let mut it = std::env::args().skip(1);
    while let Some(a) = it.next() {
        let mut val = || it.next().expect("option needs a value");
        match a.as_str() {
            "--firmware" => firmware = Some(val()),
            "--disk" => disk = Some(val()),
            "--save-disk" => save = Some(val()),
            "--do" => steps.push(val()),
            _ => panic!("unknown option {a}"),
        }
    }
    let firmware = std::fs::read(firmware.expect("--firmware")).unwrap();
    let disk = std::fs::read(disk.expect("--disk")).unwrap();
    let cfg = Config { board_rev: 0x0005_0013, disk_kind: DiskKind::Flash, ..Config::default() };
    let mut sys = System::new(&cfg, &firmware, disk).unwrap();
    sys.ctx.quiet = true;
    let mut p = P { sys, breaks: Vec::new(), watches: Vec::new(), mem: Vec::new(), left: 1000 };

    for s in &steps {
        let (cmd, arg) = s.split_once(':').unwrap_or((s, ""));
        println!("-- {s} (step {}, {} ms)", p.sys.steps, p.sys.ctx.cycles / p.sys.ctx.cycles_per_us / 1000);
        match cmd {
            "wait" => p.run_us(num(arg) * 1000),
            "press" => {
                p.sys.board.set_button(button(arg), true);
                p.run_us(100_000);
                p.sys.board.set_button(button(arg), false);
                p.run_us(900_000);
            }
            "down" => p.sys.board.set_button(button(arg), true),
            "up" => p.sys.board.set_button(button(arg), false),
            "turn" => {
                let n = num(arg.trim_start_matches('-')) as i32 * if arg.starts_with('-') { -1 } else { 1 };
                for _ in 0..n.abs() {
                    p.sys.board.turn_wheel(n.signum());
                    p.run_us(10_000);
                }
                p.run_us(500_000);
            }
            "shot" => std::fs::write(arg, rainbow_emu::screenshot_png(&p.sys)).unwrap(),
            "peek" => {
                let (addr, n) = arg.split_once(':').expect("peek:<addr>:<words>");
                let base = num(addr) as u32;
                let w: Vec<String> = (0..num(n) as u32)
                    .map(|k| p.peek(base + 4 * k).map_or("--------".into(), |v| format!("{v:08x}")))
                    .collect();
                println!("  @{base:08x}: {}", w.join(" "));
            }
            "scan" => {
                let (lo, hi) = arg.split_once(':').expect("scan:<lo>:<hi>");
                let (lo, hi) = (num(lo) as u32, num(hi) as u32);
                let ram = &p.sys.board.sdram;
                for o in (0..ram.len()).step_by(4) {
                    let v = u32::from_le_bytes(ram[o..o + 4].try_into().unwrap());
                    if v >= lo && v <= hi {
                        println!("  {:08x}: {v:08x} ({v})", 0x1000_0000 + o as u32);
                    }
                }
            }
            "break" => {
                let a = num(arg) as u32;
                p.sys.add_breakpoint(a);
                p.breaks.push(a);
            }
            "unbreak" => {
                let a = num(arg) as u32;
                p.sys.remove_breakpoint(a);
                p.breaks.retain(|&b| b != a);
            }
            "watch" => {
                let a = num(arg) as u32;
                p.sys.add_watchpoint(a, 4, WatchKind::Write);
                p.watches.push(a);
            }
            "rwatch" => p.sys.add_watchpoint(num(arg) as u32, 4, WatchKind::Read),
            "unwatch" => {
                let a = num(arg) as u32;
                p.sys.remove_watchpoint(a, 4, WatchKind::Write);
                p.watches.retain(|&b| b != a);
            }
            "max" => p.left = num(arg),
            "until" => {
                let a = num(arg) as u32;
                p.sys.add_breakpoint(a);
                loop {
                    match p.sys.run_to_cycle(u64::MAX) {
                        Err(Stop::Breakpoint { .. })
                            if [Core::Cpu, Core::Cop].iter().any(|&c| p.sys.is_at(c, p.sys.pc(c), a)) =>
                        {
                            let core = if p.sys.is_at(Core::Cpu, p.sys.pc(Core::Cpu), a) { Core::Cpu } else { Core::Cop };
                            println!("at {}", p.line(core));
                            break;
                        }
                        Err(Stop::Breakpoint { .. }) | Err(Stop::Watchpoint { .. }) => {}
                        Ok(()) => {}
                        Err(s) => panic!("stopped: {}", s.describe()),
                    }
                }
                p.sys.remove_breakpoint(a);
            }
            "trace" => {
                // trace:<addr>:<n>: run until either core reaches addr, then log that core's pc, r0 to r3 and lr
                // for each of its next n instructions.
                // trace:<addr>:<n>:<skip> skips the first skip times it reaches addr.
                let v: Vec<&str> = arg.split(':').collect();
                let (a, n) = (num(v[0]) as u32, num(v[1]));
                let mut skip = v.get(2).map_or(0, |s| num(s));
                p.sys.add_breakpoint(a);
                let core = loop {
                    match p.sys.run_to_cycle(u64::MAX) {
                        Err(Stop::Breakpoint { .. }) => {
                            if let Some(&c) = [Core::Cpu, Core::Cop].iter().find(|&&c| p.sys.is_at(c, p.sys.pc(c), a)) {
                                if skip == 0 {
                                    break c;
                                }
                                skip -= 1;
                            }
                        }
                        Err(Stop::Watchpoint { .. }) | Ok(()) => {}
                        Err(s) => panic!("stopped: {}", s.describe()),
                    }
                };
                p.sys.remove_breakpoint(a);
                let mut last = u32::MAX;
                let (mut k, mut guard) = (0, 0u64);
                while k < n && guard < n * 10_000 {
                    guard += 1;
                    let pc = p.sys.pc(core);
                    if pc != last {
                        let r = p.regs(core);
                        println!("t {pc:08x} r0={:08x} r1={:08x} r2={:08x} r3={:08x} lr={:08x}", r[0], r[1], r[2], r[3], r[14]);
                        last = pc;
                        k += 1;
                    }
                    let _ = p.sys.step();
                }
            }
            "regs" => {
                let v: Vec<&str> = arg.split(':').collect();
                p.mem.push((v[0].trim_start_matches('r').parse().unwrap(), num(v[1]) as u32, num(v[2]) as u32));
            }
            _ => panic!("unknown step {s}"),
        }
    }
    if let Some(path) = save {
        std::fs::write(&path, &p.sys.board.eide.drive.image).unwrap();
    }
}
