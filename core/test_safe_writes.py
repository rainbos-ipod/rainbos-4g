#!/usr/bin/env python3
"""The core's log and crash writes across a reset in rainbow-emu (ticket 0284).

    python3 core/test_safe_writes.py

Builds the core and a firmware area with it, and testlib disks holding an older heap.txt, load.txt and crash.txt.
Each scenario runs two boots: the first stops the player just inside a safe write, which leaves the disk as a reset
mid-write would, and the second boots that disk so recovery finishes the write. The checks are that the recovered
file is the complete report or log, not the empty or short file a truncate-first write left behind.

The first boot stops at the core's own `canonical_started` when the temporary file is complete and the canonical
file has just been truncated for the copy: the worst moment, with only the temporary file holding the new bytes. It
stops during heap.txt's write, load.txt's write, the copy of heap.txt to heap1.txt, and the move of crash.txt to
crash1.txt. The crash-report run puts a checksummed record in fast RAM before reset, as the fault handler leaves
one, and checks that the next start leaves a non-empty crash.txt even when the record is gone.
"""

import shutil
import struct
import subprocess
import sys
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from build import symbols  # noqa: E402
from paths import EMU, INSTALLER, REPO, STOCK, TESTLIB  # noqa: E402
from test_crash import CPU, Gdb, RECORD, RECORD_MAGIC, UNDEFINED, free_port  # noqa: E402
from test_e2e import AREA_BYTES, run  # noqa: E402

WORK = REPO / "build/safe-writes"
FAST_RECORD = 0x40015200
OLD_HEAP = b"previous heap report\n"
OLD_LOAD = b"previous load report\n"
OLD_CRASH = b"previous crash report\n"
HEAP_HEADER = "RainbOS 4G core heap report, format 3\n"
LOAD_HEADER = "RainbOS 4G loader, API "
CRASH_HEADER = "RainbOS 4G crash report, format 1\n"
FAULT_PC = 0x01F2B4E8


def checksum(raw):
    value = 2166136261
    for b in raw:
        value = ((value ^ b) * 16777619) & 0xFFFFFFFF
    return value


def crash_record():
    regs = [0] * 16
    regs[15] = FAULT_PC
    stack = [0] * 32
    raw = RECORD.pack(RECORD_MAGIC, RECORD.size, 0, UNDEFINED, CPU, 12138104, *regs, 0x60000013, 0, 0, 0,
                      0, 0, b"\0" * 32, 0, 0, 0, *stack)
    return raw[:8] + struct.pack("<I", checksum(raw[12:])) + raw[12:]


class SafeWritesInEmulator(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        for p in (STOCK, EMU, INSTALLER, TESTLIB):
            if not p.exists():
                raise unittest.SkipTest(f"{p} is missing; see core/test_e2e.py")
        WORK.mkdir(parents=True, exist_ok=True)
        run(sys.executable, HERE / "build.py", "--stock", STOCK, "--out", WORK / "core")
        syms = symbols(WORK / "core/core.elf")
        cls.canonical_started = syms["canonical_started"]
        cls.write_report = syms["write_report"]
        cls.write_load_log = syms["write_load_log"]
        cls.record = crash_record()

        stock_area = WORK / "stock-area.bin"
        stock_area.write_bytes(STOCK.read_bytes().ljust(AREA_BYTES, b"\0"))
        base = WORK / "base.bin"
        for p in (base, base.with_name(base.name + ".json")):
            p.unlink(missing_ok=True)
        run(INSTALLER, "backup", "--file", stock_area, "--out", base)
        cls.area = WORK / "area.bin"
        run(INSTALLER, "build", "--stock", STOCK, "--base", base, "--patch", WORK / "core/rainbos-core.json",
            "--out", cls.area)

        hello = WORK / "hello.txt"
        hello.write_bytes(b"hello, player\n")
        old_heap = WORK / "old-heap.txt"
        old_heap.write_bytes(OLD_HEAP)
        old_load = WORK / "old-load.txt"
        old_load.write_bytes(OLD_LOAD)
        old_crash = WORK / "old-crash.txt"
        old_crash.write_bytes(OLD_CRASH)
        cls.base_disk = WORK / "base.img"
        run(TESTLIB, "--tracks", 20, "--add", f"RainbOS/hello.txt={hello}",
            "--add", f"RainbOS/heap.txt={old_heap}", "--add", f"RainbOS/load.txt={old_load}",
            "--out", cls.base_disk)
        cls.crash_disk = WORK / "crash.img"
        run(TESTLIB, "--tracks", 20, "--add", f"RainbOS/hello.txt={hello}",
            "--add", f"RainbOS/crash.txt={old_crash}", "--out", cls.crash_disk)

        cls.files, cls.logs = {}, {}

        with ThreadPoolExecutor(4) as pool:
            list(pool.map(lambda a: cls.make(*a), [
                ("heap-write", cls.until("write_report"), cls.base_disk, None),
                ("load-write", cls.until("write_load_log"), cls.base_disk, None),
                ("heap-rotation", None, cls.base_disk, None),
                ("crash-rotation", None, cls.crash_disk, cls.record),
                ("crash-write", None, cls.base_disk, cls.record),
            ]))

    @classmethod
    def until(cls, name):
        addr = {"canonical_started": cls.canonical_started, "write_report": cls.write_report,
                "write_load_log": cls.write_load_log}[name]
        return f"run-until {addr:#x}\n"

    @classmethod
    def make(cls, name, caller, disk, record):
        # The script stops when the chosen canonical copy opens: wait for the caller, then for write_stream.
        script = ("GDB\n" if record else "") + (caller or "") + cls.until("canonical_started")

        def at_gdb(gdb, _):
            if record:
                gdb.write(FAST_RECORD, record)

        cls.boot(f"{name}-stopped", disk, script, at_gdb if record else None)
        cls.boot(f"{name}-recovered", WORK / f"{name}-stopped.img", cls.until("write_report"), None)
        for key, path in (("heap1", "RainbOS/heap1.txt"), ("heap2", "RainbOS/heap2.txt"),
                          ("load1", "RainbOS/load1.txt"), ("crash", "RainbOS/crash.txt"),
                          ("crash1", "RainbOS/crash1.txt")):
            cls.files[name, key] = cls.cat(name, path)

    @classmethod
    def boot(cls, name, disk, script, at_gdb):
        port = free_port()
        (WORK / f"{name}.txt").write_text(script.replace("GDB", f"gdb {port}"))
        out = WORK / name
        shutil.rmtree(out, ignore_errors=True)
        out.mkdir()
        saved = WORK / f"{name}.img"
        saved.unlink(missing_ok=True)
        p = subprocess.Popen(
            [str(EMU), "--firmware", str(cls.area), "--disk", str(disk), "--board", "0x50013", "--quiet",
             "--power", "battery", "--script", str(WORK / f"{name}.txt"), "--out", str(out),
             "--save-disk", str(saved)],
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        if at_gdb:
            try:
                gdb = Gdb(port, p)
                at_gdb(gdb, name)
                gdb.detach()
            except BaseException:
                p.kill()
                raise
        output = p.communicate(timeout=300)[0]
        log = out / "run.log"
        cls.logs[name] = output + (log.read_text() if log.exists() else "")

    @classmethod
    def cat(cls, name, path):
        r = subprocess.run([str(TESTLIB), "cat", str(WORK / f"{name}-recovered.img"), path],
                           capture_output=True, text=True)
        return r.stdout if r.returncode == 0 else None

    def check_log(self, name, key, header, marker):
        text = self.files[name, key]
        self.assertIsNotNone(text, f"no {key} on the recovered disk\n{self.logs[name + '-recovered']}")
        self.assertTrue(text.startswith(header), text[:200])
        self.assertIn(marker, text)

    def test_a_reset_during_the_heap_report_leaves_the_previous_report_or_the_new_one(self):
        self.check_log("heap-write", "heap1", HEAP_HEADER, "event=boot")

    def test_a_reset_during_the_load_log_leaves_the_previous_log_or_the_new_one(self):
        self.check_log("load-write", "load1", LOAD_HEADER, "RainbOS 4G loader")

    def test_a_reset_during_a_log_rotation_leaves_the_previous_or_new_file(self):
        # The recovered heap1.txt is already a rotation copy; the next boot moves it on to heap2.txt.
        self.assertEqual(self.files["heap-rotation", "heap2"], OLD_HEAP.decode())

    def test_a_reset_during_a_crash_rotation_leaves_the_previous_or_new_file(self):
        self.assertEqual(self.files["crash-rotation", "crash1"], OLD_CRASH.decode())

    def test_a_reset_during_the_crash_report_leaves_a_non_empty_crash_txt_after_restart(self):
        report = self.files["crash-write", "crash"]
        self.assertIsNotNone(report, f"no crash.txt\n{self.logs['crash-write-recovered']}")
        self.assertTrue(report.startswith(CRASH_HEADER))
        self.assertIn(f"fault: undefined instruction at {FAULT_PC:#010x} on the CPU, 12138104 us after reset", report)
        self.assertIn("record: fast RAM at 0x40015200", report)


if __name__ == "__main__":
    unittest.main()
