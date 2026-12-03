# The RainbOS 4G core

Milestone M1, [ticket 0033](../../rainbow-ipod-installer/issues/initial-research/0033-the-smallest-core-safe-boot-one-file-read-and-a-heap-report.md):
the smallest core that proves the build, the write and the recovery, and takes the first heap measurements. It
does three things.

- **Safe-boot check.** It reads the buttons the click wheel driver holds at `0x10419c6c` when the database parse
  driver starts, about 0.13 s after reset in the emulator, and records whether Menu and Play are both held. Menu+Select
  resets the player and Select+Play enters disk mode, so the combination collides with neither. Nothing acts on it
  yet: there are no extensions to skip.
- **One file read.** It reads `RainbOS\hello.txt` from the data volume through Apple's file layer, open, read and
  close, and copies the first 48 bytes into the report.
- **Heap report.** It writes `RainbOS\heap.txt`: free heap (`0x103ca088`), used bytes, the allocation count, a
  walk of the free list, and the region table at `0x103cdca0`. It samples when the parse driver starts, when the
  importer exits, and every 10 s for the first minute, then every minute.

## Build and test

```sh
python3 core/build.py --stock ~/ipod-research/4g-mono/stock/Firmware-4.3.1.1
python3 core/test_e2e.py
```

`build.py` compiles `core.c` and `hooks.S` with Apple's clang for the ARM7TDMI in ARM state, links them with
`ld.lld` at `0x356f20`, right after Apple's image, and writes `build/core/rainbos-core.json`, a patch for the
installer's `build` command. It refuses any instruction outside ARMv4T, Thumb code, and a hook whose replaced
instruction differs from what its stub runs. Each hook write carries the SHA-256 of the stock instruction it
replaces, so the patch holds no Apple bytes. `--stock` also checks the hook sites against the stock binary. The
core is about 4.4 KiB, so `osos` outgrows the 236 bytes before `aupd`, and the installer moves `aupd` to
`0x367800` on a player that still has Apple's layout.

`test_e2e.py` builds the core, builds a firmware area with it through `rainbow-installer build`, and boots it in
`rainbow-emu` on a 100-track `testlib` disk that holds `RainbOS/hello.txt`: once with Menu and Play held from
reset, once without, and once on USB power. It reads the report back off each disk with `testlib cat`. It needs
Apple's firmware, which is not in this repository, and built copies of rainbow-emu, the installer and testlib;
`paths.py` finds them and names the variables that override each path. A run takes about 20 s.

`measure_heap.py` boots stock 3.1.1 on libraries of increasing size and prints a table of free heap at each point
that matters. The results are in the installer repository's
[heap research](../../rainbow-ipod-installer/docs/research/heap-at-run-time.md).

## Where it runs

| What | Where |
|---|---|
| Code and initialised data | `0x356f20` up, appended to `osos`; Apple's code runs at its image offsets through the alias at 0 |
| `.bss`, about 15 KiB | after the code, not in the image; the first hook zeroes it, because nothing reloads it on a warm reset |
| Apple's functions | bound by address in [`apple.ld`](apple.ld), addresses only |

Each hook replaces one instruction with `bl` into a stub in [`hooks.S`](hooks.S). The stub saves what C may
change and the flags, calls the core, restores them, runs the replaced instruction and returns. Each site is one
where `lr` is free and the replaced instruction does not depend on where it runs.

| Site | Replaced | When | Calls |
|---|---|---|---|
| `0xd31b8` | `mov r4, r0` | the database parse driver starts, in the interface task, with the volume mounted | `core_boot` |
| `0xb7420` | `add r0, sp, #0x64` | the importer's normal exit | `core_import` |
| `0x7cdec` | `ldr r4, [r5, #0x20]` | the interface task's event loop receives an event, several times a second | `core_event` |

All three run in the interface task, the one that runs the parse driver and most of Apple's own file access. A
first version wrote from the watchdog task, which wakes every 10 s; there each open took seconds and each write
failed with -13, so the file layer belongs to the interface task. `core_event` does nothing until `core_boot` has run,
and nothing from any task whose stack is more than 64 KiB from the one `core_boot` ran on.

The core writes nothing on external power, GPIO C2 low for FireWire or D3 high for USB, because a host may have
the volume mounted then. Apple's open with mode 2 creates or truncates the file. Every write rewrites the whole
report, whose lines have a fixed width; once the report is full, each new sample replaces the last line.

## The report

```text
RainbOS 4G core M1 heap report, format 1
safe boot: not held (buttons 0x0, Menu+Play, read at parse)
iram 0x4000601c: 0x...
power: battery (gpio c 0x4, d 0x0)
read RainbOS\hello.txt: 14 bytes "hello, player."
event=boot ms=127 free=27247000 used=879720 allocs=1172 free_blocks=1 free_sum=27247000 largest=27247000 write_errors=0 last_error=0 regions=2 0x103ca0a4+0x3bf4 0x10530d24+0x1acf2d4
event=import ms=154 free=26804368 ...
event=tick ms=10111 free=1882144 used=26261948 allocs=8792 free_blocks=7 free_sum=1882144 largest=1879732 ...
```

`ms` is time since reset. `write_errors` counts failed writes of the report and `last_error` is the last
error Apple's open or write returned; a failed write is tried again at the next tick. During playback of the
one-second test tracks, opens failed now and then with -19 and -12 while the read-ahead cache held many files. `free_blocks`, `free_sum` and `largest` come from walking the free list; another task
can change it during the walk, so every pointer is checked and a walk that fails reports zeros. In the emulator
the sum matches the free word exactly. `buttons` uses the wheel's bits: Select 1, Next 2, Previous 4, Play 8,
Menu 0x10. `iram 0x4000601c` is the word the run-time findings tie to the heap's start, read when the parse
driver starts. The report needs the parse driver: it identifies the interface task, and without it the core
writes nothing.
