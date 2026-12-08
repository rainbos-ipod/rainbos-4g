#!/usr/bin/env python3
"""Fetches Apple's Firmware-4.3.1.1 for a release build from a private location, and checks its SHA-256.

    python3 tools/fetch_stock.py --url URL [--out build/stock/Firmware-4.3.1.1]

Apple's firmware is never in this repository, so the release workflow fetches it from wherever the RAINBOS_STOCK_URL
secret points: a private repository's release asset, a private bucket's signed URL, or any URL Python can open.
When RAINBOS_STOCK_TOKEN is set, it goes with the request as a bearer token, as a private GitHub asset needs (with
the asset's API URL and Accept: application/octet-stream, which this sends). A file:// URL works too, for a run on a
developer's machine. The file must hash to the SHA-256 core/build.py builds against; another file is deleted and the
run fails. The file goes under build/, which git ignores, and is never part of a release.
"""

import argparse
import hashlib
import os
import sys
import urllib.request
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "core"))
from build import STOCK_SHA256  # noqa: E402


def fetch(url, out, sha256, token=None):
    """Downloads url to out, or raises ValueError, leaving nothing at out, when it doesn't hash to sha256."""
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    request = urllib.request.Request(url, headers={"Accept": "application/octet-stream"})
    if token:
        request.add_header("Authorization", f"Bearer {token}")
    partial = out.with_name(out.name + ".part")
    digest = hashlib.sha256()
    try:
        with urllib.request.urlopen(request) as response, open(partial, "wb") as f:
            while chunk := response.read(1 << 16):
                digest.update(chunk)
                f.write(chunk)
        if digest.hexdigest() != sha256:
            raise ValueError(f"the file at the URL has SHA-256 {digest.hexdigest()}, not Apple's Firmware-4.3.1.1 "
                             f"({sha256})")
        partial.replace(out)
    finally:
        partial.unlink(missing_ok=True)


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--url", default=os.environ.get("RAINBOS_STOCK_URL"), help="where the firmware is")
    ap.add_argument("--out", type=Path, default=REPO / "build" / "stock" / "Firmware-4.3.1.1")
    a = ap.parse_args()
    if not a.url:
        sys.exit("No URL for Apple's firmware: pass --url or set RAINBOS_STOCK_URL")
    try:
        fetch(a.url, a.out, STOCK_SHA256, os.environ.get("RAINBOS_STOCK_TOKEN"))
    except (ValueError, OSError) as e:
        sys.exit(f"Apple's firmware not fetched: {e}")
    print(f"Fetched Apple's Firmware-4.3.1.1 to {a.out}")


if __name__ == "__main__":
    main()
