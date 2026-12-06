"""Finds how many frames late a recorded 440 Hz split tone plays, in a window: python3 lag.py <rec.wav> <out frame>
[<count>]. Prints the lag L for which recording[k] best matches the source sine at k - L (unique modulo 2,205
frames, the tone's whole-sample period), from the window starting at <out frame>."""
import math
import sys

from joins import read

f = read(sys.argv[1])
at, n = int(sys.argv[2]), int(sys.argv[3]) if len(sys.argv) > 3 else 2000
best = None
for lag in range(2205):
    e = sum((f[k][0] - 16384 * math.sin(2 * math.pi * 440 * (k - lag) / 44100)) ** 2 for k in range(at, at + n, 7))
    if best is None or e < best[1]:
        best = (lag, e)
rms = math.sqrt(best[1] / len(range(at, at + n, 7)))
print(f"lag {best[0]} (mod 2205), residual rms {rms:.1f}")
