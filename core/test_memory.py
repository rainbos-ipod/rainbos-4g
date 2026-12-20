#!/usr/bin/env python3
"""End-to-end check in rainbow-emu that the core tells flash from a hard disk and leaves the cache to Apple.

    python3 core/test_memory.py

Apple's cache, filled by 0x31c9c just after the import, asks for 128 blocks of 256 KiB and takes all of the heap
but about 2 MiB (docs/research/heap-at-run-time.md). The core names the drive in its
report, RainbOS/heap.txt, after the power line, and every sample carries cache_blocks, the blocks the cache got. The
core does not change the cache's size on any disk: a smaller cache for flash is the flash-cache extension's job
(installer ticket 0131). The flash-cache runs this file had for ticket 0037 (an audiobook, 30,000 tracks and a
12.7 MB AAC song with moov last) are in rainbos-4g commit 0cd1000.

Builds the core and a firmware area as core/test_e2e.py does, then boots it in rainbow-emu three times at once:

- flash: 100 tracks on a drive reporting an iFlash adapter (--disk-kind flash), through the menus and three ticks.
- hdd: the same disk and inputs on the default drive, a Toshiba MK2004GAL.
- safe: flash, with Menu and Play held from reset for safe boot.

Takes about a minute. Needs what core/test_e2e.py needs, found the same way by core/paths.py. Everything it writes
goes under build/memory.
"""

import shutil
import subprocess
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from paths import EMU, INSTALLER, REPO, STOCK, TESTLIB  # noqa: E402
from test_e2e import AREA_BYTES, run, samples  # noqa: E402

WORK = REPO / "build/memory"
# Choose English, then run through the ticks at about 10, 20 and 30 s.
MENU = "wait 12s\npress select\nwait 1s\nscreenshot menu.png\nwait 20s\n"
# MENU with Menu and Play held from reset, the safe boot combination.
SAFE = "down menu\ndown play\nwait 2s\nup menu\nup play\n" + MENU


def header(report):
    return report.split("event=", 1)[0]


class MemoryInEmulator(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        for p in (STOCK, EMU, INSTALLER, TESTLIB):
            if not p.exists():
                raise unittest.SkipTest(f"{p} is missing; see core/test_e2e.py")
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

        # The core writes its report only into an existing RainbOS folder.
        hello = WORK / "hello.txt"
        hello.write_bytes(b"hello, player\n")
        add = ("--add", f"RainbOS/hello.txt={hello}")
        disks = {"lib100": ("--tracks", 100, "--audio")}
        for name, options in disks.items():
            run(TESTLIB, *options, *add, "--out", WORK / f"{name}.img")

        def start(name, script, kind, disk):
            (WORK / f"{name}.txt").write_text(script)
            out = WORK / name
            shutil.rmtree(out, ignore_errors=True)
            (WORK / f"{name}.img").unlink(missing_ok=True)
            out.mkdir()
            return subprocess.Popen(
                [str(EMU), "--firmware", str(area), "--disk", str(WORK / f"{disk}.img"), "--board", "0x50013",
                 "--quiet", "--power", "battery", "--disk-kind", kind, "--script", str(WORK / f"{name}.txt"),
                 "--out", str(out), "--save-disk", str(WORK / f"{name}.img")],
                stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)

        cls.logs, cls.reports = {}, {}
        plan = [("flash", MENU, "flash", "lib100"), ("hdd", MENU, "hdd", "lib100"), ("safe", SAFE, "flash", "lib100")]
        runs = {name: start(name, script, kind, disk) for name, script, kind, disk in plan}
        for name, p in runs.items():
            output = p.communicate(timeout=900)[0]
            log = WORK / name / "run.log"
            cls.logs[name] = output + (log.read_text() if log.exists() else "")
            r = subprocess.run([str(TESTLIB), "cat", str(WORK / f"{name}.img"), "RainbOS/heap.txt"],
                               capture_output=True, text=True)
            cls.reports[name] = r.stdout if r.returncode == 0 else None
            (WORK / name / "heap.txt").write_text(r.stdout)
            # The disks are large; only the report is needed.
            (WORK / f"{name}.img").unlink(missing_ok=True)

    def report(self, name):
        r = self.reports[name]
        self.assertIsNotNone(r, f"no RainbOS/heap.txt on the {name} disk\n{self.logs[name]}")
        self.assertIn("end of script", self.logs[name], name)
        return r

    def ticks(self, name, after_ms=0):
        return [x for x in samples(self.report(name)) if x["event"] == "tick" and int(x["ms"]) > after_ms]

    def assert_apples_cache(self, name, disk):
        report = self.report(name)
        self.assertRegex(header(report), r"power: [^\n]*\ndisk: " + disk + r"\n")
        self.assertNotIn("cache request", report)
        s = samples(report)
        self.assertEqual([(x["event"], x.get("cache_blocks")) for x in s[:2]], [("boot", "0"), ("import", "0")], report)
        ticks = self.ticks(name)
        self.assertGreaterEqual(len(ticks), 2, report)
        counts = {tick["cache_blocks"] for tick in ticks}
        # The cache is sized once, at its fill, and never resized: the count Apple's driver reports is the same at
        # every tick (ticket 0291). A count that moves would mean the driver takes blocks back or asks for more.
        self.assertEqual(len(counts), 1, report)
        for tick in ticks:
            # 95 blocks at 100 tracks in the research.
            self.assertGreaterEqual(int(tick["cache_blocks"]), 90, report)
            self.assertLessEqual(int(tick["cache_blocks"]), 96, report)
            self.assertLess(int(tick["free"]), 3_000_000, report)
        return report

    def test_flash_keeps_apples_cache(self):
        self.assert_apples_cache("flash", r'flash, model "iFlash SD", firmware "iFlash85"')

    def test_a_hard_disk_keeps_apples_cache(self):
        self.assert_apples_cache("hdd", r'hard disk, model "TOSHIBA MK2004GAL", firmware "JC102A"')

    def test_flash_in_safe_boot_keeps_apples_cache(self):
        report = self.assert_apples_cache("safe", r'flash, model "iFlash SD", firmware "iFlash85"')
        self.assertIn("safe boot: held", header(report))

if __name__ == "__main__":
    unittest.main(verbosity=2)
