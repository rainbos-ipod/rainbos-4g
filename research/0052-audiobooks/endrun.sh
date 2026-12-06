#!/bin/sh
# Plays book $1 from bm1.img (bookmark one minute before the end) and screenshots every 2 s from 21 s to 79 s.
S="wait:3000 shot:w03.png wait:16000"
for t in $(seq 21 2 79); do S="$S wait:2000 shot:w$t.png"; done
IMG=bm1.img timeout 2400 ./probe.py bm1all/$1 $1 $S >/dev/null
