from lib import *
R = 0x1a5078
def types():
    n = w(R + 0xc); data = w(R + 8); out = {}
    for i in range(n):
        e = R + 0x10 + 16 * i
        t = IMG[e:e+4][::-1].decode("latin1"); cnt, fl, lo = w(e+4), w(e+8), w(e+12)
        ents = []
        for k in range(cnt):
            q = R + lo + 4 + 12 * k
            rid, off, ln = struct.unpack_from("<iII", IMG, q)
            ents.append((rid, R + data + 4 + off, ln))
        out[t] = ents
    return out
