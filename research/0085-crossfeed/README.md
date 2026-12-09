# 0085: Crossfeed's CPU cost

`measure.sh` measures what [Crossfeed](https://github.com/rainbos-ipod/rainbos-extensions/tree/main/crossfeed) costs the CPU in rainbow-emu. Run
`extensions/crossfeed/test_crossfeed.py` first: it leaves the firmware area with the core and the MP3 320 kb/s and
AAC 256 kb/s disks, with Crossfeed on them, in `build/crossfeed`. The script boots each disk with ticket 0048's
probe (`research/0048-audio-path/probe`, whose `mkimg` now takes `--add`), turns Crossfeed on in Settings or leaves
it off, plays the first song and counts each core's instructions over 5 s from 2 s in. The results are in the
extension's README. Nothing here holds Apple bytes.
