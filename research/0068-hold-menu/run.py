#!/usr/bin/env python3
"""Proves Hold Menu to the main menu in rainbow-emu, through the core. Ticket 0068 research.

    python3 research/0068-hold-menu/run.py

Builds the core, this folder's stub and the Album Artists extension, builds a firmware area with the core, and
boots it on two 100-track testlib disks: one with both extensions in RainbOS/ext, one with Album Artists alone as
the control. Each disk runs two scripts:

- np: Music, Songs, the first song, which opens Now Playing; hold Menu 1.5 s; then a short Menu.
- aa: Music, Album Artists, Yarfapa Dunpa, which opens that album artist's albums; hold Menu 1.5 s; then a short
  Menu.

With the stub, both holds must land on the main menu, which the run saved before opening Music, and the short Menu
after must leave it there; Now Playing then shows as the main menu's last row, because the song plays on. Without
the stub, holding Menu does not reach the main menu, as in stock. The stub's line must be in RainbOS/load.txt.
Screens are saved under build/research-0068/<run>/.

Needs what core/test_e2e.py needs, found the same way by core/paths.py.
"""

import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent.parent / "core"))
from paths import EMU, EXTENSIONS, INSTALLER, REPO, STOCK, TESTLIB  # noqa: E402
from test_e2e import AREA_BYTES, run, screen_rows  # noqa: E402

OUT = REPO / "build/research-0068"
# The main menu's five rows, Music to Backlight, with Music highlighted. The rows above hold the play icon and those
# below the Now Playing row, which both appear once a song plays.
MENU_ROWS = range(16, 110)

MUSIC = "wait 12s\npress select\nwait 1s\nscreenshot main.png\npress select\nwait 1s\nturn 4\nwait 300ms\n"
HOLD = "screenshot before.png\nhold menu 1500ms\nwait 1500ms\nscreenshot held.png\npress menu\nwait 1500ms\n" \
       "screenshot after.png\n"
# Songs is the fifth Music row with Album Artists in the menu; its first song opens Now Playing.
NOW_PLAYING = MUSIC + "turn 5\nwait 300ms\n" * 4 + "press select\nwait 1500ms\npress select\nwait 3s\n" + HOLD
# Album Artists is the third row, and Yarfapa Dunpa its sixth, as in extensions/album-artists.
ALBUM_ARTISTS = (MUSIC + "turn 5\nwait 300ms\n" * 2 + "press select\nwait 1500ms\n" + "turn 5\nwait 300ms\n" * 5
                 + "press select\nwait 1500ms\n" + HOLD)


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    run(sys.executable, REPO / "core/build.py", "--stock", STOCK, "--out", OUT / "core")
    run(sys.executable, REPO / "core/build_ext.py", "--stock", STOCK, "--out", OUT, HERE)
    run(sys.executable, REPO / "core/build_ext.py", "--stock", STOCK, "--out", OUT, EXTENSIONS / "album-artists")
    stock_area = OUT / "stock-area.bin"
    stock_area.write_bytes(STOCK.read_bytes().ljust(AREA_BYTES, b"\0"))
    base = OUT / "base.bin"
    for p in (base, base.with_name(base.name + ".json")):
        p.unlink(missing_ok=True)
    run(INSTALLER, "backup", "--file", stock_area, "--out", base)
    area = OUT / "area.bin"
    run(INSTALLER, "build", "--stock", STOCK, "--base", base, "--patch", OUT / "core/rainbos-core.json", "--out", area)
    disks = {"hold": ("hold-menu.rbx", "album-artists.rbx"), "control": ("album-artists.rbx",)}
    for d, names in disks.items():
        run(TESTLIB, "--tracks", 100, *(a for n in names for a in ("--add", f"RainbOS/ext/{n}={OUT / n}")),
            "--out", OUT / f"{d}.img")

    procs = {}
    for d in disks:
        for s, script in (("np", NOW_PLAYING), ("aa", ALBUM_ARTISTS)):
            name = f"{d}-{s}"
            (OUT / f"{name}.txt").write_text(script)
            (OUT / name).mkdir(exist_ok=True)
            procs[name] = subprocess.Popen(
                [str(EMU), "--firmware", str(area), "--disk", str(OUT / f"{d}.img"), "--board", "0x50013", "--quiet",
                 "--power", "battery", "--script", str(OUT / f"{name}.txt"), "--out", str(OUT / name),
                 "--save-disk", str(OUT / f"{name}.img")], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    failed = []
    for name, p in procs.items():
        p.communicate()
        log = (OUT / name / "run.log").read_text()
        if "end of script" not in log:
            failed.append(f"{name}: script did not finish\n{log[-2000:]}")
            continue
        shot = {k: screen_rows((OUT / name / f"{k}.png").read_bytes(), MENU_ROWS) for k in ("main", "held", "after")}
        load = subprocess.run([str(TESTLIB), "cat", str(OUT / f"{name}.img"), "RainbOS/load.txt"],
                              capture_output=True, text=True).stdout
        held, after = shot["held"] == shot["main"], shot["after"] == shot["main"]
        print(f"{name}: after holding Menu {'the main menu' if held else 'not the main menu'}, "
              f"after a short Menu {'the main menu' if after else 'not the main menu'}")
        if name.startswith("hold"):
            if "hold-menu: Hold Menu goes to the main menu" not in load:
                failed.append(f"{name}: no stub line in load.txt\n{load}")
            if not (held and after):
                failed.append(f"{name}: holding Menu did not go to the main menu and stay there")
        elif held:
            failed.append(f"{name}: holding Menu went to the main menu without the stub")
    print("\n".join(failed) if failed else f"ok; the screens are in {OUT}")
    sys.exit(1 if failed else 0)

if __name__ == "__main__":
    main()
