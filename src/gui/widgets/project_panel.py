"""Native project controls embedded in the existing desktop workspace."""

from __future__ import annotations

from pathlib import Path
import uuid

from PyQt6.QtCore import QSignalBlocker, Qt, QThread, pyqtSignal
from PyQt6.QtWidgets import (
    QFileDialog,
    QGroupBox,
    QLabel,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
)

from src.gui.layouts.flow_layout import FlowLayout
from src.gui.theme import (
    ACCENT,
    BG_INPUT,
    BORDER_SUBTLE,
    RADIUS_PANEL,
    TEXT_SECONDARY,
    build_groupbox_stylesheet,
    build_input_stylesheet,
    set_button_variant,
)
from src.gui.widgets.wheel_safe_controls import NoWheelComboBox
from src.i18n.translator import t
from src.projects import ProjectRunner, ProjectStore, Workflow
from src.projects.labels import labels
from src.projects.store import (
    PROJECT_FILE,
)
from src.web_api.schemas import InferenceOptions


class ProjectWorker(QThread):
    updated = pyqtSignal(dict)
    midi_started = pyqtSignal(str, object, object)
    notes_received = pyqtSignal(object)
    completed = pyqtSignal(dict)
    failed = pyqtSignal(str)

    def __init__(
        self,
        store,
        song_ids=None,
        parent=None,
        engine_factory=None,
    ):
        super().__init__(parent)
        self.runner = ProjectRunner(
            store, engine_factory=engine_factory or self._desktop_engine, on_update=self.updated.emit
        )
        self.song_ids = song_ids

    def _desktop_engine(self):
        from src.web_api.engine import InferenceEngine

        def midi_start(source, config, track_id):
            self.midi_started.emit(str(source), config, track_id)
            return self.notes_received.emit

        return InferenceEngine(on_midi_start=midi_start)

    def run(self):
        try:
            self.completed.emit(
                self.runner.run(
                    self.song_ids
                )
            )
        except Exception as exc:
            self.failed.emit(f"{type(exc).__name__}: {exc}")

    def cancel(self):
        self.runner.cancel()


class ProjectPanel(QGroupBox):
    def __init__(self, owner):
        super().__init__(owner)
        self.owner = owner
        self.store = None
        self.current_song_id = None
        self._restoring = False
        self.words = labels(owner.config.language)
        self.setTitle(self.words["title"])
        self.setObjectName("projectPanel")
        self.setMinimumWidth(0)
        self.setStyleSheet(
            build_groupbox_stylesheet()
            + build_input_stylesheet()
            + f"QGroupBox#projectPanel QPushButton {{ min-height: 26px; padding: 0 9px; font-size: 11px; }}"
        )
        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 14, 12, 10)
        layout.setSpacing(8)
        buttons = FlowLayout(horizontal_spacing=6, vertical_spacing=6)
        self.edit_buttons = []
        self.translated_buttons = {}
        for key, callback in (
            ("new", self.new),
            ("open", self.open),
            ("export", self.export),
            ("add", self.browse),
            ("profile_load", self.load_profile),
            ("profile_save", self.save_profile),
        ):
            button = QPushButton(self.words[key])
            button.setMinimumWidth(0)
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            set_button_variant(button, "secondary")
            button.clicked.connect(lambda _checked=False, fn=callback: self.guard(fn))
            buttons.addWidget(button)
            self.edit_buttons.append(button)
            self.translated_buttons[key] = button
        layout.addLayout(buttons)
        self.songs = NoWheelComboBox()
        self.songs.setMinimumWidth(0)
        self.songs.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        self.songs.currentIndexChanged.connect(lambda _index: self.guard(self.select_song))
        layout.addWidget(self.songs)
        self.scope = NoWheelComboBox()
        self.scope.addItem(self.words["selected"], "selected")
        self.scope.addItem(self.words["all"], "all")
        layout.addWidget(self.scope)
        actions = FlowLayout(horizontal_spacing=6, vertical_spacing=6)
        action_variants = {
            "apply": "secondary",
            "result": "secondary",
            "run": "accent-subtle",
            "stop": "subtle-danger",
        }
        for key, callback in (
            ("apply", self.apply),
            ("result", self.restore_result),
            ("run", self.start_all),
            ("stop", owner._stop_processing),
        ):
            button = QPushButton(self.words[key])
            button.setMinimumWidth(0)
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            set_button_variant(button, action_variants[key])
            button.clicked.connect(lambda _checked=False, fn=callback: self.guard(fn))
            actions.addWidget(button)
            self.translated_buttons[key] = button
            if key != "stop":
                self.edit_buttons.append(button)
        layout.addLayout(actions)
        self.status = QLabel(self.words["empty"])
        self.status.setWordWrap(True)
        self.status.setMinimumWidth(0)
        self.status.setStyleSheet(
            f"background: {BG_INPUT}; border: 1px solid {BORDER_SUBTLE}; "
            f"border-left: 2px solid {ACCENT}; border-radius: {RADIUS_PANEL}px; "
            f"color: {TEXT_SECONDARY}; padding: 6px 9px; font-size: 11px;"
        )
        layout.addWidget(self.status)

    def guard(self, callback):
        try:
            return callback()
        except Exception as exc:
            self.status.setText(f"{self.words['error']}：{exc}")
            self.owner.status_label.setText(f"{self.words['error']}：{exc}")
            return None

    def update_translations(self):
        self.words = labels(self.owner.config.language)
        self.setTitle(self.words["title"])
        for key, button in self.translated_buttons.items():
            button.setText(self.words[key])
        for index, key in enumerate(("selected", "all")):
            self.scope.setItemText(index, self.words[key])
        if self.store:
            self.refresh()
        else:
            self.status.setText(self.words["empty"])

    def busy(self):
        return self.owner.worker is not None and self.owner.worker.isRunning()

    def require_idle(self):
        if self.busy():
            raise RuntimeError(self.words["processing_hint"])

    def current_workflow(self):
        controls = self.owner.track_panel
        values = {
            name: getattr(self.owner.config, name)
            for name in InferenceOptions.model_fields
            if hasattr(self.owner.config, name)
        }
        values.update(
            processing_mode=controls.get_processing_mode(),
            transcription_backend=(
                "dettato" if controls.get_processing_mode() == "dettato" else "muscriptor"
            ),
            muscriptor_model=controls.get_muscriptor_model(),
            midi_track_mode=controls.get_midi_track_mode(),
            tempo_mode=controls.get_tempo_mode(),
            custom_bpm=controls.get_custom_bpm(),
            muscriptor_processing_chain=controls.get_muscriptor_processing_chain(),
            muscriptor_instruments=(
                [] if controls.get_processing_mode() == "dettato"
                else controls.get_muscriptor_instruments()
            ),
            quantize_notes=False,
        )
        primary = InferenceOptions.model_validate(values)
        return Workflow(primary=primary)

    def ensure_store(self):
        if self.store is None:
            self.store = ProjectStore(
                Path(self.owner.output_dir_edit.text()) / "Projects" / "Library"
            )
            if not self.store.exists():
                self.store.create(workflow=self.current_workflow())

    def add_audio(self, paths):
        self.require_idle()
        self.ensure_store()
        ids = self.store.add(paths, self.current_workflow())
        self.current_song_id = ids[0] if ids else None
        self.refresh()
        self.restore_result()

    def browse(self):
        paths, _ = QFileDialog.getOpenFileNames(
            self, self.words["add"], "", "Audio (*.wav *.mp3 *.flac *.ogg *.m4a *.aac *.wma)"
        )
        if paths:
            self.add_audio(paths)

    def new(self):
        self.require_idle()
        path = QFileDialog.getExistingDirectory(self, self.words["new"])
        if path:
            store = ProjectStore(Path(path) / f"Project-{uuid.uuid4().hex[:8]}")
            store.create(workflow=self.current_workflow())
            self.store, self.current_song_id = store, None
            self.refresh()

    def open(self):
        self.require_idle()
        path, _ = QFileDialog.getOpenFileName(
            self, self.words["open"], "", f"Music to MIDI ({PROJECT_FILE} *.mtmproject)"
        )
        if not path:
            return
        if Path(path).suffix == ".mtmproject":
            root = Path(self.owner.output_dir_edit.text()) / "Projects" / uuid.uuid4().hex
            self.store = ProjectStore.import_archive(path, root)
        else:
            self.store = ProjectStore(path)
            self.store.load()
        self.current_song_id = None
        self.refresh()
        self.restore_result()

    def export(self):
        self.require_idle()
        if not self.store:
            raise ValueError(self.words["empty"])
        path, _ = QFileDialog.getSaveFileName(
            self, self.words["export"], "project.mtmproject", "Music to MIDI (*.mtmproject)"
        )
        if path:
            self.store.export_archive(path)

    def load_profile(self):
        self.require_idle()
        path, _ = QFileDialog.getOpenFileName(self, self.words["profile_load"], "", "JSON (*.json)")
        if path:
            workflow = Workflow.load(path)
            self.ensure_store()
            self.store.configure(workflow, self.configuration_scope())
            self.refresh()

    def save_profile(self):
        path, _ = QFileDialog.getSaveFileName(
            self, self.words["profile_save"], "workflow.json", "JSON (*.json)"
        )
        if path:
            self.current_workflow().save(path)

    def configuration_scope(self):
        return (
            None
            if self.scope.currentData() == "all"
            else [self.current_song_id] if self.current_song_id else []
        )

    def apply(self):
        self.require_idle()
        self.ensure_store()
        self.store.configure(self.current_workflow(), self.configuration_scope())
        self.refresh()
        self.status.setText(self.words["saved"])

    def refresh(self):
        if not self.store:
            return
        document = self.store.load()
        blocker = QSignalBlocker(self.songs)
        self.songs.clear()
        for index, song in enumerate(document.songs, 1):
            self.songs.addItem(f"{index}. {song.name} · {self.words[song.status]}", song.id)
        self.songs.setCurrentIndex(max(0, self.songs.findData(self.current_song_id)))
        del blocker
        self.current_song_id = self.songs.currentData()
        self.status.setText(
            f"{document.name} · {len(document.songs)} · {self.words[document.status]}\n{document.error or ''}"
        )
        if not self.busy():
            self.select_song()

    def select_song(self, *_args):
        if self.busy() or not self.store:
            return
        self.current_song_id = self.songs.currentData()
        if not self.current_song_id:
            self.owner._transcribe_another()
            return
        try:
            song = self.song()
            source = str(self.store.verify(song.source))
        except Exception:
            self.owner._transcribe_another()
            raise
        if self.owner.current_file != source:
            self.owner._clear_completed_result()
            self.owner.current_file = source
            self.owner.status_label.setText(f"{t('status.ready')} - {song.name}")
        # The stored path is always source.<ext>. Show the original name
        # without re-emitting file_selected and importing the song again.
        self.owner.dropzone.show_selection(song.name)
        controls = self.owner.track_panel
        primary = song.workflow.primary
        controls.set_processing_mode(primary.processing_mode)
        controls.set_muscriptor_model(primary.muscriptor_model)
        controls.set_midi_track_mode(primary.midi_track_mode)
        controls.set_muscriptor_processing_chain(primary.muscriptor_processing_chain)
        controls.set_muscriptor_instruments(primary.muscriptor_instruments)
        controls.set_custom_bpm(primary.custom_bpm)
        controls.set_tempo_mode(primary.tempo_mode)
        controls.set_processing_controls_enabled(True)
        self.owner.start_btn.setEnabled(True)

    def song(self):
        return next(s for s in self.store.load().songs if s.id == self.current_song_id)

    def handles_current(self):
        return bool(
            self.store
            and self.current_song_id
            and self.owner.current_file
            and Path(self.owner.current_file).resolve()
            == self.store.resolve(self.song().source.path)
        )

    def start_all(self):
        self.start(None)

    def start(self, song_ids=None, capture=False):
        self.require_idle()
        if not self.store:
            raise ValueError(self.words["empty"])
        if capture:
            self.store.configure(self.current_workflow(), [self.current_song_id])
        worker = ProjectWorker(self.store, song_ids, self.owner)
        self.owner.worker = worker
        self.owner._stopping = False
        self.owner.start_btn.setEnabled(False)
        self.owner.stop_btn.setEnabled(True)
        self.owner.track_panel.set_processing_controls_enabled(False)
        for control in [self.songs, self.scope, *self.edit_buttons]:
            control.setEnabled(False)
        self._live_notes_shown = False
        worker.midi_started.connect(self._show_live_midi)
        worker.notes_received.connect(self.owner._on_muscriptor_event)
        worker.updated.connect(self.progress)
        worker.completed.connect(self.completed)
        worker.failed.connect(
            lambda message: self.status.setText(f"{self.words['error']}：{message}")
        )
        worker.finished.connect(lambda: self.owner._on_worker_thread_finished(worker))
        worker.finished.connect(self.finished)
        worker.start()

    def _show_live_midi(self, source, config, track_id):
        if not self.owner._stopping:
            self.owner._show_muscriptor_streaming(
                source, list(config.muscriptor_instruments or []),
                backend_label=self.owner._transcription_backend_label(config),
                muscriptor_groups=config.processing_mode == "smart" and config.transcription_backend == "muscriptor",
            )

    def progress(self, snapshot):
        p = snapshot["progress"]
        self.owner.progress_widget.progress_bar.setValue(p.get("percent", 0))
        self.owner.progress_widget.set_note_preview(p.get("note_preview"))
        if p.get("note_preview") and not self._live_notes_shown:
            self._live_notes_shown = True
            self.owner._reveal_result_page()
        message = f"[{p.get('index', 0)}/{p.get('total', len(snapshot['songs']))}] {p.get('song_name', '')} · {p.get('percent', 0)}% {p.get('message', '')}"
        self.status.setText(message)
        self.owner.status_label.setText(message)

    def completed(self, snapshot):
        self.status.setText(f"{self.words[snapshot['status']]}\n{snapshot['error'] or ''}")
        workbench = self.owner.muscriptor_result_widget
        if workbench and snapshot["status"] == "cancelled":
            workbench.mark_cancelled()
        elif workbench and snapshot["status"] == "failed":
            workbench.mark_failed(snapshot["error"] or self.words["error"])

    def finished(self):
        self.owner.progress_widget.set_note_preview(None)
        for control in [self.songs, self.scope, *self.edit_buttons]:
            control.setEnabled(True)
        self.guard(self.refresh)
        self.guard(self.restore_result)

    def restore_result(self):
        if not self.store or not self.current_song_id or self.busy():
            return
        song = self.song()
        if not song.primary_key:
            return
        primary = song.checkpoints[song.primary_key]
        if primary.status != "succeeded":
            return
        for asset in primary.artifacts:
            self.store.verify(asset)
        self._restoring = True
        try:
            self.owner._clear_completed_result()
            source = str(self.store.verify(song.source))
            self.owner.current_file = source
            self.open_midi()
        finally:
            self._restoring = False

    def open_midi(self):
        """Open a verified checkpoint in the shared editor without running a model."""
        from dataclasses import fields
        from src.models.data_models import BeatInfo, ProcessingResult, Track, TrackType

        self.require_idle()
        song = self.song()
        key = song.primary_key
        step = song.checkpoints.get(key) if key else None
        if step is None or step.status != "succeeded":
            raise ValueError(self.words["empty"])
        asset = next(a for a in step.artifacts if a.kind == "midi")
        source = song.source
        beat = step.result.get("beat")
        beat_info = (
            BeatInfo(**{k: v for k, v in beat.items() if k in {f.name for f in fields(BeatInfo)}})
            if beat else None
        )
        result = ProcessingResult(
            midi_path=str(self.store.verify(asset)),
            tracks=[Track(TrackType.OTHER, str(self.store.verify(source)))],
            processing_time=step.result.get("processing_time", 0),
            total_notes=step.result.get("total_notes", 0),
            beat_info=beat_info,
            selected_instruments=step.result.get("selected_instruments", []),
            detected_instruments=step.result.get("detected_instruments", []),
            transcription_backend=step.result.get("transcription_backend"),
            quality_warnings=step.result.get("quality_warnings", []),
        )
        self.owner._show_muscriptor_result(result, reveal=True)
