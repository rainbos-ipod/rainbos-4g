#!/usr/bin/env python3
"""montage.py <out.png> <in.png>...: tiles screenshots in a row."""
import sys
from PIL import Image
ims = [Image.open(p) for p in sys.argv[2:]]
w, h = ims[0].size
o = Image.new("RGB", (len(ims) * (w + 4) - 4, h), "white")
for i, im in enumerate(ims): o.paste(im, (i * (w + 4), 0))
o.save(sys.argv[1])
