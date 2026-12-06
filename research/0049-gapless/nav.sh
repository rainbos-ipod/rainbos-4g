#!/bin/sh
# Boot, pass the Language menu, open Music > Songs and play the first song (with NOPLAY=1, stop on the song
# list). Extra steps follow. ./nav.sh <disk.img> <out dir> [--do step ...]
img=$1; out=$2; shift 2
play="--do press:select"
[ -n "$NOPLAY" ] && play=""
exec "$(dirname "$0")/probe/target/release/gapless-probe" run --firmware ${FW:-~/ipod-research/4g-mono/stock/Firmware-4.3.1.1} \
  --disk "$img" --out "$out" --do wait:10000 --do press:select --do press:select --do turn:14 --do turn:5 \
  --do press:select $play "$@"
