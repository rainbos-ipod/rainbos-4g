# 0067 up next queue stub

The research stub behind
[the up next queue findings](../../../rainbow-ipod-installer/docs/research/up-next-queue.md), ticket 0067. It
sends Apple's own hold-Select add to the playing queue instead of On-The-Go: after the playing song (Play Next)
or at the end (Play Later), and checks in `rainbow-emu` that the player plays them in that order without stopping
the song it is playing. It is not part of the core.

| File | What it is |
|---|---|
| `queue.c` | the stub: two trampolines and their C handlers, for `0xb1cd4` (the hold add) and `0x47ea4` (append an entry to a list) |
| `run.py` | builds the stub, runs it in `break_log` on testlib's `books.img`, and checks the queue and the play order |

Nothing built is committed: `run.py` writes the object, the linked blob, `run.log` and screenshots under `out/`,
which git ignores. The stub contains no Apple bytes; the image is read from your own copy at run time.

## Build and run

Needs Apple clang, `python3`, [`rainbow-emu`](../../../rainbow-emu)'s `break_log` with its `hold` step, built with
`cargo build --release --examples`, the stock 3.1.1 image and `tools/testlib/runs/books.img`
(`testlib --tracks 100 --audio --audiobooks`). The defaults are `~/ipod-research/4g-mono/stock/Firmware-4.3.1.1`,
that image and `~/code/rainbow-emu/target/release/examples/break_log`; override with `FIRMWARE`, `DISK` and
`BREAK_LOG`.

```sh
python3 research/0067-up-next-queue/run.py --shots
```

It takes about a minute and ends with `PASS`. At step 0 it loads the stub at `0x10380000`, zeroes the debug block
at `0x10381000` and writes a branch over the first instruction of `0xb1cd4` and of `0x47ea4`. The word at
`0x10381004` is the mode, which the run pokes before each hold: 0 leaves Apple's add alone, 1 is Play Next and 2 is
Play Later. The steps are in `run.py`'s docstring; the debug block's words are described at the top of `queue.c`.
