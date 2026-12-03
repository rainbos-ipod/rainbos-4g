#!/usr/bin/env python3
"""End-to-end check of the core and the extension loader in rainbow-emu.

    python3 core/test_e2e.py

Builds the core and the hello extension, builds a firmware area with the core through the installer's command
line, and boots that area in rainbow-emu on 100-track testlib disks holding RainbOS/hello.txt. One disk has no
extensions. The other holds, in RainbOS/ext, the hello extension and two copies of it changed to be refused: one
expects a different instruction at its hook site, one was built for API 2.0. The runs: the extension disk with
and without Menu+Play held from reset, the plain disk, and the plain disk on USB power. Each run opens the About
screen and saves it; the test reads RainbOS/heap.txt and RainbOS/load.txt back off each disk. Needs Apple's
Firmware-4.3.1.1, which is not in this repository, and built copies of rainbow-emu, the installer and testlib.
paths.py finds them, through these variables:

    RAINBOW_STOCK      Firmware-4.3.1.1 (default ~/ipod-research/4g-mono/stock/Firmware-4.3.1.1)
    RAINBOW_EMU        rainbow-emu (default ~/code/rainbow-emu/target/release/rainbow-emu)
    RAINBOW_INSTALLER  rainbow-installer (default ~/code/rainbow-ipod-installer/src-tauri/target/release/...)

Everything it writes goes under build/e2e.
"""

import hashlib
import re
import struct
import subprocess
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
# The container header: magic, API major and minor, then the first hook's site name and its expected instruction.
API_MAJOR_AT = 4
FIRST_HOOK_EXPECT_AT = 0x30 + 28


def run(*cmd):
    r = subprocess.run([str(c) for c in cmd], capture_output=True, text=True)
    if r.returncode != 0:
        raise AssertionError(f"{' '.join(map(str, cmd))} failed:\n{r.stdout}{r.stderr}")
    return r.stdout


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
        hello = (REPO / "build/ext/hello.rbx").read_bytes()
        api2 = bytearray(hello)
        struct.pack_into("<H", api2, API_MAJOR_AT, 2)
        badsite = bytearray(hello)
        (expect,) = struct.unpack_from("<I", badsite, FIRST_HOOK_EXPECT_AT)
        struct.pack_into("<I", badsite, FIRST_HOOK_EXPECT_AT, expect ^ 1)
        for name, data in (("hello.rbx", hello), ("api2.rbx", api2), ("badsite.rbx", badsite)):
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
        ext_disk = WORK / "lib100-ext.img"
        run(TESTLIB, "--tracks", 100, "--add", f"RainbOS/hello.txt={WORK / 'hello.txt'}",
            *(a for n in ("hello.rbx", "api2.rbx", "badsite.rbx") for a in ("--add", f"RainbOS/ext/{n}={WORK / n}")),
            "--out", ext_disk)

        cls.reports, cls.loads, cls.logs = {}, {}, {}
        runs = {}
        for name, script, power, disk in (("held", HELD, "battery", ext_disk), ("ext", PLAIN, "battery", ext_disk),
                                          ("plain", PLAIN, "battery", disk), ("usb", PLAIN, "usb", disk)):
            (WORK / f"{name}.txt").write_text(script)
            out = WORK / name
            out.mkdir(exist_ok=True)
            runs[name] = subprocess.Popen(
                [str(EMU), "--firmware", str(area), "--disk", str(disk), "--board", "0x50013", "--quiet", "--power", power,
                 "--script", str(WORK / f"{name}.txt"), "--out", str(out), "--save-disk", str(WORK / f"{name}.img")],
                stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        for name, p in runs.items():
            output = p.communicate()[0]
            cls.logs[name] = output + (WORK / name / "run.log").read_text()
            for path, into in (("RainbOS/heap.txt", cls.reports), ("RainbOS/load.txt", cls.loads)):
                r = subprocess.run([str(TESTLIB), "cat", str(WORK / f"{name}.img"), path], capture_output=True, text=True)
                into[name] = r.stdout if r.returncode == 0 else None

    def report(self, name):
        r = self.reports[name]
        self.assertIsNotNone(r, f"no RainbOS/heap.txt on the {name} disk\n{self.logs[name]}")
        return r

    def load(self, name):
        r = self.loads[name]
        self.assertIsNotNone(r, f"no RainbOS/load.txt on the {name} disk\n{self.logs[name]}")
        return r

    def about(self, name):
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

    def test_the_extension_loads_and_changes_the_about_screen(self):
        self.assertRegex(self.load("ext"), r"(?im)^load hello\.rbx: API 1\.0, 1 hook, \d+ bytes at 0x1[0-9a-f]+$")
        self.assertIn("hook about_version at 0x766c4", self.load("ext"))
        self.assertNotEqual(self.about("ext"), self.about("plain"))

    def test_holding_menu_and_play_boots_stock_behaviour_with_no_extension_loaded(self):
        load = self.load("held")
        self.assertIn("safe boot: held, no extensions loaded", load)
        self.assertNotIn("load ", load)
        self.assertEqual(self.about("held"), self.about("plain"))

    def test_an_extension_whose_hook_site_holds_another_instruction_is_refused(self):
        self.assertRegex(self.load("ext"),
                         r"(?im)^refuse badsite\.rbx: about_version at 0x766c4 holds 0x[0-9a-f]+, not 0x[0-9a-f]+$")

    def test_an_extension_built_for_another_api_major_version_is_refused(self):
        self.assertRegex(self.load("ext"), r"(?im)^refuse api2\.rbx: built for API 2\.0, the core has 1\.0$")

    def test_the_core_and_extension_builds_are_reproducible(self):
        def build(out):
            run(sys.executable, HERE / "build.py", "--stock", STOCK, "--out", out / "core")
            run(sys.executable, HERE / "build_ext.py", "--stock", STOCK, "--out", out / "ext", REPO / "extensions/hello")
            return [hashlib.sha256((out / p).read_bytes()).hexdigest() for p in ("core/rainbos-core.json", "ext/hello.rbx")]
        self.assertEqual(build(WORK / "repro-a"), build(WORK / "repro-b"))

    def test_the_core_reads_the_file_through_apples_file_layer(self):
        self.assertIn('read RainbOS\\hello.txt: 14 bytes "hello, player."', self.report("plain"))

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
