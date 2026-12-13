# Research: the RainbOS core's address map on the mini 2G

> **Findings only.** Measured from Apple's restore images with no player attached. Nothing in this file is a design
> decision; how the core is built for several models is ticket 0181's.

Ticket: 0176 (map 0170). Session 2026-12-13, read-only. It follows [the mini 2G's firmware layout](mini-2g-firmware-layout.md)
(ticket 0171).

Marks: **V** we checked it against the mini's image, as the column says. **R** reported by another project or by
Rockbox and not checked by us. **P** needs a player, or a run on the mini emulator that ticket 0180 builds.

Every address is an `osos` image offset, as in `sdk/apple.ld`, unless it is a RAM address (`0x10...`, `0x14...`) or
a fast-RAM address (`0x40...`). "3.1.1" is the 4G mono's `osos` in `Firmware-4.3.1.1`; "1.4.1" is the mini 2G's in
`Firmware-7.2.6.1`, both in `~/ipod-research/*/stock/`.

## Answer

Every address the core uses has a place in 1.4.1. Of 218 code addresses (the 14 hook sites, the 25 in-place fixes,
the 125 entries of `sdk/apple.ld`, 11 addresses `hooks.S` jumps to and 43 functions the fixes and the core's notes
rely on), all 218 were found by matching 3.1.1's instructions against 1.4.1's, and each found site holds the same
instruction as on 3.1.1 (V). The RAM, fast-RAM and image data the core names, the script IDs and the resource IDs
were found by the code that names them (V), apart from three places in fast RAM that need a run (P).

The two builds are one code base compiled twice. Each address the core uses sits between `0x480` bytes higher and
`0x186a0` bytes (100 KiB) lower on 1.4.1, but each function's instructions match 3.1.1's word for word once branch
targets and literal-pool offsets are masked. Of the 125 SDK entries, 124 hold the identical instruction and one, a
`b`, differs only in its target. The 25 in-place fixes find the same stock instructions apart from two `bl` targets
and seven literal words that hold addresses, so every fix carries over with only its addresses and expected bytes
changed.

What differs, and what the port must change beyond addresses:

- **Fast RAM moved.** 1.4.1 places Apple's EQ code 0x100 bytes lower (`0x40000334` and `0x400008cc` for 3.1.1's
  `0x40000434` and `0x400009cc`), the EQ block at `0x40001190` for `0x40000f54`, and two whole blocks 24 KiB
  higher, up to `0x4001deb0` (V, scatter table). The core's crash record at `0x40015200` lands inside a block Apple
  zero-fills on the mini, so it has to move; where to is P.
- **The chip has 128 KiB of fast RAM.** 1.4.1 loads code to `0x4001cca8 .. 0x4001deb0`, past the 96 KiB a PP5020
  has, so the mini is a PP5022 as Pixo Plus and Rockbox say (V from the image; settles 0171's open question).
- **Script IDs shift.** 1.4.1's script program has 521 functions and 70 globals against 617 and 75. The core's
  globals move by `-0xf4` (`G[0x99d]` is `G[0x8a9]`) and its functions by `-0x94` (`0x74a` is `0x6b6`). The screen
  controller's native members shift by `-2` (V, from the bytecode).
- **Resource IDs do not.** Every `Str`, `View` and `Menu` ID and every Settings value ID the core and SDK name is the
  same on the mini (V).
- **The crash screen's display differs.** Apple's LCD driver is the same code on both, with a serial path the mini
  uses (V for the code); Rockbox drives the mini's 138 x 110 panel through it (R). The crash screen needs a mini
  drawing path.
- **Now Playing has no album line.** 1.4.1's Now Playing view holds title (`0x3320`) and artist (`0x3321`) and no
  `0x3322` (V). Nothing in the core uses it; extensions that draw near it do.

The 0175 checks all come out the same as on 3.1.1: the two shuffle bugs, the WAV decoder's early stop and the four
audiobook limits are the same instructions; the hidden shuffle mode `+0x93` has the same two readers and no writer;
the hold of Menu is bound by script 1972, 1.4.1's 2120; and the podcast show notes screen exists with the same
string IDs (V for all, by the code; how each sounds or shows on a mini is P).

Prior art covered 60 of the 218 code addresses exactly (Pixo Plus names them) and 13 more within 16 bytes; the
research repo's mini spec covered none, since its offsets are strings. The other 145, and every data address but
two, are new work, done here with Capstone and masked instruction matching; no Ghidra was installed.

Porting the core to the mini is mostly mechanical: about 200 numbers change, all listed below. The new work is the
crash screen's display path, a home for the crash record in fast RAM, and a mini emulator to test on. See
[Cost of porting the core](#cost-of-porting-the-core).

## Method

1. Read `osos` from each binary (3.1.1 at file offset `0x4600`, `0x356f14` bytes; 1.4.1 at `0x4600`, `0x33ec40`
   bytes). Nothing was extracted into a repository.
2. Mask each instruction word: a `b` or `bl` keeps its opcode and loses its offset; a `ldr` or `str` from `pc`, and an
   `add` or `sub` from `pc`, keep everything but the 12-bit offset. Index every run of 6 masked words in both images.
3. For each 3.1.1 address, take the runs of 6 within 96 words that occur once in 3.1.1 and at most three times in
   1.4.1, weight each by distance, and vote for the offset between the images. The winning offset gives the 1.4.1
   address.
4. Check each answer: the instruction at the address, exact and masked, and the 25 words around it. Where fewer
   than 20 of 25 matched, Capstone's disassembly of both sides showed every difference lies in a neighbouring
   function or a literal pool, and in no case in the matched function. For the fixes, every word of the replaced
   range was compared. For ten functions the fixes depend on, the whole body was compared to its return: all match
   once branch targets and literals are masked.
5. Find RAM and fast-RAM addresses through the code: every `ldr` in 3.1.1 whose literal names the address or a base
   within 0x40 bytes was mapped to 1.4.1, and the literal there read. Each answer below is the vote of all such
   loads, which agreed.
6. Find vtables by mapping the functions their words point at and searching 1.4.1 for a table pointing at the
   mapped functions.
7. Read the resource container and script program: 3.1.1's at `0x1a5078`, 1.4.1's at `0x1922c0`, by the layout
   `research/0142-lyrics/scripts.py` reads. Align the two programs' functions by header and bytecode, then read the
   global IDs off the operands the aligned functions differ in.
8. Compare with Pixo Plus: every address in its sources, headers and scripts (1,454 values).

As a cross-check, a `bl` inside a matched function lands where the target's own match says: `apple_gc_done`'s tail
call to `apple_free`, `0xd9a50` to `0xd253c`; the Album Mix sites' calls to `0xcd648` and `0x76574`, to `0xc66cc`
and `0x72b8c`; the global lookup's call to `apple_store_ref`, `0xe7658` to `0xdfbf0` (V).

## The table

Columns: the entry, its 3.1.1 address, its 1.4.1 address, how it was found, what was checked, and the mark.
"Match" is the masked matching above. "Pixo Plus names it" means a Pixo Plus source names that exact 1.4.1
address; "near" lists the Pixo Plus addresses within 16 bytes. "Around" is how many of the 25 words centred on the
address are identical.

### The core's hook sites (`build.py` `HOOKS`)

| Entry | 3.1.1 | 1.4.1 | Found by | Check | Mark |
| --- | --- | --- | --- | --- | --- |
| hook_boot | `0xd31b8` | `0xcc018` | match | same instruction, 24/25 around | V |
| hook_import | `0xb7420` | `0xb0f44` | match | same instruction, 25/25 around | V |
| hook_event | `0x7cdec` | `0x78f8c` | match | same instruction, 24/25 around | V |
| hook_lookup | `0x94b7c` | `0x8fc08` | match | same instruction, 18/25 around | V |
| hook_resource | `0x755d8` | `0x71c54` | match | same instruction, 25/25 around | V |
| hook_eq_precut | `0x1059bc` | `0xfc8d0` | match | same instruction, 25/25 around | V |
| hook_artists_recount | `0xe049c` | `0xd8b30` | match, Pixo Plus near 0xd8b2c | same instruction, 25/25 around | V |
| hook_about_version | `0x766c4` | `0x72c80` | match, Pixo Plus names it | same instruction, 23/25 around | V |
| hook_dsp_out | `0x115c1c` | `0x10cb18` | match | same instruction, 25/25 around | V |
| hook_unmount | `0xbb804` | `0xb4fb0` | match | same instruction, 25/25 around | V |
| hook_hold | `0xb1cd4` | `0xaba60` | match | same instruction, 25/25 around | V |
| crash_undef | `0x4` | `0x4` | match | same instruction, 14/14 around | V |
| crash_prefetch | `0xc` | `0xc` | match | same instruction, 16/16 around | V |
| crash_data | `0x10` | `0x10` | match | same instruction, 17/17 around | V |

The crash vectors hold the same `b` words on both, so Apple's handlers sit at the same offsets (`0x1a4`, `0x1bc`,
`0x1d4`) (V).

### The in-place fixes (`SHUFFLE_FIXES`, `WAV_FIXES`, `AUDIOBOOK_FIXES`, `NOW_PLAYING_FIXES`, fast EQ)

| Entry | 3.1.1 | 1.4.1 | Found by | Check | Mark |
| --- | --- | --- | --- | --- | --- |
| shuffle bug 3: album shuffle inner loop | `0x4b884` | `0x4a360` | match, Pixo Plus near 0x4a354 | 13 of 14 words identical, 14 with branch targets and literals masked | V |
| shuffle bug 2: random index | `0xa6e34` | `0xa124c` | match | 6 of 7 words identical, 7 with branch targets and literals masked | V |
| WAV fix: bytes-left add | `0x4f09c` | `0x4d660` | match | 1 of 1 words identical, 1 with branch targets and literals masked | V |
| audiobook: mdhd version branch | `0x135774` | `0x12c6ec` | match | 1 of 1 words identical, 1 with branch targets and literals masked | V |
| audiobook: seek conversion 1a | `0x351bdc` | `0x3398e8` | match | 1 of 1 words identical, 1 with branch targets and literals masked | V |
| audiobook: seek conversion 1b | `0x351be8` | `0x3398f4` | match | 2 of 2 words identical, 2 with branch targets and literals masked | V |
| audiobook: seek conversion 2a | `0x3514bc` | `0x3391c8` | match | 1 of 1 words identical, 1 with branch targets and literals masked | V |
| audiobook: seek conversion 2b | `0x3514c4` | `0x3391d0` | match | 2 of 2 words identical, 2 with branch targets and literals masked | V |
| audiobook: chapter ms | `0x1156ec` | `0x10c5e8` | match | 2 of 2 words identical, 2 with branch targets and literals masked | V |
| audiobook: chapter store 0 | `0x115678` | `0x10c574` | match | 1 of 1 words identical, 1 with branch targets and literals masked | V |
| audiobook: chapter cap cmp | `0x1156cc` | `0x10c5c8` | match | 1 of 1 words identical, 1 with branch targets and literals masked | V |
| audiobook: chapter cap rsbgt | `0x1156d8` | `0x10c5d4` | match | 1 of 1 words identical, 1 with branch targets and literals masked | V |
| audiobook: chapter store | `0x115714` | `0x10c610` | match | 2 of 2 words identical, 2 with branch targets and literals masked | V |
| audiobook: chapter copy loop | `0x105ac8` | `0xfc9dc` | match | 1 of 1 words identical, 1 with branch targets and literals masked | V |
| audiobook: track copy cap | `0x131f38` | `0x128eb0` | match | 1 of 1 words identical, 1 with branch targets and literals masked | V |
| audiobook: track table literal | `0x131f5c` | `0x128ed4` | match | 0 of 1 words identical, 0 with branch targets and literals masked | V |
| audiobook: player cap | `0xdc808` | `0xd5084` | match | 2 of 2 words identical, 2 with branch targets and literals masked | V |
| audiobook: player table literal | `0xdc840` | `0xd50bc` | match | 0 of 1 words identical, 0 with branch targets and literals masked | V |
| audiobook: cached read | `0x57b98` | `0x558d4` | match | 1 of 1 words identical, 1 with branch targets and literals masked | V |
| Now Playing: entry to position | `0x7205c` | `0x6ec8c` | match, Pixo Plus names it | 1 of 1 words identical, 1 with branch targets and literals masked | V |
| Now Playing: ID to entry | `0x65394` | `0x62d48` | match | 1 of 1 words identical, 1 with branch targets and literals masked | V |
| Now Playing: build order | `0x3a768` | `0x3a404` | match | 1 of 1 words identical, 1 with branch targets and literals masked | V |
| fast EQ: veneer literal | `0x208f4` | `0x20c74` | match | the veneer ldr pc, [pc, #-4] at 0x20c70 whose literal is 0x400008cc, the only literal naming the mini's EQ entry | V |
| fast EQ: IRAM block A source | `0x33c348` | `0x323ca8` | match | 104 of 106 words identical, 104 with branch targets and literals masked | V |
| fast EQ: IRAM block B source | `0x33c8e0` | `0x324240` | match | 54 of 56 words identical, 54 with branch targets and literals masked | V |

Notes:

- The one word that differs in each shuffle fix is a `bl` (to the random index `0xa1240` and to the seed read
  `0x8efa8`), which the build encodes per site anyway.
- The two audiobook literal words hold 1.4.1's own tables: `0x1451453c` for the track's chapter table (3.1.1's
  `0x14514ee0`) and `0x103c9968` for the player's (3.1.1's `0x103c99c8`). The fix replaces them with the core's
  tables, so only the stock bytes it expects change.
- The AAC seek code the fixes at `0x3398e8` and `0x3391c8` change is copied to fast RAM at boot, as on 3.1.1. The
  patch writes the image, so the fast-RAM address does not enter the build.
- The fast EQ's two blocks are 104 of 106 and 54 of 56 words identical; the other words are literal-pool entries
  holding fast-RAM addresses, which the blocks the core writes replace. The blocks run at `0x40000334` and
  `0x400008cc` on the mini (see fast RAM below).

### The SDK symbol file (`sdk/apple.ld`)

| Entry | 3.1.1 | 1.4.1 | Found by | Check | Mark |
| --- | --- | --- | --- | --- | --- |
| apple_current_volume | `0xa2b60` | `0x9d37c` | match, Pixo Plus names it | same instruction, 25/25 around | V |
| apple_open | `0xa33d4` | `0x9da78` | match, Pixo Plus names it | same instruction, 25/25 around | V |
| apple_read | `0xa34a8` | `0x9db0c` | match | same instruction, 18/25 around | V |
| apple_write | `0xa38e4` | `0x9df00` | match | same instruction, 25/25 around | V |
| apple_close | `0xa2188` | `0x9cc68` | match | same instruction, 25/25 around | V |
| apple_opendir | `0xa3790` | `0x9ddac` | match | same instruction, 24/25 around | V |
| apple_readdir | `0xa2970` | `0x9d18c` | match | same instruction, 24/25 around | V |
| apple_closedir | `0xa2a90` | `0x9d2ac` | match | same instruction, 24/25 around | V |
| apple_resource | `0x72a88` | `0x6f6a0` | match, Pixo Plus names it | same instruction, 25/25 around | V |
| apple_alloc | `0xd97b8` | `0xd2354` | match | same instruction, 24/25 around | V |
| apple_free | `0xd9a50` | `0xd253c` | match | same instruction, 24/25 around | V |
| apple_new_function | `0x12e894` | `0x12580c` | match | same instruction, 25/25 around | V |
| apple_store_ref | `0xe7658` | `0xdfbf0` | match | same instruction, 22/25 around | V |
| apple_find_global | `0x94bd0` | `0x8fc5c` | match | same instruction, 13/25 around | V |
| apple_call | `0x12e068` | `0x124fe0` | match | same instruction, 22/25 around | V |
| apple_title_save | `0x1ba10` | `0x1bde4` | match | same instruction, 25/25 around | V |
| apple_title | `0x1b848` | `0x1bc1c` | match | same instruction, 25/25 around | V |
| apple_clear_key | `0x1b9e0` | `0x1bdb4` | match | same instruction, 25/25 around | V |
| apple_on_key | `0x1b964` | `0x1bd38` | match | same instruction, 25/25 around | V |
| apple_on_enter | `0x1b924` | `0x1bcf8` | match | same instruction, 25/25 around | V |
| apple_on_return | `0x1ba9c` | `0x1be70` | match | same instruction, 25/25 around | V |
| apple_list_header | `0x1bad8` | `0x1beac` | match | same instruction, 25/25 around | V |
| apple_artists_count | `0xe0498` | `0xd8b2c` | match, Pixo Plus names it | same instruction, 25/25 around | V |
| apple_browse_mode | `0xe2dac` | `0xdb440` | match, Pixo Plus names it | same instruction, 25/25 around | V |
| apple_read_string_element | `0xb8880` | `0xb2114` | match | same instruction, 25/25 around | V |
| apple_pool_text | `0x76c90` | `0x731c0` | match, Pixo Plus names it | same instruction, 25/25 around | V |
| apple_hold_pools | `0x98b48` | `0x93a78` | match, Pixo Plus names it | same instruction, 25/25 around | V |
| apple_release_pools | `0xdfa74` | `0xd8170` | match, Pixo Plus names it | same instruction, 25/25 around | V |
| apple_browse_list | `0x6bdac` | `0x693d0` | match, Pixo Plus names it | same instruction, 25/25 around | V |
| apple_browse_node | `0x6e4ac` | `0x6b6c0` | match, Pixo Plus names it | same instruction, 25/25 around | V |
| apple_browse_keep | `0x4e028` | `0x4c5ec` | match, Pixo Plus names it | same instruction, 25/25 around | V |
| apple_record_artist | `0x78604` | `0x74b28` | match, Pixo Plus names it | same instruction, 25/25 around | V |
| site_about_version_counted | `0x766d4` | `0x72c90` | match, Pixo Plus near 0x72c80, 0x72c88 | same instruction, 23/25 around | V |
| site_parse_start | `0xd31b4` | `0xcc014` | match | same instruction, 24/25 around | V |
| site_import_skip | `0xb6ec4` | `0xb0a20` | match, Pixo Plus names it | same instruction, 25/25 around | V |
| site_artist_row_name | `0x6e60c` | `0x6b820` | match | same instruction, 25/25 around | V |
| site_artist_count | `0x71598` | `0x6e470` | match | same instruction, 24/25 around | V |
| site_artist_choose | `0xc55b0` | `0xbeaa0` | match | same instruction, 25/25 around | V |
| site_keep_artist | `0x4e0c8` | `0x4c68c` | match | same instruction, 25/25 around | V |
| site_shuffle_albums | `0xd0b30` | `0xc99e0` | match | same instruction, 25/25 around | V |
| site_eq_presets_made | `0x98134` | `0x93140` | match | same instruction, 25/25 around | V |
| apple_eq_preset_add | `0xbaa5c` | `0xb4208` | match | same instruction, 24/25 around | V |
| apple_eq_preset_find | `0x64504` | `0x61eb8` | match | same instruction, 25/25 around | V |
| apple_eq_preset_choose | `0xc5cf0` | `0xbf1e0` | match | same instruction, 25/25 around | V |
| apple_list_row | `0x1b758` | `0x1bb2c` | match | same instruction, 25/25 around | V |
| apple_view_find | `0x5d4e4` | `0x5b224` | match, Pixo Plus names it | same instruction, 25/25 around | V |
| apple_list_select | `0xc60ac` | `0xbf59c` | match | same instruction, 25/25 around | V |
| site_list_wheel | `0x86700` | `0x824f0` | match, Pixo Plus names it | same instruction, 25/25 around | V |
| apple_list_event | `0x8150c` | `0x7d4c8` | match | same instruction, 25/25 around | V |
| apple_list_draw | `0x5cdc4` | `0x5ab04` | match | same instruction, 25/25 around | V |
| apple_list_to_top | `0xab52c` | `0xa5804` | match, Pixo Plus names it | same instruction, 25/25 around | V |
| apple_view_invalidate | `0x9107c` | `0x8c2dc` | match, Pixo Plus names it | same instruction, 25/25 around | V |
| apple_view_shown | `0xe3ddc` | `0xdc470` | match, Pixo Plus names it | same instruction, 25/25 around | V |
| apple_wheel_click | `0x625f4` | `0x6019c` | match, Pixo Plus names it | same but a branch target or literal, 22/25 around | V |
| apple_ms | `0x6c218` | `0x69604` | match, Pixo Plus names it | same instruction, 22/25 around | V |
| apple_timer_init | `0x8bddc` | `0x87184` | match, Pixo Plus names it | same instruction, 25/25 around | V |
| apple_timer_period | `0xcdd84` | `0xc6db4` | match, Pixo Plus names it | same instruction, 25/25 around | V |
| apple_timer_start | `0xd2bd0` | `0xcba30` | match, Pixo Plus names it | same instruction, 23/25 around | V |
| apple_timer_stop | `0xd3aa0` | `0xcc7f4` | match, Pixo Plus names it | same instruction, 15/25 around | V |
| apple_gc_clip | `0xc9c2c` | `0xc2df4` | match | same instruction, 14/25 around | V |
| apple_gc_new | `0xf745c` | `0xeef50` | match, Pixo Plus names it | same instruction, 25/25 around | V |
| apple_gc_view | `0x66efc` | `0x64848` | match, Pixo Plus names it | same instruction, 25/25 around | V |
| apple_gc_colour | `0xcac3c` | `0xc3da4` | match, Pixo Plus names it | same instruction, 25/25 around | V |
| apple_gc_fill | `0xa4a38` | `0x9f054` | match, Pixo Plus names it | same instruction, 25/25 around | V |
| apple_gc_done | `0x102318` | `0xf98a4` | match, Pixo Plus names it | same instruction, 18/25 around | V |
| apple_seek | `0xa3588` | `0x9dbec` | match | same instruction, 24/25 around | V |
| apple_copybits | `0xd6f6c` | `0xcfc44` | match | same instruction, 25/25 around | V |
| site_np_string | `0x7492c` | `0x70fa8` | match, Pixo Plus names it | same instruction, 23/25 around | V |
| site_view_draw | `0x5cd58` | `0x5aa98` | match | same instruction, 24/25 around | V |
| site_text_drawn | `0x5bac0` | `0x59800` | match | same instruction, 25/25 around | V |
| site_event | `0x7cdf0` | `0x78f90` | match | same instruction, 24/25 around | V |
| apple_ring_empty | `0x12c970` | `0x1238d0` | match, Pixo Plus names it | same instruction, 25/25 around | V |
| apple_engine_wait | `0x129614` | `0x120574` | match | same instruction, 25/25 around | V |
| apple_ring_count | `0x12354c` | `0x11a4ac` | match | same instruction, 25/25 around | V |
| apple_request_position | `0xdc944` | `0xd51c0` | match, Pixo Plus names it | same instruction, 25/25 around | V |
| site_gl_request | `0x89d80` | `0x85330` | match, Pixo Plus names it | same instruction, 25/25 around | V |
| site_gl_tick | `0x81050` | `0x7d0c0` | match, Pixo Plus near 0x7d0c4 | same instruction, 25/25 around | V |
| site_gl_prefs_save | `0xa79e8` | `0xa1cc0` | match | same instruction, 25/25 around | V |
| site_gl_eof_drain | `0x116eac` | `0x10dda8` | match, Pixo Plus near 0x10dda4 | same instruction, 25/25 around | V |
| site_gl_tx_mode | `0x123f9c` | `0x11aefc` | match, Pixo Plus near 0x11aef8 | same instruction, 25/25 around | V |
| site_gl_command | `0x116774` | `0x10d670` | match, Pixo Plus near 0x10d674 | same instruction, 24/25 around | V |
| site_gl_play_stop | `0x116e30` | `0x10dd2c` | match | same instruction, 25/25 around | V |
| site_gl_output_mode | `0x116000` | `0x10cefc` | match, Pixo Plus near 0x10cf04 | same instruction, 25/25 around | V |
| site_gl_ring_setup | `0x14ceec` | `0x143d04` | match, Pixo Plus near 0x143d08, 0x143d0c | same instruction, 25/25 around | V |
| site_gl_track_start | `0x116480` | `0x10d37c` | match, Pixo Plus near 0x10d380, 0x10d388 | same instruction, 25/25 around | V |
| site_gl_track_started | `0x11648c` | `0x10d388` | match, Pixo Plus names it | same instruction, 25/25 around | V |
| site_gl_other_decoder | `0x115f60` | `0x10ce5c` | match, Pixo Plus near 0x10ce54, 0x10ce6c | same instruction, 25/25 around | V |
| site_gl_wav_short | `0x4f0d0` | `0x4d694` | match | same instruction, 25/25 around | V |
| site_gl_worker_dsp | `0x15a8c4` | `0x15135c` | match, Pixo Plus near 0x151364 | same instruction, 25/25 around | V |
| site_gl_worker_bytes | `0x15a8cc` | `0x151364` | match, Pixo Plus names it | same instruction, 25/25 around | V |
| site_gl_mp3_open | `0xdb594` | `0xd3e10` | match, Pixo Plus names it | same instruction, 25/25 around | V |
| site_gl_aac_open | `0xdbe78` | `0xd46f4` | match | same instruction, 25/25 around | V |
| site_gl_import | `0xb693c` | `0xb0498` | match | same instruction, 25/25 around | V |
| site_import_tracks | `0xb6748` | `0xb02a4` | match | same instruction, 25/25 around | V |
| site_import_kind | `0xb6c14` | `0xb0770` | match | same instruction, 25/25 around | V |
| apple_browse_nth | `0x6e400` | `0x6b614` | match, Pixo Plus names it | same instruction, 24/25 around | V |
| apple_file_tell | `0x39d90` | `0x39a2c` | match | same instruction, 25/25 around | V |
| apple_text_width | `0xd82a4` | `0xd0f4c` | match | same instruction, 25/25 around | V |
| site_append | `0x47ea4` | `0x46fac` | match, Pixo Plus names it | same instruction, 25/25 around | V |
| apple_hold_add | `0xb1cd4` | `0xaba60` | match | same instruction, 25/25 around | V |
| apple_append | `0x47ea4` | `0x46fac` | match, Pixo Plus names it | same instruction, 25/25 around | V |
| apple_add_row | `0x472f0` | `0x463f8` | match, Pixo Plus names it | same instruction, 25/25 around | V |
| apple_add_all | `0x48878` | `0x47980` | match, Pixo Plus names it | same instruction, 25/25 around | V |
| apple_count_all | `0x4de7c` | `0x4c440` | match, Pixo Plus names it | same instruction, 25/25 around | V |
| apple_play_order | `0x79418` | `0x7593c` | match, Pixo Plus names it | same instruction, 24/25 around | V |
| apple_remove | `0x515e0` | `0x4f610` | match, Pixo Plus names it | same instruction, 25/25 around | V |
| apple_list_build_order | `0x3a768` | `0x3a404` | match | same instruction, 25/25 around | V |
| apple_list_resolve_order | `0x9afbc` | `0x95ebc` | match | same instruction, 24/25 around | V |
| apple_list_valid | `0xaa4f4` | `0xa47cc` | match, Pixo Plus names it | same instruction, 25/25 around | V |
| apple_list_free_cache | `0x53a4c` | `0x51788` | match | same instruction, 25/25 around | V |
| site_marquee_stepped | `0xc4370` | `0xbd860` | match | same instruction, 25/25 around | V |
| site_marquee_pause | `0xd2ad4` | `0xcb934` | match, Pixo Plus near 0xcb938 | same instruction, 25/25 around | V |
| apple_chapter_count | `0x3d67c` | `0x3d124` | match, Pixo Plus names it | same instruction, 25/25 around | V |
| apple_chapter_start | `0x3d638` | `0x3d0e0` | match, Pixo Plus names it | same instruction, 25/25 around | V |
| apple_chapter_name | `0x3d198` | `0x3cc40` | match, Pixo Plus names it | same instruction, 25/25 around | V |
| apple_play_row | `0xa781c` | `0xa1af4` | match | same instruction, 13/25 around | V |
| apple_play_seek | `0xa9c14` | `0xa3eec` | match, Pixo Plus names it | same instruction, 25/25 around | V |
| site_np_counter | `0x74f0c` | `0x71588` | match | same instruction, 25/25 around | V |
| site_np_elapsed | `0x74e74` | `0x714f0` | match | same instruction, 25/25 around | V |
| apple_audio_chapters | `0xa80ac` | `0xa2384` | match | same instruction, 25/25 around | V |
| apple_audio_chapter | `0xa81a8` | `0xa2480` | match | same instruction, 25/25 around | V |
| site_notes_title | `0x72400` | `0x6f030` | match | same instruction, 24/25 around | V |
| site_notes_length | `0x722b0` | `0x6eee0` | match | same instruction, 25/25 around | V |
| site_notes_text | `0x72358` | `0x6ef88` | match | same instruction, 25/25 around | V |
| site_music_tick | `0xd1c58` | `0xcaafc` | match | same instruction, 23/25 around | V |

`apple_wheel_click` is a `b` to Apple's click routine on both; only the branch target differs.

### Addresses `hooks.S` jumps to

| Entry | 3.1.1 | 1.4.1 | Found by | Check | Mark |
| --- | --- | --- | --- | --- | --- |
| hook_hold return | `0xb1cd8` | `0xaba64` | match | same instruction, 25/25 around | V |
| ab_mdhd_version: refusal | `0x1357e0` | `0x12c758` | match | same instruction, 25/25 around | V |
| ab_mdhd_version: parser read | `0x141be0` | `0x138b58` | match | same instruction, 25/25 around | V |
| ab_mdhd_version: short read fail | `0x1357e4` | `0x12c75c` | match | same instruction, 25/25 around | V |
| ab_mdhd_version: parser loop | `0x135848` | `0x12c7c0` | match | same instruction, 25/25 around | V |
| ab_chapter_ms: 64-bit divide | `0x13f08` | `0x14388` | match | same instruction, 25/25 around | V |
| ab_cache_read: disk path | `0x57bc0` | `0x558fc` | match | same instruction, 25/25 around | V |
| ab_cache_read: -7 path | `0x57c94` | `0x559d0` | match | same instruction, 25/25 around | V |
| ab_cache_read: cache copy | `0x57ba8` | `0x558e4` | match | same instruction, 25/25 around | V |
| np_build_order_stock return | `0x3a76c` | `0x3a408` | match | same instruction, 25/25 around | V |
| MP4 parser mdhd case | `0x13576c` | `0x12c6e4` | match | same instruction, 25/25 around | V |

### Functions the fixes, the hooks and the core's notes rely on

| Entry | 3.1.1 | 1.4.1 | Found by | Check | Mark |
| --- | --- | --- | --- | --- | --- |
| random index (shuffle) | `0xa6e28` | `0xa1240` | match | same instruction, 13/25 around | V |
| timer seed read | `0x93f1c` | `0x8efa8` | match | same but a branch target or literal, 24/25 around | V |
| album shuffle | `0x4b5cc` | `0x4a0a8` | match | same instruction, 24/25 around | V |
| start shuffled play list | `0xd0abc` | `0xc996c` | match, Pixo Plus names it | same instruction, 25/25 around | V |
| WAV decoder | `0x4f05c` | `0x4d620` | match | same instruction, 24/25 around | V |
| MP4 chapter reader | `0x11561c` | `0x10c518` | match | same instruction, 25/25 around | V |
| chapter copy for 0x131f20 | `0x105aa8` | `0xfc9bc` | match | same instruction, 25/25 around | V |
| track chapter copy | `0x131f20` | `0x128e98` | match | same instruction, 19/25 around | V |
| player chapter getter | `0xdc76c` | `0xd4fe8` | match | same instruction, 25/25 around | V |
| cached file read | `0x57adc` | `0x55818` | match | same instruction, 25/25 around | V |
| EQ loader (COP) | `0x105884` | `0xfc798` | match | same instruction, 25/25 around | V |
| DSP chain | `0x115b68` | `0x10ca64` | match | same instruction, 22/25 around | V |
| EQ veneer | `0x208f0` | `0x20c70` | match | the veneer ldr pc, [pc, #-4] whose literal 0x400008cc is the mini's fast-RAM EQ entry | V |
| resource lookup | `0x75584` | `0x71c00` | match, Pixo Plus names it | same instruction, 25/25 around | V |
| global lookup | `0x949d0` | `0x8fa5c` | match | same instruction, 24/25 around | V |
| native member lookup | `0x94978` | `0x8fa04` | match | same instruction, 22/25 around | V |
| disk-mode unmount | `0xbb7fc` | `0xb4fa8` | match | same instruction, 25/25 around | V |
| Artists count | `0xe0498` | `0xd8b2c` | match, Pixo Plus names it | same instruction, 25/25 around | V |
| About version | `0x7669c` | `0x72c58` | match, Pixo Plus names it | same instruction, 23/25 around | V |
| version formatter | `0x128b4c` | `0x11faac` | match | same instruction, 25/25 around | V |
| event loop | `0x7cdc4` | `0x78f64` | match | same instruction, 24/25 around | V |
| parse driver | `0xd31b4` | `0xcc014` | match | same instruction, 24/25 around | V |
| read-ahead cache setup | `0x49d40` | `0x4882c` | match | same instruction, 25/25 around | V |
| disk power switch | `0x10ef6c` | `0x105e58` | match | same instruction, 25/25 around | V |
| wheel interrupt | `0x149638` | `0x140410` | match | same instruction, 25/25 around | V |
| wheel command send | `0x1556c4` | `0x14c188` | match | same instruction, 25/25 around | V |
| cache flush | `0x6696c` | `0x642b8` | match | same instruction, 25/25 around | V |
| ID check in lookup | `0x12f410` | `0x126388` | match | same instruction, 25/25 around | V |
| track importer | `0xb6748` | `0xb02a4` | match | same instruction, 25/25 around | V |
| list wheel handler | `0x86670` | `0x82460` | match | same instruction, 25/25 around | V |
| browse rows method (stock), vtable word 0x48ffc | `0x6f290` | `0x6c350` | match, Pixo Plus names it | same instruction, 13/25 around | V |
| marquee step | `0xc42e8` | `0xbd7d8` | match | same instruction, 25/25 around | V |
| marquee pause | `0xd2a78` | `0xcb8d8` | match | same instruction, 25/25 around | V |
| show notes provider | `0x750fc` | `0x71778` | match | same instruction, 24/25 around | V |
| string object text | `0xc3504` | `0xbca14` | match | same instruction, 24/25 around | V |
| browse music tick | `0xd1c3c` | `0xcaae0` | match, Pixo Plus names it | same instruction, 23/25 around | V |
| library preset step | `0x980bc` | `0x930c8` | match | same instruction, 25/25 around | V |
| EOF drain | `0x116e94` | `0x10dd90` | match, Pixo Plus names it | same instruction, 25/25 around | V |
| play stop | `0x116e0c` | `0x10dd08` | match | same instruction, 25/25 around | V |
| ring setup caller | `0x14ce68` | `0x143c80` | match | same instruction, 25/25 around | V |
| ring setup | `0x14dcd4` | `0x144aec` | match, Pixo Plus names it | same instruction, 25/25 around | V |
| output mode | `0x113090` | `0x109f8c` | match, Pixo Plus names it | same instruction, 25/25 around | V |
| prefs save | `0xa79d8` | `0xa1cb0` | match | same instruction, 25/25 around | V |

`list.c`'s `BROWSE_ROWS_STOCK`, `0x48ffc`, is not an address: it is the browse vtable's word, an offset from the
vtable, which points at `0x6f290` on 3.1.1. On 1.4.1 the word holds `0x46038` and points at `0x6c350`, the function
Pixo Plus hooks as `MusicUI::get_indexed_property` (V).

### RAM, fast RAM and image data

| Entry | Used by | 3.1.1 | 1.4.1 | Found by | Mark |
| --- | --- | --- | --- | --- | --- |
| Heap control: free bytes | `core.c` `HEAP_FREE` | `0x103ca088` | `0x103ca028` | 11 loads agree | V |
| Heap: used, allocations, regions | `HEAP_USED` and the next two | `0x103ca08c`, `0x103ca090`, `0x103ca094` | `0x103ca02c`, `0x103ca030`, `0x103ca034` | 11 loads agree | V |
| Heap region table | `REGION_TABLE` | `0x103cdca0` | `0x103cdc40` | 21 loads agree | V |
| Heap free-list head | `FREE_HEAD` | `0x103cdcb8` | `0x103cdc58` | 22 loads agree | V |
| Click wheel's held buttons | `core.c`, `list.c` `BUTTONS` | `0x10419c6c` | `0x10419784` | 35 loads agree; the wheel interrupt's base `0x10419c50` is `0x10419768` | V |
| ATA device object pointer | `ATA_DEVICE` | `0x1041fb90` | `0x1041f204` | 16 loads agree, one other | V |
| Script global scope | `GLOBAL_SCOPE`, `list.c` `SCOPE` | `0x1041bab4` | `0x1041b13c` | 9 loads agree | V |
| Random index state (the shuffle fix's `r4`) | `SHUFFLE_FIXES` notes | `0x10419d8c` | `0x104198a4` | 3 loads agree | V |
| Player's chapter table | audiobook fix, literal at `0xdc840` | `0x103c99c8` | `0x103c9968` | the literal at `0xd50bc`, 26 loads agree | V |
| Track's chapter table | audiobook fix, literal at `0x131f5c` | `0x14514ee0` | `0x1451453c` | the literal at `0x128ed4` | V |
| MP4 parser's static object | `hooks.S` notes | `0x1451e030` | `0x1451d68c` | 22 loads agree | V |
| Browse object vtable | `list.c` `BROWSE_VTABLE` | `0x26294` | `0x26318` | 33 of 35 mapped words; Pixo Plus's `FW_VTABLE_MEDIA_UI` | V |
| Browse rows word | `BROWSE_ROWS_WORD` | `0x262fc` (holds `0x48ffc`) | `0x26380` (holds `0x46038`) | the vtable + 0x68 | V |
| Browse "changed" method | `BROWSE_CHANGED` | vtable + `0x48` | vtable + `0x48` | the Artists count reads `[r1, #0x48]` on both | V |
| List view vtable | `apple.ld` notes | `0x29030` | `0x28e24` | 39 of 39 mapped words; its + 0x24 is `apple_list_event`, + 0x60 `apple_list_draw`; Pixo Plus hooks its + 0x24 at `0x28e48` | V |
| Resource container | `research/0142-lyrics` | `0x1a5078` | `0x1922c0` | 7 types: 94 `BMap`, 20 `Menu`, 474 `Str `, 1 `TCmd`, 116 `Type`, 291 `View` (3.1.1: 25, 550, 120, 327) | V |
| Script program `TCmd 0x2380` | `hold-menu.md` | data at `0x1b56d0` | data at `0x1a1254` | the container | V |
| EQ veneer's literal | fast EQ | `0x208f4` holds `0x400009cc` | `0x20c74` holds `0x400008cc` | the only literal naming the entry | V |
| Fast RAM: EQ code block A | `eq.c` `IRAM_A` | `0x40000434` | `0x40000334` | image block `0x323974` copied to `0x40000000`; A sits at block + `0x334` | V |
| Fast RAM: EQ code block B, Apple's EQ entry | `eq.c` `IRAM_B` | `0x400009cc` | `0x400008cc` | the veneer's literal | V |
| Fast RAM: EQ clamp | `eq.c` notes | `0x40000598` | `0x40000498` | 2 loads | V |
| Fast RAM: EQ block | `eq.c` `EQ_BLOCK` | `0x40000f54` | `0x40001190` | 11 loads agree; the zero-filled area after the first block, + `0x38` on both | V |
| Fast RAM: EQ work buffer | `eq.c` `EQ_WORK` | `0x400010d8` | `0x40001314` | 1 load; + `0x1bc` into the zero-filled area on both | V |
| EQ block layout: flags + 8, 44.1 kHz + 0x1c, 48 kHz + 0x80, history + 0xe4 | `eq.c` | | the same | the EQ loader `0xfc798` is identical to its return, masked | V |
| Fast RAM: the word in the heap report | `IRAM_601C` | `0x4000601c` | `0x4000801c` by layout | no code names it on either; 3.1.1's block at `0x40006000` is 1.4.1's at `0x40008000` | P |
| Fast RAM: the crash record | `crash.c` `FAST_RECORD` | `0x40015200`, in 948 free bytes from `0x40014f9c` | not `0x40015200`: 1.4.1 zero-fills `0x40013888 .. 0x4001747c` | the scatter table; the free part of the gap `0x4001747c .. 0x4001b350` is P | P |
| Fast RAM size the crash dump trusts | `crash.c` `0x18000` | 96 KiB | 128 KiB | 1.4.1 loads code up to `0x4001deb0`; Pixo Plus says 128 KiB (R) | V |
| Apple's statics start, `osos` ceiling | `core.ld` | `0x390000` | `0x390000` | 0171 | V |
| The core's link address | `core.ld`, `build.py` `BASE` | `0x356f20` | `0x33ec4c`, `osos`'s length + 12 as on 3.1.1 | 0171's lengths | V |

Fast RAM, from the two scatter tables (V; each row: image source, destination, bytes copied, bytes zeroed after):

| 3.1.1 | 1.4.1 |
| --- | --- |
| `0x33bf14` to `0x40000000`, `0xf1c`, then `0x604` zeroed | `0x323974` to `0x40000000`, `0x1158`, then `0x608` |
| `0x355d30` to `0x40016ca8`, `0x11e0`, then 8 | `0x33da3c` to `0x4001cca8`, `0x1200`, then 8 |
| `0x345d68` to `0x40015350`, `0x84c` | `0x32da74` to `0x4001b350`, `0x84c` |
| `0x33ce30` to `0x400016e4`, `0xd04`, then `0x3c18` | `0x324acc` to `0x400017e4`, `0xd04`, then `0x3c18` |
| `0x33db34` to `0x40006008`, `0x49ac` | `0x3257d0` to `0x40008008`, `0x4a1c` |
| `0x3424e0` to `0x4000c000`, `0x3888`, then `0x3bf4` | `0x32a1ec` to `0x40010000`, `0x3888`, then `0x3bf4` |
| statics: `0x32de04` to `0x10390004`, `0xd96c`, then `0xc8dc8` | statics: `0x3158b0` to `0x10390004`, `0xd920`, then `0xc8470` |

On 3.1.1 the crash record's 948 bytes are the end of the gap between `0x4001347c` and `0x40015350`, found free at
run time. The same arrangement on 1.4.1 would put them just below `0x4001b350`, at `0x4001af9c`, but that has to be
checked at run time as it was on 3.1.1 (P).

### Script IDs

Read from the script program (V). Function IDs pair by alignment of 450 of 3.1.1's 617 functions with 1.4.1's 521;
global IDs by the operands the paired functions differ in, each with one answer.

| Entry | Used by | 3.1.1 | 1.4.1 |
| --- | --- | --- | --- |
| Global ID count, first function, last function | `TCmd` header | `0x9e8`, `0x737`, `0x99c` | `0x8ef`, `0x6a3`, `0x8a8` |
| Script globals | | `0x99d .. 0x9e7`, 75 | `0x8a9 .. 0x8ee`, 70 |
| Screen controller `G[0x99d]` | `list.c` `G_CONTROLLER` | `0x99d` | `0x8a9` (492 operands) |
| List `G[0x99e]` | `G_LIST` | `0x99e` | `0x8aa` (161) |
| Browse object `G[0x9ad]` | `G_BROWSE` | `0x9ad` | `0x8b9` (208) |
| Play/Pause default `G[0x9b2]` | `list-key-codes.md` | `0x9b2` | `0x8be` (35) |
| Hold handler's object `G[0x9ac]` | `hold-menu.md` | `0x9ac` | `0x8b8` (28) |
| Play/Pause's default keys | `F_DEFAULT_KEYS` | `0x79e` | `0x70a` |
| Push a screen | `F_PUSH` | `0x74a` | `0x6b6` |
| Back | `F_BACK` | `0x744` | `0x6b0` |
| Artists' on-enter | `list.c` `screens` | `0x83c` | `0x7a8` |
| Albums' on-enter | | `0x82c` | `0x798` |
| Genres' on-enter | | `0x842` | `0x7ae` |
| Playlists' on-enter | | `0x807` | `0x773` |
| Extension IDs from | `core.c` `FIRST_EXT_ID` | `0x1000`, above `0x9e7` | `0x1000`, above `0x8ee` |

The function IDs the core uses all move by `-0x94`, but the program is not a constant shift: of the 450 paired
functions, 384 move by `-0x94`, 31 (3.1.1's `0x97e` on) by `-0xf4`, and 35 by other amounts. Each ID has to come
from the alignment, not arithmetic.

Native member numbers also differ: the screen controller's key member is `0x6a` on 3.1.1 and `0x68` on 1.4.1, its
member `0x80` is `0x7e`, and the hold handler's `0xcd` is `0xcb` (V, from the bytecode of the start-up script and
2120). The core calls natives by their C address and uses no member number, so this affects only extensions that
write bytecode.

### Resource IDs

| Entry | Used by | ID | On the mini |
| --- | --- | --- | --- |
| On, Off | `rainbos.h` `RAINBOS_STR_ON`, `_OFF` | `Str 0x27a1`, `0x27a2` | same, "On" and "Off" (V) |
| Settings menu | `core.c` `SETTINGS_MENU` | `Menu 0x278d` | same ID, 15 items, the same value IDs in the same order (V) |
| Settings value IDs | `rainbos.h` `RAINBOS_SETTING_*` | `0x27b5`, `0x27b9`, `0x27a3`, `0x27ab`, `0x27bd`, `0x283e`, `0x27b3`, `0x27e0` | same (V). The label IDs differ (`-0x6b` Shuffle is `-0x53`); the core does not use them |
| Shuffle's value texts | `strings-and-menu-items.md` | `Str 0x27b6` Off, `0x27b7` Songs | same (V) |
| Extension string IDs | `core.c` `FIRST_STRING_ID` | `0x7a00 .. 0x7aff` | free: no `Str` ID in 1.4.1's container lies in `0x7900 .. 0x7bff` (V for the container in `osos`) |
| List screens' views | `list.c` `screens` | `View 0x2610`, `0x260f`, `0x2612`, `0x260d` | same IDs, same lengths (V) |
| List header view | `list.c` `HEADER_VIEW` | `View 0x261d` | same (V) |
| Rows' and counts' string IDs | `list.c` `screens` | `0x336c`, `0x336a`, `0x336d`, `0x336e`; `0x3304`, `0x3302`, `0x3305`, `0x3306` | each named by a 1.4.1 view, as on 3.1.1 (V) |
| Count fields in the browse object | `list.c` `screens` | `+0x150c`, `+0x1504`, `+0x1510`, `+0x1514` | `+0x150c` read by the identical Artists count (V); the others follow from identical natives (R, by analogy) |
| Now Playing's title, artist, album, counter, elapsed | `apple.ld` notes | `0x3320`, `0x3321`, `0x3322`, `0x3326`, `0x3323` | all but `0x3322`: the mini's Now Playing has no album line (V) |
| Show notes' title, length, date, description | `apple.ld` Lyrics notes | `0x5001 .. 0x5004` | the same four in one view (V) |
| Show notes view | Lyrics | `View 0x3309` | same bytes (V) |

### Hardware the crash screen and safe boot touch

| Entry | Used by | 4G | Mini 2G | Mark |
| --- | --- | --- | --- | --- |
| Click wheel controller `0x7000c100`, status + 4, command + 0x20, data + 0x40 | `core.c`, `crash.c` | as named | same base and the same command `0x8000023a` and 1.5 ms wait in Apple's own send `0x14c188` and interrupt `0x140410` | V |
| GPIO B7 and B4 carry the wheel command | `core.c` | as named | Apple's send uses the same GPIO base `0x6000d000` | V for the base; R for the bits (Rockbox shares the code) |
| Microsecond timer `0x60005010` | both | | 3 loads on each | V |
| Device enable `0x6000600c`, IDE bit 25 | `core.c` | | the disk power switch `0x105e58` is identical with the same literals | V |
| I2S configuration `0x70002800` | `core.c` | | 1 load on each | V |
| Processor ID, CPU and COP control, interrupt disables | `crash.c` | `0x60000000`, `0x60007000`, `0x60007004`, `0x60004028`, `0x60004038` | the same load counts on each | V |
| Cache controller `0x6000c000`, `0xf000f044`, `0xf0004000` | `hooks.S` `core_sync_code` | | the cache flush `0x642b8` is identical with the same literals | V |
| FireWire power on GPIO C2 low, USB power on GPIO D3 high | `crash.c` | | Rockbox reads the same pins on the 4G and the minis | R |
| LCD bridge `0x70003000` | `crash.c` | parallel: index at + 8, data at + 0x10, a byte at a time | Apple's driver is identical on both and has a serial path, `cmd | 0x740000` and `data | 0x760000` written to + 8 (V); Rockbox uses the serial path on the mini 2G only (R) | V for the code, R for which path |
| Panel | `crash.c` | 160 x 128, rows of 0x20 words | 138 x 110, the controller's rows 22 to 131 or 0 to 109 depending on the panel (R, Rockbox) | R |
| Backlight | `crash.c` | GPIO B3 and PWM `0x7000a010` | GPIO B3 (R, Rockbox's `backlight-mini1g_mini2g.c`); no `0x7000a010` literal on either image | R |
| RAM | `core.c` `RAM_END` | 32 MiB | 32 MiB | R |

### Build constants

| Entry | 4G | Mini 2G | Mark |
| --- | --- | --- | --- |
| Stock binary SHA-256 | `5b5ce4e5…58378d58` | `752118f5…a219babcd` | V (0171) |
| `osos` at, length | `0x4600`, `0x356f14` | `0x4600`, `0x33ec40` | V (0171) |
| Room for the core on disk before `aupd` moves | 236 bytes | 448 bytes; with `aupd` at `0x34f600`, 50,112 bytes | V (0171) |

## The checks 0175 asked for

1. **The shuffle bugs are there.** Bug 3's 14 words at `0x4a360` are 3.1.1's `0x4b884` with only the `bl` target
   changed, inside an album shuffle (`0x4a0a8`) identical to its return. Bug 2's 7 words at `0xa124c` are 3.1.1's
   `0xa6e34` with only the seed `bl` changed, inside a random index (`0xa1240`) identical to its return (V). The
   behaviour follows from the code; hearing it is P.
2. **The WAV decoder stops early.** The add at `0x4d660` is 3.1.1's `add r0, r0, r5` at `0x4f09c`, in a decoder
   (`0x4d620`) identical over 150 words to its return (V).
3. **The four audiobook limits are there.** The `mdhd` version branch (`0x12c6ec`), both seek conversions
   (`0x3398e8`, `0x3398f4`, `0x3391c8`, `0x3391d0`), the chapter reader's integer division (`0x10c5e8`) and the
   127-chapter caps (`0x10c5c8`, `0x10c5d4`, `0x128eb0`, `0xd5084`) are 3.1.1's instructions word for word. The
   cached read's end-of-file path (`0x558d4`) is too (V).
4. **The hidden shuffle mode `+0x93` is there.** 1.4.1 has two byte loads of `+0x93`, at `0xc99dc` (starting a
   shuffled play list, `0xc996c`) and `0xdad68`, and no byte store, the same as 3.1.1's `0xd0b2c` and `0xe26d4`. The
   six accesses to `+0x92` match one for one too (V). The Album Mix sites in `album-shuffle.md` map to `0xc53a4`
   (setter call), `0x93158`, `0xcf538` and `0xcf550` (getter calls), each the same `bl` to the mapped function (V).
5. **Script 2120's binding.** 1.4.1's start-up script 1780 (3.1.1's 1928) binds `(2, 0x6e)`, held Menu, to script
   1972 (`0x7b4`), which is 3.1.1's 2120: same header (one argument, three locals, 16 bytes of code) and the same
   bytecode with `G[0x8b8]` for `G[0x9ac]` and member `0xcb` for `0xcd` (V). Its header is at image offset
   `0x1a6a00` and its code at `0x1a6a0a`, so the four words Hold Menu rewrites are at `0x1a6a08` (3.1.1's
   `0x1bb168`). The scripts Hold Menu calls, 1868 and 1855, are 1720 and 1707. The C path behind the member maps
   whole: `0xad7a4` to `0xa77c0`, `0xaf684` to `0xa9658`, `0x9cd38` to `0x979cc`, `0xaf608` to `0xa95dc`, the
   backlight `0x3408c` to `0x33d28` and `0xc9734` to `0xc2aa8` (V). The binding runs on the mini the same way; that
   Pixo Plus's `hold_menu` edits the same binding is R.
6. **The podcast show notes screen exists for Lyrics.** A 1.4.1 view answers `0x5001` to `0x5004` from one provider,
   `View 0x3309` is byte for byte 3.1.1's, the provider `0x71778` and string-object call `0xbca14` match, and the
   three Lyrics sites (`0x6f030`, `0x6eee0`, `0x6ef88`) hold 3.1.1's instructions (V). The screen's script, 3.1.1's
   2132, is 1984 (V). How many lines the mini's screen shows is P.

## What prior art covered and what was new

| Source | Code addresses (218) | Data, fast RAM, IDs |
| --- | --- | --- |
| Pixo Plus names the exact 1.4.1 address | 60 | the browse vtable `0x26318`, and the list vtable through its hook at `0x28e48` |
| Pixo Plus names an address within 16 bytes | 13 | |
| The research repo's mini 2G spec | 0: its 382 offsets are strings and task names | 0 |
| New here, by masked matching and the scatter table | 145 | all the others |

Where Pixo Plus's header `gapless/fw_141.h` names a function the core also uses, its address is the one found here:
timer period `0xc6db4`, timer start `0xcba30`, request position `0xd51c0` (its `FW_TPLY_ELAPSED_MS`) and the output
mode call `0x109f8c` (V). One name differs in meaning: Pixo Plus's `FW_MALLOC`, `0x966d4`, is 3.1.1's `0x9b8e8`, a wrapper, not
`apple_alloc` (`0xd2354`).

## Differences that need more than new numbers

1. **Fast RAM.** The EQ blocks and work buffer move (table above). The crash record needs a new home: 3.1.1's
   `0x40015200` is zero-filled by Apple on the mini. Candidates lie in `0x4001747c .. 0x4001b350`; which bytes stay
   untouched at run time is P.
2. **The crash screen's display.** A serial command path and a 138 x 110 panel with an offset, per Rockbox (R); the
   4G path writes a byte at a time to a 160 x 128 panel. The text layout needs the smaller screen too.
3. **The backlight on the crash screen.** GPIO B3 on the mini per Rockbox (R); the 4G code also writes a PWM register.
4. **Script IDs and member numbers.** Per-model constants for the core (seven function IDs, three globals); extensions
   that write bytecode need their own per-model IDs.
5. **Now Playing's album line** (`0x3322`) does not exist on the mini. The core is unaffected.

## Cost of porting the core

Everything the core names on 3.1.1 has an address on 1.4.1. The port divides into four parts:

| Part | What | Size |
| --- | --- | --- |
| Numbers | A mini symbol file with the 125 SDK addresses; per-model `HOOKS` (14), fixes (25, each with the SHA-256 of 1.4.1's stock bytes), the 11 `hooks.S` addresses, 9 RAM addresses, 7 fast-RAM values, 10 script IDs, the link address, the stock hash and length | About 200 values, all in this note; generated, then checked by `build.py --stock`, which already refuses a site whose instruction differs. Half a day to a day, once 0181 settles how a build takes a model |
| Fast RAM | The EQ addresses (mechanical) and a home for the crash record (needs a run) | Half a day, plus the run |
| Crash screen | A mini display path: serial commands, 138 x 110, the backlight on GPIO B3 | One to two days, and the screen checked on the emulator, then on a player |
| Tests | The core's suites run on the 4G emulator. The mini needs 0180's emulator; screen hashes re-recorded at 138 x 110; EQ, audiobook, shuffle and Now Playing list runs repeated | Two to three days once the emulator boots 1.4.1 |

Nothing in the core's logic changes for the mini: each hook site holds the same instruction with the same registers
around it, so the stubs, the C and the fixes carry over. The core fits: about 20 KiB against 50,112 bytes with
`aupd` at Rockbox's `0x34f600`, and 332,736 bytes to `0x390000` in RAM (0171).

In all, about five to seven days of work, of which two to three wait on the mini emulator (0180) and the crash screen
on a player (0191). Extensions are extra: each one's sites are in the appendix below where its research note names
them, and bytecode-writing extensions need the new member numbers.

## What a player or the emulator has to settle

1. A free place in fast RAM for the crash record that survives a warm reset, as on 3.1.1.
2. The crash screen on the mini's panel: the serial path, the offset of the visible rows, the backlight.
3. That each fix behaves on the mini as on 3.1.1: shuffle, WAV, audiobooks, the EQ pre-cut and fast EQ, the Now
   Playing list.
4. What `0x4000801c` holds at boot, for the heap report.

## Appendix: the research notes' addresses on the mini

Every `0x` address of five or six hex digits in the research notes that describe 3.1.1's code, mapped by the same
pass. An address is given as 3.1.1 then 1.4.1, and counts as matched when its masked instruction is the same and at
least 20 of the 25 words around it are identical (V by that test; these were not each read by hand as the table
above was). Not matched: data tables, resource offsets, values that are not addresses, and code that differs. Notes
on other models, on the installer and on layouts are left out.

**album-art-on-the-4g-mono.md** (22 of 26 matched): `0x3c8bc` `0x3c394`; `0x3c934` `0x3c40c`; `0x4424c` `0x439fc`; `0x44330` `0x43ae0`; `0x44ad0` `0x44280`; `0x457e0` `0x44f90`; `0x461d8` `0x45988`; `0x48350` `0x47458`; `0x5aed8` `0x58c18`; `0x5b310` `0x59050`; `0x5bcbc` `0x599fc`; `0x5bd68` `0x59aa8`; `0xa4740` `0x9ed5c`; `0xc3f7c` `0xbd46c`; `0xd6f6c` `0xcfc44`; `0xd8360` `0xd1008`; `0xe5a58` `0xde018`; `0x147c08` `0x13e9e0`; `0x147c64` `0x13ea3c`; `0x1af66c` `0x19bd50`; `0x1d56c0` `0x1bd530`; `0x272b3c` `0x25a6a8`. Not matched by the pass: `0x470e8`, `0x8d54c`, `0xd7328`, `0x1a5078`.

**album-artists-2004-database.md** (9 of 10 matched): `0xb690c` `0xb0468`; `0xb6c14` `0xb0770`; `0xb6c20` `0xb077c`; `0xb6ec4` `0xb0a20`; `0xb72b4` `0xb0dd8`; `0xb73dc` `0xb0f00`; `0xd7ea0` `0xd0b48`; `0xd821c` `0xd0ec4`; `0x1e3348` `0x1caec8`. Not matched by the pass: `0x1b3644`.

**album-artists-hook-sites.md** (147 of 162 matched): `0x316ac` `0x3134c`; `0x31c9c` `0x3193c`; `0x32ca0` `0x3293c`; `0x3a06c` `0x39d08`; `0x3ce60` `0x3c908`; `0x3ceb0` `0x3c958`; `0x3cec8` `0x3c970`; `0x3cf00` `0x3c9a8`; `0x3cf74` `0x3ca1c`; `0x3cfc0` `0x3ca68`; `0x3f170` `0x3eb74`; `0x3faf0` `0x3f4c4`; `0x40dc4` `0x40704`; `0x41718` `0x41024`; `0x41728` `0x41034`; `0x43048` `0x428f8`; `0x43078` `0x42928`; `0x43090` `0x42940`; `0x47390` `0x46498`; `0x47434` `0x4653c`; `0x47458` `0x46560`; `0x4749c` `0x465a4`; `0x47508` `0x46610`; `0x4a1d0` `0x48cb8`; `0x4aa98` `0x49580`; `0x4e028` `0x4c5ec`; `0x4e0c4` `0x4c688`; `0x4e0c8` `0x4c68c`; `0x51bbc` `0x4fa0c`; `0x65394` `0x62d48`; `0x66ff0` `0x6493c`; `0x6b724` `0x68d9c`; `0x6b9a0` `0x69018`; `0x6d558` `0x6a8fc`; `0x6e60c` `0x6b820`; `0x70e10` `0x6dd20`; `0x70e40` `0x6dd50`; `0x70e50` `0x6dd60`; `0x71598` `0x6e470`; `0x726ac` `0x6f2dc`; `0x726dc` `0x6f30c`; `0x755d8` `0x71c54`; `0x76b10` `0x73040`; `0x76c90` `0x731c0`; `0x785f0` `0x74b14`; `0x78604` `0x74b28`; `0x786d4` `0x74bf8`; `0x786e8` `0x74c0c`; `0x78840` `0x74d64`; `0x7888c` `0x74db0`; `0x78a20` `0x74f44`; `0x795dc` `0x75af0`; `0x89a70` `0x85020`; `0x8d8e4` `0x88b44`; `0x8d9a4` `0x88c04`; `0x91fc0` `0x8d228`; `0x92e58` `0x8df4c`; `0x9b6fc` `0x964e8`; `0x9b8e0` `0x966cc`; `0x9b8e8` `0x966d4`; `0x9b8f0` `0x966dc`; `0x9bd40` `0x96b08`; `0x9d5e0` `0x98274`; `0x9e61c` `0x992b0`; `0x9e644` `0x992d8`; `0x9f0d0` `0x99d4c`; `0xa38b0` `0x9decc`; `0xa6f00` `0xa1318`; `0xa7110` `0xa1528`; `0xa7300` `0xa1718`; `0xa75b4` `0xa19cc`; `0xa78e8` `0xa1bc0`; `0xa82c0` `0xa2598`; `0xa8430` `0xa2708`; `0xa8998` `0xa2c70`; `0xa89e8` `0xa2cc0`; `0xa8be8` `0xa2ec0`; `0xa8c6c` `0xa2f44`; `0xa8ee0` `0xa31b8`; `0xa8f1c` `0xa31f4`; `0xa90b4` `0xa338c`; `0xa9108` `0xa33e0`; `0xa9680` `0xa3958`; `0xaa3e0` `0xa46b8`; `0xaa600` `0xa48d8`; `0xaa680` `0xa4958`; `0xaaa50` `0xa4d28`; `0xb6824` `0xb0380`; `0xb6834` `0xb0390`; `0xb6850` `0xb03ac`; `0xb68b4` `0xb0410`; `0xb6b34` `0xb0690`; `0xb6b90` `0xb06ec`; `0xb6c10` `0xb076c`; `0xb6c18` `0xb0774`; `0xb6c1c` `0xb0778`; `0xb6c20` `0xb077c`; `0xb6ca8` `0xb0804`; `0xb6cd4` `0xb0830`; `0xb6cf0` `0xb084c`; `0xb6d14` `0xb0870`; `0xb6d54` `0xb08b0`; `0xb6ec4` `0xb0a20`; `0xb6edc` `0xb0a38`; `0xb714c` `0xb0c70`; `0xb7430` `0xb0f54`; `0xb743c` `0xb0f60`; `0xb8880` `0xb2114`; `0xb9e44` `0xb35fc`; `0xc55b0` `0xbeaa0`; `0xc68a0` `0xbfd90`; `0xca368` `0xc34e8`; `0xca39c` `0xc351c`; `0xcae08` `0xc3f70`; `0xcdb1c` `0xc6b4c`; `0xcdde8` `0xc6e18`; `0xcdeac` `0xc6edc`; `0xd31b4` `0xcc014`; `0xd32ac` `0xcc10c`; `0xd32f8` `0xcc158`; `0xd33b8` `0xcc218`; `0xd33c0` `0xcc220`; `0xd33e0` `0xcc240`; `0xd3400` `0xcc260`; `0xd3414` `0xcc274`; `0xd3c34` `0xcc988`; `0xd3d7c` `0xccad0`; `0xd3fc0` `0xcccc0`; `0xd91fc` `0xd1d98`; `0xd95b8` `0xd2154`; `0xd98d0` `0xd246c`; `0xd9a50` `0xd253c`; `0xd9a60` `0xd254c`; `0xdc9bc` `0xd5238`; `0xe0498` `0xd8b2c`; `0xe19e4` `0xda078`; `0xe1c20` `0xda2b4`; `0xe1c4c` `0xda2e0`; `0xe1c80` `0xda314`; `0xe20a8` `0xda73c`; `0xe20d4` `0xda768`; `0xe3100` `0xdb794`; `0xe3134` `0xdb7c8`; `0xf33a0` `0xeb248`; `0x170b74` `0x164ee8`; `0x200000` `0x1e7b6c`; `0x32d9e0` `0x31554c`. Not matched by the pass: `0x3ca5c`, `0x6c298`, `0x784fc`, `0x785a0`, `0x785a4`, `0x984f4`, `0xa77b8`, `0xacd10`, `0xca3b0`, `0xcb54c`, `0xd34a8`, `0xd34d8`, `0x1b3000`, `0x1b3644`, `0x1b6000`.

**album-shuffle.md** (49 of 53 matched): `0x3a768` `0x3a404`; `0x480a0` `0x471a8`; `0x4b5cc` `0x4a0a8`; `0x4b884` `0x4a360`; `0x4b88c` `0x4a368`; `0x4b8a0` `0x4a37c`; `0x732d0` `0x6fee0`; `0x73780` `0x70390`; `0x7378c` `0x7039c`; `0x7379c` `0x703ac`; `0x737ac` `0x703bc`; `0x76574` `0x72b8c`; `0x76588` `0x72ba0`; `0x8d9c8` `0x88c28`; `0x93f1c` `0x8efa8`; `0x94440` `0x8f4cc`; `0x98140` `0x9314c`; `0x9814c` `0x93158`; `0x9b66c` `0x96458`; `0x9e61c` `0x992b0`; `0xa6e50` `0xa1268`; `0xa6e54` `0xa126c`; `0xb491c` `0xae6a8`; `0xb497c` `0xae708`; `0xb4980` `0xae70c`; `0xb4988` `0xae714`; `0xb5408` `0xaf0dc`; `0xb5524` `0xaf1f8`; `0xb7d48` `0xb1794`; `0xcbb54` `0xc4c20`; `0xcc164` `0xc5230`; `0xcc2c8` `0xc5394`; `0xcc2cc` `0xc5398`; `0xcc2d8` `0xc53a4`; `0xcd648` `0xc66cc`; `0xcd680` `0xc6704`; `0xcd694` `0xc6718`; `0xd0abc` `0xc996c`; `0xd0b2c` `0xc99dc`; `0xd0b30` `0xc99e0`; `0xd0bb4` `0xc9a64`; `0xd6854` `0xcf52c`; `0xd6860` `0xcf538`; `0xd6878` `0xcf550`; `0xe251c` `0xdabb0`; `0xe26d4` `0xdad68`; `0xe26d8` `0xdad6c`; `0xe26e4` `0xdad78`; `0xe52cc` `0xdd88c`. Not matched by the pass: `0x23a48`, `0x72890`, `0xa6e28`, `0xa6e34`.

**apple-list-screens.md** (64 of 74 matched): `0x1b758` `0x1bb2c`; `0x1b848` `0x1bc1c`; `0x1b924` `0x1bcf8`; `0x1b964` `0x1bd38`; `0x1b9e0` `0x1bdb4`; `0x1ba10` `0x1bde4`; `0x1ba9c` `0x1be70`; `0x1bba4` `0x1bf78`; `0x39b2c` `0x397c8`; `0x40c68` `0x405a8`; `0x413d0` `0x40cdc`; `0x41480` `0x40d8c`; `0x48ffc` `0x47e48`; `0x4a1d0` `0x48cb8`; `0x4a3e8` `0x48ed0`; `0x4a3ec` `0x48ed4`; `0x4a47c` `0x48f64`; `0x4a80c` `0x492f4`; `0x4e028` `0x4c5ec`; `0x4e0c8` `0x4c68c`; `0x4e698` `0x4cc5c`; `0x64a48` `0x623fc`; `0x696e8` `0x66e78`; `0x6af8c` `0x68618`; `0x6e60c` `0x6b820`; `0x6f334` `0x6c3f4`; `0x6f648` `0x6c708`; `0x7157c` `0x6e454`; `0x71594` `0x6e46c`; `0x71598` `0x6e470`; `0x72a88` `0x6f6a0`; `0x7492c` `0x70fa8`; `0x75584` `0x71c00`; `0x76c90` `0x731c0`; `0x77368` `0x73898`; `0x78604` `0x74b28`; `0x787a0` `0x74cc4`; `0x91120` `0x8c380`; `0x91158` `0x8c3b8`; `0x9125c` `0x8c4bc`; `0x9129c` `0x8c4fc`; `0x912c4` `0x8c524`; `0x91404` `0x8c664`; `0x949d0` `0x8fa5c`; `0x949ec` `0x8fa78`; `0x94b70` `0x8fbfc`; `0x9b8e0` `0x966cc`; `0x9cf04` `0x97b98`; `0xc5594` `0xbea84`; `0xc55b0` `0xbeaa0`; `0xc560c` `0xbeafc`; `0xcbda8` `0xc4e74`; `0xcf744` `0xc86cc`; `0xdd19c` `0xd5958`; `0xdd2f0` `0xd5aac`; `0xe0498` `0xd8b2c`; `0xe2dac` `0xdb440`; `0xe3bc4` `0xdc258`; `0xe7658` `0xdfbf0`; `0xf4460` `0xec1dc`; `0xf7b6c` `0xef660`; `0x12e068` `0x124fe0`; `0x12e9a0` `0x125918`; `0x12f410` `0x126388`. Not matched by the pass: `0x21928`, `0x245b0`, `0x26294`, `0x262e4`, `0x262fc`, `0x5e390`, `0x6f290`, `0x7315c`, `0x94b7c`, `0x1b1b9c`.

**audio-path-and-eq.md** (74 of 91 matched): `0x1fbe4` `0x1ff64`; `0x1fd54` `0x200d4`; `0x202b0` `0x20630`; `0x202e4` `0x20664`; `0x20370` `0x206f0`; `0x206ec` `0x20a6c`; `0x2c5fc` `0x2c3e8`; `0x331c8` `0x32e64`; `0x64504` `0x61eb8`; `0x6b818` `0x68e90`; `0x6cb88` `0x69f44`; `0x8cf88` `0x882c4`; `0x97c94` `0x92ca8`; `0x980bc` `0x930c8`; `0xa9a94` `0xa3d6c`; `0xab780` `0xa5a58`; `0xb1a3c` `0xab7c8`; `0xbaa5c` `0xb4208`; `0xca3fc` `0xc3564`; `0xdc630` `0xd4eac`; `0xdfe54` `0xd84e8`; `0x105884` `0xfc798`; `0x105894` `0xfc7a8`; `0x10e9d0` `0x1058bc`; `0x110e7c` `0x107d78`; `0x111060` `0x107f5c`; `0x112768` `0x109664`; `0x113c0c` `0x10ab08`; `0x113d5c` `0x10ac58`; `0x1158cc` `0x10c7c8`; `0x115948` `0x10c844`; `0x1159e4` `0x10c8e0`; `0x115a84` `0x10c980`; `0x115ae8` `0x10c9e4`; `0x115b68` `0x10ca64`; `0x115c18` `0x10cb14`; `0x116758` `0x10d654`; `0x119744` `0x110640`; `0x11b694` `0x112590`; `0x11b9cc` `0x1128c8`; `0x129598` `0x1204f8`; `0x12a35c` `0x1212bc`; `0x1333d4` `0x12a34c`; `0x133be8` `0x12ab60`; `0x13cc70` `0x133be8`; `0x14a55c` `0x141334`; `0x14a960` `0x141738`; `0x14cad4` `0x1438ec`; `0x14cb84` `0x14399c`; `0x150084` `0x146b48`; `0x154074` `0x14ab38`; `0x156950` `0x14d414`; `0x15a530` `0x150fc8`; `0x15a808` `0x1512a0`; `0x15a8c8` `0x151360`; `0x15a8cc` `0x151364`; `0x160508` `0x156fa0`; `0x1609c8` `0x157460`; `0x170794` `0x164b08`; `0x32fa54` `0x3174e8`; `0x330c74` `0x318704`; `0x33bf14` `0x323974`; `0x33c460` `0x323dc0`; `0x33c480` `0x323de0`; `0x33c4ac` `0x323e0c`; `0x33c4b8` `0x323e18`; `0x33c8e0` `0x324240`; `0x33db34` `0x3257d0`; `0x3424e0` `0x32a1ec`; `0x3465b4` `0x32e2c0`; `0x34660c` `0x32e318`; `0x34c814` `0x334520`; `0x34e9b8` `0x3366c4`; `0x350eac` `0x338bb8`. Not matched by the pass: `0x1ff8c`, `0x203b8`, `0x20430`, `0x206c4`, `0x206d8`, `0x20890`, `0x20898`, `0x208f0`, `0x208f4`, `0x213d4`, `0x2419c`, `0x1540c0`, `0x3303d8`, `0x3303dc`, `0x33c348`, `0x33ce30`, `0x355538`.

**audiobook-limits-measured.md** (57 of 61 matched): `0x3b444` `0x3b038`; `0x464f4` `0x45ca4`; `0x4df74` `0x4c538`; `0x57adc` `0x55818`; `0x57b98` `0x558d4`; `0x57ba8` `0x558e4`; `0x57c7c` `0x559b8`; `0x57d58` `0x55a94`; `0x601f0` `0x5de00`; `0x7ffe0` `0x7c118`; `0xa79d8` `0xa1cb0`; `0xb59d4` `0xaf6a8`; `0xb6968` `0xb04c4`; `0xb69e4` `0xb0540`; `0xb8dc8` `0xb257c`; `0xd3c34` `0xcc988`; `0xdbe80` `0xd46fc`; `0xdbebc` `0xd4738`; `0xdbecc` `0xd4748`; `0xdc024` `0xd48a0`; `0xe0dbc` `0xd9450`; `0xe55cc` `0xddb8c`; `0xe57bc` `0xddd7c`; `0xfa000` `0xf1af4`; `0x105aa8` `0xfc9bc`; `0x105ad4` `0xfc9e8`; `0x105aec` `0xfca00`; `0x105af4` `0xfca08`; `0x114abc` `0x10b9b8`; `0x1151c4` `0x10c0c0`; `0x11561c` `0x10c518`; `0x115678` `0x10c574`; `0x1156cc` `0x10c5c8`; `0x1156d8` `0x10c5d4`; `0x1156ec` `0x10c5e8`; `0x115708` `0x10c604`; `0x115718` `0x10c614`; `0x1175a4` `0x10e4a0`; `0x11caf4` `0x1139f0`; `0x120f7c` `0x117e78`; `0x125680` `0x11c5e0`; `0x131f38` `0x128eb0`; `0x135668` `0x12c5e0`; `0x13576c` `0x12c6e4`; `0x1357e0` `0x12c758`; `0x135848` `0x12c7c0`; `0x1418c8` `0x138840`; `0x141c4c` `0x138bc4`; `0x15a530` `0x150fc8`; `0x3514bc` `0x3391c8`; `0x3514c4` `0x3391d0`; `0x3514c8` `0x3391d4`; `0x3516bc` `0x3393c8`; `0x351ba8` `0x3398b4`; `0x351bdc` `0x3398e8`; `0x351be8` `0x3398f4`; `0x351bec` `0x3398f8`. Not matched by the pass: `0x105b28`, `0x120fa4`, `0x131f20`, `0x131f5c`.

**gapless-between-tracks.md** (68 of 70 matched): `0x4df74` `0x4c538`; `0x4f05c` `0x4d620`; `0x4f09c` `0x4d660`; `0x4f0a4` `0x4d668`; `0x4f0cc` `0x4d690`; `0x4f0d0` `0x4d694`; `0x65cbc` `0x63608`; `0x81050` `0x7d0c0`; `0x81054` `0x7d0c4`; `0x899b4` `0x84f64`; `0x89d44` `0x852f4`; `0x89d80` `0x85330`; `0x89e98` `0x85448`; `0x89ee8` `0x85498`; `0x89f2c` `0x854dc`; `0x93c50` `0x8ecdc`; `0xa79d8` `0xa1cb0`; `0xa79e8` `0xa1cc0`; `0xa7f48` `0xa2220`; `0xb68c8` `0xb0424`; `0xb68f4` `0xb0450`; `0xb693c` `0xb0498`; `0xc77d4` `0xc0bb4`; `0xdb438` `0xd3cb4`; `0xdb594` `0xd3e10`; `0xdbdd8` `0xd4654`; `0xdbe78` `0xd46f4`; `0xe52cc` `0xdd88c`; `0x105884` `0xfc798`; `0x113090` `0x109f8c`; `0x113128` `0x10a024`; `0x11315c` `0x10a058`; `0x115d50` `0x10cc4c`; `0x115df0` `0x10ccec`; `0x115f60` `0x10ce5c`; `0x115f64` `0x10ce60`; `0x115f9c` `0x10ce98`; `0x116000` `0x10cefc`; `0x116004` `0x10cf00`; `0x116408` `0x10d304`; `0x11640c` `0x10d308`; `0x116480` `0x10d37c`; `0x116484` `0x10d380`; `0x11648c` `0x10d388`; `0x1164a0` `0x10d39c`; `0x116758` `0x10d654`; `0x116774` `0x10d670`; `0x116da0` `0x10dc9c`; `0x116de4` `0x10dce0`; `0x116e0c` `0x10dd08`; `0x116e30` `0x10dd2c`; `0x116e94` `0x10dd90`; `0x116eac` `0x10dda8`; `0x123f6c` `0x11aecc`; `0x123f98` `0x11aef8`; `0x123f9c` `0x11aefc`; `0x129874` `0x1207d4`; `0x133038` `0x129fb0`; `0x141b38` `0x138ab0`; `0x14a960` `0x141738`; `0x14ce68` `0x143c80`; `0x14ceec` `0x143d04`; `0x14dcd4` `0x144aec`; `0x1565b8` `0x14d07c`; `0x157df4` `0x14e8b8`; `0x15a8c4` `0x15135c`; `0x15a8cc` `0x151364`; `0x15e0bc` `0x154b54`. Not matched by the pass: `0x2200c`, `0x283fc`.

**heap-at-run-time.md** (31 of 31 matched): `0x319a0` `0x31640`; `0x31c9c` `0x3193c`; `0x31cb4` `0x31954`; `0x31cbc` `0x3195c`; `0x31cc8` `0x31968`; `0x31cd4` `0x31974`; `0x31cdc` `0x3197c`; `0x31ce0` `0x31980`; `0x3a5a8` `0x3a244`; `0x40000` `0x3f99c`; `0x480b4` `0x471bc`; `0x49d40` `0x4882c`; `0x49d64` `0x48850`; `0x6696c` `0x642b8`; `0x6dab8` `0x6ae5c`; `0x9d2c0` `0x97f54`; `0x9d768` `0x983fc`; `0x9dbb0` `0x98844`; `0xb7420` `0xb0f44`; `0xd31b4` `0xcc014`; `0xd3458` `0xcc2b8`; `0xd7994` `0xd063c`; `0xd915c` `0xd1cf8`; `0xd95b4` `0xd2150`; `0xd95b8` `0xd2154`; `0xd97b4` `0xd2350`; `0xd97d4` `0xd2370`; `0x121440` `0x11833c`; `0x149638` `0x140410`; `0x159cdc` `0x150774`; `0x200000` `0x1e7b6c`.

**hold-menu.md** (20 of 36 matched): `0x1b828` `0x1bbfc`; `0x1b8b4` `0x1bc88`; `0x1b8c4` `0x1bc98`; `0x3408c` `0x33d28`; `0x7f41c` `0x7b590`; `0x91404` `0x8c664`; `0x96d1c` `0x91d70`; `0x9cd38` `0x979cc`; `0xaab6c` `0xa4e44`; `0xaad88` `0xa5060`; `0xabfbc` `0xa623c`; `0xac030` `0xa62b0`; `0xac074` `0xa62f4`; `0xac078` `0xa62f8`; `0xaf684` `0xa9658`; `0xc9734` `0xc2aa8`; `0xe3d7c` `0xdc410`; `0xeaf74` `0xe32f4`; `0xfc520` `0xf3fa0`; `0x1749fc` `0x168d70`. Not matched by the pass: `0x2190c`, `0xad7a4`, `0xaf608`, `0x1b56d0`, `0x1bb160`, `0x1bb168`, `0x1bb16c`, `0x1bb170`, `0x1bb174`, `0x1bb178`, `0x1dfeb8`, `0x1dfec4`, `0x1dfec8`, `0x1dfed8`, `0x1dfff8`, `0x1dfffc`.

**list-key-codes.md** (26 of 29 matched): `0x1b538` `0x1b90c`; `0x1b924` `0x1bcf8`; `0x1b964` `0x1bd38`; `0x1b9e0` `0x1bdb4`; `0x1ba9c` `0x1be70`; `0x3fa70` `0x3f444`; `0x7cf2c` `0x790cc`; `0x91404` `0x8c664`; `0xaab6c` `0xa4e44`; `0xabfbc` `0xa623c`; `0xac038` `0xa62b8`; `0xac03c` `0xa62bc`; `0xac074` `0xa62f4`; `0xac078` `0xa62f8`; `0xac07c` `0xa62fc`; `0xb146c` `0xab1f8`; `0xb14a8` `0xab234`; `0xb14ac` `0xab238`; `0xbada8` `0xb4554`; `0xbf6f0` `0xb8c14`; `0xbf85c` `0xb8d80`; `0xc3670` `0xbcb80`; `0xc39f0` `0xbcee0`; `0xc3a30` `0xbcf20`; `0xcbc9c` `0xc4d68`; `0xe3d7c` `0xdc410`. Not matched by the pass: `0x258a4`, `0x26d18`, `0x51aec`.

**menu-item-extension-code.md** (58 of 87 matched): `0x1b518` `0x1b8ec`; `0x1b9e0` `0x1bdb4`; `0x3f3ec` `0x3edf0`; `0x68e78` `0x666a0`; `0x70290` `0x6d27c`; `0x714f8` `0x6e3d0`; `0x7157c` `0x6e454`; `0x71680` `0x6e558`; `0x7f42c` `0x7b5a0`; `0x7f600` `0x7b774`; `0x913e4` `0x8c644`; `0x91404` `0x8c664`; `0x94978` `0x8fa04`; `0x949d0` `0x8fa5c`; `0x94b70` `0x8fbfc`; `0x951a8` `0x90234`; `0x95204` `0x90290`; `0x95778` `0x90804`; `0x96070` `0x910fc`; `0x960e4` `0x91170`; `0x96fc4` `0x92018`; `0x9cf04` `0x97b98`; `0x9cf6c` `0x97c00`; `0x9d134` `0x97dc8`; `0xa7168` `0xa1580`; `0xa7db4` `0xa208c`; `0xabfbc` `0xa623c`; `0xb1be0` `0xab96c`; `0xb200c` `0xabd98`; `0xbd7b8` `0xb6d40`; `0xc5520` `0xbea10`; `0xc6598` `0xbfa88`; `0xc68a0` `0xbfd90`; `0xc6b54` `0xbff4c`; `0xca38c` `0xc350c`; `0xd0f5c` `0xc9e0c`; `0xd13c8` `0xca278`; `0xe033c` `0xd89d0`; `0xe0498` `0xd8b2c`; `0xe04e8` `0xd8b7c`; `0xe0c28` `0xd92bc`; `0xe1808` `0xd9e9c`; `0xe2120` `0xda7b4`; `0xe2d40` `0xdb3d4`; `0xe2dac` `0xdb440`; `0xe7658` `0xdfbf0`; `0x1038f0` `0xfae7c`; `0x1220f4` `0x118ff0`; `0x1247c0` `0x11b720`; `0x12acd0` `0x121c30`; `0x12ae1c` `0x121d7c`; `0x12d950` `0x1248c8`; `0x12da6c` `0x1249e4`; `0x12ddd4` `0x124d4c`; `0x12e068` `0x124fe0`; `0x12e168` `0x1250e0`; `0x12e894` `0x12580c`; `0x12e948` `0x1258c0`. Not matched by the pass: `0x25670`, `0x291a8`, `0x292cc`, `0x6c298`, `0x80870`, `0x94b7c`, `0x94bd0`, `0x94dc0`, `0xc6ab8`, `0x1dfdf0`, `0x1dfe08`, `0x1dfe48`, `0x1dfe88`, `0x1dff40`, `0x1e0050`, `0x1e008c`, `0x1e00ac`, `0x1e00b0`, `0x1e00b4`, `0x1e00b8`, `0x1e00bc`, `0x1e00c0`, `0x1e00c4`, `0x1e00c8`, `0x1e0154`, `0x1e03d0`, `0x1e03d4`, `0x1e0450`, `0x1e10ec`.

**menus-strings-settings.md** (22 of 27 matched): `0x33bf0` `0x3388c`; `0x33c1c` `0x338b8`; `0x4bb60` `0x4a618`; `0x5d4e4` `0x5b224`; `0x64a48` `0x623fc`; `0x654d0` `0x62e84`; `0x6b9a0` `0x69018`; `0x75584` `0x71c00`; `0x8d9b8` `0x88c18`; `0x8f94c` `0x8abac`; `0x93974` `0x8ea68`; `0x939e0` `0x8ead4`; `0x93c50` `0x8ecdc`; `0xb7d28` `0xb1774`; `0xe52cc` `0xdd88c`; `0xee004` `0xe62bc`; `0xefc50` `0xe7c5c`; `0xf1de4` `0xe9df0`; `0xf7b6c` `0xef660`; `0x170c28` `0x164f9c`; `0x175788` `0x169a68`; `0x1a1758` `0x18f224`. Not matched by the pass: `0x8b8a0`, `0x1756f8`, `0x175740`, `0x1a5078`, `0x1b56d0`.

**mp4-audiobook-length.md** (40 of 40 matched): `0x13f08` `0x14388`; `0x105000` `0xfbf14`; `0x1091cc` `0x1000e0`; `0x112904` `0x109800`; `0x113a9c` `0x10a998`; `0x113b54` `0x10aa50`; `0x11515c` `0x10c058`; `0x1153fc` `0x10c2f8`; `0x11555c` `0x10c458`; `0x11561c` `0x10c518`; `0x1156cc` `0x10c5c8`; `0x11584c` `0x10c748`; `0x11e0a8` `0x114fa4`; `0x11e224` `0x115120`; `0x11e240` `0x11513c`; `0x11e340` `0x11523c`; `0x11e394` `0x115290`; `0x11e39c` `0x115298`; `0x11e3e0` `0x1152dc`; `0x11e434` `0x115330`; `0x11e4fc` `0x1153f8`; `0x11e508` `0x115404`; `0x11e56c` `0x115468`; `0x12171c` `0x118618`; `0x123ba8` `0x11ab08`; `0x128e78` `0x11fdd8`; `0x128f84` `0x11fee4`; `0x135668` `0x12c5e0`; `0x135670` `0x12c5e8`; `0x135694` `0x12c60c`; `0x13575c` `0x12c6d4`; `0x13576c` `0x12c6e4`; `0x13579c` `0x12c714`; `0x1357ac` `0x12c724`; `0x1357e0` `0x12c758`; `0x135868` `0x12c7e0`; `0x140000` `0x136f78`; `0x16f424` `0x163824`; `0x16f664` `0x163a64`; `0x16f740` `0x163b40`.

**mp4-seek-path.md** (30 of 31 matched): `0x11d038` `0x113f34`; `0x11d094` `0x113f90`; `0x11d0c8` `0x113fc4`; `0x11d154` `0x114050`; `0x11d1d4` `0x1140d0`; `0x11d238` `0x114134`; `0x11d270` `0x11416c`; `0x11d300` `0x1141fc`; `0x11d30c` `0x114208`; `0x11d344` `0x114240`; `0x11d350` `0x11424c`; `0x11d450` `0x11434c`; `0x11d460` `0x11435c`; `0x11d468` `0x114364`; `0x1250d4` `0x11c034`; `0x133bf4` `0x12ab6c`; `0x13c178` `0x1330f0`; `0x141be0` `0x138b58`; `0x141c4c` `0x138bc4`; `0x141c9c` `0x138c14`; `0x141cc8` `0x138c40`; `0x141ce8` `0x138c60`; `0x141d18` `0x138c90`; `0x141d30` `0x138ca8`; `0x141d8c` `0x138d04`; `0x141da4` `0x138d1c`; `0x141db0` `0x138d28`; `0x141e04` `0x138d7c`; `0x14942c` `0x140204`; `0x351ba8` `0x3398b4`. Not matched by the pass: `0xa34a8`.

**nested-lists.md** (20 of 23 matched): `0x1b6d8` `0x1baac`; `0x1b758` `0x1bb2c`; `0x1b8c4` `0x1bc98`; `0x1bba4` `0x1bf78`; `0x472f0` `0x463f8`; `0x48878` `0x47980`; `0x6941c` `0x66bb4`; `0x696e8` `0x66e78`; `0x6b1a4` `0x6881c`; `0x6dbc4` `0x6af68`; `0x7492c` `0x70fa8`; `0x91404` `0x8c664`; `0xaab6c` `0xa4e44`; `0xaae28` `0xa5100`; `0xb1cd4` `0xaba60`; `0xc60ac` `0xbf59c`; `0xd2c80` `0xcbae0`; `0xdd19c` `0xd5958`; `0xdd2f0` `0xd5aac`; `0xe0498` `0xd8b2c`. Not matched by the pass: `0x224f8`, `0x262fc`, `0x71e3c`.

**now-playing-list-memory.md** (56 of 57 matched): `0x3a590` `0x3a22c`; `0x3a5a8` `0x3a244`; `0x3a63c` `0x3a2d8`; `0x3a684` `0x3a320`; `0x3a698` `0x3a334`; `0x3a700` `0x3a39c`; `0x3a768` `0x3a404`; `0x3a7a8` `0x3a444`; `0x3a7ac` `0x3a448`; `0x3a814` `0x3a4b0`; `0x47ea4` `0x46fac`; `0x47f94` `0x4709c`; `0x480a0` `0x471a8`; `0x480b4` `0x471bc`; `0x48878` `0x47980`; `0x4b5cc` `0x4a0a8`; `0x4b614` `0x4a0f0`; `0x652f4` `0x62ca8`; `0x65394` `0x62d48`; `0x6e400` `0x6b614`; `0x6e42c` `0x6b640`; `0x6e4ac` `0x6b6c0`; `0x70e50` `0x6dd60`; `0x70e88` `0x6dd98`; `0x70e9c` `0x6ddac`; `0x7205c` `0x6ec8c`; `0x72108` `0x6ed38`; `0x72724` `0x6f354`; `0x72738` `0x6f368`; `0x7956c` `0x75a80`; `0x8ba74` `0x86e1c`; `0x9771c` `0x92730`; `0x977cc` `0x927e0`; `0x977e0` `0x927f4`; `0x9afbc` `0x95ebc`; `0x9d5e0` `0x98274`; `0x9d66c` `0x98300`; `0x9d74c` `0x983e0`; `0x9d764` `0x983f8`; `0x9d768` `0x983fc`; `0x9d850` `0x984e4`; `0x9d8bc` `0x98550`; `0x9da00` `0x98694`; `0x9dbb0` `0x98844`; `0x9dbcc` `0x98860`; `0xa718c` `0xa15a4`; `0xa82c0` `0xa2598`; `0xa82f4` `0xa25cc`; `0xa845c` `0xa2734`; `0xa9594` `0xa386c`; `0xaa3a8` `0xa4680`; `0xd1edc` `0xcad80`; `0xdda0c` `0xd61c8`; `0xdf904` `0xd8000`; `0xdf918` `0xd8014`; `0x121440` `0x11833c`. Not matched by the pass: `0x53478`.

**osos-runtime-capabilities.md** (10 of 11 matched): `0x31340` `0x30fe0`; `0x40000` `0x3f99c`; `0x40090` `0x3fa2c`; `0x87984` `0x834f4`; `0x87994` `0x83504`; `0x93974` `0x8ea68`; `0x156000` `0x14cac4`; `0x177000` `0x16af50`; `0x327000` `0x30eb6c`; `0x328638` `0x3100d8`. Not matched by the pass: `0x170000`.

**podcasts-on-3-1-1.md** (49 of 49 matched): `0x3d290` `0x3cd38`; `0x3d304` `0x3cdac`; `0x3d398` `0x3ce40`; `0x3d834` `0x3d2dc`; `0x3d8ec` `0x3d394`; `0x4cff0` `0x4b6c0`; `0x4d208` `0x4b8d8`; `0x6bb00` `0x69124`; `0x6bb34` `0x69158`; `0x6bba8` `0x691cc`; `0x6bc30` `0x69254`; `0x71880` `0x6e758`; `0x92310` `0x8d578`; `0x92314` `0x8d57c`; `0x93634` `0x8e728`; `0x93788` `0x8e87c`; `0xa80ac` `0xa2384`; `0xa8114` `0xa23ec`; `0xa81a8` `0xa2480`; `0xa8a2c` `0xa2d04`; `0xb5f88` `0xafae4`; `0xb5f98` `0xafaf4`; `0xb62e0` `0xafe3c`; `0xb6340` `0xafe9c`; `0xb63b4` `0xaff10`; `0xb63d4` `0xaff30`; `0xb6418` `0xaff74`; `0xb6a50` `0xb05ac`; `0xb6a64` `0xb05c0`; `0xb6ad8` `0xb0634`; `0xb6b1c` `0xb0678`; `0xb6c14` `0xb0770`; `0xb6e34` `0xb0990`; `0xb6e54` `0xb09b0`; `0xb6ec4` `0xb0a20`; `0xb7378` `0xb0e9c`; `0xb7380` `0xb0ea4`; `0xb73a4` `0xb0ec8`; `0xb8880` `0xb2114`; `0xdc728` `0xd4fa4`; `0xdc76c` `0xd4fe8`; `0xdc848` `0xd50c4`; `0xdc8a4` `0xd5120`; `0xe0e5c` `0xd94f0`; `0xe0e60` `0xd94f4`; `0xe0e7c` `0xd9510`; `0xe1e30` `0xda4c4`; `0xe1e44` `0xda4d8`; `0x11561c` `0x10c518`.

**settings-items.md** (29 of 30 matched): `0x1b6e8` `0x1babc`; `0x1b6f8` `0x1bacc`; `0x1baac` `0x1be80`; `0x43d3c` `0x434ec`; `0x4df74` `0x4c538`; `0x731b4` `0x6fdc4`; `0x73278` `0x6fe88`; `0x732d0` `0x6fee0`; `0x73d8c` `0x7099c`; `0x73ddc` `0x709ec`; `0x75584` `0x71c00`; `0x755c4` `0x71c40`; `0x755d8` `0x71c54`; `0x77750` `0x73c80`; `0x7ce30` `0x78fd0`; `0x7f42c` `0x7b5a0`; `0x91404` `0x8c664`; `0xa79d8` `0xa1cb0`; `0xbe310` `0xb7898`; `0xcc164` `0xc5230`; `0xcd588` `0xc660c`; `0xcd614` `0xc6698`; `0xcf744` `0xc86cc`; `0xcf778` `0xc8700`; `0xd129c` `0xca14c`; `0xd3c34` `0xcc988`; `0xe52cc` `0xdd88c`; `0xe55cc` `0xddb8c`; `0xe57bc` `0xddd7c`. Not matched by the pass: `0x23a48`.

**strings-and-menu-items.md** (17 of 17 matched): `0x1b848` `0x1bc1c`; `0x33bf0` `0x3388c`; `0x39a84` `0x39720`; `0x39b2c` `0x397c8`; `0x72a88` `0x6f6a0`; `0x72e84` `0x6fa9c`; `0x7321c` `0x6fe2c`; `0x732d0` `0x6fee0`; `0x73ddc` `0x709ec`; `0x74504` `0x70cd4`; `0x75584` `0x71c00`; `0x755d8` `0x71c54`; `0x75d98` `0x723d0`; `0x77368` `0x73898`; `0x77750` `0x73c80`; `0xcf744` `0xc86cc`; `0xf2da0` `0xeac48`.

**tcmd-bytecode.md** (42 of 54 matched): `0x20370` `0x206f0`; `0x206ec` `0x20a6c`; `0x75d98` `0x723d0`; `0x8cd34` `0x88070`; `0x8f94c` `0x8abac`; `0x8fa90` `0x8acf0`; `0x8fa98` `0x8acf8`; `0x8fc98` `0x8aef8`; `0x8fcf8` `0x8af58`; `0x8fe68` `0x8b0c8`; `0x8feb4` `0x8b114`; `0x90770` `0x8b9d0`; `0x907d8` `0x8ba38`; `0x907e0` `0x8ba40`; `0x9081c` `0x8ba7c`; `0x9094c` `0x8bbac`; `0x90954` `0x8bbb4`; `0x90988` `0x8bbe8`; `0x949d0` `0x8fa5c`; `0x951c8` `0x90254`; `0x95374` `0x90400`; `0x95484` `0x90510`; `0x97ac8` `0x92adc`; `0xc5520` `0xbea10`; `0xc560c` `0xbeafc`; `0xc8dc8` `0xc213c`; `0xe033c` `0xd89d0`; `0xe0498` `0xd8b2c`; `0xe04e8` `0xd8b7c`; `0xe0c28` `0xd92bc`; `0xe1808` `0xd9e9c`; `0xe2120` `0xda7b4`; `0xe2d40` `0xdb3d4`; `0xe2dac` `0xdb440`; `0xe7658` `0xdfbf0`; `0x1247c0` `0x11b720`; `0x12d950` `0x1248c8`; `0x12da6c` `0x1249e4`; `0x12e168` `0x1250e0`; `0x12e948` `0x1258c0`; `0x33bf14` `0x323974`; `0x355d30` `0x33da3c`. Not matched by the pass: `0x203b8`, `0x206d8`, `0x94dc0`, `0x1dfdf0`, `0x1dfe48`, `0x1e03d0`, `0x1e03d4`, `0x1e10ec`, `0x32de04`, `0x331c44`, `0x33b770`, `0x345d68`.

**up-next-queue.md** (45 of 49 matched): `0x1b758` `0x1bb2c`; `0x1b964` `0x1bd38`; `0x1bba4` `0x1bf78`; `0x3a590` `0x3a22c`; `0x3a5a8` `0x3a244`; `0x3a768` `0x3a404`; `0x46fac` `0x46128`; `0x472f0` `0x463f8`; `0x4736c` `0x46474`; `0x47ea4` `0x46fac`; `0x47f94` `0x4709c`; `0x47f98` `0x470a0`; `0x47fc4` `0x470cc`; `0x48878` `0x47980`; `0x48964` `0x47a6c`; `0x4e028` `0x4c5ec`; `0x515e0` `0x4f610`; `0x51608` `0x4f638`; `0x5378c` `0x514c8`; `0x6e400` `0x6b614`; `0x6e42c` `0x6b640`; `0x70e50` `0x6dd60`; `0x756a8` `0x71d24`; `0x79418` `0x7593c`; `0x7956c` `0x75a80`; `0x91404` `0x8c664`; `0x9771c` `0x92730`; `0x98b48` `0x93a78`; `0x9afbc` `0x95ebc`; `0x9d6cc` `0x98360`; `0x9d92c` `0x985c0`; `0x9dbcc` `0x98860`; `0xa718c` `0xa15a4`; `0xa82c0` `0xa2598`; `0xa9210` `0xa34e8`; `0xa9424` `0xa36fc`; `0xa96b8` `0xa3990`; `0xaa7d0` `0xa4aa8`; `0xb1cd4` `0xaba60`; `0xb1d24` `0xabab0`; `0xb200c` `0xabd98`; `0xb2218` `0xabfa4`; `0xc77d4` `0xc0bb4`; `0xdfa74` `0xd8170`; `0xe0de4` `0xd9478`. Not matched by the pass: `0x262e4`, `0x262fc`, `0x53478`, `0x94b7c`.

