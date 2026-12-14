#!/usr/bin/env python3
"""Builds a RainbOS 4G extension into the container the core's loader reads.

    python3 core/build_ext.py --stock Firmware-4.3.1.1 [--out build/ext] extensions/hello

An extension is a folder holding `extension.json`, which names the extension, its C sources and its hooks, and
the sources. The builder compiles them for the ARM7TDMI in ARM state as build.py compiles the core, with long
calls, so that calls to Apple's functions load their absolute addresses rather than branch relative to where the
extension lands. It links the extension twice, at two bases, and every word that differs by the distance between
them is a relocation; any other difference is refused. Each hook names a site in the symbol file, sdk/apple.ld,
and the builder reads the instruction the site holds from the stock binary, so the container carries it and the
loader can check it. Every source sees each symbol of apple.ld as a constant too, `APPLE_LD(name)`, from a header
the builder writes beside the objects, for code that needs Apple's address as a number the compiler knows rather than
a symbol the linker fills in. It writes `<name>.rbx`:

    0x00  magic "RBX1"
    0x04  u16 API major, u16 API minor
    0x08  u32 image bytes, loaded from the file
    0x0c  u32 bss bytes, zeroed after the image
    0x10  u32 offset of rainbos_init in the image
    0x14  u32 hook count
    0x18  u32 relocation count
    0x1c  name, 20 bytes, NUL-padded
    0x30  hooks, 36 bytes each: site name (24 bytes, NUL-padded), site address, expected instruction, handler offset
    then  relocations, a u32 image offset each: the loader adds the image's address to the word there
    then  the image
    then  the version trailer, when extension.json has a `version`: magic "RBXV", u16 major, u16 minor

All numbers are little-endian. The trailer comes after everything the header counts, so a loader that predates it
ignores it, and a container built before it, with no trailer, has no version: older than any version. The container holds one Apple instruction per hook, so it is a build product:
never commit one.
"""

import argparse
import hashlib
import json
import re
import struct
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from build import CFLAGS, REPO, SDK, STOCK_IMAGE_AT, STOCK_IMAGE_LEN, STOCK_SHA256, check_instructions, run, symbols  # noqa: E402

MAGIC = b"RBX1"
VERSION_MAGIC = b"RBXV"
HEADER_BYTES = 0x30
HOOK_BYTES = 36
SITE_NAME_BYTES = 24
NAME_BYTES = 20
# Two link addresses; their distance is what marks a word as a relocation.
BASES = (0x00100000, 0x00300000)

LINKER_SCRIPT = """INCLUDE apple.ld
ENTRY(rainbos_init)
SECTIONS
{{
    . = {base:#x};
    .text : {{ *(.text .text.*) }}
    .rodata : {{ *(.rodata .rodata.*) }}
    .data : {{ *(.data .data.*) }}
    . = ALIGN(4);
    __image_end = .;
    .bss (NOLOAD) : {{ *(.bss .bss.* COMMON) . = ALIGN(4); __bss_end = .; }}
    /DISCARD/ : {{ *(.ARM.exidx*) *(.ARM.attributes) *(.comment) }}
}}
"""


def api_version():
    text = (SDK / "rainbos.h").read_text()
    major = int(re.search(r"#define RAINBOS_API_MAJOR (\d+)", text).group(1))
    minor = int(re.search(r"#define RAINBOS_API_MINOR (\d+)", text).group(1))
    return major, minor


def parse_version(text):
    """An extension's version, "major.minor", as two numbers; None when it isn't one."""
    m = re.fullmatch(r"(\d+)\.(\d+)", text) if isinstance(text, str) else None
    if not m or int(m.group(1)) > 0xFFFF or int(m.group(2)) > 0xFFFF:
        return None
    return int(m.group(1)), int(m.group(2))


def version_trailer(manifest):
    """The bytes that carry extension.json's version in the container, or none when it has no version."""
    if "version" not in manifest:
        return b""
    version = parse_version(manifest["version"])
    if version is None:
        sys.exit(f"{manifest['name']}: version is {manifest['version']!r}, not major.minor such as \"1.0\"")
    return VERSION_MAGIC + struct.pack("<HH", *version)


def apple_constants(path):
    """Writes a header that gives every symbol in sdk/apple.ld as a constant, APPLE_LD(name)."""
    names = re.findall(r"^(\w+)\s*=\s*(0x[0-9a-fA-F]+);", (SDK / "apple.ld").read_text(), re.M)
    path.write_text("/* Made by core/build_ext.py from sdk/apple.ld. */\n#define APPLE_LD(name) APPLE_LD_##name\n"
                    + "".join(f"#define APPLE_LD_{name} {value}u\n" for name, value in names))


def sites():
    return {m.group(1): int(m.group(2), 16)
            for m in re.finditer(r"^site_(\w+)\s*=\s*(0x[0-9a-fA-F]+);", (SDK / "apple.ld").read_text(), re.M)}


def reads_pc(word):
    """Whether an ARM instruction depends on where it runs, so that it can't move into a trampoline: a branch, or
    an instruction that reads pc as an operand or stores it."""
    op = (word >> 25) & 7
    rn, rd, rs, rm = (word >> 16) & 15, (word >> 12) & 15, (word >> 8) & 15, word & 15
    store = not (word >> 20) & 1
    if op == 5:
        return True
    if op == 0 and (word & 0x90) == 0x90:
        # Multiplies and swaps use all four fields as registers; halfword transfers with bit 22 set have an offset.
        if (word & 0xf0) != 0x90 and (word >> 22) & 1:
            return rn == 15 or (store and rd == 15)
        return 15 in (rn, rm) or (store and rd == 15)
    if op in (0, 1):
        reads_rn = ((word >> 21) & 15) not in (13, 15)
        return (reads_rn and rn == 15) or (op == 0 and (rm == 15 or (word & 0x10 and rs == 15)))
    if op in (2, 3):
        return rn == 15 or (op == 3 and rm == 15) or (store and rd == 15)
    if op == 4:
        return rn == 15 or (store and (word >> 15) & 1)
    return False


def link(objs, out, base, name, handlers):
    script = out / f"{name}-{base:#x}.ld"
    script.write_text(LINKER_SCRIPT.format(base=base))
    elf = out / f"{name}-{base:#x}.elf"
    run(["ld.lld", "-T", script, "-L", SDK, "--gc-sections", *(f"--undefined={h}" for h in handlers),
         "-o", elf, *objs])
    syms = symbols(elf)
    check_instructions(elf, syms)
    blob_path = out / f"{name}-{base:#x}.bin"
    run(["arm-none-eabi-objcopy", "-O", "binary", "-j", ".text", "-j", ".rodata", "-j", ".data", elf, blob_path])
    blob = blob_path.read_bytes()
    blob += bytes(syms["__image_end"] - base - len(blob))
    return blob, syms


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--stock", type=Path, required=True, help="Apple's Firmware-4.3.1.1, for the hook sites")
    ap.add_argument("--out", type=Path, default=REPO / "build" / "ext")
    ap.add_argument("extension", type=Path, help="the extension's folder")
    a = ap.parse_args()
    out = a.out
    out.mkdir(parents=True, exist_ok=True)
    manifest = json.loads((a.extension / "extension.json").read_text())
    name = manifest["name"]
    if len(name.encode()) >= NAME_BYTES:
        sys.exit(f"the name {name!r} is longer than {NAME_BYTES - 1} bytes")
    trailer = version_trailer(manifest)

    raw = a.stock.read_bytes()
    if hashlib.sha256(raw).hexdigest() != STOCK_SHA256:
        sys.exit(f"{a.stock} is not Apple's Firmware-4.3.1.1")
    stock = raw[STOCK_IMAGE_AT:STOCK_IMAGE_AT + STOCK_IMAGE_LEN]

    constants = out / f"{name}-apple-ld.h"
    apple_constants(constants)
    objs = []
    for src in manifest["sources"]:
        obj = out / f"{name}-{Path(src).stem}.o"
        run(["clang", *CFLAGS, "-mlong-calls", "-I", SDK, "-include", constants, "-c", a.extension / src, "-o", obj])
        objs.append(obj)
    handlers = [h["handler"] for h in manifest.get("hooks", [])]
    (blob_a, syms), (blob_b, _) = (link(objs, out, base, name, handlers) for base in BASES)
    if len(blob_a) != len(blob_b):
        sys.exit("the two links differ in size")
    delta = BASES[1] - BASES[0]
    relocs = []
    for off in range(0, len(blob_a), 4):
        (wa,), (wb,) = struct.unpack_from("<I", blob_a, off), struct.unpack_from("<I", blob_b, off)
        if wa == wb:
            continue
        if wb - wa != delta:
            sys.exit(f"the word at image offset {off:#x} depends on where the extension loads, but not as an "
                     "address: a branch to an absolute address?")
        relocs.append(off)
    image = bytearray(blob_a)
    for off in relocs:
        struct.pack_into("<I", image, off, struct.unpack_from("<I", image, off)[0] - BASES[0])

    known = sites()
    hooks = b""
    for h in manifest.get("hooks", []):
        site = h["site"]
        if site not in known:
            sys.exit(f"no site {site!r} in sdk/apple.ld")
        address = known[site]
        (expect,) = struct.unpack_from("<I", stock, address)
        if reads_pc(expect):
            sys.exit(f"site {site} at {address:#x} holds {expect:#010x}, which depends on where it runs")
        hooks += struct.pack("<24sIII", site.encode(), address, expect, syms[h["handler"]] - BASES[0])

    major, minor = api_version()
    bss = syms["__bss_end"] - syms["__image_end"]
    header = MAGIC + struct.pack("<HHIIIII20s", major, minor, len(image), bss, syms["rainbos_init"] - BASES[0],
                                 len(hooks) // HOOK_BYTES, len(relocs), name.encode())
    assert len(header) == HEADER_BYTES
    container = header + hooks + b"".join(struct.pack("<I", r) for r in relocs) + image + trailer
    path = out / f"{name}.rbx"
    path.write_bytes(container)
    print(f"{name}{' ' + manifest['version'] if trailer else ''}: {len(image)} bytes of image, {bss} of bss, {len(relocs)} relocations, "
          f"{len(hooks) // HOOK_BYTES} hooks; wrote {path}")


if __name__ == "__main__":
    main()
