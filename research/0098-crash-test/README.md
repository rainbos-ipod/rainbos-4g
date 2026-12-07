# 0098 crash test

An extension that crashes the player on purpose, for the core's [crash screen](../../core/README.md#the-crash-screen)
(ticket 0098). It is not part of a release; `core/test_crash.py` loads it, and ticket 0099 installs it on the
player by hand. `RainbOS\crash-test.txt` says how it crashes, in its first word:

| Word | What it does |
|---|---|
| `undef` | an undefined instruction in the extension, on the CPU, at the first event 12 s after reset |
| `data` | a data abort there, the same way. rainbow-emu has no aborts, so the extension enters the vector at `0x10` as the ARM7TDMI does: abort mode, IRQ and FIQ off, `spsr` the faulting `cpsr`, `lr` the faulting instruction + 8 |
| `init` | an undefined instruction in `rainbos_init`, as the extension loads |
| `cop` | an undefined instruction in the extension on the COP, as the audio engine takes its first command (`site_gl_command`), when a song starts |
| `core` | an undefined instruction in Apple's code: as it loads it rewrites Apple's event loop at `0x7cdf8`, so the next event faults there, with no extension's code at the fault, in `lr` or on the stack |

With no file, or another word, it loads and does nothing, which is how a changed copy is checked to load again.

On the player, put `crash-test.rbx` from `python3 core/build_ext.py --stock <Firmware-4.3.1.1> research/0098-crash-test`
in `RainbOS\ext\` and one of the words in `RainbOS\crash-test.txt`. Remove both afterwards, and `RainbOS\skip.txt`
with them.
