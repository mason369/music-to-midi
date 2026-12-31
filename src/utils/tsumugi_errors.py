"""Report chord worker failures even when the model module cannot be imported."""

import json
import sys
import traceback
from pathlib import Path

CUDA_DEVICE_ERROR = "Tsumugi-Chords requires one assigned CUDA device"


def chord_error_path(command) -> Path | None:
    """The parent and the windowed entry point share the worker's --output path."""
    try:
        return Path(command[command.index("--output") + 1]).with_suffix(".error.json")
    except (ValueError, IndexError):
        return None


def report_chord_failure(command, exc: Exception) -> int:
    # Letting an exception escape PyInstaller's windowed bootloader opens a
    # blocking dialog. Its standard streams can also be missing or redirected.
    try:
        message = str(exc) or type(exc).__name__
    except Exception:
        # Some model/driver exceptions format their text lazily.
        message = type(exc).__name__
    try:
        trace = "".join(traceback.format_exception(exc))
    except Exception:
        trace = f"{type(exc).__name__}: {message}\n"
    path = chord_error_path(command)
    if path is not None:
        payload = {"ok": False, "error": message, "traceback": trace}
        try:
            path.write_text(json.dumps(payload), encoding="utf-8")
        except (OSError, ValueError):
            pass

    # The parent merges stderr into stdout. Write the traceback only once.
    stream = sys.stderr if sys.stderr is not None else sys.stdout
    if stream is not None:
        try:
            stream.write(trace)
            stream.flush()
        except (OSError, ValueError):
            pass
    return 1
