import unittest

from src.models.data_models import Config, ProcessingMode


class ConfigBackendSemanticsTests(unittest.TestCase):
    def test_default_backend_uses_muscriptor_large(self):
        config = Config()

        self.assertEqual(config.transcription_backend, "muscriptor")
        self.assertEqual(config.multi_instrument_model, "muscriptor")
        self.assertEqual(config.muscriptor_model, "large")
        self.assertEqual(Config.from_dict({}).get_effective_multi_instrument_model(), "muscriptor")
    def test_from_dict_rejects_aria_as_smart_multi_instrument_backend(self):
        with self.assertRaisesRegex(ValueError, "requires transcription_backend"):
            Config.from_dict(
                {
                    "transcription_backend": "aria_amt",
                    "multi_instrument_model": "muscriptor",
                }
            )

    def test_fixed_piano_legacy_aria_backend_preserves_saved_multi_backend(self):
        config = Config.from_dict(
            {
                "processing_mode": "piano_aria_amt",
                "transcription_backend": "aria_amt",
                "multi_instrument_model": "muscriptor",
            }
        )

        self.assertEqual(config.processing_mode, "piano_aria_amt")
        self.assertEqual(config.transcription_backend, "muscriptor")
        self.assertEqual(config.multi_instrument_model, "muscriptor")

    def test_fixed_piano_legacy_aria_backend_rejects_invalid_saved_multi_backend(self):
        with self.assertRaisesRegex(ValueError, "multi_instrument_model"):
            Config.from_dict(
                {
                    "processing_mode": "piano_aria_amt",
                    "transcription_backend": "aria_amt",
                    "multi_instrument_model": "unknown",
                }
            )

    def test_invalid_backend_raises_validation_error(self):
        with self.assertRaisesRegex(ValueError, "transcription_backend"):
            Config(transcription_backend="unknown", multi_instrument_model="unknown")

    def test_mutated_unknown_backend_is_not_replaced_by_stale_legacy_value(self):
        config = Config(
            transcription_backend="muscriptor",
            multi_instrument_model="muscriptor",
        )
        config.transcription_backend = "unknown"

        with self.assertRaisesRegex(ValueError, "transcription_backend"):
            config.validate()

    def test_invalid_processing_mode_raises_validation_error(self):
        with self.assertRaisesRegex(ValueError, "processing_mode"):
            Config(processing_mode="unknown")

    def test_legacy_piano_processing_mode_maps_to_smart(self):
        config = Config(processing_mode="piano")

        self.assertEqual(config.processing_mode, "smart")

    def test_midi_track_mode_defaults_to_multi_track(self):
        config = Config()

        self.assertEqual(config.midi_track_mode, "multi_track")

    def test_invalid_midi_track_mode_raises_validation_error(self):
        with self.assertRaisesRegex(ValueError, "midi_track_mode"):
            Config(midi_track_mode="official_single")

    def test_from_dict_preserves_single_midi_track_mode(self):
        config = Config.from_dict({"midi_track_mode": "single_track"})

        self.assertEqual(config.midi_track_mode, "single_track")
        self.assertEqual(config.to_dict()["midi_track_mode"], "single_track")

    def test_removed_routes_are_rejected_without_fallback(self):
        for name in ("vocal_split", "six_stem_split"):
            with self.subTest(name=name), self.assertRaisesRegex(ValueError, "processing_mode"):
                Config.from_dict({"processing_mode": name})
        for field in ("transcription_backend", "multi_instrument_model"):
            for name in ("yourmt3", "miros"):
                with self.subTest(field=field, name=name), self.assertRaises(ValueError):
                    Config.from_dict({field: name})

    def test_restored_processing_modes_are_valid(self):
        for restored_mode in (
            "piano_transkun",
            "piano_transkun_v2_aug",
            "piano_aria_amt",
            "piano_bytedance_pedal",
        ):
            with self.subTest(restored_mode=restored_mode):
                config = Config(processing_mode=restored_mode)

                self.assertEqual(config.processing_mode, restored_mode)

    def test_processing_mode_enum_has_exact_six_product_routes(self):
        product_routes = {
            mode.value for mode in ProcessingMode if mode.value != ProcessingMode.PIANO.value
        }

        self.assertEqual(
            product_routes,
            {
                "smart",
                "dettato",
                "piano_transkun",
                "piano_transkun_v2_aug",
                "piano_aria_amt",
                "piano_bytedance_pedal",
            },
        )


if __name__ == "__main__":
    unittest.main()
