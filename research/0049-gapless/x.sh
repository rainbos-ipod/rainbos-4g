#!/bin/sh
# ./x.sh <name> <poke>...: play the split WAV through stock, with the pokes applied 0.6 s after the play press
# (after the first track has started), and list the joins. Pokes are <address>:<little-endian hex bytes>.
n=$1; shift
pk=""
for p in "$@"; do pk="$pk --do poke:$p"; done
NOPLAY=1 ./nav.sh ${IMG:-img/c-wav.img} runs/$n --do record --do down:select --do events:100:0x0:a --do up:select \
  --do events:500:0x0:a2 $pk --do events:${MS:-5000}:${EV:-0x116de4,0x116794}:b --do record-stop:out > runs/$n.log 2>&1
python3 joins.py runs/$n/out.wav ${LENS:-44417 30011 52000 40000}
