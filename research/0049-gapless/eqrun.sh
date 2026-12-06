#!/bin/sh
# ./eqrun.sh <disk.img> <run name> <EQ row>: choose Settings > EQ row (0 Off, 16 R & B), load the stub unless
# STOCK=1, play the first song and log the EQ loader (0x105884) and the engine events for MS ms.
img=$1; n=$2; row=$3
rows=""; i=0; while [ $i -lt "$row" ]; do rows="$rows --do turn:5"; i=$((i + 1)); done
stub=""
[ -z "$STOCK" ] && stub=$(sed 's/^/--do /' "$(dirname "$0")/stub/out/ext_steps.txt" | tr '\n' ' ')
exec "$(dirname "$0")/probe/target/release/gapless-probe" run --firmware ~/ipod-research/4g-mono/stock/Firmware-4.3.1.1 \
  --disk "$img" --out runs/$n --do wait:10000 --do press:select --do turn:14 --do press:select --do turn:34 \
  --do press:select $rows --do shot:eq --do press:select --do press:menu --do press:menu \
  --do turn:-20 --do press:select --do turn:15 --do press:select --do shot:songs $stub --do record --do down:select \
  --do events:100:0x0:a --do up:select --do events:${MS:-6000}:0x105884,0x116de4,0x116794:b --do record-stop:out
