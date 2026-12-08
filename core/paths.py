"""Where the tests find Apple's firmware and the tools. Each path can be overridden by its variable; Apple's
firmware is never in this repository. rainbow-emu is a separate repository, looked for beside this one."""

import os
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
HOME = Path.home()
STOCK = Path(os.environ.get("RAINBOW_STOCK", HOME / "ipod-research/4g-mono/stock/Firmware-4.3.1.1"))
EMU = Path(os.environ.get("RAINBOW_EMU", REPO.parent / "rainbow-emu/target/release/rainbow-emu"))
INSTALLER = Path(os.environ.get(
    "RAINBOW_INSTALLER", HOME / "code/rainbow-ipod-installer/src-tauri/target/release/rainbow-installer"))
TESTLIB = REPO / "tools/testlib/target/release/testlib"
