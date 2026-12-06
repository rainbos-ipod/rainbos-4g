#!/bin/sh
# Builds every disk image ticket 0052 measured, from testlib and the scripts here. Each is about 300 MB, sparse.
set -e
cp() { command cp -c "$@" 2>/dev/null || command cp "$@"; }
cd "$(dirname "$0")"
T=${TESTLIB:-../../tools/testlib/target/release/testlib}

# The long audiobook set: 10 songs and the 21 books, listed in title order under Music > Audiobooks.
$T --tracks 10 --audio --audiobooks --out books.img --manifest books.txt >/dev/null

# Database bookmarks 20, 2 and 1 minutes before each book's end.
for m in 20 2 1; do cp books.img bm$m.img && ./bookmark.py bm$m.img $m >/dev/null; done

# The 28 h 44.1 kHz books with their version 1 mdhd rewritten as version 0, duration saturated or wrapped.
for v in clamp wrap; do
    cp bm20.img v1$v.img && ./mdhdv0.py v1$v.img $v >/dev/null
    cp bm1.img v1${v}E.img && ./mdhdv0.py v1${v}E.img $v >/dev/null
done

# Chapter books: 4 h, 22.05 kHz mono, 20 or 200 equal chapters, in place of the 4 h version 1 book.
$T m4b --hours 4 --rate 22050 --channels 1 --out base4h22m.m4b >/dev/null
python3 chapters.py base4h22m.m4b chap20.m4b 20 >/dev/null
python3 chapters.py base4h22m.m4b chap200.m4b 200 >/dev/null
python3 chapters.py base4h22m.m4b chap20t.m4b 20 44100 >/dev/null
for n in 20 200 20t; do
    $T --tracks 10 --audio --audiobooks --add iPod_Control/Music/F31/B04H22C1.m4b=chap$n.m4b --out chap$n.img >/dev/null
    ./dbpatch.py chap$n.img F30:B04H44S1.m4b F31:B04H22C1.m4b chap$n.m4b \
        "$(printf '%-27s' "4 h 22.05 kHz ${n%t} chapters")" >/dev/null
done
cp chap200.img chap200b.img && ./bookmark.py chap200b.img at:9300000 >/dev/null
cp chap200.img chap200c.img && ./bookmark.py chap200c.img at:9000000 >/dev/null
cp chap20.img chap20b.img && ./bookmark.py chap20b.img at:7100000 >/dev/null
./bookmark.py chap20t.img at:7100000 >/dev/null
echo built
