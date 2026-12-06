"""Builds the core, the nested stub and a disk, and runs scripts in rainbow-emu. Used by test_nested.py, and from the
command line to try one script: python3 harness.py <name> <script file>."""

import os
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
CORE = HERE.parent.parent / "core"
sys.path.insert(0, str(CORE))
from paths import INSTALLER, REPO, STOCK, TESTLIB  # noqa: E402
from test_e2e import AREA_BYTES, run  # noqa: E402

# A snapshot of rainbow-emu that other work does not rebuild.
EMU = Path(os.environ.get("RAINBOW_EMU", Path.home() / "ipod-research/bin/rainbow-emu-f1"))
WORK = Path(os.environ.get("NESTED_WORK", REPO / "build/nested-test"))
EXT = "RainbOS/ext/nested.rbx"


def build():
    WORK.mkdir(parents=True, exist_ok=True)
    run(sys.executable, CORE / "build.py", "--stock", STOCK, "--out", WORK / "core")
    run(sys.executable, CORE / "build_ext.py", "--stock", STOCK, "--out", WORK, HERE)
    stock_area = WORK / "stock-area.bin"
    stock_area.write_bytes(STOCK.read_bytes().ljust(AREA_BYTES, b"\0"))
    base = WORK / "base.bin"
    for p in (base, base.with_name(base.name + ".json")):
        p.unlink(missing_ok=True)
    run(INSTALLER, "backup", "--file", stock_area, "--out", base)
    run(INSTALLER, "build", "--stock", STOCK, "--base", base, "--patch", WORK / "core/rainbos-core.json",
        "--out", WORK / "area.bin")
    # 20 one-second songs: far under the 24.9 MB the emulator's read-ahead cache holds.
    run(TESTLIB, "--tracks", 20, "--audio", "--add", f"{EXT}={WORK / 'nested.rbx'}", "--out", WORK / "nested.img")


def emulate(runs):
    """Runs each (script) by name at once on the nested disk, on battery, so the core writes load.txt. Returns each run's log."""
    procs, logs = {}, {}
    for name, script in runs.items():
        (WORK / f"{name}.txt").write_text(script)
        out = WORK / name
        shutil.rmtree(out, ignore_errors=True)
        out.mkdir()
        procs[name] = subprocess.Popen(
            [str(EMU), "--firmware", str(WORK / "area.bin"), "--disk", str(WORK / "nested.img"), "--board", "0x50013",
             "--quiet", "--power", "battery", "--script", str(WORK / f"{name}.txt"), "--out", str(out),
             "--save-disk", str(WORK / f"{name}.img")],
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    for name, p in procs.items():
        output = p.communicate()[0]
        log = WORK / name / "run.log"
        logs[name] = output + (log.read_text() if log.exists() else "")
    return logs


def load_log(name):
    """RainbOS\\load.txt from a run's saved disk."""
    return run(TESTLIB, "cat", WORK / f"{name}.img", "RainbOS/load.txt")


if __name__ == "__main__":
    if not (WORK / "area.bin").exists() or os.environ.get("REBUILD"):
        build()
    name = sys.argv[1]
    print(emulate({name: Path(sys.argv[2]).read_text()})[name][-2000:])
    print(load_log(name))
