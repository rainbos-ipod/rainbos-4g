# Research: the RainbOS core's address map on the Video

> **Findings only.** Measured read-only from Apple's Video 1.3 `osos` and the 4G mono's 3.1.1 `osos`, with prior art
> read as evidence. Nothing in this file is a design decision. It feeds
> [0181](https://github.com/rainbos-ipod/rainbos-tracker/blob/main/multi-model/0181-repos-sdk-and-catalog-for-several-models.md),
> which decides how the core and SDK serve several models.

Ticket: 0177 (map 0170), on the layout of [video-firmware-layout.md](video-firmware-layout.md) (ticket 0172).
Session 2026-12-13, read-only; no player attached. Marks as in
[other-portalplayer-projects.md](other-portalplayer-projects.md): **V** we checked it against Apple's image, **R**
reported by prior art and not checked by us. A note that says "inferred" reads a role from code we did not trace to
the end. Every address is an `osos` offset, which is also where the code runs (the alias at 0).

## Answer

**One map serves the 5G and the 5.5G.** The `osos` of `Firmware-13.6.3` (5G, the same file as `Firmware-20.6.3`)
and of `Firmware-25.6.3` (5.5G) hold the same bytes from `0x0` to the end of Apple's code at `0x7358c4`; only the zero
padding after it differs (`0x13c` bytes on the 5G, `0x73c` on the 5.5G). So every address below is the same on all
three builds. **V** (byte comparison of the extracted images, this session).

**Of the core's 204 entries, 109 have a Video address checked against the image.** 59 of those came from prior
art's addresses (49 from iPod5.5Firm, 5 from ipod-enhanced, 5 from both) and 50 are new, found here by matching
3.1.1's code against 1.3's. 4 more have only iPod5.5Firm's word for them. 33 entries the Video needs were not found
in this pass. 51 entries serve features the Video already has (Quick Scroll, Album Art, Gapless, Long Names, Lyrics)
and were not looked for, 16 of them with a lead from iPod5.5Firm; 5 other entries were not looked for and 2 have only
a lead. The counts by group are in [coverage](#coverage).

**1.3 is the same code base as 3.1.1, two years on.** Most library code survives with the same shape: the
database, the play lists, the string pools, the shuffle, the MP4 parser, the EQ loader and the script VM's value
handling all match instruction for instruction once registers and structure offsets are allowed to differ. What
changed is around them, and it costs the core more than new addresses:

- **Files are objects, not descriptors.** `0x120ee0` opens `(volume, path, mode, block bytes)` and returns a
  pointer to a C++ file object; read, write, seek and close take that pointer. The volume is a small number, 0 in
  Apple's own path records, so there is no "current volume" call. The directory calls were not found.
- **Script IDs collide.** On 1.3 the TCmd program's implicit functions run from ID 3961 (`0xf79`) to 5009 and its
  native globals from 5010 to 5092 (V: the lookup's range table at `0x4fd740`, and ipod-enhanced's
  `script_globals.py`, R). RainbOS's extension IDs from `0x1000` (4096) and list IDs from `0x1040` land inside
  Apple's functions. The base must move above 5092.
- **Hook sites hold other registers and other instructions.** The core's stubs replay the instruction they
  replace; on 1.3 several of those differ (`add r0, sp, #0x60` for `#0x64`, `ldr r0, [sp]` for `ldr r0, [sp, #4]`),
  and the global lookup's exit, the hold-Select add and the unmount have different shapes. Each stub must be
  re-written against 1.3, and `build.py`'s fixes re-encoded with 1.3's registers.
- **Structure offsets moved.** The music manager's database pointer moved from `+0xa70` to `+0xcf8`, the order
  caches start at `+0x2fc` not `+0x264`, the EQ block's flags are bytes at `0x40000fe4`, the wheel driver shifts its status
  right by 26 where 3.1.1 shifts by 27, the heap object has a different layout. Every offset in `core/*.c` needs its own check.
- **The UI layer is different.** 3.1.1's natives are thunks through vtable offsets; 1.3's vtables hold absolute
  addresses and its classes are new. The screen-controller natives `list.c` calls were not found, and all resource
  IDs differ (1.3's are in the `0x5f00` to `0x761d` range and negative numbers).
- **The crash screen cannot draw the same way.** 3.1.1's crash screen writes the LCD bridge at `0x70003000`; the
  Video's LCD sits behind the Broadcom BCM2722 (R, iPod5.5Firm `cover-flow.md`; Rockbox).

## How it was done

- The three `osos` images were cut from the stock binaries in `~/ipod-research/video/stock/` and
  `~/ipod-research/4g-mono/stock/Firmware-4.3.1.1` with the offsets 0172 measured (`0x4600` and `0x5000` for the
  Video, `0x4600` for the 4G), into a scratch folder outside every repository, since deleted.
- Capstone 5.0.7 (pip, in a venv in the scratch folder) disassembled both images whole. Ghidra is not installed.
- A function matcher paired 3.1.1's functions (7,588 `bl` targets) with 1.3's (12,442): unique bodies first
  (exact, then with branch offsets, literals and immediates masked), then unique sets of literal constants and
  strings, then by aligning each matched pair and pairing the callees at aligned `bl`s, then by filling gaps between
  matched neighbours in link order. It paired 1,774 functions. Its output was a lead: it mismatched branch veneers
  and some small functions, so no row rests on it alone. Each row marked V was read side by side against 3.1.1.
- Where the matcher had nothing, 1.3 was searched for 3.1.1's instruction pattern (for example the global lookup's
  not-found store of `0x80000001`, the new-function's 0x54-byte allocation, the shuffle's swap loop), for its
  constants (`0x8000023a`, `'VMax'`, `0x40000fe4`), or from iPod5.5Firm's and ipod-enhanced's named addresses, then
  checked the same way.
- iPod5.5Firm is GPL-2.0-or-later: only its addresses and descriptions were used, as leads. ipod-enhanced (MIT)
  was read for its 5.5G target's addresses; none of its code was copied.

## The map

Columns: the core's name for the entry (from `sdk/apple.ld`, `core/build.py`, `core/hooks.S` and `core/*.c`; names
without an `apple_` or `site_` prefix are this note's), its 3.1.1 address, its 1.3 address, where the 1.3 address
came from (**5F** iPod5.5Firm, **IE** ipod-enhanced, **new** found here), and the mark. "none" means 1.3 has no
counterpart or it was not found; the note says which.

### Core hook sites (build.py `HOOKS`) and what they sit in

| Entry | 3.1.1 | Video 1.3 | Source | Mark | Notes |
| --- | --- | --- | --- | --- | --- |
| `hook_boot` | `0xd31b8` | `0xb4a68` | 5F | V | the database load 0xb4a64 (5F), after its push: mov r4, r0, r0 the library; same prologue as 0xd31b4 |
| `site_parse_start` | `0xd31b4` | `0xb4a64` | 5F | V | the load's first instruction |
| `parse_driver` | `0xd31b4` | `0xb4a64` | 5F | V | see hook_boot |
| `hook_import` | `0xb7420` | `0xafd1c` | 5F | V | the iTunesDB importer 0xaf930's exit: add r0, sp, #0x60 (stock 3.1.1 has #0x64), then the file close 0x8f184 |
| `hook_event` | `0x7cdec` | `0x151738` | new | V site, R task | the event loop 0x151714 after its receive 0x151bc4: ldr r5, [r4, #0x20] (3.1.1: ldr r4, [r5, #0x20]); which tasks run it not checked |
| `site_event` | `0x7cdf0` | `0x15173c` | new | V | cmp r5, #0: the handler table is in r5, not r4 |
| `event_loop_fn` | `0x7cdc4` | `0x151714` | new | V | see hook_event |
| `hook_lookup` | `0x94b7c` | `0xd63d0` | IE | V | the global lookup 0xd6220 (same body as 0x949d0) at its not-found exit: mov r1, #0x80000001; slot r8, found flag pointer r4, r5 0; two paths reach it, the tag check at 0xd6238 with r0 still tagged and the search's end with r0 untagged, and r6 is not set on the first; the stub must be rewritten |
| `global_lookup_fn` | `0x949d0` | `0xd6220` | IE | V | inline tag test replaces the call 0x12f410 |
| `global_lookup_tag` | `0x12f410` | none | new | V | inlined in 0xd6220 |
| `hook_resource` | `0x755d8` | `0x21f2a4` | 5F, IE | V | the chain lookup 0x21f254 at its exit: ldr r0, [sp] (3.1.1 keeps the result at sp + 4); r5 the type, r6 the ID; vtable slot + 0x5c, not + 0x50 |
| `resource_lookup_fn` | `0x75584` | `0x21f254` | 5F, IE | V | (provider, type, ID); 5F agrees |
| `hook_eq_precut` | `0x1059bc` | `0x23ff74` | 5F | V | the EQ loader 0x23fe3c (5F) before it marks the block ready: mov r0, #1, then strb r0, [r6, #1]; r6 the block 0x40000fe4, r7 the engine object; the block's lock, ready and stage flags are bytes, not words, so eq.c's block layout must be re-measured |
| `eq_loader` | `0x105884` | `0x23fe3c` | 5F | V | as 0x105884: waits on the lock, copies five stages, negates a1 and a2 |
| `hook_artists_recount` | `0xe049c` | `0x1e97c0` | new | V | after its push: mov r4, r0 |
| `hook_about_version` | `0x766c4` | `0x9eeac` | 5F, IE | V | the About version 0x9ee70: 0x188edc then 0x188d94 have formatted the version as a C string at sp + 0x24 in a 100-byte buffer; mov r2, #0xff (the same instruction as 3.1.1) |
| `site_about_version_counted` | `0x766d4` | `0x9eebc` | 5F, IE | V | 0x92948 has copied it to a counted string at sp + 0x88; mov r1, r4, before 0x934c4 |
| `about_fmt` | `0x128b4c` | `0x188edc` | 5F | V | formats the version (then 0x188d94 adds the stage letter, 5F) |
| `about_conv` | `0x465d0` | `0x92948` | 5F | V | C string to counted string |
| `hook_dsp_out` | `0x115c1c` | `0x24ac30 (candidate)` | 5F | V site, role inferred | the decoder step 0x24ab48 (5F) has run the EQ call 0x2403c4 at 0x24ac2c on the buffer in sl, r7 bytes; ldrb r0, [r4, #0x84] follows. On 3.1.1 the hook is on the CPU's output worker; which core runs 0x24ab48 on the Video, and whether every codec passes here, is not checked |
| `dsp_chain` | `0x115b68` | `0x24ab48` | 5F | R | 5F: the decoder step that calls the EQ for each 0x100 frames |
| `hook_unmount` | `0xbb804` | `0xb0400 (candidate)` | new | V | disk mode's unmount loop 0xb03fc: same loop as 0xbb7fc (unmount call until it stops answering -0x1d, 1 ms sleep 0xa62b4) but with volume 0 and no volume lookup, so 3.1.1's site (mov r4, r0 after the lookup) has no twin; the first instruction after the push, mov r0, #0, serves |
| `unmount_fn` | `0xbb7fc` | `0xb03fc` | new | V | as above |
| `hook_hold` | `0xb1cd4` | `0xadbb8` | 5F | V site, mechanism inferred | push {r4, lr}, not 3.1.1's push {r1-r7, lr}; the stand-in r0 that makes 3.1.1's add return at once does not carry over, since 0x9bb98 reads the browser before any check |
| `hold_add_resume` | `0xb1cd8` | `0xadbbc` | 5F | V | after the push |
| `vector_undef` | `0x4` | `0x4` | new | V | b 0x1a8 (0xea000067); Apple's handler calls 0x90494 with kind 1, as 3.1.1's calls 0x3b604 |
| `vector_prefetch` | `0xc` | `0xc` | new | V | b 0x1c0 (0xea00006b), kind 3 |
| `vector_data` | `0x10` | `0x10` | new | V | b 0x1d8 (0xea000070), kind 4 |

### Files, memory and resources

| Entry | 3.1.1 | Video 1.3 | Source | Mark | Notes |
| --- | --- | --- | --- | --- | --- |
| `apple_current_volume` | `0xa2b60` | none | new | V | none: Video open takes a volume number; Apple's path records hold 0 (0xe468c), 0xa449c passes it |
| `apple_open` | `0xa33d4` | `0x120ee0` | 5F | V | (vol, path, mode, block bytes); call-graph from 4G caller 0x93974 to Video 0xa44d8; 0xa449c maps mode 1 read, 2 or 3 read-write; returns a file object pointer, not a small fd; 5F chain agrees |
| `apple_read` | `0xa34a8` | `0x120f9c` | 5F | V | (file, buf, len) -> bytes or negative; calls the file class read 0x225594 |
| `apple_write` | `0xa38e4` | `0xbfe74` | new | V | (file, buf, len); calls 0x225aec |
| `apple_close` | `0xa2188` | `0xbfe20` | new | V | (file); calls the object's vtable +4 |
| `apple_opendir` | `0xa3790` | none | - | not found | not found; the Video opens files by volume number and has no fd table like 3.1.1's 0x62d08, so its directory calls must be traced from a caller such as the games list (5F 0x24dce8) |
| `apple_readdir` | `0xa2970` | none | - | not found | as apple_opendir |
| `apple_closedir` | `0xa2a90` | none | - | not found | as apple_opendir |
| `apple_seek` | `0xa3588` | `0x121004` | 5F | V addr, R whence | (file, ?, pos low, pos high, whence on the stack); calls the file class seek 0x2258a4; 5F gives whence 0 start, 1 current, 2 end |
| `apple_file_tell` | `0x39d90` | `0x8f2f8` | new | V | same shape as 0x39d90: the flag at file + 5, the 64-bit position at + 0x28 (3.1.1: + 0x20); this is the layer of 5F's C file functions (0x8f38c open, 0x8f184 close) |
| `apple_resource` | `0x72a88` | `0x21f3dc` | 5F | V | same shape as 0x72a88: context from 0x101800, [+0x30], then the chain lookup 0x21f254 |
| `apple_alloc` | `0xd97b8` | `0x11ca20` | 5F | V | (bytes, flags); 0x25a974 is the flag-2 wrapper (5F) |
| `apple_free` | `0xd9a50` | `0x25a8f4` | new | V | cmp r0,#0; movne r1,#2; bne 0x11ab70: same as 0xd9a50 |

### The script engine and the list natives (list.c)

| Entry | 3.1.1 | Video 1.3 | Source | Mark | Notes |
| --- | --- | --- | --- | --- | --- |
| `apple_new_function` | `0x12e894` | `0xcf288` | new | V | same shape as 0x12e894: alloc 0x54 bytes (0x120cbc), init 0x1278d8 with six arguments, free 0x11c794 on failure |
| `apple_store_ref` | `0xe7658` | `0x15ffd8` | IE | V | ldr [r0]; cmp r0,r1; beq; release 0x15fe94; store; tail call retain 0x15ff14, as 0xe7658 (release 0x4faa0, retain 0x8b180); 0x4faa0 to 0x15fe94 by call graph |
| `apple_find_global` | `0x94bd0` | `0xfc140` | new | V | same body as 0x94bd0: the lookup, then 0xcf0dc when not found |
| `apple_call` | `0x12e068` | `0xd466c` | new | V | same body as 0x12e068: context [0x108c8788 + 0x2c], frame of nargs + 2 (0xcbb18), pushes with 0x11a2c8, runs 0x122b28 |
| `apple_title` | `0x1b848` | none | 5F lead | not found | 3.1.1's natives are thunks through vtable offsets (slot 0xb8 here); the Video's vtables hold absolute addresses and their slots differ. The screen controller's class must be found first; 5F's JS browser member-pointer table at 0x4fcd58 is a lead for the browse class only |
| `apple_title_save` | `0x1ba10` | none | - | not found | as apple_title (3.1.1 slot 0xc4) |
| `apple_clear_key` | `0x1b9e0` | none | - | not found | as apple_title (slot 0xec) |
| `apple_on_key` | `0x1b964` | none | - | not found | as apple_title (slot 0xe4) |
| `apple_on_enter` | `0x1b924` | none | - | not found | as apple_title (slot 0x124) |
| `apple_on_return` | `0x1ba9c` | none | - | not found | as apple_title (slot 0x138) |
| `apple_list_header` | `0x1bad8` | none | - | not found | as apple_title (slot 0xac) |
| `apple_list_row` | `0x1b758` | none | - | not found | as apple_title (slot 0x10c) |
| `apple_artists_count` | `0xe0498` | `0x1e97bc` | new | V | the JS browser's Artists count: 0x9dec4 (5F: builds the Artists list), count + 1 at + 0xcc (3.1.1: + 0x150c), then vtable + 0x54 with 'VMax' 0x6385 (3.1.1: + 0x48) |
| `apple_browse_mode` | `0xe2dac` | `0x1e7628` | 5F | V | same switch on 0 to 6 as 0xe2dac; 5F: Artists uses mode 1 |
| `apple_view_find` | `0x5d4e4` | `0x222dd0` | 5F | V | the type test through the view's vtable, slot + 0x14 (3.1.1: + 0x10); 5F: slot + 0x14 is a type test |
| `apple_list_select` | `0xc60ac` | none | - | not looked for | not looked for in this pass |

### Music database and Album Artists

| Entry | 3.1.1 | Video 1.3 | Source | Mark | Notes |
| --- | --- | --- | --- | --- | --- |
| `apple_read_string_element` | `0xb8880` | `0x10db84` | 5F | R, address V by 5F | 5F: reads an mhod string into a pool (reader, 1, type, pool, slot, 1); a wrapper with six arguments where 3.1.1's takes five |
| `apple_pool_text` | `0x76c90` | `0x9f0c4` | 5F | V | matched body (ratio 0.96) |
| `apple_hold_pools` | `0x98b48` | `0xa7200` | 5F | V | matched body (ratio 0.89); 5F: lock of the string pools |
| `apple_release_pools` | `0xdfa74` | `0xb9f20` | 5F | V | matched body (ratio 0.89); 5F: unlock |
| `apple_browse_list` | `0x6bdac` | `0x9bb98` | 5F | V call site, role inferred | (browser): what 0xadbb8 passes as the list; 5F calls it the browser's track database |
| `apple_browse_node` | `0x6e4ac` | `0x9c8e4` | 5F | V | same body as 0x6e4ac; the root at + 0x28 (3.1.1: + 0x24), its count at + 0x30 (+ 0x2c); 5F agrees |
| `apple_browse_keep` | `0x4e028` | `0x1142a8` | 5F | V | the browse filter, aligned from 3.1.1's caller 0x472f0 at Video 0x92c28; 5F: (browser, entry, 0), artist at + 0x228 |
| `apple_record_artist` | `0x78604` | `0x9f904` | 5F | V | matched body (ratio 0.85); 5F: the Artist text of a track |
| `apple_browse_nth` | `0x6e400` | `0x9c838` | 5F | V | same body as 0x6e400 (ratio 0.98); 5F agrees |
| `site_import_tracks` | `0xb6748` | `0xd7888` | 5F | V | the track reader (5F), called once per load; first instruction push |
| `site_import_kind` | `0xb6c14` | `0xd7e3c` | 5F | V | cmp r5, #0x1f: the kind is in r5 and the switch covers 32 kinds (3.1.1: cmp r0, #0x11 in r0); the frame keeps the header length at sp + 0x410, the total at + 0x414 and the kind at + 0x418, as 3.1.1 |
| `site_import_skip` | `0xb6ec4` | `0xd81ec` | 5F | V | the skip of an element the reader does not keep: the same frame words, then the skip 0xdc6a8 (3.1.1: 0x316ac); 5F: types 10, 15, 18, 21, 22, 24, 25 and 27 to 31 come here; the default case 0xd8204 skips too |
| `site_artist_row_name` | `0x6e60c` | `0x9cabc` | 5F | V address, role inferred | 5F: the artist name of row i (library + 0xc48, artists' pool db + 0xe0); the entry, push {r4, lr}, not 3.1.1's mov r3, #0 |
| `site_artist_count` | `0x71598` | `0x9dedc` | new | V | the Artists count reads [r4 + 0xc50] here, in 0x9dec4; other readers of + 0xc50 not listed |
| `site_artist_choose` | `0xc55b0` | `0xb263c` | 5F | V | 0xb2620 (5F: selects a row) compares the row with the count [r4 + 0xc50] (3.1.1: + 0xa90): cmp r0, r1 |
| `site_keep_artist` | `0x4e0c8` | `0x114358` | 5F | V | the filter 0x1142a8 has read the track's artist with 0x9f904 (text at [sp + 8], units at [sp + 4], as 3.1.1): ldrh r3, [r8, #0x28]; the chosen artist is at browser + 0x228 (5F), 3.1.1's manager + 0x270 |

### Shuffle fixes and Album Mix

| Entry | 3.1.1 | Video 1.3 | Source | Mark | Notes |
| --- | --- | --- | --- | --- | --- |
| `shuffle_bug3_loop` | `0x4b884` | `0x946c8` | 5F | V | the album shuffle in 0x94440 (5F's music shuffle; 3.1.1's 0x4b5cc): the same loop to 0x946fc, swapping work[k] with work[j] counted from the album's start, so Bug 3 is there; the work list is in r6, not r5, and the str moved below the sub |
| `shuffle_random_index` | `0xa6e28` | `0xe5978` | 5F | V | random index (5F): guarded one-time seed at [0x1081e044] bit 0, state 0x1081e048, Park-Miller in 0xaf4b4, n cut to 16 bits |
| `shuffle_bug2_seed` | `0xa6e34` | `0xe59a0` | 5F | V code, R effect (5F) | the seed call bl 0xa501c (to 0x55c, A xor B << 16 of 0x60006038), stored unchecked at [r4 + 8], so a seed of 0, 0x7fffffff or 0x80000001 can stop the generator as on 3.1.1 |
| `shuffle_seed_read` | `0x93f1c` | `0x55c` | 5F | V | via the branch 0xa501c |
| `site_shuffle_albums` | `0xd0b30` | `0xb4124` | 5F | V | starting a shuffled play list, 0xb40c4 (5F): the Video loads + 0x92 into r2 first (0xb411c) and + 0x93 into r3 second (0xb4120), the reverse of 3.1.1, so the site that sees both is mov r0, r4 before bl 0x94440; the hidden + 0x93 mode reaches the shuffle as on 3.1.1 |

### EQ: pre-cut, fast EQ and Custom EQ

| Entry | 3.1.1 | Video 1.3 | Source | Mark | Notes |
| --- | --- | --- | --- | --- | --- |
| `eq_veneer` | `0x208f0` | `0x845ac` | new | V | ldr pc, [pc, #-4] to the fast-RAM EQ 0x40000ed0 (5F: image copy at 0x71706c) |
| `eq_veneer_lit` | `0x208f4` | `0x845b0` | new | V | the word 0x40000ed0 that fast EQ would repoint |
| `eq_iram_a_img` | `0x33c348` | `0x7163b0..0x716508` | 5F | R | 5F: one biquad stage at 0x7163b0 (fast RAM 0x40000214) and the scaling copies at 0x7164c8 and 0x7164e8; sizes and the copy's base not measured |
| `eq_iram_b_img` | `0x33c8e0` | `0x71706c` | 5F | R | 5F: the EQ entry, fast RAM 0x40000ed0 |
| `eq_iram_block` | `0x33bf14` | none | - | not looked for | not looked for in this pass |
| `site_eq_presets_made` | `0x98134` | `0xa6da8` | 5F | V | 0xa6d34 (5F) has made Apple's presets (0xa6bd0) and the unnamed one (0xd83d0) and set + 0xbf2: mov r0, r5, as 3.1.1's 0x98134; r4 the library, presets from + 0xbec |
| `apple_eq_preset_add` | `0xbaa5c` | `0xd83d0` | 5F | V | same body as 0xbaa5c (ratio 0.96); 5F agrees |
| `apple_eq_preset_find` | `0x64504` | `0xe07f4` | 5F | V | same body as 0x64504; the preset list at + 0xbec (3.1.1: + 0xbbc); 5F agrees |
| `apple_eq_preset_choose` | `0xc5cf0` | none | 5F lead | not found | not found; 5F's 0x9bf6c copies a preset's values and 0xace48 applies values, which is a lead |

### WAV fix

| Entry | 3.1.1 | Video 1.3 | Source | Mark | Notes |
| --- | --- | --- | --- | --- | --- |
| `wav_bytes_left` | `0x4f09c` | none | - | not found | not found: no decoder in 1.3 has 3.1.1's 0x4f05c shape (bytes left = end - position + slot); the WAV header parsers are at 0xd55dc and 0x159fd4 ('WAVE'), and the decode path must be traced from there |

### Long audiobook fixes

| Entry | 3.1.1 | Video 1.3 | Source | Mark | Notes |
| --- | --- | --- | --- | --- | --- |
| `ab_mdhd_case` | `0x13576c` | `0x22bbd8` | new | V | the MP4 parser's mdhd case: reads 0x18 bytes with 0x228a68, version byte at 0x22bbe8, timescale to track + 0x40 and duration to + 0x44, as 3.1.1 |
| `ab_mdhd_branch` | `0x135774` | `0x22bbf0` | new | V | bne 0x22bc5c: any version but 0 is refused, so the version 1 limit is there |
| `ab_mdhd_refuse` | `0x1357e0` | `0x22bc5c` | new | V | mvn r0, #3 (-4), shared with the hdlr case as on 3.1.1 |
| `ab_mdhd_fail` | `0x1357e4` | `0x22bc60` | new | V | the -4 return path; 3.1.1's short-read failure has its own exit |
| `ab_mdhd_loop` | `0x135848` | `0x22bc3c` | new | V | after the version 0 path: add r6, r6, #0x18, b 0x22bcc0 (bytes counted in r6, not r9) |
| `ab_parser_read` | `0x141be0` | `0x228a68` | new | V | (file, buffer, bytes); 81 callers in each build |
| `udiv64` | `0x13f08` | `0x7a924` | new | V | matched body (ratio 0.90) |
| `ab_chapter_reader` | `0x11561c` | `0x22a680` | new | V | the chapter reader, same body as 0x11561c: the 127-chapter cap and the integer timescale / 1000 are both there |
| `ab_chapter_store0` | `0x115678` | `0x22a6e4` | new | V | str r6, [r8, #0x20]: the first start, 0 (3.1.1: str r7, [r5, #0x20]) |
| `ab_chapter_cap1` | `0x1156cc` | `0x22a738` | new | V | cmp r0, #0x7f |
| `ab_chapter_cap2` | `0x1156d8` | `0x22a73c` | new | V | rsbgt r7, r5, #0x7f |
| `ab_chapter_ms_site` | `0x1156ec` | `0x22a74c` | new | V | the conversion: [r8 + 0x14] / 1000 through 0x7d024, then float calls to 0x22a770 (3.1.1: 0x1156ec to 0x115708) |
| `ab_chapter_ms_resume` | `0x11570c` | `0x22a774` | new | V | add r6, r6, r0 |
| `ab_chapter_store` | `0x115714` | `0x22a77c` | new | V | add r0, r8, r0, lsl #2 then str r6, [r0, #0x20] at 0x22a784, one instruction apart |
| `ab_chapter_copy_fn` | `0x105aa8` | `0x22a144` | IE | V | copies the parser's starts for the track, same body as 0x105aa8; the parser's object is 0x149fa2a4 (3.1.1: 0x1451e030) |
| `ab_chapter_copy` | `0x105ac8` | `0x22a164` | new | V | mov r1, #0, the loop |
| `ab_track_copy_fn` | `0x131f20` | `0x278018` | IE | V | same body as 0x131f20 |
| `ab_track_copy_cap` | `0x131f38` | `0x278034` | new | V | mov r2, #0x7f |
| `ab_track_copy_lit` | `0x131f5c` | `0x278054` | new | V | the table 0x149f7968 (3.1.1: 0x14514ee0) |
| `ab_player_getter` | `0xdc76c` | none | - | not found | not found: no Video function with 3.1.1's cmp r4, #0x80 / movhi r4, #0x80 pair |
| `ab_player_cap` | `0xdc808` | none | - | not found | as above |
| `ab_player_lit` | `0xdc840` | none | - | not found | as above |
| `ab_aac_seek_ms1` | `0x351bdc` | none | - | not found | not found: 3.1.1's fast-RAM AAC seek words (0x351bdc ldr r0, [r4, #0xd0c] after str r0, [r4, #0xcd4]) occur nowhere in the Video image |
| `ab_aac_seek_div1` | `0x351be8` | none | - | not found | as above |
| `ab_aac_seek_ms2` | `0x3514bc` | none | - | not found | as above |
| `ab_aac_seek_div2` | `0x3514c4` | none | - | not found | as above |
| `ab_cache_read_fn` | `0x57adc` | none | - | not found | not found; 1.3 reads through the C++ file class's block cache (5F 0x2255b0) and the TrackCacheReadTask (5F 0x9483c), and 3.1.1's 32 KiB-segment read 0x57adc has no twin found |
| `ab_cache_read_site` | `0x57b98` | none | - | not found | as above |
| `ab_cache_disk` | `0x57bc0` | none | - | not found | as above |
| `ab_cache_eof` | `0x57c94` | none | - | not found | as above |
| `ab_cache_copy` | `0x57ba8` | none | - | not found | as above |

### Now Playing list fix and Up Next

| Entry | 3.1.1 | Video 1.3 | Source | Mark | Notes |
| --- | --- | --- | --- | --- | --- |
| `np_position_fn` | `0x7205c` | `0x9e57c` | 5F | V | entry to position, same body as 0x7205c (5F: the play position of an item) |
| `np_find_id_fn` | `0x65394` | `0x9a690` | new | V | ID to entry, same body as 0x65394, the cache at + 0x184 (3.1.1: + 0x13c) |
| `np_build_order_fn` | `0x3a768` | `0x1120bc` | 5F | V | builds an order cache, same body as 0x3a768; caches at + 0x2fc + 4 x order (3.1.1: + 0x264), orders below 0x31 (3.1.1: 0x27), the root at + 0x28 (3.1.1: + 0x24); 5F calls it the cached track list of a slot |
| `apple_list_build_order` | `0x3a768` | `0x1120bc` | 5F | V | as above |
| `apple_list_resolve_order` | `0x9afbc` | `0xeae38` | new | V | matched body (ratio 0.71), called from 0x9c838 |
| `apple_list_valid` | `0xaa4f4` | `0xad56c` | new | V | matched body (ratio 0.83); every list function above calls it first |
| `apple_list_free_cache` | `0x53a4c` | `0x964ec` | new | V | matched body (ratio 0.67) |
| `apple_hold_add` | `0xb1cd4` | `0xadbb8` | 5F | V | (browser, row): 5F's Add to On-The-Go; a wrapper that gets the browse list from 0x9bb98 and tail-calls 0xcd494 (browser, row, list), which has 3.1.1's body: -0x29 when On-The-Go (+ 0xce0) is not valid, the 1,000-song limit, 0x2358fc to add |
| `site_hold_add` |  | `0xadbb8` | 5F | V | as hook_hold |
| `apple_append` | `0x47ea4` | `0x93504` | 5F | V | same opening as 0x47ea4; 5F: (item, track list, cursor, 0), links with 0xd6614 |
| `site_append` | `0x47ea4` | `0x93504` | 5F | V | apple_append's first instruction, push {r4-r8, lr} |
| `apple_add_row` | `0x472f0` | `0x92bbc` | 5F | V address, arguments inferred | 5F: 0x2358fc adds one row with it; the prologue differs from 0x472f0 (it asks 0x9bc6c for the library first), so the arguments need checking |
| `apple_add_all` | `0x48878` | `0x9388c` | 5F | V address, arguments inferred | 5F: 0x2358fc adds all rows with it; same caveat |
| `apple_count_all` | `0x4de7c` | none | - | not found | not looked for |
| `apple_play_order` | `0x79418` | `0xa00d0` | new | V | called where 3.1.1's 0xb1d34 calls 0x79418, before 0x2358fc |
| `apple_remove` | `0x515e0` | `0x95958` | new | V | matched body (ratio 0.93) |

### Chapters

| Entry | 3.1.1 | Video 1.3 | Source | Mark | Notes |
| --- | --- | --- | --- | --- | --- |
| `apple_chapter_count` | `0x3d67c` | none | - | not found | not found (the matcher's 0x90ce0 is a different function) |
| `apple_chapter_start` | `0x3d638` | none | - | not found | not found; the matcher's 0x90c74 has a different chapter object (flag at + 0xc, list at + 0x20) |
| `apple_chapter_name` | `0x3d198` | none | - | not found | Chapters is a Video extension (0175); not found in this pass |
| `apple_play_row` | `0xa781c` | none | 5F | R (lead only) | Chapters is a Video extension (0175); not found in this pass; lead: 5F: 0xabb98 (browser, row) starts a list at a row |
| `apple_play_seek` | `0xa9c14` | none | - | not found | Chapters is a Video extension (0175); not found in this pass |
| `apple_audio_chapters` | `0xa80ac` | none | - | not found | Chapters is a Video extension (0175); not found in this pass |
| `apple_audio_chapter` | `0xa81a8` | `0xac3c0` | new | V | same shape as 0xa81a8: the audio object's + 0x2a8 (3.1.1: + 0x2ac), the flag 0x20000000 test |
| `site_np_counter` | `0x74f0c` | none | - | not found | Chapters is a Video extension (0175); not found in this pass |
| `site_np_elapsed` | `0x74e74` | none | - | not found | Chapters is a Video extension (0175); not found in this pass |

### Core data and hardware the C code reads

| Entry | 3.1.1 | Video 1.3 | Source | Mark | Notes |
| --- | --- | --- | --- | --- | --- |
| `BUTTONS` | `0x10419c6c` | `0x1081d9b8` | new | V address, bits inferred | the wheel interrupt 0x281350 (3.1.1: 0x149638) stores the held buttons at 0x1081d998 + 0x20 (3.1.1: 0x10419c50 + 0x1c), but shifts the status right by 26, not 27, so the button bits differ from 3.1.1's and must be re-measured |
| `wheel_irq` | `0x149638` | `0x281350` | new | V | same body as 0x149638 |
| `wheel_cmd` | `0x1556c4` | `0x283ea4 area` | new | V constant | the command 0x8000023a (ask for the held buttons) appears at 0x2813b8 and 0x283ea4, as in 3.1.1 |
| `GLOBAL_SCOPE` | `0x1041bab4` | `0x108c880c` | new | V | the lookup 0xd6220 reads the scope at [0x108c8788 + 0x84], as 0x949d0 reads [0x1041ba30 + 0x84] = 0x1041bab4 |
| `HEAP control` | `0x103ca084` | `0x10870154` | 5F | V address, R layout | the allocator 0x11ca20 reads the heap object through 0x1081da00, made at 0x10870154 by 0xc2e0c; 5F gives free bytes + 0, used + 4, allocations + 8 and up to 10 regions, where 3.1.1 has free + 4, used + 8, allocations + 0xc, region count + 0x10 and three regions |
| `ATA_DEVICE` | `0x1041fb90` | none | 5F | R (lead only) | not looked for; 5F: 0x142e48 sends IDENTIFY into the buffer at the ATA object + 0xc |
| `cache_flush` | `0x6696c` | none | - | not looked for | not looked for in this pass |
| `disk_power` | `0x10ef6c` | none | - | not looked for | not looked for in this pass |
| `cache_blocks` | `0x49d40` | none | - | not looked for | not looked for in this pass |

### Features built into the Video (0175): not looked for

| Entry | 3.1.1 | Video 1.3 | Source | Mark | Notes |
| --- | --- | --- | --- | --- | --- |
| `site_list_wheel` | `0x86700` | none | - | not looked for | Quick Scroll is built into the Video (0175); not looked for. Timers and drawing are general API, so a port needs them anyway |
| `apple_list_event` | `0x8150c` | none | 5F | R (lead only) | Quick Scroll is built into the Video (0175); not looked for. Timers and drawing are general API, so a port needs them anyway; lead: 5F: 0x23b704, the browse lists' event method (vtable 0x677290 + 0x30) |
| `apple_list_draw` | `0x5cdc4` | none | - | not looked for | Quick Scroll is built into the Video (0175); not looked for. Timers and drawing are general API, so a port needs them anyway |
| `apple_list_to_top` | `0xab52c` | none | - | not looked for | Quick Scroll is built into the Video (0175); not looked for. Timers and drawing are general API, so a port needs them anyway |
| `apple_view_invalidate` | `0x9107c` | none | 5F | R (lead only) | Quick Scroll is built into the Video (0175); not looked for. Timers and drawing are general API, so a port needs them anyway; lead: 5F: 0x21ac04 marks a view's rectangle damaged |
| `apple_view_shown` | `0xe3ddc` | none | - | not looked for | Quick Scroll is built into the Video (0175); not looked for. Timers and drawing are general API, so a port needs them anyway |
| `apple_wheel_click` | `0x625f4` | none | 5F | R (lead only) | Quick Scroll is built into the Video (0175); not looked for. Timers and drawing are general API, so a port needs them anyway; lead: 5F: 0xa69dc, the click of the lists |
| `apple_ms` | `0x6c218` | none | - | not looked for | Quick Scroll is built into the Video (0175); not looked for. Timers and drawing are general API, so a port needs them anyway |
| `apple_timer_init` | `0x8bddc` | none | 5F | R (lead only) | Quick Scroll is built into the Video (0175); not looked for. Timers and drawing are general API, so a port needs them anyway; lead: 5F: 0x13d7c8 (owner, timer, 0, 0) |
| `apple_timer_period` | `0xcdd84` | none | 5F | R (lead only) | Quick Scroll is built into the Video (0175); not looked for. Timers and drawing are general API, so a port needs them anyway; lead: 5F: 0x151c24 (timer, ms), stops it first |
| `apple_timer_start` | `0xd2bd0` | none | 5F | R (lead only) | Quick Scroll is built into the Video (0175); not looked for. Timers and drawing are general API, so a port needs them anyway; lead: 5F: 0x151694 |
| `apple_timer_stop` | `0xd3aa0` | none | 5F | R (lead only) | Quick Scroll is built into the Video (0175); not looked for. Timers and drawing are general API, so a port needs them anyway; lead: 5F: 0x151c98 |
| `apple_gc_clip` | `0xc9c2c` | none | - | not looked for | Quick Scroll is built into the Video (0175); not looked for. Timers and drawing are general API, so a port needs them anyway |
| `apple_gc_new` | `0xf745c` | none | 5F | R (lead only) | Quick Scroll is built into the Video (0175); not looked for. Timers and drawing are general API, so a port needs them anyway; lead: 5F: 0x211ac8 makes a 0x44-byte context, 0x211c04 frees it |
| `apple_gc_view` | `0x66efc` | none | 5F | R (lead only) | Quick Scroll is built into the Video (0175); not looked for. Timers and drawing are general API, so a port needs them anyway; lead: 5F: 0x21a27c prepares a view's context, origin and clip |
| `apple_gc_colour` | `0xcac3c` | none | 5F | R (lead only) | Quick Scroll is built into the Video (0175); not looked for. Timers and drawing are general API, so a port needs them anyway; lead: 5F: 0x2106e4 sets the colour, 4 bytes R, G, B, A (3.1.1 takes 0xrrggbb) |
| `apple_gc_fill` | `0xa4a38` | none | 5F | R (lead only) | Quick Scroll is built into the Video (0175); not looked for. Timers and drawing are general API, so a port needs them anyway; lead: 5F: 0x211a00 fills a rectangle |
| `apple_gc_done` | `0x102318` | none | 5F | R (lead only) | Quick Scroll is built into the Video (0175); not looked for. Timers and drawing are general API, so a port needs them anyway; lead: 5F: 0x211c04 frees a context |
| `apple_text_width` | `0xd82a4` | none | 5F | R (lead only) | not looked for in this pass; lead: 5F: 0x2115a4 measures UTF-8 text (gc, text, width) |
| `apple_copybits` | `0xd6f6c` | none | 5F | R (lead only) | album art is built into the Video (0175); not looked for; lead: 5F: 0x1216a0, the blit core (source, target, source rect, target rect, colour, colour 2, mode, clip) |
| `site_np_string` | `0x7492c` | none | - | not looked for | album art is built into the Video (0175); not looked for |
| `site_view_draw` | `0x5cd58` | none | 5F | R (lead only) | album art is built into the Video (0175); not looked for; lead: 5F: 0x244924, the general label's draw method |
| `site_text_drawn` | `0x5bac0` | none | 5F | R (lead only) | album art is built into the Video (0175); not looked for; lead: 5F: 0x2438bc draws a label's text, called by the label draw 0x244924 |
| `site_marquee_stepped` | `0xc4370` | none | - | not looked for | long names scroll natively on the Video (0175); not looked for |
| `site_marquee_pause` | `0xd2ad4` | none | - | not looked for | long names scroll natively on the Video (0175); not looked for |
| `site_notes_title` | `0x72400` | none | - | not looked for | lyrics are built into the Video (0175), so the show-notes screen need not be reused; not looked for |
| `site_notes_length` | `0x722b0` | none | - | not looked for | lyrics are built into the Video (0175), so the show-notes screen need not be reused; not looked for |
| `site_notes_text` | `0x72358` | none | - | not looked for | lyrics are built into the Video (0175), so the show-notes screen need not be reused; not looked for |
| `site_music_tick` | `0xd1c58` | none | - | not looked for | lyrics are built into the Video (0175), so the show-notes screen need not be reused; not looked for |
| `apple_ring_empty` | `0x12c970` | none | - | not looked for | gapless playback is built into the Video (0175); not looked for |
| `apple_engine_wait` | `0x129614` | none | - | not looked for | gapless playback is built into the Video (0175); not looked for |
| `apple_ring_count` | `0x12354c` | none | - | not looked for | gapless playback is built into the Video (0175); not looked for |
| `apple_request_position` | `0xdc944` | none | - | not looked for | gapless playback is built into the Video (0175); not looked for |
| `site_gl_request` | `0x89d80` | none | - | not looked for | gapless playback is built into the Video (0175); not looked for |
| `site_gl_tick` | `0x81050` | none | - | not looked for | gapless playback is built into the Video (0175); not looked for |
| `site_gl_prefs_save` | `0xa79e8` | none | - | not looked for | gapless playback is built into the Video (0175); not looked for |
| `site_gl_eof_drain` | `0x116eac` | none | - | not looked for | gapless playback is built into the Video (0175); not looked for |
| `site_gl_tx_mode` | `0x123f9c` | none | - | not looked for | gapless playback is built into the Video (0175); not looked for |
| `site_gl_command` | `0x116774` | none | - | not looked for | gapless playback is built into the Video (0175); not looked for |
| `site_gl_play_stop` | `0x116e30` | none | - | not looked for | gapless playback is built into the Video (0175); not looked for |
| `site_gl_output_mode` | `0x116000` | none | - | not looked for | gapless playback is built into the Video (0175); not looked for |
| `site_gl_ring_setup` | `0x14ceec` | none | - | not looked for | gapless playback is built into the Video (0175); not looked for |
| `site_gl_track_start` | `0x116480` | none | - | not looked for | gapless playback is built into the Video (0175); not looked for |
| `site_gl_track_started` | `0x11648c` | none | - | not looked for | gapless playback is built into the Video (0175); not looked for |
| `site_gl_other_decoder` | `0x115f60` | none | - | not looked for | gapless playback is built into the Video (0175); not looked for |
| `site_gl_wav_short` | `0x4f0d0` | none | - | not looked for | gapless playback is built into the Video (0175); not looked for |
| `site_gl_worker_dsp` | `0x15a8c4` | none | - | not looked for | gapless playback is built into the Video (0175); not looked for |
| `site_gl_worker_bytes` | `0x15a8cc` | none | - | not looked for | gapless playback is built into the Video (0175); not looked for |
| `site_gl_mp3_open` | `0xdb594` | none | - | not looked for | gapless playback is built into the Video (0175); not looked for |
| `site_gl_aac_open` | `0xdbe78` | none | - | not looked for | gapless playback is built into the Video (0175); not looked for |
| `site_gl_import` | `0xb693c` | none | - | not looked for | gapless playback is built into the Video (0175); not looked for |

### Layout, IDs and hardware

| Entry | 3.1.1 | Video 1.3 | Source | Mark | Notes |
| --- | --- | --- | --- | --- | --- |
| Core link base (`core.ld`, `build.py` `BASE`) | `0x356f20` | `0x7358c4` or the next aligned address | 0172 | V | Apple's code ends at `0x7358c4` |
| Core RAM limit (`core.ld` assert) | `0x390000` | `0x800000` | 0172 | V | Apple's statics start at `0x10800004` |
| Stock image length (`STOCK_IMAGE_LEN`) | `0x356f14` | `0x7358c4` of code; `osos` length `0x735a00` (5G) or `0x736000` (5.5G) | 0172 | V | the only per-build difference in the core's inputs |
| Extension string IDs (`FIRST_STRING_ID`) | `0x7a00` | `0x7a00` is free in the main block | new | V | 1.3's main `Str ` table (991 entries at `0x333308`) runs from -595 to `0x761d` and has nothing in `0x7a00` to `0x7aff`; the 24 language blocks were not checked. iPod5.5Firm adds its strings from `0x7e00` (R) |
| Extension function IDs (`FIRST_EXT_ID`, `LIST_FIRST_ID`) | `0x1000`, `0x1040` | above 5092 (`0x13e4`) | new, IE | V range start, R range end | 1.3's lookup table at `0x4fd740` gives `0x27`, `0x66`, `0x6a`, `0xf79`; ipod-enhanced checks that functions run from 3961 to 5009 and natives from 5010 to 5092 |
| Apple's script globals `G_CONTROLLER`, `G_LIST`, `G_BROWSE`, `F_DEFAULT_KEYS`, `F_PUSH`, `F_BACK` | `0x99d`, `0x99e`, `0x9ad`, `0x79e`, `0x74a`, `0x744` | not found | - | - | 1.3's TCmd `0x2380` is another program; its IDs for these must be read from it |
| Resource IDs `list.c` and `rainbos.h` use (`SETTINGS_MENU 0x278d`, `RAINBOS_STR_ON 0x27a1`, the screens table `0x2610` and on, title element `0x261f`, Now Playing `0x3320` to `0x3326`, show notes `0x3309`, `0x5001` to `0x5004`) | as listed | not mapped | 5F lead | R (lead only) | 1.3 numbers its resources differently. iPod5.5Firm gives the Settings menu as 24598 (`0x6016`), On and Off as `0x602e` and `0x602f`, the Artists screen as View 24486, its title as `Str` -30, and the song-change strings `0x63bd` to `0x63bf` and `0x63c3` |
| Key codes Menu and Select | `0x6e`, `0x6f` | `0x6e`, `0x6f` | 5F | R | iPod5.5Firm reads them from bits 16 to 23 of a key event; 1.3's events are typed 4 to 7 and `0xf`, not 3.1.1's phases, so `on_key`'s (phase, code) pairs need re-measuring |
| Key event FourCCs (`kDwn`, `kAut`, `kHld`, `kUp `) | all four in literals | `kDwn`, `kAut`, `kUp ` in literals; no `kHld` | new | V | relevant to the hold Menu binding below |
| Fast RAM: EQ block (`eq.c` `EQ_BLOCK`) | `0x40000f54` | `0x40000fe4` | 5F | V | the loader's literal; fields are bytes, see `hook_eq_precut` |
| Fast RAM: EQ work buffer (`EQ_WORK`) and fast EQ code (`IRAM_A`, `IRAM_B`) | `0x400010d8`, `0x40000434`, `0x400009cc` | entry `0x40000ed0`, one stage at `0x40000214` | 5F | R | not measured; the boot's fast-RAM copy table was not read |
| Fast RAM: crash record (`crash.c` `FAST_RECORD`) and `IRAM_601C` | `0x40015200`, `0x4000601c` | not checked | 5F lead | R (lead only) | 1.3's start code copies a 0x90-byte struct from `0x40006000` (iPod5.5Firm `0x1658`), as 3.1.1's word at `0x4000601c` suggests; which fast RAM 1.3 leaves unused is not known |
| Processor ID `0x60000000` = `0x55` on the CPU | used by `crash.S` | the same test at `0x159cfc` | new | V | |
| Click wheel registers `0x7000c100` to `0x7000c140`, GPIO B, `USEC_TIMER 0x60005010`, `DEV_EN 0x6000600c` bit 25, `IIS_CONFIG 0x70002800`, `DEV_RS 0x60006004`, cache controller `0x6000c000`, `0xf000f044`, `0xf0004000` | as listed | the same | Rockbox, 5F | R | Rockbox's `pp5020.h` serves the PP5020 and the PP5022; iPod5.5Firm uses `USEC_TIMER`, `DEV_RS` and `DEV_EN` bit 25 on the 5.5G. The wheel interrupt reads `0x7000c000` and writes `+0x100`, `+0x104` (V) |
| Power source pins (`GPIOC_INPUT` bit 2, `GPIOD_INPUT` bit 3) | `0x6000d038`, `0x6000d03c` | GPIO L `0x6000d13c` bits 3 and 4 | 5F | R | iPod5.5Firm: bit 3 FireWire or charger, low for power; bit 4 USB, high for power |
| LCD bridge and backlight PWM (`crash.c`) | `0x70003000`, `0x7000a010` | no direct LCD | 5F, Rockbox | R | the Video's screen is a CPU framebuffer sent to the BCM2722 (iPod5.5Firm `0x164f44`); the crash screen needs a new draw path |

## Checks 0175 asks of the Video

0175's list for the address-map tickets: the shuffle bugs, the WAV decoder's early stop, the four audiobook limits,
the hidden `+0x93` shuffle mode, script 2120's binding, and the podcast show notes screen for Lyrics.

| Check | Answer on 1.3 | Mark |
| --- | --- | --- |
| Shuffle Bug 3, songs moving between albums | There: 0x946c8 to 0x946fc swaps with `work[j]` counted from the album's start, as 3.1.1's 0x4b884 | V |
| Shuffle Bug 2, a seed that stops the generator | There: 0xe5978 stores the seed from 0x55c unchecked as the state at `0x1081e048` and Park-Miller in 0xaf4b4 runs on it | V for the code, R for the bad seeds (5F) |
| Shuffle Bugs 1 and 4, an index equal to n and the 16-bit cut | iPod5.5Firm reports both and patches 0xe59bc and 0xaf514 | R |
| WAV decoder stops a slot early | Not determined. No 1.3 function has 0x4f05c's shape, and the WAV path was not traced from its header parsers at 0xd55dc and 0x159fd4 | open |
| Audiobook limit: `mdhd` version 1 | There: 0x22bbf0 refuses any version but 0 | V |
| Audiobook limit: 127 chapters | There in the chapter reader (0x22a738) and the track copy (0x278034); the player's 128-entry copy was not found | V for two of three tables |
| Audiobook limit: chapter times at timescale 44,100 | There: 0x22a74c divides by `timescale / 1000` in integers | V |
| Audiobook limit: seek positions early by 0.043% | Not determined: 3.1.1's fast-RAM AAC seek is not in 1.3, and 1.3's AAC seek was not found | open |
| The last partial cache block (0071 amended) | Not determined: 1.3 reads through a different cache | open |
| Hidden shuffle mode, settings `+0x93` | There: 0xb4120 loads `+0x93` and 0xb4128 passes it to the shuffle 0x94440 with `+0x92`, as 3.1.1 | V; 5F's Album Mix uses it (R) |
| Script 2120's binding of hold Menu | Does not apply: Hold Menu is built into the Video (0175), 1.3's TCmd is another program, and 1.3 has no `kHld` literal | V for the literal |
| Podcast show notes screen for Lyrics | Not needed: 1.3 shows lyrics itself (0175, V there). Not looked for | - |

0172 also asked about two code words that point into the slack after Apple's code: `+0x20450` (`0x107e2602`) and
`+0x6a778` (`0x107bab34`). Both are constants in arithmetic, loaded at `0x20110` and `0x6a474` and then multiplied
or added, in code that looks like obfuscation, not pointers. Nothing found here writes the slack. **V**

## Coverage

| Group | Entries | V, address from prior art | V, new | R only | Lead only | Not found | Not looked for |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Core hook sites | 28 | 17 | 10 | 1 | 0 | 0 | 0 |
| Files, memory and resources | 13 | 5 | 5 | 0 | 0 | 3 | 0 |
| The script engine and the list natives | 16 | 3 | 4 | 0 | 0 | 8 | 1 |
| Music database and Album Artists | 16 | 14 | 1 | 1 | 0 | 0 | 0 |
| Shuffle fixes and Album Mix | 5 | 5 | 0 | 0 | 0 | 0 | 0 |
| EQ | 9 | 3 | 2 | 2 | 0 | 1 | 1 |
| WAV fix | 1 | 0 | 0 | 0 | 0 | 1 | 0 |
| Long audiobook fixes | 31 | 2 | 17 | 0 | 0 | 12 | 0 |
| Now Playing list fix and Up Next | 16 | 9 | 6 | 0 | 0 | 1 | 0 |
| Chapters | 9 | 0 | 1 | 0 | 1 | 7 | 0 |
| Core data and hardware the C code reads | 9 | 1 | 4 | 0 | 1 | 0 | 3 |
| Features built into the Video | 51 | 0 | 0 | 0 | 16 | 0 | 35 |
| **All** | **204** | **59** | **50** | **4** | **18** | **33** | **40** |

The table counts the rows of [the map](#the-map) above the layout table. "From prior art" means iPod5.5Firm or
ipod-enhanced named the same 1.3 address for the same role, and the row was then checked here. Leaving out the 51
rows for features the Video already has, the Video needs 153 entries: 109 checked (59 from prior art, 50 new), 4 on
iPod5.5Firm's word, 2 with a lead only, 33 not found and 5 not looked for.

## What porting the core to the Video costs

An estimate in working days for one person who knows the 4G core, with the tooling used here or Ghidra. It feeds
[0181](https://github.com/rainbos-ipod/rainbos-tracker/blob/main/multi-model/0181-repos-sdk-and-catalog-for-several-models.md).
It is a range because the 33 unfound entries may be quick or may each lead into code 1.3 rewrote.

**Finish the map, about 9 to 13 days.**

| Work | Rows | Days |
| --- | --- | --- |
| Directory calls (open, read, close a directory) | 3 | 0.5 |
| The screen controller's natives, 1.3's script IDs for the six globals `list.c` uses, and the resource IDs of its screens table, read from 1.3's TCmd `0x2380` and resource tables | 8 natives, about 30 IDs | 2 to 3 |
| The WAV decode path, to settle whether the WAV fix applies | 1 | 1 |
| The rest of the audiobook fixes: the player's chapter table, the AAC seek, the cache read | 12 | 2 to 3 |
| Chapters: the chapter object, Next to a chapter, Now Playing's counter and elapsed time | 8 | 1 to 2 |
| The EQ block's layout, the fast-RAM EQ code's extent and copy, and whether the decoder step is the right place for audio stages | 5 | 1 to 2 |
| Free fast RAM for the crash record, the heap object's fields, the button bits, the ATA device | 5 | 1 |
| `count_all`, `eq_preset_choose`, `list_select` | 3 | 0.5 |

**Change the core beyond its addresses, about 13 to 22 days.**

| Work | Days |
| --- | --- |
| A symbol file and build parameters per model: `BASE`, the RAM limit, stock hashes, and `build.py`'s hook and fix tables per model, one for all three Video builds | 2 to 3 |
| Re-write the hook stubs for 1.3's registers and replaced instructions (lookup, resource, import, event, hold, unmount, audio stages) | 1 to 2 |
| Re-encode the fixes: the shuffle loop with r6, the chapter reader and track copy with 1.3's registers, the `mdhd` version 1 routine against 1.3's parser frame, the Now Playing list routines with 1.3's cache offsets | 2 to 3 |
| The file layer: object handles, volume 0, the directory calls | 1 |
| `list.c` on 1.3's screen classes, script IDs above 5092 and 1.3's resource IDs | 3 to 5 |
| `eq.c`'s block layout and the fast EQ | 1 to 2 |
| The crash screen through the framebuffer the BCM2722 shows, or a crash record without a screen | 2 to 5 |
| Heap report fields, safe-boot button bits | 0.5 to 1 |

**Test, not estimated.** RainbOS's tests run the 4G image in an emulator; nothing here says whether that emulator
runs 1.3 (iPod5.5Firm reports its own instrumented emulator runs 1.3, R). Bringing one up, then the player tests of
0190 and later, come on top.

**Total: about 22 to 35 working days, five to seven weeks**, before emulator and player tests. Each Video extension
that reads registers or offsets at a site (Album Artists, Album Mix, Up Next, Chapters, Custom EQ) then needs its
hook code checked for 1.3, about one to three days each. Gapless, Quick Scroll, Long Names, Album Art, Lyrics and
Hold Menu stay out on the Video (0175), so their 51 rows and their extension code cost nothing.

Two findings bear on 0181's SDK design beyond the cost:

- **One Video symbol file serves 5G, 5G Rev A and 5.5G**, since their `osos` code is byte-identical. The model
  split is two layouts for the installer (0172), not two cores.
- **A site name is not enough of a contract.** Many sites exist on both models with the same name and role but
  different registers, offsets or replaced instructions (`site_import_kind` has the kind in r5 and 32 cases;
  `site_shuffle_albums` loads `+0x93` second; `site_keep_artist`'s manager offsets moved). Extensions that read
  registers at a site would need per-model code, or the core would have to hand them values through the API.

## Open

- The 33 unfound entries, above. None needs a player to find.
- Which core runs 1.3's decoder step 0x24ab48, and whether every codec's output passes 0x24ac30. Static work first;
  an emulator or a player settles it.
- Whether 1.3's event loop 0x151714 runs in several tasks as 3.1.1's does, which matters for the core's
  same-task check before file access.
- Whether 1.3's WAV decoder stops a slot early. Measuring it on a player is the final word.
