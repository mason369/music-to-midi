"""Stage only the pinned Dettato files for Windows and Linux portable builds."""

import argparse
import os
import shutil
from pathlib import Path
from tempfile import TemporaryDirectory

from src.utils.dettato_downloader import STAGES, validate_dettato_weights


def stage_assets(destination: Path, *, source: Path | None = None, hardlink: bool = False):
    root = validate_dettato_weights(source)
    destination.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=destination, prefix=".staging-") as tmp:
        for stage in STAGES:
            folder = destination / stage.name
            folder.mkdir(exist_ok=True)
            for name, _, _ in stage.files:
                src = (root / stage.name / name).resolve(strict=True)
                dst = folder / name
                if dst.exists() and dst.samefile(src):
                    continue
                # A previous build may share hard links with the model cache.
                # Replacing a directory entry keeps the original cache intact.
                candidate = Path(tmp) / name
                if hardlink and src.stat().st_dev == folder.stat().st_dev:
                    os.link(src, candidate)
                else:
                    shutil.copyfile(src, candidate)
                candidate.replace(dst)
    validate_dettato_weights(destination)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destination", type=Path)
    parser.add_argument("--source", type=Path)
    parser.add_argument("--hardlink", action="store_true")
    args = parser.parse_args()
    stage_assets(args.destination, source=args.source, hardlink=args.hardlink)
