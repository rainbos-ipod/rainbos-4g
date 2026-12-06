"""Reads a recording of a --counter split signal and lists what played: each run of consecutive source frames, and
each run of silence or anything else between them, with the track boundaries the source runs cross.

python3 joins.py <recording.wav> <frames> [<frames> ...]

<frames> are the track lengths given to split.py. The right channel carries one more than the source frame index, modulo 65,536, and
the left the sine; the script checks which is which, so it also settles the channel order.
"""
import math
import struct
import sys


def read(path):
    b = open(path, "rb").read()
    i = 12
    while i < len(b):
        tag, n = b[i:i + 4], struct.unpack_from("<I", b, i + 4)[0]
        if tag == b"data":
            d = b[i + 8:i + 8 + n]
            return [struct.unpack_from("<hh", d, k) for k in range(0, len(d) - 3, 4)]
        i += 8 + n
    raise SystemExit("no data")


def runs(frames, total, hz=440.0):
    """Yields (kind, start, length, source start) for each run; kind is 'src', 'zero' or 'other'."""
    # Decide the counter channel: the one that steps by exactly 1 most often.
    steps = [sum(1 for a, b in zip(frames, frames[1:]) if (b[c] - a[c]) & 0xFFFF == 1) for c in (0, 1)]
    ch = 0 if steps[0] > steps[1] else 1
    sine = 1 - ch

    def source(f):
        v = (f[ch] - 1) & 0xFFFF
        # The counter is the source index modulo 65,536; the sine picks which wrap it is.
        for n in range(v, total, 65536):
            if abs(round(16384 * math.sin(2 * math.pi * hz * n / 44100)) - f[sine]) <= 0:
                return n
        return None

    def matches(f, n):
        return ((n + 1) & 0xFFFF) == (f[ch] & 0xFFFF) and round(16384 * math.sin(2 * math.pi * hz * n / 44100)) == f[sine]

    out = []
    i = 0
    while i < len(frames):
        f = frames[i]
        if f == (0, 0):
            j = i
            while j < len(frames) and frames[j] == (0, 0):
                j += 1
            out.append(("zero", i, j - i, None))
            i = j
            continue
        n = source(f)
        if n is None:
            j = i
            while j < len(frames) and frames[j] != (0, 0) and source(frames[j]) is None:
                j += 1
            out.append(("other", i, j - i, None))
            i = j
            continue
        j = i + 1
        while j < len(frames) and matches(frames[j], n + (j - i)):
            j += 1
        out.append(("src", i, j - i, n))
        i = j
    return ch, out


def main(argv):
    frames = read(argv[0])
    lengths = [int(a) for a in argv[1:]]
    bounds = [sum(lengths[:k]) for k in range(len(lengths) + 1)]
    total = bounds[-1]
    ch, out = runs(frames, total)
    print(f"{len(frames)} frames recorded; the counter is in the {'left' if ch == 0 else 'right'} channel")
    print(f"track starts in the source: {bounds[:-1]}, end {total}")
    expect = 0
    for kind, start, n, src in out:
        if kind == "src":
            crossed = [b for b in bounds[1:-1] if src < b < src + n]
            note = ""
            if src != expect:
                note = f"  JUMP: expected source {expect}, skipped {src - expect}"
            if crossed:
                note += f"  seamless across track starts {crossed}"
            print(f"out {start:7d} +{n:6d}  source {src:7d} to {src + n:7d}{note}")
            expect = src + n
        else:
            print(f"out {start:7d} +{n:6d}  {kind}")
    print(f"source played to {expect} of {total}")
    # Per join: the outgoing track's frames that never played, and the frames between its last played frame and
    # the incoming track's first (silence or anything else).
    src_runs = [(start, n, src) for kind, start, n, src in out if kind == "src"]

    def out_of(s):
        for start, n, src in src_runs:
            if src <= s < src + n:
                return start + s - src
        return None

    for k, b in enumerate(bounds[1:-1], 1):
        ends = [min(src + n, b) - 1 for start, n, src in src_runs if src < b and src + n > bounds[k - 1]]
        first = out_of(b)
        if not ends or first is None:
            print(f"join {k}: not reached")
            continue
        last = max(ends)
        between = first - out_of(last) - 1
        print(f"join {k}: {b - 1 - last} frames of track {k} not played, {between} frames between it and track"
              f" {k + 1} ({between / 44.1:.1f} ms)")


if __name__ == "__main__":
    main(sys.argv[1:])
