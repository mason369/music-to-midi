"""Compact persistent controls for chord monitoring and click auditions."""

from __future__ import annotations

import logging

from PyQt6.QtCore import QSettings, QSignalBlocker, Qt, pyqtSignal
from PyQt6.QtWidgets import QCheckBox, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from src.core.chord_audio import CHORD_DEFAULT_VOLUME, CHORD_MAX_VOLUME
from src.gui.layouts import FlowLayout
from src.gui.theme import (
    BG_INPUT,
    BG_SURFACE,
    BORDER_DEFAULT,
    BORDER_SUBTLE,
    RADIUS_CONTROL,
    TEXT_MUTED,
    TEXT_PRIMARY,
    TEXT_SECONDARY,
    build_input_stylesheet,
    set_button_variant,
)
from src.gui.widgets.wheel_safe_controls import NoWheelComboBox, NoWheelSlider, NoWheelSpinBox
from src.i18n.translator import t


def chord_settings():
    return QSettings(
        QSettings.Format.IniFormat, QSettings.Scope.UserScope, "mason369", "MusicToMidi"
    )


class ChordPlaybackControls(QWidget):
    changed = pyqtSignal(bool, int)
    retry_requested = pyqtSignal()

    def __init__(self, parent=None, *, settings=None):
        super().__init__(parent)
        self.setObjectName("chordPlaybackBar")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setStyleSheet(
            f"QWidget#chordPlaybackBar {{ background: {BG_SURFACE}; "
            f"border-top: 1px solid {BORDER_SUBTLE}; border-left: 1px solid {BORDER_SUBTLE}; "
            f"border-right: 1px solid {BORDER_SUBTLE}; }} "
            + build_input_stylesheet()
        )
        self.settings = settings if settings is not None else chord_settings()
        self._state, self._error = "off", ""
        self._save_error = False
        try:
            volume = int(self.settings.value("chords/volume", CHORD_DEFAULT_VOLUME))
        except (TypeError, ValueError):
            volume = CHORD_DEFAULT_VOLUME
        volume = max(0, min(CHORD_MAX_VOLUME, volume))
        enabled = str(self.settings.value("chords/follow", "false")).lower() == "true"
        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 5, 8, 5)
        layout.setSpacing(3)
        row = QWidget(self)
        flow = FlowLayout(row, horizontal_spacing=12, vertical_spacing=4)
        flow.setContentsMargins(0, 0, 0, 0)
        self.view_group = QWidget(row)
        view_layout = QHBoxLayout(self.view_group)
        view_layout.setContentsMargins(0, 0, 0, 0)
        view_layout.setSpacing(6)
        self.view_label = QLabel(self.view_group)
        self.view_label.setStyleSheet(f"color: {TEXT_SECONDARY}; font-size: 11px;")
        self.note_view = NoWheelComboBox(self.view_group)
        self.note_view.setObjectName("chordMidiNoteView")
        self.note_view.setFixedHeight(26)
        for mode in ("original", "overlay", "highlight", "only"):
            self.note_view.addItem("", mode)
        self.note_view.setEnabled(False)
        self.view_label.setBuddy(self.note_view)
        view_layout.addWidget(self.view_label)
        view_layout.addWidget(self.note_view)
        flow.addWidget(self.view_group)
        self.follow = QCheckBox(row)
        self.follow.setObjectName("chordFollowPlayback")
        self.follow.setChecked(enabled)
        self.follow.setStyleSheet(f"color: {TEXT_SECONDARY}; font-size: 11px;")
        flow.addWidget(self.follow)
        group = QWidget(row)
        group_layout = QHBoxLayout(group)
        group_layout.setContentsMargins(0, 0, 0, 0)
        group_layout.setSpacing(6)
        self.volume_label = QLabel(group)
        self.volume_label.setStyleSheet(f"color: {TEXT_SECONDARY}; font-size: 11px;")
        self.slider = NoWheelSlider(Qt.Orientation.Horizontal, group)
        self.slider.setObjectName("chordVolumeSlider")
        self.slider.setRange(0, CHORD_MAX_VOLUME)
        self.slider.setValue(volume)
        self.slider.setMinimumWidth(70)
        self.slider.setMaximumWidth(140)
        self.value = NoWheelSpinBox(group)
        self.value.setObjectName("chordVolumeValue")
        self.value.setFixedHeight(26)
        self.value.setStyleSheet(
            f"background: {BG_INPUT}; color: {TEXT_PRIMARY}; border: 1px solid {BORDER_DEFAULT}; "
            f"border-radius: {RADIUS_CONTROL}px; padding: 2px 5px; font-family: Consolas, monospace;"
        )
        self.value.setRange(0, CHORD_MAX_VOLUME)
        self.value.setSuffix("%")
        self.value.setValue(volume)
        self.volume_label.setBuddy(self.value)
        for widget in (self.volume_label, self.slider, self.value):
            group_layout.addWidget(widget)
        flow.addWidget(group)
        layout.addWidget(row)
        self.status = QLabel(self)
        self.status.setWordWrap(True)
        self.status.setStyleSheet(f"color: {TEXT_MUTED}; font-size: 10px; background: transparent;")
        layout.addWidget(self.status)
        self.retry = QPushButton(self)
        self.retry.setObjectName("chordPlaybackRetry")
        self.retry.setCursor(Qt.CursorShape.PointingHandCursor)
        set_button_variant(self.retry, "secondary")
        self.retry.hide()
        layout.addWidget(self.retry, alignment=Qt.AlignmentFlag.AlignLeft)
        self.follow.toggled.connect(self._changed)
        self.slider.valueChanged.connect(self._volume_changed)
        self.value.valueChanged.connect(self._volume_changed)
        self.slider.sliderReleased.connect(self.save)
        self.value.editingFinished.connect(self.save)
        self.retry.clicked.connect(self.retry_requested)
        self.update_translations()

    def _volume_changed(self, volume):
        with QSignalBlocker(self.slider), QSignalBlocker(self.value):
            self.slider.setValue(volume)
            self.value.setValue(volume)
        self._changed()

    def _changed(self, *_):
        self.settings.setValue("chords/follow", self.follow.isChecked())
        self.settings.setValue("chords/volume", self.value.value())
        self.changed.emit(self.follow.isChecked(), self.value.value())
        if self.sender() is self.follow:
            self.save()

    def save(self):
        self.settings.sync()
        self._save_error = self.settings.status() != QSettings.Status.NoError
        if self._save_error:
            logging.getLogger(__name__).error("Unable to save chord playback preferences")
        self.update_translations()

    def set_state(self, state: str, error: str = ""):
        self._state, self._error = state, error
        self.update_translations()

    def update_translations(self):
        label = t("muscriptor_result.chord_note_view")
        self.view_label.setText(label)
        self.note_view.setAccessibleName(label)
        for index in range(self.note_view.count()):
            mode = self.note_view.itemData(index)
            self.note_view.setItemText(index, t(f"muscriptor_result.chord_view_{mode}"))
        self.note_view.setToolTip(t("muscriptor_result.chord_view_hint"))
        self.follow.setText(t("muscriptor_result.chord_follow"))
        self.follow.setToolTip(t("muscriptor_result.chord_follow_hint"))
        self.volume_label.setText(t("muscriptor_result.chord_volume"))
        hint = t("muscriptor_result.chord_volume_hint")
        for widget in (self.slider, self.value):
            widget.setToolTip(hint)
            widget.setAccessibleName(t("muscriptor_result.chord_volume"))
        state = "save_failed" if self._save_error else self._state
        self.status.setText(t(f"muscriptor_result.chord_monitor_{state}"))
        self.status.setToolTip(self._error)
        self.retry.setText(t("muscriptor_result.chord_monitor_retry"))
        self.retry.setVisible(self._state == "failed")
