"""
音乐转MIDI应用程序主窗口
"""

import logging
import os
import platform
import sys
import time as _time
from html import escape
from pathlib import Path

from PyQt6.QtCore import QSize, Qt, QThread, QTimer, pyqtSignal
from PyQt6.QtGui import QAction, QColor, QFont, QIcon, QPixmap
from PyQt6.QtWidgets import (
    QApplication,
    QCheckBox,
    QDialog,
    QFileDialog,
    QFormLayout,
    QFrame,
    QGraphicsDropShadowEffect,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLayout,
    QLineEdit,
    QMainWindow,
    QMenu,
    QMenuBar,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QSplitter,
    QStatusBar,
    QTabWidget,
    QTextEdit,
    QToolBar,
    QVBoxLayout,
    QWidget,
)

from src import __version__
from src.core.manual_midi import (
    MIDI_ROUTE_YOURMT3_PREFIX,
    build_manual_midi_config,
    is_muscriptor_midi_route,
    manual_midi_output_dir,
)
from src.core.multi_stem_separator import STEM_KEYS
from src.gui.layouts import FlowLayout
from src.gui.theme import (
    ACCENT,
    BG_CANVAS,
    BG_HOVER,
    BG_INPUT,
    BG_RAISED,
    BG_SURFACE,
    BG_WELL,
    BORDER_DEFAULT,
    BORDER_STRONG,
    BORDER_SUBTLE,
    DANGER,
    DANGER_BORDER,
    DANGER_SUBTLE_BG,
    DANGER_TEXT,
    RADIUS_CONTROL,
    RADIUS_PANEL,
    RADIUS_THUMB,
    STATUS_LABEL_STYLE,
    SUCCESS,
    TEXT_DISABLED,
    TEXT_MUTED,
    TEXT_PRIMARY,
    TEXT_SECONDARY,
    apply_dark_application_theme,
    apply_windows_dark_titlebar,
    build_groupbox_stylesheet,
    build_input_stylesheet,
    set_button_variant,
)
from src.gui.widgets.audio_track_mixer import AudioTrackMixerWidget, midi_route_label
from src.gui.widgets.chord_midi_page import ChordMidiPage
from src.gui.widgets.dropzone import DropZoneWidget
from src.gui.widgets.muscriptor_result import MuscriptorResultWidget
from src.gui.widgets.progress_widget import ProgressWidget
from src.gui.widgets.track_panel import TrackPanel
from src.gui.widgets.wheel_safe_controls import NoWheelComboBox
from src.gui.workers.processing_worker import ProcessingWorker
from src.gui.workers.separation_worker import SeparationResult, SeparationWorker
from src.i18n.translator import get_resource_path, get_translator, set_language, t
from src.models.data_models import (
    Config,
    MultiInstrumentModel,
    MuscriptorProcessingChain,
    ProcessingMode,
    ProcessingProgress,
    ProcessingResult,
    ProcessingStage,
    TempoMode,
)
from src.utils.gpu_utils import get_memory_info

logger = logging.getLogger(__name__)


def _bounded_size(available: QSize, preferred: QSize, minimum: QSize) -> QSize:
    """Return a logical window size that stays inside available screen geometry."""
    if available.width() <= 0 or available.height() <= 0:
        raise ValueError("Screen available geometry must be positive")

    maximum = QSize(
        max(1, int(available.width() * 0.92)),
        max(1, int(available.height() * 0.92)),
    )
    width = min(available.width(), max(minimum.width(), min(preferred.width(), maximum.width())))
    height = min(
        available.height(), max(minimum.height(), min(preferred.height(), maximum.height()))
    )
    return QSize(width, height)


class ElidingLabel(QLabel):
    """Keep full text accessible while eliding it to the allocated width."""

    def __init__(self, text: str = "", parent=None):
        super().__init__("", parent)
        self._full_text = ""
        self.setMinimumWidth(0)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        self.setText(text)

    def setText(self, text: str) -> None:  # noqa: N802 - mirrors QLabel
        self._full_text = str(text)
        self.setToolTip(self._full_text)
        self.setAccessibleName(self._full_text)
        self._sync_elided_text()

    def text(self) -> str:
        return self._full_text

    def sizeHint(self) -> QSize:  # noqa: N802 - Qt API
        hint = super().sizeHint()
        hint.setWidth(0)
        return hint

    def minimumSizeHint(self) -> QSize:  # noqa: N802 - Qt API
        hint = super().minimumSizeHint()
        hint.setWidth(0)
        return hint

    def resizeEvent(self, event) -> None:  # noqa: N802 - Qt API
        super().resizeEvent(event)
        self._sync_elided_text()

    def _sync_elided_text(self) -> None:
        available_width = max(0, self.contentsRect().width())
        displayed = self.fontMetrics().elidedText(
            self._full_text,
            Qt.TextElideMode.ElideRight,
            available_width,
        )
        QLabel.setText(self, displayed)


def get_app_dir() -> Path:
    """
    获取应用程序所在目录（用于输出文件）

    对于打包后的应用，返回可执行文件所在的目录
    对于开发环境，返回项目根目录
    """
    if getattr(sys, "frozen", False):
        # PyInstaller 打包后的环境 - 使用可执行文件所在目录
        return Path(sys.executable).parent
    else:
        # 开发环境 - 使用项目根目录
        return Path(__file__).parent.parent.parent


def get_ui_font(size: int = 10, bold: bool = False) -> "QFont":
    """获取跨平台UI字体，支持中文显示"""
    from PyQt6.QtGui import QFontDatabase

    weight = QFont.Weight.Bold if bold else QFont.Weight.Normal
    if platform.system() == "Windows":
        return QFont("Microsoft YaHei UI", size, weight)
    else:
        # Linux/WSL: Noto Sans CJK 支持中文，回退到 Ubuntu/DejaVu
        available = QFontDatabase.families()
        for family in ("Noto Sans CJK SC", "WenQuanYi Micro Hei", "Ubuntu", "DejaVu Sans"):
            if family in available:
                return QFont(family, size, weight)
        return QFont("Noto Sans CJK SC", size, weight)


def get_monospace_font(size: int = 11) -> "QFont":
    """获取跨平台等宽字体"""
    if platform.system() == "Windows":
        return QFont("Consolas", size)
    else:
        font = QFont("Ubuntu Mono", size)
        if not font.exactMatch():
            font = QFont("DejaVu Sans Mono", size)
        return font


def get_icon_path(name: str) -> str:
    """获取图标文件路径"""
    return str(get_resource_path(f"resources/icons/{name}"))


class MainWindow(QMainWindow):
    """
    应用程序主窗口
    """

    def __init__(self, config: Config = None):
        super().__init__()

        self.config = config or Config()
        set_language(self.config.language)
        self.worker = None
        self.current_file = None
        self._last_memory_update = 0.0  # 内存标签节流时间戳
        self._last_memory_info = None
        self._raw_device_label = ""
        self._stopping = False  # 防止停止后信号竞争
        self._close_pending = False  # 活跃 worker 退出后再真正关闭窗口
        self._manual_midi_context = None

        self._setup_ui()
        self._setup_menu()
        self._setup_toolbar()
        self._setup_statusbar()
        self._connect_signals()
        self._apply_modern_style()

        from src.gui.widgets.project_panel import ProjectPanel

        self.project_panel = ProjectPanel(self)
        self.content_scroll.widget().layout().insertWidget(2, self.project_panel)
        self.dropzone.files_selected.connect(
            lambda paths: self.project_panel.guard(lambda: self.project_panel.add_audio(paths))
        )

        self.setWindowTitle(t("app.name"))
        self.setMinimumSize(320, 240)
        self._fit_to_available_screen()

        # 设置应用图标（Linux使用PNG，Windows使用ICO）
        if platform.system() == "Windows":
            icon_path = get_icon_path("app.ico")
        else:
            icon_path = get_icon_path("app_icon.png")
        if os.path.exists(icon_path):
            self.setWindowIcon(QIcon(icon_path))

    def showEvent(self, event):  # noqa: N802 - Qt API
        super().showEvent(event)
        apply_windows_dark_titlebar(self)

    def _fit_to_available_screen(self) -> None:
        screen = QApplication.primaryScreen()
        if screen is None:
            raise RuntimeError("No screen is available for the main window")

        available = screen.availableGeometry()
        target = _bounded_size(available.size(), QSize(1100, 820), self.minimumSize())
        self.resize(target)
        self.move(
            available.x() + (available.width() - target.width()) // 2,
            available.y() + (available.height() - target.height()) // 2,
        )

    def _configure_dialog_size(
        self,
        dialog: QDialog,
        preferred: QSize,
        minimum: QSize = QSize(280, 200),
    ) -> None:
        screen = self.screen()
        if screen is None:
            raise RuntimeError("No screen is available for the dialog")

        available = screen.availableGeometry().size()
        dialog.setMinimumSize(
            min(minimum.width(), available.width()),
            min(minimum.height(), available.height()),
        )
        dialog.resize(_bounded_size(available, preferred, dialog.minimumSize()))

    def _create_scrollable_dialog_layout(
        self,
        dialog: QDialog,
        *,
        margins: tuple[int, int, int, int],
        spacing: int,
    ) -> QVBoxLayout:
        dialog.setObjectName("appDialog")
        dialog.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)

        outer_layout = QVBoxLayout(dialog)
        outer_layout.setContentsMargins(0, 0, 0, 0)

        scroll = QScrollArea(dialog)
        scroll.setObjectName("dialogScrollArea")
        scroll.viewport().setObjectName("dialogScrollViewport")
        scroll.viewport().setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        scroll.setAlignment(Qt.AlignmentFlag.AlignTop)

        content = QWidget()
        content.setObjectName("dialogScrollContent")
        content.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        content.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        layout = QVBoxLayout(content)
        layout.setContentsMargins(*margins)
        layout.setSpacing(spacing)
        layout.setSizeConstraint(QLayout.SizeConstraint.SetMinimumSize)
        layout.setAlignment(Qt.AlignmentFlag.AlignTop)

        scroll.setWidget(content)
        outer_layout.addWidget(scroll)
        dialog.setStyleSheet(f"""
            QDialog#appDialog,
            QScrollArea#dialogScrollArea,
            QWidget#dialogScrollViewport,
            QWidget#dialogScrollContent {{
                background: {BG_CANVAS};
                color: {TEXT_PRIMARY};
            }}
            QScrollArea#dialogScrollArea {{
                border: none;
            }}
            QScrollArea#dialogScrollArea QScrollBar:vertical {{
                background: {BG_WELL};
                width: 10px;
                margin: 0;
            }}
            QScrollArea#dialogScrollArea QScrollBar::handle:vertical {{
                background: {BORDER_DEFAULT};
                min-height: 28px;
                border-radius: {RADIUS_THUMB}px;
                margin: 1px;
            }}
            QScrollArea#dialogScrollArea QScrollBar::handle:vertical:hover {{
                background: {BORDER_STRONG};
            }}
            QScrollArea#dialogScrollArea QScrollBar::add-line:vertical,
            QScrollArea#dialogScrollArea QScrollBar::sub-line:vertical {{
                height: 0;
                background: transparent;
            }}
            QScrollArea#dialogScrollArea QScrollBar::add-page:vertical,
            QScrollArea#dialogScrollArea QScrollBar::sub-page:vertical {{
                background: transparent;
            }}
        """)
        return layout

    def _setup_ui(self):
        """设置主用户界面"""
        shell = QWidget()
        shell.setObjectName("mainContent")
        shell_layout = QVBoxLayout(shell)
        shell_layout.setContentsMargins(0, 0, 0, 0)
        shell_layout.setSpacing(0)
        self.setCentralWidget(shell)
        self.workspace_tabs = QTabWidget()
        self.workspace_tabs.setObjectName("workspacePages")
        self.workspace_tabs.setDocumentMode(True)
        self.workspace_tabs.tabBar().setExpanding(False)
        self.workspace_tabs.tabBar().setDrawBase(False)
        shell_layout.addWidget(self.workspace_tabs, 1)

        self.content_scroll = QScrollArea()
        self.content_scroll.setObjectName("mainContentScroll")
        self.content_scroll.viewport().setObjectName("mainContentViewport")
        self.content_scroll.setWidgetResizable(True)
        self.content_scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.content_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.content_scroll.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self.content_scroll.setAlignment(Qt.AlignmentFlag.AlignTop)
        self.workspace_tabs.addTab(self.content_scroll, t("main.workspace.setup"))

        central_widget = QWidget()
        central_widget.setObjectName("mainContent")
        central_widget.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        self.content_scroll.setWidget(central_widget)

        main_layout = QVBoxLayout(central_widget)
        main_layout.setContentsMargins(16, 12, 16, 14)
        main_layout.setSpacing(10)
        main_layout.setSizeConstraint(QLayout.SizeConstraint.SetMinimumSize)

        # 顶部标题区域
        header_widget = self._create_header()
        main_layout.addWidget(header_widget)

        # 文件输入拖放区域
        self.dropzone = DropZoneWidget()
        self._add_shadow(self.dropzone)

        # 轨道面板
        self.track_panel = TrackPanel()
        self.track_panel.set_processing_mode(self.config.processing_mode)
        self.track_panel.set_transcription_backend(self.config.get_effective_multi_instrument_model())
        self.track_panel.set_midi_track_mode(getattr(self.config, "midi_track_mode", "multi_track"))
        self.track_panel.set_yourmt3_model(
            getattr(self.config, "yourmt3_model", "yptf_moe_multi_nops")
        )
        self.track_panel.set_muscriptor_model(getattr(self.config, "muscriptor_model", "large"))
        self.track_panel.set_muscriptor_processing_chain(
            getattr(
                self.config,
                "muscriptor_processing_chain",
                MuscriptorProcessingChain.OFFICIAL.value,
            )
        )
        self.track_panel.set_muscriptor_instruments(
            getattr(self.config, "muscriptor_instruments", [])
        )
        self.track_panel.set_custom_bpm(getattr(self.config, "custom_bpm", None))
        self.track_panel.set_tempo_mode(
            getattr(self.config, "tempo_mode", TempoMode.FIXED_AUTO.value)
        )
        self._add_shadow(self.track_panel)

        # 进度组件
        self.progress_widget = ProgressWidget()
        self._add_shadow(self.progress_widget)

        self.result_scroll = QScrollArea()
        self.result_scroll.setObjectName("mainContentScroll")
        self.result_scroll.viewport().setObjectName("mainContentViewport")
        self.result_scroll.setWidgetResizable(True)
        self.result_scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.result_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.result_scroll.setAlignment(Qt.AlignmentFlag.AlignTop)
        result_page = QWidget()
        result_page.setObjectName("mainContent")
        self.result_scroll.setWidget(result_page)
        result_page_layout = QVBoxLayout(result_page)
        result_page_layout.setContentsMargins(10, 8, 10, 10)
        result_page_layout.setSpacing(8)
        result_page_layout.addWidget(self.progress_widget)
        self.workspace_tabs.addTab(self.result_scroll, t("main.workspace.result"))
        self.workspace_tabs.setTabEnabled(1, False)

        # 输出设置
        self.output_group = self._create_output_settings()
        self._add_shadow(self.output_group)

        # 操作按钮
        self.action_layout = self._create_action_buttons()

        # 完成结果面板：仅在一次处理成功后显示，隐藏时不占据主内容空间。
        self._last_result = None
        self._last_separation_result = None
        self.result_panel = QFrame()
        self.result_panel.setObjectName("successResultPanel")
        self.result_panel.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.result_panel.setMinimumWidth(0)
        self.result_panel.setSizePolicy(
            QSizePolicy.Policy.Expanding,
            QSizePolicy.Policy.Preferred,
        )
        result_layout = QVBoxLayout(self.result_panel)
        result_layout.setContentsMargins(10, 8, 10, 8)
        result_layout.setSpacing(6)

        self.result_title_label = QLabel()
        self.result_title_label.setObjectName("successResultTitle")
        self.result_title_label.setWordWrap(True)
        self.result_title_label.setMinimumWidth(0)
        self.result_title_label.setStyleSheet(
            f"font-size: 13px; font-weight: 700; color: {TEXT_PRIMARY}; padding: 1px 0;"
        )
        result_layout.addWidget(self.result_title_label)

        self.result_info_label = QLabel()
        self.result_info_label.setObjectName("successResultInfo")
        self.result_info_label.setWordWrap(True)
        self.result_info_label.setMinimumWidth(0)
        self.result_info_label.setSizePolicy(
            QSizePolicy.Policy.Ignored,
            QSizePolicy.Policy.Preferred,
        )
        self.result_info_label.setStyleSheet(
            f"background: {BG_INPUT}; border: 1px solid {BORDER_SUBTLE}; "
            f"border-left: 2px solid {ACCENT}; border-radius: {RADIUS_PANEL}px; "
            f"color: {TEXT_SECONDARY}; padding: 7px 10px; font-size: 11px;"
        )
        result_layout.addWidget(self.result_info_label)

        self.audio_mixer = None
        self.muscriptor_result_widget = None
        self._last_detected_bpm = None
        self._audio_mixer_tracks = None
        self.audio_mixer_error_label = None
        self.audio_timeline_container = QWidget(self.result_panel)
        self.audio_timeline_container.setObjectName("audioTimelineContainer")
        self.audio_timeline_container.setAttribute(
            Qt.WidgetAttribute.WA_StyledBackground,
            True,
        )
        self.audio_timeline_container.setMinimumWidth(0)
        self.audio_timeline_container.setSizePolicy(
            QSizePolicy.Policy.Expanding,
            QSizePolicy.Policy.Preferred,
        )
        self.audio_timeline_container.setStyleSheet(f"""
            QWidget#audioTimelineContainer {{
                background: {BG_CANVAS};
                border: none;
                border-radius: {RADIUS_PANEL}px;
            }}
        """)
        self.audio_timeline_layout = QVBoxLayout(self.audio_timeline_container)
        self.audio_timeline_layout.setContentsMargins(0, 0, 0, 0)
        self.audio_timeline_layout.setSpacing(6)
        self.audio_timeline_container.hide()
        result_layout.addWidget(self.audio_timeline_container)

        self.result_actions_layout = FlowLayout(
            horizontal_spacing=8,
            vertical_spacing=6,
        )
        result_layout.addLayout(self.result_actions_layout)
        self.result_panel.setStyleSheet(
            f"QFrame#successResultPanel {{ background: {BG_CANVAS}; "
            f"border: 1px solid {BORDER_SUBTLE}; border-radius: {RADIUS_PANEL}px; }}"
        )
        # The result panel owns animated waveforms and the 60 FPS MIDI playhead.
        # A QGraphicsEffect on this ancestor forces Qt to rasterize the complete
        # (often several-thousand-pixel-high) subtree whenever any child repaints.
        # Keep the native border surface here so child dirty regions remain local.
        self.result_panel.hide()

        # 添加组件
        main_layout.addWidget(self.dropzone)
        self.chord_convert_button = QPushButton(t("chord_conversion.action"))
        self.chord_convert_button.setObjectName("convertChordMidi")
        self.chord_convert_button.setCursor(Qt.CursorShape.PointingHandCursor)
        set_button_variant(self.chord_convert_button, "accent-subtle")
        self.chord_convert_button.clicked.connect(self._convert_chord_midi)
        main_layout.addWidget(self.chord_convert_button, alignment=Qt.AlignmentFlag.AlignLeft)
        self.workspace_tabs.currentChanged.connect(self._pause_inactive_chord_pages)
        main_layout.addWidget(self.track_panel)
        main_layout.addWidget(self.output_group)
        main_layout.addStretch(1)
        result_page_layout.addWidget(self.result_panel)
        result_page_layout.addStretch(1)
        # Keep cancellation reachable on both pages without duplicating workers
        # or recreating the persistent MIDI editor when the user switches tabs.
        self.action_bar = QFrame()
        self.action_bar.setObjectName("actionFooterBar")
        self.action_bar.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.action_bar.setStyleSheet(
            f"QFrame#actionFooterBar {{ background: {BG_INPUT}; "
            f"border-top: 1px solid {BORDER_SUBTLE}; }}"
        )
        self.action_bar.setLayout(self.action_layout)
        shell_layout.addWidget(self.action_bar)

    def _chord_pages(self):
        for index in range(2, self.workspace_tabs.count()):
            page = self.workspace_tabs.widget(index)
            if isinstance(page, ChordMidiPage):
                yield page

    def _pause_inactive_chord_pages(self, index):
        if index >= 2:
            if self.audio_mixer:
                self.audio_mixer.pause()
            if self.muscriptor_result_widget:
                self.muscriptor_result_widget.pause()
                self.muscriptor_result_widget.chord_auditioner.stop()
        for page in self._chord_pages():
            if page.editor and page is not self.workspace_tabs.currentWidget():
                page.editor.pause()
                page.editor.chord_auditioner.stop()

    def _convert_chord_midi(self):
        from src.utils.audio_utils import get_supported_formats

        source = self.current_file
        if not source:
            formats = " ".join(f"*{suffix}" for suffix in get_supported_formats())
            source, _ = QFileDialog.getOpenFileName(
                self, t("dialogs.openFile.title"), "", f"{t('dialogs.openFile.filter')} ({formats})"
            )
        if not source:
            return
        source = Path(source).resolve()
        suggested = Path(self.output_dir_edit.text()) / f"{source.stem}-chords.mid"
        target, _ = QFileDialog.getSaveFileName(
            self, t("chord_conversion.action"), str(suggested), "MIDI (*.mid *.midi)"
        )
        if not target:
            return
        destination = Path(target).resolve()
        if destination.suffix.lower() not in (".mid", ".midi"):
            destination = destination.with_name(destination.name + ".mid")
        protected = {source, *(page.destination for page in self._chord_pages())}
        result = self._last_result
        if result:
            paths = (result.midi_path, result.merged_midi_path, result.vocal_midi_path,
                     result.accompaniment_midi_path, *(result.stem_midi_paths or {}).values())
            protected.update(Path(path).resolve() for path in paths if path)
        if self.muscriptor_result_widget and self.muscriptor_result_widget.midi_path:
            protected.add(Path(self.muscriptor_result_widget.midi_path).resolve())
        if destination in protected:
            QMessageBox.warning(self, t("chord_conversion.action"), t("chord_conversion.in_use"))
            return
        page = ChordMidiPage(source, destination, self.config.gpu_device, self.workspace_tabs)
        page.close_requested.connect(lambda: self._close_chord_page(page))
        index = self.workspace_tabs.addTab(page, t("chord_conversion.tab", song=source.stem))
        self.workspace_tabs.setCurrentIndex(index)

    def _close_chord_page(self, page):
        page.shutdown()
        self.workspace_tabs.setCurrentIndex(1 if self.workspace_tabs.isTabEnabled(1) else 0)
        self.workspace_tabs.removeTab(self.workspace_tabs.indexOf(page))
        page.deleteLater()

    def _reveal_result_page(self) -> None:
        self.workspace_tabs.setTabEnabled(1, True)
        self.workspace_tabs.setCurrentIndex(1)
        self.result_scroll.verticalScrollBar().setValue(0)

    def _create_header(self) -> QWidget:
        """创建顶部标题区域"""
        header = QFrame()
        header.setObjectName("setupHeader")
        header.setStyleSheet(
            f"QFrame#setupHeader {{ background: transparent; "
            f"border-bottom: 1px solid {BORDER_SUBTLE}; }}"
        )
        layout = QHBoxLayout(header)
        layout.setContentsMargins(0, 0, 0, 8)
        layout.setSpacing(10)

        # 图标
        icon_label = QLabel()
        icon_path = get_icon_path("icon_48.png")
        if os.path.exists(icon_path):
            pixmap = QPixmap(icon_path)
            icon_label.setPixmap(
                pixmap.scaled(
                    28,
                    28,
                    Qt.AspectRatioMode.KeepAspectRatio,
                    Qt.TransformationMode.SmoothTransformation,
                )
            )
        icon_label.setFixedSize(30, 30)

        # 标题文字
        title_layout = QVBoxLayout()
        title_layout.setContentsMargins(0, 0, 0, 0)
        title_layout.setSpacing(1)

        self.title_label = QLabel(t("app.name"))
        self.title_label.setFont(get_ui_font(12, bold=True))
        self.title_label.setStyleSheet(f"color: {TEXT_PRIMARY};")

        self.subtitle_label = QLabel(t("app.subtitle"))
        self.subtitle_label.setFont(get_ui_font(8))
        self.subtitle_label.setWordWrap(True)
        self.subtitle_label.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.subtitle_label.setStyleSheet(f"color: {TEXT_MUTED};")

        title_layout.addWidget(self.title_label)
        title_layout.addWidget(self.subtitle_label)

        layout.addWidget(icon_label)
        layout.addLayout(title_layout, 1)

        return header

    def _add_shadow(self, widget: QWidget):
        """保留接口兼容；建筑式暗色表面不使用模糊阴影。"""
        _ = widget

    def _create_output_settings(self) -> QGroupBox:
        """创建输出设置组"""
        group = QGroupBox(t("main.output.title"))
        group.setStyleSheet(build_groupbox_stylesheet() + build_input_stylesheet())
        layout = QVBoxLayout(group)
        layout.setContentsMargins(12, 14, 12, 10)
        layout.setSpacing(8)

        # 输出目录。QFormLayout 会在宽度不足时把标签放到输入框上方。
        dir_layout = QFormLayout()
        dir_layout.setContentsMargins(0, 0, 0, 0)
        dir_layout.setSpacing(8)
        dir_layout.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapLongRows)
        dir_layout.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
        self.output_dir_label = QLabel(t("main.output.directory") + ":")
        self.output_dir_label.setStyleSheet(f"font-weight: normal; color: {TEXT_SECONDARY};")
        self.output_dir_edit = QLineEdit()
        self.output_dir_edit.setMinimumWidth(0)
        self.output_dir_edit.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.output_dir_edit.setText(str(get_app_dir() / "MidiOutput"))
        self.browse_dir_btn = QPushButton(t("main.output.browse"))
        self.browse_dir_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        set_button_variant(self.browse_dir_btn, "secondary")
        self.browse_dir_btn.clicked.connect(self._browse_output_dir)

        dir_field = QWidget()
        dir_field_layout = QHBoxLayout(dir_field)
        dir_field_layout.setContentsMargins(0, 0, 0, 0)
        dir_field_layout.setSpacing(6)
        dir_field_layout.addWidget(self.output_dir_edit, 1)
        dir_field_layout.addWidget(self.browse_dir_btn)
        dir_layout.addRow(self.output_dir_label, dir_field)

        # 选项在窄窗口下自动换行。
        options_layout = FlowLayout(horizontal_spacing=16, vertical_spacing=6)

        self.tracks_check = QCheckBox(t("main.output.options.saveTracks"))
        self.tracks_check.setChecked(True)
        self.tracks_check.setStyleSheet(f"font-size: 11px; color: {TEXT_SECONDARY}; spacing: 6px;")

        options_layout.addWidget(self.tracks_check)

        layout.addLayout(dir_layout)
        layout.addLayout(options_layout)

        return group

    def _create_action_buttons(self) -> QHBoxLayout:
        """创建操作按钮布局"""
        layout = QHBoxLayout()
        layout.setContentsMargins(12, 8, 12, 8)
        layout.setSpacing(10)

        self.start_btn = QPushButton("▶  " + t("toolbar.start"))
        self.start_btn.setMinimumHeight(32)
        self.start_btn.setSizePolicy(QSizePolicy.Policy.Minimum, QSizePolicy.Policy.Fixed)
        self.start_btn.setFont(get_ui_font(10, bold=True))
        self.start_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        set_button_variant(self.start_btn, "primary")
        self.start_btn.setStyleSheet("QPushButton { padding: 0 12px; }")

        self.stop_btn = QPushButton("■  " + t("toolbar.stop"))
        self.stop_btn.setMinimumHeight(32)
        self.stop_btn.setSizePolicy(QSizePolicy.Policy.Minimum, QSizePolicy.Policy.Fixed)
        self.stop_btn.setFont(get_ui_font(9, bold=True))
        self.stop_btn.setEnabled(False)
        self.stop_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        set_button_variant(self.stop_btn, "danger")
        self.stop_btn.setStyleSheet("QPushButton { padding: 0 10px; }")

        layout.addStretch()
        layout.addWidget(self.start_btn)
        layout.addWidget(self.stop_btn)
        layout.addStretch()

        return layout

    def _apply_modern_style(self):
        """应用现代化样式 - Midnight Studio Console 统一专业音频工作站风格"""
        application = QApplication.instance()
        if application is None:
            raise RuntimeError("A QApplication is required before styling the main window")
        apply_dark_application_theme(application)
        self.setStyleSheet(f"""
            QMainWindow {{
                background: {BG_CANVAS};
            }}
            QMainWindow QLabel,
            QMainWindow QCheckBox {{
                color: {TEXT_SECONDARY};
            }}
            QScrollArea#mainContentScroll,
            QWidget#mainContentViewport,
            QWidget#mainContent {{
                background: {BG_CANVAS};
            }}
            QScrollArea#mainContentScroll QScrollBar:vertical {{
                background: {BG_INPUT};
                width: 10px;
                margin: 0;
            }}
            QScrollArea#mainContentScroll QScrollBar::handle:vertical {{
                background: {BORDER_DEFAULT};
                min-height: 28px;
                border-radius: {RADIUS_THUMB}px;
                margin: 1px;
            }}
            QScrollArea#mainContentScroll QScrollBar::handle:vertical:hover {{
                background: {BORDER_STRONG};
            }}
            QScrollArea#mainContentScroll QScrollBar::add-line:vertical,
            QScrollArea#mainContentScroll QScrollBar::sub-line:vertical {{
                height: 0;
                background: transparent;
            }}
            QScrollArea#mainContentScroll QScrollBar::add-page:vertical,
            QScrollArea#mainContentScroll QScrollBar::sub-page:vertical {{
                background: transparent;
            }}
            QTabWidget#workspacePages::pane {{
                border: none;
                background: {BG_CANVAS};
            }}
            QTabWidget#workspacePages::tab-bar {{
                left: 0px;
            }}
            QTabWidget#workspacePages QTabBar {{
                background: {BG_INPUT};
                border-bottom: 1px solid {BORDER_SUBTLE};
            }}
            QTabWidget#workspacePages QTabBar::tab {{
                background: {BG_INPUT};
                color: {TEXT_MUTED};
                border: none;
                border-right: 1px solid {BORDER_SUBTLE};
                border-bottom: 2px solid transparent;
                border-radius: {RADIUS_PANEL}px;
                padding: 7px 18px;
                min-height: 18px;
                font-size: 11px;
                font-weight: 600;
            }}
            QTabWidget#workspacePages QTabBar::tab:hover:!selected:!disabled {{
                background: {BG_SURFACE};
                color: {TEXT_PRIMARY};
            }}
            QTabWidget#workspacePages QTabBar::tab:selected {{
                background: {BG_CANVAS};
                color: {TEXT_PRIMARY};
                border-bottom: 2px solid {ACCENT};
            }}
            QTabWidget#workspacePages QTabBar::tab:disabled {{
                color: {TEXT_DISABLED};
            }}
            QMenuBar {{
                background: {BG_INPUT};
                border-bottom: 1px solid {BORDER_SUBTLE};
                padding: 1px 4px;
                color: {TEXT_SECONDARY};
                font-size: 11px;
            }}
            QMenuBar::item {{
                padding: 5px 10px;
                border-radius: {RADIUS_PANEL}px;
                color: {TEXT_SECONDARY};
            }}
            QMenuBar::item:selected {{
                background: {BG_RAISED};
                color: {TEXT_PRIMARY};
            }}
            QMenu {{
                background: {BG_SURFACE};
                border: 1px solid {BORDER_DEFAULT};
                border-radius: {RADIUS_PANEL}px;
                padding: 3px;
                color: {TEXT_PRIMARY};
            }}
            QMenu::item {{
                padding: 6px 22px;
                border-radius: {RADIUS_CONTROL}px;
                color: {TEXT_PRIMARY};
            }}
            QMenu::item:selected {{
                background: {BG_HOVER};
                color: #ffffff;
            }}
            QMenu::separator {{
                height: 1px;
                background: {BORDER_SUBTLE};
                margin: 3px 6px;
            }}
            QToolBar {{
                background: {BG_INPUT};
                border: none;
                border-bottom: 1px solid {BORDER_SUBTLE};
                spacing: 8px;
                padding: 3px 10px;
            }}
            QToolBar QLabel {{
                color: {TEXT_SECONDARY};
                background: transparent;
            }}
            QStatusBar {{
                background: {BG_WELL};
                border-top: 1px solid {BORDER_SUBTLE};
                color: {TEXT_SECONDARY};
                font-size: 11px;
            }}
            QStatusBar QWidget,
            QStatusBar QLabel {{
                background: transparent;
                color: {TEXT_SECONDARY};
            }}
            QStatusBar::item {{
                border: none;
            }}
            {build_input_stylesheet()}
        """)

    def _setup_menu(self):
        """设置菜单栏"""
        menubar = self.menuBar()

        # 文件菜单
        self.file_menu = menubar.addMenu(t("menu.file"))

        self.open_action = QAction(t("menu.open"), self)
        self.open_action.setShortcut("Ctrl+O")
        self.open_action.triggered.connect(self._open_file)
        self.file_menu.addAction(self.open_action)

        self.save_action = QAction(t("menu.save"), self)
        self.save_action.setShortcut("Ctrl+S")
        self.save_action.setEnabled(False)
        self.file_menu.addAction(self.save_action)

        self.file_menu.addSeparator()

        self.exit_action = QAction(t("menu.exit"), self)
        self.exit_action.setShortcut("Ctrl+Q")
        self.exit_action.triggered.connect(self.close)
        self.file_menu.addAction(self.exit_action)

        # 编辑菜单
        self.edit_menu = menubar.addMenu(t("menu.edit"))

        self.settings_action = QAction(t("menu.settings"), self)
        self.settings_action.triggered.connect(self._open_settings)
        self.edit_menu.addAction(self.settings_action)

        # 视图菜单
        self.view_menu = menubar.addMenu(t("menu.view"))

        # 语言子菜单
        self.lang_menu = QMenu(t("settings.general.language"), self)
        self.view_menu.addMenu(self.lang_menu)

        for code, name in get_translator().AVAILABLE_LANGUAGES.items():
            action = QAction(name, self)
            action.setData(code)
            action.triggered.connect(lambda checked, c=code: self._change_language(c))
            self.lang_menu.addAction(action)

        # 帮助菜单
        self.help_menu = menubar.addMenu(t("menu.help"))

        self.about_action = QAction(t("menu.about"), self)
        self.about_action.triggered.connect(self._show_about)
        self.help_menu.addAction(self.about_action)

    def _setup_toolbar(self):
        """设置工具栏"""
        toolbar = QToolBar()
        toolbar.setMovable(False)
        toolbar.setIconSize(QSize(18, 18))
        self.addToolBar(toolbar)

        self.brand_badge_label = QLabel(f"MUSIC TO MIDI  ·  v{__version__}")
        self.brand_badge_label.setStyleSheet(
            f"color: {TEXT_MUTED}; font-size: 10px; font-weight: 600; "
            f"letter-spacing: 0.5px; padding-left: 4px;"
        )
        toolbar.addWidget(self.brand_badge_label)

        # 语言选择器放在右侧
        spacer = QWidget()
        spacer.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        toolbar.addWidget(spacer)

        self.lang_combo = NoWheelComboBox()
        self.lang_combo.setMinimumWidth(84)
        for code, name in get_translator().AVAILABLE_LANGUAGES.items():
            self.lang_combo.addItem(name, code)

        # 设置当前语言
        current_lang = get_translator().get_language()
        index = self.lang_combo.findData(current_lang)
        if index >= 0:
            self.lang_combo.setCurrentIndex(index)

        self.lang_combo.currentIndexChanged.connect(self._on_language_changed)
        toolbar.addWidget(self.lang_combo)

    def _setup_statusbar(self):
        """设置状态栏"""
        self.statusbar = QStatusBar()
        self.setStatusBar(self.statusbar)

        # 三段信息共享状态栏宽度。每段保留完整 tooltip，显示文本按宽度省略。
        status_container = QWidget()
        status_container.setObjectName("statusInfoContainer")
        status_layout = QHBoxLayout(status_container)
        status_layout.setContentsMargins(6, 0, 6, 0)
        status_layout.setSpacing(10)

        self.status_label = ElidingLabel(t("status.ready"))
        self.device_label = ElidingLabel("...")
        self.memory_label = ElidingLabel()
        status_label_style = STATUS_LABEL_STYLE
        for label in (self.status_label, self.device_label, self.memory_label):
            label.setStyleSheet(status_label_style)

        status_layout.addWidget(self.status_label, 3)
        status_layout.addWidget(self.device_label, 2)
        status_layout.addWidget(self.memory_label, 1)
        self.statusbar.addWidget(status_container, 1)

        # 在后台线程中检测 GPU，避免同步 import torch 阻塞 UI 初始化
        self._start_gpu_detection()

    def _start_gpu_detection(self):
        """启动后台 GPU 检测线程"""

        class _GpuDetector(QThread):
            detected = pyqtSignal(str, object)  # (device_label, memory_info)
            failed = pyqtSignal(str)

            def run(self):
                try:
                    from src.utils.gpu_utils import (
                        get_accelerator_label,
                        get_memory_info,
                        is_gpu_available,
                    )

                    device_text = get_accelerator_label() if is_gpu_available() else "CPU"
                    mem_info = get_memory_info()
                    if mem_info:
                        used, total = mem_info
                        memory_info = (used, total)
                    else:
                        memory_info = None
                    self.detected.emit(device_text, memory_info)
                except Exception as exc:
                    logger.exception("设备检测失败")
                    self.failed.emit(str(exc))

        self._gpu_detector = _GpuDetector()
        self._gpu_detector.detected.connect(self._on_gpu_detected)
        self._gpu_detector.failed.connect(self._on_gpu_detection_failed)
        detector = self._gpu_detector
        detector.finished.connect(lambda: self._on_gpu_detection_finished(detector))
        self._gpu_detector.start()

    def _on_gpu_detection_failed(self, error_message: str) -> None:
        """Expose failed detection without reporting a successful CPU result."""
        self._raw_device_label = "DEVICE_DETECTION_FAILED"
        self._last_memory_info = None
        self.device_label.setText(self._format_device_label(self._raw_device_label))
        self.device_label.setToolTip(error_message)
        self._render_memory_label()

    def _on_gpu_detection_finished(self, detector: QThread) -> None:
        """Keep the detector alive until its native thread has finished."""
        if getattr(self, "_gpu_detector", None) is detector:
            self._gpu_detector = None
        detector.deleteLater()
        if getattr(self, "_close_pending", False):
            self.close()

    def _format_device_label(self, dev: str) -> str:
        if dev == "DEVICE_DETECTION_FAILED":
            return t("status.device_detection_failed")
        return t("status.cpu") if dev == "CPU" else dev

    def _render_memory_label(self):
        if self._last_memory_info:
            used, total = self._last_memory_info
            self.memory_label.setText(f"{t('status.video_memory')}: {used:.1f}/{total:.1f}GB")
        else:
            self.memory_label.setText("")

    def _on_gpu_detected(self, dev: str, mem_info):
        """处理 GPU 检测结果"""
        self._raw_device_label = dev
        self._last_memory_info = mem_info
        self.device_label.setText(self._format_device_label(dev))
        self._render_memory_label()

    def _connect_signals(self):
        """连接信号与槽"""
        self.dropzone.file_selected.connect(self._on_file_selected)
        self.start_btn.clicked.connect(self._start_processing)
        self.stop_btn.clicked.connect(self._stop_processing)
        self.track_panel.mode_changed.connect(self.progress_widget.set_mode)
        self.track_panel.mode_changed.connect(self._update_output_option_visibility)
        self.track_panel.mode_changed.connect(self._update_start_button_label)
        self._update_output_option_visibility(self.track_panel.get_processing_mode())
        self._update_start_button_label(self.track_panel.get_processing_mode())

    def _update_start_button_label(self, mode: str):
        """Split modes only separate WAVs; direct modes convert to MIDI.

        The button text mirrors the Space and Colab action labels so every
        platform presents the same workflow wording.
        """
        if mode in {
            ProcessingMode.VOCAL_SPLIT.value,
            ProcessingMode.SIX_STEM_SPLIT.value,
        }:
            self.start_btn.setText("▶  " + t("toolbar.start_separation"))
        else:
            self.start_btn.setText("▶  " + t("toolbar.start_convert"))

    def _update_output_option_visibility(self, mode: str):
        """Separated WAV files are mandatory inputs for manual per-track AMT."""
        if mode in {
            ProcessingMode.VOCAL_SPLIT.value,
            ProcessingMode.SIX_STEM_SPLIT.value,
        }:
            self.tracks_check.setChecked(True)
        self.tracks_check.setVisible(False)

    @staticmethod
    def _clear_widget_layout(layout: QLayout) -> None:
        """Remove and schedule deletion for every widget owned by a result layout."""
        while layout.count():
            item = layout.takeAt(0)
            widget = item.widget() if item is not None else None
            if widget is not None:
                widget.hide()
                widget.deleteLater()

    def _clear_audio_mixer(self) -> None:
        """Stop playback, release media handles, and hide the inline timeline."""
        self.audio_timeline_container.hide()

        if self.audio_mixer is not None:
            mixer = self.audio_mixer
            self.audio_mixer = None
            mixer.shutdown()
            self.audio_timeline_layout.removeWidget(mixer)
            mixer.hide()
            mixer.deleteLater()

        self._clear_midi_workbench()

        if self.audio_mixer_error_label is not None:
            error_label = self.audio_mixer_error_label
            self.audio_mixer_error_label = None
            self.audio_timeline_layout.removeWidget(error_label)
            error_label.hide()
            error_label.deleteLater()

        self._audio_mixer_tracks = None

    def _clear_midi_workbench(self) -> None:
        """Release only the streamed MIDI result surface, preserving a mixer."""
        if self.muscriptor_result_widget is None:
            return
        workbench = self.muscriptor_result_widget
        self.muscriptor_result_widget = None
        workbench.shutdown()
        self.audio_timeline_layout.removeWidget(workbench)
        workbench.hide()
        workbench.deleteLater()

    def _set_audio_tracks(self, tracks, *, show_timeline: bool = True) -> None:
        """Replace the inline mixer with a fresh owner for the provided tracks."""
        normalized_tracks = dict(tracks or {})
        self._clear_audio_mixer()
        if not normalized_tracks:
            return

        self._audio_mixer_tracks = normalized_tracks
        try:
            mixer = AudioTrackMixerWidget(normalized_tracks)
        except (OSError, RuntimeError, ValueError) as exc:
            logger.error("无法创建音轨播放器: %s", exc)
            error_label = QLabel(t("dialogs.complete.audio_tracks.unavailable", error=exc))
            error_label.setObjectName("audioMixerUnavailableLabel")
            error_label.setWordWrap(True)
            error_label.setMinimumWidth(0)
            error_label.setStyleSheet(
                f"background: {DANGER_SUBTLE_BG}; border: 1px solid {DANGER_BORDER}; "
                f"border-radius: {RADIUS_CONTROL}px; color: {DANGER_TEXT}; padding: 8px 10px;"
            )
            self.audio_mixer_error_label = error_label
            self.audio_timeline_layout.addWidget(error_label)
        else:
            self.audio_mixer = mixer
            mixer.midi_conversion_requested.connect(self._start_track_midi_conversion)
            mixer.midi_open_requested.connect(self._open_output_folder)
            mixer.playing_changed.connect(self._on_audio_mixer_playing_changed)
            self.audio_timeline_layout.addWidget(mixer)

        if show_timeline:
            self.audio_timeline_container.show()

    def _playback_tracks_for_result(self, result: ProcessingResult) -> dict:
        """Direct conversion results never own the separated-track timeline."""
        if result.separated_audio:
            raise ValueError(
                "ProcessingResult contains separated audio; split workflows must "
                "render a verified SeparationResult instead"
            )
        return {}

    def _clear_completed_result(self) -> None:
        """Hide stale success output before another input or processing run."""
        self.workspace_tabs.setCurrentIndex(0)
        self.workspace_tabs.setTabEnabled(1, False)
        self._last_result = None
        self._last_separation_result = None
        self._manual_midi_context = None
        self.result_panel.hide()
        self.result_title_label.clear()
        self.result_info_label.clear()
        self._clear_widget_layout(self.result_actions_layout)
        if hasattr(self, "save_action"):
            self.save_action.setEnabled(False)
        self._clear_audio_mixer()

    def _transcribe_another(self) -> None:
        """Clear the MuScriptor result and return focus to the upload surface."""
        if self.worker is not None and self.worker.isRunning():
            logger.warning("Cannot clear the active MIDI workbench while processing is running")
            return
        self._clear_completed_result()
        self.current_file = None
        self.dropzone.clear_selection()
        self.start_btn.setEnabled(False)
        self.status_label.setText(t("status.ready"))
        self.content_scroll.verticalScrollBar().setValue(0)

    def _show_muscriptor_streaming(
        self,
        audio_path: str,
        selected_instruments: list[str],
        *,
        backend_label: str = "MuScriptor-large",
        muscriptor_groups: bool = True,
        preserve_mixer: bool = False,
        source_track_name: str | None = None,
    ) -> None:
        """Reveal the shared real-time piano roll before inference begins."""
        if preserve_mixer:
            self._clear_midi_workbench()
        else:
            self._clear_audio_mixer()
        workbench = MuscriptorResultWidget(
            audio_path,
            selected_instruments,
            self.audio_timeline_container,
            backend_label=backend_label,
            muscriptor_groups=muscriptor_groups,
            source_track_name=source_track_name,
            gpu_device=self.config.gpu_device,
        )
        workbench.playing_changed.connect(self._on_midi_workbench_playing_changed)
        workbench.transcribe_another_requested.connect(
            self._clear_midi_workbench if preserve_mixer else self._transcribe_another
        )
        self.muscriptor_result_widget = workbench
        if self._last_detected_bpm:
            workbench.set_detected_bpm(self._last_detected_bpm)
        self.audio_timeline_layout.addWidget(workbench)
        if not preserve_mixer:
            self.result_title_label.setText(f"●  {backend_label}")
            self.result_info_label.hide()
            self._clear_widget_layout(self.result_actions_layout)
        self.audio_timeline_container.show()
        self.result_panel.show()
        self._reveal_result_page()

    def _on_audio_mixer_playing_changed(self, playing: bool) -> None:
        """Keep the WAV mixer and linked MIDI detail from playing simultaneously."""
        if playing and self.muscriptor_result_widget is not None:
            self.muscriptor_result_widget.pause()

    def _on_midi_workbench_playing_changed(self, playing: bool) -> None:
        """Pause the WAV master view whenever its linked MIDI detail starts."""
        if playing and self.audio_mixer is not None:
            self.audio_mixer.pause()

    def _on_muscriptor_event(self, payload: object) -> None:
        workbench = self.muscriptor_result_widget
        if workbench is not None and not self._stopping:
            try:
                workbench.add_stream_event(payload)
            except (KeyError, TypeError, ValueError) as exc:
                logger.exception("Unable to display transcription event")
                workbench.mark_failed(str(exc), preview_only=True)

    def _show_muscriptor_result(
        self,
        result: ProcessingResult,
        *,
        reveal: bool,
    ) -> None:
        """Finalize the official-style workbench without replacing it."""
        if not result.tracks or not result.tracks[0].audio_path:
            raise RuntimeError("Transcription result does not identify its source audio")
        workbench = self.muscriptor_result_widget
        if workbench is None:
            self._show_muscriptor_streaming(
                result.tracks[0].audio_path,
                result.selected_instruments,
                backend_label=(result.transcription_backend or "MIDI"),
                muscriptor_groups=(
                    result.transcription_backend == MultiInstrumentModel.MUSCRIPTOR.value
                ),
            )
            workbench = self.muscriptor_result_widget
        if workbench is None:
            raise RuntimeError("Transcription result workbench could not be created")

        self._last_result = result
        self._last_separation_result = None
        self.result_title_label.setText(f"✓  {workbench.backend_label}")
        if not workbench.property("summaryTempoConnected"):
            workbench.tempo_changed.connect(self._refresh_result_editor_summary)
            workbench.setProperty("summaryTempoConnected", True)
        self._refresh_result_editor_summary()
        self.result_info_label.show()
        self._clear_widget_layout(self.result_actions_layout)
        self.audio_timeline_container.show()
        self.result_panel.show()
        self.save_action.setEnabled(True)
        if result.beat_info is not None:
            workbench.set_bpm_context(
                (
                    result.beat_info.source_bpm
                    if result.beat_info.source_bpm is not None
                    else result.beat_info.bpm
                ),
                result.beat_info.bpm,
            )
        workbench.update_translations()
        if workbench.midi_path != str(Path(result.midi_path).resolve()):
            workbench.finalize_result(result)
        if reveal:
            self._reveal_result_page()

    def _refresh_result_editor_summary(self) -> None:
        """Show the current project tempo, never a stale conversion-time value."""
        workbench = self.muscriptor_result_widget
        result = self._last_result
        if workbench is None or result is None:
            return
        tempo = (
            f"{t('muscriptor_result.project_bpm')}: {workbench.bpm_spin.value():.1f}"
            if workbench._detected_bpm is not None
            else t("muscriptor_result.tempo_unset")
        )
        self.result_info_label.setText(
            f"<b>{t('dialogs.complete.midi_file')}:</b> {escape(result.midi_path)}<br>"
            f"<b>{t('dialogs.complete.note_count')}:</b> {result.total_notes} &nbsp; · &nbsp; "
            f"{escape(tempo)} &nbsp; · &nbsp; "
            f"{t('dialogs.complete.processing_time')}: "
            f"{result.processing_time:.1f}{t('dialogs.complete.seconds_suffix')}"
            + (
                f"<p>{escape(t('main.tempo_evidence_notice'))}</p>"
                if result.beat_info and result.beat_info.fixed_tempo_reliable is False
                else ""
            )
        )

    @staticmethod
    def _result_button_style(*, primary: bool = False) -> str:
        _ = primary
        return ""

    def _add_result_button(
        self,
        text: str,
        object_name: str,
        callback,
        *,
        primary: bool = False,
    ) -> None:
        button = QPushButton(text)
        button.setObjectName(object_name)
        button.setCursor(Qt.CursorShape.PointingHandCursor)
        set_button_variant(button, "primary" if primary else "secondary")
        button.clicked.connect(callback)
        self.result_actions_layout.addWidget(button)

    def _show_success_result(
        self,
        result: ProcessingResult,
        *,
        reveal: bool = True,
        show_timeline: bool = True,
        replace_timeline: bool = True,
    ) -> None:
        """Render the completed-output summary and replace the persistent timeline."""
        if self.muscriptor_result_widget is not None and not result.separated_audio:
            self._show_muscriptor_result(result, reveal=reveal)
            return
        self._last_result = result
        self._last_separation_result = None
        is_six_stem = bool(result.stem_midi_paths)
        is_vocal_split = bool(result.vocal_midi_path and result.accompaniment_midi_path)
        has_vocal_merged = bool(
            is_vocal_split
            and result.merged_midi_path
            and result.merged_midi_path != result.accompaniment_midi_path
        )

        def _format_named_paths(paths) -> str:
            return "<br>".join(
                f"&nbsp;&nbsp;&bull; {escape(str(name))}: " f"{escape(Path(path).name)}"
                for name, path in sorted((paths or {}).items())
                if path
            )

        if is_vocal_split:
            merged_line = ""
            if has_vocal_merged:
                merged_line = (
                    f"<b>{t('dialogs.complete.merged_midi')}:</b> "
                    f"{escape(str(result.merged_midi_path))}<br>"
                )
            separated_audio_lines = _format_named_paths(result.separated_audio)
            info_text = f"""
            <p style="color: #c0cee3; line-height: 1.55; margin: 0;">
            <b>{t('dialogs.complete.accompaniment_midi')}:</b> {escape(str(result.accompaniment_midi_path))}<br>
            <b>{t('dialogs.complete.vocal_midi')}:</b> {escape(str(result.vocal_midi_path))}<br>
            {merged_line}
            <b>{t('dialogs.complete.separated_audio')}:</b><br>{separated_audio_lines}<br>
            <b>{t('dialogs.complete.processing_time')}:</b> {result.processing_time:.1f}{t('dialogs.complete.seconds_suffix')}
            </p>
            """
        elif is_six_stem:
            stem_midi_lines = _format_named_paths(result.stem_midi_paths)
            stem_audio_lines = _format_named_paths(result.separated_audio)
            info_text = f"""
            <p style="color: #c0cee3; line-height: 1.55; margin: 0;">
            <b>{t('dialogs.complete.merged_midi')}:</b> {escape(str(result.midi_path))}<br>
            <b>{t('dialogs.complete.stem_midi_count')}:</b> {len(result.stem_midi_paths)}<br>
            <b>{t('dialogs.complete.stem_audio_count')}:</b> {len(result.separated_audio or {})}<br>
            <b>{t('dialogs.complete.stem_audio_files')}:</b><br>{stem_audio_lines}<br>
            <b>{t('dialogs.complete.stem_midis')}:</b><br>{stem_midi_lines}<br>
            <b>{t('dialogs.complete.processing_time')}:</b> {result.processing_time:.1f}{t('dialogs.complete.seconds_suffix')}
            </p>
            """
        else:
            if result.beat_info:
                bpm_text = result.beat_info.bpm_display
                if result.beat_info.is_variable_tempo:
                    bpm_text += f" ({t('dialogs.complete.bpm_variable')})"
            else:
                bpm_text = "N/A"
            info_text = f"""
            <p style="color: #c0cee3; line-height: 1.55; margin: 0;">
            <b>{t('dialogs.complete.midi_file')}:</b> {escape(str(result.midi_path))}<br>
            <b>{t('dialogs.complete.track_count')}:</b> {len(result.tracks)}<br>
            <b>{t('dialogs.complete.note_count')}:</b> {result.total_notes}<br>
            <b>{t('dialogs.complete.bpm')}:</b> {escape(str(bpm_text))}<br>
            <b>{t('dialogs.complete.device')}:</b> {escape(self._format_device_label(self._raw_device_label))}<br>
            <b>{t('dialogs.complete.processing_time')}:</b> {result.processing_time:.1f}{t('dialogs.complete.seconds_suffix')}
            </p>
            """

        self.result_title_label.setText(
            "✓  " + t("dialogs.complete.audio_tracks.result_panel_title")
        )
        if result.beat_info and result.beat_info.fixed_tempo_reliable is False:
            info_text += f"<p>{escape(t('main.tempo_evidence_notice'))}</p>"
        self.result_info_label.setText(info_text)
        self._clear_widget_layout(self.result_actions_layout)
        self._add_result_button(
            t("dialogs.complete.openFolder"),
            "resultOpenFolderButton",
            lambda _checked=False, path=result.midi_path: self._open_output_folder(path),
        )

        if is_vocal_split:
            self._add_result_button(
                t("dialogs.complete.accompaniment_midi"),
                "resultOpenAccompanimentButton",
                lambda _checked=False, path=result.accompaniment_midi_path: self._open_midi_file(
                    path
                ),
            )
            self._add_result_button(
                t("dialogs.complete.vocal_midi"),
                "resultOpenVocalButton",
                lambda _checked=False, path=result.vocal_midi_path: self._open_midi_file(path),
            )
            if has_vocal_merged:
                self._add_result_button(
                    t("dialogs.complete.merged_midi"),
                    "resultOpenMergedButton",
                    lambda _checked=False, path=result.merged_midi_path: self._open_midi_file(path),
                    primary=True,
                )
        elif is_six_stem:
            self._add_result_button(
                t("dialogs.complete.openMergedFile"),
                "resultOpenMergedButton",
                lambda _checked=False, path=result.midi_path: self._open_midi_file(path),
                primary=True,
            )
        else:
            self._add_result_button(
                t("dialogs.complete.openFile"),
                "resultOpenMidiButton",
                lambda _checked=False, path=result.midi_path: self._open_midi_file(path),
                primary=True,
            )

        self.result_panel.show()
        self.save_action.setEnabled(True)
        if replace_timeline:
            self._set_audio_tracks(
                self._playback_tracks_for_result(result),
                show_timeline=show_timeline,
            )
        if reveal:
            self._reveal_result_page()

    def _show_separation_result(
        self,
        result: SeparationResult,
        *,
        reveal: bool = True,
        replace_timeline: bool = True,
    ) -> None:
        """Render real WAV outputs and let each row choose its own AMT model."""
        if result.mode == ProcessingMode.VOCAL_SPLIT.value:
            expected_names = ("vocals", "accompaniment")
            mode_key = "main.mode.vocal_split"
        elif result.mode == ProcessingMode.SIX_STEM_SPLIT.value:
            expected_names = tuple(STEM_KEYS)
            mode_key = "main.mode.six_stem_split"
        else:
            raise ValueError(f"Unsupported separation result mode: {result.mode!r}")

        actual_names = set(result.separated_audio)
        expected_set = set(expected_names)
        if actual_names != expected_set:
            missing = sorted(expected_set - actual_names)
            unexpected = sorted(actual_names - expected_set)
            raise ValueError(
                "Separation result track set does not match its mode: "
                f"missing={missing or 'none'}, unexpected={unexpected or 'none'}"
            )

        ordered_paths = [
            (name, Path(result.separated_audio[name]).resolve()) for name in expected_names
        ]
        for name, path in ordered_paths:
            if not path.is_file() or path.stat().st_size <= 0:
                raise FileNotFoundError(
                    "Separated audio does not exist or is empty: " f"track={name}, path={path}"
                )

        self._last_result = None
        self._last_separation_result = result
        track_lines = "<br>".join(
            f"&nbsp;&nbsp;&bull; {escape(str(name))}: {escape(path.name)}"
            for name, path in ordered_paths
        )
        info_text = f"""
        <p style="color: #c0cee3; line-height: 1.55; margin: 0;">
        <b>{t('dialogs.complete.audio_tracks.separation_mode')}:</b>
        {escape(t(mode_key))}<br>
        <b>{t('dialogs.complete.stem_audio_count')}:</b>
        {len(ordered_paths)}<br>
        <b>{t('dialogs.complete.separated_audio')}:</b><br>
        {track_lines}<br>
        <b>{t('dialogs.complete.processing_time')}:</b>
        {result.processing_time:.1f}{t('dialogs.complete.seconds_suffix')}<br>
        <span style="color: #4a9eff;">
        {escape(t('dialogs.complete.audio_tracks.separation_manual_hint'))}
        </span>
        </p>
        """
        self.result_title_label.setText(
            "✓  " + t("dialogs.complete.audio_tracks.separation_result_title")
        )
        self.result_info_label.setText(info_text)
        self._clear_widget_layout(self.result_actions_layout)
        self._add_result_button(
            t("dialogs.complete.openFolder"),
            "resultOpenFolderButton",
            lambda _checked=False, path=str(ordered_paths[0][1]): (self._open_output_folder(path)),
        )
        self.result_panel.show()
        self.save_action.setEnabled(False)
        if replace_timeline:
            self._set_audio_tracks(dict(ordered_paths))
        if reveal:
            self._reveal_result_page()

    def _on_file_selected(self, file_path: str):
        """处理文件选择"""
        if self.worker and self.worker.isRunning():
            logger.warning("处理仍在运行，忽略新的文件选择")
            return
        self._clear_completed_result()
        self.current_file = file_path
        self.start_btn.setEnabled(True)
        self.status_label.setText(f"{t('status.ready')} - {Path(file_path).name}")
        logger.info(f"已选择文件: {file_path}")
        if hasattr(self, "project_panel") and Path(file_path).is_file():
            self.project_panel.guard(lambda: self.project_panel.add_audio([file_path]))

    def _open_file(self):
        """打开文件对话框"""
        from src.utils.audio_utils import get_supported_formats

        formats = get_supported_formats()
        filter_str = f"{t('dialogs.openFile.filter')} (*{' *'.join(formats)})"

        file_paths, _ = QFileDialog.getOpenFileNames(
            self,
            t("dialogs.openFile.title"),
            "",
            filter_str,
        )

        if file_paths:
            self.project_panel.guard(lambda: self.project_panel.add_audio(file_paths))

    @staticmethod
    def _transcription_backend_label(config: Config) -> str:
        mode = config.processing_mode
        piano_labels = {
            ProcessingMode.PIANO_TRANSKUN.value: "TransKun V2",
            ProcessingMode.PIANO_TRANSKUN_V2_AUG.value: "TransKun V2 Aug",
            ProcessingMode.PIANO_ARIA_AMT.value: "Aria-AMT",
            ProcessingMode.PIANO_BYTEDANCE_PEDAL.value: "ByteDance Pedal",
        }
        if mode in piano_labels:
            return piano_labels[mode]
        backend = config.get_effective_multi_instrument_model()
        if backend == MultiInstrumentModel.MUSCRIPTOR.value:
            return f"MuScriptor-{config.muscriptor_model}"
        if backend == MultiInstrumentModel.MIROS.value:
            return "MIROS (MusicFM)"
        return midi_route_label(f"{MIDI_ROUTE_YOURMT3_PREFIX}{config.yourmt3_model}")

    def _browse_output_dir(self):
        """浏览输出目录"""
        dir_path = QFileDialog.getExistingDirectory(
            self,
            t("dialogs.selectDir.title"),
            self.output_dir_edit.text(),
        )

        if dir_path:
            self.output_dir_edit.setText(dir_path)

    def _sync_current_midi_controls_to_config(self) -> None:
        """Copy the chain and tempo controls that are selected at execution time."""
        processing_chain = self.track_panel.get_muscriptor_processing_chain()
        tempo_mode = self.track_panel.get_tempo_mode()
        custom_bpm = self.track_panel.get_custom_bpm()

        self.config.muscriptor_processing_chain = processing_chain
        self.config.tempo_mode = tempo_mode
        self.config.custom_bpm = custom_bpm
        # Keep the legacy alias synchronized explicitly. Otherwise a config that
        # previously used adaptive tempo can turn a later fixed-auto selection
        # back into adaptive mode during Config.validate().
        self.config.enable_tempo_map = tempo_mode == TempoMode.ADAPTIVE.value

    def _start_processing(self):
        """开始处理音频文件"""
        if not self.current_file:
            return

        if self.project_panel.handles_current():
            self.project_panel.guard(lambda: self.project_panel.start(
                [self.project_panel.current_song_id], capture=True))
            return

        # 检查旧 worker 是否仍在运行
        if self.worker and self.worker.isRunning():
            logger.warning("上一个工作线程仍在运行，忽略重复启动")
            return

        self._clear_completed_result()
        self._stopping = False
        self._last_detected_bpm = None

        # 从UI更新配置
        self.config.output_dir = self.output_dir_edit.text()
        selected_mode = self.track_panel.get_processing_mode()
        self.config.processing_mode = selected_mode
        self.config.save_separated_tracks = (
            True
            if selected_mode
            in {
                ProcessingMode.VOCAL_SPLIT.value,
                ProcessingMode.SIX_STEM_SPLIT.value,
            }
            else self.tracks_check.isChecked()
        )
        self.config.transcription_backend = self.track_panel.get_transcription_backend()
        self.config.multi_instrument_model = self.track_panel.get_multi_instrument_model()
        self.config.midi_track_mode = self.track_panel.get_midi_track_mode()
        self.config.yourmt3_model = self.track_panel.get_yourmt3_model()
        self.config.muscriptor_model = self.track_panel.get_muscriptor_model()
        self._sync_current_midi_controls_to_config()
        self.config.muscriptor_instruments = self.track_panel.get_muscriptor_instruments()
        self.config.vocal_split_merge_midi = self.track_panel.get_vocal_split_merge_midi()
        self.config.validate()

        # 创建以音乐名命名的子文件夹（如果已存在则添加数字后缀）
        music_name = Path(self.current_file).stem
        output_dir_with_music_name = os.path.join(self.config.output_dir, music_name)

        if os.path.exists(output_dir_with_music_name):
            counter = 2
            while True:
                new_dir = os.path.join(self.config.output_dir, f"{music_name}_{counter}")
                if not os.path.exists(new_dir):
                    output_dir_with_music_name = new_dir
                    logger.info(f"输出目录已存在，使用新目录: {new_dir}")
                    break
                counter += 1

        os.makedirs(output_dir_with_music_name, exist_ok=True)

        if selected_mode in {
            ProcessingMode.VOCAL_SPLIT.value,
            ProcessingMode.SIX_STEM_SPLIT.value,
        }:
            self.worker = SeparationWorker(
                self.current_file,
                output_dir_with_music_name,
                self.config,
                self,
            )
            self.worker.progress_updated.connect(self._on_progress)
            self.worker.separation_finished.connect(self._on_separation_finished)
            self.worker.error_occurred.connect(self._on_error)
        else:
            self.worker = ProcessingWorker(
                self.current_file,
                output_dir_with_music_name,
                self.config,
                self,
            )
            self.worker.progress_updated.connect(self._on_progress)
            self.worker.processing_finished.connect(self._on_finished)
            self.worker.error_occurred.connect(self._on_error)
            is_muscriptor = (
                self.config.get_effective_multi_instrument_model()
                == MultiInstrumentModel.MUSCRIPTOR.value
            )
            self._show_muscriptor_streaming(
                self.current_file,
                self.config.muscriptor_instruments if is_muscriptor else [],
                backend_label=self._transcription_backend_label(self.config),
                muscriptor_groups=is_muscriptor,
            )
            transcription_event = getattr(self.worker, "transcription_event", None)
            if transcription_event is not None:
                transcription_event.connect(self._on_muscriptor_event)
        worker = self.worker
        self.worker.finished.connect(lambda worker=worker: self._on_worker_thread_finished(worker))

        # 更新UI
        self.start_btn.setEnabled(False)
        self.stop_btn.setEnabled(True)
        self.track_panel.set_processing_controls_enabled(False)
        self.progress_widget.reset()
        self._reveal_result_page()
        self.status_label.setText(t("status.processing"))

        # 开始处理
        self.worker.start()
        logger.info("处理已开始")

    @staticmethod
    def _manual_midi_config(
        base_config: Config,
        route: str,
        *,
        muscriptor_instruments: list[str] | None = None,
    ) -> Config:
        """Build an isolated one-file config from the shared route contract."""
        return build_manual_midi_config(
            base_config,
            route,
            muscriptor_instruments=muscriptor_instruments,
        )

    def _start_track_midi_conversion(
        self,
        track_name: str,
        audio_path: str,
        route: str,
    ) -> None:
        """Transcribe only the clicked timeline row with its explicit model."""
        if self.project_panel.handles_current():
            self.project_panel.guard(lambda: self.project_panel.convert_track(track_name, route))
            return
        mixer = self.audio_mixer
        if mixer is None:
            raise RuntimeError("The audio timeline is not available")
        if self.worker and self.worker.isRunning():
            mixer.set_track_midi_failed(
                track_name,
                t("dialogs.complete.audio_tracks.manual_midi.busy"),
            )
            return

        resolved_audio = Path(audio_path).resolve()
        state = mixer.track_state(track_name)
        if state.path != resolved_audio:
            raise RuntimeError(
                "Stale track conversion request: "
                f"track={track_name}, expected={state.path}, actual={resolved_audio}"
            )
        if not resolved_audio.is_file() or resolved_audio.stat().st_size <= 0:
            mixer.set_track_midi_failed(
                track_name,
                f"Audio track does not exist or is empty: {resolved_audio}",
            )
            return

        try:
            # Separation and per-track conversion are separate explicit actions.
            # Re-read the current controls here so changes made after separation
            # are honored by the clicked track instead of using the old snapshot.
            self._sync_current_midi_controls_to_config()
            self.config.validate()
            manual_config = self._manual_midi_config(
                self.config,
                route,
                muscriptor_instruments=mixer.track_muscriptor_instruments(track_name),
            )
            output_dir = manual_midi_output_dir(resolved_audio, route)
            output_dir.mkdir(parents=True, exist_ok=True)
            manual_config.output_dir = str(output_dir)
            worker = ProcessingWorker(
                str(resolved_audio),
                str(output_dir),
                manual_config,
                self,
                tempo_audio_path=self.current_file,
            )
        except (OSError, RuntimeError, ValueError) as exc:
            logger.error(
                "无法启动逐轨 MIDI 转写: track=%s route=%s error=%s",
                track_name,
                route,
                exc,
            )
            mixer.set_track_midi_failed(track_name, str(exc))
            return

        self.worker = worker
        self._manual_midi_context = (
            track_name,
            str(resolved_audio),
            route,
        )
        self._stopping = False
        mixer.set_midi_controls_enabled(False)
        mixer.set_track_midi_running(track_name, route)
        mixer.pause()
        is_muscriptor = is_muscriptor_midi_route(route)
        self._show_muscriptor_streaming(
            str(resolved_audio),
            manual_config.muscriptor_instruments if is_muscriptor else [],
            backend_label=midi_route_label(route),
            muscriptor_groups=is_muscriptor,
            preserve_mixer=True,
            source_track_name=track_name,
        )
        transcription_event = getattr(worker, "transcription_event", None)
        if transcription_event is not None:
            transcription_event.connect(self._on_muscriptor_event)
        worker.progress_updated.connect(
            lambda progress, name=track_name, selected_route=route: (
                self._on_track_midi_progress(name, selected_route, progress)
            )
        )
        worker.processing_finished.connect(
            lambda result, name=track_name, selected_route=route: (
                self._on_track_midi_finished(name, selected_route, result)
            )
        )
        worker.error_occurred.connect(
            lambda message, name=track_name, selected_route=route: (
                self._on_track_midi_error(name, selected_route, message)
            )
        )
        worker.finished.connect(lambda worker=worker: self._on_worker_thread_finished(worker))

        self.start_btn.setEnabled(False)
        self.stop_btn.setEnabled(True)
        self.track_panel.set_processing_controls_enabled(False)
        self.progress_widget.set_mode(manual_config.processing_mode)
        self.progress_widget.reset()
        self.status_label.setText(
            t(
                "dialogs.complete.audio_tracks.manual_midi.converting_short",
                track=track_name,
                model=midi_route_label(route),
            )
        )
        worker.start()
        logger.info(
            "逐轨 MIDI 转写已开始: track=%s path=%s route=%s",
            track_name,
            resolved_audio,
            route,
        )

    def _on_track_midi_progress(
        self,
        track_name: str,
        route: str,
        progress: ProcessingProgress,
    ) -> None:
        context = self._manual_midi_context
        if context is None or context[0] != track_name or context[2] != route:
            return
        if self._stopping:
            return
        self._on_progress(progress)
        if self.audio_mixer is not None:
            self.audio_mixer.set_track_midi_progress(
                track_name,
                progress.message,
            )
        self.status_label.setText(f"{midi_route_label(route)} · {progress.message}")

    def _on_track_midi_finished(
        self,
        track_name: str,
        route: str,
        result: ProcessingResult,
    ) -> None:
        context = self._manual_midi_context
        if context is None or context[0] != track_name or context[2] != route:
            logger.warning("忽略过期的逐轨 MIDI 成功信号")
            return
        if self._stopping:
            return
        if not result.midi_path:
            self._on_track_midi_error(
                track_name,
                route,
                "转写后端没有返回 MIDI 文件路径",
            )
            return
        if self.audio_mixer is None:
            logger.error("逐轨 MIDI 已完成，但音轨时间线已被销毁")
            return
        self.audio_mixer.set_track_midi_succeeded(
            track_name,
            route,
            result.midi_path,
        )
        workbench = self.muscriptor_result_widget
        if workbench is not None:
            workbench.finalize_result(result)
        self.status_label.setText(f"{t('status.complete')} - {Path(result.midi_path).name}")
        logger.info(
            "逐轨 MIDI 转写完成: track=%s route=%s output=%s",
            track_name,
            route,
            result.midi_path,
        )

    def _on_track_midi_error(
        self,
        track_name: str,
        route: str,
        error_message: str,
    ) -> None:
        context = self._manual_midi_context
        if context is None or context[0] != track_name or context[2] != route:
            logger.warning("忽略过期的逐轨 MIDI 错误信号")
            return
        if self.audio_mixer is not None:
            if self._stopping:
                self.audio_mixer.set_track_midi_cancelled(track_name)
            else:
                self.audio_mixer.set_track_midi_failed(
                    track_name,
                    error_message,
                )
        if not self._stopping:
            if self.muscriptor_result_widget is not None:
                self.muscriptor_result_widget.mark_failed(error_message)
            self.status_label.setText(t("status.error"))
            logger.error(
                "逐轨 MIDI 转写失败: track=%s route=%s error=%s",
                track_name,
                route,
                error_message,
            )

    def _stop_processing(self):
        """请求停止处理，并保持停止态直到工作线程真正退出。"""
        if not self.worker:
            return

        self._stopping = True
        self.start_btn.setEnabled(False)
        self.stop_btn.setEnabled(False)
        self.track_panel.set_processing_controls_enabled(False)
        self.status_label.setText(t("status.cancelling"))
        self.worker.cancel()
        logger.info("已请求取消；等待工作线程完成清理")

    def _on_worker_thread_finished(self, finished_worker):
        """仅由预期 worker 的 finished 信号解锁 UI 或完成延迟关闭。"""
        if finished_worker is not self.worker:
            logger.warning("忽略非当前工作线程的 finished 信号")
            finished_worker.deleteLater()
            return

        worker = finished_worker
        manual_context = self._manual_midi_context
        self.worker = None
        worker.deleteLater()
        if manual_context is not None and self.audio_mixer is not None:
            if self._stopping:
                self.audio_mixer.set_track_midi_cancelled(manual_context[0])
            self.audio_mixer.set_midi_controls_enabled(True)
        self._manual_midi_context = None

        if getattr(self, "_close_pending", False):
            self._close_pending = False
            self.close()
            return

        if not self._stopping:
            self.start_btn.setEnabled(True)
            self.stop_btn.setEnabled(False)
            self.track_panel.set_processing_controls_enabled(True)
            return

        self._stopping = False
        if self.muscriptor_result_widget is not None:
            self.muscriptor_result_widget.mark_cancelled()
        self.start_btn.setEnabled(True)
        self.stop_btn.setEnabled(False)
        self.track_panel.set_processing_controls_enabled(True)
        self.status_label.setText(t("status.cancelled"))
        logger.info("取消后的工作线程已退出，界面恢复就绪")

    def _on_progress(self, progress: ProcessingProgress):
        """处理进度更新"""
        if self._stopping:
            return
        self.progress_widget.update_progress(progress)
        if progress.bpm_display:
            self._last_detected_bpm = progress.bpm_display
            if self.muscriptor_result_widget is not None:
                if progress.source_bpm is not None and progress.target_bpm is not None:
                    self.muscriptor_result_widget.set_bpm_context(
                        progress.source_bpm,
                        progress.target_bpm,
                    )
                else:
                    self.muscriptor_result_widget.set_detected_bpm(progress.bpm_display)
        # 节流内存标签更新（最多每 2 秒一次），避免阻塞 GUI 线程
        now = _time.monotonic()
        if now - self._last_memory_update >= 2.0:
            self._last_memory_update = now
            self._update_memory_label()

    def _on_separation_finished(self, result: SeparationResult):
        """Show separated WAV tracks without starting any MIDI backend."""
        if self._stopping:
            return
        self.start_btn.setEnabled(False)
        self.stop_btn.setEnabled(False)
        self.track_panel.set_processing_controls_enabled(False)
        self.status_label.setText(
            f"{t('status.complete')} - {result.processing_time:.1f}"
            f"{t('dialogs.complete.seconds_suffix')}"
        )
        self._show_separation_result(result)
        logger.info(
            "分离完成，等待逐轨手动转 MIDI: mode=%s tracks=%s",
            result.mode,
            sorted(result.separated_audio),
        )

    def _on_finished(self, result: ProcessingResult):
        """处理完成"""
        if self._stopping:
            return
        self.start_btn.setEnabled(False)
        self.stop_btn.setEnabled(False)
        self.track_panel.set_processing_controls_enabled(False)

        self.status_label.setText(
            f"{t('status.complete')} - {result.processing_time:.1f}"
            f"{t('dialogs.complete.seconds_suffix')}"
        )
        self._show_success_result(result)
        logger.info(f"处理完成: {result.midi_path}")

    def _open_output_folder(self, file_path: str):
        """打开输出文件夹"""
        import subprocess

        folder_path = os.path.dirname(file_path)

        if sys.platform == "win32":
            # Windows: 使用 explorer 打开并选中文件
            subprocess.run(["explorer", "/select,", file_path.replace("/", "\\")])
        elif sys.platform == "darwin":
            # macOS: 使用 Finder 打开
            subprocess.run(["open", "-R", file_path])
        else:
            # Linux: 使用默认文件管理器
            subprocess.run(["xdg-open", folder_path])

    def _open_midi_file(self, file_path: str):
        """使用默认程序打开MIDI文件"""
        import subprocess

        if sys.platform == "win32":
            os.startfile(file_path)
        elif sys.platform == "darwin":
            subprocess.run(["open", file_path])
        else:
            subprocess.run(["xdg-open", file_path])

    def _on_error(self, error_msg: str):
        """处理错误"""
        if self._stopping:
            return
        self.start_btn.setEnabled(False)
        self.stop_btn.setEnabled(False)
        self.track_panel.set_processing_controls_enabled(False)
        self.status_label.setText(t("status.error"))
        if self.muscriptor_result_widget is not None:
            self.muscriptor_result_widget.mark_failed(error_msg)

        # 创建自定义错误对话框
        dialog = QDialog(self)
        dialog.setWindowTitle(t("dialogs.error.title"))
        apply_windows_dark_titlebar(dialog)
        self._configure_dialog_size(dialog, QSize(560, 360))

        layout = self._create_scrollable_dialog_layout(
            dialog,
            margins=(16, 16, 16, 16),
            spacing=12,
        )

        # 错误提示标签
        error_label = QLabel(t("dialogs.error.processingFailed"))
        error_label.setStyleSheet(f"font-weight: 700; color: {DANGER}; font-size: 13px;")
        layout.addWidget(error_label)

        # 错误详情文本框随对话框伸缩，内容自身保持可滚动。
        error_text = QTextEdit()
        error_text.setPlainText(error_msg)
        error_text.setReadOnly(True)
        error_text.setMinimumHeight(120)
        error_text.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        error_text.setStyleSheet(f"""
            QTextEdit {{
                background: {BG_INPUT};
                border: 1px solid {BORDER_DEFAULT};
                border-radius: {RADIUS_CONTROL}px;
                padding: 8px;
                font-family: 'Cascadia Mono', 'Ubuntu Mono', 'DejaVu Sans Mono', Consolas, monospace;
                font-size: 11px;
                color: {TEXT_PRIMARY};
            }}
        """)
        layout.addWidget(error_text)

        # 按钮布局
        btn_layout = QHBoxLayout()
        btn_layout.setSpacing(8)

        # 复制按钮
        copy_btn = QPushButton(t("dialogs.error.copy"))
        copy_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        copy_btn.setAutoDefault(False)
        set_button_variant(copy_btn, "secondary")
        copy_btn.clicked.connect(lambda: QApplication.clipboard().setText(error_msg))

        # 确定按钮
        ok_btn = QPushButton(t("dialogs.error.ok"))
        ok_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        ok_btn.setDefault(True)
        set_button_variant(ok_btn, "primary")
        ok_btn.clicked.connect(dialog.accept)

        btn_layout.addStretch()
        btn_layout.addWidget(copy_btn)
        btn_layout.addWidget(ok_btn)
        layout.addLayout(btn_layout)

        dialog.exec()

        logger.error(f"处理错误: {error_msg}")

    def _update_memory_label(self):
        """更新内存使用显示"""
        mem_info = get_memory_info()
        if mem_info:
            self._last_memory_info = mem_info
        else:
            self._last_memory_info = None
        self._render_memory_label()

    def _open_settings(self):
        """打开设置对话框"""
        # TODO: 实现设置对话框
        pass

    def _show_about(self):
        """显示关于对话框"""
        dialog = QMessageBox(self)
        dialog.setObjectName("aboutDialog")
        apply_windows_dark_titlebar(dialog)
        dialog.setWindowTitle(t("dialogs.about.title"))
        dialog.setIconPixmap(self.windowIcon().pixmap(48, 48))
        dialog.setText(f"{t('app.name')} v{__version__}")
        dialog.setInformativeText(
            f"{t('dialogs.about.description')}\n\n"
            f"{t('dialogs.about.author')}: mason369\n"
            f"{t('dialogs.about.license')}: MIT"
        )
        dialog.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        dialog.setStandardButtons(QMessageBox.StandardButton.Ok)
        dialog.exec()

    def _change_language(self, lang_code: str):
        """更改应用程序语言"""
        set_language(lang_code)
        self._update_translations()

    def _on_language_changed(self, index: int):
        """处理语言下拉框更改"""
        lang_code = self.lang_combo.itemData(index)
        if lang_code:
            set_language(lang_code)
            self._update_translations()

    def _update_translations(self):
        """更新当前语言的所有UI文本"""
        self.setWindowTitle(t("app.name"))
        app = QApplication.instance()
        if app:
            app.setApplicationName(t("app.name"))
        self.config.language = get_translator().get_language()
        if hasattr(self, "project_panel"):
            self.project_panel.update_translations()

        # 菜单
        self.file_menu.menuAction().setText(t("menu.file"))
        self.edit_menu.menuAction().setText(t("menu.edit"))
        self.view_menu.menuAction().setText(t("menu.view"))
        self.help_menu.menuAction().setText(t("menu.help"))
        self.lang_menu.setTitle(t("settings.general.language"))
        self.open_action.setText(t("menu.open"))
        self.save_action.setText(t("menu.save"))
        self.exit_action.setText(t("menu.exit"))
        self.settings_action.setText(t("menu.settings"))
        self.about_action.setText(t("menu.about"))

        self.title_label.setText(t("app.name"))
        self.subtitle_label.setText(t("app.subtitle"))
        self.chord_convert_button.setText(t("chord_conversion.action"))
        for page in self._chord_pages():
            page.update_translations()
            self.workspace_tabs.setTabText(
                self.workspace_tabs.indexOf(page), t("chord_conversion.tab", song=page.source.stem)
            )
        self.workspace_tabs.setTabText(0, t("main.workspace.setup"))
        self.workspace_tabs.setTabText(1, t("main.workspace.result"))

        # 输出设置
        self.output_group.setTitle(t("main.output.title"))
        self.output_dir_label.setText(t("main.output.directory") + ":")
        self.browse_dir_btn.setText(t("main.output.browse"))
        self.tracks_check.setText(t("main.output.options.saveTracks"))

        # 按钮
        self._update_start_button_label(self.track_panel.get_processing_mode())
        self.stop_btn.setText("■  " + t("toolbar.stop"))

        # 状态
        self.status_label.setText(t("status.ready"))
        self.device_label.setText(self._format_device_label(self._raw_device_label))
        self._render_memory_label()

        # 组件
        self.dropzone.update_translations()
        self.track_panel.update_translations()
        self.progress_widget.update_translations()

        if self._last_result is not None:
            self._show_success_result(
                self._last_result,
                reveal=False,
                replace_timeline=False,
            )
            if self.audio_mixer is not None:
                self.audio_mixer.update_translations()
            self.status_label.setText(
                f"{t('status.complete')} - {self._last_result.processing_time:.1f}"
                f"{t('dialogs.complete.seconds_suffix')}"
            )
        elif self._last_separation_result is not None:
            self._show_separation_result(
                self._last_separation_result,
                reveal=False,
                replace_timeline=False,
            )
            if self.audio_mixer is not None:
                self.audio_mixer.update_translations()
            self.status_label.setText(
                f"{t('status.complete')} - "
                f"{self._last_separation_result.processing_time:.1f}"
                f"{t('dialogs.complete.seconds_suffix')}"
            )

        logger.info(f"语言已更新为: {get_translator().get_language()}")

    def closeEvent(self, event):
        """窗口关闭时清理后台线程"""
        if self.worker and self.worker.isRunning():
            self._close_pending = True
            self._stopping = True
            self.start_btn.setEnabled(False)
            self.stop_btn.setEnabled(False)
            self.track_panel.set_processing_controls_enabled(False)
            self.status_label.setText(t("status.cancelling"))
            self.worker.cancel()
            event.ignore()
            logger.info("关闭请求已延后；等待工作线程真正退出")
            return
        detector = getattr(self, "_gpu_detector", None)
        if detector is not None and detector.isRunning():
            self._close_pending = True
            self.start_btn.setEnabled(False)
            self.stop_btn.setEnabled(False)
            self.track_panel.set_processing_controls_enabled(False)
            self.status_label.setText(t("status.closing"))
            event.ignore()
            logger.info("关闭请求已延后；等待设备检测线程退出")
            return
        self._close_pending = False
        for page in self._chord_pages():
            page.shutdown()
        self._clear_audio_mixer()
        super().closeEvent(event)
