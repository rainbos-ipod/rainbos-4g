#!/bin/sh
# Boot, choose EQ preset <row> in Settings > EQ (0 is Off), go back to Music > Songs and play the first song.
# With REC=1, record the I2S output from the play press on; end it with --do record-stop:<name>.
# ./eqnav.sh <disk.img> <out dir> <row> [--do step ...]
img=$1; out=$2; row=$3; shift 3
# One row at a time: a long fast turn accelerates the list.
rows=""; i=0; while [ $i -lt "$row" ]; do rows="$rows --do turn:5"; i=$((i + 1)); done
exec "$(dirname "$0")/probe/target/release/audio-probe" run --firmware ~/ipod-research/4g-mono/stock/Firmware-4.3.1.1 \
  --disk "$img" --out "$out" --do wait:10000 --do press:select --do turn:14 --do press:select --do turn:34 \
  --do press:select $rows --do shot:eq --do press:select --do press:menu --do press:menu \
  --do turn:-20 --do press:select --do turn:15 --do press:select --do shot:songs ${REC:+--do record} --do press:select "$@"
