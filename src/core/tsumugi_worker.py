"""Run the official Tsumugi-Chords whole-song recipe in an isolated process."""

from __future__ import annotations

import argparse
import json
import os
import sys
from dataclasses import asdict
from pathlib import Path

from src.utils.tsumugi_runtime import (
    CHECKPOINT_SHA256,
    RECIPE_ID,
    SOURCE_REVISION,
    get_tsumugi_runtime,
)


def run_chord_worker(argv=None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--audio", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)
    root = get_tsumugi_runtime()
    sys.path[:0] = [str(root / "Tsumugi-Chords"), str(root / "SheetSage2-Refined")]

    import torch
    from tsumugi_chords import HeadChords
    from tsumugi_chords.heads import FRAME_RATE

    if not torch.cuda.is_available() or torch.cuda.device_count() != 1:
        raise RuntimeError("Tsumugi-Chords requires one assigned CUDA device")
    torch.set_num_threads(4)
    torch.cuda.set_per_process_memory_fraction(0.6, 0)
    tracker = HeadChords.load(root / "chords", device="cuda:0", keys_model=root / "keys")
    result = tracker.transcribe(args.audio)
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
    args.output.write_text(json.dumps(record, ensure_ascii=False), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(run_chord_worker())
