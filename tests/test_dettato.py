"""Dettato route, offline loading, timing, and cancellation contracts."""

import os
from hashlib import sha256
from pathlib import Path

import mido
import pytest
import yaml

from src.core import dettato_transcriber
from src.core.manual_midi import build_manual_midi_config
from src.core.pipeline import MusicToMidiPipeline
from src.model_profiles import primary_profile_id
from src.models.data_models import BeatInfo, Config
from src.projects.store import Workflow
from src.utils import dettato_downloader
from src.web_api.schemas import InferenceOptions, ManualMidiOptions


def test_space_card_lists_all_dettato_model_repositories():
    card = Path(__file__).resolve().parents[1] / "space" / "README.md"
    _, metadata, body = card.read_text("utf-8").split("---", 2)
    repos = yaml.safe_load(metadata)["models"]
    assert {f"kobimusic/{stage.name}" for stage in dettato_downloader.STAGES} <= set(repos)
    assert any("Dettato" in row for row in body.splitlines() if row.startswith("| 转写引擎 |"))


@pytest.mark.parametrize("key", ["processing_mode", "transcription_backend"])
def test_dettato_route_round_trip_and_switch(key):
    options = InferenceOptions(**{key: "dettato"})
    assert options.processing_mode == options.transcription_backend == "dettato"
    workflow = Workflow(primary=options)
    restored = Workflow.model_validate_json(workflow.model_dump_json()).primary
    assert restored == options
    assert (
        primary_profile_id(
            processing_mode=restored.processing_mode,
            transcription_backend=restored.transcription_backend,
            muscriptor_model=restored.muscriptor_model,
        )
        == "dettato"
    )
    config = Config(**{key: "dettato"})
    assert config.processing_mode == config.transcription_backend == "dettato"
    assert build_manual_midi_config(config, "muscriptor").processing_mode == "smart"
    assert build_manual_midi_config(config, "piano_transkun").processing_mode == "piano_transkun"
    constrained = Config(muscriptor_instruments=["acoustic_piano"])
    alternate = build_manual_midi_config(constrained, "dettato")
    assert alternate.transcription_backend == "dettato"
    assert alternate.muscriptor_instruments == []
    assert constrained.muscriptor_instruments == ["acoustic_piano"]


def test_project_cli_switches_cleanly_between_modes():
    from argparse import Namespace

    from src.projects.cli import workflow_from_arguments

    def switch(workflow, mode=None, backend=None):
        args = Namespace(mode=mode, backend=backend, profile=None, muscriptor_model=None)
        return workflow_from_arguments(args, workflow)

    source = Workflow(primary=InferenceOptions(muscriptor_instruments=["acoustic_piano"]))
    selected = switch(source, backend="dettato")
    assert selected.primary.processing_mode == "dettato"
    assert not selected.primary.muscriptor_instruments
    assert switch(selected, mode="smart").primary.transcription_backend == "muscriptor"
    assert switch(selected, mode="piano-transkun").primary.processing_mode == "piano_transkun"
    assert switch(selected, backend="muscriptor").primary.processing_mode == "smart"


def test_reject_conflicting_dettato_options():
    with pytest.raises(ValueError, match="automatically"):
        ManualMidiOptions(route="dettato", muscriptor_instruments=["acoustic_piano"])
    with pytest.raises(ValueError, match="dedicated piano"):
        InferenceOptions(processing_mode="piano_transkun", transcription_backend="dettato")
    with pytest.raises(ValueError, match="automatically"):
        InferenceOptions(processing_mode="dettato", muscriptor_instruments=["acoustic_piano"])


@pytest.fixture
def local_stage(tmp_path, monkeypatch):
    stage = dettato_downloader.Stage(
        "dettato", "test", 2, sha256(b"{}").hexdigest(), 3, sha256(b"abc").hexdigest()
    )
    monkeypatch.setattr(dettato_downloader, "STAGES", (stage,))
    monkeypatch.setenv("DETTATO_WEIGHTS", str(tmp_path))
    folder = tmp_path / stage.name
    folder.mkdir()
    (folder / "config.json").write_bytes(b"{}")
    return folder


def test_only_fixed_local_weights_are_accepted(tmp_path, local_stage):
    with pytest.raises(RuntimeError, match="missing"):
        dettato_downloader.validate_dettato_weights()
    weights = local_stage / "model.safetensors"
    weights.write_bytes(b"bad")
    with pytest.raises(RuntimeError, match="SHA-256 mismatch"):
        dettato_downloader.validate_dettato_weights()
    weights.write_bytes(b"abc")
    assert dettato_downloader.validate_dettato_weights() == tmp_path.resolve()


@pytest.mark.parametrize("previous", [None, b"short", b"bad"])
def test_explicit_preparation_repairs_only_invalid_files(local_stage, monkeypatch, previous):
    weights = local_stage / "model.safetensors"
    if previous is not None:
        weights.write_bytes(previous)
    downloads = []

    def fetch(*, repo_id, filename, revision, local_dir):
        downloads.append((repo_id, filename, revision))
        assert Path(local_dir).parent == local_stage
        (Path(local_dir) / filename).write_bytes(b"abc")

    monkeypatch.setattr("huggingface_hub.hf_hub_download", fetch)
    dettato_downloader.download_dettato_model()
    dettato_downloader.download_dettato_model()
    assert downloads == [("kobimusic/dettato", "model.safetensors", "test")]
    assert weights.read_bytes() == b"abc"
    assert not list(local_stage.glob(".dettato-*"))


@pytest.mark.parametrize("interrupt", [True, False])
def test_bad_download_preserves_previous_file(local_stage, monkeypatch, interrupt):
    weights = local_stage / "model.safetensors"
    weights.write_bytes(b"bad")

    def fetch(*, filename, local_dir, **_):
        (Path(local_dir) / filename).write_bytes(b"xyz")
        if interrupt:
            raise InterruptedError("transfer interrupted")

    monkeypatch.setattr("huggingface_hub.hf_hub_download", fetch)
    with pytest.raises(InterruptedError if interrupt else RuntimeError):
        dettato_downloader.download_dettato_model()
    assert weights.read_bytes() == b"bad"
    assert not list(local_stage.glob(".dettato-*"))


def test_failed_load_restores_environment(tmp_path, monkeypatch):
    class Broken:
        @staticmethod
        def from_pretrained(device):
            assert os.environ["DETTATO_WEIGHTS"] == str(tmp_path)
            raise RuntimeError("load failed")

    from types import SimpleNamespace

    monkeypatch.delenv("DETTATO_WEIGHTS", raising=False)
    monkeypatch.setattr(dettato_transcriber, "_runtime", lambda: SimpleNamespace(Dettato=Broken))
    monkeypatch.setattr(dettato_transcriber, "validate_dettato_weights", lambda: tmp_path)
    with pytest.raises(RuntimeError, match="load failed"):
        dettato_transcriber._load_model("cpu")
    assert "DETTATO_WEIGHTS" not in os.environ


@pytest.mark.parametrize("rate", [22050, 40000, 48000])
def test_native_rate_survives_flac_decode(tmp_path, rate):
    import numpy as np
    import soundfile as sf

    source = tmp_path / "source.flac"
    sf.write(source, np.zeros(rate), rate)
    wave = MusicToMidiPipeline._ensure_wav(str(source), str(tmp_path), native_rate=True)
    assert sf.info(wave).samplerate == rate


@pytest.mark.parametrize("cancel", [False, True])
def test_same_name_reference_never_overwrites_transcription_or_recording(
    tmp_path, monkeypatch, cancel
):
    import numpy as np
    import soundfile as sf

    source = tmp_path / "audio" / "song.flac"
    reference = tmp_path / "reference" / "song.flac"
    original = tmp_path / "song.wav"
    for path, rate in [(source, 22050), (reference, 48000), (original, 32000)]:
        path.parent.mkdir(exist_ok=True)
        sf.write(path, np.zeros(rate), rate)
    before = original.read_bytes()
    pipeline = MusicToMidiPipeline(Config(processing_mode="dettato"))
    references = []

    def inspect_audio(audio, output):
        reference_wave = Path(pipeline._tempo_audio_path)
        references.append(reference_wave)
        assert sf.info(audio).samplerate == 22050
        assert sf.info(reference_wave).samplerate == 44100
        assert Path(audio).name == "song.wav"
        if cancel:
            raise InterruptedError
        return audio

    monkeypatch.setattr(pipeline, "_process_dettato", inspect_audio)
    args = (str(source), str(tmp_path))
    if cancel:
        with pytest.raises(InterruptedError):
            pipeline.process(*args, tempo_audio_path=str(reference))
    else:
        decoded = pipeline.process(*args, tempo_audio_path=str(reference))
        assert sf.info(decoded).samplerate == 22050
    assert original.read_bytes() == before
    assert not references[0].parent.exists()


def _stage_midi(audio, path, config, checkpoint, report):
    midi = mido.MidiFile(ticks_per_beat=480)
    conductor = midi.add_track()
    conductor.append(mido.MetaMessage("set_tempo", tempo=500000))
    for channel, program, pitch in ((0, 24, 60), (9, 0, 36)):
        track = midi.add_track()
        track.append(mido.Message("program_change", channel=channel, program=program))
        track.append(mido.Message("note_on", channel=channel, note=pitch, velocity=84, time=960))
        track.append(mido.Message("note_off", channel=channel, note=pitch, time=480))
    midi.save(path)
    return ["guitar", "Drums"], []


@pytest.mark.parametrize(
    "beat, onset",
    [
        (BeatInfo(90, time_signature=(3, 4)), 1.0),
        (BeatInfo(60, source_bpm=120), 2.0),
        (BeatInfo(120, tempo_map=[(0.0, 120), (0.5, 80)]), 1.0),
    ],
)
def test_project_timing_preserves_drums_and_instrument(tmp_path, monkeypatch, beat, onset):
    pipeline = MusicToMidiPipeline(Config(processing_mode="dettato"))
    monkeypatch.setattr(pipeline, "_detect_beat_or_raise", lambda _: beat)
    monkeypatch.setattr(dettato_transcriber, "transcribe", _stage_midi)
    result = pipeline._process_dettato("source.wav", str(tmp_path))
    assert result.transcription_backend == "dettato"
    assert result.total_notes == 2
    assert result.detected_instruments == ["guitar", "Drums"]
    midi = mido.MidiFile(result.midi_path)
    seconds = 0
    channels = set()
    for msg in midi:
        seconds += msg.time
        if msg.type == "note_on" and msg.velocity:
            assert seconds == pytest.approx(onset, abs=0.002)
            assert msg.velocity == 84
            channels.add(msg.channel)
    assert channels == {0, 9}
    assert any(msg.type == "program_change" and msg.program == 24 for msg in midi)
    if beat.tempo_map:
        assert [m.tempo for m in midi if m.type == "set_tempo"] == [500000, 750000]


def test_cancel_does_not_overwrite_an_existing_midi(tmp_path, monkeypatch):
    pipeline = MusicToMidiPipeline(Config(processing_mode="dettato"))
    monkeypatch.setattr(pipeline, "_detect_beat_or_raise", lambda _: BeatInfo(120))
    previous = tmp_path / "source_dettato.mid"
    previous.write_bytes(b"keep")

    def cancel(*args):
        result = _stage_midi(*args)
        pipeline.cancel()
        return result

    monkeypatch.setattr(dettato_transcriber, "transcribe", cancel)
    with pytest.raises(InterruptedError):
        pipeline._process_dettato("source.wav", str(tmp_path))
    assert previous.read_bytes() == b"keep"
    assert list(tmp_path.iterdir()) == [previous]
