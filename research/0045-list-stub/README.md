# 0045 list stub

The research stub behind
[the list-screen findings](../../../rainbow-ipod-installer/docs/research/apple-list-screens.md), ticket 0045. It
opens a four-row extension list on Apple's list screen `0x2610`, marks the chosen row, and leaves the mode on Menu.
It is not part of the core.

| File | What it is |
|---|---|
| `list.c` | the stub: the not-found trampoline, four extension functions (`0x1000` to `0x1003`) and the two vtable hooks |
| `syms.json` | names and addresses of the Apple functions the stub calls, for the linker |
| `run.sh` | builds the stub and runs it in `rainbow-emu`'s `break_log` |

Nothing built is committed: `run.sh` writes the object, the linked blob and screenshots under `out/`, which git
ignores. The stub contains no Apple bytes; the image is read from your own copy at run time.

## Build and run

Needs Apple clang, `python3`, [`rainbow-emu`](../../../rainbow-emu) built with `cargo build --release --examples`, the
stock 3.1.1 image and a testlib disk image. The defaults are `~/ipod-research/4g-mono/stock/Firmware-4.3.1.1` and
`tools/testlib/runs/e1.img`; override with `FIRMWARE`, `DISK` and `EMU`.

```sh
./run.sh --do press:select --do wait:1000 --do turn:9 --do wait:500 --do press:select --do wait:1000 \
    --do shot:$PWD/out/chosen.png --do peek:0x10381000:8
```

`run.sh` links the stub at `0x380000` with the ARMv4T spike's `minilink.py`, then, at step 0, loads it at
`0x10380000` and changes four words: the not-found exit at `0x94b7c`, the browse vtable words at `0x262e4` and
`0x262fc`, and the Composers action word at `0x1b1b9c`. It boots and highlights Music, Composers; the extra
arguments continue from there. The peek prints the debug block: magic, mode, the two controllers' C pointers, the
chosen row, and counts of choices, entries and Menu presses. Expect `45454545 00000001 11f54c9c 11f54b60 00000001
00000001 00000001 00000000` after choosing Rock.

The vtable words hold offsets from the vtable `0x26294`, not addresses, so `run.sh` writes `h50 − 0x26294` and
`h68 − 0x26294`. The contracts the stub relies on are in the findings' Method section.
