#!/usr/bin/env python3
"""scripts.py <break_log output>: names the script each bytecode run is in.

Run rainbow-emu's break_log example with --break 0x8f97c --mem r4:0x20:2, the interpreter just after it has set up a
context whose + 0x20 is the bytecode PC, and give this its output: each PC becomes the global ID of the script it
starts, read from the stock image's TCmd resource 0x2380 (docs/research/tcmd-bytecode.md in the installer
repository). The image is read from $RAINBOW_STOCK and never copied."""
import os
import re
import struct
import sys

STOCK = os.environ.get("RAINBOW_STOCK", os.path.expanduser("~/ipod-research/4g-mono/stock/Firmware-4.3.1.1"))
IMG = open(STOCK, "rb").read()[0x4600:0x4600 + 0x356F14]
RESOURCES = 0x1a5078


def resource(kind, rid):
    _, _, dataoff, ntypes = struct.unpack_from("<IIII", IMG, RESOURCES)
    for k in range(ntypes):
        t, count, _, off = struct.unpack_from("<4sIII", IMG, RESOURCES + 16 + 16 * k)
        if t[::-1].decode("latin-1") == kind:
            for j in range(count):
                i, o, n = struct.unpack_from("<iII", IMG, RESOURCES + off + 4 + 12 * j)
                if i == rid:
                    return RESOURCES + dataoff + 4 + o, n
    raise KeyError(kind)


base, _ = resource("TCmd", 0x2380)
starts = {}
for k in range(617):
    at = base + 0xc28 + struct.unpack_from("<I", IMG, base + 0x284 + 4 * k)[0]
    fid, _, _, _, length = struct.unpack_from("<5H", IMG, at)
    starts[at + 10] = (fid, at + 10 + length)
for line in open(sys.argv[1]):
    if line.startswith("--"):
        print(line.rstrip())
    elif m := re.search(r"@\w+: (\w+)", line):
        pc = int(m.group(1), 16)
        print("  ", " ".join(f"script {fid:#x} +{pc - s:#x}" for s, (fid, end) in starts.items() if s <= pc < end))
