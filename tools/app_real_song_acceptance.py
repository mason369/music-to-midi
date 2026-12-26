"""Exercise every desktop route through Qt controls with real audio.

The runner deliberately uses Qt's offscreen platform: it emits the same file
selection signal and clicks the same buttons as the desktop application, while
leaving the interactive Windows desktop untouched.  Model inference, Beat This
analysis, official MIDI writers, and artifact validation are real.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
import time
from dataclasses import asdict, fields
from pathlib import Path
from typing import Any
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

REPOSITORY_ROOT = Path(__file__).resolve().parents[1]
if str(REPOSITORY_ROOT) not in sys.path:
    sys.path.insert(0, str(REPOSITORY_ROOT))

from src.main import _prepare_torch_runtime_before_pyqt

_prepare_torch_runtime_before_pyqt()

from mido import MidiFile, merge_tracks, tick2second, tempo2bpm
from PyQt6.QtCore import QEventLoop, QTimer
from PyQt6.QtWidgets import QApplication, QDialog

from src.core.midi_tempo import read_muscriptor_bar_offset_seconds
from src.gui.main_window import MainWindow
from src.models.data_models import BeatInfo, Config, ProcessingResult, TempoMode
from src.gui.widgets.project_panel import ProjectWorker


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _first_note_seconds(midi: MidiFile) -> float | None:
    seconds = 0.0
    tempo = 500_000
    for message in merge_tracks(midi.tracks):
        seconds += tick2second(message.time, midi.ticks_per_beat, tempo)
        if message.type == "set_tempo":
            tempo = int(message.tempo)
        elif message.type == "note_on" and int(message.velocity) > 0:
            return seconds
    return None


def _validate_midi(result: ProcessingResult, *, require_cc64: bool = False) -> dict[str, Any]:
    path = Path(result.midi_path).resolve()
    if not path.is_file() or path.stat().st_size <= 0:
        raise FileNotFoundError(f"generated MIDI is missing or empty: {path}")
    midi = MidiFile(path)
    if midi.type == 2:
        raise RuntimeError(
            f"desktop acceptance does not allow independent type-2 timelines: {path}"
        )
    note_on = sum(
        1
        for track in midi.tracks
        for message in track
        if message.type == "note_on" and int(message.velocity) > 0
    )
    cc64 = sum(
        1
        for track in midi.tracks
        for message in track
        if message.type == "control_change" and int(message.control) == 64
    )
    tempo_events: list[tuple[int, int, int]] = []
    for track_index, track in enumerate(midi.tracks):
        absolute_tick = 0
        for message in track:
            absolute_tick += int(message.time)
            if message.type == "set_tempo":
                tempo_events.append((track_index, absolute_tick, int(message.tempo)))
    tempo_by_tick: dict[int, int] = {}
    for _track_index, absolute_tick, tempo_us in tempo_events:
        previous = tempo_by_tick.get(absolute_tick)
        if previous is not None and previous != tempo_us:
            raise RuntimeError(
                "final MIDI has conflicting global tempos at one tick: "
                f"tick={absolute_tick}, tempos={[previous, tempo_us]}"
            )
        tempo_by_tick[absolute_tick] = tempo_us
    canonical_tempos = sorted(tempo_by_tick.items())
    meters = [
        (int(message.numerator), int(message.denominator))
        for track in midi.tracks
        for message in track
        if message.type == "time_signature"
    ]
    if note_on != int(result.total_notes):
        raise RuntimeError(
            f"result note count does not match final MIDI: {result.total_notes} != {note_on}"
        )
    if not tempo_events:
        raise RuntimeError(f"final MIDI has no set_tempo event: {path}")
    if require_cc64 and cc64 <= 0:
        raise RuntimeError(f"ByteDance result lost all CC64 events: {path}")

    beat_info = result.beat_info
    expected_meter = beat_info.time_signature if beat_info is not None else None
    if expected_meter is None and meters:
        raise RuntimeError(f"final MIDI fabricated a meter absent from Beat This: {meters}")
    if expected_meter is not None and (not meters or meters[0] != tuple(expected_meter)):
        raise RuntimeError(f"MIDI meter {meters[:1]} does not match Beat This {expected_meter}")
    expected_tempo_events = (
        len(beat_info.tempo_map) if beat_info is not None and len(beat_info.tempo_map) >= 2 else 1
    )
    # MuScriptor intentionally repeats the same canonical map on each note
    # track because MuseScore may ignore a conductor-only tempo.  Validate
    # unique global map points and reject conflicts instead of misclassifying
    # that byte-identical compatibility copy as an extra tempo change.
    if len(canonical_tempos) != expected_tempo_events:
        raise RuntimeError(
            "canonical tempo-map point count mismatch: "
            f"MIDI={len(canonical_tempos)} expected={expected_tempo_events}"
        )

    first_note = _first_note_seconds(midi)
    offset = read_muscriptor_bar_offset_seconds(midi)
    return {
        "path": str(path),
        "bytes": path.stat().st_size,
        "sha256": _sha256(path),
        "tracks": len(midi.tracks),
        "note_on": note_on,
        "cc64": cc64,
        "tempo_bpm": [float(tempo2bpm(tempo_us)) for _tick, tempo_us in canonical_tempos],
        "tempo_map_points": [
            {"tick": tick, "bpm": float(tempo2bpm(tempo_us))} for tick, tempo_us in canonical_tempos
        ],
        "tempo_events_raw": [
            {
                "track": track_index,
                "tick": tick,
                "bpm": float(tempo2bpm(tempo_us)),
            }
            for track_index, tick, tempo_us in tempo_events
        ],
        "time_signatures": [list(item) for item in meters],
        "first_note_seconds": first_note,
        "bar_offset_seconds": offset,
        "source_first_note_seconds": None if first_note is None else first_note - offset,
        "beat_info": asdict(beat_info) if beat_info is not None else None,
    }


def _wait_for_worker(
    app: QApplication,
    worker: Any,
    *,
    result_signal_name: str,
    timeout_seconds: float,
    error_signal_name: str = "error_occurred",
) -> Any:
    state: dict[str, Any] = {}
    loop = QEventLoop()
    timer = QTimer()
    timer.setSingleShot(True)
    timer.timeout.connect(loop.quit)
    getattr(worker, result_signal_name).connect(lambda result: state.setdefault("result", result))
    getattr(worker, error_signal_name).connect(
        lambda message: state.setdefault("error", str(message))
    )
    worker.finished.connect(loop.quit)
    timer.start(max(1, int(timeout_seconds * 1000)))
    loop.exec()
    timed_out = timer.isActive() is False and "result" not in state and "error" not in state
    timer.stop()
    app.processEvents()
    if timed_out:
        # On success MainWindow owns the QThread and schedules deleteLater from
        # its finished handler.  Only touch the worker on a real timeout, while
        # its C++ object is still expected to be alive.
        try:
            is_running = worker.isRunning()
        except RuntimeError:
            is_running = False
        if is_running:
            worker.cancel()
            if not worker.wait(60_000):
                raise TimeoutError("desktop worker did not stop after cancellation")
        raise TimeoutError(f"desktop worker exceeded {timeout_seconds:.0f} seconds")
    if "error" in state:
        raise RuntimeError(state["error"])
    if "result" not in state:
        raise RuntimeError("desktop worker finished without a result or explicit error")
    return state["result"]


def _configure_window(window: MainWindow, case: dict[str, Any], output_dir: Path) -> None:
    panel = window.track_panel
    panel.set_processing_mode(case["mode"])
    if "muscriptor_model" in case:
        panel.set_muscriptor_model(case["muscriptor_model"])
    tempo_mode = case.get("tempo_mode", TempoMode.FIXED_AUTO.value)
    if tempo_mode == TempoMode.FIXED_MANUAL.value:
        panel.set_custom_bpm(float(case["custom_bpm"]))
    else:
        panel.set_tempo_mode(tempo_mode)
    window.output_dir_edit.setText(str(output_dir))


def _new_window(case: dict[str, Any], output_dir: Path) -> MainWindow:
    config = Config(
        language="zh_CN",
        output_dir=str(output_dir),
        use_gpu=True,
        gpu_device=0,
    )
    window = MainWindow(config)
    _configure_window(window, case, output_dir)
    return window


def _click_primary(
    app: QApplication,
    window: MainWindow,
    audio_path: Path,
    *,
    timeout_seconds: float,
) -> Any:
    window.dropzone.files_selected.emit([str(audio_path)])
    app.processEvents()
    if not window.start_btn.isEnabled():
        raise RuntimeError("desktop Start button did not enable after file selection")
    window.start_btn.click()
    worker = window.worker
    if worker is None or not worker.isRunning():
        raise RuntimeError("desktop Start button did not launch a worker")
    if not isinstance(worker, ProjectWorker):
        raise RuntimeError("The normal desktop file input did not use the project worker")
    snapshot = _wait_for_worker(
        app,
        worker,
        result_signal_name="completed",
        error_signal_name="failed",
        timeout_seconds=timeout_seconds,
    )
    if snapshot["status"] not in {"succeeded", "pending"}:
        raise RuntimeError(snapshot.get("error") or snapshot["status"])
    return _saved_project_result(window)


def _saved_project_result(window: MainWindow) -> Any:
    store = window.project_panel.store
    song = window.project_panel.song()
    signature = song.primary_key
    step = song.checkpoints[signature]
    if step.status != "succeeded":
        raise RuntimeError(step.error or f"Checkpoint ended as {step.status}")
    beat = step.result.get("beat")
    beat_info = (
        BeatInfo(**{k: v for k, v in beat.items() if k in {f.name for f in fields(BeatInfo)}})
        if beat
        else None
    )
    midi = next(a for a in step.artifacts if a.kind == "midi")
    workbench = window.muscriptor_result_widget
    if workbench is None or Path(workbench.midi_path) != store.verify(midi):
        raise RuntimeError("Saved project MIDI was not opened in the shared editor")
    expected_groups = step.result.get("transcription_backend") == "muscriptor"
    if workbench.muscriptor_groups != expected_groups:
        raise RuntimeError("Project editor uses the wrong instrument grouping for its model")
    deadline = time.monotonic() + 60
    while workbench._asset_worker is not None and time.monotonic() < deadline:
        QApplication.processEvents()
        time.sleep(0.01)
    if workbench._asset_worker is not None:
        raise TimeoutError("Project MIDI preview assets did not finish")
    if workbench._original_assets is None or not workbench._playback_engine.is_configured:
        raise RuntimeError(f"Project MIDI editor failed: {workbench.status_label.text()}")
    return ProcessingResult(
        midi_path=str(store.verify(midi)),
        processing_time=step.result["processing_time"],
        total_notes=step.result["total_notes"],
        beat_info=beat_info,
        selected_instruments=step.result.get("selected_instruments", []),
        detected_instruments=step.result.get("detected_instruments", []),
        transcription_backend=step.result.get("transcription_backend"),
    )


def _close_window(app: QApplication, window: MainWindow) -> None:
    window.close()
    window.deleteLater()
    app.processEvents()


def run(args: argparse.Namespace) -> dict[str, Any]:
    mix_audio = Path(args.mix_audio).resolve()
    piano_audio = Path(args.piano_audio).resolve()
    output_root = Path(args.output_root).resolve()
    output_root.mkdir(parents=True, exist_ok=True)
    for path in (mix_audio, piano_audio):
        if not path.is_file() or path.stat().st_size <= 0:
            raise FileNotFoundError(f"real-song input is missing or empty: {path}")

    primary_cases = [
        {
            "name": "smart-muscriptor-large",
            "mode": "smart",
            "backend": "muscriptor",
            "muscriptor_model": "large",
        },
        {
            "name": "smart-muscriptor-medium",
            "mode": "smart",
            "backend": "muscriptor",
            "muscriptor_model": "medium",
        },
        {
            "name": "smart-muscriptor-small",
            "mode": "smart",
            "backend": "muscriptor",
            "muscriptor_model": "small",
        },
        {"name": "dettato", "mode": "dettato"},
        {"name": "piano-transkun", "mode": "piano_transkun", "audio": "piano"},
        {
            "name": "piano-transkun-v2-aug",
            "mode": "piano_transkun_v2_aug",
            "audio": "piano",
        },
        {"name": "piano-aria-amt", "mode": "piano_aria_amt", "audio": "piano"},
        {
            "name": "piano-bytedance-pedal",
            "mode": "piano_bytedance_pedal",
            "audio": "piano",
        },
    ]
    if args.primary_cases:
        requested_names = [name.strip() for name in args.primary_cases.split(",") if name.strip()]
        available_names = {case["name"] for case in primary_cases}
        unknown_names = [name for name in requested_names if name not in available_names]
        if unknown_names:
            raise ValueError(f"unknown desktop primary cases: {unknown_names}")
        requested_set = set(requested_names)
        primary_cases = [case for case in primary_cases if case["name"] in requested_set]

    app = QApplication.instance() or QApplication([])
    app.setQuitOnLastWindowClosed(False)
    results: list[dict[str, Any]] = []
    ui_contract: dict[str, Any] | None = None
    started_at = time.monotonic()

    with (
        mock.patch.object(MainWindow, "_start_gpu_detection", return_value=None),
        mock.patch.object(QDialog, "exec", return_value=0),
    ):
        for index, case in enumerate(primary_cases, start=1):
            print(f"PRIMARY {index}/{len(primary_cases)} {case['name']}", flush=True)
            case_root = output_root / "primary" / case["name"]
            case_root.mkdir(parents=True, exist_ok=True)
            window = _new_window(case, case_root)
            try:
                audio = piano_audio if case.get("audio") == "piano" else mix_audio
                case_started = time.monotonic()
                result = _click_primary(
                    app,
                    window,
                    audio,
                    timeout_seconds=args.timeout,
                )
                midi = _validate_midi(
                    result,
                    require_cc64=case["mode"] == "piano_bytedance_pedal",
                )
                if case["name"].startswith("smart-muscriptor"):
                    # The official writer can prepend a bar. Compare in the same
                    # source time domain used by the playback and chord lanes.
                    first_note = midi["source_first_note_seconds"]
                    if first_note is None or abs(first_note) >= 1.0:
                        raise RuntimeError(
                            f"MuScriptor onset unexpectedly shifted: {first_note} seconds"
                        )
                record = {
                    "case": case["name"],
                    "kind": "midi",
                    "processing_time": float(result.processing_time),
                    "wall_time": time.monotonic() - case_started,
                    "artifact": midi,
                }
                results.append(record)
                print(
                    f"  PASS {case['name']} wall={record['wall_time']:.1f}s",
                    flush=True,
                )

                if ui_contract is None:
                    panel = window.track_panel
                    ui_contract = {
                        "tempo_label": panel._tempo_label.text(),
                        "tempo_mode_tooltip": panel.tempo_mode_combo.toolTip(),
                        "offscreen_platform": os.environ.get("QT_QPA_PLATFORM"),
                        "tempo_mode": panel.get_tempo_mode(),
                    }
                    if ui_contract["tempo_mode"] != case.get("tempo_mode", TempoMode.FIXED_AUTO.value):
                        raise RuntimeError(
                            "desktop tempo selection does not match the requested workflow"
                        )
            finally:
                _close_window(app, window)


    report = {
        "runner": "Qt offscreen real-button acceptance",
        "mix_audio": str(mix_audio),
        "piano_audio": str(piano_audio),
        "primary_cases": len(primary_cases),
        "cases_validated": len(results),
        "wall_time": time.monotonic() - started_at,
        "ui_contract": ui_contract,
        "results": results,
    }
    report_path = output_root / "app-real-song-matrix.json"
    report_path.write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(f"COMPLETE {len(results)} cases report={report_path}", flush=True)
    return report


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--mix-audio", required=True)
    parser.add_argument("--piano-audio", required=True)
    parser.add_argument("--output-root", required=True)
    parser.add_argument("--timeout", type=float, default=600.0)
    parser.add_argument("--primary-cases")
    run(parser.parse_args())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
