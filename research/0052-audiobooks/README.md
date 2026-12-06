# 0052 audiobooks

The runs behind
[the audiobook limit measurements](../../../rainbow-ipod-installer/docs/research/audiobook-limits-measured.md),
ticket 0052. They play testlib's long audiobook set on stock 3.1.1 in rainbow-emu and record what Now Playing shows
and what the player does underneath. Nothing here is part of the core.

| File | What it is |
|---|---|
| `make-images.sh` | builds every disk image the note measured, from testlib and the scripts below |
| `bookmark.py` | sets every audiobook's database bookmark (`mhit+0x6c`), so a book resumes near its end |
| `mdhdv0.py` | rewrites the version 1 `mdhd` of the 28 h 44.1 kHz books as version 0, duration saturated or wrapped |
| `chapters.py` | adds a QuickTime chapter track (`tref`/`chap` and a `text` trak) to a `testlib m4b` book |
| `dbpatch.py` | points one database entry at another file of the same name length, for the chapter books |
| `probe/` | a small Rust tool on the rainbow-emu library: break_log's steps plus memory scans, read and write watchpoints, `until:<addr>`, and `down`/`up` |
| `probe.py` | boots an image in `probe`, opens Music > Audiobooks, starts a book by its list index, runs steps |
| `run.py`, `bm.py` | the screen surveys: every book's Now Playing, from the start or from a bookmark |
| `endrun.sh` | plays one book from a bookmark one minute before its end, a screenshot every 2 s |
| `bl.py` | the first seek traces, through rainbow-emu's `break_log` copied to `target/bl` |
| `montage.py` | tiles screenshots into one PNG (needs Pillow) |

Nothing built is committed. Images, books, runs and screenshots stay here and git ignores them; they hold no Apple
bytes, but the screenshots are renders of Apple's screens. The firmware is read from
`~/ipod-research/4g-mono/stock/Firmware-4.3.1.1` at run time.

## Build and run

Needs testlib built (`tools/testlib`, `cargo build --release`), rainbow-emu next to this repository, Python 3 and,
for `montage.py`, Pillow.

```sh
./make-images.sh                                  # about 3 GB of sparse images
(cd probe && cargo build --release)
IMG=bm20.img ./probe.py check/10 10 wait:3000 shot:w3.png
```

The last line resumes "26 h 44.1 kHz mono" from its bookmark at 25:40:00 and saves Now Playing 3 s later as
`runs/check/10/w3.png`. It shows 25:39:23 with 20:37 left: the book plays from the right frame and Now Playing
shows a position 40 s early.

The Audiobooks list is in title order: 0 to 3 are the 12 h books (22.05 kHz mono, stereo, then 44.1 kHz mono,
stereo), 4 to 7 the 14 h books, 8 to 11 the 26 h, 12 to 15 the 28 h, 16 to 19 the 4 h, and 20 the 4 h book with a
version 1 `mdhd`. In the chapter images, the chapter book takes index 16 and the 4 h books move down one.

`probe.py` steps are the probe tool's: `wait:<ms>`, `press:<button>`, `down:<button>`, `up:<button>`,
`turn:<clicks>`, `shot:<file.png>`, `peek:<addr>:<words>`, `scan:<lo>:<hi>`, `break:<addr>`, `watch:<addr>`,
`rwatch:<addr>`, `regs:r<n>:<off>:<words>`, `max:<n>`, `until:<addr>`, and `trace:<addr>:<n>[:<skip>]`, which logs
the pc, r0 to r3 and lr of the core that reaches `addr` (after skipping it `skip` times) for its next `n` instructions.
With `EARLY=1` they run before the book is selected, which is how the open and resume paths were traced.
`FW=<file>` boots another firmware file, such as a firmware area built with the core, in place of stock.
Breakpoint addresses are as executed: image offsets for the main image, `0x400xxxxx` for code the AAC player
copies into fast RAM.

Examples from the note:

```sh
# The first frame the decoder asks for after resuming 26 h 44.1 kHz mono at 25:40:00 (3,979,337)
EARLY=1 IMG=bm20.img ./probe.py frame 10 break:0x141c4c max:3
# The value the codec's set-position routine receives: 92,360,388 ms, not 92,400,008
EARLY=1 IMG=bm20.img ./probe.py until 10 down:select wait:100 up:select until:0x40017ce0
# 200 chapters: from 2:30:00, Next twice stays at chapter 127 (2:31:11)
IMG=chap200c.img ./probe.py cap 16 wait:3000 press:next wait:2000 shot:n1.png press:next wait:2000 shot:n2.png
```
