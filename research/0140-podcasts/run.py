#!/usr/bin/env python3
"""run.py <name> [offset=value ...]: builds chapter_disk.py's podcast disk, sets the given mhit bytes on every
episode (media type 4), boots stock 3.1.1 in rainbow-emu, plays "Database chapters" and presses Select three times,
with a screenshot before and after each. Runs go under runs/<name>; EP=0 plays "Chapter track" instead."""
import os, struct, subprocess, sys
from pathlib import Path
HERE = Path(__file__).resolve().parent
REPO = HERE.parent.parent
sys.path.insert(0, str(REPO / "core"))
from paths import EXTENSIONS
sys.path.insert(0, str(EXTENSIONS / "chapters"))
import chapter_disk
TESTLIB = REPO / "tools/testlib/target/release/testlib"
EMU = os.environ.get("RAINBOW_EMU", os.path.expanduser("~/ipod-research/bin/rainbow-emu-0106"))
STOCK = os.path.expanduser("~/ipod-research/4g-mono/stock/Firmware-4.3.1.1")
W = HERE / "work"
W.mkdir(exist_ok=True)

def sh(*a):
    subprocess.run([str(x) for x in a], check=True, stdout=subprocess.DEVNULL)

def base():
    if "BASE" in os.environ:
        return Path(os.environ["BASE"])
    img = W / "base.img"
    if img.exists():
        return img
    book = W / "book.m4b"
    sh(TESTLIB, "m4b", "--hours", 1, "--rate", 22050, "--channels", 1, "--out", book)
    named, many = W / "named.m4b", W / "many.m4b"
    named.write_bytes(chapter_disk.add_chapters(book.read_bytes(), chapter_disk.AAC_CHAPTERS))
    many.write_bytes(chapter_disk.add_chapters(book.read_bytes(), chapter_disk.many_chapters()))
    sh(TESTLIB, "--tracks", 10, "--audio", "--seconds", 600, "--add", f"{chapter_disk.CHAPTER_TRACK_PATH}={named}",
       "--add", f"{chapter_disk.MANY_PATH}={many}", "--out", img)
    chapter_disk.disk(str(img), named.stat().st_size, many.stat().st_size)
    return img

def patch(src, dst, sets):
    D = bytearray(src.read_bytes())
    o = D.find(b"mhbd")
    end = o + struct.unpack_from("<I", D, o + 8)[0]
    n = 0
    p = o
    while (p := D.find(b"mhit", p + 1, end)) > 0:
        if struct.unpack_from("<I", D, p + 0xd0)[0] == 4:
            for off, val in sets:
                D[p + off] = val
            n += 1
    dst.write_bytes(D)
    return n

name = sys.argv[1]
sets = [tuple(int(x, 0) for x in a.split("=")) for a in sys.argv[2:]]
img = W / f"{name}.img"
print("patched", patch(base(), img, sets), "episodes")
ep = int(os.environ.get("EP", "1"))
OPEN = "press select\nwait 2s\n"
down = lambda r: f"turn {5 * r}\nwait 500ms\n" if r else ""
script = (os.environ.get("PRE", "") + "wait 10s\npress select\nwait 1s\nturn 4\nwait 300ms\n" + OPEN + down(4) + OPEN + OPEN + down(ep))
script += os.environ["TAIL"].replace("|", "\n") + "\n" if "TAIL" in os.environ else (OPEN + "wait 5s\nscreenshot np0.png\npress select\nwait 1s\nscreenshot np1.png\npress select\nwait 1s\n"
          + "screenshot np2.png\npress select\nwait 1s\nscreenshot np3.png\n" + os.environ.get("MORE", ""))
out = HERE / "runs" / name
out.mkdir(parents=True, exist_ok=True)
(out / "script.txt").write_text(script)
r = subprocess.run([EMU, "--firmware", STOCK, "--disk", str(img), "--board", "0x50013", "--quiet", "--script",
                    str(out / "script.txt"), "--out", str(out)], capture_output=True, text=True)
print(r.stdout[-1500:], r.stderr[-1500:])
