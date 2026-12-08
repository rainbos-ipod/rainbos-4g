# RainbOS 4G

Patched-stock firmware for the iPod 4th-generation mono, the first RainbOS. Work happens here, decisions about
what it should be live in the installer repository.

**Status: the core loads extensions in the emulator; the player run is next.** What RainbOS is for and how it is shaped is in
[the firmware spec](../rainbow-ipod-installer/docs/specs/rainbos-4g-firmware.md): a thin core flashed into the image,
holding every bug fix, the extension loader and a safe-boot combination, with features as extensions on the data
volume. The work is tracked on
[the RainbOS 4G map](../rainbow-ipod-installer/issues/initial-research/0030-map-rainbos-4g-from-first-boot-to-first-feature.md).

## What lives where

- This repository: the RainbOS core, the hello extension, the extension SDK (headers, the versioned API and the
  3.1.1 symbol file), and the build and check tooling.
- [rainbos-extensions](../rainbos-extensions): the project's extensions, each with its source, `extension.json`,
  README and test. They build with this repository's `core/build_ext.py` and `sdk/`, which it finds through
  `RAINBOS_FIRMWARE`, by default `rainbos-4g` beside it. See [Two repositories](#two-repositories).
- [rainbow-ipod-installer](../rainbow-ipod-installer): the installer application, the decision map and tickets,
  the glossary, the installer architecture, and the measurements taken from the device.
- [rainbow-emu](../rainbow-emu): the iPod 4G emulator the tests boot the firmware in. It is a separate repository,
  development tooling for this one, not part of the firmware; see [Running the tests](#running-the-tests).
- `~/ipod-research/4g-mono/`: dumps of the attached player and stock Apple images downloaded for comparison.
  Outside both repositories, deliberately.

## The one rule that matters

**No Apple firmware, ever, in this repository.** Not a stock image, not a dump of a player, not a patched image
built from one. They are Apple's copyrighted work and the dump also contains one person's device data. The
`.gitignore` here blocks the obvious patterns and it is a net, not a judgement: read what you are about to commit.

## Measurements to read before planning anything

All read-only, on the attached player and the byte-matched stock image, and true whatever this effort becomes.

| What | Where |
|---|---|
| Build identity, stock image provenance, coordinate conventions | [retailos-build-identity.md](../rainbow-ipod-installer/docs/research/retailos-build-identity.md) |
| How far a rewritten image may grow, and why the limit is a memory layout | [osos-size-ceiling.md](../rainbow-ipod-installer/docs/research/osos-size-ceiling.md) |
| How firmware gets written and recovered | [write-and-recovery-path.md](../rainbow-ipod-installer/docs/research/write-and-recovery-path.md) |
| That the player's database already carries album artist and the firmware discards it | [album-artists-2004-database.md](../rainbow-ipod-installer/docs/research/album-artists-2004-database.md) |
| Sixteen byte-verified hook sites for one album-artist implementation | [album-artists-hook-sites.md](../rainbow-ipod-installer/docs/research/album-artists-hook-sites.md) |
| What the installed Rockbox loader owns | [rockbox-coexistence.md](../rainbow-ipod-installer/docs/research/rockbox-coexistence.md) |
| Device facts, coordinates, and the read-only probe | [spike-4g-mono-device.md](../rainbow-ipod-installer/docs/spike-4g-mono-device.md) |
| What 3.1.1 offers code loaded at run time: file layer, heap, cache, what is removable | [osos-runtime-capabilities.md](../rainbow-ipod-installer/docs/research/osos-runtime-capabilities.md) |
| Where the heap goes: the read-ahead cache, cost per track, Shuffle Songs | [heap-at-run-time.md](../rainbow-ipod-installer/docs/research/heap-at-run-time.md) |

The gaps this section used to list are closed: menus, strings and settings in
[0034](../rainbow-ipod-installer/issues/initial-research/0034-menus-strings-and-settings-in-retailos-3-1-1.md), and booting a modified image in an emulator in
[0039](../rainbow-ipod-installer/issues/initial-research/0039-emulator-e0-cpu-memory-map-and-simulated-boot-to-apple-s-logo.md)
to [0041](../rainbow-ipod-installer/issues/initial-research/0041-emulator-e2-headless-runs-scripted-input-screenshots-gdb-and-probes.md). How much heap is free is
measured in the emulator and on the player by [0033](../rainbow-ipod-installer/issues/initial-research/0033-the-smallest-core-safe-boot-one-file-read-and-a-heap-report.md).

## Contents today

- [`core/`](core/): the RainbOS core: About's Version row reading "RainbOS 0.1", a safe-boot check, a crash screen
  that leaves out the extension that crashed, a heap report on the data volume, the extension
  loader, extension strings, menu items, Settings items, lists and Options on a hold of Select, with the core and extension builders, an end-to-end test in rainbow-emu, and the heap sweep.
- [`sdk/`](sdk/): the extension interface: `rainbos.h`, the API, and `apple.ld`, the symbol file of Apple's
  functions and the named hook sites.
- [`extensions/hello`](extensions/hello/): shows "Hello" as the version on the About screen and ends Music with a
  Hello item. It stays here, beside the core, because the core's tests build it, and it is the smallest worked
  example. The project's other extensions are in [rainbos-extensions](../rainbos-extensions).
- [`research/`](research/): stubs and runs behind the research notes, not part of the build.
- [`tools/testlib/`](tools/testlib/): builds iPod 4G disk images with a synthetic music library of any size, and
  long silent audiobooks, for the emulator and the player. Everything in an image is generated.
- [`tools/regress.py`](tools/regress.py): the full regression. It runs every suite in `core/`, `extensions/` and `tools/`,
  six at a time, with each suite's output in `build/regress/`; `-j` sets how many at once. The extensions
  repository's `regress.py` runs its suites through it.
- [`tools/release.py`](tools/release.py): builds a release from a `vX.Y.Z` tag: the core, hello and every extension in
  the extensions repository into `build/release/`, the folder the installer reads: `release.json`, the core's patch
  with "X.Y" built in for the About screen (a build of the core alone reads "RainbOS dev"), the firmware release's
  manifest `rainbos-4g-manifest.json`, and each extension's `.rbx` beside its `extension.json`. `--core-only` leaves
  the extensions out, and `--assets DIR` writes the files a GitHub Release carries; see
  [Firmware releases](#firmware-releases).
  Each `extension.json` carries its `version` and what the installer's screen shows: `display_name`,
  `description`, `where`, and optionally `menu_item`, `developer` (hello) and `conflicts`; the tool's docstring
  describes them. See [Extension versions](#extension-versions).
- [`tools/armv4t-spike/`](tools/armv4t-spike/) — an unproven ARMv4T compile-and-link spike. Read its README
  before trusting it. It shows how to assemble and link at an absolute address; it does not show code that runs.

## Running the tests

The end-to-end tests boot the firmware in [rainbow-emu](../rainbow-emu), which is its own repository: clone it
and build it with `cargo build --release`. Some research stubs also use its examples, built with
`cargo build --release --examples`. The tests also need Apple's `Firmware-4.3.1.1`, which is never in this
repository, a build of the installer's `rainbow-installer` command line, and testlib, built with
`cargo build --release` in `tools/testlib`. [`core/paths.py`](core/paths.py) finds each one, and a variable
overrides each default:

| Variable | Default |
|---|---|
| `RAINBOW_EMU` | `rainbow-emu/target/release/rainbow-emu` in a checkout beside this repository |
| `RAINBOW_STOCK` | `~/ipod-research/4g-mono/stock/Firmware-4.3.1.1` |
| `RAINBOW_INSTALLER` | `~/code/rainbow-ipod-installer/src-tauri/target/release/rainbow-installer` |

Point `RAINBOW_EMU` at a copy of the binary that no rebuild changes, so a run is not affected by work on the
emulator:

```sh
RAINBOW_EMU=~/ipod-research/bin/rainbow-emu-0106 python3 core/test_e2e.py
```

## Two repositories

The extensions moved to their own repository in ticket 0143, as RepriseOS keeps its extensions apart; their history
came with them. Each repository finds the other through a variable, or else a checkout beside it:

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
record and run the tool again. API 1.6 (ticket 0107), 1.7 (ticket 0125) and 1.8 (ticket 0134) did so: only each header's minor changed. `--record` points it elsewhere.

## Firmware releases

A tag `vX.Y.Z` pushed to GitHub runs [`.github/workflows/release.yml`](.github/workflows/release.yml), which fetches
Apple's firmware from a private location named by a repository secret, builds the core with `tools/release.py
--core-only`, and attaches the manifest and the core's patch to a draft GitHub Release. About shows "RainbOS X.Y".
The release names the oldest app that can install it; the app releases separately, and takes the extensions from
the extensions catalog, so a firmware release bundles none. [docs/release-manifest.md](docs/release-manifest.md)
documents the manifest for the app and how to run each of the workflow's steps on a Mac.
