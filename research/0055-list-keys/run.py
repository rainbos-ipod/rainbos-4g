#!/usr/bin/env python3
"""Logs which handler the list controller runs for each key, in rainbow-emu. Ticket 0055 research.

    RAINBOW_EMU=~/ipod-research/bin/rainbow-emu-f1 python3 research/0055-list-keys/run.py [run ...]

Builds the core as committed (HEAD's core/ and sdk/) and this folder's extension, whose three hooks are research
sites that sdk/apple.ld does not name, so this script adds them for the build only. Builds a firmware area with the core and a 20-song testlib disk with
the extension, and boots the runs below at once. Probes read the extension's mailbox in fast RAM where Apple's key
dispatcher 0xabfbc has read a key (0xac03c), is about to run its handler (0xac078) and has run it (0xac07c), and
where the push 0xb146c runs the top screen's member 0x7a handler (0xb14ac). The summary prints, under each step's
label, one line per key event: its phase and code, the handler bound to it, and which of the extension's loggers
ran; and one line per push.

Needs what core/test_e2e.py needs, found the same way by core/paths.py. Everything goes under build/research-0055.
"""

import re
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent.parent / "core"))
import build_ext  # noqa: E402
from paths import EMU, INSTALLER, REPO, STOCK, TESTLIB  # noqa: E402
from test_e2e import AREA_BYTES, run  # noqa: E402

OUT = REPO / "build/research-0055"
SITES = {"k_seen": 0xAC038, "k_action": 0xAC074, "k_push": 0xB14A8}
MB = 0x40000588
PROBES = ("probe-define seen {:#x} w32\nprobe-define type {:#x} w32\nprobe-define action {:#x} w32\n"
          "probe-define mark {:#x} w32\nprobe-define push {:#x} w32\nprobe-define row {:#x} w32\n"
          ).format(*(MB + 4 * i for i in range(6)))
ARM = ("probe-at 0xac03c seen\nprobe-at 0xac03c type\nprobe-at 0xac078 action\nprobe-at 0xac07c mark\n"
       "probe-at 0xac07c row\nprobe-at 0xb14ac push\n")
# Choose English and open Music; the wheel's first four positions move nothing, and then five move a row.
BOOT = "wait 12s\npress select\nwait 1s\npress select\nwait 1s\nturn 4\nwait 300ms\n"
ROW = "turn 5\nwait 300ms\n"


def step(label, action, wait="1500ms"):
    return f"log == {label}\n{action}\nwait {wait}\n"


def presses():
    buttons = ("select", "play", "next", "previous")
    return "".join(step(f"press {b}", f"press {b}") for b in buttons) + \
        "".join(step(f"hold {b}", f"hold {b} 1500ms") for b in buttons)


RUNS = {
    # The extension's list: every button pressed and held, the wheel, then a row that opens a second list, and Menu
    # twice.
    "keys": (BOOT + "turn 200\nwait 1s\n" + ARM + step("open Keys", "press select") + "screenshot list.png\n"
             + presses() + step("wheel down", "turn 5", "500ms") + step("wheel up", "turn -5", "500ms")
             + "turn 15\nwait 500ms\n" + step("choose Open another list", "press select")
             + "screenshot second.png\n" + step("press menu", "press menu") + "screenshot back.png\n"
             + step("press menu", "press menu") + "screenshot music.png\n"),
    # Keys and back to Music: which of the keys the list bound are still bound on Music.
    "leave": (BOOT + "turn 200\nwait 1s\n" + ARM + step("open Keys", "press select") + step("press menu", "press menu")
              + "screenshot music.png\n" + step("Music: hold play", "hold play 1500ms", "3s")
              + "screenshot end.png\n"),
    # The same with Menu held on Music: the list's phase 2 logger runs, and the release goes back.
    "leave-menu": (BOOT + "turn 200\nwait 1s\n" + ARM + step("open Keys", "press select")
                   + step("press menu", "press menu") + step("Music: hold menu", "hold menu 1500ms")
                   + "screenshot end.png\n"),
    # Apple's Artists: the keys it binds, the push to an artist's albums, and Menu back to Music.
    "artists": (BOOT + ARM + ROW + step("open Artists", "press select") + ROW + "screenshot artists.png\n"
                + step("hold select", "hold select 1500ms") + step("press select", "press select")
                + "screenshot albums.png\n" + step("press menu", "press menu") + step("press menu", "press menu")
                + "screenshot music.png\n" + step("Music: press play", "press play") + "screenshot end.png\n"),
    # Next and Previous on Apple's Artists, pressed and held; then the Hold switch on and three presses.
    "buttons": (BOOT + ROW + "press select\nwait 1500ms\n" + ARM + step("press next", "press next")
                + step("press previous", "press previous") + step("hold next", "hold next 1500ms")
                + step("hold previous", "hold previous 1500ms") + step("Hold switch on", "hold-switch on", "500ms")
                + step("press select, menu, play", "press select\nwait 300ms\npress menu\nwait 300ms\npress play")
                + step("Hold switch off", "hold-switch off", "500ms") + "screenshot end.png\n"),
    # Play on an artist's row.
    "artist-play": (BOOT + ROW + "press select\nwait 1500ms\n" + ROW + ARM + step("press play", "press play", "3s")
                    + "screenshot play.png\n" + step("press menu", "press menu") + "screenshot after.png\n"),
    # Play pressed and held on Music, with nothing playing.
    "music": (BOOT + ARM + step("Music: press play", "press play", "3s") + "screenshot play.png\n"
              + step("Music: press play", "press play", "3s")
              + step("Music: hold play", "hold play 2500ms", "3s") + "screenshot held.png\n"),
}


def build():
    OUT.mkdir(parents=True, exist_ok=True)
    # The core as committed, so that work in progress on core/ does not change the runs.
    head = OUT / "head"
    subprocess.run(f"rm -rf '{head}' && mkdir -p '{head}' && git -C '{REPO}' archive HEAD core sdk | tar -x -C '{head}'",
                   shell=True, check=True)
    run(sys.executable, head / "core/build.py", "--stock", STOCK, "--out", OUT / "core")
    stock_sites = build_ext.sites
    build_ext.sites = lambda: {**stock_sites(), **SITES}
    sys.argv = ["build_ext.py", "--stock", str(STOCK), "--out", str(OUT), str(HERE)]
    build_ext.main()
    stock_area = OUT / "stock-area.bin"
    stock_area.write_bytes(STOCK.read_bytes().ljust(AREA_BYTES, b"\0"))
    base = OUT / "base.bin"
    for p in (base, base.with_name(base.name + ".json")):
        p.unlink(missing_ok=True)
    run(INSTALLER, "backup", "--file", stock_area, "--out", base)
    run(INSTALLER, "build", "--stock", STOCK, "--base", base, "--patch", OUT / "core/rainbos-core.json",
        "--out", OUT / "area.bin")
    run(TESTLIB, "--tracks", 20, "--audio", "--seconds", 30, "--add", f"RainbOS/ext/list-keys.rbx={OUT / 'list-keys.rbx'}",
        "--out", OUT / "keys.img")


def summary(log):
    out, ev = [], {}
    for line in log.splitlines():
        if "] == " in line:
            out.append(line.split("] ", 1)[1].replace("log ", ""))
            continue
        m = re.search(r"probe (\w+) 0x[0-9a-f]+ = (0x[0-9a-f]+)", line)
        if not m:
            continue
        name, v = m.group(1), int(m.group(2), 16)
        if name == "seen":
            ev = {"phase": v >> 16, "code": v & 0xff}
        elif name == "type":
            t = v.to_bytes(4, "big").decode("latin-1")
            out.append(f"  ({ev['phase']}, {ev['code']:#04x}) {t}")
        elif name == "action":
            out[-1] += f" -> handler {v:#x} (function {v >> 2:#x})"
        elif name == "mark" and v:
            out[-1] += " ran " + ("the 0x7a logger" if v == 0x52455400 else f"logger {(v >> 16) & 0xff}")
        elif name == "row" and v:
            out[-1] += f" [row {v & 0xff} chosen]"
        elif name == "push":
            out.append(f"  push: runs the top node's +0x14 = {v:#x} (function {v >> 2:#x})")
    return "\n".join(out)


def main():
    names = sys.argv[1:] or list(RUNS)
    build()
    procs = {}
    for name in names:
        script = OUT / f"{name}.txt"
        script.write_text(PROBES + RUNS[name])
        (OUT / name).mkdir(exist_ok=True)
        procs[name] = subprocess.Popen(
            [str(EMU), "--firmware", str(OUT / "area.bin"), "--disk", str(OUT / "keys.img"), "--board", "0x50013",
             "--quiet", "--power", "battery", "--script", str(script), "--out", str(OUT / name)],
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    for name, p in procs.items():
        p.communicate()
        log = (OUT / name / "run.log").read_text()
        print(f"### {name}{'' if 'end of script' in log else ' (script did not finish)'}")
        text = summary(log)
        (OUT / f"{name}.summary.txt").write_text(text + "\n")
        print(text)


if __name__ == "__main__":
    main()
