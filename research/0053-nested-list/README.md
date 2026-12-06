# 0053 nested list stub

The research stub behind
[the nested-list findings](../../../rainbow-ipod-installer/docs/research/nested-lists.md), ticket 0053. It is an
extension on the core's lists, not part of the build: a three-level list, Shows (8 rows), Episodes (4) and Chapters
(5), that opens from the last Music item and from holding Select on a browse row, Artists among them. Choosing a
show or an episode opens the next level, choosing a chapter marks it with `*`, and Menu goes back a level each time.
At each choice it logs the row, the list's screen and Apple's level record to `RainbOS\load.txt`.

It grew out of [the 0045 stub](../0045-list-stub/), which drove Apple's list screen directly; this one uses the
core's `open_list`, which ticket 0053 changed to keep a list per level.

| File | What it is |
|---|---|
| `nested.c`, `extension.json` | the extension, with one hook, `hold_add` |
| `harness.py` | builds the core, the extension and a disk of 20 one-second songs, and runs scripts in rainbow-emu |
| `test_nested.py` | the test: two runs, from Music and from Artists, checked by screens and by `load.txt` |
| `montage.py` | puts a run's screenshots side by side, to check them by eye |

Everything built goes under `build/nested-test`, which git ignores. Nothing here holds Apple's bytes.

## Run

```sh
python3 research/0053-nested-list/test_nested.py
```

It needs what `core/test_e2e.py` needs and runs the emulator snapshot `~/ipod-research/bin/rainbow-emu-f1`, or
`$RAINBOW_EMU`. It takes about ten seconds. To try a script of your own:

```sh
python3 research/0053-nested-list/harness.py <name> <script.txt>
```

prints the end of `run.log` and the run's `load.txt`; the screenshots are in `build/nested-test/<name>/`. Set
`REBUILD=1` after changing the core or the stub.

## What the runs check

- **From Music.** Shows, then Show G, the seventh row, below the first screen; G episode 3; G3 chapter 2, marked.
  Menu shows G's episodes with G episode 3 highlighted; G episode 4 opens its chapters; Menu, Menu shows Shows
  scrolled to Show G, highlighted; Menu shows Music with Shows highlighted. `load.txt` reads show 6, episode 2,
  chapter 1, episode 3. The lists go on Artists' screen `0x2610`, Albums' `0x260f`, then `0x2610` again.
- **From Artists.** A hold on the second artist opens Shows on Albums' screen; Show B and B episode 1 open the next
  two levels on Genres' `0x2612` and Albums'. Menu three times gives Artists back with the same pixels as before the
  hold, and choosing the artist then opens its albums.

The wheel ignores its first four positions after a screen changes, so the scripts turn 4 first.
