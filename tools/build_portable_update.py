"""Produce and test one offline update against an actual previous release."""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tarfile
import tempfile
import zipfile

from tools import portable_update as updater
from tools.portable_baseline import extract, version

VOLUME = 1900 * 1024 * 1024
HERE = Path(__file__).resolve().parent
WINDOWS = updater.WINDOWS
SYSTEM = updater.SYSTEM


def prepare(old_root, new_root, base, target, folder):
    if version(base) >= version(target):
        raise ValueError("The update must advance the version")
    print(f"Inventory: {base} -> {target} ({SYSTEM})", flush=True)
    old = updater.inventory(old_root)
    new = updater.inventory(new_root)
    manifest = {
        "format": 1,
        "platform": SYSTEM,
        "base": base,
        "target": target,
        "old": old,
        "new": new,
    }
    updater.validate(manifest)
    plan = updater.changes(old, new)
    if not plan:
        raise ValueError("No differences between the two releases")
    data = {}
    for name in plan:
        if name in new and new[name][0] != "link":
            data[new[name][0]] = new_root / name
    print(f"Changed paths: {len(plan)}, distinct payloads: {len(data)}", flush=True)
    with zipfile.ZipFile(folder / "payload.zip", "x", zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
        for digest, path in data.items():
            zf.write(path, digest)
    return manifest


def build_executable(work, folder, manifest):
    # Embed both signed-off inventories into this specific updater. No writable
    # sidecar controls which local files the updater may replace or remove.
    inventory = work / "inventory.json"
    inventory.write_text(json.dumps(manifest, separators=(",", ":")), encoding="utf-8")
    subprocess.run(
        [
            sys.executable,
            "-m",
            "PyInstaller",
            "--noconfirm",
            "--onefile",
            "--noupx",
            "--log-level",
            "WARN",
            "--name",
            "PortableUpdate",
            "--distpath",
            str(folder),
            "--workpath",
            str(work / "build"),
            "--specpath",
            str(work),
            "--add-data",
            f"{inventory}{os.pathsep}.",
            str(HERE / "portable_update.py"),
        ],
        check=True,
    )
    if WINDOWS:
        launcher = folder / "Update.cmd"
        launcher.write_text(
            (HERE / "update_windows.cmd").read_text("utf-8"), encoding="utf-8", newline="\r\n"
        )
    else:
        launcher = folder / "Update.sh"
        launcher.write_text(
            (HERE / "update_linux.sh").read_text("utf-8"), encoding="utf-8", newline="\n"
        )
        launcher.chmod(0o755)


def package(folder, output):
    if WINDOWS:
        with zipfile.ZipFile(output, "x") as zf:
            for path in folder.iterdir():
                zf.write(path, f"{folder.name}/{path.name}")
    else:
        with tarfile.open(output, "x:gz", compresslevel=1) as tf:
            tf.add(folder, arcname=folder.name)


def split_archive(path, limit=VOLUME):
    if path.stat().st_size <= limit:
        return [path]
    parts = []
    with path.open("rb") as source:
        while source.tell() < path.stat().st_size:
            part = path.with_name(f"{path.name}.{len(parts)+1:03}")
            remaining = limit
            with part.open("xb") as fp:
                while remaining:
                    chunk = source.read(min(1024**2, remaining))
                    if not chunk:
                        break
                    fp.write(chunk)
                    remaining -= len(chunk)
            parts.append(part)
    path.unlink()
    return parts


def smoke(parts, work, folder_name, root, expected, *, cli=True):
    if len(parts) > 1:
        path = work / "joined"
        with path.open("xb") as fp:
            for part in parts:
                with part.open("rb") as source:
                    shutil.copyfileobj(source, fp, 1024**2)
    else:
        path = parts[0]
    if WINDOWS:
        with zipfile.ZipFile(path) as zf:
            zf.extractall(root)
        command = ["cmd.exe", "/d", "/c", "Update.cmd", "--yes"]
    else:
        with tarfile.open(path) as tf:
            tf.extractall(root, filter="data")
        command = ["bash", "./Update.sh", "--yes"]
    for role in updater.roles(SYSTEM):
        (root / role / "runtime").mkdir(exist_ok=True)
        (root / role / "runtime" / "keep.txt").write_bytes(b"keep")
    subprocess.run(
        command, cwd=root / folder_name, check=True, stdin=subprocess.DEVNULL, timeout=2700
    )
    for role in updater.roles(SYSTEM):
        marker = root / role / "runtime" / "keep.txt"
        if marker.read_bytes() != b"keep":
            raise ValueError("User data changed during upgrade")
        marker.unlink()
    actual = updater.inventory(root)
    if actual != expected:
        paths = updater.changes(actual, expected)
        raise ValueError(f"Upgraded tree differs from full build: {paths[:10]}")
    app, backend, _ = updater.roles(SYSTEM)
    for name, record in expected.items():
        if name.startswith(app + "/_internal/") and record[0] != "link":
            other = backend + name[len(app) :]
            if expected.get(other) == record and not os.path.samefile(root / name, root / other):
                raise ValueError(f"Lost shared App/backend file: {name}")
    if cli:
        for role in (app, backend):
            executable = root / role / ("MusicToMidiCLI.exe" if WINDOWS else "MusicToMidiCLI")
            result = json.loads(
                subprocess.check_output([str(executable), "routes", "--json"], timeout=180)
            )
            if result.get("count") != 8 or len(result.get("routes", [])) != 8:
                raise ValueError(f"Upgraded CLI route check failed: {role}")
    print(f"Verified offline upgrade against all {len(actual)} paths and shared links.", flush=True)


def build_update(old_root, new_root, base, target, work, output, *, cli=True):
    name = f"MusicToMidi-{SYSTEM}-GPU-Update-{base}-to-{target}"
    folder = work / name
    folder.mkdir()
    manifest = prepare(old_root, new_root, base, target, folder)
    build_executable(work, folder, manifest)
    archive = output / (name + (".zip" if WINDOWS else ".tar.gz"))
    package(folder, archive)
    parts = split_archive(archive)
    smoke(parts, work, name, old_root, manifest["new"], cli=cli)
    for path in parts:
        print(f"{path.name}: {path.stat().st_size:,} bytes")
    return parts


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repository", required=True)
    parser.add_argument("--base", required=True)
    parser.add_argument("--target", required=True)
    args = parser.parse_args()
    if version(args.base) >= version(args.target):
        parser.error("Expected a previous stable release")
    output = Path.cwd()
    with tempfile.TemporaryDirectory(dir=output, prefix=".update-test-") as temp:
        work = Path(temp)
        previous = work / "previous"
        extract(args.repository, args.base, SYSTEM, previous)
        build_update(previous, output / "dist", args.base, args.target, work, output)


if __name__ == "__main__":
    main()
