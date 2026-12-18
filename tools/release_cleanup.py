"""Local post-publication housekeeping. Never follows links or guesses a project's roots."""
import hashlib
import json
import os
import re
import stat
from pathlib import Path

VERSION = r"(?:0|[1-9]\d*)\.(?:0|[1-9]\d*)\.(?:0|[1-9]\d*)"
FOLDER = re.compile(r"twistforge-(" + VERSION + r")-(?:verified|final)")


def plain(p):
    return not (p.is_symlink() or getattr(p.lstat(), "st_file_attributes", 0) & 1024)


def digest(p):
    with p.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def read(p):
    if not p.is_file() or not plain(p):
        raise ValueError(f"Missing or linked metadata: {p.name}")
    return json.loads(p.read_text(encoding="utf-8-sig"))


def publication(outputs, platform, version, brand="twistforge"):
    if not re.fullmatch(VERSION, version) or platform not in ("desktop", "mobile"):
        raise ValueError("Invalid version or platform")
    repo = f"{brand}-{platform}"
    meta = read(outputs / f"{repo}-{version}-published.json")
    url = f"https://github.com/pro-007-m/{repo}"
    if (meta["draft"] is not False or meta["public"] is not True or meta["repository"] != url
            or meta["release"] != f"{url}/releases/tag/v{version}"
            or not re.fullmatch("[0-9a-f]{40}", meta["commit"])):
        raise ValueError("No matching public release")
    return meta


def verified_file(record, name, path):
    return (path.is_file() and plain(path) and any(
        item["name"] == name and item["bytes"] == path.stat().st_size
        and item["url"] == record["repository"] + "/releases/download/" + record["release"].split("/")[-1] + "/" + name
        and item["sha256"] == digest(path) for item in record["files"]))


def matches(folder, version, commit):
    stem = "TwistForge-Desktop-" + version
    inventory = read(folder / (stem + ".payload.json"))
    if inventory["version"] != version or inventory["commit"] != commit:
        return None
    expected = inventory["files"]
    if not {"RG2.Desktop.exe", "data/index.html", "data/catalog.json"}.issubset(expected):
        return None
    root = folder / stem
    if not root.is_dir() or not plain(folder) or not plain(root):
        return None
    # Paths always come from the physical tree. Metadata is only used for comparison.
    files, dirs = [], [root]
    for directory in dirs:
        for p in directory.iterdir():
            if not plain(p):
                return None
            if p.is_dir():
                dirs.append(p)
                continue
            if (not stat.S_ISREG(p.stat().st_mode) or p.stat().st_nlink != 1
                    or expected.get(p.relative_to(root).as_posix()) != digest(p)):
                return None
            files.append(p)
    if len(files) != len(expected):
        return None
    return files, dirs


def cleanup(outputs, platform, version, commit, release_dir):
    outputs = Path(outputs).absolute()
    release_dir = Path(release_dir).absolute()
    if any(not plain(p) for p in [outputs, release_dir, *outputs.parents, *release_dir.parents]):
        raise ValueError("Linked output directory")
    record = publication(outputs, platform, version)
    desktop = platform == "desktop"
    stem = f"TwistForge-{platform.title()}-{version}"
    package = stem + ("-Setup-x64.exe" if desktop else ".apk")
    if record["commit"] != commit or not all(verified_file(record, name, release_dir / name)
            for name in (package, stem + "-Source.zip")):
        raise ValueError("Unverified release")
    # Only an exact copy of a verified asset in the separate download check area.
    cache = outputs / "twistforge-public-verification"
    if cache.is_dir() and cache != release_dir and plain(cache):
        copy = cache / package
        if verified_file(record, package, copy):
            copy.unlink()
    if not desktop:
        return
    for folder in outputs.iterdir():
        hit = FOLDER.fullmatch(folder.name)
        if not hit or not folder.is_dir() or not plain(folder):
            continue
        prior = hit[1]
        if tuple(map(int, prior.split("."))) >= tuple(map(int, version.split("."))):
            continue
        name = "TwistForge-Desktop-" + prior
        if not (folder / name).is_dir() or not (folder / (name + ".payload.json")).is_file():
            continue
        try:
            previous = publication(outputs, "desktop", prior)
            if not all(verified_file(previous, name + suffix, folder / (name + suffix))
                       for suffix in ("-Setup-x64.exe", "-Source.zip")):
                continue
            tree = matches(folder, prior, previous["commit"])
            if tree is None:
                continue
            files, dirs = tree
            # A running Windows executable is locked. Stop before touching its data.
            exe = folder / name / "RG2.Desktop.exe"
            exe.unlink()
            for item in files:
                if item != exe:
                    item.unlink()
            for directory in reversed(dirs):
                directory.rmdir()
            (folder / (name + ".payload.json")).unlink()
            print("Cleared previous verified build directory", name)
        except (KeyError, OSError, TypeError, ValueError) as error:
            print("Kept unverified or busy files in", folder.name, error)
