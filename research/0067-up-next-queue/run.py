#!/usr/bin/env python3
"""Ticket 0067: Play Next and Play Later on 3.1.1's playing queue, in rainbow-emu.

    python3 research/0067-up-next-queue/run.py [--shots]

Builds queue.c at 0x380000, then boots the stock image in rainbow-emu's break_log on testlib's books.img (100
one-second songs and 21 audiobooks of 4 to 28 hours, which Songs lists first). At step 0 it loads the stub at
0x10380000 and puts a branch at 0xb1cd4 and at 0x47ea4. Then:

1. Music > Songs, select row 0, the 12-hour audiobook, and press Menu back to Songs.
2. With mode 1, hold Select on row 21 (Ansamor Selven): Play Next.
3. With mode 2, hold Select on row 22 (Anzelven): Play Later.
4. With mode 1, hold Select on row 23 (Brikel): Play Next again.
5. With mode 0, hold Select on row 23 again: Apple's own add to On-The-Go, and a snapshot of the queue.
6. Music > Albums, with mode 1, hold Select on row 2, Çator Ulgorbri (row 1 is the audiobooks' album): its songs,
   after the playing one.
7. Menu to the main menu and open Now Playing, press Next and let 30 s play.

Breakpoints on the four stores to the audio object's playing entry (+0x2a8) log each new playing entry's track.
The run checks the queue's order and count, that the audiobook stayed the playing entry while songs were added,
and that the player then played the album, Brikel, Ansamor Selven and the audiobook's old successor, in that
order. It prints PASS or FAILED and exits nonzero on a failure.

--song-modes and --album-mode change the modes of the holds, --peek prints more memory after each hold, and
--break prints the whole break_log output with more breakpoints instead of checking.

Needs Apple clang, the stock image, books.img from tools/testlib and break_log, built with
`cargo build --release --examples` in rainbow-emu. Writes under out/, which git ignores.
"""

import argparse
import json
import os
import re
import struct
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent.parent
OUT = HERE / "out"
FIRMWARE = Path(os.environ.get("FIRMWARE", Path.home() / "ipod-research/4g-mono/stock/Firmware-4.3.1.1"))
DISK = Path(os.environ.get("DISK", REPO / "tools/testlib/runs/books.img"))
BREAK_LOG = Path(os.environ.get("BREAK_LOG", Path.home() / "code/rainbow-emu/target/release/examples/break_log"))
DBG = 0x10381000
STORES = (0xA9210, 0xA9424, 0xA96B8, 0xF5350)  # str rX, [audio, #0x2a8]: r0, r0, r7, lr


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
        "-fno-pic", "-c", HERE / "queue.c", "-o", OUT / "queue.o")
    (OUT / "syms.json").write_text("{}")
    run(sys.executable, REPO / "tools/armv4t-spike/minilink.py", "--base", "0x380000", "--syms", OUT / "syms.json",
        "--out", OUT / "queue", OUT / "queue.o")
    syms = {k: int(v, 16) for k, v in json.loads((OUT / "queue.symbols.json").read_text()).items()}
    return syms


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--shots", action="store_true", help="save screens under out/")
    ap.add_argument("--album-mode", type=int, default=1, help="the mode for the album hold")
    ap.add_argument("--song-modes", default="1,2,1", help="the modes for the three song holds")
    ap.add_argument("--peek", action="append", default=[], help="addr:words to print after each hold")
    ap.add_argument("--break", dest="breaks", action="append", default=[], help="more breakpoints to log")
    args = ap.parse_args()
    syms = build()
    shot = (lambda n: ["--do", f"shot:{OUT / n}.png"]) if args.shots else (lambda n: [])
    mode = lambda m: ["--do", f"poke:{DBG + 4:#x}:{struct.pack('<I', m).hex()}"]
    peek = ["--do", f"peek:{DBG:#x}:72", *[a for p in args.peek for a in ("--do", f"peek:{p}")]]
    hold = ["--do", "hold:select:1500"]
    sm = [int(x) for x in args.song_modes.split(",")]
    steps = [
        "--do", f"load:0x10380000:{OUT / 'queue.bin'}", "--do", f"poke:{DBG:#x}:{bytes(72 * 4).hex()}",
        "--do", f"poke:0x100b1cd4:{branch(0xB1CD4, syms['tramp_hold'])}",
        "--do", f"poke:0x10047ea4:{branch(0x47EA4, syms['tramp_append'])}",
        "--do", "wait:10000", "--do", "press:select", "--do", "press:select", "--do", "turn:19",
        "--do", "press:select", "--do", "arm", "--do", "press:select", *shot("0-playing"), "--do", "press:menu",
        "--do", "turn:105", *shot("1-row21"),
        *mode(sm[0]), *hold, *peek, *shot("2-next"),
        "--do", "turn:5", *mode(sm[1]), *hold, *peek,
        "--do", "turn:5", *mode(sm[2]), *hold, *peek,
        *mode(0), *hold, *peek, *shot("3-otg"),
        "--do", "press:menu", "--do", "turn:-9", "--do", "press:select", "--do", "turn:10", *shot("4-albums"),
        *mode(args.album_mode), *hold, *peek, *shot("5-album"),
        "--do", "press:menu", "--do", "press:menu", "--do", "press:menu", "--do", "turn:40", "--do", "press:select",
        *shot("6-now-playing"), "--do", "press:next", "--do", "wait:30000", *shot("7-later"),
    ]
    out = run(BREAK_LOG, "--firmware", FIRMWARE, "--disk", DISK, "--max", "100000",
              *[a for s in [*STORES, *args.breaks] for a in ("--break", str(s))],
              "--mem", "r0:0x20:1", "--mem", "r7:0x20:1", "--mem", "r14:0x20:1", *steps)
    if args.breaks:
        print(out)
        return
    (OUT / "run.log").write_text(out)
    report(out)


def report(out):
    peeks = [[int(x, 16) for x in m.group(1).split()] for m in re.finditer(r"@10381000: (.*)", out)]
    # 0xa9210 stores the new playing entry from r0; break_log prints its track, [r0 + 0x20], on the next lines.
    events = []
    lines = out.splitlines()
    for i, line in enumerate(lines):
        if line.startswith("hit Cpu pc=000a9210"):
            mem = next(l for l in lines[i + 1:i + 4] if l.strip().startswith("[r0+0x20]"))
            events.append(int(mem.split()[-1], 16))
    ok = True

    def check(cond, text):
        nonlocal ok
        ok &= bool(cond)
        print(("ok   " if cond else "FAIL ") + text)

    d = peeks
    next1, later, next2 = d[0], d[1], d[2]
    snap = d[3]
    book = events[0]
    print(f"manager {next1[5]:#x} queue {next1[6]:#x} On-The-Go {next1[7]:#x} audio {next1[8]:#x}")
    ansamor, anzelven, brikel = next1[16], later[16], next2[16]
    print(f"tracks sent: Ansamor {ansamor:#x}, Anzelven {anzelven:#x}, Brikel {brikel:#x}")
    print(f"playing entries' tracks, in order: {[hex(t) for t in events]}")
    print(f"tracks from the playing entry at the last snapshot: {[hex(t) for t in snap[40:48]]}")
    check(next1[3] == 1 and later[3] == 2 and next2[3] == 3, "three holds sent one entry each to the queue")
    check(next1[4] == later[4] == next2[4] == 0, "no hold was refused")
    check(next1[9] == later[9] == next2[9] == snap[34], "the playing entry stayed the same through the holds")
    check(snap[35] == book, "the playing entry is still the audiobook chosen first")
    check(snap[33] == next1[10] + 3, f"the queue's count grew by three: {next1[10]} to {snap[33]}")
    check(snap[40:43] == [book, brikel, ansamor], "order from the playing entry: Brikel, then Ansamor Selven")
    check(snap[36] == anzelven, "Play Later's Anzelven is the queue's last entry")
    check(snap[2] == 4 and snap[3] == 3, "the mode-0 hold went to Apple's own add (no fourth entry sent)")
    # The stub snapshots the queue before each entry it sends, so the last snapshot holds all but the last song.
    alb = d[4]
    n = alb[12]
    check(n > 1 and alb[4] == snap[4] and alb[10] == snap[33] + n - 1,
          f"holding an album sent its {n} songs to the queue, {snap[33]} to {snap[33] + n} entries")
    k = min(n - 1, 15)
    check(alb[34] == snap[34] and alb[41:41 + k] == alb[16:16 + k],
          "they follow the playing entry, in the album's order")
    played = [t for t in events if t != book]
    album = alb[16:16 + min(n, 16)]
    expect = album + [brikel, ansamor, snap[43]] if n <= 16 else album
    print(f"played after Next: {[hex(t) for t in played]}")
    check(played[:len(expect)] == expect,
          "Next and the songs' ends played the album, then Brikel, Ansamor Selven and the audiobook's old successor")
    print("PASS" if ok else "FAILED")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
