"""Writes one continuous signal split into tracks, as 16-bit stereo 44.1 kHz WAV files.

python3 split.py <prefix> <frames> [<frames> ...] [--hz 440] [--counter]

Left is a sine of --hz at half of full scale, continuous across the splits. With --counter the right channel is
one more than the source frame index, modulo 65,536 (so no source frame is silent) as a signed 16-bit word, so a recording shows exactly which source frame each
output frame came from; without it both channels carry the sine (for lossy encoding). Writes <prefix>1.wav and on.
"""
import math
import struct
import sys


def wav(frames):
    data = b"".join(struct.pack("<hh", l, r) for l, r in frames)
    fmt = struct.pack("<HHIIHH", 1, 2, 44100, 44100 * 4, 4, 16)
    body = b"WAVE" + b"fmt " + struct.pack("<I", 16) + fmt + b"data" + struct.pack("<I", len(data)) + data
    return b"RIFF" + struct.pack("<I", len(body)) + body


def main(argv):
    hz, counter, lengths, prefix = 440.0, False, [], None
    it = iter(argv)
    for a in it:
        if a == "--hz":
            hz = float(next(it))
        elif a == "--counter":
            counter = True
        elif prefix is None:
            prefix = a
        else:
            lengths.append(int(a))
    n = 0
    for k, length in enumerate(lengths, 1):
        frames = []
        for _ in range(length):
            s = round(16384 * math.sin(2 * math.pi * hz * n / 44100))
            r = (((n + 1) & 0xFFFF) ^ 0x8000) - 0x8000 if counter else s
            frames.append((s, r))
            n += 1
        open(f"{prefix}{k}.wav", "wb").write(wav(frames))
    print(f"{len(lengths)} files, {n} frames in all")


if __name__ == "__main__":
    main(sys.argv[1:])
