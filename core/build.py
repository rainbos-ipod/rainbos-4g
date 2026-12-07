#!/usr/bin/env python3
"""Builds the RainbOS 4G core into a patch file for the installer.

    python3 core/build.py [--stock Firmware-4.3.1.1] [--version 0.1] [--out build/core]

Compiles core.c, eq.c, list.c, now_playing.c, crash.c, audio.c, hooks.S, eqfast.S and crash.S for the ARM7TDMI in
ARM state with Apple's clang, links them at 0x356f20 with ld.lld against the symbol file sdk/apple.ld, refuses any
instruction the ARM7TDMI cannot run, and writes `rainbos-core.json`: the linked core appended to osos, and a `bl` or
`b` into it at each hook site. Each hook site's write carries the SHA-256 of the stock instruction it replaces,
which the installer checks before writing. It also rewrites two shuffle bugs in place and branches over three of
Apple's list functions to trim the Now Playing list's order caches, each write carrying the SHA-256 of the stock
bytes it replaces.
With --stock, the build also checks those instructions against the stock binary itself.

The About screen's Version row reads "RainbOS <version>" in place of Apple's 3.1.1. tools/release.py passes the
release's version with --version; a developer build without it reads "RainbOS dev". The version
is part of the core, so cores built with different versions differ.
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
    (0x0E049C, 0xE1A04000, "hook_artists_recount", "bl"),  # mov r4, r0: Apple's Artists count, after its push
    (0x0766C4, 0xE3A020FF, "hook_about_version", "bl"),  # mov r2, #0xff: About's version text has been formatted
    (0x115C1C, 0xE1A04000, "hook_dsp_out", "bl"),  # mov r4, r0: the DSP chain has run the EQ on an output slot
    (0x0BB804, 0xE1A04000, "hook_unmount", "bl"),  # mov r4, r0: disk mode is about to unmount the data volume
    (0x0B1CD4, 0xE92D40FE, "hook_hold", "b"),  # push {r1-r7, lr}: Apple's hold-Select add, which opens Options
    # Apple's exception vectors, on both cores (ticket 0098, crash.S): each `b` to Apple's handler, which reboots on
    # the CPU and stops the COP, becomes a `b` to the crash screen's entry.
    (0x000004, 0xEA000066, "crash_undef", "b"),     # b 0x1a4: undefined instruction
    (0x00000C, 0xEA00006A, "crash_prefetch", "b"),  # b 0x1bc: prefetch abort
    (0x000010, 0xEA00006F, "crash_data", "b"),      # b 0x1d4: data abort
]
# What the About screen calls a core built without a release's version.
DEV_VERSION = "dev"
VERSION_RE = re.compile(r"[0-9A-Za-z.\-]{1,4}")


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


BRANCH_OPCODES = {"b": 0xEA, "bl": 0xEB, "bne": 0x1A, "bhi": 0x8A}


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


# --- Long audiobook fixes (ticket 0071) ---
# Apple's limits on long audiobooks that ticket 0052 measured (docs/research/audiobook-limits-measured.md in the
# installer repository). Each entry as in SHUFFLE_FIXES, except that a branch's target may also be the name of a
# routine in hooks.S's audiobook block, resolved from the link.
UNCACHED = 0x10000000
AUDIOBOOK_FIXES = [
    # A version 1 mdhd: the MP4 parser's mdhd case refuses any version but 0, so the book does not open. Its branch
    # to the refusal at 0x1357e0 now goes to ab_mdhd_version, which reads version 1 and refuses the rest. The hdlr
    # case's own branch to the refusal is left as it is.
    (0x135774, "bdc142555128920a1210c16ea4c520cb1c3aa9b1bdea8c936777c90371ca4de1", [
        ("bne", "ab_mdhd_version"),
    ]),
    # Positions after a seek: the AAC player's seek, copied to 0x40006cfc from 0x351ba8, finds the frame exactly
    # and turns it back into ms as frame * [+0x2d0c] / 100, where +0x2d0c is the frame's duration truncated to
    # 10 µs (2321 for 2321.995 at 44.1 kHz). Everything after, the screen and the saved bookmark too, counts from
    # that position, so it is early by 0.043%, 40 s at 25:40, and the bookmark moves back on each reopen. Both
    # conversions now compute frame * 1,024,000 / rate, exact, through the same 64-bit multiply and divide; r4 is
    # the player's + 0x2000 and + 0x2ce4 holds the sample rate. The second, copied to 0x40006610, serves skips.
    (0x351BDC, "58443b7430f3b592c0bdd4be7f0e90066f0c1ffd3be0bd2c96eb2bada7280da2", [
        0xE3A00AFA,          # mov r0, #0xfa000, was ldr r0, [r4, #0xd0c]
    ]),
    (0x351BE8, "b02e15a373d6eb66eb848c26d8dcf523a90019753eb11054712602f73cbda21a", [
        0xE5942CE4,          # ldr r2, [r4, #0xce4]: the divisor's low word, the rate, was add r2, pc, #0x20
        0xE3A03000,          # mov r3, #0: its high word, was ldm r2, {r2, r3}, which loaded {100, 0}
    ]),
    (0x3514BC, "58443b7430f3b592c0bdd4be7f0e90066f0c1ffd3be0bd2c96eb2bada7280da2", [
        0xE3A00AFA,          # mov r0, #0xfa000, was ldr r0, [r4, #0xd0c]
    ]),
    (0x3514C4, "f8f250383665cf5568f11c6b4d0720a756af6fae47d975bf7e7e9e7ede6d0a7f", [
        0xE5942CE4,          # ldr r2, [r4, #0xce4], was add r2, pc, #0x250
        0xE3A03000,          # mov r3, #0, was ldm r2, {r2, r3}
    ]),
    # Chapter times: the chapter reader 0x11561c divides each chapter's duration by timescale / 1000 in integers,
    # so chapters fall 0.23% late at timescale 44,100. ab_chapter_ms computes duration * 1000 / timescale; the
    # rest of the stock conversion, through 0x115708, is skipped.
    (0x1156EC, "4165d1f063bc09b4607bbc276dfe3838d41516b674391aedb0b2fe06d1488454", [
        ("bl", "ab_chapter_ms"),  # was mov r0, #1000
        ("b", 0x11570C),          # was ldr r1, [r5, #0x14]; on to add r7, r7, r0
    ]),
    # Chapters past the 127th: the chapter starts pass through three tables of 128 words, the MP4 parser's, the
    # track's copy and the player's, each capped at 127 or 128 entries, so Next stops at chapter 127. Each table
    # is now one of AB_CHAPTERS + 1 starts in hooks.S and each cap AB_CHAPTERS, 1024. The tables' only readers and
    # writers, traced in rainbow-emu and checked by disassembly, are the sites below and the getter 0xdc76c, which
    # loads the player's table from the literal at 0xdc840. ("addr", name) is a routine's or table's address,
    # through the uncached window at 0x10000000.
    (0x115678, "7ccab672383ca872530193ca292172e472d265d0e3dc43c2865988634c859061", [
        ("bl", "ab_chapter_store0"),  # was str r7, [r5, #0x20]: the first start, 0
    ]),
    (0x1156CC, "77ac5055a5da1362e626a87a0cc3294588b16f3bf2963e5b6f87412e5c9ad448", [
        0xE3510B01,          # cmp r1, #1024, was #127
    ]),
    (0x1156D8, "90088d3e087464fde9ede8355aa47dec6c3055193027403ac7d660a2ca01e6b6", [
        0xC2668B01,          # rsbgt r8, r6, #1024, was #127
    ]),
    (0x115714, "6fdb30665a1df4da90e17e7edd0fd5711503aaff52bb7510db985fa889ab6e95", [
        ("bl", "ab_chapter_store"),  # was add r0, r5, r0, lsl #2: r0 is the index
        0xE1A00000,          # mov r0, r0, was str r7, [r0, #0x20]
    ]),
    (0x105AC8, "41155ab06f4c06851335c4f7a2e38d6c1a5fc7ad518c5d7dc2857a60baba1acd", [
        ("b", "ab_chapter_copy"),  # was mov r1, #0, the copy's loop from the parser's object
    ]),
    (0x131F38, "122f0a47ac1adce5f5b9b6d8c6b39a9ffa4258ead882ff7d55e976480928dcb8", [
        0xE3A02B01,          # mov r2, #1024, was #127
    ]),
    (0x131F5C, "d7c5f228d9bc9315c75c8b070ba0f410cdb436bad53de620d0d0ada106b9973b", [
        ("addr", "ab_chapters"),  # was 0x14514ee0
    ]),
    (0x0DC808, "e4a270fe7f39435e9cc018c0f9e9b678144f7175bce190fa1f730284e77ce45f", [
        0xE3540B01,          # cmp r4, #1024, was #128
        0x83A04B01,          # movhi r4, #1024, was #128
    ]),
    (0x0DC840, "89525807f18e6ce3b765855bd21b48cda7d2ce88fb85e370c09dc1c23ef96686", [
        ("addr", "ab_player_chapters"),  # was 0x103c99c8
    ]),
    # The last partial 32 KiB block of a file: the cached file read 0x57adc copies any request that reaches the
    # end of the file from the cache, whether the cache holds it or not. With nothing cached there, after a seek
    # into that block, it reads through a null pointer and returns -7, so the book does not start; while the cache
    # is still filling it copies unfilled memory, the decoder fails on 17 frames in a row and the book stops early
    # (ticket 0071, amended). ab_cache_read reads such a request from the disk unless the cache is filled to the end.
    (0x057B98, "5d4b0cced049f6769de16dd9af2662768b49e28c4a93da5dc335bda54f90044f", [
        ("b", "ab_cache_read"),  # was ldr r2, [r7, #0x1c]
    ]),
]


def audiobook_fix_bytes(site, words, syms):
    out = []
    for w in words:
        if isinstance(w, tuple) and w[0] == "addr":
            w = syms[w[1]] | UNCACHED
        elif isinstance(w, tuple) and isinstance(w[1], str):
            w = (w[0], syms[w[1]])
        out.append(w)
    return shuffle_fix_bytes(site, out)
# --- end of long audiobook fixes ---


# --- Now Playing list fix (ticket 0095) ---
# Apple keeps five order caches of 4 bytes a track for the playing list, and on a list of songs two are copies of a
# third (docs/research/now-playing-list-memory.md in the installer repository, ticket 0056). A branch over the first
# instruction of three of Apple's list functions goes to now_playing.c, so the copies are not built: Shuffle Songs
# costs 53.4 bytes a track instead of 73.2 in the emulator. Each entry as in AUDIOBOOK_FIXES.
NOW_PLAYING_FIXES = [
    (0x07205C, "a71b7f89ad007ee11e8d553af7f3ab40b60d3cb7914bbfcb70c3359fdc194574", [
        ("b", "np_position"),     # was push {r0, r1, r2, r4, r5, r6, r7, lr}: entry to position
    ]),
    (0x065394, "d3a0a7b5188b655d3bd73651fd8fe1d86f95e180d026bf920cbeedd86bc3b342", [
        ("b", "np_find_id"),      # was push {r3, r4, r5, lr}: ID to entry
    ]),
    (0x03A768, "e506f1b7eb5c3563131ed686a9d777e4e9c799db0c7793becade44d0afd6048c", [
        ("b", "np_build_order"),  # was push {r4, r5, r6, r7, r8, lr}, which np_build_order_stock runs
    ]),
]
NOW_PLAYING_ROUTINES = ["np_position", "np_find_id", "np_build_order"]
NOW_PLAYING_DISPLACED = ("np_build_order_stock", 0xE92D41F0)
# --- end of Now Playing list fix ---


# --- Fast EQ (ticket 0069, amended 2026-12-06) ---
# Apple's EQ veneer 0x208f0 jumps to its fast-RAM EQ 0x400009cc through the literal at 0x208f4; the literal becomes
# eq.c's core_eq_run. eqfast.S's two blocks of filter passes replace Apple's EQ code where the boot copies it to
# fast RAM, from the image's block at 0x33bf14: the stage and both scaling passes, 0x40000434 to 0x400005dc, and the
# entry, 0x400009cc to 0x40000aac, the rest of each padded with zeros. Each entry: image offset, its fast-RAM
# address, the length replaced, the SHA-256 of the stock bytes there, and the block's symbol.
FAST_EQ_VENEER = (0x208F4, 0x400009CC, "33b70b8d594ce014333563a2f7faa16c2631be1c6533db18902529b7fb8f5a24")
FAST_EQ_IRAM = [
    (0x33C348, 0x40000434, 0x1A8, "3478e90c59513f2e3560320bc1a3cdf1bce4d5abca38fbf3a492e71b8fa2a5f4", "eqfast_a"),
    (0x33C8E0, 0x400009CC, 0xE0, "350c00c7841c19d737bf991a9f247170917ede6659058c57ee2d2fb478c7a04d", "eqfast_b"),
]
FAST_EQ_IRAM_OFFSETS = [site for site, *_ in FAST_EQ_IRAM]
FAST_EQ_OFFSETS = [FAST_EQ_VENEER[0], *FAST_EQ_IRAM_OFFSETS]


def fast_eq_writes(blob, syms, stock):
    site, old, stock_sha256 = FAST_EQ_VENEER
    if stock is not None and struct.unpack_from("<I", stock, site)[0] != old:
        sys.exit(f"the stock binary does not hold the EQ veneer's {old:#x} at {site:#x}")
    writes = [{"image": "osos", "offset": f"{site:#x}", "data": struct.pack("<I", syms["core_eq_run"]).hex(),
               "expect_sha256": stock_sha256}]
    for site, iram, n, stock_sha256, name in FAST_EQ_IRAM:
        code = blob[syms[name] - BASE:syms[name + "_end"] - BASE]
        if len(code) > n:
            sys.exit(f"{name} is {len(code)} bytes; Apple's EQ code at {iram:#x} holds {n}")
        if stock is not None and hashlib.sha256(stock[site:site + n]).hexdigest() != stock_sha256:
            sys.exit(f"the stock binary does not hold Apple's EQ code at {site:#x}")
        writes.append({"image": "osos", "offset": f"{site:#x}", "data": code.ljust(n, b"\0").hex(),
                       "expect_sha256": stock_sha256})
    return writes
# --- end of fast EQ ---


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
    ap.add_argument("--version", default=DEV_VERSION,
                    help=f"the release's version, which About shows; {DEV_VERSION!r} when not a release")
    ap.add_argument("--out", type=Path, default=REPO / "build" / "core")
    a = ap.parse_args()
    if not VERSION_RE.fullmatch(a.version):
        sys.exit(f"--version {a.version!r}: up to 4 letters, digits, dots and hyphens, so the About row keeps its label whole")
    out = a.out
    out.mkdir(parents=True, exist_ok=True)

    run(["clang", *CFLAGS, "-I", SDK, f'-DRAINBOS_VERSION="{a.version}"', "-c", HERE / "core.c", "-o", out / "core.o"])
    run(["clang", *CFLAGS, "-c", HERE / "eq.c", "-o", out / "eq.o"])
    run(["clang", *CFLAGS, "-I", SDK, "-c", HERE / "list.c", "-o", out / "list.o"])
    run(["clang", *CFLAGS, "-c", HERE / "now_playing.c", "-o", out / "now_playing.o"])
    run(["clang", *CFLAGS, "-I", SDK, "-c", HERE / "audio.c", "-o", out / "audio.o"])
    run(["clang", *CFLAGS, "-I", SDK, f'-DRAINBOS_VERSION="{a.version}"', "-c", HERE / "crash.c", "-o", out / "crash.o"])
    run(["clang", "--target=arm-none-eabi", "-mcpu=arm7tdmi", "-marm", "-c", HERE / "crash.S", "-o", out / "crash_s.o"])
    run(["clang", "--target=arm-none-eabi", "-mcpu=arm7tdmi", "-marm", "-c", HERE / "hooks.S", "-o", out / "hooks.o"])
    run(["clang", "--target=arm-none-eabi", "-mcpu=arm7tdmi", "-marm", "-c", HERE / "eqfast.S", "-o",
         out / "eqfast.o"])
    elf = out / "core.elf"
    run(["ld.lld", "-T", HERE / "core.ld", "-L", SDK, "--gc-sections", "-Map", out / "core.map",
         "-e", "hook_boot", *(f"--undefined={stub}" for _, _, stub, _ in HOOKS), "--undefined=core_eq_run",
         *(f"--undefined={name}" for name in NOW_PLAYING_ROUTINES),
         "-o", elf, out / "hooks.o", out / "core.o", out / "eq.o", out / "eqfast.o", out / "list.o",
         out / "now_playing.o", out / "crash.o", out / "crash_s.o", out / "audio.o"])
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
        if f"{stub}_displaced" in syms:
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
    for site, stock_sha256, words in AUDIOBOOK_FIXES:
        data = audiobook_fix_bytes(site, words, syms)
        if stock is not None and hashlib.sha256(stock[site:site + len(data)]).hexdigest() != stock_sha256:
            sys.exit(f"the stock binary does not hold the code the audiobook fix at {site:#x} replaces")
        writes.append({"image": "osos", "offset": f"{site:#x}", "data": data.hex(), "expect_sha256": stock_sha256})
    name, expected = NOW_PLAYING_DISPLACED
    (displaced,) = struct.unpack_from("<I", blob, syms[name] - BASE)
    if displaced != expected:
        sys.exit(f"{name} runs {displaced:#010x} in place of the {expected:#010x} it replaces")
    for site, stock_sha256, words in NOW_PLAYING_FIXES:
        data = audiobook_fix_bytes(site, words, syms)
        if stock is not None and hashlib.sha256(stock[site:site + len(data)]).hexdigest() != stock_sha256:
            sys.exit(f"the stock binary does not hold the code the Now Playing list fix at {site:#x} replaces")
        writes.append({"image": "osos", "offset": f"{site:#x}", "data": data.hex(), "expect_sha256": stock_sha256})
    writes += fast_eq_writes(blob, syms, stock)

    patch = {
        "format": 1,
        "name": "RainbOS core M2",
        "description": "Safe-boot check, heap report in RainbOS\\heap.txt, the extension loader, which loads "
                       "RainbOS\\ext\\*.rbx and logs to RainbOS\\load.txt, extension strings and menu items, "
                       "two shuffle fixes, an EQ pre-cut that stops the presets clipping, a faster EQ with "
                       "Apple's output, a WAV fix that plays "
                       "each WAV track's last 1,152 frames, and fixes for long audiobooks: version 1 mdhd, exact "
                       "seek positions, chapter times at any timescale and up to 1,024 chapters, a Now Playing "
                       "list that costs 20 bytes a track less, and About's Version row reading "
                       f"\"RainbOS {a.version}\" (tickets 0033, 0035, 0054, 0083, 0069, 0077, 0071, 0095 "
                       "and 0115).",
        "stock_sha256": STOCK_SHA256,
        "writes": writes,
    }
    (out / "rainbos-core.json").write_text(json.dumps(patch, indent=2) + "\n")
    end = syms["__noinit_end"]
    print(f"core: {len(blob)} bytes at {BASE:#x}..{BASE + len(blob):#x}, RAM to {end:#x} of 0x390000")
    print(f"osos grows by {BASE + len(blob) - STOCK_IMAGE_LEN} bytes; hooks: "
          + ", ".join(f"{site:#x} -> {stub} {syms[stub]:#x}" for site, _, stub, _ in HOOKS))
    print(f"wrote {out / 'rainbos-core.json'}")


if __name__ == "__main__":
    main()
