#!/usr/bin/env python3
"""End-to-end check in rainbow-emu of the read-ahead cache's size: Apple's in the core, 32 blocks with flash-cache.

    python3 core/test_memory.py

Apple's cache, filled by 0x31c9c just after the import, asks for 128 blocks of 256 KiB and takes all of the heap
but about 2 MiB (docs/research/heap-at-run-time.md in the installer repository). The core names the drive in its
report, RainbOS/heap.txt, after the power line, and every sample carries cache_blocks, the blocks the cache got. The
core does not change the cache's size on any disk. The flash-cache extension (installer ticket 0131) makes a flash
disk ask for 32 blocks, 8 MiB, and leaves a hard disk's request alone; safe boot loads no extension, so it keeps
Apple's. The audiobook and 30,000-track runs ticket 0037 had for the smaller cache are in rainbos-4g commit 0cd1000.

Builds the core, flash-cache and a firmware area as core/test_e2e.py does, then boots it in rainbow-emu six times
at once, on 100 tracks but for the song:

- flash, hdd: the core alone, on a drive reporting an iFlash adapter (--disk-kind flash) and on the default drive,
  a Toshiba MK2004GAL, through the menus and three ticks.
- ext-flash, ext-hdd: the same with flash-cache.rbx in RainbOS/ext.
- ext-safe: ext-flash with Menu and Play held from reset for safe boot.
- song: flash-cache on flash, and one 12.7 MB AAC song of 6:35 at 256 kbit/s with moov after mdat, as the two files
  that restarted the player in ticket 0057 are laid out. Plays it, scrubs past the first 8 MiB and records what
  plays there. The song is noise and a 440 Hz tone, encoded by macOS's afconvert, so the run is skipped where
  afconvert is missing.

Takes about two minutes. Needs what core/test_e2e.py needs, found the same way by core/paths.py. Everything it
writes goes under build/memory.
"""

import array
import hashlib
import math
import re
import shutil
import subprocess
import sys
import unittest
import wave
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from paths import EMU, INSTALLER, REPO, STOCK, TESTLIB  # noqa: E402
from test_e2e import AREA_BYTES, png_pixels, run, samples  # noqa: E402

WORK = REPO / "build/memory"
EXTENSION = REPO / "extensions/flash-cache"
FLASH_BLOCKS = 32
# Choose English, then run through the ticks at about 10, 20 and 30 s.
MENU = "wait 12s\npress select\nwait 1s\nscreenshot menu.png\nwait 20s\n"
# MENU with Menu and Play held from reset, the safe boot combination.
SAFE = "down menu\ndown play\nwait 2s\nup menu\nup play\n" + MENU
# Shuffle Songs plays the only song. Select on Now Playing opens the scrubber, and 260 positions take a 6:35 song
# from about 0:20 to past 4:30, beyond the 8 MiB a 32-block cache reads at the start (4:22 at 256 kbit/s). Record
# the 10 s from 10 s after the scrub.
SONG = ("wait 12s\npress select\nwait 1s\nturn 19\nwait 500ms\npress select\nwait 20s\nscreenshot np1.png\n"
        "press select\nwait 300ms\nturn 260\nwait 10s\nscreenshot np2.png\nrecord after.wav\nwait 10s\n"
        "record-stop\nscreenshot np3.png\nprobe heap\n")
SONG_SECONDS = 395
AFCONVERT = shutil.which("afconvert")
sys.path.insert(0, str(REPO / "research/0057-flash-cache"))
import song_image  # noqa: E402


def song_file(work):
    """A 256 kbit/s AAC song of SONG_SECONDS with moov after mdat: one second of a 440 Hz tone and noise from a
    fixed seed, repeated, encoded by afconvert, which writes moov first."""
    second = array.array("h")
    x = 1
    for i in range(44_100):
        x = (x * 1103515245 + 12345) & 0x7FFFFFFF
        v = int(6000 * math.sin(i * 2 * math.pi * 440 / 44_100)) + ((x >> 16) & 0x1FFF) - 4096
        second.extend((v, v))
    wav, m4a, song = work / "song.wav", work / "song-moov-first.m4a", work / "song.m4a"
    with wave.open(str(wav), "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(44_100)
        w.writeframes(second.tobytes() * SONG_SECONDS)
    run(AFCONVERT, "-f", "m4af", "-d", "aac", "-b", "256000", "-s", "0", wav, m4a)
    song.write_bytes(song_image.moov_last(m4a.read_bytes()))
    wav.unlink()
    m4a.unlink()
    return song


def peak(path):
    with wave.open(str(path)) as w:
        a = array.array("h", w.readframes(w.getnframes()))
    return max(abs(v) for v in a) if a else 0


# The title bar's text, rows 4 to 17 and columns 30 to 130, reading "Now Playing": the SHA-256 of its pixels, from
# a screenshot checked by eye.
TITLE_ROWS, TITLE_COLUMNS = range(4, 18), slice(30, 130)
NOW_PLAYING_TITLE = "b70c1516d5395053ec6e1f1b5539a4a06d3a86470fb63acf775300ea8b6a1cb5"
# Now Playing's elapsed time, pixel rows 115 to 123 and columns 0 to 79, in glyphs read off screenshots taken a second
# apart. Each glyph is its columns from left to right, each column its pixels from top to bottom.
ELAPSED_ROWS, ELAPSED_COLUMNS = range(115, 124), range(0, 80)
GLYPHS = {
    ".#######.|#########|#.......#|#.......#|#########|.#######.": "0",
    ".#.......|.#.......|#########|#########": "1",
    ".#.....##|#.....###|#....##.#|#...##..#|#####...#|.###....#": "2",
    "#......#.|#..#....#|#.##....#|####....#|##.######|#...####.": "3",
    "....##...|...#.#...|..#..#...|.#...#...|#########|#########|.....#...": "4",
    "####...#.|####....#|#..#....#|#..#....#|#..######|#...####.": "5",
    "..######.|.########|##.#....#|#..#....#|#..######|....####.": "6",
    "#........|#........|#....####|#...#####|#####....|####.....": "7",
    ".###.###.|#########|#...#...#|#...#...#|#########|.###.###.": "8",
    ".####....|######..#|#....#..#|#....#.##|########.|.######..": "9",
    "..##...##|..##...##": ":",
}


def title(png):
    """The SHA-256 of the title bar's text."""
    pixels = png_pixels(png)
    return hashlib.sha256(b"".join(pixels[y][TITLE_COLUMNS] for y in TITLE_ROWS)).hexdigest()


def elapsed_seconds(png):
    """Now Playing's elapsed time in seconds, read glyph by glyph; fails on a glyph it does not know."""
    pixels = png_pixels(png)
    text, glyph = "", []
    for x in list(ELAPSED_COLUMNS) + [None]:
        column = None if x is None else "".join("#" if pixels[y][x] < 128 else "." for y in ELAPSED_ROWS)
        if column and "#" in column:
            glyph.append(column)
        elif glyph:
            text += GLYPHS["|".join(glyph)]
            glyph = []
    seconds = 0
    for part in text.split(":"):
        seconds = seconds * 60 + int(part)
    return text, seconds


FLASH = r'flash, model "iFlash SD", firmware "iFlash85"'
HARD_DISK = r'hard disk, model "TOSHIBA MK2004GAL", firmware "JC102A"'


def header(report):
    return report.split("event=", 1)[0]


class MemoryInEmulator(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        for p in (STOCK, EMU, INSTALLER, TESTLIB):
            if not p.exists():
                raise unittest.SkipTest(f"{p} is missing; see core/test_e2e.py")
        WORK.mkdir(parents=True, exist_ok=True)
        run(sys.executable, HERE / "build.py", "--stock", STOCK, "--out", WORK / "core")
        run(sys.executable, HERE / "build_ext.py", "--stock", STOCK, "--out", WORK, EXTENSION)
        stock_area = WORK / "stock-area.bin"
        stock_area.write_bytes(STOCK.read_bytes().ljust(AREA_BYTES, b"\0"))
        base = WORK / "base.bin"
        for p in (base, base.with_name(base.name + ".json")):
            p.unlink(missing_ok=True)
        run(INSTALLER, "backup", "--file", stock_area, "--out", base)
        area = WORK / "area.bin"
        run(INSTALLER, "build", "--stock", STOCK, "--base", base, "--patch", WORK / "core/rainbos-core.json",
            "--out", area)

        # The core writes its report only into an existing RainbOS folder.
        hello = WORK / "hello.txt"
        hello.write_bytes(b"hello, player\n")
        add = ("--add", f"RainbOS/hello.txt={hello}")
        ext = ("--add", f"RainbOS/ext/flash-cache.rbx={WORK / 'flash-cache.rbx'}")
        disks = {"lib100": ("--tracks", 100, "--audio", *add), "lib100-ext": ("--tracks", 100, "--audio", *add, *ext)}
        for name, options in disks.items():
            run(TESTLIB, *options, "--out", WORK / f"{name}.img")
        cls.song = None
        if AFCONVERT:
            song = song_file(WORK)
            cls.song = song_image.build(WORK / "song.img", [song], TESTLIB, extra=ext)[0]

        def start(name, script, kind, disk):
            (WORK / f"{name}.txt").write_text(script)
            out = WORK / name
            shutil.rmtree(out, ignore_errors=True)
            (WORK / f"{name}.img").unlink(missing_ok=True)
            out.mkdir()
            return subprocess.Popen(
                [str(EMU), "--firmware", str(area), "--disk", str(WORK / f"{disk}.img"), "--board", "0x50013",
                 "--quiet", "--power", "battery", "--disk-kind", kind, "--script", str(WORK / f"{name}.txt"),
                 "--out", str(out), "--save-disk", str(WORK / f"{name}.img")],
                stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)

        cls.logs, cls.reports, cls.loads = {}, {}, {}
        plan = [("flash", MENU, "flash", "lib100"), ("hdd", MENU, "hdd", "lib100"),
                ("ext-flash", MENU, "flash", "lib100-ext"), ("ext-hdd", MENU, "hdd", "lib100-ext"),
                ("ext-safe", SAFE, "flash", "lib100-ext")]
        if cls.song:
            plan += [("song-run", SONG, "flash", "song")]
        runs = {name: start(name, script, kind, disk) for name, script, kind, disk in plan}
        for name, p in runs.items():
            output = p.communicate(timeout=900)[0]
            log = WORK / name / "run.log"
            cls.logs[name] = output + (log.read_text() if log.exists() else "")
            for path, into in (("RainbOS/heap.txt", cls.reports), ("RainbOS/load.txt", cls.loads)):
                r = subprocess.run([str(TESTLIB), "cat", str(WORK / f"{name}.img"), path],
                                   capture_output=True, text=True)
                into[name] = r.stdout if r.returncode == 0 else None
                (WORK / name / Path(path).name).write_text(r.stdout)
            # The disks are large; only the report and the load log are needed.
            (WORK / f"{name}.img").unlink(missing_ok=True)
        # testlib writes sparse images, and the song's disk is not.
        (WORK / "song.img").unlink(missing_ok=True)

    def report(self, name):
        r = self.reports[name]
        self.assertIsNotNone(r, f"no RainbOS/heap.txt on the {name} disk\n{self.logs[name]}")
        self.assertIn("end of script", self.logs[name], name)
        return r

    def ticks(self, name, after_ms=0):
        return [x for x in samples(self.report(name)) if x["event"] == "tick" and int(x["ms"]) > after_ms]

    def screen(self, name, shot):
        return (WORK / name / shot).read_bytes()

    def assert_apples_cache(self, name, disk):
        report = self.report(name)
        self.assertRegex(header(report), r"power: [^\n]*\ndisk: " + disk + r"\n")
        self.assertNotIn("cache request", report)
        s = samples(report)
        self.assertEqual([(x["event"], x.get("cache_blocks")) for x in s[:2]], [("boot", "0"), ("import", "0")], report)
        ticks = self.ticks(name)
        self.assertGreaterEqual(len(ticks), 2, report)
        for tick in ticks:
            # 95 blocks at 100 tracks in the research.
            self.assertGreaterEqual(int(tick["cache_blocks"]), 90, report)
            self.assertLessEqual(int(tick["cache_blocks"]), 96, report)
            self.assertLess(int(tick["free"]), 3_000_000, report)
        return report

    def assert_small_cache(self, name):
        ticks = self.ticks(name)
        self.assertGreaterEqual(len(ticks), 2, self.report(name))
        for tick in ticks:
            self.assertEqual(int(tick["cache_blocks"]), FLASH_BLOCKS, self.report(name))
            # Stock leaves 1.9 MB here. 27.2 MB at the parse driver, less 0.43 MB for the import, 8.4 MB for the
            # cache and 0.4 MB for the menus: ticket 0037's run left 18,405,660 at 10 s.
            self.assertGreaterEqual(int(tick["free"]), 17_500_000, self.report(name))

    def test_the_core_keeps_apples_cache_on_flash(self):
        self.assert_apples_cache("flash", FLASH)

    def test_the_core_keeps_apples_cache_on_a_hard_disk(self):
        self.assert_apples_cache("hdd", HARD_DISK)

    def test_flash_cache_gives_flash_32_blocks_and_most_of_the_heap(self):
        report = self.report("ext-flash")
        self.assertRegex(header(report), r"power: [^\n]*\ndisk: " + FLASH + r"\n")
        self.assertIn("flash-cache: flash asks for 32 read-ahead blocks\n", self.loads["ext-flash"])
        s = samples(report)
        self.assertEqual([(x["event"], x.get("cache_blocks")) for x in s[:2]], [("boot", "0"), ("import", "0")], report)
        self.assert_small_cache("ext-flash")

    def test_flash_cache_leaves_a_hard_disk_alone(self):
        self.assert_apples_cache("ext-hdd", HARD_DISK)
        self.assertIn("flash-cache: a hard disk keeps Apple's 128 blocks\n", self.loads["ext-hdd"])

    def test_safe_boot_keeps_apples_cache_with_flash_cache_installed(self):
        report = self.assert_apples_cache("ext-safe", FLASH)
        self.assertIn("safe boot: held", header(report))
        self.assertNotIn("flash-cache:", self.loads["ext-safe"] or "")

    @unittest.skipUnless(AFCONVERT, "needs macOS's afconvert")
    def test_a_song_larger_than_the_cache_with_moov_last_plays_past_8_mib_with_flash_cache(self):
        # Ticket 0057: the two AAC files that restarted the player with 32 blocks were over 8 MiB with moov at the
        # end, which the cache does not hold, so 3.1.1 reads the sample tables from the disk as it plays.
        self.assertGreater(self.song["size"], FLASH_BLOCKS * 256 * 1024)
        self.assertGreater(self.song["moov"], FLASH_BLOCKS * 256 * 1024)
        self.report("song-run")
        self.assertIn("flash-cache: flash asks for 32 read-ahead blocks\n", self.loads["song-run"])
        shots = ("np1.png", "np2.png", "np3.png")
        for shot in shots:
            self.assertEqual(title(self.screen("song-run", shot)), NOW_PLAYING_TITLE, shot)
        (t1, s1), (t2, s2), (t3, s3) = (elapsed_seconds(self.screen("song-run", s)) for s in shots)
        self.assertGreater(s1, 10, t1)
        # Past the 8 MiB read at the start, then playing on: the screens are 10 s apart.
        self.assertGreater(s2, 8 * 1024 * 1024 * 8 // 256_000, t2)
        self.assertLessEqual(abs(s3 - s2 - 10), 2, (t2, t3))
        # What played there is the song, not silence: its tone and noise peak near 10,000.
        self.assertGreater(peak(WORK / "song-run" / "after.wav"), 5000)
        # Free heap, read by the emulator, shows the cache stayed small while the song played.
        heap = [int(v) for v in re.findall(r"probe heap 0x103ca088 = 0x[0-9a-f]+ \((\d+)\)", self.logs["song-run"])]
        self.assertEqual(len(heap), 1, self.logs["song-run"])
        self.assertGreater(heap[0], 17_000_000, heap)


if __name__ == "__main__":
    unittest.main(verbosity=2)
