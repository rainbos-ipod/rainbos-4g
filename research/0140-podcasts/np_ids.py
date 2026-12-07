#!/usr/bin/env python3
"""np_ids.py <port> <seconds>: attached at a script's `gdb <port>`, breaks at Now Playing's string provider 0x7492c
and prints each distinct (type, ID) it is asked for with the caller, then detaches."""
import sys, time, collections, struct
sys.path.insert(0, "../0057-flash-cache")
from rsp_log import Rsp
port, secs = int(sys.argv[1]), float(sys.argv[2])
r = Rsp(port)
r.ask("qSupported:multiprocess-;swbreak+;vContSupported+")
r.ask("?")
r.ask("Z0,7492c,4")
seen = collections.Counter()
end = time.time() + secs
while time.time() < end:
    r.send("vCont;c")
    stop = r.recv(timeout=max(0.1, end - time.time()))
    if stop is None:
        r.s.sendall(b"\x03"); r.recv(); break
    t = 1
    for part in stop[3:].split(";"):
        if part.startswith("thread:"):
            t = int(part[7:].split(".")[-1], 16)
    g = r.regs(t)
    k = (g[1], g[2], g[14])
    seen[k] += 1
    if seen[k] == 1:
        ty = struct.pack(">I", g[1]).decode("latin1")
        print(f"type {ty!r} id {g[2]:#x} lr {g[14]:#x} r0 {g[0]:#x} r3 {g[3]:#x}", flush=True)
r.ask("z0,7492c,4")
for k, n in sorted(seen.items()):
    print(f"{k[0]:#x} {k[1]:#x} lr {k[2]:#x} x{n}")
r.send("D")
