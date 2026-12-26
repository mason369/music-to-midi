import os
import sys
import types
import unittest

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

from PyQt6.QtWidgets import QApplication

from src.gui.widgets.track_panel import TrackPanel
from src.i18n.translator import set_language


class TestBackendSelectorUi(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._app = QApplication.instance() or QApplication([])
        set_language("en_US")

    def setUp(self):
        set_language("en_US")

    def test_modes_and_muscriptor_controls(self):
        panel = TrackPanel()
        modes = [panel.mode_combo.itemData(i) for i in range(panel.mode_combo.count())]
        self.assertEqual(modes, ["smart", "dettato", "piano_transkun", "piano_transkun_v2_aug",
                                 "piano_aria_amt", "piano_bytedance_pedal"])
        self.assertEqual(panel.get_muscriptor_model(), "large")
        self.assertEqual(panel.get_muscriptor_processing_chain(), "official")
        panel.set_muscriptor_processing_chain("telknet")
        panel.set_muscriptor_model("medium")
        for mode in modes[1:]:
            panel.set_processing_mode(mode)
            self.assertTrue(panel._muscriptor_model_row.isHidden())
            self.assertTrue(panel._muscriptor_processing_chain_row.isHidden())
            self.assertTrue(panel.muscriptor_instrument_selector.isHidden())
        panel.set_processing_mode("smart")
        self.assertFalse(panel._muscriptor_model_row.isHidden())
        self.assertEqual(panel.get_muscriptor_model(), "medium")
        self.assertEqual(panel.get_muscriptor_processing_chain(), "telknet")
        self.assertFalse(hasattr(panel, "yourmt3_model_combo"))
        with self.assertRaises(ValueError):
            panel.set_processing_mode("vocal_split")

    def test_restored_dedicated_piano_mode_remains_selectable(self):
        panel = TrackPanel()
        panel.set_processing_mode("piano_bytedance_pedal")

        self.assertEqual(panel.get_processing_mode(), "piano_bytedance_pedal")

    def test_bytedance_pedal_mode_explains_pedal_scope_when_selected(self):
        panel = TrackPanel()
        panel.set_processing_mode("piano_bytedance_pedal")

        self.assertFalse(panel.model_info_card.isHidden())
        self.assertIn("Pedal-Aware", panel.mode_desc_label.text())
        self.assertIn("CC64", panel.hint_label.text())
        self.assertFalse(hasattr(panel, "model_hint_label"))

    def test_custom_tempo_accepts_ten_bpm_without_reverting_to_default(self):
        panel = TrackPanel()

        self.assertTrue(panel.custom_bpm_spin.isHidden())
        self.assertFalse(panel.custom_bpm_spin.isEnabled())

        panel.set_tempo_mode("adaptive")
        self.assertTrue(panel.custom_bpm_spin.isHidden())
        self.assertFalse(panel.custom_bpm_spin.isEnabled())

        panel.set_custom_bpm(30.0)

        self.assertEqual(panel.custom_bpm_spin.value(), 30.0)
        self.assertEqual(panel.get_custom_bpm(), 30.0)
        self.assertFalse(panel.custom_bpm_spin.isHidden())
        self.assertTrue(panel.custom_bpm_spin.isEnabled())

        panel.set_processing_controls_enabled(False)
        self.assertFalse(panel.custom_bpm_spin.isHidden())
        self.assertFalse(panel.custom_bpm_spin.isEnabled())

        panel.set_processing_controls_enabled(True)
        panel.set_tempo_mode("fixed_auto")
        self.assertTrue(panel.custom_bpm_spin.isHidden())
        self.assertFalse(panel.custom_bpm_spin.isEnabled())
        self.assertIsNone(panel.get_custom_bpm())


if __name__ == "__main__":
    unittest.main()
