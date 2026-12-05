from res import *
def bmap(rid):
    for r, o, ln in types()["BMap"]:
        if r == rid: break
    top, left, bot, right = struct.unpack_from("<4i", IMG, o)
    rb, depth = struct.unpack_from("<HH", IMG, o + 16)
    extra = IMG[o+20:o+28]
    return dict(o=o, ln=ln, h=bot-top, w=right-left, rb=rb, depth=depth, extra=extra, data=IMG[o+28:o+ln])
def pixels(b, msb_first=True):
    out = []
    ppb = 8 // b["depth"]; m = (1 << b["depth"]) - 1
    for y in range(b["h"]):
        row = b["data"][y*b["rb"]:(y+1)*b["rb"]]; line = []
        for x in range(b["w"]):
            byte = row[x // ppb]; k = x % ppb
            sh = (ppb - 1 - k) * b["depth"] if msb_first else k * b["depth"]
            line.append((byte >> sh) & m)
        out.append(line)
    return out
def show(rid, msb=True):
    b = bmap(rid); print(hex(rid), b["w"], "x", b["h"], "depth", b["depth"], "rb", b["rb"], b["extra"].hex())
    ch = " .+#" if b["depth"] == 2 else " #"
    for line in pixels(b, msb): print("".join(ch[v] for v in line))
