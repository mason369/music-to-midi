"""
文件拖放区域组件 - 用于文件输入
"""

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtGui import QDragEnterEvent, QDropEvent
from PyQt6.QtWidgets import (
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from src.gui.theme import (
    ACCENT,
    BG_INPUT,
    BG_RAISED,
    BG_SURFACE,
    BORDER_DEFAULT,
    BORDER_STRONG,
    BORDER_SUBTLE,
    RADIUS_CONTROL,
    RADIUS_PANEL,
    SUCCESS,
    SUCCESS_SUBTLE_BG,
    TEXT_MUTED,
    TEXT_PRIMARY,
    TEXT_SECONDARY,
    set_button_variant,
)
from src.i18n.translator import t
from src.utils.audio_utils import get_supported_formats, is_supported_format


def _display_file_name(file_path: str) -> str:
    """Return the final path component for Windows or POSIX-style paths."""
    normalized = str(file_path).replace("\\", "/").rstrip("/")
    return normalized.rsplit("/", 1)[-1] if normalized else ""


class DropZoneWidget(QWidget):
    """
    拖放文件输入组件
    """

    file_selected = pyqtSignal(str)
    files_selected = pyqtSignal(list)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setAcceptDrops(True)
        self._selected_file_path = None
        self._setup_ui()

    def _setup_ui(self):
        """设置用户界面"""
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 18, 16, 18)
        layout.setSpacing(6)

        # 建筑感单色音频徽标（无 AI 味 Emoji）
        self.icon_label = QLabel("♪")
        self.icon_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.icon_label.setFixedSize(36, 36)
        self._apply_default_icon_style()

        icon_row = QHBoxLayout()
        icon_row.setContentsMargins(0, 0, 0, 0)
        icon_row.addStretch()
        icon_row.addWidget(self.icon_label)
        icon_row.addStretch()

        # 标题
        self.title_label = QLabel(t("main.dropzone.title"))
        self.title_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.title_label.setWordWrap(True)
        self.title_label.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.title_label.setStyleSheet(f"""
            QLabel {{
                font-size: 13px;
                font-weight: 700;
                color: {TEXT_PRIMARY};
                background: transparent;
            }}
        """)

        # 副标题
        self.subtitle_label = QLabel(t("main.dropzone.subtitle"))
        self.subtitle_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.subtitle_label.setWordWrap(True)
        self.subtitle_label.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.subtitle_label.setStyleSheet(f"""
            QLabel {{
                font-size: 11px;
                color: {TEXT_MUTED};
                background: transparent;
            }}
        """)

        # 浏览按钮
        self.browse_btn = QPushButton(t("main.output.browse"))
        self.browse_btn.setMinimumHeight(30)
        self.browse_btn.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)
        self.browse_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        set_button_variant(self.browse_btn, "primary")
        self.browse_btn.clicked.connect(self._on_browse)

        # 已选文件标签
        self.file_label = QLabel()
        self.file_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.file_label.setWordWrap(True)
        self.file_label.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.file_label.setStyleSheet(f"""
            QLabel {{
                font-size: 11px;
                color: {TEXT_PRIMARY};
                font-weight: 600;
                padding: 7px 12px;
                background: {BG_INPUT};
                border-radius: {RADIUS_PANEL}px;
                border: 1px solid {BORDER_DEFAULT};
                border-left: 2px solid {ACCENT};
            }}
        """)
        self.file_label.hide()

        # 保留属性兼容，但避免与 subtitle_label 重复渲染相同文案
        self.format_label = QLabel(t("main.dropzone.subtitle"))
        self.format_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.format_label.setWordWrap(True)
        self.format_label.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.format_label.setStyleSheet(
            f"QLabel {{ font-size: 10px; color: {TEXT_MUTED}; background: transparent; }}"
        )
        self.format_label.hide()

        # 添加组件
        layout.addStretch()
        layout.addLayout(icon_row)
        layout.addSpacing(2)
        layout.addWidget(self.title_label)
        layout.addWidget(self.subtitle_label)
        layout.addSpacing(8)

        btn_container = QWidget()
        btn_layout = QVBoxLayout(btn_container)
        btn_layout.setContentsMargins(0, 0, 0, 0)
        btn_layout.setAlignment(Qt.AlignmentFlag.AlignCenter)
        btn_layout.addWidget(self.browse_btn)
        layout.addWidget(btn_container)

        layout.addWidget(self.format_label)
        layout.addSpacing(4)
        layout.addWidget(self.file_label)
        layout.addStretch()

        # 样式
        self._apply_default_style()

    def _apply_default_icon_style(self):
        self.icon_label.setText("♪")
        self.icon_label.setStyleSheet(
            f"QLabel {{ font-size: 16px; font-weight: 700; color: {ACCENT}; "
            f"background: {BG_INPUT}; border: 1px solid {BORDER_DEFAULT}; "
            f"border-radius: {RADIUS_CONTROL}px; }}"
        )

    def _apply_default_style(self):
        """应用默认样式"""
        self.setStyleSheet(f"""
            DropZoneWidget {{
                background: {BG_SURFACE};
                border: 1px dashed {BORDER_STRONG};
                border-radius: {RADIUS_CONTROL}px;
            }}
        """)

    def _apply_hover_style(self):
        """应用悬停样式"""
        self.setStyleSheet(f"""
            DropZoneWidget {{
                background: {BG_RAISED};
                border: 1px dashed {ACCENT};
                border-radius: {RADIUS_CONTROL}px;
            }}
        """)

    def _on_browse(self):
        """处理浏览按钮点击"""
        formats = get_supported_formats()
        filter_str = f"{t('dialogs.openFile.filter')} (*{' *'.join(formats)})"

        file_paths, _ = QFileDialog.getOpenFileNames(
            self,
            t("dialogs.openFile.title"),
            "",
            filter_str,
        )

        if file_paths:
            if len(file_paths) == 1:
                self._set_file(file_paths[0])
            else:
                self.files_selected.emit(file_paths)

    def show_selection(self, file_path: str) -> None:
        """更新当前文件名，不触发文件导入。"""
        self._selected_file_path = file_path
        self.file_label.setText(f"{t('main.dropzone.selected')}: {_display_file_name(file_path)}")
        self.file_label.show()

    def _set_file(self, file_path: str):
        """设置已选文件"""
        self.show_selection(file_path)
        self.file_selected.emit(file_path)

    def clear_selection(self) -> None:
        """Return to the upload state for an explicit 'transcribe another' action."""
        self._selected_file_path = None
        self.file_label.clear()
        self.file_label.hide()

    def dragEnterEvent(self, event: QDragEnterEvent):
        """处理拖入事件"""
        if event.mimeData().hasUrls():
            urls = event.mimeData().urls()
            if urls and all(url.isLocalFile() and is_supported_format(url.toLocalFile()) for url in urls):
                event.acceptProposedAction()
                self.setStyleSheet(f"""
                    DropZoneWidget {{
                        background: {SUCCESS_SUBTLE_BG};
                        border: 1px dashed {SUCCESS};
                        border-radius: {RADIUS_CONTROL}px;
                    }}
                """)
                self.icon_label.setText("+")
                self.icon_label.setStyleSheet(
                    f"QLabel {{ font-size: 18px; font-weight: 700; color: {SUCCESS}; "
                    f"background: {BG_INPUT}; border: 1px solid {SUCCESS}; "
                    f"border-radius: {RADIUS_CONTROL}px; }}"
                )

    def dragLeaveEvent(self, event):
        """处理拖出事件"""
        self._apply_default_style()
        self._apply_default_icon_style()

    def dropEvent(self, event: QDropEvent):
        """处理放下事件"""
        urls = event.mimeData().urls()
        paths = [url.toLocalFile() for url in urls]
        if paths and all(is_supported_format(path) for path in paths):
            if len(paths) == 1:
                self._set_file(paths[0])
            else:
                self.files_selected.emit(paths)
            event.acceptProposedAction()
        else:
            event.ignore()

        self._apply_default_style()
        self._apply_default_icon_style()

    def update_translations(self):
        """更新当前语言的文本"""
        self.title_label.setText(t("main.dropzone.title"))
        self.subtitle_label.setText(t("main.dropzone.subtitle"))
        self.format_label.setText(t("main.dropzone.subtitle"))
        self.browse_btn.setText(t("main.output.browse"))
        if self._selected_file_path:
            self.file_label.setText(
                f"{t('main.dropzone.selected')}: {_display_file_name(self._selected_file_path)}"
            )
