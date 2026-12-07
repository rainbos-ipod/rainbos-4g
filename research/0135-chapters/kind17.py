#!/usr/bin/env python3
"""kind17.py <iTunesDB>: prints every kind 17 mhod's sean/chap/hedr tree, as 3.1.1's atom parser sees it."""
import struct, sys
d = open(sys.argv[1], "rb").read()
def atoms(b, o, end, depth):
    while o + 20 <= end:
        size, tag, a, n, c = struct.unpack(">I4sIII", b[o:o + 20])
        extra = b[o + 20:o + size]
        print("  " * depth + f"{tag.decode('latin1')} size={size} a={a:#x} n={n} c={c:#x}", end="")
        if tag == b"name":
            ln = struct.unpack(">H", extra[:2])[0]
            print(f' len={ln} "{extra[2:2 + 2 * ln].decode("utf-16-be")}"')
        elif tag in (b"sean", b"chap"):
            print(); atoms(b, o + 20, o + size, depth + 1)
        else:
            print(f" rest={extra.hex()}")
        o += size
o = 0
while True:
    o = d.find(b"mhod", o)
    if o < 0: break
    if struct.unpack_from("<I", d, o + 12)[0] == 17:
        tot = struct.unpack_from("<I", d, o + 8)[0]
        print(f"mhod at {o:#x} size {tot}, prefix {d[o + 24:o + 36].hex()}")
        atoms(d, o + 36, o + tot, 1)
    o += 4
