#!/bin/sh
# Ticket 0085: what Crossfeed costs the CPU in rainbow-emu. Run crossfeed/test_crossfeed.py in the extensions
# repository first: it leaves the firmware area and the MP3 320 and AAC 256 disks, with Crossfeed on them, in its
# build/crossfeed, which RAINBOS_EXTENSIONS names (default ../rainbos-extensions). For each
# disk, boots the area with ticket 0048's probe, turns Crossfeed on in Settings or leaves it off, plays the first
# song, and counts each core's instructions over 5 s from 2 s in.
# ./research/0085-crossfeed/measure.sh
here=$(cd "$(dirname "$0")" && pwd)
repo=$(cd "$here/../.." && pwd)
probe=$repo/research/0048-audio-path/probe/target/release/audio-probe
work=${RAINBOS_EXTENSIONS:-$repo/../rainbos-extensions}/build/crossfeed
out=$work/measure
mkdir -p "$out"
for disk in mp3-320 aac-256; do
  for mode in off on; do
    toggle=""
    [ $mode = on ] && toggle="--do press:select"
    "$probe" run --firmware "$work/area.bin" --disk "$work/$disk.img" --out "$out/$disk-$mode" \
      --do wait:10000 --do press:select --do turn:14 --do press:select --do turn:40 $toggle --do shot:setting \
      --do press:menu --do turn:-40 --do press:select --do turn:-40 --do turn:19 --do press:select \
      --do press:select --do wait:2000 --do measure:5000:play > "$out/$disk-$mode.log" 2>&1 &
  done
done
wait
for f in "$out"/*/play.busy.txt; do
  echo "== $(basename "$(dirname "$f")")"
  grep -E "i2s_frames|instructions" "$f"
done
