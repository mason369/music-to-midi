"""MuScriptor、Dettato 多乐器转写与钢琴专用转写流水线。"""

import inspect
import logging
import subprocess
import tempfile
import time
from contextlib import ExitStack
from pathlib import Path
from typing import Callable, List, Optional, Tuple

from src.core.aria_amt_transcriber import ARIA_AMT_SOURCE_REQUIREMENT, AriaAmtTranscriber
from src.core.beat_detector import BeatDetector
from src.core.bytedance_piano_transcriber import (
    BYTEDANCE_PIANO_PACKAGE_VERSION,
    ByteDancePianoTranscriber,
)
from src.core.midi_tempo import repeat_tempo_events_on_note_tracks
from src.core.muscriptor_midi import validate_muscriptor_midi_constraint
from src.core.muscriptor_transcriber import MuscriptorTranscriber
from src.core.transkun_transcriber import TRANSKUN_PACKAGE_VERSION, TranskunTranscriber
from src.core.transkun_v2_aug_transcriber import TranskunV2AugTranscriber
from src.i18n.translator import Translator
from src.models.data_models import (
    BeatInfo,
    Config,
    MultiInstrumentModel,
    ProcessingMode,
    ProcessingProgress,
    ProcessingResult,
    ProcessingStage,
    TempoMode,
    Track,
    TrackType,
)
from src.utils.gpu_utils import clear_gpu_memory
from src.utils.inference_lock import acquire_accelerator_lock
from src.utils.midi_output import (
    publish_midi_output,
    remove_temporary_midi,
    unique_midi_temp_path,
)
from src.utils.runtime_paths import get_ffmpeg_executable
from src.utils.subprocess_utils import hidden_subprocess_kwargs

logger = logging.getLogger(__name__)


class MusicToMidiPipeline:
    """
    音乐转MIDI主处理流水线

        处理模式：
        SMART: 使用所选多乐器后端直接对完整混音进行转写。
        四个钢琴模式分别固定路由到 TransKun、TransKun V2 Aug、Aria-AMT 与 ByteDance Pedal。
    """

    def __init__(self, config: Config):
        self.config = config
        self.muscriptor_transcriber = MuscriptorTranscriber(config)
        self.aria_amt_transcriber = AriaAmtTranscriber(
            language=getattr(config, "language", Translator.DEFAULT_LANGUAGE),
            config=config,
        )
        self.bytedance_piano_transcriber = ByteDancePianoTranscriber(config)
        self.transkun_transcriber = TranskunTranscriber(config)
        self.transkun_v2_aug_transcriber = TranskunV2AugTranscriber(config)
        self.beat_detector = BeatDetector(config)

        self._cancelled = False
        self._progress_callback: Optional[Callable[[ProcessingProgress], None]] = None
        language = getattr(config, "language", Translator.DEFAULT_LANGUAGE)
        self._translator = Translator(language)

        self.muscriptor_transcriber.set_cancel_check(lambda: self._cancelled)

    def set_progress_callback(self, callback: Callable[[ProcessingProgress], None]) -> None:
        self._progress_callback = callback

    def _pt(self, key: str, **kwargs) -> str:
        return self._translator.t(key, **kwargs)

    def cancel(self) -> None:
        self._cancelled = True
        self.muscriptor_transcriber.cancel()
        if hasattr(self.aria_amt_transcriber, "cancel"):
            self.aria_amt_transcriber.cancel()
        if hasattr(self.bytedance_piano_transcriber, "cancel"):
            self.bytedance_piano_transcriber.cancel()
        if hasattr(self.transkun_transcriber, "cancel"):
            self.transkun_transcriber.cancel()
        if hasattr(self.transkun_v2_aug_transcriber, "cancel"):
            self.transkun_v2_aug_transcriber.cancel()
        logger.info("已请求取消；等待活动后端安全停止")

    def _report(
        self,
        stage: ProcessingStage,
        sp: float,
        op: float,
        msg: str,
        *,
        bpm_display: Optional[str] = None,
        source_bpm: Optional[float] = None,
        target_bpm: Optional[float] = None,
    ) -> None:
        logger.info(
            "Progress | stage=%s %.0f%% | overall=%.0f%% | %s",
            stage.value,
            max(0.0, min(1.0, sp)) * 100,
            max(0.0, min(1.0, op)) * 100,
            msg,
        )
        if self._progress_callback:
            self._progress_callback(
                ProcessingProgress(
                    stage=stage,
                    stage_progress=sp,
                    overall_progress=op,
                    message=msg,
                    bpm_display=bpm_display,
                    source_bpm=source_bpm,
                    target_bpm=target_bpm,
                )
            )

    def _report_detected_bpm(self, beat_info: BeatInfo, sp: float, op: float) -> None:
        """上报检测 BPM；变速歌曲显示范围并带变速标注。"""
        bpm_text = beat_info.bpm_display
        if self.config.custom_bpm is not None:
            bpm_text += f" ({self._pt('dialogs.complete.bpm_custom')})"
        elif beat_info.is_variable_tempo:
            bpm_text += f" ({self._pt('dialogs.complete.bpm_variable')})"
        self._report(
            ProcessingStage.PREPROCESSING,
            sp,
            op,
            f"BPM: {bpm_text}",
            bpm_display=bpm_text,
            source_bpm=(
                float(beat_info.source_bpm)
                if beat_info.source_bpm is not None
                else float(beat_info.bpm)
            ),
            target_bpm=float(beat_info.bpm),
        )

    def _check_cancelled(self) -> None:
        if self._cancelled:
            raise InterruptedError("用户取消了处理")

    def _require_multi_instrument_available(self) -> None:
        if not self.muscriptor_transcriber.is_selected_model_available():
            raise RuntimeError(self.muscriptor_transcriber.get_unavailable_reason())

    def _cleanup_multi_instrument_backend(self) -> None:
        try:
            self.muscriptor_transcriber.unload_model()
        except Exception as exc:
            logger.warning("多乐器模型资源释放失败: %s", exc)
        try:
            clear_gpu_memory()
        except Exception as exc:
            logger.warning("GPU内存清理失败: %s", exc)

    @staticmethod
    def _format_backend_error(model_label: str, action: str, exc: Exception) -> str:
        prefix = f"{model_label} {action}"
        message = str(exc)
        if message.startswith(prefix):
            return message
        return f"{prefix}: {message}"

    @staticmethod
    def _ensure_wav(audio_path: str, output_dir: str, *, native_rate: bool = False) -> str:
        """Dettato uses the original sample rate to decide drum eligibility."""
        audio_path = str(audio_path)
        if Path(audio_path).suffix.lower() == ".wav":
            return audio_path

        stem = Path(audio_path).stem
        Path(output_dir).mkdir(parents=True, exist_ok=True)
        target = Path(output_dir) / f"{stem}.wav"
        # The decoded track remains playable after processing. Preserve its
        # basename for MIDI naming without replacing an existing recording.
        if target.exists() or target.is_symlink():
            target = Path(tempfile.mkdtemp(prefix="decoded-", dir=output_dir)) / target.name
        wav_path = str(target)

        ffmpeg_exe = get_ffmpeg_executable()
        cmd = [
            ffmpeg_exe,
            "-n",
            "-i",
            audio_path,
            *([] if native_rate else ["-ar", "44100"]),
            "-ac",
            "2",
            "-sample_fmt",
            "s16",
            wav_path,
        ]
        try:
            subprocess.run(
                cmd,
                check=True,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=300,
                **hidden_subprocess_kwargs(),
            )
        except FileNotFoundError as exc:
            raise RuntimeError(
                "FFmpeg 不可用，无法转换非 WAV 音频。\n"
                "ffmpeg 可执行文件应来自系统 PATH 或完整打包资源。"
            ) from exc
        except subprocess.CalledProcessError as exc:
            stderr = (exc.stderr or "").strip()
            detail = f"\nFFmpeg stderr:\n{stderr}" if stderr else ""
            raise RuntimeError(
                f"FFmpeg 转换 {Path(audio_path).name} 失败，已停止。{detail}"
            ) from exc
        except subprocess.TimeoutExpired as exc:
            raise RuntimeError(f"FFmpeg 转换 {Path(audio_path).name} 超时，已停止。") from exc
        except subprocess.SubprocessError as exc:
            raise RuntimeError(f"FFmpeg 转换 {Path(audio_path).name} 失败，已停止: {exc}") from exc

        if Path(wav_path).exists() and Path(wav_path).stat().st_size > 0:
            logger.info("已将 %s 转换为 WAV（FFmpeg）", Path(audio_path).name)
            return wav_path

        raise RuntimeError(f"FFmpeg 转换 {Path(audio_path).name} 未生成有效 WAV 文件，已停止。")

    def _detect_beat_or_raise(
        self,
        audio_path: str,
        progress_callback: Optional[Callable[[float, str], None]] = None,
    ) -> BeatInfo:
        beat_source = str(getattr(self, "_tempo_audio_path", None) or audio_path)
        try:
            detect_params = inspect.signature(self.beat_detector.detect).parameters
            if progress_callback is not None and "progress_callback" in detect_params:
                beat_info = self.beat_detector.detect(
                    beat_source, progress_callback=progress_callback
                )
            else:
                beat_info = self.beat_detector.detect(beat_source)
        except Exception as exc:
            logger.error("节拍检测失败: %s", exc)
            raise RuntimeError(f"节拍检测失败，已停止: {exc}") from exc

        if beat_info is None:
            raise RuntimeError("节拍检测失败，检测器未返回 BPM，已停止。")

        detected_bpm = float(
            beat_info.source_bpm if beat_info.source_bpm is not None else beat_info.bpm
        )
        tempo_mode = str(getattr(self.config, "tempo_mode", TempoMode.FIXED_AUTO.value))
        if tempo_mode == TempoMode.FIXED_MANUAL.value:
            project_bpm = float(self.config.custom_bpm)
            logger.info(
                "节拍证据来自 %s；检测 BPM: %.6f；手动唯一 BPM: %.1f；"
                "导出时保留检测 BPM 的音乐 tick 并写入目标速度",
                beat_source,
                detected_bpm,
                project_bpm,
            )
            if progress_callback is not None:
                progress_callback(
                    1.0,
                    self._pt("progress.custom_bpm", bpm=f"{project_bpm:.1f}"),
                )
            return BeatInfo(
                bpm=project_bpm,
                beat_times=list(beat_info.beat_times),
                downbeats=beat_info.downbeats,
                time_signature=beat_info.time_signature,
                tempo_map=[],
                source_bpm=detected_bpm,
                fixed_tempo_reliable=beat_info.fixed_tempo_reliable,
                tempo_warning=beat_info.tempo_warning,
            )

        if tempo_mode == TempoMode.FIXED_AUTO.value and beat_info.tempo_map:
            beat_info = BeatInfo(
                bpm=detected_bpm,
                beat_times=list(beat_info.beat_times),
                downbeats=beat_info.downbeats,
                time_signature=beat_info.time_signature,
                tempo_map=[],
                source_bpm=None,
                fixed_tempo_reliable=beat_info.fixed_tempo_reliable,
                tempo_warning=beat_info.tempo_warning,
            )

        logger.info("节拍检测完成: %.1f BPM；节拍源=%s", detected_bpm, beat_source)
        return beat_info

    def process(
        self,
        audio_path: str,
        output_dir: str,
        progress_callback: Optional[Callable[[ProcessingProgress], None]] = None,
        tempo_audio_path: Optional[str] = None,
    ) -> ProcessingResult:
        """
        处理音频文件并输出 MIDI。

        根据 config.processing_mode 分发到对应的处理流程。
        """
        self._progress_callback = progress_callback
        # Cancellation is intentionally sticky for the lifetime of a pipeline
        # instance.  ProcessingWorker creates one pipeline per job, so clearing
        # the flag here would lose a Stop request delivered between start() and
        # the worker thread entering this method.
        self._check_cancelled()
        self.config.validate()
        self._check_cancelled()

        def report_lock_wait() -> None:
            self._report(
                ProcessingStage.PREPROCESSING,
                0.0,
                0.0,
                self._pt("progress.waiting_accelerator_lock"),
            )

        with (
            acquire_accelerator_lock(
                self.config.gpu_device,
                cancel_check=lambda: self._cancelled,
                on_wait=report_lock_wait,
            ),
            ExitStack() as temporary_audio,
        ):
            self._check_cancelled()
            # An explicit tempo reference may differ from the transcription input.
            original_audio_path = str(Path(audio_path).resolve())
            if self.config.processing_mode == ProcessingMode.DETTATO.value:
                audio_path = self._ensure_wav(original_audio_path, output_dir, native_rate=True)
            else:
                audio_path = self._ensure_wav(original_audio_path, output_dir)
            self._tempo_audio_path = audio_path
            if tempo_audio_path is not None:
                reference = Path(tempo_audio_path).resolve()
                if reference != Path(original_audio_path):
                    # Manual jobs may have two files called source.flac. The
                    # beat reference must never replace or resample the input.
                    if reference.suffix.lower() == ".wav":
                        self._tempo_audio_path = str(reference)
                    else:
                        Path(output_dir).mkdir(parents=True, exist_ok=True)
                        reference_dir = temporary_audio.enter_context(
                            tempfile.TemporaryDirectory(prefix=".tempo-", dir=output_dir)
                        )
                        self._tempo_audio_path = self._ensure_wav(str(reference), reference_dir)
            self._check_cancelled()

            mode = self.config.processing_mode
            if mode == ProcessingMode.SMART.value:
                return self._process_muscriptor_official(audio_path, output_dir)
            if mode == ProcessingMode.DETTATO.value:
                return self._process_dettato(audio_path, output_dir)
            if mode == ProcessingMode.PIANO_TRANSKUN.value:
                return self._process_piano_transkun(audio_path, output_dir)
            if mode == ProcessingMode.PIANO_TRANSKUN_V2_AUG.value:
                return self._process_piano_transkun_v2_aug(audio_path, output_dir)
            if mode == ProcessingMode.PIANO_ARIA_AMT.value:
                return self._process_piano_aria_amt(audio_path, output_dir)
            if mode == ProcessingMode.PIANO_BYTEDANCE_PEDAL.value:
                return self._process_piano_bytedance_pedal(audio_path, output_dir)
            raise ValueError(f"Unsupported processing mode: {mode!r}")

    @staticmethod
    def _normalize_midi_tempo_metadata(
        midi_path: str,
        tempo_bpm: float,
        *,
        time_signature: Optional[Tuple[int, int]],
        force: bool = False,
        tempo_map: Optional[List[Tuple[float, float]]] = None,
        source_bpm: Optional[float] = None,
    ) -> str:
        """Write detected tempo metadata or apply a true project-speed override.

        MuScriptor and the piano backends (e.g. TransKun ``writeMidi``) do emit
        a ``set_tempo``, but it is a fixed placeholder (120 BPM) rather than a
        detected value, so product paths pass ``force=True`` to replace it.
        Every backend event is first resolved to its absolute playback second
        using the source MIDI tempo map and expressed on the detected/reference
        BPM tick grid. With an explicit manual BPM override, those musical ticks
        are retained and the requested tempo is written, so playback duration
        scales by ``source_bpm / tempo_bpm``. Without an override, the detected
        tempo is written while event seconds stay synchronized to the source.
        Pitch, program, velocity, controller, pitch-wheel, and note payloads are
        copied unchanged; no note quantization or filtering is performed.

        A reliable detected meter is written as an explicit ``time_signature``
        event in the SMF conductor track (or every independent type-2
        sequence). If Beat This cannot establish a meter, backend placeholder
        meter events are removed instead of inventing 4/4. This completes the
        portable tempo-map metadata without snapping performance events.

        ``tempo_map`` 为 [(秒, BPM), ...] 变速点（首点 0 秒）时按分段写入多个
        ``set_tempo``；为空或单点时写入单一 tempo（原行为）。
        """
        from bisect import bisect_right
        from math import isclose, isfinite

        from mido import MetaMessage, MidiFile, MidiTrack, bpm2tempo, second2tick, tick2second

        path = Path(midi_path).resolve()
        source = MidiFile(str(path))
        has_tempo = any(
            message.is_meta and message.type == "set_tempo"
            for track in source.tracks
            for message in track
        )
        from src.core.midi_tempo import write_midi_time_signature_preserving_ticks

        if has_tempo and not force:
            return str(
                write_midi_time_signature_preserving_ticks(
                    path,
                    path,
                    time_signature,
                    label="MIDI conductor metadata",
                )
            )

        bpm = float(tempo_bpm)
        if not isfinite(bpm) or bpm <= 0.0:
            raise RuntimeError(f"检测到无效 MIDI 速度: {tempo_bpm!r}")
        detected_bpm = bpm if source_bpm is None else float(source_bpm)
        if not isfinite(detected_bpm) or detected_bpm <= 0.0:
            raise RuntimeError(f"检测到无效原曲 MIDI 速度: {source_bpm!r}")
        if source_bpm is not None and tempo_map:
            raise RuntimeError("自定义目标 BPM 不能同时写入自动变速 tempo map")

        if not tempo_map:
            from src.core.midi_tempo import (
                rewrite_midi_tempo_for_project_speed,
                rewrite_midi_tempo_preserving_seconds,
            )

            if source_bpm is not None and not isclose(
                detected_bpm,
                bpm,
                rel_tol=0.0,
                abs_tol=1e-9,
            ):
                rewrite_midi_tempo_for_project_speed(
                    path,
                    path,
                    detected_bpm,
                    bpm,
                    label="Project-speed backend MIDI",
                )
            else:
                rewrite_midi_tempo_preserving_seconds(
                    path,
                    path,
                    bpm,
                    label="Tempo-normalized backend MIDI",
                )
            return str(
                write_midi_time_signature_preserving_ticks(
                    path,
                    path,
                    time_signature,
                    label="Tempo-normalized MIDI conductor metadata",
                )
            )

        # 规整变速点：按时间升序、首点 0 秒、BPM 有效、相邻同值合并
        sections: List[Tuple[float, float]] = []
        if tempo_map:
            for sec, sec_bpm in sorted((float(t), float(b)) for t, b in tempo_map):
                if not isfinite(sec_bpm) or sec_bpm <= 0.0:
                    raise RuntimeError(f"检测到无效 MIDI 速度: {sec_bpm!r}")
                sec = max(0.0, sec)
                if sections and abs(sec_bpm - sections[-1][1]) < 1e-9:
                    continue
                sections.append((sec, sec_bpm))
        if sections[0][0] > 0.0:
            sections.insert(0, (0.0, sections[0][1]))

        ticks_per_beat = source.ticks_per_beat

        # 源端全局 tempo 事件：type 1 文件所有轨共享同一时间线，非 conductor
        # 轨继承全局 tempo，绝不能每轨独立从 120 BPM 起算。
        source_tempo_events: List[Tuple[int, int]] = []
        for source_track in source.tracks:
            track_tick = 0
            for message in source_track:
                track_tick += message.time
                if message.is_meta and message.type == "set_tempo":
                    source_tempo_events.append((track_tick, message.tempo))
        source_tempo_events.sort()
        # (tick, 该 tick 处的累计秒, tempo)；默认 120 BPM 的隐式全局 tempo
        source_sections: List[Tuple[int, float, int]] = [(0, 0.0, 500_000)]
        for event_tick, event_tempo in source_tempo_events:
            prev_tick, prev_sec, prev_tempo = source_sections[-1]
            if event_tempo == prev_tempo:
                continue  # 多轨冗余同值
            source_sections.append(
                (
                    event_tick,
                    prev_sec + tick2second(event_tick - prev_tick, ticks_per_beat, prev_tempo),
                    event_tempo,
                )
            )
        source_section_ticks = [start_tick for start_tick, _, _ in source_sections]

        def source_tick_to_seconds(tick: int) -> float:
            index = bisect_right(source_section_ticks, tick) - 1
            start_tick, start_sec, tempo_us = source_sections[index]
            return start_sec + tick2second(tick - start_tick, ticks_per_beat, tempo_us)

        # 预计算各段起点在目标时间轴上的累计 tick 与该段 tempo（微秒/拍）
        section_starts: List[Tuple[float, int, int]] = []
        tick_cursor = 0
        previous_sec = 0.0
        previous_tempo = bpm2tempo(sections[0][1])
        for sec, sec_bpm in sections:
            tempo_us = bpm2tempo(sec_bpm)
            tick_cursor += int(
                round(second2tick(sec - previous_sec, ticks_per_beat, previous_tempo))
            )
            section_starts.append((sec, tick_cursor, tempo_us))
            previous_sec, previous_tempo = sec, tempo_us
        section_secs = [start_sec for start_sec, _, _ in section_starts]

        def seconds_to_target_tick(seconds: float) -> int:
            index = bisect_right(section_secs, seconds) - 1
            start_sec, start_tick, tempo_us = section_starts[index]
            return int(
                round(start_tick + second2tick(seconds - start_sec, ticks_per_beat, tempo_us))
            )

        output = MidiFile(type=source.type, ticks_per_beat=ticks_per_beat)
        for track_index, source_track in enumerate(source.tracks):
            absolute_tick = 0
            # (tick, 排序键, message)；同 tick 时 set_tempo 先于其他消息
            events: List[Tuple[int, int, object]] = []
            for message in source_track:
                absolute_tick += message.time
                if message.is_meta and message.type == "set_tempo":
                    continue
                absolute_seconds = source_tick_to_seconds(absolute_tick)
                events.append((seconds_to_target_tick(absolute_seconds), 1, message.copy(time=0)))
            if track_index == 0:
                for _sec, start_tick, tempo_us in section_starts:
                    events.append((start_tick, 0, MetaMessage("set_tempo", tempo=tempo_us, time=0)))
            events.sort(key=lambda event: (event[0], event[1]))

            target_track = MidiTrack()
            previous_target_tick = 0
            for target_tick, _order, message in events:
                target_track.append(message.copy(time=target_tick - previous_target_tick))
                previous_target_tick = target_tick
            output.tracks.append(target_track)

        temporary_path = unique_midi_temp_path(path, "tempo-normalized")
        try:
            output.save(str(temporary_path))
            publish_midi_output(
                temporary_path,
                path,
                "Tempo-normalized backend MIDI",
            )
        finally:
            remove_temporary_midi(temporary_path)
        return str(
            write_midi_time_signature_preserving_ticks(
                path,
                path,
                time_signature,
                label="Tempo-map MIDI conductor metadata",
            )
        )

    @staticmethod
    def _count_midi_notes(midi_path: str) -> int:
        path = Path(midi_path)
        if not path.is_file() or path.stat().st_size == 0:
            raise RuntimeError(f"MIDI 输出不存在或为空: {path.resolve()}")
        try:
            from mido import MidiFile

            midi = MidiFile(str(path))
            return sum(
                1
                for track in midi.tracks
                for message in track
                if (not message.is_meta and message.type == "note_on" and message.velocity > 0)
            )
        except Exception as exc:
            raise RuntimeError(f"无法读取 MIDI 输出 {path.resolve()}: {exc}") from exc

    def _process_dettato(self, audio_path: str, output_dir: str) -> ProcessingResult:
        from src.core import dettato_transcriber

        started = time.monotonic()
        target = Path(output_dir) / f"{Path(audio_path).stem}_dettato.mid"
        self._report(ProcessingStage.PREPROCESSING, 0.0, 0.0, self._pt("progress.analyzing_audio"))
        beat = self._detect_beat_or_raise(audio_path)
        self._report_detected_bpm(beat, 1.0, 0.10)
        self._check_cancelled()
        self._report(
            ProcessingStage.TRANSCRIPTION,
            0.0,
            0.10,
            self._pt("progress.loading_model", model="Dettato"),
        )

        def progress(value, key):
            self._report(ProcessingStage.TRANSCRIPTION, value, value, self._pt(f"progress.{key}"))

        temporary = unique_midi_temp_path(target, "dettato")
        try:
            instruments, warnings = dettato_transcriber.transcribe(
                audio_path, temporary, self.config, self._check_cancelled, progress
            )
            self._check_cancelled()
            self._normalize_midi_tempo_metadata(
                str(temporary),
                beat.bpm,
                force=True,
                tempo_map=beat.tempo_map,
                source_bpm=beat.source_bpm,
                time_signature=beat.time_signature,
            )
            total_notes = self._count_midi_notes(str(temporary))
            self._report(ProcessingStage.SYNTHESIS, 1.0, 0.95, self._pt("progress.midi_generated"))
            self._check_cancelled()
            midi_path = publish_midi_output(temporary, target, "Dettato")
        except InterruptedError:
            raise
        except Exception as exc:
            raise RuntimeError(f"Dettato: {exc}") from exc
        finally:
            remove_temporary_midi(temporary)
            clear_gpu_memory()

        elapsed = time.monotonic() - started
        self._report(
            ProcessingStage.COMPLETE,
            1.0,
            1.0,
            self._pt("progress.complete_elapsed", seconds=f"{elapsed:.1f}"),
        )
        return ProcessingResult(
            midi_path=midi_path,
            tracks=[Track(type=TrackType.OTHER, audio_path=audio_path)],
            beat_info=beat,
            processing_time=elapsed,
            total_notes=total_notes,
            transcription_backend=ProcessingMode.DETTATO.value,
            detected_instruments=instruments,
            quality_warnings=warnings,
        )

    def _process_specialized_piano(
        self,
        audio_path: str,
        output_dir: str,
        *,
        transcriber,
        mode_label: str,
        output_suffix: str,
        install_hint: str,
        model_hint: str,
    ) -> ProcessingResult:
        start_time = time.time()

        audio_path = str(audio_path)
        output_dir = str(output_dir)
        Path(output_dir).mkdir(parents=True, exist_ok=True)
        stem = Path(Path(audio_path).name).stem
        midi_path = str(Path(output_dir) / f"{stem}_{output_suffix}.mid")

        logger.info("开始处理 (%s 钢琴模式): %s", mode_label, audio_path)

        if not transcriber.is_available():
            raise RuntimeError(install_hint)
        if not transcriber.is_model_available():
            raise RuntimeError(model_hint)

        self._report(
            ProcessingStage.PREPROCESSING, 0.0, 0.0, self._pt("progress.analyzing_piano_audio")
        )
        self._check_cancelled()

        def _beat_cb(p: float, msg: str) -> None:
            self._report(ProcessingStage.PREPROCESSING, p, p * 0.10, msg)

        beat_info = self._detect_beat_or_raise(audio_path, progress_callback=_beat_cb)
        tempo = beat_info.bpm

        self._report_detected_bpm(beat_info, 1.0, 0.10)
        self._check_cancelled()

        self._report(
            ProcessingStage.TRANSCRIPTION,
            0.0,
            0.10,
            self._pt("progress.running_backend", backend=mode_label),
        )

        def _piano_cb(progress: float, msg: str) -> None:
            overall = 0.10 + progress * 0.75
            self._report(ProcessingStage.TRANSCRIPTION, progress, overall, msg)

        midi_path = transcriber.transcribe(
            audio_path=audio_path,
            output_path=midi_path,
            progress_callback=_piano_cb,
        )
        # 钢琴后端 writer 只写入占位 tempo（如 TransKun 固定 120 BPM），自身不做
        # BPM 检测。自动 BPM 先按绝对秒建立检测 BPM 的参考 tick；手动 BPM 再保持
        # 该参考 tick 并改写 tempo，因此音符、CC64 等消息会按目标/参考比例真实变速。
        midi_path = self._normalize_midi_tempo_metadata(
            midi_path,
            tempo,
            force=True,
            tempo_map=beat_info.tempo_map,
            source_bpm=beat_info.source_bpm,
            time_signature=beat_info.time_signature,
        )

        self._check_cancelled()
        self._report(
            ProcessingStage.SYNTHESIS, 1.0, 0.95, self._pt("progress.piano_midi_generated")
        )

        processing_time = time.time() - start_time
        note_count = self._count_midi_notes(midi_path)
        self._report(
            ProcessingStage.COMPLETE,
            1.0,
            1.0,
            self._pt("progress.complete_elapsed", seconds=f"{processing_time:.1f}"),
        )

        return ProcessingResult(
            midi_path=midi_path,
            tracks=[Track(type=TrackType.OTHER, audio_path=audio_path)],
            beat_info=beat_info,
            processing_time=processing_time,
            total_notes=note_count,
        )

    def _process_piano_transkun(self, audio_path: str, output_dir: str) -> ProcessingResult:
        """TransKun 钢琴专用模式。"""
        return self._process_specialized_piano(
            audio_path=audio_path,
            output_dir=output_dir,
            transcriber=self.transkun_transcriber,
            mode_label="TransKun",
            output_suffix="piano_transkun",
            install_hint=(
                "TransKun 不可用。安装命令：\n"
                f"  python -m pip install transkun=={TRANSKUN_PACKAGE_VERSION}"
            ),
            model_hint=(
                "TransKun 预训练资源缺失或安装不完整。修复命令：\n"
                "  python -m pip install --force-reinstall "
                f"transkun=={TRANSKUN_PACKAGE_VERSION}"
            ),
        )

    def _process_piano_transkun_v2_aug(
        self,
        audio_path: str,
        output_dir: str,
    ) -> ProcessingResult:
        """TransKun V2 Aug 钢琴专用模式。"""
        return self._process_specialized_piano(
            audio_path=audio_path,
            output_dir=output_dir,
            transcriber=self.transkun_v2_aug_transcriber,
            mode_label="TransKun V2 Aug",
            output_suffix="piano_transkun_v2_aug",
            install_hint=(
                "TransKun V2 Aug 运行时不可用。安装命令：\n"
                f"  python -m pip install transkun=={TRANSKUN_PACKAGE_VERSION}"
            ),
            model_hint=(
                "TransKun V2 Aug 官方 checkpoint 缺失或校验失败。准备命令：\n"
                "  python download_transkun_v2_aug_model.py"
            ),
        )

    def _process_piano_aria_amt(self, audio_path: str, output_dir: str) -> ProcessingResult:
        """Aria-AMT 钢琴专用模式。"""
        return self._process_specialized_piano(
            audio_path=audio_path,
            output_dir=output_dir,
            transcriber=self.aria_amt_transcriber,
            mode_label="Aria-AMT",
            output_suffix="piano_aria",
            install_hint=(
                "Aria-AMT 不可用。安装命令：\n"
                f'  python -m pip install "{ARIA_AMT_SOURCE_REQUIREMENT}"'
            ),
            model_hint=(
                "Aria-AMT 模型权重缺失。准备命令：\n" "  python download_aria_amt_model.py"
            ),
        )

    def _process_piano_bytedance_pedal(self, audio_path: str, output_dir: str) -> ProcessingResult:
        """ByteDance 带踏板钢琴专用模式。"""
        return self._process_specialized_piano(
            audio_path=audio_path,
            output_dir=output_dir,
            transcriber=self.bytedance_piano_transcriber,
            mode_label="ByteDance Piano",
            output_suffix="piano_bytedance_pedal",
            install_hint=(
                "ByteDance Piano 不可用。安装命令：\n"
                "  python -m pip install "
                f"piano-transcription-inference=={BYTEDANCE_PIANO_PACKAGE_VERSION} "
                'audioread==3.1.0 "torchlibrosa>=0.1.0,<0.2" "matplotlib>=3.7.0,<4"'
            ),
            model_hint=(
                "ByteDance Piano checkpoint 缺失或不完整。准备命令：\n"
                "  python download_bytedance_piano_model.py"
            ),
        )

    def _process_muscriptor_official(
        self,
        audio_path: str,
        output_dir: str,
    ) -> ProcessingResult:
        """Run MuScriptor's official writer with hard instrument constraints."""

        start_time = time.time()
        audio_path = str(audio_path)
        output_dir = str(output_dir)
        Path(output_dir).mkdir(parents=True, exist_ok=True)

        stem = Path(audio_path).stem
        midi_path = str(Path(output_dir) / f"{stem}.mid")
        selected = list(self.config.muscriptor_instruments)
        backend_label = f"MuScriptor-{self.config.muscriptor_model}"
        self._require_multi_instrument_available()

        self._report(
            ProcessingStage.PREPROCESSING,
            0.0,
            0.0,
            self._pt("progress.analyzing_audio"),
        )
        beat_info = self._detect_beat_or_raise(audio_path)
        tempo = beat_info.bpm
        self.muscriptor_transcriber.set_beat_info(beat_info)
        self._report_detected_bpm(beat_info, 1.0, 0.1)
        self._check_cancelled()
        self._report(
            ProcessingStage.TRANSCRIPTION,
            0.0,
            0.1,
            self._pt("progress.loading_model", model=backend_label),
        )

        def _muscriptor_cb(progress: float, message: str) -> None:
            overall = 0.1 + progress * 0.85
            self._report(ProcessingStage.TRANSCRIPTION, progress, overall, message)

        try:
            midi_path = self.muscriptor_transcriber.transcribe_to_midi(
                audio_path=audio_path,
                output_path=midi_path,
                progress_callback=_muscriptor_cb,
            )
            midi_path = self._normalize_midi_tempo_metadata(
                midi_path,
                tempo,
                force=True,
                tempo_map=beat_info.tempo_map,
                source_bpm=beat_info.source_bpm,
                time_signature=beat_info.time_signature,
            )
            midi_path = str(
                repeat_tempo_events_on_note_tracks(
                    midi_path,
                    label="MuScriptor MuseScore tempo metadata",
                )
            )
            # Recheck the published MIDI after tempo normalization so the
            # selected-instrument constraint covers the downloadable file.
            validate_muscriptor_midi_constraint(midi_path, selected)
        except InterruptedError:
            raise
        except Exception as exc:
            logger.error("%s transcription failed: %s", backend_label, exc, exc_info=True)
            raise RuntimeError(self._format_backend_error(backend_label, "转写失败", exc)) from exc
        finally:
            self._cleanup_multi_instrument_backend()

        self._check_cancelled()
        total_notes = self._count_midi_notes(midi_path)
        self._report(ProcessingStage.SYNTHESIS, 1.0, 0.95, self._pt("progress.midi_generated"))
        processing_time = time.time() - start_time
        self._report(
            ProcessingStage.COMPLETE,
            1.0,
            1.0,
            self._pt("progress.complete_elapsed", seconds=f"{processing_time:.1f}"),
        )

        return ProcessingResult(
            midi_path=midi_path,
            tracks=[Track(type=TrackType.OTHER, audio_path=audio_path)],
            beat_info=beat_info,
            processing_time=processing_time,
            total_notes=total_notes,
            transcription_backend=MultiInstrumentModel.MUSCRIPTOR.value,
            selected_instruments=selected,
            detected_instruments=list(self.muscriptor_transcriber.last_detected_instruments),
        )
