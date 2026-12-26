"""Shared Gradio project workflow for Space and Colab.

The JSON and checkpoint runner are identical to desktop/CLI/API. Cloud sessions
can transfer a verified project archive when their storage is ephemeral.
"""

from __future__ import annotations

import queue
import threading
import uuid
import secrets
import hashlib
from contextvars import copy_context
from pathlib import Path

from src.gui.web.live_notes import note_preview_html
from src.gui.web.project_files import cache_project_file
from src.i18n.translator import Translator
from src.models.data_models import (
    MuscriptorModel,
    ProcessingMode,
)
from src.projects import ProjectRunner, ProjectStore, Workflow
from src.projects.labels import labels
from src.projects.service import ProjectService
from src.projects.store import state_access


def build_project_workbench(
    root, language="zh_CN", *, engine_factory=None, preview_registry=None, sheet_registry=None
):
    import gradio as gr

    root = Path(root).resolve()
    root.mkdir(parents=True, exist_ok=True)
    key_path = root / ".browser-state-key"
    with state_access(root):
        if not key_path.exists():
            with key_path.open("x", encoding="utf-8") as handle:
                handle.write(secrets.token_urlsafe(32))
        browser_secret = key_path.read_text(encoding="utf-8").strip()
        if len(browser_secret) < 32:
            raise RuntimeError("项目库的浏览器状态密钥无效")
    storage_key = "music-to-midi-project-" + hashlib.sha256(str(root).encode()).hexdigest()[:16]
    service = ProjectService(root, engine_factory)
    words = labels(language)
    translator = Translator(language)
    runs = {}
    run_guard = threading.Lock()

    def store_for(token):
        if not token:
            raise gr.Error(words["empty"])
        return service.store(token)

    def load(token):
        if not token:
            return {}, words["empty"], gr.update(choices=[], value=None)
        snapshot = service.snapshot(token)
        names = [
            (f"{song['name']} · {words[song['status']]}", song["id"]) for song in snapshot["songs"]
        ]
        return (
            snapshot,
            f"{snapshot['name']} · {words[snapshot['status']]} · {snapshot['counts']['succeeded']}/{snapshot['counts']['total']}",
            gr.update(choices=names, value=names[0][1] if names else None),
        )

    def create(name):
        snapshot = service.create(name)
        return snapshot["storage_id"], *load(snapshot["storage_id"])

    def add(token, files):
        store_for(token).add(files or [])
        return load(token)

    def export(token):
        store = store_for(token)
        return str(store.export_archive(store.root / "project.mtmproject"))

    def import_project(file):
        if not file:
            raise gr.Error(words["empty"])
        token = uuid.uuid4().hex
        ProjectStore.import_archive(file, root / token)
        return token, *load(token)

    def configure(token, song_id, scope, mode, size):
        store = store_for(token)
        document = store.load()
        selected = next((s for s in document.songs if s.id == song_id), None)
        base = (selected.workflow if selected else document.workflow).model_dump(mode="json")
        base["primary"].update(
            processing_mode=mode,
            transcription_backend="dettato" if mode == "dettato" else "muscriptor",
            muscriptor_model=size,
            language=language,
        )
        if mode == "dettato":
            base["primary"]["muscriptor_instruments"] = []
        workflow = Workflow.model_validate(base)
        store.configure(workflow, None if scope == "all" else [song_id] if song_id else [])
        return load(token)

    def import_profile(token, song_id, scope, file):
        if not file:
            raise gr.Error(words["empty"])
        store_for(token).configure(
            Workflow.load(file), None if scope == "all" else [song_id] if song_id else []
        )
        return load(token)

    def export_profile(token, song_id):
        store = store_for(token)
        doc = store.load()
        song = next((s for s in doc.songs if s.id == song_id), None)
        path = store.root / "workflow.json"
        (song.workflow if song else doc.workflow).save(path)
        return str(path)

    def execute(token, song_ids=None):
        store = store_for(token)
        events = queue.Queue()
        runner = ProjectRunner(store, engine_factory, events.put)
        with run_guard:
            if token in runs:
                raise gr.Error(words["processing_hint"])
            runs[token] = runner

        def work():
            try:
                events.put(("done", runner.run(song_ids)))
            except Exception as exc:
                events.put(("error", exc))
            finally:
                with run_guard:
                    runs.pop(token, None)

        thread = threading.Thread(
            target=copy_context().run, args=(work,), name=f"gradio-project-{token}"
        )
        thread.start()
        try:
            while True:
                event = events.get()
                if isinstance(event, tuple):
                    if event[0] == "error":
                        raise gr.Error(str(event[1]))
                    snapshot, text, songs = load(token)
                    yield snapshot, text, songs, ""
                    break
                progress = event["progress"]
                text = f"{progress.get('index', 0)}/{progress.get('total', len(event['songs']))} · {progress.get('song_name', '')} · {progress.get('percent', 0)}% · {progress.get('message', '')}"
                yield gr.skip(), text, gr.skip(), note_preview_html(progress.get("note_preview"), translator.t)
        finally:
            if thread.is_alive():
                runner.cancel()
            thread.join()

    def stop(token):
        with run_guard:
            runner = runs.get(token)
        if runner:
            runner.cancel()
        return words["cancelling"] if runner else load(token)[1]

    def run_all(token):
        yield from execute(token)

    def midi_editor_button(store, song_id, signature):
        if preview_registry is None or sheet_registry is None:
            return
        from src.gui.web.project_midi_result import render_saved_midi

        button = gr.Button(words["result"])
        editor = gr.HTML()

        def open_editor():
            return render_saved_midi(
                store, song_id, signature, translator, preview_registry, sheet_registry
            )

        button.click(
            open_editor, outputs=[editor], concurrency_id="music-to-midi-gpu", concurrency_limit=1
        )

    with gr.Accordion(words["title"], open=True):
        gr.Markdown(words["portable_hint"])
        token = gr.BrowserState("", storage_key=storage_key, secret=browser_secret)
        snapshot = gr.State({})
        name = gr.Textbox(label=words["name"], value=words["title"])
        with gr.Row():
            new = gr.Button(words["new"])
            refresh = gr.Button(words["open"])
        status = gr.Markdown(words["empty"])
        live_notes = gr.HTML()
        selected_song = gr.Dropdown(label=words["song"], choices=[], interactive=True)
        audio_files = gr.File(
            label=words["files"],
            file_count="multiple",
            type="filepath",
            file_types=[".wav", ".mp3", ".flac", ".ogg", ".m4a", ".aac", ".wma"],
        )
        add_button = gr.Button(words["add"])
        scope = gr.Radio(
            [(words["selected"], "selected"), (words["all"], "all")],
            value="all",
            label=words["scope"],
        )
        modes = [
            (translator.t(f"main.mode.{m.value}"), m.value)
            for m in ProcessingMode
            if m is not ProcessingMode.PIANO
        ]
        mode = gr.Dropdown(modes, value="smart", label=words["mode"], interactive=True)
        size = gr.Dropdown(
            [m.value for m in MuscriptorModel], value="large", label="MuScriptor", interactive=True
        )
        def restore_settings(current, song_id):
            song = next((s for s in current.get("songs", []) if s["id"] == song_id), None)
            workflow = song["workflow"] if song else current.get("workflow")
            if not workflow:
                return [gr.skip(), gr.skip()]
            primary = workflow["primary"]
            return [
                primary["processing_mode"],
                gr.update(value=primary["muscriptor_model"], visible=primary["processing_mode"] == "smart"),
            ]

        selected_song.change(
            restore_settings,
            [snapshot, selected_song],
            [mode, size],
            queue=False,
        )
        snapshot.change(
            restore_settings,
            [snapshot, selected_song],
            [mode, size],
            queue=False,
        )
        mode.input(lambda value: gr.update(visible=value == "smart"), mode, size, queue=False)
        apply_button = gr.Button(words["save"])
        with gr.Row():
            start_button = gr.Button(words["run"], variant="primary")
            stop_button = gr.Button(words["stop"])
        archive_upload = gr.File(label=words["import"], file_types=[".mtmproject"], type="filepath")
        import_button = gr.Button(words["import"])
        export_button = gr.Button(words["export"])
        archive_output = gr.File(label=words["export"], interactive=False)
        profile_upload = gr.File(label=words["profile_load"], file_types=[".json"], type="filepath")
        profile_load = gr.Button(words["profile_load"])
        profile_save = gr.Button(words["profile_save"])
        profile_output = gr.File(label=words["profile_save"], interactive=False)
        outputs = [snapshot, status, selected_song]
        new.click(create, [name], [token, *outputs], queue=False)
        refresh.click(load, [token], outputs, queue=False)
        add_button.click(add, [token, audio_files], outputs, queue=False)
        import_button.click(import_project, [archive_upload], [token, *outputs], queue=False)
        export_button.click(export, [token], [archive_output], queue=False)
        apply_button.click(
            configure,
            [token, selected_song, scope, mode, size],
            outputs,
            queue=False,
        )
        profile_load.click(
            import_profile, [token, selected_song, scope, profile_upload], outputs, queue=False
        )
        profile_save.click(export_profile, [token, selected_song], [profile_output], queue=False)
        start_button.click(
            run_all, [token], [*outputs, live_notes], concurrency_id="music-to-midi-gpu", concurrency_limit=1
        )
        stop_button.click(stop, [token], [status], queue=False)
        token.change(load, [token], outputs, queue=False)

        @gr.render(inputs=[snapshot, selected_song])
        def render_project_result(current, song_id):
            if not current or not song_id:
                return
            store = store_for(current["storage_id"])
            song = next((s for s in current["songs"] if s["id"] == song_id), None)
            if not song or not song["primary_key"]:
                return
            primary = song["checkpoints"][song["primary_key"]]
            if primary["status"] != "succeeded":
                return
            from src.projects.store import Asset

            files = [
                cache_project_file(store.verify(Asset.model_validate(a)))
                for a in primary["artifacts"]
            ]
            gr.File(value=files, file_count="multiple", label=words["download"], interactive=False)
            if any(a["kind"] == "midi" for a in primary["artifacts"]):
                midi_editor_button(store, song_id, primary["signature"])
    return service
