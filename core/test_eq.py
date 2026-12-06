#!/usr/bin/env python3
"""The EQ pre-cut in rainbow-emu, recorded at the I2S output (ticket 0069).

    python3 core/test_eq.py

Builds the core, builds a firmware area with it through the installer's command line, and boots stock 3.1.1 and
the core on testlib disks whose songs are 100 Hz, 1 kHz and 10 kHz sines at -6 dBFS. Each run chooses one row of
Settings > EQ, plays the first song and records 4 s of what the I2S output plays with rainbow-emu's `record`. The
test compares the recordings: clipped samples, sample-for-sample equality, and the level at each frequency against
the gain Apple's filter records give, computed here from the stock binary's table. Needs what test_e2e.py needs,
and a rainbow-emu with `record` (00e3a7c or later). Runs in parallel, one per processor; it takes about a minute.
Everything it writes goes under build/eq.
"""

import cmath
import math
import os
import shutil
import struct
import subprocess
import sys
import unittest
import wave
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from paths import EMU, INSTALLER, REPO, STOCK, TESTLIB  # noqa: E402

WORK = REPO / "build/eq"
AREA_BYTES = 80_262 * 512
TONES = (100, 1000, 10000)
# testlib's tone is a sine at half of full scale.
INPUT_RMS_DB = 20 * math.log10(0.5 / math.sqrt(2))
FULL_SCALE = (-32768, 32767)
# testlib's songs are 1 s long and start with a zero sample, which songs() does not count; Apple's WAV decoder
# reads 1,152 frames a slot.
SONG_FRAMES = 44100 - 1
WAV_SLOT_FRAMES = 1152

# Settings > EQ, row 0 Off, then the 22 presets in the order Apple keeps them, which is the menu's.
PRESETS = ["Acoustic", "Bass Booster", "Bass Reducer", "Classical", "Dance", "Deep", "Electronic", "Flat", "Hip Hop",
           "Jazz", "Latin", "Loudness", "Lounge", "Piano", "Pop", "R & B", "Rock", "Small Speakers", "Spoken Word",
           "Treble Booster", "Treble Reducer", "Vocal Booster"]
OFF, RNB = 0, PRESETS.index("R & B") + 1

# Apple's tables, as image offsets: the 4G's 55 filter records of 40 bytes (data 0x10392e74, five Q24 words at
# 44.1 kHz then five at 48 kHz), and 22 presets of 10 floats, the first five filter numbers (image 0x170794).
STOCK_IMAGE_AT = 0x4600
DATA_TO_IMAGE = 0x32DE04 - 0x10390004
RECORDS = 0x10392E74 + DATA_TO_IMAGE
PRESET_FILTERS = 0x170794
CODEC_RECORDS = (0x7FFFFFFF, 0x7FFFFFFE)

# The gain 0048 measured in stock 3.1.1 for three presets at 100 Hz, 1 kHz and 10 kHz, which this test's own
# computation from the records has to reproduce.
MEASURED_IN_0048 = {"R & B": (7.20, -1.66, -0.01), "Dance": (6.42, 2.95, 0.82), "Vocal Booster": (-3.73, 3.89, 0.15)}


def run(*cmd):
    r = subprocess.run([str(c) for c in cmd], capture_output=True, text=True)
    if r.returncode != 0:
        raise AssertionError(f"{' '.join(map(str, cmd))} failed:\n{r.stdout}{r.stderr}")
    return r.stdout


def eq_script(row):
    """Choose English, then Settings > EQ and its row `row`; back to Music > Songs; record the first song."""
    turns = "turn 5\nwait 300ms\n" * row
    return ("wait 10s\npress select\nwait 1s\nturn 14\nwait 300ms\npress select\nwait 1s\nturn 34\nwait 300ms\n"
            "press select\nwait 1s\n" + turns + "screenshot eq.png\npress select\nwait 1s\npress menu\nwait 1s\n"
            "press menu\nwait 1s\nturn -20\nwait 300ms\npress select\nwait 1s\nturn 15\nwait 300ms\npress select\n"
            "wait 1s\nrecord out.wav\npress select\nwait 4s\nrecord-stop\n")


def frames(path):
    with wave.open(str(path)) as w:
        n = w.getnframes()
        s = struct.unpack(f"<{2 * n}h", w.readframes(n))
    return list(zip(s[0::2], s[1::2]))


def audio(fr):
    """The recording from its first sound on."""
    start = next((i for i, f in enumerate(fr) if f != (0, 0)), len(fr))
    return fr[start:]


def level_db(fr):
    """RMS of the left channel over 0.1 s to 0.9 s of the first song, in dB of full scale."""
    seg = [f[0] for f in audio(fr)[4410:39690]]
    return 20 * math.log10(math.sqrt(sum(x * x for x in seg) / len(seg)) / 32768)


def clipped(fr):
    return sum(1 for f in fr for x in f if x in FULL_SCALE)


def songs(fr, gap=64):
    """The recording cut at each silence of `gap` frames or more, the gaps between songs."""
    out, cur, zeros = [], [], 0
    for f in fr:
        if f == (0, 0):
            zeros += 1
            continue
        if zeros >= gap and cur:
            out.append(cur)
            cur = []
        elif cur:
            cur += [(0, 0)] * zeros
        zeros = 0
        cur.append(f)
    if cur:
        out.append(cur)
    return out


class Records:
    """Apple's 4G filter records and presets, read from the stock binary."""

    def __init__(self, stock):
        img = stock[STOCK_IMAGE_AT:]
        self.records = [struct.unpack_from("<10i", img, RECORDS + 40 * n) for n in range(55)]
        self.filters = [[n for n in (round(x) for x in struct.unpack_from("<10f", img, PRESET_FILTERS + 40 * i)[:5]) if n]
                        for i in range(22)]

    def biquads(self, preset):
        out = []
        for n in self.filters[PRESETS.index(preset)]:
            r = self.records[n]
            if any(r[:5]) and r[0] not in CODEC_RECORDS:
                out.append([x / (1 << 24) for x in r[:5]])
        return out

    def gain_db(self, preset, hz):
        """What the preset's software stages do to a tone at `hz`, at 44.1 kHz."""
        z = cmath.exp(-2j * math.pi * hz / 44100)
        return sum(20 * math.log10(abs((b0 + b1 * z + b2 * z * z) / (1 + a1 * z + a2 * z * z)))
                   for b0, b1, b2, a1, a2 in self.biquads(preset))

    def peak_db(self, preset):
        if not self.biquads(preset):
            return 0.0
        return max(self.gain_db(preset, hz) for hz in range(10, 22050, 5))


class EqInEmulator(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        for p in (STOCK, EMU, INSTALLER, TESTLIB):
            if not p.exists():
                raise unittest.SkipTest(f"{p} is missing; see test_e2e.py's docstring")
        WORK.mkdir(parents=True, exist_ok=True)
        run(sys.executable, HERE / "build.py", "--stock", STOCK, "--out", WORK / "core")
        stock_area = WORK / "stock-area.bin"
        stock_area.write_bytes(STOCK.read_bytes().ljust(AREA_BYTES, b"\0"))
        base = WORK / "base.bin"
        for p in (base, base.with_name(base.name + ".json")):
            p.unlink(missing_ok=True)
        run(INSTALLER, "backup", "--file", stock_area, "--out", base)
        area = WORK / "area.bin"
        run(INSTALLER, "build", "--stock", STOCK, "--base", base, "--patch", WORK / "core/rainbos-core.json",
            "--out", area)
        for hz in TONES:
            run(TESTLIB, "--tracks", 5, "--tone", hz, "--out", WORK / f"tone{hz}.img")
        cls.records = Records(STOCK.read_bytes())

        firmware = {"stock": STOCK, "core": area}
        jobs = [("stock", OFF, hz) for hz in TONES] + [("stock", RNB, 100)]
        jobs += [("core", row, hz) for row in range(len(PRESETS) + 1) for hz in TONES]

        def record(job):
            fw, row, hz = job
            name = f"{fw}-{row}-{hz}"
            out = WORK / name
            shutil.rmtree(out, ignore_errors=True)
            out.mkdir()
            (out / "script.txt").write_text(eq_script(row))
            r = subprocess.run([str(EMU), "--firmware", str(firmware[fw]), "--disk", str(WORK / f"tone{hz}.img"),
                                "--board", "0x50013", "--quiet", "--script", str(out / "script.txt"), "--out", str(out)],
                               capture_output=True, text=True)
            wav = out / "out.wav"
            if not wav.exists():
                raise AssertionError(f"{name} recorded nothing:\n{r.stdout}{r.stderr}")
            return job, frames(wav)

        with ThreadPoolExecutor(os.cpu_count()) as pool:
            cls.wav = dict(pool.map(record, jobs))

    def test_a_loud_track_clips_under_r_and_b_on_stock_and_not_with_the_core(self):
        self.assertGreater(clipped(self.wav["stock", RNB, 100]), 10_000)
        self.assertEqual(clipped(self.wav["core", RNB, 100]), 0)

    def test_with_eq_off_the_core_plays_what_stock_plays_and_the_end_stock_loses(self):
        # The core's other work moves where each song starts by a few ms, and its longer songs meet Apple's 500 ms
        # music tick at other times, so the gaps differ: compare song by song, as far as both recordings go. Stock
        # stops each WAV song one slot, 1,152 frames, short of its end; the core's WAV fix plays them.
        for hz in TONES:
            stock, core = songs(self.wav["stock", OFF, hz]), songs(self.wav["core", OFF, hz])
            both = min(len(stock), len(core))
            self.assertGreaterEqual(both, 3, hz)
            for i, (s, c) in enumerate(zip(stock[:both], core[:both])):
                last = i == len(stock) - 1 or i == len(core) - 1
                n = min(len(s), len(c)) if last else len(s)
                self.assertGreater(n, 0, (hz, i))
                self.assertTrue(c[:n] == s[:n], f"song {i + 1} of the {hz} Hz disk differs")
                if not last:
                    self.assertEqual(len(s), SONG_FRAMES - WAV_SLOT_FRAMES, (hz, i))
                    self.assertEqual(len(c), SONG_FRAMES, (hz, i))

    def test_the_records_reproduce_the_gains_0048_measured_on_stock(self):
        for name, gains in MEASURED_IN_0048.items():
            for hz, measured in zip(TONES, gains):
                self.assertAlmostEqual(self.records.gain_db(name, hz), measured, delta=0.02, msg=(name, hz))

    def test_every_preset_keeps_its_shape_lowered_by_its_peak_and_nothing_clips(self):
        for row, name in enumerate(PRESETS, 1):
            cut = max(self.records.peak_db(name), 0)
            gain = {hz: level_db(self.wav["core", row, hz]) - level_db(self.wav["stock", OFF, hz]) for hz in TONES}
            for hz in TONES:
                expected = self.records.gain_db(name, hz)
                self.assertEqual(clipped(self.wav["core", row, hz]), 0, (name, hz))
                # The shape: each tone against 1 kHz, as the records give it.
                self.assertAlmostEqual(gain[hz] - gain[1000], expected - self.records.gain_db(name, 1000),
                                       delta=0.05, msg=(name, hz))
                # The level: lowered by the software stages' peak and up to 0.2 dB more, or untouched without a boost.
                self.assertLessEqual(gain[hz], expected - cut + 0.02, (name, hz))
                self.assertGreaterEqual(gain[hz], expected - cut - (0.2 if cut else 0.02), (name, hz))


if __name__ == "__main__":
    unittest.main(verbosity=2)
