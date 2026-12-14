#!/usr/bin/env python3
"""After an extension list closes, the keys of the screen under it are Apple's again. Ticket 0094.

    python3 core/test_list_keys.py

Builds the core, the probe extension in core/list-keys-probe, Up Next and Hold Menu, and boots runs in rainbow-emu
at once. The probe adds Keys as Music's last item, a list whose second row opens a second list, and logs the handler
Apple's key dispatcher runs for each key event. Each run reaches a screen, presses Select, Menu or Play/Pause there,
and logs the handlers that ran from then on; each must match its baseline run, which reaches the same screen with no
extension list on the way. The places:

- list: Music, Keys, then Menu back to Music.
- nested: Music, Keys, its second list, then Menu twice back to Music.
- options: plays a song from Songs, holds Select on another for Up Next's Options, then Menu back to Songs.
- home: Music, Keys, its second list, then Menu held: Hold Menu's jump to the main menu.

Needs what core/test_e2e.py needs, found the same way by core/paths.py. Everything goes under build/list-keys-test.
"""

import re
import shutil
import subprocess
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from paths import BUILD_EXT, EMU, EXTENSIONS, INSTALLER, REPO, STOCK, TESTLIB  # noqa: E402
import build_ext  # noqa: E402, from rainbos-tools, which paths puts on sys.path
from test_e2e import AREA_BYTES, run, screen_rows  # noqa: E402

WORK = REPO / "build/list-keys-test"
PROBE = HERE / "list-keys-probe"
# Apple's key dispatcher 0xabfbc: where it has read a key's code, and where it is about to run the key's handler.
SITES = {"k_seen": 0xAC038, "k_action": 0xAC074}
MB = 0x40000588
PROBES = (f"probe-define seen {MB:#x} w32\nprobe-define action {MB + 4:#x} w32\n"
          "probe-at 0xac078 seen\nprobe-at 0xac078 action\n")
# The core's and the extensions' script functions, tagged: IDs 0x1000 to 0x1043.
RAINBOS_HANDLERS = range(0x1000 << 2, 0x1044 << 2)
# Below the title bar, whose battery icon moves.
BODY = range(20, 128)

# Choose English and spend the wheel's first four positions, which move nothing. The main menu has Music
# highlighted.
BOOT = "wait 12s\npress select\nwait 1s\nturn 4\nwait 300ms\n"
OPEN = "press select\nwait 2s\n"
BACK = "press menu\nwait 2s\n"
LAST = "turn 200\nwait 1s\n"
HOLD = "hold select 1500ms\nwait 1s\n"
HOME = "hold menu 1500ms\nwait 2s\n"
SETTLE = "wait 10s\n"
# Music's Songs, and Kelor Elvelven in Songs, as in the extensions repository's up-next/test_up_next.py; Elwyn is Songs' first row.
SONGS, KELOR = 3, 3


def down(rows):
    return f"turn {5 * rows}\nwait 500ms\n"


# Music with Keys highlighted, Music's last item.
MUSIC = OPEN + LAST
# Songs with Kelor Elvelven highlighted, after Elwyn has started to play.
SONGS_PLAYING = OPEN + down(SONGS) + OPEN + OPEN + SETTLE + BACK + down(KELOR)
# Each place: its disk, how it reaches the screen through extension lists, and how its baseline reaches the same
# screen without them.
PLACES = {
    "list": ("keys", MUSIC + OPEN + BACK, MUSIC),
    "nested": ("keys", MUSIC + OPEN + down(1) + OPEN + BACK + BACK, MUSIC),
    "options": ("up-next", SONGS_PLAYING + HOLD + "screenshot options.png\n" + BACK, SONGS_PLAYING),
    # Music keeps its highlight on Keys, so the baseline visits it too.
    "home": ("keys", MUSIC + OPEN + down(1) + OPEN + "screenshot second.png\n" + HOME, MUSIC + BACK),
}
KEYS = {"select": 0x6F, "menu": 0x6E, "play": 0x10}
CHECK = "screenshot before.png\nlog check\npress {key}\nwait 3s\nscreenshot after.png\n"


def events(log):
    """Each key event logged after the check began: (phase, code, handler)."""
    out, seen, on = [], None, False
    for line in log.splitlines():
        if "log check" in line or "] check" in line:
            on = True
        m = re.search(r"probe (\w+) 0x[0-9a-f]+ = (0x[0-9a-f]+)", line)
        if not (on and m):
            continue
        if m.group(1) == "seen":
            seen = int(m.group(2), 16)
        elif seen is not None:
            out.append((seen >> 16, seen & 0xFF, int(m.group(2), 16)))
            seen = None
    return out


class ListKeysInEmulator(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        for p in (STOCK, EMU, INSTALLER, TESTLIB, EXTENSIONS):
            if not p.exists():
                raise unittest.SkipTest(f"{p} is missing; see core/test_e2e.py")
        WORK.mkdir(parents=True, exist_ok=True)
        run(sys.executable, HERE / "build.py", "--stock", STOCK, "--out", WORK / "core")
        for ext in (EXTENSIONS / "up-next", EXTENSIONS / "hold-menu"):
            run(sys.executable, *BUILD_EXT, "--stock", STOCK, "--out", WORK, ext)
        stock_sites = build_ext.sites
        build_ext.sites = lambda sdk: {**stock_sites(sdk), **SITES}
        argv = sys.argv
        sys.argv = ["build_ext.py", *map(str, BUILD_EXT[1:]), "--stock", str(STOCK), "--out", str(WORK), str(PROBE)]
        try:
            build_ext.main()
        finally:
            sys.argv, build_ext.sites = argv, stock_sites
        stock_area = WORK / "stock-area.bin"
        stock_area.write_bytes(STOCK.read_bytes().ljust(AREA_BYTES, b"\0"))
        base = WORK / "base.bin"
        for p in (base, base.with_name(base.name + ".json")):
            p.unlink(missing_ok=True)
        run(INSTALLER, "backup", "--file", stock_area, "--out", base)
        area = WORK / "area.bin"
        run(INSTALLER, "build", "--stock", STOCK, "--base", base, "--patch", WORK / "core/rainbos-core.json",
            "--out", area)
        disks = {"keys": ("list-keys-probe", "hold-menu"), "up-next": ("list-keys-probe", "up-next")}
        for disk, names in disks.items():
            run(TESTLIB, "--tracks", 20, "--audio", "--seconds", 70,
                *(a for n in names for a in ("--add", f"RainbOS/ext/{n}.rbx={WORK / n}.rbx")),
                "--out", WORK / f"disk-{disk}.img")

        def start(name, script, disk):
            (WORK / f"{name}.txt").write_text(PROBES + BOOT + script)
            out = WORK / name
            shutil.rmtree(out, ignore_errors=True)
            out.mkdir()
            return subprocess.Popen(
                [str(EMU), "--firmware", str(area), "--disk", str(WORK / f"disk-{disk}.img"), "--board", "0x50013",
                 "--quiet", "--power", "battery", "--script", str(WORK / f"{name}.txt"), "--out", str(out)],
                stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)

        procs = {}
        for place, (disk, path, baseline) in PLACES.items():
            for key in KEYS:
                check = CHECK.format(key=key)
                procs[f"{place}-{key}"] = start(f"{place}-{key}", path + check, disk)
                procs[f"{place}-{key}-baseline"] = start(f"{place}-{key}-baseline", baseline + check, disk)
        cls.logs = {}
        for name, p in procs.items():
            output = p.communicate()[0]
            log = WORK / name / "run.log"
            cls.logs[name] = output + (log.read_text() if log.exists() else "")

    def shot(self, name, shot):
        return screen_rows((WORK / name / shot).read_bytes(), BODY)

    def test_all_runs_finish_their_scripts(self):
        for name, log in self.logs.items():
            self.assertIn("end of script", log, name)

    def check(self, place):
        for key, code in KEYS.items():
            name = f"{place}-{key}"
            with self.subTest(key=key):
                got, want = events(self.logs[name]), events(self.logs[name + "-baseline"])
                # Menu on the main menu has no handler, so the dispatcher runs none.
                if (place, key) != ("home", "menu"):
                    self.assertTrue(any(e[:2] == (3, code) for e in got), f"{name}: no release of {key}: {got}")
                self.assertFalse([e for e in got if e[2] in RAINBOS_HANDLERS], f"{name}: a RainbOS handler ran")
                self.assertEqual(got, want, name)
                self.assertEqual(self.shot(name, "before.png"), self.shot(name + "-baseline", "before.png"), name)
                if key != "play":
                    self.assertEqual(self.shot(name, "after.png"), self.shot(name + "-baseline", "after.png"), name)

    def test_after_a_list_from_music_musics_keys_are_apples(self):
        self.check("list")

    def test_after_a_list_two_levels_deep_musics_keys_are_apples(self):
        self.check("nested")

    def test_after_options_from_a_hold_songs_keys_are_apples(self):
        self.check("options")

    def test_after_hold_menu_from_a_nested_list_the_main_menus_keys_are_apples(self):
        self.check("home")


if __name__ == "__main__":
    unittest.main()
