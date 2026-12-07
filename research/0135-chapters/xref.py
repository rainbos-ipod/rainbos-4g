#!/usr/bin/env python3
"""xref.py <target>...: every ARM b/bl in the stock image that lands on each target, and literal words equal to it."""
import struct, sys
F = "/Users/michael/ipod-research/4g-mono/stock/Firmware-4.3.1.1"
IMG = open(F, "rb").read()[0x4600:0x4600 + 0x356F14]
for t in (int(a, 16) for a in sys.argv[1:]):
    hits = []
    for o in range(0, len(IMG) - 3, 4):
        x = struct.unpack_from("<I", IMG, o)[0]
        if (x & 0x0E000000) == 0x0A000000:
            off = (x & 0xFFFFFF) << 2
            if off & 0x2000000: off -= 0x4000000
            if o + 8 + off == t: hits.append(f"{'bl' if x & 0x1000000 else 'b'}@{o:#x}")
        elif x == t: hits.append(f"word@{o:#x}")
    print(f"{t:#x}: {' '.join(hits)}")
