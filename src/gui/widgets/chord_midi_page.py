"""Desktop workspace for an independent audio-to-chord MIDI conversion."""

import logging
from pathlib import Path
from time import monotonic

from PyQt6.QtCore import Qt, QThread, pyqtSignal
from PyQt6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from src.core.chord_analysis import ChordErrorMessage, analyze_audio_chords
from src.core.chord_audio import write_chord_midi
from src.core.midi_chords import read_chord_record
from src.core.muscriptor_result_assets import MuscriptorRollNote
from src.gui.theme import (
    ACCENT,
    BG_CANVAS,
    BG_INPUT,
    BG_SURFACE,
    BG_WELL,
    BORDER_DEFAULT,
    BORDER_STRONG,
    BORDER_SUBTLE,
    RADIUS_PANEL,
    RADIUS_THUMB,
    TEXT_SECONDARY,
    set_button_variant,
)
from src.gui.widgets.muscriptor_result import MuscriptorResultWidget
from src.i18n.translator import t
from src.models.data_models import ProcessingResult, Track, TrackType

logger = logging.getLogger(__name__)


class _ChordMidiWorker(QThread):
    recognized = pyqtSignal(object)
    ready = pyqtSignal(object, object)
    failed = pyqtSignal(object)

    def __init__(self, source, destination, gpu_device, parent):
        super().__init__(parent)
        self.source, self.destination, self.gpu_device = source, destination, gpu_device

    def run(self):
        started = monotonic()
        try:
            record = analyze_audio_chords(
                self.source, gpu_device=self.gpu_device, cancel_check=self.isInterruptionRequested
            )
            if self.isInterruptionRequested():
                return
            self.recognized.emit(record)
            beat_info, count = write_chord_midi(
                record, self.destination, cancel_check=self.isInterruptionRequested
            )
            result = ProcessingResult(
                str(self.destination), [Track(TrackType.OTHER, str(self.source))], beat_info,
                processing_time=monotonic() - started, total_notes=count,
                transcription_backend="Tsumugi-Chords",
            )
            self.ready.emit(record, result)
        except Exception as exc:
            if not self.isInterruptionRequested():
                self.failed.emit(ChordErrorMessage.from_exception(exc))


class ChordMidiPage(QScrollArea):
    close_requested = pyqtSignal()

    def __init__(self, source: Path, destination: Path, gpu_device: int, parent=None):
        super().__init__(parent)
        self.source, self.destination, self.gpu_device = source, destination, gpu_device
        self.editor = None
        self.closed = False
        self.state = "running"
        self._error = ""
        self.setObjectName("chordMidiPageScroll")
        self.viewport().setObjectName("chordMidiPageViewport")
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setWidgetResizable(True)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setStyleSheet(
            f"QScrollArea#chordMidiPageScroll, QWidget#chordMidiPageViewport, "
            f"QWidget#chordMidiPageBody {{ background: {BG_CANVAS}; border: none; }} "
            f"QScrollArea#chordMidiPageScroll QScrollBar:vertical {{ background: {BG_WELL}; "
            f"width: 10px; margin: 0; }} "
            f"QScrollArea#chordMidiPageScroll QScrollBar::handle:vertical {{ "
            f"background: {BORDER_DEFAULT}; min-height: 28px; border-radius: {RADIUS_THUMB}px; margin: 1px; }} "
            f"QScrollArea#chordMidiPageScroll QScrollBar::handle:vertical:hover {{ background: {BORDER_STRONG}; }} "
            f"QScrollArea#chordMidiPageScroll QScrollBar::add-line, "
            f"QScrollArea#chordMidiPageScroll QScrollBar::sub-line {{ width: 0; height: 0; }}"
        )

        body = QWidget()
        body.setObjectName("chordMidiPageBody")
        self.content = QVBoxLayout(body)
        self.content.setContentsMargins(10, 8, 10, 10)
        self.content.setSpacing(8)
        self.content.setAlignment(Qt.AlignmentFlag.AlignTop)

        header_bar = QFrame()
        header_bar.setObjectName("chordMidiHeader")
        header_bar.setStyleSheet(
            f"QFrame#chordMidiHeader {{ background: {BG_SURFACE}; "
            f"border: 1px solid {BORDER_SUBTLE}; border-left: 2px solid {ACCENT}; "
            f"border-radius: {RADIUS_PANEL}px; }}"
        )
        header_layout = QHBoxLayout(header_bar)
        header_layout.setContentsMargins(10, 6, 10, 6)
        header_layout.setSpacing(10)

        self.status = QLabel()
        self.status.setTextFormat(Qt.TextFormat.PlainText)
        self.status.setWordWrap(True)
        self.status.setStyleSheet(f"color: {TEXT_SECONDARY}; font-size: 11px; background: transparent;")
        header_layout.addWidget(self.status, 1)

        self.close_button = QPushButton()
        self.close_button.setCursor(Qt.CursorShape.PointingHandCursor)
        set_button_variant(self.close_button, "secondary")
        self.close_button.clicked.connect(self.close_requested)
        header_layout.addWidget(self.close_button, 0, Qt.AlignmentFlag.AlignVCenter)
        self.content.addWidget(header_bar)

        self.progress = QProgressBar()
        self.progress.setRange(0, 0)
        self.progress.setTextVisible(False)
        self.progress.setFixedHeight(4)
        self.progress.setStyleSheet(
            f"QProgressBar {{ background: {BG_INPUT}; border: none; border-radius: 0px; }} "
            f"QProgressBar::chunk {{ background: {ACCENT}; border-radius: 0px; }}"
        )
        self.content.addWidget(self.progress)
        self.setWidget(body)
        self.update_translations()
        self.worker = _ChordMidiWorker(source, destination, gpu_device, self)
        self.worker.recognized.connect(self._recognized)
        self.worker.ready.connect(self._ready)
        self.worker.failed.connect(self._failed)
        self.worker.start()

    def _recognized(self, record):
        if self.closed or self.editor is not None:
            return
        try:
            self._open_preview(record)
        except Exception as exc:
            # MIDI publication runs independently and can still succeed.
            self._preview_failed(exc)

    def _open_preview(self, record):
        notes = [
            MuscriptorRollNote("gm:000", pitch, 82, chord.start, chord.end)
            for chord in read_chord_record(record) for pitch in chord.pitches
        ]
        if notes:
            self.editor = MuscriptorResultWidget(
                str(self.source), [], backend_label="Tsumugi-Chords",
                muscriptor_groups=False, gpu_device=self.gpu_device,
            )
            self.content.addWidget(self.editor)
            self.editor.roll.set_notes(notes, duration=record["duration"])
            self.editor._focus_initial_note_range()
            self.editor.chord_lane.set_record(record)
            self.editor.transcribe_another_requested.connect(self.close_requested)

    def _preview_failed(self, exc):
        logger.exception("Could not open the standalone chord MIDI preview")
        if isinstance(exc, (FileNotFoundError, PermissionError)):
            self._error = ChordErrorMessage("chord_conversion.preview_file_unavailable")
        else:
            self._error = ChordErrorMessage.from_exception(exc)
        if self.editor is not None:
            self.editor.shutdown()
            self.editor.hide()
            self.editor.deleteLater()
            self.editor = None

    def _ready(self, record, result):
        if self.closed:
            return
        if result.total_notes and not self._error:
            try:
                if self.editor is None:
                    self._open_preview(record)
                self.editor.finalize_result(result, chord_record=record)
            except Exception as exc:
                self._preview_failed(exc)
        self.state = "ready" if result.total_notes else "empty"
        if self._error:
            self.state = "preview_failed"
        self.progress.hide()
        self.update_translations()

    @property
    def error(self):
        return str(self._error)

    def _failed(self, message):
        if not self.closed:
            self.state, self._error = "failed", message
            self.progress.hide()
            self.update_translations()

    def update_translations(self):
        self.status.setText(t(f"chord_conversion.{self.state}", source=self.source.name,
                              path=str(self.destination), error=self.error))
        action = "cancel" if self.state == "running" else "close"
        self.close_button.setText(t(f"chord_conversion.{action}"))
        if self.editor:
            self.editor.update_translations()
            self.editor.another_button.hide()

    def shutdown(self):
        self.closed = True
        self.worker.requestInterruption()
        self.worker.wait()
        if self.editor:
            self.editor.shutdown()
