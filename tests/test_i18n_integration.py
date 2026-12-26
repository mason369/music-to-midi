import json
import os
from pathlib import Path
import re
import sys
import types
import unittest
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

try:
    import mido  # noqa: F401
except ImportError:
    mido_stub = types.ModuleType("mido")
    mido_stub.__spec__ = None

    class _Dummy:
        pass

    mido_stub.MidiFile = _Dummy
    mido_stub.MidiTrack = _Dummy
    mido_stub.Message = _Dummy
    mido_stub.MetaMessage = _Dummy
    sys.modules.setdefault("mido", mido_stub)

from PyQt6.QtWidgets import QApplication, QLabel

from src.gui.main_window import MainWindow
from src.gui.widgets.dropzone import _display_file_name
from src.i18n.translator import set_language, t
from src.models.data_models import Config


def _flatten_i18n_keys(data, prefix=""):
    keys = set()
    for key, value in data.items():
        full_key = f"{prefix}.{key}" if prefix else key
        if isinstance(value, dict):
            keys.update(_flatten_i18n_keys(value, full_key))
        else:
            keys.add(full_key)
    return keys


class TestDesktopI18nIntegration(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._app = QApplication.instance() or QApplication([])

    def tearDown(self):
        set_language("zh_CN")

    def _window(self, language="zh_CN"):
        with mock.patch.object(MainWindow, "_start_gpu_detection", return_value=None):
            return MainWindow(Config(language=language))

    def test_main_window_honors_config_language_at_startup(self):
        window = self._window("en_US")
        try:
            self.assertEqual(window.windowTitle(), "Music to MIDI")
            self.assertEqual(
                [action.text() for action in window.menuBar().actions()],
                ["File", "Edit", "View", "Help"],
            )
        finally:
            window.close()

    def test_language_switch_refreshes_menus_header_and_action_icons(self):
        window = self._window("zh_CN")
        try:
            set_language("en_US")
            window._update_translations()

            self.assertEqual(
                [action.text() for action in window.menuBar().actions()],
                ["File", "Edit", "View", "Help"],
            )
            labels = [label.text() for label in window.findChildren(QLabel)]
            self.assertIn("Music to MIDI", labels)
            self.assertIn("Audio to editable MIDI", labels)
            self.assertEqual(window.start_btn.text(), "▶  Convert")
            self.assertEqual(window.stop_btn.text(), "■  Stop")
        finally:
            window.close()

    def test_language_switch_refreshes_selected_file_prefix(self):
        window = self._window("zh_CN")
        try:
            window.dropzone._set_file(r"C:\tmp\song.wav")

            set_language("en_US")
            window._update_translations()

            self.assertEqual(window.dropzone.file_label.text(), "Selected file: song.wav")
        finally:
            window.close()

    def test_standalone_chords_without_a_main_result_and_live_language_switch(self):
        from tempfile import TemporaryDirectory

        from PyQt6.QtCore import Qt
        from PyQt6.QtTest import QTest
        from PyQt6.QtWidgets import QFileDialog
        from src.gui.widgets.chord_playback_controls import ChordPlaybackControls
        from src.utils.tsumugi_runtime import CHECKPOINT_SHA256, RECIPE_ID, SOURCE_REVISION

        record = dict(
            id="tsumugi_chords", recipe=RECIPE_ID, source_revision=SOURCE_REVISION,
            checkpoint_sha256=CHECKPOINT_SHA256, frame_seconds=0.04, duration=1.0,
            beats=[], downbeats=[], segments=[dict(start=0, end=1, label="N", symbol="N")],
        )
        window = self._window()
        try:
            with TemporaryDirectory() as directory:
                target = Path(directory) / "chords.mid"
                window.show()
                with (
                    mock.patch.object(QFileDialog, "getOpenFileName", return_value=("song.wav", "")),
                    mock.patch.object(QFileDialog, "getSaveFileName", return_value=(str(target), "")),
                    mock.patch("src.gui.widgets.chord_midi_page.analyze_audio_chords", return_value=record),
                ):
                    QTest.mouseClick(window.chord_convert_button, Qt.MouseButton.LeftButton)
                    page = window.workspace_tabs.currentWidget()
                    self.assertTrue(page.worker.wait(5000))
                    self._app.processEvents()
                self.assertTrue(target.is_file())
                self.assertEqual(page.state, "empty")
                self.assertIsNone(window._last_result)
                controls = ChordPlaybackControls(window)
                for language, mode, status in [
                    ("en_US", "Highlight chords", "Empty track"),
                    ("zh_CN", "高亮和弦", "空音轨"),
                ]:
                    set_language(language)
                    window._update_translations()
                    controls.note_view.setCurrentIndex(2)
                    controls.update_translations()
                    self.assertEqual(controls.note_view.currentText(), mode)
                    self.assertEqual(controls.note_view.currentData(), "highlight")
                    self.assertIn(status, page.status.text())
                    self.assertIn("song", window.workspace_tabs.tabText(2))
                QTest.mouseClick(page.close_button, Qt.MouseButton.LeftButton)
                self.assertEqual(window.workspace_tabs.count(), 2)
                self.assertEqual(window.workspace_tabs.currentIndex(), 0)
        finally:
            window.close()

    def test_selected_file_display_name_handles_windows_and_posix_paths(self):
        self.assertEqual(_display_file_name(r"C:\tmp\song.wav"), "song.wav")
        self.assertEqual(_display_file_name("/tmp/song.wav"), "song.wav")

    def test_completion_dialog_summary_keys_are_translated(self):
        set_language("en_US")
        self.assertEqual(t("dialogs.complete.processing_time"), "Processing Time")
        self.assertEqual(t("dialogs.complete.midi_file"), "MIDI File")
        self.assertEqual(t("dialogs.complete.track_count"), "Track Count")
        self.assertEqual(t("dialogs.complete.note_count"), "Note Count")
        self.assertEqual(t("dialogs.complete.seconds_suffix"), "s")

        set_language("zh_CN")
        self.assertEqual(t("dialogs.complete.processing_time"), "处理时间")
        self.assertEqual(t("dialogs.complete.midi_file"), "MIDI文件")
        self.assertEqual(t("dialogs.complete.track_count"), "轨道数")
        self.assertEqual(t("dialogs.complete.note_count"), "音符数")
        self.assertEqual(t("dialogs.complete.seconds_suffix"), "秒")

    def test_status_memory_key_is_translated(self):
        set_language("en_US")
        self.assertEqual(t("status.video_memory"), "VRAM")

        set_language("zh_CN")
        self.assertEqual(t("status.video_memory"), "显存")

    def test_cancelled_status_key_is_translated(self):
        set_language("en_US")
        self.assertEqual(t("status.cancelled"), "Processing cancelled")
        self.assertEqual(
            t("status.cancelling"),
            "Cancelling; waiting for the current inference to stop safely…",
        )

        set_language("zh_CN")
        self.assertEqual(t("status.cancelled"), "处理已取消")
        self.assertEqual(
            t("status.cancelling"),
            "正在取消，等待当前推理安全停止…",
        )

    def test_pipeline_progress_helpers_are_translated(self):
        from src.core.pipeline import MusicToMidiPipeline

        english_pipeline = MusicToMidiPipeline(Config(language="en_US"))
        self.assertEqual(english_pipeline._pt("progress.analyzing_audio"), "Analyzing audio...")
        self.assertEqual(
            english_pipeline._pt("progress.complete_elapsed", seconds="1.2"),
            "Complete, elapsed 1.2 seconds",
        )

        chinese_pipeline = MusicToMidiPipeline(Config(language="zh_CN"))
        self.assertEqual(chinese_pipeline._pt("progress.analyzing_audio"), "正在分析音频...")
        self.assertEqual(
            chinese_pipeline._pt("progress.complete_elapsed", seconds="1.2"),
            "处理完成，耗时 1.2 秒",
        )

    def test_translation_files_have_matching_keys(self):
        zh = json.loads(Path("src/i18n/zh_CN.json").read_text(encoding="utf-8"))
        en = json.loads(Path("src/i18n/en_US.json").read_text(encoding="utf-8"))

        self.assertEqual(_flatten_i18n_keys(zh), _flatten_i18n_keys(en))

    def test_legacy_translation_shell_is_removed_but_current_paths_remain(self):
        for language in ("zh_CN", "en_US"):
            with self.subTest(language=language):
                catalog = json.loads(Path(f"src/i18n/{language}.json").read_text(encoding="utf-8"))
                keys = _flatten_i18n_keys(catalog)
                self.assertIn("settings.general.language", keys)
                self.assertIn("main.tracks.title", keys)
                self.assertNotIn("main.output.options.saveTracks", keys)
                self.assertNotIn("space.mode.vocal_split_info", keys)
                self.assertNotIn("main.progress.stages.separation", keys)

                legacy_keys = {
                    "main.engine.label",
                    "main.engine.aria_amt",
                    "main.engine.aria_amt_piano_stem",
                    "main.engine.aria_amt_tooltip",
                    "main.engine.aria_amt_general_hint",
                    "main.engine.aria_amt_six_stem_hint",
                    "main.engine.aria_amt_with_miros_hint",
                    "main.tracks.vocals",
                    "main.tracks.program",
                    "main.programs.piano",
                    "main.output.options.generateMidi",
                    "main.output.options.vocalsOnly",
                    "settings.title",
                    "settings.processing.title",
                    "settings.midi.title",
                    "settings.buttons.ok",
                    "progress.separating_vocals_accompaniment_detail",
                    "progress.elapsed_remaining",
                    "progress.splitting_midi_by_family",
                }
                self.assertTrue(legacy_keys.isdisjoint(keys))

    def test_static_translation_references_exist(self):
        zh = json.loads(Path("src/i18n/zh_CN.json").read_text(encoding="utf-8"))
        available_keys = _flatten_i18n_keys(zh)
        reference_pattern = re.compile(r"(?:\bt|\bst|_pt|\.t)\(\s*['\"]([A-Za-z0-9_.]+)['\"]")

        referenced_keys = set()
        source_paths = list(Path("src").rglob("*.py")) + [Path("space/app.py")]
        for path in source_paths:
            text = path.read_text(encoding="utf-8")
            referenced_keys.update(reference_pattern.findall(text))

        missing = sorted(key for key in referenced_keys if key not in available_keys)
        self.assertEqual(missing, [])


if __name__ == "__main__":
    unittest.main()
