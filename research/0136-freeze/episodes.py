#!/usr/bin/env python3
"""Lists a player's iTunesDB's episodes (mhit +0xa7 set): id, path, file type, size, length, chapters kind 17."""
import struct
import sys


def mhits(d):
    o = 0
    while (o := d.find(b"mhit", o)) >= 0:
        hl, tl, nmhod = struct.unpack_from("<III", d, o + 4)
        if hl >= 0xf4:
            yield o, hl, tl, nmhod
        o += 4


def strings(d, o, hl, n):
    p, out = o + hl, {}
    for _ in range(n):
        assert d[p:p + 4] == b"mhod", hex(p)
        mhl, mtl, kind = struct.unpack_from("<III", d, p + 4)
        if kind < 15 or kind in (100,):
            if kind != 100 and mtl > 40:
                ln = struct.unpack_from("<I", d, p + 28)[0]
                out[kind] = d[p + 40:p + 40 + ln].decode("utf-16-le", "replace")
        else:
            out[kind] = mtl
        p += mtl
    return out


d = open(sys.argv[1], "rb").read()
total = 0
for o, hl, tl, n in mhits(d):
    total += 1
    if d[o + 0xa7]:
        tid, = struct.unpack_from("<I", d, o + 0x10)
        ftype = d[o + 0x18:o + 0x1c][::-1]
        size, ms = struct.unpack_from("<II", d, o + 0x24)
        s = strings(d, o, hl, n)
        print(tid, ftype, size, ms, struct.unpack_from("<I", d, o + 0xd0)[0], s.get(2), s.get(1), "k17" if 17 in s else "",
              "bookmark", struct.unpack_from("<I", d, o + 0x40)[0] if hl > 0x44 else "")
print("tracks", total)
