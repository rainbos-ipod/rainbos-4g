#!/usr/bin/env python3
"""Stock 3.1.1 shows testlib's podcasts as it shows iTunes' (ticket 0140).

    python3 tools/test_testlib_podcasts.py

Builds a testlib disk with `--podcasts` and songs of 600 s, boots Apple's firmware alone in rainbow-emu, and plays
Rainbow Cast's "Long Description", the episode with a description and a kind 17 chapter list. On the player, an
episode iTunes synced shows its chapter's title above the chapter segments at the first Select on Now Playing, and
its show notes at the second. Stock 3.1.1 chooses the podcast Now Playing when the track's `mhit +0xa7` is set
(`0x922b4`, stored at `0xe0e60`, tested at `0xe0e7c`), so the screens below need testlib to write it.

Needs what core/test_e2e.py needs, found the same way by core/paths.py. Everything it writes goes under
build/testlib-podcasts, or $TESTLIB_PODCASTS_WORK.
"""

import os
import shutil
import sys
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "core"))
from paths import EMU, STOCK, TESTLIB  # noqa: E402
from test_e2e import run, screen_rows  # noqa: E402

WORK = Path(os.environ.get("TESTLIB_PODCASTS_WORK", REPO / "build/testlib-podcasts"))
OPEN = "press select\nwait 2s\n"
# Music > Podcasts > Rainbow Cast > Long Description, then Select on Now Playing twice.
SCRIPT = ("wait 10s\npress select\nwait 1s\nturn 4\nwait 300ms\n" + OPEN + "turn 20\nwait 500ms\n" + OPEN + OPEN
          + OPEN + "wait 5s\nscreenshot playing.png\npress select\nwait 1s\nscreenshot chapter.png\n"
          + "press select\nwait 1s\nscreenshot notes.png\n")
# Below the title bar, whose battery icon changes as the emulator charges.
BODY = range(20, 128)
# SHA-256 of screens checked by eye: Now Playing with "1 of 1", the title, the show and the release date 1/01/26, and
# the bar in four segments; the first Select, the chapter "Opening" just above the bar; the second, the show notes:
# the title, the release date, the length 10:00 and the description's first lines as written, tags and all, with a
# scroll bar.
PLAYING_SCREEN = "e118db18d49c5e53c4e06582c6c74f91e8a11a5b4a2e871b434b3edee1ee7988"
CHAPTER_SCREEN = "7da9f0707ea63313305575065b75156b422e4b17859b4a2774ce424c91b60c17"
NOTES_SCREEN = "2b1d6ba329822a19f10c97a7662a428d90be035d8468caf1e009c644bf4a22a6"


class PodcastsOnStock(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        for p in (STOCK, EMU, TESTLIB):
            if not p.exists():
                raise unittest.SkipTest(f"{p} is missing; see core/test_e2e.py")
        WORK.mkdir(parents=True, exist_ok=True)
        disk = WORK / "podcasts.img"
        run(TESTLIB, "--tracks", 10, "--audio", "--seconds", 600, "--podcasts", "--out", disk)
        (WORK / "script.txt").write_text(SCRIPT)
        cls.out = WORK / "run"
        shutil.rmtree(cls.out, ignore_errors=True)
        cls.out.mkdir()
        cls.log = run(EMU, "--firmware", STOCK, "--disk", disk, "--board", "0x50013", "--quiet",
                      "--script", WORK / "script.txt", "--out", cls.out)

    def screen(self, shot):
        return screen_rows((self.out / shot).read_bytes(), BODY)

    def test_the_run_finishes_its_script(self):
        self.assertIn("end of script", self.log + (self.out / "run.log").read_text())

    def test_an_episode_plays_on_the_podcast_now_playing(self):
        self.assertEqual(self.screen("playing.png"), PLAYING_SCREEN)

    def test_the_first_select_shows_the_chapter_title(self):
        self.assertEqual(self.screen("chapter.png"), CHAPTER_SCREEN)

    def test_the_second_select_shows_the_show_notes(self):
        self.assertEqual(self.screen("notes.png"), NOTES_SCREEN)


if __name__ == "__main__":
    unittest.main()
