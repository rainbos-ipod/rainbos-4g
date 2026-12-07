# 0125-unmount-notice

Two extensions, `hold-a` and `hold-b`, built from the same [`hold.c`](hold.c), that each open `RainbOS\hold.txt` as
they load and keep it open, for the core's unmount notice of
[ticket 0125](../../../rainbow-ipod-installer/issues/features/0125-the-core-tells-extensions-before-the-volume-unmounts.md).
With the file's first word `close`, each gives the API's `on_unmount` a function that closes the file; with any
other word each keeps it open through a USB connection, which holds disk mode's unmount at `0xbb7fc` until the cable
comes out. `core/test_usb.py` boots both ways. Never released.

```sh
python3 core/build_ext.py --stock $S research/0125-unmount-notice/hold-a
python3 core/build_ext.py --stock $S research/0125-unmount-notice/hold-b
```
