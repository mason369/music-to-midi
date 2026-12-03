"""Centralized Midnight Studio Console palette, machined button system, and Qt styling.

Preserves the application's original midnight-navy & studio-blue visual identity
while unifying every surface, eliminating nested rounded-card clutter, and
upgrading all buttons to crisp 2px machined studio-console keys.

File dialogs intentionally use the native operating system dialogs; no
DontUseNativeDialog option is applied anywhere in the desktop app.
"""

from __future__ import annotations

import ctypes
import sys

from PyQt6.QtCore import QPointF, Qt
from PyQt6.QtGui import QColor, QIcon, QPainter, QPalette, QPen, QPixmap, QPolygonF
from PyQt6.QtWidgets import QApplication, QWidget

# ---------------------------------------------------------------------------
# Unified Original Midnight-Blue Studio Console Tokens
# Cohesive luminance ladder from #0f1a2d -> #16213e -> #1a1a2e -> #1f2940 -> #293a59
# Architectural 0px panels, sharp 2px machined controls, #4a9eff studio blue accent.
# ---------------------------------------------------------------------------
BG_WELL = "#0f1a2d"
BG_INPUT = "#16213e"
BG_CANVAS = "#1a1a2e"
BG_WORKBENCH = "#17243d"
BG_SURFACE = "#1f2940"
BG_RAISED = "#263654"
BG_RAISED_TOP = "#293a59"
BG_RAISED_BOTTOM = "#1f2e4a"
BG_HOVER = "#30466b"
BG_HOVER_TOP = "#334a73"
BG_HOVER_BOTTOM = "#283c60"
BG_PRESSED = "#152138"

BORDER_SUBTLE = "#263654"
BORDER_DEFAULT = "#3a4a6a"
BORDER_TOP_BEVEL = "#526a94"
BORDER_STRONG = "#5c79ab"

TEXT_PRIMARY = "#e0e0e0"
TEXT_SECONDARY = "#c0cee3"
TEXT_MUTED = "#8498b8"
TEXT_DISABLED = "#566987"

ACCENT = "#4a9eff"
ACCENT_HOVER = "#5ea9ff"
ACCENT_PRESSED = "#2260ad"
ACCENT_SOLID_TOP = "#4698fa"
ACCENT_SOLID_BOTTOM = "#2a76d4"
ACCENT_TOP_BEVEL = "#8ac3ff"
ACCENT_SUBTLE_BG = "#1d3a61"
ACCENT_SUBTLE_TOP = "#224470"
ACCENT_SUBTLE_BOTTOM = "#193459"
ACCENT_SUBTLE_BORDER = "#3a6ea8"
ACCENT_SOFT_TEXT = "#d9ecff"
ACCENT_TEXT_ON_SOLID = "#ffffff"

SUCCESS = "#4ade80"
SUCCESS_SUBTLE_BG = "#142f2a"

WARNING = "#f0b44c"
WARNING_SUBTLE_BG = "#28251d"

DANGER = "#d64954"
DANGER_HOVER = "#e65b66"
DANGER_PRESSED = "#962c35"
DANGER_SOLID_TOP = "#d94f5a"
DANGER_SOLID_BOTTOM = "#b33842"
DANGER_TOP_BEVEL = "#f2858e"
DANGER_SUBTLE_BG = "#2d1d2d"
DANGER_SUBTLE_TOP = "#332032"
DANGER_SUBTLE_BOTTOM = "#281928"
DANGER_SUBTLE_HOVER = "#422234"
DANGER_BORDER = "#75394a"
DANGER_TEXT = "#f5b0b6"

SOLO_BG = "#d99326"
SOLO_HOVER = "#e8a538"
SOLO_TEXT = "#111622"

MUTE_BG = "#c94a52"
MUTE_HOVER = "#dc5c64"
MUTE_TEXT = "#ffffff"

PLAYHEAD = "#75e5f5"

# Piano roll & chord lane tones (exact original midnight-blue grid family)
ROLL_BG = "#0f1a2d"
ROLL_WHITE_LANE = "#172842"
ROLL_BLACK_LANE = "#13213a"
ROLL_ROW_LINE = "#243654"
ROLL_KEY_WHITE = "#dfe6f0"
ROLL_KEY_BLACK = "#1f2633"
ROLL_GRID_SUB = "#263d59"
ROLL_GRID_BEAT = "#36506f"
ROLL_GRID_BAR = "#78aee8"
ROLL_GRID_LABEL = "#a9c8e8"
ROLL_BEAT_LABEL = "#7f9dbd"

CHORD_BG = "#101c30"
CHORD_RULER_BG = "#142239"
CHORD_BORDER = "#293b55"
CHORD_LABEL = "#87a3c4"

RADIUS_PANEL = 0
RADIUS_CONTROL = 2
RADIUS_THUMB = 1

STATUS_LABEL_STYLE = f"background: transparent; color: {TEXT_SECONDARY};"
CHECKBOX_LABEL_STYLE = f"color: {TEXT_SECONDARY};"

_DIALOG_THEME_MARKER = "/* music-to-midi-dark-dialog-theme */"

_SHARED_BUTTON_QSS = f"""
/* --- Unified Studio Console Button System (sharp 2px machined hardware keys) --- */
QPushButton,
QToolButton {{
    min-height: 24px;
    padding: 0 12px;
    background: qlineargradient(
        x1:0, y1:0, x2:0, y2:1,
        stop:0 {BG_RAISED_TOP},
        stop:1 {BG_RAISED_BOTTOM}
    );
    border: 1px solid {BORDER_DEFAULT};
    border-top-color: {BORDER_TOP_BEVEL};
    border-radius: {RADIUS_CONTROL}px;
    color: {TEXT_PRIMARY};
    font-weight: 500;
}}
QPushButton:hover,
QToolButton:hover {{
    background: qlineargradient(
        x1:0, y1:0, x2:0, y2:1,
        stop:0 {BG_HOVER_TOP},
        stop:1 {BG_HOVER_BOTTOM}
    );
    border-color: {ACCENT};
    border-top-color: #7ab8ff;
    color: #ffffff;
}}
QPushButton:pressed,
QToolButton:pressed {{
    background: {BG_PRESSED};
    border-color: {BORDER_SUBTLE};
    border-top-color: {BG_WELL};
    padding-top: 1px;
}}
QPushButton:focus,
QToolButton:focus {{
    border-color: {ACCENT};
}}
QPushButton:checked,
QToolButton:checked {{
    background: qlineargradient(
        x1:0, y1:0, x2:0, y2:1,
        stop:0 #357ce0,
        stop:1 #2564bd
    );
    border-color: {ACCENT};
    border-top-color: {ACCENT_TOP_BEVEL};
    color: #ffffff;
    font-weight: 600;
}}
QPushButton:disabled,
QToolButton:disabled {{
    background: #17233b;
    border: 1px solid #24334f;
    color: {TEXT_DISABLED};
}}
QPushButton:default {{
    background: qlineargradient(
        x1:0, y1:0, x2:0, y2:1,
        stop:0 {ACCENT_SOLID_TOP},
        stop:1 {ACCENT_SOLID_BOTTOM}
    );
    border: 1px solid #2362b3;
    border-top-color: {ACCENT_TOP_BEVEL};
    color: {ACCENT_TEXT_ON_SOLID};
    font-weight: 700;
}}
QPushButton:default:hover {{
    background: qlineargradient(
        x1:0, y1:0, x2:0, y2:1,
        stop:0 #5ba6ff,
        stop:1 #3684e3
    );
    border-color: {ACCENT};
    border-top-color: #a8d4ff;
}}

/* Secondary dark slate-navy hardware key (overrides QDialog autoDefault) */
QPushButton[buttonVariant="secondary"],
QPushButton[buttonVariant="secondary"]:default,
QToolButton[buttonVariant="secondary"] {{
    background: qlineargradient(
        x1:0, y1:0, x2:0, y2:1,
        stop:0 {BG_RAISED_TOP},
        stop:1 {BG_RAISED_BOTTOM}
    );
    border: 1px solid {BORDER_DEFAULT};
    border-top-color: {BORDER_TOP_BEVEL};
    border-radius: {RADIUS_CONTROL}px;
    color: {TEXT_PRIMARY};
    font-weight: 500;
}}
QPushButton[buttonVariant="secondary"]:hover,
QPushButton[buttonVariant="secondary"]:default:hover,
QToolButton[buttonVariant="secondary"]:hover {{
    background: qlineargradient(
        x1:0, y1:0, x2:0, y2:1,
        stop:0 {BG_HOVER_TOP},
        stop:1 {BG_HOVER_BOTTOM}
    );
    border-color: {ACCENT};
    border-top-color: #7ab8ff;
    color: #ffffff;
}}
QPushButton[buttonVariant="secondary"]:pressed,
QToolButton[buttonVariant="secondary"]:pressed {{
    background: {BG_PRESSED};
    border-color: {BORDER_SUBTLE};
    border-top-color: {BG_WELL};
    padding-top: 1px;
}}
QPushButton[buttonVariant="secondary"]:disabled,
QToolButton[buttonVariant="secondary"]:disabled {{
    background: #17233b;
    border: 1px solid #24334f;
    color: {TEXT_DISABLED};
}}

/* Primary machined studio sapphire CTA */
QPushButton[buttonVariant="primary"],
QToolButton[buttonVariant="primary"] {{
    background: qlineargradient(
        x1:0, y1:0, x2:0, y2:1,
        stop:0 {ACCENT_SOLID_TOP},
        stop:1 {ACCENT_SOLID_BOTTOM}
    );
    border: 1px solid #2362b3;
    border-top-color: {ACCENT_TOP_BEVEL};
    border-radius: {RADIUS_CONTROL}px;
    color: {ACCENT_TEXT_ON_SOLID};
    font-weight: 700;
    padding: 0 15px;
}}
QPushButton[buttonVariant="primary"]:hover,
QToolButton[buttonVariant="primary"]:hover {{
    background: qlineargradient(
        x1:0, y1:0, x2:0, y2:1,
        stop:0 #5ba6ff,
        stop:1 #3684e3
    );
    border-color: {ACCENT};
    border-top-color: #a8d4ff;
    color: {ACCENT_TEXT_ON_SOLID};
}}
QPushButton[buttonVariant="primary"]:pressed,
QToolButton[buttonVariant="primary"]:pressed {{
    background: {ACCENT_PRESSED};
    border-color: #1a4b8a;
    border-top-color: #1a4b8a;
    color: {ACCENT_TEXT_ON_SOLID};
    padding-top: 1px;
}}
QPushButton[buttonVariant="primary"]:disabled,
QToolButton[buttonVariant="primary"]:disabled {{
    background: #1b2a47;
    border: 1px solid #263859;
    color: {TEXT_DISABLED};
    font-weight: 600;
}}

/* Anodized cobalt executive action (Play, Quantize, Apply, Run, Convert) */
QPushButton[buttonVariant="accent-subtle"],
QToolButton[buttonVariant="accent-subtle"] {{
    background: qlineargradient(
        x1:0, y1:0, x2:0, y2:1,
        stop:0 {ACCENT_SUBTLE_TOP},
        stop:1 {ACCENT_SUBTLE_BOTTOM}
    );
    border: 1px solid {ACCENT_SUBTLE_BORDER};
    border-top-color: {ACCENT};
    border-radius: {RADIUS_CONTROL}px;
    color: {ACCENT_SOFT_TEXT};
    font-weight: 600;
    padding: 0 12px;
}}
QPushButton[buttonVariant="accent-subtle"]:hover,
QToolButton[buttonVariant="accent-subtle"]:hover {{
    background: qlineargradient(
        x1:0, y1:0, x2:0, y2:1,
        stop:0 #357ce0,
        stop:1 #2768c4
    );
    border-color: {ACCENT};
    border-top-color: {ACCENT_TOP_BEVEL};
    color: #ffffff;
}}
QPushButton[buttonVariant="accent-subtle"]:pressed,
QToolButton[buttonVariant="accent-subtle"]:pressed {{
    background: #1a4278;
    border-color: #2c62a6;
    color: #ffffff;
    padding-top: 1px;
}}
QPushButton[buttonVariant="accent-subtle"]:checked,
QToolButton[buttonVariant="accent-subtle"]:checked {{
    background: qlineargradient(
        x1:0, y1:0, x2:0, y2:1,
        stop:0 #3a89ed,
        stop:1 #286ec7
    );
    border-color: {ACCENT_HOVER};
    border-top-color: #9ecbff;
    color: #ffffff;
}}
QPushButton[buttonVariant="accent-subtle"]:disabled,
QToolButton[buttonVariant="accent-subtle"]:disabled {{
    background: #17233b;
    border: 1px solid #24334f;
    color: {TEXT_DISABLED};
    font-weight: 500;
}}

/* Precision console strip button (MIDI editor commands) */
QPushButton[buttonVariant="toolbar"],
QToolButton[buttonVariant="toolbar"] {{
    min-height: 24px;
    padding: 0 10px;
    background: qlineargradient(
        x1:0, y1:0, x2:0, y2:1,
        stop:0 #233352,
        stop:1 #1b2944
    );
    border: 1px solid #324568;
    border-top-color: #465f8c;
    border-radius: {RADIUS_CONTROL}px;
    color: #d7e3f4;
    font-weight: 500;
}}
QPushButton[buttonVariant="toolbar"]:hover,
QToolButton[buttonVariant="toolbar"]:hover {{
    background: qlineargradient(
        x1:0, y1:0, x2:0, y2:1,
        stop:0 #2d4269,
        stop:1 #243657
    );
    border-color: {ACCENT};
    border-top-color: #7ab8ff;
    color: #ffffff;
}}
QPushButton[buttonVariant="toolbar"]:pressed,
QToolButton[buttonVariant="toolbar"]:pressed {{
    background: #142036;
    border-color: #253654;
    padding-top: 1px;
}}
QPushButton[buttonVariant="toolbar"]:checked,
QToolButton[buttonVariant="toolbar"]:checked {{
    background: qlineargradient(
        x1:0, y1:0, x2:0, y2:1,
        stop:0 #3a89ed,
        stop:1 #286ec7
    );
    border-color: {ACCENT};
    border-top-color: {ACCENT_TOP_BEVEL};
    color: #ffffff;
    font-weight: 600;
}}
QPushButton[buttonVariant="toolbar"]:disabled,
QToolButton[buttonVariant="toolbar"]:disabled {{
    background: #152138;
    border: 1px solid #21304a;
    color: #4d607d;
}}

/* Solid studio crimson Stop / Danger button */
QPushButton[buttonVariant="danger"],
QToolButton[buttonVariant="danger"] {{
    background: qlineargradient(
        x1:0, y1:0, x2:0, y2:1,
        stop:0 {DANGER_SOLID_TOP},
        stop:1 {DANGER_SOLID_BOTTOM}
    );
    border: 1px solid {DANGER_PRESSED};
    border-top-color: {DANGER_TOP_BEVEL};
    border-radius: {RADIUS_CONTROL}px;
    color: #ffffff;
    font-weight: 600;
    padding: 0 13px;
}}
QPushButton[buttonVariant="danger"]:hover,
QToolButton[buttonVariant="danger"]:hover {{
    background: qlineargradient(
        x1:0, y1:0, x2:0, y2:1,
        stop:0 #e8606b,
        stop:1 #c4434e
    );
    border-color: {DANGER_HOVER};
    color: #ffffff;
}}
QPushButton[buttonVariant="danger"]:pressed,
QToolButton[buttonVariant="danger"]:pressed {{
    background: {DANGER_PRESSED};
    border-color: #782028;
    color: #ffffff;
    padding-top: 1px;
}}
QPushButton[buttonVariant="danger"]:disabled,
QToolButton[buttonVariant="danger"]:disabled {{
    background: #17233b;
    border: 1px solid #24334f;
    color: {TEXT_DISABLED};
    font-weight: 500;
}}

/* Restrained destructive button (Remove, Reset, Clear) */
QPushButton[buttonVariant="subtle-danger"],
QToolButton[buttonVariant="subtle-danger"] {{
    background: qlineargradient(
        x1:0, y1:0, x2:0, y2:1,
        stop:0 {DANGER_SUBTLE_TOP},
        stop:1 {DANGER_SUBTLE_BOTTOM}
    );
    border: 1px solid {DANGER_BORDER};
    border-top-color: #944a5e;
    border-radius: {RADIUS_CONTROL}px;
    color: {DANGER_TEXT};
    font-weight: 500;
}}
QPushButton[buttonVariant="subtle-danger"]:hover,
QToolButton[buttonVariant="subtle-danger"]:hover {{
    background: qlineargradient(
        x1:0, y1:0, x2:0, y2:1,
        stop:0 #4a2438,
        stop:1 #3b1c2d
    );
    border-color: {DANGER};
    color: #ffd4d8;
}}
QPushButton[buttonVariant="subtle-danger"]:pressed,
QToolButton[buttonVariant="subtle-danger"]:pressed {{
    background: #21121c;
    border-color: {DANGER_BORDER};
    padding-top: 1px;
}}
QPushButton[buttonVariant="subtle-danger"]:disabled,
QToolButton[buttonVariant="subtle-danger"]:disabled {{
    background: #17233b;
    border: 1px solid #24334f;
    color: {TEXT_DISABLED};
}}

/* Mixing console Solo switch */
QPushButton[buttonVariant="solo"] {{
    min-height: 20px;
    padding: 0 6px;
    background: qlineargradient(
        x1:0, y1:0, x2:0, y2:1,
        stop:0 #223250,
        stop:1 #1a2842
    );
    border: 1px solid {BORDER_DEFAULT};
    border-top-color: #48608a;
    border-radius: {RADIUS_CONTROL}px;
    color: {TEXT_SECONDARY};
    font-weight: 700;
}}
QPushButton[buttonVariant="solo"]:hover {{
    background: {BG_HOVER};
    border-color: {SOLO_BG};
    color: #ffd98a;
}}
QPushButton[buttonVariant="solo"]:checked {{
    background: {SOLO_BG};
    border-color: {SOLO_HOVER};
    border-top-color: #f7c768;
    color: {SOLO_TEXT};
}}
QPushButton[buttonVariant="solo"]:disabled {{
    background: #152138;
    border-color: #21304a;
    color: {TEXT_DISABLED};
}}

/* Mixing console Mute switch */
QPushButton[buttonVariant="mute"] {{
    min-height: 20px;
    padding: 0 6px;
    background: qlineargradient(
        x1:0, y1:0, x2:0, y2:1,
        stop:0 #223250,
        stop:1 #1a2842
    );
    border: 1px solid {BORDER_DEFAULT};
    border-top-color: #48608a;
    border-radius: {RADIUS_CONTROL}px;
    color: {TEXT_SECONDARY};
    font-weight: 600;
}}
QPushButton[buttonVariant="mute"]:hover {{
    background: {BG_HOVER};
    border-color: {MUTE_BG};
    color: {DANGER_TEXT};
}}
QPushButton[buttonVariant="mute"]:checked {{
    background: {MUTE_BG};
    border-color: {MUTE_HOVER};
    border-top-color: #ed7c84;
    color: {MUTE_TEXT};
}}
QPushButton[buttonVariant="mute"]:disabled {{
    background: #152138;
    border-color: #21304a;
    color: {TEXT_DISABLED};
}}

/* Compact icon/step button (+ / -) */
QPushButton[buttonVariant="compact"] {{
    min-height: 22px;
    min-width: 22px;
    padding: 0 7px;
    background: qlineargradient(
        x1:0, y1:0, x2:0, y2:1,
        stop:0 #253654,
        stop:1 #1c2b45
    );
    border: 1px solid {BORDER_DEFAULT};
    border-top-color: {BORDER_TOP_BEVEL};
    border-radius: {RADIUS_CONTROL}px;
    color: {TEXT_PRIMARY};
    font-weight: 700;
}}
QPushButton[buttonVariant="compact"]:hover {{
    background: {BG_HOVER};
    border-color: {ACCENT};
    color: #ffffff;
}}
QPushButton[buttonVariant="compact"]:pressed {{
    background: {BG_PRESSED};
    padding-top: 1px;
}}
"""

_DIALOG_STYLESHEET = f"""
{_DIALOG_THEME_MARKER}
QToolTip {{
    background-color: {BG_WELL};
    color: {TEXT_PRIMARY};
    border: 1px solid {BORDER_STRONG};
    border-radius: {RADIUS_CONTROL}px;
    padding: 4px 8px;
}}
QDialog,
QFileDialog,
QMessageBox {{
    background-color: {BG_CANVAS};
    color: {TEXT_PRIMARY};
}}
QDialog QWidget,
QFileDialog QWidget,
QMessageBox QWidget {{
    color: {TEXT_PRIMARY};
}}
QDialog QLabel,
QFileDialog QLabel,
QMessageBox QLabel {{
    background-color: transparent;
    color: {TEXT_PRIMARY};
}}
QDialog QTextEdit,
QDialog QPlainTextEdit,
QDialog QLineEdit,
QDialog QComboBox,
QDialog QSpinBox,
QDialog QDoubleSpinBox,
QDialog QListView,
QDialog QTreeView,
QDialog QTableView,
QMessageBox QTextEdit,
QMessageBox QPlainTextEdit {{
    background-color: {BG_INPUT};
    color: {TEXT_PRIMARY};
    border: 1px solid {BORDER_DEFAULT};
    border-radius: {RADIUS_CONTROL}px;
    selection-background-color: {ACCENT};
    selection-color: {ACCENT_TEXT_ON_SOLID};
}}
QDialog QComboBox,
QDialog QSpinBox,
QDialog QDoubleSpinBox,
QDialog QLineEdit {{
    min-height: 26px;
    padding: 2px 8px;
}}
QDialog QComboBox:hover,
QDialog QSpinBox:hover,
QDialog QDoubleSpinBox:hover,
QDialog QLineEdit:hover {{
    border-color: {BORDER_STRONG};
}}
QDialog QComboBox:focus,
QDialog QSpinBox:focus,
QDialog QDoubleSpinBox:focus,
QDialog QLineEdit:focus {{
    border-color: {ACCENT};
}}
QDialog QComboBox QAbstractItemView {{
    background-color: {BG_SURFACE};
    color: {TEXT_PRIMARY};
    border: 1px solid {BORDER_DEFAULT};
    selection-background-color: {ACCENT_SUBTLE_BG};
    selection-color: #ffffff;
    outline: none;
}}
QDialog QCheckBox,
QMessageBox QCheckBox {{
    color: {TEXT_SECONDARY};
    spacing: 6px;
}}
QDialog QGroupBox {{
    color: {TEXT_SECONDARY};
    border: 1px solid {BORDER_SUBTLE};
    border-radius: {RADIUS_PANEL}px;
    margin-top: 10px;
    padding-top: 10px;
}}
QDialog QGroupBox::title {{
    subcontrol-origin: margin;
    left: 10px;
    padding: 0 5px;
    color: {TEXT_PRIMARY};
}}
{_SHARED_BUTTON_QSS}
"""


def set_button_variant(button: QWidget, variant: str) -> None:
    """Tag a QPushButton or QToolButton with a semantic style variant and re-polish."""
    button.setProperty("buttonVariant", variant)
    style = button.style()
    if style is not None:
        style.unpolish(button)
        style.polish(button)


def build_groupbox_stylesheet(
    *,
    background: str = BG_SURFACE,
    border: str = BORDER_SUBTLE,
    title_color: str = TEXT_PRIMARY,
    margin_top: int = 10,
    padding_top: int = 10,
) -> str:
    """Build a crisp flat architectural QGroupBox stylesheet (0px radius)."""
    return f"""
        QGroupBox {{
            font-weight: 600;
            font-size: 12px;
            color: {title_color};
            background-color: {background};
            border: 1px solid {border};
            border-radius: {RADIUS_PANEL}px;
            margin-top: {margin_top}px;
            padding-top: {padding_top}px;
        }}
        QGroupBox::title {{
            subcontrol-origin: margin;
            left: 10px;
            padding: 0 6px;
            color: {title_color};
            background-color: {background};
        }}
    """


def build_input_stylesheet() -> str:
    """Shared crisp machined styling for ComboBox, SpinBox, DoubleSpinBox, LineEdit."""
    return f"""
        QComboBox,
        QSpinBox,
        QDoubleSpinBox,
        QLineEdit {{
            background-color: {BG_INPUT};
            color: {TEXT_PRIMARY};
            border: 1px solid {BORDER_DEFAULT};
            border-radius: {RADIUS_CONTROL}px;
            padding: 2px 8px;
            min-height: 20px;
            selection-background-color: {ACCENT};
            selection-color: {ACCENT_TEXT_ON_SOLID};
        }}
        QComboBox:hover,
        QSpinBox:hover,
        QDoubleSpinBox:hover,
        QLineEdit:hover {{
            border-color: {BORDER_STRONG};
            background-color: #192647;
        }}
        QComboBox:focus,
        QSpinBox:focus,
        QDoubleSpinBox:focus,
        QLineEdit:focus {{
            border-color: {ACCENT};
        }}
        QComboBox:disabled,
        QSpinBox:disabled,
        QDoubleSpinBox:disabled,
        QLineEdit:disabled {{
            background-color: #131d36;
            border-color: {BORDER_SUBTLE};
            color: {TEXT_DISABLED};
        }}
        QComboBox QAbstractItemView {{
            background-color: {BG_SURFACE};
            color: {TEXT_PRIMARY};
            border: 1px solid {BORDER_DEFAULT};
            selection-background-color: {ACCENT_SUBTLE_BG};
            selection-color: #ffffff;
            outline: none;
            padding: 2px;
        }}
    """


def make_media_icon(kind: str, color: str = "#e2eeff", size: int = 14) -> QIcon:
    """Paint a crisp anti-aliased vector icon for studio transport & console controls."""
    scale = 2
    canvas = size * scale
    pixmap = QPixmap(canvas, canvas)
    pixmap.fill(Qt.GlobalColor.transparent)
    pixmap.setDevicePixelRatio(float(scale))
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    fg = QColor(color)
    painter.setBrush(fg)
    painter.setPen(Qt.PenStyle.NoPen)

    if kind == "play":
        painter.drawPolygon(
            QPolygonF(
                [
                    QPointF(size * 0.24, size * 0.16),
                    QPointF(size * 0.84, size * 0.50),
                    QPointF(size * 0.24, size * 0.84),
                ]
            )
        )
    elif kind == "pause":
        bar_w = size * 0.22
        bar_h = size * 0.66
        top = size * 0.17
        painter.drawRect(int(size * 0.22), int(top), int(bar_w), int(bar_h))
        painter.drawRect(int(size * 0.58), int(top), int(bar_w), int(bar_h))
    elif kind == "stop":
        margin = size * 0.22
        side = size - 2 * margin
        painter.drawRect(int(margin), int(margin), int(side), int(side))
    elif kind in {"volume", "volume_muted"}:
        # Speaker cone
        painter.drawPolygon(
            QPolygonF(
                [
                    QPointF(size * 0.12, size * 0.36),
                    QPointF(size * 0.34, size * 0.36),
                    QPointF(size * 0.56, size * 0.18),
                    QPointF(size * 0.56, size * 0.82),
                    QPointF(size * 0.34, size * 0.64),
                    QPointF(size * 0.12, size * 0.64),
                ]
            )
        )
        pen = QPen(fg, 1.4, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
        painter.setPen(pen)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        if kind == "volume":
            painter.drawArc(
                int(size * 0.50),
                int(size * 0.30),
                int(size * 0.26),
                int(size * 0.40),
                -45 * 16,
                90 * 16,
            )
            painter.drawArc(
                int(size * 0.54),
                int(size * 0.18),
                int(size * 0.38),
                int(size * 0.64),
                -45 * 16,
                90 * 16,
            )
        else:
            painter.drawLine(
                QPointF(size * 0.66, size * 0.34),
                QPointF(size * 0.90, size * 0.66),
            )
            painter.drawLine(
                QPointF(size * 0.90, size * 0.34),
                QPointF(size * 0.66, size * 0.66),
            )
    painter.end()
    return QIcon(pixmap)


def build_slider_stylesheet(accent_color: str = ACCENT) -> str:
    """Precision rectangular mixing-console fader track and thumb."""
    return f"""
        QSlider::groove:horizontal {{
            background: {BG_WELL};
            border: 1px solid {BORDER_SUBTLE};
            height: 4px;
            border-radius: 1px;
        }}
        QSlider::sub-page:horizontal {{
            background: {accent_color};
            border-radius: 1px;
        }}
        QSlider::handle:horizontal {{
            background: #e2eeff;
            border: 1px solid {accent_color};
            width: 10px;
            height: 14px;
            margin: -6px 0;
            border-radius: {RADIUS_THUMB}px;
        }}
        QSlider::handle:horizontal:hover {{
            background: #ffffff;
            border-color: #8ac3ff;
        }}
        QSlider::handle:horizontal:disabled {{
            background: {BORDER_DEFAULT};
            border-color: {BG_WELL};
        }}
    """


def _hex_to_win32_colorref(hex_color: str) -> int:
    color = QColor(hex_color)
    return (color.blue() << 16) | (color.green() << 8) | color.red()


def apply_windows_dark_titlebar(window: QWidget) -> None:
    """Ask Windows DWM to paint a matching midnight-blue caption bar when supported."""
    if sys.platform != "win32":
        return
    app = QApplication.instance()
    if app is None or app.platformName().lower() in {"offscreen", "minimal"}:
        return
    try:
        hwnd = int(window.winId())
        if not hwnd:
            return
        dwmapi = ctypes.windll.dwmapi
        set_attr = dwmapi.DwmSetWindowAttribute
        set_attr.argtypes = [
            ctypes.c_void_p,
            ctypes.c_uint,
            ctypes.c_void_p,
            ctypes.c_uint,
        ]
        set_attr.restype = ctypes.c_long

        hwnd_ptr = ctypes.c_void_p(hwnd)
        dark_enabled = ctypes.c_int(1)
        # 20 = DWMWA_USE_IMMERSIVE_DARK_MODE (Win10 20H1+ / Win11), 19 = older Win10
        for attribute in (20, 19):
            result = set_attr(
                hwnd_ptr,
                attribute,
                ctypes.byref(dark_enabled),
                ctypes.sizeof(dark_enabled),
            )
            if result == 0:
                break

        # Win11 (22000+): explicitly paint caption background & title text
        # so Windows "Accent color on title bars" does not clash with the app.
        caption_color = ctypes.c_uint(_hex_to_win32_colorref(BG_INPUT))
        set_attr(hwnd_ptr, 35, ctypes.byref(caption_color), ctypes.sizeof(caption_color))
        text_color = ctypes.c_uint(_hex_to_win32_colorref(TEXT_PRIMARY))
        set_attr(hwnd_ptr, 36, ctypes.byref(text_color), ctypes.sizeof(text_color))
        border_color = ctypes.c_uint(_hex_to_win32_colorref(BORDER_SUBTLE))
        set_attr(hwnd_ptr, 34, ctypes.byref(border_color), ctypes.sizeof(border_color))
    except Exception:
        pass


def apply_dark_application_theme(application: QApplication) -> None:
    """Apply the unified Midnight Studio Console palette to top-level Qt dialogs and controls."""

    if not isinstance(application, QApplication):
        raise TypeError("application must be a QApplication")

    palette = application.palette()
    colors = {
        QPalette.ColorRole.Window: BG_CANVAS,
        QPalette.ColorRole.WindowText: TEXT_PRIMARY,
        QPalette.ColorRole.Base: BG_INPUT,
        QPalette.ColorRole.AlternateBase: BG_SURFACE,
        QPalette.ColorRole.ToolTipBase: BG_WELL,
        QPalette.ColorRole.ToolTipText: TEXT_PRIMARY,
        QPalette.ColorRole.Text: TEXT_PRIMARY,
        QPalette.ColorRole.Button: BG_RAISED,
        QPalette.ColorRole.ButtonText: TEXT_PRIMARY,
        QPalette.ColorRole.BrightText: "#ffffff",
        QPalette.ColorRole.Link: ACCENT,
        QPalette.ColorRole.Highlight: ACCENT,
        QPalette.ColorRole.HighlightedText: ACCENT_TEXT_ON_SOLID,
        QPalette.ColorRole.PlaceholderText: TEXT_MUTED,
        QPalette.ColorRole.Light: BORDER_STRONG,
        QPalette.ColorRole.Midlight: BORDER_DEFAULT,
        QPalette.ColorRole.Mid: BG_RAISED,
        QPalette.ColorRole.Dark: BG_WELL,
        QPalette.ColorRole.Shadow: "#091020",
    }
    for role, value in colors.items():
        palette.setColor(role, QColor(value))
    for role in (
        QPalette.ColorRole.WindowText,
        QPalette.ColorRole.Text,
        QPalette.ColorRole.ButtonText,
        QPalette.ColorRole.PlaceholderText,
    ):
        palette.setColor(QPalette.ColorGroup.Disabled, role, QColor(TEXT_DISABLED))
    application.setPalette(palette)

    existing = application.styleSheet().strip()
    if _DIALOG_THEME_MARKER not in existing:
        application.setStyleSheet(
            f"{existing}\n{_DIALOG_STYLESHEET}" if existing else _DIALOG_STYLESHEET
        )


__all__ = [
    "ACCENT",
    "ACCENT_HOVER",
    "ACCENT_PRESSED",
    "ACCENT_SOFT_TEXT",
    "ACCENT_SOLID_BOTTOM",
    "ACCENT_SOLID_TOP",
    "ACCENT_SUBTLE_BG",
    "ACCENT_SUBTLE_BORDER",
    "ACCENT_SUBTLE_BOTTOM",
    "ACCENT_SUBTLE_TOP",
    "ACCENT_TEXT_ON_SOLID",
    "ACCENT_TOP_BEVEL",
    "BG_CANVAS",
    "BG_HOVER",
    "BG_HOVER_BOTTOM",
    "BG_HOVER_TOP",
    "BG_INPUT",
    "BG_PRESSED",
    "BG_RAISED",
    "BG_RAISED_BOTTOM",
    "BG_RAISED_TOP",
    "BG_SURFACE",
    "BG_WELL",
    "BG_WORKBENCH",
    "BORDER_DEFAULT",
    "BORDER_STRONG",
    "BORDER_SUBTLE",
    "BORDER_TOP_BEVEL",
    "CHECKBOX_LABEL_STYLE",
    "CHORD_BG",
    "CHORD_BORDER",
    "CHORD_LABEL",
    "CHORD_RULER_BG",
    "DANGER",
    "DANGER_BORDER",
    "DANGER_HOVER",
    "DANGER_PRESSED",
    "DANGER_SOLID_BOTTOM",
    "DANGER_SOLID_TOP",
    "DANGER_SUBTLE_BG",
    "DANGER_SUBTLE_BOTTOM",
    "DANGER_SUBTLE_HOVER",
    "DANGER_SUBTLE_TOP",
    "DANGER_TEXT",
    "DANGER_TOP_BEVEL",
    "MUTE_BG",
    "MUTE_HOVER",
    "MUTE_TEXT",
    "PLAYHEAD",
    "RADIUS_CONTROL",
    "RADIUS_PANEL",
    "RADIUS_THUMB",
    "ROLL_BEAT_LABEL",
    "ROLL_BG",
    "ROLL_BLACK_LANE",
    "ROLL_GRID_BAR",
    "ROLL_GRID_BEAT",
    "ROLL_GRID_LABEL",
    "ROLL_GRID_SUB",
    "ROLL_KEY_BLACK",
    "ROLL_KEY_WHITE",
    "ROLL_ROW_LINE",
    "ROLL_WHITE_LANE",
    "SOLO_BG",
    "SOLO_HOVER",
    "SOLO_TEXT",
    "STATUS_LABEL_STYLE",
    "SUCCESS",
    "SUCCESS_SUBTLE_BG",
    "TEXT_DISABLED",
    "TEXT_MUTED",
    "TEXT_PRIMARY",
    "TEXT_SECONDARY",
    "WARNING",
    "WARNING_SUBTLE_BG",
    "apply_dark_application_theme",
    "apply_windows_dark_titlebar",
    "build_groupbox_stylesheet",
    "build_input_stylesheet",
    "build_slider_stylesheet",
    "make_media_icon",
    "set_button_variant",
]
