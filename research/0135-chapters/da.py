#!/usr/bin/env python3
"""da.py <start> <end>: disassembles the stock 3.1.1 image (read at run time, never stored) by image offset."""
import struct, sys, capstone
F = "/Users/michael/ipod-research/4g-mono/stock/Firmware-4.3.1.1"
IMG = open(F, "rb").read()[0x4600:0x4600 + 0x356F14]
md = capstone.Cs(capstone.CS_ARCH_ARM, capstone.CS_MODE_ARM)
w = lambda o: struct.unpack_from("<I", IMG, o)[0]
a, b = int(sys.argv[1], 16), int(sys.argv[2], 16)
for o in range(a, b, 4):
    ins = list(md.disasm(IMG[o:o + 4], o))
    if not ins:
        print(f"{o:#08x}  .word    {w(o):#x}"); continue
    i = ins[0]; extra = ""
    if "[pc, #" in i.op_str and i.mnemonic.startswith("ldr"):
        imm = int(i.op_str.split("#")[1].rstrip("]"), 0)
        extra = f"   ; ={w(o + 8 + imm):#x}"
    print(f"{o:#08x}  {i.mnemonic:8s} {i.op_str}{extra}")
