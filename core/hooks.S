@ The hook stubs. Each Apple site holds `bl <stub>` in place of one instruction. A stub saves what C may change,
@ calls the core, restores, runs the instruction the bl replaced, and returns after the site. Each site is chosen so
@ that lr is free there and the replaced instruction does not depend on where it runs.
@
@ The words after each `_displaced` label must equal the stock instruction at the site; build.py checks them.

    .syntax unified
    .arm
    .section .text.hooks, "ax"

.macro HOOK name, func, displaced:vararg
    .global \name
\name:
    stmfd   sp!, {r0-r4, r12, lr}
    mrs     r4, cpsr
    stmfd   sp!, {r4}
    bl      \func
    ldmfd   sp!, {r4}
    msr     cpsr_f, r4
    ldmfd   sp!, {r0-r4, r12, lr}
    .global \name\()_displaced
\name\()_displaced:
    \displaced
    mov     pc, lr
.endm

@ The click wheel task, 0x159ae4, at 0x159b0c just after its setup 0x155644 has configured the controller and
@ before the task loops: asks the wheel for the buttons held now, so a hold from reset survives being let go
@ before the database parse driver (ticket 0169). This runs before core_boot, so core_wheel_start writes only
@ initialised data.
HOOK hook_wheel_start, core_wheel_start, mov r6, #0

@ The database parse driver, after its push: the data volume is mounted, and this task's stack is large.
@ r0 still holds the driver's argument, which core_boot takes.
HOOK hook_boot, core_boot, mov r4, r0

@ The database parse driver's exit, after the import and the read-ahead cache fill (ticket 0292): lr was spent by
@ 0x4d4bc, and all paths through the driver reach this instruction before pop.
HOOK hook_load, core_load, mov r0, r5

@ The importer's normal exit, after the library is in memory.
HOOK hook_import, core_import, add r0, sp, #0x64

@ The interface task's event loop, after it receives an event: several times a second, in the task that runs
@ the parse driver and most of Apple's file access.
HOOK hook_event, core_event, ldr r4, [r5, #0x20]

@ The EQ pre-cut (ticket 0069, eq.c). Apple's EQ loader 0x105884, on the COP, has copied the preset's records
@ into the EQ block and is about to mark it ready; r7 holds the block. lr was pushed on entry and the loop's calls
@ have spent it, so it is free.
HOOK hook_eq_precut, core_eq_precut, mov r0, #1

@ The output's audio stages (ticket 0107, audio.c). The DSP chain 0x115b68, on the CPU's output worker, has run the
@ EQ on the slot: r6 the slot, r0 its length in bytes. core_audio(slot, bytes) runs the stages on it in place. The
@ chain pushed lr on entry and its call at 0x115c18 spent it, so it is free.
    .global hook_dsp_out
hook_dsp_out:
    stmfd   sp!, {r0-r4, r12, lr}
    mrs     r4, cpsr
    stmfd   sp!, {r4}
    mov     r1, r0
    mov     r0, r6
    bl      core_audio
    ldmfd   sp!, {r4}
    msr     cpsr_f, r4
    ldmfd   sp!, {r0-r4, r12, lr}
    .global hook_dsp_out_displaced
hook_dsp_out_displaced:
    mov     r4, r0
    mov     pc, lr

@ Apple's Artists count 0xe0498, after its push, as Artists or Album Artists opens: the extension list (list.c)
@ has gone.
HOOK hook_artists_recount, core_artists_recount, mov r4, r0

@ Disk mode's unmount, 0xbb7fc, after its push and the call that found the data volume, which spent lr: a computer
@ has set the player's configuration over USB, and 0xbb7fc is about to unmount the volume, retrying while any file
@ on it is open (ticket 0125). core_unmount tells the extensions that asked, so that each closes its files.
HOOK hook_unmount, core_unmount, mov r4, r0

@ Apple's hold-Select add to On-The-Go, 0xb1cd4, at its first instruction, from every browse list: r0 the manager,
@ r1 the row, or -1 for the chosen album or artist (ticket 0133, list.c). A `b` replaces the push, since lr still
@ holds the caller's return there. core_hold(&r0) may open Options and point r0 at a stand-in that makes the add
@ return at once. Then this runs the push and goes on after it.
    .global hook_hold
hook_hold:
    stmfd   sp!, {r0-r4, r12, lr}
    mrs     r4, cpsr
    stmfd   sp!, {r4}
    add     r0, sp, #4
    bl      core_hold
    ldmfd   sp!, {r4}
    msr     cpsr_f, r4
    ldmfd   sp!, {r0-r4, r12, lr}
    .global hook_hold_displaced
hook_hold_displaced:
    push    {r1-r7, lr}
    ldr     pc, =0xb1cd8
    .ltorg

@ The resource lookup 0x75584 at its exit, before it loads the result: r5 the type, r6 the ID, and the result at
@ sp + 4, 0 if nothing in the chain answered. core_resource(type, id, &result) may replace the result. The
@ function pushed lr on entry and pops pc, so lr is free here.
    .global hook_resource
hook_resource:
    stmfd   sp!, {r0-r4, r12, lr}
    mrs     r4, cpsr
    stmfd   sp!, {r4}
    mov     r0, r5
    mov     r1, r6
    add     r2, sp, #(8 * 4 + 4)
    bl      core_resource
    ldmfd   sp!, {r4}
    msr     cpsr_f, r4
    ldmfd   sp!, {r0-r4, r12, lr}
    .global hook_resource_displaced
hook_resource_displaced:
    ldr     r0, [sp, #4]
    mov     pc, lr

@ The About screen's version, 0x7669c, after 0x128b4c has formatted Apple's version as a C string at sp + 4, in a
@ buffer of 100 bytes, and before 0x465d0 converts it for the screen (ticket 0115). core_about_version(text)
@ rewrites it. The call to 0x128b4c spent lr, so it is free here.
    .global hook_about_version
hook_about_version:
    stmfd   sp!, {r0-r4, r12, lr}
    mrs     r4, cpsr
    stmfd   sp!, {r4}
    add     r0, sp, #(8 * 4 + 4)
    bl      core_about_version
    ldmfd   sp!, {r4}
    msr     cpsr_f, r4
    ldmfd   sp!, {r0-r4, r12, lr}
    .global hook_about_version_displaced
hook_about_version_displaced:
    mov     r2, #0xff
    mov     pc, lr

@ The script engine's global lookup, 0x949d0, at its not-found exit. A `b` replaces the exit's first instruction,
@ so this runs the whole exit: it asks the core for a function object for the ID, and stores that, or nil as the
@ stock exit does, in the caller's slot. Registers as the lookup leaves them: r4 the slot, r5 the found flag, r6
@ 0, and either the untagged ID in r0 with r7 = 1, or the tagged ID in r7 when 0x12f410 rejected it.
    .global hook_lookup
hook_lookup:
    cmp     r7, #1
    movne   r0, r7, asr #2
    bl      core_function_object
    movs    r1, r0
    movne   r6, #1
    ldreq   r1, =0x80000001
    mov     r0, r4
    bl      apple_store_ref
    str     r6, [r5]
    mov     r0, #1
    ldmfd   sp!, {r4-r8, pc}
    .ltorg

@ void core_sync_code(void)
@ Commits the CPU's cache to memory and then discards it, so that the next fetch of code the core wrote through
@ the window at 0x10000000 reads what it wrote. The commit does what Apple's flush at 0x6696c does. The discard is
@ Rockbox's commit_discard_idcache for the PP502x: it points every line's status word at an address nothing uses,
@ marked valid and clean. Interrupts stay off from the commit to the end of the discard, and nothing here writes
@ to memory, so no dirty line is lost.
    .global core_sync_code
core_sync_code:
    mrs     r12, cpsr
    orr     r3, r12, #0xc0
    msr     cpsr_c, r3
    ldr     r0, =0x6000c000
    ldr     r1, [r0]
    tst     r1, #1
    beq     2f
    ldr     r1, =0xf000f044
    ldr     r2, [r1]
    orr     r2, r2, #2
    str     r2, [r1]
1:  ldr     r2, [r0]
    tst     r2, #0x8000
    bne     1b
    ldr     r0, =0xf0004000
    add     r1, r0, #0x2000
    ldr     r2, =0x009fffff
1:  str     r2, [r0], #16
    cmp     r0, r1
    bne     1b
2:  msr     cpsr_c, r12
    mov     pc, lr
    .ltorg

@ The trampoline the loader copies for each extension hook. The site holds `b` to the copy. It saves the
@ registers and the flags, calls the handler with a pointer to r0-r12 and lr, restores them, runs the
@ instruction the site held and returns after the site. The loader fills the three words marked.
    .section .rodata.trampoline, "a"
    .global ext_trampoline, ext_trampoline_end
    .global ext_trampoline_displaced, ext_trampoline_return, ext_trampoline_handler
ext_trampoline:
    stmfd   sp!, {r0-r12, lr}
    mrs     r4, cpsr
    stmfd   sp!, {r4}
    add     r0, sp, #4
    mov     lr, pc
    ldr     pc, ext_trampoline_handler
    ldmfd   sp!, {r4}
    msr     cpsr_f, r4
    ldmfd   sp!, {r0-r12, lr}
ext_trampoline_displaced:
    .word   0                       @ the site's instruction
    ldr     pc, ext_trampoline_return
ext_trampoline_return:
    .word   0                       @ the site's address plus 4
ext_trampoline_handler:
    .word   0                       @ the handler
ext_trampoline_end:

@ --- Long audiobook fixes (ticket 0071) ---
@ Routines that build.py's AUDIOBOOK_FIXES branch to from Apple's code. They stay in .text.hooks, which the link
@ keeps with hook_boot, because nothing in the link refers to them. They reach Apple's code through absolute
@ addresses, which the core's link does not relocate. The findings are in
@ docs/research/audiobook-limits-measured.md (ticket 0052).
    .section .text.hooks, "ax"

@ The MP4 parser's mdhd case, 0x13576c, has read the box's first 0x18 bytes into r5 and found a version other than
@ 0 in r0, which stock refuses. For version 1 this reads the last 12 bytes, stores the timescale, at r5 + 0x14 in
@ version 1, at track + 0x40 and the 64-bit duration, saturated to 32 bits, at track + 0x44, counts the box's 0x24
@ bytes in r9 and goes on where the version 0 path does. Registers as the parser holds them: r7 the track, r8 the
@ file and sp its frame, so the extra bytes go below sp.
    .global ab_mdhd_version
ab_mdhd_version:
    cmp     r0, #1
    ldrne   pc, =0x1357e0           @ any other version: stock's refusal, -4
    sub     sp, sp, #12
    mov     r0, r8
    mov     r1, sp
    mov     r2, #12
    adr     lr, 1f
    ldr     pc, =0x141be0           @ the parser's read: (file, buffer, bytes) -> bytes read
1:  cmp     r0, #12
    addne   sp, sp, #12
    mvnne   r0, #0
    ldrne   pc, =0x1357e4           @ a short read fails the parse, as a short box header does
    add     r0, r5, #0x14
    bl      ab_be32
    str     r0, [r7, #0x40]
    mov     r0, sp
    bl      ab_be32
    mov     r3, r0                  @ the duration's high word
    add     r0, sp, #4
    bl      ab_be32
    cmp     r3, #0
    mvnne   r0, #0
    str     r0, [r7, #0x44]
    add     sp, sp, #12
    add     r9, r9, #0x24
    ldr     pc, =0x135848           @ the parser's loop, after the version 0 path
    .ltorg

@ The MP4 parser's chapter reader 0x11561c turns each chapter's duration into ms as delta / (timescale / 1000),
@ with the inner division in integers: exact at a timescale of 1000, 0.23% late at 44,100 and a division by zero
@ below 1000. Called from 0x1156ec in place of that, this returns delta * 1000 / timescale in r0, in 64 bits.
@ Registers as the reader holds them: r5 the MP4 object, with the chapter track's timescale at + 0x14, and sl the
@ stts entry it read, {count, delta}, big-endian. r4 is the reader's counter. A timescale of 0 gives 0.
    .global ab_chapter_ms
ab_chapter_ms:
    stmfd   sp!, {r4, lr}
    add     r0, sl, #4
    bl      ab_be32
    mov     r2, #1000
    umull   r3, r1, r0, r2
    mov     r0, r3
    ldr     r2, [r5, #0x14]
    cmp     r2, #0
    moveq   r0, #0
    ldmfdeq sp!, {r4, pc}
    mov     r3, #0
    adr     lr, 1f
    ldr     pc, =0x13f08            @ Apple's unsigned 64-bit divide: (r0, r1) / (r2, r3)
1:  ldmfd   sp!, {r4, pc}
    .ltorg

@ Chapters past the 127th. Three tables of 128 words hold a book's chapter starts on their way to Now Playing: the
@ MP4 parser's, in its static object at 0x1451e030 + 0x20; the copy 0x131f20 makes for the track, at 0x14514ee0;
@ and the player's, at 0x103c99c8, which every reader reaches through the getter 0xdc76c. AUDIOBOOK_FIXES points
@ each at a table here, of AB_CHAPTERS + 1 starts, and raises the caps to AB_CHAPTERS. The tables are reached
@ through the uncached window at 0x10000000, as Apple's are. They share one section so that the link keeps the two
@ that only build.py's patches name.
    .equ    AB_CHAPTERS, 1024
    .equ    AB_UNCACHED, 0x10000000

@ The chapter reader's stores into its table, at 0x115678 for the first start and 0x115714 for the rest: r0 the
@ index, r7 the start in ms. Changes r1.
    .global ab_chapter_store0, ab_chapter_store
ab_chapter_store0:
    mov     r0, #0
ab_chapter_store:
    ldr     r1, =ab_mp4_starts + AB_UNCACHED
    str     r7, [r1, r0, lsl #2]
    mov     pc, lr

@ The rest of 0x105aa8, from 0x105ac8, which copies the parser's starts from the second on for 0x131f20: r2 the
@ destination and r3 how many, already capped at the count. Returns 0, as stock does.
    .global ab_chapter_copy
ab_chapter_copy:
    ldr     ip, =ab_mp4_starts + AB_UNCACHED + 4
    mov     r1, #0
1:  cmp     r1, r3
    ldrlt   r0, [ip, r1, lsl #2]
    strlt   r0, [r2, r1, lsl #2]
    addlt   r1, r1, #1
    blt     1b
    mov     r0, #0
    mov     pc, lr
    .ltorg

@ The cached file read 0x57adc, from 0x57b98, when the cache holds nothing at the position or less than the
@ request: r1 the file's size, r5 the cache segment that holds the position or 0, r6 the bytes asked for, r7 the
@ open file with the position at + 0x1c, r0 the file's first segment. A segment holds the file from + 0xc, filled
@ for + 0x10 bytes. Stock reads from the disk when the request ends before the end of the file and otherwise
@ copies from the cache, filled or not: after a seek into the last partial 32 KiB block of a file the cache does
@ not hold (r5 0), 0x57c7c reads through a null pointer and the read returns -7, end of file; while the cache is
@ still filling, the copy returns whatever the unfilled buffer holds. Now a request that reaches the end copies
@ from the cache only when the segment is filled to the end, and reads from the disk otherwise. A read at or past
@ the end still returns -7. Changes r2, r3 and ip, which the paths taken set before they use them.
    .global ab_cache_read
ab_cache_read:
    ldr     r2, [r7, #0x1c]
    add     r3, r2, r6
    cmp     r3, r1
    ldrcc   pc, =0x57bc0            @ the request ends before the end: the disk, as stock
    cmp     r2, r1
    ldrcs   pc, =0x57c94            @ at or past the end: -7
    cmp     r5, #0
    ldreq   pc, =0x57bc0            @ nothing cached here: the disk
    ldr     r3, [r5, #0xc]
    ldr     ip, [r5, #0x10]
    add     r3, r3, ip
    cmp     r3, r1
    ldrcc   pc, =0x57bc0            @ the cache is not filled to the end yet: the disk
    ldr     pc, =0x57ba8            @ stock's copy from the cache
    .ltorg

@ r0 points at a big-endian word; returns it. Changes r1 and r2 only.
ab_be32:
    ldrb    r1, [r0]
    ldrb    r2, [r0, #1]
    orr     r1, r2, r1, lsl #8
    ldrb    r2, [r0, #2]
    orr     r1, r2, r1, lsl #8
    ldrb    r2, [r0, #3]
    orr     r0, r2, r1, lsl #8
    mov     pc, lr

    .section .bss.audiobooks, "aw", %nobits
    .balign 4
    .global ab_mp4_starts, ab_chapters, ab_player_chapters
ab_mp4_starts:                      @ the parser's table: the starts, the first 0
    .space  4 * (AB_CHAPTERS + 1)
ab_chapters:                        @ 0x131f20's: the count, then the starts from the second on
    .space  4 * (AB_CHAPTERS + 1)
ab_player_chapters:                 @ the player's: its track, the count, then the starts from the first, 0
    .space  4 * (AB_CHAPTERS + 3)
@ --- end of long audiobook fixes ---

@ --- Now Playing list fix (ticket 0095) ---
@ Apple's 0x3a768, which builds a list's order cache, from its second instruction on: build.py's NOW_PLAYING_FIXES
@ branch from its first, the push here, to now_playing.c's np_build_order, which calls this.
    .section .text.hooks, "ax"
    .global np_build_order_stock
np_build_order_stock:
    push    {r4, r5, r6, r7, r8, lr}
    ldr     pc, =0x3a76c
    .ltorg
@ --- end of Now Playing list fix ---
