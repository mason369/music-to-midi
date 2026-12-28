import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from src.core import tsumugi_worker

GIB = 1024**3
# The device that exposed the defect: an 8 GB laptop GPU, 7.93 GiB usable.
LAPTOP_TOTAL = int(7.93 * GIB)


class ChordMemoryFractionTests(unittest.TestCase):
    def test_laptop_device_keeps_its_whole_song_headroom(self):
        fraction = tsumugi_worker.chord_memory_fraction(LAPTOP_TOTAL)
        allowed = LAPTOP_TOTAL * fraction
        # The reviewed failure: the whole-song recipe needed 4.75 GiB and the old
        # fixed 0.6 cap allowed 4.76 GiB, so a 16 MiB request failed with the
        # device still reporting 1.29 GiB free.
        self.assertGreater(fraction, 0.6)
        self.assertLessEqual(fraction, tsumugi_worker.MAX_MEMORY_FRACTION)
        self.assertGreater(allowed / GIB, 6.9)

    def test_reserve_is_absolute_not_a_fixed_share_of_the_card(self):
        for total in (4 * GIB, LAPTOP_TOTAL, 24 * GIB, 48 * GIB):
            with self.subTest(total=total):
                fraction = tsumugi_worker.chord_memory_fraction(total)
                reserved = total * (1 - fraction)
                expected = max(
                    tsumugi_worker.MIN_MEMORY_RESERVE_BYTES,
                    int(total * tsumugi_worker.MAX_MEMORY_RESERVE_RATIO),
                )
                self.assertAlmostEqual(reserved, expected, delta=1)

    def test_fraction_stays_inside_the_reviewed_bounds(self):
        for total in (0, -1, 256 * 1024**2, GIB, 2 * GIB, 8 * GIB, 80 * GIB):
            with self.subTest(total=total):
                fraction = tsumugi_worker.chord_memory_fraction(total)
                self.assertGreaterEqual(fraction, tsumugi_worker.MIN_MEMORY_FRACTION)
                self.assertLessEqual(fraction, tsumugi_worker.MAX_MEMORY_FRACTION)

    def test_override_is_honoured_only_inside_the_bounds(self):
        self.assertEqual(tsumugi_worker.chord_memory_fraction(LAPTOP_TOTAL, "0.8"), 0.8)
        self.assertEqual(
            tsumugi_worker.chord_memory_fraction(LAPTOP_TOTAL, "0.1"),
            tsumugi_worker.chord_memory_fraction(LAPTOP_TOTAL),
        )
        self.assertEqual(
            tsumugi_worker.chord_memory_fraction(LAPTOP_TOTAL, "not-a-number"),
            tsumugi_worker.chord_memory_fraction(LAPTOP_TOTAL),
        )
        self.assertEqual(
            tsumugi_worker.chord_memory_fraction(LAPTOP_TOTAL, "0.99"),
            tsumugi_worker.chord_memory_fraction(LAPTOP_TOTAL),
        )

    def test_unknown_device_memory_does_not_shrink_the_budget(self):
        self.assertEqual(
            tsumugi_worker.chord_memory_fraction(0), tsumugi_worker.MAX_MEMORY_FRACTION
        )


class ChordWorkerFailureTests(unittest.TestCase):
    def test_out_of_memory_error_names_the_actionable_cause(self):
        message = tsumugi_worker.chord_error_message(
            RuntimeError("CUDA out of memory. Tried to allocate 16.00 MiB.")
        )
        self.assertIn("Close applications that hold GPU memory", message)
        self.assertIn("CUDA out of memory", message)
        self.assertEqual(
            tsumugi_worker.chord_error_message(RuntimeError("something else")),
            "something else",
        )

    def test_failure_is_written_for_the_parent_and_exits_non_zero(self):
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / "output.json"
            audio = Path(tmp) / "input.wav"
            with patch.object(
                tsumugi_worker,
                "_transcribe_chords",
                side_effect=RuntimeError("CUDA out of memory. Tried to allocate 16.00 MiB."),
            ):
                code = tsumugi_worker.run_chord_worker(
                    ["--audio", str(audio), "--output", str(output)]
                )
            self.assertEqual(code, 1)
            self.assertFalse(output.exists())
            payload = json.loads(
                output.with_suffix(".error.json").read_text(encoding="utf-8")
            )
            self.assertFalse(payload["ok"])
            self.assertIn("Close applications that hold GPU memory", payload["error"])
            self.assertIn("RuntimeError", payload["traceback"])

    def test_success_writes_the_record_and_reports_zero(self):
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / "output.json"
            audio = Path(tmp) / "input.wav"

            def write_record(audio_path, destination):
                destination.write_text('{"id": "tsumugi_chords"}', encoding="utf-8")

            with patch.object(tsumugi_worker, "_transcribe_chords", side_effect=write_record):
                code = tsumugi_worker.run_chord_worker(
                    ["--audio", str(audio), "--output", str(output)]
                )
            self.assertEqual(code, 0)
            self.assertTrue(output.is_file())
            self.assertFalse(output.with_suffix(".error.json").exists())

    def test_missing_audio_argument_exits_through_argparse(self):
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / "output.json"
            with self.assertRaises(SystemExit):
                tsumugi_worker.run_chord_worker(["--output", str(output)])
            self.assertFalse(output.with_suffix(".error.json").exists())

    def test_write_failure_tolerates_missing_streams(self):
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / "output.json"
            with (
                patch.object(tsumugi_worker.sys, "stderr", None),
                patch.object(tsumugi_worker.sys, "stdout", None),
            ):
                try:
                    raise RuntimeError("boom")
                except RuntimeError as exc:
                    tsumugi_worker.write_failure(output, exc)
            payload = json.loads(
                output.with_suffix(".error.json").read_text(encoding="utf-8")
            )
            self.assertIn("boom", payload["error"])


class WorkerFailureDetailTests(unittest.TestCase):
    """The parent must surface a reason even when the captured log is empty."""

    @staticmethod
    def _command(output):
        return [
            "MusicToMidi.exe",
            "--tsumugi-worker",
            "--audio",
            str(output.with_name("input.wav")),
            "--output",
            str(output),
        ]

    def test_empty_log_falls_back_to_the_worker_failure_file(self):
        from src.core import chord_analysis

        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / "output.json"
            log = Path(tmp) / "model.log"
            log.write_text("", encoding="utf-8")
            output.with_suffix(".error.json").write_text(
                json.dumps(
                    {
                        "ok": False,
                        "error": "CUDA out of memory while running Tsumugi-Chords.",
                        "traceback": "Traceback (most recent call last): ...",
                    }
                ),
                encoding="utf-8",
            )
            detail = chord_analysis._worker_failure_detail(
                self._command(output), log, 1
            )
            self.assertIn("CUDA out of memory", detail)
            self.assertIn("Traceback", detail)

    def test_captured_log_wins_when_present(self):
        from src.core import chord_analysis

        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / "output.json"
            log = Path(tmp) / "model.log"
            log.write_text("real worker output\n", encoding="utf-8")
            detail = chord_analysis._worker_failure_detail(
                self._command(output), log, 1
            )
            self.assertEqual(detail, "real worker output")

    def test_reports_the_exit_code_when_nothing_else_is_available(self):
        from src.core import chord_analysis

        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / "output.json"
            log = Path(tmp) / "model.log"
            log.write_text("", encoding="utf-8")
            detail = chord_analysis._worker_failure_detail(
                self._command(output), log, 3
            )
            self.assertEqual(detail, "Chord analysis worker exited with code 3")


if __name__ == "__main__":
    unittest.main()
