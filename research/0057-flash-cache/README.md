# Ticket 0057: restarts with a smaller read-ahead cache

Tools used to look for why two AAC files over 8 MiB restarted the development player with a 32-block read-ahead
cache. The findings are in
[heap-at-run-time.md](../../docs/research/heap-at-run-time.md) (ticket 0057).

- `song_image.py` builds a testlib disk image whose songs are real MP4 files: it adds each file next to a testlib
  song and rewrites that song's `mhit` in place (path, type `M4A `, size, length, bit rate, sample rate).
  `moov_last()` moves `moov` after `mdat` and shifts `stco`, as ffmpeg writes a file without `+faststart`.
  `core/test_memory.py` uses both.
- `rsp_log.py` connects to rainbow-emu's GDB stub at a script's `gdb <port>` line, sets breakpoints and prints the
  registers and chosen words at each hit. The script waits at that line until the tool detaches, so input after it
  happens only then.

Replicas of the two files were encoded with ffmpeg from the same albums' lossless sources at the same bit rate and
length, with `moov` at the end; their `moov` atoms came out within 0.2% of the size the player's files had. They are
not in the repository.
