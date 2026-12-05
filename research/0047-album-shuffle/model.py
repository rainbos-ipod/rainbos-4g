"""A model of stock 3.1.1's music shuffle, 0x4b5cc, for checking against the emulator.

rand(n) is 0xa6e28 -> 0xb491c: Park-Miller (16807, 2^31 - 1, Schrage form), then int16(trunc(f32(n) * f32(state) * 2^-31)).
The seed is read once per boot from 0x60006038 at the first call; the state lives at 0x10419d90."""
import struct, sys
from order import lists, show, T, BASE

def f32(x): return struct.unpack("<f", struct.pack("<f", x))[0]
def i16(x): x &= 0xffff; return x - 0x10000 if x & 0x8000 else x

class Rand:
    def __init__(self, state): self.s = state
    def __call__(self, n):
        s = self.s - (1 << 32) if self.s & 0x80000000 else self.s   # signed, as 0x348 divides
        q = abs(s) // 127773 * (1 if s >= 0 else -1); r = s - q * 127773
        s = 16807 * r - 2836 * q
        if s <= 0: s += 0x7fffffff
        self.s = s & 0xffffffff
        u = f32(f32(s) * f32(2.0 ** -31))
        return i16(int(f32(f32(i16(n)) * u)))

def album_of(x): return T[x - BASE][2]

def shuffle(src, state, albums, inner, current=None, fixed=False):
    """src: the source list (slot 1 for Songs, slot 6 for Albums). fixed: add start to the inner index (Bug 3 fix)."""
    rnd = Rand(state); out = list(src)
    if not albums:
        for i in range(len(out) - 1, 0, -1):
            j = rnd(i + 1); out[i], out[j] = out[j], out[i]
    else:
        work = list(src); groups = []; start = 0
        for k in range(1, len(src) + 1):
            if k == len(src) or album_of(src[k]) != album_of(src[k - 1]):
                groups.append([start, k - 1, current in src[start:k]]); start = k
        for i in range(len(groups) - 1, 0, -1):
            j = rnd(i + 1); groups[i], groups[j] = groups[j], groups[i]
        if current is not None:
            f = next(k for k, g in enumerate(groups) if g[2]); groups[0], groups[f] = groups[f], groups[0]
        out = []
        for s, e, _ in groups:
            if inner and e - s + 1 > 1:
                for k in range(e, s, -1):
                    j = rnd(k - s + 1) + (s if fixed else 0)
                    work[k], work[j] = work[j], work[k]
            out += work[s:e + 1]
    if current is not None and (not albums or inner):
        out.remove(current); out.insert(0, current)
    return out, rnd.s

if __name__ == "__main__":
    # model.py <run log> <seed> <albums> <inner>
    p, seed, albums, inner = sys.argv[1], int(sys.argv[2], 0), int(sys.argv[3]), int(sys.argv[4])
    ls = lists(p); src, got = ls[0][1], ls[-1][1]
    want, _ = shuffle(src, seed, albums, inner)
    print("model:   ", " ".join(show(want)))
    print("firmware:", " ".join(show(got)))
    print("MATCH" if want == got else "DIFFER")
