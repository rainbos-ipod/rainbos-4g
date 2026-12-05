"""Reads fbwatch's hit log and prints, for each hit, the return addresses found on the stack."""
import sys
from lib import *
def is_ret(a):
    if a & 3 or a < 0x2004 or a >= 0x170000: return False
    x = w(a - 4)
    return (x & 0x0F000000) == 0x0B000000 or (x & 0x0FFFFFF0) == 0x012FFF30 or x == 0xE1A0F001 or (x & 0xFFF0F000) == 0xE1A0F000 or (x & 0x0E10F000) == 0x0410F000
cur = None
for line in open(sys.argv[1]):
    if line.startswith("hit"): cur = line.split()[:3]
    elif line.strip().startswith("[sp]") and cur:
        words = [int(v, 16) for v in line.split()[1:]]
        rets = [hex(v) for v in words if is_ret(v)]
        print(" ".join(cur), "<-", " ".join(rets[:14]))
