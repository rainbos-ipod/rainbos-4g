"""Runs Apple's fast-RAM EQ and the core's core_eq_run side by side in unicorn on random slots, stage flags,
coefficients and histories, and checks that the samples and histories they leave are the same, bit for bit.
Covers what the emulator runs cannot reach: odd frame counts, 3 to 5 stages, coefficients that overflow, and both
the fast-RAM and the SDRAM copy of the passes. Reads the stock image and a core build at run time:

    ../0048-audio-path/py.sh bitexact.py [build/core dir] [trials]
"""
import random
import struct
import sys
from pathlib import Path

import unicorn as uc
from unicorn.arm_const import UC_ARM_REG_LR, UC_ARM_REG_PC, UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, \
    UC_ARM_REG_R3, UC_ARM_REG_SP

STOCK = Path.home() / "ipod-research/4g-mono/stock/Firmware-4.3.1.1"
IMG = STOCK.read_bytes()[0x4600:0x4600 + 0x356F14]
CORE = Path(sys.argv[1] if len(sys.argv) > 1 else Path(__file__).resolve().parents[2] / "build/eq-speed/core")
TRIALS = int(sys.argv[2]) if len(sys.argv) > 2 else 400
BASE = 0x356F20
BLOCK = 0x40000F54
SYMS = {}
for line in __import__("subprocess").run(["arm-none-eabi-nm", str(CORE / "core.elf")], capture_output=True,
                                         text=True).stdout.splitlines():
    p = line.split()
    if len(p) == 3:
        SYMS[p[2]] = int(p[0], 16)
BLOB = (CORE / "core.bin").read_bytes()
QUEUE, BUF, STACK, DONE = 0x00100000, 0x00200000, 0x00300000, 0x00010000


def machine(fast_ram):
    m = uc.Uc(uc.UC_ARCH_ARM, uc.UC_MODE_ARM)
    m.mem_map(0, 0x400000)
    m.mem_map(0x40000000, 0x18000)
    m.mem_write(BASE, BLOB)
    m.mem_write(0x40000000, IMG[0x33BF14:0x33BF14 + 0xF1C])
    if fast_ram:
        a, b = SYMS["eqfast_a"] - BASE, SYMS["eqfast_b"] - BASE
        m.mem_write(0x40000434, BLOB[a:SYMS["eqfast_a_end"] - BASE].ljust(0x1A8, b"\0"))
        m.mem_write(0x400009CC, BLOB[b:SYMS["eqfast_b_end"] - BASE].ljust(0xE0, b"\0"))
    m.mem_write(DONE, struct.pack("<I", 0xEAFFFFFE))
    return m


def call(m, fn, *args, stack_args=()):
    sp = STACK - 4 * len(stack_args)
    m.mem_write(sp, b"".join(struct.pack("<I", a & 0xFFFFFFFF) for a in stack_args))
    for r, a in zip((UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3), args):
        m.reg_write(r, a & 0xFFFFFFFF)
    m.reg_write(UC_ARM_REG_SP, sp)
    m.reg_write(UC_ARM_REG_LR, DONE)
    m.emu_start(fn, DONE, count=5_000_000)
    return m.reg_read(UC_ARM_REG_R0)


def trial(rng, fast_ram):
    samples = 2 * rng.randint(1, 128)
    rate = rng.choice((44100, 48000, 44100))
    flags = [rng.choice((0, 0, 1, 1, 2)) for _ in range(5)]
    scale = rng.choice((1 << 24, 1 << 26, 1 << 31))
    coef = [rng.randrange(-scale, scale) for _ in range(50)]
    hist = [rng.randrange(-(1 << 26), 1 << 26) for _ in range(40)]
    amp = rng.choice((100, 16384, 32768))
    pcm = [rng.randrange(-amp, amp) for _ in range(samples)]
    out = []
    for who in ("apple", "core"):
        m = machine(fast_ram and who == "core")
        m.mem_write(QUEUE + 0x8C, struct.pack("<I", rate))
        m.mem_write(BLOCK, struct.pack("<2I5I50i40i", 0, 1, *flags, *coef, *hist))
        m.mem_write(BUF, struct.pack(f"<{samples}h", *pcm))
        if who == "apple":
            call(m, 0x400009CC, QUEUE, 2, BUF, samples, stack_args=(16,))
        else:
            if fast_ram:
                assert call(m, SYMS["core_eq_fast_init"]) == 1
            call(m, SYMS["core_eq_run"], QUEUE, 2, BUF, samples, stack_args=(16,))
        out.append((m.mem_read(BUF, 2 * samples), m.mem_read(BLOCK, 0x184)))
    return out[0] == out[1], (samples, rate, flags)


rng = random.Random(69)
bad = 0
for i in range(TRIALS):
    ok, what = trial(rng, fast_ram=i % 2 == 0)
    if not ok:
        bad += 1
        print("differs:", what)
print(f"{TRIALS - bad} of {TRIALS} trials bit-exact")
sys.exit(1 if bad else 0)
