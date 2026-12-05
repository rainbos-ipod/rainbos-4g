#!/bin/sh
# Builds bench.bin for ARM7TDMI at 0x11800000. Fetches TJpgDec R0.03 (ChaN) into build/, outside git.
set -e
cd "$(dirname "$0")/.."
B=build/bench; mkdir -p $B
[ -f build/tjpgd/src/tjpgd.c ] || { curl -sSL -o build/tjpgd.zip http://elm-chan.org/fsw/tjpgd/arc/tjpgd3.zip; unzip -o -q build/tjpgd.zip -d build/tjpgd; }
cp build/tjpgd/src/tjpgd.c build/tjpgd/src/tjpgd.h $B/
cp bench/tjpgdcnf.h bench/string.h $B/
F="--target=arm-none-eabi -mcpu=arm7tdmi -marm -mfloat-abi=soft -mno-unaligned-access -ffreestanding -fno-builtin -nostdlib -ffunction-sections -fdata-sections -Os"
clang $F -I $B -c $B/tjpgd.c -o $B/tjpgd.o
clang $F -I $B -c bench/bench.c -o $B/bench.o
ld.lld -T bench/bench.ld --gc-sections $B/bench.o $B/tjpgd.o -o $B/bench.elf -Map $B/bench.map
llvm-objcopy -O binary $B/bench.elf $B/bench.bin 2>/dev/null || /opt/homebrew/opt/llvm/bin/llvm-objcopy -O binary $B/bench.elf $B/bench.bin
SIZE=$(command -v llvm-size || echo /opt/homebrew/opt/llvm/bin/llvm-size)
$SIZE -A $B/tjpgd.o | awk '/^\.text|^\.rodata/ {s+=$2} END {print "tjpgd code and tables:", s, "bytes"}'
$SIZE -A $B/bench.o | awk '/^\.text|^\.rodata/ {s+=$2} END {print "scale, dither and glue:", s, "bytes"}'
grep -E " (start|done|bench)$" $B/bench.map | head
