#!/usr/bin/env python3
"""Builds the RainbOS 4G core into a patch file for the installer.

    python3 core/build.py [--stock Firmware-4.3.1.1] [--out build/core]

Compiles core.c, eq.c and hooks.S for the ARM7TDMI in ARM state with Apple's clang, links them at 0x356f20 with
ld.lld against the symbol file sdk/apple.ld, refuses any instruction the ARM7TDMI cannot run, and writes
`rainbos-core.json`: the linked core appended to osos, and a `bl` or `b` into it at each hook site. Each hook
site's write carries the SHA-256 of the stock instruction it replaces, which the installer checks before writing.
It also rewrites two shuffle bugs in place, each write carrying the SHA-256 of the stock bytes it replaces.
With --stock, the build also checks those instructions against the stock binary itself.
"""

import argparse
import hashlib
import json
import re
import struct
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
SDK = REPO / "sdk"
BASE = 0x356F20
# SHA-256 of Apple's Firmware-4.3.1.1, as in the installer's model entry.
STOCK_SHA256 = "5b5ce4e560ce03859a2ec30ca7f36ada01dd68e15ce0ca62b3bf847158378d58"
# Image offset 0 is file offset 0x4600 in the stock binary.
STOCK_IMAGE_AT = 0x4600
STOCK_IMAGE_LEN = 0x356F14

# Each hook site: image offset, the stock instruction there, the stub, and how the site enters it. A `bl` stub
# runs the instruction it replaces and returns after the site; a `b` stub replaces the path from the site on.
HOOKS = [
    (0x0D31B8, 0xE1A04000, "hook_boot", "bl"),    # mov r4, r0: the database parse driver, after its push
    (0x0B7420, 0xE28D0064, "hook_import", "bl"),  # add r0, sp, #0x64: the importer's normal exit
    (0x07CDEC, 0xE5954020, "hook_event", "bl"),   # ldr r4, [r5, #0x20]: the interface task's event loop
    (0x094B7C, 0xE3A01360, "hook_lookup", "b"),   # mov r1, #0x80000001: the global lookup's not-found exit
    (0x0755D8, 0xE59D0004, "hook_resource", "bl"),  # ldr r0, [sp, #4]: the resource lookup's exit
    (0x1059BC, 0xE3A00001, "hook_eq_precut", "bl"),  # mov r0, #1: the EQ loader, before it marks the block ready
]


# --- Shuffle fixes (ticket 0083) ---
# Apple's shuffle bugs that iPodFirm's Shuffle Fixes names, rewritten in place in Apple's code, so they cost no code
# space. Each entry: image offset, the SHA-256 of the stock bytes it replaces, and the new instructions, with
# branches given as (mnemonic, target) and encoded here. The findings, with the runs that verified each fix, are in
# the installer repository's docs/research/album-shuffle.md (ticket 0047).
SHUFFLE_FIXES = [
    # Bug 3: the album shuffle's inner loop, 0x4b884 to 0x4b8b8, swaps work[k] with work[j] where j counts from
    # the album's start, so songs move between albums and some play twice while others never play. It now swaps
    # with work[start + j]. The loop becomes a do-while, which frees the word for the add. r8 is start, sl the
    # album's end, r7 k, r5 the work list; 0xa6e28 keeps r8.
    (0x4B884, "88f29b30e0bafd5a869b1d21c4a0c964bb1449296b73723b3f77eadd6ec2d5c2", [
        0xE1A0700A,          # mov r7, sl
        0xE0470008,          # sub r0, r7, r8
        0xE2800001,          # add r0, r0, #1
        ("bl", 0xA6E28),     # j in 0 .. k - start
        0xE0800008,          # add r0, r0, r8: j += start
        0xE0852107,          # add r2, r5, r7, lsl #2
        0xE0851100,          # add r1, r5, r0, lsl #2
        0xE5923010,          # ldr r3, [r2, #0x10]
        0xE5910010,          # ldr r0, [r1, #0x10]
        0xE5813010,          # str r3, [r1, #0x10]
        0xE5820010,          # str r0, [r2, #0x10]
        0xE2477001,          # sub r7, r7, #1
        0xE1570008,          # cmp r7, r8
        ("bhi", 0x4B888),
    ]),
    # Bug 2: the random index, 0xa6e28, seeds its state once per boot with a read of the timer, and a seed of 0,
    # 0x7fffffff or 0x80000001 stops the generator at 0x7fffffff, so every index is n, one past the end. The state
    # itself now marks that it is seeded, at 0x10419d90, and the seed becomes 1 to 0x40000000. Stock kept a flag at
    # 0x10419d94; r4 is 0x10419d8c.
    (0xA6E34, "28753257bd08467cfeb70e2c16c05ec8b5beef18022698a46502f3b3968e3892", [
        0xE5940004,          # ldr r0, [r4, #4]: the state
        0xE3500000,          # cmp r0, #0
        ("bne", 0xA6E50),
        ("bl", 0x93F1C),     # the seed
        0xE3C00103,          # bic r0, r0, #0xc0000000
        0xE2800001,          # add r0, r0, #1
        0xE5840004,          # str r0, [r4, #4]
    ]),
]


BRANCH_OPCODES = {"bl": 0xEB, "bne": 0x1A, "bhi": 0x8A}


def shuffle_fix_bytes(site, words):
    out = b""
    for i, w in enumerate(words):
        if isinstance(w, tuple):
            mnemonic, target = w
            w = (BRANCH_OPCODES[mnemonic] << 24) | (branch(site + 4 * i, target, False) & 0xFFFFFF)
        out += struct.pack("<I", w)
    return out
# --- end of shuffle fixes ---


# --- WAV fix (ticket 0077) ---
# Apple's WAV decoder 0x4f05c computes the bytes left as the data's end minus the position plus one slot (r5, 4,608
# bytes), so it stops a slot early and every WAV track loses its last 1,152 frames. The add becomes `mov r0, r0`:
# the bytes left are the end minus the position, and the decoder reads the remainder into its last slot and
# zero-fills the rest, as it already does for a short slot. Found by ticket 0049 (docs/research/
# gapless-between-tracks.md in the installer repository); each entry as in SHUFFLE_FIXES.
WAV_FIXES = [
    (0x4F09C, "5889f68424af12f42bc1285bcd6fc3725fcbb0380bd06adaac76133ab6a55b5f", [
        0xE1A00000,          # mov r0, r0, was add r0, r0, r5
    ]),
]
# --- end of WAV fix ---


CFLAGS = [
    "--target=arm-none-eabi", "-mcpu=arm7tdmi", "-marm", "-mfloat-abi=soft", "-mno-unaligned-access",
    "-ffreestanding", "-fno-builtin", "-nostdlib", "-fno-unwind-tables", "-fno-asynchronous-unwind-tables",
    "-ffunction-sections", "-fdata-sections", "-Os", "-std=c11", "-Wall", "-Wextra", "-Werror",
]

COND = r"(?:eq|ne|cs|hs|cc|lo|mi|pl|vs|vc|hi|ls|ge|lt|gt|le|al)?"
# Every mnemonic the ARM7TDMI runs in ARM state, as GNU objdump prints them. Anything else is refused, which
# catches MOVW, MOVT, BLX, CLZ, LDRD and the rest of ARMv5 and later.
ARMV4T = [
    rf"(?:and|eor|sub|rsb|add|adc|sbc|rsc|orr|bic|mov|mvn|lsl|lsr|asr|ror|rrx){COND}s?{COND}",
    rf"(?:tst|teq|cmp|cmn){COND}",
    rf"(?:mul|mla|umull|umlal|smull|smlal){COND}s?{COND}",
    rf"(?:ldr|str){COND}(?:b|h|sb|sh|t|bt)?{COND}",
    rf"(?:ldm|stm){COND}(?:ia|ib|da|db|fd|ed|fa|ea)?{COND}",
    rf"(?:push|pop){COND}",
    rf"swpb?{COND}",
    rf"(?:b|bl|bx){COND}",
    rf"(?:mrs|msr|svc|swi){COND}",
]
ARMV4T_RE = re.compile("^(?:" + "|".join(ARMV4T) + ")$")


def run(cmd):
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        sys.exit(f"{' '.join(map(str, cmd))}\n{r.stdout}{r.stderr}")
    return r.stdout


def symbols(elf):
    # --special-syms keeps the ARM mapping symbols, $a, $t and $d, which mark ARM code, Thumb code and data.
    out = {}
    for line in run(["arm-none-eabi-nm", "--special-syms", elf]).splitlines():
        parts = line.split()
        if len(parts) == 3:
            out[parts[2]] = int(parts[0], 16)
    return out


def check_instructions(elf, syms):
    """Refuses Thumb code and any instruction outside ARMv4T."""
    thumb = [n for n in syms if n == "$t" or n.startswith("$t.")]
    if thumb:
        sys.exit("the core contains Thumb code, which the firmware never switches to")
    bad = []
    for line in run(["arm-none-eabi-objdump", "-d", elf]).splitlines():
        m = re.match(r"^\s*[0-9a-f]+:\s+([0-9a-f]{8})\s+(\S+)", line)
        if not m or m.group(2).startswith("."):
            continue
        word, mnemonic = m.groups()
        # objdump calls both mov r0, r0 and ARMv6K's hint `nop`; only the first runs on the ARM7TDMI.
        ok = word == "e1a00000" if mnemonic == "nop" else ARMV4T_RE.match(mnemonic)
        if not ok:
            bad.append(line.strip())
    if bad:
        sys.exit("the core uses instructions the ARM7TDMI cannot run:\n  " + "\n  ".join(bad))


def branch(site, target, link):
    off = (target - (site + 8)) >> 2
    if not -(1 << 23) <= off < (1 << 23):
        sys.exit(f"{target:#x} is out of branch range from {site:#x}")
    return (0xEB000000 if link else 0xEA000000) | (off & 0xFFFFFF)


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--stock", type=Path, help="Apple's Firmware-4.3.1.1, to check the hook sites against")
    ap.add_argument("--out", type=Path, default=REPO / "build" / "core")
    a = ap.parse_args()
    out = a.out
    out.mkdir(parents=True, exist_ok=True)

    run(["clang", *CFLAGS, "-I", SDK, "-c", HERE / "core.c", "-o", out / "core.o"])
    run(["clang", *CFLAGS, "-c", HERE / "eq.c", "-o", out / "eq.o"])
    run(["clang", "--target=arm-none-eabi", "-mcpu=arm7tdmi", "-marm", "-c", HERE / "hooks.S", "-o", out / "hooks.o"])
    elf = out / "core.elf"
    run(["ld.lld", "-T", HERE / "core.ld", "-L", SDK, "--gc-sections", "-Map", out / "core.map",
         "-e", "hook_boot", *(f"--undefined={stub}" for _, _, stub, _ in HOOKS), "-o", elf,
         out / "hooks.o", out / "core.o", out / "eq.o"])
    syms = symbols(elf)
    check_instructions(elf, syms)

    blob_path = out / "core.bin"
    run(["arm-none-eabi-objcopy", "-O", "binary", "-j", ".text", "-j", ".rodata", "-j", ".data", elf, blob_path])
    # objcopy stops at the last loaded byte; the link's end includes the alignment after it.
    blob = blob_path.read_bytes()
    blob += bytes(syms["__image_end"] - BASE - len(blob))
    if syms["__image_start"] != BASE or len(blob) != syms["__image_end"] - BASE:
        sys.exit(f"the image is {len(blob):#x} bytes but the link says {syms['__image_end'] - BASE:#x}")

    stock = None
    if a.stock:
        raw = a.stock.read_bytes()
        if hashlib.sha256(raw).hexdigest() != STOCK_SHA256:
            sys.exit(f"{a.stock} is not Apple's Firmware-4.3.1.1")
        stock = raw[STOCK_IMAGE_AT:STOCK_IMAGE_AT + STOCK_IMAGE_LEN]

    writes = [{"image": "osos", "offset": f"{BASE:#x}", "data": blob.hex(), "expect": "new"}]
    for site, expected, stub, how in HOOKS:
        if how == "bl":
            at = syms[f"{stub}_displaced"] - BASE
            (displaced,) = struct.unpack_from("<I", blob, at)
            if displaced != expected:
                sys.exit(f"{stub} runs {displaced:#010x} in place of the {expected:#010x} it replaces at {site:#x}")
        old = struct.pack("<I", expected)
        if stock is not None and stock[site:site + 4] != old:
            sys.exit(f"the stock binary does not hold {expected:#010x} at {site:#x}")
        writes.append({
            "image": "osos",
            "offset": f"{site:#x}",
            "data": struct.pack("<I", branch(site, syms[stub], how == "bl")).hex(),
            "expect_sha256": hashlib.sha256(old).hexdigest(),
        })
    for site, stock_sha256, words in SHUFFLE_FIXES + WAV_FIXES:
        data = shuffle_fix_bytes(site, words)
        if stock is not None and hashlib.sha256(stock[site:site + len(data)]).hexdigest() != stock_sha256:
            sys.exit(f"the stock binary does not hold the code the fix at {site:#x} replaces")
        writes.append({"image": "osos", "offset": f"{site:#x}", "data": data.hex(), "expect_sha256": stock_sha256})

    patch = {
        "format": 1,
        "name": "RainbOS core M2",
        "description": "Safe-boot check, heap report in RainbOS\\heap.txt, the extension loader, which loads "
                       "RainbOS\\ext\\*.rbx and logs to RainbOS\\load.txt, extension strings and menu items, "
                       "two shuffle fixes, an EQ pre-cut that stops the presets clipping, and a WAV fix that plays "
                       "each WAV track's last 1,152 frames (tickets 0033, 0035, 0054, 0083, 0069 and 0077).",
        "stock_sha256": STOCK_SHA256,
        "writes": writes,
    }
    (out / "rainbos-core.json").write_text(json.dumps(patch, indent=2) + "\n")
    end = syms["__bss_end"]
    print(f"core: {len(blob)} bytes at {BASE:#x}..{BASE + len(blob):#x}, RAM to {end:#x} of 0x390000")
    print(f"osos grows by {BASE + len(blob) - STOCK_IMAGE_LEN} bytes; hooks: "
          + ", ".join(f"{site:#x} -> {stub} {syms[stub]:#x}" for site, _, stub, _ in HOOKS))
    print(f"wrote {out / 'rainbos-core.json'}")


if __name__ == "__main__":
    main()
