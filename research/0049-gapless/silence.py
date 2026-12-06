"""Lists the silent runs in a recording: python3 silence.py <recording.wav> [min frames, default 32].

A frame is silent when both channels are within 16 of zero; the test tones are at half of full scale, so only a
gap, a fade's tail or codec delay and padding are silent for long. Prints each run's start and length in frames
and ms, and the length of the sound between runs.
"""
import struct
import sys

from joins import read

frames = read(sys.argv[1])
low = int(sys.argv[2]) if len(sys.argv) > 2 else 32
runs, i = [], 0
while i < len(frames):
    if abs(frames[i][0]) <= 16 and abs(frames[i][1]) <= 16:
        j = i
        while j < len(frames) and abs(frames[j][0]) <= 16 and abs(frames[j][1]) <= 16:
            j += 1
        if j - i >= low:
            runs.append((i, j - i))
        i = j
    else:
        i += 1
prev = 0
for start, n in runs:
    print(f"sound {start - prev:7d}   silent at {start:7d} for {n:6d} frames ({n / 44.1:7.1f} ms)")
    prev = start + n
print(f"sound {len(frames) - prev:7d}   end at {len(frames)}")
