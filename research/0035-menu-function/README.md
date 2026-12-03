# 0035 menu function

The research extension behind ticket 0035's check of the menu-item path, which
[the menu-item findings](../../../rainbow-ipod-installer/docs/research/menu-item-extension-code.md) left open. It
is a real extension, loaded by the core from `RainbOS\ext`: it registers one function through the RainbOS API,
points the action word of Music > Composers at the function's ID with `patch_word`, and counts calls in a debug
block at `0x10381000`. It is not part of the build.

| File | What it is |
|---|---|
| `menu.c`, `extension.json` | the extension |
| `run.py` | builds the core, the extension, a firmware area and a disk, and measures the heap in `break_log` |

```sh
python3 research/0035-menu-function/run.py [--rounds 10] [--presses 20]
```

`run.py` highlights Music > Composers and runs three phases of equal length, sampling after each round: idle, then
Select pressed with the function returning 1, then with it returning 0, which it sets by poking the debug block.
Each sample has the allocator's free bytes, used bytes and allocation count, and the head of the script engine's
free list of 0x54-byte objects at `0x1041ba20`. The default takes about 5 minutes. Everything it writes is under
`build/research-0035`.

## What it showed (2026-12-03, rainbow-emu)

- **Apple's generic constructor alone does not make a callable function.** An object from `0x12e948(0x10393d60,
  0, 0)` has `+0x2c` and `+0x34` empty, so `0x9cf04` passes a null function to `0x95778` and the C entry never runs.
  Apple's lookup builds its native functions with `0x12e894(0, entry, nargs, flags, scope, tagged ID)`
  (`0x94978`), which takes the same 0x54-byte block from the same pool and runs `0x12acd0`, which points `+0x34` and
  `+0x2c` at the object itself. The core uses that.
- **The hook at `0x94b7c` works with it.** ID `0x1000` arrives untagged in `r0` with `r7 = 1`. The function runs
  with `nargs` 1, `argv[0]` the wrapped menu event and the global scope as receiver. Building the object looks up ID
  4 on the way, which re-enters the hook and gets nil.
- **The objects are released.** Every selection built its object in the same block, `0x11e9e8d8`, and after each
  one that block was back on the engine's free list. Over 200 selections returning 1 and 200 returning 0, free
  heap stayed at 1,872,488 bytes and used heap at 26,278,496, as over the idle phase of the same length. The
  allocator's count at `0x103ca090` rose by about 480 a round of 20 selections against about 220 a round while
  idle, but with free and used bytes unchanged it counts calls to the allocator, not live blocks. The extension's code, data and the core's table were never freed: the
  function ran all 400 times and the free byte count never moved.
- **A zero return changes nothing on the menu path.** The call path returns the C function's value as success or
  failure (`0x12e168`, `0x95778`), and `0x9cf04` turns both a failed call and a nil result into status 0, so
  `0x91404` returned 0 either way and the screen stayed on the Music menu. Bytecode calling an extension function
  was not checked; there a zero return may count as a failed call.

| Phase | Selections | Free heap | Used heap | Pool head |
|---|---|---|---|---|
| idle, 200 s | 0 | 1,872,488 | 26,278,496 | `0x11eaa278` |
| return 1 | 200 | 1,872,488 | 26,278,496 | `0x11eaa278` |
| return 0 | 200 | 1,872,488 | 26,278,496 | `0x11eaa278` |
