#!/usr/bin/env python3
"""Builds a testlib disk image whose songs are real MP4 files, for ticket 0057.

    python3 research/0057-flash-cache/song_image.py --out lib.img song1.m4a [song2.m4a ...]

testlib writes one silent MP3 per song. This asks it for as many songs as files given, adds each file next to its
song's MP3 with the extension .m4a, and rewrites the song's record in the image's iTunesDB in place: the path, the
file type (M4A), the size, the length, the bit rate and the sample rate, read from the file's mvhd and stsd. Every
length stays the same, so the database and the volume need no other change. Also adds RainbOS/hello.txt, which the
core needs before it writes its report. core/test_memory.py uses build() and moov_last().
"""

import argparse
import struct
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent.parent
TESTLIB = REPO / "tools/testlib/target/release/testlib"


def atoms(d, start, end):
    o = start
    while o + 8 <= end:
        n, t = struct.unpack(">I4s", d[o:o + 8])
        if n == 1:
            n = struct.unpack(">Q", d[o + 8:o + 16])[0]
        yield t, o, n
        o += n


def find(d, path, start=0, end=None):
    """The offset and size of the first atom along `path`, through container atoms."""
    end = len(d) if end is None else end
    head, *rest = path
    for t, o, n in atoms(d, start, end):
        if t == head:
            if not rest:
                return o, n
            r = find(d, rest, o + 8, o + n)
            if r:
                return r
    return None


def moov_last(d):
    """The MP4 file `d` with moov moved after mdat, as ffmpeg writes it, and every chunk offset in stco moved with
    mdat. Keeps ftyp and drops free."""
    top = {t: (o, n) for t, o, n in atoms(d, 0, len(d))}
    (fo, fn), (mo, mn), (do, dn) = top[b"ftyp"], top[b"moov"], top[b"mdat"]
    moov = bytearray(d[mo:mo + mn])
    shift = fn - do
    stack = [(8, mn)]
    while stack:
        start, end = stack.pop()
        for t, o, n in atoms(moov, start, end):
            if t in (b"trak", b"mdia", b"minf", b"stbl"):
                stack.append((o + 8, o + n))
            elif t == b"stco":
                count = struct.unpack(">I", moov[o + 12:o + 16])[0]
                for i in range(count):
                    at = o + 16 + 4 * i
                    struct.pack_into(">I", moov, at, struct.unpack(">I", moov[at:at + 4])[0] + shift)
            elif t == b"co64":
                raise ValueError("co64 is not handled")
    return d[fo:fo + fn] + d[do:do + dn] + bytes(moov)


def describe(f):
    """Length in ms, sample rate, bit rate in kbit/s, size, and where moov starts."""
    d = f.read_bytes()
    mvhd, _ = find(d, [b"moov", b"mvhd"])
    if d[mvhd + 8] == 1:
        scale, duration = struct.unpack(">IQ", d[mvhd + 28:mvhd + 40])
    else:
        scale, duration = struct.unpack(">II", d[mvhd + 20:mvhd + 28])
    stsd, _ = find(d, [b"moov", b"trak", b"mdia", b"minf", b"stbl", b"stsd"])
    # The sample entry starts 16 bytes into stsd, and its 16.16 sample rate 32 bytes into the entry.
    rate = struct.unpack(">I", d[stsd + 48:stsd + 52])[0] >> 16
    ms = duration * 1000 // scale
    moov, _ = find(d, [b"moov"])
    return {"ms": ms, "rate": rate, "kbps": round(len(d) * 8 / ms), "size": len(d), "moov": moov}


def patch(img, index, info):
    """Rewrites song `index`'s mhit in the image's iTunesDB."""
    old = f":iPod_Control:Music:F{index % 50:02}:T{index:06}.mp3".encode("utf-16-le")
    at = img.find(old)
    assert at > 0 and img.find(old, at + 1) < 0, index
    img[at:at + len(old)] = old[:-6] + "m4a".encode("utf-16-le")
    mhit = img.rfind(b"mhit", 0, at)
    assert struct.unpack("<I", img[mhit + 4:mhit + 8])[0] == 0xF4
    img[mhit + 0x18:mhit + 0x1c] = struct.pack("<I", int.from_bytes(b"M4A ", "big"))
    img[mhit + 0x1d] = 0  # 1 for MP3, 0 for AAC
    struct.pack_into("<II", img, mhit + 0x24, info["size"], info["ms"])
    struct.pack_into("<II", img, mhit + 0x38, info["kbps"], info["rate"] << 16)


def build(out, songs, testlib=TESTLIB, extra=()):
    """Writes the image `out` holding `songs`, a list of MP4 file paths, in that order, and testlib's options
    `extra`, such as more --add files."""
    out, songs = Path(out), [Path(s) for s in songs]
    hello = out.with_suffix(".hello.txt")
    hello.write_bytes(b"hello, player\n")
    add = ["--add", f"RainbOS/hello.txt={hello}"]
    for i, s in enumerate(songs):
        add += ["--add", f"iPod_Control/Music/F{i % 50:02}/T{i:06}.m4a={s}"]
    add += [str(x) for x in extra]
    subprocess.run([testlib, "--tracks", str(len(songs)), "--audio", *add, "--out", out], check=True,
                   stdout=subprocess.DEVNULL)
    img = bytearray(out.read_bytes())
    infos = []
    for i, s in enumerate(songs):
        infos.append(describe(s))
        patch(img, i, infos[-1])
    out.write_bytes(img)
    return infos


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("songs", type=Path, nargs="+")
    a = ap.parse_args()
    for s, info in zip(a.songs, build(a.out, a.songs)):
        print(f"{s.name}: {info}", file=sys.stderr)


if __name__ == "__main__":
    main()
