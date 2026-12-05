//! Research driver for ticket 0050: drives stock 3.1.1 in rainbow-emu, finds the code that draws Now Playing,
//! puts a picture on it, runs a JPEG decoder on the emulated CPU and samples free heap.
//!
//! fbwatch --firmware <file> --disk <img> --do <step> ...
//!
//! Input and output: wait:<ms>, press:<button> (100 ms down, 900 ms after), tap:<button> (100 ms down),
//! turn:<n>, shot:<png>, fb:<file> (the 5,120-byte frame buffer), poke:<addr>:<hex>, load:<addr>:<file>,
//! peek:<addr>:<words>.
//! Tracing: watch / unwatch (who writes the frame buffer), watchw:<addr>:<len> / unwatchw:<addr>:<len>,
//! brk:<pc> / unbrk (registers, 32 words at r0 to r3 and 160 stack words at each hit; bt.py reads the stack),
//! quiet (stop printing hits), time:<entry>:<return> / untime.
//! Changing the run: set:<pc>:<off>:<val>:<match off>:<match val> (writes r0+off at pc when r0+match off holds
//! match val), art:<raw>:<w>:<h>:<x>:<y> (puts a 2-bit picture into the frame buffer each time Apple pushes a
//! rectangle to the LCD), call:<at>:<entry>:<done>:<r0>:<r1>:<r2>:<r3> (the next time the CPU reaches <at>, runs
//! <entry> with interrupts off and lr = <done> until <done>, counts its instructions, writes call.fb, and puts the
//! CPU back).
//! Heap: heap, heapsample:<ms> (lowest and highest free word, read every 100 us), freelist. heapwatch and
//! heapunwatch watch the free word with a watchpoint; they disturb the run and read false lows, so use heapsample.

use armv4t_emu::{reg, Cpu};
use rainbow_emu::board::{WatchKind, Width};
use rainbow_emu::ctx::Core;
use rainbow_emu::devices::opto::Button;
use rainbow_emu::system::{Config, Stop, System};
use std::collections::BTreeMap;

const FB: u32 = 0x103c_dcfc;
const FB_LEN: u32 = 160 * 128 / 4;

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

#[derive(Default)]
struct Writer {
    count: u64,
}

struct T {
    sys: System,
    watching: bool,
    writers: BTreeMap<(u32, u32), Writer>,
    timing: Option<(u32, u32)>,
    started: Option<u64>,
    spans: Vec<u64>,
    logs: Vec<u32>,
    logged: u64,
    quiet: bool,
    sets: Vec<(u32, u32, u32, u32, u32)>,
    art: Option<(Vec<u8>, u32, u32, u32, u32)>,
    call: Option<[u32; 7]>,
    heap_min: Option<(u32, u32)>,
    saved: Option<(Vec<u32>, u32, u64, u64)>,
}

const LCD_UPDATE: u32 = 0xc3f7c;

impl T {
    fn regs(&self, core: Core) -> Vec<u32> {
        let cpu: &Cpu = if core == Core::Cpu { &self.sys.cpu } else { &self.sys.cop };
        let m = cpu.mode();
        (0..16).map(|i| cpu.reg_get(m, i)).collect()
    }

    fn run_us(&mut self, us: u64) {
        let end = self.sys.ctx.cycles + us * self.sys.ctx.cycles_per_us;
        loop {
            match self.sys.run_to_cycle(end) {
                Ok(()) => return,
                Err(Stop::Watchpoint { .. }) if self.heap_min.is_some() => {
                    let v = self.sys.board.peek(0x103c_a088, Width::W32).unwrap() as u32;
                    let (lo, hi) = self.heap_min.unwrap();
                    self.heap_min = Some((lo.min(v), hi.max(v)));
                    if v < 400_000 && !self.quiet {
                        let r = self.regs(Core::Cpu);
                        let c = self.regs(Core::Cop);
                        println!("  low heap {v} at {:.4} s: cpu pc {:08x} lr {:08x}, cop pc {:08x} lr {:08x}", self.sys.ctx.cycles as f64 / self.sys.ctx.cycles_per_us as f64 / 1e6, r[15], r[14], c[15], c[14]);
                    }
                }
                Err(Stop::Watchpoint { core, .. }) => {
                    let r = self.regs(core);
                    let w = self.writers.entry((r[reg::PC as usize].wrapping_sub(4), r[reg::LR as usize])).or_default();
                    w.count += 1;
                }
                Err(Stop::Breakpoint { core: Core::Cpu, pc }) if self.call.is_some() => {
                    let c = self.call.unwrap();
                    let at = self.sys.is_at(Core::Cpu, pc, c[0]);
                    let cpu = &mut self.sys.cpu;
                    let m = cpu.mode();
                    if self.saved.is_none() && at {
                        let regs: Vec<u32> = (0..16).map(|i| cpu.reg_get(m, i)).collect();
                        let cpsr = cpu.reg_get(m, reg::CPSR);
                        for i in 0..4 {
                            cpu.reg_set(m, i as u8, c[3 + i]);
                        }
                        cpu.reg_set(m, reg::SP, 0x11a8_0000);
                        cpu.reg_set(m, reg::CPSR, cpsr | 0xc0);
                        cpu.reg_set(m, reg::LR, c[2]);
                        cpu.reg_set(m, reg::PC, c[1]);
                        self.sys.remove_breakpoint(c[0]);
                        self.sys.add_breakpoint(c[2]);
                        self.saved = Some((regs, cpsr, self.sys.ctx.cycles, self.sys.steps));
                    } else if let Some((regs, cpsr, cyc, steps)) = self.saved.take() {
                        let r0 = cpu.reg_get(m, 0);
                        for i in 0..16 {
                            cpu.reg_set(m, i as u8, regs[i]);
                        }
                        cpu.reg_set(m, reg::CPSR, cpsr);
                        let n = self.sys.ctx.cycles - cyc;
                        println!("  call returned r0={r0:#010x} after {n} cycles, {} steps", self.sys.steps - steps);
                        let b: Vec<u8> = (0..FB_LEN).map(|i| self.sys.board.peek(FB + i, Width::W8).unwrap() as u8).collect();
                        std::fs::write("call.fb", b).unwrap();
                        self.sys.remove_breakpoint(c[2]);
                        self.call = None;
                    }
                }
                Err(Stop::Breakpoint { core, pc }) if self.logs.iter().any(|&b| self.sys.is_at(core, pc, b)) => {
                    let r = self.regs(core);
                    self.logged += 1;
                    let rd = |s: &mut System, a: u32| s.board.peek(a, Width::W32).unwrap_or(0) as u32;
                    for &(spc, off, val, moff, mval) in &self.sets.clone() {
                        if self.sys.is_at(core, pc, spc) && rd(&mut self.sys, r[0].wrapping_add(moff)) == mval {
                            for (i, b) in val.to_le_bytes().iter().enumerate() {
                                self.sys.board.poke8(r[0] + off + i as u32, *b);
                            }
                        }
                    }
                    if let Some((px, aw, ah, ax, ay)) = self.art.clone() {
                        // Before Apple pushes a rectangle to the LCD, put the picture into the frame buffer.
                        if self.sys.is_at(core, pc, LCD_UPDATE) {
                            let arb = aw / 4;
                            for y in 0..ah {
                                for k in 0..arb {
                                    let b = px[(y * arb + k) as usize];
                                    self.sys.board.poke8(FB + (ay + y) * 40 + ax / 4 + k, b);
                                }
                            }
                        }
                    }
                    if self.logged <= 4000 && !self.quiet {
                        let peek = |s: &mut System, a: u32, n: u32| -> String {
                            (0..n).map(|k| format!("{:08x}", s.board.peek(a.wrapping_add(4 * k), Width::W32).unwrap_or(0xdeadbeef))).collect::<Vec<_>>().join(" ")
                        };
                        println!("hit {pc:08x} lr={:08x} r0={:08x} r1={:08x} r2={:08x} r3={:08x} sp={:08x}", r[14], r[0], r[1], r[2], r[3], r[13]);
                        for i in 0..4 {
                            let s = peek(&mut self.sys, r[i], 32);
                            println!("   [r{i}] {s}");
                        }
                        let s = peek(&mut self.sys, r[13], 160);
                        println!("   [sp] {s}");
                    }
                    self.sys.remove_breakpoint(pc);
                    let _ = self.sys.step();
                    self.sys.add_breakpoint(pc);
                }
                Err(Stop::Breakpoint { core, pc }) if self.timing.is_none() => {
                    println!("  unexpected breakpoint {core:?} {pc:08x}, stepping past");
                    self.sys.remove_breakpoint(pc);
                    let _ = self.sys.step();
                    self.sys.add_breakpoint(pc);
                }
                Err(Stop::Breakpoint { core, pc }) => {
                    let (entry, ret) = self.timing.unwrap();
                    if self.sys.is_at(core, pc, entry) {
                        if self.started.is_none() {
                            self.started = Some(self.sys.ctx.cycles);
                        }
                    } else if self.sys.is_at(core, pc, ret) {
                        if let Some(s) = self.started.take() {
                            self.spans.push(self.sys.ctx.cycles - s);
                        }
                    }
                    // Step past the breakpoint.
                    self.sys.remove_breakpoint(pc);
                    let _ = self.sys.step();
                    self.sys.add_breakpoint(if self.sys.is_at(core, pc, entry) { entry } else { ret });
                }
                Err(s) => panic!("stopped: {}", s.describe()),
            }
        }
    }
}

fn main() {
    let (mut firmware, mut disk, mut steps) = (None, None, Vec::new());
    let mut it = std::env::args().skip(1);
    while let Some(a) = it.next() {
        let mut val = || it.next().expect("option needs a value");
        match a.as_str() {
            "--firmware" => firmware = Some(val()),
            "--disk" => disk = Some(val()),
            "--do" => steps.push(val()),
            _ => panic!("unknown option {a}"),
        }
    }
    let firmware = std::fs::read(firmware.expect("--firmware")).unwrap();
    let disk = std::fs::read(disk.expect("--disk")).unwrap();
    let cfg = Config { board_rev: 0x0005_0013, ..Config::default() };
    let mut sys = System::new(&cfg, &firmware, disk).unwrap();
    sys.ctx.quiet = true;
    let mut t = T { sys, watching: false, writers: BTreeMap::new(), timing: None, started: None, spans: Vec::new(), logs: Vec::new(), logged: 0, quiet: false, sets: Vec::new(), art: None, call: None, saved: None, heap_min: None };
    for s in &steps {
        let (cmd, arg) = s.split_once(':').unwrap_or((s, ""));
        println!("-- {s} (step {}, {:.3} s)", t.sys.steps, t.sys.ctx.cycles as f64 / t.sys.ctx.cycles_per_us as f64 / 1e6);
        match cmd {
            "wait" => t.run_us(num(arg) * 1000),
            "press" => {
                t.sys.board.set_button(button(arg), true);
                t.run_us(100_000);
                t.sys.board.set_button(button(arg), false);
                t.run_us(900_000);
            }
            "tap" => {
                t.sys.board.set_button(button(arg), true);
                t.run_us(100_000);
                t.sys.board.set_button(button(arg), false);
            }
            "turn" => {
                let n = num(arg.trim_start_matches('-')) as i32 * if arg.starts_with('-') { -1 } else { 1 };
                for _ in 0..n.abs() {
                    t.sys.board.turn_wheel(n.signum());
                    t.run_us(10_000);
                }
                t.run_us(500_000);
            }
            "shot" => std::fs::write(arg, rainbow_emu::screenshot_png(&t.sys)).unwrap(),
            "fb" => {
                let b: Vec<u8> = (0..FB_LEN).map(|i| t.sys.board.peek(FB + i, Width::W8).unwrap() as u8).collect();
                std::fs::write(arg, b).unwrap();
            }
            "poke" | "load" => {
                let (addr, v) = arg.split_once(':').unwrap();
                let bytes: Vec<u8> = if cmd == "poke" {
                    (0..v.len()).step_by(2).map(|i| u8::from_str_radix(&v[i..i + 2], 16).unwrap()).collect()
                } else {
                    std::fs::read(v).unwrap()
                };
                for (i, b) in bytes.iter().enumerate() {
                    assert!(t.sys.board.poke8(num(addr) as u32 + i as u32, *b));
                }
            }
            "peek" => {
                let (addr, n) = arg.split_once(':').unwrap();
                let base = num(addr) as u32;
                let words: Vec<String> =
                    (0..num(n) as u32).map(|k| format!("{:08x}", t.sys.board.peek(base + 4 * k, Width::W32).unwrap_or(0))).collect();
                println!("  @{base:08x}: {}", words.join(" "));
            }
            "heap" => println!("  heap {}", t.sys.board.peek(0x103c_a088, Width::W32).unwrap()),
            "watch" => {
                t.sys.add_watchpoint(FB, FB_LEN, WatchKind::Write);
                t.watching = true;
            }
            "watchw" => {
                let (a, n) = arg.split_once(':').unwrap();
                t.sys.add_watchpoint(num(a) as u32, num(n) as u32, WatchKind::Write);
                t.watching = true;
            }
            "unwatchw" => {
                let (a, n) = arg.split_once(':').unwrap();
                t.sys.remove_watchpoint(num(a) as u32, num(n) as u32, WatchKind::Write);
                for ((pc, lr), w) in std::mem::take(&mut t.writers) {
                    println!("  pc {pc:08x} lr {lr:08x} writes {}", w.count);
                }
            }
            "unwatch" => {
                t.sys.remove_watchpoint(FB, FB_LEN, WatchKind::Write);
                t.watching = false;
                for ((pc, lr), w) in std::mem::take(&mut t.writers) {
                    println!("  pc {pc:08x} lr {lr:08x} writes {}", w.count);
                }
            }
            "time" => {
                let (e, r) = arg.split_once(':').unwrap();
                let (e, r) = (num(e) as u32, num(r) as u32);
                t.timing = Some((e, r));
                t.sys.add_breakpoint(e);
                t.sys.add_breakpoint(r);
            }
            "brk" => {
                let a = num(arg) as u32;
                t.logs.push(a);
                t.sys.add_breakpoint(a);
            }
            "quiet" => t.quiet = true,
            "heapsample" => {
                // heapsample:<ms>, reads the free word every 100 us for <ms> and prints the lowest and highest.
                let (mut lo, mut hi) = (u32::MAX, 0u32);
                for _ in 0..num(arg) * 10 {
                    t.run_us(100);
                    let v = t.sys.board.peek(0x103c_a088, Width::W32).unwrap() as u32;
                    lo = lo.min(v);
                    hi = hi.max(v);
                }
                let v = t.sys.board.peek(0x103c_a088, Width::W32).unwrap() as u32;
                println!("  heap now {v}, lowest {lo}, highest {hi}");
            }
            "freelist" => {
                // Walks Apple's free list from the head node at 0x103cdcb8: next at +4, size in word 0.
                let rd = |s: &mut System, a: u32| s.board.peek(a, Width::W32).unwrap_or(0) as u32;
                let mut node = rd(&mut t.sys, 0x103c_dcb8 + 4);
                let (mut sum, mut big, mut n) = (0u64, 0u32, 0u32);
                while node != 0 && node != 0x103c_dcb8 && n < 100_000 {
                    let size = rd(&mut t.sys, node) & 0x3fff_fffc;
                    sum += size as u64;
                    big = big.max(size);
                    n += 1;
                    node = rd(&mut t.sys, node + 4);
                }
                let word = rd(&mut t.sys, 0x103c_a088);
                println!("  free list: {n} blocks, {sum} bytes, largest {big}; free word {word}");
            }
            "heapwatch" => {
                let v = t.sys.board.peek(0x103c_a088, Width::W32).unwrap() as u32;
                t.heap_min = Some((v, v));
                t.sys.add_watchpoint(0x103c_a088, 4, WatchKind::Write);
            }
            "heapunwatch" => {
                t.sys.remove_watchpoint(0x103c_a088, 4, WatchKind::Write);
                let (lo, hi) = t.heap_min.take().unwrap();
                let v = t.sys.board.peek(0x103c_a088, Width::W32).unwrap() as u32;
                println!("  heap now {v}, lowest {lo}, highest {hi}");
            }
            "call" => {
                // call:<at>:<entry>:<done>:<r0>:<r1>:<r2>:<r3> runs code at <entry> with interrupts off the next
                // time the CPU reaches <at>, until it reaches <done>, and puts the CPU back as it was.
                let p: Vec<u32> = arg.split(':').map(|x| num(x) as u32).collect();
                t.call = Some([p[0], p[1], p[2], p[3], p[4], p[5], p[6]]);
                t.sys.add_breakpoint(p[0]);
            }
            "set" => {
                // set:<pc>:<off>:<val>:<match off>:<match val> writes r0+off when the word at r0+match off matches.
                let p: Vec<u32> = arg.split(':').map(|x| num(x) as u32).collect();
                t.sets.push((p[0], p[1], p[2], p[3], p[4]));
                t.logs.push(p[0]);
                t.sys.add_breakpoint(p[0]);
            }
            "art" => {
                // art:<file>:<w>:<h>:<x>:<y>, a raw 2-bit picture, w a multiple of 16, x a multiple of 4.
                let p: Vec<&str> = arg.split(':').collect();
                let px = std::fs::read(p[0]).unwrap();
                t.art = Some((px, num(p[1]) as u32, num(p[2]) as u32, num(p[3]) as u32, num(p[4]) as u32));
                t.logs.push(LCD_UPDATE);
                t.sys.add_breakpoint(LCD_UPDATE);
            }
            "unbrk" => {
                for a in std::mem::take(&mut t.logs) {
                    t.sys.remove_breakpoint(a);
                }
                println!("  logged {} hits", t.logged);
                t.logged = 0;
            }
            "untime" => {
                let (e, r) = t.timing.take().unwrap();
                t.sys.remove_breakpoint(e);
                t.sys.remove_breakpoint(r);
                let cpus = t.sys.ctx.cycles_per_us;
                let us: Vec<String> = t.spans.iter().map(|c| format!("{}", c / cpus)).collect();
                println!("  spans {} (us): {}", t.spans.len(), us.join(" "));
                t.spans.clear();
            }
            _ => panic!("unknown step {s}"),
        }
    }
}
