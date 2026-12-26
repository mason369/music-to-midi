"""Checkpoint identity, real process loss, and cross-platform delivery contracts."""

import os
import pickle
import subprocess
import sys
import time
from pathlib import Path

import pytest

from src.models.data_models import ProcessingMode, ProcessingProgress, ProcessingStage
from src.projects import ProjectStore, ProjectRunner, Workflow
from src.web_api.schemas import InferenceOptions
from tests.test_persistent_projects import Engine, audio, project


@pytest.mark.parametrize("mode", [m.value for m in ProcessingMode if m is not ProcessingMode.PIANO])
def test_every_primary_mode_roundtrips_without_reinference(tmp_path, mode):
    store = ProjectStore(tmp_path / "project")
    store.create(workflow=Workflow(primary=InferenceOptions(processing_mode=mode)))
    store.add([audio(tmp_path / "source.wav")])
    engine = Engine()
    assert ProjectRunner(store, lambda: engine).run()["status"] == "succeeded"
    assert ProjectRunner(ProjectStore(store.path), lambda: engine).run()["status"] == "succeeded"
    assert len(engine.calls) == 1


def test_model_change_clears_only_current_result_and_partial_run_is_pending(tmp_path):
    store = project(tmp_path, count=2)
    engine = Engine()
    sid = store.load().songs[0].id
    snapshot = ProjectRunner(store, lambda: engine).run([sid])
    assert snapshot["status"] == "pending" and snapshot["last_run_status"] == "succeeded"
    before = store.load().songs[0]
    changed = before.workflow.model_copy(deep=True)
    changed.primary = InferenceOptions(processing_mode="piano_aria_amt")
    store.configure(changed, [sid])
    after = store.load().songs[0]
    assert after.primary_key is None
    assert after.status == "pending" and before.primary_key in after.checkpoints
    assert ProjectRunner(store, lambda: engine).run([sid])["last_run_status"] == "succeeded"
    assert len(engine.calls) == 2
    assert engine.calls[-1][2]["processing_mode"] == "piano_aria_amt"


def test_old_direct_workflows_can_be_loaded_but_split_plans_are_rejected():
    old = {"primary": {"processing_mode": "smart", "yourmt3_model": "ymt3_plus"}, "stems": {}}
    assert Workflow.model_validate(old).primary.processing_mode == "smart"
    with pytest.raises(ValueError):
        Workflow.model_validate({**old, "stems": {"piano": {"route": "piano_transkun"}}})
    with pytest.raises(ValueError):
        Workflow.model_validate({"primary": {"processing_mode": "six_stem_split"}})


@pytest.mark.parametrize("mode,stored_backend", [
    ("smart", "muscriptor"),
    ("piano_aria_amt", "yourmt3"),
])
def test_previously_saved_direct_midi_is_verified_and_reused(tmp_path, mode, stored_backend):
    from src.projects.store import step_signature

    store = project(tmp_path)
    store.configure(Workflow(primary=InferenceOptions(processing_mode=mode)))
    engine = Engine()
    assert ProjectRunner(store, lambda: engine).run()["status"] == "succeeded"
    doc = store.load()
    song = doc.songs[0]
    step = song.checkpoints.pop(song.primary_key)
    step.options.update(yourmt3_model="ymt3_plus", transcription_backend=stored_backend)
    step.signature = step_signature("primary", song.source.sha256, song.source.sha256, step.options)
    song.checkpoints[step.signature] = step
    song.primary_key = step.signature
    store.save(doc)
    store.configure(song.workflow)
    assert store.load().songs[0].primary_key == step.signature
    assert ProjectRunner(store, lambda: engine).run()["status"] == "succeeded"
    assert len(engine.calls) == 1


def test_process_kill_preserves_completed_song_and_unlocks_resume(tmp_path):
    store = project(tmp_path, count=3)
    marker = tmp_path / "running.txt"
    script = tmp_path / "worker.py"
    script.write_text(
        """import sys,time
from pathlib import Path
sys.path.insert(0,sys.argv[1])
from tests.test_persistent_projects import Engine
from src.projects import ProjectRunner,ProjectStore
engine=Engine()
def hook(value):
    if len(engine.calls)==2:
        Path(sys.argv[3]).write_text('ready')
        time.sleep(120)
engine.hook=hook
ProjectRunner(ProjectStore(sys.argv[2]),lambda:engine).run()
""",
        encoding="utf-8",
    )
    with (tmp_path / "worker.log").open("wb") as output:
        process = subprocess.Popen(
            [
                sys.executable,
                str(script),
                str(Path(__file__).parents[1]),
                str(store.path),
                str(marker),
            ],
            stdout=output,
            stderr=output,
        )
        try:
            deadline = time.monotonic() + 15
            while not marker.exists() and time.monotonic() < deadline and process.poll() is None:
                time.sleep(0.05)
            assert marker.exists()
            assert store.is_busy()
            assert store.load().songs[0].status == "succeeded"
        finally:
            if os.name == "nt":
                subprocess.run(
                    ["taskkill", "/PID", str(process.pid), "/T", "/F"],
                    check=True,
                    capture_output=True,
                )
            else:
                process.kill()
            process.wait(timeout=10)
    assert not store.is_busy()
    engine = Engine()
    assert ProjectRunner(ProjectStore(store.path), lambda: engine).run()["status"] == "succeeded"
    assert len(engine.calls) == 2


def test_zero_gpu_transports_only_serializable_arguments_and_progress(tmp_path, monkeypatch):
    from src.gui.web import project_zero_gpu as module

    captured = []

    def decorator(**config):
        def wrap(fn):
            def invoke(request):
                pickle.dumps(request)
                captured.append(request)
                from src.core.transcription_stream import append_jsonl_event

                append_jsonl_event(
                    request["events_path"],
                    ProcessingProgress(
                        ProcessingStage.TRANSCRIPTION, 0.5, 0.5, "progress"
                    ).to_dict(),
                )
                return "complete"

            return invoke

        return wrap

    factory = module.make_zerogpu_engine(decorator, lambda *a: 60)
    updates, processors = [], []
    result = factory().run(
        kind="primary",
        source_path=tmp_path / "source.wav",
        output_dir=tmp_path,
        options=InferenceOptions().model_dump(),
        progress_callback=updates.append,
        processor_callback=processors.append,
        track_id=None,
        tempo_source_path=None,
    )
    assert result == "complete" and len(updates) == 1
    assert not {"progress_callback", "processor_callback"} & captured[0].keys()
    assert processors[-1] is None


def test_source_delivery_includes_project_dependency_tree():
    root = Path(__file__).parents[1]
    sync = (root / ".github/workflows/sync_to_hf.yml").read_text(encoding="utf-8")
    assert "- '.github/workflows/sync_to_hf.yml'" in sync
    assert "core models utils i18n projects web_api" in sync
    assert "src/model_profiles.py src/web_contract.py" in sync
    spec = (root / "MusicToMidi.spec").read_text(encoding="utf-8")
    assert "'src.projects.cli'" in spec
    assert "'src.gui.widgets.project_panel'" in spec
    for relative in ("docker/backend.Dockerfile", "docker/gateway.Dockerfile"):
        assert (
            "COPY src ./src" in (root / relative).read_text()
            if "backend" in relative
            else "COPY web /srv/web" in (root / relative).read_text()
        )


def test_concurrent_manifest_reads_and_atomic_writes(tmp_path):
    from concurrent.futures import ThreadPoolExecutor

    store = project(tmp_path)

    def writer():
        for _ in range(60):
            document = store.load()
            store.save(document)

    def reader():
        for _ in range(100):
            assert ProjectStore(store.root).load().songs[0].source.sha256

    with ThreadPoolExecutor(max_workers=5) as pool:
        futures = [pool.submit(writer), *(pool.submit(reader) for _ in range(4))]
        for future in futures:
            future.result(timeout=15)
