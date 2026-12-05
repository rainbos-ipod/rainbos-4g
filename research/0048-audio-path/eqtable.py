"""Decode 3.1.1's EQ: the 22 presets, the two 55-record filter tables, and each preset's gain on the 4G.
./py.sh eqtable.py [--records]. Reads the stock image from ~/ipod-research; prints no Apple bytes beyond numbers."""
import cmath
import math
import struct
import sys

from osos import IMG

DATA = 0x32DE04 - 0x10390004            # image offset of an initialised-data address
TABLE = {1: 0x103925DC + DATA, 2: 0x10392E74 + DATA}   # 0x154074 picks 2 when 0x10e9d0() is 2, as on the 4G
COUNT = struct.unpack_from("<I", IMG, 0x103925D8 + DATA)[0]
PRESETS = 0x170794                       # 22 x 10 floats, read by 0x97c94
NAMES = ["Acoustic", "Bass Booster", "Bass Reducer", "Classical", "Dance", "Deep", "Electronic", "Flat", "Hip Hop",
         "Jazz", "Latin", "Loudness", "Lounge", "Piano", "Pop", "R & B", "Rock", "Small Speakers", "Spoken Word",
         "Treble Booster", "Treble Reducer", "Vocal Booster"]
FREQS = [20, 32, 64, 125, 250, 500, 1000, 2000, 4000, 8000, 16000]
# WM8975 BASSCTRL/TREBCTRL intensity, 4-bit code to dB (datasheet table; 15 is bypass)
TONE_DB = {0: 9, 1: 9, 2: 7.5, 3: 6, 4: 4.5, 5: 3, 6: 1.5, 7: 0, 8: -1.5, 9: -3, 10: -4.5, 11: -6, 12: -6, 13: -6,
           14: -6, 15: None}


def record(table, n):
    return struct.unpack_from("<10i", IMG, TABLE[table] + 40 * n)


def kind(r):
    if not any(r[:5]):
        return "none"
    if r[0] == 0x7FFFFFFF:
        return "bass"
    if r[0] == 0x7FFFFFFE:
        return "treble"
    return "biquad"


def gain_db(r, f, rate=44100):
    b0, b1, b2, a1, a2 = (x / (1 << 24) for x in r[:5])
    z = cmath.exp(-2j * math.pi * f / rate)
    return 20 * math.log10(abs((b0 + b1 * z + b2 * z * z) / (1 + a1 * z + a2 * z * z)))


def tone(v, treble):
    code = v & 15
    db = TONE_DB[code]
    if treble:
        return f"treble {'bypass' if db is None else f'{db:+g} dB'} above {'4' if v & 0x40 else '8'} kHz ({v:#04x})"
    return (f"bass {'bypass' if db is None else f'{db:+g} dB'} below {'200' if v & 0x40 else '130'} Hz, "
            f"{'adaptive' if v & 0x80 else 'linear'} ({v:#04x})")


def presets():
    out = []
    for i in range(22):
        nums = [round(x) for x in struct.unpack_from("<10f", IMG, PRESETS + 40 * i)]
        out.append((NAMES[i], [n for n in nums[:5] if n]))
    return out


def main():
    if "--records" in sys.argv:
        print(f"count {COUNT}")
        for t in (1, 2):
            print(f"table {t} at image {TABLE[t]:#x}")
            for n in range(COUNT):
                r = record(t, n)
                k = kind(r)
                if k == "none":
                    print(f"  {n:2} none")
                elif k == "biquad":
                    print(f"  {n:2} biquad " + " ".join(f"{gain_db(r, f):+5.1f}" for f in FREQS))
                else:
                    print(f"  {n:2} {tone(r[1], k == 'treble')}")
        return

    print("Hz:" + " ".join(f"{f:>6}" for f in FREQS))
    for name, nums in presets():
        for t in (2, 1):
            soft = [record(t, n) for n in nums if kind(record(t, n)) == "biquad"]
            hw = [tone(record(t, n)[1], kind(record(t, n)) == "treble")
                  for n in nums if kind(record(t, n)) in ("bass", "treble")]
            g = [sum(gain_db(r, f) for r in soft) for f in FREQS]
            peak = max(max(sum(gain_db(r, f) for r in soft) for f in range(20, 20000, 10)), 0) if soft else 0
            label = "4G " if t == 2 else "t1 "
            print(f"{label}{name:15} filters {nums}: software {len(soft)} stages, peak {peak:+.1f} dB; "
                  + ("; ".join(hw) or "no codec tone"))
            if soft:
                print("      " + " ".join(f"{x:+6.1f}" for x in g))


if __name__ == "__main__":
    main()
