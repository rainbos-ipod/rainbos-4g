# RainbOS 4G

RainbOS is patched-stock firmware for the iPod 4th generation with a monochrome screen (the 4G mono). It keeps
Apple's last firmware for that iPod, RetailOS 3.1.1 (firmware 4.3.1.1), with its interface, sync and playback, and
adds to it: a small core written into Apple's image fixes bugs and loads extensions, and the features are extensions,
files on the iPod's data volume that a person picks in the installer app. Holding Menu and Play while the iPod starts
skips every extension.

This repository holds the firmware: the core, the extension SDK, the smallest example extension, the release
tooling, the test tooling, and the research notes, specs and developer docs behind them.

## How RainbOS differs from RepriseOS

[RepriseOS](https://github.com/RepriseOS) does the same thing for the iPod Classic (6G, 6.5G and 7G): it patches
Apple's stock firmware and adds features as extensions, with an installer app that fetches firmware releases and an
extensions catalog. RainbOS follows that workflow and repository layout for a different iPod: the 4G mono, on
Apple's RetailOS 3.1.1. The two share no firmware code, because the hardware and Apple's firmware differ; RepriseOS
was studied and its approaches reimplemented, not copied. Both are GPL-3.0, so code can move between them.

## Distribution

- **Four repositories**, each GPL-3.0:
  - `rainbos-4g`, this one: the firmware core, the SDK, testlib, the release tooling, research notes, specs and
    developer docs.
  - [`rainbos-extensions`](https://github.com/rainbos-ipod/rainbos-extensions): the project's extensions and the catalog the app reads.
  - [`rainbos-ipod-installer`](https://github.com/rainbos-ipod/rainbos-ipod-installer): the Mac app that installs RainbOS.
  - [`rainbow-emu`](https://github.com/rainbos-ipod/rainbow-emu): the iPod 4G emulator the tests run in, development tooling for this repository.
- **Firmware releases** are published on this repository's GitHub Releases from a `vX.Y.Z` tag, each with a
  manifest the app reads first; see [Firmware releases](#firmware-releases).
- **Extensions** are released one by one in the extensions repository and listed in its catalog.
- **The app** downloads the newest firmware release and the extensions from the catalog, and installs both on the
  iPod. It needs Apple's firmware file, which the person downloads from Apple; no release carries it.

## No Apple firmware in this repository

No stock image, no dump of a player, no image built from one. They are Apple's copyrighted work, and a dump also
holds one person's data. The `.gitignore` blocks the obvious patterns; read what you are about to commit. A built
release holds the one Apple instruction each hook displaces, 4 bytes a hook, beside the project's code.

## Building

The core and extensions are C and assembly built with Apple's clang for ARM7TDMI (`--target=arm-none-eabi`), with
GNU binutils for `arm-none-eabi`, on a Mac. Every build reads Apple's firmware, `Firmware-4.3.1.1`, from inside
`iPod_4.3.1.1.ipsw`, which Apple still serves (see [RetailOS build identity](docs/research/retailos-build-identity.md#obtaining-stock-images-b)):

```sh
curl -O https://secure-appldnld.apple.com/iPod/SBML/osx/bundles/061-2691.20060912.ipDcw/iPod_4.3.1.1.ipsw
unzip iPod_4.3.1.1.ipsw Firmware-4.3.1.1
python3 tools/release.py --stock Firmware-4.3.1.1 --core-only   # the core alone, into build/release
python3 tools/release.py --stock Firmware-4.3.1.1               # the core, hello and every extension
python3 core/build_ext.py --stock Firmware-4.3.1.1 --out build/ext extensions/hello   # one extension
```

`tools/release.py` writes the folder the installer reads; [Firmware releases](#firmware-releases) describes it.

## Using it

Install RainbOS with the [installer app](https://github.com/rainbos-ipod/rainbos-ipod-installer), which keeps a backup of the iPod's firmware
and can put it back. To try it without an iPod, boot it in [rainbow-emu](https://github.com/rainbos-ipod/rainbow-emu); the tests below do.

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
- [`tools/testlib/`](tools/testlib/): builds iPod 4G disk images with a synthetic music library of any size, for the
  emulator and the player. Everything in an image is generated.
- [`tools/regress.py`](tools/regress.py): the full regression. It runs every suite in `core/`, `extensions/` and
  `tools/`, six at a time, with each suite's output in `build/regress/`; `-j` sets how many at once.
- [`tools/release.py`](tools/release.py): builds a release; see [Firmware releases](#firmware-releases).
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
repository, a build of the installer's `rainbow-installer` command line, and testlib, built with
`cargo build --release` in `tools/testlib`. [`core/paths.py`](core/paths.py) finds each one, and a variable
overrides each default:

| Variable | Default |
|---|---|
| `RAINBOW_EMU` | `rainbow-emu/target/release/rainbow-emu` in a checkout beside this repository |
| `RAINBOW_STOCK` | `~/ipod-research/4g-mono/stock/Firmware-4.3.1.1` |
| `RAINBOW_INSTALLER` | `~/code/rainbos-ipod-installer/src-tauri/target/release/rainbow-installer` |

```sh
python3 core/test_e2e.py          # the core and extensions booted end to end
python3 tools/test_release.py     # the release tool
python3 tools/regress.py -j 4     # every suite, four at a time
```

Point `RAINBOW_EMU` at a copy of the binary that no rebuild changes, so a run is not affected by work on the
emulator.

## Finding the extensions repository

The extensions live in their own repository, as RepriseOS keeps its extensions apart. Each repository finds the
other through a variable, or else a checkout beside it:

| From | Finds | Variable | Default |
|---|---|---|---|
| rainbos-extensions | this repository, for `core/build_ext.py`, `sdk/`, testlib and the core's test helpers | `RAINBOS_FIRMWARE` | `../rainbos-4g` |
| this repository | the extensions, for `tools/release.py` and the core tests that boot them | `RAINBOS_EXTENSIONS` | `../rainbos-extensions` |

`core/paths.py` holds this side's default, and `tools/release.py --extensions DIR` overrides it. The core's tests that
boot the project's extensions with the core (`test_e2e.py`, `test_eq_speed.py`, `test_ext_memory.py`,
`test_list_keys.py`, `test_now_playing_list.py` and `test_usb.py`) skip when the extensions repository is missing.

## Extension versions

Each `extension.json` has a `version`, `"major.minor"`, which started at `"1.0"`. `core/build_ext.py` puts it in a
trailer after the `.rbx`'s image, the loader writes it beside the file's name in `RainbOS/load.txt`
(`load custom-eq.rbx version 1.1: API ...`), and the installer reads it from each `.rbx` on the player and updates
an extension whose version is older than the release's. A `.rbx` built before versions has none and counts as
older than any version.

**Bumping a version.** When you change an extension's code, raise its `version` in its `extension.json` in the same
commit: the minor for a fix (`1.0` to `1.1`), the major for a change a person would notice. Versions compare as
numbers, so `1.10` is newer than `1.9`.

**The record.** `tools/release.py` keeps the last release's version and the SHA-256 of each `.rbx` in
[`tools/release-record.json`](tools/release-record.json), and rewrites it after each release it makes, except a `--core-only` one. Commit it
with the release's version bumps. The tool refuses a release where an extension's `.rbx` differs from the record's
and its version doesn't, or where a version went down, naming each, and then writes nothing. The builds are
reproducible, so an unchanged extension builds the same bytes; a new compiler changes every `.rbx`, and so does a
new API minor in `sdk/rainbos.h`, which every header carries; then, after checking nothing else changed, delete the
record and run the tool again. `--record` points it elsewhere.

## Firmware releases

A tag `vX.Y.Z` pushed to GitHub runs [`.github/workflows/release.yml`](.github/workflows/release.yml), which fetches
Apple's firmware from a private location named by a repository secret, builds the core with `tools/release.py
--core-only`, and attaches the manifest and the core's patch to a draft GitHub Release. About shows "RainbOS X.Y".
The release names the oldest app that can install it; the app releases separately, and takes the extensions from
the extensions catalog, so a firmware release bundles none. [docs/release-manifest.md](docs/release-manifest.md)
documents the manifest for the app and how to run each of the workflow's steps on a Mac.

## Licence

RainbOS is free software under the GNU General Public License, version 3 only; see [LICENSE](LICENSE). Extensions
built with the SDK are GPL-3.0 too, as RepriseOS's are.
