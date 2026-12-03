#!/bin/bash
# Builds the 0045 list stub and runs it in rainbow-emu.
# Usage: run.sh [extra break_log args...]
# Needs: Apple clang, python3, ~/code/rainbow-emu built with `cargo build --release --examples`,
# the stock image at $FIRMWARE and a testlib disk image at $DISK.
# At step 0 it loads the stub at 0x10380000 and changes four words: the not-found exit 0x94b7c (a branch to
# nf_tramp), the browse vtable words 0x262e4 (+0x50) and 0x262fc (+0x68), which hold offsets from the vtable
# 0x26294, and the Composers action word in Menu 0x25ee at 0x1b1b9c (set to extension ID 0x1000). Then it boots
# and highlights Music > Composers; pass further steps, for example --do press:select --do shot:out/open.png.
set -e
D=$(cd "$(dirname "$0")" && pwd)
FIRMWARE=${FIRMWARE:-$HOME/ipod-research/4g-mono/stock/Firmware-4.3.1.1}
DISK=${DISK:-$HOME/code/rainbos-4g/tools/testlib/runs/e1.img}
EMU=${EMU:-$HOME/code/rainbow-emu}
mkdir -p "$D/out"
cd "$D/out"
clang --target=arm-none-eabi -mcpu=arm7tdmi -marm -ffreestanding -fno-builtin -O2 -fno-pic -c ../list.c -o list.o
python3 "$D/../../tools/armv4t-spike/minilink.py" --base 0x380000 --syms ../syms.json --out list list.o >/dev/null
sym() { python3 -c "import json;print(int(json.load(open('list.symbols.json'))['$1'],16))"; }
le() { python3 -c "import struct;print(struct.pack('<I',$1 & 0xffffffff).hex())"; }
# Vtable words are offsets from the vtable, not addresses: stock 0x262e4 holds 0x4e698 (0x7492c - 0x26294).
H50=$(le "$(sym h50)-0x26294"); H68=$(le "$(sym h68)-0x26294")
NF=$(le "0xea000000|((($(sym nf_tramp)-0x94b7c-8)>>2)&0xffffff)")
OPEN=$(le "(0x1000<<2)|2")
T="--do turn:9 --do wait:300"
exec "$EMU/target/release/examples/break_log" --firmware "$FIRMWARE" --disk "$DISK" \
  --do load:0x10380000:$D/out/list.bin --do poke:0x10094b7c:$NF --do poke:0x100262e4:$H50 \
  --do poke:0x100262fc:$H68 --do poke:0x101b1b9c:$OPEN \
  --do wait:10000 --do press:select --do press:select $T $T $T $T $T --do turn:-9 --do wait:300 --do arm "$@"
