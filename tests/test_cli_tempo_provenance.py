"""Independent audio can use an explicit tempo reference."""
import io
import json


from src.cli import app


class TrackEngine:
    def __init__(self):
        self.calls = []

    def run(self, **kwargs):
        self.calls.append(kwargs)
        from src.web_api.engine import ArtifactSpec, ExecutionResult
        path = kwargs["output_dir"] / "piano.mid"
        path.write_bytes(b"MThd")
        return ExecutionResult({"mode": "manual_midi"}, (ArtifactSpec("midi", "midi", path),))




def manual(tmp_path, tracks, *extra):
    engine, text, error = TrackEngine(), io.StringIO(), io.StringIO()
    code = app.main(
        ["track-to-midi", *map(str, tracks), "--route", "piano_transkun",
         "-o", str(tmp_path / "midi"), *extra],
        engine_factory=lambda: engine, stdout=text, stderr=error,
        install_signal_handlers=False,
    )
    return code, engine, text.getvalue(), error.getvalue()


def test_explicit_tempo_source_takes_precedence_for_an_edited_stem(tmp_path):
    stem = tmp_path / "piano.wav"
    stem.write_bytes(b"user edited this stem")
    replacement = tmp_path / "new_reference.wav"
    replacement.write_bytes(b"new reference")
    code, engine, _, error = manual(tmp_path, [stem], "--tempo-source", str(replacement))
    assert code == 0, error
    assert engine.calls[0]["tempo_source_path"] == replacement


def test_dry_run_displays_the_original_that_will_actually_be_used(tmp_path):
    stem = tmp_path / "piano.wav"
    stem.write_bytes(b"piano")
    code, engine, text, error = manual(tmp_path, [stem], "--dry-run", "--json")
    assert code == 0, error
    planned = json.loads(text.splitlines()[0])
    assert planned["tempo_source"] == str(stem)
    assert not engine.calls


def test_standalone_audio_has_no_invented_original(tmp_path):
    source = tmp_path / "standalone.wav"
    source.write_bytes(b"standalone")
    code, engine, _, error = manual(tmp_path, [source])
    assert code == 0, error
    assert engine.calls[0]["tempo_source_path"] is None
