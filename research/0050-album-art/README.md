# 0050: album art on the 4G mono

Stubs and runs behind [the album art findings](../../../rainbow-ipod-installer/docs/research/album-art-on-the-4g-mono.md),
ticket [0050](../../../rainbow-ipod-installer/issues/features/0050-album-art-on-the-4g-mono.md). Research only, not
part of the build. `run.sh` repeats every measurement in the note in about two minutes.

Nothing here holds Apple bytes. Screens of Apple's interface, frame buffer dumps, the test pictures (made from a
macOS sample picture) and the fetched JPEG decoder go to `runs/`, `art/` and `build/`, which git ignores.

| File | What it is |
|---|---|
| `fbwatch/` | A driver over the rainbow-emu library: scripted input, frame buffer watch, breakpoint logs with stack dumps, a picture put into the frame buffer before each LCD push, running loaded code on the emulated CPU with an instruction count, and free-heap sampling. Its header lists the steps |
| `lib.py`, `res.py`, `bmap.py` | Static reads of the stock image: disassembly helpers, the English resource file at `0x1a5078`, and `BMap` resources decoded and printed |
| `bt.py` | Turns fbwatch's stack dumps into return-address chains |
| `png.py`, `fb2pgm.py` | Reads a screenshot; renders a frame buffer dump in the screenshot's greys |
| `convert.py` | The computer-side conversion prototype: a square picture to 2-bit, four-shade, `BMap`-layout rows |
| `bench/` | `bench.c` decodes a JPEG held in RAM with TJpgDec R0.03, scales to 48 x 48, dithers and packs, for ARM7TDMI. `build.sh` fetches TJpgDec into `build/` and links at `0x11800000` |
| `nowplaying.txt` | A rainbow-emu script that opens Now Playing on stock |
| `run.sh` | Everything above, in order |

The bench runs with interrupts off at the interface task's event-loop site `0x7cdec`, on memory the heap had
given to the read-ahead cache, so the run is not usable afterwards. Instruction counts are exact; the emulator
charges one cycle per instruction, which real ARM7TDMI code does not achieve.
