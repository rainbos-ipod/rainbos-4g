"""ARM7TDMI cycle estimates for the EQ's and Crossfeed's inner loops, before and after ticket 0069's amendment.

    ../0048-audio-path/py.sh cycles.py <core build dir> <old crossfeed-0x100000.elf> <new crossfeed-0x100000.elf>

Disassembles each loop (Apple's from the stock image read at run time, the rest from the builds) and adds up the
ARM7TDMI's cycles per pass of the loop, from ARM's ARM7TDMI Technical Reference Manual, section 6: data processing
1 (+1 for a shift by a register), LDR 3, STR 2, LDM n+2, a taken branch 3, MUL 1+m, MLA and SMULL 2+m, SMLAL 3+m,
where m, 1 to 4, is how many 8-bit steps the multiplier takes before the rest of Rs is all 0s or all 1s. Memory
waits are not counted: fast RAM, and code in the CPU's cache, are taken as zero-wait. The slot's two accesses a
sample are in uncached SDRAM before and after, the same count, and add the same unknown wait.

m for each loop's Rs: Apple's EQ multiplies by its Q24 coefficients, 4 for b0, b1 and A1 (magnitude 1 or more) and
3 for b2 and A2; the core's passes multiply by the samples and history, 2^9 times a 16-bit sample, 3 at -6 dBFS
and above; Crossfeed multiplies by its 14-bit constants, 2.
"""
import re
import subprocess
import sys
from pathlib import Path

import capstone

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "0048-audio-path"))
from osos import IMG, img  # noqa: E402

MD = capstone.Cs(capstone.CS_ARCH_ARM, capstone.CS_MODE_ARM)


def cycles(insn, m_of):
    op = insn.mnemonic
    base = op[:5] if op[:5] in ("smull", "smlal") else op[:3]
    regs = insn.op_str.replace(" ", "").split(",")
    if base in ("smu", "smull"):
        return 2 + m_of(regs[3])
    if base in ("sml", "smlal"):
        return 3 + m_of(regs[3])
    if base == "mla":
        return 2 + m_of(regs[2])
    if base == "mul":
        return 1 + m_of(regs[2])
    if op.startswith(("ldm", "pop")):
        return insn.op_str.count(",") + 3
    if op.startswith("ldr"):
        return 3
    if op.startswith("str"):
        return 2
    if op.startswith("b"):
        return 3
    shift_by_reg = re.search(r"(lsl|lsr|asr|ror) (r\d+|sb|sl|fp|ip|lr)", insn.op_str) is not None
    return 1 + shift_by_reg


def loop(code, addr, m_of):
    insns = list(MD.disasm(code, addr))
    return len(insns), sum(cycles(i, m_of) for i in insns)


def apple(start, end, m_of):
    o = img(start)
    return loop(IMG[o:o + end - start], start, m_of)


APPLE_M = {"r8": 4, "sb": 4, "sl": 3, "fp": 4, "ip": 3}
apple_stage = apple(0x40000474, 0x400004AC, lambda r: APPLE_M[r])
apple_in = apple(0x40000554, 0x40000568, lambda r: 3)
apple_out = apple(0x40000590, 0x400005B4, lambda r: 3)

core = Path(sys.argv[1])
blob = (core / "core.bin").read_bytes()
syms = {l.split()[2]: int(l.split()[0], 16) for l in subprocess.run(
    ["arm-none-eabi-nm", str(core / "core.elf")], capture_output=True, text=True).stdout.splitlines()
    if len(l.split()) == 3}


def core_pass(name):
    start = syms[name + "_even"]
    end = min(v for k, v in syms.items() if v > start and (k.endswith("_even") or k.endswith("_end")))
    n, c = loop(blob[start - 0x356F20:end - 0x356F20 - 4], start, lambda r: 3)  # less the return
    return n / 2, c / 2  # two frames a pass of the loop


def per_frame_eq(stages):
    """CPU cycles a stereo frame: (Apple, core)."""
    if stages == 0:
        return 2 * (apple_in[1] + apple_out[1]), 0
    a = 2 * (apple_in[1] + apple_out[1] + stages * apple_stage[1])
    if stages == 1:
        c = 2 * passes["eq_16_16"][1]
    else:
        c = 2 * (passes["eq_16_32"][1] + (stages - 2) * passes["eq_32_32"][1] + passes["eq_32_16"][1])
    return a, c


passes = {n: core_pass(n) for n in ("eq_16_16", "eq_16_32", "eq_32_32", "eq_32_16")}
print("Apple, per sample: stage %d instructions %d cycles; in %d/%d; out %d/%d" % (*apple_stage, *apple_in, *apple_out))
for n, (i, c) in passes.items():
    print(f"core {n}, per sample: {i:.1f} instructions {c:.1f} cycles")
for stages, what in ((0, "EQ on, no software stage"), (1, "one stage"), (2, "two stages (R & B)"),
                     (5, "five stages (Custom)")):
    a, c = per_frame_eq(stages)
    print(f"{what}: {a:.0f} -> {c:.0f} cycles a frame, {a * 44100 / 1e6:.2f} -> {c * 44100 / 1e6:.2f} M cycles/s")


def crossfeed(elf, first, last):
    code = Path(elf).with_suffix(".bin").read_bytes()  # build_ext.py's link at 0x100000
    return loop(code[first - 0x100000:last + 4 - 0x100000], first, lambda r: 2)


def loop_bounds(elf):
    dump = subprocess.run(["arm-none-eabi-objdump", "-d", str(elf)], capture_output=True, text=True).stdout
    loops = []
    for line in dump.splitlines():
        p = line.split()
        if len(p) >= 4 and p[2] == "bne" and int(p[3], 16) < int(p[0][:-1], 16):
            loops.append((int(p[3], 16), int(p[0][:-1], 16)))
    return max(loops, key=lambda b: b[1] - b[0])  # the frame loop, the longest


for label, elf in (("Crossfeed, C", sys.argv[2]), ("Crossfeed, assembly", sys.argv[3])):
    n, c = crossfeed(elf, *loop_bounds(elf))
    print(f"{label}: {n} instructions {c} cycles a frame, {c * 44100 / 1e6:.2f} M cycles/s")
