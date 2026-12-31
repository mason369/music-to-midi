"""Cancellable, cached source-audio analysis with no MIDI/Omnizart fallback."""

from __future__ import annotations

import hashlib
import json
import logging
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import psutil

from src.core.midi_chords import read_chord_record
from src.i18n.translator import t
from src.utils.inference_lock import acquire_accelerator_lock
from src.utils.runtime_paths import get_ffmpeg_executable, get_project_root, get_runtime_data_dir
from src.utils.subprocess_utils import hidden_subprocess_kwargs
from src.utils.tsumugi_errors import CUDA_DEVICE_ERROR, chord_error_path
from src.utils.tsumugi_runtime import RECIPE_ID

logger = logging.getLogger(__name__)


class ChordErrorMessage:
    """Keep the translation key across Qt threads and live language changes."""

    def __init__(self, key: str, **values):
        self.key, self.values = key, values

    def __str__(self):
        return t(self.key, **self.values)

    @classmethod
    def from_exception(cls, exc: Exception):
        if exc.args and isinstance(exc.args[0], cls):
            return exc.args[0]
        return str(exc) or type(exc).__name__


def _read_worker_failure(path: Path, *, running=False) -> str:
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return ""
    if not isinstance(payload, dict):
        return ""
    # An explicit failure flag is required before interrupting a live process.
    if (running or "ok" in payload) and payload.get("ok") is not False:
        return ""
    error, trace = payload.get("error"), payload.get("traceback")
    message = error.strip() if isinstance(error, str) else ""
    if isinstance(trace, str) and trace.strip():
        # Retain the diagnostic after the temporary folder is removed.
        logger.error("%s", trace.rstrip())
        return message[:4000] or trace.strip()[-4000:]
    return message[:4000]


def _chord_failure_message(detail: str):
    lower = detail.lower()
    if "cuda out of memory" in lower or "cuda error: out of memory" in lower:
        return ChordErrorMessage("muscriptor_result.chord_cuda_oom")
    if CUDA_DEVICE_ERROR in detail:
        return ChordErrorMessage("muscriptor_result.chord_cuda_device")
    return detail


def _worker_failure_detail(command, log_path, returncode):
    # Windowed builds may capture no streams, or just startup diagnostics.
    error_path = chord_error_path(command)
    detail = _read_worker_failure(error_path) if error_path else ""
    if not detail:
        try:
            detail = Path(log_path).read_text(encoding="utf-8", errors="replace").strip()[-4000:]
        except OSError:
            pass
    if not detail:
        return ChordErrorMessage("muscriptor_result.chord_process_exit", code=returncode)
    return _chord_failure_message(detail) if error_path else detail


def _stop_chord_process(process):
    # Windows' venv launcher can exit before the interpreter it started has
    # closed model.log and released its CUDA context. Track only our own tree.
    children = []
    if os.name == "nt":
        try:
            children = psutil.Process(process.pid).children(recursive=True)
        except psutil.NoSuchProcess:
            pass
        except psutil.Error:
            logger.warning("Could not inspect chord subprocesses", exc_info=True)
    process.terminate()
    try:
        process.wait(timeout=3)
    except subprocess.TimeoutExpired:
        process.kill()
        process.wait()
    if not children:
        return
    _, alive = psutil.wait_procs(children, timeout=1)
    for child in alive:
        try:
            child.kill()
        except psutil.NoSuchProcess:
            pass
        except psutil.Error:
            logger.warning("Could not stop chord subprocess %s", child.pid, exc_info=True)
    if alive:
        _, pending = psutil.wait_procs(alive, timeout=2)
        if pending:
            logger.warning("Chord subprocesses still exiting: %s", [p.pid for p in pending])


def run_chord_process(command, *, env, log_path, cancel_check, timeout=1800):
    error_path = chord_error_path(command)
    # Only watch a new report in this invocation's private output directory.
    watch_error = error_path is not None and not error_path.exists()
    with Path(log_path).open("wb") as log:
        process = subprocess.Popen(
            command,
            env=env,
            cwd=get_project_root(),
            stdout=log,
            stderr=subprocess.STDOUT,
            **hidden_subprocess_kwargs(),
        )
        deadline = time.monotonic() + timeout
        try:
            while process.poll() is None:
                if cancel_check():
                    raise InterruptedError("Chord analysis cancelled")
                if watch_error and error_path.is_file():
                    detail = _read_worker_failure(error_path, running=True)
                    if detail:
                        # CUDA teardown or a non-daemon thread can delay interpreter
                        # exit even after the worker has reported a terminal error.
                        try:
                            process.wait(timeout=2)
                        except subprocess.TimeoutExpired:
                            pass
                        raise RuntimeError(_chord_failure_message(detail))
                if time.monotonic() >= deadline:
                    raise TimeoutError(ChordErrorMessage("muscriptor_result.chord_timeout"))
                time.sleep(0.05)
            if process.returncode:
                raise RuntimeError(_worker_failure_detail(command, log_path, process.returncode))
        finally:
            if process.poll() is None:
                _stop_chord_process(process)


def chord_worker_command(audio, output):
    prefix = (
        [sys.executable, "--tsumugi-worker"]
        if getattr(sys, "frozen", False)
        else [sys.executable, "-m", "src.core.tsumugi_worker"]
    )
    return [*prefix, "--audio", str(audio), "--output", str(output)]


def _flac_streaminfo(source):
    with source.open("rb") as stream:
        prefix = stream.read(10)
        offset = 0
        if (
            prefix[:3] == b"ID3"
            and len(prefix) == 10
            and prefix[3] in (2, 3, 4)
            and not any(value & 0x80 for value in prefix[6:10])
        ):
            offset = 10 + sum(value << shift for value, shift in zip(prefix[6:10], (21, 14, 7, 0)))
            if prefix[3] == 4 and prefix[5] & 0x10:
                offset += 10
        stream.seek(offset)
        header = stream.read(42)
    if header[:4] != b"fLaC":
        return None
    if len(header) != 42 or header[4] & 0x7F or header[5:8] != b"\x00\x00\x22":
        raise ValueError(ChordErrorMessage("muscriptor_result.chord_flac_header_invalid"))
    packed = int.from_bytes(header[18:26], "big")
    info = dict(
        offset=offset,
        samplerate=packed >> 44,
        channels=((packed >> 41) & 7) + 1,
        bits=((packed >> 36) & 31) + 1,
        frames=packed & ((1 << 36) - 1),
        md5=header[26:42],
    )
    if not info["samplerate"] or info["bits"] < 4:
        raise ValueError(ChordErrorMessage("muscriptor_result.chord_flac_header_invalid"))
    return info


def _decode_flac_pcm32(source, decoded, info, cancel_check):
    import numpy as np
    import soundfile as sf

    maximum_frames = info["samplerate"] * 14400
    if info["frames"] > maximum_frames:
        raise ValueError(ChordErrorMessage("muscriptor_result.chord_audio_invalid"))
    checksum = hashlib.md5(usedforsecurity=False)
    frames = 0
    with source.open("rb", buffering=0) as stream:
        stream.seek(info["offset"])
        audio = sf.SoundFile(stream.fileno(), closefd=False)
        with audio:
            if (audio.format, audio.samplerate, audio.channels) != (
                "FLAC",
                info["samplerate"],
                info["channels"],
            ):
                raise ValueError(ChordErrorMessage("muscriptor_result.chord_flac_header_invalid"))
            with sf.SoundFile(
                decoded,
                "w",
                samplerate=audio.samplerate,
                channels=audio.channels,
                format="WAV",
                subtype="PCM_32",
            ) as output:
                while True:
                    if cancel_check():
                        raise InterruptedError("Chord analysis cancelled")
                    block = audio.read(65536, dtype="int32", always_2d=True)
                    if not len(block):
                        break
                    frames += len(block)
                    if frames > maximum_frames:
                        raise ValueError(ChordErrorMessage("muscriptor_result.chord_audio_invalid"))
                    # RFC 9639: interleaved, signed, little-endian, byte-aligned samples.
                    packed = (block >> (32 - info["bits"])).astype("<i4")
                    raw = packed.view(np.uint8).reshape(-1, 4)[:, : (info["bits"] + 7) // 8]
                    checksum.update(raw.tobytes())
                    output.write(block)
    if not frames:
        raise ValueError(ChordErrorMessage("muscriptor_result.chord_audio_invalid"))
    if info["frames"] and frames != info["frames"]:
        raise ValueError(
            ChordErrorMessage(
                "muscriptor_result.chord_flac_incomplete", expected=info["frames"], actual=frames
            )
        )
    if any(info["md5"]) and checksum.digest() != info["md5"]:
        raise ValueError(ChordErrorMessage("muscriptor_result.chord_flac_checksum_mismatch"))


def _decode_chord_audio(source, decoded, *, env, log_path, cancel_check):
    if cancel_check():
        raise InterruptedError("Chord analysis cancelled")
    info = _flac_streaminfo(source)
    if info is not None and info["frames"]:
        _decode_flac_pcm32(source, decoded, info, cancel_check)
    else:
        run_chord_process(
            [
                get_ffmpeg_executable(),
                "-v",
                "error",
                "-xerror",
                "-nostdin",
                "-y",
                "-i",
                str(source),
                "-map",
                "0:a:0",
                "-vn",
                "-c:a",
                "pcm_s32le",
                str(decoded),
            ],
            env=env,
            log_path=log_path,
            cancel_check=cancel_check,
        )
    if cancel_check():
        raise InterruptedError("Chord analysis cancelled")


def analyze_audio_chords(audio_path, *, gpu_device=0, cancel_check=lambda: False):
    """Decode native-rate PCM32 and use the official model's own frontend."""
    source = Path(audio_path).resolve()
    digest = hashlib.sha256()
    with source.open("rb") as stream:
        while chunk := stream.read(1024 * 1024):
            if cancel_check():
                raise InterruptedError("Chord analysis cancelled")
            digest.update(chunk)
    source_digest = digest.hexdigest()
    cache_root = get_runtime_data_dir() / "chords" / RECIPE_ID
    cache_root.mkdir(parents=True, exist_ok=True)
    destination = cache_root / f"{source_digest}.json"
    with acquire_accelerator_lock(gpu_device, cancel_check=cancel_check):
        if destination.is_file():
            try:
                record = json.loads(destination.read_text(encoding="utf-8"))
                if not isinstance(record, dict) or record.get("input_sha256") != source_digest:
                    raise ValueError("Chord cache input identity mismatch")
                read_chord_record(record)
            except (ValueError, TypeError, KeyError, OverflowError) as exc:
                # Leave the old entry intact until a verified replacement is ready.
                logger.warning("Reanalyzing audio after invalid Tsumugi-Chords cache: %s", exc)
            else:
                return record
        with tempfile.TemporaryDirectory(prefix="chord-analysis-") as folder:
            folder = Path(folder)
            decoded, output = folder / "input.wav", folder / "output.json"
            env = dict(
                os.environ,
                CUDA_VISIBLE_DEVICES=str(int(gpu_device)),
                OMP_NUM_THREADS="4",
                OPENBLAS_NUM_THREADS="4",
                MKL_NUM_THREADS="4",
                NUMBA_NUM_THREADS="4",
                PYTHONDONTWRITEBYTECODE="1",
                NUMBA_CACHE_DIR=str(cache_root / "numba"),
            )
            _decode_chord_audio(
                source,
                decoded,
                env=env,
                log_path=folder / "decode.log",
                cancel_check=cancel_check,
            )
            import soundfile as sf

            info = sf.info(decoded)
            if info.subtype != "PCM_32" or not 0 < info.duration <= 14400:
                raise ValueError(ChordErrorMessage("muscriptor_result.chord_audio_invalid"))
            run_chord_process(
                chord_worker_command(decoded, output),
                env=env,
                log_path=folder / "model.log",
                cancel_check=cancel_check,
            )
            record = json.loads(output.read_text(encoding="utf-8"))
            record["input_sha256"] = source_digest
            record["input_audio"] = dict(
                sample_rate=info.samplerate,
                channels=info.channels,
                frames=info.frames,
                encoding="pcm_s32le",
            )
            read_chord_record(record)
            # The official key tracker measures duration after 24 kHz resampling.
            if abs(record["duration"] - info.duration) > 1 / 24000:
                raise ValueError("Tsumugi-Chords duration differs from the decoded source audio")
            if cancel_check():
                raise InterruptedError("Chord analysis cancelled")
            stream = tempfile.NamedTemporaryFile(
                mode="w", encoding="utf-8", suffix=".json", dir=cache_root, delete=False
            )
            pending = Path(stream.name)
            try:
                with stream:
                    json.dump(record, stream, ensure_ascii=False)
                if cancel_check():
                    raise InterruptedError("Chord analysis cancelled")
                pending.replace(destination)
            finally:
                pending.unlink(missing_ok=True)
            return record
