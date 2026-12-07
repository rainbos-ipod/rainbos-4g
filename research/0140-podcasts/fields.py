#!/usr/bin/env python3
"""fields.py <iTunesDB>...: counts, over the episodes (media type 4), each value of the mhit bytes 3.1.1 reads
that matter for podcasts: +0xa4 to +0xa7, +0xb2, and whether +0x8c (release date) is set."""
import collections, struct, sys
for f in sys.argv[1:]:
    b = open(f, "rb").read()
    c = collections.Counter()
    p = 0
    n = 0
    while (p := b.find(b"mhit", p + 1)) > 0:
        if struct.unpack_from("<I", b, p + 4)[0] < 0xd4 or struct.unpack_from("<I", b, p + 0xd0)[0] != 4:
            continue
        n += 1
        c[("a4-a7", b[p + 0xa4:p + 0xa8].hex())] += 1
        c[("b2", b[p + 0xb2])] += 1
        c[("date set", struct.unpack_from("<I", b, p + 0x8c)[0] != 0)] += 1
    print(f, n, "episodes", dict(c))
