#!/usr/bin/env python3
"""Builds a RainbOS 4G release from a vX.Y.Z tag: the folder the installer reads, and its manifest.

    python3 tools/release.py --tag v0.2.0 --stock Firmware-4.3.1.1 [--out build/release] [--record FILE]
                             [--extensions DIR | --core-only] [--minimum-app 0.2.0] [--assets DIR]
    python3 tools/release.py --check-assets DIR

The tag gives the release's version, X.Y.Z; About shows "RainbOS X.Y", which must fit in 4 characters (0.2, 1.10,
10.0). It builds the core and every extension: hello, in extensions/, and every extension in the extensions
repository, which --extensions names, or else RAINBOS_EXTENSIONS, or else rainbos-extensions beside this repository.
--core-only builds the core alone, leaves extensions/ empty and skips the record below; the release workflow uses
it, since the app takes extensions from the extensions catalog. It checks that each extension.json carries what the
installer's screen needs, and writes:

    release.json                 format, version ("X.Y"), and the core's card: its name and one line for the person
    rainbos-core.json            the core's patch, from core/build.py, with the release's version built in for
                                 the About screen, which reads "RainbOS X.Y"
    rainbos-4g-manifest.json     the firmware release's manifest, below
    extensions/<name>.rbx        each extension's container, from core/build_ext.py
    extensions/<name>.json       its extension.json, as written here

--assets DIR also writes the files a GitHub Release carries: the manifest and each file it lists, nothing else.
--check-assets DIR checks such a folder: every file the manifest lists is there with its size and SHA-256, and
there is no file it doesn't list. The workflow runs it before it uploads, so nothing else, Apple's firmware least of
all, reaches a release.

The manifest, rainbos-4g-manifest.json, is what the app reads first (docs/release-manifest.md has the full format):

    schema                       1; an app refuses a schema it doesn't know
    name                         "RainbOS"
    version                      "X.Y.Z", from the tag
    about                        what About's Version row shows: "RainbOS X.Y"
    minimum_installer_version    the oldest app, "X.Y.Z", that can install this release
    api                          the extension API the core provides, "major.minor" from sdk/rainbos.h
    compatibility                target "ipod-4g-mono", retailos "3.1.1", apple_firmware "Firmware-4.3.1.1" and
                                 apple_firmware_sha256, the Apple file the patch applies to
    core                         the core's card, as in release.json
    components                   core: format "rainbos-core-patch-v1" and files: patch: name, size, sha256

No extension is in the manifest: the app takes them from the extensions catalog.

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
import re
import shutil
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "core"))
from build import STOCK_SHA256  # noqa: E402
from build_ext import api_version, parse_version  # noqa: E402
from paths import EXTENSIONS, extension_folders  # noqa: E402

RECORD = REPO / "tools" / "release-record.json"
FORMAT = 1
CORE_CARD = {
    "name": "RainbOS",
    "description": "Safe start, EQ fixes, long audiobook fixes, memory fixes, and what every feature below needs.",
}
MENUS = ("Music", "Settings")

MANIFEST = "rainbos-4g-manifest.json"
SCHEMA = 1
# The oldest app that reads this manifest: 0.1.0 reads only a local folder, and the first app that downloads a
# release from GitHub (ticket 0146) is 0.2.0. Raise it when a release needs something a released app can't do.
MINIMUM_APP = "0.2.0"
COMPATIBILITY = {"target": "ipod-4g-mono", "retailos": "3.1.1", "apple_firmware": "Firmware-4.3.1.1",
                 "apple_firmware_sha256": STOCK_SHA256}
SEMVER_RE = re.compile(r"(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)")
# The About row's version holds 4 characters before Apple cuts the label "Version" (ticket 0115).
ABOUT_WIDTH = 4


def parse_tag(tag):
    """The full version, "X.Y.Z", and the one About shows, "X.Y", from a tag "vX.Y.Z"; ValueError otherwise."""
    m = SEMVER_RE.fullmatch(tag[1:]) if tag.startswith("v") else None
    if not m:
        raise ValueError(f"tag {tag!r} is not vX.Y.Z, such as v0.2.0")
    about = f"{m[1]}.{m[2]}"
    if len(about) > ABOUT_WIDTH:
        raise ValueError(f"tag {tag!r}: About would show {about!r}, wider than {ABOUT_WIDTH} characters")
    return tag[1:], about


def file_entry(path):
    data = path.read_bytes()
    return {"name": path.name, "size": len(data), "sha256": hashlib.sha256(data).hexdigest()}


def manifest(tag, folder, minimum_app=MINIMUM_APP, api=None, card=CORE_CARD):
    """The firmware release's manifest for the release folder `folder`, built from `tag`."""
    version, about = parse_tag(tag)
    if not SEMVER_RE.fullmatch(minimum_app or ""):
        raise ValueError(f"the oldest app {minimum_app!r} is not X.Y.Z, such as 0.2.0")
    patch = folder / "rainbos-core.json"
    patch_format = json.loads(patch.read_text())["format"]
    return {
        "schema": SCHEMA,
        "name": "RainbOS",
        "version": version,
        "about": f"RainbOS {about}",
        "minimum_installer_version": minimum_app,
        "api": api or "{}.{}".format(*api_version()),
        "compatibility": COMPATIBILITY,
        "core": card,
        "components": {
            "core": {"format": f"rainbos-core-patch-v{patch_format}", "files": {"patch": file_entry(patch)}},
        },
    }


def listed(m):
    """The names of the files a manifest lists."""
    return [f["name"] for component in m["components"].values() for f in component["files"].values()]


def write_assets(m, folder, assets):
    """Writes the manifest and the files it lists from `folder` to `assets`, a fresh folder."""
    if assets.exists():
        shutil.rmtree(assets)
    assets.mkdir(parents=True)
    for name in listed(m):
        shutil.copy(folder / name, assets / name)
    (assets / MANIFEST).write_text(json.dumps(m, indent=2, ensure_ascii=False) + "\n")


def check_assets(assets):
    """Why the folder `assets` can't be a GitHub Release's files, as a list; empty when it can."""
    path = assets / MANIFEST
    if not path.is_file():
        return [f"{MANIFEST} is missing"]
    m = json.loads(path.read_text())
    if m.get("schema") != SCHEMA:
        return [f"{MANIFEST}: schema {m.get('schema')!r} is not {SCHEMA}"]
    problems = []
    entries = {f["name"]: f for component in m["components"].values() for f in component["files"].values()}
    for name, entry in entries.items():
        file = assets / name
        if not file.is_file():
            problems.append(f"{name}: missing")
        elif file_entry(file) != entry:
            problems.append(f"{name}: its size or SHA-256 differs from the manifest's")
    for file in sorted(assets.iterdir()):
        if file.name != MANIFEST and file.name not in entries:
            problems.append(f"{file.name}: not in the manifest, so it can't go in a release")
    return problems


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
    ap.add_argument("--tag", help="the release's tag, vX.Y.Z; About shows RainbOS X.Y")
    ap.add_argument("--stock", type=Path, help="Apple's Firmware-4.3.1.1")
    ap.add_argument("--out", type=Path, default=REPO / "build" / "release")
    ap.add_argument("--record", type=Path, default=RECORD, help="the last release's versions and hashes")
    ap.add_argument("--extensions", type=Path, default=EXTENSIONS, help="the extensions repository")
    ap.add_argument("--core-only", action="store_true", help="build the core alone, without extensions or the record")
    ap.add_argument("--minimum-app", default=MINIMUM_APP, help="the oldest app that can install this release, X.Y.Z")
    ap.add_argument("--assets", type=Path, help="also write the files a GitHub Release carries here")
    ap.add_argument("--check-assets", type=Path, metavar="DIR", help="check a folder --assets wrote, and stop")
    a = ap.parse_args()

    if a.check_assets:
        problems = check_assets(a.check_assets)
        if problems:
            sys.exit(f"{a.check_assets} can't be released:\n  " + "\n  ".join(problems))
        print(f"{a.check_assets}: every file matches {MANIFEST}")
        return
    if not a.tag or not a.stock:
        ap.error("--tag and --stock are needed to build a release")
    try:
        _, about = parse_tag(a.tag)
        if not SEMVER_RE.fullmatch(a.minimum_app):
            raise ValueError(f"--minimum-app {a.minimum_app!r} is not X.Y.Z, such as 0.2.0")
    except ValueError as e:
        sys.exit(str(e))

    manifests = {}
    if not a.core_only:
        if not a.extensions.is_dir():
            sys.exit(f"{a.extensions} is not the extensions repository; name it with --extensions or "
                     "RAINBOS_EXTENSIONS, or pass --core-only")
        for folder in extension_folders(a.extensions):
            manifest_json = json.loads((folder / "extension.json").read_text())
            problem = check(manifest_json, folder)
            if problem:
                sys.exit(problem)
            manifests[manifest_json["name"]] = (folder, manifest_json)
        for name, (folder, manifest_json) in manifests.items():
            unknown = [c for c in manifest_json.get("conflicts", []) if c not in manifests]
            if unknown:
                sys.exit(f"{folder.name}: conflicts names {', '.join(unknown)}, which is not an extension here")

    # Its own build folders, so a release never picks up a container another run left in build/ext.
    work = REPO / "build" / "release-work"
    py = sys.executable
    subprocess.run([py, REPO / "core/build.py", "--stock", a.stock, "--version", about, "--out", work / "core"],
                   check=True)
    for folder, _ in manifests.values():
        subprocess.run([py, REPO / "core/build_ext.py", "--stock", a.stock, "--out", work / "ext", folder], check=True)

    built = {name: {"version": manifest_json["version"],
                    "sha256": hashlib.sha256((work / "ext" / f"{name}.rbx").read_bytes()).hexdigest()}
             for name, (_, manifest_json) in manifests.items()}
    if not a.core_only:
        record = json.loads(a.record.read_text()) if a.record.exists() else {}
        problems = unbumped(record, built)
        if problems:
            sys.exit("No release made, since a version must change with its extension:\n  " + "\n  ".join(problems))

    out = a.out
    if out.exists():
        shutil.rmtree(out)
    (out / "extensions").mkdir(parents=True)
    release = {"format": FORMAT, "version": about, "core": CORE_CARD}
    (out / "release.json").write_text(json.dumps(release, indent=2, ensure_ascii=False) + "\n")
    shutil.copy(work / "core" / "rainbos-core.json", out / "rainbos-core.json")
    for name, (folder, _) in manifests.items():
        shutil.copy(work / "ext" / f"{name}.rbx", out / "extensions" / f"{name}.rbx")
        shutil.copy(folder / "extension.json", out / "extensions" / f"{name}.json")
    m = manifest(a.tag, out, a.minimum_app)
    (out / MANIFEST).write_text(json.dumps(m, indent=2, ensure_ascii=False) + "\n")
    if a.assets:
        write_assets(m, out, a.assets)
        problems = check_assets(a.assets)
        if problems:
            sys.exit(f"{a.assets} can't be released:\n  " + "\n  ".join(problems))
    if not a.core_only:
        a.record.write_text(json.dumps(built, indent=2, sort_keys=True) + "\n")
    print(f"RainbOS {m['version']} (About: {m['about']}): the core and {len(manifests)} extensions; wrote {out}"
          + ("" if a.core_only else f" and {a.record}") + (f", and the release's files in {a.assets}" if a.assets else ""))


if __name__ == "__main__":
    main()
