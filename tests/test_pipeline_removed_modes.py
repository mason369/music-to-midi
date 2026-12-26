import importlib.util
import unittest
from pathlib import Path
from unittest.mock import patch

from src.core.pipeline import MusicToMidiPipeline
from src.models.data_models import Config


class TestRestoredProcessingModes(unittest.TestCase):
    def test_restored_backend_modules_are_importable(self):
        for module_name in (
            "src.core.aria_amt_transcriber",
            "src.core.bytedance_piano_transcriber",
            "src.core.transkun_transcriber",
            "src.core.transkun_v2_aug_transcriber",
            "src.core.muscriptor_transcriber",
        ):
            with self.subTest(module_name=module_name):
                self.assertIsNotNone(importlib.util.find_spec(module_name))

    def test_pipeline_constructs_restored_transcribers(self):
        pipeline = MusicToMidiPipeline(Config())

        self.assertTrue(hasattr(pipeline, "aria_amt_transcriber"))
        self.assertTrue(hasattr(pipeline, "bytedance_piano_transcriber"))
        self.assertTrue(hasattr(pipeline, "transkun_transcriber"))
        self.assertTrue(hasattr(pipeline, "transkun_v2_aug_transcriber"))

    def test_restored_modes_dispatch_to_their_specific_paths(self):
        cases = (
            ("smart", "_process_muscriptor_official"),
            ("piano_transkun", "_process_piano_transkun"),
            ("piano_transkun_v2_aug", "_process_piano_transkun_v2_aug"),
            ("piano_aria_amt", "_process_piano_aria_amt"),
            ("piano_bytedance_pedal", "_process_piano_bytedance_pedal"),
        )
        for restored_mode, method_name in cases:
            with self.subTest(restored_mode=restored_mode):
                config = Config()
                config.processing_mode = restored_mode
                pipeline = MusicToMidiPipeline(config)

                calls = []

                def fake_handler(audio_path, output_dir):
                    calls.append((audio_path, output_dir))
                    return f"{restored_mode}-result"

                setattr(pipeline, method_name, fake_handler)
                result = pipeline.process("input.wav", "output")

                self.assertEqual(result, f"{restored_mode}-result")
                self.assertEqual(
                    calls,
                    [(str(Path("input.wav").resolve()), "output")],
                )

    def test_pipeline_revalidates_mutated_mode_before_audio_conversion(self):
        config = Config()
        pipeline = MusicToMidiPipeline(config)
        config.processing_mode = "not_a_mode"

        with patch.object(
            pipeline,
            "_ensure_wav",
            side_effect=AssertionError("invalid config must stop before conversion"),
        ):
            with self.assertRaisesRegex(ValueError, "processing_mode"):
                pipeline.process("input.mp3", "output")

    def test_backend_error_message_does_not_duplicate_existing_prefix(self):
        message = MusicToMidiPipeline._format_backend_error(
            "MuScriptor",
            "转写失败",
            RuntimeError("MuScriptor 转写失败:\nworker boom"),
        )

        self.assertEqual(message, "MuScriptor 转写失败:\nworker boom")

    def test_backend_error_message_adds_prefix_to_plain_errors(self):
        message = MusicToMidiPipeline._format_backend_error(
            "MuScriptor",
            "转写失败",
            RuntimeError("worker boom"),
        )

        self.assertEqual(message, "MuScriptor 转写失败: worker boom")
