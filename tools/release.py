#!/usr/bin/env python3
"""Builds a RainbOS 4G release folder, the folder the installer reads.

    python3 tools/release.py --stock Firmware-4.3.1.1 [--version 0.1] [--out build/release]

It builds the core and every extension in extensions/, checks that each extension.json carries what the
installer's screen needs, and writes:

    release.json                 format, version, and the core's card: its name and one line for the person
    rainbos-core.json            the core's patch, from core/build.py
    extensions/<name>.rbx        each extension's container, from core/build_ext.py
    extensions/<name>.json       its extension.json, as written here

An extension.json names the extension and its sources and hooks for the builder, and for the installer:

    display_name   what the person sees, such as "Album Artists"
    description    one plain sentence about what it does
    where          where on the iPod the person finds it, such as "Music › Album Artists"
    menu_item      optional: {"menu", "after", "label"}, the item it adds to Music or Settings, after the item
                   labelled `after`, so the installer's preview can draw it
    developer      optional: true for an extension only developers want, such as hello; the installer hides it
    conflicts      optional: the names of extensions it can't run alongside

The containers hold one Apple instruction per hook, so the folder is a build product: never commit it.
"""

import argparse
import json
import shutil
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
FORMAT = 1
CORE_CARD = {
    "name": "RainbOS",
    "description": "Safe start, EQ fixes, long audiobook fixes, memory fixes, and what every feature below needs.",
}
MENUS = ("Music", "Settings")


def check(manifest, folder):
    """Why an extension.json can't go in a release, or None."""
    for key in ("display_name", "description", "where"):
        if not isinstance(manifest.get(key), str) or not manifest[key].strip():
            return f"{folder.name}: extension.json needs {key}, a non-empty string"
    item = manifest.get("menu_item")
    if item is not None:
        if not isinstance(item, dict) or set(item) != {"menu", "after", "label"} or not all(
                isinstance(v, str) and v for v in item.values()):
            return f"{folder.name}: menu_item needs exactly menu, after and label, each a non-empty string"
        if item["menu"] not in MENUS:
            return f"{folder.name}: menu_item's menu is {item['menu']!r}, not one of {', '.join(MENUS)}"
    if not isinstance(manifest.get("developer", False), bool):
        return f"{folder.name}: developer is true or false"
    conflicts = manifest.get("conflicts", [])
    if not isinstance(conflicts, list) or not all(isinstance(c, str) for c in conflicts):
        return f"{folder.name}: conflicts is a list of extension names"
    return None


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--stock", type=Path, required=True, help="Apple's Firmware-4.3.1.1")
    ap.add_argument("--version", default="0.1", help="the release's version, as the installer shows it")
    ap.add_argument("--out", type=Path, default=REPO / "build" / "release")
    a = ap.parse_args()

    folders = sorted(p.parent for p in (REPO / "extensions").glob("*/extension.json"))
    manifests = {}
    for folder in folders:
        manifest = json.loads((folder / "extension.json").read_text())
        problem = check(manifest, folder)
        if problem:
            sys.exit(problem)
        manifests[manifest["name"]] = (folder, manifest)
    for name, (folder, manifest) in manifests.items():
        unknown = [c for c in manifest.get("conflicts", []) if c not in manifests]
        if unknown:
            sys.exit(f"{folder.name}: conflicts names {', '.join(unknown)}, which is not an extension here")

    # Its own build folders, so a release never picks up a container another run left in build/ext.
    work = REPO / "build" / "release-work"
    py = sys.executable
    subprocess.run([py, REPO / "core/build.py", "--stock", a.stock, "--out", work / "core"], check=True)
    for folder, _ in manifests.values():
        subprocess.run([py, REPO / "core/build_ext.py", "--stock", a.stock, "--out", work / "ext", folder], check=True)

    out = a.out
    if out.exists():
        shutil.rmtree(out)
    (out / "extensions").mkdir(parents=True)
    release = {"format": FORMAT, "version": a.version, "core": CORE_CARD}
    (out / "release.json").write_text(json.dumps(release, indent=2, ensure_ascii=False) + "\n")
    shutil.copy(work / "core" / "rainbos-core.json", out / "rainbos-core.json")
    for name, (folder, _) in manifests.items():
        shutil.copy(work / "ext" / f"{name}.rbx", out / "extensions" / f"{name}.rbx")
        shutil.copy(folder / "extension.json", out / "extensions" / f"{name}.json")
    print(f"RainbOS {a.version}: the core and {len(manifests)} extensions; wrote {out}")


if __name__ == "__main__":
    main()
