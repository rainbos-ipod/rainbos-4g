#!/bin/sh
# ./dis.sh <start> <end> [codec]: disassemble the stock image, using 0048's helpers.
exec ./py.sh -c "
import sys; sys.path.insert(0,'../0048-audio-path')
from osos import *
use('${3:-mp3}')
dis($1, $2)
"
