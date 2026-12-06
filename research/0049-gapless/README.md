# 0049: what stands between two tracks

Stubs and runs behind [the gapless findings](../../../rainbow-ipod-installer/docs/research/gapless-between-tracks.md).
Nothing here holds Apple bytes: the scripts read the stock image from `~/ipod-research` at run time, the stub is
our own code, and the test audio is generated.

## Files

| File | What it does |
|---|---|
| `stub/ext.c`, `stub/build.py` | The gapless stub: 16 handlers in C, each with the shape of a RainbOS extension hook, about 2 KiB at `0x370000` with its state at `0x378000`. `build.py` checks each site's stock word, builds a trampoline per site as the core does for an extension (save the registers, call the handler, restore, run the site's instruction, continue after it), and writes `stub/out/ext_steps.txt`, the probe steps that load the code and branch each site to its trampoline |
| `probe/` | The emulator probe, grown from 0048's: `mkimg` builds an album whose tracks are given files (and can fill the `mhit` timing fields); `run` adds `load` and `events` steps. Pinned to rainbow-emu `e03179f` (re-pinned from `00e3a7c`, whose early write interrupt cut Apple's Preferences save short) and rainbos-4g `f6fb74a` |
| `media/split.py` | Writes one continuous signal split into WAV tracks of given lengths: a 440 Hz sine at half scale on the left and, with `--counter`, the source frame number on the right |
| `run.sh` | Opens Songs, loads the stub (unless `STOCK=1`), plays the first song, records the I2S output and lists the joins |
| `eqrun.sh` | The same after choosing a Settings > EQ row, logging the EQ loader `0x105884` |
| `joins.py` | Reads a `--counter` recording: what played, in source frames, and per join the frames lost and the frames between the tracks |
| `silence.py`, `lag.py` | For tone-only recordings (MP3): the silent runs, and how late the tone plays against its source |
| `compare.py` | Compares two recordings sample by sample from their first sound |
| `nav.sh`, `dis.sh`, `py.sh` | Navigation to Music > Songs; disassembly with 0048's helpers |
| `x.sh` | The first experiments: stock plus raw instruction pokes, applied after the first track starts |

## Rebuild and rerun

```sh
export PATH=~/.rustup/toolchains/stable-aarch64-apple-darwin/bin:$PATH
(cd probe && cargo build --release)
mkdir -p img runs
P=probe/target/release/gapless-probe
python3 media/split.py media/c 44417 30011 52000 40000 --counter
python3 media/split.py media/t 132449 30011 52000 40000 --counter
python3 media/split.py media/a 166428 --counter
$P mkimg --kind wav --files media/c1.wav,media/c2.wav,media/c3.wav,media/c4.wav --out img/c-wav.img
$P mkimg --kind wav --files media/t1.wav,media/t2.wav,media/t3.wav,media/t4.wav --out img/t-wav.img
$P mkimg --kind wav --files media/a1.wav --out img/a-wav.img
python3 stub/build.py

# stock and the stub on the same split tone: the per-join table in the findings
STOCK=1 MS=6000 ./run.sh img/c-wav.img stock-c 44417 30011 52000 40000
MS=6000 ./run.sh img/c-wav.img stub-c 44417 30011 52000 40000
STOCK=1 MS=8000 ./run.sh img/t-wav.img stock-t 132449 30011 52000 40000
MS=8000 ./run.sh img/t-wav.img stub-t 132449 30011 52000 40000

# stock's joins and the Preferences save (0xe52cc, its write 0x93c50), as amended on 2026-12-06
STOCK=1 MS=6000 EV=0x116de4,0x116794,0xe52cc,0x93c50 ./run.sh img/c-wav.img stock-c-e03 44417 30011 52000 40000
STOCK=1 MS=8000 EV=0x116de4,0x116794,0xe52cc,0x93c50 ./run.sh img/t-wav.img stock-t-e03 132449 30011 52000 40000

# the engine timeline of a stock join
STOCK=1 EV=0x116e94,0x116de4,0x116794,0x15e0bc,0x157df4,0x1164a0 ./run.sh img/c-wav.img stock-ev 44417 30011 52000 40000

# under R & B (EQ row 16): the split, gapless, against the unsplit track on stock
STOCK=1 ./eqrun.sh img/a-wav.img eq-ref 16
./eqrun.sh img/c-wav.img eq-stub 16
python3 compare.py runs/eq-ref/out.wav runs/eq-stub/out.wav 166428

# MP3: stock and the stub; lag.py inside each track gives the frames inserted before it
python3 media/split.py media/s 132449 30011 52000 40000
for k in 1 2 3 4; do lame --quiet -b 128 media/s$k.wav media/s$k.mp3; done
$P mkimg --kind mp3 --files media/s1.mp3,media/s2.mp3,media/s3.mp3,media/s4.mp3 --frames 132449,30011,52000,40000 \
  --timing 576:132449:607,576:30011:1669,576:52000:1568,576:40000:896 --out img/s-mp3.img
STOCK=1 MS=8000 ./run.sh img/s-mp3.img stock-mp3 && python3 silence.py runs/stock-mp3/out.wav
MS=8000 ./run.sh img/s-mp3.img stub-mp3 && python3 silence.py runs/stub-mp3/out.wav
for at in 20000 150000 190000 240000; do python3 lag.py runs/stub-mp3/out.wav $at; done

# AAC from Apple's encoder, with iTunSMPB: stock plays track 1 late by 1,088 frames (lag.py at 40000 to 100000; the
# 440 Hz tone's near-repeat every 401 frames makes single windows ambiguous)
mkdir -p media/aac && for k in 1 2 3 4; do afconvert -f m4af -d aac -b 128000 media/s$k.wav media/aac/s$k.m4a; done
$P mkimg --kind m4a --files media/aac/s1.m4a,media/aac/s2.m4a,media/aac/s3.m4a,media/aac/s4.m4a \
  --frames 132449,30011,52000,40000 --out img/s-m4a.img
STOCK=1 MS=8000 ./run.sh img/s-m4a.img stock-m4a && python3 silence.py runs/stock-m4a/out.wav
```

`run.sh` prints the stub's state words at `0x378000` after the run: armed, near, the short-slot note (buffer,
bytes), then counters of handoffs, drains and short slots (see `struct state` in `ext.c`).

The emulator plays only what the read-ahead cache took at play start: 24.9 MB on the test libraries. Past that,
playback stops, on stock too, so keep a test album well under it.
