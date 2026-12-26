import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from src.core.pipeline import MusicToMidiPipeline
from src.models.data_models import Config


class NoHiddenFallbackTests(unittest.TestCase):
    def test_ensure_wav_reports_ffmpeg_failure_without_librosa_retry(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            audio_path = tmp_path / "song.mp3"
            audio_path.write_bytes(b"not real audio")

            with patch("src.core.pipeline.get_ffmpeg_executable", return_value="ffmpeg"), patch(
                "src.core.pipeline.subprocess.run",
                side_effect=subprocess.CalledProcessError(
                    returncode=1,
                    cmd=["ffmpeg"],
                    stderr="invalid data found",
                ),
            ), patch.dict("sys.modules", {"librosa": None}):
                with self.assertRaisesRegex(RuntimeError, "(?s)FFmpeg.*invalid data found"):
                    MusicToMidiPipeline._ensure_wav(str(audio_path), str(tmp_path / "out"))

    def test_detect_beat_or_raise_reports_detector_failure(self):
        pipeline = MusicToMidiPipeline(Config())
        pipeline.beat_detector.detect = lambda _audio_path: (_ for _ in ()).throw(
            RuntimeError("beat backend unavailable")
        )

        with self.assertRaisesRegex(RuntimeError, "节拍检测失败.*beat backend unavailable"):
            pipeline._detect_beat_or_raise("song.wav")

    def test_detect_beat_or_raise_rejects_missing_beat_info(self):
        pipeline = MusicToMidiPipeline(Config())
        pipeline.beat_detector.detect = lambda _audio_path: None

        with self.assertRaisesRegex(RuntimeError, "未返回 BPM"):
            pipeline._detect_beat_or_raise("song.wav")
