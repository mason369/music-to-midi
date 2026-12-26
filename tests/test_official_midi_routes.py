from pathlib import Path

import mido
import pytest

from src.core.pipeline import MusicToMidiPipeline
from src.models.data_models import BeatInfo, Config


def _write_valid_backend_midi(path: str) -> None:
    midi = mido.MidiFile(type=1, ticks_per_beat=480)
    track = mido.MidiTrack()
    track.extend(
        [
            mido.MetaMessage("track_name", name="official", time=0),
            mido.Message("program_change", program=73, channel=0, time=0),
            mido.Message("control_change", control=11, value=87, channel=0, time=0),
            mido.Message("note_on", note=60, velocity=100, channel=0, time=0),
            mido.Message("note_off", note=60, velocity=0, channel=0, time=480),
        ]
    )
    midi.tracks.append(track)
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    midi.save(path)


@pytest.mark.parametrize("size", ["small", "medium", "large"])
def test_smart_preserves_muscriptor_writer_events(tmp_path, size):
    from unittest.mock import Mock

    pipeline = MusicToMidiPipeline(Config(muscriptor_model=size))
    beat = BeatInfo(bpm=120, beat_times=[0.0, 0.5, 1.0], downbeats=[0.0])
    pipeline._detect_beat_or_raise = lambda path: beat

    def write(audio_path, output_path, progress_callback):
        _write_valid_backend_midi(output_path)
        return output_path

    transcriber = Mock(last_detected_instruments=["flute"])
    transcriber.transcribe_to_midi.side_effect = write
    pipeline.muscriptor_transcriber = transcriber
    result = pipeline.process(str(tmp_path / "source.wav"), str(tmp_path))
    transcriber.set_beat_info.assert_called_once_with(beat)
    transcriber.unload_model.assert_called_once_with()
    assert result.total_notes == 1 and result.transcription_backend == "muscriptor"
    messages = list(mido.MidiFile(result.midi_path))
    assert any(m.type == "program_change" and m.program == 73 for m in messages)
    assert any(m.type == "control_change" and (m.control, m.value) == (11, 87) for m in messages)
    assert any(m.type == "note_on" and (m.note, m.velocity) == (60, 100) for m in messages)
