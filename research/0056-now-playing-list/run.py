#!/usr/bin/env python3
"""Ticket 0056: what the Now Playing list costs a track, and what trimming its order caches saves, in rainbow-emu.

    python3 research/0056-now-playing-list/run.py [--tracks 1000,5000] [--variants stock,scan,walk,trim]

Builds trim.c at 0x380000 and testlib libraries of one-second silent songs under out/. For each library and
variant it boots the stock image in rainbow-emu's break_log, loads the stub at step 0 and branches over the
functions the variant replaces:

    stock  nothing
    scan   0x7205c, entry to position, scans the play order's track array instead of building +0x300
    walk   scan, and 0x65394, ID to entry, walks the list's tree instead of building +0x12c[1] and +0x12c[4]
    trim   walk, and 0x3a768 frees +0x264[1] once another order is built

Then it plays Shuffle Songs (or, with --songs, Music > Songs from the first song) and records free heap at the
main menu, 5 s and 30 s into playback, which list slots are filled, the stub's counters, and each new playing
entry from the store at 0xa9210. It checks that the playing entries follow the play order (shuffle ranks at
entry +0x24 go up by one; in order, each is the one before's next link) and prints the cost per track.

Needs Apple clang, the stock image, testlib built in tools/testlib, and break_log built from rainbow-emu with
`cargo build --release --examples`. BREAK_LOG overrides its path; ticket 0056 used a build of rainbow-emu 2f01682
outside the repository, so another agent's changes could not move it (break_log at e03179f fails the last check
of 0067's run.py on stock, so its playback after Next is suspect). Writes under out/, which git ignores.
"""

import argparse
import json
import os
import re
import struct
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent.parent
OUT = HERE / "out"
FIRMWARE = Path(os.environ.get("FIRMWARE", Path.home() / "ipod-research/4g-mono/stock/Firmware-4.3.1.1"))
TESTLIB = REPO / "tools/testlib/target/release/testlib"
BREAK_LOG = Path(os.environ.get("BREAK_LOG", Path.home() / "ipod-research/0056/emu-2f01682/target/release/examples/break_log"))
DBG = 0x10381000
HEAP = 0x103CA088
HOOKS = {"stock": [], "scan": ["pos_scan"], "walk": ["pos_scan", "id_walk"],
         "trim": ["pos_scan", "id_walk", "order_trim"]}
SITES = {"pos_scan": 0x7205C, "id_walk": 0x65394, "order_trim": 0x3A768}
SLOTS = {0x12C: "entries", 0x1C8: "entries reverse", 0x264: "tracks", 0x300: "tracks reverse"}


def run(*cmd):
    r = subprocess.run([str(c) for c in cmd], capture_output=True, text=True)
    if r.returncode != 0:
        sys.exit(f"{' '.join(map(str, cmd))} failed:\n{r.stdout}{r.stderr}")
    return r.stdout


def branch(site, target):
    return struct.pack("<I", 0xEA000000 | (((target - site - 8) >> 2) & 0xFFFFFF)).hex()


def build():
    OUT.mkdir(exist_ok=True)
    run("clang", "--target=arm-none-eabi", "-mcpu=arm7tdmi", "-marm", "-ffreestanding", "-fno-builtin", "-O2",
        "-fno-pic", "-c", HERE / "trim.c", "-o", OUT / "trim.o")
    (OUT / "syms.json").write_text("{}")
    run(sys.executable, REPO / "tools/armv4t-spike/minilink.py", "--base", "0x380000", "--syms", OUT / "syms.json",
        "--out", OUT / "trim", OUT / "trim.o")
    return {k: int(v, 16) for k, v in json.loads((OUT / "trim.symbols.json").read_text()).items()}


def library(n):
    disk = OUT / f"lib{n}.img"
    if not disk.exists():
        run(TESTLIB, "--tracks", n, "--audio", "--out", disk)
    return disk


def peeks(out):
    return [(int(m.group(1), 16), [int(x, 16) for x in m.group(2).split()])
            for m in re.finditer(r"^\s*@([0-9a-f]+): (.*)", out, re.M)]


def one(n, variant, syms, songs, boot):
    disk = library(n)
    hooks = [a for h in HOOKS[variant] for a in
             ("--do", f"poke:{0x10000000 + SITES[h]:#x}:{branch(SITES[h], syms[h])}")]
    # Main menu rows are Music, Extras, Settings, Shuffle Songs; Music's fourth row is Songs.
    nav = ["--do", "press:select", "--do", "turn:19", "--do", "press:select", "--do", "arm"] if songs else \
        ["--do", "turn:19", "--do", "arm"]
    common = ["--firmware", FIRMWARE, "--disk", disk, "--max", "200",
              "--do", f"load:0x10380000:{OUT / 'trim.bin'}", "--do", f"poke:{DBG:#x}:{bytes(64).hex()}", *hooks,
              "--do", f"wait:{boot}", "--do", "press:select", "--do", "wait:2000", "--do", f"peek:{HEAP:#x}:1", *nav]
    tag = f"{'songs' if songs else 'shuffle'}-{variant}-{n}"
    # The first pass finds the list from the first playing entry; the run is deterministic, so the second pass
    # can peek it at fixed addresses.
    first = run(BREAK_LOG, *common, "--break", "0xa9210", "--mem", "r0:0:12",
                "--do", "press:select", "--do", "wait:5000")
    entry = re.search(r"\[r0\+0x0\] @[0-9a-f]+: ([0-9a-f]+)", first)
    if not entry:
        sys.exit(f"{tag}: nothing played\n{first}")
    lst = int(entry.group(1), 16)
    out = run(BREAK_LOG, *common, "--break", "0xa9210", "--mem", "r0:0:12",
              "--do", "press:select", "--do", "wait:5000", "--do", f"peek:{HEAP:#x}:1",
              "--do", f"peek:{lst:#x}:238", "--do", f"peek:{DBG:#x}:16", "--do", f"shot:{OUT / tag}-5s.png",
              "--do", "wait:25000", "--do", f"peek:{HEAP:#x}:1", "--do", f"shot:{OUT / tag}-30s.png")
    (OUT / f"{tag}.log").write_text(out)
    p = peeks(out)
    menu, at5, obj, dbg, at30 = p[0][1][0], p[1][1][0], p[2][1], p[3][1], p[4][1][0]
    slots = [f"{name}[{(off - base) // 4}]" for base, name in SLOTS.items()
             for off in range(base, base + 0x9C, 4) if obj[off // 4]]
    # Starting a song can store the same entry twice; keep each change.
    hits = [(int(m.group(1), 16), [int(x, 16) for x in m.group(2).split()])
            for m in re.finditer(r"hit Cpu pc=000a9210 r0=([0-9a-f]+).*\n\s*\[r0\+0x0\] @[0-9a-f]+: (.*)", out)]
    hits = [h for i, h in enumerate(hits) if i == 0 or h[0] != hits[i - 1][0]]
    addrs, played = [h[0] for h in hits], [h[1] for h in hits]
    if songs:
        ok = all(played[i][2] == addrs[i + 1] for i in range(len(addrs) - 1))
    else:
        ok = [e[9] for e in played] == list(range(len(played)))
    return dict(tag=tag, n=n, variant=variant, menu=menu, at5=at5, at30=at30, slots=slots,
                dbg=dbg[:10], played=len(played), order_ok=ok and len(played) > 20)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--tracks", default="1000,5000")
    ap.add_argument("--variants", default="stock,scan,walk,trim")
    ap.add_argument("--songs", action="store_true", help="play Music > Songs from the first song instead")
    ap.add_argument("--boot-ms", type=int, default=0, help="wait before the first press; default 15 s, more for "
                    "large libraries")
    args = ap.parse_args()
    syms = build()
    sizes = [int(t) for t in args.tracks.split(",")]
    variants = args.variants.split(",")
    for n in sizes:
        library(n)
    jobs = [(n, v) for v in variants for n in sizes]
    with ThreadPoolExecutor(max_workers=max(1, (os.cpu_count() or 2) // 2)) as ex:
        res = list(ex.map(lambda j: one(j[0], j[1], syms, args.songs, args.boot_ms or max(15000, j[0] * 3)), jobs))
    ok = True
    for r in res:
        print(f"{r['tag']}: free on the menu {r['menu']:,}, at 5 s {r['at5']:,}, at 30 s {r['at30']:,}; slots {', '.join(r['slots'])}; {r['played']} songs played, "
              f"{'in' if r['order_ok'] else 'OUT OF'} order; stub {[hex(x) for x in r['dbg']]}")
        ok &= r["order_ok"]
    by = {(r["variant"], r["n"]): r for r in res}
    if len(sizes) > 1:
        a, b = sizes[0], sizes[-1]
        for v in variants:
            c = lambda r: r["menu"] - r["at5"]
            slope = (c(by[(v, b)]) - c(by[(v, a)])) / (b - a)
            fixed = c(by[(v, a)]) - slope * a
            saved = ""
            if v != "stock" and ("stock", b) in by:
                saved = f", {(by[(v, b)]['at5'] - by[('stock', b)]['at5']) / b:.2f} a track more free than stock at {b:,}"
            print(f"{v}: {slope:.2f} bytes a track over {fixed:,.0f} fixed{saved}")
    print("PASS" if ok else "FAILED")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
