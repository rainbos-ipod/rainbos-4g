#!/usr/bin/env python3
"""The load log's read sums, and the second read of a damaged file (ticket 0290), in rainbow-emu.

    python3 core/test_load_sums.py

The first read of an extension on the owner's Mac-formatted player came back as the wrong bytes while the file on
the volume was sound (tickets 0202, 0290). The core must name the sum of every read in RainbOS/load.txt and read
a file that fails the checks once more before it refuses it.

Builds the core and extensions/hello, then boots 20-track disks on both formats, FAT32 and HFS+, two each:

- clean: hello.rbx as built. Its load line ends with its read sum.
- damaged: the same file with the high bit set in its first relocation, so its header reads sound and a
  relocation falls outside the image. The refusal names the sums of two reads, equal here because the emulator
  always reads the same bytes, and it is the file's only refusal line: a file is never read a third time. The
  sums differ from the clean file's.

A first read that comes back wrong and a second that comes back clean is the player's boot window, which
rainbow-emu does not model; the recovered load line is checked on the owner's player (ticket 0202).

Needs what core/test_e2e.py needs, found the same way by core/paths.py. Everything it writes goes under
build/load-sums.
"""

import re
import shutil
import struct
import subprocess
import sys
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from paths import BUILD_EXT, EMU, INSTALLER, REPO, STOCK, TESTLIB  # noqa: E402
from test_e2e import AREA_BYTES, run  # noqa: E402

WORK = REPO / "build/load-sums"
HEADER = struct.Struct("<IHH5I20s")
HOOK_BYTES, RELOC_BYTES = 36, 4


def damaged_copy(src, dst):
    """The file with the high bit set in its first relocation: the header still reads sound."""
    data = bytearray(src.read_bytes())
    h = HEADER.unpack_from(data)
    n_hooks, n_relocs = h[6], h[7]
    assert n_relocs, "hello has relocations to damage"
    at = HEADER.size + n_hooks * HOOK_BYTES
    struct.pack_into("<I", data, at, struct.unpack_from("<I", data, at)[0] | 0x80000000)
    dst.write_bytes(bytes(data))
    return dst


class LoadSums(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        for p in (STOCK, EMU, INSTALLER, TESTLIB):
            if not p.exists():
                raise unittest.SkipTest(f"{p} is missing; see core/test_e2e.py")
        WORK.mkdir(parents=True, exist_ok=True)
        run(sys.executable, HERE / "build.py", "--stock", STOCK, "--out", WORK / "build-core")
        run(sys.executable, *BUILD_EXT, "--stock", STOCK, "--out", WORK, REPO / "extensions/hello")
        clean = WORK / "hello.rbx"
        damaged = damaged_copy(clean, WORK / "hello-damaged.rbx")

        stock_area = WORK / "stock-area.bin"
        stock_area.write_bytes(STOCK.read_bytes().ljust(AREA_BYTES, b"\0"))
        base = WORK / "base.bin"
        for p in (base, base.with_name(base.name + ".json")):
            p.unlink(missing_ok=True)
        run(INSTALLER, "backup", "--file", stock_area, "--out", base)
        cls.area = WORK / "area.bin"
        run(INSTALLER, "build", "--stock", STOCK, "--base", base, "--patch", WORK / "build-core/rainbos-core.json",
            "--out", cls.area)

        cls.logs = {}
        boots = [(fmt, kind, clean if kind == "clean" else damaged)
                 for fmt in ("fat32", "hfs") for kind in ("clean", "damaged")]

        def boot(fmt, kind, rbx):
            name = f"{fmt}-{kind}"
            disk = WORK / f"disk-{name}.img"
            run(TESTLIB, "--tracks", 20, "--format", fmt, "--add", f"RainbOS/ext/hello.rbx={rbx}", "--out", disk)
            out = WORK / name
            shutil.rmtree(out, ignore_errors=True)
            out.mkdir()
            (WORK / f"{name}.txt").write_text("wait 11s\n")
            p = subprocess.Popen(
                [str(EMU), "--firmware", str(cls.area), "--disk", str(disk), "--board", "0x50013", "--quiet",
                 "--power", "battery", "--script", str(WORK / f"{name}.txt"), "--out", str(out),
                 "--save-disk", str(WORK / f"{name}.booted.img")],
                stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
            output = p.communicate()[0]
            log = out / "run.log"
            cls.logs[name] = output + (log.read_text() if log.exists() else "")
            r = subprocess.run([str(TESTLIB), "cat", str(WORK / f"{name}.booted.img"), "RainbOS/load.txt"],
                               capture_output=True, text=True)
            cls.logs[name + "-load"] = r.stdout

        with ThreadPoolExecutor(2) as pool:
            pool.map(lambda a: boot(*a), boots)
        line = re.search(r"(?im)^load hello\.rbx version \d+\.\d+: .*, sum 0x([0-9a-f]{1,8})$",
                         cls.logs["fat32-clean-load"])
        assert line, f"the clean load line has no sum: {cls.logs['fat32-clean-load']!r}"
        cls.clean_sum = int(line.group(1), 16)

    def load(self, fmt, kind):
        text = self.logs[f"{fmt}-{kind}-load"]
        self.assertTrue(text, f"the {fmt} {kind} disk has no RainbOS/load.txt")
        return text

    def test_a_clean_load_names_its_sum(self):
        for fmt in ("fat32", "hfs"):
            load = self.load(fmt, "clean")
            line = re.search(r"(?im)^load hello\.rbx version \d+\.\d+: .*, sum 0x([0-9a-f]{1,8})$", load)
            self.assertIsNotNone(line, f"the {fmt} load line has no sum: {load!r}")
            self.assertNotIn("refuse", load, f"nothing is refused on the {fmt} clean disk: {load!r}")

    def test_a_refusal_names_two_equal_reads(self):
        for fmt in ("fat32", "hfs"):
            load = self.load(fmt, "damaged")
            lines = re.findall(r"(?im)^refuse hello\.rbx: damaged: a relocation outside the image, sum 0x([0-9a-f]{1,8})"
                               r" then 0x([0-9a-f]{1,8}) on two reads$", load)
            self.assertEqual(len(lines), 1, f"the {fmt} refusal is not one two-read line: {load!r}")
            first, second = (int(x, 16) for x in lines[0])
            self.assertEqual(first, second, f"the {fmt} reads differ although the emulator reads the same bytes")
            self.assertNotEqual(first, self.clean_sum, "the damaged file reads as the clean one")
            self.assertNotIn("load hello.rbx", load.lower(), f"the damaged {fmt} file loaded")

    def test_a_file_is_never_read_a_third_time(self):
        for fmt in ("fat32", "hfs"):
            load = self.load(fmt, "damaged")
            refusals = [line for line in load.splitlines() if re.match(r"(?i)^refuse hello\.rbx", line)]
            self.assertEqual(len(refusals), 1, f"the {fmt} damaged file gave more than one refusal: {load!r}")
            self.assertNotIn("three", load.lower())


if __name__ == "__main__":
    unittest.main()
