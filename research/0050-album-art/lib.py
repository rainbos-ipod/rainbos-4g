"""Static-analysis helpers over the stock 3.1.1 image, which stays outside the repository. Needs capstone.
Offsets are image offsets: image offset 0 is file offset 0x4600, and code runs at them through the alias at 0."""
import os, struct
import capstone

F = os.environ.get("RAINBOW_FIRMWARE", os.path.expanduser("~/ipod-research/4g-mono/stock/Firmware-4.3.1.1"))
IMG = open(F, "rb").read()[0x4600:0x4600 + 0x356F14]
_md = capstone.Cs(capstone.CS_ARCH_ARM, capstone.CS_MODE_ARM)

def w(off):
    return struct.unpack_from("<I", IMG, off)[0]

def dis(start, end):
    for o in range(start, end, 4):
        r = list(_md.disasm(IMG[o:o+4], o))
        print(f"{o:#08x}  {w(o):08x}  " + (f"{r[0].mnemonic} {r[0].op_str}" if r else ".word"))

def word_refs(val):
    return [o for o in range(0, len(IMG) - 3, 4) if w(o) == val]

def pc_loads(target):
    """`ldr rX, [pc, #imm]` instructions whose literal is at image offset `target`."""
    out = []
    for o in range(max(0, target - 0x1000), min(len(IMG), target + 0x1000), 4):
        x = w(o)
        if (x & 0x0F7F0000) == 0x051F0000:
            imm = x & 0xFFF
            if o + 8 + (imm if x & (1 << 23) else -imm) == target:
                out.append(o)
    return out

def func_start(o):
    """The nearest `push {..., lr}` at or before `o`."""
    while o > 0 and (w(o) & 0xFFFF4000) != 0xE92D4000:
        o -= 4
    return o

def bl_callers(target, lo=0x2000, hi=0x356F14):
    out = []
    for o in range(lo, hi, 4):
        x = w(o)
        if (x & 0x0F000000) == 0x0B000000:
            off = x & 0xFFFFFF
            if off & 0x800000:
                off -= 0x1000000
            if o + 8 + off * 4 == target:
                out.append(o)
    return out
