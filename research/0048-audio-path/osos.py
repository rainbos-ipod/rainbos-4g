"""Static helpers for ticket 0048: disassemble the stock 3.1.1 osos read from outside the repository.

python3 -i osos.py, then dis(0x15a800, 0x15a900), bl_callers(0x15a8cc), word_refs(0x40015a78), iram(0x40015a78).
Nothing here copies Apple bytes into the repository; the image is read from ~/ipod-research at run time.
"""
import os
import struct

import capstone

F = os.path.expanduser("~/ipod-research/4g-mono/stock/Firmware-4.3.1.1")
RAW = open(F, "rb").read()
IMG = RAW[0x4600:0x4600 + 0x356F14]
MD = capstone.Cs(capstone.CS_ARCH_ARM, capstone.CS_MODE_ARM)

# The scatter-load table at 0x203b8 copies three blocks of the image to fast RAM (menus-strings-settings.md).
IRAM = [(0x40000000, 0x33BF14, 0xF1C), (0x40015350, 0x345D68, 0x84C), (0x40016CA8, 0x355D30, 0x11E0)]
# Codec overlays, copied to fast RAM by the decoder constructors at 0x1158cc..0x115ae8 (loaders 0x1fd54 and so on).
OVERLAYS = {
    "mp3": [(0x400016E4, 0x33CE30, 0xD04), (0x40006008, 0x33DB34, 0x49AC), (0x4000C000, 0x3424E0, 0x3888)],
    "aac": [(0x40001528, 0x34E9B8, 0x24F4), (0x40006000, 0x350EAC, 0x468C), (0x40015C90, 0x355538, 0x7F8)],
    "1ff8c": [(0x400019A0, 0x3465B4, 0x58), (0x40006000, 0x34660C, 0x6208)],
    "202b0": [(0x40001528, 0x34C814, 0x21A4)],
}
CODEC = ["mp3"]


def use(codec):
    """Choose which codec overlay fast-RAM addresses resolve to."""
    CODEC[0] = codec


def w(off):
    return struct.unpack_from("<I", IMG, off)[0]


def h(off):
    return struct.unpack_from("<H", IMG, off)[0]


def img(addr):
    """Image offset for an executed address: SDRAM alias at 0 or 0x10000000, or fast RAM."""
    for base, load, n in IRAM + OVERLAYS[CODEC[0]]:
        if base <= addr < base + n:
            return load + addr - base
    if addr >= 0x40000000:
        raise ValueError(f"{addr:#x} is fast RAM with no load image")
    return addr & 0x0FFFFFFF


def run_addr(o):
    """Executed address of image offset o: its fast-RAM address if it is in a loaded block."""
    for base, load, n in IRAM + OVERLAYS[CODEC[0]]:
        if load <= o < load + n:
            return base + o - load
    return o


def dis(start, end, base=None):
    """Disassemble executed addresses [start, end); fast-RAM addresses read from their image copy."""
    for a in range(start, end, 4):
        o = img(a)
        r = list(MD.disasm(IMG[o:o + 4], a))
        t = f"{r[0].mnemonic} {r[0].op_str}" if r else ".word"
        print(f"{a:#010x}  {w(o):08x}  {t}")


def word_refs(val, lo=0, hi=len(IMG)):
    return [o for o in range(lo, hi - 3, 4) if w(o) == val]


def bl_target(o, x=None, addr=None):
    x = w(o) if x is None else x
    if (x & 0x0E000000) != 0x0A000000:
        return None
    off = x & 0xFFFFFF
    if off & 0x800000:
        off -= 0x1000000
    return (o if addr is None else addr) + 8 + off * 4


def bl_callers(target, lo=0, hi=len(IMG), link_only=True):
    """Image offsets of B/BL to `target`. Fast-RAM targets are matched from fast-RAM code too."""
    out = []
    for o in range(lo, hi - 3, 4):
        x = w(o)
        if (x & 0x0E000000) != 0x0A000000 or (x >> 28) == 0xF:
            continue
        if link_only and not (x & 0x01000000):
            continue
        a = run_addr(o)
        if bl_target(o, x, a) == target:
            out.append(a)
    return out


def func_start(a):
    o = img(a)
    while o > 0:
        x = w(o)
        if (x & 0xFFFF4000) == 0xE92D4000:
            return a - (img(a) - o)
        o -= 4
    return 0


def find(b, lo=0):
    out, i = [], IMG.find(b, lo)
    while i >= 0:
        out.append(i)
        i = IMG.find(b, i + 1)
    return out


def utf16(s):
    return s.encode("utf-16-le")
