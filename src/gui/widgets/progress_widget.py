"""
进度组件 - 显示处理阶段
"""
from PyQt6.QtCore import QByteArray, Qt
from PyQt6.QtSvgWidgets import QSvgWidget
from PyQt6.QtWidgets import (
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QProgressBar,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from src.gui.layouts import FlowLayout
from src.gui.web.live_notes import note_preview_caption, note_preview_svg
from src.gui.theme import (
    ACCENT,
    BG_INPUT,
    BORDER_SUBTLE,
    RADIUS_PANEL,
    SUCCESS,
    TEXT_DISABLED,
    TEXT_MUTED,
    TEXT_PRIMARY,
    TEXT_SECONDARY,
    build_groupbox_stylesheet,
)
from src.i18n.translator import t
from src.models.data_models import ProcessingProgress, ProcessingStage


class StageIndicator(QWidget):
    """处理阶段的小型指示器"""

    def __init__(self, stage: ProcessingStage, parent=None):
        super().__init__(parent)
        self.stage = stage
        self.status = "pending"  # pending（待处理）, current（当前）, done（完成）
        self._setup_ui()

    def _setup_ui(self):
        """设置用户界面"""
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(4)

        self.icon_label = QLabel("○")
        self.icon_label.setFixedWidth(14)
        self.icon_label.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self.name_label = QLabel(self._get_stage_name())
        self.name_label.setWordWrap(True)
        self.name_label.setSizePolicy(
            QSizePolicy.Policy.Preferred,
            QSizePolicy.Policy.Preferred,
        )
        self.name_label.setStyleSheet(f"font-size: 10px; color: {TEXT_SECONDARY};")

        layout.addWidget(self.icon_label)
        layout.addWidget(self.name_label)

        self._update_style()

    def _get_stage_name(self) -> str:
        """获取本地化的阶段名称"""
        stage_keys = {
            ProcessingStage.PREPROCESSING: "preprocessing",
            ProcessingStage.SEPARATION: "separation",
            ProcessingStage.TRANSCRIPTION: "transcription",
            ProcessingStage.VOCAL_TRANSCRIPTION: "vocal_transcription",
            ProcessingStage.SYNTHESIS: "synthesis",
            ProcessingStage.COMPLETE: "complete",
        }
        key = stage_keys.get(self.stage, "")
        return t(f"main.progress.stages.{key}")

    def set_status(self, status: str):
        """设置阶段状态（pending待处理, current当前, done完成）"""
        self.status = status
        self._update_style()

    def _update_style(self):
        """根据状态更新视觉样式"""
        if self.status == "done":
            self.icon_label.setText("✓")
            self.icon_label.setStyleSheet(
                f"color: {SUCCESS}; font-weight: bold; font-size: 11px; background: transparent;"
            )
            self.name_label.setStyleSheet(
                f"font-size: 10px; color: {SUCCESS}; font-weight: 600; background: transparent;"
            )
        elif self.status == "current":
            self.icon_label.setText("◉")
            self.icon_label.setStyleSheet(
                f"color: {ACCENT}; font-weight: bold; font-size: 11px; background: transparent;"
            )
            self.name_label.setStyleSheet(
                f"font-size: 10px; color: {ACCENT}; font-weight: 700; background: transparent;"
            )
        else:
            self.icon_label.setText("○")
            self.icon_label.setStyleSheet(
                f"color: {TEXT_DISABLED}; font-size: 11px; background: transparent;"
            )
            self.name_label.setStyleSheet(
                f"font-size: 10px; color: {TEXT_MUTED}; background: transparent;"
            )

    def update_translations(self):
        """更新当前语言的文本"""
        self.name_label.setText(self._get_stage_name())


class ProgressWidget(QGroupBox):
    """显示总体进度和阶段指示器的组件"""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.stage_indicators = {}
        self._arrow_labels = []
        self._stages_layout = None
        self._setup_ui()

    def _setup_ui(self):
        """设置用户界面"""
        self.setTitle(t("main.progress.title"))
        self.setStyleSheet(build_groupbox_stylesheet())

        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 12, 10, 8)
        layout.setSpacing(5)

        # 当前阶段标签
        self.current_label = QLabel(f"{t('main.progress.current')}: --")
        self.current_label.setWordWrap(True)
        self.current_label.setSizePolicy(
            QSizePolicy.Policy.Ignored,
            QSizePolicy.Policy.Preferred,
        )
        self.current_label.setStyleSheet(
            f"QLabel {{ font-weight: normal; color: {TEXT_SECONDARY}; font-size: 10px; background: transparent; }}"
        )

        # 锐利工业感线性进度条（0px 边角）
        self.progress_bar = QProgressBar()
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(0)
        self.progress_bar.setTextVisible(True)
        self.progress_bar.setFixedHeight(14)
        self.progress_bar.setStyleSheet(f"""
            QProgressBar {{
                border: 1px solid {BORDER_SUBTLE};
                border-radius: {RADIUS_PANEL}px;
                background: {BG_INPUT};
                text-align: center;
                font-family: Consolas, monospace;
                font-size: 9px;
                font-weight: 700;
                color: {TEXT_PRIMARY};
            }}
            QProgressBar::chunk {{
                border-radius: {RADIUS_PANEL}px;
                background: {ACCENT};
            }}
        """)

        # 阶段指示器容器
        self._stages_layout = FlowLayout(
            horizontal_spacing=12,
            vertical_spacing=4,
        )
        self._build_stage_indicators("smart")

        layout.addWidget(self.current_label)
        layout.addWidget(self.progress_bar)
        layout.addLayout(self._stages_layout)
        self.note_caption = QLabel()
        self.note_roll = QSvgWidget()
        self.note_roll.setFixedHeight(110)
        layout.addWidget(self.note_caption)
        layout.addWidget(self.note_roll)
        self.set_note_preview(None)

    def set_note_preview(self, preview):
        visible = bool(preview and preview["count"])
        if visible:
            self.note_caption.setText(note_preview_caption(preview, t))
            self.note_roll.load(QByteArray(note_preview_svg(preview).encode("utf8")))
            self.note_roll.renderer().setAspectRatioMode(Qt.AspectRatioMode.IgnoreAspectRatio)
        self.note_caption.setVisible(visible)
        self.note_roll.setVisible(visible)

    def _build_stage_indicators(self, mode: str):
        """根据处理模式构建阶段指示器"""
        while self._stages_layout.count():
            item = self._stages_layout.takeAt(0)
            widget = item.widget()
            if widget:
                widget.deleteLater()
        self.stage_indicators.clear()
        self._arrow_labels.clear()

        if mode in {"vocal_split", "six_stem_split"}:
            stages = [
                ProcessingStage.PREPROCESSING,
                ProcessingStage.SEPARATION,
            ]
        else:
            stages = [
                ProcessingStage.PREPROCESSING,
                ProcessingStage.TRANSCRIPTION,
                ProcessingStage.SYNTHESIS,
            ]

        for stage in stages:
            indicator = StageIndicator(stage)
            self.stage_indicators[stage] = indicator
            self._stages_layout.addWidget(indicator)

    def set_mode(self, mode: str):
        """切换处理模式时更新阶段指示器"""
        self._build_stage_indicators(mode)

    def update_progress(self, progress: ProcessingProgress):
        """更新进度显示"""
        self.progress_bar.setValue(
            max(0, min(100, int(progress.overall_progress * 100)))
        )
        self.current_label.setText(
            f"{t('main.progress.current')}: {progress.message}"
        )

        current_stage = progress.stage
        displayed_stages = list(self.stage_indicators.keys())
        stage_order = displayed_stages + [ProcessingStage.COMPLETE]
        current_idx = (
            stage_order.index(current_stage) if current_stage in stage_order else 0
        )

        for stage, indicator in self.stage_indicators.items():
            stage_idx = stage_order.index(stage) if stage in stage_order else 0
            if stage_idx < current_idx:
                indicator.set_status("done")
            elif stage_idx == current_idx:
                indicator.set_status("current")
            else:
                indicator.set_status("pending")

    def reset(self):
        """重置进度到初始状态"""
        self.progress_bar.setValue(0)
        self.current_label.setText(f"{t('main.progress.current')}: --")

        for indicator in self.stage_indicators.values():
            indicator.set_status("pending")

    def update_translations(self):
        """更新当前语言的文本"""
        self.setTitle(t("main.progress.title"))
        self.current_label.setText(f"{t('main.progress.current')}: --")

        for indicator in self.stage_indicators.values():
            indicator.update_translations()
