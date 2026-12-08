#!/usr/bin/env python3
"""End-to-end check of ticket 0095 in rainbow-emu: the Now Playing list without its duplicate order caches.

    python3 core/test_now_playing_list.py            # about 3 minutes
    RAINBOW_BIG=1 python3 core/test_now_playing_list.py   # and Shuffle Songs on 28,000 tracks, about 4 in all

Builds the core and two firmware areas from its patch: the whole core ("fix") and the core without
NOW_PLAYING_FIXES' three writes ("nofix"), so Apple's list functions run. On testlib libraries of one-second silent
songs, each run boots both areas on board 0x50013:

- shuffle: Shuffle Songs from the main menu, on 1,000 and 5,000 songs, with free heap on the menu and 5 s in.
- songs: Music > Songs and its first song, on 1,000 and 5,000 songs, with free heap on the menu, on Songs and 5 s in.
- albums: Settings > Shuffle set to Albums, then Shuffle Songs, on 1,000 songs.
- repeat: Settings > Repeat set to All, then the first song of Songs, on 1,000 songs.
- up-next: on 5,000 songs and Up Next, the first song of Songs, paused, then Play Next on the third song and Play
  Last on the fourth, and Now Playing.
- big, with RAINBOW_BIG: Shuffle Songs on 28,000 songs, where Apple's caches leave too little heap to play.

Each run ends paused on Now Playing and saves its screen, then presses Previous three times and Next three times
(up-next only Next), saving each screen. The test reads Now Playing's "n of N" off them by the shape of each glyph,
recorded from screens checked by eye. It checks that the cost a track drops by 20 bytes in Shuffle Songs and 16 in
order, that Previous and Next step one song at a time through the same different songs both ways, and that the runs
whose order does not depend on when they start, songs, repeat and up-next, show the same screens with the fix as
without.

Needs what core/test_e2e.py needs, found the same way by core/paths.py. Use rainbow-emu-f2 or later through
RAINBOW_EMU. Everything it writes goes under build/now-playing-list.
"""

import json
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
from paths import EMU, EXTENSIONS, INSTALLER, REPO, STOCK, TESTLIB  # noqa: E402
from test_e2e import AREA_BYTES, png_pixels, run, screen_rows  # noqa: E402

WORK = REPO / "build/now-playing-list"
BIG = bool(os.environ.get("RAINBOW_BIG"))
BIG_TRACKS = 28_000
FIX_OFFSETS = {"0x7205c", "0x65394", "0x3a768"}

# Below the title bar, whose battery icon can change.
BODY = range(20, 128)
# Now Playing's title, artist and album lines.
TRACK = range(39, 87)
# Now Playing's "n of N", pixel rows 24 to 30.
POSITION_ROWS, POSITION_COLUMNS = range(24, 31), range(0, 80)
# Each glyph is its columns from left to right, each column its pixels from top to bottom.
GLYPHS = {
    ".#####.|#######|#.....#|#######|.#####.": "0",
    ".#.....|#######|#######": "1",
    ".#....#|##...##|#...###|#####.#|.###..#": "2",
    ".#...#.|##...##|#..#..#|#######|.##.##.": "3",
    "...##..|.##.#..|#######|#######|....#..": "4",
    "####..#|####..#|#..#..#|#..####|....##.": "5",
    ".#####.|#######|#..#..#|#..####|....##.": "6",
    "#......|#....##|#..####|#####..|###....": "7",
    ".##.##.|#######|#..#..#|#######|.##.##.": "8",
    ".###...|#####.#|#...#.#|#######|.#####.": "9",
    "...#...|.######|#######|#..#...": "f",
    "...###.|..#####|..#...#|..#####|...###.": "o",
}

# The cache is filled after the import (0x31ce0 frees its scratch block), then Select chooses English. The main menu
# has Music highlighted and its wheel's first four positions move nothing; then five positions move one row.
BOOT = "run-until 0x31ce0\nwait 5s\npress select\nwait 2s\nprobe heap\n"
SHUFFLE_SONGS = "turn 19\nwait 500ms\nlog Shuffle Songs\npress select\nwait 5s\nprobe heap\n"
# Music, its fourth row Songs, and Songs' first song.
SONGS = "press select\nwait 1s\nturn 19\nwait 500ms\npress select\nwait 2s\nprobe heap\npress select\nwait 5s\nprobe heap\n"
# Settings, and its third row Shuffle or fourth Repeat; each Select moves the setting on: Off, Songs, Albums and Off,
# One, All. Then back to the main menu with Music highlighted.
SETTINGS = "turn 14\nwait 500ms\npress select\nwait 1s\nturn {}\nwait 500ms\n"
TO_MAIN = "press menu\nwait 1s\nturn -100\nwait 1s\n"
ALBUMS = SETTINGS.format(10) + "press select\nwait 500ms\npress select\nwait 500ms\nscreenshot setting.png\n" + TO_MAIN
REPEAT = SETTINGS.format(15) + "press select\nwait 500ms\npress select\nwait 500ms\nscreenshot setting.png\n" + TO_MAIN
# Where the audio object stores a new playing entry, once each time another song starts. Each press waits for it:
# at some timings, on Apple's firmware alone too, the player never opens a song's decoder and then takes up to a
# second for each Previous or Next.
PLAYING_STORE = 0xA9210
STEP = f"run-until {PLAYING_STORE:#x}\nwait 1s\n"
# Paused on Now Playing: p0, then Previous three times, p1 to p3, and Next three times, n1 to n3.
STEPS = 3
CHECKS = ("press play\nwait 1s\nscreenshot p0.png\n"
          + "".join(f"press previous\n{STEP}screenshot p{i}.png\n" for i in range(1, STEPS + 1))
          + "".join(f"press next\n{STEP}screenshot n{i}.png\n" for i in range(1, STEPS + 1)))
# Songs' first song, paused at once, back to Songs; hold Select on the third song and choose Play Next, on the fourth
# and choose Play Last (Options' second row); then the main menu's last row, Now Playing.
OPEN, BACK, HOLD = "press select\nwait 2s\n", "press menu\nwait 2s\n", "hold select 1500ms\nwait 1s\n"
DEAD = "turn 4\nwait 300ms\n"
UP_NEXT = ("press select\nwait 1s\nturn 19\nwait 500ms\nprobe heap\npress select\nwait 2s\npress select\nwait 300ms\n"
           "press play\nwait 2s\n" + BACK + DEAD + "turn 10\nwait 500ms\n" + HOLD + OPEN + DEAD
           + "turn 5\nwait 500ms\n" + HOLD + "turn 5\nwait 300ms\n" + OPEN + DEAD
           + BACK + BACK + "turn 200\nwait 1s\n" + OPEN + "wait 1s\nscreenshot p0.png\n"
           + "".join(f"press next\n{STEP}screenshot n{i}.png\n" for i in range(1, STEPS + 1)))

RUNS = {
    "shuffle1000": (1000, BOOT + SHUFFLE_SONGS + CHECKS),
    "shuffle5000": (5000, BOOT + SHUFFLE_SONGS + CHECKS),
    "songs1000": (1000, BOOT + SONGS + CHECKS),
    "songs5000": (5000, BOOT + SONGS + CHECKS),
    "albums1000": (1000, BOOT + ALBUMS + SHUFFLE_SONGS + CHECKS),
    "repeat1000": (1000, BOOT + REPEAT + "press select\nwait 1s\nturn 19\nwait 500ms\npress select\nwait 2s\n"
                   "press select\nwait 300ms\n" + CHECKS),
    "up-next5000": (5000, BOOT + UP_NEXT),
}
if BIG:
    RUNS[f"shuffle{BIG_TRACKS}"] = (BIG_TRACKS, BOOT + SHUFFLE_SONGS + "wait 25s\nscreenshot p0.png\n")
# The runs whose songs play in an order that does not depend on when they start.
FIXED_ORDER = ["songs1000", "songs5000", "repeat1000", "up-next5000"]


def glyphs(png, rows, columns):
    pixels = png_pixels(png)
    out, glyph = [], []
    for x in list(columns) + [None]:
        column = None if x is None else "".join("#" if pixels[y][x] < 128 else "." for y in rows)
        if column and "#" in column:
            glyph.append(column)
        elif glyph:
            out.append("|".join(glyph))
            glyph = []
    return out


def position(png):
    """Now Playing's (n, N), read glyph by glyph; fails on a glyph it does not know."""
    text = "".join(GLYPHS[g] for g in glyphs(png, POSITION_ROWS, POSITION_COLUMNS))
    m = re.fullmatch(r"(\d+)of(\d+)", text)
    if not m:
        raise AssertionError(f"not a position: {text}")
    return int(m.group(1)), int(m.group(2))


def heap(log):
    return [int(v) for v in re.findall(r"probe heap 0x103ca088 = 0x[0-9a-f]+ \((\d+)\)", log)]


class NowPlayingListInEmulator(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        for p in (STOCK, EMU, INSTALLER, TESTLIB, EXTENSIONS):
            if not p.exists():
                raise unittest.SkipTest(f"{p} is missing; see core/test_e2e.py")
        WORK.mkdir(parents=True, exist_ok=True)
        run(sys.executable, HERE / "build.py", "--stock", STOCK, "--out", WORK / "core")
        run(sys.executable, HERE / "build_ext.py", "--stock", STOCK, "--out", WORK, EXTENSIONS / "up-next")
        patch = json.loads((WORK / "core/rainbos-core.json").read_text())
        found = {w["offset"] for w in patch["writes"]} & FIX_OFFSETS
        assert found == FIX_OFFSETS, found
        patch["writes"] = [w for w in patch["writes"] if w["offset"] not in FIX_OFFSETS]
        (WORK / "nofix.json").write_text(json.dumps(patch))
        stock_area = WORK / "stock-area.bin"
        stock_area.write_bytes(STOCK.read_bytes().ljust(AREA_BYTES, b"\0"))
        base = WORK / "base.bin"
        for p in (base, base.with_name(base.name + ".json")):
            p.unlink(missing_ok=True)
        run(INSTALLER, "backup", "--file", stock_area, "--out", base)
        for name, p in (("fix", WORK / "core/rainbos-core.json"), ("nofix", WORK / "nofix.json")):
            run(INSTALLER, "build", "--stock", STOCK, "--base", base, "--patch", p, "--out", WORK / f"{name}.bin")
        for n in sorted({n for n, _ in RUNS.values()}):
            if not (WORK / f"lib{n}.img").exists():
                run(TESTLIB, "--tracks", n, "--audio", "--out", WORK / f"lib{n}.img")
        # Built every time: it holds the Up Next just built, and a copy left from an older build can be refused by
        # the core, as one hooking 0xb1cd4 was once the core held it (API 1.8).
        run(TESTLIB, "--tracks", 5000, "--audio", "--add", f"RainbOS/ext/up-next.rbx={WORK / 'up-next.rbx'}",
            "--out", WORK / "lib5000-up-next.img")

        def one(job):
            name, firmware = job
            n, script = RUNS[name]
            disk = WORK / (f"lib{n}-up-next.img" if name.startswith("up-next") else f"lib{n}.img")
            tag = f"{name}-{firmware}"
            (WORK / f"{tag}.txt").write_text(script)
            out = WORK / tag
            shutil.rmtree(out, ignore_errors=True)
            out.mkdir()
            r = subprocess.run([str(EMU), "--firmware", str(WORK / f"{firmware}.bin"), "--disk", str(disk),
                                "--board", "0x50013", "--quiet", "--power", "battery", "--script",
                                str(WORK / f"{tag}.txt"), "--out", str(out)],
                               stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
            log = out / "run.log"
            return tag, r.stdout + (log.read_text() if log.exists() else "")

        jobs = [(name, fw) for name in RUNS for fw in ("fix", "nofix")]
        with ThreadPoolExecutor(max_workers=max(1, (os.cpu_count() or 2) - 2)) as ex:
            cls.logs = dict(ex.map(one, jobs))

    def shot(self, tag, name):
        return (WORK / tag / f"{name}.png").read_bytes()

    def cost(self, kind, firmware):
        """Free heap the play took, menu to 5 s in, at 1,000 and 5,000 tracks, and the bytes a track."""
        taken = {}
        for n in (1000, 5000):
            h = heap(self.logs[f"{kind}{n}-{firmware}"])
            taken[n] = h[0] - h[-1]
        return (taken[5000] - taken[1000]) / 4000, taken

    def test_all_runs_finish_their_scripts(self):
        for tag, log in self.logs.items():
            self.assertIn("end of script", log, tag)

    def test_each_track_costs_20_bytes_less_in_shuffle_and_16_in_order(self):
        # In order, Apple builds no shuffle order to free list order for; ticket 0056 measured 16.0 there.
        lines = []
        for kind, saved in (("shuffle", 20), ("songs", 16)):
            fix, fix_taken = self.cost(kind, "fix")
            nofix, nofix_taken = self.cost(kind, "nofix")
            lines.append(f"{kind}: {nofix:.2f} bytes a track without the fix, {fix:.2f} with; taken at 1,000 and "
                         f"5,000: {nofix_taken[1000]:,} and {nofix_taken[5000]:,} without, {fix_taken[1000]:,} and "
                         f"{fix_taken[5000]:,} with")
            self.assertAlmostEqual(nofix - fix, saved, delta=1, msg=lines[-1])
        print("\n" + "\n".join(lines), file=sys.stderr)
        self.assertLess(self.cost("shuffle", "fix")[0], 55)

    def test_previous_and_next_step_through_the_same_songs(self):
        for name, (n, _) in RUNS.items():
            if name.startswith(("up-next", f"shuffle{BIG_TRACKS}")):
                continue
            for firmware in ("fix", "nofix"):
                tag = f"{name}-{firmware}"
                with self.subTest(tag):
                    first, total = position(self.shot(tag, "p0"))
                    self.assertEqual(total, n)
                    expect = {f"p{i}": (first - 1 - i) % n + 1 for i in range(STEPS + 1)}
                    expect.update({f"n{i}": (first - 1 - STEPS + i) % n + 1 for i in range(1, STEPS + 1)})
                    for shot, at in expect.items():
                        self.assertEqual(position(self.shot(tag, shot)), (at, n), shot)
                    for i in range(1, STEPS + 1):
                        self.assertEqual(screen_rows(self.shot(tag, f"n{i}"), BODY),
                                         screen_rows(self.shot(tag, f"p{STEPS - i}"), BODY), i)
                    tracks = {screen_rows(self.shot(tag, f"p{i}"), TRACK) for i in range(STEPS + 1)}
                    self.assertEqual(len(tracks), STEPS + 1)

    def test_songs_play_on_after_the_first(self):
        for name in ("shuffle1000", "shuffle5000", "songs1000", "songs5000", "albums1000"):
            for firmware in ("fix", "nofix"):
                with self.subTest(f"{name}-{firmware}"):
                    # Far enough on that Previous never reaches the first song.
                    self.assertGreaterEqual(position(self.shot(f"{name}-{firmware}", "p0"))[0], STEPS + 1)

    def test_repeat_all_goes_from_the_first_song_to_the_last(self):
        for firmware in ("fix", "nofix"):
            tag = f"repeat1000-{firmware}"
            self.assertEqual(position(self.shot(tag, "p0")), (1, 1000), tag)
            self.assertEqual(position(self.shot(tag, "p1")), (1000, 1000), tag)

    def test_play_next_and_play_last_count_and_play_next_comes_next(self):
        for firmware in ("fix", "nofix"):
            tag = f"up-next5000-{firmware}"
            with self.subTest(tag):
                self.assertEqual(position(self.shot(tag, "p0")), (1, 5002))
                for i in range(1, STEPS + 1):
                    self.assertEqual(position(self.shot(tag, f"n{i}")), (1 + i, 5002))

    def test_runs_in_a_fixed_order_show_what_they_show_without_the_fix(self):
        for name in FIXED_ORDER:
            for shot in sorted(p.stem for p in (WORK / f"{name}-nofix").glob("*.png")):
                with self.subTest(f"{name} {shot}"):
                    self.assertEqual(screen_rows(self.shot(f"{name}-fix", shot), BODY),
                                     screen_rows(self.shot(f"{name}-nofix", shot), BODY))

    @unittest.skipUnless(BIG, "set RAINBOW_BIG=1 for Shuffle Songs on 28,000 tracks, about 2 minutes more")
    def test_shuffle_songs_plays_28000_tracks(self):
        fix = position(self.shot(f"shuffle{BIG_TRACKS}-fix", "p0"))
        nofix = position(self.shot(f"shuffle{BIG_TRACKS}-nofix", "p0"))
        print(f"\n28,000 tracks, 30 s into Shuffle Songs: {fix} with the fix, {nofix} without; free heap "
              f"{heap(self.logs[f'shuffle{BIG_TRACKS}-fix'])} and {heap(self.logs[f'shuffle{BIG_TRACKS}-nofix'])}",
              file=sys.stderr)
        self.assertEqual(fix[1], BIG_TRACKS)
        self.assertGreaterEqual(fix[0], 10)
        # Apple's caches leave too little for playback, which stalls on the first song.
        self.assertEqual(nofix, (1, BIG_TRACKS))


if __name__ == "__main__":
    unittest.main(verbosity=2)
