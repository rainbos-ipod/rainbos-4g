#!/bin/sh
# Which fast-RAM bytes stock 3.1.1 ever writes. Fills the 96 KiB of IRAM, bar the boot loader's sysinfo, with 0xa5 before the first instruction,
# boots, chooses R & B in Settings > EQ, plays the first song of an MP3, an AAC and a WAV disk for 8 s, and dumps
# IRAM. Bytes still 0xa5 in a dump were never written in that run. ./iram-map.sh, then python3 iram-map.py
here=$(cd "$(dirname "$0")" && pwd)
a=$here/../0048-audio-path
fw=${FIRMWARE:-$HOME/ipod-research/4g-mono/stock/Firmware-4.3.1.1}
out=$here/runs/iram
mkdir -p "$out"
# The boot loader's sysinfo (0x4000ff18, 0x184 bytes) and its tag (0x40017f18, 8 bytes) stay as rainbow-emu put them.
f1=$(python3 -c "print('a5' * 0xff18)"); f2=$(python3 -c "print('a5' * (0x17f18 - 0x1009c))")
f3=$(python3 -c "print('a5' * (0x18000 - 0x17f20))")
rows=""; i=0; while [ $i -lt 16 ]; do rows="$rows --do turn:5"; i=$((i + 1)); done
for disk in mp3 m4a-256 wav; do
  "$a/probe/target/release/audio-probe" run --firmware "$fw" --disk "$a/img/$disk.img" --out "$out/$disk" \
    --do "poke:0x40000000:$f1" --do "poke:0x4001009c:$f2" --do "poke:0x40017f20:$f3" --do wait:10000 --do press:select --do turn:14 --do press:select --do turn:34 \
    --do press:select $rows --do press:select --do press:menu --do press:menu --do turn:-20 --do press:select \
    --do turn:15 --do press:select --do press:select --do wait:8000 --do dump:0x40000000:0x18000:iram.bin \
    > "$out/$disk.log" 2>&1 &
done
wait
