#!/usr/bin/env python3
"""Sets the bookmark (mhit+0x6c, ms) of every audiobook in a testlib image's iTunesDB, in place.

bookmark.py <image> <minutes before the end>   or   bookmark.py <image> at:<ms>
Length comes from mhit+0x28. The importer copies +0x6c into the track record's +0x68 (0xb69e4).
"""
import mmap, struct, sys
path, how = sys.argv[1], sys.argv[2]
with open(path, "r+b") as f:
    m = mmap.mmap(f.fileno(), 0)
    db = m.find(b"mhbd")
    end = db + struct.unpack_from("<I", m, db + 8)[0]
    at = db
    while True:
        at = m.find(b"mhit", at + 4, end)
        if at < 0:
            break
        if m[at + 0x18:at + 0x1c] != b" B4M":  # stored little-endian
            continue
        length = struct.unpack_from("<I", m, at + 0x28)[0]
        mark = int(how[3:]) if how.startswith("at:") else length - int(how) * 60000
        struct.pack_into("<I", m, at + 0x6c, mark)
        print(f"mhit at {at:#x}: length {length} ms, bookmark {mark} ms")
    m.flush()
