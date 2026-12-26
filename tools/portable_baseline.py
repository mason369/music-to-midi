"""Read a previous public GPU release and verify every volume before extraction."""

from __future__ import annotations

import hashlib
import json
import re
import shutil
import subprocess
import tempfile
from pathlib import Path


def version(tag: str) -> tuple[int, ...]:
    if not re.fullmatch(r"v\d+\.\d+\.\d+", tag):
        raise ValueError(f"Invalid release version: {tag}")
    return tuple(map(int, tag[1:].split(".")))


def previous_release(repository: str, target: str) -> str:
    pages = json.loads(
        subprocess.check_output(
            [
                "gh",
                "api",
                f"repos/{repository}/releases?per_page=100",
                "--paginate",
                "--slurp",
            ]
        )
    )
    stable = [
        item["tag_name"]
        for page in pages
        for item in page
        if not item["draft"] and not item["prerelease"]
    ]
    candidates = [
        tag
        for tag in stable
        if re.fullmatch(r"v\d+\.\d+\.\d+", tag) and version(tag) < version(target)
    ]
    base = max(candidates, key=version)
    if version(base) < (1, 11, 0) or (target == "v1.12.0" and base != "v1.11.0"):
        raise ValueError(f"Unsupported base for {target}: {base}")
    return base


def volumes(release: dict, tag: str, platform: str) -> list[dict]:
    if release["draft"] or release["prerelease"] or release["tag_name"] != tag:
        raise ValueError("Expected the previous public stable release")
    windows = platform == "Windows"
    prefix = f"MusicToMidi-{platform}-GPU-Portable." + ("wim." if windows else "tar.gz.part")
    parts = sorted(
        (a for a in release["assets"] if a["name"].startswith(prefix)), key=lambda a: a["name"]
    )
    if not parts:
        raise ValueError(f"No {platform} portable volumes for {tag}")
    for i, part in enumerate(parts):
        suffix = f"{i+1:03}" if windows else chr(97 + i // 26) + chr(97 + i % 26)
        if (
            part["name"] != prefix + suffix
            or part["state"] != "uploaded"
            or not re.fullmatch("sha256:[a-f0-9]{64}", part.get("digest") or "")
            or part["size"] <= 0
        ):
            raise ValueError(f"Invalid or incomplete {platform} volumes for {tag}: {part['name']}")
    return parts


def download(repository: str, tag: str, part: dict, folder: Path) -> Path:
    path = folder / part["name"]
    print(f"Checking {tag} / {path.name}", flush=True)
    # Use the public asset URL. Never pass an authorization header to a redirect.
    subprocess.run(
        [
            "curl",
            "-fsSL",
            "--retry",
            "4",
            "--connect-timeout",
            "30",
            "--speed-limit",
            "1024",
            "--speed-time",
            "90",
            "--proto",
            "=https",
            "-o",
            str(path),
            f"https://github.com/{repository}/releases/download/{tag}/{path.name}",
        ],
        check=True,
    )
    with path.open("rb") as fh:
        checksum = hashlib.file_digest(fh, "sha256").hexdigest()
    if path.stat().st_size != part["size"] or f"sha256:{checksum}" != part["digest"]:
        raise ValueError(f"Previous release volume failed SHA-256: {path.name}")
    return path


def extract(repository: str, tag: str, platform: str, dest: Path) -> None:
    version(tag)
    if not re.fullmatch(r"[\w.-]+/[\w.-]+", repository):
        raise ValueError("Invalid repository")
    release = json.loads(
        subprocess.check_output(
            [
                "gh",
                "api",
                f"repos/{repository}/releases/tags/{tag}",
            ]
        )
    )
    parts = volumes(release, tag, platform)
    dest.mkdir()
    with tempfile.TemporaryDirectory(dir=dest.parent) as tmp:
        if platform == "Windows":
            paths = [download(repository, tag, p, Path(tmp)) for p in parts]
            subprocess.run(["7z", "x", "-y", "-bd", str(paths[0]), f"-o{dest}"], check=True)
        else:
            # Keep only one verified part on disk while tar restores links and modes.
            with subprocess.Popen(
                ["tar", "-xzp", "-C", str(dest), "-f", "-"], stdin=subprocess.PIPE
            ) as proc:
                with proc.stdin as stream:
                    for part in parts:
                        path = download(repository, tag, part, Path(tmp))
                        with path.open("rb") as source:
                            shutil.copyfileobj(source, stream, 1024 * 1024)
                        path.unlink()
                if proc.wait():
                    raise RuntimeError("Previous Linux release extraction failed")
