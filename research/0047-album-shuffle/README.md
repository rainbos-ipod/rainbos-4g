# 0047 album shuffle

The runs and models behind ticket 0047's
[findings on album shuffle](../../../rainbow-ipod-installer/docs/research/album-shuffle.md). Nothing here is part
of the build, and nothing here holds Apple bytes: the runs read the stock image from `~/ipod-research`.

| File | What it is |
|---|---|
| `probe/` | `shufprobe`, rainbow-emu's `break_log` example with watchpoints, RAM dumps and play-list dumps added |
| `run.sh` | one scripted run: set Settings > Shuffle, start Shuffle Songs, log the source and shuffled play lists |
| `order.py` | reads a run's log and prints the play order as album letter and track number, with checks |
| `model.py` | a model of 3.1.1's shuffle, `0x4b5cc`, compared with a run's play list |
| `sites.py` | checks the instruction words at every site the findings name |

## Setup

```sh
git clone ~/code/rainbow-emu target/rainbow-emu && git -C target/rainbow-emu checkout 46477d2
(cd probe && cargo build --release)
../../tools/testlib/target/release/testlib --tracks 40 --audio --out lib40.img --db lib40.db
```

The 40-track library has four albums: A has 8 tracks, B 10, C 10 and D 12. `shufprobe` builds against the clone,
so other people's changes to rainbow-emu don't change the runs.

## Runs

`run.sh <name> <selects> [shufprobe options]` presses Select on Settings > Shuffle `<selects>` times (1 Songs,
2 Albums). `BEFORE` adds steps at reset, `AFTER` adds steps after the presses. The settings object and the
random state sit at the same addresses in every run of this script: `0x11f428ec` and `0x10419d90`.

```sh
./run.sh songs 1 --break 0xb491c --mem r0:0:1          # Songs; the first [r0] line is the seed
./run.sh albums 2 --break 0xb491c --mem r0:0:1         # Albums
AFTER="--do poke:0x11f4297f:01" ./run.sh mix 2 --break 0xb491c --mem r0:0:1   # the hidden flag, +0x93
SEED="--do poke:0x10419d90:b179371e01000000"           # state 0x1e3779b1 and the seeded flag
AFTER="--do poke:0x11f4297f:01 $SEED" ./run.sh mix-seed 2
FIX="--do poke:0x1004b884:0a70a0e1080047e0010080e2646d01eb080080e0072185e0001185e0103092e5100091e5103081e5100082e5017047e2080057e1f2ffff8a"
BEFORE="$FIX" AFTER="--do poke:0x11f4297f:01 $SEED" ./run.sh mixfix-seed 2
python3 order.py runs/mix-seed.txt
python3 model.py runs/mix-seed.txt 0x1e3779b1 1 1      # <log> <seed> <albums> <inner>
python3 sites.py
```

`FIX` is the in-place fix for the inner shuffle's index, 14 words at `0x4b884`. The seed fix, 7 words at
`0xa6e34`, is `--do poke:0x100a6e34:040094e5000050e30300001a35b4ffeb0301c0e3010080e2040084e5`; to test it, force a
seed of 0 with `--do poke:0x10072890:0000a0e30ef0a0e1` in `BEFORE`. The findings list every run and its result.
