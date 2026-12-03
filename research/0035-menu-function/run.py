#!/usr/bin/env python3
"""Measures the heap while Music > Composers runs an extension function many times. Ticket 0035 research.

    python3 research/0035-menu-function/run.py [--rounds 10] [--presses 20]

Builds the core and this folder's extension, builds a firmware area with the core, boots it in rainbow-emu's
break_log on a 100-track testlib disk holding the extension in RainbOS/ext, and highlights Music > Composers.
Then it runs three phases of the same length, sampling the heap after each round: idle, with no presses; Select
pressed `presses` times a round with the function returning 1; and the same with it returning 0. Each sample
prints the allocator's free bytes, used bytes and allocation count, the head of the script engine's free list of
0x54-byte objects, and the extension's call count. Needs what core/test_e2e.py needs, plus break_log, built with
`cargo build --release --examples` in rainbow-emu. Writes under build/research-0035.
"""

import argparse
import re
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent.parent / "core"))
from paths import EMU, INSTALLER, REPO, STOCK, TESTLIB  # noqa: E402

OUT = REPO / "build/research-0035"
BREAK_LOG = EMU.parent / "examples/break_log"
AREA_BYTES = 80_262 * 512
HEAP = 0x103CA088  # free, used, allocations
VM_POOL = 0x1041BA20  # the head of the free list of 0x54-byte objects
DEBUG = 0x10381000  # magic, calls, return value, nargs, argv[0], receiver


def run(*cmd):
    r = subprocess.run([str(c) for c in cmd], capture_output=True, text=True)
    if r.returncode != 0:
        sys.exit(f"{' '.join(map(str, cmd))} failed:\n{r.stdout}{r.stderr}")
    return r.stdout


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--rounds", type=int, default=10)
    ap.add_argument("--presses", type=int, default=20)
    a = ap.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    run(sys.executable, REPO / "core/build.py", "--stock", STOCK, "--out", OUT / "core")
    run(sys.executable, REPO / "core/build_ext.py", "--stock", STOCK, "--out", OUT, HERE)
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

    turn = ["--do", "turn:9", "--do", "wait:300"]
    steps = ["--do", "wait:12000", "--do", "press:select", "--do", "press:select", *turn * 5,
             "--do", "turn:-9", "--do", "wait:300"]
    sample = ["--do", f"peek:{HEAP:#x}:3", "--do", f"peek:{VM_POOL:#x}:1", "--do", f"peek:{DEBUG:#x}:3"]
    phases = [("idle", None), ("return 1", "01000000"), ("return 0", "00000000")]
    for name, ret in phases:
        steps += ["--do", f"shot:{OUT / ('start-' + name.replace(' ', '') + '.png')}"]
        if ret:
            steps += ["--do", f"poke:{DEBUG + 8:#x}:{ret}"]
        steps += sample
        for _ in range(a.rounds):
            steps += ["--do", "press:select"] * a.presses if ret else ["--do", f"wait:{a.presses * 1000}"]
            steps += sample
    steps += ["--do", f"shot:{OUT / 'end.png'}"]
    log = run(BREAK_LOG, "--firmware", area, "--disk", disk, *steps)
    peeks = [[int(w, 16) for w in m.group(1).split()] for m in re.finditer(r"@[0-9a-f]+: (.*)", log)]
    per_phase = 1 + a.rounds
    print(f"{'phase':10} {'round':>5} {'calls':>6} {'free':>10} {'used':>10} {'allocs':>7} {'pool head':>10}")
    for i, (name, _) in enumerate(phases):
        for r in range(per_phase):
            heap, pool, dbg = peeks[3 * (i * per_phase + r):3 * (i * per_phase + r) + 3]
            print(f"{name:10} {r:5} {dbg[1]:6} {heap[0]:10} {heap[1]:10} {heap[2]:7} {pool[0]:#10x}")


if __name__ == "__main__":
    main()
