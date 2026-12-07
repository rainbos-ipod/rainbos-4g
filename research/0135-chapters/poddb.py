#!/usr/bin/env python3
"""poddb.py <img> : rewrites a testlib image's iTunesDB with a podcast section (mhsd type 3) and episode extras."""
import struct, sys
img = sys.argv[1]
HEDR = int(sys.argv[2]) if len(sys.argv) > 2 else 1  # the last hedr word; iTunes writes 1, 0051 wrote 0
D = bytearray(open(img, "rb").read())
u32 = lambda b, o: struct.unpack_from("<I", b, o)[0]

# FAT32 volume
vol = next(l for l in range(0, 200000) if D[l*512+82:l*512+87] == b"FAT32") * 512
bps, spc, rsv, nfat = struct.unpack_from("<HBHB", D, vol + 11)
fatsz = u32(D, vol + 36); cl = bps * spc
fat0 = vol + rsv * bps; data0 = fat0 + nfat * fatsz * bps
cpos = lambda c: data0 + (c - 2) * cl
ent = D.find(b"ITUNESDB   ")
first = struct.unpack_from("<H", D, ent + 20)[0] << 16 | struct.unpack_from("<H", D, ent + 26)[0]
size = u32(D, ent + 28)
chain = [first]
while True:
    n = u32(D, fat0 + 4 * chain[-1]) & 0x0FFFFFFF
    if n >= 0x0FFFFFF8: break
    chain.append(n)
old = b"".join(D[cpos(c):cpos(c) + cl] for c in chain)[:size]
assert old[:4] == b"mhbd"

def parse(b, o):
    """(tag, header bytes, children) for a chunk at o; returns node and end."""
    tag = b[o:o+4]; hl = u32(b, o+4)
    if tag == b"mhod":
        return (tag, bytes(b[o:o+u32(b, o+8)]), []), o + u32(b, o+8)
    hdr = bytes(b[o:o+hl])
    if tag in (b"mhlt", b"mhlp"):
        n = u32(b, o+8); kids = []; p = o + hl
        for _ in range(n):
            k, p = parse(b, p); kids.append(k)
        return (tag, hdr, kids), p
    end = o + u32(b, o+8); kids = []; p = o + hl
    while p < end:
        k, p = parse(b, p); kids.append(k)
    return (tag, hdr, kids), end

def ser(node):
    tag, hdr, kids = node
    if tag == b"mhod": return hdr
    body = b"".join(ser(k) for k in kids); h = bytearray(hdr)
    if tag in (b"mhlt", b"mhlp"):
        struct.pack_into("<I", h, 8, len(kids))
    else:
        struct.pack_into("<I", h, 8, len(h) + len(body))
        if tag == b"mhyp": struct.pack_into("<I", h, 0x10, sum(1 for k in kids if k[0] == b"mhip"))
        if tag in (b"mhit", b"mhip", b"mhyp"): struct.pack_into("<I", h, 0xc, sum(1 for k in kids if k[0] == b"mhod"))
        if tag == b"mhbd": struct.pack_into("<I", h, 0x14, len(kids))
    return bytes(h) + body

def smhod(kind, text):
    body = text.encode("utf-16-le")
    return (b"mhod", struct.pack("<4sIII8xIIII", b"mhod", 0x18, 0x28 + len(body), kind, 1, len(body), 1, 0) + body, [])
def mhod_kind(n): return u32(n[1], 12)
def posmhod(p): return (b"mhod", struct.pack("<4sIII8xI16x", b"mhod", 0x18, 0x2c, 100, p), [])

db, _ = parse(old, 0)
tracks_sd = next(k for k in db[2] if u32(k[1], 12) == 1)
pl_sd = next(k for k in db[2] if u32(k[1], 12) == 2)
mhits = tracks_sd[2][0][2]
ids = [u32(t[1], 0x10) for t in mhits]

def set_track(i, title=None, path=None, desc=None, ftype=None, length=None, rate=None, fsize=None, extra=()):
    t = mhits[i]; h = bytearray(t[1]); kids = list(t[2])
    if ftype: struct.pack_into(">I", h, 0x18, struct.unpack(">I", ftype)[0]); h[0x1d] = 0
    if length: struct.pack_into("<I", h, 0x28, length)
    if rate: struct.pack_into("<I", h, 0x3c, rate << 16)
    if fsize: struct.pack_into("<I", h, 0x24, fsize)
    h[0xa5] = 1; h[0xa6] = 1  # skip when shuffling, remember position, as iTunes sets for podcasts
    struct.pack_into("<I", h, 0xd0, 4)  # media type podcast
    for kind, text in ((1, title), (2, path), (6, "AAC audio file" if ftype else None)):
        if text is not None:
            kids = [smhod(kind, text) if mhod_kind(k) == kind else k for k in kids]
    if desc: kids.append(smhod(14, desc))
    for e in extra: kids.append(e)
    mhits[i] = (t[0], bytes(h), kids)

chap = open("pchap.m4b", "rb").read()
set_track(0, title="Episode with chapters", path=":iPod_Control:Music:F40:PODCHAP.m4b", ftype=b"M4A ",
          length=3600021, rate=22050, fsize=len(chap),
          desc="DESC-A:" + "".join(chr(65 + i % 26) for i in range(600)))
def chapblob(chs):
    kids = b""
    for ms, name in chs:
        nm = name.encode("utf-16-be")
        na = struct.pack(">I4sIIIH", 8 + 14 + len(nm), b"name", 1, 0, 0, len(name)) + nm
        kids += struct.pack(">I4sIII", 20 + len(na), b"chap", ms, 1, 0) + na
    kids += struct.pack(">I4sIIIII", 28, b"hedr", 1, 0, 0, 0, HEDR)
    sean = struct.pack(">I4sIII", 20 + len(kids), b"sean", 1, len(chs) + 1, 0) + kids
    body = bytes(12) + sean
    return (b"mhod", struct.pack("<4sIII8x", b"mhod", 0x18, 24 + len(body), 17) + body, [])
mp3 = open("ep2.mp3", "rb").read()
set_track(1, title="Episode two", path=":iPod_Control:Music:F41:EPTWO.mp3", length=600000, fsize=len(mp3), desc="DESC-B: the second episode's description.",
          extra=[smhod(8, "COMMENT-B"), smhod(18, "SUBTITLE-B"),
                 chapblob([(0, "DB chapter 1"), (120000, "DB chapter 2"), (240000, "DB chapter 3"), (360000, "DB chapter 4"), (480000, "DB chapter 5")])])
set_track(2, title="Other show episode")

# The podcast playlist: two shows, three episodes.
def mhip(flag, gid, tid, gref, kids):
    h = struct.pack("<4sIIIHxxIIII40x", b"mhip", 0x4c, 0, 0, flag, gid, tid, 0x7c000000, gref)
    return (b"mhip", h, kids)
pod_hdr = bytearray(pl_sd[2][0][2][0][1])  # copy the master's header and change it
pod_hdr[0x14] = 0  # not the master
struct.pack_into("<Q", pod_hdr, 0x1c, 0x5241494E424F5750)
struct.pack_into("<HH", pod_hdr, 0x28, 1, 1)  # one string mhod, podcast flag
items = [smhod(1, "Podcasts"),
         mhip(0x100, 1001, 0, 0, [smhod(1, "Rainbow Cast")]),
         mhip(0, 1002, ids[0], 1001, [posmhod(1)]),
         mhip(0, 1003, ids[1], 1001, [posmhod(2)]),
         mhip(0x100, 1004, 0, 0, [smhod(1, "Second Show")]),
         mhip(0, 1005, ids[2], 1004, [posmhod(3)])]
podcast = (b"mhyp", bytes(pod_hdr), items)
sd3_hdr = bytearray(pl_sd[1]); struct.pack_into("<I", sd3_hdr, 12, 3)
mhlp = pl_sd[2][0]
sd3 = (b"mhsd", bytes(sd3_hdr), [(b"mhlp", mhlp[1], list(mhlp[2]) + [podcast])])
db = (db[0], db[1], [tracks_sd, sd3, pl_sd] + [k for k in db[2] if u32(k[1], 12) not in (1, 2)])
new = ser(db)

# Write it, extending the cluster chain from free clusters at the end of the FAT.
need = (len(new) + cl - 1) // cl
fat = lambda c: u32(D, fat0 + 4 * c) & 0x0FFFFFFF
c = 3
while len(chain) < need:
    while fat(c) != 0: c += 1
    chain.append(c); c += 1
for k in range(nfat):
    base = fat0 + k * fatsz * bps
    for a, b in zip(chain, chain[1:] + [0x0FFFFFFF]):
        struct.pack_into("<I", D, base + 4 * a, b)
for i, c in enumerate(chain):
    blk = new[i*cl:(i+1)*cl]; D[cpos(c):cpos(c)+len(blk)] = blk
struct.pack_into("<I", D, ent + 28, len(new))
open(img, "wb").write(D)
print(f"iTunesDB {size} -> {len(new)} bytes, {len(chain)} clusters; track ids {ids[:3]}")
