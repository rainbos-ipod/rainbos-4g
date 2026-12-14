# Research: Volume Limit on 3.1.1

> **Findings and a recommendation.** Measured on 2026-12-13 by static disassembly of the stock 3.1.1 image and by
> running it in `rainbow-emu` with ticket 0048's audio probe, poking RAM and reading the codec's input cache.
> Nothing was written to a player and no extension was built. The design is a recommendation for the product owner;
> the firmware decisions belong in [the RainbOS 4G firmware spec](../specs/rainbos-4g-firmware.md).
>
> Ticket 0208 built the extension and settled the open items in rainbow-emu on 2026-12-13, with a model of the
> WM8975's headphone gain; see [Settled in the emulator](#settled-in-the-emulator-ticket-0208). It corrected three
> things here: Apple's top is `0x7b`, not `0x7c`; the EU flag is `sysinfo`'s `PolicyFlags`; and the bar is drawn to
> `+0x184c`.

Answers ticket 0203. Builds on [the audio path and EQ](audio-path-and-eq.md), [Settings items](settings-items.md),
[menus, strings and settings](menus-strings-settings.md) and [other PortalPlayer projects](other-portalplayer-projects.md).
Coordinates as there: an image offset is also the address 3.1.1 executes it at, and RAM is at `0x10000000`.
Confidence is **V** (verified by disassembly, emulator run or both), **I** (inferred from disassembly), **R**
(reported by ipod-enhanced, Pixo Plus or iPod5.5Firm and not rechecked) or **G** (guess).

## Answer

1. **3.1.1 already has a volume ceiling, and the emulator boots with the EU one.** At start-up `0xb5408` stores
   256, or 216 when bit 0 of `[0x1039da34] + 0x138` is set, at preferences `+0xb48`; `0xa9d50` clamps every volume
   request to it (V). The emulator boots with 216, so it plays as an EU unit (V). Lowering that word in RAM caps
   the wheel at once: with 192 the codec never got more than input 96, with 128 never more than 64 (V).
2. **The ceiling is not a limit.** It clamps the requested level before Apple applies the track's own volume
   adjustment, which multiplies the level by up to 2 (V for the arithmetic, I that it is iTunes' Volume Adjustment).
   The scale is in decibels, so at half volume a +100% track plays 31 dB louder, up to the codec's +6 dB top.
   A real limit has to act on the codec's headphone gain itself.
3. **Where to apply the cap: the WM8975's headphone gain, `LOUT1VOL` and `ROUT1VOL`, in Apple's codec register
   write `0x160478`.** That is analog gain after the DAC, so it comes after the whole digital chain: Apple's EQ, the
   EQ fix's pre-cut, Custom EQ, Mono Audio and Crossfeed. It leaves every sample bit for bit as it was, and it
   bounds the loudest output whatever EQ is chosen, because no sample exceeds full scale. A digital gain stage
   would cost bits and CPU and would not stop the analog gain rising.
4. **Recommended design: a `volume-limit` extension** that clamps the headphone gain at the register write
   (the guarantee) and lowers Apple's ceiling to the same level (so quieter tracks stay quieter below the limit).
   Settings > Volume Limit, after EQ, shows the limit ("Off", "70%") and opens a list of Off and 95% down to 50%
   of the volume bar in 5% steps, each 3 dB. Choosing a row applies at once to what is playing; leaving the list
   saves. The value lives in two alternating files of the extension's own, not in Apple's Preferences. The dock's
   line out is left alone. The extension needs one new hook site in `apple.ld` and no new core API.
5. **Proof in the emulator** needs two things the emulator does not do yet: a WM8975 headphone-gain model applied to
   the recording, and testlib tracks with a volume adjustment. With those, the test plays a 0 dBFS tone at full
   wheel and measures the recorded level against the limit, and checks the I2C log, the recorded samples and the
   saved files. The loudness itself, clicks and line out need the player.

## How 3.1.1 sets the headphone volume (V)

| Step | Code | Does |
|---|---|---|
| 1 | Now Playing's wheel | moves a requested level from 0 to 256, about 1.7 a wheel step, whatever the ceiling (V, emulator) |
| 2 | `0xa9d50(audio, level, balance, force)`, reached from the wheel through `0xa9d30` | `[audio]` is the preferences object; clamps the level to `0xb48` through the getter `0x7048c`, the balance to 0 to 100; returns unless the level, the balance or `force` changed; stores them at `audio + 0x2770` and `+0x2774` |
| 3 | `0xa86ec`, which tail-calls `0x43dd0` | the gain: `level x |1 + adj / 255|`, clamped to 0 to 512, with `adj` the signed half-word at `[track + 0x20] + 0x7c`; then the balance split, left in the low half and right in the high half |
| 4 | `0xa9e04` or `0xdce70` | `gain >> 17`, the right channel halved (`0xdce70` also clamps it to 127), to `0x14f960` |
| 5 | `0x14f960` | posts command `0x24` with the value to the codec driver's queue (`0xab780`) |
| 6 | the driver task, `0x14be6c` to `0x14b99c` | calls `0x14fae0(driver, mode, left, right)` with the bytes of the message |
| 7 | `0x14fae0`, mode 2 (headphone) | skips the write when the left input equals the cache half-word `0x1039052e` and the force word `0x10412f10` is 0; else caches the left input and converts each channel: 0 is mute (register 0), otherwise `0x3e + 59 v / 121 + trim`, clamped to `0x2f` to `0x7f`, with `trim` the signed half-word `0x10412f0c` |
| 8 | `0x160478(driver, register, value)` | writes a 9-bit WM8975 register over I2C (`0x1609c8`) and keeps a shadow for registers below `0x2b`; 31 callers |

The I2C log of a volume-down run (0048's `runs/vol-i2c.txt`, decoded) shows only `R02` (`LOUT1VOL`) and `R03`
(`ROUT1VOL`) changing, from `0x58` down in 1 dB steps; the right is written with `0x180` (update and zero cross),
the left without. No `R28` or `R29` write appears with nothing in the dock (V).

The headphone register is in 1 dB steps, with `0x79` at 0 dB and `0x7f` at +6 dB (Wolfson's register description,
I). Step 7 makes the codec input `v` worth 59/121 dB, so the requested level is 0.244 dB a unit: the volume bar is
linear in decibels. Full volume is `0x7b`, +2 dB: level 256 gives `v` 128, but the driver's input is clamped to 127
(`0xdce70`), and the emulator's codec log shows `0x7b` at the top of the wheel. The EU ceiling, 216, is `0x72`, 9 dB
lower (V for the arithmetic and the log, I for the decibels).

Other paths reach step 7 too: `0x14a7a4(driver, trim)` sets the trim and the force word and resends both modes
from their caches, and `0x13408c` and `0x14adb8` resend the cached headphone value (V for the calls, I for when they
run). A cap in step 8 covers all of them.

## Apple's ceiling (V)

`0xb5408` runs in the preferences constructor (`0x8db08`). It loads Preferences (`0x8d9b8`, `0xb7d28`), then
stores 256 at `+0xb48`, or 216 when `0x799e8` returns 1: bit 0 of the word at `0x1039da34 + 0x138`. `0x147cf4`
copies the boot loader's `sysinfo` record, up to `0x184` bytes, to `0x1039da34` (V), so the word is `sysinfo + 0x138`,
which iPodLinux's loader names `PolicyFlags` (R). The 5.5G's equivalent is a device-information flag that
iPod5.5Firm's `volume-unlimit` clears (R). rainbow-emu wrote `sysinfo` only up to the board revision at `+0x128`, so
the word was RAM's fill, `0x2d2d2d2d`, whose bit 0 made the emulator an EU player; ticket 0208 gave it
`--policy-flags` to set the word. The word lies past the
Preferences mirror (`+8` to `+0xb44`), so it is never saved and is set afresh at each start. Two functions read it
through `0x7048c`: the volume setter `0xa9d50`, and `0x8ccb8`, which copies it to the interface object's `+0x184c`
at start-up.

In the emulator (rainbow-emu with the probe at 0048's pin, the `wav.img` disk, Music > Songs, the first song),
the preferences object was at `0x11f428ec`, so the ceiling at `0x11f43434`:

| Run | Ceiling | Codec input `v` after 80 wheel steps up | Then 20, 40, 60, 80 steps down |
|---|---|---|---|
| stock | 216 (the emulator's EU flag) | 108 | 108, 91, 74, 57 |
| poked to 192 while playing | 192 | 96 | |
| poked to 128 at start-up, before `0x8ccb8` read it | 128 | 64 | 64, 64, 64, 57 |

So the ceiling caps the output wherever it is set, and the wheel's request goes on to 256 above it: 80 steps
down from the top give the same 57 under either ceiling. Above the ceiling the wheel turns with no change in
sound, a dead band of about 24 steps at 216 and 75 at 128. EU units have the same band (I, same code). With 128
the bar still drew full after 30 steps down. Ticket 0208 settled the bar: it draws the request, capped at `+0x184c`,
as a part of `+0x184c` (V, below).

## What the ceiling misses (V, I)

- **The track's volume adjustment.** Step 3 multiplies the clamped level by `1 + adj / 255`, so a track at +100%
  doubles it. The scale is in decibels, so doubling the level adds 0.244 dB for each unit of level: +30 dB at half
  volume, held only by the driver's clamp of its input to 127, `0x7b`. In the emulator a +100% track at the
  first-boot volume plays at `0x72` instead of `0x58`, and one at -50% at `0x4a` (V, ticket 0208). The importer `0xb69c0` copies the field from the iTunesDB (V for the
  copy; I that it is iTunes' Volume Adjustment, from the range and the division by 255).
- **The trim.** `0x10412f0c` is added in codec steps after the level, and `0x14a7a4` sets it; nothing calls
  `0x14a7a4` directly, so its source was not found. Whether 3.1.1's Sound Check works through it, or through the
  samples, was not found either (G for Sound Check).
- **The balance.** Clamped to 0 to 100 at 50 per side; 3.1.1 has no balance setting, so only an accessory could
  move it (I).

Only a cap on the register value covers all three.

## Line out and the dock (I)

Mode 3 of `0x14fae0` writes the registers named at driver `+0x29` and `+0x2a`, with `v x 80 / 128 + 0x2f + trim`;
its cache, `0x10390530`, starts at `0x77`, which gives `0x79`, 0 dB. ipod-enhanced calls mode 3 the line out (R).
So the line out sits at a fixed 0 dB, as a dock's line out should, and an amplifier behind it has its own volume.
The emulator never wrote it without a dock. The recommendation leaves it alone: the limit protects headphones.

## Where to apply the cap

| Place | Covers | Against |
|---|---|---|
| **A. Apple's ceiling `+0xb48` alone** | the requested level; one word, no hook | the track's adjustment and the trim pass it, up to +31 dB at half volume |
| **B. The codec input at `0x14fae0`'s entry, mode 2** (ipod-enhanced, R) | the level after the adjustment, every resend | not the trim; works below Apple's left-only cache, which ipod-enhanced bypasses with its own copy of the function's tail |
| **C. The register write `0x160478`, for `R02` and `R03`** | every write of the headphone gain, by any path, including the trim | runs on all 31 callers' writes, a few a second at most; the handler must know which registers are the headphone's |
| **D. A digital stage after the EQ** (the core's audio chain) | the samples; the recording shows it | does not stop the analog gain rising; costs about 10 instructions a frame; lowers resolution, about 1 bit each 6 dB; also lowers the line out |
| **E. The DAC's digital volume, `R0a` and `R0b`** (never written by 3.1.1) | 0.5 dB steps | the DAC feeds the line out too; it has to track the analog gain, as D does |

Before or after the EQ only matters for D and E. Before the EQ is pointless, because the EQ boosts after it; after
the EQ is the core's chain at `0x115c1c`. A, B and C act after the DAC, so after everything digital.

C is the recommendation. The cap is a register value: the gain bits of `R02` and `R03` (`value & 0x7f`) above the
cap become the cap, a mute (below `0x30`) and the update and zero-cross bits stay as Apple wrote them. The handler
reads which registers are the headphone's from driver `+0xa` and `+0xb` (2 and 3), so the line-out registers are
never touched. The site is `0x16047c` (`mov r5, r0`), where `r0` to `r2` still hold the driver, the register and the
value. B would also do, at the codec input in place of the register, but leaves the trim out.

A is worth doing with C. With C alone, a track with a negative adjustment plays as loud as any other once the
wheel is in the dead band, because both reach the cap. Lowering the ceiling to the cap's level keeps the
adjustment's differences below the cap, and C keeps the boosts from passing it.

### The levels

The limit is a position on the volume bar. The bar is linear in decibels, so 5% of it is 3 dB:

| Limit | Level | `v` | Headphone register | From full volume |
|---|---|---|---|---|
| Off | 256 (216 on EU units) | 127 (108) | `0x7b` (`0x72`), a boosted track too | 0 dB |
| 95% | 243 | 121 | `0x79` | -2 dB |
| 90% | 230 | 115 | `0x76` | -5 dB |
| 85% | 217 | 108 | `0x72` | -9 dB, the EU ceiling |
| 80% | 204 | 102 | `0x6f` | -12 dB |
| 75% | 192 | 96 | `0x6c` | -15 dB |
| 70% | 179 | 89 | `0x69` | -18 dB |
| 65% | 166 | 83 | `0x66` | -21 dB |
| 60% | 153 | 76 | `0x63` | -24 dB |
| 55% | 140 | 70 | `0x60` | -27 dB |
| 50% | 128 | 64 | `0x5d` | -30 dB |

The register column is Apple's step 7 with no trim. On an EU unit the limits from 85% up still cap boosted tracks,
though the wheel already stops at 85%. A limit in percent bounds the iPod's output, not the sound level: that
depends on the headphones.

### Applying a change at once

Lowering the limit has to reach the codec while a song plays, with the wheel untouched. Apple's cache makes that
harder: step 7 writes nothing when the left input equals the cache, and step 2 nothing when the level and balance
are unchanged. The extension can store an impossible value, `0xffff`, in the cache half-word `0x1039052e` and call
`0xa9d30(audio, [audio + 0x2770], [audio + 0x2774], 1)`, which goes through the whole path with `force` set, so the
write passes the clamp (V, ticket 0208: the write comes 0.4 ms after Select's release). Raising the limit changes nothing until the wheel
moves, as ipod-enhanced does (R), so a raised limit never makes the music jump louder.

Which entry: `0xa9d30` is a wrapper with one caller, `0xa88b4`, the volume change a wheel turn on Now Playing makes
(V: the emulator's breakpoint on `0xa9d50` hits with `lr = 0xa9d3c` while the wheel turns). It calls `0xa9d50` with
the same arguments, then `0xe1fc4(audio)`, which 15 of Apple's audio operations call after they change the player's
state: it sets bit 1 of `audio + 0x2764`, clears `+0x276c` and refreshes `+0x2789` from the preferences (V for the
stores, I that it is Apple's "state changed" step). `0xa9d50` alone is what play start uses (`lr = 0xa9284`). The
extension calls `0xa9d30`, `apple_volume_set` in `sdk/apple.ld`, so that a limit change leaves the audio object as a
wheel step would; `0xa9d50` alone would set the gain the same way but skip that step.

## The EQ fix and Custom EQ

None of the analog places interact with the EQ's headroom. The EQ fix's pre-cut (up to 7.4 dB for R & B) and Custom
EQ's (up to about 12 dB) keep the samples below full scale; the limit sets the gain after the DAC. So the loudest
sound the headphones get is full scale at the capped gain, under every preset, and the limit needs no table of
presets. A preset with a pre-cut plays quieter at the limit than Flat by its pre-cut, because the pre-cut lowers
the samples; that is the limit working, and a listener who wants it louder raises the limit. The codec's own bass
and treble, applied before the DAC, can clip inside the codec (see 0048), but cannot raise the output above full
scale either (I).

D or E would interact: a digital cut and the EQ's pre-cut would add, and the EQ's clamp would still clip before
the cut. Another reason to leave the samples alone.

## How it is set

| Way | Needs | For and against |
|---|---|---|
| A Settings row that cycles values on Select | API 1.2, as Mono Audio | no new code in the core; after the lowest value comes Off, one press from the quietest to the loudest |
| **A row that opens a list of levels** | API 1.2 for the row's value, API 1.3 for the list | every level in view; choosing applies at once, so the listener hears it with music playing; Menu goes back |
| A slider screen, as Apple's later iPods and ipod-enhanced (R) | a new core API: Apple's Contrast `View` `0x27b4` and new script functions for the wheel, as ipod-enhanced builds them | the finest control and Apple's look; the most work; reusable by Custom EQ's bands and a crossfeed strength |
| "Set to the current volume" | a row action that reads `audio + 0x2770` | set by ear in one press; the dead band above Apple's ceiling makes the current level hard to read back; no way to see the value |

The list is the recommendation: it needs nothing new in the core and makes each level audible before leaving.
The row shows the value from `register_value`, so it shows no arrow (the core answers no `'BMap'`), as Settings
items with a value do. In the list, the chosen level's row is marked with U+221A, which Apple's font draws as the
check mark of Mac menus; it has no U+2713, which draws nothing (V, ticket 0208). A combination lock, as Apple's Video has (R), is left out:
anyone with a computer can delete the extension or its file.

## How it is stored

| Where | For and against |
|---|---|
| Apple's Preferences | no: 0xb3c bytes, written whole, so anything appended is dropped; its spare bytes on the 4G are not mapped; Reset All Settings rewrites it; and Apple saves it only after a play press (see [Settings items](settings-items.md)) |
| **The extension's own file** | as Mono Audio and Custom EQ do; untouched by Apple's Reset All Settings, so the extension clears it itself (ticket 0211); written when the setting changes |

A damaged file reads as Off in the other extensions. For a safety setting, a torn write should fall back to the
previous limit, not to Off, so this one should use ipod-enhanced's pattern (R): two files, `RainbOS\vollim0.set`
and `vollim1.set`, each 20 bytes of magic, a generation and its complement, the level and its complement. Start-up
takes the newest valid one; a save writes the other and never overwrites the only good copy; with neither valid the
limit is Off and `load.txt` says so. The list saves once when it closes, not at each row, so trying levels does not
spin the disk up each time. As in the core, nothing is written on FireWire or USB power: a change made on a charger
holds until the next restart.

Ticket 0208 left the limit through Reset All Settings, as ipod-enhanced and Pixo Plus do (R). The product owner
ruled that a reset clears it as it clears Apple's settings, and ticket 0211 hooks Apple's reset for it; see
[Reset All Settings](#reset-all-settings-ticket-0211).

## Extension or core

An extension. It is optional, has one setting, and the API it needs already exists (`add_setting`,
`register_value`, `open_list`, the file layer). It needs one hook site added to `apple.ld`, say
`site_codec_write = 0x16047c`, as Custom EQ added `site_eq_presets_made`. The core would own the site only when a
second feature wants the codec's register write; then an API like `add_audio` for register values would share it,
since one site takes one hook.

## Recommended design

1. Extension `volume-limit` in rainbos-extensions, loaded like Mono Audio.
2. At `site_codec_write`, `0x16047c`: when the register is the driver's `+0xa` or `+0xb` and the gain bits are
   `0x30` or more and above the limit's register, write the limit's register in their place. With the limit Off
   the handler returns at once.
3. At start-up and on each change: Apple's ceiling `+0xb48` becomes the smaller of Apple's value and the limit's
   level, and the interface's `+0x184c` the same. The interface object is the word at `0x1041f138`, and its `+0x18`
   the preferences object (V, ticket 0208). If a lowered limit is above Apple's EU ceiling, Apple's stays.
4. Lowering the limit with music playing goes through the cache and `0xa9d30` (above). Raising it waits for the wheel.
5. Settings > Volume Limit after EQ, showing Off or the percent; a list of Off and 95% to 50%; Select applies,
   Menu goes back and saves.
6. Two alternating files as above. `load.txt`: `volume-limit: Volume Limit after EQ, 70% (register 0x69)` or `Off`.
7. The dock's line out, mode 3, is untouched.

What it costs: the handler runs at each codec register write, a few a second when the wheel turns and none in
steady playback (I). No fast RAM, no audio stage, no change to any sample.

## Proving it in the emulator

The recording is taken at the I2S FIFO, before the codec, so it cannot show the analog gain: with C, every
recorded sample is stock's. The proof needs:

1. **A headphone-gain model in rainbow-emu.** Keep `R02` and `R03` from the I2C writes, honour the update bit and
   mute, and give the recording a second output with each sample scaled by the register's gain (1 dB steps, `0x79`
   at 0 dB), as 32-bit float. With it a test reads the level the headphones would get. The model is useful to every
   later test of volume, Sound Check or the codec's tone controls.
2. **testlib tracks with a volume adjustment**, the iTunesDB field `0xb69c0` copies, at +100% and -50%.
3. **The EU flag.** The emulator boots as an EU unit (216); a test should run with it as it is and, if rainbow-emu
   can, with it cleared, since most players are not EU.

Then the test, as the other extensions' tests:

- A 0 dBFS 1 kHz tone at full wheel, for Off and three limits: the modelled output is the table's level within
  0.5 dB; a +100% track at full wheel and at half wheel is no louder than the limit; a -50% track stays quieter.
- Lowering the limit while a song plays lowers the modelled output within one slot after the choice; raising it
  changes nothing until the wheel moves.
- The I2C log: no `R02` or `R03` gain above the limit's register in any run, including play start, pause, a track
  change and start-up with a high saved volume; with the limit Off the log equals stock's write for write.
- The recorded samples equal stock's under Flat, R & B and Custom, with and without the limit.
- The list's screens against ones checked by eye; the value on the Settings row; the files after a change, after a
  restart, with one file torn (the previous limit holds) and with both damaged (Off, logged).

## On the player

The emulator does not model the codec's analog side, a dock or real I2C timing. On the player:

- The headphone output's level, with a sound card's line input or an AC voltmeter, for a 0 dBFS tone at full
  wheel with Off and two limits: the differences should be the table's decibels.
- Whether a limit change while playing clicks (Apple sets zero cross on the right channel only).
- The dock's line out: unchanged by the limit, and whether docking changes the headphone path.
- The real EU flag of the owner's player, logged from `+0xb48` at start-up.
- The files and the limit over sleep, a reset (Menu and Select), Reset All Settings and USB power.

## Prior art compared

- **ipod-enhanced** (MIT, R) caps at `0x14fae0`'s entry, scaling both channels to the ceiling to keep the balance,
  and bypasses the left-only cache with its own copy of the function's tail. It sets `+0xb48` from its files in a
  hook on the preferences constructor (`0x8db08`), offers 0 to 256 on Contrast's slider and saves on Select. Its
  addresses agree with this note's for `0x14fae0`, `0x8db08`, `+0xb48`, `+0x184c`, `audio + 0x2770` and `0x799e8`
  (V); the object routes and the slider were not checked.
- **Pixo Plus** (MIT, R) ports it to the mini 2G and caps at the PGA write `0x146440` after Sound Check, through a
  word shared with its COP stages.
- **iPod5.5Firm** (GPL, notes only, R) removes the EU ceiling on the 5.5G by clearing its flag, and keeps Apple's
  own Volume Limit. It shows the same split as here: a ceiling chosen at start-up from one bit.

## Settled in the emulator (ticket 0208)

Ticket 0208 built the design as the `volume-limit` extension (rainbos-extensions), with the site `site_codec_write`
and `apple_volume_set` in `sdk/apple.ld`. To see the analog gain, rainbow-emu now models the WM8975's headphone gain
from `R02` and `R03` (the update bit's latch, mute below `0x30`, 1 dB steps from `0x79` at 0 dB, R15's reset to
0 dB) and writes a second recording of what the headphones get, each sample times its gain as 32-bit float, and a
log of every codec register write. testlib writes tracks with a volume adjustment (`--volume`) and full-scale tones
(`--full-scale`). The emulator runs below used the stock image and the RainbOS core on testlib disks of 1 kHz tones.

**The I2C data word.** 3.1.1 packs up to four bytes of a write into the word at I2C `+0x0c`, the first in the low
byte (`0x1609a4` to `0x1609c8`). rainbow-emu kept only the low byte, so the codec got the register and never the
value; it now takes all four. 0048's `vol-i2c.txt` already showed the packed words, such as `0x5804` for `R02 = 0x58`.

**The routes to Apple's objects (V).** The interface object is the word at `0x1041f138`, which `0xf4560` stores at
step 7,574,756 of a boot, before the parse driver starts (7,684,432) and so before the extensions load. Its `+0x18`
is the preferences object (`0x11f428ec`, as 0203 found), `+0x1c` the music manager and `+0x184c` the bar's copy of
the ceiling. The preferences object's `+4` is the audio object, whose `+0` is the preferences object again. The word
at `0x1041b4dc` also holds the manager, but only from step 9,007,167, after the extensions load. 0203's routes,
`0x70290()` then `+0x124` and `0x5d4e4(0x64a48(0x3300), 0x3300)` then `+0x18`, were not needed.

**When Apple first writes the headphone gain (V).** Not at start-up: the codec log of a boot shows the reset (R15)
and the other set-up writes at 23 ms, and the first `R02` and `R03` only when a song starts, `0x58` and `0x1d8` at
the first-boot level, 108. `0x14fae0` runs once early in boot (step 1,849,990, from `0x13408c`) with input `0x2f`,
but its cache makes it write nothing. The preferences constructor `0xb5408` sets the ceiling at step 7,382,590,
before the extensions load, and `0x8ccb8` copies it to `+0x184c` at step 17,182,995, after. So an extension that
lowers `+0xb48` in `rainbos_init` gets the bar's copy for free, and its hook caps the first write.

**The bar's scale (V).** With the ceiling poked to 128 and `+0x184c` left at 216, the wheel turned to the top drew a
full bar; with `+0x184c` then set to 128, the bar stayed full for 30 positions down and was about half full 60
positions further. The bar draws the wheel's request, capped at `+0x184c`, as a part of `+0x184c`, and the request
runs on to 256 whatever either holds. The extension sets `+0x184c` to the limit's level with the ceiling, so the bar
is full at the limit, as it is at 216 on an EU player.

**A lower limit reaches a playing song (V).** With a +100% track at the top of the wheel, Apple's level after the
ceiling, 179, still gives the driver 127, the same input as before, so without the spoiled cache nothing would be
written. With it, choosing 70% wrote `R02 = 0x69` and `R03 = 0x1e9` 100.4 ms after the press began, 0.4 ms after
Select's release, which the list chooses on. Choosing Off afterwards wrote nothing; the headphones stayed at `0x69`.

**The levels (V).** At the top of the wheel, a 0 dBFS tone reached the headphones at -1.01 dB RMS with Off, +2 dB
for `0x7b` less the sine's 3.01 dB; at 90%, 70% and 50%, -6.01, -19.01 and -31.01 dB, each exactly the table's
register. A +100% track passed Apple's ceiling without the limit (`0x72` at the first-boot level) and played at
`0x69` under 70% at the first-boot level and at the top; a -50% track played at `0x53`, half the limit's level, not
`0x5c`, half the top. As an EU player, Off and 90% played at Apple's `0x72` and 70% at `0x69`. Across a pause, a
play, the next track and a restart, no write passed the limit. With Off the codec
log of a play, a pause, a play and the next track equalled stock's write for write. While the wheel turns it need
not: on an HFS+ disk the Off run skipped stock's `0x5c` on the way up and wrote `0x5d`, because how many of the
wheel's steps reach the codec depends on timing, which any extension shifts; both ended at `0x7b`. The I2S output was
the same sample for sample with and without the limit at 50%, under Flat, R & B and Custom EQ.

**The files (V).** Choosing 70% wrote `RainbOS\vollim0.set`, generation 1; the next boot read 70% and its change to
50% went to `vollim1.set`, generation 2, leaving the first. A good `vollim0.set` with a torn `vollim1.set` (12 bytes)
read as 70%; two damaged files read as Off and `load.txt` said so.

## Reset All Settings (ticket 0211)

**Where 3.1.1 runs it (V).** Settings > Reset All Settings opens Apple's question, Cancel and Reset. Choosing Reset
runs bytecode that calls native `0xbec88` on the interface object (`0x1041f138`); breakpoints on the dispatcher's
two jumps into C, `0x951e0` and `0x95228`, logged it as the second native of the press, and a breakpoint on it hit
on Reset and not at boot, on Cancel or when choosing English at first boot. Its only reference in the image is the
native function table, at `0x1e012c`, so no native code calls it. It does, in order:

1. `0xbec1c(interface + 0x1c)`, the music manager, whose `+0` is the preferences object: `0xbe738(preferences)`
   calls `0x8d9b8(preferences + 8)`, which zeroes `0xb3c` bytes, `+8` to `+0xb44`, and writes the defaults, the
   first-boot volume 108 at `+0x10` and the balance 50 at `+0x14` among them; then it clears `+0xb08` and sets
   `+0xb44`. Then `0xe0d04`, `0xca3fc`, `0xe2e4c` on the manager and its callback at `+0x3c` (I: not traced
   further).
2. `0xd6f00(interface)`, which copies preferences into the interface, as it does once at boot.

Apple then shows its language list, as at first boot (V, screenshot). The ceiling at preferences `+0xb48` lies past
the cleared range, so Apple's reset leaves the extension's lowered ceiling (V: without the new hook, the top of the
wheel after a reset from 70% still wrote `0x69`).

**The site.** `site_reset_all_settings = 0xbec8c`, the native's `mov r4, r0` after its push, `r0` the interface
object. A hook there runs once per Reset, in the task that runs the menu's bytecode, where the list's own save
already writes files, and before Apple's defaults are written.

**What Volume Limit does there.** It sets the limit to Off, clears the cap, puts the ceiling and the bar's copy
(`+0x184c`) back to Apple's, and, when a limit was saved, writes Off to the file that does not hold the newest copy
and then to the other, so both hold Off. Measured in the emulator with `volume-limit/test_volume_limit.py`: after
70% and a Reset, Settings showed Off, `vollim1.set` held Off at generation 2 and `vollim0.set` Off at generation
3, and a 0 dBFS tone at the top of the wheel reached the headphones at `0x7b`, -1.01 dB RMS; booted again, the
limit read Off and the top was `0x7b` again. With Cancel in place of Reset, 70% held through a restart.

## Not settled

1. Where the trim comes from, and how 3.1.1 applies Sound Check. The cap covers both either way.
2. Which registers mode 3 writes, and whether the dock's line out is mode 3. The emulator never wrote them.
3. Everything [On the player](#on-the-player) lists: the emulator's codec model has no analog side, no zero cross and
   no dock.

## Method

Static work used capstone over the stock image from `~/ipod-research`, with 0048's `osos.py`. The emulator runs used
0048's probe (`research/0048-audio-path/probe`): `trace:0x7048c` and `trace:0x8ccb8` found the preferences object,
`poke` changed the ceiling, `turn` moved the wheel and `peek:0x1039052c` read the codec's cached inputs. The I2C
writes are decoded from 0048's `runs/vol-i2c.txt`. Scratch files were in `~/ipod-research/4g-mono/work/0203/` and
are deleted.

Ticket 0208 used rainbow-emu's codec log and headphone recording, its `examples/break_log.rs` (`--break` with
`--mem`, `--watch`, `peek`, `poke` and `shot`) for the object routes, the boot order and the bar, and a `peek` of
static RAM at 150 ms searched for words holding the objects' addresses. The extension's test,
`volume-limit/test_volume_limit.py` in rainbos-extensions, makes the measurements above. Scratch files were in
`~/ipod-research/4g-mono/work/0208/` and are deleted.

Ticket 0211 found the reset with `examples/break_log.rs`: `--break` on the native dispatcher's jumps, `0x951e0` and
`0x95228`, armed just before Reset was pressed, then `--break 0xbec88` and `0xbe738` armed from reset through a boot,
a Cancel and a Reset; capstone read the functions it calls and searched the image for references to them. Scratch
files were in `~/ipod-research/4g-mono/work/0211/` and are deleted.
