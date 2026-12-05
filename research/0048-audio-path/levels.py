"""Per-step level and clipping of a recorded steps track: python3 levels.py out.wav [out2.wav ...]
steps.wav is 0.5 s of silence, then 100 Hz, 1 kHz and 10 kHz at 0, -3, -6, -9, -12 and -18 dBFS, a second each."""
import math
import struct
import sys
import wave

STEPS = [(hz, db) for hz in (100, 1000, 10000) for db in (0, -3, -6, -9, -12, -18)]
for path in sys.argv[1:]:
    w = wave.open(path)
    n = w.getnframes()
    data = struct.unpack(f"<{2 * n}h", w.readframes(n))
    left = data[0::2]
    start = next(i for i, s in enumerate(left) if abs(s) > 64)
    # the sine starts at zero phase; back up to the zero crossing before the first loud sample
    print(f"{path}: onset at frame {start}")
    print("   hz    dB   peak    rms dBFS  clipped")
    for k, (hz, db) in enumerate(STEPS):
        seg = left[start + k * 44100 + 2205:start + (k + 1) * 44100 - 2205]
        peak = max(abs(s) for s in seg)
        rms = math.sqrt(sum(s * s for s in seg) / len(seg))
        clipped = sum(1 for s in seg if s >= 32767 or s <= -32768)
        print(f"{hz:>5} {db:>5} {peak:>6} {20 * math.log10(rms * math.sqrt(2) / 32767):>8.2f} {clipped:>8}")
