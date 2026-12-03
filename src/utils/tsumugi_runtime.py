"""Verified Tsumugi-Chords source, decoder and SheetSage2-Refined beat/key resources."""

from __future__ import annotations

import hashlib
import json
import shutil
import tempfile
import urllib.request
import zipfile
from pathlib import Path

from src.utils.runtime_paths import get_resource_path

SOURCE_REVISION = "755b1e2a3838853c66321dfe29a5fc2c7bf0c325"
CHECKPOINT_SHA256 = "6b62daef6d164ca433486abdda1b74a5e513c48297a4f57e0e19fdf536c0ee0a"
# Snapshot fingerprint includes both source trees, both model revisions and decoder tables.
RECIPE_ID = "tsumugi-chords-acd7a8f33f93-v1"


def resource_manifest() -> dict:
    return json.loads(
        get_resource_path("resources/tsumugi-chords.json").read_text(encoding="utf-8")
    )


def validate_tsumugi(root: Path) -> Path:
    root = Path(root).resolve()
    for folder, component in resource_manifest().items():
        for name, expected in component["files"].items():
            path = root / folder / name
            with path.open("rb") as stream:
                actual = hashlib.file_digest(stream, "sha256").hexdigest()
            if actual != expected:
                raise ValueError(f"Tsumugi-Chords resource identity mismatch: {folder}/{name}")
    return root


def tsumugi_cache_dir() -> Path:
    return Path.home() / ".cache/music_ai_models/tsumugi-chords" / RECIPE_ID


def get_tsumugi_runtime() -> Path:
    bundled = get_resource_path("models/tsumugi-chords")
    try:
        return validate_tsumugi(bundled if bundled.is_dir() else tsumugi_cache_dir())
    except FileNotFoundError as exc:
        raise RuntimeError(
            f"Tsumugi-Chords resources missing: {exc.filename}. Run python download_tsumugi_model.py"
        ) from exc


def prepare_tsumugi() -> Path:
    from huggingface_hub import hf_hub_download

    target = tsumugi_cache_dir()
    if target.exists():
        return validate_tsumugi(target)
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="prepare-", dir=target.parent) as work:
        work = Path(work)
        stage = work / "bundle"
        for folder, component in resource_manifest().items():
            repo, revision = component["repo"], component["revision"]
            if folder in {"chords", "keys"}:
                for name in component["files"]:
                    cached = hf_hub_download(repo, name, revision=revision)
                    dest = stage / folder / name
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copyfile(cached, dest)
            else:
                url = f"https://codeload.github.com/{repo}/zip/{revision}"
                archive = work / f"{folder}.zip"
                with urllib.request.urlopen(url, timeout=90) as response, archive.open("wb") as out:
                    shutil.copyfileobj(response, out)
                with zipfile.ZipFile(archive) as source:
                    for name in component["files"]:
                        dest = stage / folder / name
                        dest.parent.mkdir(parents=True, exist_ok=True)
                        dest.write_bytes(source.read(f"{folder}-{revision}/{name}"))
        validate_tsumugi(stage)
        try:
            stage.rename(target)
        except OSError:
            if not target.is_dir():
                raise
            return validate_tsumugi(target)
    return target
