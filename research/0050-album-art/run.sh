#!/bin/sh
# Reproduces the 0050 measurements. Needs the stock image (RAINBOW_FIRMWARE), capstone for the static scripts,
# clang and ld.lld for the bench, and macOS sips for the test pictures. Outputs go to runs/ and art/, not committed.
set -e
cd "$(dirname "$0")"
F=${RAINBOW_FIRMWARE:-$HOME/ipod-research/4g-mono/stock/Firmware-4.3.1.1}
export PATH=$HOME/.rustup/toolchains/stable-aarch64-apple-darwin/bin:$PATH
(cd fbwatch && cargo build --release -q)
B=$PWD/fbwatch/target/release/fbwatch
mkdir -p runs art
../../tools/testlib/target/release/testlib --tracks 100 --audio --out lib100.img > /dev/null
NAV="--do wait:10000 --do press:select --do press:select --do turn:14 --do turn:5 --do press:select"

# 1. Stock Now Playing, and the frame buffer behind it.
$B --firmware "$F" --disk lib100.img $NAV --do tap:select --do wait:400 --do fb:runs/np.fb --do shot:runs/np.png
# 2. Who draws it: frame buffer writers, copybits calls, label draws, LCD pushes.
$B --firmware "$F" --disk lib100.img $NAV --do watch --do tap:select --do wait:400 --do unwatch > runs/writers.log
$B --firmware "$F" --disk lib100.img $NAV --do brk:0xd6f6c --do tap:select --do wait:400 --do unbrk > runs/copybits.log
$B --firmware "$F" --disk lib100.img $NAV --do brk:0x5b310 --do tap:select --do wait:400 --do unbrk > runs/label.log
$B --firmware "$F" --disk lib100.img $NAV --do brk:0xc3f7c --do tap:select --do wait:2500 --do unbrk > runs/lcd.log

# 3. A 48 x 48 picture beside the three lines, converted the way the installer would.
sips -c 480 480 "/Library/User Pictures/Animals/Owl.heic" --out art/owl-sq.png > /dev/null
sips -z 48 48 -s format bmp art/owl-sq.png --out art/owl48.bmp > /dev/null
python3 convert.py art/owl48.bmp art/owl48.raw --preview art/owl48.pgm
$B --firmware "$F" --disk lib100.img $NAV --do quiet --do art:art/owl48.raw:48:48:4:39 --do tap:select \
    --do wait:1900 --do shot:runs/art.png > /dev/null
#    The same picture drawn by Apple's copybits into the screen bitmap, as an extension would.
python3 - <<'PY'
import struct
art = open("art/owl48.raw", "rb").read()
blk = bytearray(0x100 + len(art))
struct.pack_into("<8I", blk, 0, 0x11a00100, 12, 2, 1, 0, 0, 48, 48)   # bitmap: base, rowbytes, depth, shift, bounds
struct.pack_into("<4I", blk, 0x40, 0, 0, 48, 48)                       # source rect: top, left, bottom, right
struct.pack_into("<4I", blk, 0x50, 39, 4, 87, 52)                      # destination rect
struct.pack_into("<4I", blk, 0x60, 0, 0, 128, 160)                     # clip
blk[0x100:] = art
open("runs/artblk.bin", "wb").write(blk)
open("runs/artstack.bin", "wb").write(struct.pack("<4I", 0xffffffff, 0, 0, 0x11a00060))  # colours, mode 0, clip
PY
bench/build.sh
(cd runs && $B --firmware "$F" --disk ../lib100.img $NAV --do tap:select --do wait:1500 \
    --do load:0x11800000:../build/bench/bench.bin --do load:0x11a00000:artblk.bin --do load:0x11a80000:artstack.bin \
    --do call:0x7cdec:0xd6f6c:0x11800014:0x11a00000:0x103d0218:0x11a00040:0x11a00050 --do wait:1100 | grep call)
python3 fb2pgm.py runs/call.fb runs/blit.pgm 3

# 4. Decoding on the player: TJpgDec on the emulated CPU, for covers of 300 to 1400 pixels.
for s in 300 600 1000 1400; do
    sips -z $s $s -s format jpeg -s formatOptions 80 art/owl-sq.png --out art/owl$s.jpg > /dev/null
    L=$(stat -f %z art/owl$s.jpg)
    echo "$s px, $L bytes:"
    $B --firmware "$F" --disk lib100.img --do wait:10000 --do press:select \
        --do load:0x11800000:build/bench/bench.bin --do load:0x11900000:art/owl$s.jpg \
        --do call:0x7cdec:0x11800010:0x11800014:0x11900000:$L:0x11a90000:48 --do wait:5000 | grep call
done

# 5. Free heap through Now Playing and track changes.
$B --firmware "$F" --disk lib100.img $NAV --do heap --do tap:select --do heapsample:2000 --do heapsample:20000 \
    --do tap:next --do heapsample:900 --do tap:next --do heapsample:900 --do tap:previous --do heapsample:900 | grep heap
