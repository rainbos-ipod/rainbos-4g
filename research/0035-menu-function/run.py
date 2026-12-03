#!/usr/bin/env python3
"""Measures what repeated runs of an extension function cost the script engine and the heap. Ticket 0035 research.

    python3 research/0035-menu-function/run.py [--selections 200]

Builds the core and this folder's extension, builds a firmware area with the core, boots it in rainbow-emu's
break_log on a 100-track testlib disk holding the extension in RainbOS/ext, and highlights Music > Composers.
Then it runs three phases: idle for `selections` seconds, then `selections` presses of Select with the function
returning 1, then as many with it returning 0. After every second or press it samples the length of the script
engine's free list of 0x54-byte objects, whose head is at 0x1041ba20, the allocator's free bytes, and the
extension's call count. Function objects come from that pool, not from the allocator, so the list's length is
where a leak would show. A breakpoint just after the lookup hook's call to core_function_object records the object
each selection built.

Before the phases and after them it reads the core's function table and the extension's image in RAM, and checks
the image against the container's, relocated to where it loaded. The emulator is deterministic, so a short first
run finds where the extension loads.

Needs what core/test_e2e.py needs, plus break_log, built with `cargo build --release --examples` in rainbow-emu.
Writes under build/research-0035.
"""

import argparse
import re
import struct
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent.parent / "core"))
from build import symbols  # noqa: E402
from paths import EMU, INSTALLER, REPO, STOCK, TESTLIB  # noqa: E402

OUT = REPO / "build/research-0035"
BREAK_LOG = EMU.parent / "examples/break_log"
AREA_BYTES = 80_262 * 512
HEAP_FREE = 0x103CA088
POOL_54 = 0x1041BA20
DEBUG = 0x10381000  # magic, calls, return value, nargs, argv[0], receiver
RAM = 0x10000000
EXT_BASE = 0x100000  # where build_ext.py's first link puts the image


def run(*cmd):
    r = subprocess.run([str(c) for c in cmd], capture_output=True, text=True)
    if r.returncode != 0:
        sys.exit(f"{' '.join(map(str, cmd))} failed:\n{r.stdout}{r.stderr}")
    return r.stdout


def container_image(path):
    """The image and the relocation offsets of a container."""
    data = path.read_bytes()
    image_len, _, _, n_hooks, n_relocs = struct.unpack_from("<5I", data, 8)
    at = 0x30 + 36 * n_hooks
    relocs = struct.unpack_from(f"<{n_relocs}I", data, at)
    at += 4 * n_relocs
    return data[at:at + image_len], relocs


def words(lines):
    return [int(w, 16) for line in lines if (m := re.match(r"\s+@[0-9a-f]+: (.*)", line)) for w in m.group(1).split()]


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--selections", type=int, default=200)
    n = ap.parse_args().selections
    OUT.mkdir(parents=True, exist_ok=True)
    run(sys.executable, REPO / "core/build.py", "--stock", STOCK, "--out", OUT / "core")
    run(sys.executable, REPO / "core/build_ext.py", "--stock", STOCK, "--out", OUT, HERE)
    core = symbols(OUT / "core/core.elf")
    choose = symbols(OUT / f"menu-{EXT_BASE:#x}.elf")["choose"] - EXT_BASE
    image, relocs = container_image(OUT / "menu.rbx")
    stock_area = OUT / "stock-area.bin"
    stock_area.write_bytes(STOCK.read_bytes().ljust(AREA_BYTES, b"\0"))
    base = OUT / "base.bin"
    for p in (base, base.with_name(base.name + ".json")):
        p.unlink(missing_ok=True)
    run(INSTALLER, "backup", "--file", stock_area, "--out", base)
    area = OUT / "area.bin"
    run(INSTALLER, "build", "--stock", STOCK, "--base", base, "--patch", OUT / "core/rainbos-core.json", "--out", area)
    disk = OUT / "menu.img"
    run(TESTLIB, "--tracks", 100, "--add", f"RainbOS/ext/menu.rbx={OUT / 'menu.rbx'}", "--out", disk)

    def break_log(steps, *extra):
        return run(BREAK_LOG, "--firmware", area, "--disk", disk, *extra, *(a for s in steps for a in ("--do", s)))

    table = [f"peek:{core['functions'] | RAM:#x}:1", f"peek:{core['n_functions'] | RAM:#x}:1"]
    turn = ["turn:9", "wait:300"]
    boot = ["wait:12000", "press:select", "press:select", *turn * 5, "turn:-9", "wait:300"]
    entry = words(break_log(boot + table[:1]).splitlines())[0]
    block = (entry - choose) | RAM
    expect = bytearray(image)
    for off in relocs:
        struct.pack_into("<I", expect, off, struct.unpack_from("<I", expect, off)[0] + (block & ~RAM))
    check = [*table, f"peek:{block:#x}:{len(image) // 4}"]

    sample = [f"chain:{POOL_54:#x}:100000", f"peek:{HEAP_FREE:#x}:1", f"peek:{DEBUG + 4:#x}:1"]
    phases = [("idle", None), ("return 1", "01000000"), ("return 0", "00000000")]
    steps = boot + check
    for name, ret in phases:
        if ret:
            steps += [f"poke:{DEBUG + 8:#x}:{ret}", "arm"]
        steps += sample
        for _ in range(n):
            steps += ["press:select" if ret else "wait:1000", *sample]
    steps += check
    # hook_lookup is cmp, movne, bl core_function_object; this breaks on the next instruction, with r0 the object.
    lines = break_log(steps, "--break", hex(core["hook_lookup"] + 12), "--max", "1000000").splitlines()

    first_chain = next(i for i, line in enumerate(lines) if "chain @" in line)
    last_chain = max(i for i, line in enumerate(lines) if "chain @" in line)
    before, after = words(lines[:first_chain]), words(lines[last_chain + 5:])
    per_phase = [{"chain": [], "free": [], "calls": [], "objects": []} for _ in phases]
    seen = 0
    for line in lines[first_chain:last_chain + 5]:
        phase = per_phase[min((max(seen, 1) - 1) // (n + 1), len(phases) - 1)]
        if m := re.match(r"\s+chain @[0-9a-f]+: (\d+)", line):
            seen += 1
            phase = per_phase[(seen - 1) // (n + 1)]
            phase["chain"].append(int(m.group(1)))
        elif m := re.match(r"\s+@([0-9a-f]+): ([0-9a-f]+)", line):
            phase["free" if int(m.group(1), 16) == HEAP_FREE else "calls"].append(int(m.group(2), 16))
        elif (m := re.match(r"hit Cpu pc=[0-9a-f]+ r0=([0-9a-f]+)", line)) and m.group(1) != "00000000":
            phase["objects"].append(int(m.group(1), 16))

    print(f"{'phase':9} {'samples':>7} {'calls':>11} {'pool list':>9} {'free bytes, first->last':>23} "
          f"{'lowest':>8}  objects built")
    for (name, _), p in zip(phases, per_phase):
        built = ", ".join(f"{o:#x} x{p['objects'].count(o)}" for o in sorted(set(p["objects"]))) or "none"
        print(f"{name:9} {len(p['chain']):7} {p['calls'][0]:5}->{p['calls'][-1]:<5} "
              f"{min(p['chain']):4}..{max(p['chain']):<4} {p['free'][0]:11}->{p['free'][-1]:<11} {min(p['free']):8}  {built}")
    print(f"core table: functions[0] {before[0]:#x} -> {after[0]:#x}, count {before[1]} -> {after[1]}")
    image_now = lambda w: struct.pack(f"<{len(image) // 4}I", *w[2:2 + len(image) // 4])
    print(f"extension image at {block:#x}, {len(image)} bytes: matches the relocated container "
          f"{'before' if image_now(before) == expect else 'NOT before'} and "
          f"{'after' if image_now(after) == expect else 'NOT after'}")


if __name__ == "__main__":
    main()
