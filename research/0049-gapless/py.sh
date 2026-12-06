#!/bin/sh
# Runs python with capstone from the session venv: ./py.sh -c "from osos import *; dis(0x15a800, 0x15a900)"
exec ~/.copilot/session-state/7f7fe4dc-53ec-4737-83eb-c66d5ab7a703/files/osos4g/venv/bin/python "$@"
