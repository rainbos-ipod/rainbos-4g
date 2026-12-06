#!/usr/bin/env python3
"""probe runs for ticket 0052: probe.py <name> <book index> [steps...]

Boots IMG (default books.img) with the probe tool, opens Music > Audiobooks, starts the book at that index, and
runs the steps. `shot:x.png` lands in runs/<name>/. With EARLY=1 the steps run just before the book is selected.
SAVE=<file> writes the disk after the run.
"""
import os, subprocess, sys
HERE = os.path.dirname(os.path.abspath(__file__))
PROBE = os.path.join(HERE, "probe", "target", "release", "probe0052")
FW = os.environ.get("FW", os.path.expanduser("~/ipod-research/4g-mono/stock/Firmware-4.3.1.1"))

def nav(i):
    d = ["wait:10000", "press:select", "wait:1000", "press:select", "wait:1000", "turn:4"]
    d += ["turn:5", "wait:100"] * 7 + ["press:select", "wait:1000"]
    d += ["turn:5", "wait:100"] * i
    return d

def run(name, i, steps, img=None, save=None, early=False):
    out = os.path.join(HERE, "runs", name)
    os.makedirs(out, exist_ok=True)
    img = img or os.environ.get("IMG", os.path.join(HERE, "books.img"))
    args = [PROBE, "--firmware", FW, "--disk", img]
    if save:
        args += ["--save-disk", save]
    seq = nav(i) + (steps + ["press:select"] if early else ["press:select"] + steps) if i >= 0 else steps
    for s in seq:
        if s.startswith("shot:"):
            s = "shot:" + os.path.join(out, s[5:])
        args += ["--do", s]
    with open(os.path.join(out, "log.txt"), "w") as f:
        subprocess.run(args, stdout=f, stderr=subprocess.STDOUT, check=False)
    return os.path.join(out, "log.txt")

if __name__ == "__main__":
    run(sys.argv[1], int(sys.argv[2]), sys.argv[3:], save=os.environ.get("SAVE"), early=bool(os.environ.get("EARLY")))
