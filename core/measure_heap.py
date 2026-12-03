#!/usr/bin/env python3
"""Measures Apple's heap in rainbow-emu on testlib libraries of increasing size.

    python3 core/measure_heap.py [--tracks 100,1000,...] [--firmware <area or Firmware-4.3.1.1>]

For each size it builds a library with audio, boots it on board 0x50013, and records free heap, the word at
0x103ca088: when the database parse driver starts, when the importer exits, around the pool of 256 KiB blocks that
0x31c9c fills after the import, on the main menu, and five seconds into Shuffle Songs. Prints a Markdown table.
Paths come from the same variables as test_e2e.py; everything it writes goes under build/measure.
"""

import argparse
import os
import re
import subprocess
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
HOME = Path.home()
STOCK = Path(os.environ.get("RAINBOW_STOCK", HOME / "ipod-research/4g-mono/stock/Firmware-4.3.1.1"))
EMU = Path(os.environ.get("RAINBOW_EMU", HOME / "code/rainbow-emu/target/release/rainbow-emu"))
TESTLIB = REPO / "tools/testlib/target/release/testlib"
WORK = REPO / "build/measure"
POOL_BLOCK = 0x40000

# The first-boot Language menu waits through the import; Select picks English. On the main menu (Music, Extras,
# Settings, Shuffle Songs, Backlight), four positions of dead zone and then five per row reach Shuffle Songs.
SCRIPT = """\
run-until 0x100d31b4
probe heap
probe-at 0xb7420 heap
probe-at 0x31cbc heap
probe-at 0x31cd4 heap
run-until 0x31ce0
probe heap
wait 5s
probe heap
press select
wait 2s
probe heap
turn 19
wait 500ms
press select
wait 5s
probe heap
screenshot shuffle.png
"""
POINTS = ["parse", "import", "pool_start", "pool_end", "scratch_freed", "settled", "main_menu", "shuffle"]


def measure(tracks, firmware):
    disk = WORK / f"lib{tracks}.img"
    if not disk.exists():
        subprocess.run([TESTLIB, "--tracks", str(tracks), "--audio", "--out", disk], check=True, capture_output=True)
    out = WORK / f"run{tracks}"
    out.mkdir(parents=True, exist_ok=True)
    script = WORK / "heap.txt"
    subprocess.run([EMU, "--firmware", firmware, "--disk", disk, "--board", "0x50013", "--quiet",
                    "--script", script, "--out", out], check=True, capture_output=True)
    values = [int(v) for v in re.findall(r"probe heap 0x103ca088 = 0x[0-9a-f]+ \((\d+)\)", (out / "run.log").read_text())]
    if len(values) != len(POINTS):
        raise RuntimeError(f"{tracks} tracks: expected {len(POINTS)} probes, got {values}; see {out / 'run.log'}")
    return dict(zip(POINTS, values))


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--tracks", default="100,1000,5000,10000,20000,50000")
    ap.add_argument("--firmware", type=Path, default=STOCK)
    a = ap.parse_args()
    WORK.mkdir(parents=True, exist_ok=True)
    (WORK / "heap.txt").write_text(SCRIPT)
    sizes = [int(t) for t in a.tracks.split(",")]
    with ThreadPoolExecutor(max_workers=os.cpu_count() // 2 or 1) as ex:
        results = dict(zip(sizes, ex.map(lambda n: measure(n, a.firmware), sizes)))

    print("| Tracks | At parse | After import | Import cost | Pool blocks | Main menu | Shuffle Songs | Shuffle cost |")
    print("|---:|---:|---:|---:|---:|---:|---:|---:|")
    for n, r in results.items():
        pool = (r["pool_start"] - r["pool_end"]) // POOL_BLOCK
        print(f"| {n:,} | {r['parse']:,} | {r['import']:,} | {r['parse'] - r['import']:,} | {pool} | "
              f"{r['main_menu']:,} | {r['shuffle']:,} | {r['main_menu'] - r['shuffle']:,} |")


if __name__ == "__main__":
    main()
