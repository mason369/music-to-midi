import unittest
from unittest import mock

import download_sota_models
from src.models.data_models import MuscriptorModel


class SotaModelDownloaderTests(unittest.TestCase):
    def test_default_transkun_validation_rejects_unavailable_or_wrong_package(self):
        reason = "Transkun package version mismatch: expected 2.0.1, got 2.0.0"
        with mock.patch.object(
            download_sota_models.TranskunTranscriber,
            "get_unavailable_reason",
            return_value=reason,
        ):
            with self.assertRaisesRegex(
                RuntimeError,
                "Default TransKun 2.0.1 runtime validation failed.*version mismatch",
            ):
                download_sota_models.validate_default_transkun_runtime()

    def test_default_transkun_validation_rejects_invalid_packaged_resources(self):
        with mock.patch.object(
            download_sota_models,
            "TranskunTranscriber",
        ) as transkun_class:
            transkun_class.get_unavailable_reason.return_value = ""
            transkun_class.return_value.is_model_available.return_value = False

            with self.assertRaisesRegex(
                RuntimeError,
                "packaged resources are missing or failed exact identity validation",
            ) as raised:
                download_sota_models.validate_default_transkun_runtime()

        error = str(raised.exception)
        self.assertIn(download_sota_models.TRANSKUN_WEIGHT_SHA256, error)
        self.assertIn(download_sota_models.TRANSKUN_CONF_SHA256, error)

    def test_default_transkun_validation_reports_exact_runtime_identity(self):
        with mock.patch.object(
            download_sota_models,
            "TranskunTranscriber",
        ) as transkun_class:
            transkun_class.get_unavailable_reason.return_value = ""
            transkun_class.return_value.is_model_available.return_value = True

            result = download_sota_models.validate_default_transkun_runtime()

        self.assertEqual(result["package"], "transkun")
        self.assertEqual(result["version"], "2.0.1")
        self.assertEqual(result["weight_name"], "2.0.pt")
        self.assertEqual(result["weight_sha256"], download_sota_models.TRANSKUN_WEIGHT_SHA256)
        self.assertEqual(result["config_name"], "2.0.conf")
        self.assertEqual(result["config_sha256"], download_sota_models.TRANSKUN_CONF_SHA256)

    def test_download_sota_models_stops_on_default_transkun_validation_failure(self):
        failure = RuntimeError("default TransKun identity mismatch")
        with (
            mock.patch.object(
                download_sota_models,
                "preflight_muscriptor_download_access",
            ),
            mock.patch.object(
                download_sota_models,
                "validate_default_transkun_runtime",
                side_effect=failure,
            ),
            mock.patch.object(
                download_sota_models,
                "download_beat_this_model",
            ) as beat_mock,
        ):
            with self.assertRaisesRegex(RuntimeError, "identity mismatch"):
                download_sota_models.download_sota_models()

        beat_mock.assert_not_called()

    def test_download_sota_models_stops_before_other_assets_when_gated_access_fails(self):
        failure = RuntimeError("MuScriptor gated access missing")
        with (
            mock.patch.object(
                download_sota_models,
                "preflight_muscriptor_download_access",
                side_effect=failure,
            ),
            mock.patch.object(
                download_sota_models,
                "validate_default_transkun_runtime",
            ) as transkun_mock,
        ):
            with self.assertRaisesRegex(RuntimeError, "gated access missing"):
                download_sota_models.download_sota_models()

        transkun_mock.assert_not_called()


    def test_aggregate_prepares_only_direct_models_and_shared_resources(self):
        from contextlib import ExitStack

        with ExitStack() as stack:
            calls = {
                name: stack.enter_context(mock.patch.object(download_sota_models, name))
                for name in (
                    "preflight_muscriptor_download_access", "validate_default_transkun_runtime",
                    "download_beat_this_model", "download_transkun_v2_aug_model",
                    "download_aria_model", "download_bytedance_piano_model",
                    "download_dettato_model", "download_muscriptor_model", "download_muscriptor_soundfont",
                    "prepare_tsumugi", "download_fluidsynth_windows", "download_musescore_runtime",
                )
            }
            calls["download_muscriptor_model"].side_effect = lambda size: (size.value, "config")
            result = download_sota_models.download_sota_models()

        self.assertEqual(set(result), {
            "transkun", "transkun_v2_aug", "aria_amt", "bytedance_piano",
            "dettato", "muscriptor", "tsumugi", "beat_this",
        })
        self.assertEqual(set(result["muscriptor"]["models"]), {"small", "medium", "large"})
        self.assertEqual(result["muscriptor"]["weights"], "large")
        self.assertEqual(calls.pop("download_muscriptor_model").call_args_list,
                         [mock.call(size) for size in MuscriptorModel])
        for call in calls.values():
            call.assert_called_once()


if __name__ == "__main__":
    unittest.main()
