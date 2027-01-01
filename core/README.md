# The RainbOS 4G core

The core is the part of RainbOS written into Apple's firmware image. It checks for safe boot, loads extensions and
gives them an API, hooks and Apple's lists, strings, menus and Settings, tells flash from a hard disk, reports the
heap, fixes two shuffle bugs, stops Apple's EQ presets clipping, plays WAV tracks to their end, fixes four limits on
long audiobooks, fixes Apple's IDE DMA alignment check, and shows a crash screen. The core does fifteen things.

- **Safe-boot check.** When the database parse driver starts, about 6 s after reset on the player and 0.13 s in
  the emulator, the core asks the click wheel for the buttons held now and reads the buttons Apple's click wheel
  driver holds at `0x10419c6c`. Menu and Play both held in either one mean a safe boot. Menu+Select resets the player
  and Select+Play enters disk mode, so the combination collides with neither. To start safe, hold Menu and Play from
  the reset until the menu shows. When they are held, the loader loads nothing. See [The click wheel at
  start-up](#the-click-wheel-at-start-up).
- **Extension loader.** It loads every `.rbx` file in `RainbOS\ext\` and logs what it loaded or refused to
  `RainbOS\load.txt`. See [Extensions](#extensions).
- **Strings and menu items.** It answers Apple's resource lookups for the strings extensions register, and gives
  Apple's menu builder a copy of each menu extensions add items to, Settings included. See [Strings and menu items](#strings-and-menu-items).
- **Crash screen.** When either core hits an undefined instruction, a prefetch abort or a data abort, the core
  shows what happened and which extension's code it was in, keeps a record, and restarts the player at a button
  press; the next start writes `RainbOS\crash.txt` and leaves that extension out until its file changes. See [The
  crash screen](#the-crash-screen).
- **Lists.** It opens a list an extension describes on Apple's list screens, with a title, rows of text, Select and
  Menu, and a list from a list, with Menu going back a level. See [Lists](#lists).
- **Disk type.** Apple's music read-ahead cache asks for 128 blocks of 256 KiB and takes all of the heap but about
  2 MiB. At boot the core reads the disk's model and firmware revision, which Apple keeps from the
  IDENTIFY reply in the ATA device object at `*0x1041fb90`. A disk is a hard disk when the model names Toshiba,
  Samsung or Hitachi or has a word starting `MK`, `HS`, `HTC`, `HTS` or `HMS` and a digit, unless the model or
  revision says iFlash; any other disk is flash, as RepriseOS decides on the Classic. The core names the disk in the
  report. The core leaves the cache's size to Apple on every disk. A smaller cache for flash was tried as an
  extension and withdrawn
  (ticket 0131).
- **One file read.** It reads `RainbOS\hello.txt` from the data volume through Apple's file layer, open, read and
  close, and copies the first 48 bytes into the report.
- **Heap report.** It writes `RainbOS\heap.txt`: free heap (`0x103ca088`), used bytes, the allocation count, a
  walk of the free list, the read-ahead cache's blocks, and the region table at `0x103cdca0`. Its header names
  the disk, and then the core's and each extension's code and data. Each sample also gives the
  heap RainbOS holds, the core's and each extension's. It samples when the parse driver starts, when the
  importer exits, and every 10 s for the first minute, then every minute. It writes a sample as it takes it, or,
  during playback with the disk powered off, once the disk is on again or the music has stopped.
- **Shuffle fixes.** Two of the bugs iPodFirm's Shuffle Fixes names, fixed by rewriting Apple's instructions in
  place, in `SHUFFLE_FIXES` in `build.py`. Bug 3: the album shuffle's inner loop, 14 words at `0x4b884`, picked
  each song's swap partner from the start of the whole list instead of from the album, so in the mode that
  shuffles songs within albums some songs played twice and others never; Settings in 3.1.1 can't reach that mode,
  but [Album Mix](https://github.com/rainbos-ipod/rainbos-extensions/tree/main/album-mix) can. Bug 2: the random index, 7 words at `0xa6e34`, kept the timer's
  seed as it read it, and a seed of 0, `0x7fffffff` or `0x80000001` stopped the generator on an index one past the
  end; the seed now becomes 1 to `0x40000000` and the state marks itself seeded. Shuffle Songs and Albums play as
  on stock. The findings are in
  [album-shuffle.md](../docs/research/album-shuffle.md).
- **EQ pre-cut.** Apple's EQ filters each sample in 32 bits and clamps it back to 16 bits with no pre-cut, so a
  preset that boosts clips loud music at its boost: R & B adds +7.4 dB near 100 Hz. As Apple's EQ loader fills
  the EQ block, [`eq.c`](eq.c) lowers the preset's software stages by their peak gain. See [The EQ
  pre-cut](#the-eq-pre-cut).
- **Fast EQ.** Apple's EQ scales every sample into a 32-bit buffer and back whenever EQ is on and runs each filter
  stage as a separate pass with its history shuffled between registers. [`eq.c`](eq.c)'s `core_eq_run` and the
  filter passes in [`eqfast.S`](eqfast.S) give the same samples, bit for bit, for about a third fewer CPU
  instructions with software stages and none without, from the fast RAM Apple's EQ code used. See [The fast EQ](#the-fast-eq).
- **WAV fix.** Apple's WAV decoder (`0x4f05c`) computes the bytes left as the data's end minus the position plus one
  slot, so it stops a slot early and every WAV track loses its last 1,152 frames, 26 ms. `WAV_FIXES` in `build.py`
  turns the add at `0x4f09c` into `mov r0, r0`, so the decoder reads the remainder into its last slot and zero-fills
  the rest of it, as it does for any short slot. Found by
  [ticket 0049](../docs/research/gapless-between-tracks.md); `test_eq.py` checks that
  each song plays stock's frames and then the 1,152 stock loses.
- **Long audiobook fixes.** Four limits [ticket 0052](../docs/research/audiobook-limits-measured.md)
  measured, fixed in `AUDIOBOOK_FIXES` in `build.py` and the routines at the end of `hooks.S`. A version 1 `mdhd`,
  which a book past 2^32 samples needs, no longer stops the book opening: the parser's branch at `0x135774` goes to
  `ab_mdhd_version`, which reads it. Seeks no longer land early on screen: the AAC player's two conversions from
  frame to ms, at `0x351bdc` and `0x3514bc` in the code it copies to fast RAM, compute `frame * 1,024,000 / rate`
  instead of using a frame duration truncated to 10 µs, which put the position, the screen and the saved bookmark
  0.043% early (40 s at 25:40) and moved the bookmark back on every reopen. Chapter times no longer need a timescale
  in thousands: `ab_chapter_ms`, called at `0x1156ec`, computes `delta * 1000 / timescale`. And a book lists up to
  1,024 chapters instead of 127: the parser's, the track's and the player's chapter tables (`0x1451e030 + 0x20`,
  `0x14514ee0`, `0x103c99c8`) become three tables of 1,025 starts in the core's RAM, 12 KiB, and their caps rise
  to 1,024.
- **Now Playing list fix.** Apple keeps five order caches of 4 bytes a track for the playing list, and on a list
  of songs two are copies of a third ([ticket 0056](../docs/research/now-playing-list-memory.md)).
  `NOW_PLAYING_FIXES` in `build.py` branches over the first instruction of three of Apple's list functions to
  [`now_playing.c`](now_playing.c): `np_position` answers `0x7205c`, entry to position, by scanning the order's
  track array instead of building its sorted pairs; `np_find_id` answers `0x65394`, ID to entry, from the play
  order's track array and then the list's tree instead of building two more arrays; and `np_build_order` wraps
  `0x3a768` and, on a shuffled list, frees list order once the shuffle order is built. Both lookups first try the
  four positions they answered last. Shuffle Songs costs 53.4 bytes a track instead of 73.2, so it plays 28,000
  tracks where stock stalls on the first song (ticket 0095).
- **IDE DMA 16-byte alignment fix.** PP5020 IDE DMA (`0xc3000400`) requires 16-byte-aligned buffers, but Apple's
  `IdeBlockDevice::read` (`0xb9064`) and `IdeBlockDevice::write` (`0xe6978`) only check `tst r0, #3` before using
  DMA instead of their built-in PIO fallback. On HFS+, `HfsFile`'s 512-byte sector buffer is only 4-byte aligned,
  leaving unaligned 4–12 byte heads or tails unwritten. `IDE_DMA_FIXES` in `build.py` changes `tst r0, #3` to
  `tst r0, #15` at `0xb90bc` and `0xe69e4`, routing unaligned transfers through PIO while keeping 16-byte-aligned
  transfers on DMA (tickets 0293 and 0295).

## Build and test

```sh
S=~/ipod-research/4g-mono/stock/Firmware-4.3.1.1
python3 core/build.py --stock $S [--version 0.1]
python3 ../rainbos-tools/build_ext.py --stock $S --firmware . extensions/hello
python3 core/test_e2e.py
python3 core/test_eq.py
python3 core/test_eq_speed.py
python3 core/test_audiobooks.py
python3 core/test_ext_memory.py
python3 core/test_now_playing_list.py
python3 core/test_crash.py
```

`build.py` compiles `core.c`, `eq.c`, `list.c`, `now_playing.c`, `crash.c`, `audio.c`, `hooks.S`, `eqfast.S` and `crash.S` with Apple's clang for the ARM7TDMI in ARM state, links them with
`ld.lld` at `0x356f20`, right after Apple's image, and writes `build/core/rainbos-core.json`, a patch for the
installer's `build` command. It refuses any instruction outside ARMv4T, Thumb code, and a hook whose replaced
instruction differs from what its stub runs. Each hook write carries the SHA-256 of the stock instruction it
replaces, and each shuffle, WAV, audiobook, Now Playing list and fast EQ fix the SHA-256 of the stock bytes it rewrites, so the patch holds no
Apple bytes.
`--stock` also checks the hook sites and the fixes against the stock binary. The
core is about 20 KiB, so `osos` outgrows the 236 bytes before `aupd`, and the installer moves `aupd` to
`0x367800` on a player that still has Apple's layout.

**The version on About.** The core hooks `0x766c4`, where the About screen has formatted Apple's version as a C
string, and makes the Version row read `RainbOS <version>` in its place (ticket 0115). The
version is built into the core: rainbos-tools' `release.py` passes "X.Y" from its `vX.Y.Z` tag with `--version`, so release
v0.2.0 reads `RainbOS 0.2`, and a build without it reads `RainbOS dev`. Safe boot shows the same row, since it is the core's.
Apple's version is left out so that the label "Version" stays whole: with it, the text was too wide and Apple cut
the label to "...". For the same reason `--version` takes up to 4 characters: in the emulator "RainbOS 0.10" and "RainbOS 1.0.1" leave
the label whole, and "RainbOS 10.10" cuts it to "Vers...". A different version is a different core, so the installer rewrites the firmware for it.

`build_ext.py`, in [rainbos-tools](https://github.com/rainbos-ipod/rainbos-tools), builds an extension folder into
`build/ext/<name>.rbx`; see [Extensions](#extensions). Both builders give the same bytes for the same sources and
stock binary, and both take the compiler flags, the instruction check and the stock binary's SHA-256 and layout
from rainbos-tools (`toolchain.py` and `models.py`, under the model id `ipod-4g-mono`). `paths.py` finds
rainbos-tools through `RAINBOS_TOOLS`, by default `rainbos-tools` beside this repository, and puts it on the import
path; the tests run `build_ext.py` with `--model ipod-4g-mono --firmware` this repository, so they build against
this `sdk/` whichever checkout they run in.

The tests that boot the project's extensions with the core (`test_e2e.py`, `test_eq_speed.py`, `test_ext_memory.py`,
`test_list_keys.py`, `test_now_playing_list.py` and `test_usb.py`) build them from the extensions repository, which
`paths.py` finds through `RAINBOS_EXTENSIONS`, by default `rainbos-extensions` beside this repository; without it
they skip.

`test_e2e.py` builds the core and the hello extension, builds a firmware area with the core through
`rainbow-installer build`, and boots it in `rainbow-emu` on 100-track `testlib` disks that hold
`RainbOS/hello.txt`. One disk has no extensions. The extension disk holds hello, a second copy of hello, a copy
marked API major 2, one cut short and one whose header claims 2^30 relocations. The bad-site disk holds no hello, only
a copy expecting another instruction at its site and one hooking its site twice. It boots the extension disk with
Menu and Play held from reset and without them, the plain disk with them let go before the parse check, the bad-site
disk, and the plain disk on battery and on USB power. Each
of those runs opens Settings, About and saves the screen. A sixth run boots a disk holding hello and the
[`research/0035-menu-function`](../research/0035-menu-function/) extension, chooses Music, Composers three times
and runs on through two more ticks; a seventh boots the disk that run saved, as a missed try at disk mode would.
An eighth boots a disk holding hello and [Album Artists](https://github.com/rainbos-ipod/rainbos-extensions/tree/main/album-artists), which each add an item to
Music, goes to the end of Music and chooses hello's item; the test checks the core's log line for the menu, the
screen against a hash recorded from a run checked by eye, and hello's line for the choice. A ninth does the same
with French chosen. A tenth boots a disk holding [`research/0046-setting-item`](../research/0046-setting-item/),
which adds an On/Off item to Settings, chooses the item once, and checks the screens before and after against
recorded hashes and the file the stub saves. Two more open About on the plain disk, one with stock firmware and one
with a core built with `--version 0.1`.
The test reads `heap.txt` and `load.txt`, and `heap1.txt` and `load1.txt` after the seventh run, back off each disk with
`testlib cat`, checks that the reports keep ticking after the presses, that `load.txt` holds the three
`chosen` lines and that the next boot keeps both files whole, checks the About screen's Version row in each run against hashes recorded from runs checked by eye: stock's
`3.1.1`, the core's `RainbOS dev` and `RainbOS 0.1`, the same with Menu and Play held, and `Hello`
with hello loaded, and builds the core and the extension twice to compare their hashes. It needs Apple's firmware, which is not in this repository, and built copies of rainbow-emu, the installer
and rainbos-tools' testlib; `paths.py` finds them and names the variables that override each path, as
[Running the tests](../README.md#running-the-tests) lists. rainbow-emu is a separate repository, found through
`RAINBOW_EMU` or in a checkout beside this one. A run takes about 10 s.

`test_report.py` boots the core on battery on eight 2-second WAV tones, plays them from Songs and presses Play at the
press that brings the 20 s tick, then again a second later. It checks that every track plays, that the pause and
the resume are honoured, that the sample taken at the press is written with no error, that once Apple powers the
disk off no report powers it on while the music plays, and that a sample taken meanwhile is written after it. It
takes about 40 s.

`test_memory.py` boots rainbow-emu with `--disk-kind flash`, with the default hard disk, and with flash in safe
boot, on 100 tracks, and checks that the report names each disk and that every one keeps Apple's 95 blocks. It takes
about a minute. The flash-cache runs it had for ticket 0037 are in commit `0cd1000`; the tools that built their song
are in `research/0057-flash-cache`.

`test_eq.py` boots stock 3.1.1 and the core on 5-track `testlib` disks whose songs are 100 Hz, 1 kHz and 10 kHz
sines at -6 dBFS, chooses a row of Settings > EQ, plays the first song and records 3 s of the I2S output with
rainbow-emu's `record` (rainbow-emu `00e3a7c` or later). It checks that R & B clips the 100 Hz song on stock and not
with the core; that with EQ off the core plays every song sample for sample as stock does; and that under every
preset nothing clips and the level at each tone is the gain Apple's records give, lowered by the preset's software
peak. It computes those gains from the stock binary's table and checks them against the gains ticket 0048
measured. It runs 73 emulator runs, one per processor at a time, in about 80 s.

`test_eq_speed.py` builds the core once and makes five areas from its patch: the whole core; the core without the
fast EQ's three writes, so Apple's EQ runs; without its two fast-RAM writes, so the core falls back to SDRAM; and
the first two without the pre-cut hook, so R & B clips. It records EQ Off, Bass Booster, Classical, R & B and a
five-band Custom preset (Custom EQ's file put on the disk) and checks that each plays the same samples, song by song,
with the fast EQ as with Apple's, clipped samples included, and that the fallback logs its line and plays the same.
Then ticket 0048's audio-probe counts CPU instructions over 5 s of a 12 s tone under R & B, Bass Booster and Custom,
which must drop by at least 1.2, 1.0 and 1.8 million a second. It takes about 3 minutes, and skips the counting
without the probe. `research/0069-eq-speed/bitexact.py` runs Apple's EQ and the core's side by side in unicorn on
random slots, flags, coefficients and odd frame counts, which the emulator runs never reach.

`test_audiobooks.py` builds testlib's long audiobook set, 21 books of 4 to 28 hours, and books with a chapter
track of 20 and 200 chapters, with the scripts in [`research/0052-audiobooks`](../research/0052-audiobooks/). Each
run opens Music > Audiobooks, starts a book and saves Now Playing; the test reads the elapsed and remaining time
off the screen by the hash of each glyph, recorded from screens checked by eye. It checks that every book plays and
shows its length, version 1 books included, which stock refuses; that every book resumes at a database bookmark
20 minutes before its end; that a scrub near the end of the longest book plays on from where it was let go; that
reopening a book three times resumes where it stopped, where stock loses about 40 s each time; that Next goes to
the next chapter at timescale 1000 and 44,100; that Next steps past chapter 127 of 200 and reaches chapter 200;
that switching from one book to another and back resumes each where it stopped; that a book resumes from Play
Counts after a restart and after other tracks; and that short books and songs show the same screens as on stock. It
runs about 90 emulator runs, one per processor at a time, in about four minutes.

`test_now_playing_list.py` makes two areas from the core's patch, with and without `NOW_PLAYING_FIXES`, and on
libraries of one-second songs plays Shuffle Songs and Songs on 1,000 and 5,000 tracks, Shuffle set to Albums and
Repeat All on 1,000, and Up Next's Play Next and Play Last on 5,000. It checks that the fix saves 20 bytes a track in
Shuffle Songs and 16 in order, reads Now Playing's "n of N" off the screen as Previous and Next step through the
songs, and checks that the runs that play in a fixed order show the same screens with the fix as without. It runs 14
emulator runs at once in under 2 minutes. With `RAINBOW_BIG=1` it also plays Shuffle Songs on 28,000 tracks, which
stalls on the first song without the fix.

`test_crash.py` checks the crash screen with [`research/0098-crash-test`](../research/0098-crash-test/), which
crashes the player the way a file on the disk says; see [The crash screen](#the-crash-screen). It runs 9 emulator
runs, three at a time, in about three minutes.

`measure_heap.py` boots stock 3.1.1 on libraries of increasing size and prints a table of free heap at each point
that matters. The results are in the
[heap research](../docs/research/heap-at-run-time.md).

## Where it runs

| What | Where |
|---|---|
| Code and initialised data | `0x356f20` up, appended to `osos`; Apple's code runs at its image offsets through the alias at 0 |
| `.bss`, about 42 KiB | after the code, not in the image; `core_boot` zeroes it, because nothing reloads it on a warm reset |
| Apple's functions | bound by address in the symbol file [`sdk/apple.ld`](../sdk/apple.ld), addresses only |
| Extensions | in the heap, one block each for the image, its `.bss` and its trampolines |

Each hook but the fourth replaces one instruction with `bl` into a stub in [`hooks.S`](hooks.S). The stub
saves what C may change and the flags, calls the core, restores them, runs the replaced instruction and returns.
Each site is one where `lr` is free and the replaced instruction does not depend on where it runs. The fourth
replaces the first instruction of the global lookup's not-found exit with `b`, and its stub runs the whole exit.

| Site | Replaced | When | Calls |
|---|---|---|---|
| `0xd31b8` | `mov r4, r0` | the database parse driver starts, in the interface task, with the volume mounted | `core_boot` |
| `0xb7420` | `add r0, sp, #0x64` | the importer's normal exit | `core_import` |
| `0x7cdec` | `ldr r4, [r5, #0x20]` | the interface task's event loop receives an event, several times a second | `core_event` |
| `0x94b7c` | `mov r1, #0x80000001` | the script engine looks up a global ID it does not know | `core_function_object` |
| `0x755d8` | `ldr r0, [sp, #4]` | Apple's resource lookup, `0x75584`, is about to return what it found, from any task | `core_resource` |
| `0x159b0c` | `mov r6, #0` | the click wheel task, `0x159ae4`, has configured the controller at `0x155644` | `core_wheel_start` |
| `0x115c1c` | `mov r4, r0` | the DSP chain, `0x115b68`, on the CPU's output worker, has run the EQ on an output slot | `core_audio` |
| `0x1059bc` | `mov r0, #1` | Apple's EQ loader, `0x105884`, on the COP, has filled the EQ block and is about to mark it ready | `core_eq_precut` |
| `0x766c4` | `mov r2, #0xff` | the About screen, `0x7669c`, has formatted Apple's version at `sp + 4` | `core_about_version` |
| `0xbb804` | `mov r4, r0` | disk mode, `0xbb7fc`, in the interface task, is about to unmount the data volume for a computer on USB | `core_unmount` |
| `0xb1cd4` | `push {r1-r7, lr}`, by `b` | holding Select on a row of a music list runs Apple's add to On-The-Go, `0xb1cd4` | `core_hold` |
| `0x4`, `0xc`, `0x10` | `b 0x1a4`, `b 0x1bc`, `b 0x1d4` | the undefined-instruction, prefetch-abort and data-abort vectors, on either core | `crash_undef`, `crash_prefetch`, `crash_data`, by `b` |

The first three run in the interface task, the one that runs the parse driver and most of Apple's own file access. A
first version wrote from the watchdog task, which wakes every 10 s; there each open took seconds and each write
failed with -13, so the file layer belongs to the interface task. `core_wheel_start` runs earlier, in the click wheel
task, and writes only initialised data because `core_boot` has not zeroed `.bss` yet. `core_event` does nothing
until `core_boot` has run, and nothing from any task whose stack is more than 64 KiB from the one `core_boot` ran on.

The core writes nothing on external power, GPIO C2 low for FireWire or D3 high for USB, because a host may have
the volume mounted then. Nor does it write during playback while the disk is powered off:
bit 25 of the device enable register `0x6000600c` clear, which Apple's disk power switch `0x10ef6c` does once the
read-ahead cache has filled, and bit 29 of the I2S configuration `0x70002800` set, which Apple keeps from a song's
start through pauses and track changes until a few seconds after playback ends. An open then would make Apple's
file layer power the disk on and wait for it in the interface task: on a hard disk a spin-up of a second or two
with keys and the music tick waiting, every minute of playback. Samples are still taken then, as ticket 0033 asks,
and stay in the report until the first event that finds the disk on again, as Apple powers it to refill the
cache, or the music stopped. At the menus the core writes as before, since without it nothing would write the
report there once the disk is off; such a write still powers the disk on, with keys waiting meanwhile.

Apple's open with mode 2 creates or truncates the file. Every write rewrites the whole report. Its lines are as
long as their text, with no padding since format 3, which kept the writes about as small as format 2's when the
samples grew; once the report has no room for a 512-byte line, each new sample replaces the last one.

**Earlier boots.** Each boot rewrites `heap.txt` and `load.txt` at the parse driver. Before it does, on battery,
the core copies `heap3.txt` to `heap4.txt`, `heap2.txt` to `heap3.txt`, `heap1.txt` to `heap2.txt` and
`heap.txt` to `heap1.txt`, and `load.txt` along its own chain the same way. So `heap1.txt` and `load1.txt` hold
the last boot's logs, and the four boots before this one survive. A missed try at disk mode boots the menus and
would otherwise replace the logs of the session before it: on the player in ticket 0035, a few such tries left a
report that stopped at its first tick and a `load.txt` with no `chosen` lines.

## The EQ pre-cut

Ticket 0048's [audio path findings](../docs/research/audio-path-and-eq.md) give the
path. A preset is up to five filter numbers into a table of 55 records of 40 bytes, at data `0x10392e74` on the
4G, its address in the RAM word `0x1041b5b8` and its count in `0x103925d8`. Each record is a Q24 biquad, `b0 b1 b2
a1 a2` at 44.1 kHz then at 48 kHz, or a WM8975 bass or treble value. At each play start the loader `0x105884`, on
the COP, copies each record into the EQ block at IRAM `0x40000f54`, with `a1` and `a2` negated, flags each stage
that is a software biquad, and marks the block ready. The CPU then runs each slot through the flagged stages in
32 bits and clamps the result to 16 bits at `0x40000598`.

`core_eq_precut` runs in the loader just before it marks the block ready. For each rate set it sweeps the
cascade of flagged stages from DC to half the rate, 24 steps an octave from 20 Hz, and takes the peak power gain.
If the peak is above 0 dB it scales `b0`, `b1` and `b2` of the first flagged stage by the inverse of the peak
amplitude, and 1/64 (0.14 dB) more for a peak between steps. A steady tone at full scale then stays inside the
clamp at every frequency; a transient can still overshoot slightly, and the clamp stays as the backstop. The shape
of the preset is unchanged and its level drops by its peak, up to 7.5 dB for R & B. Presets that only cut, and
presets made only of codec records, are left exactly as Apple made them. With EQ off the loader skips the block,
so the hook never runs and the output is stock's sample for sample. The sweep costs about half a million
instructions on the COP per software stage at each play start, about 6 ms at 80 MHz (an estimate from the
code, not measured).

What it does not cover:

- **The codec's bass and treble.** Twenty of the 22 presets also set the WM8975's tone controls, which may clip inside the
  codec. The emulator does not model the codec, so that is left to the player test, ticket 0070. A codec boost
  could be paired with a cut of the DAC's digital volume, registers `0x0a` and `0x0b`.
- **Loudness.** The pre-cut lowers the level of boosting presets. Turning the headphone gain up by the same amount
  would restore it, until the top of the volume range.

**Extension records.** The sweep reads the EQ block, not Apple's table, so it covers whatever records the loader
copies. A custom EQ (ticket 0073) that copies the 55 records to its own RAM, appends its own from 55 up, raises the
count at `0x103925d8` and points `0x1041b5b8` at its copy, gets the pre-cut with no further work, as long as its
presets reach the samples through the loader: command `0x1f` through `0x11b694`, or `0x14a55c` on the COP. Its
records follow Apple's form, Q24 with `a1` and `a2` not negated, and the core reads them from the block after the
loader negates them. An extension that writes coefficients into the block itself bypasses the loader and the
pre-cut, and has to cut its own gain.

## The fast EQ

Ticket 0069's amendment of 2026-12-06. Apple's EQ runs on the CPU, from the output worker's DSP chain, once per 128
frames: the veneer `0x208f0` jumps through its literal at `0x208f4` to the fast-RAM entry `0x400009cc`, which scales
the slot's 16-bit samples by 2^9 into a 32-bit work buffer (`0x4000054c`), runs each flagged stage over the left
channel and then the right (`0x40000434`), and scales back with a clamp into the slot (`0x4000056c`). Measured with
ticket 0048's probe, the scaling costs 28 instructions a stereo frame whenever EQ is on, even with no software
stage, and each stage 28: 14 a sample, of which 3 only move the history between registers.

The core points the literal at `0x208f4` at `core_eq_run` in `eq.c`, which makes Apple's checks, takes Apple's lock
and runs, for each channel, one pass a flagged stage from [`eqfast.S`](eqfast.S):

- the first stage reads the slot's 16-bit samples and scales them itself, the last writes the slot through Apple's
  clamp, and the stages between work in place in the work buffer, so the scaling passes go;
- each pass is unrolled by two frames and swaps the history registers' roles between the halves, so the history
  never moves; an odd frame count enters at the second half with the roles swapped;
- every multiply has a sample or the history as its Rs, which ends the ARM7TDMI's multiply a step sooner than
  Apple's coefficients do;
- with no software stage flagged, as in Bass Booster, Bass Reducer and both Treble presets on the 4G, it leaves the
  slot alone, which is what Apple's scaling in and out gave back.

The arithmetic is Apple's, so the output is the same sample for sample, clamped samples included.

| CPU, one stereo frame at 44.1 kHz | Apple, instructions | Core | Apple, ARM7TDMI cycles | Core |
|---|---|---|---|---|
| EQ on, no software stage | 28 | 0 | 48 | 0 |
| one stage | 56 | 32 | 140 | 88 |
| two stages, R & B | 84 | 52 | 232 | 164 |
| five stages, a full Custom | 168 | 112 | 508 | 392 |

Instructions are counted in the emulator; the cycles are estimated from the ARM7TDMI's timings with zero-wait fast
RAM (`research/0069-eq-speed/cycles.py`). Both read and write the slot, in uncached SDRAM, once a sample.

**Fast RAM.** The passes are position independent. `build.py` writes them over Apple's EQ code where the boot copies
it to fast RAM, from the image's block at `0x33bf14`: `eq_16_16`, `eq_32_16` and `eq_32_32`, 340 bytes, at
`0x40000434` (Apple's stage and scaling passes, 424 bytes, image `0x33c348`), and `eq_16_32`, 92 bytes, at
`0x400009cc` (Apple's entry, 224 bytes, image `0x33c8e0`); the rest of each is zeros. Each write carries the
SHA-256 of Apple's bytes. Nothing else calls that code: the veneer was its only way in. So the fast EQ takes no fast
RAM Apple did not already give its EQ, and leaves 216 bytes of it unused, at `0x40000588` to `0x400005dc` and
`0x40000a28` to `0x40000aac`. The coefficients and histories stay in Apple's EQ block at `0x40000f54`; the passes use
the first 512 bytes of Apple's 1 KiB work buffer at `0x400010d8`, one channel at a time, so `0x400012d8` to
`0x400014d8` is unused while the fast EQ runs. Nothing is allocated, at boot or after.

At boot, `core_boot` has `core_eq_fast_init` compare both fast-RAM blocks with the core's own copy of the passes. If
either differs, the core logs `eq: fast RAM at 0x40000434 does not hold the core's filter passes; the EQ runs them
from SDRAM` to `load.txt` and runs the same passes from its copy at `0x356f20` up, with the same output.

**What fast RAM is free.** Fast RAM is 96 KiB, `0x40000000` to `0x40018000`, shared by both cores. Apple's boot
scatter-load (`0x203b8`) copies `0x40000000` +`0xf1c` (zeroing to `0x40001520`), `0x40015350` +`0x84c` and
`0x40016ca8` +`0x11e0` (zeroing to `0x40017e90`). The codec overlays load from `0x40001528` up; the largest, AAC,
ends at `0x40014f9c`, MP3 at `0x4001347c`. A stack runs down from `0x40016ca4`, and the boot loader leaves its
sysinfo at `0x4000ff18` and a tag at `0x40017f18`. Filling fast RAM with a pattern before the first instruction and
dumping it after 8 s of MP3, AAC and WAV playback with R & B on (`research/0069-eq-speed/iram-map.sh`) leaves these
ranges unwritten in every run, and the overlay tables agree that no codec reaches them:

| Range | Bytes | Note |
|---|---|---|
| `0x40014f9c` to `0x40015350` | 948 | above the AAC overlay's zero fill, below the boot's second block |
| `0x40015b9c` to `0x40015c90` | 244 | between the boot's second block and AAC's third |
| `0x40017e90` to `0x40017f18` | 136 | after the boot's third block, below the boot loader's tag |

Since ticket 0098 the crash record takes `0x40015200` to `0x40015350`, 336 bytes of the first range, of which it
uses 284; 612 bytes from `0x40014f9c` stay free.

`0x40016488` to `0x4001688c` was also never written, but it is the unused depth of the stack at `0x40016ca4`, not
free. The fast EQ uses none of these 1,328 bytes; they are left for extensions. The budget for EQ and Crossfeed
code and state in fast RAM was 1 KiB at most; the fast EQ spends 432 bytes, all inside Apple's own EQ code.

## The click wheel at start-up

Apple's click wheel driver never learns of a button held steadily from the reset, so the safe-boot check asks the
wheel itself (ticket 0169). This is what 3.1.1 does, read from its code:

- **Set-up.** The wheel task (`0x159ae4`) starts by calling `0x155644` with 1. That resets the controller (bit 16
  of `0x60006004`), writes `0x600a1f00` to its control word at `0x7000c100` and `0x0c000000` to its status at
  `0x7000c104`, enables its interrupt (`0x100` to `0x60004124`, and bit 24 of `0x7000c104`), and sends command
  `0x8001052a`.
- **Sending a command.** `0x1556c4` sends one as Rockbox's iPod boot loader does in `ser_opto_keypad_cfg`: it
  clears GPIO B7's enable, sets bits 26 and 27 of `0x7000c104`, writes the command to `0x7000c120`, sets bit 31 of
  `0x7000c100`, drives GPIO B4 low, and waits up to 1.5 ms for bit 31 of `0x7000c104` to clear. Then it clears bit
  31 of `0x7000c100`, puts GPIO B back, sets bits 26 and 27 of `0x7000c104` again and sets bits 29 and 30 of
  `0x7000c100`.
- **The interrupt.** `0x149638`, called from the interrupt dispatcher at `0x12c47c`, acts when bit 26 of
  `0x7000c104` says a packet waits at `0x7000c140`. A button packet, `0x8000001a` in bit 31 and bits 0 to 7, holds
  the buttons in bits 8 to 12, and the interrupt stores them at `0x10419c6c`. The reply to command `0x8000023a`
  reads `0x8000023a` in bit 31 and bits 0 to 15 and holds the buttons in bits 16 to 20; the interrupt stores them
  at the same word. Any other packet sets the error flag at `0x10419c64`, and the task resets the controller. The
  interrupt then sets bit 26 of `0x7000c104` and bits 29 and 30 of `0x7000c100`, which takes the packet and re-arms
  the controller.
- **No packet for a steady hold.** The controller sends a button packet only when a button, the wheel or Hold
  changes, so the word holds what the last change reported. Apple asks for the held buttons with `0x8000023a` only
  when `0x153fe0` sets the flag at `0x10419c50` and signals the wheel task (`0x149490`), and its one caller,
  `0xd1404`, does not run at a cold start: rainbow-emu's trace of stock 3.1.1 shows `0x8001052a` as the only
  command in the first 14 s. Rockbox's driver for the PortalPlayer iPods also learns buttons only from these packets.
  On 12 Dec 2026 the owner held Menu and Play from the reset: two starts reported buttons 0x0, and the third
  reported 0x1a, Menu, Play and Next, after Next changed. A press a split second before the Apple logo shows works
  because it comes after the wheel task sets the controller up.

The core asks the wheel in `wheel_buttons_now`, first at `0x159b0c` just after the wheel task's setup and again in
`core_boot` at the parse driver. The first answer stays in initialised data, so a hold from the reset still counts
if it is let go before the parse check; the driver's word and the parse answer still see presses made after the
controller is set up. With IRQ and FIQ off, `wheel_buttons_now` sends `0x8000023a` as `0x1556c4` does, waits at
most 1.5 ms for the command to go and 1.5 ms for the reply, and takes the reply as `0x149638` does. It leaves any
other packet waiting at `0x7000c140`, so Apple's interrupt takes it once interrupts are back on. It keeps a packet
that arrived while the command went instead of clearing it. It does not write `0x10419c6c`, so Apple's driver posts
no button events for Menu and Play held from the reset, and none when they are let go.

## The report

```text
RainbOS 4G core heap report, format 2
safe boot: not held (buttons 0x0, wheel 0x0, driver 0x0, early 0x0, Menu+Play, read at parse)
iram 0x4000601c: 0x...
power: battery (gpio c 0x4, d 0x0)
disk: hard disk, model "TOSHIBA MK2004GAL", firmware "JC102A"
read RainbOS\hello.txt: 14 bytes "hello, player."
core: image=28328 bss=67944 at=0x356f20 where=static, after Apple's image, outside the heap
ext HELLO.RBX: id=hello image=372 bss=4 trampolines=52 block=428 at=0x11f2bbf8 where=cache
event=boot ms=134 free=27243476 used=883708 allocs=1315 free_blocks=3 free_sum=27243476 largest=27242192 cache_blocks=0 write_errors=0 last_error=0 rainbos_heap=428 core_heap=0/440 ext.hello=0/0 regions=2 0x103ca0a4+0x3bf4 0x10530d24+0x1acf2d4
event=import ms=166 free=26800828 ...
event=tick ms=10114 free=1881384 used=26263532 allocs=8971 free_blocks=8 free_sum=1881384 largest=1878936 cache_blocks=95 write_errors=0 last_error=0 rainbos_heap=428 core_heap=0/36864 ext.hello=0/0 regions=2 ...
```

Format 3 added what RainbOS's code, data and heap take
(ticket 0100),
after RepriseOS's per-package figures. The header's `core` line gives the core's image, its code and initialised
data, and its `.bss`, which live in RAM after Apple's image, outside Apple's heap. An `ext` line for each loaded
extension, in load order, gives its file, its ID, its image, its `.bss`, the trampolines the loader built for its
hooks, 52 bytes a hook, and the loader's block, which holds all three, with the block's address. `where=cache` says
the block was taken before Apple's read-ahead cache took its 256 KiB blocks; `where=heap` would say it was taken
after. The label names a time, not a place: there is one heap for both, and a block taken first leaves the cache a
block fewer or the same count with less left over (see
[Album Art's costs](https://github.com/rainbos-ipod/rainbos-extensions/blob/main/album-art/README.md#what-it-costs)).

Every block says `cache` today, because the loader runs at the parse driver's start and the fill comes later in the
same driver, after the import; it cannot say `heap` until the loader moves past the fill. The cost is small and
measured: eight extensions' blocks, 127,424 bytes, cost the cache one block of its ninety-five and left the menus
more free heap, not less (ticket 0291).

The loader places nothing in fast RAM.

Each sample adds `rainbos_heap`, the heap RainbOS holds: the core's counted blocks, every extension's block, and
what every extension holds through the API's `alloc`. Then, as now/most since boot, `core_heap`, the core's own
blocks, the loader's file buffers and the 36,864-byte buffer that moves the earlier boots' logs, all given back at
boot; `ext.<id>`, what each extension holds through `alloc`; and `other`, only once a call to `alloc` came from
outside every extension's image. The counts are of the bytes asked for: each block also costs Apple's block header
and the core's 8-byte tag, so `rainbos_heap` is a little under what RainbOS adds to `used`. Memory an extension
takes with Apple's allocator directly is not counted; none of the project's extensions does. With every MVP
extension loaded and Album Artists' list opened, `core/test_ext_memory.py` reads about 100 KB of RainbOS's heap out
of 26.1 MB used: about 87 KB of blocks, 44,728 bytes of them Album Art's, and Album Artists' tables, 12,308. A line may be up to 512 bytes, up from 260, so a
sample has room for about a dozen extensions; a longer line is cut at 511.

Format 2 added the `disk` line and `cache_blocks`, the blocks the read-ahead cache holds, 0 until the parse
driver fills it after the import. A `cache request` line followed `disk` while the core resized the cache; the core
no longer writes it. `ms` is time since reset. `write_errors` counts failed writes of the report and `last_error` is the last
error Apple's open or write returned; a failed write is tried again at the next tick. During playback of the
one-second test tracks, opens failed now and then with -19 and -12 while the read-ahead cache held many files.
Playing a `testlib` library built without `--audio`, whose tracks have no files, makes every open in the
emulator fail with -12 and take most of a second, Apple's own too and in stock 3.1.1 as well, so no report is
written while it plays. A script that presses buttons faster than the menus draw, as one with no waits between
presses does, can end up in Shuffle Songs that way. `free_blocks`, `free_sum` and `largest` come from walking the free list; another task
can change it during the walk, so every pointer is checked and a walk that fails reports zeros. In the emulator
the sum matches the free word exactly. `buttons` uses the wheel's bits: Select 1, Next 2, Previous 4, Play 8,
Menu 0x10. `wheel` gives the buttons the click wheel replied were held, or `no reply` when no reply came within
1.5 ms; `driver` gives the buttons Apple's driver held at `0x10419c6c`; `early` gives the buttons the wheel replied held
just after its setup, or `no reply`; `buttons` gives the two parse-time figures together (ticket 0169).
`iram 0x4000601c` is the word the run-time findings tie to the heap's start, read when the parse
driver starts. The report needs the parse driver: it identifies the interface task, and without it the core
writes nothing.

## The crash screen

On 3.1.1 the image's vectors at `0x4`, `0xc` and `0x10` branch to handlers that call `0x3b604(sp, kind)`; on the
CPU that prints `CPU_exception_handler` through a semihosting call and restarts the player through `0x144600`, and
on the COP it sets a bit in a shared word and puts the COP to sleep for good, after which the CPU restarts the
player some seconds later. Both cores take the vectors from the image through the alias at 0. `build.py` points
the three at [`crash.S`](crash.S), which saves the registers into a frame for the core it runs on, using only the
banked `sp`, and calls `crash_handle` in [`crash.c`](crash.c) on a 1 KiB stack of the core's own, with IRQ and FIQ
off. Nothing of Apple's runs from then on.

- **Whose code.** The extension whose block, image, `.bss` and trampolines, holds the faulting address, else the
  faulting mode's `lr`, else one of the first 128 words of its stack. No extension means RainbOS or Apple faulted.
  The loader tells `crash.c` where each block is before it calls the extension's `rainbos_init`.
- **The record.** 284 bytes: the kind, the core, the time, `r0` to `pc` (the faulting instruction), `cpsr`, how the
  extension was found and its file's name, size and sum (FNV-1a over the whole `.rbx`), a sum of the core's image,
  and 32 words of the stack. It is checksummed and kept twice, in fast RAM at `0x40015200` and in SDRAM after the
  core's `.bss` (`.noinit`, which nothing zeroes), through the uncached window, so a warm reset can leave either.
  Whether the boot ROM and Apple's flash loader keep either is for the player, ticket 0099: rainbow-emu ends a run
  at a reset. Apple's own start-up keeps both: `test_crash.py` puts a record back before the first instruction.
- **The screen.** On the CPU the handler disables every interrupt, puts the COP to sleep, stops the I2S output,
  turns the backlight on as Rockbox does on the 4G (GPIO B3 and the PWM at `0x7000a010`), and draws its own text
  through the LCD bridge at `0x70003000` in a 5x7 font, [`crashfont.inc`](crashfont.inc): the extension's file and
  the fault, or for no extension "The firmware crashed" and the safe-boot combination. It polls the click wheel at
  `0x7000c104` and `0x7000c140` until every button is up and then one is down, and restarts the player through
  `0x60006004`, as Apple does. A second fault while handling one restarts at once.
- **The COP.** A fault on the COP keeps its record and leaves the screen to the CPU, whose interface task may be part
  way through sending Apple's screen to the LCD a byte at a time: `core_event` calls `crash_poll`, which takes over
  between events. If the CPU doesn't come within 2 s, the COP stops it and shows the screen itself.
- **The next start.** At the parse driver, before the loader, `crash_boot` writes the record as
  `RainbOS\crash.txt`, after moving the earlier reports along `crash1.txt` to `crash4.txt`, logs two `crash:` lines
  to `load.txt`, and for an extension adds a mark to `RainbOS\skip.txt`: its sum, its size and its file's name, one
  a line. The loader then refuses that file as `crashed` while its size and sum match, so a changed file loads
  again. On external power it writes nothing and keeps the record for a start on battery; the mark holds for that
  start only. Delete `skip.txt` to load every extension again.

```text
RainbOS 4G crash report, format 1
firmware: RainbOS dev, core sum 0x933c5f3f, RetailOS 3.1.1
fault: undefined instruction at 0x01f2b4e8 on the CPU, 12138104 us after reset
extension: crash-test.rbx, 904 bytes, sum 0x8d978398, +0x00000030 in its block, found by the faulting address
record: fast RAM at 0x40015200
r0=0x00000001 r1=0x00b71b00 ...
cpsr=0x60000013 (svc)
stack at 0x11f9ddf8:
0x60000013 0x11f37240 ...
```

rainbow-emu takes undefined instructions but has no aborts, since an unmapped read gives 0, so
[`research/0098-crash-test`](../research/0098-crash-test/) enters the data-abort vector as the ARM7TDMI does. What
the core adds: 10,332 bytes of code and data in the image (29,264 to 39,596), 5,444 bytes of `.bss` (two stacks,
the frames, a text buffer, the marks) and the record, 284 bytes in fast RAM and 284 in SDRAM. The handler runs from
SDRAM; it takes no fast RAM but the record's.

## Extensions

An extension is a folder with `extension.json` and C sources, such as [`extensions/hello`](../extensions/hello/),
which shows "Hello" as the version on the About screen in place of the core's text. hello stays in this repository
for the core's own tests; the project's other extensions live in
[rainbos-extensions](https://github.com/rainbos-ipod/rainbos-extensions), which builds them with rainbos-tools' `build_ext.py`. It includes [`sdk/rainbos.h`](../sdk/rainbos.h), the
API, and calls Apple's functions by the names in [`sdk/apple.ld`](../sdk/apple.ld), the symbol file, which holds
names and addresses only.

Every Apple address an extension uses has a name in `apple.ld`, so that a port to another model changes the symbol
file and not the extension (ticket 0226). An extension reaches a name as a symbol, `extern` in C, which the linker
fills in, or as a constant, `APPLE_LD(name)`, which `build_ext.py` defines for every name in `apple.ld` in a header
it writes beside the objects and includes in each source. The constant is for code that needs the number itself,
such as a word to compare or to patch, or a call the compiler should make from an address it knows: the compiler
can build a constant such as `0x29030` in two instructions, where a symbol always costs a literal word, so the two
forms can make different code. rainbos-extensions' `tools/catalog.py check` refuses an Apple address written as a
number in an extension's C or assembly.

```json
{"name": "hello", "sources": ["hello.c"], "hooks": [{"site": "about_version_counted", "handler": "on_about_version"}]}
```

**The container.** `build_ext.py` compiles the sources as `build.py` compiles the core, with long calls, so a call
to Apple loads the address rather than branching relative to where the extension lands. It links twice, at
`0x100000` and `0x300000`; every word that differs by the distance is a relocation, and any other difference is
refused. It looks each hook's site up in the symbol file, reads the instruction there from the stock binary, and
refuses one that depends on where it runs: a branch, or one that reads or stores `pc`. The container, `.rbx`, is
a 48-byte header (magic `RBX1`, API major and minor, image and `.bss` sizes, the offset of `rainbos_init`, the
hook and relocation counts, the name), then 36 bytes per hook (site name, address, expected instruction, handler
offset), a word per relocation, and the image. When `extension.json` has a `version`, `"major.minor"`, an 8-byte
trailer follows the image: magic `RBXV` and the major and minor as 16-bit numbers. The header doesn't count it, so a
loader from before versions ignores it, and a container from before versions, with no trailer, still loads and
counts as older than any version. Its full layout is in `build_ext.py`. It holds one Apple instruction per hook, so
it is a build product and never committed.

**When it loads.** In `core_boot`, at the parse driver: the volume is mounted, and it runs in the interface task,
the only task where Apple's file layer works. That is before the menus are drawn, so a hook is in place before its
site first runs. With Menu and Play held, nothing loads. The loader lists `RainbOS\ext` with Apple's directory
calls (`0xa3790`, `0xa2970`, `0xa2a90`) and loads each `.rbx` file in the order they come.

**Loading one.** The container comes from a volume any computer can write, so the loader trusts none of it. It
refuses a container for one reason from a fixed list, which `load.txt` gives before the detail:

- `damaged`: a file it can't open or that is not a container; a header giving more than 64 hooks, an image or
  `.bss` over 1 MiB, more relocations than the image has words, or an entry point outside the image; a file shorter
  than its header says; a relocation or a handler outside the image, or two hooks at one site.
- `api`: an API major other than the core's, or a newer minor.
- `duplicate`: an ID, the name in the header, that an extension already loaded has; the detail names its file.
- `taken`: a hook site another extension holds, named by its file, or the core holds, `the core`: a site whose
  word is a branch into the core's image. **Two extensions on one site:** the first to load keeps it.
- `differs`: a hook site that holds another word than the one the container expects, such as a site one of the
  core's fixes rewrote in place.
- `memory`: no heap for the file or the block, or no room left in the core's tables of 64 hooks and 24
  extensions.
- `crashed`: a mark in `RainbOS\skip.txt` names the file with its size and sum: it crashed the player. See [The
  crash screen](#the-crash-screen).

A refused extension changes nothing. Otherwise it allocates one heap
block, copies the image, zeroes `.bss`, adds the block's address in the code alias to each relocated word, and
builds a trampoline per hook. It calls `rainbos_init(api)`, then writes `b trampoline` over each site.

**Patching running code.** Each site is one aligned word, written in one store, and the trampoline it points to
is complete before the store. A task that reaches the site sees either Apple's instruction or the branch, and
both run Apple's instruction. The trampoline saves `r0` to `r12`, `lr` and the flags, calls the handler with a
pointer to the saved registers, restores them, runs the site's instruction and returns after the site, so `lr`
need not be free at an extension's site.

**Caches.** Code runs from the alias at 0, and the core writes through the window at `0x10000000`. Which of
those ranges Apple's cache settings cover was not read; either way a cached line can still hold what a site held
before the core wrote it. The ARM7TDMI has one bus for instructions and data, so the PP5020's cache is unified,
which rules out a split between data and instruction caches but not that. After writing, the core commits the
cache as Apple's flush at `0x6696c` does and then discards it, as Rockbox's `commit_discard_idcache` does, with
interrupts off (`core_sync_code`). The emulator does not model the cache, so only the player can show this works.

**The API, 1.8.** `rainbos_init` gets a table: the version; `log`, which adds a line to `load.txt`;
`register_function`, which gives a C function a global ID from `0x1000` up; `patch_word`, which replaces a
word in Apple's image only if it holds what the caller expects; new in 1.1, `register_string` and
`add_menu_item`; new in 1.2, `register_value` and `add_setting`, which are described under
[Strings and menu items](#strings-and-menu-items); new in 1.3, `open_list`, `redraw_row` and `close_list`,
described under [Lists](#lists); and new in 1.4, `alloc` and `free`, which take and give back heap that the report
counts against the extension, as [The report](#the-report) shows; new in 1.5, `replace_resource`, described
under [Resources](#resources); new in 1.6, `add_audio`, described under [Audio stages](#audio-stages); new in 1.7, `on_unmount`, described under [Before the volume unmounts](#before-the-volume-unmounts); and new in 1.8, `add_option`, described under [Options](#options). `alloc` tells which extension called it by its
return address, which lies in that extension's image; a block carries its owner in an 8-byte tag before it, so
`free` needs no caller. Album Art borrows its PNG window this way and Album Artists its tables. A menu item whose action word is the tagged ID,
`RAINBOS_TAG_ID(id)`, calls the function: the lookup hook builds a function object for it on each lookup with
`0x12e894`, the constructor Apple's lookup uses for its own native functions, and Apple releases it as it releases
its own. [`research/0035-menu-function`](../research/0035-menu-function/) measured that.

### Strings and menu items

Apple looks every resource up through `0x75584(context, type, id)`. It walks a chain of objects, asks each one's
vtable word `+0x50` for the type and ID, and stops at the first answer. The core hooks the instruction that loads
the answer, `0x755d8`, so it sees every lookup in every chain, with Apple's answer or 0.

- **Strings.** `register_string(text)` gives the text an ID from `0x7a00` up, a block no resource file or code
  uses. When Apple finds nothing for `'Str '` and that ID, the core answers with the text. A menu item's label and
  a screen title set through `0x1b848` both name a string by ID, so neither needs a hook of its own. The text is
  zero-terminated UTF-8, as Apple's strings are, and shows whatever language is chosen. The core keeps the
  pointer, so the text must stay put. One string per ID: there is no translation yet.
- **Menu items.** `add_menu_item(menu, after, action, label)` adds an item to a `Menu` resource: a copy of the
  first item whose action word is `after`, placed after it, with the action word `action` and the label
  `label`. The first time Apple looks the menu up after the loader has finished, the core copies it with every
  item added to it, in the order they were added, and from then on answers with the copy. It builds the copy with
  interrupts off, so two tasks can't build one menu at once. A new item's position code is one past the menu's highest, as
  Apple numbers them from `0x307`. The core logs `menu 0x25ee: 2 of 2 items added, 10 items`; an item whose
  `after` matches no item is left out and the line says so. A menu whose items are not 40 bytes each, or that
  would pass 24 items, stays Apple's.
- **Settings items.** Apple's Settings items show a value on their right by looking `'Str '` up with the ID in
  the item's word 6, which Apple's settings object answers with the current value's text.
  `register_value(value)` gives an ID from the same block whose text changes: at each lookup the core calls
  `value()`, which returns a string ID, Apple's such as `RAINBOS_STR_ON` and `RAINBOS_STR_OFF` or the
  extension's own, and answers with that string's text, in the chosen language if it is Apple's.
  `add_setting(after, action, label, value)` adds an item to Settings, `Menu 0x278d`: a copy of the item whose
  value ID is `after`, one of the `RAINBOS_SETTING_` IDs in `rainbos.h`, placed after it, with the action,
  label and value ID given. Selecting the item runs the action, and Apple redraws the row afterwards, so the
  action only changes the value. Where the value is kept is the extension's business; Apple's Preferences file
  can't hold it. See [the stub](../research/0046-setting-item/) and
  [the findings](../docs/research/settings-items.md).
- **Limits.** 256 strings and values, 32 added items, 4 menus. Calls past them return 0 or -1. Add strings and items
  from `rainbos_init`, which runs before boot builds the menus; a menu added to after that is not rebuilt.

Extensions no longer hook `0x755d8`: the core holds it, so `apple.ld` no longer names it as a site.

### Resources

`replace_resource(type, id, stock, data)` makes the same lookup answer `data` for a resource, such as `'View'`
`0x3302`, Albums' list, where Apple's chain answers `stock`. The extension reads `stock` with `apple_resource`,
checks the bytes its change relies on, builds its own copy and passes both; with `stock` 0 it adds a resource under
an ID nothing answers. The core checks at the call that the lookup answers `stock` now, and refuses and logs
`refuse resource 0x56696577 0x3302: the lookup answers <word>, not <word>` when it does not. An extension that
loads later reads the earlier one's copy as `stock`, so its change applies on top: at each lookup the core goes
through the replacements in the order they were made and swaps in each one's `data` where the answer so far is its
`stock`. A resource is a pointer and nothing more: the lookup gives no size, and Apple reads a `View`'s records by
their size words. Up to 32, published as the strings are.

Apple reads most `View` resources once, when boot builds every screen, which is after the parse driver where
extensions load (in rainbow-emu boot's first `View` lookup comes 6.7 M steps after it), so a replacement
made in `rainbos_init` is in place for them. [Long Names](https://github.com/rainbos-ipod/rainbos-extensions/tree/main/long-names) gives seven music lists a
highlighted-row template this way.

### Audio stages

The core holds `0x115c1c` (`mov r4, r0`), the DSP chain `0x115b68` on the CPU's output worker right after the EQ,
where every MP3, AAC and WAV slot is final 16-bit interleaved stereo at the output rate: `r6` the slot, `r0` its
length in bytes, 1,152 frames (1,024 for AAC). [`audio.c`](audio.c) runs the stages extensions add there with
`add_audio(order, stage)`, from `rainbos_init`, lowest `order` first, and those with the same `order` in the order
they were added. A stage gets the slot's frames, each a word with the left sample in its low half, works on them in
place, and returns 0, or nonzero to end the chain for the slot: each stage after it is then called with no frames,
so that one keeping a history of the signal, as Crossfeed's delay and low-pass do, knows to drop it. With no stage
the slot passes untouched, so the output is stock's, at the cost of the call. Up to 8 stages.

`rainbos.h` names the project's places in the order: `RAINBOS_AUDIO_MONO`, 50, for
[Mono Audio](https://github.com/rainbos-ipod/rainbos-extensions/tree/main/mono-audio), and `RAINBOS_AUDIO_CROSSFEED`, 60, for
[Crossfeed](https://github.com/rainbos-ipod/rainbos-extensions/tree/main/crossfeed). What changes the sound, an EQ, goes before Mono Audio; what spreads it between
the ears goes after, and Mono Audio, when on, ends the chain, since Crossfeed on one signal in both ears only blurs
it. Before ticket 0107 Crossfeed hooked the site itself, and a second extension there was refused as `taken`; now an
extension that hooks it is refused as `taken` by the core.

### Before the volume unmounts

When a computer on USB has set the player's configuration, 3.1.1 shows "Do not disconnect", stops the music and
calls `0xbb7fc` in the interface task, which unmounts the data volume, retrying every millisecond while any file on
it is open; the computer gets the disk only when that finishes, at `0xbb854`. A file an extension keeps open holds
the player there until the cable comes out. The core holds `0xbb804` (`mov r4, r0`), just before the first try, and
calls every function extensions gave `on_unmount(fn)`, from `rainbos_init`, in the order they gave them, which is
load order; each closes what its extension holds open and opens it again later if it needs it, since the computer may
change it. Up to 16. The core keeps no file open between events and writes nothing on external power, so it has
nothing of its own to close. [Album Art](https://github.com/rainbos-ipod/rainbos-extensions/tree/main/album-art) closes `covers.bin` there; before ticket 0125 it
hooked the site itself, and now an extension that hooks it is refused as `taken` by the core.
`core/test_usb.py` boots [`research/0125-unmount-notice`](../research/0125-unmount-notice/)'s two extensions, which
each keep a file open, with and without the call.

### Lists

[`list.c`](list.c) opens a list for an extension on Apple's browse list screens, as
[ticket 0045's findings](../docs/research/apple-list-screens.md#proposal) propose, and a
list from a list, as [ticket 0053's](../docs/research/nested-lists.md) found. The
extension describes it in a `struct rainbos_list`: a title's string ID, a row count, `row_text(row)`, which returns
the row's UTF-8 text, `choose(row)` for Select, and `closed()` for when the list has gone. Either function may be 0.

- **Screens.** Four of Apple's list screens are built alike and answered by the browse object, each with its own
  row count field and row string: Artists' `0x2610` (count `+0x150c`, value `0x3304`, rows `0x336c`), Albums'
  `0x260f` (`+0x1504`, `0x3302`, `0x336a`), Genres' `0x2612` (`+0x1510`, `0x3305`, `0x336d`) and Playlists'
  `0x260d` (`+0x1514`, `0x3306`, `0x336e`). A list goes on the first of them that is not showing, because pushing
  the screen showing leaves the wheel dead, and that no level of Apple's in the way back uses, found by its on-enter
  handler (`0x83c`, `0x82c`, `0x842`, `0x807`), because Apple does not count that screen's rows again when Menu
  returns to it. From Music a list goes on Artists' screen, a list from it on Albums', and a third on Artists' again.
- **Rows.** The browse object answers the screens' row text through its vtable word `0x262fc`, Apple's
  `0x48ffc`. Before it loads any extension, the core points that word at `list_rows`, which answers each screen's
  row string from the latest list on that screen that is still on the way back, and passes everything else to
  Apple's method. So the word is the core's: an extension's `patch_word` on it is refused. Apple draws each row
  before it asks for the next, so `row_text` may return the same buffer every time.
- **Opening.** `open_list(list)` sets the next screen's title (`0x1ba10`, `0x1b848`), writes the row count to the
  screen's field in the browse object and tells the list it changed (`'VMax'`), and sets an on-enter handler, as
  Artists does. Apple runs that handler after a menu item's action returns, and also after a key handler returns,
  so a list opens the same way from a Music or Settings item, from a hook on a key's path, from the core's hold
  hook for Options, and from another list's `choose`. Before it sets the handler, `open_list` saves Play/Pause, Menu
  and Select, `(3, 0x10)`, `(3, 0x6e)` and `(3, 0x6f)`, on the screen showing with member `0x6c` (`0x1b9e0`), so
  Menu back to that screen binds them as they were, as [ticket 0055](../docs/research/list-key-codes.md)
  found Apple's lists save Play/Pause. The handler shows the list header (`0x1bad8`), pushes the
  screen (`0x74a`) and binds Menu and Select, `(3, 0x6e)` and `(3, 0x6f)`, to the core's functions, global IDs
  `0x1040` to `0x1043`, after the extensions' 64. When Select is still down, the list was opened by holding it,
  and its release would choose the first row: the core binds Select to a function that only rebinds it, so
  choosing starts at the next press.
- **Levels.** Apple keeps a record for each screen level it enters, at the screen controller's `+0x104`, with the
  level under it at `+4` and the level's on-enter handler at `+8`, and on Menu runs the handler of the level it
  returns to. The core keeps each open list with its level's record, its screen and its highlighted row when the
  next list opened, up to 8. A list opened while the open list's level is showing goes over it; opened from
  anywhere else, it closes the open lists first. When Menu returns to a list's level, the core's on-enter handler
  closes the lists above it, writes its count again and highlights its row (`0xc60ac`). Apple restores the title.
- **Choosing.** Select calls `choose` with the highlighted row (`0x1b758`). `redraw_row(row)` highlights the row
  again through `0xc60ac`, which asks for its text and redraws it in place. `close_list()` goes back as Menu does.
- **Closing.** Menu and `close_list` close the top list and call its `closed`; the list under it shows again. When
  no list is left on a screen, the core puts back the browse object's count for it from before the first list
  used it, so Apple's list on it counts its own rows again. A list can also go another way, Hold Menu's jump home
  for one: its rows stop answering once its level is off the way back, and the core closes it when the next list
  opens, or at Apple's Artists count, `0xe049c`, which runs whenever an Artists list opens.
- **Limits.** 8 lists deep. Rows are text with Apple's arrow. A new list's highlight starts at the top.

### Options

Up Next and Chapters use Options. Holding
Select on a row of any of Apple's music lists, a song, album, artist, episode or book, ends in Apple's add to
On-The-Go, `0xb1cd4(manager, row)`, with row -1 for the album or artist chosen in its list
([0067](../docs/research/up-next-queue.md#3-which-key-and-how-a-choice-reaches-extension-code)).
More than one extension wants that hold, and a site takes one hook, so the core holds `0xb1cd4` and opens Options,
a list titled Options, with the options extensions add through `add_option(order, option)` (API 1.8). Each
`struct rainbos_option` has `text(manager, row)`, the row's text, or 0 when the option does not apply to the held
row, and `choose(manager, row)`. The core asks each option's `text` at the hold, in `order` and then in the order
they were added, and opens Options with those that apply, the first highlighted, whether or not anything plays;
it then points `r0` at a zeroed stand-in manager, whose On-The-Go at `+0x48` is 0, so Apple's add returns at once.
When none applies, Apple's add runs as stock. `choose` closes Options or opens a list over it itself; a nonzero
return makes its row read Unavailable until Options closes. While a `choose` runs, the hook lets Apple's add through,
so an option can call `apple_hold_add` for Apple's own add. Up to 8 options; the project's orders are
`RAINBOS_OPTION_UP_NEXT` 10 ([Up Next](https://github.com/rainbos-ipod/rainbos-extensions/tree/main/up-next)) and `RAINBOS_OPTION_CHAPTERS` 40
([Chapters](https://github.com/rainbos-ipod/rainbos-extensions/tree/main/chapters)). Before API 1.8 Up Next hooked
`0xb1cd4` itself as `site_hold_add`; `apple.ld` no longer names the site, and a copy of an older Up Next that hooks
it is refused as `differs`, since the core's `b` is there.

[Custom EQ](https://github.com/rainbos-ipod/rainbos-extensions/tree/main/custom-eq) and [Up Next](https://github.com/rainbos-ipod/rainbos-extensions/tree/main/up-next) use it, and Up Next's test opens both of
their lists in one run. [`research/0053-nested-list`](../research/0053-nested-list/) opens three levels from Music
and from a hold on an artist. [`test_list_keys.py`](test_list_keys.py) checks, with the probe extension in
[`list-keys-probe`](list-keys-probe/) logging the handler Apple's key dispatcher runs, that Select, Menu and
Play/Pause run Apple's handlers after a list from Music, a list two levels deep, Up Next's Options and Hold Menu's
jump home from a nested list.

## The load log

`RainbOS\load.txt`, rewritten at the parse driver and at each report tick while it has new lines, on battery
only, as `heap.txt` is. `load1.txt` to `load4.txt` keep the four boots before; see [Earlier boots](#where-it-runs).

```text
RainbOS 4G loader, API 1.8
refuse BIG.RBX: damaged: its header gives sizes the loader does not accept
refuse CUT.RBX: damaged: the file is shorter than its header says, 488 bytes
load HELLO.RBX version 1.1: API 1.8, 1 hook, 428 bytes at 0x11f2bbf8, sum 0x92ab31c0
hello: Music ends with Hello
hook about_version_counted at 0x766d4
refuse HELLO2.RBX: duplicate: hello is loaded from HELLO.RBX
refuse API2.RBX: api: built for API 2.6, the core has 1.6
refuse NEWER.RBX: api: built for API 1.9, the core has 1.8
refuse OTHER.RBX: taken: about_version_counted at 0x766d4 is taken by HELLO.RBX
refuse CORESITE.RBX: taken: resource_exit at 0x755d8 is taken by the core
menu 0x25ee: 1 of 1 item added, 9 items
```

A loaded extension reads `load <name> version <major.minor>: API ...`, or `load <name>: API ...` for a container
built before versions. A refusal reads `refuse <name>: <reason>: <detail>`, the reason one of those under [Loading one](#extensions). A
site that holds something other than the expected instruction gives
`refuse <name>: differs: <site> at <address> holds <word>, not <word>`.

Apple's boot window can spoil a read on a Mac-formatted volume, so a body that does not read whole, or whose
tables fail the checks, is read once more before the file is refused (tickets 0290, 0202). Every load and every
refusal of a whole body ends with `sum <hex>`, the sum of the bytes that reached the core. A refusal after two
whole reads gives both, `sum 0xA then 0xB on two reads`; equal sums say the file itself is damaged, different
sums say the window spoiled the first read. A load recovered on the second read says
`recovered on the second read; the first read summed <hex>`.

With Menu and Play held, the second line is `safe boot: held, no extensions loaded`. Without the folder it is
`no RainbOS\ext folder` and the error. Names are as the directory lists them: FAT short names come back in
capitals.
