# Research: the 3G's firmware, read from Apple's restore image

> **Findings only.** Measured read-only from Apple's restore image on 2026-12-13, with no player attached. Nothing
> in this file is a design decision. The 3G's address map is ticket 0179 and its installer work is ticket 0187.

Ticket: 0174 (map 0170). Image: `~/ipod-research/3g/stock/Firmware-2.2.3`, outside every repository. Tools:
Python byte parsing, capstone 5.0.7 for ARMv4 disassembly, and Rockbox's `utils/ipodpatcher/ipodpatcher.c`,
`firmware/export/config/ipod3g.h`, `firmware/export/pp5002.h` and `firmware/target/arm/ipod/button-1g-3g.c` from
Rockbox's master branch, read and not copied.

Confidence: **V** means checked against the image or the installer's code, **I** means inferred from disassembly
or layout, **R** means reported by Rockbox or another source and not checked here.

## Coordinates

A firmware area offset is a byte offset into `Firmware-2.2.3`, which is laid out as the firmware partition is
(I, from ipodpatcher's offsets matching the file). On the 3G an image offset is also the address the code runs at:
`osos` is linked at 0 and the reset code maps logical 0 to SDRAM at `0x28000000` (see
[Memory map](#memory-map)). So `osos` image offset `0x33500` is file offset `0x37900` and runtime address
`0x33500`. On the 4G mono the image offset is the file offset less `0x4600` and the runtime address is
`0x10000000` plus the image offset, which the installer's `patch.rs` assumes.

## Answer

1. **Layout.** The 3G's firmware area has the 4G mono's header and directory byte for byte, apart from the
   header's format version at `0x10a`: **2** on the 3G, 3 on the 4G. The directory is at `0x4200` and holds two
   40-byte `!ATA` entries, `osos` then `aupd`, with byte-sum checksums. The difference that matters: in format 2
   an image's data starts **at** its directory offset, while in format 3 it starts 512 bytes after it, behind a
   leading block. Rockbox's ipodpatcher encodes the same rule (V). The image also holds a second copy of the
   directory at `0x4000` whose offsets are `0x7e00` larger.
2. **Hashes and download.** Apple serves the restore image as `iPod_2.2.3.ipsw`, not `iPod_2.2.2.3.ipsw`, from
   `https://secure-appldnld.apple.com/iPod/SBML/osx/bundles/061-2687.20060912.IPwdC/iPod_2.2.3.ipsw`
   (2,018,057 bytes, SHA-256 `bec081f2…6e92`). The binary inside is `Firmware-2.2.3`, 4,563,968 bytes, SHA-256
   `73817276…63c3`. The research repo's `d4a95ed3…` is the same binary less its first 2 KiB, as it was for the
   4G mono. All hashes are in [The stock hashes](#the-stock-hashes).
3. **Growth limit.** `osos` can grow to **`0x360000` bytes, 105,624 bytes (103 KiB) over stock**, where Apple's
   statically addressed memory begins. Its disk slack before `aupd` is 152 bytes, so growth beyond that means
   moving `aupd`, as on the 4G mono.
4. **Connection.** The 3G does both. Its software carries a USB 2.0 high-speed mass-storage interface, run by an
   8051 USB controller program inside both images, and a FireWire stack. Both `osos` and `aupd` set the USB
   identity to **`05ac:1201`** in code. The installer finds players only through USB, so a 3G would be installed
   over a dock-connector USB cable.
5. **What 2.3 lacks.** Little in structure: the 3G runs the same resource, menu, list and settings machinery as
   3.1.1, with the same resource types and the same Preferences file, 4 bytes shorter. It has no Podcasts menu and
   no audiobook speed. Every address differs, and the click wheel driver the core's safe boot reads does not exist.
6. **Buttons and wheel.** Five separate buttons on their own interrupt lines and a touch wheel that reports
   motion only, 96 steps a turn, with no absolute position and no press. The 3G's reset combination is Menu and
   Play, the combination RainbOS 4G uses for safe boot.
7. **Verdict.** `firmware-format` can serve the 3G with one change, an image base chosen by the header's format
   version (0 for format 2, `0x200` for format 3). It cannot read the 3G as it stands: its `parse` refuses the
   stock binary as truncated. The injector serves the 3G unchanged.

## The restore image

| Fact | Value | Confidence |
| --- | --- | --- |
| Apple's URL | `https://secure-appldnld.apple.com/iPod/SBML/osx/bundles/061-2687.20060912.IPwdC/iPod_2.2.3.ipsw`, HTTP 200 on 2026-12-13 | V |
| The name the ticket uses | `.../iPod_2.2.2.3.ipsw` in the same folder returns HTTP 403 | V |
| Size | 2,018,057 bytes | V |
| SHA-1 | `4bb667273e0a91b89cc1ded3b9b06b77fb08ad6c`, matching The Apple Wiki's `Firmware/iPod` table | V |
| SHA-256 | `bec081f2bacd4099dcfc533048a6844c8fafb50197c60d9d7ef95075cf2c6e92` | V |
| Contents | `Firmware-2.2.3` (4,563,968 bytes) and `manifest.plist` (665 bytes) | V |
| Manifest | `FamilyID` 2, `UpdaterFamilyID` 2, `BuildID` and `VisibleBuildID` 36,732,928 (`0x02308000`) | V |

The Apple Wiki lists this file under "iPod with dock connector (3rd generation)" as the only restore image for the
3G, for version 2.3. The 4G mono's `BuildID` for 3.1.1 is `0x03118000`, so `0x02308000` reads as 2.3 (I). The
"2.2.3" in the file name is family 2, version 2.3, as `4.3.1.1` is family 4, version 3.1.1. Whether About shows
"2.3" needs a player.

The file is in `~/ipod-research/3g/stock/` as `iPod_2.2.3.ipsw`, with a symbolic link `iPod_2.2.2.3.ipsw` to it
for anyone following the research repo's name, and `Firmware-2.2.3` and `manifest.plist` extracted beside it.

## Header and directory

The first 512 bytes equal the 4G mono's `Firmware-4.3.1.1` everywhere but byte `0x10a` (V):

| Offset | Field | 3G | 4G mono |
| --- | --- | --- | --- |
| `0x000` | Apple's stop-sign banner and copyright | same bytes | same bytes |
| `0x100` | magic | `]ih[` | `]ih[` |
| `0x104` | directory field | `0x4000` | `0x4000` |
| `0x108` | unknown half-word | `0x010c` | `0x010c` |
| `0x10a` | format version | **2** | 3 |

The directory sits one 512-byte block after the field, at `0x4200`, in both (V). Each entry is ten little-endian
words: `!ATA`, the image name stored as a little-endian word (`soso`, `dpua`), `id`, `devOffset`, `len`, `addr`,
`entryOffset`, `checksum`, `vers`, `loadAddr`. The 3G's two entries (V):

| Field | `osos` | `aupd` | 4G mono `osos` | 4G mono `aupd` |
| --- | --- | --- | --- | --- |
| `id` | 0 | 0 | 0 | 0 |
| `devOffset` | `0x4400` | `0x34a800` | `0x4400` | `0x35b600` |
| data starts at | **`0x4400`** | **`0x34a800`** | `0x4600` | `0x35b800` |
| `len` | `0x346368` (3,433,320) | `0x10fbf8` (1,113,080) | `0x356f14` (3,501,844) | `0x109448` (1,086,536) |
| data ends at | `0x34a768` | `0x45a3f8` | `0x35b514` | `0x464c48` |
| `addr` | `0x28000000` | `0x28000000` | `0x10000000` | `0x10000000` |
| `entryOffset` | 0 | 0 | 0 | 0 |
| `checksum` | `0x120e8d14` | `0x0c6c068e` | | |
| `vers` | `0x0210` | `0x0210` | `0x500b` | `0x500b` |
| `loadAddr` | `0x048d0040` | `0x048d0040` | `0x048d0040` | `0x048d0040` |

The checksum is the 32-bit wrapping sum of the image's bytes, as on the 4G: summing `len` bytes from
`devOffset` reproduces both checksums exactly, and summing from `devOffset + 0x200` or `devOffset - 0x200`
does not (V). The rest of the directory sector holds empty slots whose last word is `0xffffffff`, as on the 4G
(V). The file ends at `0x45a400`, 8 bytes after `aupd`'s data.

### The second directory at 0x4000

`0x4000` to `0x4050` holds a second pair of entries, identical to the real ones except that each `devOffset` is
`0x7e00` larger: `osos` at `0xc200` and `aupd` at `0x352600` (V). The bytes from `0x4050` to `0x4200` equal those
from `0x4250` to `0x4400` (V). The 4G mono's file is all zeros at `0x4000`. `0x7e00` is 63 sectors, the start of
the firmware partition on the 4G mono player (`spike-4g-mono-device.md`), so this copy appears to address the
images from the start of the disk rather than the partition (I). At `0xc200` the file holds `osos` code from its
middle, so a loader reading this copy as partition offsets would not boot stock (V for the bytes).

ipodpatcher reads and rewrites only the copy at `0x4200` (V), and Rockbox reports its 3G install working (R), so
the boot loader reads `0x4200` (I). `firmware_format::parse` also reads `0x4200` (V), and `assemble` keeps every
byte outside the images and the real directory as the player has it, so it leaves the `0x4000` copy as it is.
Whether a player's partition holds this copy, and whether anything reads it, is for the first read of a real 3G.

### What ipodpatcher does for the 3G

From `read_directory`, `getmodel` and `write_firmware` (V for the source, R for its behaviour on a player):

- Reads the directory at the header's field plus `0x200`, and accepts format versions 2 and 3.
- **Format 2 with more than one image sets `fwoffset` to the partition start; format 3 sets it to the partition
  start plus one sector.** Every image read or write goes to `fwoffset + devOffset`. That is the image-base rule
  above: 0 for the 3G, 512 for the 4G.
- Takes the model from `vers >> 8` of `osos`: 2 is "3rd Generation" (`ip3g`, model number 7), `0x50` the 4G.
  `0x0210 >> 8` is 2 (V). A comment says the 3G image has no version and supplies 3 when `vers` is 0; this image
  has one.
- Recomputes `osos`'s checksum as the byte sum after writing it, sets `len`, and clears `entryOffset`; adding a
  boot loader sets `entryOffset` and moves later images when they overlap.
- Works in the sector size it reads from the disk; the 4G mono's is 512 bytes, and a 3G's is expected to be too
  (R).

## Memory map

| Range | What | Confidence |
| --- | --- | --- |
| `0x00000000` | `osos` runs here: the reset code at `osos+0x188`..`0x1f0` copies a stub to fast RAM that stores `0x3b00` to `0xf000f008` and `0x28003f84` to `0xf000f00c`, then jumps to the literal `0x23c`; Rockbox names these registers `MMAP1_LOGICAL` and `MMAP1_PHYSICAL` | V for the code, R for the names |
| `0x28000000` | SDRAM, the directory's `addr` for both images and Rockbox's `DRAM_START` for the PP5002 | V, R |
| `0x00000000`..`0x346368` | `osos` code and read-only data | V |
| `0x00346368`..`0x360000` | unused address space | V, see below |
| `0x00360000`..`0x0036fc00` | reserved by Apple's layout; named by six overlay records at `osos+0x24d90`..`0x24ea4` and by the sizing routine at `osos+0x33500` | I |
| `0x0036fc00`..`0x00449dc8` | initialised data, `0xb448` bytes copied from image offset `0x313da0`, then `0xced80` bytes zeroed | V |
| `0x00449dd8`..`0x0053c304` | two more zero-filled regions, `0x18` and `0xf2490` bytes after `0x74` copied | V |
| `0x40000000`..`0x40017b08` | fast RAM (IRAM): code and data copied from `osos` at start-up | V for the copies, R that the PP5002 has 96 KiB |

The start-up table is at `osos+0x24bd8`, referenced from `osos+0x24324`, in the same five-word records the 4G's
table at `osos+0x203b8` uses: load address (top byte sometimes `0x04`), run address, bytes to copy, bytes to
zero, run address plus copy length (V). Its records are:

| Load | Run | Copy | Zero |
| --- | --- | --- | --- |
| `0x31f260` | `0x40000000` | `0x58` | 0 |
| `0x34535c` | `0x400179e0` | `0x128` | 0 |
| `0x31f2b8` | `0x40000058` | `0x136c` | `0x6dc` |
| `0x313da0` | `0x36fc00` | `0xb448` | `0xced80` |
| `0x31f1e8` | `0x449dd8` | 0 | `0x18` |
| `0x31f1e8` | `0x449e00` | `0x74` | `0xf2490` |
| `0x344320` | `0x4001764c` | `0xb4` | `0x98` |

All load addresses are fixed literals inside the image, so code appended after `osos`'s end leaves them alone (V).
A patch to initialised data edits image offset `0x313da0 + (address - 0x36fc00)`.

## The growth limit for osos

**`max_osos_len = 0x360000`.** The same three checks the 4G mono's ceiling rests on (`osos-size-ceiling.md`):

- **Where statics begin.** Of the image's 9,378 literals that ARM `ldr rN, [pc, #imm]` instructions load, none
  points into `[0x346368, 0x360000)`, and 2,312 point into `[0x360000, 0x53c304)`, the lowest being `0x360000`
  itself (V). The highest literal below `osos`'s end is `0x31f1e8`.
- **The length is read from a literal, not the directory.** The routine at `osos+0x33500` loads `0x04346364`,
  the stock length less 4 with a `0x04` tag, and halves `0x400000` against it to size a region, then stores
  `0x0453c304 - 0x360000` as the statics' size (V for the instructions, I for their purpose). No instruction
  compares the directory's `len` to anything. The 4G's matching literal at `osos+0x2e8` is `0x04356f10`.
- **What starts at `0x360000`.** Initialised data starts at `0x36fc00`. The `0xfc00` bytes before it are named
  only by overlay records with zero copy length and by the sizing routine. Code placed there might work, but
  nothing measured says the area is free at run time, so the limit is `0x360000` until an emulator or a player
  shows otherwise. If it is free, the budget rises to `0x36fc00`, 170,136 bytes over stock.

Budget over stock: `0x360000 - 0x346368 = 0x19c98`, **105,624 bytes**, against the 4G mono's 233,716. The
RainbOS 4G core is about 20 KiB.

### Disk slack and moving aupd

`osos`'s data ends at `0x34a768` and `aupd` starts at `0x34a800`: **152 bytes** of slack (V). Format 2 gives
`aupd` no leading block, so its data begins at its `devOffset` and moves whole with it.

An `osos` at the ceiling ends at `0x4400 + 0x360000 = 0x364400`, so `aupd` would move to `0x364400` and end at
`0x473ff8`. Whether the 3G's firmware partition reaches that far, and whether its bytes after `0x45a400` belong to
the device as the 4G mono's tail after `0x470e48` does, needs a player's partition table and a dump. The 4G mono's
partition is 41,094,144 bytes (`spike-4g-mono-device.md`); if the 3G's is similar, `0x474000` is well inside it (I).

## The stock hashes

| What | Range | SHA-256 | Confidence |
| --- | --- | --- | --- |
| Restore image `iPod_2.2.3.ipsw` | whole file | `bec081f2bacd4099dcfc533048a6844c8fafb50197c60d9d7ef95075cf2c6e92` | V |
| `Firmware-2.2.3` | whole file | `73817276159e53cbe3d988a76843c663706a621a19cccc6af4eb957d735f63c3` | V |
| The research repo's binary | `Firmware-2.2.3[0x800:]`, 4,561,920 bytes | `d4a95ed35add9f001058ca66ce515e535833cfb2e9de2c6c9377ba9ef56ea0ce` | V |
| `osos` data | `0x4400`..`0x34a768` | `b44e91c02ecb604e57bf1d57edbb8ed9e4508db21fbebe2ff49b0f6abe465c97` | V |
| `aupd` data, which is its whole extent in format 2 | `0x34a800`..`0x45a3f8` | `5af69012e4cd0e53d5a06485c2540d30d5fedf4c6f755fc655fc6f4708214a4b` | V |

The research repo's offsets for the 3G are therefore `+0x800` from file offsets, as its 4G mono offsets are.

## How the 3G connects

**Both USB 2.0 and FireWire, through the dock connector.**

USB (V unless marked):

- Both images carry a program for an 8051 USB controller: in `osos` at file `0x151f0c` and in `aupd` at
  `0x44f668`. Each starts with a `0xc2` boot record and touches registers at `0xe6xx`, which is the Cypress EZ-USB
  FX2's register space (I for the part). `aupd` holds a third copy at `0x4202fc` whose strings are "Cypress", a
  stock program it may fall back to (I).
- Its device descriptor at file `0x15201c` reads `bcdUSB 0x0200`, Cypress's vendor `0x04b4` and product `0x4611`.
  Its two configurations each hold one interface of class 8, subclass 6, protocol `0x50`, USB mass storage over
  SCSI with bulk-only transport, with bulk endpoints `0x02` and `0x88` of 64 bytes in one and 512 bytes in the
  other, so it runs at high speed. Its strings are "Apple", a serial of twelve `0` characters and "iPod USB
  Interface".
- **The ARM code sets the identity it serves.** At `osos+0xff53c` and again at `aupd+0x10013c`:
  `mov r0, #0x1ac; add r0, r0, #0x400; strh r0, [r4, #0x4a]` writes `0x05ac`, and
  `mov r0, #1; add r0, r0, #0x1200; strh r0, [r4, #0x4c]` writes `0x1201`, followed by `0xfefe` at `+0x4e`, a
  24-byte UTF-16 serial at `+0x50`, and fields of 8, 16 and 4 spaces at `+0x68`, `+0x70` and `+0x80`, the shape of
  SCSI INQUIRY's vendor, product and revision. The serial is a 24-bit value read from a device object (routine
  `osos+0x84b44`) formatted with `%012lX` (I).
- So the 3G should enumerate as **`05ac:1201`** in both the normal firmware and disk mode. Linux's `usb.ids` and
  the installer's own `ipod_model` both name `0x1201` "3G iPod" (R). Confirming it needs a player.
- `USBI2CSlaveTask`, `USBPowerSense` and `USBPower` name a task and two signals; that the ARM feeds the 8051 its
  program and configuration as an I2C slave is inferred from the name (I). Apple documents the 3G as charging
  from FireWire only (R); the image at least senses USB power.

FireWire (V for the names): tasks `FirewireTask`, `FirewireInitiator`, `FirewireInterrupt`, `FirewireHandling`,
`FirewirePower`; `FirewireGuid` in SysInfo; "FireWire Connected" and "Running on FireWire power." on screen; a
`TI1394` diagnostic test.

For the installer: discovery reads USB devices only (`platform/ioreg.rs`, `pnp.rs`, `linux.rs`), and `is_ipod`
accepts vendor `0x05ac` with a product in `0x12xx`, which `0x1201` passes (V). A 3G connected over FireWire would
not be seen. Supporting FireWire would mean new discovery code on each platform; whether to is 0187's decision.

## Buttons and the touch wheel

From the image (V): separate tasks `PlayBtnTask`, `PrvBtnTask`, `NextBtnTask`, `ActionBtnTask`, `MenuBtnTask` and
`HoldSwitchTask`, plus `OptoTask` and `WheelMotion`. The 4G mono's image has the same button tasks and adds
`SerialOptoTask`, its click wheel's serial link, which the 3G lacks.

From Rockbox's `button-1g-3g.c` (R): the five buttons and the hold switch are bits 0 to 5 of GPIO port A, one
interrupt each, so any combination can be read at once. The wheel is two bits, 6 and 7, of a quadrature signal:
Rockbox counts 96 steps a turn and gets only direction and speed. Hold drives every input low.

What that means for features that read the wheel:

- The 3G reports no absolute wheel position and no touch without motion. A feature that reads where the thumb is
  on the 4G's click wheel, or that the wheel is touched, cannot run on the 3G.
- The wheel cannot be pressed. Menu, Previous, Play and Next are separate touch buttons above the wheel and
  Select is in its centre (R, Apple's descriptions).
- Apple's reset combination on the 3G is Menu and Play, and disk mode is Previous and Next after a reset (R,
  Apple's support notes). RainbOS 4G's safe boot is Menu and Play held from reset, which on a 3G resets the
  player. The 3G needs another combination (0179).
- The 4G core reads held buttons from Apple's click wheel driver at `0x10419c6c`. The 3G's equivalent is in its
  GPIO button driver, address not yet found (0179).

## What 2.3 lacks that the RainbOS 4G core relies on

2.3 is an earlier build of the same software: largely the same task names, the same resource types and the same
Preferences path. 2.3 names its kernel, "RTXC v3.2fpp for ARM and Thumb"; 3.1.1 carries no such string. Counted
in both images (V):

| Mechanism the core uses on 3.1.1 | 3G 2.3 | 4G mono 3.1.1 |
| --- | --- | --- |
| `'Str '` resource tag | 304 | 299 |
| `'BMap'` | 137 | 141 |
| `'VMax'`, the list count message | 44 | 47 |
| `'View'` | 9 | 8 |
| `'TCmd'`, the menu bytecode | 2 | 2 |
| `'Menu'` (little-endian) | 3 | 3 |
| `iPod_Control\Device\Preferences` | 1 | 1 |
| `iTunesDB`, `Play Counts`, `OTGPlaylist` | 2, 1, 4 | 2, 1, 4 |
| `mp4a`, `alac`, `esds`, `drms` atom tags | present | present |
| "Podcast" | 0 | 37 |
| "Slower", "Faster" (audiobook speed) | 0 | 2 each |

- **The list controller.** The `'VMax'` and `'Str '` messages a list screen sends its commander are both present,
  so the 3G's lists are drawn the same way (I). The commander registry, the browse commander's vtable and the list
  screen IDs need finding at new addresses (0179).
- **Settings storage.** One file, `iPod_Control\Device\Preferences`. The save at `osos+0xf48e0` writes exactly
  **`0xb38` bytes** (`mov r8, #0x338; add r8, r8, #0x800`), against `0xb3c` on 3.1.1. The load at
  `osos+0xc3a80` publishes `+0xafc` to `0x420a34` and the half-word at `+0xb18` to `0x370be8`, the same two fields
  3.1.1 publishes, and upgrades older files to format `0x15`, against 3.1.1's `0x16` (V). Extensions keep their
  settings in their own files on the 4G, and nothing here changes that.
- **The audio path.** The PP5002 has two ARM7TDMI cores and the image reports a crashed COP ("COP has crashed -
  (0x%X)"), so the decode and output split can follow 3.1.1's (I). The 3G's codec is a Wolfson WM8731L without
  tone controls (R, Rockbox), so the 4G's EQ records that set the WM8975's bass and treble have nothing to set, and
  the EQ must be all software (I). Clicks come from the piezo only (`AsyncPiezo`, V). AAC and Apple Lossless atom
  tags are present (V); whether 2.3 plays both needs the emulator or a player. The EQ insertion point, the decoder
  overlays and the I2S driver are all at new addresses (0179).
- **How menus are built.** `Menu` and `TCmd` resources and `'Str '` lookups, as on 3.1.1 (I from the tags). The
  resource lookup routine, which the core hooks at `0x75584` on 3.1.1, needs finding.
- **Missing outright.** The Podcasts menu, audiobook speed, the click wheel driver, the 4G's ATA work-loop tasks
  (`ATAWorkLoopTask`), and the 4G's `SBP2CommandTask`. The core's disk-type check reads the ATA device object, whose
  address and layout need finding.

So the core's design carries to the 3G, but none of its addresses do, its safe-boot combination must change, and
its EQ and click-wheel parts need rethinking. `rainbow-emu` emulates the PP5020; the PP5002's memory map (SDRAM
at `0x28000000`, remap registers at `0xf000f000`) and peripherals differ (R), so running 2.3 needs PP5002 support
(0180).

## Draft model entry

Each value is marked **measured-from-image** or **needs-a-player**. Labels are chosen, not measured.

```toml
# The iPod 3rd generation (dock connector) on Apple's iPod Software 2.3. Facts measured from Apple's
# Firmware-2.2.3; see rainbos-4g's docs/research/3g-firmware-layout.md.

name = "iPod 3rd generation"                     # chosen label
build = "RetailOS 2.3"                           # measured-from-image: BuildID 0x02308000; About text needs-a-player

# Format 2 of the PortalPlayer layout: image data starts at devOffset, not devOffset + 0x200. firmware-format
# reads only format 3 today; see the verdict.
format = "portalplayer-ata"                      # measured-from-image: header 0x10a = 2

directory_version = 0x0210                       # measured-from-image: vers of osos and aupd

stock_sha256 = "73817276159e53cbe3d988a76843c663706a621a19cccc6af4eb957d735f63c3"       # measured-from-image
stock_osos_sha256 = "b44e91c02ecb604e57bf1d57edbb8ed9e4508db21fbebe2ff49b0f6abe465c97"  # measured-from-image
# aupd has no leading block in format 2, so its extent is its data.
stock_aupd_sha256 = "5af69012e4cd0e53d5a06485c2540d30d5fedf4c6f755fc655fc6f4708214a4b"  # measured-from-image

firmware_partition = 0                           # needs-a-player (ipodpatcher requires entry 0, type 0)

# The first sector after an osos at max_osos_len: 0x4400 + 0x360000. aupd would end at 0x473ff8.
moved_aupd_offset = 0x364400                     # needs-a-player: partition size and who owns the bytes past 0x45a400

max_osos_len = 0x360000                          # measured-from-image: Apple's statics begin at 0x360000

[usb]
vendor = 0x05ac                                  # measured-from-image (osos+0xff53c, aupd+0x10013c); needs-a-player to confirm
product = 0x1201                                 # measured-from-image (same code); needs-a-player to confirm

[[stock_downloads]]
label = "iPod 3rd generation (dock connector)"   # chosen label
url = "https://secure-appldnld.apple.com/iPod/SBML/osx/bundles/061-2687.20060912.IPwdC/iPod_2.2.3.ipsw"  # measured: HTTP 200 on 2026-12-13
sha256 = "bec081f2bacd4099dcfc533048a6844c8fafb50197c60d9d7ef95075cf2c6e92"  # measured-from-image
```

Not in the entry, and needing a player: whether 2.3 rewrites `id` and `loadAddr` after the first boot of a fresh
image, as 3.1.1 does; what the player's partition holds at `0x4000`; and whether a 3G enters disk mode on USB as
it does on FireWire.

## Verdict: firmware-format and the injector

**`firmware-format`: extend it, don't fork it.** Everything but one rule is shared: the `]ih[` header, the
directory field plus one block, 40-byte `!ATA` entries, `osos` then `aupd`, the byte sum, `vers` as the build
check, `id` and `loadAddr` as player-owned words. The one rule is `IMAGE_BASE`, a constant `0x200` in `lib.rs`,
which `Entry::data()` and `Entry::extent()` use. On the 3G's stock binary today (V, by running the crate's
arithmetic over the file):

- `parse` finds the directory at `0x4200` and both entries, then computes `aupd`'s data as `0x34aa00..0x45a5f8`,
  past the file's end at `0x45a400`, and returns `FormatError::Truncated`. `stock::check` therefore reports the
  right binary's hash match first and works, but `recognise::firmware`, `checks::player` and `assemble` all fail.
- Were the length check passed, both byte sums would be taken over the wrong 3,433,320 and 1,113,080 bytes.

The change: read the format version at `0x10a` and take the image base as 0 for version 2 and `0x200` for
version 3, as ipodpatcher does with `fwoffset`. `assemble`'s copy of `osos`'s leading block becomes an empty
range in format 2. The 4G mono's behaviour is unchanged, and a synthetic format-2 area covers the 3G in tests.
Whether the format version comes from the header or from the model entry is 0187's call; the header is what
ipodpatcher trusts.

**The injector: serves the 3G unchanged.** It knows nothing of formats or models: it reads the whole area,
writes the 512-byte sectors that differ with the directory sector last, and reads back (V). The 3G uses 512-byte
sectors (R, ipodpatcher). Its raw disk access and the MBR reader in `injector/src/disk.rs` are the same for any
Windows-formatted iPod (I).

Elsewhere in the installer, for 0187: `patch.rs` documents an image offset as "the runtime address less
`0x10000000`", which on the 3G is simply the runtime address; `Model::ipod_4g_mono()` is the only compiled-in
entry; and discovery is USB-only.

## Needs a player

- The partition table: firmware partition index, start, and size; and whether bytes after `0x45a400` are
  device-owned.
- The USB identity and serial format on the bus, and whether USB disk mode works as FireWire disk mode does.
- The partition's bytes at `0x4000`, and whether anything reads that second directory.
- Whether 2.3 rewrites directory words after the first boot of a fresh image.
- Whether `0x360000`..`0x36fc00` is free at run time (an emulator can answer this first).
- The About screen's version text.
