# Research: the mini 2G's firmware, read from Apple's restore image

> **Findings only.** Measured from Apple's restore image with no player attached. Nothing in this file is a design
> decision. Installer decisions live in [architecture-installer.md](https://github.com/rainbos-ipod/rainbos-ipod-installer/blob/main/docs/architecture-installer.md).

Ticket: 0171 (map 0170). Session 2026-12-13, read-only.

Marks: **V** we checked it against the image, Apple's download, or the cited source code. **R** reported by another
project and not checked by us. **P** needs a player.

Inputs:

- `~/ipod-research/mini-2g/stock/iPod_7.1.4.1.ipsw`, 2,916,362 bytes, SHA-256
  `8811a6c77cd478c1051c1a3de0aef26b2f341abdd76ae040a046c49d6a949ae9`. A fresh download from Apple's link
  (`https://secure-appldnld.apple.com/iPod/SBML/osx/bundles/061-2690.20060912.PdMin/iPod_7.1.4.1.ipsw`) on
  2026-12-13 hashed the same (V).
- Extracted next to it, outside every repository: `Firmware-7.2.6.1` and `manifest.plist`.
- For comparison: the 4G mono's `~/ipod-research/4g-mono/stock/Firmware-4.3.1.1`.
- Rockbox `utils/ipodpatcher/ipodpatcher.c`, `firmware/export/config/ipodmini2g.h` and its neighbours, Rockbox's
  published bootloaders and rescue MBRs at `download.rockbox.org/bootloader/ipod/`, Linux
  `drivers/usb/storage/unusual_devs.h`, `usb.ids`, and libgpod's `itdb_device.c` and udev rules, all fetched
  2026-12-13.

## Answer

The mini 2G's firmware binary has the 4G mono's layout exactly: the same 16 KiB header, a `!ATA` directory at
`0x4200` with two images, `osos` at `0x4400` and `aupd` right after it, image data 512 bytes after each directory
offset, and a plain 32-bit byte sum that reproduces `osos`'s stored checksum. There is no `rsrc`. The directory
version is `0x700b`. Apple's statically addressed data starts at the same address as on the 4G, `0x390000`, so
`osos` can grow by 332,736 bytes, about 99 KB more than on the 4G because the mini's `osos` is shorter.

`firmware-format` and the injector serve this model unchanged. Running the installer's own `stock::check`,
`recognise::firmware`, `checks::player` and `firmware_format::assemble` against this image with the draft entry
below accepts it, rebuilds it byte for byte, and moves `aupd` when `osos` outgrows its 448 bytes of slack (V). What
the image cannot settle, and a player must: that Apple's restore writes this binary at the start of MBR entry 0,
that the partition holds no further images such as `hibe`, where the device-owned region after the images begins,
and the USB identity.

## The binary

`Firmware-7.2.6.1`, 4,508,672 bytes (`0x44CC00`), SHA-256
`752118f56366d8993cf5920629763f07b82564456cb91881f0b7ae9a219babcd` (V). Inside an IPSW named `7.1.4.1`, the
member is `Firmware-7.2.6.1`. Pixo Plus's container table calls it `Firmware-7.1.4.1`, though its own text later
says `7.2.6.1` (R, and the table is wrong). The installer's restore-image reader takes any root member whose
name starts with `Firmware-`, and accepts this one (V).

`manifest.plist`: `BuildID` 39,944,192 (`0x02618000`, read as 2.6.1), `VisibleBuildID` 21,069,824
(`0x01418000`, read as 1.4.1), `FamilyID` 3, `UpdaterFamilyID` 7, `DefaultColor` `PFW`, `DisplayInAbout` false
(V). Ticket 0028 assumed FamilyID 6; the manifest says 3.

### Header

Bytes `0x0000` to `0x420F` are identical to the 4G mono's `Firmware-4.3.1.1` (V): the `{{~~` STOP banner and
Apple's 2001 copyright at `0x000`, `]ih[` at `0x100`, directory field `0x4000` at `0x104`, `0x010c` at `0x108`,
format version 3 at `0x10A`. The first difference is at `0x4210`, inside `osos`'s directory entry.

### Directory

At `0x4200`, the directory field plus one 512-byte block, as `firmware-format` computes it (V). Twelve 40-byte slots:

| Slot | Kind | id | dev offset | data | length | addr | entry | checksum | byte sum | version | last word |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 0 | `osos` | 0 | `0x4400` | `0x4600 .. 0x343240` | `0x33EC40` (3,402,816) | `0x10000000` | 0 | `0x11D5A3F5` | `0x11D5A3F5`, matches | `0x700B` | `0x048D0040` |
| 1 | `aupd` | 0 | `0x343400` | `0x343600 .. 0x44CA48` | `0x109448` (1,086,536) | `0x10000000` | 0 | `0x0C13D674` | `0x0843617B`, does not match | `0x700B` | `0x048D0040` |

Slots 2 to 9 hold zeros with a last word of `0xFFFFFFFF`, and slots 10 and 11 hold zeros, as on the 4G (V). There
is no `rsrc`, `hibe` or `osbk` in the binary (V).

Compared with the 4G mono (V):

- `aupd` has the same length, `0x109448`, and a different checksum and content. Its stored checksum is not a byte
  sum of its stored bytes on either model. Pixo Plus reports that `aupd` is RC4-encrypted and that its stored
  checksum is the byte sum of the decrypted bytes (R).
- The version field is `0x700B` against the 4G's `0x500B`. Rockbox's `ipodpatcher` names the model from
  `osos`'s version shifted right by 8: `0x70` is "2nd Generation Mini", `0x50` is "4th Generation", and `0x40`
  is "1st Generation Mini" (V, source). So the directory version tells a mini 2G from a mini 1G.
- `addr`, `entry`, `id` and the last word hold the same values as on the stock 4G. On the 4G, 3.1.1 rewrites `id`
  and the last word after the first boot of a fresh image; whether 1.4.1 does the same is P, and the installer
  already keeps the player's values either way.

### Around the images

- `osos`'s leading block at `0x4400` is 8 zero bytes and 504 bytes of high-entropy data, different from the 4G's
  (V). `firmware_format::assemble` copies it from the template, so it needs nothing model-specific.
- The last four bytes inside `osos`'s length, at `osos+0x33EC3C`, are `55 AA 55 AA` (V). On the 4G the marker is
  also the last four bytes inside the length, at `osos+0x356F10` (V). Pixo Plus links its code at `0x33EC3C`, over
  the marker (R).
- `osos+0xE0` holds `[0x100, 0xEC, 0x33EC40]`: Apple's second record of `osos`'s length (V).
- 448 bytes (`0x1C0`) of slack lie between `osos`'s end at `0x343240` and `aupd`'s leading block at `0x343400`
  (V). They are zero apart from the word `0x0033EE08` at `0x3433FC`, which is the `osos`-relative address of
  `0x343408`, eight bytes into `aupd`'s leading block (V). The 4G has the same arrangement: `0x00357008` at
  `0x35B5FC` points at `0x35B608` (V). On the 4G, both Rockbox's loader and the installer's grown `osos` overwrite
  that word and the player boots.
- The 440 bytes after `aupd`'s data, `0x44CA48 .. 0x44CC00`, are non-zero and end the file, as on the 4G (V).

Two leads for the 4G notes, not changed here: `retailos-build-identity.md` reads `0xEC` at `osos+0xE4` as Apple's
pad-to-4-KiB count, but the mini holds the same `0xEC` with a different gap, so it is a constant. And it places the
`55 AA 55 AA` marker outside the checksummed length, where the bytes show it as the last four bytes inside.

## Pixo Plus's compact container and the firmware partition

Pixo Plus's `compact_ata` is Apple's `Firmware-7.2.6.1` as it comes out of the IPSW (R, and our bytes match its
stock `osos` hash `346504…bb8f34d`, V). Its "directory at `0x4000`" is the header's directory field; Pixo's own
code reads the directory at `0x4200` (`dir_base`), as `firmware-format` does (V, `scripts/apply_patch.py`). Its
"`osos` at file offset `0x4600`" is the data start, `0x4400 + 0x200` (V).

The installer reads and writes the firmware partition, MBR entry 0 of the player's disk. On the 4G mono the
development player's partition held the stock binary's bytes at the same offsets, from partition offset 0, followed
by a device-owned region (V on the 4G). Nothing in the image says Apple's restore does the same on a mini; every
tool that handles minis assumes it, and Pixo Plus's patched IPSWs restored by iTunes boot (R). So, for the mini, the
binary is the first 4,508,672 bytes of a longer partition (P to confirm), and the rest of the partition is
unknown (P).

Partition tables Rockbox publishes as rescue images (R as to what Apple's restore writes, V as to the bytes):

| Table | Entry 0 | Start LBA | Sectors | Bytes | Entry 1 |
|---|---|---|---|---|---|
| `mbr-mini2g-4gb.bin` | type `0x00` | 63 | 80,262 | 41,094,144 | FAT32 `0x0b` at 80,325 |
| `mbr-mini2g-6gb.bin` | type `0x00` | 62 | 70,618 | 36,156,416 | FAT32 `0x0b` at 70,680 |
| `mbr-4g-20gb.bin`, `mbr-4g-40gb.bin` | type `0x00` | 63 | 80,262 | 41,094,144 | FAT32 `0x0b` at 80,325 |

The 4 GB table matches the 4G mono development player's and Pixo Plus's "WinPod" size of 41,094,144 bytes. The 6 GB
table starts one sector earlier and is 4,937,728 bytes shorter. The installer reads the start and size from the
table, so both work, but a backup's size depends on capacity.

Pixo Plus also handles a "WinPod" directory holding a `hibe` entry it drops and an `osbk` entry it moves (R). Its
tests build those entries synthetically; nothing in the repository shows a real mini partition carrying them.
Rockbox's `ipodpatcher` knows five kinds: `osos`, `rsrc`, `aupd`, `hibe` and `osbk` (V, source), and creates
`osbk` only on the nano 2G (V). If a real mini's directory holds anything other than `osos` then `aupd`,
`firmware_format::images` refuses it as an unexpected layout, which is safe. Whether any mini does is P.

Mac-formatted minis carry a 32 MiB `Apple_MDFW` partition (R, Pixo Plus). They are 0189's.

## Stock hashes for a model entry

Computed as the 4G entry's are, and confirmed by running `stock::check` and `recognise::firmware` (V):

| What | SHA-256 |
|---|---|
| The binary, `Firmware-7.2.6.1` | `752118f56366d8993cf5920629763f07b82564456cb91881f0b7ae9a219babcd` |
| `osos` data, `0x4600 .. 0x343240` | `346504450c5201a632cafa38312093fc04b402b4ca37c79d7ca4a4167bb8f34d` (also Pixo Plus's stock hash) |
| `aupd` extent, leading block included, `0x343400 .. 0x44CA48` | `2d1428b7b0d887263a42d5bb731ce4752272219cd1d005458a9188350a114631` |
| `aupd` data only, for reference | `62fab4bdca7c6645212f11d13152f8350c338c230bf2367ec807da98496437e9` (also Pixo Plus's) |
| The restore image | `8811a6c77cd478c1051c1a3de0aef26b2f341abdd76ae040a046c49d6a949ae9` |

The research repo's mini 2G spec gives SHA-256 `56becf10…486e00f4` and 4,506,624 bytes: that is the binary minus its
first 2 KiB (V). Its offsets are file offsets minus `0x800`, so an `osos` offset is the repo's offset minus `0x3E00`
(V on `WatchdogTask`, `MP3ExampleTask` and `ATAWorkLoopTask`).

## How far `osos` can grow

The same mechanism as the 4G mono, with the same address (V, decoded with Capstone):

- At `osos+0x268 .. 0x284` the reset path loads `0x0433EC3C` (stock length minus 4, tagged) and `0x10390004`,
  strips 7 tag bits from each, compares them and branches if greater. Both operands are literals, so as on the 4G
  this is a build-time assertion and no runtime length test.
- At `osos+0x4AC` and `0x4B0` the literals `0x10390000` and `0x1452E670` bound the statics region, `0x390000 ..
  0x52E670`. Pixo Plus's `.bss` starts at `0x1452E670` (R, agrees).
- The scatter-load table at `osos+0x20774` copies `0xD920` bytes from image offset `0x3158B0` to `0x10390004` and
  zero-fills `0xC8470` bytes from `0x1039D924`. The 4G's table at `osos+0x203F4` has the same shape. Patches to
  initialised data on the mini edit the load image at `0x3158B0 + (address − 0x10390004)`.
- No PC-relative `LDR` literal points into the gap between `osos`'s end and `0x10390000` on either image; 2,031
  point at or above `0x10390000` on the mini and 2,084 on the 4G (this method counts only `LDR` literals, so it
  gives a different total from the 4G note's 1,742).

Budget over stock: `0x390000 − 0x33EC40 = 0x513C0`, **332,736 bytes**, which is Pixo Plus's figure too (R, agrees).
The 4G's is 233,708 bytes to the same limit.

On disk, as on the 4G, the budget only opens once `aupd` moves:

| `aupd` at | Longest `osos` | Over stock | Source |
|---|---|---|---|
| `0x343400`, Apple's | `0x33EE00` | 448 bytes | V |
| `0x34F600`, where Rockbox's loader puts it | `0x34B000` | 50,112 bytes | computed from `ipodpatcher` and the released loader (V), booting R |
| `0x36FC00`, where Pixo Plus puts it | `0x36B600` | 182,720 bytes | R, Pixo Plus restores this through iTunes |
| `0x394800` or later | `0x390000` | 332,736 bytes | `aupd` would end at `0x49DE48`; whether that range is free is P |

`ipodpatcher` places its loader at `osos`'s length rounded up to a sector and moves every later image forward by
the loader's padded length (V, source). Rockbox's current `bootloader-ipodmini2g.ipod` is 49,420 bytes, 49,412
after its 8-byte header, which pads to `0xC200`, so `aupd` lands at `0x343400 + 0xC200 = 0x34F600` (V). The 4G's
loader pads to the same `0xC200`, which is how the 4G player's `aupd` came to sit at `0x367800`. The loader file
carries `Loading Rockbox`, so the installer's Rockbox check finds it on a mini (V).

Pixo Plus already appends 182,016 bytes: `osos` grows to `0x36B340`, of which 80,724 bytes are code, 7,424 bytes
read-only data and 93,868 bytes a rebuilt resource tail, and it moves `aupd` by `0x2C800` to `0x36FC00`, leaving
150,720 bytes below the ceiling (R; the arithmetic checks, V).

## The chip: PP5022

The image can't settle this, and the evidence outside it points to PP5022.

- The image names both. `osos+0x40` carries the PortalPlayer SDK banner `PP5020AF-05.00-PP07-05.00-PP07-05.00-DT`,
  `2003.10.30`, and `osos+0x164288` holds `PP5020A ` next to `PP5022A ` (V). The 4G mono's image has the same
  banner and the same pair, at `osos+0x16FE88` (V; the 4G notes give `0x170488`), and the 4G is a PP5020. So the
  banner identifies the SDK, and one firmware carries names for both revisions.
- Rockbox's `ipodmini2g.h` sets `CONFIG_CPU PP5022`; `ipodmini1g.h` and `ipod4g.h` set `PP5020` (V, source). Rockbox
  runs its own code on these players, so its target configs reflect the silicon.
- Pixo Plus, tested on hardware, says PP5022 (R).
- The research repo's spec table says PP5020 with no derivation (R). That matches the banner, which is the likely
  source.

The installer does not depend on the chip. It matters to 0176's address map. A player settles it: the package
marking, or Rockbox's debug screen.

## The USB identity in disk mode: `05ac:1205`

- Rockbox's `ipodmini2g.h` and `ipodmini1g.h` both set `USB_VENDOR_ID 0x05ac`, `USB_PRODUCT_ID 0x1205` (V, source).
  Its `ipod4g.h` sets `0x1203`, which matches what the 4G mono development player reported, so Rockbox's values track
  Apple's.
- Linux's `unusual_devs.h` lists `0x05ac:0x1205` as Apple iPod (V, source), and `usb.ids` names `1205` "iPod Mini
  1.Gen/2.Gen" (V).
- libgpod has no product-id table for disk-mode iPods. Its udev rule matches vendor `05ac` and model `iPod`, then
  reads `SysInfo`, and its model table keys on the model number: `M9800` to `M9807` for the mini 2G, `M9160` and
  `M9434` to `M9437` for the mini 1G (V, source).

So the installer's guess `0x05ac:0x1205` stands (R from three sources, P to record). The mini 1G shares it, so USB
cannot tell the two minis apart. The directory version can (`0x700B` here, `0x40xx` on a mini 1G per
`ipodpatcher`), and so can `SysInfo`'s `ModelNumStr`.

## What the installer needs for this model

`firmware-format` and the injector need no changes. Checked by building a scratch crate outside the repository
against the installer's own crates with the draft entry below (V):

- `stock::check` accepts `iPod_7.1.4.1.ipsw` and returns `Firmware-7.2.6.1`.
- `firmware_format::parse` finds the directory at `0x4200` and two entries, and the byte sum reproduces `osos`'s.
- On a 41,094,144-byte area holding the binary at offset 0, `recognise::firmware` reports Apple's `osos` with no
  Rockbox, and `checks::player` accepts it.
- `assemble` with stock `osos` returns the area unchanged; with 448 more bytes it leaves `aupd` at `0x343400`; with
  449 more it moves `aupd` byte for byte to `0x34F600`, and the result is still recognised; one byte past `0x34B000`
  is refused with `DoesNotFit`.
- With `aupd` at `0x36FC00`, Pixo Plus's `osos` length fits, and a ceiling-length `osos` with `aupd` at `0x394800`
  ends at `0x49DE48`, inside both partition sizes.

Points for 0182 and 0184, outside these two crates:

- A mini 1G enumerates with the same product id, so it passes the USB check and then fails `recognise::firmware`
  on directory version, which reports `EarlierBuild`. The person would be told to update a player that is in fact
  another model.
- `ipod_model(0x1205)` already names it "iPod mini".
- The firmware partition is 80,262 sectors on a 4 GB mini and 70,618 on a 6 GB one (R), so backups differ in size.
- The synthetic test areas use version `0x500B`; they need nothing for the mini.

## Draft model entry

Each value is marked **measured from the image**, **from source** (computed from another project's code or files
and not yet seen on a player), or **needs a player**.

```toml
# The iPod mini 2nd generation on Apple's 1.4.1. Facts measured from Apple's iPod_7.1.4.1.ipsw; see rainbos-4g's
# docs/research/mini-2g-firmware-layout.md. No player has been read yet.

name = "iPod mini 2nd generation"
# VisibleBuildID 0x01418000 in the restore image's manifest. Measured from the image.
build = "RetailOS 1.4.1"
# Measured from the image.
format = "portalplayer-ata"

# The directory version of both images. Measured from the image.
directory_version = 0x700b

# SHA-256 of Apple's Firmware-7.2.6.1, the binary inside iPod_7.1.4.1.ipsw. Measured from the image.
stock_sha256 = "752118f56366d8993cf5920629763f07b82564456cb91881f0b7ae9a219babcd"

# osos's data and aupd's extent, leading block included. Measured from the image.
stock_osos_sha256 = "346504450c5201a632cafa38312093fc04b402b4ca37c79d7ca4a4167bb8f34d"
stock_aupd_sha256 = "2d1428b7b0d887263a42d5bb731ce4752272219cd1d005458a9188350a114631"

# MBR entry 0, per Rockbox's mini 2G rescue tables for 4 GB and 6 GB. From source; needs a player.
firmware_partition = 0

# Where Rockbox's ipodpatcher puts aupd with the current mini 2G loader, 0x343400 + 0xC200. From source. Whether a
# factory mini keeps anything there, and whether it boots, needs a player.
moved_aupd_offset = 0x34f600

# osos runs at image offsets, and Apple's statically addressed data begins at 0x390000. Measured from the image.
max_osos_len = 0x390000

# The USB identity in disk mode, per Rockbox, Linux and usb.ids. The mini 1G shares it. Needs a player.
[usb]
vendor = 0x05ac
product = 0x1205

# Apple still serves it. URL and SHA-256 checked by download on 2026-12-13.
[[stock_downloads]]
label = "iPod mini 2nd generation"
url = "https://secure-appldnld.apple.com/iPod/SBML/osx/bundles/061-2690.20060912.PdMin/iPod_7.1.4.1.ipsw"
sha256 = "8811a6c77cd478c1051c1a3de0aef26b2f341abdd76ae040a046c49d6a949ae9"
```

`moved_aupd_offset` follows the 4G entry's rule, Rockbox's position, and gives the same room as on the 4G, about
49 KiB. Pixo Plus's `0x36FC00` gives 182,720 bytes and has booted through iTunes restores (R). Which the mini uses
depends on how large the core is there (0176), and either value needs a player to confirm the bytes it overwrites
are not in use.

## What a player has to settle

1. Sector 0 and the whole firmware partition, read twice: that MBR entry 0 holds the binary from offset 0, that the
   directory holds only `osos` and `aupd`, and what follows the images.
2. The USB identity and `SysInfo` (`ModelNumStr`, `buildID`, `visibleBuildID`).
3. Whether 1.4.1 rewrites `id` and the last word of each entry after the first boot, as 3.1.1 does.
4. Whether `aupd` at `0x34F600` boots, and whether the firmware writes anything after `aupd`.
5. The chip marking, for 0176.
