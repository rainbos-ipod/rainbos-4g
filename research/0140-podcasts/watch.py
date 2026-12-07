#!/usr/bin/env python3
"""watch.py <port> <offset> : attached to a run waiting at `gdb <port>` before the import, finds each episode's
track as the importer stores track +0xa6 (0xb6a8c, r4), then read-watches the byte track+<offset> of every episode
whose bit 0 is set, logging each distinct PC and LR that reads it, until the run ends."""
import sys, collections
sys.path.insert(0, "../0057-flash-cache")
from rsp_log import Rsp
port, off = int(sys.argv[1]), int(sys.argv[2], 0)
r = Rsp(port)
r.ask("qSupported:multiprocess-;swbreak+;vContSupported+")
r.ask("?")
r.ask("Z0,b6a8c,4")

def cont():
    r.send("vCont;c")
    stop = r.recv(timeout=600)
    if stop is None or stop.startswith(("W", "X")):
        return None, None
    thread = 1
    for part in stop[3:].split(";"):
        if part.startswith("thread:"):
            thread = int(part[7:].split(".")[-1], 16)
    return thread, r.regs(thread)

tracks = []
while len(tracks) < 4:
    t, regs = cont()
    if regs[0] & 1:
        tracks.append(regs[4])
print("episodes", [hex(x) for x in tracks], flush=True)
r.ask("z0,b6a8c,4")
for a in tracks:
    print("Z3", hex(a + off), r.ask(f"Z3,{a + off:x},1"), flush=True)
seen = collections.Counter()
try:
    while True:
        t, regs = cont()
        if regs is None:
            break
        key = (regs[15], regs[14])
        seen[key] += 1
        if seen[key] == 1:
            print(f"read pc={regs[15]:#x} lr={regs[14]:#x} thread {t}", flush=True)
except (OSError, AssertionError, ConnectionError) as e:
    print("ended", e)
for (pc, lr), n in sorted(seen.items()):
    print(f"{pc:#x} {lr:#x} x{n}")
