# 0135 chapters

The runs behind [ticket 0135](../../../rainbow-ipod-installer/issues/features/0135-how-3-1-1-holds-a-podcast-s-database-chapters.md),
the database chapter object, in
[podcasts on 3.1.1](../../../rainbow-ipod-installer/docs/research/podcasts-on-3-1-1.md#the-database-chapter-object-ticket-0135).
Nothing here is part of the core. Images, runs and screenshots stay here and git ignores the images.

| File | What it is |
|---|---|
| `poddb.py` | 0051's podcast rewrite of a testlib disk: two shows, an AAC episode with a chapter track and an MP3 with a kind 17 list; its second argument is the `hedr`'s last word, 1 as iTunes writes it, 0 as 0051 wrote it |
| `kind17.py` | prints every kind 17 list in an iTunesDB as its atoms |
| `run.py` | boots a disk in ticket 0052's probe tool, opens Music > Podcasts > Rainbow Cast and plays an episode, 0 the AAC one, 1 the MP3 |
| `da.py`, `xref.py` | disassembly and branch references in the stock image, read at run time |
| `montage.py` | tiles screenshots (needs Pillow) |

Build the disk and the run that showed Next moving by database chapter:

```sh
T=../../tools/testlib/target/release/testlib
$T --tracks 1 --audio --seconds 600 --out one.img && $T export one.img one && cp one/iPod_Control/Music/F00/T000000.mp3 ep2.mp3
$T m4b --hours 1 --rate 22050 --channels 1 --out base1h.m4b && python3 ../0052-audiobooks/chapters.py base1h.m4b pchap.m4b 6
$T --tracks 10 --audio --add iPod_Control/Music/F40/PODCHAP.m4b=pchap.m4b --add iPod_Control/Music/F41/EPTWO.mp3=ep2.mp3 --out pod1.img
python3 poddb.py pod1.img 1
IMG=pod1.img ./run.py h1 1 wait:3000 shot:np.png press:next wait:2000 shot:n1.png
```

`da.py` and `xref.py` need capstone, and `montage.py` Pillow.
