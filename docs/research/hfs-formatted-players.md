# Research: Mac-formatted (HFS+) players on the 4G mono

Ticket 0188, 2026-12-13. What it takes for the installer to support a 4G mono that a Mac restored: an Apple
partition map (APM) in place of the MBR, the firmware in an `Apple_MDFW` partition, and an HFS+ music volume. The
same pattern serves the mini (0189) and the Video (0190).

Marks: **V** we checked it against Apple's image, our code, a disk image in rainbow-emu, or a tool's source. **R**
reported by prior art or documentation and not checked here. Prior art read: Rockbox `utils/ipodpatcher` (GPL,
read only, nothing copied), iPod5.5Firm's `Partition.swift` and `Device.swift` (its `LICENSE` and README say GPL-2.0-or-later, not
MIT as map 0170 says; nothing copied), Pixo Plus's docs (MIT), and the installer at `rainbos-ipod-installer` as of
this date.

## Answers in short

- **Partition map.** An iPod's APM is a driver descriptor map (`ER`) in sector 0 and one 512-byte `PM` entry per
  block after it. The firmware partition is the entry typed `Apple_MDFW`, and the music volume the one typed
  `Apple_HFS`. 3.1.1 itself reads only a map with 512-byte blocks (V, rainbow-emu). Inside `Apple_MDFW` the
  firmware is the same bytes as on a Windows-formatted player: Apple ships one `Firmware-4.3.1.1` for both formats
  (V), and the directory, offsets and checksums the installer reads are relative to the partition. What may differ
  is the partition's size and what follows the images (R).
- **Music volume.** On macOS the installer's existing code works unchanged on the mounted HFS+ volume. On Linux it
  works when the volume is not journaled; a journaled one mounts read-only unless mounted with `force`, which udisks
  permits (V, udisks source). Windows can't mount HFS+ at all. A userspace HFS+ writer in the installer covers both:
  the MIT crate `fs-mac` 0.2.6 did the installer's put, rename and delete on a journaled iPod volume image, `fsck_hfs`
  passed it, and 3.1.1 loaded the extensions from it (V). So Mac-formatted support can start Mac-only and need not
  stay that way.
- **Firmware.** The core's loader, its logs and every MVP extension work on HFS+ under 3.1.1 in rainbow-emu, on
  journaled and non-journaled volumes, and `fsck_hfs` passes the volume after 3.1.1 writes to it (V). Two
  differences: HFS+ costs about 103 KiB more of Apple's heap, and Apple's `opendir` fails on a missing folder on
  HFS+ where on FAT it succeeds, which changes one Album Art path (V).
- **Locking and ejecting.** macOS: `diskutil unmountDisk`, as now; a write to the firmware alone can go through the
  `Apple_MDFW` slice without unmounting. Linux: udisks unmount, as now, plus an exclusive open of the whole disk
  while a userspace writer runs. Windows: nothing is mounted, so no lock is needed unless Windows made a raw volume
  over the disk, which the existing lock and dismount handle.

## The partition map

### What an iPod's APM holds

Rockbox's `read_partinfo` and iPod5.5Firm's `FirmwareFlasher.locatePartition` read it the same way (V, read in
both): sector 0 starts `ER`; its byte 2, the high byte of the big-endian block size, divided by 2 gives the entry
spacing in 512-byte sectors; each entry starts `PM` and holds, big-endian, the map's entry count at `+4`, the
partition's start at `+8` and its length at `+12`, and its type at `+48`, compared with `Apple_MDFW` and
`Apple_HFS`. Both multiply the start by the device's sector size (512), and Rockbox then accepts the disk only if
the first partition found is the firmware and the second is FAT32 or HFS. Pixo Plus reads a MacPod's firmware from
partition 2, `Apple_MDFW` (R), and iPod5.5Firm's tests list `Apple_partition_map`, `Apple_MDFW` and `Apple_HFS` as
slices 1 to 3 (V, read). Its `Device.firmwareSlice` checks that the slice macOS names `Apple_MDFW` starts where the
map says before writing to it (V, read).

Apple's own spec counts an entry's start and length in the map's block size. With 512-byte blocks the two readings
agree, and that is the only map 3.1.1 reads: in rainbow-emu, a disk whose map has 512-byte blocks mounts, and the
same disk with 2048-byte map blocks, counted either way, boots with no library and no extensions (V). Apple's
updater writes a map its firmware reads, so a 4G mono's map should have 512-byte blocks; reading sectors 0 to 3 of
a Mac-restored player confirms it. The installer takes the block size from the map, accepts 512 on the 4G mono, and
refuses anything else as an unexpected layout. A 5.5G Video with 2048-byte sectors is 0190's case (R, iPod5.5Firm's
`re/privilege-analysis.md` measured a Mac-format 1 TB Video with 2048-byte blocks).

### Inside `Apple_MDFW`

- **The same image (V).** `iPod_4.3.1.1.ipsw` holds two members, `Firmware-4.3.1.1` and `manifest.plist`, and the
  manifest names only that file; there is nothing per format. Its directory: `]ih[` at `0x100`, directory field
  `0x4000`, format 3, `osos` at dev offset `0x4400`, `aupd` at `0x35B600`, both version `0x500B`. The development
  player's partition (Windows format) has the same header and directory, with `osos` and `aupd` where Rockbox's loader
  left them. Rockbox's `read_directory` and iPod5.5Firm's `FirmwarePartition` parse both formats with the same
  code, offsets relative to the partition start.
- **The size may differ (R).** Pixo Plus accepts a 33,554,432-byte (32 MiB) MacPod dump and a 41,094,144-byte
  WinPod dump of the mini 2G, and repacks them differently: on the WinPod it removes a `hibe` entry, on the MacPod
  there is none. The development 4G mono (WinPod) has 41,094,144 bytes, only `osos` and `aupd` in its directory,
  and a device-written tail from `0x470E48` (V, `spike-4g-mono-device.md`). If a MacPod 4G has 32 MiB, the core's
  layout still fits: `aupd` moved to `0x367800` ends at `0x470E48`, 4.4 MiB in. `firmware_format::assemble` already
  refuses an `aupd` that would end past the area, and `recognise::firmware` refuses a directory that points past it
  (V, read).
- **Rockbox.** ipodpatcher's automatic mode stops on a MacPod and prints that Rockbox won't run on one (V,
  `main.c`), so a Mac-formatted player is unlikely to carry Rockbox's loader. `checks::rockbox_loader` still runs and finds none.

What only the player can settle: the map's block size and entries, the `Apple_MDFW` size, whether its directory
holds anything but `osos` and `aupd`, and where the device-written tail starts.

## The music volume on each system

The installer touches the volume through `std::fs` on a mounted path: `volume.rs` (`RainbOS/` files by temporary
name and rename, sweep, delete), `music.rs` (reads `iTunesDB` and every music file's size, writes `iTunesDB`),
`album_art::build` (reads every music file's tags, writes `covers.bin`), and each platform's `describe` (reads
`iTunesDB`, `SysInfo` and `RainbOS/version.txt`). Every write is a whole file under a temporary name and then a
rename, and every delete is a whole file (V, read).

### macOS

macOS mounts the `Apple_HFS` slice read-write, journaled or not, and every call above works as it does on FAT.
HFS+ keeps extended attributes natively, so there are no `._` files to skip, and the volume is case-insensitive like
FAT (an HFSX volume, signature `HX`, is case-sensitive; Apple's iPod restore is expected not to make one, and the
installer can refuse it). `ioreg::volumes_in` reads `diskutil list -plist` by partition and ignores content types,
so it finds the mounted HFS+ slice already (V, read).

### Linux

- The kernel lists APM partitions when built with `CONFIG_MAC_PARTITION`, which the common distributions enable
  (R). Without it the disk shows no partitions and nothing mounts.
- The kernel's `hfsplus` driver mounts a journaled volume read-only unless mounted with `force`, "used to force
  write access to volumes that are marked as journalled or locked. Use at your own risk" (V, kernel
  `Documentation/filesystems/hfsplus.rst`). The driver does not write the journal.
- udisks mounts HFS+ with `uid`, `gid` and `nls=utf8` by default and lets a caller add `force`
  (`hfsplus_allow=...,force,nls` in `data/builtin_mount_options.conf`, V). So the installer could unmount the
  read-only volume and mount it again with `force` through udisks, with the person's consent.
- Whether Apple's restore makes a journaled volume is not settled. The Arch wiki says an HFS+ iPod "may" need
  journaling turned off (`diskutil disableJournal`) for a read-write mount (R). The product owner's player settles
  it with `diskutil info`.
- Today `mount_point` returns a read-only mount like any other, and the first write fails with a bare "Read-only
  file system". The first Linux change is to read the mount's options from `/proc/self/mountinfo` and say why.

### Windows

Windows has no HFS+ driver and its partition manager doesn't read an APM, so the volume is never mounted (R; the
installer's refusal already says so). Apple's Boot Camp driver reads HFS+ but doesn't write it, and Paragon's and
MacDrive's drivers write it but are commercial (R). A Windows install therefore needs the installer to write HFS+
itself over the raw partition, through the same elevated handle that opens the disk today.

### A userspace HFS+ writer

- **Readers only:** `hfsplus` 0.5.1 ("Read-only HFS+ / HFSX filesystem parser"), `hfsplus-core`, `atlas-hfsplus`,
  libyal's `libfshfs`, 7-Zip, HFSExplorer (R, their own descriptions).
- **`fs-mac` 0.2.6** (MIT, from rusty-backup, first published 2026-10-31) says it reads, edits, creates and checks
  HFS+ and HFSX and replays journals (R, README). Its `prepare_for_edit` accepts a journaled volume only when the
  journal is empty and then writes in place, leaving the journal empty; it refuses a dirty journal. It doesn't
  journal its own writes (V, read in `hfsplus.rs` and `hfsplus_journal.rs`). It has no partition map support, which
  the installer has anyway.
- **Checked here (V).** A scratch program built against `fs-mac` 0.2.6 opened the journaled iPod volume inside an
  APM disk image after 3.1.1 had written to it, wrote `RainbOS/version.txt` under a temporary name and renamed it,
  wrote `hold-menu.rbx` again under a temporary name, deleted the old one and renamed the new one into place, and
  deleted `up-next.rbx`. `fsck_hfs -n -f` found the volume OK, macOS mounted it and read the new files, and 3.1.1 in
  rainbow-emu loaded the seven extensions left from it.
- **What it lacks for us.** No write is crash-safe: a pulled cable during a catalog update can leave the volume
  needing `fsck_hfs`, where on macOS the kernel's journal would protect it. It is young and has one maintainer.
  Before shipping it, the installer would need a fault-injection test like `linux_loop.rs`'s pulled cable, a
  read-back and `fsck`-style check after each write, and either a vendored and reviewed copy or our own minimal
  writer for the four operations we use.
- **What the installer needs from it:** read a file, list a folder, write a whole file, rename, delete, a file's
  size and modification time. That is a `Volume` trait with two implementations, a mounted folder and an HFS+
  partition over a block device, in place of the paths `volume.rs`, `music.rs`, `album-art` and `describe` take
  today.

### Verdict

Mac-formatted support is Mac-only at first by choice, not by necessity. macOS needs only partition-map work. Linux
works without new filesystem code on a non-journaled volume, and with `force` or the userspace writer on a
journaled one. Windows needs the userspace writer.

## The firmware on HFS+

### The test

rainbow-emu has no partition code of its own (V, `src/`): `--disk` hands 3.1.1 raw sectors, and Apple's code reads
the partition table and mounts the volume. So an APM disk image tests Apple's HFS+ path with no emulator changes.

Inputs: the firmware area with the core and the eight MVP extensions from `build/ext-memory` (`area.bin` and the
`.rbx` files), the 100-track library `lib100-mvp.img`, and rainbow-emu's existing release binary. Steps:

1. `testlib export lib100-mvp.img vol/` copied the FAT volume out.
2. `hdiutil create -fs HFS+ -layout NONE -srcfolder vol -format UDTO -size 64m` made a bare HFS+ volume, and the
   same with `-fs HFS+J` a journaled one (both 4,096-byte allocation blocks).
3. A 40-line script wrote an APM disk: `ER` with 512-byte blocks, `Apple_partition_map` at block 1 for 63 blocks,
   `Apple_MDFW` at block 64 for 32 MiB holding `area.bin`, and `Apple_HFS` after it. `hdiutil pmap` lists the three.
4. Each disk booted with `--board 0x50013`, ext-memory's script (English, Music, Album Artists, 20 s more), and
   `--save-disk`. A second script chose Album Mix and Gapless in Settings, and a second boot of its saved disk
   checked that both came back On and that the core moved `load.txt` and `heap.txt` to `load1.txt` and `heap1.txt`.
5. The saved images were attached read-only with `hdiutil attach -readonly -nomount`, checked with
   `fsck_hfs -n -f`, and mounted read-only to read the files 3.1.1 wrote.

Images were built in a scratch folder outside every repository; no real disk was touched.

### Results (all V, rainbow-emu)

- **Mounting.** 3.1.1 mounts the `Apple_HFS` partition from the map, journaled or not, and shows the library. The
  Album Artists screen is the same as on FAT.
- **The loader.** It lists `RainbOS\ext` and loads all eight extensions with the same versions, hooks and sizes as
  on FAT. On FAT 3.1.1 reports two of the names in 8.3 capitals (`GAPLESS.RBX`, `UP-NEXT.RBX`); on HFS+ it reports
  every name as written. The loader matches `.rbx` in any case, so both load.
- **Writes.** The core writes `load.txt` and `heap.txt`, copies them to `load1.txt` and `heap1.txt` at the next
  boot, and Album Mix and Gapless write `albummix.set` and `gapless.set` (`RBS1 01000000 feffffff` and
  `RGL1 01000000 feffffff`, the same bytes as on FAT). Both settings read back On after a restart. `fsck_hfs` finds
  every volume OK after every run.
- **The volume header.** 3.1.1 leaves the unmounted bit set while it runs, and on the journaled volume it writes
  `10.0` over `lastMountedVersion` (`HFSJ` before), the value macOS writes for a non-journaled mount, and leaves the
  journaled bit set. A journaling implementation that finds a last mounter other than `HFSJ` doesn't replay the
  journal (R, TN1150), so a stale journal can't undo what the player wrote. In disk mode (`usb plug`) the header
  stays consistent.
- **Heap.** At the boot sample Apple has 1,114,992 bytes used on HFS+ against 1,009,452 on FAT, and after the
  read-ahead cache takes its 94 blocks 1,896,516 bytes are free against 2,001,880: 105,364 bytes less, about
  103 KiB. RainbOS's own figures are identical. Extensions that size their buffers from the free heap must allow for
  this.
- **A missing folder.** `opendir` of `RainbOS\art` when the folder is not there succeeds on FAT and fails on HFS+.
  Album Art decides whether `covers.bin` is absent by listing that folder (`art_file_missing`), so with no folder it
  logs "no RainbOS\art\covers.bin" on FAT and "could not open covers.bin, error -12" on HFS+, and takes the
  `COVERS_UNREAD` state, in which `write_covers` won't make `covers.bin` from nothing. With the folder present, HFS+
  logs the same as FAT. Apple's open of a missing file fails with -12 on HFS+, as Album Art's comments say it does on
  FAT. Fix in Album Art (treat a folder that won't list because its parent lacks it as absent) or in the installer
  (always make `RainbOS/art/`); the second is one line.
- **Extensions' file calls.** Extensions use `apple_open`, `apple_read`, `apple_write`, `apple_seek`,
  `apple_close`, `apple_opendir`, `apple_readdir` and `apple_closedir`, all dispatched per filesystem by Apple's file
  layer (V, `osos-runtime-capabilities.md` and a grep of `rainbos-extensions`). The run exercised open, read, write,
  close and the directory calls. Not exercised: Album Art's update (seeks past the end of `update.tmp` and writes
  `ArtworkDB` and `.ithmb` files), Lyrics' and Chapters' seeks in music files, and Custom EQ's read of
  `iPod_Control\Device\Preferences`. Each has a test in `rainbos-extensions` that runs on testlib's FAT disks; running
  them on an HFS+ disk needs testlib to write one (follow-up below).

What rainbow-emu can't show: the real drive's behaviour, Apple's restore's own map and volume, and whether the HFS+
driver's extra heap matters on a player with a large library. The product owner's reformatted player covers those.

## Locking and ejecting

| System | Before a firmware write | Before a volume write | After |
| --- | --- | --- | --- |
| macOS | `diskutil unmountDisk`, then `authopen` the whole disk for writing, as now | nothing: the volume is mounted read-write | `diskutil mountDisk`, as now |
| Linux, read-write mount | udisks `Unmount` on each mounted partition, then udisks `OpenDevice`, as now | nothing | udisks `Mount`, as now |
| Linux, journaled | the same | unmount, then mount again with `force` through udisks, or keep it unmounted and write with the userspace writer through the open disk | udisks `Mount` |
| Windows | nothing is mounted; open `\\.\PhysicalDriveN` through the elevated helper, as now | the userspace writer through the same handle | close the handle |

- **macOS.** No volume lock exists; `unmountDisk` refuses while a process holds the volume (Spotlight's `mds` often
  does), which is the same on FAT. iPod5.5Firm retries `unmountDisk` five times, two seconds apart, when diskutil
  says the volume is busy (V, read), and the installer could do the same. A write that touches only the firmware can
  open `/dev/rdiskNs2` (the `Apple_MDFW` slice) without unmounting: iPod5.5Firm does so because a read-write open of
  the whole disk fails with `EBUSY` while a volume is mounted, and checks first that the slice starts where the map
  says (R). The installer can keep unmounting the whole disk, since an install writes the volume after the firmware
  anyway.
- **Linux.** A raw write to sectors outside any mounted partition is not blocked, but a desktop's automounter can
  mount the HFS+ partition again while the userspace writer works. Opening the whole disk with `O_EXCL` stops a
  mount of any of its partitions for as long as the descriptor is open (R, the kernel's block device claim); udisks'
  `OpenDevice` accepts `O_EXCL` among its flags (R).
- **Windows.** Since Vista a raw write to a disk succeeds for sectors outside every volume, and inside one only
  while the volume is locked or dismounted (R, Microsoft's KB 942448). With an APM, partmgr creates no volumes, so
  the existing open of the physical disk can write. On removable media Windows may instead expose the whole
  unrecognised disk as one RAW volume with a drive letter and offer to format it (R, common reports for Mac-formatted
  iPods). The installer's existing `lock_and_dismount` handles that volume, and the installer should tell the person
  not to format it.

## Installer changes

1. **Read the APM (`injector::disk`, `recognise`).** A parser over the first sectors of the disk (32 KiB covers a
   63-entry map at 512 bytes) that returns the `Apple_MDFW` and `Apple_HFS` partitions in sectors, refuses a block
   size the model entry doesn't accept, a map with no firmware partition, a volume that starts inside the firmware
   area, and an `HX` (case-sensitive) volume. `DiskLayout` gains the scheme, and `disk_layout` takes the head of the
   disk instead of sector 0. `watch::read` reads that head instead of one sector. The model entry gains the APM
   block sizes it accepts (512 on the 4G mono). Fixtures: an APM head written by the tests themselves.
2. **Open the firmware area from either map (`platform/{macos,linux,windows}`).** Each `open_firmware` calls the
   shared layout code instead of `mbr_partitions`, so all three find `Apple_MDFW`. macOS's `data_index` comment
   ("slice `index + 1`") no longer holds for APM, where the HFS+ volume is slice 3.
3. **Back up the map (`backup`, `ops`).** `Record.sector0` holds 512 bytes; an APM needs the map, sectors 0 to the
   map's length. A `partition_map` field with those sectors, and a rescue note that writes them back.
4. **Say what works where.** The refusal `MAC_FORMATTED` becomes conditional: accepted on macOS; on Linux accepted
   when the volume mounted read-write, otherwise refused with the reason (journaled, read-only) and what to do; on
   Windows refused until the userspace writer ships, saying "install from a Mac, or restore it on this computer to
   format it for Windows" as now.
5. **Make `RainbOS/art/` on every install** whether or not Album Art is chosen or its build failed.
6. **Later: a `Volume` trait and an HFS+ backend** for Windows and journaled volumes on Linux, as above.

No change to `firmware-format`, `assemble`, `recognise::firmware`, `checks`, `music.rs`'s logic or the
catalogue: they work on bytes relative to the firmware area or on the mounted folder.

## Firmware changes

- None in the core. The loader, the logs and the log rotation work on HFS+.
- Album Art: a missing `RainbOS\art` on HFS+ should count as no `covers.bin`, or the installer guarantees the folder.
- Each extension's own test suite should run once on an HFS+ disk (Album Art's update, Lyrics, Chapters, Custom EQ),
  which needs testlib to build one.
- Budgets: about 103 KiB less free heap on HFS+.

## What needs the player

The product owner restores the 4G mono on a Mac. Agents never write to it; these are reads:

1. `diskutil list` and `diskutil info` on the disk and the volume: partition names and types, block size, whether
   the volume is journaled, HFS+ or HFSX.
2. The first 64 sectors of the disk (the map), read-only through `authopen`, and the whole `Apple_MDFW` partition,
   kept outside every repository: its size, its directory, whether its first 4,607,488 bytes equal
   `Firmware-4.3.1.1`, and where the device-written tail starts after a few boots.
3. With the macOS changes built: an install, a restart that loads every extension, an update, and a restore from
   backup, on the Mac. Then the same player on Linux, read-write or refused with the right reason.

## Reproducing the emulator test

All of it runs from the files named above. Build the HFS+ volume from an exported testlib volume with
`hdiutil create -fs HFS+J -layout NONE -srcfolder vol -format UDTO -size 64m hfs`, put it after a 512-byte-block
APM with an `Apple_MDFW` entry (the map format is in "What an iPod's APM holds"), run

```sh
rainbow-emu --firmware build/ext-memory/area.bin --disk apm.img --board 0x50013 --quiet \
    --script build/ext-memory/mvp.txt --out run --save-disk out.img
```

and read `RainbOS/load.txt` from `out.img` after `hdiutil attach -readonly -nomount` and a read-only mount of its
`Apple_HFS` slice. testlib writing an APM and HFS+ disk itself would make this part of the test suites.

Since ticket 0200 it does: `testlib --format hfs`, or `RAINBOW_DISK_FORMAT=hfs` for every suite, builds this
layout with a non-journaled volume, and `testlib cat` reads the volume back.
