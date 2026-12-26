"""ByteDance pedal-aware piano transcription wrapper."""

from __future__ import annotations

import importlib
import importlib.util
import logging
import os
from importlib import metadata
from pathlib import Path
from typing import Callable, Optional

from src.i18n.translator import Translator
from src.models.data_models import Config
from src.utils.artifact_identity import validate_file_identity
from src.utils.gpu_utils import (
    clear_gpu_memory,
    ensure_accelerator_runtime_compatibility,
    ensure_cuda_runtime_compatibility,
    ensure_module_on_device,
    get_device,
    rewrite_cuda_runtime_error,
)
from src.utils.midi_output import (
    clip_midi_to_duration,
    publish_midi_output,
    remove_temporary_midi,
    unique_midi_temp_path,
)
from src.utils.runtime_paths import get_bytedance_piano_dir
from src.core.transcription_stream import piano_notes_payload, snapshot_event

logger = logging.getLogger(__name__)

BYTEDANCE_PIANO_CHECKPOINT_NAME = "note_F1=0.9677_pedal_F1=0.9186.pth"
BYTEDANCE_PIANO_CHECKPOINT_URL = (
    "https://zenodo.org/record/4034264/files/"
    "CRNN_note_F1%3D0.9677_pedal_F1%3D0.9186.pth?download=1"
)
BYTEDANCE_PIANO_PACKAGE_NAME = "piano-transcription-inference"
BYTEDANCE_PIANO_PACKAGE_VERSION = "0.0.6"
BYTEDANCE_PIANO_CHECKPOINT_SIZE = 171_966_578
BYTEDANCE_PIANO_CHECKPOINT_SHA256 = (
    "c3fa9730725bf4a762f1c14bc80cd5986eacda01b026f5a4a2525cd607876141"
)
# Compatibility alias for callers that previously used a minimum-size threshold.
BYTEDANCE_PIANO_MIN_CHECKPOINT_BYTES = BYTEDANCE_PIANO_CHECKPOINT_SIZE


def _create_bytedance_transcriptor(module, checkpoint_path: Path, device: str):
    """Construct the pinned upstream runtime without its CUDA-only device branch."""

    if not device.startswith("xpu"):
        return module.PianoTranscription(
            device=device,
            checkpoint_path=str(checkpoint_path),
        )

    import torch
    from piano_transcription_inference import config as upstream_config
    from piano_transcription_inference.models import Note_pedal

    # piano-transcription-inference 0.0.6 treats every non-CUDA device as CPU
    # and only moves/wraps the model when the device string contains "cuda".
    # Reproduce its fixed constructor state exactly, but load the model onto the
    # native XPU without CUDA DataParallel or a misleading CPU inference path.
    transcriptor = module.PianoTranscription.__new__(module.PianoTranscription)
    transcriptor.segment_samples = 16000 * 10
    transcriptor.frames_per_second = upstream_config.frames_per_second
    transcriptor.classes_num = upstream_config.classes_num
    transcriptor.onset_threshold = 0.3
    transcriptor.offset_threshod = 0.3
    transcriptor.frame_threshold = 0.1
    transcriptor.pedal_offset_threshold = 0.2

    transcriptor.model = Note_pedal(
        frames_per_second=transcriptor.frames_per_second,
        classes_num=transcriptor.classes_num,
    )
    checkpoint = torch.load(str(checkpoint_path), map_location="cpu")
    try:
        if not isinstance(checkpoint, dict) or "model" not in checkpoint:
            raise RuntimeError("ByteDance Piano checkpoint 缺少 model state_dict")
        transcriptor.model.load_state_dict(checkpoint["model"], strict=False)
    finally:
        del checkpoint
    transcriptor.model.to(device)
    ensure_module_on_device(
        transcriptor.model,
        device,
        "ByteDance Piano model",
    )
    logger.info("ByteDance Piano model loaded for native inference on %s", device)
    return transcriptor


def validate_bytedance_piano_checkpoint(path: Path) -> Path:
    """Require the exact official ByteDance piano checkpoint artifact."""

    return validate_file_identity(
        path,
        expected_size=BYTEDANCE_PIANO_CHECKPOINT_SIZE,
        expected_sha256=BYTEDANCE_PIANO_CHECKPOINT_SHA256,
        label="ByteDance Piano checkpoint",
    )


class ByteDancePianoTranscriber:
    """Run ByteDance's piano transcription model and keep pedal CC events."""

    def __init__(
        self,
        config: Optional[Config] = None,
        checkpoint_path: Optional[Path] = None,
    ):
        self.config = config or Config()
        if checkpoint_path is None:
            checkpoint_path = self.default_checkpoint_path()
        self.checkpoint_path = Path(checkpoint_path)
        self._cancelled = False
        self._translator = Translator(getattr(self.config, "language", Translator.DEFAULT_LANGUAGE))

    def _pt(self, key: str, **kwargs) -> str:
        return self._translator.t(key, **kwargs)

    @staticmethod
    def default_checkpoint_path() -> Path:
        return get_bytedance_piano_dir() / BYTEDANCE_PIANO_CHECKPOINT_NAME

    @staticmethod
    def is_available() -> bool:
        return ByteDancePianoTranscriber.get_unavailable_reason() == ""

    @staticmethod
    def get_unavailable_reason() -> str:
        try:
            if importlib.util.find_spec("piano_transcription_inference") is None:
                return (
                    "ByteDance Piano 未安装。安装命令："
                    "python -m pip install piano-transcription-inference==0.0.6 "
                    'audioread==3.1.0 "torchlibrosa>=0.1.0,<0.2" "matplotlib>=3.7.0,<4"'
                )

            try:
                installed_version = metadata.version(BYTEDANCE_PIANO_PACKAGE_NAME)
            except metadata.PackageNotFoundError:
                return "ByteDance Piano 安装信息缺失，无法验证包版本"
            if installed_version != BYTEDANCE_PIANO_PACKAGE_VERSION:
                return (
                    "ByteDance Piano 包版本不匹配："
                    f"需要 {BYTEDANCE_PIANO_PACKAGE_VERSION}，当前 {installed_version}。"
                    "修复命令：python -m pip install --force-reinstall "
                    "piano-transcription-inference==0.0.6"
                )

            # The upstream package imports matplotlib.pyplot at module import time.
            # Use a non-interactive backend so PyInstaller builds do not need a GUI backend.
            os.environ.setdefault("MPLBACKEND", "Agg")
            importlib.import_module("piano_transcription_inference")
            return ""
        except (ImportError, ModuleNotFoundError) as exc:
            return (
                f"ByteDance Piano 运行依赖缺失：{exc}。安装命令："
                "python -m pip install piano-transcription-inference==0.0.6 "
                'audioread==3.1.0 "torchlibrosa>=0.1.0,<0.2" "matplotlib>=3.7.0,<4"'
            )
        except Exception as exc:
            return f"ByteDance Piano 后端导入失败: {exc}"

    def is_model_available(self) -> bool:
        try:
            validate_bytedance_piano_checkpoint(self.checkpoint_path)
            return True
        except (OSError, RuntimeError):
            return False

    def cancel(self) -> None:
        self._cancelled = True

    def _check_cancelled(self) -> None:
        if self._cancelled:
            raise InterruptedError("ByteDance Piano 转写处理已取消")

    def _resolve_runtime_device(self) -> str:
        preferred = get_device(self.config.use_gpu, self.config.gpu_device)
        if preferred.startswith("cuda"):
            ensure_cuda_runtime_compatibility(preferred)
            return "cuda"
        if preferred.startswith("xpu"):
            ensure_accelerator_runtime_compatibility(preferred)
            return preferred
        if preferred == "cpu":
            return "cpu"
        raise RuntimeError(
            "ByteDance Piano 当前仅支持 CPU、CUDA 或 Intel XPU，"
            f"检测到不受支持的设备 {preferred}。"
        )

    @staticmethod
    def _format_missing_output_error(input_path: Path, out_path: Path, device: str) -> str:
        lines = [
            "ByteDance Piano 未生成 MIDI 输出",
            f"输入音频: {input_path.resolve()}",
            f"期望输出: {out_path.resolve()}",
            f"输出目录: {out_path.parent.resolve()}",
            f"运行设备: {device}",
        ]
        if out_path.parent.exists():
            midi_candidates = sorted(
                candidate.resolve()
                for candidate in out_path.parent.glob("*.mid")
                if candidate.is_file()
            )
            if midi_candidates:
                lines.append("输出目录中的 MIDI 文件:")
                lines.extend(f"  {candidate}" for candidate in midi_candidates[:12])
                if len(midi_candidates) > 12:
                    lines.append(f"  ... 另外 {len(midi_candidates) - 12} 个")
            else:
                lines.append("输出目录中未发现 .mid 文件")
        else:
            lines.append("输出目录不存在")
        return "\n".join(lines)

    def _format_missing_checkpoint_error(self) -> str:
        return "\n".join(
            [
                "ByteDance Piano checkpoint 缺失或不完整。",
                f"期望文件名: {BYTEDANCE_PIANO_CHECKPOINT_NAME}",
                f"期望大小: {BYTEDANCE_PIANO_CHECKPOINT_SIZE} bytes",
                f"期望 SHA-256: {BYTEDANCE_PIANO_CHECKPOINT_SHA256}",
                f"当前检查路径: {self.checkpoint_path.resolve()}",
                "checkpoint 需要保留上面的原始文件名；matplotlib.pth 不是有效名称。",
                "matplotlib 是单独安装的 Python 依赖，与模型文件无关。",
                "资源准备命令：python download_bytedance_piano_model.py",
            ]
        )

    def transcribe(
        self,
        audio_path: str,
        output_path: str,
        progress_callback: Optional[Callable[[float, str], None]] = None,
    ) -> str:
        input_path = Path(audio_path)
        out_path = Path(output_path)
        out_path.parent.mkdir(parents=True, exist_ok=True)

        if not self.is_available():
            raise RuntimeError(self.get_unavailable_reason())
        if not self.is_model_available():
            raise RuntimeError(self._format_missing_checkpoint_error())

        self._check_cancelled()
        device = self._resolve_runtime_device()
        logger.info("Running ByteDance Piano transcription on %s: %s", device, input_path)

        if progress_callback:
            progress_callback(0.05, self._pt("progress.loading_bytedance_piano", device=device))

        temp_output_path = unique_midi_temp_path(out_path, "bytedance-piano")
        try:
            os.environ.setdefault("MPLBACKEND", "Agg")
            module = importlib.import_module("piano_transcription_inference")
            import librosa

            audio, _sample_rate = librosa.load(
                str(input_path),
                sr=module.sample_rate,
                mono=True,
            )
            audio_duration_seconds = len(audio) / float(module.sample_rate)
            self._check_cancelled()

            if progress_callback:
                progress_callback(0.20, self._pt("progress.running_bytedance_piano"))

            transcriptor = _create_bytedance_transcriptor(
                module,
                self.checkpoint_path,
                device,
            )
            self._check_cancelled()
            event_callback = getattr(self, "_event_callback", None)
            if event_callback is None:
                transcriptor.transcribe(audio, str(temp_output_path))
            else:
                import numpy as np
                import torch
                from piano_transcription_inference.pytorch_utils import move_data_to_device
                from piano_transcription_inference.utilities import (
                    RegressionPostProcessor,
                    write_events_to_midi,
                )

                framed_audio = audio[None, :]
                audio_len = framed_audio.shape[1]
                pad_len = (
                    int(np.ceil(audio_len / transcriptor.segment_samples))
                    * transcriptor.segment_samples
                    - audio_len
                )
                framed_audio = np.concatenate(
                    (framed_audio, np.zeros((1, pad_len))),
                    axis=1,
                )
                segments = transcriptor.enframe(
                    framed_audio,
                    transcriptor.segment_samples,
                )
                total_segments = len(segments)
                raw_outputs: dict[str, list] = {}
                model_device = next(transcriptor.model.parameters()).device
                post_processor = RegressionPostProcessor(
                    transcriptor.frames_per_second,
                    classes_num=transcriptor.classes_num,
                    onset_threshold=transcriptor.onset_threshold,
                    offset_threshold=transcriptor.offset_threshod,
                    frame_threshold=transcriptor.frame_threshold,
                    pedal_offset_threshold=transcriptor.pedal_offset_threshold,
                )
                final_note_events = []
                final_pedal_events = None
                segment_seconds = transcriptor.segment_samples / float(module.sample_rate)
                for index, segment in enumerate(segments, start=1):
                    self._check_cancelled()
                    batch_waveform = move_data_to_device(segment[None, :], model_device)
                    with torch.no_grad():
                        transcriptor.model.eval()
                        batch_output = transcriptor.model(batch_waveform)
                    for key, value in batch_output.items():
                        raw_outputs.setdefault(key, []).append(value.data.cpu().numpy())

                    prefix_output = {
                        key: transcriptor.deframe(np.concatenate(values, axis=0))[0:audio_len]
                        for key, values in raw_outputs.items()
                    }
                    final_note_events, final_pedal_events = (
                        post_processor.output_dict_to_midi_events(prefix_output)
                    )
                    frontier = (
                        audio_duration_seconds
                        if index == total_segments
                        else min(
                            audio_duration_seconds,
                            index * segment_seconds / 2.0 + segment_seconds / 4.0,
                        )
                    )
                    event_callback(
                        snapshot_event(
                            backend="ByteDance Pedal",
                            completed=index,
                            total=total_segments,
                            frontier_seconds=frontier,
                            duration_seconds=audio_duration_seconds,
                            notes=piano_notes_payload(
                                final_note_events,
                                frontier_seconds=frontier,
                            ),
                        )
                    )

                write_events_to_midi(
                    start_time=0,
                    note_events=final_note_events,
                    pedal_events=final_pedal_events,
                    midi_path=str(temp_output_path),
                )
            self._check_cancelled()
            if not temp_output_path.is_file() or temp_output_path.stat().st_size == 0:
                raise RuntimeError(self._format_missing_output_error(input_path, out_path, device))
            clip_midi_to_duration(
                temp_output_path,
                audio_duration_seconds,
                "ByteDance Piano",
            )
            publish_midi_output(temp_output_path, out_path, "ByteDance Piano")
        except InterruptedError:
            raise
        except Exception as exc:
            friendly_message = rewrite_cuda_runtime_error(
                exc,
                "cuda:0" if device == "cuda" else device,
            )
            raise RuntimeError(f"ByteDance Piano 转写失败: {friendly_message}") from exc
        finally:
            try:
                remove_temporary_midi(temp_output_path)
            finally:
                clear_gpu_memory()

        if progress_callback:
            progress_callback(1.0, self._pt("progress.bytedance_piano_complete"))

        logger.info("ByteDance Piano output: %s", out_path)
        return str(out_path)

    def set_event_callback(self, callback: Optional[Callable[[dict], None]]) -> None:
        self._event_callback = callback
