"""Checks the instruction words at every site the 0047 findings name, in the stock 3.1.1 image.

python3 sites.py [path to Firmware-4.3.1.1]. Image offset 0 is file offset 0x4600; code runs at the image offset."""
import struct, sys

FW = sys.argv[1] if len(sys.argv) > 1 else \
    __import__("os").path.expanduser("~/ipod-research/4g-mono/stock/Firmware-4.3.1.1")
IMG = open(FW, "rb").read()[0x4600:]

SITES = [
    # The shuffle and its inputs
    (0xd0b2c, 0xe5d03093, "ldrb r3, [r0, #0x93]  start of play list: the hidden flag"),
    (0xd0b30, 0xe5d02092, "ldrb r2, [r0, #0x92]  start of play list: Albums"),
    (0xd0b38, 0xebfdeaa3, "bl 0x4b5cc            the music shuffle"),
    (0xe26d4, 0xe5d03093, "ldrb r3, [r0, #0x93]  smart playlist, random selection"),
    (0xe26d8, 0xe5d02092, "ldrb r2, [r0, #0x92]"),
    (0xe26e4, 0xebfda3b8, "bl 0x4b5cc"),
    (0x4b5cc, 0xe92d4fff, "push {r0-r11, lr}     0x4b5cc(list, current, albums, inner)"),
    # Bug 3: the inner album shuffle's index
    (0x4b88c, 0xe0470008, "sub r0, r7, r8        k - start"),
    (0x4b890, 0xe2800001, "add r0, r0, #1"),
    (0x4b894, 0xeb016d63, "bl 0xa6e28            j in 0 .. k - start"),
    (0x4b8a0, 0xe0851100, "add r1, r5, r0, lsl #2  &work[j], should be &work[start + j]"),
    # Bugs 1, 2 and 4: the random index
    (0xa6e48, 0xebffb433, "bl 0x93f1c            the seed, once per boot"),
    (0x72894, 0xe5901038, "ldr r1, [r0, #0x38]   seed source 0x60006038"),
    (0xa6e50, 0xe1a01805, "lsl r1, r5, #16       n = int16(n)"),
    (0xa6e54, 0xe1a01841, "asr r1, r1, #16"),
    (0xb497c, 0xe1a00800, "lsl r0, r0, #16       index = int16(index)"),
    (0xb4980, 0xe1a00840, "asr r0, r0, #16"),
    (0xb4988, 0x0001f31d, ".word 127773"),
    (0xb498c, 0x000041a7, ".word 16807"),
    # The setting
    (0xcd690, 0xe5940000, "setter 0xcd648(app, mode): ldr r0, [r4]"),
    (0xcd68c, 0xe5c20020, "strb r0, [r2, #0x20]  shuffle on"),
    (0xcd694, 0xe5c01092, "strb r1, [r0, #0x92]  albums"),
    (0x76578, 0xe5d01020, "getter 0x76574: ldrb r1, [r0, #0x20]"),
    (0x76588, 0xe5d00092, "getter: ldrb r0, [r0, #0x92]"),
    (0x9814c, 0xebff7908, "bl 0x76574            Settings object loads its mode to +0x1c"),
    (0xd6860, 0xebfe7f43, "bl 0x76574"),
    (0xd6878, 0xebfe7f3d, "bl 0x76574"),
    (0xcc2c8, 0xe3500002, "cmp r0, #2            Select: the mode wraps after Albums"),
    (0xcc2cc, 0x85c4901c, "strbhi r9, [r4, #0x1c]"),
    (0xcc2d8, 0xeb0004da, "bl 0xcd648            Select: the setter"),
    (0x73780, 0xe1510000, "get 0x732d0, key 0x27b5: cmp r1, r0 ('prID')"),
    (0x73788, 0x02800d9c, "addeq r0, r0, #0x2700  value ID 0x27b6 + mode"),
    (0x7378c, 0x028000b6, "addeq r0, r0, #0xb6"),
    (0x737a4, 0xe2811d9c, "add r1, r1, #0x2700    value text 0x27b6 + mode ('Str ')"),
    (0x09e620, 0xe5c01b44, "0x9e61c: strb r1, [r0, #0xb44]  settings dirty"),
]

bad = 0
for off, want, what in SITES:
    got = struct.unpack_from("<I", IMG, off)[0]
    ok = got == want; bad += not ok
    print(f"{off:#08x}  {got:08x}  {'ok ' if ok else 'BAD'}  {what}")
vt = 0x23a48
for k, f in ((0x50, 0x732d0), (0x54, 0xcc164)):
    e = struct.unpack_from("<I", IMG, vt + k)[0]; ok = (vt + e) & 0xffffffff == f; bad += not ok
    print(f"vtable {vt:#x} +{k:#x} -> {(vt + e) & 0xffffffff:#x}  {'ok ' if ok else 'BAD'}")
print("all sites match" if not bad else f"{bad} sites differ")
sys.exit(1 if bad else 0)
