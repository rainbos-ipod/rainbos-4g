#!/usr/bin/env python3
"""break_log runs for ticket 0052: bl.py <name> <book index> [--break ...] -- <steps after Now Playing...>

Steps are break_log's (`turn:500`, `wait:3000`, `shot:x.png` is written into runs/<name>/).
The run boots books.img, opens Music > Audiobooks, starts the book at that index and arms the breakpoints.
"""
import os, subprocess, sys
HERE = os.path.dirname(os.path.abspath(__file__))
BL = os.path.join(HERE, "target", "bl")
FW = os.path.expanduser("~/ipod-research/4g-mono/stock/Firmware-4.3.1.1")

def nav(i):
    d = ["wait:10000", "press:select", "wait:1000", "press:select", "wait:1000", "turn:4"]
    d += ["turn:5", "wait:100"] * 7 + ["press:select", "wait:1000"]
    d += ["turn:5", "wait:100"] * i + ["press:select", "wait:3000"]
    return d

name, i = sys.argv[1], int(sys.argv[2])
rest = sys.argv[3:]
cut = rest.index("--")
opts, steps = rest[:cut], rest[cut + 1:]
out = os.path.join(HERE, "runs", name)
os.makedirs(out, exist_ok=True)
img = os.environ.get("IMG", os.path.join(HERE, "books.img"))
args = [BL, "--firmware", FW, "--disk", img, *opts]
seq = nav(i) + ["shot:np.png", "arm"]
if os.environ.get("EARLY"):  # arm before the book starts, to see how it opens
    seq = nav(i)[:-2] + ["arm"] + nav(i)[-2:] + ["shot:np.png"]
for s in seq + steps:
    if s.startswith("shot:"):
        s = "shot:" + os.path.join(out, s[5:])
    args += ["--do", s]
with open(os.path.join(out, "log.txt"), "w") as f:
    subprocess.run(args, stdout=f, stderr=subprocess.STDOUT, check=False)
