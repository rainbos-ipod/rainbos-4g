#!/usr/bin/env python3
"""Ticket 0046's experiment: an extension's On/Off item in Settings, in rainbow-emu.

    python3 research/0046-setting-item/run.py

Builds the core and this folder's extension, builds a firmware area with the core, and boots it on a 20-track
testlib disk holding the extension in RainbOS/ext. The first run opens Settings, highlights the stub's item after
Sound Check, presses Select twice and screenshots each state. The second boots the disk the first left, with the
setting saved On, and screenshots Settings again. A third run does the first in French. It prints each run's
load.txt and RainbOS/setting.set, and writes the screenshots under build/research-0046.

Needs what core/test_e2e.py needs.
"""

import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent.parent / "core"))
from paths import EMU, INSTALLER, REPO, STOCK, TESTLIB  # noqa: E402

OUT = REPO / "build/research-0046"
AREA_BYTES = 80_262 * 512

# Past the Language menu to the main menu, down two rows to Settings, and in. In Settings, eight rows down to the
# stub's item: About, Main Menu, Shuffle, Repeat, Backlight Timer, Audiobooks, EQ, Sound Check, then the stub.
TO_SETTINGS = "wait 12s\npress select\nwait 1s\nturn 14\nwait 300ms\npress select\nwait 1s\n"
TO_ITEM = "turn 40\nwait 500ms\n"
TOGGLE = (TO_SETTINGS + "screenshot settings.png\n" + TO_ITEM + "screenshot before.png\n"
          + "press select\nwait 1s\nscreenshot once.png\npress select\nwait 1s\nscreenshot twice.png\n"
          + "press select\nwait 1s\nscreenshot thrice.png\nwait 11s\n")
AGAIN = TO_SETTINGS + TO_ITEM + "screenshot again.png\nwait 11s\n"
FRENCH = TOGGLE.replace("wait 12s\npress select\n", "wait 12s\nturn 29\nwait 500ms\npress select\n", 1)


def run(*cmd):
    r = subprocess.run([str(c) for c in cmd], capture_output=True, text=True)
    if r.returncode != 0:
        sys.exit(f"{' '.join(map(str, cmd))} failed:\n{r.stdout}{r.stderr}")
    return r.stdout


def emulate(area, disk, name, script):
    out = OUT / name
    out.mkdir(parents=True, exist_ok=True)
    (OUT / f"{name}.txt").write_text(script)
    saved = OUT / f"{name}.img"
    run(EMU, "--firmware", area, "--disk", disk, "--board", "0x50013", "--quiet", "--script", OUT / f"{name}.txt",
        "--out", out, "--save-disk", saved)
    for path in ("load.txt", "setting.set"):
        r = subprocess.run([str(TESTLIB), "cat", str(saved), f"RainbOS/{path}"], capture_output=True)
        text = r.stdout.decode("latin-1") if path.endswith(".txt") else r.stdout.hex(" ")
        print(f"== {name}: RainbOS/{path}\n{text if r.returncode == 0 else '(none)'}")
    return saved


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    run(sys.executable, REPO / "core/build.py", "--stock", STOCK, "--out", OUT / "core")
    run(sys.executable, REPO / "core/build_ext.py", "--stock", STOCK, "--out", OUT, HERE)
    stock_area = OUT / "stock-area.bin"
    stock_area.write_bytes(STOCK.read_bytes().ljust(AREA_BYTES, b"\0"))
    base = OUT / "base.bin"
    for p in (base, base.with_name(base.name + ".json")):
        p.unlink(missing_ok=True)
    run(INSTALLER, "backup", "--file", stock_area, "--out", base)
    area = OUT / "area.bin"
    run(INSTALLER, "build", "--stock", STOCK, "--base", base, "--patch", OUT / "core/rainbos-core.json", "--out", area)
    disk = OUT / "setting.img"
    run(TESTLIB, "--tracks", 20, "--add", f"RainbOS/ext/setting.rbx={OUT / 'setting.rbx'}", "--out", disk)
    toggled = emulate(area, disk, "toggle", TOGGLE)
    emulate(area, toggled, "again", AGAIN)
    emulate(area, disk, "french", FRENCH)


if __name__ == "__main__":
    main()
