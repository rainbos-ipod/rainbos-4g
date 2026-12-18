#!/usr/bin/env python3
"""End-to-end check of the crash screen, the crash report and the skipped extension (ticket 0098) in rainbow-emu.

    python3 core/test_crash.py

Builds the core, hello and research/0098-crash-test, an extension that crashes the player the way
RainbOS\\crash-test.txt says, and a firmware area with the core. Then it boots 20-track testlib disks holding both
extensions, three runs at a time:

- undef, data, init, cop, core: each crashes the player one way: an undefined instruction in the extension on the
  CPU 12 s after reset, a data abort there, an undefined instruction as the extension loads, one on the COP as the
  audio engine takes its first command, and one in Apple's code. Each reads the crash screen's text off the
  screenshot with the screen's own font, reads the record from fast RAM and SDRAM over GDB, and presses Select,
  which must restart the player.
- undef-next, data-next, core-next: rainbow-emu ends a run at a reset, so each boots the disk its crash run left
  with the record put back over GDB before the first instruction, as a warm reset leaves it: in fast RAM, in SDRAM
  for data-next. Each checks RainbOS\\crash.txt, RainbOS\\skip.txt and RainbOS\\load.txt.
- changed: a disk with undef-next's skip.txt and a crash-test.rbx built with another version, which loads.

Needs what core/test_e2e.py needs, found the same way by core/paths.py. Everything it writes goes under
build/crash.
"""

import re
import shutil
import socket
import struct
import subprocess
import sys
import threading
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from build import symbols  # noqa: E402
from paths import BUILD_EXT, EMU, INSTALLER, REPO, STOCK, TESTLIB  # noqa: E402
from test_e2e import AREA_BYTES, png_pixels, run  # noqa: E402

WORK = REPO / "build/crash"
CRASH_TEST = REPO / "research/0098-crash-test"
FAST_RECORD = 0x40015200
RECORD = struct.Struct("<6I16I4I2I32s3I32I")
RECORD_MAGIC = 0x52434252
FOUND = ["none", "pc", "lr", "stack"]
UNDEFINED, DATA = 1, 4
CPU, COP = 0x55, 0xAA
# The test extension's line in load.txt names its file, and the refusal its reason.
SKIPPED = "refuse crash-test.rbx: crashed: it crashed the player"
# Choose English on the first boot's Language menu, then Music, Songs and the first song: Songs is Music's fourth
# row, and the wheel's first four positions move nothing.
PLAY = ("wait 12s\npress select\nwait 1s\nturn 4\nwait 300ms\npress select\nwait 1500ms\n"
        + "turn 5\nwait 300ms\n" * 3 + "press select\nwait 1500ms\npress select\nwait 3s\n")


def font():
    """The crash screen's glyphs, from crashfont.inc, as {7 rows of 5 bits: character}."""
    text = (HERE / "crashfont.inc").read_text()
    chars = re.search(r'GLYPH_CHARS\[\] = "(.*)";', text).group(1).encode().decode("unicode_escape")
    rows = [tuple(int(b, 16) for b in m.split(", ")) for m in re.findall(r"\{(0x[^}]*)\}", text)]
    return dict(zip(rows, chars))


GLYPHS = font()


def screen_text(png):
    """The crash screen's lines, read back with its font: 15 lines of 26 characters, 8 pixels a line and 6 a
    character from 2 pixels in. A cell matching no glyph reads as `~`."""
    pixels = png_pixels(png)
    lines = []
    for line in range(15):
        chars = ""
        for c in range(26):
            cell = tuple(sum(16 >> b for b in range(5) if pixels[line * 8 + y][2 + c * 6 + b] < 128)
                         for y in range(7))
            chars += GLYPHS.get(cell, "~")
        lines.append(chars.rstrip())
    while lines and not lines[-1]:
        lines.pop()
    return lines


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class Gdb:
    """Just enough of GDB's remote protocol to read and write memory and detach."""

    def __init__(self, port, process):
        while True:
            try:
                self.sock = socket.create_connection(("127.0.0.1", port))
                break
            except OSError:
                if process.poll() is not None:
                    raise AssertionError(f"rainbow-emu ended before it waited for GDB on port {port}")
                time.sleep(0.1)
        self.buf = b""

    def packet(self, body):
        self.sock.sendall(b"$%s#%02x" % (body, sum(body) & 0xFF))
        while not re.search(rb"\$[^#]*#..", self.buf):
            data = self.sock.recv(65536)
            if not data:
                raise AssertionError("GDB server closed the connection")
            self.buf += data
        m = re.search(rb"\$([^#]*)#..", self.buf)
        self.buf = self.buf[m.end():]
        self.sock.sendall(b"+")
        return self.unescape(m.group(1))

    @staticmethod
    def unescape(data):
        """Undoes the run-length encoding: c*n repeats c n - 29 more times."""
        out, i = bytearray(), 0
        while i < len(data):
            if data[i:i + 1] == b"*":
                out += out[-1:] * (data[i + 1] - 29)
                i += 2
            else:
                out.append(data[i])
                i += 1
        return bytes(out)

    def read(self, addr, n):
        return bytes.fromhex(self.packet(b"m%x,%x" % (addr, n)).decode())

    def write(self, addr, data):
        assert self.packet(b"M%x,%x:%s" % (addr, len(data), data.hex().encode())) == b"OK"

    def detach(self):
        self.packet(b"D")
        self.sock.close()


def parse(raw):
    f = RECORD.unpack(raw[:RECORD.size])
    return {"magic": f[0], "bytes": f[1], "kind": f[3], "core": f[4], "r": f[6:22], "cpsr": f[22],
            "found": FOUND[f[23]], "offset": f[25], "file_bytes": f[26],
            "file": f[28].split(b"\0")[0].decode(), "stack_at": f[30], "stack_words": f[31]}


class CrashInEmulator(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        for p in (STOCK, EMU, INSTALLER, TESTLIB):
            if not p.exists():
                raise unittest.SkipTest(f"{p} is missing; see core/test_e2e.py")
        WORK.mkdir(parents=True, exist_ok=True)
        run(sys.executable, HERE / "build.py", "--stock", STOCK, "--out", WORK / "build-core")
        syms = symbols(WORK / "build-core/core.elf")
        cls.sdram_record = 0x10000000 | syms["sdram_record"]
        cls.took_over = 0x10000000 | syms["cpu_took_over"]
        for ext in (CRASH_TEST, REPO / "extensions/hello"):
            run(sys.executable, *BUILD_EXT, "--stock", STOCK, "--out", WORK, ext)
        changed = WORK / "changed-src"
        shutil.rmtree(changed, ignore_errors=True)
        shutil.copytree(CRASH_TEST, changed)
        (changed / "extension.json").write_text((changed / "extension.json").read_text().replace('"1.0"', '"1.1"'))
        (WORK / "changed").mkdir(exist_ok=True)
        run(sys.executable, *BUILD_EXT, "--stock", STOCK, "--out", WORK / "changed", changed)

        stock_area = WORK / "stock-area.bin"
        stock_area.write_bytes(STOCK.read_bytes().ljust(AREA_BYTES, b"\0"))
        base = WORK / "base.bin"
        for p in (base, base.with_name(base.name + ".json")):
            p.unlink(missing_ok=True)
        run(INSTALLER, "backup", "--file", stock_area, "--out", base)
        cls.area = WORK / "area.bin"
        run(INSTALLER, "build", "--stock", STOCK, "--base", base, "--patch", WORK / "build-core/rainbos-core.json",
            "--out", cls.area)

        cls.records, cls.texts, cls.logs, cls.took = {}, {}, {}, {}
        crashes = {"undef": "wait 14s\n", "data": "wait 14s\n", "init": "wait 3s\n", "cop": PLAY, "core": "wait 3s\n"}

        def crash(mode):
            rbx = WORK / "crash-test.rbx"
            disk = cls.disk(mode, rbx, mode, "--tone", 441)
            return cls.boot(mode, disk, crashes[mode] + "screenshot crash.png\nGDB\npress select\nwait 1s\n",
                            cls.read_records)

        def next_boot(mode, where):
            def put_back(gdb, name):
                gdb.write(FAST_RECORD if where == "fast" else cls.sdram_record, cls.records[mode][where])
            return cls.boot(f"{mode}-next", WORK / f"{mode}.img", "GDB\nwait 11s\nscreenshot screen.png\n", put_back)

        with ThreadPoolExecutor(3) as pool:
            list(pool.map(crash, crashes))
            list(pool.map(lambda a: next_boot(*a), [("undef", "fast"), ("data", "sdram"), ("core", "fast")]))
        skip = WORK / "skip.txt"
        skip.write_text(cls.cat("undef-next", "RainbOS/skip.txt"))
        disk = cls.disk("changed", WORK / "changed/crash-test.rbx", None, "--add", f"RainbOS/skip.txt={skip}")
        cls.boot("changed", disk, "wait 11s\n", None)

    @classmethod
    def disk(cls, name, rbx, mode, *more):
        args = ["--tracks", 20, "--add", f"RainbOS/ext/crash-test.rbx={rbx}", "--add",
                f"RainbOS/ext/hello.rbx={WORK / 'hello.rbx'}", *more]
        if mode:
            (WORK / f"mode-{mode}.txt").write_text(mode + "\n")
            args += ["--add", f"RainbOS/crash-test.txt={WORK / f'mode-{mode}.txt'}"]
        out = WORK / f"disk-{name}.img"
        run(TESTLIB, *args, "--out", out)
        return out

    @classmethod
    def boot(cls, name, disk, script, at_gdb):
        """Boots the area on a disk; where the script says GDB, waits for GDB and calls at_gdb(gdb, name)."""
        port = free_port()
        (WORK / f"{name}.txt").write_text(script.replace("GDB", f"gdb {port}"))
        out = WORK / name
        shutil.rmtree(out, ignore_errors=True)
        out.mkdir()
        (WORK / f"{name}.img").unlink(missing_ok=True)
        p = subprocess.Popen(
            [str(EMU), "--firmware", str(cls.area), "--disk", str(disk), "--board", "0x50013", "--quiet",
             "--power", "battery", "--script", str(WORK / f"{name}.txt"), "--out", str(out),
             "--save-disk", str(WORK / f"{name}.img")],
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        if at_gdb:
            try:
                gdb = Gdb(port, p)
                at_gdb(gdb, name)
                gdb.detach()
            except BaseException:
                p.kill()
                raise
        output = p.communicate()[0]
        log = out / "run.log"
        cls.logs[name] = output + (log.read_text() if log.exists() else "")
        shot = out / "crash.png"
        if shot.exists():
            cls.texts[name] = screen_text(shot.read_bytes())

    @classmethod
    def read_records(cls, gdb, name):
        cls.records[name] = {"fast": gdb.read(FAST_RECORD, RECORD.size), "sdram": gdb.read(cls.sdram_record, RECORD.size)}
        cls.took[name] = struct.unpack("<I", gdb.read(cls.took_over, 4))[0]

    @staticmethod
    def cat(name, path):
        r = subprocess.run([str(TESTLIB), "cat", str(WORK / f"{name}.img"), path], capture_output=True, text=True)
        return r.stdout if r.returncode == 0 else None

    def record(self, name):
        raw = self.records[name]
        self.assertEqual(raw["fast"], raw["sdram"], "fast RAM and SDRAM hold the same record")
        rec = parse(raw["fast"])
        self.assertEqual((rec["magic"], rec["bytes"]), (RECORD_MAGIC, RECORD.size))
        return rec

    def restarted(self, name):
        self.assertIn("the firmware requested a system reset", self.logs[name], "Select restarts the player")

    def test_undefined_instruction_in_an_extension(self):
        rec = self.record("undef")
        self.assertEqual((rec["kind"], rec["core"], rec["found"], rec["file"]), (UNDEFINED, CPU, "pc", "crash-test.rbx"))
        self.assertEqual(self.texts["undef"], [
            "RAINBOS STOPPED", "", "CRASH-TEST.RBX", "CRASHED THE PLAYER:", "UNDEFINED INSTRUCTION",
            f"AT 0X{rec['r'][15]:08X}", "ON THE CPU.", "", "IT STAYS OFF UNTIL ITS", "FILE CHANGES. THE REPORT",
            "IS RAINBOS\\CRASH.TXT.", "", "PRESS ANY BUTTON TO", "RESTART."])
        self.restarted("undef")

    def test_data_abort_in_an_extension(self):
        rec = self.record("data")
        self.assertEqual((rec["kind"], rec["core"], rec["found"], rec["file"]), (DATA, CPU, "pc", "crash-test.rbx"))
        self.assertEqual(self.texts["data"][4:7], ["DATA ABORT", f"AT 0X{rec['r'][15]:08X}", "ON THE CPU."])
        self.restarted("data")

    def test_crash_as_the_extension_loads(self):
        rec = self.record("init")
        self.assertEqual((rec["kind"], rec["found"], rec["file"]), (UNDEFINED, "pc", "crash-test.rbx"))
        self.assertEqual(self.texts["init"][2], "CRASH-TEST.RBX")
        self.restarted("init")

    def test_crash_on_the_cop(self):
        rec = self.record("cop")
        self.assertEqual((rec["kind"], rec["core"], rec["found"], rec["file"]), (UNDEFINED, COP, "pc", "crash-test.rbx"))
        self.assertEqual(self.texts["cop"][2:7], ["CRASH-TEST.RBX", "CRASHED THE PLAYER:", "UNDEFINED INSTRUCTION",
                                                  f"AT 0X{rec['r'][15]:08X}", "ON THE COP."])
        self.assertEqual(self.took["cop"], 1, "the CPU's interface task shows the COP's crash")
        self.restarted("cop")

    def test_crash_in_apples_code(self):
        rec = self.record("core")
        self.assertEqual((rec["kind"], rec["core"], rec["found"], rec["r"][15]), (UNDEFINED, CPU, "none", 0x7CDF8))
        self.assertEqual(self.texts["core"], [
            "RAINBOS STOPPED", "", "THE FIRMWARE CRASHED:", "UNDEFINED INSTRUCTION", "AT 0X0007CDF8", "ON THE CPU.",
            "", "IF IT HAPPENS AGAIN, HOLD", "MENU AND PLAY AS THE APPLE", "LOGO SHOWS, TO START WITH",
            "NO EXTENSIONS.", "", "PRESS ANY BUTTON TO", "RESTART."])
        self.restarted("core")

    def test_the_next_start_reports_and_skips_the_extension(self):
        rec = parse(self.records["undef"]["fast"])
        report = self.cat("undef-next", "RainbOS/crash.txt")
        self.assertIsNotNone(report)
        self.assertTrue(report.startswith("RainbOS 4G crash report, format 1\nfirmware: RainbOS dev, core sum 0x"))
        self.assertIn(f"fault: undefined instruction at {rec['r'][15]:#010x} on the CPU", report)
        self.assertIn("extension: crash-test.rbx, ", report)
        self.assertIn("found by the faulting address", report)
        self.assertIn("record: fast RAM at 0x40015200", report)
        self.assertIn(f"pc={rec['r'][15]:#010x}", report)
        self.assertIn(f"stack at {rec['stack_at']:#010x}:", report)
        self.assertEqual(len(report.split("stack at ")[1].split()) - 1, rec["stack_words"])
        skip = self.cat("undef-next", "RainbOS/skip.txt")
        self.assertRegex(skip, rf"\n0x[0-9a-f]{{8}} {rec['file_bytes']} crash-test.rbx\n$")
        load = self.cat("undef-next", "RainbOS/load.txt")
        self.assertIn(f"crash: the last start stopped on undefined instruction at {rec['r'][15]:#010x} in crash-test.rbx, "
                      "which stays out until its file changes\ncrash: the report is RainbOS\\crash.txt\n", load)
        self.assertIn(SKIPPED, load)
        self.assertRegex(load, r"(?im)^refuse crash-test\.rbx: crashed: .*, sum 0x[0-9a-f]{1,8}$")
        # FAT gives the 8.3 name in capitals, HFS+ the name as written.
        self.assertRegex(load, r"(?im)^load hello\.rbx ")
        self.assertNotIn("load crash-test.rbx", load)
        self.assertNotIn("requested a system reset", self.logs["undef-next"])

    def test_a_record_in_sdram_alone_is_reported(self):
        report = self.cat("data-next", "RainbOS/crash.txt")
        self.assertIn("fault: data abort at ", report)
        self.assertIn("record: SDRAM past the core's .bss", report)
        self.assertIn(SKIPPED, self.cat("data-next", "RainbOS/load.txt"))

    def test_a_crash_in_apples_code_marks_no_extension(self):
        report = self.cat("core-next", "RainbOS/crash.txt")
        self.assertIn("extension: none: ", report)
        load = self.cat("core-next", "RainbOS/load.txt")
        self.assertIn("crash: the last start stopped on undefined instruction at 0x0007cdf8 in RainbOS or Apple's code; "
                      "no extension is left out", load)
        self.assertIn("load crash-test.rbx", load)
        self.assertIsNone(self.cat("core-next", "RainbOS/skip.txt"))

    def test_a_changed_file_loads_again(self):
        load = self.cat("changed", "RainbOS/load.txt")
        self.assertIn("load crash-test.rbx version 1.1", load)
        self.assertNotIn("refuse", load)
        self.assertIsNone(self.cat("changed", "RainbOS/crash.txt"))


if __name__ == "__main__":
    unittest.main()
