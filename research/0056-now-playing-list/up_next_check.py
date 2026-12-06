#!/usr/bin/env python3
"""Ticket 0056: runs ticket 0067's up next check with this ticket's trimmed order caches installed.

    python3 research/0056-now-playing-list/up_next_check.py

Builds trim.c at 0x384000, with its debug block at 0x10385000, so it sits beside 0067's stub at 0x380000. Then it
runs research/0067-up-next-queue/run.py unchanged except that break_log also loads trim.c and branches over
0x7205c, 0x65394 and 0x3a768 at step 0, as run.py's trim variant does. 0067's checks then say whether Play Next,
Play Later and an album added after the playing song still play in the order they should when the playing list
answers positions by scanning. Prints 0067's checks, the trim stub's counters, and PASS or FAILED.

Needs what both run.py files need; BREAK_LOG and FIRMWARE are passed through.
"""

import importlib.util
import json
import os
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent.parent
OUT = HERE / "out"
os.environ.setdefault("BREAK_LOG", str(Path.home() / "ipod-research/0056/emu-2f01682/target/release/examples/break_log"))

spec = importlib.util.spec_from_file_location("upnext", REPO / "research/0067-up-next-queue/run.py")
upnext = importlib.util.module_from_spec(spec)
spec.loader.exec_module(upnext)
here = importlib.util.spec_from_file_location("trimrun", HERE / "run.py")
trimrun = importlib.util.module_from_spec(here)
here.loader.exec_module(trimrun)

BASE, DBG = 0x384000, 0x10385000


def build():
    OUT.mkdir(exist_ok=True)
    trimrun.run("clang", "--target=arm-none-eabi", "-mcpu=arm7tdmi", "-marm", "-ffreestanding", "-fno-builtin",
                "-O2", "-fno-pic", f"-DDBG={DBG - 0x10000000:#x}", "-c", HERE / "trim.c", "-o", OUT / "trim39.o")
    (OUT / "syms.json").write_text("{}")
    trimrun.run(sys.executable, REPO / "tools/armv4t-spike/minilink.py", "--base", hex(BASE), "--syms",
                OUT / "syms.json", "--out", OUT / "trim39", OUT / "trim39.o")
    return {k: int(v, 16) for k, v in json.loads((OUT / "trim39.symbols.json").read_text()).items()}


def main():
    syms = build()
    extra = ["--do", f"load:{0x10000000 + BASE:#x}:{OUT / 'trim39.bin'}", "--do", f"poke:{DBG:#x}:{bytes(64).hex()}"]
    for h in trimrun.HOOKS["trim"]:
        site = trimrun.SITES[h]
        extra += ["--do", f"poke:{0x10000000 + site:#x}:{trimrun.branch(site, syms[h])}"]
    extra += ["--do", f"peek:{DBG:#x}:10"]
    original = upnext.run
    seen = {}

    def run(*cmd):
        cmd = list(cmd)
        if str(cmd[0]) == str(upnext.BREAK_LOG):
            i = cmd.index("--do")
            cmd[i:i] = extra[:-2]
            cmd += ["--do", f"peek:{DBG:#x}:10"]
            out = original(*cmd)
            m = re.findall(rf"@{DBG:08x}: (.*)", out)
            seen["dbg"] = m[-1] if m else "not read"
            # 0067's report reads its own debug block's peeks by address, so the extra peek does not disturb it.
            return out
        return original(*cmd)

    upnext.run = run
    upnext.BREAK_LOG = Path(os.environ["BREAK_LOG"])
    sys.argv = [sys.argv[0]]
    try:
        upnext.main()
    finally:
        print(f"trim stub counters: {seen.get('dbg')}")


if __name__ == "__main__":
    main()
