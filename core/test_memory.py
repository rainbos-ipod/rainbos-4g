#!/usr/bin/env python3
"""End-to-end check of ticket 0037 in rainbow-emu: the core tells flash from a hard disk and reports the cache.

    python3 core/test_memory.py

Apple's cache, filled by 0x31c9c just after the import, asks for 128 blocks of 256 KiB and takes all of the heap
but about 2 MiB (docs/research/heap-at-run-time.md in the installer repository). On a drive that reports itself
as flash the core makes it ask for 32, 8 MiB. Two large AAC files restarted the development player with that cache;
ticket 0057 found no firmware fault behind it in the emulator, and the song run below plays such a file. The report,
RainbOS/heap.txt, names the drive and the request after the power line, and every sample carries cache_blocks, the
blocks the cache got. The book, big and song runs and their tests check the smaller flash cache, and are skipped
if FLASH_RESIZE is turned off.

Builds the core and a firmware area as core/test_e2e.py does, then boots it in rainbow-emu six times at once:

- flash: 100 tracks on a drive reporting an iFlash adapter (--disk-kind flash), through the menus and three ticks.
- hdd: the same disk and inputs on the default drive, a Toshiba MK2004GAL.
- safe: flash, with Menu and Play held from reset for safe boot, which keeps Apple's request.
- book: flash, 10 tracks and testlib's 21 silent audiobooks. Plays the first of Music > Audiobooks, a 12-hour
  file, for over three minutes and reads the elapsed time off Now Playing twice.
- big: flash, 30,000 tracks with audio, then Shuffle Songs from the main menu. Stock 3.1.1 returns to the main
  menu there, out of heap.
- song: flash, one 12.7 MB AAC song of 6:35 at 256 kbit/s with moov after mdat, as the two files that restarted the
  player are laid out. Plays it, scrubs past the first 8 MiB and records what plays there. The song is noise and a
  440 Hz tone, encoded by macOS's afconvert, so the run is skipped where afconvert is missing.

Takes about four to five minutes, the length of the book run. Needs what core/test_e2e.py needs, found the same way by
core/paths.py. Everything it writes goes under build/memory.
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
FLASH_BLOCKS = 32
# The core asks for FLASH_BLOCKS on flash, as core.c's FLASH_RESIZE says.
FLASH_RESIZE = True
# Choose English, then run through the ticks at about 10, 20 and 30 s.
MENU = "wait 12s\npress select\nwait 1s\nscreenshot menu.png\nwait 20s\n"
# MENU with Menu and Play held from reset, the safe boot combination.
SAFE = "down menu\ndown play\nwait 2s\nup menu\nup play\n" + MENU
# Choose English, then Music; Audiobooks is Music's eighth row, after four positions of dead zone and five a row.
# Its list is sorted by name, so the first row is the 12-hour 22.05 kHz mono book; Select plays it.
BOOK_GAP_S = 150
BOOK = ("wait 12s\npress select\nwait 1s\npress select\nwait 1s\nturn 41\nwait 500ms\npress select\nwait 1500ms\n"
        "screenshot books.png\npress select\nwait 30s\nscreenshot np1.png\nprobe heap\n"
        f"wait {BOOK_GAP_S}s\nscreenshot np2.png\nprobe heap\n")
# The import of 30,000 tracks takes most of a minute, so wait for the cache to be filled (0x31ce0 frees the scratch
# allocation after it), then choose English and Shuffle Songs, the main menu's fourth row, as measure_heap.py does.
# Run on through a tick after the press.
BIG_TRACKS = 30_000
BIG = ("run-until 0x31ce0\nwait 5s\npress select\nwait 2s\nscreenshot menu.png\nturn 19\nwait 500ms\nlog Shuffle Songs\n"
       "press select\nwait 5s\nscreenshot shuffle.png\nwait 25s\n")
# Shuffle Songs plays the only song. Select on Now Playing opens the scrubber, and 260 positions take a 6:35 song
# from about 0:20 to past 4:30, beyond the 8 MiB the cache read at the start (4:22 at 256 kbit/s). Record the 10 s
# from 10 s after the scrub.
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
        disks = {"lib100": ("--tracks", 100, "--audio"), "books": ("--tracks", 10, "--audio", "--audiobooks"),
                 "lib30000": ("--tracks", BIG_TRACKS, "--audio")}
        for name, options in disks.items():
            run(TESTLIB, *options, *add, "--out", WORK / f"{name}.img")
        cls.song = None
        if FLASH_RESIZE and AFCONVERT:
            song = song_file(WORK)
            cls.song = song_image.build(WORK / "song.img", [song], TESTLIB)[0]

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

        cls.logs, cls.reports = {}, {}
        plan = [("flash", MENU, "flash", "lib100"), ("hdd", MENU, "hdd", "lib100"), ("safe", SAFE, "flash", "lib100")]
        if FLASH_RESIZE:
            plan += [("book", BOOK, "flash", "books"), ("big", BIG, "flash", "lib30000")]
        if cls.song:
            plan += [("song-run", SONG, "flash", "song")]
        runs = {name: start(name, script, kind, disk) for name, script, kind, disk in plan}
        for name, p in runs.items():
            output = p.communicate(timeout=900)[0]
            log = WORK / name / "run.log"
            cls.logs[name] = output + (log.read_text() if log.exists() else "")
            r = subprocess.run([str(TESTLIB), "cat", str(WORK / f"{name}.img"), "RainbOS/heap.txt"],
                               capture_output=True, text=True)
            cls.reports[name] = r.stdout if r.returncode == 0 else None
            (WORK / name / "heap.txt").write_text(r.stdout)
            # The disks are large; only the report is needed.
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

    def script_ms(self, name, line):
        """When the run reached a script line, in ms since reset, from run.log."""
        m = re.search(rf"\[\s*\d+ steps\s+([\d.]+) s\] {re.escape(line)}\n", self.logs[name])
        self.assertIsNotNone(m, self.logs[name])
        return float(m.group(1)) * 1000

    def test_flash_in_safe_boot_keeps_apples_cache(self):
        # Safe boot is the way back to Apple's cache if a player disagrees with the smaller one.
        report = self.report("safe")
        self.assertIn("safe boot: held", header(report))
        self.assertRegex(header(report), r'power: [^\n]*\ndisk: flash, model "iFlash SD", firmware "iFlash85"\n'
                                         r"cache request: 128 blocks, Apple's\n")
        s = samples(report)
        self.assertEqual([(x["event"], x.get("cache_blocks")) for x in s[:2]], [("boot", "0"), ("import", "0")], report)
        ticks = self.ticks("safe")
        self.assertGreaterEqual(len(ticks), 2, report)
        for tick in ticks:
            self.assertGreaterEqual(int(tick["cache_blocks"]), 90, report)
            self.assertLessEqual(int(tick["cache_blocks"]), 96, report)

    @unittest.skipUnless(FLASH_RESIZE, "FLASH_RESIZE is off")
    def test_flash_asks_for_32_blocks_and_leaves_most_of_the_heap_free(self):
        report = self.report("flash")
        self.assertRegex(header(report), r'power: [^\n]*\ndisk: flash, model "iFlash SD", firmware "iFlash85"\n'
                                         r"cache request: 32 blocks\n")
        s = samples(report)
        self.assertEqual([(x["event"], x.get("cache_blocks")) for x in s[:2]], [("boot", "0"), ("import", "0")], report)
        ticks = self.ticks("flash")
        self.assertGreaterEqual(len(ticks), 2, report)
        for tick in ticks:
            self.assertEqual(int(tick["cache_blocks"]), FLASH_BLOCKS, report)
            # Stock leaves 1.9 MB here. 27.2 MB at the parse driver, less 0.43 MB for the import, 8.4 MB for the
            # cache and 0.4 MB for the menus: the run left 18,405,660 at 10 s.
            self.assertGreaterEqual(int(tick["free"]), 17_500_000, report)

    def test_a_hard_disk_keeps_apples_cache(self):
        report = self.report("hdd")
        self.assertRegex(header(report), r'power: [^\n]*\ndisk: hard disk, model "TOSHIBA MK2004GAL", '
                                         r'firmware "JC102A"\ncache request: 128 blocks, Apple\'s\n')
        ticks = self.ticks("hdd")
        self.assertGreaterEqual(len(ticks), 2, report)
        for tick in ticks:
            # 95 blocks at 100 tracks in the research.
            self.assertGreaterEqual(int(tick["cache_blocks"]), 90, report)
            self.assertLessEqual(int(tick["cache_blocks"]), 96, report)
            self.assertLess(int(tick["free"]), 3_000_000, report)

    @unittest.skipUnless(FLASH_RESIZE, "FLASH_RESIZE is off")
    def test_an_audiobook_plays_for_minutes_on_flash_with_the_cache_at_32_blocks(self):
        report = self.report("book")
        self.assertIn("cache request: 32 blocks\n", header(report))
        for shot in ("np1.png", "np2.png"):
            self.assertEqual(title(self.screen("book", shot)), NOW_PLAYING_TITLE, shot)
        (t1, s1), (t2, s2) = (elapsed_seconds(self.screen("book", s)) for s in ("np1.png", "np2.png"))
        self.assertGreater(s1, 0, t1)
        # The screens are BOOK_GAP_S apart; Now Playing redraws its time once a second.
        self.assertLessEqual(abs(s2 - s1 - BOOK_GAP_S), 2, (t1, t2))
        played = self.script_ms("book", "screenshot books.png")
        before = [x for x in self.ticks("book") if int(x["ms"]) < played]
        self.assertTrue(before, report)
        self.assertEqual(int(before[-1]["cache_blocks"]), FLASH_BLOCKS, report)
        # While the book plays, Apple's open of the report fails, with -24 and then -13 at every tick, in stock
        # 3.1.1's file layer with the core before 0037 too, so no sample reaches the disk. Free heap, read by the
        # emulator, shows the cache staying small: 18.4 MB before the press, 18.1 MB while playing; a cache that
        # grew back to Apple's size would leave about 2 MB.
        heap = [int(v) for v in re.findall(r"probe heap 0x103ca088 = 0x[0-9a-f]+ \((\d+)\)", self.logs["book"])]
        self.assertEqual(len(heap), 2, self.logs["book"])
        for free in heap:
            self.assertGreater(free, 17_000_000, heap)
        self.assertLess(abs(heap[1] - heap[0]), 500_000, heap)

    @unittest.skipUnless(FLASH_RESIZE, "FLASH_RESIZE is off")
    def test_shuffle_songs_plays_30000_tracks_on_flash(self):
        report = self.report("big")
        self.assertIn("cache request: 32 blocks\n", header(report))
        self.assertNotEqual(title(self.screen("big", "menu.png")), NOW_PLAYING_TITLE)
        self.assertEqual(title(self.screen("big", "shuffle.png")), NOW_PLAYING_TITLE)
        pressed = self.script_ms("big", "Shuffle Songs")
        before = [x for x in self.ticks("big") if int(x["ms"]) < pressed]
        after = self.ticks("big", pressed + 2000)
        self.assertTrue(before and after, report)
        self.assertEqual(int(after[-1]["cache_blocks"]), FLASH_BLOCKS, report)
        # Shuffle Songs costs 305 KB and 73.5 bytes a track, 2.5 MB here; stock has only 2.1 MB to give it.
        self.assertGreater(int(before[-1]["free"]) - int(after[-1]["free"]), 1_500_000, report)
        self.assertGreater(int(after[-1]["free"]), 3_000_000, report)

    @unittest.skipUnless(FLASH_RESIZE and AFCONVERT, "needs the flash cache size and macOS's afconvert")
    def test_a_song_larger_than_the_cache_with_moov_last_plays_past_8_mib_on_flash(self):
        # Ticket 0057: the two AAC files that restarted the player with 32 blocks were over 8 MiB with moov at the
        # end, which the cache does not hold, so 3.1.1 reads the sample tables from the disk as it plays.
        self.assertGreater(self.song["size"], FLASH_BLOCKS * 256 * 1024)
        self.assertGreater(self.song["moov"], FLASH_BLOCKS * 256 * 1024)
        report = self.report("song-run")
        self.assertIn("cache request: 32 blocks\n", header(report))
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
        heap = [int(v) for v in re.findall(r"probe heap 0x103ca088 = 0x[0-9a-f]+ \((\d+)\)", self.logs["song-run"])]
        self.assertEqual(len(heap), 1, self.logs["song-run"])
        self.assertGreater(heap[0], 17_000_000, heap)


if __name__ == "__main__":
    unittest.main(verbosity=2)
