#!/usr/bin/env python3
"""run.py <name> <episode 0|1> [steps...]: boots IMG (default pod.img) in the 0052 probe tool, opens Music >
Podcasts > Rainbow Cast, plays the episode (0 the AAC one with a chapter track, 1 the MP3 with database chapters),
then runs the steps. With EARLY=1 the steps run before Select plays it. Episode -1 runs the steps alone."""
import os, subprocess, sys
HERE = os.path.dirname(os.path.abspath(__file__))
PROBE = os.environ.get("PROBE", os.path.expanduser("~/code/rainbos-4g/research/0052-audiobooks/probe/target/release/probe0052"))
FW = os.environ.get("FW", os.path.expanduser("~/ipod-research/4g-mono/stock/Firmware-4.3.1.1"))
NAV = ["wait:10000", "press:select", "wait:1000", "press:select", "wait:1000", "turn:4"] + ["turn:5", "wait:100"] * 4
NAV += ["press:select", "press:select"]
name, ep, steps = sys.argv[1], int(sys.argv[2]), sys.argv[3:]
out = os.path.join(HERE, "runs", name); os.makedirs(out, exist_ok=True)
if ep < 0:
    seq = steps
else:
    nav = NAV + ["turn:5", "wait:300"] * ep
    seq = nav + steps + ["press:select"] if os.environ.get("EARLY") else nav + ["press:select"] + steps
args = [PROBE, "--firmware", FW, "--disk", os.environ.get("IMG", os.path.join(HERE, "pod.img"))]
for s in seq:
    if s.startswith("shot:"): s = "shot:" + os.path.join(out, s[5:])
    args += ["--do", s]
with open(os.path.join(out, "log.txt"), "w") as f:
    subprocess.run(args, stdout=f, stderr=subprocess.STDOUT)
print(open(os.path.join(out, "log.txt")).read()[-8000:])
