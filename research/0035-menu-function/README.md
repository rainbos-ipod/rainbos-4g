# 0035 menu function

The research extension behind ticket 0035's check of the menu-item path, which
[the menu-item findings](../../../rainbow-ipod-installer/docs/research/menu-item-extension-code.md) left open. It
is a real extension, loaded by the core from `RainbOS\ext`: it registers one function through the RainbOS API,
points the action word of Music > Composers at the function's ID with `patch_word`, counts calls in a debug
block at `0x10381000`, and logs its first three calls to `RainbOS\load.txt`. It is not part of the build.

| File | What it is |
|---|---|
| `menu.c`, `extension.json` | the extension |
| `run.py` | builds the core, the extension, a firmware area and a disk, and measures in `break_log` |

```sh
python3 research/0035-menu-function/run.py [--selections 200]
```

`run.py` highlights Music > Composers and runs three phases: 200 s idle, then 200 presses of Select with the
function returning 1, then 200 with it returning 0, which it sets by poking the debug block. After every second
or press it samples the length of the script engine's free list of 0x54-byte objects (`break_log`'s `chain` step
from the head at `0x1041ba20`), the allocator's free bytes and the call count. A breakpoint just after the lookup
hook's call to `core_function_object` records each object built. Before and after the phases it reads the core's
function table and the extension's image in RAM, and compares the image with the container's, relocated to where
it loaded. It takes about 5 minutes and writes under `build/research-0035`.

## What it showed (2026-12-03, rainbow-emu)

- **Apple's generic constructor alone does not make a callable function.** An object from `0x12e948(0x10393d60,
  0, 0)` has `+0x2c` and `+0x34` empty, so `0x9cf04` passes a null function to `0x95778` and the C entry never runs.
  Apple's lookup builds its native functions with `0x12e894(0, entry, nargs, flags, scope, tagged ID)`
  (`0x94978`), which takes a 0x54-byte block from the same pool and runs `0x12acd0`, which points `+0x34` and
  `+0x2c` at the object itself. The core uses that.
- **The hook at `0x94b7c` works with it.** ID `0x1000` arrives untagged in `r0` with `r7 = 1`. The function runs
  with `nargs` 1, `argv[0]` the wrapped menu event and the global scope as receiver. Building the object looks up ID
  4 on the way, which re-enters the hook and gets nil.
- **The objects go back to the pool.** Function objects never reach the allocator: `0x960e4` hands out 0x54-byte
  blocks from a free list headed at `0x1041ba20`, and `0x96070` puts them back, so the allocator's free bytes
  can't show whether they are released. The free list's length can. It was 4 at all 603 samples, after every
  second of idling and after every press. Each of the 392 calls built its object in the same block, `0x11e9e640`,
  which is only possible if the previous one went back to the list.
- **The list is a stack.** `0x96070` pushes a freed block at the head and `0x960e4` pops the head. In one
  selection two 0x54 objects are built, both through `0x12e894`: first a native member function, by `0x94978` for a
  member the selection's bytecode calls, then ours. Ours is freed first and the
  member's after it. So after a selection the head is the member's block and ours is second, and the next
  selection pops them in the same order. That is why an earlier reading of the head showed another address.
- **Nothing the core holds was freed.** After the 400 presses the core's table still held one function at the
  same address, and the extension's 356-byte image in RAM still matched the container relocated to its block.
  The allocator's free bytes went from 1,871,952 to 1,871,132 and dipped to 1,863,468 on the way; the idle
  phase dipped too, to 1,871,252. Those are the allocator's blocks, not the pool's.
- **A zero return changes nothing on the menu path.** The call path returns the C function's value as success or
  failure (`0x12e168`, `0x95778`), and `0x9cf04` turns both a failed call and a nil result into status 0, so
  `0x91404` returned 0 either way and the screen stayed on the Music menu. Bytecode calling an extension function
  was not checked; there a zero return may count as a failed call.
- **Not every press reached the function.** 392 of the 400 did. The second phase ended at 188 calls and the third
  added 204, so some presses ran late, and 8 never did. Why was not looked into. Each call built exactly one
  object.

| Phase | Samples | Calls | Pool list length | Free bytes, first and last | Objects built |
|---|---|---|---|---|---|
| idle, 200 s | 201 | 0 | 4 | 1,871,952 and 1,871,952 | none |
| return 1, 200 presses | 201 | 188 | 4 | 1,871,952 and 1,871,252 | 188, all at `0x11e9e640` |
| return 0, 200 presses | 201 | 204 | 4 | 1,871,252 and 1,871,132 | 204, all at `0x11e9e640` |

An earlier version of this note took free heap staying at 1,872,488 bytes over 400 selections as the evidence
that objects are released. That was unsound: the objects come from the engine's pool, so the allocator could not
have shown a leak. It also read the pool's head, which is the member function's block, not ours.
