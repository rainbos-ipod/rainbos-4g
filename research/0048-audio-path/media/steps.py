"""Write steps.wav: a 100 Hz sine at 0, -3, -6, -9, -12 and -18 dBFS, one second each, 16-bit stereo 44.1 kHz.
Then a 1 kHz sine at the same steps, and 10 kHz. Lead-in of 0.5 s of silence."""
import math
import struct
import wave

RATE = 44100
frames = [0] * (RATE // 2)
for hz in (100, 1000, 10000):
    for db in (0, -3, -6, -9, -12, -18):
        a = 32767 * 10 ** (db / 20)
        frames += [round(a * math.sin(2 * math.pi * hz * n / RATE)) for n in range(RATE)]
with wave.open("steps.wav", "wb") as w:
    w.setnchannels(2)
    w.setsampwidth(2)
    w.setframerate(RATE)
    w.writeframes(b"".join(struct.pack("<hh", s, s) for s in frames))
print(len(frames) / RATE, "s")
