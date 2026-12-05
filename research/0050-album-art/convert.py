"""Prototype of the computer-side conversion for ticket 0050: a picture to a 2-bit, four-shade bitmap for the 4G
mono. Reads an uncompressed 24- or 32-bit BMP that is already square and at the target size (on macOS,
`sips -c <side> <side> -z 48 48 -s format bmp in.jpg --out in.bmp` crops and scales), dithers it to four shades
with Floyd-Steinberg, and writes the rows the way 3.1.1 stores pixels: 2 bits a pixel, leftmost pixel in the top
two bits of a byte, 0 white and 3 black, each row padded to a multiple of 4 bytes.

convert.py in.bmp out.raw [--preview out.pgm]
"""
import struct, sys

def read_bmp(path):
    d = open(path, "rb").read()
    off, = struct.unpack_from("<I", d, 10)
    w, h, _, bpp = struct.unpack_from("<iiHH", d, 18)
    stride = (w * bpp // 8 + 3) & ~3
    flip = h > 0; h = abs(h)
    rows = []
    for y in range(h):
        r = d[off + (h - 1 - y if flip else y) * stride:]
        rows.append([(r[x*bpp//8+2], r[x*bpp//8+1], r[x*bpp//8]) for x in range(w)])
    return w, h, rows

def to_levels(w, h, rows, gamma=1.0):
    # Luminance, 0 black to 1 white, then error diffusion to the panel's four shades.
    lum = [[((0.2126*r + 0.7152*g + 0.0722*b) / 255.0) ** gamma for r, g, b in row] for row in rows]
    out = [[0]*w for _ in range(h)]
    for y in range(h):
        for x in range(w):
            v = min(1.0, max(0.0, lum[y][x]))
            q = round(v * 3)
            out[y][x] = 3 - q          # 0 white, 3 black
            e = v - q / 3
            for dx, dy, f in ((1, 0, 7), (-1, 1, 3), (0, 1, 5), (1, 1, 1)):
                if 0 <= x+dx < w and y+dy < h: lum[y+dy][x+dx] += e * f / 16
    return out

def pack(w, levels):
    rb = ((w * 2 + 7) // 8 + 3) & ~3
    data = bytearray()
    for row in levels:
        b = bytearray(rb)
        for x, v in enumerate(row): b[x//4] |= v << (6 - 2*(x % 4))
        data += b
    return rb, bytes(data)

if __name__ == "__main__":
    w, h, rows = read_bmp(sys.argv[1])
    lv = to_levels(w, h, rows)
    rb, data = pack(w, lv)
    open(sys.argv[2], "wb").write(data)
    if "--preview" in sys.argv:
        p = sys.argv[sys.argv.index("--preview") + 1]
        open(p, "wb").write(b"P5 %d %d 255\n" % (w, h) + bytes([255, 184, 104, 0][v] for row in lv for v in row))
    print(f"{w}x{h}, {rb} bytes a row, {len(data)} bytes")
