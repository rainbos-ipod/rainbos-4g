#!/bin/sh
# ./run.sh <disk.img> <run name> [<track frames>...]: open Songs, load the stub (unless STOCK=1), play the first
# song, record the I2S output for MS (default 5000) ms with the engine events EV, and list the joins.
img=$1; n=$2; shift 2
stub=""
[ -z "$STOCK" ] && stub=$(sed 's/^/--do /' "$(dirname "$0")/stub/out/ext_steps.txt" | tr '\n' ' ')
NOPLAY=1 "$(dirname "$0")/nav.sh" "$img" runs/$n $stub --do record --do down:select --do events:100:0x0:a \
  --do up:select --do events:${MS:-5000}:${EV:-0x116de4,0x116794,0x15a8cc}:b --do record-stop:out \
  --do peek:0x378000:13 > runs/$n.log 2>&1
grep -A1 "peek:0x378000" runs/$n.log | tail -1
[ $# -gt 0 ] && python3 "$(dirname "$0")/joins.py" runs/$n/out.wav "$@"
true
