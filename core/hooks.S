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
HOOK hook_boot, core_boot, mov r4, r0

@ The importer's normal exit, after the library is in memory.
HOOK hook_import, core_import, add r0, sp, #0x64

@ The interface task's event loop, after it receives an event: several times a second, in the task that runs
@ the parse driver and most of Apple's file access.
HOOK hook_event, core_event, ldr r4, [r5, #0x20]
