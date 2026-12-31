"""Tsumugi CUDA limits and error delivery across the windowed process boundary."""

import json
import os
import sys
import time
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from src.core import chord_analysis, tsumugi_worker
from src.i18n.translator import Translator, set_language, t
from src.utils import tsumugi_runtime
from src.utils.tsumugi_errors import CUDA_DEVICE_ERROR

GIB = 1024**3
LAPTOP = int(7.93 * GIB)
OOM = "CUDA out of memory. Tried to allocate 16.00 MiB."


@pytest.mark.parametrize(
    "total,allowed", [(4, 3), (7.93, 6.93), (8, 7), (10, 7), (12, 7.2), (16, 9.6), (48, 28.8)]
)
def test_default_allocation_leaves_desktop_headroom_and_keeps_large_card_limit(total, allowed):
    size = int(total * GIB)
    fraction = tsumugi_worker.chord_memory_fraction(size)
    assert size * fraction == pytest.approx(allowed * GIB, abs=1)


@pytest.mark.parametrize("total", [0, -1, GIB])
def test_unknown_or_tiny_device_does_not_remove_allocation_limit(total):
    assert tsumugi_worker.chord_memory_fraction(total) == 0.6


@pytest.mark.parametrize("override", ["0.5", "0.81", "0.95"])
def test_explicit_fraction_override(override):
    assert tsumugi_worker.chord_memory_fraction(LAPTOP, override) == float(override)


@pytest.mark.parametrize("override", ["", "invalid", "nan", "inf", "-1", "0.49", "0.96"])
def test_invalid_override_keeps_device_default(override):
    default = tsumugi_worker.chord_memory_fraction(LAPTOP)
    assert tsumugi_worker.chord_memory_fraction(LAPTOP, override) == default


@pytest.mark.parametrize("override,expected", [("", (LAPTOP - GIB) / LAPTOP), ("0.8", 0.8)])
def test_worker_applies_limit_before_model_load(tmp_path, monkeypatch, override, expected):
    cuda = Mock()
    cuda.is_available.return_value = True
    cuda.device_count.return_value = 1
    cuda.get_device_properties.return_value.total_memory = LAPTOP
    cuda.set_per_process_memory_fraction.side_effect = RuntimeError("stop before model load")
    tracker = Mock()
    monkeypatch.setenv(tsumugi_worker.MEMORY_FRACTION_ENV, override)
    monkeypatch.setattr(tsumugi_runtime, "get_tsumugi_runtime", lambda: tmp_path)
    monkeypatch.setattr(sys, "path", sys.path.copy())
    monkeypatch.setitem(sys.modules, "torch", SimpleNamespace(cuda=cuda, set_num_threads=Mock()))
    monkeypatch.setitem(sys.modules, "tsumugi_chords", SimpleNamespace(HeadChords=tracker))
    monkeypatch.setitem(sys.modules, "tsumugi_chords.heads", SimpleNamespace(FRAME_RATE=25))
    with pytest.raises(RuntimeError, match="stop before model load"):
        tsumugi_worker._transcribe_chords(tmp_path / "input.wav", tmp_path / "output.json")
    cuda.set_per_process_memory_fraction.assert_called_once_with(expected, 0)
    tracker.load.assert_not_called()


def test_frozen_worker_import_failure_exits_without_streams_or_worker_module(tmp_path, monkeypatch):
    from src import main

    output = tmp_path / "分析结果.json"
    args = ["app.exe", "--tsumugi-worker", "--audio", "input.wav", "--output", str(output)]
    with monkeypatch.context() as patch:
        patch.setattr(sys, "argv", args)
        patch.setitem(sys.modules, "src.core.tsumugi_worker", None)
        patch.setattr(sys, "stdout", None)
        patch.setattr(sys, "stderr", None)
        with pytest.raises(SystemExit) as result:
            main.main()
    assert result.value.code == 1
    assert not output.exists()
    payload = json.loads(output.with_suffix(".error.json").read_text(encoding="utf-8"))
    assert payload["ok"] is False
    assert "src.core.tsumugi_worker" in payload["error"]
    assert "ModuleNotFoundError" in payload["traceback"]


def test_worker_without_streams_reports_model_error(tmp_path, monkeypatch):
    def fail(audio, output):
        raise RuntimeError(OOM)

    output = tmp_path / "output.json"
    monkeypatch.setattr(tsumugi_worker, "_transcribe_chords", fail)
    with monkeypatch.context() as patch:
        patch.setattr(sys, "stdout", None)
        patch.setattr(sys, "stderr", None)
        code = tsumugi_worker.run_chord_worker(["--audio", "in.wav", "--output", str(output)])
    assert code == 1
    assert not output.exists()
    payload = json.loads(output.with_suffix(".error.json").read_text(encoding="utf-8"))
    assert payload["error"] == OOM
    assert "RuntimeError" in payload["traceback"]


def test_unwritable_error_file_does_not_mask_failure_or_duplicate_trace(
    tmp_path, monkeypatch, capsys
):
    def fail(audio, output):
        raise RuntimeError("original failure")

    output = tmp_path / "missing" / "output.json"
    monkeypatch.setattr(tsumugi_worker, "_transcribe_chords", fail)
    assert tsumugi_worker.run_chord_worker(["--audio", "in.wav", "--output", str(output)]) == 1
    captured = capsys.readouterr()
    assert captured.out == ""
    assert captured.err.count("Traceback (most recent call last)") == 1
    assert "RuntimeError: original failure" in captured.err


def test_worker_always_exits_even_when_driver_error_cannot_be_formatted(tmp_path, monkeypatch):
    class DriverError(Exception):
        def __str__(self):
            raise RuntimeError("driver unavailable during shutdown")

    def fail(audio, output):
        raise DriverError()

    output = tmp_path / "output.json"
    monkeypatch.setattr(tsumugi_worker, "_transcribe_chords", fail)
    assert tsumugi_worker.run_chord_worker(["--audio", "in.wav", "--output", str(output)]) == 1
    report = json.loads(output.with_suffix(".error.json").read_text(encoding="utf-8"))
    assert report["error"] == "DriverError"
    assert "DriverError" in report["traceback"]


@pytest.mark.parametrize("locale", tuple(Translator.AVAILABLE_LANGUAGES))
def test_oom_reaches_desktop_in_parent_language_despite_nonempty_log(
    tmp_path, monkeypatch, qtbot, locale, caplog
):
    import numpy as np
    import soundfile as sf

    from src.gui.widgets.chord_midi_page import ChordMidiPage

    set_language(locale)
    source = tmp_path / "原音.flac"
    sf.write(source, np.zeros(24000), 24000)
    destination = tmp_path / "out.mid"
    monkeypatch.setattr(chord_analysis, "get_runtime_data_dir", lambda: tmp_path)
    monkeypatch.setenv("MUSIC_TO_MIDI_INFERENCE_LOCK_DIR", str(tmp_path / "locks"))

    def failing_command(audio, output):
        # A real subprocess with a startup log and no stream for the exception.
        script = (
            "import sys\n"
            "from src.core import tsumugi_worker as worker\n"
            "print('startup diagnostic', flush=True)\n"
            "sys.stderr = sys.stdout = None\n"
            "def fail(audio, output):\n"
            f"    raise RuntimeError({OOM!r})\n"
            "worker._transcribe_chords = fail\n"
            "sys.exit(worker.run_chord_worker())\n"
        )
        return [sys.executable, "-c", script, "--audio", str(audio), "--output", str(output)]

    monkeypatch.setattr(chord_analysis, "chord_worker_command", failing_command)
    page = ChordMidiPage(source, destination, 0)
    qtbot.addWidget(page)
    page.show()
    try:
        qtbot.waitUntil(lambda: page.state == "failed", timeout=10000)
        assert page.error == t("muscriptor_result.chord_cuda_oom")
        assert "CUDA" in page.error and page.error in page.status.text()
        assert "startup diagnostic" not in page.status.text()
        assert OOM in caplog.text
        assert not page.progress.isVisible()
        assert not destination.exists()
        assert not list((tmp_path / "chords").rglob("*.json"))
        for language in Translator.AVAILABLE_LANGUAGES:
            set_language(language)
            page.update_translations()
            assert page.error == t("muscriptor_result.chord_cuda_oom")
            assert page.error in page.status.text()
    finally:
        page.shutdown()


@pytest.mark.parametrize("sidecar", ["{", "[]", "null", '{"error":42}', '{"error":"  "}'])
def test_unusable_error_file_preserves_captured_log(tmp_path, sidecar):
    output = tmp_path / "output.json"
    output.with_suffix(".error.json").write_text(sidecar, encoding="utf-8")
    log = tmp_path / "model.log"
    log.write_text("model load failed\n", encoding="utf-8")
    command = chord_analysis.chord_worker_command("input.wav", output)
    assert chord_analysis._worker_failure_detail(command, log, 1) == "model load failed"


@pytest.mark.parametrize("locale", tuple(Translator.AVAILABLE_LANGUAGES))
def test_failure_diagnostics_and_empty_log_fallback(tmp_path, locale):
    set_language(locale)
    output = tmp_path / "output.json"
    command = chord_analysis.chord_worker_command("input.wav", output)
    log = tmp_path / "model.log"
    log.write_text("model loading", encoding="utf-8")
    for error, expected in (
        (CUDA_DEVICE_ERROR, t("muscriptor_result.chord_cuda_device")),
        ("CPU out of memory", "CPU out of memory"),
        ("invalid checkpoint", "invalid checkpoint"),
    ):
        output.with_suffix(".error.json").write_text(json.dumps({"error": error}), encoding="utf-8")
        assert str(chord_analysis._worker_failure_detail(command, log, 1)) == expected
    with pytest.raises(RuntimeError) as result:
        chord_analysis.run_chord_process(
            [sys.executable, "-c", "raise SystemExit(7)"],
            env=os.environ.copy(),
            log_path=log,
            cancel_check=lambda: False,
        )
    assert str(result.value) == t("muscriptor_result.chord_process_exit", code=7)
    assert "7" in str(result.value)


@pytest.mark.parametrize("locale", tuple(Translator.AVAILABLE_LANGUAGES))
def test_stalled_process_still_times_out_in_current_language(tmp_path, locale):
    set_language(locale)
    with pytest.raises(TimeoutError) as result:
        chord_analysis.run_chord_process(
            [sys.executable, "-c", "import time; time.sleep(10)"],
            env=os.environ.copy(),
            log_path=tmp_path / "model.log",
            cancel_check=lambda: False,
            timeout=0.1,
        )
    assert str(result.value) == t("muscriptor_result.chord_timeout")


def test_terminal_failure_reaps_worker_even_if_python_shutdown_stalls(tmp_path, caplog):
    import psutil

    output = tmp_path / "output.json"
    pid_file = tmp_path / "pid.txt"
    script = (
        "import os, sys, threading, time\n"
        "from pathlib import Path\n"
        "from src.utils.tsumugi_errors import report_chord_failure\n"
        f"Path({str(pid_file)!r}).write_text(str(os.getpid()))\n"
        "threading.Thread(target=time.sleep, args=(30,)).start()\n"
        "try:\n"
        f"    raise RuntimeError({OOM!r})\n"
        "except Exception as exc:\n"
        "    sys.exit(report_chord_failure(sys.argv, exc))\n"
    )
    start = time.monotonic()
    with pytest.raises(RuntimeError) as failure:
        chord_analysis.run_chord_process(
            [sys.executable, "-c", script, "--output", str(output)],
            env=os.environ.copy(),
            log_path=tmp_path / "model.log",
            cancel_check=lambda: False,
            timeout=10,
        )
    assert time.monotonic() - start < 5
    assert str(failure.value) == t("muscriptor_result.chord_cuda_oom")
    assert not psutil.pid_exists(int(pid_file.read_text()))
    assert caplog.text.count("Traceback (most recent call last)") == 1


@pytest.mark.skipif(os.name != "nt", reason="Windows launcher and inherited log handles")
@pytest.mark.parametrize("reason", ["cancel", "failure"])
def test_windows_worker_descendants_release_log_before_cleanup(tmp_path, reason):
    import psutil

    pidfile = tmp_path / "child.pid"
    output = tmp_path / "output.json"
    log = tmp_path / "model.log"
    child = (
        "import os, time, pathlib\n"
        f"pathlib.Path({str(pidfile)!r}).write_text(str(os.getpid()))\n"
        "time.sleep(30)\n"
    )
    script = (
        "import subprocess, sys, time\n"
        "from pathlib import Path\n"
        "from src.utils.tsumugi_errors import report_chord_failure\n"
        f"subprocess.Popen([sys.executable, '-c', {child!r}], stdout=sys.stdout)\n"
        f"while not Path({str(pidfile)!r}).exists(): time.sleep(0.01)\n"
        f"if {reason == 'failure'}: report_chord_failure(sys.argv, RuntimeError({OOM!r}))\n"
        "time.sleep(30)\n"
    )
    expected = InterruptedError if reason == "cancel" else RuntimeError
    with pytest.raises(expected) as error:
        chord_analysis.run_chord_process(
            [sys.executable, "-c", script, "--output", str(output)],
            env=os.environ.copy(),
            log_path=log,
            cancel_check=lambda: reason == "cancel" and pidfile.exists() and pidfile.stat().st_size,
            timeout=10,
        )
    if reason == "failure":
        assert str(error.value) == t("muscriptor_result.chord_cuda_oom")
    assert not psutil.pid_exists(int(pidfile.read_text()))
    log.unlink()


@pytest.mark.parametrize("content", ["{", '{"ok": true}', '{"error": "incomplete"}'])
def test_incomplete_or_nonterminal_report_does_not_kill_work(tmp_path, content):
    output = tmp_path / "output.json"
    script = (
        "import sys, time\n"
        "from pathlib import Path\n"
        "output = Path(sys.argv[-1])\n"
        f"output.with_suffix('.error.json').write_text({content!r})\n"
        "time.sleep(0.2)\n"
        "output.write_text('completed')\n"
    )
    chord_analysis.run_chord_process(
        [sys.executable, "-c", script, "--output", str(output)],
        env=os.environ.copy(),
        log_path=tmp_path / "model.log",
        cancel_check=lambda: False,
    )
    assert output.read_text() == "completed"


def test_chord_lane_accepts_first_retry_and_updates_error_in_place(qtbot, tmp_path, monkeypatch):
    from PyQt6.QtCore import QPoint, Qt
    from PyQt6.QtTest import QTest

    from src.gui.widgets import midi_chord_lane
    from src.gui.widgets.muscriptor_result import MuscriptorResultWidget

    attempts = []
    states = []

    def analyze(audio_path, **kwargs):
        attempts.append(audio_path)
        if len(attempts) == 1:
            raise InterruptedError("unexpected I/O interruption")
        raise RuntimeError(chord_analysis._chord_failure_message(OOM))

    monkeypatch.setattr(midi_chord_lane, "analyze_audio_chords", analyze)
    source = tmp_path / "input.wav"
    widget = MuscriptorResultWidget(str(source), [], muscriptor_groups=False)
    qtbot.addWidget(widget)
    lane = widget.chord_lane
    widget.show()

    def retry_immediately():
        if lane.state == "chord_analysis_failed":
            states.append((lane.worker, lane.toolTip()))
            if len(states) == 1:
                QTest.mouseClick(lane, Qt.MouseButton.LeftButton, pos=QPoint(20, 15))
                assert lane.toolTip() == t("muscriptor_result.chord_hint")

    lane.chords_changed.connect(retry_immediately)
    try:
        lane.analyze_audio(source)
        qtbot.waitUntil(lambda: len(states) == 2)
        assert attempts == [source, source]
        assert states[0] == (None, "unexpected I/O interruption")
        assert states[1] == (None, t("muscriptor_result.chord_cuda_oom"))
        widget._on_chord_controls_changed(False, 0)
        assert widget.chord_controls.status.toolTip() == lane.error
        for locale in Translator.AVAILABLE_LANGUAGES:
            set_language(locale)
            widget.update_translations()
            assert lane.toolTip() == lane.error == t("muscriptor_result.chord_cuda_oom")
            assert widget.chord_controls.status.toolTip() == lane.error
    finally:
        widget.shutdown()
