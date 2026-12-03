#!/usr/bin/env python3
"""End-to-end check of the core in rainbow-emu.

    python3 core/test_e2e.py

Builds the core, builds a firmware area with it through the installer's command line, boots that area in
rainbow-emu on a 100-track testlib disk holding RainbOS/hello.txt, once with Menu+Play held from reset, once
without and once on USB power, and reads RainbOS/heap.txt back off each disk. Needs Apple's Firmware-4.3.1.1, which is not in this
repository, and built copies of rainbow-emu, the installer and testlib. Paths come from these variables:

    RAINBOW_STOCK      Firmware-4.3.1.1 (default ~/ipod-research/4g-mono/stock/Firmware-4.3.1.1)
    RAINBOW_EMU        rainbow-emu (default ~/code/rainbow-emu/target/release/rainbow-emu)
    RAINBOW_INSTALLER  rainbow-installer (default ~/code/rainbow-ipod-installer/src-tauri/target/release/...)

Everything it writes goes under build/e2e.
"""

import os
import re
import subprocess
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
HOME = Path.home()
STOCK = Path(os.environ.get("RAINBOW_STOCK", HOME / "ipod-research/4g-mono/stock/Firmware-4.3.1.1"))
EMU = Path(os.environ.get("RAINBOW_EMU", HOME / "code/rainbow-emu/target/release/rainbow-emu"))
INSTALLER = Path(os.environ.get(
    "RAINBOW_INSTALLER", HOME / "code/rainbow-ipod-installer/src-tauri/target/release/rainbow-installer"))
TESTLIB = REPO / "tools/testlib/target/release/testlib"
WORK = REPO / "build/e2e"
# The development player's firmware partition, 80,262 sectors.
AREA_BYTES = 80_262 * 512
HELLO = b"hello, player\n"
RUN = "wait 25s\n"
HELD = "down menu\ndown play\nwait 2s\nup menu\nup play\n" + RUN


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

        cls.reports, cls.logs = {}, {}
        runs = {}
        for name, script, power in (("held", HELD, "battery"), ("plain", RUN, "battery"), ("usb", RUN, "usb")):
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
            r = subprocess.run([str(TESTLIB), "cat", str(WORK / f"{name}.img"), "RainbOS/heap.txt"],
                               capture_output=True, text=True)
            cls.reports[name] = r.stdout if r.returncode == 0 else None

    def report(self, name):
        r = self.reports[name]
        self.assertIsNotNone(r, f"no RainbOS/heap.txt on the {name} disk\n{self.logs[name]}")
        return r

    def test_the_installer_builds_the_core_into_the_image_and_moves_aupd(self):
        self.assertIn("RainbOS core M1", self.installer)
        self.assertIn("aupd moves at 0x367800", self.installer)

    def test_both_runs_finish_their_scripts(self):
        for name, log in self.logs.items():
            self.assertIn("end of script", log, name)

    def test_the_safe_boot_check_sees_menu_and_play_only_when_held(self):
        self.assertIn("safe boot: held (buttons 0x18", self.report("held"))
        self.assertIn("safe boot: not held (buttons 0x0", self.report("plain"))

    def test_nothing_is_written_on_external_power_where_a_host_may_have_the_volume(self):
        self.assertIsNone(self.reports["usb"], self.reports["usb"])

    def test_the_core_reads_the_file_through_apples_file_layer(self):
        self.assertIn('read RainbOS\\hello.txt: 14 bytes "hello, player."', self.report("plain"))

    def test_the_report_samples_boot_import_and_ticks_with_plausible_values(self):
        report = self.report("plain")
        self.assertIn("power: battery", report)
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
