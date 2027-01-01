#!/usr/bin/env python3
"""Each extension's memory in the core's report, in rainbow-emu (ticket 0100).

    python3 core/test_ext_memory.py

Builds the core and every MVP extension, and boots one 100-track testlib disk holding all of them. The run chooses
English, opens Music > Album Artists, so Album Artists builds its table, and runs on through the ticks at 20 s and
30 s. The test reads RainbOS/heap.txt and RainbOS/load.txt back off the disk and checks that every extension loads;
that the report's header gives the core's image and .bss and, for each extension, its image, .bss and trampolines
as its container says, its block and where the block lives; and that every sample gives each extension's heap now
and at most, the core's, and RainBOS's total, which adds up from them and is part of Apple's used bytes. It prints
the figures.

Needs what core/test_e2e.py needs, found the same way by core/paths.py. Everything it writes goes under
build/ext-memory.
"""

import json
import re
import shutil
import struct
import subprocess
import sys
import unittest

from paths import BUILD_EXT, EMU, EXTENSIONS, INSTALLER, REPO, SDK, STOCK, TESTLIB
from build_ext import api_version
from test_e2e import AREA_BYTES, HERE, run, samples

WORK = REPO / "build/ext-memory"
MVP = ("album-art", "album-artists", "album-mix", "crossfeed", "custom-eq", "gapless", "hold-menu", "up-next")
# The trampoline the loader builds for each hook, hooks.S's ext_trampoline.
TRAMPOLINE_BYTES = 52
# The core's buffer for moving the earlier boots' logs, REPORT_BYTES: 72 lines of 512.
REPORT_BYTES = 72 * 512
# Choose English, then Music; spend the wheel's first four positions and go down two rows to Album Artists; open it
# and stay through the ticks at 20 s and 30 s.
SCRIPT = ("wait 12s\npress select\nwait 1s\npress select\nwait 1s\nturn 4\nwait 300ms\n" + "turn 5\nwait 300ms\n" * 2
          + "press select\nwait 1s\nscreenshot album-artists.png\nwait 20s\n")


def held(value):
    now, most = value.split("/")
    return int(now), int(most)


def ext_lines(report):
    """The report header's line for each extension, by ID."""
    out = {}
    for m in re.finditer(r"(?m)^ext (\S+): (.*)$", report):
        fields = dict(f.split("=", 1) for f in m[2].split())
        out[fields["id"]] = dict(fields, file=m[1])
    return out


class ExtensionMemoryInEmulator(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        for p in (STOCK, EMU, INSTALLER, TESTLIB, EXTENSIONS):
            if not p.exists():
                raise unittest.SkipTest(f"{p} is missing; see core/test_e2e.py")
        WORK.mkdir(parents=True, exist_ok=True)
        run(sys.executable, HERE / "build.py", "--stock", STOCK, "--out", WORK / "core")
        cls.containers = {}
        for name in MVP:
            run(sys.executable, *BUILD_EXT, "--stock", STOCK, "--out", WORK, EXTENSIONS / name)
            cls.containers[name] = (WORK / f"{name}.rbx").read_bytes()
        stock_area = WORK / "stock-area.bin"
        stock_area.write_bytes(STOCK.read_bytes().ljust(AREA_BYTES, b"\0"))
        base = WORK / "base.bin"
        for p in (base, base.with_name(base.name + ".json")):
            p.unlink(missing_ok=True)
        run(INSTALLER, "backup", "--file", stock_area, "--out", base)
        area = WORK / "area.bin"
        run(INSTALLER, "build", "--stock", STOCK, "--base", base, "--patch", WORK / "core/rainbos-core.json",
            "--out", area)
        disk = WORK / "lib100-mvp.img"
        run(TESTLIB, "--tracks", 100, *(a for n in MVP for a in ("--add", f"RainbOS/ext/{n}.rbx={WORK / n}.rbx")),
            "--out", disk)
        (WORK / "mvp.txt").write_text(SCRIPT)
        out = WORK / "mvp"
        shutil.rmtree(out, ignore_errors=True)
        out.mkdir()
        saved = WORK / "mvp.img"
        saved.unlink(missing_ok=True)
        r = subprocess.run(
            [str(EMU), "--firmware", str(area), "--disk", str(disk), "--board", "0x50013", "--quiet", "--power",
             "battery", "--script", str(WORK / "mvp.txt"), "--out", str(out), "--save-disk", str(saved)],
            capture_output=True, text=True)
        cls.log = r.stdout + r.stderr + ((out / "run.log").read_text() if (out / "run.log").exists() else "")
        cls.files = {}
        for path in ("heap.txt", "load.txt"):
            c = subprocess.run([str(TESTLIB), "cat", str(saved), f"RainbOS/{path}"], capture_output=True, text=True)
            cls.files[path] = c.stdout if c.returncode == 0 else None

    def report(self):
        self.assertIsNotNone(self.files["heap.txt"], self.log)
        return self.files["heap.txt"]

    def load(self):
        self.assertIsNotNone(self.files["load.txt"], self.log)
        return self.files["load.txt"]

    def test_the_run_finishes_its_script_and_every_mvp_extension_loads(self):
        self.assertIn("end of script", self.log)
        load = self.load()
        self.assertNotIn("refuse ", load)
        major, minor = api_version(SDK)
        for name in MVP:
            version = json.loads((EXTENSIONS / name / "extension.json").read_text())["version"]
            self.assertRegex(load, rf"(?im)^load {name}\.rbx version {re.escape(version)}: API {major}\.{minor}, ")

    def test_the_report_is_format_3_and_gives_the_core_s_image_and_bss(self):
        report = self.report()
        self.assertTrue(report.startswith("RainbOS 4G core heap report, format 3\n"), report)
        m = re.search(r"(?m)^core: image=(\d+) bss=(\d+) at=0x356f20 where=static", report)
        self.assertIsNotNone(m, report)
        print(f"core: image {m[1]} bytes, bss {m[2]} bytes, after Apple's image")
        self.assertGreater(int(m[1]), 0)
        self.assertGreater(int(m[2]), REPORT_BYTES)

    def test_each_extension_s_code_static_data_and_block_are_as_its_container_says(self):
        lines = ext_lines(self.report())
        self.assertEqual(sorted(lines), sorted(MVP))
        for name in MVP:
            with self.subTest(extension=name):
                c = self.containers[name]
                image, bss = struct.unpack_from("<II", c, 8)
                (hooks,) = struct.unpack_from("<I", c, 0x14)
                x = lines[name]
                self.assertEqual(x["file"].lower(), f"{name}.rbx")
                self.assertEqual(int(x["image"]), image)
                self.assertEqual(int(x["bss"]), bss)
                self.assertEqual(int(x["trampolines"]), hooks * TRAMPOLINE_BYTES)
                self.assertEqual(int(x["block"]), image + bss + hooks * TRAMPOLINE_BYTES)
                self.assertRegex(x["at"], r"^0x1[0-9a-f]{7}$")
                # The loader runs at the parse driver's exit, after Apple's read-ahead cache has taken its blocks.
                self.assertEqual(x["where"], "heap")

    def test_every_sample_gives_each_extension_s_heap_and_the_core_s_and_they_add_up(self):
        report = self.report()
        lines = ext_lines(report)
        s = samples(report)
        self.assertGreaterEqual([x["event"] for x in s].count("tick"), 2, report)
        for x in s:
            with self.subTest(event=x["event"], ms=x["ms"]):
                core_now, core_most = held(x["core_heap"])
                total = core_now + sum(int(e["block"]) for e in lines.values())
                for name in MVP:
                    now, most = held(x[f"ext.{name}"])
                    self.assertLessEqual(now, most)
                    total += now
                if "other" in x:
                    total += held(x["other"])[0]
                self.assertEqual(int(x["rainbos_heap"]), total)
                self.assertLess(total, int(x["used"]))
                # The loader's file buffers, and after the boot sample the move of the earlier boots' logs, are
                # given back at boot.
                self.assertEqual(core_now, 0)
                # The buffer holds a container less its header and its version trailer.
                self.assertGreaterEqual(core_most, len(self.containers["album-art"]) - 0x30 - 8 if x["event"] == "boot"
                                        else REPORT_BYTES)
                self.assertNotIn("other", x, "every counted block is tied to an extension or the core")

    def test_album_artists_holds_its_tables_once_its_list_has_opened(self):
        last = samples(self.report())[-1]
        now, most = held(last["ext.album-artists"])
        self.assertGreater(now, 0)
        self.assertGreaterEqual(most, now)

    def test_figures(self):
        report = self.report()
        lines, last = ext_lines(report), samples(report)[-1]
        print(f"at {last['ms']} ms: rainbos_heap {last['rainbos_heap']}, core_heap {last['core_heap']}, "
              f"Apple's used {last['used']}, free {last['free']}, cache_blocks {last['cache_blocks']}")
        for name in MVP:
            x = lines[name]
            print(f"{name}: image {x['image']}, bss {x['bss']}, trampolines {x['trampolines']}, block {x['block']} "
                  f"({x['where']}), heap now/most {last[f'ext.{name}']}")


if __name__ == "__main__":
    unittest.main(verbosity=2)
