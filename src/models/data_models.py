"""
音乐转MIDI应用的数据模型
"""

import logging
import math
from dataclasses import dataclass, field
from dataclasses import fields as dataclass_fields
from enum import Enum
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

logger = logging.getLogger(__name__)

# Standard MIDI stores one quarter-note duration in an unsigned 24-bit
# microsecond field.  Four BPM is the lowest practical one-decimal value that
# stays within that format; 400 BPM remains the product's upper editing bound.
MIN_MIDI_BPM = 4.0
MAX_MIDI_BPM = 400.0
# TelkNet's reviewed Beat This/MIDI contract deliberately uses a narrower
# range than the generic MIDI editor.  Keep the two ranges separate: editing
# an existing SMF can still use the full practical MIDI range, while source
# tempo detection and the user-facing generation modes fail closed at 30-300.
MIN_TEMPO_BPM = 30.0
MAX_TEMPO_BPM = 300.0


class TrackType(Enum):
    """音源分离后的音轨类型 (已弃用，请使用 InstrumentType)"""

    DRUMS = "drums"
    BASS = "bass"
    VOCALS = "vocals"
    OTHER = "other"


class InstrumentType(Enum):
    """乐器类型枚举"""

    PIANO = "piano"
    DRUMS = "drums"
    BASS = "bass"
    GUITAR = "guitar"
    VOCALS = "vocals"
    STRINGS = "strings"
    BRASS = "brass"  # 铜管乐器（小号、长号等）
    WOODWIND = "woodwind"  # 木管乐器（长笛、萨克斯等）
    SYNTH = "synth"  # 合成器
    ORGAN = "organ"  # 风琴
    HARP = "harp"  # 竖琴
    # 新增乐器类型（YourMT3+ 支持）
    PERCUSSION = "percussion"  # 非套鼓打击乐
    CHOIR = "choir"  # 合唱（区别于独唱）
    LEAD_SYNTH = "lead_synth"  # 主奏合成器
    PAD_SYNTH = "pad_synth"  # 铺底合成器
    # 层次化鼓分离
    KICK = "kick"  # 底鼓
    SNARE = "snare"  # 军鼓
    HIHAT = "hihat"  # 踩镲
    TOM = "tom"  # 嗵鼓
    CYMBAL = "cymbal"  # 镲片
    RIDE = "ride"  # 叮叮镲
    OTHER = "other"

    @classmethod
    def from_track_type(cls, track_type: TrackType) -> "InstrumentType":
        """从旧的 TrackType 转换"""
        mapping = {
            TrackType.DRUMS: cls.DRUMS,
            TrackType.BASS: cls.BASS,
            TrackType.VOCALS: cls.VOCALS,
            TrackType.OTHER: cls.OTHER,
        }
        return mapping.get(track_type, cls.OTHER)

    def to_program_number(self) -> int:
        """获取 General MIDI 音色编号"""
        programs = {
            InstrumentType.PIANO: 0,  # Acoustic Grand Piano
            InstrumentType.DRUMS: 0,  # 鼓使用通道10，不需要音色
            InstrumentType.BASS: 32,  # Acoustic Bass
            InstrumentType.GUITAR: 24,  # Acoustic Guitar (nylon)
            InstrumentType.VOCALS: 0,  # Acoustic Grand Piano
            InstrumentType.STRINGS: 48,  # String Ensemble 1
            InstrumentType.BRASS: 56,  # Trumpet
            InstrumentType.WOODWIND: 73,  # Flute
            InstrumentType.SYNTH: 80,  # Lead 1 (square)
            InstrumentType.ORGAN: 16,  # Drawbar Organ
            InstrumentType.HARP: 46,  # Orchestral Harp
            InstrumentType.PERCUSSION: 0,  # 打击乐使用通道10
            InstrumentType.CHOIR: 52,  # Choir Aahs
            InstrumentType.LEAD_SYNTH: 80,  # Lead 1
            InstrumentType.PAD_SYNTH: 88,  # Pad 1 (new age)
            InstrumentType.KICK: 0,  # 底鼓（通道10）
            InstrumentType.SNARE: 0,  # 军鼓（通道10）
            InstrumentType.HIHAT: 0,  # 踩镲（通道10）
            InstrumentType.TOM: 0,  # 嗵鼓（通道10）
            InstrumentType.CYMBAL: 0,  # 镲片（通道10）
            InstrumentType.RIDE: 0,  # 叮叮镲（通道10）
            InstrumentType.OTHER: 0,  # 默认钢琴
        }
        return programs.get(self, 0)

    def get_display_name(self, lang: str = "zh_CN") -> str:
        """获取显示名称"""
        names_zh = {
            InstrumentType.PIANO: "钢琴",
            InstrumentType.DRUMS: "鼓",
            InstrumentType.BASS: "贝斯",
            InstrumentType.GUITAR: "吉他",
            InstrumentType.VOCALS: "人声",
            InstrumentType.STRINGS: "弦乐",
            InstrumentType.BRASS: "铜管",
            InstrumentType.WOODWIND: "木管",
            InstrumentType.SYNTH: "合成器",
            InstrumentType.ORGAN: "风琴",
            InstrumentType.HARP: "竖琴",
            InstrumentType.PERCUSSION: "打击乐",
            InstrumentType.CHOIR: "合唱",
            InstrumentType.LEAD_SYNTH: "主奏合成器",
            InstrumentType.PAD_SYNTH: "铺底合成器",
            InstrumentType.KICK: "底鼓",
            InstrumentType.SNARE: "军鼓",
            InstrumentType.HIHAT: "踩镲",
            InstrumentType.TOM: "嗵鼓",
            InstrumentType.CYMBAL: "镲片",
            InstrumentType.RIDE: "叮叮镲",
            InstrumentType.OTHER: "其他",
        }
        names_en = {
            InstrumentType.PIANO: "Piano",
            InstrumentType.DRUMS: "Drums",
            InstrumentType.BASS: "Bass",
            InstrumentType.GUITAR: "Guitar",
            InstrumentType.VOCALS: "Vocals",
            InstrumentType.STRINGS: "Strings",
            InstrumentType.BRASS: "Brass",
            InstrumentType.WOODWIND: "Woodwind",
            InstrumentType.SYNTH: "Synth",
            InstrumentType.ORGAN: "Organ",
            InstrumentType.HARP: "Harp",
            InstrumentType.PERCUSSION: "Percussion",
            InstrumentType.CHOIR: "Choir",
            InstrumentType.LEAD_SYNTH: "Lead Synth",
            InstrumentType.PAD_SYNTH: "Pad Synth",
            InstrumentType.KICK: "Kick",
            InstrumentType.SNARE: "Snare",
            InstrumentType.HIHAT: "Hi-Hat",
            InstrumentType.TOM: "Tom",
            InstrumentType.CYMBAL: "Cymbal",
            InstrumentType.RIDE: "Ride",
            InstrumentType.OTHER: "Other",
        }
        if lang.startswith("zh"):
            return names_zh.get(self, self.value)
        return names_en.get(self, self.value)

    def get_stem_source(self) -> str:
        """获取该乐器对应的音源分离轨道来源"""
        # 音源分离模型只有这些轨道：drums, bass, vocals, guitar, piano, other
        # 其他乐器都来自 other 轨道
        direct_stems = {
            InstrumentType.DRUMS: "drums",
            InstrumentType.BASS: "bass",
            InstrumentType.VOCALS: "vocals",
            InstrumentType.GUITAR: "guitar",
            InstrumentType.PIANO: "piano",
        }
        return direct_stems.get(self, "other")


class ProcessingMode(Enum):
    """处理模式枚举"""

    SMART = "smart"  # 多乐器转写
    VOCAL_SPLIT = "vocal_split"  # 人声/伴奏分离，仅先输出 WAV
    SIX_STEM_SPLIT = "six_stem_split"  # 六声部分离，仅先输出 WAV
    PIANO_TRANSKUN = "piano_transkun"  # Transkun 钢琴专用转写
    PIANO_TRANSKUN_V2_AUG = "piano_transkun_v2_aug"  # TransKun V2 Aug 钢琴专用转写
    PIANO_ARIA_AMT = "piano_aria_amt"  # Aria-AMT 钢琴专用转写
    PIANO_BYTEDANCE_PEDAL = "piano_bytedance_pedal"  # ByteDance 带踏板钢琴转写
    PIANO = "piano"  # 已弃用，保留以兼容旧配置文件，等同于 SMART


class MultiInstrumentModel(Enum):
    """多乐器转写模型枚举。"""

    YOURMT3 = "yourmt3"
    MIROS = "miros"
    MUSCRIPTOR = "muscriptor"


DEFAULT_MULTI_INSTRUMENT_MODEL = MultiInstrumentModel.MUSCRIPTOR.value


class MuscriptorModel(Enum):
    """Official MuScriptor checkpoint sizes exposed as explicit choices."""

    SMALL = "small"
    MEDIUM = "medium"
    LARGE = "large"


class MuscriptorProcessingChain(Enum):
    """MuScriptor segment-state implementation used for one transcription."""

    OFFICIAL = "official"
    TELKNET = "telknet"


class TranscriptionBackend(Enum):
    """转写后端 stored in config/UI."""

    ARIA_AMT = "aria_amt"
    YOURMT3 = MultiInstrumentModel.YOURMT3.value
    MIROS = MultiInstrumentModel.MIROS.value
    MUSCRIPTOR = MultiInstrumentModel.MUSCRIPTOR.value


FIXED_TRANSCRIPTION_QUALITY = "best"


class MidiTrackMode(Enum):
    """YourMT3+ 精确乐器转写后的 MIDI 轨道布局。"""

    MULTI_TRACK = "multi_track"
    SINGLE_TRACK = "single_track"


class TempoMode(Enum):
    """How source tempo is represented in a newly generated MIDI file."""

    ADAPTIVE = "adaptive"
    FIXED_AUTO = "fixed_auto"
    FIXED_MANUAL = "fixed_manual"


class YourMT3Model(Enum):
    """Official YourMT3+ checkpoint / architecture modes exposed in the UI."""

    YMT3_PLUS = "ymt3_plus"
    YPTF_SINGLE_NOPS = "yptf_single_nops"
    YPTF_MULTI_PS = "yptf_multi_ps"
    YPTF_MOE_MULTI_NOPS = "yptf_moe_multi_nops"
    YPTF_MOE_MULTI_PS = "yptf_moe_multi_ps"
    LEGACY_MC13 = "mc13_256_all_cross_v6"


class ProcessingStage(Enum):
    """处理流水线中的阶段"""

    PREPROCESSING = "preprocessing"
    SEPARATION = "separation"
    TRANSCRIPTION = "transcription"
    VOCAL_TRANSCRIPTION = "vocal_transcription"
    SYNTHESIS = "synthesis"
    COMPLETE = "complete"


@dataclass
class NoteEvent:
    """表示一个MIDI音符事件"""

    pitch: int  # MIDI音高 (0-127)
    start_time: float  # 开始时间（秒）
    end_time: float  # 结束时间（秒）
    velocity: int = 80  # 音符力度 (0-127)
    program: int = 0  # GM 程序号 (0-127)，用于精确乐器识别

    @property
    def duration(self) -> float:
        """音符持续时间（秒）"""
        return self.end_time - self.start_time


@dataclass
class PedalEvent:
    """表示一个踏板事件（延音踏板或柔音踏板）"""

    start_time: float  # 踩下时间（秒）
    end_time: float  # 抬起时间（秒）
    pedal_type: str = "sustain"  # "sustain" (CC64) 或 "soft" (CC67)

    @property
    def duration(self) -> float:
        """踏板持续时间（秒）"""
        return self.end_time - self.start_time


@dataclass
class BeatInfo:
    """节拍和速度信息"""

    bpm: float  # 每分钟节拍数
    beat_times: List[float] = field(default_factory=list)  # 所有节拍时间
    downbeats: Optional[List[float]] = None  # 重拍时间
    # None means Beat This could not establish a reliable meter; MIDI export
    # must then remove placeholder meter events instead of inventing 4/4.
    time_signature: Optional[Tuple[int, int]] = None
    # 变速点列表 [(秒, BPM), ...]，按时间升序且首点为 0 秒；空或单点表示恒速
    tempo_map: List[Tuple[float, float]] = field(default_factory=list)
    # 自定义目标 BPM 启用时保存自动识别的原曲 BPM，供实际变速与预览对齐。
    source_bpm: Optional[float] = None

    # None is legacy/unknown evidence, never an implicit successful validation.
    fixed_tempo_reliable: Optional[bool] = None
    tempo_warning: Optional[str] = None

    @property
    def is_variable_tempo(self) -> bool:
        return len(self.tempo_map) >= 2

    @property
    def bpm_display(self) -> str:
        """恒速显示单一 BPM，变速显示最小-最大范围。"""
        if self.is_variable_tempo:
            bpms = [bpm for _, bpm in self.tempo_map]
            return f"{min(bpms):.1f}–{max(bpms):.1f}"
        return f"{self.bpm:.1f}"


@dataclass
class TrackConfig:
    """单个轨道的配置"""

    id: str  # 轨道ID，如 "piano_1", "drums"
    instrument: InstrumentType  # 乐器类型
    name: str  # 显示名称
    enabled: bool = True  # 是否启用
    midi_channel: int = 0  # MIDI通道 (0-15)
    program: Optional[int] = None  # General MIDI 音色编号，None 表示自动选择
    source: str = "original"  # 分离轨道来源 (original, vocals, accompaniment, guitar, other)

    def __post_init__(self):
        # 自动设置默认音色编号（仅当未显式指定时）
        if self.program is None:
            self.program = self.instrument.to_program_number()
        # 验证 MIDI 通道范围
        if not (0 <= self.midi_channel <= 15):
            logger.warning(f"MIDI 通道 {self.midi_channel} 超出范围 0-15，重置为 0")
            self.midi_channel = 0
        # 验证程序号范围
        if self.program is not None and not (0 <= self.program <= 127):
            logger.warning(f"GM 程序号 {self.program} 超出范围 0-127，重置为 0")
            self.program = 0
        # 鼓轨道固定使用通道9（GM标准）
        if self.instrument == InstrumentType.DRUMS:
            self.midi_channel = 9


@dataclass
class TrackLayout:
    """轨道布局配置"""

    mode: ProcessingMode
    tracks: List[TrackConfig] = field(default_factory=list)

    @classmethod
    def default_piano(cls, count: int = 2) -> "TrackLayout":
        """创建钢琴模式轨道布局（支持1-4轨道自适应分离）

        轨道分配策略：
        - 1 轨道：不分离，全部为钢琴声部
        - 2 轨道：分离为钢琴（伴奏）+ 钢琴（人声）
        - 3 轨道：分离为钢琴（伴奏）+ 钢琴（人声）+ 钢琴（其他）
        - 4 轨道：分离为钢琴（伴奏）+ 钢琴（人声）+ 钢琴（吉他）+ 钢琴（其他）
        """
        count = max(1, min(count, 4))  # 限制为 1-4

        PIANO_TRACK_TEMPLATES = {
            1: [{"id": "piano_full", "name": "钢琴", "source": "original"}],
            2: [
                {"id": "piano_accompaniment", "name": "钢琴（伴奏）", "source": "accompaniment"},
                {"id": "piano_vocals", "name": "钢琴（人声）", "source": "vocals"},
            ],
            3: [
                {"id": "piano_accompaniment", "name": "钢琴（伴奏）", "source": "accompaniment"},
                {"id": "piano_vocals", "name": "钢琴（人声）", "source": "vocals"},
                {"id": "piano_other", "name": "钢琴（其他）", "source": "other"},
            ],
            4: [
                {"id": "piano_accompaniment", "name": "钢琴（伴奏）", "source": "accompaniment"},
                {"id": "piano_vocals", "name": "钢琴（人声）", "source": "vocals"},
                {"id": "piano_guitar", "name": "钢琴（吉他）", "source": "guitar"},
                {"id": "piano_other", "name": "钢琴（其他）", "source": "other"},
            ],
        }

        template = PIANO_TRACK_TEMPLATES[count]
        tracks = []
        for i, t in enumerate(template):
            tracks.append(
                TrackConfig(
                    id=t["id"],
                    instrument=InstrumentType.PIANO,
                    name=t["name"],
                    enabled=True,
                    midi_channel=i,
                    program=0,  # Acoustic Grand Piano
                    source=t["source"],
                )
            )
        return cls(mode=ProcessingMode.SMART, tracks=tracks)

    @classmethod
    def from_detected_instruments(cls, instruments: List[InstrumentType]) -> "TrackLayout":
        """从检测到的乐器列表创建轨道布局"""
        tracks = []
        channel = 0
        for i, inst in enumerate(instruments):
            if inst == InstrumentType.DRUMS:
                midi_channel = 9  # 鼓固定使用通道9
            else:
                midi_channel = channel
                channel += 1
                if channel == 9:
                    channel = 10  # 跳过鼓通道

            tracks.append(
                TrackConfig(
                    id=f"{inst.value}_{i + 1}",
                    instrument=inst,
                    name=inst.get_display_name(),
                    enabled=True,
                    midi_channel=midi_channel,
                    program=inst.to_program_number(),
                )
            )
        return cls(mode=ProcessingMode.SMART, tracks=tracks)

    def get_enabled_tracks(self) -> List[TrackConfig]:
        """获取所有启用的轨道"""
        return [t for t in self.tracks if t.enabled]

    def to_dict(self) -> Dict[str, Any]:
        """转换为字典"""
        return {
            "mode": self.mode.value,
            "tracks": [
                {
                    "id": t.id,
                    "instrument": t.instrument.value,
                    "name": t.name,
                    "enabled": t.enabled,
                    "midi_channel": t.midi_channel,
                    "program": t.program,
                    "source": t.source,
                }
                for t in self.tracks
            ],
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "TrackLayout":
        """从字典创建"""
        mode_str = data.get("mode", "smart")
        # 兼容旧配置：piano 模式已弃用，映射到 smart
        if mode_str == "piano":
            mode_str = "smart"
        try:
            mode = ProcessingMode(mode_str)
        except ValueError:
            mode = ProcessingMode.SMART
        tracks = []
        for t in data.get("tracks", []):
            try:
                instrument = InstrumentType(t["instrument"])
            except (ValueError, KeyError):
                logger.warning(f"未知乐器类型 '{t.get('instrument')}', 回退为 OTHER")
                instrument = InstrumentType.OTHER
            tracks.append(
                TrackConfig(
                    id=t["id"],
                    instrument=instrument,
                    name=t["name"],
                    enabled=t.get("enabled", True),
                    midi_channel=t.get("midi_channel", 0),
                    program=t.get("program"),
                    source=t.get("source", "original"),
                )
            )
        return cls(mode=mode, tracks=tracks)


@dataclass
class Track:
    """表示一个分离的音轨"""

    type: TrackType
    audio_path: str  # 分离音频文件路径
    notes: List[NoteEvent] = field(default_factory=list)

    @property
    def note_count(self) -> int:
        return len(self.notes)


@dataclass
class ProcessingProgress:
    """处理过程中的进度信息"""

    stage: ProcessingStage  # 当前处理阶段
    stage_progress: float  # 当前阶段进度 (0-1)
    overall_progress: float  # 总体进度 (0-1)
    message: str  # 状态消息
    bpm_display: Optional[str] = None  # 节拍检测完成后的 BPM 显示文本
    source_bpm: Optional[float] = None  # 自动识别的原曲 BPM
    target_bpm: Optional[float] = None  # 当前转换/导出的目标 BPM
    note_preview: Optional[dict] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "stage": self.stage.value,
            "stage_progress": self.stage_progress,
            "overall_progress": self.overall_progress,
            "message": self.message,
            "bpm_display": self.bpm_display,
            "source_bpm": self.source_bpm,
            "target_bpm": self.target_bpm,
            **({"note_preview": self.note_preview} if self.note_preview is not None else {}),
        }


@dataclass
class ProcessingResult:
    """完整处理流水线的结果"""

    midi_path: str  # 输出MIDI文件路径
    tracks: List[Track] = field(default_factory=list)
    beat_info: Optional[BeatInfo] = None
    processing_time: float = 0.0  # 总处理时间（秒）
    total_notes: int = 0  # 转写的总音符数
    vocal_midi_path: Optional[str] = None  # 人声MIDI文件路径（人声分离模式）
    accompaniment_midi_path: Optional[str] = None  # 伴奏MIDI文件路径（人声分离模式）
    separated_audio: Optional[Dict[str, str]] = (
        None  # 分离后的音频路径；键为 vocals/accompaniment 或六个 stem 名
    )
    stem_midi_paths: Optional[Dict[str, str]] = None  # 多 stem 模式下每个 stem 的 MIDI 路径
    merged_midi_path: Optional[str] = None  # 合并 MIDI 路径（人声分离可选合并）

    transcription_backend: Optional[str] = None
    selected_instruments: List[str] = field(default_factory=list)
    detected_instruments: List[str] = field(default_factory=list)


@dataclass
class Config:
    """应用配置"""

    # 常规设置
    language: str = "zh_CN"
    theme: str = "dark"

    # 处理设置
    use_gpu: bool = True
    gpu_device: int = 0

    # 七种处理模式：三个多乐器流程 + 四个固定钢琴专用流程
    processing_mode: str = "smart"
    # vocal_split 模式：是否额外输出人声+伴奏合并 MIDI
    vocal_split_merge_midi: bool = False
    # TelkNet v12 shared tempo contract. Automatic fixed BPM is the default;
    # adaptive and manual fixed BPM are explicit user choices.
    tempo_mode: str = TempoMode.FIXED_AUTO.value
    # Deprecated compatibility mirror.  Production decisions use tempo_mode.
    enable_tempo_map: bool = False
    # 转写引擎设置
    transcription_backend: str = DEFAULT_MULTI_INSTRUMENT_MODEL
    multi_instrument_model: str = DEFAULT_MULTI_INSTRUMENT_MODEL
    use_precise_instruments: bool = True  # 使用精确 GM 程序号（128种乐器）
    preserve_all_notes: bool = True  # 保留所有音符
    midi_track_mode: str = MidiTrackMode.MULTI_TRACK.value  # multi_track / single_track
    yourmt3_model: str = YourMT3Model.YPTF_MOE_MULTI_NOPS.value
    muscriptor_model: str = MuscriptorModel.LARGE.value
    # OFFICIAL is the product default. TELKNET keeps the explicit downstream
    # segment-boundary continuity repair available for opt-in A/B comparison.
    muscriptor_processing_chain: str = MuscriptorProcessingChain.OFFICIAL.value
    # Empty means official MuScriptor auto-detection. Non-empty is a hard
    # decode-time allow-list and must never be treated as a display-only hint.
    muscriptor_instruments: List[str] = field(default_factory=list)
    # Only FIXED_MANUAL accepts a value.  Legacy Config(custom_bpm=...) inputs
    # are promoted to FIXED_MANUAL during validation.
    custom_bpm: Optional[float] = None

    # MIDI设置
    ticks_per_beat: int = 480
    default_velocity: int = 80

    # MIDI后处理设置
    quantize_notes: bool = True  # 音符量化
    quantize_grid: str = "1/32"  # 量化网格：从1/16改为1/32，更精细
    remove_duplicates: bool = True  # 去除重复音符
    velocity_smoothing: bool = True  # 力度平滑
    max_polyphony: int = 40  # 最大复音数：从25提高到40，更好支持钢琴
    aggressive_post_processing: bool = (
        False  # False = 轻量后处理（保留更多音符），True = 激进后处理（更简化）
    )

    # 输出设置
    output_dir: str = ""
    save_separated_tracks: bool = True

    def __post_init__(self):
        self.validate()

    def validate(self) -> None:
        """Normalize and validate mutable configuration before each processing run."""
        raw_tempo_mode = (
            str(
                getattr(self, "tempo_mode", TempoMode.FIXED_AUTO.value)
                or TempoMode.FIXED_AUTO.value
            )
            .strip()
            .lower()
        )
        valid_tempo_modes = {mode.value for mode in TempoMode}
        if raw_tempo_mode not in valid_tempo_modes:
            raise ValueError(f"invalid tempo_mode: {raw_tempo_mode!r}")
        mode = str(getattr(self, "processing_mode", "") or "").strip().lower()
        valid_modes = {
            ProcessingMode.SMART.value,
            ProcessingMode.VOCAL_SPLIT.value,
            ProcessingMode.SIX_STEM_SPLIT.value,
            ProcessingMode.PIANO_TRANSKUN.value,
            ProcessingMode.PIANO_TRANSKUN_V2_AUG.value,
            ProcessingMode.PIANO_ARIA_AMT.value,
            ProcessingMode.PIANO_BYTEDANCE_PEDAL.value,
        }
        if mode == ProcessingMode.PIANO.value:
            mode = ProcessingMode.SMART.value
        elif mode not in valid_modes:
            raise ValueError(f"invalid processing_mode: {self.processing_mode!r}")
        self.processing_mode = mode

        valid_multi_models = {model.value for model in MultiInstrumentModel}
        valid_backends = {backend.value for backend in TranscriptionBackend}

        normalized_backend = str(getattr(self, "transcription_backend", "") or "").strip().lower()
        normalized_multi_model = (
            str(getattr(self, "multi_instrument_model", "") or "").strip().lower()
        )

        if normalized_backend not in valid_backends:
            raise ValueError(f"invalid transcription_backend: {self.transcription_backend!r}")

        multi_instrument_modes = {
            ProcessingMode.SMART.value,
            ProcessingMode.VOCAL_SPLIT.value,
            ProcessingMode.SIX_STEM_SPLIT.value,
        }
        if mode in multi_instrument_modes and normalized_backend not in valid_multi_models:
            raise ValueError(
                f"processing_mode={mode!r} requires transcription_backend to be "
                f"one of {sorted(valid_multi_models)!r}, got {normalized_backend!r}"
            )

        if normalized_backend == TranscriptionBackend.ARIA_AMT.value:
            # Legacy fixed-piano configs used the route-specific engine name as the
            # global backend.  The processing mode still selects Aria-AMT; retain
            # the saved multi-instrument choice for controls shared across modes.
            if normalized_multi_model not in valid_multi_models:
                raise ValueError(f"invalid multi_instrument_model: {self.multi_instrument_model!r}")
            normalized_backend = normalized_multi_model
        elif normalized_backend in valid_multi_models:
            normalized_multi_model = normalized_backend
        elif normalized_multi_model not in valid_multi_models:
            raise ValueError(f"invalid multi_instrument_model: {self.multi_instrument_model!r}")

        self.transcription_backend = normalized_backend
        self.multi_instrument_model = normalized_multi_model

        valid_track_modes = {mode.value for mode in MidiTrackMode}
        normalized_track_mode = str(getattr(self, "midi_track_mode", "") or "").strip().lower()
        if normalized_track_mode not in valid_track_modes:
            raise ValueError(f"invalid midi_track_mode: {self.midi_track_mode!r}")
        self.midi_track_mode = normalized_track_mode

        valid_yourmt3_models = {model.value for model in YourMT3Model}
        normalized_yourmt3_model = str(getattr(self, "yourmt3_model", "") or "").strip().lower()
        if normalized_yourmt3_model not in valid_yourmt3_models:
            raise ValueError(f"invalid yourmt3_model: {self.yourmt3_model!r}")
        self.yourmt3_model = normalized_yourmt3_model

        valid_muscriptor_models = {model.value for model in MuscriptorModel}
        normalized_muscriptor_model = (
            str(getattr(self, "muscriptor_model", "") or "").strip().lower()
        )
        if normalized_muscriptor_model not in valid_muscriptor_models:
            raise ValueError(f"invalid muscriptor_model: {self.muscriptor_model!r}")
        self.muscriptor_model = normalized_muscriptor_model

        valid_muscriptor_chains = {chain.value for chain in MuscriptorProcessingChain}
        normalized_muscriptor_chain = (
            str(
                getattr(
                    self,
                    "muscriptor_processing_chain",
                    MuscriptorProcessingChain.OFFICIAL.value,
                )
                or MuscriptorProcessingChain.OFFICIAL.value
            )
            .strip()
            .lower()
        )
        if normalized_muscriptor_chain not in valid_muscriptor_chains:
            raise ValueError(
                "invalid muscriptor_processing_chain: " f"{self.muscriptor_processing_chain!r}"
            )
        self.muscriptor_processing_chain = normalized_muscriptor_chain

        custom_bpm = getattr(self, "custom_bpm", None)
        if custom_bpm is None or custom_bpm == "":
            self.custom_bpm = None
        else:
            normalized_bpm = float(custom_bpm)
            if (
                not math.isfinite(normalized_bpm)
                or not MIN_TEMPO_BPM <= normalized_bpm <= MAX_TEMPO_BPM
            ):
                raise ValueError(
                    f"custom_bpm must be between {MIN_TEMPO_BPM:g} and "
                    f"{MAX_TEMPO_BPM:g} BPM, got {custom_bpm!r}"
                )
            self.custom_bpm = normalized_bpm

        # Old callers expressed manual mode solely by setting custom_bpm.
        # Preserve that explicit intent without making the new default manual.
        if self.custom_bpm is not None and raw_tempo_mode == TempoMode.FIXED_AUTO.value:
            raw_tempo_mode = TempoMode.FIXED_MANUAL.value
        elif (
            bool(getattr(self, "enable_tempo_map", False))
            and raw_tempo_mode == TempoMode.FIXED_AUTO.value
        ):
            raw_tempo_mode = TempoMode.ADAPTIVE.value
        if raw_tempo_mode == TempoMode.FIXED_MANUAL.value and self.custom_bpm is None:
            raise ValueError("fixed_manual tempo_mode requires custom_bpm")
        if raw_tempo_mode != TempoMode.FIXED_MANUAL.value and self.custom_bpm is not None:
            raise ValueError("custom_bpm is only valid for fixed_manual tempo_mode")
        self.tempo_mode = raw_tempo_mode
        self.enable_tempo_map = raw_tempo_mode == TempoMode.ADAPTIVE.value

        from src.models.muscriptor_instruments import validate_muscriptor_instruments

        self.muscriptor_instruments = validate_muscriptor_instruments(
            getattr(self, "muscriptor_instruments", [])
        )

    def get_effective_multi_instrument_model(self) -> str:
        backend = str(getattr(self, "transcription_backend", "") or "").strip().lower()
        valid_multi_models = {model.value for model in MultiInstrumentModel}
        if backend in valid_multi_models:
            return backend

        multi_model = str(getattr(self, "multi_instrument_model", "") or "").strip().lower()
        if multi_model in valid_multi_models:
            return multi_model

        raise ValueError(
            "invalid multi-instrument backend configuration: "
            f"transcription_backend={self.transcription_backend!r}, "
            f"multi_instrument_model={self.multi_instrument_model!r}"
        )

    def to_dict(self) -> Dict[str, Any]:
        return {
            "language": self.language,
            "theme": self.theme,
            "use_gpu": self.use_gpu,
            "gpu_device": self.gpu_device,
            "processing_mode": self.processing_mode,
            "multi_instrument_model": self.multi_instrument_model,
            "transcription_backend": self.transcription_backend,
            "vocal_split_merge_midi": self.vocal_split_merge_midi,
            "tempo_mode": self.tempo_mode,
            "enable_tempo_map": self.enable_tempo_map,
            "use_precise_instruments": self.use_precise_instruments,
            "preserve_all_notes": self.preserve_all_notes,
            "midi_track_mode": self.midi_track_mode,
            "yourmt3_model": self.yourmt3_model,
            "muscriptor_model": self.muscriptor_model,
            "muscriptor_processing_chain": self.muscriptor_processing_chain,
            "muscriptor_instruments": list(self.muscriptor_instruments),
            "custom_bpm": self.custom_bpm,
            "ticks_per_beat": self.ticks_per_beat,
            "default_velocity": self.default_velocity,
            "quantize_notes": self.quantize_notes,
            "quantize_grid": self.quantize_grid,
            "remove_duplicates": self.remove_duplicates,
            "velocity_smoothing": self.velocity_smoothing,
            "max_polyphony": self.max_polyphony,
            "aggressive_post_processing": self.aggressive_post_processing,
            "output_dir": self.output_dir,
            "save_separated_tracks": self.save_separated_tracks,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "Config":
        data = dict(data)
        if "tempo_mode" not in data:
            if data.get("custom_bpm") not in (None, ""):
                data["tempo_mode"] = TempoMode.FIXED_MANUAL.value
            elif bool(data.get("enable_tempo_map", False)):
                data["tempo_mode"] = TempoMode.ADAPTIVE.value
            else:
                data["tempo_mode"] = TempoMode.FIXED_AUTO.value
        if "transcription_backend" not in data and "multi_instrument_model" in data:
            data["transcription_backend"] = data["multi_instrument_model"]
        if "multi_instrument_model" not in data:
            backend = str(data.get("transcription_backend", "") or "").strip().lower()
            if backend in {model.value for model in MultiInstrumentModel}:
                data["multi_instrument_model"] = backend
        valid_fields = {f.name for f in dataclass_fields(cls)}
        return cls(**{k: v for k, v in data.items() if k in valid_fields})


@dataclass
class Project:
    """表示一个转换项目"""

    input_path: str  # 输入音频文件路径
    output_dir: str  # 输出目录
    config: Config = field(default_factory=Config)
    result: Optional[ProcessingResult] = None

    @property
    def input_filename(self) -> str:
        return Path(self.input_path).stem

    @property
    def is_complete(self) -> bool:
        return self.result is not None
