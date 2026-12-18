#!/usr/bin/env python3
"""A normal USB connection, with every extension loaded, in rainbow-emu. Ticket 0117.

    python3 core/test_usb.py

Stock 3.1.1 answers a computer on its USB port itself: it enumerates as Apple's disk-mode device, 05ac:1203, a
USB mass-storage device, and shows "Do not disconnect." until the cable comes out. rainbow-emu's `usb plug`
script command plugs a computer in, which resets the bus and enumerates the player as macOS does, and `usb unplug`
takes it out again; run.log gives each step the computer took.

Builds the core and every extension, hello and the extensions repository's, a firmware area with the core, and a
100-track testlib disk with album covers, covers.bin written by the installer and every extension in RainbOS/ext,
as on the development player. Then boots four runs at once, three of them going past the Language menu to the main
menu, plugging USB in for 5 s, unplugging it and waiting 5 s more:

- stock: Apple's firmware.
- core: the core with no extensions, as a safe boot loads it.
- all: the core with every extension, which then opens Now Playing on a song whose album has art.
- art: the same Now Playing on the same disk with no USB connection, for comparison.

Six more play music before the cable goes in (ticket 0123): stock, the core alone and the core with every extension
each play a song for 5 s and plug USB in with it playing, or paused a second before. They leave it in for 15 s,
unplug, and press Play, which plays again from the menus.

Two more boot the core with research/0125-unmount-notice's hold-a and hold-b, which each keep RainbOS/hold.txt open,
and plug USB in from the main menu for 5 s (ticket 0125). In hold, each gives the core's on_unmount a function that
closes the file; in keep, neither does, which shows the wait. The hold disk also carries a copy of hello whose hook is
moved to 0xbb804, the site the core holds since then.

Each run but art and keep reaches the point where disk mode has unmounted the data volume, 0xbb854, once. Album Art
kept covers.bin open, so before ticket 0117 disk mode waited for it forever and the computer never saw the disk.
After music has played, the unmount on this library can take a slow path, on stock as with RainbOS, and which run takes
it depends on timing: the interface task's sleeps last about a second each, and the unmount ends 7 to 9 s after the
plug instead of about 1.2 s; a 5 s connection ends before it does. After that path stock restarts the player about
3 s after the cable comes out, and a RainbOS run that took it may do the same; any other run goes back to the menus.

Needs what core/test_e2e.py needs, found the same way by core/paths.py, and the installer for covers.bin.
Everything it writes goes under build/usb.
"""

import re
import shutil
import struct
import subprocess
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from build import HOOKS  # noqa: E402
from paths import BUILD_EXT, EMU, EXTENSIONS, INSTALLER, REPO, STOCK, TESTLIB, extension_folders  # noqa: E402
from test_e2e import AREA_BYTES, FIRST_HOOK_ADDRESS_AT, HEADER, ID_AT, png_pixels, run, screen_rows  # noqa: E402

WORK = REPO / "build/usb"
FOLDERS = extension_folders()
HOLDS = [REPO / "research/0125-unmount-notice" / n for n in ("hold-a", "hold-b")]
# The site where disk mode is about to unmount the data volume, which the core holds (ticket 0125).
UNMOUNT_SITE, UNMOUNT_STOCK = next((site, word) for site, word, stub, _ in HOOKS if stub == "hook_unmount")
# The last line run.log gives the USB host, once the computer has set the player's configuration.
ENUMERATED = "usb: enumerated"
# The device descriptor 3.1.1 answers with: USB 2.0, Apple 05ac:1203, release 0.01.
DEVICE = "usb: in 1201000200000040ac050312010001020301"
# The interface in its configuration: mass storage, SCSI, bulk-only.
MASS_STORAGE = "0904000002080650"
# Where disk mode has unmounted the data volume and the player answers as a disk: past 0xbb7fc's wait for open files.
UNMOUNTED = "0x000bb854"
OPEN = "press select\nwait 1500ms\n"
BACK = "press menu\nwait 1500ms\n"
# Music, Songs, the second song, whose album has art, which opens Now Playing: Songs is Music's fifth row with Album
# Artists. Each list remembers its row and the first turn after Menu can lose up to four positions, so each move turns
# to the top first. Each song lasts 1 s, so Play pauses it at once, or Now Playing would show whichever song the
# run's timing had reached.
TOP = "turn -40\nwait 300ms\n"
NOW_PLAYING = (OPEN + TOP + "turn 24\nwait 300ms\n" + OPEN + TOP + "turn 9\nwait 300ms\n"
               + "press select\nwait 300ms\npress play\nwait 3s\n")
BOOT = "probe-at 0xbb854 heap\nwait 12s\npress select\nwait 3s\n"
USB = ("screenshot menu.png\nusb plug\nwait 5s\nscreenshot plugged.png\nusb unplug\nwait 5s\n"
       "screenshot unplugged.png\n")
SCRIPT = BOOT + USB
# With every extension: Now Playing after unplugging, where Album Art shows art from covers.bin again. Music is not
# played before plugging in: see the resolution of ticket 0117.
SCRIPT_ALL = BOOT + USB + NOW_PLAYING + "screenshot np-after.png\n"
# The same Now Playing with no USB connection.
SCRIPT_ART = BOOT + NOW_PLAYING + "screenshot np.png\n"
# Ticket 0123: a song plays for 5 s, playing on or paused, and then the cable goes in for 15 s. After unplugging, Play
# plays again. Songs is Music's fourth row on stock and with the core alone.
# What the emulator says when the firmware restarts the player, which ends the run.
RESET = "the firmware requested a system reset"
PLAYED = {"stock": OPEN + TOP + "turn 18\nwait 300ms\n", "core": OPEN + TOP + "turn 18\nwait 300ms\n",
          "all": OPEN + TOP + "turn 24\nwait 300ms\n"}
PLAY_SONG = OPEN + TOP + "turn 9\nwait 300ms\npress select\nwait 5s\n"
PAUSE = "press play\nwait 1s\n"
USB_PLAYED = ("usb plug\nwait 15s\nusb unplug\nwait 5s\nscreenshot unplugged.png\npress play\nwait 2s\n"
              "screenshot replay.png\nwait 1s\nscreenshot replay2.png\n")
PLAYED_RUNS = {f"{ext}-{how}": BOOT + songs + PLAY_SONG + (PAUSE if how == "paused" else "") + USB_PLAYED
               for ext, songs in PLAYED.items() for how in ("playing", "paused")}
# Now Playing's art, at (4, 39), and the three lines beside it.
ART_ROWS = range(39, 87)
WHITE = 0xff
# The screen below the title bar, whose battery icon shows charging while the cable is in.
BELOW_TITLE = range(20, 128)


class UsbInEmulator(unittest.TestCase):
    RUNS = ("stock", "core", "all")
    SCRIPTS = {"all": "script-all.txt", "art": "script-art.txt", "hold": "script-hold.txt",
               **{n: f"script-{n}.txt" for n in PLAYED_RUNS}}

    @classmethod
    def setUpClass(cls):
        for p in (STOCK, EMU, INSTALLER, TESTLIB, EXTENSIONS):
            if not p.exists():
                raise unittest.SkipTest(f"{p} is missing; see core/test_e2e.py")
        WORK.mkdir(parents=True, exist_ok=True)
        run(sys.executable, HERE / "build.py", "--stock", STOCK, "--out", WORK / "core")
        for ext in (*FOLDERS, *HOLDS):
            run(sys.executable, *BUILD_EXT, "--stock", STOCK, "--out", WORK, ext)
        # Hello with its hook moved to the core's unmount site, under another name.
        taker = bytearray((WORK / "hello.rbx").read_bytes())
        struct.pack_into("<20s", taker, ID_AT, b"unmount")
        struct.pack_into("<24s", taker, HEADER, b"disk_mode_unmount")
        struct.pack_into("<II", taker, FIRST_HOOK_ADDRESS_AT, UNMOUNT_SITE, UNMOUNT_STOCK)
        (WORK / "unmount.rbx").write_bytes(taker)

        stock_area = WORK / "stock-area.bin"
        stock_area.write_bytes(STOCK.read_bytes().ljust(AREA_BYTES, b"\0"))
        base = WORK / "base.bin"
        for p in (base, base.with_name(base.name + ".json")):
            p.unlink(missing_ok=True)
        run(INSTALLER, "backup", "--file", stock_area, "--out", base)
        area = WORK / "area.bin"
        run(INSTALLER, "build", "--stock", STOCK, "--base", base, "--patch", WORK / "core/rainbos-core.json",
            "--out", area)

        library_args = ("--tracks", 100, "--audio", "--covers")
        run(TESTLIB, *library_args, "--out", WORK / "library.img")
        volume = WORK / "volume"
        shutil.rmtree(volume, ignore_errors=True)
        run(TESTLIB, "export", WORK / "library.img", volume)
        run(INSTALLER, "covers", "--volume", volume)
        art = ("--add", f"RainbOS/art/covers.bin={volume / 'RainbOS/art/covers.bin'}")
        ext = tuple(a for e in FOLDERS for a in ("--add", f"RainbOS/ext/{e.name}.rbx={WORK / e.name}.rbx"))
        run(TESTLIB, *library_args, *art, "--out", WORK / "disk-plain.img")
        run(TESTLIB, *library_args, *art, *ext, "--out", WORK / "disk-all.img")
        holds = tuple(a for e in HOLDS for a in ("--add", f"RainbOS/ext/{e.name}.rbx={WORK / e.name}.rbx"))
        for name, word in (("hold", "close"), ("keep", "keep")):
            (WORK / f"{name}.txt").write_text(word)
            extra = ("--add", f"RainbOS/ext/unmount.rbx={WORK / 'unmount.rbx'}") if name == "hold" else ()
            run(TESTLIB, *library_args, "--add", f"RainbOS/hold.txt={WORK / name}.txt", *holds, *extra,
                "--out", WORK / f"disk-{name}.img")

        (WORK / "script.txt").write_text(SCRIPT)
        (WORK / "script-all.txt").write_text(SCRIPT_ALL)
        (WORK / "script-art.txt").write_text(SCRIPT_ART)
        # Long enough after unplugging for the core's next write of load.txt, which holds the lines of the closes.
        (WORK / "script-hold.txt").write_text(SCRIPT + "wait 10s\n")
        for name, script in PLAYED_RUNS.items():
            (WORK / f"script-{name}.txt").write_text(script)

        def start(name):
            out = WORK / name
            shutil.rmtree(out, ignore_errors=True)
            out.mkdir()
            kind = name.split("-")[0]
            disk = WORK / ("disk-plain.img" if kind in ("stock", "core") else
                           f"disk-{kind}.img" if kind in ("hold", "keep") else "disk-all.img")
            script = WORK / cls.SCRIPTS.get(name, "script.txt")
            return subprocess.Popen(
                [str(EMU), "--firmware", str(STOCK if name.split("-")[0] == "stock" else area), "--disk", str(disk),
                 "--board", "0x50013", "--quiet", "--script", str(script), "--out", str(out),
                 "--save-disk", str(WORK / f"{name}.img")],
                stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)

        cls.logs, cls.loads = {}, {}
        runs = {name: start(name) for name in (*cls.RUNS, "art", *PLAYED_RUNS, "hold", "keep")}
        for name, p in runs.items():
            output = p.communicate()[0]
            log = WORK / name / "run.log"
            cls.logs[name] = output + (log.read_text() if log.exists() else "")
            r = subprocess.run([str(TESTLIB), "cat", str(WORK / f"{name}.img"), "RainbOS/load.txt"],
                               capture_output=True, text=True)
            cls.loads[name] = r.stdout if r.returncode == 0 else ""

    def screen(self, name, shot, rows=None):
        return screen_rows((WORK / name / shot).read_bytes(), rows)

    def test_every_run_finishes_its_script(self):
        for name, log in self.logs.items():
            with self.subTest(name):
                if name in PLAYED_RUNS and self.restarted(name):
                    continue
                self.assertIn("end of script", log)

    def restarted(self, name):
        """Whether the firmware restarted the player after the cable came out, as stock does after a slow unmount."""
        log = self.logs[name]
        return RESET in log and log.rindex(RESET) > log.rindex("usb: unplugged")

    def test_every_extension_loads(self):
        for ext in FOLDERS:
            with self.subTest(ext.name):
                self.assertRegex(self.loads["all"], rf"(?i)load {ext.name}\.rbx version [\d.]+: API")
        self.assertNotIn(".RBX", self.loads["core"])

    def test_stock_enumerates_as_a_mass_storage_device_and_shows_do_not_disconnect(self):
        log = self.logs["stock"]
        self.assertIn(DEVICE, log)
        self.assertIn(MASS_STORAGE, log)
        self.assertIn(ENUMERATED, log)
        self.assertNotEqual(self.screen("stock", "plugged.png"), self.screen("stock", "menu.png"))

    def test_with_the_core_and_with_every_extension_usb_goes_as_on_stock(self):
        stock = [l.split("] ", 1)[1] for l in self.logs["stock"].splitlines() if "] usb: " in l]
        for name in ("core", "all"):
            with self.subTest(name):
                ours = [l.split("] ", 1)[1] for l in self.logs[name].splitlines() if "] usb: " in l]
                self.assertEqual(ours, stock)
                self.assertEqual(self.screen(name, "plugged.png", BELOW_TITLE),
                                 self.screen("stock", "plugged.png", BELOW_TITLE))

    def test_disk_mode_unmounts_the_data_volume_once(self):
        for name in self.RUNS:
            with self.subTest(name):
                self.assertEqual(self.logs[name].count(f"CPU at {UNMOUNTED}"), 1)

    def test_after_playing_music_disk_mode_unmounts_the_data_volume_once(self):
        for name in PLAYED_RUNS:
            with self.subTest(name):
                self.assertEqual(self.logs[name].count(f"CPU at {UNMOUNTED}"), 1)

    def test_after_playing_music_and_unplugging_play_plays_again_or_the_player_restarts_as_on_stock(self):
        for name in PLAYED_RUNS:
            with self.subTest(name):
                how = name.split("-")[1]
                if self.restarted(name):
                    # Stock restarts too when its unmount took the slow path after the same music.
                    self.assertTrue(self.restarted(f"stock-{how}"))
                    continue
                self.assertEqual(self.screen(name, "unplugged.png", BELOW_TITLE),
                                 self.screen(name.split("-")[0], "menu.png", BELOW_TITLE))
                # Now Playing, whose song and time move on.
                self.assertNotEqual(self.screen(name, "replay.png"), self.screen(name, "unplugged.png"))
                self.assertNotEqual(self.screen(name, "replay2.png"), self.screen(name, "replay.png"))

    def test_every_extension_that_asks_closes_its_file_before_the_unmount(self):
        load = self.loads["hold"]
        self.assertEqual(len(re.findall(r"(?m)^hold: holds RainbOS\\hold\.txt open and closes it", load)), 2)
        self.assertEqual(len(re.findall(r"(?m)^hold: closed RainbOS\\hold\.txt for the unmount$", load)), 2)
        self.assertEqual(self.logs["hold"].count(f"CPU at {UNMOUNTED}"), 1)

    def test_a_file_kept_open_holds_the_unmount(self):
        self.assertEqual(len(re.findall(r"(?m)^hold: holds RainbOS\\hold\.txt open$", self.loads["keep"])), 2)
        self.assertNotIn(f"CPU at {UNMOUNTED}", self.logs["keep"])

    def test_the_unmount_site_is_the_cores(self):
        self.assertRegex(self.loads["hold"], rf"(?im)^refuse unmount\.rbx: taken: disk_mode_unmount at "
                                             rf"{UNMOUNT_SITE:#x} is taken by the core, sum 0x[0-9a-f]{{1,8}}$")

    def test_album_art_shows_the_art_again_after_unplugging(self):
        self.assertIn("album-art: Now Playing shows art from covers.bin", self.loads["all"])
        art = png_pixels((WORK / "art/np.png").read_bytes())
        # The picture's left part, where the stock layout's centred lines leave white.
        self.assertGreater(sum(p != WHITE for row in art[ART_ROWS.start:ART_ROWS.stop] for p in row[4:20]), 300)
        self.assertEqual(self.screen("all", "np-after.png", ART_ROWS), self.screen("art", "np.png", ART_ROWS))

    def test_unplugging_goes_back_to_the_main_menu(self):
        for name in self.RUNS:
            with self.subTest(name):
                self.assertEqual(self.screen(name, "unplugged.png", BELOW_TITLE),
                                 self.screen(name, "menu.png", BELOW_TITLE))


if __name__ == "__main__":
    unittest.main(verbosity=2)
