#!/usr/bin/env python3
"""watch2.py <port> <seconds> <addr>... : attached at a script's `gdb <port>`, read-watches each byte address for
<seconds> of host time, logging each distinct PC and LR that reads one with r0 to r4, then detaches."""
import sys, time, collections
sys.path.insert(0, "../0057-flash-cache")
from rsp_log import Rsp
port, secs, addrs = int(sys.argv[1]), float(sys.argv[2]), [int(a, 0) for a in sys.argv[3:]]
r = Rsp(port)
r.ask("qSupported:multiprocess-;swbreak+;vContSupported+")
r.ask("?")
for a in addrs:
    r.ask(f"Z3,{a:x},1")
seen = collections.Counter()
end = time.time() + secs
while time.time() < end:
    r.send("vCont;c")
    stop = r.recv(timeout=max(0.1, end - time.time()))
    if stop is None:
        r.s.sendall(b"\x03")
        r.recv()
        break
    t = 1
    for part in stop[3:].split(";"):
        if part.startswith("thread:"):
            t = int(part[7:].split(".")[-1], 16)
    g = r.regs(t)
    seen[(g[15], g[14])] += 1
    if seen[(g[15], g[14])] == 1:
        print(f"read pc={g[15]:#x} lr={g[14]:#x} t{t} " + " ".join(f"r{i}={g[i]:#x}" for i in range(5)), flush=True)
for a in addrs:
    r.ask(f"z3,{a:x},1")
for k, n in sorted(seen.items()):
    print(f"{k[0]:#x} {k[1]:#x} x{n}")
r.send("D")
