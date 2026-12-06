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

@ The database parse driver, after its push: the data volume is mounted, and this task's stack is large.
@ r0 still holds the driver's argument, which core_boot takes.
HOOK hook_boot, core_boot, mov r4, r0

@ The importer's normal exit, after the library is in memory.
HOOK hook_import, core_import, add r0, sp, #0x64

@ The interface task's event loop, after it receives an event: several times a second, in the task that runs
@ the parse driver and most of Apple's file access.
HOOK hook_event, core_event, ldr r4, [r5, #0x20]

@ The EQ pre-cut (ticket 0069, eq.c). Apple's EQ loader 0x105884, on the COP, has copied the preset's records
@ into the EQ block and is about to mark it ready; r7 holds the block. lr was pushed on entry and the loop's calls
@ have spent it, so it is free.
HOOK hook_eq_precut, core_eq_precut, mov r0, #1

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
