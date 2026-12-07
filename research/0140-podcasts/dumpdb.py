#!/usr/bin/env python3
"""dumpdb.py <iTunesDB> [title-substring] : prints the episodes' mhit fields and mhods, for comparing databases."""
import struct, sys
b = open(sys.argv[1], "rb").read()
want = sys.argv[2] if len(sys.argv) > 2 else None
u32 = lambda o: struct.unpack_from("<I", b, o)[0]

def strs(o, n):
    out = {}
    p = o + u32(o + 4)
    for _ in range(n):
        kind = u32(p + 12)
        if kind < 50 and kind not in (17,):
            ln = u32(p + 28)
            out[kind] = b[p + 40:p + 40 + ln].decode("utf-16-le", "replace")
        else:
            out[kind] = "<%d bytes>" % (u32(p + 8) - 24)
        p += u32(p + 8)
    return out

o = 0
hl = u32(4)
o = hl
while o < len(b):
    tag = b[o:o+4]
    if tag == b"mhsd":
        typ = u32(o + 12)
        if typ != 1:
            o += u32(o + 8); continue
        o += u32(o + 4); continue
    if tag == b"mhlt":
        o += u32(o + 4); continue
    if tag == b"mhit":
        s = strs(o, u32(o + 12))
        hdr = b[o:o + u32(o + 4)]
        mt = u32(o + 0xd0) if len(hdr) > 0xd4 else None
        if (mt and mt != 1 and mt != 0) or 17 in s or 14 in s:
            if not want or want in s.get(1, ""):
                print("== mhit hl=%#x title=%r mediatype=%s kinds=%s" % (len(hdr), s.get(1), mt, sorted(s)))
                for k, v in sorted(s.items()):
                    print("   kind %d: %r" % (k, v[:80]))
                for r in range(0, len(hdr), 16):
                    print("   %03x: %s" % (r, hdr[r:r+16].hex(" ")))
        o += u32(o + 8); continue
    break
