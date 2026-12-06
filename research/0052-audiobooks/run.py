#!/usr/bin/env python3
"""Runs stock 3.1.1 in rainbow-emu on the testlib audiobook image for ticket 0052.

  run.py length            Now Playing for each of the 21 books, 3 s after it starts
  run.py script <name> <i> <extra-script-file>   one book, then the extra commands
"""
import os, subprocess, sys
HERE = os.path.dirname(os.path.abspath(__file__))
EMU = os.environ.get("RAINBOW_EMU", os.path.expanduser("~/ipod-research/bin/rainbow-emu-f0"))
FW = os.path.expanduser("~/ipod-research/4g-mono/stock/Firmware-4.3.1.1")
IMG = os.path.join(HERE, "books.img")

def to_book(i):
    """Boot, pass Language, open Music > Audiobooks, start book i of the list (title order)."""
    s = ["wait 10s", "press select", "wait 1s", "press select", "wait 1s", "turn 4"]
    s += ["turn 5", "wait 100ms"] * 7 + ["press select", "wait 1s"]
    s += ["turn 5", "wait 100ms"] * i + ["press select", "wait 3s"]
    return s

def run(name, lines, img=IMG, extra=()):
    out = os.path.join(HERE, "runs", name)
    path = os.path.join(HERE, "runs", name + ".txt")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    open(path, "w").write("\n".join(lines) + "\n")
    subprocess.run([EMU, "--firmware", FW, "--disk", img, "--disk-kind", "flash", "--board", "0x50013",
                    "--script", path, "--out", out, *extra], check=True, stdout=subprocess.DEVNULL)
    return out

if __name__ == "__main__":
    cmd = sys.argv[1]
    if cmd == "length":
        for i in range(21):
            run(f"length/{i:02d}", to_book(i) + ["screenshot np3.png", "wait 5s", "screenshot np8.png"])
            print(i, flush=True)
    elif cmd == "script":
        name, i, extra = sys.argv[2], int(sys.argv[3]), sys.argv[4]
        run(name, to_book(i) + open(extra).read().splitlines())
