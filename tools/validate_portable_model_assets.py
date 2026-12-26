"""Strict identity preflight for model assets embedded in portable builds.

This command validates only files that are already present.  It never downloads,
repairs, replaces, or falls back to another model.  ``build_portable.ps1`` runs it
once on the selected source directories and again on the staged bundle.
"""

from __future__ import annotations

import argparse
import importlib
import os
import sys
from importlib import metadata
from pathlib import Path
from typing import Sequence

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

import src.core.aria_amt_transcriber as aria_amt  # noqa: E402
import src.core.beat_this_tracker as beat_this  # noqa: E402
import src.core.bytedance_piano_transcriber as bytedance_piano  # noqa: E402
from src.core.dettato_transcriber import DETTATO_VERSION  # noqa: E402
import src.core.transkun_transcriber as transkun  # noqa: E402
import src.utils.dettato_downloader as dettato  # noqa: E402
import src.utils.musescore_runtime as musescore  # noqa: E402


def _require_directory(path: Path | str, *, label: str) -> Path:
    directory = Path(path).expanduser().resolve()
    if not directory.is_dir():
        raise RuntimeError(f"{label} directory is missing: {directory}")
    return directory


def _validate_aria_amt_assets(model_dir: Path) -> tuple[Path]:
    checkpoint = model_dir / aria_amt.ARIA_AMT_CHECKPOINT_NAME
    aria_amt.validate_aria_amt_checkpoint(checkpoint)
    return (checkpoint,)


def _validate_bytedance_piano_assets(model_dir: Path) -> tuple[Path]:
    checkpoint = model_dir / bytedance_piano.BYTEDANCE_PIANO_CHECKPOINT_NAME
    bytedance_piano.validate_bytedance_piano_checkpoint(checkpoint)
    return (checkpoint,)


def _validate_beat_this_assets(model_dir: Path) -> tuple[Path]:
    checkpoint = model_dir / beat_this.BEAT_THIS_CHECKPOINT_NAME
    beat_this.validate_beat_this_checkpoint(checkpoint)
    return (checkpoint,)


def _require_distribution_version(package_name: str, expected_version: str) -> str:
    try:
        installed_version = metadata.version(package_name)
    except metadata.PackageNotFoundError as exc:
        raise RuntimeError(
            f"Required portable runtime distribution is missing: {package_name}"
        ) from exc
    if installed_version != expected_version:
        raise RuntimeError(
            f"Portable runtime version mismatch for {package_name}: "
            f"expected {expected_version}, got {installed_version}"
        )
    return installed_version


def _require_runtime_available(label: str, unavailable_reason: str) -> None:
    if unavailable_reason:
        raise RuntimeError(f"{label} runtime identity validation failed: {unavailable_reason}")


def validate_portable_runtime_identities(
    *, musescore_executable: Path | str | None = None
) -> dict[str, str]:
    """Require exact package/source identities for every bundled runtime backend."""

    accelerator = os.environ.get("MUSIC_TO_MIDI_ACCELERATOR", "cuda").strip().lower()
    if accelerator not in {"cuda", "xpu"}:
        raise RuntimeError(
            "Unsupported portable accelerator for runtime identity validation: " f"{accelerator!r}"
        )

    beat_this_version = _require_distribution_version("beat-this", "1.1.0")
    dettato_version = _require_distribution_version("dettato", DETTATO_VERSION)

    runtime_modules = ["beat_this.inference", "dettato"]
    for module_name in runtime_modules:
        try:
            importlib.import_module(module_name)
        except Exception as exc:
            raise RuntimeError(f"Portable runtime import failed for {module_name}: {exc}") from exc

    _require_runtime_available("Aria-AMT", aria_amt.get_aria_amt_runtime_unavailable_reason())
    _require_runtime_available(
        "ByteDance Piano",
        bytedance_piano.ByteDancePianoTranscriber.get_unavailable_reason(),
    )
    _require_runtime_available("TransKun", transkun.TranskunTranscriber.get_unavailable_reason())
    if not transkun.TranskunTranscriber().is_model_available():
        raise RuntimeError(
            "TransKun packaged V2 resources failed exact size/SHA-256 identity validation"
        )
    if musescore_executable is None:
        musescore.validate_pinned_musescore_distribution()
    else:
        musescore.validate_pinned_musescore_distribution(musescore_executable)

    identities = {
        "beat-this": beat_this_version,
        "dettato": dettato_version,
        "aria-amt-source": aria_amt.ARIA_AMT_SOURCE_REVISION,
        "piano-transcription-inference": (bytedance_piano.BYTEDANCE_PIANO_PACKAGE_VERSION),
        "transkun": transkun.TRANSKUN_PACKAGE_VERSION,
        "musescore-studio": musescore.MUSESCORE_VERSION,
    }
    return identities


def validate_portable_model_assets(
    *,
    aria_amt_dir: Path | str,
    bytedance_piano_dir: Path | str,
    beat_this_dir: Path | str,
    dettato_dir: Path | str,
) -> dict[str, tuple[Path, ...]]:
    """Require every pinned portable model identity represented by these roots."""

    aria_amt_root = _require_directory(aria_amt_dir, label="Aria-AMT")
    bytedance_root = _require_directory(bytedance_piano_dir, label="ByteDance Piano")
    beat_this_root = _require_directory(beat_this_dir, label="Beat This final0")
    dettato_root = _require_directory(dettato_dir, label="Dettato")
    dettato.validate_dettato_weights(dettato_root)

    return {
        "aria_amt": _validate_aria_amt_assets(aria_amt_root),
        "bytedance_piano": _validate_bytedance_piano_assets(bytedance_root),
        "beat_this": _validate_beat_this_assets(beat_this_root),
        "dettato": tuple(
            dettato_root / stage.name / name
            for stage in dettato.STAGES
            for name, _, _ in stage.files
        ),
    }


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Validate pinned model identities for a portable build"
    )
    parser.add_argument("--aria-amt-dir", type=Path, required=True)
    parser.add_argument("--bytedance-piano-dir", type=Path, required=True)
    parser.add_argument("--beat-this-dir", type=Path, required=True)
    parser.add_argument("--dettato-dir", type=Path, required=True)
    parser.add_argument("--musescore-executable", type=Path)
    parser.add_argument("--label", default="portable model assets")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = _build_parser().parse_args(argv)
    try:
        validated = validate_portable_model_assets(
            aria_amt_dir=args.aria_amt_dir,
            bytedance_piano_dir=args.bytedance_piano_dir,
            beat_this_dir=args.beat_this_dir,
            dettato_dir=args.dettato_dir,
        )
        runtime_identities = validate_portable_runtime_identities(
            musescore_executable=args.musescore_executable
        )
    except Exception as exc:
        print(f"[error] {args.label} identity validation failed: {exc}", file=sys.stderr)
        return 1

    for group, paths in validated.items():
        print(f"[ok] {group}: {len(paths)} pinned artifact(s)")
    for package_name, identity in runtime_identities.items():
        print(f"[ok] runtime {package_name}: {identity}")
    print(f"[ok] {args.label} passed strict pinned identity validation")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
