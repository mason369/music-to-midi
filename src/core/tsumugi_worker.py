"""Run the official Tsumugi-Chords whole-song recipe in an isolated process."""

from __future__ import annotations

import argparse
import json
import os
import sys
import traceback
from dataclasses import asdict
from pathlib import Path
from typing import Optional, Sequence

from src.utils.tsumugi_runtime import (
    CHECKPOINT_SHA256,
    RECIPE_ID,
    SOURCE_REVISION,
    get_tsumugi_runtime,
)

# The desktop compositor, the parent window and the parent's residual CUDA
# context all keep running while this worker holds the device.  A fixed
# percentage of the card is not a usable reserve for that: on a 7.93 GiB laptop
# device 0.6 capped the worker at 4.76 GiB, which sits below the official
# whole-song working set, and the recipe failed on a 16 MiB request while the
# device still reported 1.29 GiB free.  Reserve an absolute amount instead so
# small devices keep their headroom, and keep large devices inside the reviewed
# bounds.
MIN_MEMORY_RESERVE_BYTES = 1024**3
MAX_MEMORY_RESERVE_RATIO = 0.10
MIN_MEMORY_FRACTION = 0.50
MAX_MEMORY_FRACTION = 0.95
MEMORY_FRACTION_ENV = "MUSIC_TO_MIDI_TSUMUGI_MEMORY_FRACTION"


def chord_memory_fraction(
    total_memory: int, override: Optional[str] = None
) -> float:
    """Fraction of the assigned device the chord worker may allocate.

    ``override`` is the value of :data:`MEMORY_FRACTION_ENV`.  Out-of-range or
    unparsable values are ignored so a mistyped environment variable cannot
    remove the worker's bounds.
    """
    if override:
        try:
            requested = float(override)
        except (TypeError, ValueError):
            requested = 0.0
        if MIN_MEMORY_FRACTION <= requested <= MAX_MEMORY_FRACTION:
            return requested
    if total_memory <= 0:
        return MAX_MEMORY_FRACTION
    reserve = max(MIN_MEMORY_RESERVE_BYTES, int(total_memory * MAX_MEMORY_RESERVE_RATIO))
    fraction = (total_memory - reserve) / total_memory
    return max(MIN_MEMORY_FRACTION, min(MAX_MEMORY_FRACTION, fraction))


def chord_error_message(exc: BaseException) -> str:
    """Readable failure text; a CUDA OOM names the actionable cause."""
    message = str(exc)
    if "out of memory" not in message.lower():
        return message
    return (
        "CUDA out of memory while running Tsumugi-Chords chord analysis. "
        "Close applications that hold GPU memory and retry, or skip chord "
        "analysis on this device. Original error: " + message
    )


def failure_payload(exc: BaseException) -> dict:
    return {
        "ok": False,
        "error": chord_error_message(exc),
        "traceback": traceback.format_exc(),
    }


def failure_path(output: Optional[Path]) -> Optional[Path]:
    if output is None:
        return None
    return output.with_suffix(".error.json")


def write_failure(output: Optional[Path], exc: BaseException) -> None:
    """Persist the failure where the parent can read it and exit non zero.

    A frozen windowed executable turns an escaping exception into a blocking
    dialog and never exits, which leaves the parent polling until its own
    timeout expires.  The parent surfaces the worker log, so the traceback must
    reach a stream or file instead of a message box.  Both streams can be
    ``None`` in that build, so every write is guarded.
    """
    payload = failure_payload(exc)
    path = failure_path(output)
    if path is not None:
        try:
            path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
        except OSError:
            pass
    for stream in (sys.stderr, sys.stdout):
        if stream is None:
            continue
        try:
            stream.write(payload["traceback"] + "\n")
            stream.flush()
        except (OSError, ValueError):
            pass


def _transcribe_chords(audio: Path, output: Path) -> None:
    root = get_tsumugi_runtime()
    sys.path[:0] = [str(root / "Tsumugi-Chords"), str(root / "SheetSage2-Refined")]

    import torch
    from tsumugi_chords import HeadChords
    from tsumugi_chords.heads import FRAME_RATE

    if not torch.cuda.is_available() or torch.cuda.device_count() != 1:
        raise RuntimeError("Tsumugi-Chords requires one assigned CUDA device")
    torch.set_num_threads(4)
    total_memory = int(torch.cuda.get_device_properties(0).total_memory)
    fraction = chord_memory_fraction(total_memory, os.environ.get(MEMORY_FRACTION_ENV))
    torch.cuda.set_per_process_memory_fraction(fraction, 0)
    print(
        "Tsumugi-Chords memory fraction {:.3f} of {:.2f} GiB device memory".format(
            fraction, total_memory / 1024**3
        ),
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


def run_chord_worker(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--audio", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        _transcribe_chords(args.audio, args.output)
    except Exception as exc:
        write_failure(args.output, exc)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(run_chord_worker())
