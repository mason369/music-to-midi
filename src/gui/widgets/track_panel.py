"""
轨道面板组件 - 支持模式选择与多乐器后端选择。
"""

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtWidgets import (
    QComboBox,
    QDoubleSpinBox,
    QFormLayout,
    QFrame,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from src.gui.theme import (
    ACCENT,
    BG_INPUT,
    BORDER_SUBTLE,
    RADIUS_PANEL,
    TEXT_MUTED,
    TEXT_PRIMARY,
    build_groupbox_stylesheet,
    build_input_stylesheet,
)
from src.gui.widgets.muscriptor_instrument_selector import MuscriptorInstrumentSelector
from src.gui.widgets.wheel_safe_controls import NoWheelComboBox
from src.i18n.translator import t
from src.models.data_models import (
    MAX_TEMPO_BPM,
    MIN_TEMPO_BPM,
    MidiTrackMode,
    MuscriptorModel,
    MuscriptorProcessingChain,
    ProcessingMode,
    TempoMode,
    TrackLayout,
)


class TrackPanel(QGroupBox):
    """处理模式、MuScriptor 选项与节拍设置。"""

    layout_changed = pyqtSignal(object)  # TrackLayout
    mode_changed = pyqtSignal(str)  # processing_mode 字符串

    def __init__(self, parent=None):
        super().__init__(parent)
        self._current_layout = TrackLayout(mode=ProcessingMode.SMART, tracks=[])
        self._controls_enabled = True
        self._setup_ui()

    @staticmethod
    def _combo_style() -> str:
        return build_input_stylesheet() + "QComboBox, QDoubleSpinBox { min-width: 0px; }"

    @classmethod
    def _configure_combo(cls, combo: QComboBox) -> None:
        combo.setStyleSheet(cls._combo_style())
        combo.setMinimumWidth(0)
        combo.setMinimumContentsLength(0)
        combo.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        combo.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

    @staticmethod
    def _selector_layout(parent: QWidget) -> QFormLayout:
        layout = QFormLayout(parent)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)
        layout.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapLongRows)
        layout.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
        return layout

    def _setup_ui(self):
        self.setTitle(t("main.tracks.title"))
        self.setStyleSheet(
            build_groupbox_stylesheet()
            + f"QLabel {{ color: {TEXT_PRIMARY}; background: transparent; }}"
        )

        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(12, 14, 12, 10)
        main_layout.setSpacing(6)

        self._mode_label = QLabel(t("main.mode.label") + ":")
        self._mode_label.setMinimumWidth(148)
        self._mode_label.setWordWrap(True)
        self._mode_label.setStyleSheet("font-size: 11px; color: #c0cee3; font-weight: normal;")

        self.mode_combo = NoWheelComboBox()
        self.mode_combo.addItem(t("main.mode.smart"), ProcessingMode.SMART.value)
        self.mode_combo.addItem(t("main.mode.dettato"), ProcessingMode.DETTATO.value)
        self.mode_combo.addItem(t("main.mode.piano_transkun"), ProcessingMode.PIANO_TRANSKUN.value)
        self.mode_combo.addItem(
            t("main.mode.piano_transkun_v2_aug"),
            ProcessingMode.PIANO_TRANSKUN_V2_AUG.value,
        )
        self.mode_combo.addItem(t("main.mode.piano_aria_amt"), ProcessingMode.PIANO_ARIA_AMT.value)
        self.mode_combo.addItem(
            t("main.mode.piano_bytedance_pedal"),
            ProcessingMode.PIANO_BYTEDANCE_PEDAL.value,
        )
        self._configure_combo(self.mode_combo)
        self.mode_combo.currentIndexChanged.connect(self._on_mode_changed)

        self._mode_row = QWidget()
        mode_row = self._selector_layout(self._mode_row)
        mode_row.addRow(self._mode_label, self.mode_combo)
        main_layout.addWidget(self._mode_row)

        self._muscriptor_model_row = QWidget()
        muscriptor_model_row = self._selector_layout(self._muscriptor_model_row)
        self._muscriptor_model_label = QLabel(t("main.engine.muscriptor_model_label") + ":")
        self._muscriptor_model_label.setMinimumWidth(148)
        self._muscriptor_model_label.setWordWrap(True)
        self._muscriptor_model_label.setStyleSheet(
            "font-size: 11px; color: #c0cee3; font-weight: normal;"
        )
        self.muscriptor_model_combo = NoWheelComboBox()
        self._configure_combo(self.muscriptor_model_combo)
        self.muscriptor_model_combo.addItem(
            t("main.engine.muscriptor_models.large"),
            MuscriptorModel.LARGE.value,
        )
        self.muscriptor_model_combo.addItem(
            t("main.engine.muscriptor_models.medium"),
            MuscriptorModel.MEDIUM.value,
        )
        self.muscriptor_model_combo.addItem(
            t("main.engine.muscriptor_models.small"),
            MuscriptorModel.SMALL.value,
        )
        muscriptor_model_row.addRow(self._muscriptor_model_label, self.muscriptor_model_combo)
        main_layout.addWidget(self._muscriptor_model_row)

        self._muscriptor_processing_chain_row = QWidget()
        muscriptor_processing_chain_row = self._selector_layout(
            self._muscriptor_processing_chain_row
        )
        self._muscriptor_processing_chain_label = QLabel(
            t("main.engine.muscriptor_processing_chain_label") + ":"
        )
        self._muscriptor_processing_chain_label.setMinimumWidth(148)
        self._muscriptor_processing_chain_label.setWordWrap(True)
        self._muscriptor_processing_chain_label.setStyleSheet(
            "font-size: 11px; color: #c0cee3; font-weight: normal;"
        )
        self.muscriptor_processing_chain_combo = NoWheelComboBox()
        self._configure_combo(self.muscriptor_processing_chain_combo)
        self.muscriptor_processing_chain_combo.addItem(
            t("main.engine.muscriptor_processing_chains.official"),
            MuscriptorProcessingChain.OFFICIAL.value,
        )
        self.muscriptor_processing_chain_combo.addItem(
            t("main.engine.muscriptor_processing_chains.telknet"),
            MuscriptorProcessingChain.TELKNET.value,
        )
        self.muscriptor_processing_chain_combo.setCurrentIndex(
            self.muscriptor_processing_chain_combo.findData(
                MuscriptorProcessingChain.OFFICIAL.value
            )
        )
        self.muscriptor_processing_chain_combo.setToolTip(
            t("main.engine.muscriptor_processing_chain_tooltip")
        )
        muscriptor_processing_chain_row.addRow(
            self._muscriptor_processing_chain_label,
            self.muscriptor_processing_chain_combo,
        )
        main_layout.addWidget(self._muscriptor_processing_chain_row)

        self.muscriptor_instrument_selector = MuscriptorInstrumentSelector()
        main_layout.addWidget(self.muscriptor_instrument_selector)

        sep = QFrame()
        sep.setFrameShape(QFrame.Shape.HLine)
        sep.setStyleSheet(f"background: {BORDER_SUBTLE}; max-height: 1px; border: none; margin: 4px 0;")
        main_layout.addWidget(sep)

        self._tempo_row = QWidget()
        tempo_row = self._selector_layout(self._tempo_row)
        self._tempo_label = QLabel(t("main.tempo.label") + ":")
        self._tempo_label.setMinimumWidth(148)
        self._tempo_label.setWordWrap(True)
        self._tempo_label.setStyleSheet("font-size: 11px; color: #c0cee3; font-weight: normal;")
        tempo_controls = QWidget()
        tempo_controls_layout = QHBoxLayout(tempo_controls)
        tempo_controls_layout.setContentsMargins(0, 0, 0, 0)
        tempo_controls_layout.setSpacing(6)
        self.tempo_mode_combo = NoWheelComboBox()
        self._configure_combo(self.tempo_mode_combo)
        self.tempo_mode_combo.addItem(t("main.tempo.adaptive"), TempoMode.ADAPTIVE.value)
        self.tempo_mode_combo.addItem(t("main.tempo.fixed_auto"), TempoMode.FIXED_AUTO.value)
        self.tempo_mode_combo.addItem(t("main.tempo.fixed_manual"), TempoMode.FIXED_MANUAL.value)
        self.tempo_mode_combo.setCurrentIndex(
            self.tempo_mode_combo.findData(TempoMode.FIXED_AUTO.value)
        )
        self.tempo_mode_combo.setToolTip(t("main.tempo.mode_tooltip"))
        self.tempo_mode_combo.currentIndexChanged.connect(self._on_tempo_mode_changed)
        tempo_controls_layout.addWidget(self.tempo_mode_combo, 1)
        self.custom_bpm_spin = QDoubleSpinBox()
        self.custom_bpm_spin.setRange(MIN_TEMPO_BPM, MAX_TEMPO_BPM)
        self.custom_bpm_spin.setDecimals(1)
        self.custom_bpm_spin.setSingleStep(0.5)
        self.custom_bpm_spin.setValue(120.0)
        self.custom_bpm_spin.setSuffix(" BPM")
        self.custom_bpm_spin.setEnabled(False)
        self.custom_bpm_spin.setToolTip(t("main.tempo.custom_tooltip"))
        self.custom_bpm_spin.setStyleSheet(self._combo_style())
        tempo_controls_layout.addWidget(self.custom_bpm_spin, 1)
        tempo_row.addRow(self._tempo_label, tempo_controls)
        main_layout.addWidget(self._tempo_row)

        self.model_info_card = QFrame()
        self.model_info_card.setObjectName("modelInfoCard")
        self.model_info_card.setStyleSheet(f"""
            QFrame#modelInfoCard {{
                border: 1px solid {BORDER_SUBTLE};
                border-left: 2px solid {ACCENT};
                border-radius: {RADIUS_PANEL}px;
                background: {BG_INPUT};
                margin: 2px 0;
            }}
        """)
        model_info_layout = QVBoxLayout(self.model_info_card)
        model_info_layout.setContentsMargins(10, 7, 10, 8)
        model_info_layout.setSpacing(3)

        self.mode_desc_label = QLabel()
        self.mode_desc_label.setAlignment(Qt.AlignmentFlag.AlignLeft)
        self.mode_desc_label.setWordWrap(True)
        self.mode_desc_label.setStyleSheet(f"""
            QLabel {{
                font-size: 11px;
                color: {TEXT_PRIMARY};
                font-weight: 700;
                line-height: 135%;
                background: transparent;
            }}
        """)

        self.hint_label = QLabel()
        self.hint_label.setAlignment(Qt.AlignmentFlag.AlignLeft)
        self.hint_label.setWordWrap(True)
        self.hint_label.setStyleSheet(f"""
            QLabel {{
                font-size: 10px;
                color: {TEXT_MUTED};
                line-height: 135%;
                background: transparent;
            }}
        """)

        model_info_layout.addWidget(self.mode_desc_label)
        model_info_layout.addWidget(self.hint_label)
        main_layout.addWidget(self.model_info_card)

        self.set_processing_mode(ProcessingMode.SMART.value)
        self._refresh_labels()
        self._update_mode_option_widgets()

    def _on_mode_changed(self, _index: int):
        self._refresh_labels()
        self._update_mode_option_widgets()
        self.mode_changed.emit(self.get_processing_mode())

    def _on_tempo_mode_changed(self, _index: int) -> None:
        is_manual = self.tempo_mode_combo.currentData() == TempoMode.FIXED_MANUAL.value
        self.custom_bpm_spin.setVisible(is_manual)
        self.custom_bpm_spin.setEnabled(self._controls_enabled and is_manual)

    def _mode_tooltip(self) -> str:
        mode = self.get_processing_mode()
        if mode == ProcessingMode.DETTATO.value:
            return t("main.mode.dettato_tooltip")
        if mode == ProcessingMode.PIANO_TRANSKUN.value:
            return t("main.mode.piano_transkun_tooltip")
        if mode == ProcessingMode.PIANO_TRANSKUN_V2_AUG.value:
            return t("main.mode.piano_transkun_v2_aug_tooltip")
        if mode == ProcessingMode.PIANO_ARIA_AMT.value:
            return t("main.mode.piano_aria_amt_tooltip")
        if mode == ProcessingMode.PIANO_BYTEDANCE_PEDAL.value:
            return t("main.mode.piano_bytedance_pedal_tooltip")
        return t("main.mode.smart_tooltip")

    def _mode_text(self) -> str:
        mode = self.get_processing_mode()
        if mode == ProcessingMode.DETTATO.value:
            return t("main.mode.dettato_desc")
        if mode == ProcessingMode.PIANO_TRANSKUN.value:
            return t("main.mode.piano_transkun_desc")
        if mode == ProcessingMode.PIANO_TRANSKUN_V2_AUG.value:
            return t("main.mode.piano_transkun_v2_aug_desc")
        if mode == ProcessingMode.PIANO_ARIA_AMT.value:
            return t("main.mode.piano_aria_amt_desc")
        if mode == ProcessingMode.PIANO_BYTEDANCE_PEDAL.value:
            return t("main.mode.piano_bytedance_pedal_desc")
        return t("main.mode.smart_muscriptor_desc")

    def _hint_text(self) -> str:
        mode = self.get_processing_mode()
        if mode == ProcessingMode.DETTATO.value:
            return t("main.mode.dettato_hint")
        if mode == ProcessingMode.PIANO_TRANSKUN.value:
            return t("main.mode.piano_transkun_hint")
        if mode == ProcessingMode.PIANO_TRANSKUN_V2_AUG.value:
            return t("main.mode.piano_transkun_v2_aug_hint")
        if mode == ProcessingMode.PIANO_ARIA_AMT.value:
            return t("main.mode.piano_aria_amt_hint")
        if mode == ProcessingMode.PIANO_BYTEDANCE_PEDAL.value:
            return t("main.mode.piano_bytedance_pedal_hint")
        return t("main.mode.smart_muscriptor_hint")

    def _refresh_labels(self):
        self.mode_combo.setToolTip(self._mode_tooltip())
        self.mode_desc_label.setText(self._mode_text())
        self.hint_label.setText(self._hint_text())

    def get_processing_mode(self) -> str:
        mode = self.mode_combo.currentData()
        if mode is None:
            raise RuntimeError("No processing mode is selected")
        return str(mode)

    def set_processing_mode(self, mode: str):
        index = self.mode_combo.findData(mode)
        if index < 0:
            raise ValueError(f"Unsupported processing mode: {mode!r}")
        self.mode_combo.setCurrentIndex(index)

    def get_muscriptor_instruments(self) -> list[str]:
        return self.muscriptor_instrument_selector.selected_instruments()

    def set_muscriptor_instruments(self, instruments: list[str]) -> None:
        self.muscriptor_instrument_selector.set_selected_instruments(instruments)

    def get_muscriptor_model(self) -> str:
        model_name = self.muscriptor_model_combo.currentData()
        if model_name is None:
            raise RuntimeError("No MuScriptor model size is selected")
        return str(model_name)

    def set_muscriptor_model(self, model_name: str) -> None:
        index = self.muscriptor_model_combo.findData(str(model_name).strip().lower())
        if index < 0:
            raise ValueError(f"Unsupported MuScriptor model size: {model_name!r}")
        self.muscriptor_model_combo.setCurrentIndex(index)

    def get_muscriptor_processing_chain(self) -> str:
        processing_chain = self.muscriptor_processing_chain_combo.currentData()
        if processing_chain is None:
            raise RuntimeError("No MuScriptor processing chain is selected")
        return str(processing_chain)

    def set_muscriptor_processing_chain(self, processing_chain: str) -> None:
        normalized = (
            str(processing_chain or MuscriptorProcessingChain.OFFICIAL.value).strip().lower()
        )
        index = self.muscriptor_processing_chain_combo.findData(normalized)
        if index < 0:
            raise ValueError(f"Unsupported MuScriptor processing chain: {processing_chain!r}")
        self.muscriptor_processing_chain_combo.setCurrentIndex(index)

    def get_tempo_mode(self) -> str:
        mode = self.tempo_mode_combo.currentData()
        if mode is None:
            raise RuntimeError("No tempo mode is selected")
        return str(mode)

    def set_tempo_mode(self, mode: str) -> None:
        normalized = str(mode or TempoMode.FIXED_AUTO.value).strip().lower()
        index = self.tempo_mode_combo.findData(normalized)
        if index < 0:
            raise ValueError(f"Unsupported tempo mode: {mode!r}")
        self.tempo_mode_combo.setCurrentIndex(index)
        self._on_tempo_mode_changed(index)

    def get_custom_bpm(self) -> float | None:
        if self.tempo_mode_combo.currentData() != TempoMode.FIXED_MANUAL.value:
            return None
        return float(self.custom_bpm_spin.value())

    def set_custom_bpm(self, bpm: float | None) -> None:
        is_custom = bpm is not None
        index = self.tempo_mode_combo.findData(
            TempoMode.FIXED_MANUAL.value if is_custom else TempoMode.FIXED_AUTO.value
        )
        if index < 0:
            raise RuntimeError("Tempo mode option was not populated")
        self.tempo_mode_combo.setCurrentIndex(index)
        if is_custom:
            self.custom_bpm_spin.setValue(float(bpm))
        self._on_tempo_mode_changed(index)

    def get_midi_track_mode(self) -> str:
        return MidiTrackMode.MULTI_TRACK.value

    def set_midi_track_mode(self, mode: str):
        # Kept as a no-op for older saved Config objects and tests that still call it.
        return None

    def _update_mode_option_widgets(self):
        mode = self.get_processing_mode()
        shows_muscriptor_instruments = mode == ProcessingMode.SMART.value
        self._muscriptor_model_row.setVisible(shows_muscriptor_instruments)
        self._muscriptor_processing_chain_row.setVisible(shows_muscriptor_instruments)
        self.muscriptor_instrument_selector.setVisible(shows_muscriptor_instruments)

        self.mode_combo.setEnabled(self._controls_enabled)
        self._mode_label.setEnabled(self._controls_enabled)
        self.muscriptor_model_combo.setEnabled(
            self._controls_enabled and shows_muscriptor_instruments
        )
        self._muscriptor_model_label.setEnabled(
            self._controls_enabled and shows_muscriptor_instruments
        )
        self.muscriptor_processing_chain_combo.setEnabled(
            self._controls_enabled and shows_muscriptor_instruments
        )
        self._muscriptor_processing_chain_label.setEnabled(
            self._controls_enabled and shows_muscriptor_instruments
        )
        self.muscriptor_instrument_selector.setEnabled(
            self._controls_enabled and shows_muscriptor_instruments
        )
        self.tempo_mode_combo.setEnabled(self._controls_enabled)
        self._tempo_label.setEnabled(self._controls_enabled)
        self._on_tempo_mode_changed(self.tempo_mode_combo.currentIndex())
        self._refresh_labels()

    def set_processing_controls_enabled(self, enabled: bool):
        self._controls_enabled = enabled
        self._update_mode_option_widgets()

    def get_track_layout(self) -> TrackLayout:
        return self._current_layout

    def set_track_layout(self, layout: TrackLayout):
        self._current_layout = layout

    def get_selected_tracks(self) -> dict:
        return {}

    def update_translations(self):
        self.setTitle(t("main.tracks.title"))
        self._mode_label.setText(t("main.mode.label") + ":")
        self._muscriptor_model_label.setText(t("main.engine.muscriptor_model_label") + ":")
        self._muscriptor_processing_chain_label.setText(
            t("main.engine.muscriptor_processing_chain_label") + ":"
        )
        self._tempo_label.setText(t("main.tempo.label") + ":")
        mode_labels = {
            ProcessingMode.SMART.value: "main.mode.smart",
            ProcessingMode.DETTATO.value: "main.mode.dettato",
            ProcessingMode.PIANO_TRANSKUN.value: "main.mode.piano_transkun",
            ProcessingMode.PIANO_TRANSKUN_V2_AUG.value: "main.mode.piano_transkun_v2_aug",
            ProcessingMode.PIANO_ARIA_AMT.value: "main.mode.piano_aria_amt",
            ProcessingMode.PIANO_BYTEDANCE_PEDAL.value: "main.mode.piano_bytedance_pedal",
        }
        for mode, translation_key in mode_labels.items():
            index = self.mode_combo.findData(mode)
            if index < 0:
                raise RuntimeError(f"Processing mode option was not populated: {mode!r}")
            self.mode_combo.setItemText(index, t(translation_key))
        model_labels = {
            MuscriptorModel.LARGE.value: "main.engine.muscriptor_models.large",
            MuscriptorModel.MEDIUM.value: "main.engine.muscriptor_models.medium",
            MuscriptorModel.SMALL.value: "main.engine.muscriptor_models.small",
        }
        for model_name, key in model_labels.items():
            index = self.muscriptor_model_combo.findData(model_name)
            if index < 0:
                raise RuntimeError(f"MuScriptor model option was not populated: {model_name!r}")
            self.muscriptor_model_combo.setItemText(index, t(key))
        processing_chain_labels = {
            MuscriptorProcessingChain.TELKNET.value: (
                "main.engine.muscriptor_processing_chains.telknet"
            ),
            MuscriptorProcessingChain.OFFICIAL.value: (
                "main.engine.muscriptor_processing_chains.official"
            ),
        }
        for processing_chain, key in processing_chain_labels.items():
            index = self.muscriptor_processing_chain_combo.findData(processing_chain)
            if index < 0:
                raise RuntimeError(
                    "MuScriptor processing chain option was not populated: " f"{processing_chain!r}"
                )
            self.muscriptor_processing_chain_combo.setItemText(index, t(key))
        tempo_mode_labels = {
            TempoMode.ADAPTIVE.value: "main.tempo.adaptive",
            TempoMode.FIXED_AUTO.value: "main.tempo.fixed_auto",
            TempoMode.FIXED_MANUAL.value: "main.tempo.fixed_manual",
        }
        for tempo_mode, key in tempo_mode_labels.items():
            index = self.tempo_mode_combo.findData(tempo_mode)
            if index < 0:
                raise RuntimeError(f"Tempo mode option was not populated: {tempo_mode!r}")
            self.tempo_mode_combo.setItemText(index, t(key))
        self.custom_bpm_spin.setToolTip(t("main.tempo.custom_tooltip"))
        self.tempo_mode_combo.setToolTip(t("main.tempo.mode_tooltip"))
        self.muscriptor_processing_chain_combo.setToolTip(
            t("main.engine.muscriptor_processing_chain_tooltip")
        )
        self.muscriptor_instrument_selector.update_translations()
        self._refresh_labels()
