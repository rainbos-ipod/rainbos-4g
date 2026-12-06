"""Builds the extension-shaped gapless stub (ext.c) with one trampoline per site, as the RainbOS core builds them for
an extension's hooks, and the probe steps that load it and branch each site to its trampoline.

python3 stub/build.py   writes stub/out/ext.bin (at CODE), stub/out/ext_state.bin and stub/out/ext_steps.txt.

The trampoline saves r0 to r12, lr and the flags, calls the handler with a pointer to the saved registers, restores
them, runs the site's own instruction and continues after the site. The site's instruction is read from the stock
image at build time into stub/out, never into the repository. Needs clang and ld.lld.
"""
import os
import struct
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "out")
CODE, STATE = 0x370000, 0x378000
FIRMWARE = os.path.expanduser("~/ipod-research/4g-mono/stock/Firmware-4.3.1.1")
OSOS = 0x4600

# (site, stock word, handler). Every stock word is an instruction that does not depend on where it runs.
SITES = [
    (0x4F0A4, 0xE0416000, "wav_left"),  # sub r6, r1, r0
    (0x4F0D0, 0xE1A05006, "wav_short"),  # mov r5, r6
    (0x15A8C4, 0xE2841088, "worker_dsp"),  # add r1, r4, #0x88
    (0x15A8CC, 0xE1A05000, "worker_bytes"),  # mov r5, r0
    (0x116EAC, 0xE3500000, "eof_drain"),  # cmp r0, #0
    (0x123F9C, 0xE3500000, "tx_mode"),  # cmp r0, #0
    (0x116774, 0xE5D40314, "command"),  # ldrb r0, [r4, #0x314]
    (0x116E30, 0xE3500000, "no_stop"),  # cmp r0, #0
    (0x116000, 0xE5940E80, "output_mode"),  # ldr r0, [r4, #0xe80]
    (0x14CEEC, 0xE1A03005, "ring_setup"),  # mov r3, r5
    (0x116480, 0xE1A00005, "track_start"),  # mov r0, r5
    (0x11648C, 0xE5880940, "track_started"),  # str r0, [r8, #0x940]
    (0x115F60, 0xE5940E80, "other_decoder"),  # ldr r0, [r4, #0xe80]
    (0x89D80, 0xE1A00006, "request_near"),  # mov r0, r6
    (0x81050, 0xE1A00001, "tick"),  # mov r0, r1
    (0xA79E8, 0x13510000, "defer_save"),  # cmpne r1, #0
]


def branch(site, target):
    off = (target - site - 8) >> 2
    assert -(1 << 23) <= off < (1 << 23)
    return 0xEA000000 | (off & 0xFFFFFF)


def main():
    os.makedirs(OUT, exist_ok=True)
    image = open(FIRMWARE, "rb").read()
    tramp = [".syntax unified", ".arm", ".text"]
    for k, (site, stock, handler) in enumerate(SITES):
        have = struct.unpack_from("<I", image, OSOS + site)[0]
        if have != stock:
            sys.exit(f"{site:#x}: expected {stock:#010x}, the image has {have:#010x}")
        tramp += [f".global tramp_{k}", f"tramp_{k}:", "push {r0-r12, lr}", "mrs r4, cpsr", "push {r4}",
                  "add r0, sp, #4", f"bl {handler}", "pop {r4}", "msr cpsr_f, r4", "pop {r0-r12, lr}",
                  f".word {stock:#010x}", f"ldr pc, ={site + 4:#x}", ".ltorg"]
    open(os.path.join(OUT, "tramp.S"), "w").write("\n".join(tramp) + "\n")
    objs = [os.path.join(OUT, "ext.o"), os.path.join(OUT, "tramp.o")]
    cc = ["clang", "--target=armv4t-none-eabi", "-mcpu=arm7tdmi", "-marm"]
    subprocess.run(cc + ["-Os", "-ffreestanding", "-fno-builtin", "-Wall", "-Werror", "-c",
                         os.path.join(HERE, "ext.c"), "-o", objs[0]], check=True)
    subprocess.run(cc + ["-c", os.path.join(OUT, "tramp.S"), "-o", objs[1]], check=True)
    elf, binf = os.path.join(OUT, "ext.elf"), os.path.join(OUT, "ext.bin")
    subprocess.run(["ld.lld", "-Ttext", hex(CODE), "-e", "0", "-o", elf, *objs], check=True)
    subprocess.run(["ld.lld", "-Ttext", hex(CODE), "-e", "0", "--oformat", "binary", "-o", binf, *objs], check=True)
    table = subprocess.run(["xcrun", "llvm-objdump", "-t", elf], check=True, capture_output=True, text=True).stdout
    syms = {line.split()[-1]: int(line.split()[0], 16) for line in table.splitlines()
            if len(line.split()) >= 2 and len(line.split()[0]) == 8}
    sections = subprocess.run(["xcrun", "llvm-objdump", "-h", elf], check=True, capture_output=True, text=True).stdout
    if any(f" {name} " in sections for name in (".data", ".bss")):
        sys.exit("ext.c must keep its state at STATE, not in .data or .bss")
    open(os.path.join(OUT, "ext_state.bin"), "wb").write(bytes(64))
    steps = [f"load:{CODE:#x}:{binf}", f"load:{STATE:#x}:{os.path.join(OUT, 'ext_state.bin')}"]
    for k, (site, stock, handler) in enumerate(SITES):
        word = branch(site, syms[f"tramp_{k}"])
        steps.append(f"poke:{site:#x}:{struct.pack('<I', word).hex()}")
        print(f"{site:#08x}  {stock:08x} -> b tramp_{k}  {handler}")
    open(os.path.join(OUT, "ext_steps.txt"), "w").write("\n".join(steps) + "\n")
    print(f"{os.path.getsize(binf)} bytes of code at {CODE:#x}, state at {STATE:#x}")


if __name__ == "__main__":
    main()
