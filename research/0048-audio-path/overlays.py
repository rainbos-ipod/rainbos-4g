"""Find where each part of a fast-RAM dump comes from in the image: ./py.sh overlays.py runs/x/iram.bin"""
import sys

from osos import IMG

d = open(sys.argv[1], "rb").read()
runs = []  # (iram start, image start, length)
k = 0
while k < len(d):
    chunk = d[k:k + 64]
    if chunk.count(0) > 48:
        k += 64
        continue
    i = IMG.find(chunk)
    if i < 0:
        k += 64
        continue
    n = 64
    while k + n < len(d) and i + n < len(IMG) and d[k + n] == IMG[i + n]:
        n += 1
    if runs and runs[-1][0] + runs[-1][2] == k and runs[-1][1] + runs[-1][2] == i:
        runs[-1] = (runs[-1][0], runs[-1][1], runs[-1][2] + n)
    else:
        runs.append((k, i, n))
    k += n
for a, i, n in runs:
    if n >= 256:
        print(f"iram {0x40000000 + a:#010x}..{0x40000000 + a + n:#010x} ({n:#x} bytes) = image {i:#x}..{i + n:#x}")
