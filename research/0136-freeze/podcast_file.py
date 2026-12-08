#!/usr/bin/env python3
"""A real-sized AAC episode with a chapter track, from an afconvert M4A (ticket 0136's freeze).

    python3 research/0136-freeze/podcast_file.py <in.m4a> <out-start.m4b> <out-end.m4b>

Drops afconvert's free box, adds chapter_disk.py's six named chapters, and writes it with moov before mdat and,
as ffmpeg writes it, after.
"""
import struct
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent.parent / "core"))
from paths import EXTENSIONS  # noqa: E402
sys.path[:0] = [str(EXTENSIONS / "chapters"), str(HERE.parent / "0057-flash-cache")]
import chapter_disk  # noqa: E402
import song_image  # noqa: E402


def without_free(d):
    top = {t: (o, n) for t, o, n in song_image.atoms(d, 0, len(d))}
    (fo, fn), (mo, mn), (do, dn) = top[b"ftyp"], top[b"moov"], top[b"mdat"]
    assert fo < mo < do
    moov = bytearray(d[mo:mo + mn])
    shift = (fn + mn) - do
    o, n = song_image.find(bytes(moov), [b"moov", b"trak", b"mdia", b"minf", b"stbl", b"stco"])
    for i in range(struct.unpack_from(">I", moov, o + 12)[0]):
        at = o + 16 + 4 * i
        struct.pack_into(">I", moov, at, struct.unpack_from(">I", moov, at)[0] + shift)
    return d[fo:fo + fn] + bytes(moov) + d[do:do + dn]


def main():
    src, start, end = map(Path, sys.argv[1:4])
    d = chapter_disk.add_chapters(without_free(src.read_bytes()), chapter_disk.AAC_CHAPTERS)
    start.write_bytes(d)
    end.write_bytes(song_image.moov_last(d))


if __name__ == "__main__":
    main()
