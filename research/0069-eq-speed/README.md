# 0069, amended: the fast EQ and Crossfeed's loop

Scripts behind the fast EQ in [the core](../../core/README.md#the-fast-eq) and Crossfeed's assembly loop, and the
findings in [the audio path note](../../../rainbow-ipod-installer/docs/research/audio-path-and-eq.md#the-cost-of-the-eq-and-crossfeed-per-sample).
Nothing here holds Apple bytes: the scripts read the stock image from `~/ipod-research` at run time, and `runs/`,
which holds fast-RAM dumps with Apple's code in them, is ignored.

| File | What it does |
|---|---|
| `iram-map.sh` | Fills fast RAM with `0xa5` before the first instruction (bar the boot loader's sysinfo), plays MP3, AAC and WAV with R & B for 8 s on stock 3.1.1 with ticket 0048's probe, and dumps fast RAM. `FIRMWARE=<area>` runs another firmware |
| `iram-map.py` | The ranges each dump never wrote, and those no run wrote |
| `bitexact.py` | Runs Apple's fast-RAM EQ and the core's `core_eq_run` side by side in unicorn on random slots, stage flags, coefficients, histories and frame counts, from fast RAM and from SDRAM, and compares the samples and histories |
| `cycles.py` | ARM7TDMI cycles a frame for Apple's EQ loops, the core's passes and Crossfeed's loop, C and assembly |

```sh
S=~/ipod-research/4g-mono/stock/Firmware-4.3.1.1
py=../0048-audio-path/py.sh
./iram-map.sh && python3 iram-map.py
python3 ../../core/build.py --stock $S --out ../../build/eq-speed/core
$py bitexact.py ../../build/eq-speed/core 600
# the C loop: build crossfeed.c from before the amendment into build/cf-old/out
$py cycles.py ../../build/eq-speed/core ../../build/cf-old/out/crossfeed-0x100000.elf \
  ../../build/ext/crossfeed-0x100000.elf
```
