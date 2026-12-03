"""Model identity, complete chord vocabulary, native timing and worker contracts."""

import copy
import hashlib
import json
import os
import sys
import time
from pathlib import Path

import pytest

from src.core.chord_analysis import chord_worker_command, run_chord_process
from src.core.midi_chords import QUALITIES, chord_pitches, read_chord_record, split_chords_at_bars
from src.utils.tsumugi_runtime import CHECKPOINT_SHA256, SOURCE_REVISION, RECIPE_ID

ROOT = Path(__file__).resolve().parents[1]


def chord_record():
    return dict(
        id="tsumugi_chords",
        source_revision=SOURCE_REVISION,
        checkpoint_sha256=CHECKPOINT_SHA256,
        recipe=RECIPE_ID,
        duration=4.02,
        frame_seconds=0.04,
        segments=[
            dict(start=0.0, end=1.95, label="C:maj7", symbol="CM7"),
            dict(start=1.95, end=3.1, label="D:min7", symbol="Dm7"),
            dict(start=3.1, end=4.0, label="N", symbol="N"),
        ],
    )


def test_chord_page_shows_decoded_pitches_while_midi_export_is_pending(qtbot, tmp_path, monkeypatch):
    import threading
    import wave
    from src.gui.widgets import chord_midi_page

    source, destination = tmp_path / "source.wav", tmp_path / "chords.mid"
    with wave.open(str(source), "wb") as stream:
        stream.setparams((1, 2, 8000, 0, "NONE", ""))
        stream.writeframes(bytes(2 * 32160))
    record = dict(chord_record(), beats=[0.0, 0.5], downbeats=[0.0])
    monkeypatch.setattr(chord_midi_page, "analyze_audio_chords", lambda *a, **kw: record)
    release = threading.Event()
    write = chord_midi_page.write_chord_midi

    def delayed_write(*args, **kwargs):
        assert release.wait(10)
        return write(*args, **kwargs)

    monkeypatch.setattr(chord_midi_page, "write_chord_midi", delayed_write)
    page = chord_midi_page.ChordMidiPage(source, destination, 0)
    qtbot.addWidget(page)
    page.show()
    try:
        qtbot.waitUntil(lambda: page.editor is not None)
        assert [n.pitch for n in page.editor.roll.notes] == [
            p for chord in read_chord_record(record) for p in chord.pitches
        ]
        assert not destination.exists()
        release.set()
        qtbot.waitUntil(lambda: page.state == "ready")
        assert destination.is_file()
    finally:
        release.set()
        page.shutdown()


@pytest.mark.parametrize("root", ["C", "C#", "D", "Eb", "E", "F", "F#", "G", "Ab", "A", "Bb", "B"])
@pytest.mark.parametrize("quality,intervals", list(QUALITIES.items()))
def test_base_harte_qualities_keep_their_intervals(root, quality, intervals):
    notes = chord_pitches(f"{root}:{quality}")
    assert tuple(note - notes[0] for note in notes) == intervals
    assert chord_pitches("N") == chord_pitches("X") == ()


def test_slash_bass_and_unrecognized_labels_are_never_simplified():
    assert chord_pitches("C:maj7/3") == (52, 60, 64, 67, 71)
    assert chord_pitches("Bb:min/5") == (53, 70, 73, 77)
    for invalid in ("H:maj", "C:invented", "Cmaj7", "", "C/9"):
        with pytest.raises(ValueError):
            chord_pitches(invalid)


def test_source_boundaries_are_lossless_and_fractional_tail_is_not_fabricated():
    original = chord_record()
    snapshot = copy.deepcopy(original)
    chords = read_chord_record(original)
    bars = split_chords_at_bars(chords, 120)
    assert original == snapshot
    assert [(c.start, c.end) for c in bars] == [(0.0, 1.95), (1.95, 2.0), (2.0, 3.1), (3.1, 4.0)]
    assert bars[-1].pitches == ()
    assert bars[-1].end < original["duration"]


@pytest.mark.parametrize(
    "field,value",
    [
        ("id", "omnizart"),
        ("checkpoint_sha256", "0" * 64),
        ("source_revision", "master"),
        ("recipe", "legacy"),
        ("duration", float("nan")),
        ("frame_seconds", 0),
        ("segments", []),
    ],
)
def test_wrong_or_missing_model_output_is_rejected(field, value):
    record = chord_record()
    record[field] = value
    with pytest.raises(ValueError):
        read_chord_record(record)


@pytest.mark.parametrize(
    "bad_start,bad_end", [(2.0, 3.1), (1.9, 3.1), (1.95, 1.95), (1.95, float("inf"))]
)
def test_gaps_overlaps_empty_and_nonfinite_intervals_fail(bad_start, bad_end):
    record = chord_record()
    record["segments"][1].update(start=bad_start, end=bad_end)
    with pytest.raises(ValueError):
        read_chord_record(record)


def test_worker_cancellation_reaps_the_real_child(tmp_path):
    pidfile = tmp_path / "pid.txt"
    command = [
        sys.executable,
        "-c",
        "import os,time,pathlib; pathlib.Path("
        + repr(str(pidfile))
        + ").write_text(str(os.getpid())); time.sleep(120)",
    ]
    start = time.monotonic()
    with pytest.raises(InterruptedError):
        run_chord_process(
            command, env=os.environ.copy(), log_path=tmp_path / "log", cancel_check=pidfile.exists
        )
    assert time.monotonic() - start < 5
    import psutil

    assert not psutil.pid_exists(int(pidfile.read_text()))


def test_failed_worker_reports_original_error(tmp_path):
    with pytest.raises(RuntimeError, match="actual model failure"):
        run_chord_process(
            [sys.executable, "-c", "raise RuntimeError('actual model failure')"],
            env=os.environ.copy(),
            log_path=tmp_path / "log",
            cancel_check=lambda: False,
        )


def test_frozen_worker_dispatch_and_all_resource_delivery_contracts(monkeypatch):
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    assert chord_worker_command("in.wav", "out.json")[1] == "--tsumugi-worker"
    main = (ROOT / "src/main.py").read_text(encoding="utf-8")
    assert main.index('"--tsumugi-worker" in sys.argv') < main.index(
        '"--self-test-gui-conversion" in sys.argv'
    )
    spec = (ROOT / "MusicToMidi.spec").read_text(encoding="utf-8")
    portable = (ROOT / "build_portable.ps1").read_text(encoding="utf-8")
    assert "resources/tsumugi-chords.json" in spec
    assert '_collect_tree(tsumugi_source_dir, "models/tsumugi-chords")' in spec
    assert "validate_tsumugi(tsumugi_source_dir)" in spec
    assert "validate_tsumugi(models_root / 'tsumugi-chords')" in portable
    assert "get_tsumugi_runtime" in portable and "Staged Tsumugi-Chords identity" in portable
    content = (ROOT / "resources/tsumugi-chords.json").read_text(encoding="utf-8")
    assert hashlib.sha256(content.encode()).hexdigest()[:12] in RECIPE_ID
    manifest = json.loads(content)
    assert manifest["chords"]["files"]["chord-model.safetensors"] == CHECKPOINT_SHA256
    assert manifest["Tsumugi-Chords"]["revision"] == SOURCE_REVISION
    assert "chord_lm.npz" in manifest["chords"]["files"]
    assert "sheetsage2/model.safetensors" in manifest["keys"]["files"]
    assert len([name for name in manifest["keys"]["files"] if name.startswith("heads/")]) == 4
    assert all("LICENSE" in component["files"] for component in manifest.values())


def test_tensions_alterations_slash_bass_and_symbol_survive_rendering():
    from src.gui.widgets.midi_chord_lane import _chord_presentation

    record = chord_record()
    record["segments"][0].update(label="C:7(*5,b5,b13)/b2", symbol="C7-5(b13)/Db")
    chord = read_chord_record(record)[0]
    assert chord.pitches == (49, 60, 64, 66, 70, 80)
    assert _chord_presentation(chord.label, chord.symbol)[0] == "C7-5(b13)/Db"


def test_corrupt_source_is_rejected_even_after_a_successful_validation(tmp_path, monkeypatch):
    from src.utils import tsumugi_runtime as runtime

    folder = tmp_path / "code"
    folder.mkdir()
    code = folder / "official.py"
    code.write_bytes(b"correct")
    manifest = {"code": {"files": {"official.py": hashlib.sha256(b"correct").hexdigest()}}}
    monkeypatch.setattr(runtime, "resource_manifest", lambda: manifest)
    runtime.validate_tsumugi(tmp_path)
    code.write_bytes(b"changed")
    with pytest.raises(ValueError, match="identity mismatch"):
        runtime.validate_tsumugi(tmp_path)


def test_standalone_chord_file_uses_model_intervals_and_atomic_save(tmp_path):
    import mido
    from src.core.chord_audio import write_chord_midi

    record = dict(chord_record(), beats=[0.1, 0.58, 1.06], downbeats=[0.1])
    destination = tmp_path / "chords.mid"
    beat, count = write_chord_midi(record, destination)
    assert beat.bpm == pytest.approx(125) and count == 8
    midi = mido.MidiFile(destination)
    assert midi.tracks[0].name == "Tsumugi-Chords"
    clock = 0.0
    starts = []
    for message in midi:
        clock += message.time
        if message.type == "note_on":
            starts.append((round(clock, 3), message.note))
    assert starts == [(0, p) for p in (60, 64, 67, 71)] + [(1.95, p) for p in (62, 65, 69, 72)]
    assert clock == pytest.approx(record["duration"], abs=0.0005)
    saved = destination.read_bytes()
    with pytest.raises(InterruptedError):
        write_chord_midi(record, destination, cancel_check=lambda: True)
    assert destination.read_bytes() == saved
    assert list(tmp_path.iterdir()) == [destination]
    record.update(beats=[], downbeats=[],
                  segments=[dict(start=0, end=record["duration"], label="N", symbol="N")])
    assert write_chord_midi(record, destination) == (None, 0)
    assert mido.MidiFile(destination).length == pytest.approx(record["duration"], abs=0.0005)
