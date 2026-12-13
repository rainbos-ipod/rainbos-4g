# Research: WrappedLog, a play log, and scrobbling

> **Findings and a recommended design, for ticket 0210.** Static analysis of the five stock images and two runs of
> stock 3.1.1 in rainbow-emu (release binary and its `break_log` example, unchanged), 2026-12-13. Nothing was built
> and nothing ran on a player. Decisions belong to the product owner through the ticket's resolution.

Marks: **V** checked in Apple's image or in source code, **M** measured in rainbow-emu, **R** reported by prior art
or a service's documentation and not checked here, **I** inferred. Addresses are image offsets of each model's
`osos`, as in the address maps. 4G mono addresses are 3.1.1's; the mini's are 1.4.1's, the 4G Color's 1.2.1's,
the Video's 1.3 from `Firmware-25.6.3` (the 5.5G image), and the 3G's 2.3's.

## Answer

1. **What a play is.** Stock 3.1.1 counts a play only when a track reaches its end: the music tick sees the
   position within 500 ms of the length, or the decoder ends the track, and `0xa7f48` tail-calls Apple's counter
   `0x493f4`. Next at 5 s does not count; holding Next to the end does (M). The counter adds 1 to the track's play
   count `+0x90` and to a second count `+0x94`, and stores the time at `+0x98` (V). So Apple's last-played time is
   the time the track ended, in local time, and no skip count exists (V). WrappedLog should record what was heard
   instead: one record per track that started, with the start time, the milliseconds actually listened (position
   advances with scrubbing left out), the track's length, how it ended and where it was played from. The counting
   rule (Last.fm's: longer than 30 s and half or 4 minutes heard) is applied when summaries are made and when plays
   are exported, so the rule can change without losing data.
2. **Time.** Every supported model reads its clock from the PCF50605 power manager's real-time clock (V on 3.1.1,
   R for the others from Rockbox's target configs). 3.1.1 treats the clock as set whenever the chip answers, so it
   never knows it is wrong (V). A record keeps Apple's local time, the boot number and milliseconds since boot. A
   time before 2005 or before the previous record marks the record "clock suspect". Summaries count such plays in
   totals and top lists and leave them out of months and times of day. The installer corrects the plays of the
   last boot from a clock stamp WrappedLog writes as USB disk mode starts, and converts local time to UTC with the
   computer's time zone.
3. **Storage.** A binary log in `RainbOS\plays\`, made of 512-byte blocks, each with its own CRC-32 and 15 records
   of 32 bytes, plus a dictionary of artist, album and title for the tracks a file refers to, so the log reads
   without the `iTunesDB`. A torn write or a full disk damages at most the block being written. 100 plays a day
   for a year is about 1.2 MB of records and about 1.6 MB of names. The log is WrappedLog's own and Apple's
   database never changes it, so a sync that resets `Play Counts` leaves it alone. How blocks reach the disk
   depends on whether Apple's file layer opens a file for writing without truncating it; the emulator ticket checks
   that first.
4. **Showing it.** Lists through `open_list` (API 1.3) on every model: a year or month overview, top songs,
   artists, albums and genres, listening by month and by time of day, and recent plays. They fit the 4G mono's six
   rows and the mini's five as well as the colour screens. The player computes them on demand in slices, with a
   fixed-memory top-N count, and caches the result. Charts, shareable pictures and an all-time view belong on the
   computer, in the installer.
5. **Services.** ListenBrainz and Maloja take old plays and need only a token or key; Last.fm takes plays at most
   14 days old through its API and needs an API key, a shared secret and a session key; Libre.fm speaks the
   Last.fm protocols (R, unverified). Rockbox's `.scrobbler.log` is read by Maloja's importer and by several
   uploaders. The table under [Scrobbling services](#scrobbling-services) has each one.
6. **One extension or two.** One extension, WrappedLog, records the log and shows the screens. Scrobbling is not a
   player extension at all: the player has no network, so a second extension would have nothing to do. The log's
   format is documented and stable, and the computer turns it into scrobbles. The core takes over the hook sites
   only if a second feature needs the same ones; the music tick is already wanted by three.
7. **Who uploads.** The installer, in two steps. First it exports the log as a `.scrobbler.log` and as JSON, which
   existing tools read. Then it uploads to ListenBrainz with the person's token, and to Last.fm for plays within 14
   days, once the product owner settles how the installer holds a Last.fm API key.

## What 3.1.1 does with play counts

### The fields (V)

The importer copies the `mhit` header, at `sp + 0x424` in `0xb6748`, into the track record. The fields that count
plays:

| `mhit` | Track record | Field | Importer |
| --- | --- | --- | --- |
| `+0x1f` | `+0x7e` | rating, stars times 20 | `0xb69d8` |
| `+0x28` | `+0x5c` | length, ms | `0xb6968` |
| `+0x50` | `+0x90` | play count | `0xb6a08` |
| `+0x54` | `+0x94` | second play count | `0xb6a10` |
| `+0x58` | `+0x98` | last played, Mac seconds, local time | `0xb6a18` |
| `+0x6c` | `+0x68` | bookmark, ms | `0xb69e8` |
| `+0x70` | `+0xe0`, `+0xe4` | 64-bit database ID (dbid) | `0xb6a44` |
| | `+0xe8` | play count at load, copied from `+0x90` | `0xb6ad4` |

3.1.1 writes no `iTunesDB` (I: it never opens one for writing that we found); it keeps changes in memory and in
`Play Counts`.

### Counting (V, M)

`0x493f4(track, flag)` is Apple's only counter for every track kind:

1. `+0x90` and `+0x94` each go up by 1.
2. `0x93ebc(&track + 0x98)` stores the time now.
3. `0x9bd40(track, 0x60000000, 0)` marks the play count (`0x20000000`) and last played (`0x40000000`) changed; the
   same bits mark them in the record compare `0xdae00`.
4. With `flag` set, `0xda640` runs on the track's list.

Two places call it:

- `0xa7f48`, the track-finished path, tail-calls it at `0xa8024` with `flag` 1, after starting the next track.
  The music tick handler `0x89d44` calls `0xa7f48` at `0x89eec`, when the position is at least the length less 500
  ms (`0x1f4` at `0x89ec0`), and at `0x89f2c`, when the decoder has ended the track.
- `0xa8be8`, the function that starts a track, calls it at `0xa8d40` only for a stream whose type is `HTTP` or
  `SHRD` and whose length is 0 (`0x92d2c`, `0x92b7c`), which 3.1.1 counts at the start because it has no end.
  `0xa7f48` leaves those out.

Two emulator runs on a five-track library of 20-second tones, with `break_log` on `0x493f4`, `0xa7f48`, `0xa8be8`
and `0x9bd40` (M):

| What was done | `0xa8be8` (start) | `0x493f4` (count) |
| --- | --- | --- |
| Five tracks played through | once per track | once per track, about 20 s after its start, from `0x89f30` |
| Next pressed 5 s into the first track | once for the next track | not for the first track |
| Next held 16 s, scrubbing the second track to its end | | once, for the second track |
| Third and fourth tracks played through | | once each |

Each count wrote `+0x90` 1, `+0x94` 1 and `+0x98` the emulator's clock: `0xe57b699c`, 2026-01-01 00:00:28, about
28 s after the emulator's clock starts (rainbow-emu's PCF50605 starts at 2026-01-01 and runs on virtual time).

What this means for a play:

- Apple counts a 10-minute song heard for 9 minutes 59 s and then skipped as no play, and a song scrubbed from the
  start to the end as one. Pixo Plus reports the same of the mini's 1.4.1: "Skip to the last second and it
  counts; listen to 95% and press Next and it does not" (R).
- Last played is the end time. A scrobble needs the start time, so WrappedLog records the start itself.
- Repeat One plays the track's end each pass, so each pass counts (I).
- Podcasts and audiobooks count the same way and also keep a bookmark.

### `Play Counts` (V)

`0xe55cc` writes `iPod_Control\iTunes\Play Counts`: a 96-byte header, `mhdp`, header length `0x60`, entry length
`0x14`, and one entry per track in the database's order, skipping tracks `0x92da0` refuses. Each 20-byte entry:

| Offset | From | Meaning |
| --- | --- | --- |
| `+0` | `+0x90` minus `+0xe8` | plays since the database was loaded |
| `+4` | `+0x98` | last played |
| `+8` | `+0x68` | bookmark |
| `+0xc` | `+0x7e`, sign-extended | rating |
| `+0x10` | the stack word at `sp + 0x5c` | not set for the entry; it holds the file handle or -1 |

`0xe57bc` writes it when the database object reports a change (`0xdb354`), then saves Preferences. It runs from
the `prwp` listener `0x4dff8`, from the USB path at `0xd3c8c` just before disk mode, and from `0x86c68`
(ticket 0071 measured the `prwp` write about 3 s after a play press). The database load reads it back in
`0xb5a40`: it adds each entry's count to `+0x90` and replaces last played, bookmark and rating. iTunes reads the
file at a sync, adds the counts to its library, deletes it and writes a new `iTunesDB` (R, libgpod's
documentation as commonly reported).

So a computer that syncs resets nothing WrappedLog keeps, and WrappedLog never needs `Play Counts`. Changing what
Apple counts, as Pixo Plus's Smart Scrobble does, is a separate feature; see [Prior art](#prior-art).

## Time

### Where the clock comes from (V on 3.1.1)

| Step | Function | What it does |
| --- | --- | --- |
| Mac seconds | `0x93ebc` | days since year 1 times 86,400 plus `0x4926800`, which wraps to seconds since 1904-01-01 (695,056 days times 86,400 is `-0x4926800` modulo 2^32), plus the time of day |
| Date and time | `0xb7ecc`, `0x87b9c`, `0xb7e10` | fills a date record; with bit 0 of the clock flags clear it answers 2002-01-01 00:00:00 |
| The chip | `0xb7a40` | reads the PCF50605's registers over I2C, BCD, year 2000 plus the register; keeps the answer 1 s (`0xf4240` µs) at `0x103c9948`; on an I2C error clears the flags' low two bits |
| Clock flags | `0x103c98d8 + 0xb` | bit 0 set at start-up by `0x8ce00` whenever `0x87188()` reports a clock chip; bit 1 the time zone and summer time, from `0x8ce50`, `0xcd180` and `0xe2264` |

Last played uses local time with no zone offset: `0x93ebc` reads only the date and time fields. The zone is in
the same record, a signed hour at `+6` and a summer-time byte at `+7`; `0x87c30` turns them into minutes (V for
the arithmetic, I for the sign). The emulator's clock, which starts at 2026-01-01 00:00 local, gave last-played
times 28 to 69 s into that day, so the chip's time is local time (M).

### Each model

| Model | Clock chip | Time function |
| --- | --- | --- |
| 4G mono, 3.1.1 | PCF50605 (V for the I2C read, R for the part) | `0x93ebc` (V, M) |
| mini 2G, 1.4.1 | PCF50605 (R) | `0x8ef48`, literal `0x4926800` at `0x8efa4` (V) |
| 4G Color, 1.2.1 | PCF50605 (R) | `0xa90f8`, literal at `0xa9154` (V) |
| Video, 1.3 | PCF50605 (R) | through `0xd252c` and `0xe5a78` (I); no `0x4926800` literal |
| 3G, 2.3 | PCF50605 (R) | `0xa065c`, called where the count stores last played (V for the call, I for the role) |

The parts are from Rockbox's `firmware/export/config/` files `ipod4g.h`, `ipodcolor.h`, `ipodmini2g.h`,
`ipodvideo.h` and `ipod3g.h`, which all define `CONFIG_RTC RTC_PCF50605` (R).

### Is it set, and does it survive a drain

The person sets Date & Time in Settings. 3.1.1 trusts the chip once it answers at start-up, so a clock that was
never set, or restarted after a full drain, reads as a valid date (V for the flag, I for the outcome). The
PCF50605 runs from the main battery; what date it restarts from after a full drain is for the player ticket (I).
rainbow-emu's clock always starts at 2026-01-01 and cannot be set or reset, so wrong clocks cannot be tested there
yet.

### Handling a wrong or unset clock

Each record holds three times: Apple's local Mac time, the boot number, and `apple_ms` (`0x6c218`, milliseconds
since boot) at the start. Then:

- **On the player.** A record is "clock suspect" when its time is before 2005-01-01, or more than 2 minutes before
  the previous record of the same boot once that record's listening is added, or when the time jumps by more than
  a day between two records of one boot while `apple_ms` moves by less. Summaries count suspect plays in totals
  and top lists, and leave them out of By Month and By Time of Day, which show "n plays with no date".
- **At USB disk mode.** WrappedLog writes `RainbOS\plays\clock.txt` from `on_unmount`: the boot number, `apple_ms`
  and Apple's local time. The installer reads it right after the volume mounts and compares it with the computer's
  clock. For records of the same boot, the true start is the computer's time at the stamp less the `apple_ms`
  difference, exact to the seconds the mount took. For earlier boots it applies the same offset only if the person
  agrees, since the clock may have changed between.
- **Scrobbles.** Local time becomes UTC with the computer's zone, as Rockbox's `#TZ/UNKNOWN` asks a PC tool to do
  (R), or with the player's zone byte once its sign is confirmed. A suspect record that no stamp corrects is not
  sent to Last.fm, whose window is 14 days, and is sent to ListenBrainz or Maloja only if the person asks.
- **Whether `apple_ms` runs through sleep.** Unknown; the boot number changes at each start, so a record is never
  compared across a cold start (I).

## The record

### What WrappedLog records

One record per track that started playing, written when it stops playing for any reason. Recording every start,
not only counted plays, is what lets the computer apply Last.fm's rule, Rockbox's rule (half the track) or
Apple's, and lets the person see skips.

| Bytes | Field | Notes |
| --- | --- | --- |
| 4 | serial | rises by 1 for every record ever written, so a record seen twice is one play |
| 4 | start, Mac local seconds | Apple's clock when `0xa8be8` started the track |
| 4 | `apple_ms` at the start | |
| 8 | dbid | track record `+0xe0`; the dictionary holds its names |
| 4 | listened, ms | position advances of 5 s or less between ticks, so a scrub adds nothing |
| 4 | length, ms | track record `+0x5c` |
| 1 | source | Songs, Album, Artist, Genre, Composer, Playlist, On-The-Go, Up Next, Podcast, Audiobook, Shuffle Songs, Shuffle Albums, unknown |
| 1 | end | finished (Apple counted), Next, Previous to another track, new choice, stopped, USB, shut down or crashed (found at the next start) |
| 1 | flags | Apple counted it; scrubbed; restarted with Previous; clock suspect; repeat |
| 1 | kind | song, podcast, audiobook, other, from track `+0xa6` and the file type (Pixo Plus reads `+0xa6 & 0x19` on the mini; R) |

That is 32 bytes, so 15 records and a 32-byte block header fill 512 bytes. The boot number, counted in
WrappedLog's state, goes in the block header, and a new boot starts a new block. The source field
needs the playing queue's kind, which `apple.ld` does not name yet (audio object `+0x2a4`, the shuffle setting at
settings `+0x92`); the emulator ticket maps it (I).

### When the record is made, and which hooks

| Event | 4G mono site | Use |
| --- | --- | --- |
| A track starts | `0xa8be8`, its first instruction: r0 the audio object, r1 the playing entry, whose `+0x20` is the track record, r2 flags (M: one hit per start) | close the previous record, open a new one |
| Apple counts | `0x493f4`, its first instruction: r0 the track record (M) | set "Apple counted" and end "finished" |
| A tick while playing | the music tick, twice a second: `site_music_tick` `0xd1c58` (held by Lyrics) or `site_gl_request` `0x89d80` (held by Gapless) | read the position with `apple_request_position` `0xdc944` and add advances of 5 s or less |
| USB disk mode | `on_unmount` (API 1.7) | end the open record "USB", write everything, write `clock.txt` |
| Start-up | `rainbos_init` | a record left open in the last boot's state is ended "shut down" |

`0xa8be8` and `0x493f4` are free sites. The tick is not: a site takes one hook and both tick sites are held. The
recommendation is a core service, sketched under [One extension or two](#one-extension-or-two): the core holds
the music tick and calls each extension that asks, which also moves Lyrics onto it.

## Where the hooks are on each model

Found by the same instruction pattern (load `+0x90`, add 1, store, the same for `+0x94`, then a call with
`track + 0x98`) and by following calls. "Track finished" is the function the music tick calls at a track's end.

| | 4G mono 3.1.1 | mini 2G 1.4.1 | 4G Color 1.2.1 | Video 1.3 (`Firmware-25.6.3`) | 3G 2.3 |
| --- | --- | --- | --- | --- | --- |
| Apple's counter | `0x493f4` (V, M) | `0x47f0c` (V; Pixo Plus calls it) | `0x42640` (V) | `0x21cb98`, a method (V) | inline at `0xb7994` (V) |
| Track finished | `0xa7f48` (V, M) | `0xa2220` (V; Pixo Plus hooks it as `on_eof`) | `0xc1a28` (V) | through the vtable word at `0x67673c` (I) | `0xb7840` (V) |
| Its calls in the music tick | `0x89eec`, `0x89f2c` | `0x8549c`, `0x854dc` | `0x9bc20`, `0x9bc60` | not found | `0x94c90`, `0x94cd0`, `0x94dc4` |
| Start a track | `0xa8be8` (V, M) | `0xa2ec0` (V) | `0xc26b8` (V) | `0xac6f4` (V; iPod5.5Firm hooks it as "play a song", R) | `0xb8548` (V) |
| Play count, last played | `+0x90`, `+0x98` | `+0x90`, `+0x98` | `+0x90`, `+0x98` | `+0x8c` and `+0x90`, `+0x94` | `+0x88`, `+0x90` |
| Play position | `0xdc944` | `0xd51c0` (V, map) | `0x104580` (V, map) | not looked for | `0xec490` (V, map) |
| Music tick request | `0x89d80` | `0x85330` (V, map) | `0x9bab4` (V, map) | not looked for | not found |
| `Play Counts` entry | 20 bytes | not read | not read | not read | 16 bytes: count, last played, bookmark, rating (`0xf4f30`) |

The counters on the mini and the 4G Color are instruction for instruction 3.1.1's, and their time functions
carry the same literal. The Video's 1.3 counts in a method that also stores last played (`+0x94`, from
`0xe5a78`) and marks the same bits `0x60000000`; it is called directly only for a stream at `0xac818` inside
`0xac6f4`, so the track-finished path reaches it through the vtable. Hooking the counter's entry covers both paths
on every model. These sites are leads for each model's WrappedLog ticket, which checks them in that model's
emulator.

## Storage

### What the file layer gives (V)

- `apple_open` with mode 2 creates or truncates (core README). Its mode word accepts 1, 2, 3, 4, 5, 7, 8, `0xa`,
  `0xb`, `0xd`, `0xf`, `0x11`, `0x12`, `0x14` to `0x16` and `0x1c`, with bit 8 ignored (`0xa31b8`); what each means
  was not traced. iPod5.5Firm reports that on the Video's 1.3 the file functions "write only to an existing file",
  writing a fixed 32 KB log in place (R), and 3.1.1's `Play Counts` writer opens through `0x93974` with the fork
  `data` and mode 2 (V).
- `apple_seek`, `apple_read`, `apple_write`, `apple_opendir` and `apple_readdir` are in `apple.ld`. No delete or
  rename is.
- File work belongs in the interface task, and the core writes nothing on FireWire or USB power or while Apple has
  the disk off during playback (core README).

### The format

- **Blocks.** A file is a run of 512-byte blocks. Each block: `RBPL`, a format version, the block's first serial,
  its record count, the boot number, CRC-32 of the block, then up to 15 records. A reader takes every block whose
  CRC holds and drops records whose serial it has already seen. A torn write, a pulled cable or a full disk spoils
  at most the block in flight (I, from the design; the emulator ticket stops a write half way).
- **Names.** A dictionary block type holds, for each dbid first seen in that file, the dbid, the genre, and artist,
  album artist, album and title as UTF-8. With names in the log, the log is complete without the `iTunesDB`, a
  track deleted from the player keeps its name, and the export needs no database. Where the track record keeps its
  strings is for the emulator ticket (I: the importer fills slots from `+0x24` at `0xb6b34`).
- **State.** `RainbOS\plays\state0.set` and `state1.set`, Volume Limit's two alternating files: the boot number,
  the next serial and the open record.

### How blocks reach the disk

**Design A, if the emulator finds a mode that writes an existing file without truncating it.** One file a month,
`RainbOS\plays\2026-12.plg`. A flush seeks to the end and writes whole blocks; the last, partly filled block is
rewritten in place until it is full. This is the simplest and writes 512 bytes to a few kilobytes at a time.

**Design B, if no such mode exists.** A ring of 32 segment files, `RainbOS\plays\s00.plg` to `s31.plg`, each written
once, whole, with mode 2. A file truncated to 0 bytes is free. At the menus with nothing playing, WrappedLog merges
the full segments into the month's file as Album Art writes `covers.new` and copies it over `covers.bin`, reads
the result back, checks its CRCs, then empties the merged segments. A merge cut short leaves duplicates, which the
serials remove.

In both, a flush happens when 15 records wait, when playback stops and the disk is on, at `on_unmount`, and when a
person opens the summaries. It follows the core's rule for the disk: not while Apple has it off for playback, and
not on external power, except from `on_unmount`, where the volume is still the player's. Whether that exception
holds is for the emulator ticket (I); Apple itself writes `Play Counts` at that moment (V). Records waiting in
memory are lost if the battery dies or the player resets; at most 15 plus the open one.

A full disk: a short write leaves the earlier blocks whole, keeps the records in memory, and logs `wrappedlog:
disk full, n plays waiting` to `load.txt`; the summaries say "Not saved: the disk is full" on their first row.

### Size over a year

| Use | Plays a year | Records | Names (about 90 bytes a track, repeated each month) | Total |
| --- | --- | --- | --- | --- |
| Light, 1 h a day | 5,800 | 200 KB | 400 KB | 0.6 MB |
| Heavy, 100 plays a day (6 h) | 36,500 | 1.25 MB | 1.6 MB (1,500 tracks a month) | 2.9 MB |

The records figure counts full blocks of 15; in design B, segments flushed part full add up to a third more. Twelve
month files a year, plus 32 segments in design B. Cluster slack is small at that file count.

### Apple's database and syncing

The log never touches `iTunesDB` or `Play Counts`, and a sync writes neither of WrappedLog's files, so iTunes,
Finder, ZenPod or iOpenPod can sync without losing plays. A track's dbid is the key while the database keeps it
(iTunes keeps a track's persistent ID across syncs, R); a tool that renumbers tracks breaks only the link to the
current library, and the dictionary still names the plays. Someone who already scrobbles through a desktop tool
that reads `Play Counts` would send the same plays twice; the installer warns once and lets them pick one route.

## Showing it

### On the player

All screens are lists through `open_list`, so they draw in Apple's font on every model and need no new core API.
Long Names scrolls a row too wide for the screen. Rows fit about six on the 4G mono's 160 by 128 (18-pixel rows
under the title, I from the Songs screen), five on the mini's 138 by 110, and more on the 4G Color's 220 by 176 and
the Video's 320 by 240.

Music › Listening (name for the product owner; Spotify owns "Wrapped"):

| Row | Opens |
| --- | --- |
| 2026: 312 h, 4,512 plays | the period list: This Month, Last Month, This Year, Last Year, each month on record |
| Top Songs | "1 Song Title 42", the title scrolling; Select plays it |
| Top Artists, Top Albums, Top Genres | the same, with hours or plays |
| By Month | "Jan 24 h", one row a month, "No date 37 plays" last |
| By Time of Day | Night 0 to 6, Morning 6 to 12, Afternoon 12 to 18, Evening 18 to 24, with hours and share |
| Recently Played | the last 50 records, newest first, with skips marked |

A play counts in these when it passes the rule the product owner picks; Last.fm's is the default (I). Podcasts and
audiobooks count in their own rows of the overview, not in Top Songs. Settings gets one row, Play Log: On or Off,
with Off recording nothing; and a Clear Play History list, with a confirmation, that truncates the files.

Bar charts need drawing that the API does not offer; they are left for the colour models and for the installer.

### What the player can compute

- **Memory.** Free heap at the menus is 1.8 to 2.1 MB; Shuffle Songs takes 300 KB plus 74 bytes a track, so at
  20,000 tracks 95 KB is left (heap note, V on the 4G mono). WrappedLog keeps 15 records and the open one, about
  600 bytes, plus the dictionary entries for those tracks, under 2 KB. Computing a year exactly needs a table of
  every track heard (about 3,000 tracks at 16 bytes, 48 KB) and artists and albums (about 20 KB). When `alloc`
  fails it falls back to a Space-Saving top-N count in fixed 8 KB per list, which is exact for totals and
  near-exact for the top 10 (I, from the algorithm).
- **Time.** A year is 1 to 3 MB of reads. It runs in slices from the interface task's event loop, as Update Album
  Art does, with "Counting 4 of 12 months" on the first row, and writes `RainbOS\plays\summary.bin`, keyed by the
  last serial, so the next open is instant.
- **On the computer instead.** All time, charts, a shareable picture, comparisons with last year, and anything that
  needs the whole library (share of the library heard, songs never played) belong in the installer, which reads the
  same files.

## Scrobbling services

Details and sources are in [Service details](#service-details).

| Service | Account | Credentials | How a computer sends plays | Per request | Oldest play accepted | Duplicates | Reads `.scrobbler.log` |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Last.fm | yes | API key, shared secret, session key from desktop auth | `track.scrobble`, signed POST | 50 | 14 days; older ones get the upload time (support forum) | not documented | no official importer; third-party uploaders do |
| ListenBrainz | yes, MusicBrainz login | user token | `POST /1/submit-listens`, `listen_type` `import` | 1,000 listens, 10,240 bytes each | 2002-10-01 (`1033410600`); no age limit; at most 1 h in the future | dropped by user, time and recording (I from source) | no; a third-party GUI sends one |
| Libre.fm | yes | as Last.fm (R) | Audioscrobbler 1.2 and Last.fm 2.0 APIs (R) | not verified | not verified | not verified | not verified |
| Maloja | none, self-hosted | an API key from `apikeys.yml` | native `/apis/mlj_1/newscrobble`, or its ListenBrainz, GNU FM and Audioscrobbler 1.2 endpoints | not documented | none found | refuses a duplicate time | yes, `maloja import`; reads times as UTC and imports only `L` lines |
| Koito | none, self-hosted | as ListenBrainz | ListenBrainz-compatible API | as ListenBrainz | not checked | not checked | no |
| Multi-Scrobbler | none, self-hosted | per client | relays to Last.fm, Libre.fm, ListenBrainz, Maloja, Koito, Rocksky, teal.fm | | | queues and retries | no source for it found |

Rules the services publish for when a play counts: Last.fm says the track "must be longer than 30 seconds" and
"played for at least half its duration, or for 4 minutes (whichever occurs earlier.)"; ListenBrainz and Maloja say
the same. Rockbox writes `L` at 50% heard with no 4-minute cap, `S` below it, and drops plays under 500 ms.

### Service details

**Rockbox's `.scrobbler.log`** (V, the Audioscrobbler "Portable Player Logging" page, archived at
`web.archive.org/web/20110701104719/http://www.audioscrobbler.net/wiki/Portable_Player_Logging`, quoted in
Rockbox's `apps/plugins/lastfm_scrobbler.c`). Three header lines, `#AUDIOSCROBBLER/1.1`, `#TZ/UNKNOWN` or
`#TZ/UTC`, `#CLIENT/<name>`, then one line per play, fields separated by tabs, UTF-8, `\n` endings: artist, album,
title, track number, length in seconds, rating `L` ("listened at least 50%") or `S` ("skipped"), the Unix time the
track started, and an optional MusicBrainz track ID. The page asks a device that knows its zone to write UTC, and
a PC tool to apply the PC's zone otherwise. Rockbox writes `#TZ/UNKNOWN`, keeps `.rockbox/playback.log` and
exports `.scrobbler.log` from a plugin, at `savepct` 50 by default; without a clock it writes
`.scrobbler-timeless.log` with times of 0.

**Last.fm** (V, `last.fm/api/show/track.scrobble`, `last.fm/api/scrobbling`, `last.fm/api/desktopauth`).
"Up to a maximum of 50 scrobbles per batch"; the timestamp is "the time the track started playing" in UTC; the
ignored codes include 3, "Timestamp was too old", and 5, "Daily scrobble limit exceeded". Desktop auth: a token
valid 60 minutes, the person approves it on last.fm, and `auth.getSession` gives a session key: "Session keys have
an infinite lifetime by default." The age limit is a forum statement, not API documentation (R,
`support.last.fm/t/121229`, 2026-11-28): "scrobbles can't be backdated by more than 14 days. Imported scrobbles
older than this will use the timestamp from when they are imported rather than when they were originally listened
to." The daily limit is undisclosed: Last.fm staff wrote that "the 3,000 daily limit was far too high" and they
are "reluctant to reveal the exact numbers" (R, `support.last.fm/t/119032`), and a reply recommends "around 500
scrobbles per day, or fewer" for imports (R, `support.last.fm/t/121229`). Uploaders that read `.scrobbler.log`:
`jeselnik/rb-scrobbler` (Go, desktop auth, batches of 50, a UTC offset option, its own API key compiled in; no
14-day filter found), logScrobbler, QTScrobbler, and Muxie (R).

**ListenBrainz** (V, `listenbrainz.readthedocs.io`, `listenbrainz-server` source `api_tools.py`,
`listenstore/__init__.py`). Token from the profile's settings, sent as `Authorization: Token`. `listen_type`
`import`: "Submit previously saved listens". `MAX_LISTENS_PER_REQUEST = 1000`, `MAX_LISTEN_SIZE = 10240`.
`LISTEN_MINIMUM_DATE` is 2002-10-01, and a listen more than an hour ahead of the server is refused. Rate limit:
"never make more than ONE call per second", with `X-RateLimit-*` headers and 429. Duplicate listens are dropped
on user, time and recording ID (I, from the insert's docstring). An Audioscrobbler 1.2 and 2.0 proxy exists. A
third-party GUI, `AnotherStranger/rockbox-scrobbler`, sends a `.scrobbler.log` to ListenBrainz with a token (V,
its README).

**Libre.fm.** Its developer pages could not be read; `libre.fm/api` answers only that it is the API endpoint.
GNU FM's support for the Audioscrobbler 1.2 and Last.fm 2.0 APIs is as commonly reported (R).

**Maloja** (V, `github.com/krateng/maloja` README, `API.md`, `import_scrobbles.py`, `sqldb.py`). Self-hosted, now
receiving only security updates. Keys in `apikeys.yml`; endpoints `/apis/mlj_1`, `/apis/listenbrainz`,
`/apis/audioscrobbler` (GNU FM) and `/apis/audioscrobbler_legacy`, any username, a key as password. `maloja
import` takes Last.fm, Spotify, ListenBrainz and Maloja exports and, by file name, `.scrobbler.log`, keeping only
`L` lines and reading times as given, so a local-time log lands offset by the zone (I from the code). Duplicate
times raise `DuplicateTimestamp`.

**Koito, Multi-Scrobbler** (V, their READMEs). Koito is a ListenBrainz-compatible self-hosted scrobbler that
imports Maloja, ListenBrainz, Last.fm and Spotify exports. Multi-Scrobbler relays plays between sources and
clients and retries failures.

**Desktop tools that read iPod play counts.** The Last.fm desktop app's page mentions iTunes only (V,
`last.fm/about/trackmymusic`); iScrobbler, Amarok, gtkpod, Rhythmbox and foo_dop were not verified. None reads a
RainbOS log, and any that reads `Play Counts` sends only counts and an end time, not each play.

## One extension or two

| | A. WrappedLog with scrobbling built in | B. WrappedLog plus a Scrobble extension sharing the log | C. A core play-log service, used by WrappedLog |
| --- | --- | --- | --- |
| What scrobbling needs on the player | nothing beyond the log | the same; a second extension would only repeat the log | nothing beyond the log |
| Memory | one extension: code, 600 bytes of records, the summaries while open | two extensions, and the hook sites need sharing | log code in the core always; WrappedLog smaller |
| Settings | Play Log On or Off; Clear | a second row that changes nothing on the player | the log's switch in the core, the screens' in WrappedLog |
| Failure isolation | a crash skips WrappedLog at the next start (ticket 0098) and recording stops with it | the same, twice | a fault in the log is a core fault; no skip |
| What the person sees | one feature in the installer, Listening, with "and export plays for Last.fm and ListenBrainz" | two features that must both be on | a log they did not choose, unless the core asks |
| Changing the format | an extension update | two updates kept in step | a firmware rewrite |

**Recommendation: A, with the format public.** The log is WrappedLog's file, its format is documented in the
extension's README, and the installer (or any tool) reads it. Scrobbling is an installer feature that needs
WrappedLog on. The person who wants scrobbles and no screens still installs WrappedLog and ignores Music ›
Listening; a later setting can hide the menu row.

**The core still has a part.** A site takes one hook. WrappedLog needs the music tick that Lyrics and Gapless hold.
The core should hold the tick (`0xd1c58`) and offer API 1.9's `on_music_tick(fn)`, called in load order twice a
second with the audio object, as `on_unmount` is for disk mode; Lyrics moves onto it. If a second extension later
wants `0xa8be8` or `0x493f4`, the core takes those too and offers `on_play(event)`; until then WrappedLog holds
them.

## Who uploads

| | Installer uploads | A log format existing tools read | Both |
| --- | --- | --- | --- |
| Needs from the person | a ListenBrainz token; a Last.fm sign-in | a tool and its set-up | either |
| Needs from us | a Last.fm API key and secret inside an open-source app; retries, pacing, a cursor | an exporter | both |
| Old plays | ListenBrainz and Maloja take them; Last.fm only 14 days | the tool decides; most do not filter Last.fm's 14 days | the installer says which plays each service will take |
| Clock correction | yes, from `clock.txt` | only a UTC offset | yes |
| Duplicates | an upload cursor by serial | the tool's own, often none | the cursor |

**Recommendation: both, in order.**

1. The installer's Rust code, in `installer-core` and as `rainbow-installer plays export`, reads the log and writes
   a `.scrobbler.log` (`#TZ/UTC`, times corrected, `L` by the chosen rule and `S` otherwise) and a JSON file in
   ListenBrainz's import shape, to a folder the person picks. Maloja, rb-scrobbler, the ListenBrainz GUI and others
   then work with no new code on our side. It never writes the export to the player's root, so a desktop
   Audioscrobbler client that finds a `.scrobbler.log` and deletes it after sending (the old client did, R) does
   not race the installer.
2. The installer uploads to ListenBrainz with a token the person pastes, `import` listens in batches of up to
   1,000, one request a second. It keeps a cursor, the last serial sent per service, in its app data and in
   `RainbOS\plays\sent.txt`, so a second computer does not send the plays again.
3. Last.fm, after the product owner decides how the app holds an API key and secret (shipping them in the binary
   is what rb-scrobbler does; a key suspended for one user's misuse stops everyone's). Only plays within 14 days,
   50 a request, at most 500 a day, ordered oldest first. Older plays are left to ListenBrainz or the export, and
   the screen says how many.

The player never writes `.scrobbler.log` itself: the text conversion, the zone and the clock correction are easier
and safer on the computer, and the binary log is smaller.

## Prior art

- **Pixo Plus Smart Scrobble** (MIT, `patches/enhanced_141/smart_scrobble`, mini 1.4.1). Changes Apple's count:
  a track over 30 s counts once 50% or 4 minutes of real listening is reached; 5 to 30 s counts at the end if half
  was heard; under 5 s as stock; podcasts and audiobooks as stock. It hooks the audio service tick `0x85154`, the
  track-finished entry `0xa2220` and its tail `0xa22ec` (to suppress Apple's count), and the seek epilogue
  `0xa3fc8`, and calls the counter `0x47f0c` itself (V, its source). It ignores advances over 5 s and treats a
  return to the first 2 s as a restart. It writes no log. Its listening measure is the one this note adopts; its
  change to Apple's count is a separate feature, "Fair Play Counts", which would make iTunes' counts match what
  WrappedLog shows.
- **iPod5.5Firm playback-log** (GPL-2.0-or-later, notes only, Video 1.3). A test patch that logs shuffles, track
  changes, stops and failed allocations to a fixed 32 KB text file the Mac app creates, written in place at most
  every 5 s from the UI event handler, with the low 32 bits of the dbid as the song ID; it notes that a sync can
  change song IDs. Its hook on "play a song" `0xac6f4` is the Video's start site above (R for its addresses, V for
  the function's count call).
- **Rockbox** keeps a playback log and exports `.scrobbler.log` (see above).
- **Apple's own** `Play Counts` gives a count and an end time per track since the last sync, no skips and no start
  times.

## Not settled

1. Which `apple_open` mode, if any, writes an existing file without truncating it (design A or B).
2. Where the track record keeps artist, album artist, album, title and genre, and how to read the playing queue's
   source.
3. Whether a write from `on_unmount` on USB power is safe on FAT32 and HFS+.
4. What date the PCF50605 shows after a full drain, and whether `apple_ms` runs through sleep.
5. The sign of the time-zone byte.
6. The Video's track-finished path and time function; the 3G's play position and tick.
7. The counting rule the summaries use, the menu's name, and the Last.fm key: product owner's calls.

## Method

`osos` was cut from each stock firmware by its directory entry where the byte sum matched (4G mono and mini at
`0x4600`, 4G Color at `0x4600`, Video 25 at `0x5000`, 3G at `0x4400`) into a scratch folder outside every
repository, disassembled one word at a time with Capstone in a virtual environment, and searched by instruction
pattern, by literal and by `b` and `bl` targets. The emulator runs used `rainbow-emu`'s release `break_log` example
on `Firmware-4.3.1.1` with a testlib disk of five 20-second 441 Hz tones (`--tracks 5 --tone 441 --seconds 20`),
the example's default board, navigating Music › Songs and starting the first song, with breaks on the addresses above and
`--mem r0:0x90:3` at `0x9bd40`. The services were read from their documentation, source code and support forums on
2026-12-13. The scratch folder was deleted afterwards.
