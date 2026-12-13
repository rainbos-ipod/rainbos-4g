# Research: the 4G Color and Photo's firmware, read from Apple's restore images

> **Findings only.** Measured read-only from Apple's restore images, with no player attached. Nothing in this file
> is a design decision. Installer decisions live in
> [architecture-installer.md](https://github.com/rainbos-ipod/rainbos-ipod-installer/blob/main/docs/architecture-installer.md).

Ticket: 0173 (map 0170). Session 2026-12-13. Apple's bytes stay in `~/ipod-research/4g-color/stock/`, outside every
repository. Scratch scripts are in `~/ipod-research/4g-color/work/`. Comparison binary: the 4G mono's
`~/ipod-research/4g-mono/stock/Firmware-4.3.1.1`.

Marks: **V** means we checked it against the image or code in this session; **R** means prior art reports it and
we did not check it. In the draft model entry each value is marked `measured-from-image` or `needs-a-player`.

## Answer

- The Color and Photo restore images hold one binary, byte for byte: SHA-256 `98d3933b…395606`, 6,516,224 bytes.
  The research repo's `55845b46…` is the hash of that binary minus its first 2,048 bytes, the same truncation found
  on the 4G mono (V).
- The layout is the 4G mono's: `]ih[` header, directory at `0x4200`, two images `osos` and `aupd`, image data at
  directory offset plus `0x200`, byte-sum checksum on `osos`, encrypted `aupd` with a checksum that is not a byte sum.
  Only the numbers differ. The directory version is `0x6013` (V).
- `osos` can grow by **51,948 bytes (`0xCAEC`, about 50.7 KiB)**, to length `0x530000`, where Apple's statically
  addressed data begins. That is under a quarter of the 4G mono's 233,708 bytes. A stock image has the same 236
  bytes of disk slack before `aupd` as the 4G mono (V).
- In disk mode both players are expected to enumerate as `05ac:1204`. Rockbox and the Linux USB id list say so;
  the image does not hold a static descriptor that shows it (R, needs a player).
- The screen is 220 x 176 in 16-bit RGB565, against the 4G mono's 160 x 128 at 2 bits per pixel; RAM is 32 MiB on
  both (R, Rockbox). The photo database lives on the FAT32 volume at `Photos\Photo Database`, with thumbnails in
  `Photos\Thumbs\F%d_%d.ithmb`, and Apple's album art in `iPod_Control\Artwork\ArtworkDB`. None of it is in the
  firmware area (V for the paths the firmware names).
- **Verdict: no installer code change is needed for the firmware format, the injector or recognition.** A draft
  model entry run through the installer's own `stock::check`, `recognise::firmware`, `checks::player` and
  `firmware_format::assemble` passed against Apple's image unchanged (V). The work left is choosing among model
  entries, which every call site now hard-codes to the 4G mono; ticket 0182 owns that.

## The restore images

Apple still serves both, from the same `secure-appldnld.apple.com` tree as the 4G mono's. The bundle paths come from
Apple's iTunes version feed
(`https://itunes.apple.com/WebObjects/MZStore.woa/wa/com.apple.jingle.appserver.client.MZITunesClientCheck/version`),
which lists them under `appldnld.apple.com.edgesuite.net/content.info.apple.com/`. Downloaded 2026-12-13 (V):

| File | URL | Bytes | SHA-256 |
| --- | --- | --- | --- |
| `iPod_11.1.2.1.ipsw` | `https://secure-appldnld.apple.com/iPod/SBML/osx/bundles/061-2694.20060912.ipDcD/iPod_11.1.2.1.ipsw` | 3,831,903 | `d8d566b7038b59cbcb07b41875eb3fe2ddb2f53cc6bff18dd18584a39c706349` |
| `iPod_5.1.2.1.ipsw` | `https://secure-appldnld.apple.com/iPod/SBML/osx/bundles/061-2693.20060912.PdwCD/iPod_5.1.2.1.ipsw` | 3,831,893 | `03643928fd4b5d180f92396382680c48e745826b8b170bf2e298bef2bbe26464` |

Each is a ZIP with two members, extracted to `stock/x-iPod_11.1.2.1/` and `stock/x-iPod_5.1.2.1/` (V):

| Member | Bytes | Date | SHA-256 |
| --- | --- | --- | --- |
| `Firmware-11.4.2.1` | 6,516,224 (`0x636E00`) | 2006-08-01 | `98d3933b125e0fa911d79c21e28dad930c426fdccdd7f4006b398eb083395606` |
| `Firmware-5.4.2.1` | 6,516,224 (`0x636E00`) | 2006-08-01 | `98d3933b125e0fa911d79c21e28dad930c426fdccdd7f4006b398eb083395606` |

The two binaries are identical by hash. The manifests differ only in name and routing:

| Field | `iPod_11.1.2.1` (Color) | `iPod_5.1.2.1` (Photo) | 4G mono, for comparison |
| --- | --- | --- | --- |
| `FirmwareName` | `Firmware-11.4.2.1` | `Firmware-5.4.2.1` | `Firmware-4.3.1.1` |
| `BuildID` | 69,304,320 = `0x04218000` | same | `0x03118000` |
| `VisibleBuildID` | 18,972,672 = `0x01218000` (1.2.1) | same | `0x03118000` (3.1.1) |
| `FamilyID` | 5 | 5 | 4 |
| `UpdaterFamilyID` | 11 | 5 | 4 and 10 |
| `DisplayInAbout` | false, `identicalToUpdaterFamily` 5 | true, `aboutBoxOrdering` 5 | |

`BuildID` and `VisibleBuildID` differ on this build, where the 4G mono's are equal. The installer's
`recognise::software_version` reads `visibleBuildID` first, so a Color's `SysInfo` should read as `1.2.1`. What a
Color's `SysInfo` actually says needs a player.

The research repo's size, 6,514,176 bytes, and hash `55845b4694263be104e8bfded72f11d1b1d5b9cbeec64f9ffaced80b0bcdc2f5`
match `Firmware-11.4.2.1[0x800:]` exactly (V). So every offset in `specs/iPod_4th_Gen_Color_11_1_2_1.md` is
`+0x800` from the file offset, as on the 4G mono: `WatchdogTask` at its `0x1C9A6C`, `USBDeviceTask` at `0x2953B4`
and `PhotoCopyTask` at `0x1D0500` sit at file offsets `0x800` higher (V). An `osos` offset, which is the runtime
address minus `0x10000000`, is the repo's offset plus `0x800` minus `0x4600`, so `WatchdogTask` is at
`osos + 0x1C5C6C`.

## Header, directory and images

Both binaries, in file offsets, which are also firmware-partition offsets (V, parsed with the same rules as
`firmware_format::parse`):

| Field | 4G mono 3.1.1 | 4G Color 1.2.1 |
| --- | --- | --- |
| File length | `0x464E00` (4,607,488) | `0x636E00` (6,516,224) |
| `0x000` banner | `{{~~` STOP banner | same |
| `0x100` magic | `]ih[` | `]ih[` |
| `0x104` directory field | `0x4000`, so the directory is at `0x4200` | same |
| `0x108` | `0x0003010C`, format version 3 | same |
| `osos` `devOffset` | `0x4400` | `0x4400` |
| `osos` length | `0x356F14` | `0x523514` (5,387,540) |
| `osos` data | `0x4600 … 0x35B514` | `0x4600 … 0x527B14` |
| `osos` `addr` / `entry` | `0x10000000` / 0 | `0x10000000` / 0 |
| `osos` checksum | `0x1259EF03`, equal to the byte sum | `0x1DE43EC5`, equal to the byte sum |
| `osos` version | `0x500B` | `0x6013` |
| `osos` `+0x24` | `0x048D0040` | `0x048D0040` |
| `aupd` `devOffset` | `0x35B600` | `0x527C00` |
| `aupd` length | `0x109448` | `0x10EED4` (1,109,716) |
| `aupd` extent (leading block and data) | `0x35B600 … 0x464C48` | `0x527C00 … 0x636CD4` |
| `aupd` checksum | `0x0BB890B3`; byte sum is `0x08414434` | `0x0BC3A366`; byte sum is `0x086E5CAB` |
| `aupd` version, `+0x24` | `0x500B`, `0x048D0040` | `0x6013`, `0x048D0040` |
| Bytes after `aupd` | `0x1B8` | `0x12C` |
| Slack between `osos` data end and `aupd` | 236 bytes (`0xEC`) | 236 bytes (`0xEC`) |

Notes on the table, all V:

- Both images' leading 512-byte blocks are opaque and mostly non-zero (501 and 503 non-zero bytes on the Color),
  as on the 4G mono. `firmware_format::assemble` already carries them unchanged.
- `aupd` is encrypted on the Color too: mean byte 127.47, 8.00 bits per byte. Its checksum is not a byte sum of its
  data or its extent, so the installer still cannot recompute it and must move `aupd` whole.
- `osos` carries the same self-description as on the 4G mono. At `osos + 0xE0` sits `[0x100, 0xEC, 0x523514]`: the
  pad to the next 4 KiB and the length. The last four bytes inside the length are `55 AA 55 AA`, and the word at
  `osos + 0x5235FC` is `0x00523608`, as the 4G mono has `0x00357008`.
- The image banner at `osos + 0x20` is `portalplayer`, and at `osos + 0x40` both builds read
  `PP5020AF-05.00-PP07-05.00-PP07-05.00-DT`. Both carry `PP5020A` and `PP5022A` strings.
- The directory version's high byte, `0x60`, is what Rockbox's `ipodpatcher` reads to name the model
  "Photo/Color", target `ipodcolor` (V against `ipodpatcher.c`). The 4G mono's `0x50` is "4th Generation".

## Stock hashes a model entry needs

| Entry field | Value | What it hashes |
| --- | --- | --- |
| `stock_sha256` | `98d3933b125e0fa911d79c21e28dad930c426fdccdd7f4006b398eb083395606` | the whole `Firmware-11.4.2.1` / `Firmware-5.4.2.1` |
| `stock_osos_sha256` | `9321189b846a7317f4f575075696056e9a18c79644886a00055a402259c6fadc` | `osos` data, `0x4600 … 0x527B14` |
| `stock_aupd_sha256` | `fd4c2abffa190f3c442dfec67aa411a865c2760b6a2dbbe9efbbe9fe17717729` | `aupd` extent, leading block included, `0x527C00 … 0x636CD4` |
| `directory_version` | `0x6013` | both entries' version word |

The two restore images' own hashes, for `stock_downloads`, are in the table above.

## The growth limit for `osos`

**`max_osos_len = 0x530000`.** Over stock that is `0x530000 − 0x523514 = 0xCAEC` = **51,948 bytes**. The 4G mono's
entry allows `0x390000`, 233,708 bytes over its stock length.

The limit has the same cause as on the 4G mono (see [osos-size-ceiling.md](osos-size-ceiling.md)): `osos` runs at
`0x10000000` plus its image offset, and Apple's statically addressed data begins right after the code. Evidence, V:

- The same build-time assertion sits at `osos + 0x278 … 0x294` (the 4G mono's is at `+0x268`; the Color's reset
  path stores two more words to `0xF000F010` and `0xF000F014` first):

  ```text
  0x278  ldr  r0, =0x04523510   ; stock length - 4, with a tag in the top bits
  0x27c  ldr  r1, =0x10530004   ; statics start + 4
  0x280..0x28c                  ; both shifted left then right by 7, keeping 25 bits
  0x290  cmp  r0, r1
  0x294  blgt 0x1013D134        ; never taken
  ```

  Both operands are literals, so the comparison cannot fail at run time and is not a length test, as on the
  4G mono. It reads `(len − 4) ≤ 0x530004`, so the largest length it describes is `0x530008`. The entry uses
  `0x530000`, the statics start, as the 4G mono's uses `0x390000`.
- The second assertion's literal pool at `osos + 0x4C0` holds `0x04523510`, `0x10530000` and `0x146CC5CC`, so the
  statics run from `0x10530000` to `0x106CC5CC` (`0x19C5CC` bytes). The 4G mono's run `0x10390000 … 0x1052F014`
  (`0x19F014`).
- The scatter-load table entry at `osos + 0xF054` reads `[0x4FBA14, 0x10530004, 0xC2EC, 0xC1A84]`: copy `0xC2EC`
  bytes of initialised data from image offset `0x4FBA14` to `0x10530004`, then zero `0xC1A84` bytes. The 4G mono's
  entry at `osos + 0x203F4` is `[0x32DE04, 0x10390004, 0xD96C, 0xC8DC8]`. So, as on the 4G mono, a patch to
  initialised data edits `0x4FBA14 + (address − 0x10530004)` in the image.
- Literal-pool references, counted by decoding every ARM `ldr rX, [pc, #imm]` and Thumb `ldr rX, [pc, #imm]` in
  `osos` and reading the word each loads: **2,560** point into the Color's statics and **1** into the slack
  between `0x10523514` and `0x10530000`. That one is at `osos + 0x340BB0` and loads `0x1052A256`; the bytes around
  it are bitmap data, not code, so it is a decoding false positive. The same scan on the 4G mono finds 2,139 into
  statics and 0 in the slack; [osos-size-ceiling.md](osos-size-ceiling.md) counted 1,742 with a narrower scan.

On disk, a grown `osos` reaches `aupd` after 236 bytes, as on the 4G mono, so any real growth moves `aupd`. At the
ceiling `osos` data ends at `0x4600 + 0x530000 = 0x534600`.

### Where `aupd` goes when it moves

This is a choice, not a measurement, and it needs a player before it is trusted. Two candidates:

- **`0x534600`**, the end of `osos` at the ceiling. The whole 51,948 bytes become usable, and `aupd`'s extent runs
  to `0x6436D4`, 51,412 bytes (`0xC8D4`) past the stock binary's end at `0x636E00`. The draft entry uses this.
- **`0x534200`**, where Rockbox's current Color loader would put it. `ipodpatcher`'s `add_bootloader` moves `aupd`
  forward by the loader's length padded to 512 bytes plus 512. That rule gives `0x367800` for the 4G mono's
  loader (`0xC130` bytes), which is exactly where the development player has it (V), and `0x534200` for today's
  `bootloader-ipodcolor.ipod` (`0xC344` bytes, padded `0xC400`). A Color that had Rockbox installed with an older
  loader will have `aupd` somewhere else. This offset caps `osos` at `0x52FC00`, 1,024 bytes under the ceiling.

Either way `aupd` ends past the stock image, in bytes whose factory contents are unknown. On the 4G mono the
running firmware never wrote after `aupd` and ran with those bytes zeroed
([write-and-recovery-path.md](write-and-recovery-path.md)); nobody has checked that on a Color. The firmware
partition's size on a Color is also unmeasured. The installer refuses a build whose `aupd` would end past the
partition (`FormatError::Truncated`), so a wrong guess fails safe.

## USB identity in disk mode

Expected **`05ac:1204`** for both the Color and the Photo (R, needs a player):

- Rockbox's `firmware/export/config/ipodcolor.h` names the target "Apple iPod Color/Photo" with
  `USB_PRODUCT_ID 0x1204`; its `ipod4g.h` has `0x1203`, which matches what the 4G mono enumerated as on
  2026-12-03. That match is the main reason to trust `0x1204`.
- The Linux USB id list names `05ac:1204` "iPod [Photo]" and `05ac:1203` "iPod 4.Gen Grayscale 40G".
- The installer's `recognise::ipod_model` already maps `0x1204` to "iPod photo".

The image does not settle it. It holds no device descriptor with Apple's vendor id and an iPod product id. It does
hold a list of iPod product ids next to `0x05AC`: `0x1202`, `0x1203`, `0x1204`, `0x1205`, `0x1206`, `0x1207`,
`0x1209`, `0x120A` at `osos + 0xF1420`. The 4G mono has a shorter one, `0x1203`, `0x1202`, `0x1205`, `0x1206`, at
`osos + 0x158A0C`. Both lists hold several models, so they name iPods the firmware deals with, not the player's own
identity. Whether the U2 Color and a Photo enumerate the same way needs one of each.

## What differs from the 4G mono where the core cares

| | 4G mono | 4G Color and Photo | Source |
| --- | --- | --- | --- |
| SoC | PP5020 | PP5020 | R, Rockbox `CONFIG_CPU`; both images carry the same `PP5020AF` banner (V) |
| Screen | 160 x 128, 2 bits per pixel | 220 x 176, 16 bits per pixel, RGB565 byte-swapped | R, Rockbox `ipod4g.h`, `ipodcolor.h` |
| One full frame | 5,120 bytes | 77,440 bytes | arithmetic |
| RAM | 32 MiB | 32 MiB | R, Rockbox `tools/configure`, "memory=32 # always" for both |
| `osos` length | `0x356F14` | `0x523514`, 1.9 MB more | V |
| Statics | `0x10390000 … 0x1052F014` | `0x10530000 … 0x106CC5CC` | V |
| `osos` growth budget | 233,708 bytes | 51,948 bytes | V |
| Photos and album art | no | yes | V, strings below |

The Color's statics end 1.6 MiB higher, so the heap that starts after them is that much smaller out of the same
32 MiB, before counting the larger frame buffer. Where the heap begins and ends is ticket 0178's to measure.

### The photo database and album art on the disk

The firmware names these paths, all relative to the FAT32 volume (V, strings at `osos + 0x1C67E0 … 0x1C68C0`):

- `Photos\Photo Database`, then `Thumbs` and `F%d_%d.ithmb`: the photo database and its thumbnail files live in a
  `Photos` folder at the volume root, beside `iPod_Control`, not under it. That the folder sits at the root rather
  than being joined to another prefix at run time is how libgpod and iTunes lay it out (R); the string has no
  `iPod_Control` prefix.
- `iPod_Control` + `Artwork` + `ArtworkDB`: Apple's own album art database, in the folder where the 4G mono's
  album-art support reads iOpenPod's `F1060_*.ithmb`.
- A table of artwork format ids at `osos + 0xB2F14` reads 1009, 1021, 1019, 1015, 1017.
- Further strings: `Photo Import Database`, `Photo Library`, `Photo Volume`, `Large Artwork`, `Shuffle Photos`,
  and the tasks `PhotoCopyTask` and `ArtworkLoadTask`.

None of this is in the firmware area, so it does not touch the model entry. The installer writes under `RainbOS/`
and looks for orphans only under `iPod_Control/Music`, so it does not collide with `Photos/`. Two consequences for
other tickets: the Color already shows album art, so the 4G mono's covers feature does not carry over as is (0175);
and a backup of the music volume, if one is ever offered, has to decide about `Photos/`, which can be large.

## Installer verdict: no code change for this model's firmware

Read against the installer source at this session (V):

- `firmware-format`: the header magic, directory field, 40-byte entries, `IMAGE_BASE = 0x200`, the two-image
  `osos`-then-`aupd` rule and the byte sum all hold on the Color. `Layout` takes the model's two numbers.
- `injector`: knows nothing of models.
- `recognise::disk_layout`: takes the firmware partition from the entry. `ipodpatcher` treats MBR entry 0 with type
  `0x00` as the firmware partition on every PortalPlayer iPod including this one (V against its source, R for the
  disk), so `firmware_partition = 0` should hold.
- `recognise::firmware` and `checks::player`: judge by the directory version and the `aupd` extent hash, both from
  the entry.
- `checks::rockbox_loader`: looks for `Loading Rockbox` in `osos`. The current `bootloader-ipodcolor.ipod` holds
  that string in plain bytes (V).
- `stock::check`: takes the first `Firmware-*` ZIP member, so it finds `Firmware-11.4.2.1` and `Firmware-5.4.2.1`.
  The binary is under its 64 MiB cap.
- `assemble` keeps each entry's `id` and last word as the player has them. 3.1.1 rewrites those after a fresh
  image's first boot; whether 1.2.1 does too needs a player, and the code is right either way.

Checked by running the code: a temporary test in `installer-core/tests/`, deleted afterwards, loaded the draft
entry below and, against Apple's two restore images:

1. `stock::check` accepted both `.ipsw` files and returned the binary with `stock_sha256`; the 4G mono entry
   refused them.
2. `recognise::firmware` on the binary, padded to the 4G mono's partition size, reported stock `osos` and no
   Rockbox loader; the 4G mono entry refused it. `checks::player` accepted it.
3. `assemble` with `osos` grown by 236 bytes left `aupd` at `0x527C00`; one byte more moved it to `0x534600`.
4. `osos` at exactly `0x530000` bytes assembled with `aupd` at `0x534600 … 0x6436D4`, byte-identical to stock,
  and `checks::player` still accepted the result; one byte more was refused with `TooLong`.

What does need code, all outside this ticket:

- Choosing the entry. `Model::ipod_4g_mono()` is the only constructor, and 11 places outside tests call it
  (`app/src/commands.rs` 9 times, `rainbow-installer/src/main.rs`, `installer-core/src/platform/windows.rs`).
  Picking the entry from the USB product id is ticket 0182.
- A name. `recognise::ipod_model(0x1204)` says "iPod photo", which a U2 or "iPod with color display" owner may not
  recognise. Cosmetic; ticket 0186.

## Draft model entry

Each value is marked. `needs-a-player` values are the best evidence now and should be confirmed on hardware in
ticket 0193.

```toml
# The iPod 4th generation with a colour screen (the iPod photo and the iPod with color display, sold also as the
# U2 edition) on RetailOS 1.2.1. Facts measured from Apple's restore images; see rainbos-4g's
# docs/research/4g-color-firmware-layout.md.

name = "iPod photo and iPod with color display"           # naming choice
build = "RetailOS 1.2.1"                                   # measured-from-image: VisibleBuildID 0x01218000
format = "portalplayer-ata"                                # measured-from-image

# The directory version field of both images on 1.2.1.
directory_version = 0x6013                                 # measured-from-image

# SHA-256 of Apple's Firmware-11.4.2.1, the stock binary inside iPod_11.1.2.1.ipsw; Firmware-5.4.2.1 inside
# iPod_5.1.2.1.ipsw is the same bytes.
stock_sha256 = "98d3933b125e0fa911d79c21e28dad930c426fdccdd7f4006b398eb083395606"       # measured-from-image

# osos's data, and aupd's extent with its leading block.
stock_osos_sha256 = "9321189b846a7317f4f575075696056e9a18c79644886a00055a402259c6fadc"  # measured-from-image
stock_aupd_sha256 = "fd4c2abffa190f3c442dfec67aa411a865c2760b6a2dbbe9efbbe9fe17717729"  # measured-from-image

# The firmware area is this MBR entry of the player's disk.
firmware_partition = 0                                     # needs-a-player (ipodpatcher uses entry 0 on every PP iPod)

# Where aupd goes when osos no longer ends before it: where osos ends at its ceiling. aupd then ends at 0x6436d4,
# past the stock image; whether a factory Color keeps anything there, and the partition's size, are unmeasured.
moved_aupd_offset = 0x534600                               # needs-a-player

# osos runs at image offsets, and Apple's statically addressed data begins at 0x530000.
max_osos_len = 0x530000                                    # measured-from-image

# The USB identity in disk mode, from Rockbox's ipodcolor.h and the Linux USB id list.
[usb]
vendor = 0x05ac                                            # needs-a-player
product = 0x1204                                           # needs-a-player

# Apple still serves both restore images; each holds that same binary. Checked 2026-12-13.
[[stock_downloads]]
label = "iPod with color display"
url = "https://secure-appldnld.apple.com/iPod/SBML/osx/bundles/061-2694.20060912.ipDcD/iPod_11.1.2.1.ipsw"
sha256 = "d8d566b7038b59cbcb07b41875eb3fe2ddb2f53cc6bff18dd18584a39c706349"            # measured-from-image

[[stock_downloads]]
label = "iPod photo"
url = "https://secure-appldnld.apple.com/iPod/SBML/osx/bundles/061-2693.20060912.PdwCD/iPod_5.1.2.1.ipsw"
sha256 = "03643928fd4b5d180f92396382680c48e745826b8b170bf2e298bef2bbe26464"            # measured-from-image
```

The entry's fields are exactly the 4G mono entry's, so `Model` needs no new field.

## Needs a player (ticket 0193)

- USB product id of a Color and of a Photo in disk mode.
- MBR entry 0 is the firmware partition, type `0x00`, and its size; the 4G mono's is 80,262 sectors.
- What a factory player holds after `aupd` (`0x636CD4` onwards), and whether 1.2.1 writes there.
- Whether a stock boot with `aupd` at `0x534600` boots without asking to be plugged in.
- Whether 1.2.1 rewrites `aupd`'s `id` and both entries' last word after a fresh image's first boot, as 3.1.1 does.
- `SysInfo`: `visibleBuildID`, `buildID`, `BoardHwName`, and whether a Color and a Photo differ there.

## To re-run

```sh
cd ~/ipod-research/4g-color/work
python3 dir.py ~/ipod-research/4g-mono/stock/Firmware-4.3.1.1 ../stock/x-iPod_11.1.2.1/Firmware-11.4.2.1
./venv/bin/python armdis.py ../stock/x-iPod_11.1.2.1/Firmware-11.4.2.1 0x1ec 0x2a0
```
