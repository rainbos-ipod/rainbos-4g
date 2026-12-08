#!/usr/bin/env python3
"""Time from the Select that plays a podcast episode to Now Playing, per firmware and extension set (ticket 0136's
freeze at podcast start).

    python3 research/0136-freeze/measure.py [--tracks N] [--episode track|database|many|none] [config ...]

A config is `stock`, `core`, or `core+<ext>[+<ext>...]`, or `all` for the core and every extension the player has.
Builds under build/freeze (or $FREEZE_WORK) the core, every extension, and a disk like the chapters test's,
with N songs (default 10), then per config boots rainbow-emu, opens Rainbow Cast's episodes, presses Select on
the episode and screenshots every 250 ms for 40 s. Prints, per config, when Now Playing first shows a time and the
probes logged after the Select: Apple's hold add (0xb1cd4), Select on an episode (0xa781c), Apple's file open
(0xa33d4) and the browse walk (0x6e400), then the core's heap events with their times and Apple's alloc counts,
as the player's heap.txt has them. Two emulators at a time, on an iFlash drive.

Environment: FREEZE_REAL="show,episode" plays from a copy of the player's iTunesDB and episodes in
build/freeze/real (REAL_FILES), never committed; FREEZE_TRACK replaces the AAC book of "Chapter track" (see
podcast_file.py); FREEZE_SECONDS sets the songs' length; FREEZE_HOLD holds Select instead; FREEZE_CHOOSE holds,
opens Chapters and chooses a chapter; FREEZE_PROBES adds probes; FREEZE_RBX_<NAME> uses another build of an
extension; FREEZE_TAG names the run; FREEZE_DISK_KIND hdd for the Toshiba drive. An extension's code runs at its
load address less 0x10000000 (load.txt has the address), which is where its probes go.
"""
import os
import shutil
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent.parent
CORE = REPO / "core"
sys.path.insert(0, str(CORE))
from paths import EMU, EXTENSIONS, INSTALLER, STOCK, TESTLIB  # noqa: E402
CHAPTERS = EXTENSIONS / "chapters"
sys.path.insert(0, str(CHAPTERS))
from test_e2e import AREA_BYTES, run  # noqa: E402
from test_audiobooks import now_playing_times  # noqa: E402
import chapter_disk  # noqa: E402
import test_chapters as tc  # noqa: E402

WORK = Path(os.environ.get("FREEZE_WORK", REPO / "build/freeze"))
PLAYER = ["album-art", "album-artists", "album-mix", "chapters", "crossfeed", "custom-eq", "gapless", "hold-menu",
          "long-names", "mono-audio", "quick-scroll", "up-next"]
ROWS = {"track": 0, "database": 1, "many": 2}
SHOTS, STEP_MS = 160, 250
HOLD = bool(os.environ.get("FREEZE_HOLD"))
PRESS = "hold select 1500ms\n" if HOLD else "press select\n"
# FREEZE_CHOOSE=1: hold Select, open Chapters and choose its second chapter, which starts the episode there.
if os.environ.get("FREEZE_CHOOSE"):
    PRESS = "hold select 1500ms\nwait 1s\npress select\nwait 1s\nturn 9\nwait 300ms\nscreenshot chosen.png\npress select\n"
SECONDS = int(os.environ.get("FREEZE_SECONDS", 600))
NAMES = {"0xb1cd4": "hold", "0xa781c": "play_row", "0xa33d4": "open", "0x6e400": "browse_nth"}
# FREEZE_PROBES="name=0xaddr,...": more places to count, such as an extension's functions where it loaded.
NAMES.update({a: n for n, a in (x.split("=") for x in os.environ.get("FREEZE_PROBES", "").split(",") if x)})
PROBES = "".join(f"probe-at {a} heap\n" for a in NAMES)


def build_firmware():
    WORK.mkdir(parents=True, exist_ok=True)
    run(sys.executable, CORE / "build.py", "--stock", STOCK, "--out", WORK / "core")
    for ext in PLAYER:
        run(sys.executable, CORE / "build_ext.py", "--stock", STOCK, "--out", WORK, EXTENSIONS / ext)
    stock_area = WORK / "stock-area.bin"
    stock_area.write_bytes(STOCK.read_bytes().ljust(AREA_BYTES, b"\0"))
    base = WORK / "base.bin"
    for p in (base, base.with_name(base.name + ".json")):
        p.unlink(missing_ok=True)
    run(INSTALLER, "backup", "--file", stock_area, "--out", base)
    area = WORK / "area.bin"
    run(INSTALLER, "build", "--stock", STOCK, "--base", base, "--patch", WORK / "core/rainbos-core.json", "--out", area)
    book = WORK / "book.m4b"
    run(TESTLIB, "m4b", "--hours", 1, "--rate", 22050, "--channels", 1, "--out", book)
    (WORK / "named.m4b").write_bytes(chapter_disk.add_chapters(book.read_bytes(), chapter_disk.AAC_CHAPTERS))
    (WORK / "many.m4b").write_bytes(chapter_disk.add_chapters(book.read_bytes(), chapter_disk.many_chapters()))
    return stock_area, area


def build_disk(config, tracks):
    exts = extensions(config)
    img = WORK / f"disk-{tracks}-{config}-{os.getpid()}.img"
    if REAL:
        files = [a for f in REAL_FILES for a in ("--add", f"iPod_Control/Music/{f}={WORK / 'real' / Path(f).name}")]
        run(TESTLIB, "--tracks", 10, "--audio", "--itunesdb", WORK / "real/iTunesDB", *files,
            "--add", f"RainbOS/hello.txt={CORE / 'test_e2e.py'}",
            *(a for n in exts for a in ("--add", f"RainbOS/ext/{n}.rbx={rbx(n)}")), "--out", img)
        return img
    named, many = Path(os.environ.get("FREEZE_TRACK", WORK / "named.m4b")), WORK / "many.m4b"
    run(TESTLIB, "--tracks", tracks, "--audio", "--seconds", SECONDS,
        "--add", f"{chapter_disk.CHAPTER_TRACK_PATH}={named}", "--add", f"{chapter_disk.MANY_PATH}={many}",
        "--add", f"RainbOS/hello.txt={CORE / 'test_e2e.py'}",
        *(a for n in exts for a in ("--add", f"RainbOS/ext/{n}.rbx={rbx(n)}")), "--out", img)
    chapter_disk.disk(str(img), named.stat().st_size, many.stat().st_size)
    return img


# FREEZE_REAL="show,episode": a copy of the player's iTunesDB and episode files in build/freeze/real, which stay out of
# the repository; the show and episode rows to play.
REAL = tuple(int(x) for x in os.environ["FREEZE_REAL"].split(",")) if os.environ.get("FREEZE_REAL") else None
REAL_FILES = ["F19/WDFS.m4a", "F15/ZGSH.m4a"]


def rbx(name):
    """FREEZE_RBX_<NAME>, such as FREEZE_RBX_CHAPTERS, names another build of an extension."""
    return os.environ.get(f"FREEZE_RBX_{name.upper().replace('-', '_')}", WORK / f"{name}.rbx")


def extensions(config):
    return [] if config in ("stock", "core") else PLAYER if config == "all" else config.split("+")[1:]


def script(episode, config):
    # Album Artists puts a row before Podcasts in Music.
    shots = "".join(f"wait {STEP_MS}ms\nscreenshot s{i:03}.png\n" for i in range(SHOTS))
    shows = tc.OPEN + tc.down(tc.PODCASTS + ("album-artists" in extensions(config))) + tc.OPEN
    if REAL:
        return (PROBES + tc.BOOT + shows + tc.down(REAL[0]) + tc.OPEN + tc.down(REAL[1])
                + "screenshot list.png\nlog select\n" + PRESS + shots + "log end\n")
    nav = shows + (tc.down(1) + tc.OPEN if episode == "none" else tc.OPEN + tc.down(ROWS[episode]))
    return PROBES + tc.BOOT + nav + "screenshot list.png\nlog select\n" + PRESS + shots + "log end\n"


def measure(config, tracks, episode, firmware):
    img = build_disk(config, tracks)
    name = f"{tracks}-{episode}-{config}{os.environ.get('FREEZE_TAG', '')}"
    out = WORK / name
    shutil.rmtree(out, ignore_errors=True)
    out.mkdir()
    (WORK / f"{name}.txt").write_text(script(episode, config))
    subprocess.run([str(EMU), "--firmware", str(firmware), "--disk", str(img), "--board", "0x50013", "--quiet", "--disk-kind", os.environ.get("FREEZE_DISK_KIND", "flash"),
                    "--power", "battery", "--script", str(WORK / f"{name}.txt"), "--out", str(out),
                    "--save-disk", str(out / "disk.img")],
                   stdout=subprocess.DEVNULL, stderr=subprocess.STDOUT, check=False)
    img.unlink()
    heap = subprocess.run([str(TESTLIB), "cat", str(out / "disk.img"), "RainbOS/heap.txt"], capture_output=True,
                          text=True).stdout
    (out / "heap.txt").write_text(heap)
    (out / "load.txt").write_text(subprocess.run([str(TESTLIB), "cat", str(out / "disk.img"), "RainbOS/load.txt"],
                                                 capture_output=True, text=True).stdout)
    (out / "disk.img").unlink()
    events = [(f.split()[0][6:], int(f.split()[1][3:]), int(f.split()[4][7:])) for f in heap.splitlines()
              if f.startswith("event=")]
    log = (out / "run.log").read_text()
    after = log.split(" s] select\n", 1)[-1]
    counts = {}
    for line in after.splitlines():
        for addr, n in NAMES.items():
            if f"at 0x{int(addr, 16):08x}:" in line:
                counts[n] = counts.get(n, 0) + 1
    first, times = None, []
    for i in range(SHOTS):
        png = out / f"s{i:03}.png"
        if not png.exists():
            break
        t = now_playing_times(png)[0]
        if HOLD:
            t = None if png.read_bytes() == (out / "list.png").read_bytes() else i
        times.append(t)
        if t is not None and first is None:
            first = (i + 1) * STEP_MS + (1500 if HOLD else 0)
    return name, first, times, counts, "end of script" in log, events


def main():
    args = sys.argv[1:]
    tracks, episode = 10, "database"
    while args and args[0].startswith("--"):
        opt, val, *args = args
        if opt == "--tracks":
            tracks = int(val)
        elif opt == "--episode":
            episode = val
    configs = args or ["stock", "core"] + [f"core+{e}" for e in PLAYER] + ["all"]
    stock_area, area = build_firmware()
    with ThreadPoolExecutor(2) as pool:
        jobs = [pool.submit(measure, c, tracks, episode, stock_area if c == "stock" else area) for c in configs]
        for j in jobs:
            name, first, times, counts, done, events = j.result()
            seen = [t for t in times if t is not None]
            print(f"{name:40} now playing at {first} ms, elapsed {seen[:1]}..{seen[-1:]} probes {counts}"
                  f"{'' if done else ' (script did not finish)'}", flush=True)
            print("   ", " ".join(f"{e}@{ms / 1000:.1f}s/{a}" for e, ms, a in events), flush=True)


if __name__ == "__main__":
    main()
