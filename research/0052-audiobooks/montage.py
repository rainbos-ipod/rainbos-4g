#!/usr/bin/env python3
"""Tiles screenshots into one PNG: montage.py out.png cols file..."""
import sys
from PIL import Image
out, cols, files = sys.argv[1], int(sys.argv[2]), sys.argv[3:]
ims = [Image.open(f).convert("L") for f in files]
w, h = ims[0].size
rows = (len(ims) + cols - 1) // cols
m = Image.new("L", (cols * (w + 4), rows * (h + 4)), 128)
for k, im in enumerate(ims):
    m.paste(im, ((k % cols) * (w + 4), (k // cols) * (h + 4)))
m.save(out)
