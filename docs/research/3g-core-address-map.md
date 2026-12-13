# Research: the RainbOS core's address map on the 3G

> **Findings only.** Measured read-only from Apple's images on 2026-12-13, with no player attached. Nothing in this
> file is a design decision. Ticket 0179 (map 0170). The 3G's layout is in
> [3g-firmware-layout.md](3g-firmware-layout.md) (ticket 0174); which features the 3G gets is ticket 0175.

Images: the 3G's `~/ipod-research/3g/stock/Firmware-2.2.3` (Apple's version 2.3, format 2, `osos` at file offset
`0x4400`, linked at 0) and the 4G mono's `~/ipod-research/4g-mono/stock/Firmware-4.3.1.1` (3.1.1, `osos` at file
offset `0x4600`). Both stay outside every repository. Every address below is an `osos` image offset, which on both
models is also the address the code runs at (0174).

## Answer

1. **The core's design carries over and nearly all of its own sites exist in 2.3.** All 11 hook sites and the 3
   exception vectors are there (V). Seven of the hook stubs need a new displaced word or new registers, because 2.3's
   compiler kept values in other registers or its code differs by an instruction: Import, Lookup, Resource, EQ
   pre-cut, About version, Audio stages and Options.
2. **The bugs the core fixes are mostly there too.** Shuffle Bugs 2 and 3, the WAV decoder's early stop, the
   version 1 `mdhd` refusal, the chapter times, the 127-chapter caps and the Now Playing list's order caches are all
   in 2.3 (V). Not found: the AAC seek conversion, which lives in a decoder overlay, and the cached read's
   end-of-file path.
3. **Apple's EQ is the same software EQ.** The five-stage EQ in fast RAM is byte-for-byte the same shape as 3.1.1's
   (alignment ratio 0.98 to 1.0), at new fast-RAM addresses, and the loader has no branch for the WM8975's tone
   records (V). So EQ pre-cut, the fast EQ and Custom EQ port as designed.
4. **What does not carry over is the hardware layer and the data layout.** There is no click wheel; the 3G's buttons
   are GPIO inputs. The PP5002's registers, cache control and uncached window differ from the PP502x's, so the safe
   start, the crash screen and the code-cache sync need rewriting (R, from Rockbox). Apple's structures moved: the
   music manager is 0x208 to 0x20c bytes smaller, list order caches sit at + 0x250 with entries from + 0xc, and view
   fields sit 4 bytes lower. Every offset the core and the SDK name needs a per-model value.
5. **Counts.** 213 rows: 144 V, 27 I, 10 R, 32 not found or not looked for. The core's own entries (hook sites, fixes and
   the functions they call, 56 rows) are 51 V, 2 I, 3 not found. Prior art covered none of them: no project patches
   the 3G (0175). Rockbox supplied the 10 hardware facts marked R. Everything else is new work, done with capstone
   and a function matcher (Ghidra is not installed here).
6. **Safe start on the 3G:** Menu and Select held from the reset, read straight from GPIO A. See
   [Safe start](#safe-start-on-the-3gs-buttons).
7. **Cost:** about 15 to 20 working days for the core on the 3G, without PP5002 emulation; see
   [Cost](#what-porting-the-core-to-the-3g-costs).

## How the addresses were found

2.3 is an older build of the same code on a different chip, compiled by a similar ARM compiler. Few functions are
byte-identical, but most keep their shape, their calls and their order in the image. The matcher, in the scratch
folder `~/ipod-research/3g/work/0179/` and deleted after this ticket:

- disassembles both `osos` images with capstone 5.0.7 in ARM state and takes every `bl` target and every push of
  `lr` as a function start: 7,588 starts in 3.1.1, 5,239 `bl` targets in 2.3;
- anchors 908 function pairs on identical normalised bodies of 10 or more instructions and on unique sets of string
  references, and keeps the 853 that run in the same order in both images;
- fills the gaps between anchors with the best-aligned candidate when it beats the next by 0.15 or more, then
  follows aligned `bl` instructions from matched functions to their callees, until 4,487 functions are paired;
- for each entry, aligns the 3.1.1 function with its 2.3 candidate instruction by instruction (Python's
  `difflib` over mnemonics, strings and constants) and reads the 2.3 instruction that stands where the 3.1.1 site
  stands.

Marks, as in `other-portalplayer-projects.md`, with one more that 0174 also used:

- **V**: read in the 2.3 image and checked against 3.1.1: the aligned instruction or function matches, and at least
  one independent sign agrees, such as a string, a literal, a category tag, two or more aligned callers, or the
  candidate the call graph gives. For "absent" and "inlined", V means the image was read and the thing is not there
  as a separate piece.
- **R**: reported by Rockbox's PP5002 sources and not checked against the image beyond noting that 2.3 loads the
  register.
- **I**: inferred: a candidate from one weak signal, or a layout argument. Use it only after a check.
- **none**: not found, or not looked for, with the reason.

Struct offsets inside Apple's objects are recorded in the notes where a site showed them; they are not a full map.

## The table

Addresses are `osos` image offsets. "3.1.1" is the address the core or SDK uses today.

### Hook sites (`build.py` HOOKS, `hooks.S`)

| Entry | 3.1.1 | 2.3 | Mark | How found | Notes |
| --- | --- | --- | --- | --- | --- |
| Boot: the parse driver after its push | `0xd31b8` | `0xe4068` | V | strings, structure | same `mov r4, r0` after the push of the parse driver 0xe4064, which also reads the `iPod_Control\Device\_show_volt` and `_short_deep` flag files |
| Import: the importer's normal exit | `0xb7420` | `0xc5754` | V | structure | 2.3 has no `add r0, sp, #0x64; bl` here; the equivalent point after the importer's last two calls is `mov r0, r4`, so the stub's displaced word changes |
| Event: the interface task's event loop | `0x7cdec` | `0x88e98` | V | structure, call graph | same `ldr r4, [r5, #0x20]` in the event loop 0x88e60 |
| Lookup: the global lookup's not-found exit | `0x94b7c` | `0xa1288` | V | structure | lookup 0xa10ac checks the tag inline (`and r1, r0, #3; cmp r1, #2`) and has no call to a checker like 0x12f410; its not-found path for an untagged ID in r0 starts at `cmp r0, #6` 0xa1288, and the stock store of nil is at 0xa12a4; the stub has to be rewritten for these registers |
| Resource: the resource lookup's exit | `0x755d8` | `0x808e8` | V | structure, 10 aligned callers | lookup 0x80890; the result is at sp + 0, not sp + 4 (`ldr r0, [sp]`), r5 type and r6 ID as on 3.1.1; the stub's offset and displaced word change |
| EQ pre-cut: the EQ loader marks the block ready | `0x1059bc` | `0x4334` | V | literal, structure | 2.3 marks the block ready with `str sl, [r6, #4]`, the block in r6, and has no `mov r0, #1` before it; the stub's displaced word and block register change |
| Artists recount: Apple's Artists count after its push | `0xe049c` | `0xefdf0` | V | structure, call graph, category tag | `mov r4, r0` in 0xefdec, which reads the Artists count through 0x7c1a8; batch matching first picked the Genres-like twin 0xf0fe8, which reads the category-0x40 table |
| About version: the version text is formatted | `0x766c4` | `0x81a80` | V | structure | `add r5, sp, #0x68` after the call to 0x125b08: the text is at sp + 4 as on 3.1.1, lr spent; displaced word changes |
| Audio stages: the DSP chain after the EQ | `0x115c1c` | `0x11d278` | V | structure | `asr r0, r6, #0x1f` right after the EQ stage's `blne 0x12fc30`: r7 the slot, r6 its bytes, where 3.1.1 has r6 and r0; whether 2.3's later stage 0x1201f4 changes the slot needs the emulator |
| Unmount: disk mode is about to unmount | `0xbb804` | `0xc9714` | V | structure | same `mov r4, r0` after the call to the current-volume function in 0xc9708, which then retries while the unmount returns -0x1d |
| Options: Apple's hold-Select add to On-The-Go | `0xb1cd4` | `0xc0a60` | V | structure | 2.3's add to On-The-Go: the 1,000-song check (`cmp r0, #0x3e8`), On-The-Go at manager + 0x48 and the play order call 0x849a4; its push is {r4, r5, r6, lr} and it reads the browse list from manager + 0x54 itself, so the `b` stub's displaced push and return address change; 0xc0b30 is a second variant that starts from manager + 0x40 |
| Crash: undefined-instruction vector | `0x4` | `0x4` | V | image | `b 0x140`; the vectors sit where 3.1.1's do |
| Crash: prefetch-abort vector | `0xc` | `0xc` | V | image | `b 0x158` |
| Crash: data-abort vector | `0x10` | `0x10` | V | image | `b 0x170` |

### In-place fixes (`build.py`)

| Entry | 3.1.1 | 2.3 | Mark | How found | Notes |
| --- | --- | --- | --- | --- | --- |
| Shuffle Bug 3: the album shuffle's inner loop | `0x4b884` | `0x5455c` | V | structure, call graph | Bug 3 is there: the swap uses j from 0 to k - start without adding start (`add r1, r6, r0, lsl #2`); the work list's entries are at + 0xc, not + 0x10, and r4 is k; the 3.1.1 rewrite has to be re-derived |
| Shuffle Bug 2: the random index's seeding | `0xa6e34` | `0x54590` | V | structure | 2.3 inlines the random index: each caller seeds the state at 0x4205dc once (flag + 8, state + 4) from the seed 0xa06cc and calls the generator 0xc31b4 (16807 multiplier) on 0x4205e0; the seeding sits at 0x54470, 0x54590, 0x54654 and 0xe1328, so the fix is four small edits or one in 0xc31b4 |
| WAV fix: bytes left in the WAV decoder | `0x4f09c` | `0x59908` | V | structure (ratio 0.99) | same `add r0, r0, r5` in the WAV decoder 0x598c8: the early stop is there |
| Audiobook: the mdhd version branch | `0x135774` | `0x12e5c8` | V | structure (ratio 1.0) | same `bne` to the refusal 0x12e634 in the mdhd case of the MP4 parser 0x12e4bc |
| Audiobook: AAC seek position, first copy | `0x351bdc` | not found | none |  | not found: 2.3's AAC player overlay was not located; the 3.1.1 site is in an overlay copied to fast RAM |
| Audiobook: AAC seek position, second copy | `0x3514bc` | not found | none |  | as ab_seek1 |
| Audiobook: chapter time conversion | `0x1156ec` | `0x11cfb4` | V | structure (ratio 1.0) | chapter reader 0x11cee4 |
| Audiobook: first chapter store | `0x115678` | `0x11cf40` | V | structure (ratio 1.0) |  |
| Audiobook: chapter cap 127 | `0x1156cc` | `0x11cf94` | V | structure (ratio 1.0) | the cap is 127 here too |
| Audiobook: chapter store | `0x115714` | `0x11cfdc` | V | structure (ratio 1.0) |  |
| Audiobook: the parser-to-track copy | `0x105ac8` | `0x10d908` | V | structure (ratio 1.0) | in 0x10d8e8 |
| Audiobook: the track table's cap | `0x131f38` | `0x12cecc` | V | structure (ratio 0.88) | in 0x12ceb4 |
| Audiobook: the track table's literal | `0x131f5c` | `0x12cef0` | V | structure | literal 0x04533d90, the 2.3 table, through the 0x04 alias where 3.1.1 uses 0x10000000 |
| Audiobook: the player table's cap | `0xdc808` | `0xec340` | V | structure | getter 0xec2c0; cap 128 here too |
| Audiobook: the player table's literal | `0xdc840` | `0xec378` | V | structure | literal 0x00384d24, the player's table (3.1.1 0x103c99c8) |
| Audiobook: the cached read's end-of-file path | `0x57b98` | not found | I | structure (ratio 0.29) | candidate cached read 0x61e64; the site was not found |
| Now Playing: entry to position | `0x7205c` | `0x7cc54` | V | structure, 2 aligned callers | its push saves r8 to sl as well, so the displaced word differs |
| Now Playing: ID to entry | `0x65394` | `0x6ff40` | V | structure, 4 aligned callers |  |
| Now Playing: build an order cache | `0x3a768` | `0x40ef4` | V | structure, 5 aligned callers | same push, so np_build_order_stock carries over |
| Fast EQ: the veneer's literal | `0x208f0` | `0x26d00` | V | structure | `ldr pc, [pc, #-4]` with the literal 0x40000058 at 0x26d04; 3.1.1 replaces the literal at 0x208f4 |
| Fast EQ: stage and scaling passes in fast RAM | `0x33c348` | `0x31f864` | V | structure (ratio 1.0) | runs at 0x40000604; the stage, and the two scaling passes at 0x31f97c and 0x31f99c, the same 0x1a8-byte layout as 3.1.1's 0x40000434 block |
| Fast EQ: the EQ entry in fast RAM | `0x33c8e0` | `0x31f2b8` | V | structure (ratio 0.98) | the EQ entry, runs at 0x40000058, 0xe0 bytes as on 3.1.1; its EQ block is 0x400013c4 (3.1.1 0x40000f54) and its work buffer 0x40001548 (3.1.1 0x400010d8) |

### Apple functions the core calls or names (`core.c`, `list.c`, `eq.c`, `audio.c`, `now_playing.c`, `hooks.S`)

| Entry | 3.1.1 | 2.3 | Mark | How found | Notes |
| --- | --- | --- | --- | --- | --- |
| The resource lookup | `0x75584` | `0x80890` | V | structure, 10 aligned callers |  |
| The global lookup | `0x949d0` | `0xa10ac` | V | structure |  |
| The ID tag check the lookup calls | `0x12f410` | inlined | V | structure | inlined in 0xa10ac; no separate function |
| The native function constructor | `0x94978` | none | V | structure | 2.3 makes native function objects inside 0xa10ac and 0xa0ef4; there is no separate constructor like 0x94978 |
| The EQ loader | `0x105884` | `0x4228` | V | literal (EQ block 0x400013c4), structure | near the start of the image, not beside the DSP code; no branch for the WM8975's tone records |
| The DSP chain | `0x115b68` | `0x11d238` | V | call to the EQ stage 0x12fc30, structure | the EQ stage runs first here |
| About's version function | `0x7669c` | `0x81a58` | V | structure, call graph |  |
| Apple's version formatter | `0x128b4c` | `0x125b08` | V | structure, call graph | called with (2, 0x30, 0x80, 0) where 3.1.1 passes (3, 0x11, 0x80, 0) |
| The C string to counted string copy | `0x465d0` | `0x4e980` | V | structure (ratio 1.0) |  |
| The random index | `0xa6e28` | inlined | V | structure | inlined into its callers in 2.3; the generator is 0xc31b4 |
| The seed | `0x93f1c` | `0xa06cc` | V | structure, call graph | reads 0xcf005020 and returns it; 3.1.1's is a `b` to its timer read |
| 64-bit unsigned divide | `0x13f08` | `0x184ac` | V | structure (ratio 1.0), 3 aligned callers |  |
| The MP4 parser's read | `0x141be0` | `0x1314f8` | V | structure, 63 aligned callers |  |
| The cached file read | `0x57adc` | not found | I | structure | candidate 0x61e64, weak |
| The read-ahead cache set-up | `0x49d40` | `0x52c0c` | V | structure | where it keeps the block count in the parse driver's argument is not checked |
| Disk mode's unmount | `0xbb7fc` | `0xc9708` | V | structure |  |
| The disk power switch | `0x10ef6c` | not found | none |  | not found; DEV_EN is 0xcf005000 on the PP5002 (R) and eight functions load it |
| The click wheel interrupt | `0x149638` | absent | V | image | absent: no click wheel; the 3G's five buttons are GPIO inputs (see the safe-start section) |
| The click wheel command send | `0x1556c4` | absent | V | image | absent, as wheel_irq |
| BROWSE_ROWS_STOCK, the rows word's stock value | `0x48ffc` | `0x4e160` | V | vtable slot | the stock value of the rows word, an offset from the vtable: 0x2b82c + 0x4e160 = 0x7998c, the row text method |

### Data and hardware the core reads or writes

| Entry | 3.1.1 | 2.3 | Mark | Notes |
| --- | --- | --- | --- | --- |
| GLOBAL_SCOPE (core.c, list.c) | `0x1041bab4` | `0x4356f8` | V | the lookup's `ldr r0, =0x435674; ldr r2, [r0, #0x84]!`, as 3.1.1's with 0x1041ba30 |
| Heap control block: HEAP_FREE, HEAP_USED, HEAP_ALLOCS, HEAP_REGIONS | `0x103ca088 to 0x103ca094` | `0x380504 to 0x380510` | I | the allocator's base literal 0x380500 aligns with 3.1.1's 0x103ca084 in the heap set-up 0xe72e4 and 0xe83a0; the field order is not checked |
| REGION_TABLE, FREE_HEAD | `0x103cdca0, 0x103cdcb8` | not found | I | the heap set-up loads 0x38351c, which may be the region table; not checked |
| BUTTONS, the click wheel driver's held buttons | `0x10419c6c` | none | V | no click wheel driver; Apple's button tasks read each button's bit from GPIO A's input at 0xcf000030, which 0x80cb8 computes as 0xcf000000 + 4 * (port + 4 * 3) |
| Button bits in GPIO A's input |  | Next 0x01, Select 0x02, Play 0x04, Previous 0x08, Menu 0x10, hold 0x20; all active low | R | Rockbox `button-1g-3g.c`; hold drives every input low |
| WHEEL, WHEEL_STATUS, WHEEL_COMMAND, WHEEL_DATA, GPIOB lines (core.c, crash.c) | `0x7000c100 to 0x7000c140, 0x6000d004 to 0x6000d024` | none | V | no click wheel controller; the core's wheel query and the crash screen's wheel poll have nothing to talk to |
| ATA_DEVICE (disk type report) | `0x1041fb90` | not found | none | not found: 2.3's ATA driver has no singleton getter like 3.1.1's 0x7afe8 and no ATA work-loop task |
| CACHE_OBJECT + CACHE_GOT, the read-ahead cache's block count | first word of the parse argument + 0xb64, + 0xc | not found | none | not checked; the cache set-up is 0x52c0c |
| EQ_BLOCK (eq.c) | `0x40000f54` | `0x400013c4` | V | literal in the EQ entry 0x31f2b8 and the loader 0x4228 |
| EQ_WORK (eq.c) | `0x400010d8` | `0x40001548` | V | literal in the EQ entry |
| IRAM_A, the EQ stage and scaling passes (eq.c, build.py) | `0x40000434` | `0x40000604` | V | image 0x31f864, 0x1a8 bytes in the same layout |
| IRAM_B, the EQ entry (eq.c, build.py) | `0x400009cc` | `0x40000058` | V | image 0x31f2b8, 0xe0 bytes |
| The scaling bits eq.c names | `0x40000598` | `0x40000768` | I | same offset, 0x164, into the same block |
| BROWSE_VTABLE (list.c) | `0x26294` | `0x2b82c` | V | 14 of 15 matched slots point at matched functions |
| BROWSE_ROWS_WORD (list.c) | `0x262fc` | `0x2b894` | V | slot + 0x68 as on 3.1.1 |
| BROWSE_ROWS_STOCK (list.c) | `0x48ffc` | `0x4e160` | V | the word's stock value; it points at the row text method 0x7998c |
| Global IDs G_CONTROLLER 0x99d, G_LIST 0x99e, G_BROWSE 0x9ad, F_DEFAULT_KEYS 0x79e, F_PUSH 0x74a, F_BACK 0x744; FIRST_EXT_ID 0x1000 |  | not found | none | not checked: needs 2.3's global table read; 2.3's table bounds are the halfwords at 0x1bd908 and 0x1bd90a |
| Resource IDs: list screens (0x2610, 0x260f, 0x2612, 0x260d), views (0x3302 to 0x3306, 0x336a to 0x336e), Settings menu 0x278d, Settings strings 0x27a1 to 0x283e, FIRST_STRING_ID 0x7a00 |  | not found | none | not checked: needs 2.3's resource tables read; 2.3 has the same resource types and counts close to 3.1.1's (0174) |
| IRAM_601C | `0x4000601c` | not found | none | not checked |
| FAST_RECORD, the crash record in fast RAM | `0x40015200` | not found | none | not checked: 2.3's start-up table fills 0x40000000 to 0x40001aa0 and 0x4001764c to 0x40017b08; whether codec overlays use the gap needs the emulator |
| USEC_TIMER | `0x60005010` | `0xcf001110` | R | Rockbox `pp5002.h`; 2.3 loads 0xcf001110 at three places (V that it is used) |
| CPU_INT_DIS, COP_INT_DIS | `0x60004028, 0x60004038` | `0xcf001028, 0xcf001038` | R | Rockbox; 2.3 loads both |
| CPU_CTL, COP_CTL | `0x60007000, 0x60007004` | `0xcf004054, 0xcf004058` | R | Rockbox; 2.3 loads both; byte-wide on the PP5002 |
| DEV_EN, DEV_RS | `0x6000600c, 0x60006004` | `0xcf005000, 0xcf005030` | R | Rockbox; the IDE bit is not known |
| IIS_CONFIG | `0x70002800` | `0xc0002500` | R | Rockbox; the transmit-enable bit is not checked |
| LCD_BRIDGE (crash.c) | `0x70003000` | `0xc0001000` | R | Rockbox's LCD1_BASE; same 160 x 128 two-bit panel |
| BACKLIGHT_PWM, GPIOB_OUTPUT_MASKED (crash.c) | `0x7000a010, 0x6000d824` | not found | none | not found; the 3G's backlight control is not known |
| GPIOC_INPUT, GPIOD_INPUT: FireWire and USB power | `0x6000d038, 0x6000d03c` | `0xcf000038 (GPIO C)` | R | Rockbox reads FireWire power as GPIO C bit 4 low; 2.3's 0x942cc reads 0xcf000038 bit 5 (V for the read) |
| PROC_ID, CORE_CPU | `0x60000000, 0x55` | not found | R | Rockbox gives 0x55 for the CPU and 0xaa for the COP; the register address was not read |
| Cache commit and discard (core_sync_code) | `0x6000c000, 0xf000f044, 0xf0004000` | not found | R | the PP5002 has CACHE_CTL 0xcf004024 and CACHE_MASK, CACHE_OPERATION at 0xf000f020, 0xf000f024 per Rockbox; the routine needs rewriting |
| RAM_WINDOW, the uncached window the core writes code and tables through | `0x10000000` | not found | I | Rockbox's PP5002 NOCACHE_BASE is 0x28000000 (R); 2.3's own literals for uncached tables carry a 0x04 top byte (0x04533d90), which may be the window it uses |
| Core link base and RAM limit (core.ld) | `0x356f20, 0x390000` | `0x346370, 0x360000` | V | osos ends at 0x346368; statics begin at 0x360000 (0174) |

### The SDK symbol file (`sdk/apple.ld`)

| Symbol | 3.1.1 | 2.3 | Mark | How found | Notes |
| --- | --- | --- | --- | --- | --- |
| `apple_current_volume` | `0xa2b60` | `0xb1d50` | V | structure, 15 aligned callers |  |
| `apple_open` | `0xa33d4` | `0xb2630` | V | structure, 12 aligned callers | the body 3.1.1's 0xa33d4 branches to; 2.3 has no branch in front |
| `apple_read` | `0xa34a8` | `0xb26dc` | V | 6 aligned callers | read, write and seek share their first nine instructions; the callers tell them apart |
| `apple_write` | `0xa38e4` | `0xb2d80` | V | 6 aligned callers |  |
| `apple_close` | `0xa2188` | `0xb1358` | V | structure, 8 aligned callers |  |
| `apple_opendir` | `0xa3790` | `0xb2bf0` | V | structure, call graph | takes three arguments in 2.3, where 3.1.1's takes five; the core's extra zeros are harmless |
| `apple_readdir` | `0xa2970` | `0xb1b04` | V | structure, call graph |  |
| `apple_closedir` | `0xa2a90` | `0xb1c4c` | V | structure, 2 aligned callers |  |
| `apple_resource` | `0x72a88` | `0x7d33c` | V | structure, 6 aligned callers |  |
| `apple_alloc` | `0xd97b8` | `0xe9a08` | V | structure, 11 aligned callers | same (bytes, kind) shape |
| `apple_free` | `0xd9a50` | `0xe9c0c` | V | structure, 2 aligned callers |  |
| `apple_new_function` | `0x12e894` | `0x129f70` | V | structure, call graph | the fifth and sixth arguments sit at the same stack offsets |
| `apple_store_ref` | `0xe7658` | `0xf7f64` | V | structure, 11 aligned callers |  |
| `apple_find_global` | `0x94bd0` | `0xa12f8` | V | structure | calls the lookup 0xa10ac and then 0x1293b8, as 3.1.1's calls 0x949d0 and 0x12ddd4 |
| `apple_call` | `0x12e068` | `0x1296fc` | V | structure |  |
| `apple_title_save` | `0x1ba10` | `0x1fc74` | V | structure, wrapper order | same eight words |
| `apple_title` | `0x1b848` | `0x1fabc` | V | structure, order of the controller's wrappers (ratio 0.99) | same eight words |
| `apple_clear_key` | `0x1b9e0` | `0x1fc44` | V | structure, wrapper order | calls vtable + 0xf8 where 3.1.1 calls + 0xfc |
| `apple_on_key` | `0x1b964` | `0x1fbc8` | V | structure, wrapper order | same eight words |
| `apple_on_enter` | `0x1b924` | `0x1fb88` | I | wrapper order and slot shift | 2.3 has one wrapper fewer here; 0x1fb88 calls vtable + 0x120, which is 3.1.1's + 0x124 if the four-byte shift seen in 0x1f9cc and 0x1fc44 holds |
| `apple_on_return` | `0x1ba9c` | `0x1fd00` | V | structure, wrapper order | calls vtable + 0x130 where 3.1.1 calls + 0x138 |
| `apple_list_header` | `0x1bad8` | `0x1fd3c` | V | structure, wrapper order | same eight words |
| `apple_artists_count` | `0xe0498` | `0xefdec` | V | structure, call graph, category tag |  |
| `apple_browse_mode` | `0xe2dac` | not found | none |  | not found; 3.1.1's member 0xfb has no clear match |
| `apple_read_string_element` | `0xb8880` | `0xc62f8` | V | structure |  |
| `apple_pool_text` | `0x76c90` | `0x820b4` | V | structure, aligned caller | called with the database's artist pool at + 0xdc, as on 3.1.1 |
| `apple_hold_pools` | `0x98b48` | `0xa5054` | V | structure, 3 aligned callers |  |
| `apple_release_pools` | `0xdfa74` | `0xef76c` | V | structure, 2 aligned callers |  |
| `apple_browse_list` | `0x6bdac` | inlined | I | structure | inlined: 2.3's add reads the browse list from manager + 0x54; that this is what 3.1.1's 0x6bdac returns is inferred |
| `apple_browse_node` | `0x6e4ac` | not found | I | structure | 2.3 has only 0x78d60; 3.1.1's twin that also counts groups at root + 0x2c has no match, so 0x78d60 likely serves both |
| `apple_browse_keep` | `0x4e028` | `0x58440` | V | structure, 2 aligned callers |  |
| `apple_record_artist` | `0x78604` | `0x83d20` | V | structure, call graph | called from the keep test at 0x584ec; reads the pool index at record + 0x24 (3.1.1 + 0x28) |
| `site_about_version_counted` | `0x766d4` | `0x81a94` | V | structure | `mov r1, r6` before the call to 0x50668 (3.1.1 0x47e38); the counted string is at sp + 0x68 as on 3.1.1 |
| `site_parse_start` | `0xd31b4` | `0xe4064` | V | strings, structure |  |
| `site_import_skip` | `0xb6ec4` | none | V | structure | 2.3's importer has no separate skip path at this point; its default case 0xc50f4 is the place to look |
| `site_artist_row_name` | `0x6e60c` | `0x793e0` | I | structure (ratio 0.67) | checks for a null buffer first |
| `site_artist_count` | `0x71598` | `0x7c1c4` | V | structure, category tag 4 | `ldreq r0, [r4, #0x884]` (3.1.1 + 0xa90) |
| `site_artist_choose` | `0xc55b0` | `0xd53b8` | V | structure | same `cmp r0, r1` |
| `site_keep_artist` | `0x4e0c8` | `0x584f0` | V | structure | after the call to 0x83d20, the 2.3 record-artist; reads `ldrh r3, [sb, #0x68]` where 3.1.1 reads [r7, #0x70], so the manager's chosen-artist field moves from + 0x270 to + 0x268 |
| `site_shuffle_albums` | `0xd0b30` | `0xe1220` | V | structure, 5 aligned callers | same `ldrb r2, [r0, #0x92]`, so the settings' + 0x92 and + 0x93 are where 3.1.1 has them |
| `site_eq_presets_made` | `0x98134` | `0xa41e8` | V | structure | `mov r0, r6`; the library is in r5 here and its preset-ready byte at + 0xbbe (3.1.1 + 0xbc2) |
| `apple_eq_preset_add` | `0xbaa5c` | `0xc8a14` | V | structure |  |
| `apple_eq_preset_find` | `0x64504` | not found | none |  | not found: 2.3 seems to keep presets in a list at 0x439c10 (literal in 0x6efe8), not at library + 0xbbc |
| `apple_eq_preset_choose` | `0xc5cf0` | `0xd5c0c` | V | structure |  |
| `apple_list_row` | `0x1b758` | `0x1f9cc` | V | structure, wrapper order | calls vtable + 0x108 where 3.1.1 calls + 0x10c |
| `apple_view_find` | `0x5d4e4` | `0x66d94` | V | structure, 11 aligned callers |  |
| `apple_list_select` | `0xc60ac` | `0xd609c` | V | structure (ratio 1.0) |  |
| `site_list_wheel` | `0x86700` | `0x9106c` | V | structure (ratio 0.88) | `cmp r4, #0`: rows in r4 and the list in r5, swapped from 3.1.1 |
| `apple_list_event` | `0x8150c` | `0x8ce34` | V | structure |  |
| `apple_list_draw` | `0x5cdc4` | `0x664dc` | V | structure, call graph |  |
| `apple_list_to_top` | `0xab52c` | `0xbb288` | I | structure (ratio 0.73, next 0.71) | a near twin scores almost the same |
| `apple_view_invalidate` | `0x9107c` | `0x9d680` | V | structure, 2 aligned callers |  |
| `apple_view_shown` | `0xe3ddc` | not found | none |  | not found |
| `apple_wheel_click` | `0x625f4` | `0x6caec` | V | structure | a `b` to 0xf461c, as 3.1.1's is a `b` to its click |
| `apple_ms` | `0x6c218` | not found | I | call graph | 0x87de0 takes the same callers but stores to a pointer instead of returning milliseconds; not confirmed |
| `apple_timer_init` | `0x8bddc` | `0x974bc` | V | structure |  |
| `apple_timer_period` | `0xcdd84` | `0xdca54` | V | structure, 4 aligned callers |  |
| `apple_timer_start` | `0xd2bd0` | `0xe3a3c` | V | structure, 2 aligned callers |  |
| `apple_timer_stop` | `0xd3aa0` | `0xe4954` | V | structure, 7 aligned callers |  |
| `apple_gc_clip` | `0xc9c2c` | `0xd89ec` | V | structure |  |
| `apple_gc_new` | `0xf745c` | `0x100304` | V | structure, 12 aligned callers | allocates the same 0x44 bytes |
| `apple_gc_view` | `0x66efc` | `0x71e04` | V | structure |  |
| `apple_gc_colour` | `0xcac3c` | `0xd9970` | V | 9 aligned callers | copies the three bytes to gc + 0x11 inline, as 3.1.1's does through a copy |
| `apple_gc_fill` | `0xa4a38` | `0xb40c0` | V | structure |  |
| `apple_gc_done` | `0x102318` | `0x10a4e4` | V | structure |  |
| `apple_seek` | `0xa3588` | `0xb2844` | V | 4 aligned callers | whence values not checked |
| `apple_copybits` | `0xd6f6c` | `0xe684c` | V | structure, 4 aligned callers |  |
| `site_np_string` | `0x7492c` | `0x7f70c` | V | structure | the same switch over 0x33xx IDs with 'VMax'/'VMin' tags; field offsets inside the provider not checked |
| `site_view_draw` | `0x5cd58` | `0x66020` | I | structure (ratio 0.74) | the function's push differs; registers not checked |
| `site_text_drawn` | `0x5bac0` | `0x64e8c` | V | structure (ratio 1.0) |  |
| `site_event` | `0x7cdf0` | `0x88e9c` | V | structure | same `cmp r4, #0` |
| `apple_ring_empty` | `0x12c970` | `0x128710` | I | call graph | the drain at 0x11f48c calls 0x128710 where 3.1.1's calls 0x12c970; not checked |
| `apple_engine_wait` | `0x129614` | `0x128fb8` | I | structure (ratio 0.70) |  |
| `apple_ring_count` | `0x12354c` | not found | none |  | not found |
| `apple_request_position` | `0xdc944` | `0xec490` | V | structure |  |
| `site_gl_request` | `0x89d80` | not found | none |  | not found |
| `site_gl_tick` | `0x81050` | `0x8c798` | I | structure (ratio 0.73) | 2.3 has no `mov r0, r1` before the timer restart; the `bl` to the timer start 0xe3a3c is the place |
| `site_gl_prefs_save` | `0xa79e8` | `0xb7590` | V | structure (ratio 0.80) | same `cmpne r1, #0`; the flag at + 0xb4c (3.1.1 + 0xb50) |
| `site_gl_eof_drain` | `0x116eac` | `0x11f4a4` | I | structure (ratio 0.47) |  |
| `site_gl_tx_mode` | `0x123f9c` | not found | none |  | not found |
| `site_gl_command` | `0x116774` | `0x11ddd4` | I | structure (ratio 0.74) | `ldrb r0, [r4, #0xd14]`: the engine's command byte at a different offset |
| `site_gl_play_stop` | `0x116e30` | `0x11e4b8` | I | structure (ratio 0.49) | the branch sense is inverted |
| `site_gl_output_mode` | `0x116000` | not found | none |  | not found |
| `site_gl_ring_setup` | `0x14ceec` | not found | none |  | not found |
| `site_gl_track_start` | `0x116480` | `0x11d75c` | I | structure (ratio 0.52) |  |
| `site_gl_track_started` | `0x11648c` | `0x11d76c` | I | structure (ratio 0.52) | `str fp, [r5, #0x368]` |
| `site_gl_other_decoder` | `0x115f60` | not found | none |  | not found |
| `site_gl_wav_short` | `0x4f0d0` | `0x5993c` | V | structure (ratio 0.99) | same `mov r5, r6` |
| `site_gl_worker_dsp` | `0x15a8c4` | not found | none |  | not found; the DSP chain's only caller is 0x11d8d8 |
| `site_gl_worker_bytes` | `0x15a8cc` | not found | none |  | not found |
| `site_gl_mp3_open` | `0xdb594` | not found | none |  | not found |
| `site_gl_aac_open` | `0xdbe78` | not found | none |  | not found |
| `site_gl_import` | `0xb693c` | `0xc4b24` | V | structure | same `movs r4, r0` in the track importer 0xc4a68 |
| `site_import_tracks` | `0xb6748` | `0xc4a68` | V | structure |  |
| `site_import_kind` | `0xb6c14` | `0xc4e68` | V | structure | `cmp r0, #0xc`: 2.3's importer switches on mhod kinds 0 to 12 only, where 3.1.1's goes to 17; the kind is read from sp + 0x414 (3.1.1 sp + 0x418) |
| `apple_browse_nth` | `0x6e400` | `0x78d60` | V | structure, 4 aligned callers | reads the order cache at list + 0x250 (3.1.1 + 0x264), entries from + 0xc (3.1.1 + 0x10), and the track count as a word at root + 0x2c (3.1.1 a halfword at + 0x2e) |
| `apple_file_tell` | `0x39d90` | `0x40350` | V | structure |  |
| `apple_text_width` | `0xd82a4` | `0xe7f24` | V | structure, call graph |  |
| `site_append` | `0x47ea4` | `0x4fb50` | I | structure | 0x4fb50 is apple_add_row's match; 3.1.1's append 0x47ea4 has no clear match (prop suggests 0x506ec) |
| `apple_hold_add` | `0xb1cd4` | `0xc0a60` | V | structure |  |
| `apple_append` | `0x47ea4` | not found | I | call graph | candidate 0x506ec, not checked |
| `apple_add_row` | `0x472f0` | `0x4fb50` | V | structure |  |
| `apple_add_all` | `0x48878` | `0x51250` | V | structure |  |
| `apple_count_all` | `0x4de7c` | not found | none |  | not found |
| `apple_play_order` | `0x79418` | `0x849a4` | V | structure | reads the manager's + 0x86c (3.1.1 + 0xa74) and has six orders, not seven |
| `apple_remove` | `0x515e0` | `0x5b2ec` | V | structure |  |
| `apple_list_build_order` | `0x3a768` | `0x40ef4` | V | structure, 5 aligned callers |  |
| `apple_list_resolve_order` | `0x9afbc` | `0xa96ec` | V | structure, 2 aligned callers |  |
| `apple_list_valid` | `0xaa4f4` | `0xba364` | V | structure, 10 aligned callers |  |
| `apple_list_free_cache` | `0x53a4c` | `0x5eb7c` | V | structure (ratio 1.0) |  |
| `site_marquee_stepped` | `0xc4370` | `0xcf59c` | I | structure (ratio 0.35) | `mov r0, r6` before the invalidate 0x10601c |
| `site_marquee_pause` | `0xd2ad4` | `0xe393c` | V | structure | 2.3's pause timer 0xe38e8 has no 3/10 rule: it sets the timer to the start pause at + 0xe0 (`ldr r1, [r4, #0xe0]`) directly; view fields sit 4 bytes lower than 3.1.1's (+ 0xec width, + 0x120 pause byte) |
| `apple_chapter_count` | `0x3d67c` | absent | I | importer switch | absent, inferred: 2.3's importer handles mhod kinds 0 to 12 (V), so it never builds a database chapter object (kind 17); no function was matched |
| `apple_chapter_start` | `0x3d638` | absent | I | importer switch | absent, inferred: 2.3's importer handles mhod kinds 0 to 12 (V), so it never builds a database chapter object (kind 17); no function was matched |
| `apple_chapter_name` | `0x3d198` | absent | I | importer switch | absent, inferred: 2.3's importer handles mhod kinds 0 to 12 (V), so it never builds a database chapter object (kind 17); no function was matched |
| `apple_play_row` | `0xa781c` | `0xb7468` | V | structure |  |
| `apple_play_seek` | `0xa9c14` | `0xb9aa8` | V | structure (ratio 1.0) |  |
| `site_np_counter` | `0x74f0c` | not found | none |  | not decoded: the provider 0x7f70c is found, its 0x3326 arm is not |
| `site_np_elapsed` | `0x74e74` | not found | none |  | as site_np_counter |
| `apple_audio_chapters` | `0xa80ac` | not found | none |  | not found; the AAC chapter table exists (0xec2c0) but its two readers were not matched |
| `apple_audio_chapter` | `0xa81a8` | not found | none |  | not found; the batch's candidate 0xb972c is the EQ setter |
| `site_notes_title` | `0x72400` | not looked for | none |  | not looked for: 2.3 has no Podcasts menu and 0175 rules Lyrics out on the 3G |
| `site_notes_length` | `0x722b0` | not looked for | none |  | not looked for, as site_notes_title |
| `site_notes_text` | `0x72358` | not looked for | none |  | not looked for, as site_notes_title |
| `site_music_tick` | `0xd1c58` | not found | none |  | not found; the browse object's music tick has no clear match |

### Sites outside this map

Extensions in `rainbos-extensions` hard-code a few 3.1.1 addresses that are not in `apple.ld`: Hold Menu's script
2120 bytecode at `0x1bb168`, Lyrics' script words at `0x1b9818`, `0x1bb5d4`, `0x1bb63c`, `0x1bb640` and its call to
`0xa0ae8`, Album Art's `0x1b9d0`, and Gapless's `0x11640c`. They belong to each extension's port, not to the core,
and are not mapped here.

## Safe start on the 3G's buttons

RainbOS 4G's safe start is **Menu and Play held from the reset until the menu shows** (core `README.md`; the core
reads Menu 0x10 and Play 0x08 at the parse driver, about 6 s after reset). On the 3G that combination is the reset.

The 3G's key combinations (R, iPodLinux's key combinations page, archived 2009, and Apple's support notes via 0174):

| Combination | 3G meaning |
| --- | --- |
| Menu and Play | reset |
| Previous and Next, after a reset | disk mode |
| Previous, Next and Select, after a reset | diagnostic mode |
| Previous, after a reset | the old ipodloader's second firmware, when installed |

**Proposal: Menu and Select, held from the reset until the menu shows.** It holds no Previous and Next pair, so it
cannot start disk or diagnostic mode; it is not the reset; and it keeps Menu, as the 4G's does. From the reset, the
thumb stays on Menu and the other finger moves from Play to the wheel's centre. On the 4G Menu and Select is the
reset, so the two models' safe starts differ and each model's guide names its own.

How the core reads it on the 3G (V for Apple's code, R for the bits):

- 2.3 has no click wheel driver and no word of held buttons like 3.1.1's `0x10419c6c`. Each button task
  (`MenuBtnTask` `0x13c434`, `PlayBtnTask` `0x13c7d8` and three more, started at `0x20264` onward) runs the common
  button loop `0x58e38`, which reads its pin through `0x9eec0`; that reads the GPIO input register that `0x80cb8`
  computes as `0xcf000000 + 4 * (port + 4 * 3)`, `0xcf000030` for GPIO A (V).
- Rockbox reads the 3G's buttons from GPIO A's input, active low: Next `0x01`, Select `0x02`, Play `0x04`, Previous
  `0x08`, Menu `0x10`, and the hold switch `0x20`, low when hold is on, which also pulls every button low (R).
- So the check is one register read at the parse hook: safe start when bit `0x20` is high, and bits `0x10` and
  `0x02` are both low. A level input shows a button held since the reset, so the 4G's problem of ticket 0169, a
  wheel that reports only changes, does not arise, and the core's wheel query has no 3G counterpart.
- The bit order should be confirmed against Apple's button objects (the masks `0xfc848` stores) or a player before
  the guide prints it.

## The 3G cells of 0175 marked "if"

| 0175 row | The "if" | Answer from the image |
| --- | --- | --- |
| Platform | if 2.x has the hook sites | Yes. All 11 hook sites and the 3 vectors are there (V); seven stubs change their displaced word or registers. The resource lookup `0x80890`, the global lookup `0xa10ac`, the parse driver `0xe4064`, the event loop `0x88e60` and the list and screen natives are all found. |
| Shuffle fixes | if the bugs are there | Yes. Bug 3 is in the album shuffle `0x54240` (V). Bug 2 is there in the same form, a once-a-boot seed from a timer read, but inlined at four call sites (`0x54470`, `0x54590`, `0x54654`, `0xe1328`) around the generator `0xc31b4` (V). |
| EQ pre-cut | if the EQ is Apple's software EQ | Yes. The same five-stage software EQ in fast RAM, loaded by `0x4228`, with no hardware tone branch (V). |
| Fast EQ | if the EQ is Apple's software EQ | Yes. The fast-RAM EQ code aligns at 0.98 to 1.0, same block sizes, so `eqfast.S` fits the same space at the new fast-RAM addresses (V). |
| WAV fix | if the decoder stops early | Yes. The same `add r0, r0, r5` at `0x59908` (V). |
| Long audiobook fixes | Not worth it, probably | The limits are in the code: the `mdhd` refusal, the integer chapter times and the 127-chapter caps (V). 2.3 has no audiobook speed and no Podcasts menu, so the cell's reasoning still stands; the fixes would port if the owner wants them. |
| Now Playing list fix | if the caches are the same | Partly. The three functions the fix replaces are there with the same roles (V), but a list's order caches sit at + 0x250 with entries from + 0xc and the track count is a word at root + 0x2c, so `now_playing.c` needs per-model offsets. Whether 2.3 builds the same duplicate caches needs the emulator. |
| Album Mix | if the hidden mode is there | Yes. Starting a shuffled play list reads settings + 0x93 and passes it to the album shuffle, as 3.1.1 does (`0xe121c`, V). Whether any menu sets it was not checked. |
| Crossfeed | if the audio path allows | The hook point exists: the DSP chain `0x11d238` runs the EQ first and `0x11d278` follows it (V). Whether the PP5002 has the CPU time needs the emulator or a player. |
| Custom EQ | if the EQ is Apple's software EQ | Yes, as EQ pre-cut. The preset add `0xc8a14` and the preset choose `0xd5c0c` are found (V); the preset find is not, because 2.3 seems to keep presets in a list at `0x439c10` (I). |
| Hold Menu | if 2.x binds the hold in a script | The mechanism is there: 2.3 posts the same `kHld` event (`0xa2a64`, alignment 1.0) and its key dispatcher `0xbbec0` runs the script bound to an event and key through `0x9d89c`, as 3.1.1's `0xabfbc` does through `0x91404` (V). Which script 2.3 binds to Menu's hold needs its start-up script decoded (not done). |
| Long Names | if 2.x has the scrolling text view | Yes. The scrolling text view's step `0xcf500` and pause `0xe38e8` are there (V for the pause), with fields 4 bytes lower; 2.3's pause has no 3/10 rule, so the extension's pause site becomes `0xe393c`. |
| Mono Audio | if the audio path allows | As Crossfeed. |
| Quick Scroll | if the touch wheel reports speed | Yes, to the list: 2.3's list wheel handler `0x90fe4` turns movement into rows after the same acceleration, and `0x9106c` holds the rows in r4 (V). Whether the 96-step touch wheel reaches the accelerator's fast range needs a player. |

## What porting the core to the 3G costs

What is found and what is not, for the core alone (the SDK's 125 symbols are extra, for extensions):

| Area | State | Work |
| --- | --- | --- |
| Build: per-model address tables in `build.py`, `core.ld`, `hooks.S` and a 3G `apple.ld` | all addresses above | 2 days to make the build take a model, then fill the 3G's |
| Hook stubs | 14 of 14 found; 7 stubs change | 1 day |
| Shuffle, WAV, `mdhd`, chapter fixes | found; Bug 3 and Bug 2 re-derived for 2.3's registers and four seed sites | 1 to 2 days |
| AAC seek fix and the cached read | not found | 2 days to find the decoder overlay and the read, or drop them on the 3G |
| Now Playing list fix | functions found; offsets differ | 1 day, plus an emulator run to see the saving |
| Fast EQ and EQ pre-cut | found, same code | half a day |
| Safe start | GPIO read, simpler than the 4G's | half a day, plus a player check of the bits |
| Crash screen | vectors found; LCD, buttons, CPU and COP control, fast RAM are all PP5002 (R) | 2 to 3 days |
| Code-cache sync and the uncached window | PP5002 differs (R) | 1 to 2 days of research, then the emulator |
| Heap and disk-type report | heap control block found (I); ATA device object not found | 1 to 2 days |
| Strings, menus, lists, Options | functions found; resource IDs, global IDs and struct offsets not checked | 2 days |
| Total | | about 15 to 20 working days |

Not in the total:

- **PP5002 emulation** (0180). `rainbow-emu` runs the PP5020 only. Without it every step above is checked only
  against the image until a player arrives, so 0180 decides how much of this can be tested before 0194.
- **The SDK.** Of its 125 symbols, 82 are V, 21 I and 22 not found. Most not-found ones serve Gapless, Chapters and
  Lyrics, which 0175 puts last or rules out on the 3G. Extensions also hard-code struct offsets that moved, so each
  extension's port needs its own pass; Gapless needs the most, since 2.3's engine layout differs throughout.

Compared with the 4G Color, which shares 3.1.1's generation, the 3G costs more in three places: the hardware layer
(PP5002), the moved struct offsets, and the lack of an emulator. The code paths themselves are close enough that the
core's design needs no change.

## Needs a player or the emulator

- The button bits in GPIO A and the safe-start combination on a real 3G.
- Whether the DSP chain's stage after `0x11d278` changes the slot, and the PP5002's CPU time for Crossfeed and Mono
  Audio.
- The uncached window and cache commands the core needs to write code and tables on the PP5002.
- A free span of fast RAM for the crash record.
- Whether 2.3 builds the duplicate order caches the Now Playing fix removes.
