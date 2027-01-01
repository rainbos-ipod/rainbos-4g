#!/usr/bin/env python3
"""End-to-end check of the core and the extension loader in rainbow-emu.

    python3 core/test_e2e.py

Builds the core and the hello extension, builds a firmware area with the core through the installer's command
line, and boots it in rainbow-emu on 100-track testlib disks holding RainbOS/hello.txt. One disk has no
extensions. The extension disk holds, in RainbOS/ext, hello, a second copy of hello, a copy with another ID that
hooks the same site, a copy that hooks a site the core holds, a copy marked API major 2 and one marked with a newer
minor, and two malformed copies: one cut short and one whose header claims 2^30 relocations. The load log gives each
refusal's reason from the loader's fixed list. The
bad-site disk holds no hello, only a copy expecting another instruction at its site and a copy that hooks its
site twice. The runs: the extension disk with Menu+Play held from reset and without them, the plain disk with them
let go before the parse check, the bad-site disk, the plain disk, and the plain disk on USB power. Each run opens the
About screen and saves it; the test reads
RainbOS/heap.txt and RainbOS/load.txt back off each disk. A sixth run boots a disk holding hello and the
research/0035-menu-function extension, chooses Music, Composers three times and runs on through two more ticks; a
seventh boots the disk it saved and checks that heap1.txt and load1.txt keep that session's logs. An eighth boots a
disk holding Album Artists and a copy of hello built before extensions carried a version, which both add an item
to Music through the core, goes to the end of Music
and chooses hello's item; a ninth does the same with French chosen. A tenth boots a disk holding
research/0046-setting-item, which adds an On/Off item to Settings, chooses the item once, and reads back the file
it saves. Two more open About on the plain disk: one with stock firmware, which reads 3.1.1, and one with a core
built with a release's version, which reads RainbOS 0.1. Needs Apple's
Firmware-4.3.1.1, which is not in this repository, and built copies of rainbow-emu, the installer and testlib.
paths.py finds them, through these variables:

    RAINBOW_STOCK      Firmware-4.3.1.1 (default ~/ipod-research/4g-mono/stock/Firmware-4.3.1.1)
    RAINBOW_EMU        rainbow-emu (default ../rainbow-emu/target/release/rainbow-emu beside this repository)
    RAINBOW_INSTALLER  rainbow-installer (default ~/code/rainbos-ipod-installer/src-tauri/target/release/...)
    RAINBOS_EXTENSIONS the extensions repository, for Album Artists (default rainbos-extensions beside this one)

Everything it writes goes under build/e2e.
"""

import hashlib
import json
import re
import shutil
import struct
import subprocess
import zlib
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from paths import BUILD_EXT, EMU, EXTENSIONS, INSTALLER, REPO, SDK, STOCK, TESTLIB  # noqa: E402
from build import HOOKS  # noqa: E402
from build_ext import api_version  # noqa: E402

WORK = REPO / "build/e2e"
# The development player's firmware partition, 80,262 sectors.
AREA_BYTES = 80_262 * 512
HELLO = b"hello, player\n"
# Choose English, then Settings, then About, and keep running long enough for the report's ticks.
RUN = ("wait 12s\npress select\nwait 1s\nturn 9\nwait 500ms\nturn 9\nwait 500ms\npress select\nwait 1s\n"
       "press select\nwait 1s\nscreenshot about.png\nwait 9s\n")
# Both start with the same 2 s, so that the screens they save can be compared.
HELD = "down menu\ndown play\nwait 2s\nup menu\nup play\n" + RUN
# Held from reset, then let go after the wheel task sets up (about 37 ms in rainbow-emu) and before the parse
# driver asks again (about 105 ms): the early wheel check keeps the safe boot (ticket 0169).
EARLY = "down menu\ndown play\nwait 80ms\nup menu\nup play\n" + RUN
PLAIN = "wait 2s\n" + RUN
# Choose English, then Music; spend the wheel's first four positions, then go down six rows to Composers, five
# positions a row, and choose it 3 times, ending about 17 s after reset; then keep running through the ticks at
# about 20 s and 30 s.
MENU = ("wait 12s\npress select\nwait 1s\npress select\nwait 1s\nturn 4\nwait 300ms\n" + "turn 5\nwait 300ms\n" * 6
        + "press select\nwait 1s\n" * 3 + "screenshot composers.png\nwait 15s\n")
MENU_PRESSES_MS = 17_000
# Choose English, then Music; spend the wheel's first four positions, then go to the end of Music, past its ten
# rows, five positions a row; choose the last row.
ITEMS = ("wait 12s\npress select\nwait 1s\npress select\nwait 1s\nturn 4\nwait 300ms\n" + "turn 5\nwait 300ms\n" * 12
         + "screenshot music-end.png\npress select\nwait 1500ms\nwait 2s\n")
# The same in French, sixth on the language screen: four dead positions and five rows of five.
ITEMS_FRENCH = ITEMS.replace("wait 12s\npress select\n", "wait 12s\nturn 29\nwait 500ms\npress select\n", 1)
# The end of Music with both extensions: Songs, Podcasts, Genres, Composers, Audiobooks and Hello, with Hello
# highlighted. The SHA-256 of the screen's 128 rows, recorded from a run whose screenshot was checked by eye.
MUSIC_END_SCREEN = "32d2bbbc4596e68e11596d82e8706a1ffbe65b3567c7aa85805a5963c05b77c3"
# In French: Morceaux, Podcasts, Genres, Compositeurs, Livres audio and Hello under Musique, Hello highlighted.
MUSIC_END_FRENCH = "d1b11b72f4da40b459aa15092a50c90089c6d51f3ea06ebe35125fa0055fcecf"
# Choose English, then Settings; go down eight rows, past Sound Check, to the item ticket 0046's stub adds, and
# choose it once; then keep running through the tick that writes load.txt.
SETTING = ("wait 12s\npress select\nwait 1s\nturn 14\nwait 300ms\npress select\nwait 1s\nturn 40\nwait 500ms\n"
           "screenshot off.png\npress select\nwait 1s\nscreenshot on.png\nwait 11s\n")
# Settings from Repeat to the stub's item, highlighted, with Off and then On on its right. SHA-256 of the screens'
# 128 rows, recorded from runs whose screenshots were checked by eye; the rows below them hold whatever RAM did.
SETTING_OFF_SCREEN = "264d0859a302a646293409d830deaa3bac01d989a8a09f2ff75c9e2ec8681bd1"
SETTING_ON_SCREEN = "5e99d2af3a744583cb3a9a6fc0c871a0f5e70003585dacd24634e8391489e491"
# The stub's file with the value On: its magic, 1 and the complement of 1.
SETTING_FILE_ON = bytes.fromhex("52425331 01000000 feffffff")
# The next boot of the same disk, left until its first tick, as when a try at disk mode boots the menus instead.
AGAIN = "wait 12s\n"
# The container: API major at 4 and minor at 6, hook count at 0x14, relocation count at 0x18, the ID at 0x1c, hooks
# of 36 bytes from 0x30, each with its site's name, its address at +24 and its expected instruction at +28.
API_MAJOR_AT = 4
API_MINOR_AT = 6
HOOKS_AT = 0x14
RELOCS_AT = 0x18
ID_AT = 0x1C
HEADER = 0x30
HOOK = 36
FIRST_HOOK_ADDRESS_AT = HEADER + 24
FIRST_HOOK_EXPECT_AT = HEADER + 28
API = "{}\\.{}".format(*api_version(SDK))
HELLO_VERSION = re.escape(json.loads((REPO / "extensions/hello/extension.json").read_text())["version"])
# A site the core hooks: the resource lookup's exit, and the instruction stock holds there.
CORE_SITE, CORE_SITE_STOCK = next((site, word) for site, word, stub, _ in HOOKS if stub == "hook_resource")
# The About screen's Version row, rows 93 to 107 of the screen left of the scroll bar, whose thumb shows how many
# rows About has, which differs between FAT32 and HFS+ disks: the SHA-256 of the pixels, each recorded from a run
# whose screenshot was checked by eye. Only the hashes are kept. Stock reads 3.1.1; the core reads RainbOS and its
# version, "dev" when built without a release's version, or "safe" after a safe boot; hello replaces it with Hello.
# Each keeps the label "Version" whole.
VERSION_ROWS = range(93, 108)
VERSION_COLUMNS = 150
VERSION_ROW_STOCK = "178d7ea8a69674df2f695b61a8cdf8264cca0c197acfe1033e31f749d7c693cb"
VERSION_ROW_DEV = "b6bba6f913c5c0191f4669d2a98cc7ff1b96c81575d0301298e69dcbb2d18bef"
VERSION_ROW_RELEASE = "d14db4663be840649913801a6d7089da83b3ebf8f14a22c6e0cc2f9e222b31ff"
VERSION_ROW_SAFE = "1b6c7134229ed2c6223220a5c54a504107f3e7582ed3e7234a6a52d05d33b300"
VERSION_ROW_HELLO = "836ef77a5981e00afed41b9234a1e3182b66a97c38cc254e7aeaefa3ec513dc8"
# The release version the release run's core is built with.
RELEASE_VERSION = "0.1"


def run(*cmd):
    r = subprocess.run([str(c) for c in cmd], capture_output=True, text=True)
    if r.returncode != 0:
        raise AssertionError(f"{' '.join(map(str, cmd))} failed:\n{r.stdout}{r.stderr}")
    return r.stdout


def screen_rows(png, rows=None):
    """The SHA-256 of the pixels of some rows, or all of them, of one of rainbow-emu's greyscale PNGs."""
    pixels = png_pixels(png)
    rows = range(len(pixels)) if rows is None else rows
    return hashlib.sha256(b"".join(pixels[y] for y in rows)).hexdigest()


def png_pixels(png):
    """The rows of one of rainbow-emu's greyscale PNGs, one byte a pixel, 0 black."""
    at, idat, width, height = 8, b"", 0, 0
    while at < len(png):
        (n,) = struct.unpack_from(">I", png, at)
        kind, body = png[at + 4:at + 8], png[at + 8:at + 8 + n]
        if kind == b"IHDR":
            width, height = struct.unpack_from(">II", body)
        elif kind == b"IDAT":
            idat += body
        at += 12 + n
    raw = zlib.decompress(idat)
    return [raw[y * (width + 1) + 1:(y + 1) * (width + 1)] for y in range(height)]


def version_row(png):
    """The SHA-256 of the About screen's Version row."""
    pixels = png_pixels(png)
    return hashlib.sha256(b"".join(pixels[y][:VERSION_COLUMNS] for y in VERSION_ROWS)).hexdigest()


def samples(report):
    out = []
    for line in report.splitlines():
        if line.startswith("event="):
            out.append({k: v for k, v in (f.split("=", 1) for f in line.split() if "=" in f)})
    return out


class CoreInEmulator(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        for p in (STOCK, EMU, INSTALLER, TESTLIB, EXTENSIONS):
            if not p.exists():
                raise unittest.SkipTest(f"{p} is missing; see the docstring")
        WORK.mkdir(parents=True, exist_ok=True)
        cls.build = run(sys.executable, HERE / "build.py", "--stock", STOCK)
        patch = REPO / "build/core/rainbos-core.json"
        run(sys.executable, HERE / "build.py", "--stock", STOCK, "--version", RELEASE_VERSION, "--out", WORK / "release-core")
        run(sys.executable, *BUILD_EXT, "--stock", STOCK, REPO / "extensions/hello")
        run(sys.executable, *BUILD_EXT, "--stock", STOCK, "--out", WORK, REPO / "research/0035-menu-function")
        run(sys.executable, *BUILD_EXT, "--stock", STOCK, "--out", WORK, EXTENSIONS / "album-artists")
        run(sys.executable, *BUILD_EXT, "--stock", STOCK, "--out", WORK, REPO / "research/0046-setting-item")
        hello = (REPO / "build/ext/hello.rbx").read_bytes()
        cls.stock_site = struct.unpack_from("<I", hello, FIRST_HOOK_EXPECT_AT)[0]
        # hello's one hook, as the load log names it: "about_version_counted at 0x766d4".
        cls.hello_site = "{} at {:#x}".format(hello[HEADER:HEADER + 24].rstrip(b"\0").decode(),
                                              struct.unpack_from("<I", hello, FIRST_HOOK_ADDRESS_AT)[0])
        api2 = bytearray(hello)
        struct.pack_into("<H", api2, API_MAJOR_AT, 2)
        newer = bytearray(hello)
        struct.pack_into("<H", newer, API_MINOR_AT, api_version(SDK)[1] + 1)
        other = bytearray(hello)
        other[ID_AT:ID_AT + 20] = b"other".ljust(20, b"\0")
        coresite = bytearray(other)
        coresite[HEADER:HEADER + 24] = b"resource_exit".ljust(24, b"\0")
        struct.pack_into("<II", coresite, FIRST_HOOK_ADDRESS_AT, CORE_SITE, CORE_SITE_STOCK)
        badsite = bytearray(hello)
        struct.pack_into("<I", badsite, FIRST_HOOK_EXPECT_AT, cls.stock_site ^ 1)
        twice = bytearray(hello[:HEADER + HOOK] + hello[HEADER:])
        struct.pack_into("<I", twice, HOOKS_AT, 2)
        huge = bytearray(hello)
        struct.pack_into("<I", huge, RELOCS_AT, 1 << 30)
        # hello as built before extensions carried a version: no trailer after the image.
        assert hello[-8:-4] == b"RBXV", "hello.rbx has no version trailer"
        containers = {"oldhello.rbx": hello[:-8], "hello.rbx": hello, "hello2.rbx": hello, "api2.rbx": api2, "cut.rbx": hello[:len(hello) // 2],
                      "big.rbx": huge, "badsite.rbx": badsite, "twice.rbx": twice, "newer.rbx": newer,
                      "other.rbx": other, "coresite.rbx": coresite}
        for name, data in containers.items():
            (WORK / name).write_bytes(data)

        # A firmware area holding the stock binary, as the base a backup would be.
        stock_area = WORK / "stock-area.bin"
        stock_area.write_bytes(STOCK.read_bytes().ljust(AREA_BYTES, b"\0"))
        base = WORK / "base.bin"
        for p in (base, base.with_name(base.name + ".json")):
            p.unlink(missing_ok=True)
        run(INSTALLER, "backup", "--file", stock_area, "--out", base)
        area = WORK / "area.bin"
        cls.installer = run(INSTALLER, "build", "--stock", STOCK, "--base", base, "--patch", patch, "--out", area)
        release_area = WORK / "release-area.bin"
        run(INSTALLER, "build", "--stock", STOCK, "--base", base, "--patch", WORK / "release-core/rainbos-core.json",
            "--out", release_area)

        (WORK / "hello.txt").write_bytes(HELLO)
        disk = WORK / "lib100.img"
        run(TESTLIB, "--tracks", 100, "--add", f"RainbOS/hello.txt={WORK / 'hello.txt'}", "--out", disk)
        # testlib lists a folder by name, so the malformed copies come before hello and find its site free.
        disks = {"ext": ("big.rbx", "cut.rbx", "hello.rbx", "hello2.rbx", "api2.rbx", "newer.rbx", "other.rbx",
                         "coresite.rbx"),
                 "bad": ("badsite.rbx", "twice.rbx"), "menu": ("hello.rbx", "menu.rbx"),
                 "items": ("album-artists.rbx", "oldhello.rbx"), "setting": ("setting.rbx",)}
        for d, names in disks.items():
            run(TESTLIB, "--tracks", 100, "--add", f"RainbOS/hello.txt={WORK / 'hello.txt'}",
                *(a for n in names for a in ("--add", f"RainbOS/ext/{n}={WORK / n}")), "--out", WORK / f"lib100-{d}.img")
        ext_disk, bad_disk = WORK / "lib100-ext.img", WORK / "lib100-bad.img"

        cls.reports, cls.loads, cls.logs, cls.files = {}, {}, {}, {}

        def start(name, script, power, disk, firmware=area):
            (WORK / f"{name}.txt").write_text(script)
            out = WORK / name
            shutil.rmtree(out, ignore_errors=True)
            (WORK / f"{name}.img").unlink(missing_ok=True)
            out.mkdir()
            return subprocess.Popen(
                [str(EMU), "--firmware", str(firmware), "--disk", str(disk), "--board", "0x50013", "--quiet", "--power", power,
                 "--script", str(WORK / f"{name}.txt"), "--out", str(out), "--save-disk", str(WORK / f"{name}.img")],
                stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)

        def finish(name, p):
            output = p.communicate()[0]
            log = WORK / name / "run.log"
            cls.logs[name] = output + (log.read_text() if log.exists() else "")
            for path in ("heap.txt", "load.txt", "heap1.txt", "load1.txt", "setting.set"):
                text = None
                if (WORK / f"{name}.img").exists():
                    r = subprocess.run([str(TESTLIB), "cat", str(WORK / f"{name}.img"), f"RainbOS/{path}"],
                                       capture_output=True)
                    text = r.stdout if r.returncode == 0 else None
                    if text is not None and path.endswith(".txt"):
                        text = text.decode()
                cls.files[name, path] = text
            cls.reports[name], cls.loads[name] = cls.files[name, "heap.txt"], cls.files[name, "load.txt"]

        runs = {name: start(name, script, power, disk, *firmware) for name, script, power, disk, *firmware in (
            ("held", HELD, "battery", ext_disk), ("early", EARLY, "battery", disk),
            ("ext", PLAIN, "battery", ext_disk), ("bad", PLAIN, "battery", bad_disk),
            ("plain", PLAIN, "battery", disk), ("usb", PLAIN, "usb", disk),
            ("menu", MENU, "battery", WORK / "lib100-menu.img"),
            ("items", ITEMS, "battery", WORK / "lib100-items.img"),
            ("french", ITEMS_FRENCH, "battery", WORK / "lib100-items.img"),
            ("setting", SETTING, "battery", WORK / "lib100-setting.img"),
            ("stock", PLAIN, "battery", disk, stock_area), ("release", PLAIN, "battery", disk, release_area))}
        for name, p in runs.items():
            finish(name, p)
        if (WORK / "menu.img").exists():
            finish("again", start("again", AGAIN, "battery", WORK / "menu.img"))

    def report(self, name):
        r = self.reports[name]
        self.assertIsNotNone(r, f"no RainbOS/heap.txt on the {name} disk\n{self.logs[name]}")
        return r

    def load(self, name):
        r = self.loads[name]
        self.assertIsNotNone(r, f"no RainbOS/load.txt on the {name} disk\n{self.logs[name]}")
        return r

    def about(self, name):
        """The About screen a run saved. Its Available row depends on the disk, so compare the Version row."""
        return (WORK / name / "about.png").read_bytes()

    def test_the_installer_builds_the_core_into_the_image_and_moves_aupd(self):
        self.assertIn("RainbOS core M2", self.installer)
        self.assertIn("aupd moves at 0x367800", self.installer)

    def test_all_runs_finish_their_scripts(self):
        for name, log in self.logs.items():
            self.assertIn("end of script", log, name)

    def test_the_safe_boot_check_sees_menu_and_play_only_when_held(self):
        self.assertIn("safe boot: held (buttons 0x18", self.report("held"))
        self.assertIn("safe boot: not held (buttons 0x0", self.report("plain"))

    def test_a_steady_hold_from_reset_reaches_the_check_through_the_wheel_not_the_driver(self):
        # rainbow-emu, like the player, reports a button held since reset only when asked (ticket 0169).
        self.assertIn("safe boot: held (buttons 0x18, wheel 0x18, driver 0x0, early 0x18,", self.report("held"))
        self.assertIn("safe boot: not held (buttons 0x0, wheel 0x0, driver 0x0, early 0x0,", self.report("plain"))

    def test_a_hold_let_go_before_the_parse_check_is_still_safe(self):
        self.assertIn("safe boot: held (buttons 0x0, wheel 0x0, driver 0x0, early 0x18,",
                      self.report("early"))

    def test_nothing_is_written_on_external_power_where_a_host_may_have_the_volume(self):
        self.assertIsNone(self.reports["usb"], self.reports["usb"])

    def test_the_about_screen_shows_rainbos_and_the_cores_version(self):
        self.assertEqual(version_row(self.about("stock")), VERSION_ROW_STOCK)
        self.assertEqual(version_row(self.about("plain")), VERSION_ROW_DEV)
        self.assertEqual(version_row(self.about("release")), VERSION_ROW_RELEASE)

    def test_the_extension_loads_and_its_hook_shows_hello_on_the_about_screen(self):
        load = self.load("ext")
        self.assertRegex(load,
                         rf"(?im)^load hello2?\.rbx version {HELLO_VERSION}: API {API}, 1 hook, \d+ bytes "
                         rf"at 0x1[0-9a-f]+, sum 0x[0-9a-f]{{1,8}}$")
        self.assertIn(f"hook {self.hello_site}", load)
        self.assertIn("hello: the About screen's version reads Hello", load)
        self.assertEqual(version_row(self.about("ext")), VERSION_ROW_HELLO)

    def test_holding_menu_and_play_boots_stock_behaviour_with_no_extension_loaded(self):
        load = self.load("held")
        self.assertIn("safe boot: held, no extensions loaded", load)
        self.assertNotIn("load ", load)
        self.assertEqual(version_row(self.about("held")), VERSION_ROW_SAFE)

    def test_an_extension_whose_hook_site_holds_another_instruction_is_refused(self):
        self.assertRegex(self.load("bad"), rf"(?im)^refuse badsite\.rbx: differs: {self.hello_site} holds "
                                           rf"{self.stock_site:#x}, not {self.stock_site ^ 1:#x}, sum 0x[0-9a-f]{{1,8}}$")
        self.assertEqual(version_row(self.about("bad")), VERSION_ROW_DEV)

    def test_an_extension_that_hooks_one_site_twice_is_refused(self):
        self.assertRegex(self.load("bad"),
                         rf"(?im)^refuse twice\.rbx: damaged: two hooks at {self.hello_site}, "
                         rf"sum 0x[0-9a-f]{{1,8}} then 0x[0-9a-f]{{1,8}} on two reads$")

    def test_a_second_copy_of_a_loaded_extension_is_refused_as_a_duplicate(self):
        load = self.load("ext")
        first = re.search(r"(?im)^load (hello2?\.rbx)\b", load)
        self.assertIsNotNone(first, load)
        second = "HELLO2.RBX" if first.group(1).upper() == "HELLO.RBX" else "HELLO.RBX"
        self.assertRegex(load, rf"(?im)^refuse {second}: duplicate: hello is loaded from {first.group(1)}$")

    def test_an_extension_hooking_a_site_another_extension_holds_is_refused_with_the_holder(self):
        load = self.load("ext")
        first = re.search(r"(?im)^load (hello2?\.rbx)\b", load)
        self.assertIsNotNone(first, load)
        self.assertRegex(load, rf"(?im)^refuse other\.rbx: taken: {self.hello_site} is taken by {first.group(1)},"
                                r" sum 0x[0-9a-f]{1,8}$")

    def test_an_extension_hooking_a_site_the_core_holds_is_refused_with_the_core_as_holder(self):
        self.assertRegex(self.load("ext"), rf"(?im)^refuse coresite\.rbx: taken: resource_exit at {CORE_SITE:#x} is "
                                           r"taken by the core, sum 0x[0-9a-f]{1,8}$")

    def test_an_extension_built_for_another_api_major_version_or_a_newer_minor_is_refused(self):
        major, minor = api_version(SDK)
        load = self.load("ext")
        self.assertRegex(load, rf"(?im)^refuse api2\.rbx: api: built for API 2\.{minor}, the core has {API}$")
        self.assertRegex(load, rf"(?im)^refuse newer\.rbx: api: built for API {major}\.{minor + 1}, the core has {API}$")

    def test_malformed_containers_are_refused_as_damaged_without_a_crash(self):
        load = self.load("ext")
        self.assertRegex(load, r"(?im)^refuse cut\.rbx: damaged: the file is shorter than its header says, \d+ bytes$")
        self.assertRegex(load, r"(?im)^refuse big\.rbx: damaged: its header gives sizes the loader does not accept$")
        self.assertIn("end of script", self.logs["ext"])
        self.assertEqual(version_row(self.about("ext")), VERSION_ROW_HELLO)

    def test_the_core_and_extension_builds_are_reproducible(self):
        def build(out):
            run(sys.executable, HERE / "build.py", "--stock", STOCK, "--out", out / "core")
            run(sys.executable, *BUILD_EXT, "--stock", STOCK, "--out", out / "ext", REPO / "extensions/hello")
            return [hashlib.sha256((out / p).read_bytes()).hexdigest() for p in ("core/rainbos-core.json", "ext/hello.rbx")]
        self.assertEqual(build(WORK / "repro-a"), build(WORK / "repro-b"))

    def test_the_core_reads_the_file_through_apples_file_layer(self):
        self.assertIn('read RainbOS\\hello.txt: 14 bytes "hello, player."', self.report("plain"))

    def test_after_the_menu_presses_the_reports_tick_and_the_next_boot_keeps_them(self):
        def ticks_after_presses(report):
            return [x for x in samples(report) if x["event"] == "tick" and int(x["ms"]) > MENU_PRESSES_MS]
        chosen = "menu: Composers chosen, the extension function ran"
        report, load = self.report("menu"), self.load("menu")
        self.assertGreaterEqual(len(ticks_after_presses(report)), 2, report)
        self.assertEqual(samples(report)[-1]["write_errors"], "0", report)
        self.assertEqual(load.count(chosen), 3, load)
        # A boot that a try at disk mode starts by mistake rewrites heap.txt and load.txt; the session before it
        # stays in heap1.txt and load1.txt.
        self.assertNotIn(chosen, self.load("again"))
        for path in ("heap1.txt", "load1.txt"):
            self.assertIsNotNone(self.files["again", path], f"no RainbOS/{path}\n{self.logs['again']}")
        self.assertEqual(self.files["again", "load1.txt"], load)
        self.assertEqual(self.files["again", "heap1.txt"], report)

    def test_the_load_log_gives_each_extensions_version_and_a_container_without_one_still_loads(self):
        load = self.load("items")
        version = re.escape(json.loads((EXTENSIONS / "album-artists/extension.json").read_text())["version"])
        self.assertRegex(load, rf"(?im)^load album-artists\.rbx version {version}: API {API}, ")
        self.assertRegex(load, rf"(?im)^load oldhello\.rbx: API {API}, 1 hook, \d+ bytes at 0x1[0-9a-f]+,"
                               rf" sum 0x[0-9a-f]{{1,8}}$")

    def test_two_extensions_add_items_to_one_menu_through_the_core(self):
        load = self.load("items")
        self.assertIn("album-artists: Music has Album Artists after Artists", load)
        self.assertIn("hello: Music ends with Hello", load)
        self.assertIn("menu 0x25ee: 2 of 2 items added, 10 items", load)
        self.assertEqual(screen_rows((WORK / "items/music-end.png").read_bytes(), range(128)), MUSIC_END_SCREEN)
        self.assertIn("hello: Hello chosen", load)

    def test_an_extension_setting_shows_its_value_and_changes_it_on_select(self):
        load = self.load("setting")
        self.assertIn("setting: Stub Setting after Sound Check, Off", load)
        self.assertIn("menu 0x278d: 1 of 1 item added, 16 items", load)
        self.assertIn("setting: On, saved", load)
        self.assertEqual(screen_rows((WORK / "setting/off.png").read_bytes(), range(128)), SETTING_OFF_SCREEN)
        self.assertEqual(screen_rows((WORK / "setting/on.png").read_bytes(), range(128)), SETTING_ON_SCREEN)
        self.assertEqual(self.files["setting", "setting.set"], SETTING_FILE_ON)

    def test_extension_strings_show_with_another_language_chosen(self):
        load = self.load("french")
        self.assertIn("menu 0x25ee: 2 of 2 items added, 10 items", load)
        self.assertEqual(screen_rows((WORK / "french/music-end.png").read_bytes(), range(128)), MUSIC_END_FRENCH)
        self.assertIn("hello: Hello chosen", load)

    def test_the_report_samples_boot_import_and_ticks_with_plausible_values(self):
        report = self.report("plain")
        self.assertIn("power: battery", report)
        self.assertRegex(report, r"iram 0x4000601c: 0x[0-9a-f]+\n")
        imp = re.search(r"(?m)^import: (\d+) ms$", report)
        self.assertIsNotNone(imp, report)
        s = samples(report)
        events = [x["event"] for x in s]
        self.assertEqual(events[:2], ["boot", "tick"], report)
        self.assertGreaterEqual(events.count("tick"), 2, report)
        boot, tick = s[0], s[1]
        n = lambda x, k: int(x[k])
        # The loader and boot sample run after Apple's import and cache fill, so free heap is already ~1.9 MB and
        # cache_blocks is nonzero from the first sample (ticket 0292).
        self.assertGreaterEqual(n(boot, "ms"), int(imp[1]), report)
        self.assertLess(n(boot, "free"), 4_000_000, report)
        self.assertGreater(n(boot, "cache_blocks"), 0, report)
        self.assertLess(n(tick, "free"), 4_000_000, report)
        self.assertGreaterEqual(n(tick, "ms"), 9_000)
        for x in s:
            self.assertIn(n(x, "regions"), (1, 2, 3), report)
            self.assertGreater(n(x, "free_blocks"), 0, f"the free list walk failed: {report}")
            self.assertLessEqual(n(x, "largest"), n(x, "free_sum"), report)
            self.assertLessEqual(n(x, "free_sum"), n(x, "free"), report)
        self.assertRegex(report, re.compile(r"0x10530d2\w\+0x1acf2\w+"))


if __name__ == "__main__":
    unittest.main(verbosity=2)
