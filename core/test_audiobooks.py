#!/usr/bin/env python3
"""The long audiobook fixes in rainbow-emu (ticket 0071).

    python3 core/test_audiobooks.py

Builds the core, builds a firmware area with it through the installer's command line, and builds testlib's long
audiobook set with the scripts in research/0052-audiobooks: database bookmarks, and books with a QuickTime chapter
track. Each run opens Music > Audiobooks, starts a book, presses what it needs and saves Now Playing; the test
reads the elapsed and remaining time off the screen. Some runs boot stock 3.1.1 too, to show what the fix changes.
Two runs save their disk after a book and a song, and the next boots check the book resumes from Play Counts.
Two runs switch from one book to another and back (ticket 0087).
Needs what test_e2e.py needs. Runs in parallel, one per processor. Everything it writes goes under build/audiobooks.
"""

import hashlib
import os
import re
import shutil
import subprocess
import sys
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from paths import EMU, INSTALLER, REPO, STOCK, TESTLIB  # noqa: E402
from test_e2e import png_pixels  # noqa: E402

WORK = REPO / "build/audiobooks"
RESEARCH = REPO / "research/0052-audiobooks"
AREA_BYTES = 80_262 * 512

# Now Playing's time row, rows 112 to 126: the elapsed time on the left, the remaining time on the right. Each glyph
# is told by the SHA-256 of its columns, recorded from screens checked by eye; only the hashes are kept.
TIME_ROWS = range(112, 127)
TIME_SPLIT_X = 84
GLYPHS = {
    "9c27a7150d36": "0", "9875a3a4ff7c": "1", "8537512d0c52": "2", "bec8692007e4": "3", "eb205f5ddd1e": "4",
    "3f5ebc62c766": "5", "b0dd930f99f2": "6", "54a923930cfa": "7", "5e65bc0b9b3d": "8", "e1644e3fbe26": "9",
    "131ba700c506": ":", "08a56ca6a166": "-",
}

# The Audiobooks list in title order, as testlib's manifest gives it: each book's length in ms and mdhd version.
BOOKS = [
    ("12 h 22.05 kHz mono", 43_200_029), ("12 h 22.05 kHz stereo", 43_200_029),
    ("12 h 44.1 kHz mono", 43_200_005), ("12 h 44.1 kHz stereo", 43_200_005),
    ("14 h 22.05 kHz mono", 50_400_026), ("14 h 22.05 kHz stereo", 50_400_026),
    ("14 h 44.1 kHz mono", 50_400_002), ("14 h 44.1 kHz stereo", 50_400_002),
    ("26 h 22.05 kHz mono", 93_600_008), ("26 h 22.05 kHz stereo", 93_600_008),
    ("26 h 44.1 kHz mono", 93_600_008), ("26 h 44.1 kHz stereo", 93_600_008),
    ("28 h 22.05 kHz mono", 100_800_005), ("28 h 22.05 kHz stereo", 100_800_005),
    ("28 h 44.1 kHz mono, mdhd v1", 100_800_005), ("28 h 44.1 kHz stereo, mdhd v1", 100_800_005),
    ("4 h 22.05 kHz mono", 14_400_040), ("4 h 22.05 kHz stereo", 14_400_040),
    ("4 h 44.1 kHz mono", 14_400_017), ("4 h 44.1 kHz stereo", 14_400_017),
    ("4 h 44.1 kHz stereo, mdhd v1", 14_400_017),
]
VERSION_1 = (14, 15, 20)
SHORT = (16, 17, 18, 19)
# Music > Songs, past the 21 books to the first song, which is 1 s long like the 9 after it.
SONGS = ("wait 10s\npress select\nwait 1s\npress select\nwait 1s\nturn 4\n" + "turn 5\nwait 100ms\n" * 3
         + "press select\nwait 1s\n" + "turn 5\nwait 100ms\n" * 21
         + "press select\nwait 2s\nscreenshot a.png\nwait 3s\nscreenshot b.png\n")
LONGEST = 14
# Resumed a minute before the end, stock stops these books early, the minute's last 13 to 35 s, and does not start
# the 26 h and 28 h 44.1 kHz stereo books at all (ticket 0071, amended): reads that reach the end of the file.
LAST_BLOCK = (1, 5, 6, 11, 14, 15, 17, 19, 20)
# The chapter books: image, chapters, the chapter track's timescale and the database bookmark in ms. The book takes
# index 16 of the list.
CHAPTER_BOOKS = [("chap20", 20, 1000, 7_100_000), ("chap20t", 20, 44100, 7_100_000),
                 ("chap20e", 20, 1000, 13_700_000), ("chap200", 200, 1000, 9_000_000),
                 ("chap200e", 200, 1000, 14_300_000)]
CHAPTER_BOOK = 16
# Three seconds into a resume, Select starts a scrub and 40 wheel positions move it about 36 s on.
SCRUB = "wait 3s\npress select\nturn 40\nscreenshot scrubbed.png\nwait 4s\nscreenshot after.png\n"
# Play Counts. Apple writes iPod_Control\iTunes\Play Counts, with each book's bookmark, when the disk spins down
# after a play press has read it, about 3 s after the press, if a count or bookmark changed. So: play 20 s of a book,
# start the first song, and wait 6 s; that disk is the next boot's. Then the next boot either resumes the book, or
# plays the ten songs to their end first, which returns to the main menu, and then resumes it.
PLAY_COUNTS = "iPod_Control/iTunes/Play Counts"
BOOKMARKED = 16
TO_MUSIC = "turn -40\nwait 300ms\npress select\nwait 1s\nturn -40\nwait 300ms\nturn 4\n"
TO_SONGS = TO_MUSIC + "turn 5\nwait 100ms\n" * 3 + "press select\nwait 1s\n"
TO_FIRST_SONG = TO_SONGS + "turn 5\nwait 100ms\n" * 21
TO_BOOK = (TO_MUSIC + "turn 5\nwait 100ms\n" * 7
           + "press select\nwait 1s\n" + "turn 5\nwait 100ms\n" * BOOKMARKED)
BOOK_THEN_SONG = ("wait 20s\n" + "press menu\nwait 1s\n" * 3 + TO_FIRST_SONG
                  + "press select\nwait 6s\nscreenshot song.png\n")
# A disk Apple wrote Preferences on boots to the main menu: the English press's time, with no press.
SAVED_BOOT = ("wait 10s\npress select\nwait 1s\n", "wait 10s\nwait 1100ms\n")
SONGS_THEN_BOOK = (TO_FIRST_SONG + "press select\nwait 12s\nscreenshot songs.png\n" + TO_BOOK
                   + "press select\nwait 3s\nscreenshot a.png\n")
# Book A, then book B, then A and B again, each started from the Audiobooks list: A is the 4 h 22.05 kHz mono book
# at index 16, B the 28 h 22.05 kHz mono book four rows up. A plays 20 s and B 10 s; each start is read 3 s after
# Select. The wheel's first turn after a press loses four positions.
SWITCH_A, SWITCH_B = 16, 12
UP_TO_B = "press menu\nwait 1s\nturn -4\nwait 100ms\n" + "turn -5\nwait 100ms\n" * 4 + "press select\nwait 3s\n"
DOWN_TO_A = "press menu\nwait 1s\nturn 4\nwait 100ms\n" + "turn 5\nwait 100ms\n" * 4 + "press select\nwait 3s\n"
SWITCH = ("wait 20s\nscreenshot a1.png\n" + UP_TO_B + "screenshot b0.png\nwait 10s\nscreenshot b1.png\n"
          + DOWN_TO_A + "screenshot a2.png\n" + UP_TO_B + "screenshot b2.png\n")
# Play 5 s, go back to the Audiobooks list, where the book is still chosen, and start it again; three times. Each
# start is read after 1 s.
REOPEN = "wait 5s\nscreenshot a1.png\n" + "".join(
    f"press menu\nwait 1s\npress select\nwait 1s\nscreenshot {n}0.png\nwait 4s\nscreenshot {n}1.png\n" for n in "bcd")


def run(*cmd):
    r = subprocess.run([str(c) for c in cmd], capture_output=True, text=True)
    if r.returncode != 0:
        raise AssertionError(f"{' '.join(map(str, cmd))} failed:\n{r.stdout}{r.stderr}")
    return r.stdout


def clone(src, dst):
    """A copy of a disk image, as an APFS clone where the file system has them."""
    dst.unlink(missing_ok=True)
    if subprocess.run(["cp", "-c", str(src), str(dst)], capture_output=True).returncode != 0:
        shutil.copyfile(src, dst)


def open_book(index):
    """Choose English, then Music > Audiobooks, and go down to the book at `index`; Select starts it."""
    return ("wait 10s\npress select\nwait 1s\npress select\nwait 1s\nturn 4\n" + "turn 5\nwait 100ms\n" * 7
            + "press select\nwait 1s\n" + "turn 5\nwait 100ms\n" * index)


def play_counts(image):
    """Each track's (play count, bookmark in ms) from a disk's Play Counts file, in database order, or None without
    the file."""
    r = subprocess.run([str(TESTLIB), "cat", str(image), PLAY_COUNTS], capture_output=True)
    if r.returncode != 0:
        return None
    data = r.stdout
    header, entry, count = (int.from_bytes(data[i:i + 4], "little") for i in (4, 8, 12))
    out = []
    for i in range(count):
        e = data[header + i * entry:header + (i + 1) * entry]
        out.append((int.from_bytes(e[0:4], "little"), int.from_bytes(e[8:12], "little")))
    return out


def screen(png):
    """The SHA-256 of the screen's 128 rows."""
    pixels = png_pixels(png.read_bytes())
    return hashlib.sha256(b"".join(pixels[:128])).hexdigest()


def seconds(text):
    if not re.fullmatch(r"-?\d+(:\d\d)+", text):
        return None
    sign = -1 if text.startswith("-") else 1
    total = 0
    for part in text.lstrip("-").split(":"):
        total = total * 60 + int(part)
    return sign * total


def now_playing_times(png):
    """Now Playing's elapsed and remaining time in seconds, read off a screenshot, or None where the screen shows
    no time there."""
    pixels = png_pixels(png.read_bytes())
    cols = ["".join("1" if pixels[y][x] < 128 else "0" for y in TIME_ROWS) for x in range(len(pixels[0]))]
    left, right, cur, start = "", "", [], 0
    for x, col in enumerate(cols + ["0" * len(TIME_ROWS)]):
        if "1" in col:
            if not cur:
                start = x
            cur.append(col)
        elif cur:
            ch = GLYPHS.get(hashlib.sha256("/".join(cur).encode()).hexdigest()[:12], "?")
            if start < TIME_SPLIT_X:
                left += ch
            else:
                right += ch
            cur = []
    return seconds(left), seconds(right)


class AudiobooksInEmulator(unittest.TestCase):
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

        books = WORK / "books.img"
        run(TESTLIB, "--tracks", 10, "--audio", "--audiobooks", "--out", books)
        bm20 = WORK / "bm20.img"
        clone(books, bm20)
        run(sys.executable, RESEARCH / "bookmark.py", bm20, 20)
        bm1 = WORK / "bm1.img"
        clone(books, bm1)
        run(sys.executable, RESEARCH / "bookmark.py", bm1, 1)

        # Books of 4 h, 22.05 kHz mono with a chapter track, in place of the 4 h version 1 book: 20 chapters of
        # 12 min at timescale 1000 and 44,100, resumed at 1:58:20 and in the last chapter, at 3:48:20, and 200
        # chapters of 72 s, resumed at the start of chapter 126, 2:30:00, and in chapter 199, 3:58:20.
        base4h = WORK / "base4h.m4b"
        run(TESTLIB, "m4b", "--hours", 4, "--rate", 22050, "--channels", 1, "--out", base4h)
        disks = {"books": books, "bm20": bm20, "bm1": bm1}
        for name, chapters, timescale, bookmark in CHAPTER_BOOKS:
            m4b, img = WORK / f"{name}.m4b", WORK / f"{name}.img"
            run(sys.executable, RESEARCH / "chapters.py", base4h, m4b, chapters, timescale)
            run(TESTLIB, "--tracks", 10, "--audio", "--audiobooks", "--add",
                f"iPod_Control/Music/F31/B04H22C1.m4b={m4b}", "--out", img)
            run(sys.executable, RESEARCH / "dbpatch.py", img, "F30:B04H44S1.m4b", "F31:B04H22C1.m4b", m4b,
                f"4 h 22.05 kHz {chapters} chapters".ljust(27))
            run(sys.executable, RESEARCH / "bookmark.py", img, f"at:{bookmark}")
            disks[name] = img

        firmware = {"stock": STOCK, "core": area}
        jobs = {}
        for i in range(len(BOOKS)):
            jobs[f"core-start-{i}"] = ("core", "books", open_book(i) + "press select\nwait 3s\nscreenshot a.png\n")
            jobs[f"core-bm20-{i}"] = ("core", "bm20", open_book(i) + "press select\nwait 3s\nscreenshot a.png\n")
        end = "press select\nwait 3s\nscreenshot a.png\nwait 49s\nscreenshot b.png\n"
        for i in LAST_BLOCK:
            jobs[f"core-bm1-{i}"] = ("core", "bm1", open_book(i) + end)
        for i in (11, 17):
            jobs[f"stock-bm1-{i}"] = ("stock", "bm1", open_book(i) + end)
        for fw in firmware:
            for i in (10, LONGEST):
                jobs[f"{fw}-scrub-{i}"] = (fw, "bm20", open_book(i) + "press select\n" + SCRUB)
            jobs[f"{fw}-reopen-10"] = (fw, "bm20", open_book(10) + "press select\n" + REOPEN)
        for fw in firmware:
            for name in ("chap20", "chap20t"):
                jobs[f"{fw}-{name}"] = (fw, name, open_book(CHAPTER_BOOK) + "press select\nwait 3s\n"
                                        "screenshot a.png\npress next\nwait 1s\nscreenshot next.png\n")
            for name in ("chap20e", "chap200", "chap200e"):
                jobs[f"{fw}-{name}"] = (fw, name, open_book(CHAPTER_BOOK) + "press select\nwait 3s\n"
                                        "screenshot a.png\npress next\nwait 2500ms\nscreenshot n1.png\n"
                                        "press next\nwait 2500ms\nscreenshot n2.png\n")
            jobs[f"{fw}-songs"] = (fw, "books", SONGS)
        for i in VERSION_1 + SHORT:
            jobs[f"stock-start-{i}"] = ("stock", "books", open_book(i) + "press select\nwait 3s\nscreenshot a.png\n")

        for fw in firmware:
            jobs[f"{fw}-switch"] = (fw, "books", open_book(SWITCH_A) + "press select\n" + SWITCH)
        for fw in firmware:
            jobs[f"{fw}-book-then-song"] = (fw, "books", open_book(BOOKMARKED) + "press select\n" + BOOK_THEN_SONG)

        def emulate(item):
            name, (fw, disk, script) = item
            out = WORK / name
            shutil.rmtree(out, ignore_errors=True)
            out.mkdir()
            (out / "script.txt").write_text(script)
            saved = WORK / f"{name}.img"
            saved.unlink(missing_ok=True)
            r = subprocess.run([str(EMU), "--firmware", str(firmware[fw]), "--disk", str(disks[disk]),
                                "--board", "0x50013", "--quiet", "--script", str(out / "script.txt"),
                                "--out", str(out)] + (["--save-disk", str(saved)] if name in SAVE else []),
                               capture_output=True, text=True)
            shots = sorted(out.glob("*.png"))
            if not shots:
                raise AssertionError(f"{name} saved no screen:\n{r.stdout}{r.stderr}")
            return name, {p.stem: now_playing_times(p) for p in shots}, {p.stem: screen(p) for p in shots}

        SAVE = {f"{fw}-book-then-song" for fw in firmware}
        with ThreadPoolExecutor(os.cpu_count()) as pool:
            done = list(pool.map(emulate, jobs.items()))
        # The next boot of each disk the book and the song left.
        cls.play_counts = {}
        again = {}
        for fw in firmware:
            disks[fw] = WORK / f"{fw}-book-then-song.img"
            cls.play_counts[fw] = play_counts(disks[fw])
            again[f"{fw}-restart"] = (fw, fw, open_book(BOOKMARKED).replace(*SAVED_BOOT, 1)
                                      + "press select\nwait 3s\nscreenshot a.png\n")
            again[f"{fw}-songs-then-book"] = (fw, fw, SONGS_THEN_BOOK.replace("turn -40\n", SAVED_BOOT[1] + "turn -40\n", 1))
        with ThreadPoolExecutor(os.cpu_count()) as pool:
            done += list(pool.map(emulate, again.items()))
        cls.times = {name: times for name, times, _ in done}
        cls.screens = {name: screens for name, _, screens in done}

    def test_stock_refuses_version_1_books(self):
        for i in VERSION_1:
            self.assertEqual(self.times[f"stock-start-{i}"]["a"], (None, None), BOOKS[i][0])

    def test_every_book_shows_its_length_and_plays(self):
        for i, (name, length_ms) in enumerate(BOOKS):
            elapsed, remaining = self.times[f"core-start-{i}"]["a"]
            self.assertIsNotNone(elapsed, name)
            self.assertIn(elapsed, range(1, 4), name)
            self.assertAlmostEqual(elapsed - remaining, length_ms // 1000, delta=1, msg=name)

    def test_every_book_resumes_at_its_bookmark_20_minutes_before_its_end(self):
        # The screen shows the position the codec counts from, which stock sets early by 0.043% at 44.1 kHz: 40 s
        # on the 26 h book. Three seconds after Select, the book has played up to 3 s from its bookmark.
        for i, (name, length_ms) in enumerate(BOOKS):
            elapsed, remaining = self.times[f"core-bm20-{i}"]["a"]
            bookmark = (length_ms - 20 * 60_000) // 1000
            self.assertIsNotNone(elapsed, name)
            self.assertIn(elapsed - bookmark, range(0, 4), name)
            self.assertAlmostEqual(elapsed - remaining, length_ms // 1000, delta=1, msg=name)

    def test_a_book_resumed_a_minute_before_its_end_starts_and_plays_to_its_end(self):
        # 3 s after Select the book has played up to 3 s from its bookmark, and 52 s after it is still playing,
        # 49 s on. Stock does not start the 26 h book, and stops the 4 h book about 47 s in.
        for i in LAST_BLOCK:
            name, length_ms = BOOKS[i]
            t = self.times[f"core-bm1-{i}"]
            bookmark = (length_ms - 60_000) // 1000
            self.assertIsNotNone(t["a"][0], name)
            self.assertIn(t["a"][0] - bookmark, range(0, 4), name)
            self.assertIsNotNone(t["b"][0], name)
            self.assertIn(t["b"][0] - t["a"][0], range(48, 51), name)
        self.assertEqual(self.times["stock-bm1-11"]["a"], (None, None))
        self.assertIsNotNone(self.times["stock-bm1-17"]["a"][0])
        self.assertEqual(self.times["stock-bm1-17"]["b"], (None, None))

    def test_a_scrub_near_the_end_of_the_longest_book_plays_on_from_where_it_was_let_go(self):
        for i in (10, LONGEST):
            t = self.times[f"core-scrub-{i}"]
            scrubbed, after = t["scrubbed"][0], t["after"][0]
            self.assertGreater(scrubbed, (BOOKS[i][1] - 20 * 60_000) // 1000 + 30, BOOKS[i][0])
            self.assertIn(after - scrubbed, range(2, 6), BOOKS[i][0])
        # Stock plays from there too, but its screen goes back to before the scrub.
        t = self.times["stock-scrub-10"]
        self.assertLess(t["after"][0], t["scrubbed"][0] - 30)

    def test_reopening_a_book_three_times_resumes_where_it_stopped(self):
        for fw, moves in (("core", range(0, 4)), ("stock", range(-45, -30))):
            t = self.times[f"{fw}-reopen-10"]
            for before, start in (("a1", "b0"), ("b1", "c0"), ("c1", "d0")):
                # Stock's bookmark moves back by about 40 s each time.
                self.assertIn(t[start][0] - t[before][0], moves, (fw, start, t))

    def test_switching_from_one_book_to_another_and_back_resumes_each_where_it_stopped(self):
        # Each book is told by its length. Each start is read 3 s after Select, and the book stopped about 1 s after
        # the screen before: so 3 to 5 s on, or 1 to 3 s into B the first time. Until rainbow-emu 0087, B never
        # started.
        for fw in ("core", "stock"):
            t = self.times[f"{fw}-switch"]
            for shot, book in (("a1", SWITCH_A), ("b0", SWITCH_B), ("b1", SWITCH_B), ("a2", SWITCH_A),
                               ("b2", SWITCH_B)):
                elapsed, remaining = t[shot]
                self.assertIsNotNone(elapsed, (fw, shot, t))
                self.assertAlmostEqual(elapsed - remaining, BOOKS[book][1] // 1000, delta=1, msg=(fw, shot, t))
            self.assertIn(t["a1"][0], range(19, 22), (fw, t))
            self.assertIn(t["b0"][0], range(1, 4), (fw, t))
            self.assertIn(t["b1"][0] - t["b0"][0], range(9, 12), (fw, t))
            self.assertIn(t["a2"][0] - t["a1"][0], range(3, 6), (fw, t))
            self.assertIn(t["b2"][0] - t["b1"][0], range(3, 6), (fw, t))

    def test_next_goes_to_the_next_chapter_whatever_the_chapter_tracks_timescale(self):
        # From 1:58:20, Next goes to the 11th chapter, at 2:00:00, and the screen, 1 s after the press, shows
        # 1:59:59 or 2:00:00: the seek lands on the frame before 2:00:00 and play resumes within the second. Stock
        # goes to 2:00:15 at timescale 44,100, and shows 1:59:57 at 1000, from the position it sets early.
        for name in ("chap20", "chap20t"):
            self.assertIn(self.times[f"core-{name}"]["next"][0], range(7199, 7201), name)
        self.assertGreater(self.times["stock-chap20t"]["next"][0], 7210)

    def test_next_steps_through_every_chapter_of_a_book_with_200(self):
        # From the start of chapter 126, Next goes to chapters 127 and 128, at 2:31:12 and 2:32:24, and each screen
        # is read 2.5 s after the press; stock keeps only 127 chapters and stays at 127. From chapter 199, Next
        # goes to chapter 200, at 3:58:48, and then leaves the book. Next waits 2.5 s because the
        # player finds the current chapter from the position, which a seek sets to the start of the frame before
        # the chapter's start: Next pressed again before play has passed the start goes to the same chapter. Stock
        # does the same for longer, from the position it sets early.
        t = self.times["core-chap200"]
        self.assertIn(t["n1"][0], range(9072, 9075))
        self.assertIn(t["n2"][0], range(9144, 9147))
        t = self.times["stock-chap200"]
        self.assertLess(t["n2"][0], 9080)
        t = self.times["core-chap200e"]
        self.assertIn(t["n1"][0], range(14328, 14331))
        # Next from the last chapter leaves the book for the main menu, on stock too, as from the last of 20
        # chapters.
        self.assertEqual(t["n2"], (None, None))
        for fw in ("core", "stock"):
            self.assertEqual(self.times[f"{fw}-chap20e"]["n1"], (None, None), fw)
    def test_a_book_resumes_from_play_counts_after_a_restart_and_after_other_tracks(self):
        for fw in ("stock", "core"):
            counts = self.play_counts[fw]
            self.assertIsNotNone(counts, f"{fw}: no Play Counts")
            # The book played from Select through the menus to the song's press, about 30 s; nothing else.
            marked = [ms for _, ms in counts if ms]
            self.assertEqual(len(marked), 1, (fw, counts))
            self.assertIn(marked[0] // 1000, range(20, 40), fw)
            bookmark = marked[0] // 1000
            for run in ("restart", "songs-then-book"):
                elapsed, remaining = self.times[f"{fw}-{run}"]["a"]
                self.assertIsNotNone(elapsed, (fw, run))
                self.assertIn(elapsed - bookmark, range(0, 4), (fw, run))
                self.assertAlmostEqual(elapsed - remaining, BOOKS[BOOKMARKED][1] // 1000, delta=1, msg=(fw, run))
            # The songs played to their end and left Now Playing before the book was chosen.
            self.assertEqual(self.times[f"{fw}-songs-then-book"]["songs"], (None, None), fw)

    def test_short_books_and_songs_show_what_stock_shows(self):
        for i in SHORT:
            self.assertEqual(self.screens[f"core-start-{i}"], self.screens[f"stock-start-{i}"], BOOKS[i][0])
        self.assertEqual(self.screens["core-songs"], self.screens["stock-songs"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
