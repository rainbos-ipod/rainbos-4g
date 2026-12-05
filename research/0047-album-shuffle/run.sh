#!/bin/sh
# Usage: run.sh <name> <selects> [extra probe options...]
# Boots stock 3.1.1 on lib40.img with the steps in $BEFORE at reset, sets Settings > Shuffle by pressing Select
# <selects> times (1 Songs, 2 Albums), runs the steps in $AFTER (such as a poke of +0x93), returns to the main
# menu, starts Shuffle Songs, and logs the source and shuffled play lists to runs/<name>.txt.
name=$1; n=$2; shift 2
FW=${FW:-$HOME/ipod-research/4g-mono/stock/Firmware-4.3.1.1}
sel=""; i=0; while [ $i -lt $n ]; do sel="$sel --do press:select"; i=$((i+1)); done
mkdir -p runs
probe/target/release/shufprobe --firmware "$FW" --disk lib40.img --max 400 \
  --break 0x4b5cc --break 0x4b62c --list 0x4b62c:r4:5 --break 0xd0b3c --list 0xd0b3c:r0:5 "$@" \
  ${BEFORE:-} --do wait:10000 --do press:select --do wait:1000 --do turn:14 --do press:select --do wait:1000 \
  --do turn:10 --do wait:500 $sel ${AFTER:-} --do shot:runs/$name-setting.png --do press:menu --do wait:500 --do turn:9 \
  --do arm --do press:select --do wait:3000 --do shot:runs/$name-np.png > runs/$name.txt
