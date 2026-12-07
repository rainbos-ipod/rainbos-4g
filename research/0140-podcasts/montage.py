#!/usr/bin/env python3
"""montage.py <out.png> <png>...: tiles screenshots in a row at twice their size (needs Pillow)."""
import sys
from PIL import Image
ims = [Image.open(f) for f in sys.argv[2:]]
out = Image.new("RGB", (sum(i.width + 6 for i in ims), ims[0].height), "red")
x = 0
for i in ims:
    out.paste(i, (x, 0))
    x += i.width + 6
out.resize((out.width * 2, out.height * 2)).save(sys.argv[1])
