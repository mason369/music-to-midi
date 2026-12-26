from __future__ import annotations

import shutil
import subprocess
import time
from pathlib import Path
from unittest import mock

import pytest
from fastapi.testclient import TestClient
from PyQt6.QtCore import QMimeData, QPointF, Qt, QUrl
from PyQt6.QtGui import QDropEvent

from tests.test_persistent_projects import Engine, audio, project
from src.projects import ProjectRunner, ProjectStore
from src.web_api.app import create_app
from src.web_api.jobs import JobManager


def wait_project(client, project_id):
    deadline = time.monotonic() + 10
    while time.monotonic() < deadline:
        response = client.get(f"/api/v1/projects/{project_id}")
        assert response.status_code == 200, response.text
        snapshot = response.json()
        if not snapshot["active"]:
            assert not snapshot.get("service_error"), snapshot
            return snapshot
        time.sleep(0.01)
    raise AssertionError("project did not finish")


def test_web_song_switch_round_trips_quantization_and_export_settings(tmp_path):
    node = shutil.which("node")
    if not node:
        pytest.skip("Node is required to execute frontend scripts")
    web = Path(__file__).resolve().parents[1] / "web"
    app = (web / "app.js").read_text("utf-8")
    build_options = app[
        app.index("function buildMidiEnhancements()") : app.index("function buildInferenceOptions()")
    ]
    script = tmp_path / "settings.cjs"
    script.write_text(
        (web / "projects.js").read_text("utf-8")
        + "\n"
        + build_options
        + r"""
const assert = require("node:assert/strict");
const state = {sourceObjectUrl: ""};
const controls = {};
const $ = id => controls[id] ??= {set value(v) {this.text = String(v);}, get value() {return this.text;}};
function renderModes() {}
function updateConditionalControls() {}
function updateStartLabel() {}
function updateReadyState() {}
function setSelectedValues() {}
function formatBytes(size) { return String(size); }
function artifactUrl(asset) { return asset.download_url; }

const custom = {
  quantize_strength:0.37, quantize_triplet:true, quantize_auto:true,
  midi_export:{bpm:112, beats_per_bar:6, beat_unit:8, first_downbeat:0,
    beat_scale:2, fill_gaps:0.25, trim_leading_bars:true, smooth_tempo:true},
};
const defaults = {quantize_strength:1, quantize_triplet:false, quantize_auto:false, midi_export:null};
const panel = new MusicProjects(null);
panel.project = {
  storage_id:"p",
  songs:[custom, defaults, {...defaults, quantize_strength:0}].map((primary, id) =>
    ({id, workflow:{primary}, name:"sample.wav", source:{size:16,path:"input.wav"}})),
};
for (const index of [0, 1, 2, 0]) {
  panel.songId = index;
  panel.loadSettings();
  assert.deepEqual(buildMidiEnhancements(), panel.song().workflow.primary);
}
""",
        encoding="utf-8",
    )
    subprocess.run([node, str(script)], check=True, timeout=15)


def test_upload_returns_canonical_song_id_even_for_duplicate_names(tmp_path):
    manager = JobManager(tmp_path / "api", engine=Engine())
    try:
        with TestClient(create_app(manager=manager)) as client:
            pid = client.post("/api/v1/projects", json={"name": "same-name"}).json()["storage_id"]

            def upload(filename, value):
                data = audio(tmp_path / filename, value).read_bytes()
                response = client.post(
                    f"/api/v1/projects/{pid}/songs",
                    files={"file": (filename, data, "audio/wav")},
                )
                assert response.status_code == 200, response.text
                return response.json()

            first = upload("sample.wav", 1)
            second = upload("sample.wav", 2)
            duplicate = upload("renamed.wav", 2)
            assert len(duplicate["songs"]) == 2
            assert first["uploaded_song_id"] != second["uploaded_song_id"]
            assert second["uploaded_song_id"] == duplicate["uploaded_song_id"]
            assert duplicate["uploaded_song_id"] == duplicate["songs"][1]["id"]
    finally:
        manager.close()


def test_http_create_add_configure_run_reopen_continue_and_archive(tmp_path):
    engine = Engine()
    manager = JobManager(tmp_path / "api", engine=engine)
    try:
        with TestClient(create_app(manager=manager)) as client:
            created = client.post("/api/v1/projects", json={"name": "test"})
            assert created.status_code == 201, created.text
            pid = created.json()["storage_id"]
            wav = audio(tmp_path / "song.wav")
            with wav.open("rb") as stream:
                added = client.post(
                    f"/api/v1/projects/{pid}/songs", files={"file": (wav.name, stream, "audio/wav")}
                )
            assert added.status_code == 200, added.text
            workflow = {
            "primary": {"processing_mode": "piano_transkun"},
            }
            configured = client.put(
                f"/api/v1/projects/{pid}/workflow",
                json={"workflow": workflow, "revision": added.json()["revision"]},
            )
            assert configured.status_code == 200, configured.text
            assert not engine.calls
            assert client.post(f"/api/v1/projects/{pid}/run", json={}).status_code == 202
            done = wait_project(client, pid)
            assert done["status"] == "succeeded", done
            assert len(engine.calls) == 1
            assert client.post(f"/api/v1/projects/{pid}/run", json={}).status_code == 202
            wait_project(client, pid)
            assert len(engine.calls) == 1
            exported = client.get(f"/api/v1/projects/{pid}/archive")
            assert exported.status_code == 200, exported.text
            imported = client.post(
                "/api/v1/projects/import",
                files={"file": ("test.mtmproject", exported.content, "application/zip")},
            )
            assert imported.status_code == 201, imported.text
            new_pid = imported.json()["storage_id"]
            client.post(f"/api/v1/projects/{new_pid}/run", json={})
            assert wait_project(client, new_pid)["status"] == "succeeded"
            assert len(engine.calls) == 1
    finally:
        manager.close()


def test_qt_multifile_drop_and_reopen_completed_midi(qtbot, tmp_path):
    from src.gui.main_window import MainWindow
    from src.models.data_models import Config

    store = project(tmp_path)
    ProjectRunner(store, Engine).run()
    document = store.load()
    for step in document.songs[0].checkpoints.values():
        if any(a.kind == "midi" for a in step.artifacts):
            step.result["beat"] = {"bpm": 120, "source_bpm": 120}
    store.save(document)
    with mock.patch.object(MainWindow, "_start_gpu_detection", return_value=None):
        window = MainWindow(Config())
    qtbot.addWidget(window)
    window.output_dir_edit.setText(str(tmp_path / "output"))
    panel = window.project_panel
    panel.store = store
    panel.refresh()
    panel.restore_result()
    assert window.muscriptor_result_widget is not None
    workbench = window.muscriptor_result_widget
    panel.refresh()
    panel.update_translations()
    assert window.muscriptor_result_widget is workbench
    first = audio(tmp_path / "more1.wav", 2)
    second = audio(tmp_path / "more2.wav", 3)
    mime = QMimeData()
    mime.setUrls([QUrl.fromLocalFile(str(first)), QUrl.fromLocalFile(str(second))])
    event = QDropEvent(
        QPointF(10, 10),
        Qt.DropAction.CopyAction,
        mime,
        Qt.MouseButton.LeftButton,
        Qt.KeyboardModifier.NoModifier,
    )
    window.dropzone.dropEvent(event)
    assert len(panel.store.load().songs) == 3
    assert window.worker is None
    assert window.dropzone.file_label.text().endswith(first.name)
    assert window.muscriptor_result_widget is None
    panel.songs.setCurrentIndex(2)
    assert window.dropzone.file_label.text().endswith(second.name)
    assert Path(window.current_file) == panel.store.verify(panel.song().source)
    assert window.start_btn.isEnabled()
    panel.store.verify(panel.store.load().songs[1].source).unlink()
    panel.songs.setCurrentIndex(1)
    assert window.current_file is None and not window.start_btn.isEnabled()
    assert panel.words["error"] in panel.status.text()
    panel.songs.setCurrentIndex(2)
    assert window.start_btn.isEnabled()
    with mock.patch("PyQt6.QtWidgets.QFileDialog.getExistingDirectory", return_value=str(tmp_path)):
        panel.new()
    assert window.current_file is None
    assert not window.start_btn.isEnabled()
    assert window.dropzone.file_label.isHidden()
    assert not window.workspace_tabs.isTabEnabled(1)
    window.close()


@pytest.mark.parametrize("midi_route", [
    "piano_transkun", "piano_transkun_v2_aug", "piano_aria_amt", "piano_bytedance_pedal",
    "muscriptor", "muscriptor:medium", "muscriptor:small",
])
def test_reopened_project_midi_opens_editor_without_repeating_inference(
    qtbot, tmp_path, midi_route
):
    from src.gui.main_window import MainWindow
    from src.models.data_models import Config
    from src.projects import Workflow
    from src.web_api.schemas import InferenceOptions
    from dataclasses import replace

    class EditorEngine(Engine):
        def run(self, **values):
            result = super().run(**values)
            # Match the real engine's persisted BPM contract; the fixture MIDI
            # uses the standard 500000 us/beat (120 BPM) tempo.
            if any(a.kind == "midi" for a in result.artifacts):
                result = replace(result, result={
                    **result.result,
                    "beat": {
                        "bpm": 120, "source_bpm": 120, "time_signature": [4, 4],
                        "beat_times": [0.0, 0.5],
                    },
                })
            return result

    engine = EditorEngine()
    store = ProjectStore(tmp_path / "direct")
    store.create(workflow=Workflow(primary=InferenceOptions(
        processing_mode="smart" if midi_route.startswith("muscriptor") else midi_route,
        muscriptor_model=midi_route.partition(":")[2] or "large",
    )))
    store.add([audio(tmp_path / "source.wav")])
    assert ProjectRunner(store, lambda: engine).run()["status"] == "succeeded"
    count = len(engine.calls)
    with mock.patch.object(MainWindow, "_start_gpu_detection", return_value=None):
        window = MainWindow(Config())
    qtbot.addWidget(window)
    panel = window.project_panel
    panel.store = ProjectStore(store.path)
    try:
        panel.refresh()
        panel.restore_result()
        song = store.load().songs[0]
        widget = window.muscriptor_result_widget
        assert widget is not None
        assert widget.muscriptor_groups == midi_route.startswith("muscriptor")
        checkpoint = song.checkpoints[song.primary_key]
        assert Path(widget.audio_path) == store.verify(song.source)
        midi = next(a for a in checkpoint.artifacts if a.kind == "midi")
        assert Path(widget.midi_path) == store.verify(midi)
        qtbot.waitUntil(lambda: widget._asset_worker is None, timeout=15000)
        assert widget._playback_engine.is_configured, widget.status_label.text()
        previous_render = widget._original_assets.transcription_wav
        previous_cache = widget._preview_root
        panel.restore_result()
        widget = window.muscriptor_result_widget
        qtbot.waitUntil(lambda: widget._asset_worker is None, timeout=15000)
        assert widget._playback_engine.is_configured, widget.status_label.text()
        assert widget._original_assets.transcription_wav != previous_render
        assert not previous_cache.exists()
        assert len(engine.calls) == count
        assert store.verify(midi).is_file()
    finally:
        window.close()


def test_gradio_shared_project_ui_builds_without_loading_models(tmp_path):
    import gradio as gr
    from src.gui.web.project_workbench import build_project_workbench

    engine = Engine()
    with gr.Blocks() as demo:
        build_project_workbench(tmp_path, engine_factory=lambda: engine)
    config = demo.get_config_file()
    assert any(c["type"] == "browserstate" for c in config["components"])
    assert any(
        c["type"] == "file" and c["props"].get("file_count") == "multiple"
        for c in config["components"]
    )
    assert not engine.calls


def test_project_configuration_allows_frontend_cors_preflight(tmp_path):
    manager = JobManager(tmp_path, start_worker=False)
    try:
        with TestClient(create_app(manager=manager)) as client:
            response = client.options(
                "/api/v1/projects/anything/workflow",
                headers={
                    "Origin": "http://127.0.0.1:5173",
                    "Access-Control-Request-Method": "PUT",
                    "Access-Control-Request-Headers": "content-type",
                },
            )
            assert response.status_code == 200, response.text
            assert "PUT" in response.headers["access-control-allow-methods"]
    finally:
        manager.close()


def test_project_midi_soundfont_context_survives_export_import(tmp_path):
    from src.projects.results import ProjectResults
    from src.projects.service import ProjectService
    from src.web_api.soundfonts import install_soundfont_routes
    from tests.test_soundfont_library import soundfont_directory
    from fastapi import FastAPI

    service = ProjectService(tmp_path / "projects", Engine)
    created = service.create("test")
    store = service.store(created["storage_id"])
    store.add([audio(tmp_path / "song.wav")])
    ProjectRunner(store, Engine).run()
    song = store.load().songs[0]
    rid = f"project-{created['storage_id']}-{song.id}-{song.primary_key}"
    results = ProjectResults(service)
    app = FastAPI()
    install_soundfont_routes(
        app, results, prefix="/api/v1/project-results", on_import=results.register_soundfont
    )
    bank = soundfont_directory(tmp_path / "extra.sf3", terminal_name=b"")
    endpoint = f"/api/v1/project-results/{rid}/soundfonts/midi"
    with TestClient(app) as client:
        response = client.post(endpoint, files={"file": (bank.name, bank.read_bytes())})
        assert response.status_code == 200, response.text
        assert len(client.get(endpoint).json()["libraries"]) == 1
    archive = store.export_archive(tmp_path / "bank.mtmproject")
    moved = ProjectStore.import_archive(archive, tmp_path / "moved")
    assert (
        sum(
            a.kind == "soundfont"
            for a in moved.load().songs[0].checkpoints[song.primary_key].artifacts
        )
        == 2
    )


def test_project_sheet_options_are_preserved_and_cached_independently(tmp_path, monkeypatch):
    from src.core import sheet_music
    from src.projects.results import ProjectResults
    from src.projects.service import ProjectService

    calls = []

    def export(source, destination, **options):
        calls.append(options)
        Path(destination).write_bytes(b"PK\x03\x04project notation fixture")

    monkeypatch.setattr(sheet_music, "export_sheet_music_zip", export)
    service = ProjectService(tmp_path / "projects", Engine)
    created = service.create("test")
    store = service.store(created["storage_id"])
    store.add([audio(tmp_path / "song.wav")])
    ProjectRunner(store, Engine).run()
    song = store.load().songs[0]
    result_id = f"project-{created['storage_id']}-{song.id}-{song.primary_key}"
    results = ProjectResults(service)
    selected = []
    for strength in (0.5, 0.75, 0.5):
        snapshot = results.generate_sheet_music(
            result_id,
            artifact_id="midi",
            quantize_grid="1/16",
            quantize_strength=strength,
            quantize_triplet=True,
            quantize_auto=True,
        )
        selected.append(snapshot["sheet_artifact_id"])
    assert selected[0] == selected[2] != selected[1]
    assert set(selected) == {a["id"] for a in snapshot["artifacts"] if a["kind"] == "sheet_music"}
    assert len(calls) == 2
    assert calls[0] == dict(
        quantize_grid="1/16", quantize_strength=0.5, quantize_triplet=True, quantize_auto=True
    )
    assert len([a for a in snapshot["artifacts"] if a["kind"] == "sheet_music"]) == 2
