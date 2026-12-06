"""Research helper: puts a run's screenshots side by side in one PNG, to check them by eye."""
import struct, sys, zlib
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent / "core"))
from test_e2e import png_pixels  # noqa: E402

def montage(paths, out, cols=5):
    imgs = [png_pixels(Path(p).read_bytes()) for p in paths]
    h, w = len(imgs[0]), len(imgs[0][0])
    rows = (len(imgs) + cols - 1) // cols
    W, H = cols * (w + 4), rows * (h + 4)
    canvas = [bytearray([128] * W) for _ in range(H)]
    for i, im in enumerate(imgs):
        ox, oy = (i % cols) * (w + 4), (i // cols) * (h + 4)
        for y in range(h):
            canvas[oy + y][ox:ox + w] = im[y]
    raw = b"".join(b"\0" + bytes(r) for r in canvas)
    chunk = lambda t, d: struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d) & 0xffffffff)
    Path(out).write_bytes(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", W, H, 8, 0, 0, 0, 0))
                          + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b""))

if __name__ == "__main__":
    montage(sys.argv[2:], sys.argv[1])
