# 0137 Now Playing chapter

The stub behind [ticket 0137](../../../rainbow-ipod-installer/issues/features/0137-the-chapter-s-name-on-now-playing.md):
Now Playing's album line shows the playing chapter's name. Not part of the build.

`np_chapter.c` hooks `np_string` and `view_draw`. On the provider's lookup of the album line, `0x3322`, it writes the
current chapter's name, from `0xa81a8(audio, &index, &start)` and `0xa8114(audio, index, out)`, over the provider's
album at `+0x628`. On each lookup of the elapsed time, `0x3323`, about six a second while Now Playing shows, it
does the same when the chapter has changed and invalidates the album line's view, which it noted at `view_draw`.
It reads the audio object at `0x11f377d4`, where Apple makes it at boot in rainbow-emu, and shows only a database
list's names, since `0xa8114` answers an AAC chapter's name with 0 units.

```sh
python3 extensions/chapters/test_chapters.py     # builds build/chapters-test: the area and the two books
python3 core/build_ext.py --stock ~/ipod-research/4g-mono/stock/Firmware-4.3.1.1 --out build/np research/0137-np-chapter
# a disk as test_chapters.py builds it, with build/np/np-chapter.rbx in RainbOS/ext, then:
rainbow-emu --firmware build/chapters-test/area.bin --disk build/np/disk.img --board 0x50013 --quiet \
    --power battery --script research/0137-np-chapter/np.script --out research/0137-np-chapter/runs
```

The script plays "Database chapters" and saves Now Playing at 0:02 ("Intro"), 1:57 ("Intro"), 2:07 ("Origin
Story"), after Next at 4:01 ("Ünïcode Chapter") and after Previous twice at 0:01 ("Intro"). `runs/` is ignored:
the screenshots are renders of Apple's screens.
