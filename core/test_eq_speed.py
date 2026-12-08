#!/usr/bin/env python3
"""The core's faster EQ filter in rainbow-emu: the same samples as Apple's, for fewer CPU instructions.

    python3 core/test_eq_speed.py

Builds the core, Custom EQ and five firmware areas from one core build, each through the installer's command line:

- fast: the whole core, whose EQ runs the core's filter passes from fast RAM;
- apple: the same patch without the fast EQ writes (build.FAST_EQ_OFFSETS), so Apple's EQ code runs;
- fallback: without the fast RAM writes only, so the core finds Apple's code where it wants its own, logs it, and
  runs its filter passes from SDRAM;
- fast-raw and apple-raw: fast and apple without the EQ pre-cut hook, so R & B clips and the clamp is exercised.

Each run chooses a row of Settings > EQ, plays the first song and records 3 s of the I2S output. The recordings of
each pair must be the same sample for sample, song by song. Then ticket 0048's audio-probe counts each core's
instructions over 5 s of a 12 s song for fast and apple under R & B, Bass Booster and a five-band Custom preset, and
the fast EQ must cost the CPU less by the margins below. Needs what test_e2e.py needs, rainbow-emu with `record`,
and research/0048-audio-path's probe built; the counting part is skipped without the probe. Writes under
build/eq-speed.
"""

import json
import os
import re
import shutil
import struct
import subprocess
import sys
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import build  # noqa: E402
from paths import EMU, EXTENSIONS, INSTALLER, REPO, STOCK, TESTLIB  # noqa: E402
from test_eq import AREA_BYTES, clipped, eq_script, frames, songs  # noqa: E402

WORK = REPO / "build/eq-speed"
PROBE = Path(os.environ.get("RAINBOW_AUDIO_PROBE",
                            REPO / "research/0048-audio-path/probe/target/release/audio-probe"))
CUSTOM_EQ = EXTENSIONS / "custom-eq"
PRECUT_HOOK = next(site for site, _, stub, _ in build.HOOKS if stub == "hook_eq_precut")
FAST_EQ = set(getattr(build, "FAST_EQ_OFFSETS", ()))
FAST_EQ_IRAM = set(getattr(build, "FAST_EQ_IRAM_OFFSETS", ()))

# Settings > EQ rows: 0 Off, 2 Bass Booster (EQ on, no software stage on the 4G), 4 Classical (one stage), 16 R & B
# (two stages). With Custom EQ installed its preset sorts between Classical and Dance, row 5.
OFF, BASS_BOOSTER, CLASSICAL, RNB, CUSTOM = 0, 2, 4, 16, 5
# Custom EQ's file, RainbOS\customeq.set: "RCE1", five gains in 3 dB steps from -4 (-12 dB) to +4, each stored
# plus 4 in four bits, and the complement. +3, -6, +9, -3 and +6 dB: five software stages.
CUSTOM_GAINS = (1, -2, 3, -1, 2)
CUSTOM_PACKED = sum((g + 4) << (4 * b) for b, g in enumerate(CUSTOM_GAINS))
CUSTOM_FILE = struct.pack("<3I", 0x31454352, CUSTOM_PACKED, CUSTOM_PACKED ^ 0xFFFFFFFF)
FALLBACK_LOG = "eq: fast RAM at 0x40000434 does not hold the core's filter passes; the EQ runs them from SDRAM"

# The least the fast EQ must save, in CPU instructions a second, at 44.1 kHz. Apple's EQ costs about 28 a frame to
# be on and 28 a frame a software stage (ticket 0048); the fast passes about 21 a stage and nothing to be on.
SAVING = {"rnb": 1.2e6, "bass": 1.0e6, "custom": 1.8e6}


def run(*cmd):
    r = subprocess.run([str(c) for c in cmd], capture_output=True, text=True)
    if r.returncode != 0:
        raise AssertionError(f"{' '.join(map(str, cmd))} failed:\n{r.stdout}{r.stderr}")
    return r.stdout


def make_area(name, patch, drop):
    p = dict(patch, writes=[w for w in patch["writes"] if int(w["offset"], 16) not in drop])
    path = WORK / f"{name}.json"
    path.write_text(json.dumps(p))
    area = WORK / f"{name}.bin"
    run(INSTALLER, "build", "--stock", STOCK, "--base", WORK / "base.bin", "--patch", path, "--out", area)
    return area


def probe_steps(row):
    """The probe's steps for eq_script's walk: Settings > EQ row `row`, then the first song, counted 5 s from 2 s."""
    steps = ["wait:10000", "press:select", "turn:14", "press:select", "turn:34", "press:select"]
    steps += ["turn:5"] * row + ["press:select", "press:menu", "press:menu", "turn:-20", "press:select", "turn:15",
                                 "press:select", "press:select", "wait:2000", "measure:5000:play"]
    return [a for s in steps for a in ("--do", s)]


class FastEqInEmulator(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        for p in (STOCK, EMU, INSTALLER, TESTLIB, EXTENSIONS):
            if not p.exists():
                raise unittest.SkipTest(f"{p} is missing; see test_e2e.py's docstring")
        WORK.mkdir(parents=True, exist_ok=True)
        run(sys.executable, HERE / "build.py", "--stock", STOCK, "--out", WORK / "core")
        run(sys.executable, HERE / "build_ext.py", "--stock", STOCK, "--out", WORK, CUSTOM_EQ)
        stock_area = WORK / "stock-area.bin"
        stock_area.write_bytes(STOCK.read_bytes().ljust(AREA_BYTES, b"\0"))
        for p in (WORK / "base.bin", WORK / "base.bin.json"):
            p.unlink(missing_ok=True)
        run(INSTALLER, "backup", "--file", stock_area, "--out", WORK / "base.bin")
        patch = json.loads((WORK / "core/rainbos-core.json").read_text())
        cls.areas = {
            "fast": make_area("fast", patch, set()),
            "apple": make_area("apple", patch, FAST_EQ),
            "fallback": make_area("fallback", patch, FAST_EQ_IRAM),
            "fast-raw": make_area("fast-raw", patch, {PRECUT_HOOK}),
            "apple-raw": make_area("apple-raw", patch, FAST_EQ | {PRECUT_HOOK}),
        }
        (WORK / "customeq.set").write_bytes(CUSTOM_FILE)
        rbx = f"RainbOS/ext/custom-eq.rbx={WORK / 'custom-eq.rbx'}"
        setting = f"RainbOS/customeq.set={WORK / 'customeq.set'}"
        # Any file in RainbOS gives the core the folder its load.txt goes in; Custom EQ's file is inert without it.
        run(TESTLIB, "--tracks", 5, "--tone", 100, "--add", setting, "--out", WORK / "tone100.img")
        run(TESTLIB, "--tracks", 5, "--tone", 1000, "--add", rbx, "--add", setting, "--out", WORK / "custom.img")

        jobs = [(fw, row, "tone100.img") for fw in ("fast", "apple") for row in (OFF, BASS_BOOSTER, CLASSICAL, RNB)]
        jobs += [("fallback", RNB, "tone100.img"), ("fast-raw", RNB, "tone100.img"), ("apple-raw", RNB, "tone100.img")]
        jobs += [(fw, CUSTOM, "custom.img") for fw in ("fast", "apple")]

        def record(job):
            fw, row, disk = job
            out = WORK / f"{fw}-{row}-{disk[:-4]}"
            shutil.rmtree(out, ignore_errors=True)
            out.mkdir()
            (out / "script.txt").write_text(eq_script(row))
            saved = out / "disk.img"
            r = subprocess.run([str(EMU), "--firmware", str(cls.areas[fw]), "--disk", str(WORK / disk), "--board",
                                "0x50013", "--quiet", "--script", str(out / "script.txt"), "--out", str(out),
                                "--save-disk", str(saved)], capture_output=True, text=True)
            if not (out / "out.wav").exists():
                raise AssertionError(f"{out.name} recorded nothing:\n{r.stdout}{r.stderr}")
            log = subprocess.run([str(TESTLIB), "cat", str(saved), "RainbOS/load.txt"], capture_output=True, text=True)
            saved.unlink()
            return job, (frames(out / "out.wav"), log.stdout)

        with ThreadPoolExecutor(os.cpu_count()) as pool:
            cls.runs = dict(pool.map(record, jobs))

    def assert_same(self, a, b, what):
        """The two recordings play the same songs sample for sample, as far as both go."""
        sa, sb = songs(self.runs[a][0]), songs(self.runs[b][0])
        self.assertGreaterEqual(min(len(sa), len(sb)), 2, what)
        for i, (x, y) in enumerate(zip(sa[:2], sb[:2])):
            n = min(len(x), len(y)) if i == 1 else len(x)
            self.assertEqual(len(x[:n]), n, what)
            self.assertTrue(x[:n] == y[:n], f"{what}: song {i + 1} differs")

    def test_every_eq_setting_plays_the_same_samples_as_apples_eq(self):
        for row in (OFF, BASS_BOOSTER, CLASSICAL, RNB):
            self.assert_same(("fast", row, "tone100.img"), ("apple", row, "tone100.img"), f"row {row}")

    def test_five_custom_bands_play_the_same_samples_as_apples_eq(self):
        self.assert_same(("fast", CUSTOM, "custom.img"), ("apple", CUSTOM, "custom.img"), "Custom")
        self.assertIn("custom-eq", self.runs["fast", CUSTOM, "custom.img"][1])

    def test_clipping_is_clamped_exactly_as_apple_clamps_it(self):
        fast, apple = ("fast-raw", RNB, "tone100.img"), ("apple-raw", RNB, "tone100.img")
        self.assertGreater(clipped(self.runs[fast][0]), 10_000)
        self.assert_same(fast, apple, "R & B without the pre-cut")

    def test_without_its_fast_ram_code_the_core_logs_it_and_filters_from_sdram(self):
        self.assertIn(FALLBACK_LOG, self.runs["fallback", RNB, "tone100.img"][1])
        self.assertNotIn(FALLBACK_LOG, self.runs["fast", RNB, "tone100.img"][1])
        self.assert_same(("fallback", RNB, "tone100.img"), ("apple", RNB, "tone100.img"), "fallback")


class FastEqCost(unittest.TestCase):
    """CPU instructions a second with the fast EQ and with Apple's, counted by ticket 0048's probe."""

    @classmethod
    def setUpClass(cls):
        if not PROBE.exists():
            raise unittest.SkipTest("needs ticket 0048's audio-probe (cd research/0048-audio-path/probe && "
                                    "cargo build --release)")
        if not hasattr(FastEqInEmulator, "areas"):
            FastEqInEmulator.setUpClass()
        areas = FastEqInEmulator.areas
        rbx = f"RainbOS/ext/custom-eq.rbx={WORK / 'custom-eq.rbx'}"
        setting = f"RainbOS/customeq.set={WORK / 'customeq.set'}"
        run(TESTLIB, "--tracks", 3, "--tone", 1000, "--seconds", 12, "--add", rbx, "--add", setting,
            "--out", WORK / "long.img")
        jobs = [(fw, name, row) for fw in ("fast", "apple")
                for name, row in (("rnb", RNB + 1), ("bass", BASS_BOOSTER), ("custom", CUSTOM))]
        # With Custom EQ installed every row after Classical moves down one: R & B is row 17 on this disk.

        def measure(job):
            fw, name, row = job
            out = WORK / f"measure-{fw}-{name}"
            shutil.rmtree(out, ignore_errors=True)
            run(PROBE, "run", "--firmware", areas[fw], "--disk", WORK / "long.img", "--out", out, *probe_steps(row))
            text = (out / "play.busy.txt").read_text()
            frames_played = int(re.search(r"i2s_frames (\d+)", text).group(1))
            cpu = int(re.search(r"Cpu instructions (\d+)", text).group(1))
            return job, (cpu / 5, frames_played)

        with ThreadPoolExecutor(os.cpu_count()) as pool:
            cls.cost = dict(pool.map(measure, jobs))
        for (fw, name, _), (ips, n) in sorted(cls.cost.items()):
            print(f"{fw:5} {name:6} {ips / 1e6:6.2f} M instructions/s, {n} frames", file=sys.stderr)

    def test_the_output_plays_every_frame(self):
        for job, (_, n) in self.cost.items():
            self.assertEqual(n, 5 * 44100, job)

    def test_the_fast_eq_costs_the_cpu_less(self):
        for name, row in (("rnb", RNB + 1), ("bass", BASS_BOOSTER), ("custom", CUSTOM)):
            saved = self.cost["apple", name, row][0] - self.cost["fast", name, row][0]
            self.assertGreater(saved, SAVING[name], name)


if __name__ == "__main__":
    unittest.main(verbosity=2)
