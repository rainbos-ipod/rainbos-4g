"""Where the builds and tests find the shared tools, and where the tests find Apple's firmware, the emulator, the
installer and the extensions repository. Each path can be overridden by its variable; Apple's firmware is never in
this repository. rainbos-tools, rainbow-emu and rainbos-extensions are separate repositories, looked for beside this
one.

Importing this puts rainbos-tools on sys.path, so core/build.py and the tests can import its modules: build_ext,
models and toolchain. RAINBOS_TOOLS names a checkout somewhere else.

RAINBOW_DISK_FORMAT picks the format of every disk testlib builds: fat32 (the default), an MBR and FAT32, or hfs, an
Apple partition map and HFS+. Every suite runs on either; rainbos-tools' testlib/README.md has the layouts."""

import os
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
SDK = REPO / "sdk"
# The shared tools, rainbos-tools, by default checked out beside this repository.
TOOLS = Path(os.environ.get("RAINBOS_TOOLS", REPO.parent / "rainbos-tools")).expanduser().resolve()
if not (TOOLS / "build_ext.py").is_file():
    sys.exit(f"{TOOLS} is not rainbos-tools: check out https://github.com/rainbos-ipod/rainbos-tools beside this "
             "repository, or name it with RAINBOS_TOOLS")
if str(TOOLS) not in sys.path:
    sys.path.insert(0, str(TOOLS))
# This repository's model, by its id in rainbos-tools' models.py.
MODEL = "ipod-4g-mono"
# The extension builder's command after the interpreter, building against this repository's sdk/:
# run(sys.executable, *BUILD_EXT, "--stock", STOCK, "--out", OUT, FOLDER).
BUILD_EXT = (TOOLS / "build_ext.py", "--model", MODEL, "--firmware", REPO)
HOME = Path.home()
STOCK = Path(os.environ.get("RAINBOW_STOCK", HOME / "ipod-research/4g-mono/stock/Firmware-4.3.1.1"))
EMU = Path(os.environ.get("RAINBOW_EMU", REPO.parent / "rainbow-emu/target/release/rainbow-emu"))
INSTALLER = Path(os.environ.get(
    "RAINBOW_INSTALLER", HOME / "code/rainbos-ipod-installer/src-tauri/target/release/rainbow-installer"))
TESTLIB = TOOLS / "testlib/target/release/testlib"
# The extensions repository, rainbos-extensions, by default checked out beside this one. hello stays here.
EXTENSIONS = Path(os.environ.get("RAINBOS_EXTENSIONS", REPO.parent / "rainbos-extensions")).expanduser()
HELLO = REPO / "extensions/hello"
# The format of testlib's disks, read by testlib itself; a test looks at it only where the formats differ.
DISK_FORMAT = os.environ.get("RAINBOW_DISK_FORMAT") or "fat32"


def extension_folders(extensions=EXTENSIONS):
    """Every first-party extension's folder for the 4G mono, hello and the extensions repository's, by name: those
    whose extension.json's `models` lists ipod-4g-mono, and those with no `models`, which are the 4G mono's only.
    A release takes the same ones, through rainbos-tools' release.py."""
    from release import extension_folders as for_model
    return for_model(REPO, extensions, MODEL)
