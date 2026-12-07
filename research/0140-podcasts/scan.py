#!/usr/bin/env python3
"""scan.py <regex> [context]: every instruction in the stock image (read at run time) whose text matches."""
import re, struct, sys, capstone
IMG = open("/Users/michael/ipod-research/4g-mono/stock/Firmware-4.3.1.1", "rb").read()[0x4600:0x4600 + 0x356F14]
md = capstone.Cs(capstone.CS_ARCH_ARM, capstone.CS_MODE_ARM)
pat = re.compile(sys.argv[1]); ctx = int(sys.argv[2]) if len(sys.argv) > 2 else 0
lines = []
for o in range(0, len(IMG), 4):
    i = next(md.disasm(IMG[o:o + 4], o), None)
    lines.append(f"{o:#08x}  {i.mnemonic:8s} {i.op_str}" if i else f"{o:#08x}  .word")
for n, l in enumerate(lines):
    if pat.search(l):
        print("\n".join(lines[max(0, n - ctx):n + ctx + 1]) + ("\n--" if ctx else ""))
