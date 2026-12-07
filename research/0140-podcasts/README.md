# 0140 podcasts

The runs behind [ticket 0140](../../../rainbow-ipod-installer/issues/features/0140-testlib-podcasts-as-itunes-writes-them.md):
what iTunes writes on an episode that testlib did not, and the 3.1.1 test that chooses the podcast Now Playing.
Nothing here is part of the core. Images, runs and screenshots stay here and git ignores them.

| File | What it is |
|---|---|
| `dumpdb.py` | prints each episode's `mhit` header and strings from an iTunesDB, optionally one title |
| `fields.py` | counts the values of `mhit +0xa4` to `+0xa7`, `+0xb2` and whether `+0x8c` is set over a database's episodes |
| `run.py` | builds `chapter_disk.py`'s disk (or `BASE`), sets `mhit` bytes on every episode, boots stock 3.1.1 and plays "Database chapters" (`EP=0` the first episode), screenshots before and after three Selects; `TAIL` replaces the steps after the episode row |
| `scan.py` | every instruction in the stock image matching a pattern, read at run time |
| `watch.py`, `watch2.py` | read watchpoints through rainbow-emu's GDB stub, on the episodes' track `+0xa6` |

`run.py baseline` and `run.py a7 0xa7=1` show the difference: without the flag the first Select is the scrubber
and the second the rating; with it the first shows the chapter's title above the bar and the second the show notes.
`scan.py` and the watchpoints need capstone in `.venv` (`python3 -m venv .venv && .venv/bin/pip install capstone pillow`).
