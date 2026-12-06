"""Compares two recordings of the same source from its first sound on: python3 compare.py <a.wav> <b.wav> <frames>.

Prints how many of the first <frames> frames differ, the largest difference and where differences cluster. Used to
check a split track played gapless under an EQ preset against the unsplit track under the same preset.
"""
import sys

from joins import read


def first_sound(f):
    return next(i for i, x in enumerate(f) if x != (0, 0))


a, b, n = read(sys.argv[1]), read(sys.argv[2]), int(sys.argv[3])
ia, ib = first_sound(a), first_sound(b)
a, b = a[ia:ia + n], b[ib:ib + n]
diff = [k for k in range(min(len(a), len(b))) if a[k] != b[k]]
big = max((max(abs(a[k][0] - b[k][0]), abs(a[k][1] - b[k][1])) for k in diff), default=0)
print(f"compared {min(len(a), len(b))} frames from first sound (at {ia} and {ib}): {len(diff)} differ, largest {big}")
runs, start = [], None
for k, d in enumerate(diff):
    if start is None or d != diff[k - 1] + 1:
        if start is not None:
            runs.append((start, diff[k - 1]))
        start = d
if start is not None:
    runs.append((start, diff[-1]))
for s, e in runs[:20]:
    print(f"  frames {s} to {e}")
