#!/usr/bin/env python3
"""Ticket 0053: a list opened from a list, three levels deep, through the core's lists in rainbow-emu.

    python3 research/0053-nested-list/test_nested.py

Builds the core, the nested stub and a disk of 20 one-second songs (harness.py), then boots it on battery, so the
core writes load.txt, and opens Music > Shows. It chooses Show G, the seventh row, below the first screen; then
G episode 3, and marks G3 chapter 2. Menu goes back to Episodes, where G episode 4 opens its chapters; then Menu
three times goes back through Episodes and Shows to Music.

Needs what core/test_e2e.py needs. Uses the rainbow-emu snapshot ~/ipod-research/bin/rainbow-emu-f1, or
$RAINBOW_EMU.
"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from harness import EMU, WORK, build, emulate, load_log  # noqa: E402
from paths import INSTALLER, STOCK, TESTLIB  # noqa: E402
from test_e2e import screen_rows  # noqa: E402

BOOT = "wait 10s\npress select\nwait 1s\nturn 4\nwait 300ms\n"
OPEN = "press select\nwait 2s\n"
BACK = "press menu\nwait 2s\n"
# The wheel ignores its first four positions after each screen change; this spends them.
DEAD = "turn 4\nwait 300ms\n"
LAST = "turn 200\nwait 1s\n"


def down(rows):
    return f"turn {5 * rows}\nwait 500ms\n"


SHOW_G, EPISODE_3, EPISODE_4, CHAPTER_2 = 6, 2, 3, 1
NESTED = (BOOT + OPEN + LAST + OPEN + "screenshot shows.png\n" + DEAD + down(SHOW_G) + OPEN + "screenshot episodes.png\n"
          + DEAD + down(EPISODE_3) + OPEN + "screenshot chapters.png\n" + DEAD + down(CHAPTER_2) + "press select\n"
          "wait 1s\nscreenshot marked.png\n" + BACK + "screenshot back-episodes.png\n" + DEAD + down(1) + OPEN
          + "screenshot chapters-4.png\n" + BACK + "screenshot back-episodes-4.png\n" + BACK
          + "screenshot back-shows.png\n" + BACK + "screenshot back-music.png\n"
          # The core writes load.txt at its next report tick.
          + "wait 20s\n")

# The LCD's 128 rows; rainbow-emu's PNGs have one more below them.
SCREEN = range(128)
HOLD = "hold select 1500ms\nwait 1s\n"
ARTIST = 1
# Music > Artists, a hold on the second artist, then Show B, B episode 1 and B1 chapter 1, and Menu back to Artists.
OVER_ARTISTS = (BOOT + OPEN + down(1) + OPEN + DEAD + down(ARTIST) + "screenshot artists.png\n" + HOLD
                + "screenshot over-shows.png\n" + DEAD + down(1) + OPEN + "screenshot over-episodes.png\n" + OPEN
                + "screenshot over-chapters.png\n" + BACK + BACK + "screenshot over-back-shows.png\n" + BACK
                + "screenshot over-back-artists.png\n" + DEAD + down(1) + OPEN + "screenshot artist-albums.png\n"
                + "wait 20s\n")

# SHA-256 of the LCD's rows, recorded from a run whose screenshots were checked by eye: Shows with Show A
# highlighted; G's four episodes; G3's five chapters; G3 chapter 2 marked; G's episodes again with G episode 3
# highlighted; G4's chapters; G's episodes with G episode 4 highlighted; Shows scrolled to Show G, highlighted; Music
# with Shows highlighted.
SCREENS = {
    "shows.png": "c2cd30063576c3663ae5cd2019145eb32eb02e73aefc7d956d561630ebf3508e",
    "episodes.png": "1d50af7ec22655048113c760287033a35310de3d547c18c7ad175dbe38007d60",
    "chapters.png": "d0340e59bb32a542775a525538911fd7326a51cc0a8d6c185d651e99f55b03a9",
    "marked.png": "5ada37132be13e7f7da773d8d83795953ba5b8cf1f546dde1464eae897a01ad0",
    "back-episodes.png": "0aa6bca9faf200be7fad34169630c47d80cd53016c1f803590794a39e6f2a807",
    "chapters-4.png": "d81f84fd3e6cc30370e1698d00ec383e24fc2e822fcf7f81f02a8435eb309e5e",
    "back-episodes-4.png": "69565c61da7423417bac8ef93780ef6986aa0c893b8b184ad2f12a72c84a6d25",
    "back-shows.png": "bc285f9b4e108b24d3d79df205b1a3d0f81242d982c240a3b5ecd4f4dc5f8100",
    "back-music.png": "39197900ff6b8e478660326eaba5c201d07bc0e357bae2a7543be5922d9dfd6b",
}

# Over Artists: Shows as above; B's episodes; B1's chapters; Shows with Show B highlighted; and the artist's albums,
# chosen from Artists after Menu brought it back.
OVER_SCREENS = {
    "over-shows.png": "c2cd30063576c3663ae5cd2019145eb32eb02e73aefc7d956d561630ebf3508e",
    "over-episodes.png": "15bd8533aa81c72d67d77564e3f00d17ca8f28de12f2c45ee88e5cc725bddc7d",
    "over-chapters.png": "957c2e29f25276be2e7f8065818eeb419fce12cee0aa1c955a15c22e6806e992",
    "over-back-shows.png": "2fae95825d0f9a082e69facdb3c5e646cd0ebdc8b5599ad5971d22ae9602f01a",
    "artist-albums.png": "97ba253ca0fe9896dbbc202eabf40dff726790f45e626d0ad1d277d48f1f8f21",
}


class NestedListsInEmulator(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        for p in (STOCK, EMU, INSTALLER, TESTLIB):
            if not p.exists():
                raise unittest.SkipTest(f"{p} is missing; see core/test_e2e.py")
        build()
        cls.logs = emulate({"nested": NESTED, "over-artists": OVER_ARTISTS})
        cls.load = load_log("nested")
        cls.load_over = load_log("over-artists")

    def screen(self, shot, name="nested"):
        return screen_rows((WORK / name / shot).read_bytes(), SCREEN)

    def test_the_runs_finish_their_scripts(self):
        for name, log in self.logs.items():
            with self.subTest(name=name):
                self.assertIn("end of script", log)

    def test_each_choice_reaches_its_level_with_its_row(self):
        choices = [line for line in self.load.splitlines() if line.startswith("nested: ") and line[8:].split()[0]
                   in ("show", "episode", "chapter")]
        self.assertEqual(["nested: show 6", "nested: episode 2", "nested: chapter 1", "nested: episode 3"], choices)

    def test_each_level_shows_its_title_rows_and_highlight(self):
        for shot, digest in SCREENS.items():
            with self.subTest(shot=shot):
                self.assertEqual(digest, self.screen(shot))

    def test_a_list_opened_from_artists_gives_artists_back_with_their_rows_and_highlight(self):
        self.assertEqual(self.screen("artists.png", "over-artists"), self.screen("over-back-artists.png", "over-artists"))

    def test_a_list_opened_from_artists_shows_its_levels(self):
        for shot, digest in OVER_SCREENS.items():
            with self.subTest(shot=shot):
                self.assertEqual(digest, self.screen(shot, "over-artists"))


if __name__ == "__main__":
    unittest.main()
