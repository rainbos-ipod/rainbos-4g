# 0048: the audio path, and where EQ clips

Stubs and runs behind [the audio path findings](../../../rainbow-ipod-installer/docs/research/audio-path-and-eq.md).
Nothing here holds Apple bytes: the scripts read the stock image from `~/ipod-research` at run time, and the test
audio is generated.

## Files

| File | What it does |
|---|---|
| `osos.py` | Disassembly helpers over the stock `osos`, with the fast-RAM blocks and the MP3 and AAC overlays mapped to image offsets. `./py.sh -c "from osos import *; dis(0x115b68, 0x115d50)"` |
| `py.sh` | Python with capstone (the session venv) |
| `eqtable.py` | Decodes the 22 presets, both 55-record filter tables, and each preset's software gain and codec tone on the 4G. `--records` lists every record |
| `overlays.py` | Finds where each part of a fast-RAM dump comes from in the image |
| `hot.py`, `diff.py` | Group a measure step's PC histogram by function; compare two runs |
| `levels.py` | Level and clipped-sample count per step of a recorded `steps` track |
| `media/steps.py` | Writes `steps.wav`: 100 Hz, 1 kHz and 10 kHz sines at 0 to -18 dBFS |
| `probe/` | The emulator probe: `mkimg` builds a testlib library whose songs are a given file; `run` drives the player with `measure`, `capture`, `record`, `trace`, `watch`, `peek`, `dump` steps. Pinned to rainbow-emu `00e3a7c` and rainbos-4g `f0e26a9` |
| `nav.sh` | Boot, open Music > Songs, play the first song, then run extra steps |
| `eqnav.sh` | The same after choosing EQ row `<n>` in Settings > EQ; `REC=1` records the I2S output from the play press |

## Rebuild and rerun

```sh
export PATH=~/.rustup/toolchains/stable-aarch64-apple-darwin/bin:$PATH
(cd probe && cargo build --release)
mkdir -p media img
ffmpeg -loglevel error -y -f lavfi -i "anoisesrc=color=pink:amplitude=0.35:seed=7:duration=20,aformat=channel_layouts=stereo" \
  -f lavfi -i "sine=frequency=220:duration=20" -f lavfi -i "sine=frequency=1760:duration=20" \
  -filter_complex "[0][1][2]amix=inputs=3:normalize=0,volume=0.9" -ar 44100 -c:a pcm_s16le media/music.wav
lame --quiet -b 128 media/music.wav media/music128.mp3; lame --quiet -b 320 media/music.wav media/music320.mp3
afconvert -f m4af -d aac -b 128000 media/music.wav media/music128.m4a
afconvert -f m4af -d aac -b 256000 media/music.wav media/music256.m4a
(cd media && python3 steps.py)
P=probe/target/release/audio-probe
$P mkimg --kind mp3 --audio media/music128.mp3 --ms 20000 --out img/mp3.img
$P mkimg --kind m4a --audio media/music128.m4a --ms 20000 --out img/m4a.img
$P mkimg --kind wav --audio media/steps.wav --ms 18500 --tracks 3 --out img/steps-wav.img

# busy fraction per core, EQ off (row 0) and R & B (row 16)
./eqnav.sh img/mp3.img runs/mp3-off 0 --do wait:2000 --do measure:5000:play
./eqnav.sh img/mp3.img runs/mp3-rnb 16 --do wait:2000 --do measure:5000:play
./py.sh hot.py runs/mp3-off/play.pcs.csv
# where the gain clips: record the steps track through R & B
REC=1 ./eqnav.sh img/steps-wav.img runs/steps-rnb 16 --do wait:19000 --do record-stop:out
python3 levels.py runs/steps-rnb/out.wav
./py.sh eqtable.py
```

EQ rows: 0 Off, 1 Acoustic, 2 Bass Booster, 3 Bass Reducer, 4 Classical, 5 Dance, then alphabetical to 22 Vocal
Booster. `eqnav.sh` turns one row at a time because a long fast turn accelerates the list.
