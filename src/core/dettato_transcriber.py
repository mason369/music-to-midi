"""Offline, cancellable adapter to KobiMusic's complete Dettato pipeline."""

from __future__ import annotations

import os
import threading
from contextlib import ExitStack
from pathlib import Path

from src.utils.dettato_downloader import validate_dettato_weights
from src.utils.gpu_utils import ensure_accelerator_runtime_compatibility, get_device
from src.utils.midi_output import clip_midi_to_duration

DETTATO_VERSION = "2.0.1"
_load_lock = threading.Lock()


def _runtime():
    import dettato

    if dettato.__version__ != DETTATO_VERSION:
        raise RuntimeError(
            f"Dettato {DETTATO_VERSION} required, found {dettato.__version__}"
        )
    return dettato


def unavailable_reason() -> str | None:
    try:
        _runtime()
        validate_dettato_weights()
    except Exception as exc:
        return f"Dettato {DETTATO_VERSION}: {exc} (python download_dettato_model.py)"
    return None


def _load_model(device: str):
    # The loader reads DETTATO_WEIGHTS once per stage. Restore the caller's
    # environment even if loading one stage fails.
    with _load_lock:
        runtime = _runtime()
        root = validate_dettato_weights()
        previous = os.environ.get("DETTATO_WEIGHTS")
        os.environ["DETTATO_WEIGHTS"] = str(root)
        try:
            return runtime.Dettato.from_pretrained(device)
        finally:
            if previous is None:
                os.environ.pop("DETTATO_WEIGHTS", None)
            else:
                os.environ["DETTATO_WEIGHTS"] = previous


def transcribe(audio_path: str, temporary_midi: Path, config, checkpoint, report):
    """Write staged MIDI and return instrument names and source-rate warnings."""
    checkpoint()
    device = get_device(config.use_gpu, config.gpu_device)
    ensure_accelerator_runtime_compatibility(device)
    model = _load_model(device)
    checkpoint()
    previous = 0.0

    def before_window(progress, key):
        def callback(_module, _inputs):
            nonlocal previous
            checkpoint()
            if progress > previous:
                previous = progress
                report(progress, key)

        return callback

    # Check cancellation on actual inference windows. The repairer's
    # candidates() path calls its embedding directly.
    with ExitStack() as stack:
        for network, progress, key in (
            (model.transcriber.model, 0.18, "dettato_notes"),
            (model.repairer.model.emb, 0.59, "dettato_repair"),
            (model.grouper.model, 0.72, "dettato_group"),
            (model.drums.kit, 0.82, "dettato_drums"),
        ):
            hook = network.register_forward_pre_hook(before_window(progress, key))
            stack.callback(hook.remove)
        result = model.transcribe(audio_path)
    checkpoint()
    warnings = []
    if isinstance(result.info.get("drums"), str):
        warnings.append("dettato_drums_skipped")
        report(0.88, "dettato_drums_skipped")
    # Keep the official GM programs, velocities and drum channel. The caller
    # replaces the 120 BPM reference with the project's tempo map.
    result.save_midi(str(temporary_midi))
    clip_midi_to_duration(temporary_midi, result.seconds, "Dettato")
    checkpoint()
    return [track.name for track in result.tracks if len(track.notes)], warnings
