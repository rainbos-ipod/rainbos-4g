#!/usr/bin/env python3
"""End-to-end check of the core and the extension loader in rainbow-emu.

    python3 core/test_e2e.py

Builds the core and the hello extension, builds a firmware area with the core through the installer's command
line, and boots it in rainbow-emu on 100-track testlib disks holding RainbOS/hello.txt. One disk has no
extensions. The extension disk holds, in RainbOS/ext, hello, a second copy of hello that hooks the same site, a
copy marked API 2.0, and two malformed copies: one cut short and one whose header claims 2^30 relocations. The
bad-site disk holds no hello, only a copy expecting another instruction at its site and a copy that hooks its
site twice. The runs: the extension disk with and without Menu+Play held from reset, the bad-site disk, the plain
disk, and the plain disk on USB power. Each run opens the About screen and saves it; the test reads
RainbOS/heap.txt and RainbOS/load.txt back off each disk. A sixth run boots a disk holding hello and the
research/0035-menu-function extension, chooses Music, Composers three times and runs on through two more ticks; a
seventh boots the disk it saved and checks that heap1.txt and load1.txt keep that session's logs. Needs Apple's
Firmware-4.3.1.1, which is not in this repository, and built copies of rainbow-emu, the installer and testlib.
paths.py finds them, through these variables:

    RAINBOW_STOCK      Firmware-4.3.1.1 (default ~/ipod-research/4g-mono/stock/Firmware-4.3.1.1)
    RAINBOW_EMU        rainbow-emu (default ~/code/rainbow-emu/target/release/rainbow-emu)
    RAINBOW_INSTALLER  rainbow-installer (default ~/code/rainbow-ipod-installer/src-tauri/target/release/...)

Everything it writes goes under build/e2e.
"""

import hashlib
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
from paths import EMU, INSTALLER, REPO, STOCK, TESTLIB  # noqa: E402

WORK = REPO / "build/e2e"
# The development player's firmware partition, 80,262 sectors.
AREA_BYTES = 80_262 * 512
HELLO = b"hello, player\n"
# Choose English, then Settings, then About, and keep running long enough for the report's ticks.
RUN = ("wait 12s\npress select\nwait 1s\nturn 9\nwait 500ms\nturn 9\nwait 500ms\npress select\nwait 1s\n"
       "press select\nwait 1s\nscreenshot about.png\nwait 9s\n")
# Both start with the same 2 s, so that the screens they save can be compared.
HELD = "down menu\ndown play\nwait 2s\nup menu\nup play\n" + RUN
PLAIN = "wait 2s\n" + RUN
# Choose English, then Music, highlight Composers and choose it 3 times, ending about 17 s after reset; then keep
# running through the ticks at about 20 s and 30 s.
MENU = ("wait 12s\npress select\nwait 1s\npress select\nwait 1s\n" + "turn 9\nwait 300ms\n" * 5 + "turn -9\nwait 300ms\n"
        + "press select\nwait 1s\n" * 3 + "screenshot composers.png\nwait 15s\n")
MENU_PRESSES_MS = 17_000
# The next boot of the same disk, left until its first tick, as when a try at disk mode boots the menus instead.
AGAIN = "wait 12s\n"
# The container: API major at 4, hook count at 0x14, relocation count at 0x18, hooks of 36 bytes from 0x30, each
# with its expected instruction at +28.
API_MAJOR_AT = 4
HOOKS_AT = 0x14
RELOCS_AT = 0x18
HEADER = 0x30
HOOK = 36
FIRST_HOOK_EXPECT_AT = HEADER + 28
# The About screen's Version row, rows 93 to 107 of the screen, as hello draws it: the SHA-256 of the pixels,
# recorded from a run whose screenshot was checked by eye. Only the hash is kept.
VERSION_ROWS = range(93, 108)
VERSION_ROW_RAINBOS = "8d6e7cebdc03e69cd561fec639ecb0114c6bfbb763bf436df0aca51bd990a520"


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
    return screen_rows(png, VERSION_ROWS)


def samples(report):
    out = []
    for line in report.splitlines():
        if line.startswith("event="):
            out.append({k: v for k, v in (f.split("=", 1) for f in line.split() if "=" in f)})
    return out


class CoreInEmulator(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        for p in (STOCK, EMU, INSTALLER, TESTLIB):
            if not p.exists():
                raise unittest.SkipTest(f"{p} is missing; see the docstring")
        WORK.mkdir(parents=True, exist_ok=True)
        cls.build = run(sys.executable, HERE / "build.py", "--stock", STOCK)
        patch = REPO / "build/core/rainbos-core.json"
        run(sys.executable, HERE / "build_ext.py", "--stock", STOCK, REPO / "extensions/hello")
        run(sys.executable, HERE / "build_ext.py", "--stock", STOCK, "--out", WORK, REPO / "research/0035-menu-function")
        hello = (REPO / "build/ext/hello.rbx").read_bytes()
        cls.stock_site = struct.unpack_from("<I", hello, FIRST_HOOK_EXPECT_AT)[0]
        api2 = bytearray(hello)
        struct.pack_into("<H", api2, API_MAJOR_AT, 2)
        badsite = bytearray(hello)
        struct.pack_into("<I", badsite, FIRST_HOOK_EXPECT_AT, cls.stock_site ^ 1)
        twice = bytearray(hello[:HEADER + HOOK] + hello[HEADER:])
        struct.pack_into("<I", twice, HOOKS_AT, 2)
        huge = bytearray(hello)
        struct.pack_into("<I", huge, RELOCS_AT, 1 << 30)
        containers = {"hello.rbx": hello, "hello2.rbx": hello, "api2.rbx": api2, "cut.rbx": hello[:len(hello) // 2],
                      "big.rbx": huge, "badsite.rbx": badsite, "twice.rbx": twice}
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

        (WORK / "hello.txt").write_bytes(HELLO)
        disk = WORK / "lib100.img"
        run(TESTLIB, "--tracks", 100, "--add", f"RainbOS/hello.txt={WORK / 'hello.txt'}", "--out", disk)
        # testlib lists a folder by name, so the malformed copies come before hello and find its site free.
        disks = {"ext": ("big.rbx", "cut.rbx", "hello.rbx", "hello2.rbx", "api2.rbx"),
                 "bad": ("badsite.rbx", "twice.rbx"), "menu": ("hello.rbx", "menu.rbx")}
        for d, names in disks.items():
            run(TESTLIB, "--tracks", 100, "--add", f"RainbOS/hello.txt={WORK / 'hello.txt'}",
                *(a for n in names for a in ("--add", f"RainbOS/ext/{n}={WORK / n}")), "--out", WORK / f"lib100-{d}.img")
        ext_disk, bad_disk = WORK / "lib100-ext.img", WORK / "lib100-bad.img"

        cls.reports, cls.loads, cls.logs, cls.files = {}, {}, {}, {}

        def start(name, script, power, disk):
            (WORK / f"{name}.txt").write_text(script)
            out = WORK / name
            shutil.rmtree(out, ignore_errors=True)
            (WORK / f"{name}.img").unlink(missing_ok=True)
            out.mkdir()
            return subprocess.Popen(
                [str(EMU), "--firmware", str(area), "--disk", str(disk), "--board", "0x50013", "--quiet", "--power", power,
                 "--script", str(WORK / f"{name}.txt"), "--out", str(out), "--save-disk", str(WORK / f"{name}.img")],
                stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)

        def finish(name, p):
            output = p.communicate()[0]
            log = WORK / name / "run.log"
            cls.logs[name] = output + (log.read_text() if log.exists() else "")
            for path in ("heap.txt", "load.txt", "heap1.txt", "load1.txt"):
                text = None
                if (WORK / f"{name}.img").exists():
                    r = subprocess.run([str(TESTLIB), "cat", str(WORK / f"{name}.img"), f"RainbOS/{path}"],
                                       capture_output=True, text=True)
                    text = r.stdout if r.returncode == 0 else None
                cls.files[name, path] = text
            cls.reports[name], cls.loads[name] = cls.files[name, "heap.txt"], cls.files[name, "load.txt"]

        runs = {name: start(name, script, power, disk) for name, script, power, disk in (
            ("held", HELD, "battery", ext_disk), ("ext", PLAIN, "battery", ext_disk), ("bad", PLAIN, "battery", bad_disk),
            ("plain", PLAIN, "battery", disk), ("usb", PLAIN, "usb", disk),
            ("menu", MENU, "battery", WORK / "lib100-menu.img"))}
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

    def test_nothing_is_written_on_external_power_where_a_host_may_have_the_volume(self):
        self.assertIsNone(self.reports["usb"], self.reports["usb"])

    def test_the_extension_loads_and_the_about_screen_shows_rainbos(self):
        self.assertRegex(self.load("ext"), r"(?im)^load hello2?\.rbx: API 1\.0, 1 hook, \d+ bytes at 0x1[0-9a-f]+$")
        self.assertIn("hook about_version at 0x766c4", self.load("ext"))
        self.assertEqual(version_row(self.about("ext")), VERSION_ROW_RAINBOS)

    def test_holding_menu_and_play_boots_stock_behaviour_with_no_extension_loaded(self):
        load = self.load("held")
        self.assertIn("safe boot: held, no extensions loaded", load)
        self.assertNotIn("load ", load)
        self.assertEqual(version_row(self.about("held")), version_row(self.about("plain")))

    def test_an_extension_whose_hook_site_holds_another_instruction_is_refused(self):
        self.assertRegex(self.load("bad"), rf"(?im)^refuse badsite\.rbx: about_version at 0x766c4 holds "
                                           rf"{self.stock_site:#x}, not {self.stock_site ^ 1:#x}$")
        self.assertEqual(version_row(self.about("bad")), version_row(self.about("plain")))

    def test_an_extension_that_hooks_one_site_twice_is_refused(self):
        self.assertRegex(self.load("bad"), r"(?im)^refuse twice\.rbx: two hooks at about_version at 0x766c4$")

    def test_a_second_extension_hooking_a_taken_site_is_refused(self):
        load = self.load("ext")
        first = re.search(r"(?im)^load (hello2?\.rbx):", load)
        self.assertIsNotNone(first, load)
        second = "HELLO2.RBX" if first.group(1).upper() == "HELLO.RBX" else "HELLO.RBX"
        self.assertRegex(load, rf"(?im)^refuse {second}: about_version at 0x766c4 is taken by {first.group(1)}$")

    def test_an_extension_built_for_another_api_major_version_is_refused(self):
        self.assertRegex(self.load("ext"), r"(?im)^refuse api2\.rbx: built for API 2\.0, the core has 1\.0$")

    def test_malformed_containers_are_refused_without_a_crash(self):
        load = self.load("ext")
        self.assertRegex(load, r"(?im)^refuse cut\.rbx: ")
        self.assertRegex(load, r"(?im)^refuse big\.rbx: ")
        self.assertIn("end of script", self.logs["ext"])
        self.assertEqual(version_row(self.about("ext")), VERSION_ROW_RAINBOS)

    def test_the_core_and_extension_builds_are_reproducible(self):
        def build(out):
            run(sys.executable, HERE / "build.py", "--stock", STOCK, "--out", out / "core")
            run(sys.executable, HERE / "build_ext.py", "--stock", STOCK, "--out", out / "ext", REPO / "extensions/hello")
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

    def test_the_report_samples_boot_import_and_ticks_with_plausible_values(self):
        report = self.report("plain")
        self.assertIn("power: battery", report)
        self.assertRegex(report, r"iram 0x4000601c: 0x[0-9a-f]+\n")
        s = samples(report)
        events = [x["event"] for x in s]
        self.assertEqual(events[:2], ["boot", "import"], report)
        self.assertGreaterEqual(events.count("tick"), 2, report)
        boot, imported, tick = s[0], s[1], s[2]
        n = lambda x, k: int(x[k])
        # 0041 measured 27.2 MB free at the parse driver, 26.8 MB after the import and 1.9 MB once the menus are up.
        self.assertGreater(n(boot, "free"), 20_000_000, report)
        self.assertLess(n(imported, "free"), n(boot, "free"), report)
        self.assertLess(n(tick, "free"), 4_000_000, report)
        self.assertGreater(n(tick, "allocs"), n(boot, "allocs"), report)
        self.assertLess(n(boot, "ms"), n(imported, "ms"))
        self.assertGreaterEqual(n(tick, "ms"), 9_000)
        for x in s:
            self.assertIn(n(x, "regions"), (1, 2, 3), report)
            self.assertGreater(n(x, "free_blocks"), 0, f"the free list walk failed: {report}")
            self.assertLessEqual(n(x, "largest"), n(x, "free_sum"), report)
            self.assertLessEqual(n(x, "free_sum"), n(x, "free"), report)
        self.assertRegex(report, re.compile(r"0x10530d2\w\+0x1acf2\w+"))


if __name__ == "__main__":
    unittest.main(verbosity=2)
