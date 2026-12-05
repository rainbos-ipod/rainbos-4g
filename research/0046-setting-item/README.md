# 0046 setting item

The research extension behind ticket 0046's
[findings on Settings items](../../../rainbow-ipod-installer/docs/research/settings-items.md). It adds one On/Off
item, Stub Setting, to Settings after Sound Check, through the core's API 1.2: `register_value` for the value it
shows and `add_setting` for the item. Select flips the value and saves it to `RainbOS\setting.set`, which it reads
back in `rainbos_init`. It is not part of the build; `core/test_e2e.py` loads it in its tenth run.

| File | What it is |
|---|---|
| `setting.c`, `extension.json` | the extension |
| `run.py` | builds the core, the extension, a firmware area and a disk, and runs three boots in rainbow-emu |

```sh
python3 research/0046-setting-item/run.py
```

The first run opens Settings, goes down to the stub's item, and presses Select three times, saving a screenshot
after each. The second boots the disk the first saved. The third is the first with French chosen. It prints each
run's `load.txt` and the stub's file, and writes under `build/research-0046`.

The file is 12 bytes: the magic `RBS1`, the value, and the value's complement. A file that is missing, short or
fails the check reads as Off. Like the core, the stub writes nothing on FireWire or USB power; a change made then
stays in memory and is saved by the next change on battery.

## What it showed (2026-12-05, rainbow-emu)

- **The item shows its value and changes it.** Stub Setting sits between Sound Check and Contrast. Its row
  reads Off, then On, Off and On after each Select. The core logs `menu 0x278d: 1 of 1 item added, 16 items`.
- **Apple redraws the row.** The action only flips a variable and writes the file; the row shows the new value
  without the extension asking for a redraw.
- **The value survives a reboot.** After three presses the file held `52 42 53 31 01 00 00 00 fe ff ff ff`, and
  the next boot logged `setting: Stub Setting after Sound Check, On` and drew On.
- **The value is translated.** With French chosen the row reads Non and then Oui, Apple's French Off and On; the
  label, the extension's own string, stays English.
