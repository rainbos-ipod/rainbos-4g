#!/usr/bin/env python3
"""Rewrites a version 1 mdhd in a testlib image's .m4b files as version 0, in place, to see what 3.1.1 does
past the parser with more than 2^32 samples.

mdhdv0.py <image> clamp|wrap <file name>...

clamp writes a duration of 0xffffffff, as a parser fix that saturates would; wrap writes the duration modulo
2^32, as one that keeps the low word would. The 12 bytes freed become a `free` box inside `mdia`, so no other
box moves.
"""
import mmap, struct, sys
img, how, names = sys.argv[1], sys.argv[2], sys.argv[3:]
with open(img, "r+b") as f:
    m = mmap.mmap(f.fileno(), 0)
    for name in names:
        # Each book starts with ftyp 'M4B '; find this one by its mdhd v1 following the unique file's moov.
        pass
    starts = []
    at = 0
    while True:
        at = m.find(b"\x00\x00\x00\x2cmdhd\x01", at + 1)
        if at < 0:
            break
        starts.append(at)
    for at in starts:
        ts, dur = struct.unpack(">IQ", m[at + 28:at + 40])
        new = 0xFFFFFFFF if how == "clamp" else dur & 0xFFFFFFFF
        body = struct.pack(">IIIII", 0, 0, 0, ts, new) + m[at + 40:at + 44]
        m[at:at + 44] = struct.pack(">I4s", 32, b"mdhd") + body + struct.pack(">I4sI", 12, b"free", 0)
        print(f"mdhd v1 at {at:#x}: timescale {ts}, duration {dur} -> v0 {new}")
    m.flush()
