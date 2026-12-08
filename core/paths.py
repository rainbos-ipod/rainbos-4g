"""Where the tests find Apple's firmware and the tools, and where the tests and release.py find the extensions
repository. Each path can be overridden by its variable; Apple's firmware is never in this repository. rainbow-emu
and rainbos-extensions are separate repositories, looked for beside this one."""

import os
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
HOME = Path.home()
STOCK = Path(os.environ.get("RAINBOW_STOCK", HOME / "ipod-research/4g-mono/stock/Firmware-4.3.1.1"))
EMU = Path(os.environ.get("RAINBOW_EMU", REPO.parent / "rainbow-emu/target/release/rainbow-emu"))
INSTALLER = Path(os.environ.get(
    "RAINBOW_INSTALLER", HOME / "code/rainbow-ipod-installer/src-tauri/target/release/rainbow-installer"))
TESTLIB = REPO / "tools/testlib/target/release/testlib"
# The extensions repository, rainbos-extensions, by default checked out beside this one. hello stays here.
EXTENSIONS = Path(os.environ.get("RAINBOS_EXTENSIONS", REPO.parent / "rainbos-extensions")).expanduser()
HELLO = REPO / "extensions/hello"


def extension_folders(extensions=EXTENSIONS):
    """Every first-party extension's folder, hello and the extensions repository's, by name."""
    return sorted([HELLO, *(p.parent for p in extensions.glob("*/extension.json"))], key=lambda p: p.name)
