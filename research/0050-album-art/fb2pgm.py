"""Renders a 5,120-byte dump of 3.1.1's frame buffer (160 x 128, 2 bits a pixel, leftmost pixel high, 0 white)
as a PGM in the emulator's screenshot greys, scaled by an integer factor."""
import sys
fb = open(sys.argv[1], "rb").read(); k = int(sys.argv[3]) if len(sys.argv) > 3 else 1
grey = [255, 184, 104, 0]
rows = []
for y in range(128):
    row = bytes(grey[(fb[y*40 + x//4] >> (6 - 2*(x % 4))) & 3] for x in range(160) for _ in range(k))
    rows += [row] * k
open(sys.argv[2], "wb").write(b"P5 %d %d 255\n" % (160*k, 128*k) + b"".join(rows))
