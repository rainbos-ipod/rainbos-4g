# 0142 lyrics

The runs behind [ticket 0142](../../../rainbow-ipod-installer/issues/features/0142-lyrics-on-now-playing-in-the-emulator.md):
how Now Playing steps on Select, how the podcast show notes take their lines, and where the Lyrics extension
([extensions/lyrics](../../extensions/lyrics/)) joins in. Nothing here is part of the build. Runs, disks and
screenshots go in `work/` and `runs/`, which git ignores.

| File | What it is |
|---|---|
| `scripts.py` | names the script each bytecode run is in, from rainbow-emu's `break_log` output with `--break 0x8f97c --mem r4:0x20:2` |
| `emu2.sh` | runs `~/ipod-research/bin/rainbow-emu-0106` with at most two copies at once, for `RAINBOW_EMU` |

`break_log` is rainbow-emu's example, copied into `work/` so that a rebuild does not change it under a run. On a
testlib `--podcasts` disk (`testlib --tracks 10 --audio --seconds 300 --podcasts`), from boot:

```sh
SONG="--do wait:10000 --do press:select --do turn:19 --do press:select --do wait:3000"       # Shuffle Songs
EPISODE="--do wait:10000 --do press:select --do turn:4 --do press:select --do turn:20 --do press:select \
  --do press:select --do press:select --do wait:4000"                                           # Long Description
work/break_log --firmware Firmware-4.3.1.1 --disk work/base.img --break 0x8f97c --mem r4:0x20:2 --max 400 \
  $SONG --do arm --do press:select --do press:select --do press:select --do press:select > work/song.txt
python3 scripts.py work/song.txt
```

For a song the four Selects run `0x7ed` (to the scrubber), `0x7f0` then `0x7fa` (the rating), `0x7fb` then `0x7ee`
(the time bar), and `0x7ed` again; for an episode `0x7ed`, `0x7f0` then `0x853` and `0x854` (the show notes), and
`0x855` then `0x744` and `0x7df` (Now Playing built again). Also used:

- `--do poke:0x101b9817:3b085339 --do poke:0x101b981b:3a000043` before boot, which makes `0x7fb` call `0x853`: stock
  3.1.1 then opens the show notes for a song, with only the title line, and Select there stays;
- `--break 0x75584` with the lookups' registers, which shows the show notes asking `'Str '` `0x5001` to `0x5004` for
  an episode and only `0x5001` for a song, and `--do peek` of the four line views (`0x1055a14c`, `0x10559598`,
  `0x105594bc`, `0x105593e0` in these runs), whose `+0x54` is 0 for a song: a line measures its text only when the
  provider says it changed;
- a script with `probe-at 0x722c0` after a press, which times the lyrics step.
