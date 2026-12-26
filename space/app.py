"""
Music to MIDI - Gradio Web 界面
视觉风格对齐 PyQt6 桌面版暗色主题。
"""

import atexit
import importlib
import json
import logging
import math
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from copy import deepcopy
from pathlib import Path

sys.setrecursionlimit(3000)

APP_TEMP_DIR = tempfile.gettempdir()
os.environ["TF_CPP_MIN_LOG_LEVEL"] = "3"
os.environ["ABSL_MIN_LOG_LEVEL"] = "3"
os.environ["NUMBA_CACHE_DIR"] = os.path.join(APP_TEMP_DIR, "numba_cache")
os.environ["MPLCONFIGDIR"] = os.path.join(APP_TEMP_DIR, "matplotlib")

APP_DIR = os.path.dirname(os.path.abspath(__file__))


def _resolve_space_project_layout(app_dir: str) -> tuple[str, Path, tuple[Path, ...]]:
    """Resolve only the HF-root or repository-parent source layouts."""

    app_root = Path(app_dir).resolve()
    candidates = (
        ("hf-root", app_root),
        ("repository-parent", app_root.parent),
    )
    required_paths = (
        Path("src") / "__init__.py",
        Path("src") / "core" / "muscriptor_transcriber.py",
    )
    complete_roots = []
    incomplete_layouts = []
    for layout_name, root in candidates:
        present = [relative for relative in required_paths if (root / relative).is_file()]
        if len(present) == len(required_paths):
            complete_roots.append((layout_name, root))
        elif present:
            missing = [str(relative) for relative in required_paths if relative not in present]
            incomplete_layouts.append(f"{layout_name}={root}: missing {missing}")

    if incomplete_layouts:
        raise RuntimeError(
            "Incomplete controlled Space project layout detected: " + "; ".join(incomplete_layouts)
        )
    if not complete_roots:
        checked = ", ".join(f"{name}={root}" for name, root in candidates)
        raise RuntimeError(
            "Space project sources were not found in either controlled layout: " + checked
        )

    selected_name, selected_root = complete_roots[0]
    return selected_name, selected_root, tuple(root for _name, root in complete_roots)


SPACE_PROJECT_LAYOUT, PROJECT_ROOT, CONTROLLED_PROJECT_ROOTS = _resolve_space_project_layout(
    APP_DIR
)
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))


LOG_FILE = os.path.join(APP_TEMP_DIR, "midi_process.log")

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("music-to-midi-web")
for _logger_name in ("music-to-midi-web", "src.core", "src.utils"):
    _startup_logger = logging.getLogger(_logger_name)
    for _existing_handler in list(_startup_logger.handlers):
        _handler_path = getattr(_existing_handler, "filename", None)
        _is_legacy_ui_handler = (
            _existing_handler.__class__.__name__ == "_RobustFileHandler"
            and _handler_path == LOG_FILE
        )
        if (
            getattr(_existing_handler, "_music_to_midi_ui_log_handler", False)
            or _is_legacy_ui_handler
        ):
            _startup_logger.removeHandler(_existing_handler)
            _existing_handler.close()

SPACE_OUTPUT_RETENTION_SECONDS = int(
    os.environ.get("MUSIC_TO_MIDI_SPACE_OUTPUT_RETENTION_SECONDS", "86400")
)
if SPACE_OUTPUT_RETENTION_SECONDS <= 0:
    raise RuntimeError("MUSIC_TO_MIDI_SPACE_OUTPUT_RETENTION_SECONDS must be positive")

SPACE_OUTPUT_PARENT = Path(APP_TEMP_DIR) / "music-to-midi-space-results"
SPACE_OUTPUT_PARENT.mkdir(parents=True, exist_ok=True)
SPACE_OUTPUT_INSTANCE = Path(
    tempfile.mkdtemp(prefix=f"instance-{os.getpid()}-", dir=SPACE_OUTPUT_PARENT)
).resolve()
SPACE_REQUEST_PREFIX = "request-"


def _remove_space_output_dir(output_dir: str | Path) -> None:
    """Remove one app-owned request directory and reject unsafe paths."""

    candidate = Path(output_dir).resolve()
    if candidate.parent != SPACE_OUTPUT_INSTANCE or not candidate.name.startswith(
        SPACE_REQUEST_PREFIX
    ):
        raise RuntimeError(f"Refusing to remove non-request Space output path: {candidate}")
    if candidate.exists():
        shutil.rmtree(candidate)


def _remove_stale_space_instance(instance_dir: str | Path) -> None:
    """Remove one expired sibling instance without touching the active instance."""

    candidate = Path(instance_dir).resolve()
    if (
        candidate.parent != SPACE_OUTPUT_PARENT.resolve()
        or candidate == SPACE_OUTPUT_INSTANCE
        or not candidate.name.startswith("instance-")
    ):
        raise RuntimeError(f"Refusing to remove non-stale Space instance path: {candidate}")
    if candidate.exists():
        shutil.rmtree(candidate)


def _cleanup_stale_space_outputs(*, now: float | None = None) -> None:
    """Delete expired results and crashed-process instances after the retention window."""

    cutoff = (time.time() if now is None else now) - SPACE_OUTPUT_RETENTION_SECONDS
    for candidate in SPACE_OUTPUT_INSTANCE.iterdir():
        if not candidate.is_dir() or not candidate.name.startswith(SPACE_REQUEST_PREFIX):
            continue
        try:
            modified_at = candidate.stat().st_mtime
        except OSError as exc:
            logger.error("Unable to inspect stale Space output %s: %s", candidate, exc)
            continue
        if modified_at >= cutoff:
            continue
        try:
            _remove_space_output_dir(candidate)
            logger.info("Removed expired Space output directory: %s", candidate)
        except OSError as exc:
            # An old download can still hold a file open on some platforms.  The
            # cleanup failure is recorded and retried on the next request.
            logger.error("Unable to remove expired Space output %s: %s", candidate, exc)

    for instance_dir in SPACE_OUTPUT_PARENT.iterdir():
        if (
            not instance_dir.is_dir()
            or not instance_dir.name.startswith("instance-")
            or instance_dir.resolve() == SPACE_OUTPUT_INSTANCE
        ):
            continue
        try:
            latest_mtime = max(
                [instance_dir.stat().st_mtime]
                + [child.stat().st_mtime for child in instance_dir.iterdir()]
            )
        except OSError as exc:
            logger.error("Unable to inspect stale Space instance %s: %s", instance_dir, exc)
            continue
        if latest_mtime >= cutoff:
            continue
        try:
            _remove_stale_space_instance(instance_dir)
            logger.info("Removed expired Space instance directory: %s", instance_dir)
        except OSError as exc:
            logger.error("Unable to remove expired Space instance %s: %s", instance_dir, exc)


def _create_space_output_dir() -> str:
    _cleanup_stale_space_outputs()
    return tempfile.mkdtemp(prefix=SPACE_REQUEST_PREFIX, dir=SPACE_OUTPUT_INSTANCE)


def _cleanup_space_instance_at_exit() -> None:
    try:
        if SPACE_OUTPUT_INSTANCE.exists():
            shutil.rmtree(SPACE_OUTPUT_INSTANCE)
    except OSError as exc:
        logger.error("Unable to remove Space output instance at shutdown: %s", exc)


atexit.register(_cleanup_space_instance_at_exit)


class _RobustFileHandler(logging.Handler):
    def __init__(self, filename, encoding="utf-8"):
        super().__init__()
        self.filename = filename
        self.encoding = encoding

    def emit(self, record):
        try:
            msg = self.format(record)
            with open(self.filename, "a", encoding=self.encoding) as f:
                f.write(msg + "\n")
        except Exception:
            pass


_file_handler = _RobustFileHandler(LOG_FILE)
_file_handler.setFormatter(
    logging.Formatter("%(asctime)s [%(levelname)s] %(message)s", datefmt="%H:%M:%S")
)
_file_handler.setLevel(logging.INFO)
_file_handler._music_to_midi_ui_log_handler = True
for _name in ("music-to-midi-web", "src.core", "src.utils"):
    _target_logger = logging.getLogger(_name)
    for _existing_handler in list(_target_logger.handlers):
        _handler_path = getattr(_existing_handler, "filename", None)
        _is_legacy_ui_handler = (
            _existing_handler.__class__.__name__ == "_RobustFileHandler"
            and _handler_path == LOG_FILE
        )
        if (
            getattr(_existing_handler, "_music_to_midi_ui_log_handler", False)
            or _is_legacy_ui_handler
        ):
            _target_logger.removeHandler(_existing_handler)
            _existing_handler.close()
    _target_logger.addHandler(_file_handler)


def clear_logs():
    with open(LOG_FILE, "w", encoding="utf-8") as f:
        f.write("")


def read_logs():
    try:
        with open(LOG_FILE, "r", encoding="utf-8", errors="replace") as f:
            content = f.read().replace("\x00", "")
        lines = content.strip().split("\n")
        return "\n".join(lines[-50:]) if lines and lines[0] else ""
    except Exception as exc:
        return f"[read_logs error] {exc}"


try:
    import spaces
except ImportError as exc:
    # Match spaces.config.boolean exactly so a requested ZeroGPU deployment
    # never degrades into a CPU-only Space merely because the package is gone.
    if os.environ.get("SPACES_ZERO_GPU", "").strip().lower() in {"1", "t", "true"}:
        raise RuntimeError(
            "SPACES_ZERO_GPU is enabled but the required 'spaces' package is unavailable"
        ) from exc
    ZERO_GPU = False
    logger.info("Running without the optional spaces package")
else:
    from spaces.config import Config as SpacesConfig

    # The public Gradio handler intentionally performs admission and downloads
    # before calling our explicitly decorated GPU-only function. HF's optional
    # auto-wrapper would otherwise wrap the public handler in a default 60s GPU
    # window and bypass that boundary.
    spaces.disable_gradio_auto_wrap()
    ZERO_GPU = bool(SpacesConfig.zero_gpu)
    logger.info("ZeroGPU runtime enabled: %s", ZERO_GPU)


import gradio as gr
from gradio.components.base import Component

# The HTML result editor serves verified audio and MIDI from this instance only.
gr.set_static_paths(paths=[SPACE_OUTPUT_INSTANCE])

from src.gui.web.brand_assets import APP_ICON_PATH, app_icon_data_uri
from src.gui.web.edited_midi_preview import EditedMidiPreviewRegistry
from src.gui.web.form_values import normalize_optional_project_bpm
from src.gui.web.muscriptor_result_runtime import (
    build_muscriptor_result_html,
    muscriptor_result_head,
)
from src.gui.web.server_runtime import configure_uvicorn_websocket_protocol
from src.gui.web.sheet_music_export import SheetMusicExportRegistry
from src.gui.web.project_files import gradio_allowed_paths
from src.i18n.translator import Translator
from src.models.data_models import (
    MAX_MIDI_BPM,
    MAX_TEMPO_BPM,
    MIN_MIDI_BPM,
    MIN_TEMPO_BPM,
    Config,
    MultiInstrumentModel,
    MuscriptorModel,
    MuscriptorProcessingChain,
    ProcessingMode,
    ProcessingStage,
    TempoMode,
)
from src.models.muscriptor_instruments import (
    MUSCRIPTOR_INSTRUMENTS,
    muscriptor_instrument_label,
    validate_muscriptor_instruments,
)

_EDITED_MIDI_PREVIEWS = EditedMidiPreviewRegistry()
_SHEET_MUSIC_EXPORTS = SheetMusicExportRegistry()

SPACE_LANGUAGE = os.environ.get("MUSIC_TO_MIDI_LANGUAGE", "zh_CN")
if SPACE_LANGUAGE not in Translator.AVAILABLE_LANGUAGES:
    raise RuntimeError(f"Unsupported MUSIC_TO_MIDI_LANGUAGE: {SPACE_LANGUAGE}")
SPACE_TRANSLATOR = Translator(SPACE_LANGUAGE)


def st(key: str, **kwargs) -> str:
    return SPACE_TRANSLATOR.t(key, **kwargs)


def _normalize_json_schema_bool_nodes(schema):
    if isinstance(schema, dict):
        for key, value in list(schema.items()):
            if key == "additionalProperties" and isinstance(value, bool):
                schema[key] = {}
            else:
                _normalize_json_schema_bool_nodes(value)
    elif isinstance(schema, list):
        for item in schema:
            _normalize_json_schema_bool_nodes(item)
    return schema


_original_component_api_info = Component.api_info


def _patched_component_api_info(self):
    return _normalize_json_schema_bool_nodes(deepcopy(_original_component_api_info(self)))


Component.api_info = _patched_component_api_info


MODE_IDS = (
    ProcessingMode.SMART.value,
    ProcessingMode.DETTATO.value,
    ProcessingMode.PIANO_TRANSKUN.value,
    ProcessingMode.PIANO_TRANSKUN_V2_AUG.value,
    ProcessingMode.PIANO_ARIA_AMT.value,
    ProcessingMode.PIANO_BYTEDANCE_PEDAL.value,
)
MODE_LABELS = {mode_id: st(f"main.mode.{mode_id}") for mode_id in MODE_IDS}
MODE_CHOICES = [(MODE_LABELS[mode_id], mode_id) for mode_id in MODE_IDS]
TEMPO_MODE_CHOICES = [
    (st("main.tempo.adaptive"), TempoMode.ADAPTIVE.value),
    (st("main.tempo.fixed_auto"), TempoMode.FIXED_AUTO.value),
    (st("main.tempo.fixed_manual"), TempoMode.FIXED_MANUAL.value),
]
MULTI_INSTRUMENT_MODE_IDS = {
    ProcessingMode.SMART.value,
}
MUSCRIPTOR_INSTRUMENT_CHOICES = [
    (muscriptor_instrument_label(name, SPACE_LANGUAGE), name) for name in MUSCRIPTOR_INSTRUMENTS
]
MUSCRIPTOR_MODEL_CHOICES = [
    (st("main.engine.muscriptor_models.large"), MuscriptorModel.LARGE.value),
    (st("main.engine.muscriptor_models.medium"), MuscriptorModel.MEDIUM.value),
    (st("main.engine.muscriptor_models.small"), MuscriptorModel.SMALL.value),
]
MUSCRIPTOR_PROCESSING_CHAIN_CHOICES = [
    (
        st("main.engine.muscriptor_processing_chains.official"),
        MuscriptorProcessingChain.OFFICIAL.value,
    ),
    (
        st("main.engine.muscriptor_processing_chains.telknet"),
        MuscriptorProcessingChain.TELKNET.value,
    ),
]
STAGE_LABEL_KEYS = {
    ProcessingStage.PREPROCESSING: "preprocessing",
    ProcessingStage.TRANSCRIPTION: "transcription",
    ProcessingStage.SYNTHESIS: "synthesis",
    ProcessingStage.COMPLETE: "complete",
}

_DEFAULT_STAGE_KEYS = ("preprocessing", "transcription", "synthesis")


def _stage_keys_for_mode(mode: str) -> tuple[str, ...]:
    return _DEFAULT_STAGE_KEYS


from src.core.transcription_stream import live_note_progress
from src.gui.web.live_notes import ProgressRelay, note_preview_html, stream_job_events


def _ensure_progress_relay(progress):
    """Adapt any progress callable to the relay protocol, never dropping it."""
    if isinstance(progress, ProgressRelay):
        return progress
    if progress is None:
        return lambda value, desc="", stage_key=None, note_preview=None: None

    def _adapted(value, desc="", stage_key=None, note_preview=None):
        del stage_key  # gr.Progress and log-only callbacks have no stage slot.
        progress(value, desc=desc)

    return _adapted


def _progress_panel_html(
    mode: str,
    stage_key: str | None,
    fraction: float,
    message: str,
    *,
    finished: bool = False,
    failed: bool = False,
) -> str:
    stage_keys = _stage_keys_for_mode(mode)
    if stage_key in stage_keys:
        current_index = stage_keys.index(stage_key)
    elif finished or failed:
        current_index = len(stage_keys)
    else:
        current_index = 0
    percent = max(0, min(100, round(fraction * 100)))
    if finished:
        percent = 100
    bar_class = "progress-fill"
    if finished:
        bar_class += " finished"
    elif failed:
        bar_class += " failed"
    items = []
    for index, key in enumerate(stage_keys):
        label = st(f"main.progress.stages.{key}")
        if failed and index == current_index:
            css, icon = "failed", "✕"
        elif finished or index < current_index:
            css, icon = "done", "✓"
        elif index == current_index and (message or fraction > 0):
            css, icon = "current", "●"
        else:
            css, icon = "pending", "○"
        items.append(f'<span class="stage-item {css}"><i>{icon}</i>{label}</span>')
    shown_message = message or "--"
    return (
        '<div class="progress-current">'
        f"{st('main.progress.current')}: {shown_message}"
        f'<span class="progress-percent">{percent}%</span>'
        "</div>"
        f'<div class="progress-track"><div class="{bar_class}" style="width:{percent}%"></div></div>'
        f'<div class="progress-stages">{"".join(items)}</div>'
    )


def _stream_gpu_job(gpu_fn, args, mode: str, progress):
    """Run *gpu_fn* on a worker thread and stream live panel/status updates.

    Gradio only repaints the page when the request handler yields, and the
    desktop-style persistent progress panel needs real-time stage updates, so
    the blocking GPU call runs on a daemon thread and relays progress events
    through a queue back to this generator.
    """
    preview = None
    last_stage_key = None
    last_message = ""
    yield (
        gr.update(),
        f"{st('main.progress.current')}: --",
        gr.update(),
        _progress_panel_html(mode, None, 0.0, ""),
    )
    for kind, item in stream_job_events(lambda relay: gpu_fn(*args, progress=relay)):
        if kind == "progress":
            fraction, message, stage_key = item["fraction"], item["message"], item["stage"]
            preview = item.get("notes", preview)
            if stage_key:
                last_stage_key = stage_key
            last_message = message
            progress(fraction, desc=message)
            yield (
                gr.update(),
                f"{st('main.progress.current')}: {message}",
                gr.update(),
                _progress_panel_html(mode, last_stage_key, fraction, message)
                + note_preview_html(preview, st),
            )
        elif kind == "result":
            output_files, status_text, result_state = item
            yield (
                output_files,
                status_text,
                result_state,
                _progress_panel_html(mode, last_stage_key, 1.0, last_message, finished=True),
            )
            return
        else:
            exc = item
            yield (
                gr.update(),
                f"{st('status.error')}: {exc}",
                gr.update(),
                _progress_panel_html(mode, last_stage_key, 0.0, last_message, failed=True),
            )
            raise exc


def _require_active_request_dir(request_dir: str | Path) -> Path:
    candidate = Path(request_dir).resolve()
    if (
        candidate.parent != SPACE_OUTPUT_INSTANCE
        or not candidate.name.startswith(SPACE_REQUEST_PREFIX)
        or not candidate.is_dir()
    ):
        raise RuntimeError(f"Invalid or expired Space request directory: {candidate}")
    return candidate


def _require_owned_request_file(
    request_dir: str | Path,
    file_path: str | Path,
    label: str,
) -> Path:
    request_root = _require_active_request_dir(request_dir)
    candidate = Path(file_path).resolve()
    try:
        candidate.relative_to(request_root)
    except ValueError as exc:
        raise RuntimeError(
            f"{label} escapes the active Space request directory: {candidate}"
        ) from exc
    if not candidate.is_file() or candidate.stat().st_size <= 0:
        raise RuntimeError(f"{label} is missing or empty: {candidate}")
    return candidate


def _request_root_for_owned_path(path_value: str | Path) -> Path:
    candidate = Path(path_value).resolve()
    for parent in (candidate, *candidate.parents):
        if (
            parent.parent == SPACE_OUTPUT_INSTANCE
            and parent.name.startswith(SPACE_REQUEST_PREFIX)
            and parent.is_dir()
        ):
            return parent
    raise RuntimeError(f"Path does not belong to an active Space request: {candidate}")


def import_result_soundfont(token: str, path: str) -> str:
    try:
        return json.dumps(_EDITED_MIDI_PREVIEWS.import_soundfont_file(token, path), ensure_ascii=False)
    except Exception as exc:
        logger.error("SoundFont import failed: %s", exc)
        raise gr.Error(st("soundfont.failed", error=exc)) from exc


def render_edited_midi_preview(payload_json: str) -> str:
    """Render the exact server-side SoundFont audition for browser note edits."""

    started_at = time.perf_counter()
    try:
        rendered = _EDITED_MIDI_PREVIEWS.render(payload_json)
    except Exception as exc:
        logger.error("Edited browser MIDI preview failed: %s", exc)
        raise gr.Error(st("muscriptor_result.editor_audio_failed", error=exc)) from exc
    logger.info(
        "Edited browser MIDI preview ready: notes=%s duration=%.3fs elapsed=%.3fs digest=%s",
        rendered["noteCount"],
        rendered["duration"],
        time.perf_counter() - started_at,
        rendered["digest"],
    )
    return json.dumps(rendered, ensure_ascii=False)


def render_edited_midi_audio_export(payload_json: str) -> str:
    """Render and verify the selected WAV format for current browser MIDI notes."""

    started_at = time.perf_counter()
    try:
        rendered = _EDITED_MIDI_PREVIEWS.export_audio(payload_json)
    except Exception as exc:
        logger.error("Browser MIDI audio export failed: %s", exc)
        raise gr.Error(st("muscriptor_result.audio_export_failed", error=exc)) from exc
    logger.info(
        "Browser MIDI audio export ready: preset=%s frames=%s channels=%s "
        "elapsed=%.3fs digest=%s",
        rendered["presetId"],
        rendered["frames"],
        rendered["channels"],
        time.perf_counter() - started_at,
        rendered["digest"],
    )
    return json.dumps(rendered, ensure_ascii=False)


def render_edited_midi_stem_export(payload_json: str) -> str:
    """Render aligned per-instrument WAVs for current browser MIDI notes."""

    started_at = time.perf_counter()
    try:
        rendered = _EDITED_MIDI_PREVIEWS.export_stems(payload_json)
    except Exception as exc:
        logger.error("Browser MIDI stem audio export failed: %s", exc)
        raise gr.Error(st("muscriptor_result.stem_audio_export_failed", error=exc)) from exc
    logger.info(
        "Browser MIDI stem audio export ready: preset=%s members=%s frames=%s "
        "elapsed=%.3fs digest=%s",
        rendered["presetId"],
        rendered["memberCount"],
        rendered["frames"],
        time.perf_counter() - started_at,
        rendered["digest"],
    )
    return json.dumps(rendered, ensure_ascii=False)


def render_sheet_music_export(payload_json: str) -> str:
    """Engrave the browser's current edited MIDI into one request-owned ZIP."""

    started_at = time.perf_counter()
    try:
        rendered = _SHEET_MUSIC_EXPORTS.render(payload_json)
    except Exception as exc:
        logger.error("Browser sheet-music export failed: %s", exc)
        raise gr.Error(st("muscriptor_result.sheet_music_failed", error=exc)) from exc
    logger.info(
        "Browser sheet-music export ready: members=%s grid=%s elapsed=%.3fs digest=%s",
        rendered["memberCount"],
        rendered["quantizeGrid"],
        time.perf_counter() - started_at,
        rendered["digest"],
    )
    return json.dumps(rendered, ensure_ascii=False)


def _normalize_midi_result_state(
    raw_state,
    request_root: Path,
    *,
    expected_audio_path: str | Path,
) -> dict:
    """Validate one linked MIDI workbench before exposing its files to Gradio."""
    if not isinstance(raw_state, dict):
        raise RuntimeError("Linked MIDI result state must be a dictionary")
    if raw_state.get("kind") not in {"midi_result", "muscriptor_result"}:
        raise RuntimeError("Linked MIDI result state has an unsupported kind")
    audio_path = _require_owned_request_file(
        request_root,
        raw_state.get("audio_path", ""),
        "Linked MIDI source audio",
    )
    if audio_path != Path(expected_audio_path).resolve():
        raise RuntimeError("Linked MIDI result does not belong to its source WAV track")
    playback_audio_path = _require_owned_request_file(
        request_root,
        raw_state.get("playback_audio_path", ""),
        "Linked MIDI aligned original audio",
    )
    if playback_audio_path.suffix.lower() != ".wav":
        raise RuntimeError(
            "Linked MIDI aligned original audio must be an exact PCM WAV playback bus"
        )

    def owned_file(key: str, label: str) -> str:
        return str(
            _require_owned_request_file(
                request_root,
                raw_state.get(key, ""),
                label,
            )
        )

    raw_notes = raw_state.get("notes")
    if not isinstance(raw_notes, list) or not raw_notes:
        raise RuntimeError("Linked MIDI result does not contain playable notes")
    notes = []
    for raw_note in raw_notes:
        if not isinstance(raw_note, dict):
            raise RuntimeError("Linked MIDI note entries must be dictionaries")
        note = {
            "instrument": str(raw_note.get("instrument", "")).strip(),
            "pitch": int(raw_note.get("pitch", -1)),
            "velocity": int(raw_note.get("velocity", -1)),
            "start": float(raw_note.get("start", -1.0)),
            "end": float(raw_note.get("end", -1.0)),
            "program": int(raw_note.get("program", -1)),
            "is_drum": bool(raw_note.get("is_drum", False)),
            "track_index": int(raw_note.get("track_index", -1)),
            "channel": int(raw_note.get("channel", -1)),
        }
        if (
            not note["instrument"]
            or not 0 <= note["pitch"] <= 127
            or not 1 <= note["velocity"] <= 127
            or not math.isfinite(note["start"])
            or not math.isfinite(note["end"])
            or note["start"] < 0
            or note["end"] <= note["start"]
            or not 0 <= note["program"] <= 127
            or note["track_index"] < 0
            or not 0 <= note["channel"] <= 15
            or (note["is_drum"] and note["channel"] != 9)
            or (not note["is_drum"] and note["channel"] == 9)
        ):
            raise RuntimeError(f"Linked MIDI result contains an invalid note: {note!r}")
        notes.append(note)

    instrument_wavs = {}
    raw_instrument_wavs = raw_state.get("instrument_wavs")
    if not isinstance(raw_instrument_wavs, dict) or not raw_instrument_wavs:
        raise RuntimeError("Linked MIDI result does not contain instrument audio buses")
    for instrument, path in raw_instrument_wavs.items():
        instrument_name = str(instrument).strip()
        if not instrument_name:
            raise RuntimeError("Linked MIDI result contains an empty instrument id")
        instrument_wavs[instrument_name] = str(
            _require_owned_request_file(
                request_root,
                path,
                f"Linked MIDI instrument audio {instrument_name}",
            )
        )

    duration = float(raw_state.get("duration", 0.0))
    if not math.isfinite(duration) or duration <= 0:
        raise RuntimeError("Linked MIDI result has no playable duration")
    reference_bpm = float(raw_state.get("reference_bpm", 0.0))
    target_bpm = float(raw_state.get("target_bpm", 0.0))
    if (
        not math.isfinite(reference_bpm)
        or not MIN_MIDI_BPM <= reference_bpm <= MAX_MIDI_BPM
        or not math.isfinite(target_bpm)
        or not MIN_MIDI_BPM <= target_bpm <= MAX_MIDI_BPM
    ):
        raise RuntimeError(
            "Linked MIDI result contains an invalid BPM context: "
            f"reference={reference_bpm!r}, target={target_bpm!r}"
        )
    from src.core.midi_tempo import validated_midi_time_signature

    raw_time_signature = raw_state.get("time_signature", (4, 4))
    try:
        time_signature = validated_midi_time_signature(tuple(raw_time_signature))
    except (TypeError, ValueError) as exc:
        raise RuntimeError("Linked MIDI result contains an invalid time signature") from exc
    beat_times = [float(value) for value in raw_state.get("beat_times", [])]
    downbeats = [float(value) for value in raw_state.get("downbeats", [])]
    repeat_tempo_per_note_track = bool(raw_state.get("repeat_tempo_per_note_track", False))
    for label, marks in (("beat", beat_times), ("downbeat", downbeats)):
        if any(
            not math.isfinite(value) or value < 0.0 or (index > 0 and value <= marks[index - 1])
            for index, value in enumerate(marks)
        ):
            raise RuntimeError(f"Linked MIDI result contains an invalid {label} grid")
    if repeat_tempo_per_note_track and len(beat_times) < 2:
        raise RuntimeError("MuScriptor linked MIDI result is missing its Beat This grid")
    midi_path = owned_file("midi_path", "Linked MIDI file")
    preview_token = _EDITED_MIDI_PREVIEWS.require_matching(
        raw_state.get("preview_token"),
        request_dir=request_root,
        source_midi_path=midi_path,
        original_audio_path=audio_path,
    )
    sheet_token = _SHEET_MUSIC_EXPORTS.require_matching(
        raw_state.get("sheet_token"),
        request_dir=request_root,
        source_midi_path=midi_path,
    )
    return {
        "kind": "midi_result",
        "audio_path": str(audio_path),
        "playback_audio_path": str(playback_audio_path),
        "midi_path": midi_path,
        "selected_instruments": [str(item) for item in raw_state.get("selected_instruments", [])],
        "detected_instruments": [str(item) for item in raw_state.get("detected_instruments", [])],
        "notes": notes,
        "duration": duration,
        "reference_bpm": reference_bpm,
        "target_bpm": target_bpm,
        "fixed_tempo_reliable": raw_state.get("fixed_tempo_reliable"),
        "tempo_warning": raw_state.get("tempo_warning"),
        "time_signature": time_signature,
        "beat_times": beat_times,
        "downbeats": downbeats,
        "repeat_tempo_per_note_track": repeat_tempo_per_note_track,
        "transcription_wav": owned_file("transcription_wav", "Linked MIDI transcription audio"),
        "stereo_mix_wav": owned_file("stereo_mix_wav", "Linked MIDI stereo audio"),
        "instrument_wavs": instrument_wavs,
        "backend_label": str(raw_state.get("backend_label", "")).strip(),
        "source_track_name": str(raw_state.get("source_track_name", "")).strip(),
        "preview_api": "./api/render_edited_midi_preview",
        "audio_export_api": "./api/render_edited_midi_audio_export",
        "audio_stem_export_api": "./api/render_edited_midi_stem_export",
        "preview_token": preview_token,
        "sheet_api": "./api/render_sheet_music_export",
        "sheet_token": sheet_token,
    }


def _build_midi_result_state(
    result,
    audio_path: str | Path,
    output_dir: str | Path,
    *,
    backend_label: str,
    source_track_name: str = "",
    muscriptor_groups: bool = False,
    progress_callback=None,
) -> dict:
    """Build the shared playable MIDI workbench for any transcription backend."""
    from src.core.midi_tempo import (
        read_muscriptor_bar_offset_seconds,
        validated_midi_time_signature,
    )
    from src.core.muscriptor_result_assets import prepare_midi_playback_assets

    if result.beat_info is None:
        raise RuntimeError("The browser MIDI editor requires result beat information")
    reference_bpm = float(
        result.beat_info.source_bpm
        if result.beat_info.source_bpm is not None
        else result.beat_info.bpm
    )
    target_bpm = float(result.beat_info.bpm)
    time_signature = validated_midi_time_signature(result.beat_info.time_signature or (4, 4))
    playback_dir = Path(output_dir).resolve()
    playback_dir.mkdir(parents=True, exist_ok=True)
    from src.core.midi_timing import midi_timeline_manifest, write_project_tempo_map

    playback_midi_path = write_project_tempo_map(
        result.midi_path,
        playback_dir / "source-tempo-playback.mid",
        reference_bpm,
        reference_bpm,
        label="Browser source-tempo playback MIDI",
    )
    assets = prepare_midi_playback_assets(
        playback_midi_path,
        audio_path,
        playback_dir,
        progress_callback=progress_callback,
        muscriptor_groups=muscriptor_groups,
    )
    request_root = _request_root_for_owned_path(playback_dir)
    preview_token = _EDITED_MIDI_PREVIEWS.register(
        request_dir=request_root,
        source_midi_path=result.midi_path,
        original_audio_path=audio_path,
        reference_bpm=reference_bpm,
        muscriptor_groups=muscriptor_groups,
        duration_seconds=assets.duration,
    )
    sheet_token = _SHEET_MUSIC_EXPORTS.register(
        request_dir=request_root,
        source_midi_path=result.midi_path,
    )
    bar_offset_seconds = (
        read_muscriptor_bar_offset_seconds(playback_midi_path) if muscriptor_groups else 0.0
    )
    detected = list(dict.fromkeys(note.instrument for note in assets.notes))
    selected = list(result.selected_instruments) if muscriptor_groups else detected
    return {
        "kind": "midi_result",
        "timeline": midi_timeline_manifest(playback_midi_path, reference_bpm),
        "audio_path": str(Path(audio_path).resolve()),
        "playback_audio_path": str(assets.original_wav),
        "midi_path": str(Path(result.midi_path).resolve()),
        "selected_instruments": selected,
        "detected_instruments": detected,
        "notes": [
            {
                "instrument": note.instrument,
                "pitch": note.pitch,
                "velocity": note.velocity,
                "start": note.start,
                "end": note.end,
                "program": note.program,
                "is_drum": note.is_drum,
                "track_index": note.track_index,
                "channel": note.channel,
            }
            for note in assets.notes
        ],
        "duration": assets.duration,
        "reference_bpm": reference_bpm,
        "target_bpm": target_bpm,
        "fixed_tempo_reliable": result.beat_info.fixed_tempo_reliable,
        "tempo_warning": result.beat_info.tempo_warning,
        "time_signature": time_signature,
        "beat_times": (
            [float(value) + bar_offset_seconds for value in result.beat_info.beat_times]
            if muscriptor_groups
            else []
        ),
        "downbeats": (
            [float(value) + bar_offset_seconds for value in (result.beat_info.downbeats or [])]
            if muscriptor_groups
            else []
        ),
        "repeat_tempo_per_note_track": bool(muscriptor_groups),
        "transcription_wav": str(assets.transcription_wav),
        "stereo_mix_wav": str(assets.stereo_mix_wav),
        "instrument_wavs": {name: str(path) for name, path in assets.instrument_wavs.items()},
        "backend_label": str(backend_label),
        "source_track_name": str(source_track_name),
        "preview_api": "./api/render_edited_midi_preview",
        "audio_export_api": "./api/render_edited_midi_audio_export",
        "audio_stem_export_api": "./api/render_edited_midi_stem_export",
        "preview_token": preview_token,
        "sheet_api": "./api/render_sheet_music_export",
        "sheet_token": sheet_token,
    }


def _result_backend_label(config: Config) -> str:
    if config.processing_mode == ProcessingMode.SMART.value:
        return f"MuScriptor-{config.muscriptor_model}"
    return MODE_LABELS[config.processing_mode]


def ensure_muscriptor_runtime():
    """Install and strictly verify the pinned official MuScriptor source."""
    from src.utils.subprocess_utils import hidden_subprocess_kwargs
    from src.core.muscriptor_transcriber import (
        MUSCRIPTOR_SOURCE_COMMIT,
        MuscriptorTranscriber,
    )

    unavailable = MuscriptorTranscriber._runtime_unavailable_reason()
    if not unavailable:
        return
    logger.info("Installing pinned MuScriptor runtime: %s", unavailable)
    completed = subprocess.run(
        [
            sys.executable,
            "-m",
            "src.utils.install_inference",
            "--only",
            "muscriptor",
            "--repair",
        ],
        cwd=PROJECT_ROOT,
        check=False,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        encoding="utf-8",
        **hidden_subprocess_kwargs(),
        errors="replace",
    )
    if completed.stdout:
        logger.info("MuScriptor installer output:\n%s", completed.stdout.rstrip())
    if completed.returncode != 0:
        raise RuntimeError(
            "Pinned MuScriptor runtime installation failed "
            f"for commit {MUSCRIPTOR_SOURCE_COMMIT} (exit={completed.returncode})"
        )
    importlib.invalidate_caches()
    unavailable = MuscriptorTranscriber._runtime_unavailable_reason()
    if unavailable:
        raise RuntimeError(
            "Pinned MuScriptor installation completed but identity/API validation failed: "
            f"{unavailable}"
        )


def ensure_muscriptor_weights(model_size=MuscriptorModel.LARGE.value):
    """Download one gated, pinned checkpoint and verify its exact hashes."""
    from src.utils.muscriptor_downloader import download_muscriptor_model, get_muscriptor_artifact

    ensure_muscriptor_runtime()
    artifact = get_muscriptor_artifact(model_size)
    weights, config = download_muscriptor_model(model_size, printer=logger.info)
    logger.info("%s checkpoint ready: %s", artifact.display_name, weights)
    logger.info("%s config ready: %s", artifact.display_name, config)


def ensure_transkun_v2_aug_weights():
    """按需准备并校验 TransKun V2 Aug 官方 checkpoint。"""
    from download_transkun_v2_aug_model import download_transkun_v2_aug_model

    model_dir = download_transkun_v2_aug_model(printer=logger.info)
    logger.info("TransKun V2 Aug checkpoint ready: %s", model_dir)


def _aria_amt_runtime_available():
    from src.core.aria_amt_transcriber import get_aria_amt_runtime_unavailable_reason

    return get_aria_amt_runtime_unavailable_reason() == ""


def ensure_aria_amt_runtime():
    """Install the pinned Aria-AMT code without letting it replace Space PyTorch."""
    from src.utils.subprocess_utils import hidden_subprocess_kwargs
    from src.core.aria_amt_transcriber import (
        get_aria_amt_runtime_unavailable_reason,
    )

    if _aria_amt_runtime_available():
        return

    unavailable_reason = get_aria_amt_runtime_unavailable_reason()
    logger.info(
        "Building pinned Aria-AMT wheel because identity "
        "validation failed: %s",
        unavailable_reason,
    )
    completed = subprocess.run(
        [
            sys.executable,
            "-m",
            "src.utils.install_inference",
            "--only",
            "aria-amt",
            "--repair",
        ],
        cwd=PROJECT_ROOT,
        check=False,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        encoding="utf-8",
        **hidden_subprocess_kwargs(),
        errors="replace",
    )
    if completed.stdout:
        logger.info("Aria-AMT installer output:\n%s", completed.stdout.rstrip())
    if completed.returncode != 0:
        raise RuntimeError(
            f"Pinned Aria-AMT runtime installation failed (exit={completed.returncode})"
        )
    importlib.invalidate_caches()
    unavailable_reason = get_aria_amt_runtime_unavailable_reason()
    if unavailable_reason:
        raise RuntimeError(
            "Pinned Aria-AMT installation completed but source identity validation failed: "
            f"{unavailable_reason}"
        )


def ensure_aria_amt_weights():
    """确保 Aria-AMT 钢琴 checkpoint 已下载。"""
    from download_aria_amt_model import download_aria_model, is_aria_model_available

    ensure_aria_amt_runtime()
    if is_aria_model_available():
        logger.info("Aria-AMT checkpoint found")
        return

    logger.info("Aria-AMT checkpoint not found, downloading...")
    download_aria_model()
    logger.info("Aria-AMT checkpoint downloaded")


def ensure_bytedance_piano_weights():
    """确保 ByteDance Piano 带踏板 checkpoint 已下载。"""
    from download_bytedance_piano_model import (
        download_bytedance_piano_model,
        is_bytedance_piano_model_available,
    )

    if is_bytedance_piano_model_available():
        logger.info("ByteDance Piano checkpoint found")
        return

    logger.info("ByteDance Piano checkpoint not found, downloading...")
    download_bytedance_piano_model()
    logger.info("ByteDance Piano checkpoint downloaded")


def ensure_dettato_weights():
    from src.utils.dettato_downloader import download_dettato_model

    download_dettato_model(printer=logger.info)


def ensure_playback_soundfont():
    """Every route builds a playable MIDI result, including the first request."""
    from src.utils.muscriptor_soundfont_downloader import (
        download_muscriptor_soundfont,
        validate_muscriptor_soundfont,
    )

    try:
        validate_muscriptor_soundfont()
    except RuntimeError:
        download_muscriptor_soundfont(printer=logger.info)


def ensure_beat_this_weights():
    """Prepare and identity-check the only beat/downbeat model used by every route."""

    from download_beat_this_model import download_beat_this_model

    checkpoint = download_beat_this_model(printer=logger.info)
    logger.info("Beat This final0 checkpoint ready: %s", checkpoint)


def ensure_musescore_runtime():
    """Prepare the exact headless score renderer before accepting requests."""

    from src.utils.musescore_runtime import download_musescore_runtime

    executable = download_musescore_runtime(printer=logger.info)
    logger.info("MuseScore Studio sheet-music runtime ready: %s", executable)


# Install the pinned code before Gradio begins accepting concurrent requests.
# Failure is fatal and visible; it never downgrades the ZeroGPU PyTorch runtime.
ensure_aria_amt_runtime()

clear_logs()


def get_device_label():
    try:
        import torch

        if torch.cuda.is_available():
            return f"GPU ({torch.cuda.get_device_name(0)})"
        return "CPU"
    except Exception:
        return "CPU"


def _require_nonempty_output(path_value, label):
    if not path_value:
        raise RuntimeError(f"Missing required output path: {label}")
    path = Path(path_value)
    if not path.is_file() or path.stat().st_size <= 0:
        raise RuntimeError(f"Required output is missing or empty: {label}={path.resolve()}")
    return str(path)


def _validate_processing_outputs(result, config, request_dir):
    """Validate one direct-conversion MIDI before reporting success."""
    midi_path = _require_owned_request_file(
        request_dir,
        result.midi_path,
        "Direct-conversion MIDI",
    )
    return [str(midi_path)]


def _build_space_request_config(
    mode,
    muscriptor_model,
    muscriptor_instruments=None,
    custom_bpm=None,
    tempo_mode=None,
    muscriptor_processing_chain=MuscriptorProcessingChain.OFFICIAL.value,
):
    if mode not in MODE_IDS:
        raise RuntimeError(f"Unsupported processing mode: {mode}")

    config = Config()
    config.processing_mode = mode
    config.language = SPACE_LANGUAGE
    config.muscriptor_model = muscriptor_model
    config.muscriptor_processing_chain = (
        str(muscriptor_processing_chain or MuscriptorProcessingChain.OFFICIAL.value).strip().lower()
    )
    config.muscriptor_instruments = (
        [] if mode == ProcessingMode.DETTATO.value
        else validate_muscriptor_instruments(muscriptor_instruments or [])
    )
    normalized_bpm = normalize_optional_project_bpm(custom_bpm)
    normalized_tempo_mode = (
        TempoMode.FIXED_MANUAL.value
        if tempo_mode is None and normalized_bpm is not None
        else str(tempo_mode or TempoMode.FIXED_AUTO.value).strip().lower()
    )
    config.tempo_mode = normalized_tempo_mode
    config.custom_bpm = (
        normalized_bpm if normalized_tempo_mode == TempoMode.FIXED_MANUAL.value else None
    )
    config.validate()
    return config


def _prepare_request_models(
    mode,
    muscriptor_model=MuscriptorModel.LARGE.value,
    muscriptor_instruments=None,
    custom_bpm=None,
    tempo_mode=None,
    muscriptor_processing_chain=MuscriptorProcessingChain.OFFICIAL.value,
) -> None:
    """Strictly prepare only the assets selected for the current job."""

    config = _build_space_request_config(
        mode,
        muscriptor_model,
        muscriptor_instruments,
        custom_bpm,
        tempo_mode,
        muscriptor_processing_chain,
    )
    ensure_beat_this_weights()
    ensure_playback_soundfont()
    if config.processing_mode == ProcessingMode.PIANO_ARIA_AMT.value:
        ensure_aria_amt_weights()
    elif config.processing_mode == ProcessingMode.PIANO_BYTEDANCE_PEDAL.value:
        ensure_bytedance_piano_weights()
    elif config.processing_mode == ProcessingMode.PIANO_TRANSKUN_V2_AUG.value:
        ensure_transkun_v2_aug_weights()
    elif config.processing_mode == ProcessingMode.SMART.value:
        ensure_muscriptor_weights(config.muscriptor_model)
    elif config.processing_mode == ProcessingMode.DETTATO.value:
        ensure_dettato_weights()


_ACTIVE_JOB_LOCK = threading.Lock()
_ACTIVE_JOB = None


def _register_active_job(job) -> None:
    global _ACTIVE_JOB
    with _ACTIVE_JOB_LOCK:
        _ACTIVE_JOB = job
    logger.info("Registered active job for cancellation: %s", type(job).__name__)


def _unregister_active_job(job) -> None:
    global _ACTIVE_JOB
    if job is None:
        return
    with _ACTIVE_JOB_LOCK:
        if _ACTIVE_JOB is job:
            _ACTIVE_JOB = None
            logger.info("Unregistered active job: %s", type(job).__name__)


def request_stop_current_job():
    """Ask the running job to stop at the next cooperative checkpoint.

    """
    with _ACTIVE_JOB_LOCK:
        job = _ACTIVE_JOB
    if job is None:
        logger.info("Stop requested, but no active job is registered")
        return gr.update()
    logger.info("Stop requested for active job: %s", type(job).__name__)
    job.cancel()
    logger.info("Cancellation signal delivered to active job: %s", type(job).__name__)
    return st("status.cancelling")


def _stop_current_job_client_js() -> str:
    """Send cancellation on an independent HTTP request.

    Gradio serializes ordinary events from one browser session behind the
    running conversion, even when the listener itself uses ``queue=False``.
    Calling the unqueued endpoint from the browser lets the cooperative cancel
    flag reach the active backend while inference is still running.
    """
    cancelling_text = json.dumps(st("status.cancelling"), ensure_ascii=False)
    return f"""
async () => {{
  const stopUrl = new URL("./run/stop_current_job", window.location.href);
  const response = await fetch(stopUrl, {{
    method: "POST",
    headers: {{"Content-Type": "application/json"}},
    body: JSON.stringify({{
      data: [],
      session_hash: `stop-${{Date.now()}}-${{Math.random().toString(16).slice(2)}}`,
    }}),
  }});
  if (!response.ok) {{
    throw new Error(`Stop request failed: HTTP ${{response.status}}`);
  }}
  return [{cancelling_text}];
}}
"""


def _convert_impl(
    audio_path,
    mode,
    muscriptor_model,
    muscriptor_instruments,
    custom_bpm,
    tempo_mode,
    muscriptor_processing_chain=MuscriptorProcessingChain.OFFICIAL.value,
    progress=gr.Progress(),
):
    """Run one direct audio-to-MIDI mode without creating a track workbench."""
    from src.core.pipeline import MusicToMidiPipeline
    from src.utils.gpu_utils import clear_gpu_memory

    progress = _ensure_progress_relay(progress)
    if audio_path is None:
        raise gr.Error(st("space.error.upload_required"))

    clear_logs()
    logger.info("%s: %s", st("space.log.audio_file"), Path(audio_path).name)
    logger.info("%s: %s", st("space.log.processing_mode"), MODE_LABELS.get(mode, mode))

    config = _build_space_request_config(
        mode,
        muscriptor_model,
        muscriptor_instruments,
        custom_bpm,
        tempo_mode,
        muscriptor_processing_chain,
    )
    output_dir = _create_space_output_dir()
    pipeline = MusicToMidiPipeline(config)
    _register_active_job(pipeline)

    def on_progress(p):
        stage_key = STAGE_LABEL_KEYS.get(p.stage)
        stage_name = st(f"main.progress.stages.{stage_key}") if stage_key else str(p.stage)
        progress(
            p.overall_progress,
            desc=f"[{stage_name}] {p.message}",
            stage_key=stage_key,
            **({"note_preview": p.note_preview} if getattr(p, "note_preview", None) is not None else {}),
        )

    try:
        result = pipeline.process(
            audio_path=audio_path,
            output_dir=output_dir,
            progress_callback=live_note_progress(pipeline, on_progress),
        )
        output_files = _validate_processing_outputs(result, config, output_dir)
        is_muscriptor = (
            config.transcription_backend == MultiInstrumentModel.MUSCRIPTOR.value
            and config.processing_mode == ProcessingMode.SMART.value
        )
        result_state = _build_midi_result_state(
            result,
            audio_path,
            Path(output_dir) / "midi-playback",
            backend_label=_result_backend_label(config),
            muscriptor_groups=is_muscriptor,
            progress_callback=lambda value, message: progress(
                0.95 + value * 0.05,
                desc=st(
                    "muscriptor_result.final_audio_ready" if value >= 1
                    else "muscriptor_result.final_audio_preparing"
                ),
            ),
        )
    except InterruptedError:
        logger.info("Direct conversion cancelled by user")
        try:
            _remove_space_output_dir(output_dir)
        except OSError as cleanup_exc:
            logger.error(
                "Unable to remove cancelled Space output directory %s: %s",
                output_dir,
                cleanup_exc,
            )
        return [], st("status.cancelled"), {}
    except Exception as exc:
        logger.error("Direct conversion failed: %s", exc)
        try:
            _remove_space_output_dir(output_dir)
        except OSError as cleanup_exc:
            logger.error(
                "Unable to remove failed Space output directory %s: %s",
                output_dir,
                cleanup_exc,
            )
        raise gr.Error(st("space.error.conversion_failed", error=exc)) from exc
    finally:
        _unregister_active_job(pipeline)
        try:
            clear_gpu_memory()
        except Exception as cleanup_exc:
            logger.error("Unable to clear GPU memory after direct conversion: %s", cleanup_exc)

    device_label = get_device_label()
    if result.beat_info:
        bpm_str = result.beat_info.bpm_display
        if config.custom_bpm is not None:
            bpm_str += f" ({st('dialogs.complete.bpm_custom')})"
        elif result.beat_info.is_variable_tempo:
            bpm_str += f" ({st('dialogs.complete.bpm_variable')})"
    else:
        bpm_str = "N/A"
    track_count = (
        len(result.detected_instruments)
        if config.processing_mode == ProcessingMode.DETTATO.value else len(result.tracks)
    )
    status_lines = [
        st("space.status.complete_header"),
        f"{st('space.status.elapsed')}: {result.processing_time:.1f} {st('space.status.seconds')}",
        f"{st('space.status.total_notes')}: {result.total_notes}",
        f"{st('dialogs.complete.track_count')}: {track_count}",
        f"BPM: {bpm_str}",
        f"{st('space.status.device')}: {device_label}",
        f"{st('space.status.midi_file')}: {Path(result.midi_path).name}",
        st(
            "space.status.output_retention",
            hours=SPACE_OUTPUT_RETENTION_SECONDS / 3600,
        ),
    ]
    if "dettato_drums_skipped" in result.quality_warnings:
        status_lines.append(st("progress.dettato_drums_skipped"))
    logger.info(st("space.log.complete"))
    return output_files, "\n".join(status_lines), result_state


ZERO_GPU_FREE_ACCOUNT_BUDGET_SECONDS = 300
# The ZeroGPU service applies a 1.5 duration factor to the default Blackwell
# ``large`` allocation.  Treat that as the admitted upper bound so the
# dynamic request cannot exceed one logged-in free-account window; H200's 1.0
# factor is therefore admitted conservatively.
ZERO_GPU_LARGE_DURATION_FACTOR = 1.5
# Leave enough audio for the mandatory eight observed beats. The previous
# 180 s reserve left under a second of audio for Large and 2.5 s for piano.
ZERO_GPU_BASE_RUNTIME_SECONDS = 120.0
ZERO_GPU_MODE_RUNTIME_MULTIPLIERS = {
    ProcessingMode.SMART.value: 8.0,
    ProcessingMode.DETTATO.value: 4.0,
    ProcessingMode.PIANO_TRANSKUN.value: 8.0,
    ProcessingMode.PIANO_TRANSKUN_V2_AUG.value: 8.0,
    ProcessingMode.PIANO_ARIA_AMT.value: 8.0,
    ProcessingMode.PIANO_BYTEDANCE_PEDAL.value: 8.0,
}
ZERO_GPU_MUSCRIPTOR_MODEL_RUNTIME_FACTORS = {
    MuscriptorModel.LARGE.value: 2.0,
    MuscriptorModel.MEDIUM.value: 1.25,
    MuscriptorModel.SMALL.value: 1.0,
}


def _estimate_zerogpu_duration(
    audio_path,
    mode,
    muscriptor_model="large",
    muscriptor_instruments=None,
    custom_bpm=None,
    tempo_mode=None,
    muscriptor_processing_chain=MuscriptorProcessingChain.OFFICIAL.value,
    progress=None,
):
    """Admit only short clips that fit one logged-in free-account GPU window.

    This is a conservative admission contract, not a promise that remaining
    daily quota or queue capacity is available.  Long songs must use Colab,
    the desktop build, or dedicated GPU hardware.
    """
    del (
        custom_bpm,
        tempo_mode,
        muscriptor_processing_chain,
        muscriptor_instruments,
        progress,
    )
    if audio_path is None:
        return 60
    if mode not in MODE_IDS:
        raise RuntimeError(f"Unsupported processing mode: {mode}")

    import librosa

    duration_seconds = float(librosa.get_duration(path=audio_path))
    if not math.isfinite(duration_seconds) or duration_seconds <= 0:
        raise RuntimeError(f"Unable to estimate a valid audio duration for ZeroGPU: {audio_path}")
    runtime_factor = 1.0
    if mode in MULTI_INSTRUMENT_MODE_IDS:
        if muscriptor_model not in ZERO_GPU_MUSCRIPTOR_MODEL_RUNTIME_FACTORS:
            raise RuntimeError(f"Unsupported MuScriptor model size: {muscriptor_model!r}")
        runtime_factor = ZERO_GPU_MUSCRIPTOR_MODEL_RUNTIME_FACTORS[muscriptor_model]

    raw_estimated_seconds = max(
        ZERO_GPU_BASE_RUNTIME_SECONDS,
        duration_seconds * ZERO_GPU_MODE_RUNTIME_MULTIPLIERS[mode] * runtime_factor
        + ZERO_GPU_BASE_RUNTIME_SECONDS,
    )
    scheduled_seconds = int(math.ceil(raw_estimated_seconds))
    effective_seconds = scheduled_seconds * ZERO_GPU_LARGE_DURATION_FACTOR
    if effective_seconds > ZERO_GPU_FREE_ACCOUNT_BUDGET_SECONDS:
        raise gr.Error(
            st(
                "space.error.zerogpu_clip_too_long",
                duration=duration_seconds,
                estimate=effective_seconds,
                limit=ZERO_GPU_FREE_ACCOUNT_BUDGET_SECONDS,
            )
        )
    return scheduled_seconds


GPU_CONCURRENCY_ID = "music-to-midi-gpu"


if ZERO_GPU:

    @spaces.GPU(duration=_estimate_zerogpu_duration, size="large")
    def _convert_audio_to_midi_on_gpu(
        audio_path,
        mode,
        muscriptor_model,
        muscriptor_instruments,
        custom_bpm,
        tempo_mode,
        muscriptor_processing_chain=MuscriptorProcessingChain.OFFICIAL.value,
        progress=gr.Progress(),
    ):
        return _convert_impl(
            audio_path,
            mode,
            muscriptor_model,
            muscriptor_instruments,
            custom_bpm,
            tempo_mode,
            muscriptor_processing_chain,
            progress=progress,
        )

else:

    def _convert_audio_to_midi_on_gpu(
        audio_path,
        mode,
        muscriptor_model,
        muscriptor_instruments,
        custom_bpm,
        tempo_mode,
        muscriptor_processing_chain=MuscriptorProcessingChain.OFFICIAL.value,
        progress=gr.Progress(),
    ):
        return _convert_impl(
            audio_path,
            mode,
            muscriptor_model,
            muscriptor_instruments,
            custom_bpm,
            tempo_mode,
            muscriptor_processing_chain,
            progress=progress,
        )


def convert_audio_to_midi(
    audio_path,
    mode,
    muscriptor_model="large",
    muscriptor_instruments=None,
    custom_bpm=None,
    tempo_mode=TempoMode.FIXED_AUTO.value,
    muscriptor_processing_chain=MuscriptorProcessingChain.OFFICIAL.value,
    progress=gr.Progress(),
):
    """Prepare exactly one selected primary job before requesting a GPU slot."""
    if audio_path is None:
        raise gr.Error(st("space.error.upload_required"))
    if mode not in MODE_IDS:
        raise gr.Error(st("space.error.unsupported_mode", mode=repr(mode)))
    if ZERO_GPU:
        _estimate_zerogpu_duration(
            audio_path,
            mode,
            muscriptor_model,
            muscriptor_instruments,
            custom_bpm,
            tempo_mode,
            muscriptor_processing_chain,
            progress=progress,
        )
    _prepare_request_models(
        mode,
        muscriptor_model,
        muscriptor_instruments,
        custom_bpm,
        tempo_mode,
        muscriptor_processing_chain,
    )
    # The GPU call blocks for minutes; stream its real progress to the
    # on-page panel instead of returning only at the end.
    yield from _stream_gpu_job(
        _convert_audio_to_midi_on_gpu,
        (
            audio_path,
            mode,
            muscriptor_model,
            muscriptor_instruments,
            custom_bpm,
            tempo_mode,
            muscriptor_processing_chain,
        ),
        mode,
        progress,
    )


def _clear_result_state():
    return {}


def _next_render_revision(current_revision):
    """Advance a client-visible signal used to rebuild dynamic workbenches."""

    revision = int(current_revision or 0)
    return revision + 1


def update_mode_info(mode):
    if mode not in MODE_IDS:
        raise RuntimeError(f"Unsupported processing mode: {mode}")
    info = (
        f"**{MODE_LABELS[mode]}**\n\n"
        f"{st(f'main.mode.{mode}_desc')}\n\n"
        f"{st(f'main.mode.{mode}_hint')}"
    )
    return info


def _main_action_label(mode):
    return "▶  " + st("toolbar.start_convert")


def update_mode_controls(mode):
    if mode not in MODE_IDS:
        raise RuntimeError(f"Unsupported processing mode: {mode}")
    shows_muscriptor_instruments = mode == ProcessingMode.SMART.value
    target_bpm_update = gr.update()
    return (
        update_mode_info(mode),
        gr.update(visible=shows_muscriptor_instruments),
        gr.update(visible=shows_muscriptor_instruments),
        gr.update(visible=shows_muscriptor_instruments),
        target_bpm_update,
        gr.update(value=_main_action_label(mode)),
        _progress_panel_html(mode, None, 0.0, ""),
    )


def update_tempo_controls(tempo_mode):
    normalized = str(tempo_mode or "").strip().lower()
    if normalized not in {mode.value for mode in TempoMode}:
        raise RuntimeError(f"Unsupported tempo mode: {tempo_mode!r}")
    return gr.update(visible=normalized == TempoMode.FIXED_MANUAL.value)


CUSTOM_CSS = """
.gradio-container {
    background: #1a1a2e !important;
    max-width: 1100px !important;
}
.app-header {
    background: #16213e;
    border: 1px solid #263654;
    border-bottom: 2px solid #263654;
    border-radius: 0;
    padding: 14px 20px;
    margin-bottom: 12px;
}
.app-header h1 {
    color: #e0e0e0 !important;
    font-size: 20px !important;
    margin: 0 !important;
}
.app-title-row {
    display: flex;
    align-items: center;
    gap: 12px;
}
.app-header img.app-logo {
    width: 32px;
    height: 32px;
    border-radius: 2px;
    flex: 0 0 auto;
}
.app-header p {
    color: #8498b8 !important;
    font-size: 12px !important;
    margin: 4px 0 0 0 !important;
}
.upload-zone {
    background: #1f2940 !important;
    border: 1px dashed #3a4a6a !important;
    border-radius: 0 !important;
    min-height: 120px !important;
}
.convert-btn,
.gradio-container button.primary {
    background: linear-gradient(180deg, #4698fa 0%, #2a76d4 100%) !important;
    color: #ffffff !important;
    font-weight: 700 !important;
    font-size: 14px !important;
    padding: 8px 28px !important;
    border-radius: 2px !important;
    border: 1px solid #2362b3 !important;
    border-top-color: #8ac3ff !important;
    min-height: 40px !important;
}
.convert-btn:hover,
.gradio-container button.primary:hover {
    background: linear-gradient(180deg, #5ba6ff 0%, #3684e3 100%) !important;
    border-color: #4a9eff !important;
    border-top-color: #a8d4ff !important;
}
.gradio-container button.secondary {
    background: linear-gradient(180deg, #293a59 0%, #1f2e4a 100%) !important;
    color: #e0e0e0 !important;
    border: 1px solid #3a4a6a !important;
    border-top-color: #526a94 !important;
    border-radius: 2px !important;
}
.gradio-container button.secondary:hover {
    background: linear-gradient(180deg, #334a73 0%, #283c60 100%) !important;
    border-color: #4a9eff !important;
    color: #ffffff !important;
}
.result-box textarea {
    background: #16213e !important;
    color: #e0e0e0 !important;
    border: 1px solid #263654 !important;
    border-radius: 0 !important;
    font-family: 'Cascadia Mono', 'Consolas', 'Ubuntu Mono', monospace !important;
    font-size: 12px !important;
}
.log-box textarea {
    background: #0f1a2d !important;
    color: #8dc891 !important;
    border: 1px solid #263654 !important;
    border-radius: 0 !important;
    font-family: 'Cascadia Mono', 'Consolas', 'Ubuntu Mono', monospace !important;
    font-size: 12px !important;
    line-height: 1.5 !important;
}
.section-title {
    color: #e0e0e0 !important;
    font-weight: 700 !important;
    font-size: 13px !important;
    border-bottom: 1px solid #263654;
    padding-bottom: 6px;
    margin-bottom: 10px;
}
.mode-info {
    background: #16213e;
    border: 1px solid #263654;
    border-left: 2px solid #4a9eff;
    border-radius: 0;
    padding: 9px 12px;
    margin-top: 8px;
}
.device-badge {
    background: #16213e;
    border: 1px solid #263654;
    border-radius: 2px;
    padding: 5px 12px;
    text-align: center;
}
.track-workbench {
    background: #16213e !important;
    border: 1px solid #263654 !important;
    border-radius: 0 !important;
    margin-top: 14px !important;
    padding: 10px !important;
}
.footer-info {
    text-align: center;
    color: #8498b8 !important;
    font-size: 12px;
    border-top: 1px solid #263654;
    padding-top: 12px;
    margin-top: 16px;
}
.settings-panel {
    background: #1f2940 !important;
    border: 1px solid #263654 !important;
    border-radius: 0 !important;
    padding: 12px 16px !important;
}
.action-row {
    justify-content: center !important;
    margin: 14px 0 4px 0 !important;
}
.progress-panel {
    background: #1f2940;
    border: 1px solid #263654;
    border-radius: 0;
    padding: 12px 16px;
}
.progress-current {
    color: #c0cee3;
    font-size: 12px;
    margin-bottom: 8px;
    display: flex;
    justify-content: space-between;
    align-items: baseline;
    gap: 12px;
}
.progress-percent {
    color: #e0e0e0;
    font-weight: 700;
    font-variant-numeric: tabular-nums;
}
.progress-track {
    background: #0f1a2d;
    border: 1px solid #263654;
    border-radius: 0;
    height: 12px;
    overflow: hidden;
}
.progress-fill {
    background: #4a9eff;
    height: 100%;
    border-radius: 0;
    transition: width 0.3s ease;
}
.progress-fill.finished {
    background: #4ade80;
}
.progress-fill.failed {
    background: #d64954;
}
.progress-stages {
    display: flex;
    flex-wrap: wrap;
    gap: 6px 16px;
    margin-top: 8px;
}
.stage-item {
    color: #8498b8;
    font-size: 12px;
}
.stage-item i {
    font-style: normal;
    margin-right: 5px;
}
.stage-item.done {
    color: #4ade80;
}
.stage-item.current {
    color: #4a9eff;
    font-weight: 700;
}
.stage-item.failed {
    color: #d64954;
}
"""

DEVICE_LABEL = st("space.ui.zerogpu_device") if ZERO_GPU else get_device_label()
ZERO_GPU_NOTE = st("space.ui.zerogpu_note") if ZERO_GPU else ""
# The Space ships a fixed dark design. gr.themes.Base defaults its light
# palette to dark text, so every color must be pinned for both the light and
# dark variants; otherwise visitors with a light OS color scheme get dark
# text on dark backgrounds.
SPACE_THEME = gr.themes.Base(
    primary_hue=gr.themes.colors.blue,
    neutral_hue=gr.themes.colors.slate,
    # Font objects (not plain strings) keep theme comparison crash-free
    # when Gradio analytics are enabled.
    font=[
        gr.themes.Font("system-ui"),
        gr.themes.Font("Noto Sans SC"),
        gr.themes.Font("sans-serif"),
    ],
).set(
    body_background_fill="#1a1a2e",
    body_background_fill_dark="#1a1a2e",
    body_text_color="#e0e0e0",
    body_text_color_dark="#e0e0e0",
    body_text_color_subdued="#8892a0",
    body_text_color_subdued_dark="#8892a0",
    block_background_fill="#1f2940",
    block_background_fill_dark="#1f2940",
    block_border_color="#3a4a6a",
    block_border_color_dark="#3a4a6a",
    block_label_text_color="#b0b8c8",
    block_label_text_color_dark="#b0b8c8",
    block_title_text_color="#e0e0e0",
    block_title_text_color_dark="#e0e0e0",
    input_background_fill="#16213e",
    input_background_fill_dark="#16213e",
    input_border_color="#3a4a6a",
    input_border_color_dark="#3a4a6a",
    button_primary_background_fill="#4a9eff",
    button_primary_background_fill_dark="#4a9eff",
    button_primary_text_color="white",
    button_primary_text_color_dark="white",
    button_secondary_background_fill="#2a3f5f",
    button_secondary_background_fill_dark="#2a3f5f",
    button_secondary_text_color="#e0e0e0",
    button_secondary_text_color_dark="#e0e0e0",
    block_radius="0px",
    container_radius="0px",
    input_radius="2px",
    button_large_radius="2px",
    button_small_radius="2px",
    error_text_color="#f87171",
    error_text_color_dark="#f87171",
    link_text_color="#7ab8ff",
    link_text_color_dark="#7ab8ff",
    link_text_color_hover="#a8d0ff",
    link_text_color_hover_dark="#a8d0ff",
)

with gr.Blocks(
    title=st("space.app.title"),
    delete_cache=(3600, SPACE_OUTPUT_RETENTION_SECONDS),
) as demo:
    from src.gui.web.project_workbench import build_project_workbench
    from src.gui.web.project_zero_gpu import make_zerogpu_engine

    project_delegate = (
        make_zerogpu_engine(spaces.GPU, _estimate_zerogpu_duration) if ZERO_GPU else None
    )
    class ProjectEngine:
        """Use the same admission and asset checks as a direct conversion."""

        def run(self, **kwargs):
            from src.web_api.engine import InferenceEngine

            config = InferenceEngine._primary_config(kwargs["options"])
            request = (
                config.processing_mode,
                config.muscriptor_model,
                config.muscriptor_instruments,
                config.custom_bpm,
                config.tempo_mode,
                config.muscriptor_processing_chain,
            )
            if ZERO_GPU:
                _estimate_zerogpu_duration(str(kwargs["source_path"]), *request)
            _prepare_request_models(*request)
            return (project_delegate or InferenceEngine)().run(**kwargs)

    project_service = build_project_workbench(
        SPACE_OUTPUT_INSTANCE / "projects", SPACE_LANGUAGE,
        engine_factory=ProjectEngine,
        preview_registry=_EDITED_MIDI_PREVIEWS, sheet_registry=_SHEET_MUSIC_EXPORTS,
    )
    track_state = gr.State({})
    # Events created inside @gr.render only mutate hidden state. Keep an
    # explicit revision input so every completed mutation deterministically
    # requests exactly one workbench rebuild.
    render_revision = gr.Number(value=0, visible=False)
    edited_preview_request = gr.Textbox(visible=False)
    edited_preview_response = gr.Textbox(visible=False)
    edited_preview_button = gr.Button(visible=False)
    edited_audio_export_request = gr.Textbox(visible=False)
    soundfont_import_token = gr.Textbox(visible=False)
    soundfont_import_file = gr.File(file_types=[".sf2", ".sf3"], type="filepath", visible=False)
    soundfont_import_response = gr.Textbox(visible=False)
    soundfont_import_button = gr.Button(visible=False)
    edited_audio_export_response = gr.Textbox(visible=False)
    edited_audio_export_button = gr.Button(visible=False)
    edited_stem_export_request = gr.Textbox(visible=False)
    edited_stem_export_response = gr.Textbox(visible=False)
    edited_stem_export_button = gr.Button(visible=False)
    sheet_music_request = gr.Textbox(visible=False)
    sheet_music_response = gr.Textbox(visible=False)
    sheet_music_button = gr.Button(visible=False)

    with gr.Group(elem_classes="app-header"):
        gr.Markdown(
            f"<div class='app-title-row'>"
            f"<img class='app-logo' src='{app_icon_data_uri()}' alt=''/>"
            f"<div class='app-title-copy'><h1>{st('space.app.title')}</h1>"
            f"<p>{st('space.app.subtitle')}</p></div></div>"
        )

    workspace_pages = gr.Tabs(selected="setup", elem_id="workspace-pages")
    with workspace_pages:
        workspace_setup = gr.Tab(st("main.workspace.setup"), id="setup", render_children=True)
        workspace_result = gr.Tab(st("main.workspace.result"), id="result", render_children=True)

    with workspace_setup:
        gr.Markdown(
            f"**{st('space.ui.audio_section')}**",
            elem_classes="section-title",
        )
        audio_input = gr.Audio(
            label=st("space.ui.audio_input"),
            type="filepath",
            sources=["upload"],
            editable=False,
            elem_classes="upload-zone",
        )
        gr.Markdown(f"<small style='color:#6a7a8a'>{st('space.ui.audio_hint')}</small>")

        gr.Markdown(
            f"**{st('space.ui.track_section')}**",
            elem_classes="section-title",
        )
        with gr.Group(elem_classes="settings-panel"):
            mode_radio = gr.Radio(
                choices=MODE_CHOICES,
                value=ProcessingMode.SMART.value,
                label=st("space.ui.mode_label"),
            )
            mode_info = gr.Markdown(
                update_mode_info(ProcessingMode.SMART.value),
                elem_classes="mode-info",
            )
            muscriptor_model = gr.Dropdown(
                choices=MUSCRIPTOR_MODEL_CHOICES,
                value=MuscriptorModel.LARGE.value,
                label=st("main.engine.muscriptor_model_label"),
                visible=True,
            )
            muscriptor_instruments = gr.Dropdown(
                choices=MUSCRIPTOR_INSTRUMENT_CHOICES,
                value=[],
                multiselect=True,
                filterable=True,
                label=st("main.engine.muscriptor_instruments_title"),
                info=st("main.engine.muscriptor_instruments_desc"),
                visible=True,
                elem_classes=["muscriptor-instrument-selector"],
            )
            muscriptor_processing_chain = gr.Radio(
                choices=MUSCRIPTOR_PROCESSING_CHAIN_CHOICES,
                value=MuscriptorProcessingChain.OFFICIAL.value,
                label=st("main.engine.muscriptor_processing_chain_label"),
                info=st("main.engine.muscriptor_processing_chain_tooltip"),
                visible=True,
            )
            tempo_mode = gr.Radio(
                choices=TEMPO_MODE_CHOICES,
                value=TempoMode.FIXED_AUTO.value,
                label=st("main.tempo.label"),
                info=st("main.tempo.mode_tooltip"),
            )
            custom_bpm = gr.Number(
                value=120.0,
                minimum=MIN_TEMPO_BPM,
                maximum=MAX_TEMPO_BPM,
                step=0.1,
                precision=1,
                label=st("main.tempo.fixed_manual"),
                info=st("main.tempo.custom_tooltip"),
                visible=False,
            )
            gr.Markdown(
                f"{st('space.ui.device')}: **{DEVICE_LABEL}**{ZERO_GPU_NOTE}",
                elem_classes="device-badge",
            )

    with gr.Row(elem_classes="action-row"):
        convert_btn = gr.Button(
            _main_action_label(ProcessingMode.SMART.value),
            variant="primary",
            elem_classes="convert-btn",
            size="lg",
            scale=4,
        )
        stop_btn = gr.Button(
            "■  " + st("toolbar.stop"),
            variant="stop",
            size="lg",
            scale=1,
        )
        _stop_api_btn = gr.Button(visible=False)

    with workspace_result:
        gr.Markdown(
            f"**{st('main.progress.title')}**",
            elem_classes="section-title",
        )
        progress_html = gr.HTML(
            value=_progress_panel_html(ProcessingMode.SMART.value, None, 0.0, ""),
            elem_classes="progress-panel",
        )

    mode_radio.change(
        fn=update_mode_controls,
        inputs=[mode_radio],
        outputs=[
            mode_info,
            muscriptor_model,
            muscriptor_instruments,
            muscriptor_processing_chain,
            custom_bpm,
            convert_btn,
            progress_html,
        ],
        api_visibility="private",
        queue=False,
    )
    tempo_mode.change(
        fn=update_tempo_controls,
        inputs=[tempo_mode],
        outputs=[custom_bpm],
        api_visibility="private",
        queue=False,
    )

    with workspace_result:
        gr.Markdown(
            f"**{st('space.ui.result_section')}**",
            elem_classes="section-title",
        )
        status_output = gr.Textbox(
            label=st("space.ui.status_label"),
            interactive=False,
            lines=7,
            placeholder=st("space.ui.status_placeholder"),
            elem_classes="result-box",
        )

        gr.Markdown(
            f"**{st('space.ui.download_section')}**",
            elem_classes="section-title",
        )
        file_output = gr.File(
            label=st("space.ui.download_label"),
            file_count="multiple",
        )

        gr.Markdown(
            f"**{st('space.ui.logs_section')}**",
            elem_classes="section-title",
        )
        log_output = gr.Textbox(
            label=st("space.ui.logs_label"),
            interactive=False,
            lines=12,
            max_lines=20,
            placeholder=st("space.ui.logs_placeholder"),
            elem_classes="log-box",
        )

        @gr.render(inputs=[track_state, mode_radio, render_revision])
        def render_track_workbench(current_state, selected_mode, _render_revision):
            if not current_state:
                return
            if current_state.get("kind") in {"midi_result", "muscriptor_result"}:
                with gr.Group(elem_classes="track-workbench"):
                    gr.Markdown(f"### {current_state.get('backend_label', MODE_LABELS[selected_mode])}")
                    gr.HTML(
                        build_muscriptor_result_html(
                            current_state,
                            st,
                            SPACE_LANGUAGE,
                        ),
                        # A keyed component preserves its value when an @gr.render
                        # tree is rebuilt. The resolved request-owned MIDI path
                        # gives each real result a distinct identity while staying
                        # stable for rerenders of that same result.
                        key=(
                            "muscriptor-result-workbench::"
                            f"{Path(str(current_state['midi_path'])).resolve()}"
                        ),
                    )
                    another = gr.Button(
                        st("muscriptor_result.another"),
                        key="muscriptor-transcribe-another",
                    )
                    another_event = another.click(
                        fn=_clear_result_state,
                        inputs=None,
                        outputs=[track_state],
                        api_visibility="private",
                        queue=False,
                    )
                    another.click(
                        fn=lambda: gr.Tabs(selected="setup"), inputs=None,
                        outputs=[workspace_pages], queue=False, api_visibility="private",
                    )
                    another_event.then(
                        fn=_next_render_revision,
                        inputs=[render_revision],
                        outputs=[render_revision],
                        api_visibility="private",
                        queue=False,
                    )
                return
    convert_btn.click(
        fn=lambda: gr.Tabs(selected="result"), inputs=None,
        outputs=[workspace_pages], queue=False, api_visibility="private",
    )

    convert_btn.click(
        fn=convert_audio_to_midi,
        inputs=[
            audio_input,
            mode_radio,
            muscriptor_model,
            muscriptor_instruments,
            custom_bpm,
            tempo_mode,
            muscriptor_processing_chain,
        ],
        outputs=[file_output, status_output, track_state, progress_html],
        api_name="convert",
        concurrency_limit=1,
        concurrency_id=GPU_CONCURRENCY_ID,
    )

    _stop_api_btn.click(
        fn=request_stop_current_job,
        inputs=None,
        outputs=[status_output],
        api_name="stop_current_job",
        api_visibility="undocumented",
        queue=False,
    )
    stop_btn.click(
        fn=None,
        inputs=None,
        outputs=[status_output],
        api_visibility="private",
        js=_stop_current_job_client_js(),
        queue=False,
    )

    log_refresh_timer = gr.Timer(2.0)
    log_refresh_timer.tick(
        fn=read_logs,
        inputs=[],
        outputs=[log_output],
        api_visibility="private",
        queue=False,
    )
    edited_preview_button.click(
        fn=render_edited_midi_preview,
        inputs=[edited_preview_request],
        outputs=[edited_preview_response],
        api_name="render_edited_midi_preview",
        queue=False,
    )
    soundfont_import_button.click(
        fn=import_result_soundfont,
        inputs=[soundfont_import_token, soundfont_import_file],
        outputs=[soundfont_import_response],
        api_name="import_result_soundfont",
        queue=False,
    )
    edited_audio_export_button.click(
        fn=render_edited_midi_audio_export,
        inputs=[edited_audio_export_request],
        outputs=[edited_audio_export_response],
        api_name="render_edited_midi_audio_export",
        queue=False,
    )
    edited_stem_export_button.click(
        fn=render_edited_midi_stem_export,
        inputs=[edited_stem_export_request],
        outputs=[edited_stem_export_response],
        api_name="render_edited_midi_stem_export",
        queue=False,
    )
    sheet_music_button.click(
        fn=render_sheet_music_export,
        inputs=[sheet_music_request],
        outputs=[sheet_music_response],
        api_name="render_sheet_music_export",
        queue=False,
    )

    gr.Markdown(
        '<div class="footer-info">'
        f"{st('space.ui.footer_powered_by')} "
        "<a href='https://github.com/mason369/music-to-midi'>GitHub</a> | "
        "MIT License"
        "</div>"
    )

if __name__ == "__main__":
    ensure_musescore_runtime()
    if ZERO_GPU:
        # A cold Zenodo transfer can outlive the request's ZeroGPU token.
        # Retry on demand if the host is unavailable during startup.
        try:
            ensure_bytedance_piano_weights()
        except (OSError, RuntimeError) as exc:
            logger.warning("ByteDance warmup failed (%s), will retry on request", type(exc).__name__)
    configure_uvicorn_websocket_protocol()
    demo.launch(
        server_name="0.0.0.0",
        allowed_paths=gradio_allowed_paths(SPACE_OUTPUT_INSTANCE),
        theme=SPACE_THEME,
        css=CUSTOM_CSS,
        favicon_path=str(APP_ICON_PATH),
        head=muscriptor_result_head(),
    )
