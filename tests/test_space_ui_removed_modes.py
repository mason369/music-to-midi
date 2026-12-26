from pathlib import Path


def test_space_ui_uses_shared_i18n_labels():
    source_text = Path("space/app.py").read_text(encoding="utf-8")

    for expected_text in (
        "from src.i18n.translator import Translator",
        "SPACE_LANGUAGE",
        "SPACE_TRANSLATOR",
        "space.ui.audio_input",
        "space.status.complete_header",
        "space.ui.footer_powered_by",
    ):
        assert expected_text in source_text

    assert "tempfile.gettempdir()" in source_text
    assert 'LOG_FILE = os.path.join(APP_TEMP_DIR, "midi_process.log")' in source_text
    assert 'LOG_FILE = "/tmp/midi_process.log"' not in source_text
    assert "_normalize_json_schema_bool_nodes" in source_text
    assert "Component.api_info = _patched_component_api_info" in source_text
    assert 'if __name__ == "__main__":' in source_text
    assert "configure_uvicorn_websocket_protocol()" in source_text
    assert ("        allowed_paths=gradio_allowed_paths(SPACE_OUTPUT_INSTANCE),") in source_text


def test_space_forces_and_verifies_the_pinned_aria_source_identity(monkeypatch):
    import subprocess
    import sys

    import pytest

    from space import app
    from src.core import aria_amt_transcriber

    calls = []

    def install(argv, **kwargs):
        calls.append(argv)
        return subprocess.CompletedProcess(argv, 0, stdout="")

    monkeypatch.setattr(app.subprocess, "run", install)
    monkeypatch.setattr(
        aria_amt_transcriber, "get_aria_amt_runtime_unavailable_reason", lambda: "bad hash"
    )
    with pytest.raises(RuntimeError, match="source identity validation failed"):
        app.ensure_aria_amt_runtime()
    assert calls == [
        [sys.executable, "-m", "src.utils.install_inference", "--only", "aria-amt", "--repair"]
    ]


def test_space_modes_and_model_preparation_match_the_shared_contract(monkeypatch):
    from space import app
    import pytest

    assert tuple(app.MODE_IDS) == (
        "smart", "dettato", "piano_transkun", "piano_transkun_v2_aug", "piano_aria_amt", "piano_bytedance_pedal",
    )
    called = []
    monkeypatch.setattr(app, "ensure_playback_soundfont", lambda: called.append(("sf2", ())))
    for fn in ("dettato", "beat_this", "aria_amt", "bytedance_piano", "transkun_v2_aug", "muscriptor"):
        monkeypatch.setattr(app, f"ensure_{fn}_weights", lambda *args, name=fn: called.append((name, args)))
    for mode, expected in (
        ("smart", [("muscriptor", ("medium",))]),
        ("dettato", [("dettato", ())]),
        ("piano_transkun", []),
        ("piano_transkun_v2_aug", [("transkun_v2_aug", ())]),
        ("piano_aria_amt", [("aria_amt", ())]),
        ("piano_bytedance_pedal", [("bytedance_piano", ())]),
    ):
        called.clear()
        app._prepare_request_models(mode, "medium")
        assert called == [("beat_this", ()), ("sf2", ()), *expected]

    for mode in ("vocal_split", "six_stem_split"):
        with pytest.raises(RuntimeError, match="Unsupported processing mode"):
            app._build_space_request_config(mode, "large")
    with pytest.raises(ValueError):
        app._build_space_request_config("smart", "unknown")


def test_project_checks_duration_and_prepares_requested_model_before_gpu(monkeypatch):
    from space import app
    from src.web_api.schemas import InferenceOptions

    calls = []

    class Engine:
        def run(self, **kwargs):
            calls.append(("gpu", kwargs["options"]["processing_mode"]))

    monkeypatch.setattr(app, "ZERO_GPU", True)
    monkeypatch.setattr(app, "project_delegate", Engine)
    monkeypatch.setattr(
        app, "_estimate_zerogpu_duration",
        lambda path, *args: calls.append(("duration", path, *args[:2])),
    )
    monkeypatch.setattr(
        app, "_prepare_request_models", lambda *args: calls.append(("prepare", *args[:2]))
    )
    for mode in app.MODE_IDS:
        calls.clear()
        options = InferenceOptions(
            processing_mode=mode, muscriptor_model="medium",
            transcription_backend="dettato" if mode == "dettato" else "muscriptor",
        ).model_dump(mode="json")
        app.ProjectEngine().run(source_path=Path("test.wav"), options=options)
        assert calls == [
            ("duration", "test.wav", mode, options["muscriptor_model"]),
            ("prepare", mode, options["muscriptor_model"]),
            ("gpu", mode),
        ]


def test_gradio_conversion_is_explicit_and_only_direct_midi_actions_are_bound():
    source = Path("space/app.py").read_text(encoding="utf-8")
    assert source.count("concurrency_id=GPU_CONCURRENCY_ID") == 1
    assert "concurrency_limit=1" in source
    assert "fn=_next_render_revision" in source
    assert "fn=convert_audio_to_midi" in source
    for retired in ("_convert_one_track", "track_mixer_runtime", "_separate_impl", "yourmt3", "miros"):
        assert retired not in source.lower()
