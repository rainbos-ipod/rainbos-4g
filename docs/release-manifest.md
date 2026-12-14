# Firmware releases and their manifest

A RainbOS firmware release is published on this repository's GitHub Releases from a tag `vX.Y.Z`. It carries two
files: `rainbos-4g-manifest.json`, which the app reads first, and `rainbos-core.json`, the core's patch. The app
releases separately and has its own version; the extensions come from the extensions repository's catalog, not
from the firmware release.

## Versions

- The firmware is tagged `vX.Y.Z`, SemVer without a pre-release or build part. About's Version row shows
  "RainbOS X.Y", and the row holds 4 characters before Apple cuts its label, so `X.Y` is at most 4 characters:
  `0.2`, `1.10` and `10.0` fit, `10.10` does not. rainbos-tools' `release.py` refuses a tag that doesn't.
- The app is versioned `X.Y.Z`, from the installer workspace's `Cargo.toml`, which `tauri.conf.json` and the app
  inherit. It started at `0.1.0`, which installs only from a local folder. The first app that downloads a release
  from GitHub is `0.2.0`, so releases name it as the oldest app that can install them, through `MINIMUM_APP` in
  rainbos-tools' `release.py` or `--minimum-app`.

## The manifest, schema 1

```json
{
  "schema": 1,
  "name": "RainbOS",
  "version": "0.2.0",
  "about": "RainbOS 0.2",
  "minimum_installer_version": "0.2.0",
  "api": "1.8",
  "compatibility": {
    "target": "ipod-4g-mono",
    "retailos": "3.1.1",
    "apple_firmware": "Firmware-4.3.1.1",
    "apple_firmware_sha256": "5b5ce4e5…"
  },
  "core": {"name": "RainbOS", "description": "Safe start, EQ fixes, …"},
  "components": {
    "core": {
      "format": "rainbos-core-patch-v1",
      "files": {"patch": {"name": "rainbos-core.json", "size": 91274, "sha256": "9e7d7f96…"}}
    }
  }
}
```

| Field | Meaning |
|---|---|
| `schema` | The manifest's format. An app refuses a schema it doesn't know. |
| `name` | Always "RainbOS". |
| `version` | The release's version, `X.Y.Z`, from the tag. Compare releases by it, as numbers. |
| `about` | What About's Version row shows once it is installed. |
| `minimum_installer_version` | The oldest app, `X.Y.Z`, that can install this release. An older app says it needs updating and installs nothing. |
| `api` | The extension API the core provides, `major.minor`, from `sdk/rainbos.h`. An extension in the catalog fits when its API major is the same and its minor is no newer. |
| `compatibility` | What the release applies to: the player (`ipod-4g-mono`), Apple's RetailOS version, and the name and SHA-256 of the Apple firmware file the patch is built against, which the person supplies. |
| `core` | The core's card for the selection screen: `name` and a one-line `description`. |
| `components` | What the release installs, by name. Each has a `format` and `files`, a map from a role to the file's `name` (the asset's name on the release), `size` in bytes and `sha256`. |

Schema 1 has one component, `core`, whose `patch` is the core's patch as `core/build.py` writes it: format 1, the
writes into Apple's `osos` with the SHA-256 of what each expects. Its `format` is `rainbos-core-patch-v<format>`.

An app installs a release this way: download the manifest, refuse an unknown `schema` or a
`minimum_installer_version` newer than itself, download each file a component lists by its `name`, and refuse any
whose size or SHA-256 differs. Nothing is written to the player until every file checks.

## Building a release

The release tools, `release.py` and `fetch_stock.py`, are in [rainbos-tools](https://github.com/rainbos-ipod/rainbos-tools),
checked out beside this repository. `--model ipod-4g-mono`, the default, picks this model: the manifest's name and
compatibility, the core's card and Apple's file; `--firmware` names this repository, or else `RAINBOS_FIRMWARE`, or
else `rainbos-4g` beside rainbos-tools.

`release.py --tag vX.Y.Z --stock Firmware-4.3.1.1` builds the folder the app reads locally,
`build/release/` in this repository, with the manifest beside `release.json`. `--core-only` leaves out the extensions and the record of
their versions; `--assets DIR` also writes the release's files, the manifest and what it lists and nothing else.
`--check-assets DIR` checks such a folder: every listed file is present with its size and SHA-256, and nothing
else is there.

The workflow `.github/workflows/release.yml` runs on a pushed `vX.Y.Z` tag on a macOS runner. It checks out this
repository and rainbos-tools side by side (the variables `RAINBOS_TOOLS_REPOSITORY` and `RAINBOS_TOOLS_REF` pick
another, and the secret `RAINBOS_TOOLS_TOKEN` reads it while it is private). Apple's firmware is never in the
repository: the workflow fetches it with rainbos-tools' `fetch_stock.py` from the URL in the repository secret
`RAINBOS_STOCK_URL`, with `RAINBOS_STOCK_TOKEN` as a bearer token when the location needs one (for a private
repository's release asset, use the asset's API URL and a token that can read it), and refuses a file whose SHA-256
is not `Firmware-4.3.1.1`'s. It builds, deletes the firmware, checks the assets and creates a draft release with
them, which the owner reviews and publishes. The app sees only published releases.

Each step runs on a Mac with clang, `lld` and `arm-none-eabi-binutils`, from this repository with rainbos-tools
beside it:

```sh
T=../rainbos-tools
python3 $T/test_release.py
python3 $T/fetch_stock.py --model ipod-4g-mono --url file://$HOME/ipod-research/4g-mono/stock/Firmware-4.3.1.1
python3 $T/release.py --model ipod-4g-mono --firmware . --tag v0.2.0 --stock build/stock/Firmware-4.3.1.1 --core-only \
    --assets build/release-assets
rm -rf build/stock
python3 $T/release.py --model ipod-4g-mono --check-assets build/release-assets
gh release create v0.2.0 build/release-assets/* --verify-tag --draft --title "RainbOS v0.2.0" --generate-notes
```
