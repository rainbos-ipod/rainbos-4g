#!/bin/bash
# Runs rainbow-emu-0106 with at most two copies at once across every caller: a slot is a directory made atomically.
LOCKS="$(dirname "$0")/work/emu-slots"
mkdir -p "$LOCKS"
while :; do
  for s in 0 1; do
    if mkdir "$LOCKS/$s" 2>/dev/null; then
      trap 'rmdir "$LOCKS/$s"' EXIT
      "$HOME/ipod-research/bin/rainbow-emu-0106" "$@"
      exit $?
    fi
  done
  sleep 0.5
done
