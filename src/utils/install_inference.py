"""Build project-local inference wheels from verified upstream archives.

Only pyproject.toml changes before the build. Never edit an installed distribution,
spoof direct_url.json or replace the platform's accelerator libraries.
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.metadata as metadata
import shutil
import subprocess
import sys
import tempfile
import tomllib
import urllib.request
import zipfile
from pathlib import Path

LOCAL_SUFFIX = "+mtm.1"
ARCHIVES = {
    "aria-amt": (
        "0.0.1",
        "https://github.com/EleutherAI/aria-amt/archive/a1ab73fc901d1759ec3bc173c146b3c6a3040261.zip",
        "e5b3aacf4c4d13e7a855b597340fccf29d37905fe2bcabb51918110db9dc713b",
    ),
    "muscriptor": (
        "0.4.0",
        "https://github.com/muscriptor/muscriptor/archive/8a1ef88672cc23c26619adaff37ec48d82c0b906.zip",
        "8011c13efa70b1bfe6cc7d7328306d8238978c38a247fa3c3d842f387bc6929e",
    ),
}


def _replace_once(text: str, old: str, new: str) -> str:
    if text.count(old) != 1:
        raise RuntimeError(f"Unexpected upstream packaging declaration: {old}")
    return text.replace(old, new, 1)


def _configure(name: str, text: str) -> str:
    version = ARCHIVES[name][0]
    project = tomllib.loads(text)["project"]
    if project["name"] != name or project["version"] != version:
        raise RuntimeError(f"Unexpected project identity for {name}")
    text = _replace_once(text, f'version = "{version}"', f'version = "{version}{LOCAL_SUFFIX}"')
    if name == "aria-amt":
        torch = metadata.version("torch")
        audio = metadata.version("torchaudio")
        if torch.split("+")[0] != audio.split("+")[0]:
            raise RuntimeError(f"PyTorch and torchaudio must match: {torch}, {audio}")
        text = _replace_once(text, '"torch>=2.3"', f'"torch=={torch}"')
        text = _replace_once(text, '"torchaudio <= 2.5"', f'"torchaudio=={audio}"')
        # The application pins and independently validates the ariautils commit.
        return _replace_once(
            text,
            '"ariautils @ git+https://github.com/EleutherAI/aria-utils.git"',
            '"ariautils==0.0.1"',
        )
    return _replace_once(text, '"numpy>=2 ;', '"numpy>=1.26.4,<2.5 ;')


def _build(name: str, work: Path, archive_dir: Path | None) -> Path:
    _, url, expected = ARCHIVES[name]
    archive = (archive_dir or work) / f"{name}.zip"
    if archive_dir is None:
        with urllib.request.urlopen(url, timeout=120) as response, archive.open("wb") as target:
            shutil.copyfileobj(response, target)
    with archive.open("rb") as fp:
        if hashlib.file_digest(fp, "sha256").hexdigest() != expected:
            raise RuntimeError(f"{name} archive SHA-256 mismatch")
    source = work / name
    with zipfile.ZipFile(archive) as package:
        package.extractall(source)
    (project,) = source.glob("*/pyproject.toml")
    project.write_text(_configure(name, project.read_text("utf-8")), "utf-8")
    wheels = source / "wheels"
    subprocess.run(
        [sys.executable, "-m", "pip", "wheel", "--no-deps", "-w", str(wheels), str(project.parent)],
        check=True,
    )
    (wheel,) = wheels.glob("*.whl")
    return wheel


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--archive-dir", type=Path, help="Verified upstream ZIPs named after the projects"
    )
    parser.add_argument("--only", choices=tuple(ARCHIVES))
    parser.add_argument(
        "--repair", action="store_true", help="Reinstall a damaged inference package"
    )
    args = parser.parse_args()
    names = [args.only] if args.only else list(ARCHIVES)
    with tempfile.TemporaryDirectory(prefix="mtm-inference-") as root:
        wheels = [_build(name, Path(root), args.archive_dir) for name in names]
        if args.repair and "aria-amt" in names:
            from src.core.aria_amt_transcriber import (
                ARIA_UTILS_SOURCE_REQUIREMENT,
                _get_aria_utils_runtime_unavailable_reason,
            )

            if _get_aria_utils_runtime_unavailable_reason():
                subprocess.run(
                    [
                        sys.executable,
                        "-m",
                        "pip",
                        "install",
                        "--no-deps",
                        "--force-reinstall",
                        ARIA_UTILS_SOURCE_REQUIREMENT,
                    ],
                    check=True,
                )
        # Let pip solve the real dependency graph using the installed stack.
        # No index means a conflict fails instead of replacing Torch or NumPy.
        pip = [sys.executable, "-m", "pip", "install", "--no-index"]
        if args.repair:
            subprocess.run([*pip, "--dry-run", *map(str, wheels)], check=True)
            pip.extend(["--force-reinstall", "--no-deps"])
        subprocess.run([*pip, *map(str, wheels)], check=True)
        for name in names:
            if metadata.version(name) != ARCHIVES[name][0] + LOCAL_SUFFIX:
                raise RuntimeError(f"Unexpected installed {name} version")


if __name__ == "__main__":
    main()
