# RainbOS 4G

RainbOS is firmware for the iPod 4th generation with a black-and-white screen (the 4G mono). It keeps Apple's own
software for that iPod, RetailOS 3.1.1, so the menus, syncing and playback you know stay the same. It fixes bugs
Apple never fixed and lets you add the features you want, each one a file you can add or remove without rewriting
the iPod's software again.

## Install

Use the [RainbOS iPod Installer](https://github.com/rainbos-ipod/rainbos-ipod-installer#install-rainbos) on a Mac. It
saves a copy of your iPod's software first and can put it back at any time.

## Fixed in every install

- **Fixed EQ.** Apple's EQ presets were famous for clipping and bad sound. Fixed the bug that caused audio clipping.
- **Improved EQ processing.** Improvements to the EQ processing algorithm gives the same sound with less memory and cpu.
- **Long audiobooks.** Books too long for Apple's player now open. The position no longer drifts. A book can list 1,024 chapters.
- **Shuffle on big libraries.** Shuffle can play libraries up to 28,000 songs.
- **WAV files play to the end.** Apple's player cut the last 26 milliseconds of every WAV track.
- **Safe start.** To run RainbOS with no features, hold Menu and Play from the reset until the menu shows. RainbOS
  asks the click wheel when its driver starts and again about 6 s after the reset, as the iPod starts reading its
  music. About then reads RainbOS safe.
- **A crash screen.** If a feature crashes, the iPod names it and leaves it out at the next start, instead of
  restarting over and over.

## Features you can add

Tick these in the installer. Each one is a file on the iPod, so adding or removing one doesn't rewrite the iPod's
software.

| Feature | What it does |
|---|---|
| Album Art | Shows the album's cover beside the song on Now Playing. The installer makes small grey copies of your covers ahead of time, so songs start as quickly as before. See [how album art works](https://github.com/rainbos-ipod/rainbos-ipod-installer#album-art). |
| Album Artists | Browse by album artist, so compilations and guest spots stop cluttering Artists. |
| Album Mix | With Shuffle set to Albums, plays the albums in a random order and shuffles each album's songs. |
| Chapters | Hold Select on a podcast episode or audiobook to list its chapters and play from one. Now Playing shows the chapter, such as Ch 3 of 12. |
| Crossfeed | Mixes a little of each channel into the other, so hard-panned stereo sounds natural on headphones. |
| Custom EQ | Set five EQ bands yourself. |
| Gapless Playback | Live albums and mixes play from one track into the next with no pause. |
| Hold Menu for Home | Hold Menu on any screen to jump back to the main menu. |
| Long Names | A name too long for the screen scrolls when you highlight it. |
| Lyrics | Shows a song's lyrics on Now Playing, one Select after the rating. |
| Mono Audio | Plays both channels in each ear, for hearing in one ear or sharing earbuds. |
| Quick Scroll | Spin fast through a long list and a big letter shows where you are. |
| Up Next | Hold Select on a song, album or artist to play it next or last, and see what plays next. |

## Go back

To put your iPod back as Apple made it, plug it in, open the app and choose Put back a saved copy. Your music
stays. To start RainbOS without any features, for example if a feature misbehaves, hold Menu and Play while the
iPod starts.

# For developers

This repository holds the core, the extension SDK, a minimal example extension, the core's tests, and the research
notes and specs behind them. The tools every model's firmware and the extensions share, the extension builder, the
release scripts, testlib and the regression runner, live in
[rainbos-tools](https://github.com/rainbos-ipod/rainbos-tools), checked out beside this repository. The extensions
live in [rainbos-extensions](https://github.com/rainbos-ipod/rainbos-extensions), and the installer app in
[rainbos-ipod-installer](https://github.com/rainbos-ipod/rainbos-ipod-installer). The tests run in
[rainbow-emu](https://github.com/rainbos-ipod/rainbow-emu).

## Building

The core and extensions are C and assembly built with Apple's clang for ARM7TDMI (`--target=arm-none-eabi`), with
GNU binutils for `arm-none-eabi`, on a Mac. Every build reads Apple's firmware, `Firmware-4.3.1.1`, from inside
`iPod_4.3.1.1.ipsw`, which Apple still serves (see [RetailOS build identity](docs/research/retailos-build-identity.md#obtaining-stock-images-b)).
The builds need [rainbos-tools](https://github.com/rainbos-ipod/rainbos-tools) beside this repository, or named by
`RAINBOS_TOOLS`:

```sh
cd ~/code
git clone https://github.com/rainbos-ipod/rainbos-4g
git clone https://github.com/rainbos-ipod/rainbos-tools
git clone https://github.com/rainbos-ipod/rainbos-extensions   # for the extensions, and the tests that boot them
cd rainbos-4g
curl -O https://secure-appldnld.apple.com/iPod/SBML/osx/bundles/061-2691.20060912.ipDcw/iPod_4.3.1.1.ipsw
unzip iPod_4.3.1.1.ipsw Firmware-4.3.1.1
T=../rainbos-tools
python3 core/build.py --stock Firmware-4.3.1.1                                # the core alone, into build/core
python3 $T/release.py --firmware . --tag v0.0.0 --stock Firmware-4.3.1.1 --core-only   # the core, into build/release
python3 $T/release.py --firmware . --tag v0.0.0 --stock Firmware-4.3.1.1               # the core, hello and every extension
python3 $T/build_ext.py --firmware . --stock Firmware-4.3.1.1 --out build/ext extensions/hello   # one extension
```

rainbos-tools' `release.py` writes the folder the installer reads; [Firmware releases](#firmware-releases) describes
it. Each of its tools takes `--model`, the installer's model id, which picks what differs between models: Apple's
file and its SHA-256, the manifest's name and the firmware repository. This repository's is `ipod-4g-mono`, the
default.

## Contents

- [`core/`](core/): the RainbOS core: About's Version row reading "RainbOS X.Y", a safe-boot check, a crash screen
  that leaves out the extension that crashed, a heap report on the data volume, the extension loader, extension
  strings, menu items, Settings items, lists and Options on a hold of Select, and fixes to Apple's shuffle, EQ, WAV
  playback and long audiobooks. Its README is the developer guide to the core and the API.
- [`sdk/`](sdk/): the extension interface: `rainbos.h`, the API, and `apple.ld`, the symbol file of Apple's
  functions and the named hook sites.
- [`extensions/hello`](extensions/hello/): shows "Hello" as the version on the About screen and ends Music with a
  Hello item. It stays beside the core, because the core's tests build it, and it is the smallest worked example.
- [`docs/specs/`](docs/specs/): [the firmware spec](docs/specs/rainbos-4g-firmware.md), what RainbOS is for and
  how it is shaped.
- [`docs/research/`](docs/research/): measurements of the device and of Apple's firmware. Findings, not design.
- [`docs/release-manifest.md`](docs/release-manifest.md): the firmware release and its manifest.
- [`research/`](research/): the stubs, probes and runs behind the research notes, named by the ticket that made
  them. They are not part of the build.
- [`tools/regress.py`](tools/regress.py): the full regression. It runs every suite in `core/`, `extensions/` and
  `tools/` through rainbos-tools' `regress.py`, six at a time, with each suite's output in `build/regress/`; `-j`
  sets how many at once.
- [`tools/release-record.json`](tools/release-record.json): the last release's extension versions and hashes, which
  rainbos-tools' `release.py` reads and rewrites; see [Extension versions](#extension-versions).
- [`tools/test_testlib_podcasts.py`](tools/test_testlib_podcasts.py): checks testlib's podcasts on stock 3.1.1.
- [`tools/probe_firmware_partition.swift`](tools/probe_firmware_partition.swift): a read-only probe of an attached
  iPod's firmware partition, described in [the device spike](docs/research/spike-4g-mono-device.md).

## Measurements to read before changing the core

| What | Where |
|---|---|
| Build identity, stock image provenance, coordinate conventions | [retailos-build-identity.md](docs/research/retailos-build-identity.md) |
| How far a rewritten image may grow, and why the limit is a memory layout | [osos-size-ceiling.md](docs/research/osos-size-ceiling.md) |
| How firmware gets written and recovered | [write-and-recovery-path.md](docs/research/write-and-recovery-path.md) |
| What the installed Rockbox loader owns | [rockbox-coexistence.md](docs/research/rockbox-coexistence.md) |
| Device facts, coordinates, and the read-only probe | [spike-4g-mono-device.md](docs/research/spike-4g-mono-device.md) |
| What 3.1.1 offers code loaded at run time: file layer, heap, cache, what is removable | [osos-runtime-capabilities.md](docs/research/osos-runtime-capabilities.md) |
| Where the heap goes: the read-ahead cache, cost per track, Shuffle Songs | [heap-at-run-time.md](docs/research/heap-at-run-time.md) |
| Menus, strings and settings in 3.1.1 | [menus-strings-settings.md](docs/research/menus-strings-settings.md) |
| Other PortalPlayer firmware projects and what was learned from them | [other-portalplayer-projects.md](docs/research/other-portalplayer-projects.md) |

## Running the tests

The end-to-end tests boot the firmware in [rainbow-emu](https://github.com/rainbos-ipod/rainbow-emu), which is its own repository: clone it
and build it with `cargo build --release`. Some research stubs also use its examples, built with
`cargo build --release --examples`. The tests also need Apple's `Firmware-4.3.1.1`, which is never in this
repository, a build of the installer's `rainbow-installer` command line, and rainbos-tools' testlib, built with
`cargo build --release` in `testlib/` there. [`core/paths.py`](core/paths.py) finds each one, and a variable
overrides each default:

| Variable | Default |
|---|---|
| `RAINBOS_TOOLS` | `rainbos-tools` in a checkout beside this repository; testlib is its `testlib/target/release/testlib` |
| `RAINBOW_EMU` | `rainbow-emu/target/release/rainbow-emu` in a checkout beside this repository |
| `RAINBOW_STOCK` | `~/ipod-research/4g-mono/stock/Firmware-4.3.1.1` |
| `RAINBOW_INSTALLER` | `~/code/rainbos-ipod-installer/src-tauri/target/release/rainbow-installer` |

```sh
python3 core/test_e2e.py          # the core and extensions booted end to end
python3 ../rainbos-tools/test_release.py   # the release tools
python3 tools/regress.py -j 4     # every suite, four at a time
```

Point `RAINBOW_EMU` at a copy of the binary that no rebuild changes, so a run is not affected by work on the
emulator.

Every disk the tests build comes from testlib, as an MBR and FAT32 disk, as a player Windows restored has. With
`RAINBOW_DISK_FORMAT=hfs` they are an Apple partition map and HFS+, as a player a Mac restored has, and every suite
runs on that instead ([testlib's README](https://github.com/rainbos-ipod/rainbos-tools/blob/main/testlib/README.md#disk-formats)):

```sh
RAINBOW_DISK_FORMAT=hfs python3 tools/regress.py
```

## Finding the extensions repository and the tools

The extensions live in their own repository, as RepriseOS keeps its extensions apart, and the shared tools in
theirs. Each repository finds the others through a variable, or else a checkout beside it:

| From | Finds | Variable | Default |
|---|---|---|---|
| rainbos-extensions | this repository, for `sdk/`, `core/build.py` and the core's test helpers | `RAINBOS_FIRMWARE` | `../rainbos-4g` |
| rainbos-extensions and this repository | rainbos-tools, for `build_ext.py`, testlib, `regress.py`, `release.py` and `fetch_stock.py` | `RAINBOS_TOOLS` | `../rainbos-tools` |
| rainbos-tools | this repository, the firmware of `--model ipod-4g-mono`, unless `--firmware` names it | `RAINBOS_FIRMWARE` | `../rainbos-4g` |
| this repository and rainbos-tools' `release.py` | the extensions, for a release and the core tests that boot them | `RAINBOS_EXTENSIONS` | `../rainbos-extensions` |

`core/paths.py` holds this side's defaults, and `release.py --extensions DIR` overrides the extensions'. The core's tests that
boot the project's extensions with the core (`test_e2e.py`, `test_eq_speed.py`, `test_ext_memory.py`,
`test_list_keys.py`, `test_now_playing_list.py` and `test_usb.py`) skip when the extensions repository is missing.

## Extension versions

Each `extension.json` has a `version`, `"major.minor"`, which started at `"1.0"`. rainbos-tools' `build_ext.py` puts it in a
trailer after the `.rbx`'s image, the loader writes it beside the file's name in `RainbOS/load.txt`
(`load custom-eq.rbx version 1.1: API ...`), and the installer reads it from each `.rbx` on the player and updates
an extension whose version is older than the release's. A `.rbx` built before versions has none and counts as
older than any version.

**Bumping a version.** When you change an extension's code, raise its `version` in its `extension.json` in the same
commit: the minor for a fix (`1.0` to `1.1`), the major for a change a person would notice. Versions compare as
numbers, so `1.10` is newer than `1.9`.

**The record.** rainbos-tools' `release.py` keeps the last release's version and the SHA-256 of each `.rbx` in
[`tools/release-record.json`](tools/release-record.json), and rewrites it after each release it makes, except a `--core-only` one. Commit it
with the release's version bumps. The tool refuses a release where an extension's `.rbx` differs from the record's
and its version doesn't, or where a version went down, naming each, and then writes nothing. The builds are
reproducible, so an unchanged extension builds the same bytes; a new compiler changes every `.rbx`, and so does a
new API minor in `sdk/rainbos.h`, which every header carries; then, after checking nothing else changed, delete the
record and run the tool again. `--record` points it elsewhere.

## Firmware releases

A tag `vX.Y.Z` pushed to GitHub runs [`.github/workflows/release.yml`](.github/workflows/release.yml), which fetches
Apple's firmware from a private location named by a repository secret, builds the core with rainbos-tools'
`release.py --core-only`, and attaches the manifest and the core's patch to a draft GitHub Release. About shows "RainbOS X.Y".
The release names the oldest app that can install it; the app releases separately, and takes the extensions from
the extensions catalog, so a firmware release bundles none. [docs/release-manifest.md](docs/release-manifest.md)
documents the manifest for the app and how to run each of the workflow's steps on a Mac.

## Thanks

RainbOS is inspired by [RepriseOS](https://github.com/RepriseOS), which brings patched firmware and extensions to the
iPod Classic 6th generation. We wanted the same for the 4th generation mono. Thanks to the RepriseOS developers.

## Licence

GPL-3.0. See [LICENSE](LICENSE).
