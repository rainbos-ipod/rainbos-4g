#!/usr/bin/env python3
"""Builds a RainbOS 4G release folder, the folder the installer reads.

    python3 tools/release.py --stock Firmware-4.3.1.1 [--version 0.1] [--out build/release] [--record FILE]
                             [--extensions DIR]

It builds the core and every extension: hello, in extensions/, and every extension in the extensions repository,
which --extensions names, or else RAINBOS_EXTENSIONS, or else rainbos-extensions beside this repository. It checks
that each extension.json carries what the installer's screen needs, and writes:

    release.json                 format, version, and the core's card: its name and one line for the person
    rainbos-core.json            the core's patch, from core/build.py, with the release's version built in for
                                 the About screen, which reads "RainbOS 0.1"
    extensions/<name>.rbx        each extension's container, from core/build_ext.py
    extensions/<name>.json       its extension.json, as written here

An extension.json names the extension and its sources and hooks for the builder, and for the installer:

    version        "major.minor", starting at "1.0"; the builder puts it in the .rbx, and the installer updates an
                   installed extension whose version is older than the release's
    display_name   what the person sees, such as "Album Artists"
    description    one plain sentence about what it does
    where          where on the iPod the person finds it, such as "Music › Album Artists"
    menu_item      optional: {"menu", "after", "label"}, the item it adds to Music or Settings, after the item
                   labelled `after`, so the installer's preview can draw it
    developer      optional: true for an extension only developers want, such as hello; the installer hides it
    conflicts      optional: the names of extensions it can't run alongside

A version only helps if it changes with the code, so the tool keeps a record of the last release it made: each
extension's version and the SHA-256 of its .rbx, in tools/release-record.json, committed. It refuses a release
where an extension's .rbx differs from the record's but its version is the same, or where a version went down,
naming each, and then writes nothing. A developer who changes an extension bumps its version in extension.json:
the minor for a fix, the major for a change a person would notice. A change of compiler changes every .rbx; after
checking that nothing else changed, delete the record and run the tool again to make a new one.

The containers hold one Apple instruction per hook, so the folder is a build product: never commit it.
"""

import argparse
import hashlib
import json
import shutil
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "core"))
from build_ext import parse_version  # noqa: E402
from paths import EXTENSIONS, extension_folders  # noqa: E402

RECORD = REPO / "tools" / "release-record.json"
FORMAT = 1
CORE_CARD = {
    "name": "RainbOS",
    "description": "Safe start, EQ fixes, long audiobook fixes, memory fixes, and what every feature below needs.",
}
MENUS = ("Music", "Settings")


def check(manifest, folder):
    """Why an extension.json can't go in a release, or None."""
    if parse_version(manifest.get("version")) is None:
        return f"{folder.name}: extension.json needs version, \"major.minor\" such as \"1.0\""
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


def unbumped(record, built):
    """Why a release with these built extensions can't be made, given the last release's record: an extension whose
    .rbx changed while its version didn't, or whose version went down. Both map a name to its version and the
    SHA-256 of its .rbx. An extension the record doesn't have is new, so anything goes."""
    problems = []
    for name, now in sorted(built.items()):
        last = record.get(name)
        if not last:
            continue
        if parse_version(now["version"]) < parse_version(last["version"]):
            problems.append(f"{name}: version {now['version']} is older than {last['version']} in the last release")
        elif now["version"] == last["version"] and now["sha256"] != last["sha256"]:
            problems.append(f"{name}: its .rbx changed since the last release but its version is still "
                            f"{now['version']}; bump version in its extension.json")
    return problems


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--stock", type=Path, required=True, help="Apple's Firmware-4.3.1.1")
    ap.add_argument("--version", default="0.1", help="the release's version, as the installer shows it")
    ap.add_argument("--out", type=Path, default=REPO / "build" / "release")
    ap.add_argument("--record", type=Path, default=RECORD, help="the last release's versions and hashes")
    ap.add_argument("--extensions", type=Path, default=EXTENSIONS, help="the extensions repository")
    a = ap.parse_args()

    if not a.extensions.is_dir():
        sys.exit(f"{a.extensions} is not the extensions repository; name it with --extensions or RAINBOS_EXTENSIONS")
    folders = extension_folders(a.extensions)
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
    subprocess.run([py, REPO / "core/build.py", "--stock", a.stock, "--version", a.version, "--out", work / "core"],
                   check=True)
    for folder, _ in manifests.values():
        subprocess.run([py, REPO / "core/build_ext.py", "--stock", a.stock, "--out", work / "ext", folder], check=True)

    built = {name: {"version": manifest["version"],
                    "sha256": hashlib.sha256((work / "ext" / f"{name}.rbx").read_bytes()).hexdigest()}
             for name, (_, manifest) in manifests.items()}
    record = json.loads(a.record.read_text()) if a.record.exists() else {}
    problems = unbumped(record, built)
    if problems:
        sys.exit("No release made, since a version must change with its extension:\n  " + "\n  ".join(problems))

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
    a.record.write_text(json.dumps(built, indent=2, sort_keys=True) + "\n")
    print(f"RainbOS {a.version}: the core and {len(manifests)} extensions; wrote {out} and {a.record}")


if __name__ == "__main__":
    main()
