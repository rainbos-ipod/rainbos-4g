# 0068 Hold Menu stub

The research stub behind [the Hold Menu findings](../../../rainbow-ipod-installer/docs/research/hold-menu.md),
ticket 0068. It is an extension with no hooks: its `rainbos_init` rewrites the four words of script 2120's code
through the core's `patch_word`, so that holding Menu for about a second goes to the main menu instead of toggling
the backlight. It is not part of the core and not the shipped extension; ticket 0081 builds that.

| File | What it is |
|---|---|
| `hold_menu.c` | the stub: checks all four words hold Apple's bytecode, then writes the new body |
| `extension.json` | its manifest, for `core/build_ext.py` |
| `run.py` | builds the core, the stub and Album Artists, and checks the jump home in `rainbow-emu` |

Nothing built is committed: `run.py` writes under `build/research-0068`, which git ignores.

## Run

Needs what `core/test_e2e.py` needs, found the same way by `core/paths.py`.

```sh
python3 research/0068-hold-menu/run.py
```

It boots four runs at once, about 15 s in all. With the stub, holding Menu for 1.5 s on Now Playing, and on an
album artist's albums opened through the Album Artists extension, lands on the main menu, and a short Menu after
leaves it there. Without the stub, the same hold leaves the screen unchanged. Expect:

```text
hold-np: after holding Menu the main menu, after a short Menu the main menu
hold-aa: after holding Menu the main menu, after a short Menu the main menu
control-np: after holding Menu not the main menu, after a short Menu not the main menu
control-aa: after holding Menu not the main menu, after a short Menu not the main menu
ok; the screens are in .../build/research-0068
```

## The traces behind the findings

These use `rainbow-emu`'s `break_log` example, built with `cargo build --release --examples`, on the stock image
and the testlib disk `tools/testlib/runs/e1.img`. `B` is the example's path, `F` the stock image and `D` the disk.

Stock, Music menu, Menu held 2 s, then pressed: script 2120 (tag `0x2122`) runs on the hold and calls the backlight
member, and the press runs 1860 (tag `0x1d12`), which pops one screen through `0xaab6c`.

```sh
$B --firmware $F --disk $D --break 0x9cf04 --break 0xad7a4 --break 0xaf608 --break 0xaad88 --break 0xaab6c \
   --do wait:10000 --do press:select --do press:select --do arm --do hold:menu:2000 --do press:menu
```

Which event and key: break at the key dispatcher's binding check `0xac030` and its call `0xac074`, and print the
event, whose type is at `+4` and whose key code is the byte at `+0x12`.

```sh
$B --firmware $F --disk $D --break 0xac030 --break 0xac074 --mem r4:0:6 \
   --do wait:10000 --do press:select --do press:select --do arm --do hold:menu:1500 --do press:menu
```

The hold threshold: the same run with `hold:menu:1000` runs 1860 on release, and with `hold:menu:1050` runs 2120.

The jump home from Now Playing without the core: poke the four words before boot.

```sh
$B --firmware $F --disk $D --do poke:0x101bb168:10003b074c393b073f3a000102430502 \
   --break 0x9cf04 --break 0xaad88 --break 0xaab6c --break 0x1b828 --break 0x1b8b4 \
   --do wait:10000 --do press:select --do press:select --do turn:14 --do turn:5 --do press:select \
   --do press:select --do wait:1000 --do arm --do hold:menu:2000 --do shot:held.png
```
