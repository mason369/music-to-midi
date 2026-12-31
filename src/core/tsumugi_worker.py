"""Run the official Tsumugi-Chords whole-song recipe in an isolated process."""

from __future__ import annotations

import argparse
import json
import os
import sys
from dataclasses import asdict
from pathlib import Path

from src.utils.tsumugi_errors import CUDA_DEVICE_ERROR, report_chord_failure

GIB = 1024**3
MEMORY_FRACTION_ENV = "MUSIC_TO_MIDI_TSUMUGI_MEMORY_FRACTION"


def chord_memory_fraction(total_memory: int, override: str | None = None) -> float:
    """Give the whole-song model headroom without raising large cards' 60% cap."""
    if override:
        try:
            requested = float(override)
        except ValueError:
            pass
        else:
            if 0.5 <= requested <= 0.95:
                return requested
    if total_memory <= 0:
        return 0.6
    # On a 7.93 GiB laptop GPU, 60% (4.76 GiB) fails loading SheetSage2.
    # Allow up to 7 GiB while leaving 1 GiB for the desktop and parent.
    budget = min(7 * GIB, total_memory - GIB)
    return max(0.6, budget / total_memory)


def _transcribe_chords(audio: Path, output: Path) -> None:
    from src.utils.tsumugi_runtime import (
        CHECKPOINT_SHA256,
        RECIPE_ID,
        SOURCE_REVISION,
        get_tsumugi_runtime,
    )

    root = get_tsumugi_runtime()
    sys.path[:0] = [str(root / "Tsumugi-Chords"), str(root / "SheetSage2-Refined")]

    import torch
    from tsumugi_chords import HeadChords
    from tsumugi_chords.heads import FRAME_RATE

    if not torch.cuda.is_available() or torch.cuda.device_count() != 1:
        raise RuntimeError(CUDA_DEVICE_ERROR)
    torch.set_num_threads(4)
    total = torch.cuda.get_device_properties(0).total_memory
    fraction = chord_memory_fraction(total, os.environ.get(MEMORY_FRACTION_ENV))
    torch.cuda.set_per_process_memory_fraction(fraction, 0)
    print(
        f"Tsumugi-Chords CUDA | {total * fraction / GIB:.2f} / {total / GIB:.2f} GiB "
        f"({fraction:.1%})",
        flush=True,
    )
    tracker = HeadChords.load(root / "chords", device="cuda:0", keys_model=root / "keys")
    result = tracker.transcribe(audio)
    record = {
        "id": "tsumugi_chords",
        "name": "Tsumugi-Chords",
        "recipe": RECIPE_ID,
        "source_revision": SOURCE_REVISION,
        "checkpoint_sha256": CHECKPOINT_SHA256,
        "device": torch.cuda.get_device_name(),
        "visible_gpu": os.environ["CUDA_VISIBLE_DEVICES"],
        "torch_version": torch.__version__,
        "duration": result["duration"],
        "frame_seconds": 1 / FRAME_RATE,
        "beats": result["beats"],
        "downbeats": result["downbeats"],
        "keys": result["keys"],
        "segments": [asdict(chord) for chord in result["chords"]],
    }
    output.write_text(json.dumps(record, ensure_ascii=False), encoding="utf-8")


def run_chord_worker(argv=None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--audio", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    argv = sys.argv[1:] if argv is None else argv
    args = parser.parse_args(argv)
    try:
        _transcribe_chords(args.audio, args.output)
    except Exception as exc:
        return report_chord_failure(argv, exc)
    return 0


if __name__ == "__main__":
    sys.exit(run_chord_worker())
