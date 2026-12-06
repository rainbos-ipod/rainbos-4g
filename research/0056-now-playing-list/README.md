# 0056 Now Playing list stub

The research stub and runs behind
[where the Now Playing list's bytes go](../../../rainbow-ipod-installer/docs/research/now-playing-list-memory.md),
ticket 0056. The stub replaces three of Apple's list functions so the playing list keeps one order cache instead of
five, and the runs measure what that saves and check that playback, shuffle and up next still behave. It is not
part of the core.

| File | What it is |
|---|---|
| `trim.c` | the stub: `pos_scan` for `0x7205c` (entry to position), `id_walk` for `0x65394` (ID to entry), and `order_trim` around `0x3a768` (builds an order cache) |
| `run.py` | builds the stub and testlib libraries, plays Shuffle Songs (or Songs with `--songs`) in `break_log` with each variant, `stock`, `scan`, `walk` and `trim`, and prints free heap, the cost a song, which caches exist, and whether the songs played in order |
| `up_next_check.py` | runs [0067's up next check](../0067-up-next-queue/) unchanged with the `trim` variant installed beside it |

Nothing built is committed: the scripts write the objects, linked blobs, libraries, logs and screenshots under
`out/`, which git ignores. The stub contains no Apple bytes.

## Build and run

Needs Apple clang, `python3`, `tools/testlib` built, the stock 3.1.1 image at
`~/ipod-research/4g-mono/stock/Firmware-4.3.1.1` (or `FIRMWARE`), and `break_log` from
[`rainbow-emu`](../../../rainbow-emu) built with `cargo build --release --examples`. The default path is a build of
commit `2f01682` at `~/ipod-research/0056/emu-2f01682`; set `BREAK_LOG` for another. `break_log` at `e03179f`
fails the last check of 0067's run on stock, so prefer `2f01682`.

```sh
python3 research/0056-now-playing-list/run.py                 # 1,000 and 5,000 songs, all variants, about 3 min
python3 research/0056-now-playing-list/run.py --songs --variants stock,trim
python3 research/0056-now-playing-list/run.py --tracks 28000 --variants stock,trim   # about 15 min
python3 research/0056-now-playing-list/up_next_check.py
```

`run.py` loads the stub at `0x10380000` and its debug block at `0x10381000` at step 0, writes a branch over the
first instruction of each replaced function, and boots. On 28,000 songs stock stalls on the first song, so the run
prints FAILED for it by design; trim plays. `up_next_check.py` puts the stub at `0x10384000`, beside 0067's, and
ends with 0067's PASS or FAILED and the stub's counters.

The debug block's words: magic, position lookups, of them scans, ID lookups, of them scans, arrays freed, the last
list, entries read by scans, lookups that found nothing, tree walks.
