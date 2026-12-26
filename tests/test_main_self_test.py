import io
import os
import sys
import tempfile
import types
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import Mock, patch

import src.main as main_module


class MainSelfTestTests(unittest.TestCase):
    def test_preload_bundled_windows_vc_runtime_loads_complete_absolute_set(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            expected_paths = [
                root / "msvcp140.dll",
                root / "vcruntime140.dll",
                root / "vcruntime140_1.dll",
            ]
            for path in expected_paths:
                path.write_bytes(b"dll")

            handles = [object(), object(), object()]
            with (
                patch.object(sys, "frozen", True, create=True),
                patch.object(main_module, "os", types.SimpleNamespace(name="nt")),
                patch.object(main_module, "get_bundle_roots", return_value=[root]),
                patch.object(main_module, "_BUNDLED_VC_RUNTIME_HANDLES", []) as retained_handles,
                patch("ctypes.WinDLL", side_effect=handles, create=True) as win_dll,
            ):
                main_module._preload_bundled_windows_vc_runtime()

        self.assertEqual(
            [Path(call.args[0]) for call in win_dll.call_args_list],
            expected_paths,
        )
        self.assertEqual(retained_handles, handles)

    def test_preload_bundled_windows_vc_runtime_fails_for_incomplete_set(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "msvcp140.dll").write_bytes(b"dll")
            with (
                patch.object(sys, "frozen", True, create=True),
                patch.object(main_module, "os", types.SimpleNamespace(name="nt")),
                patch.object(main_module, "get_bundle_roots", return_value=[root]),
                patch.object(main_module, "_BUNDLED_VC_RUNTIME_HANDLES", []),
                patch("ctypes.WinDLL", create=True) as win_dll,
            ):
                with self.assertRaisesRegex(RuntimeError, "missing its required Visual"):
                    main_module._preload_bundled_windows_vc_runtime()

        win_dll.assert_not_called()

    def test_prepare_torch_runtime_accepts_torchaudio_without_legacy_backend_setter(self):
        fake_torch = types.ModuleType("torch")
        fake_torchaudio = types.ModuleType("torchaudio")

        with (
            patch.object(
                main_module,
                "_preload_bundled_windows_vc_runtime",
            ),
            patch.object(
                sys,
                "frozen",
                True,
                create=True,
            ),
            patch(
                "platform.system",
                return_value="Linux",
            ),
            patch.dict(
                sys.modules,
                {
                    "torch": fake_torch,
                    "torchaudio": fake_torchaudio,
                },
            ),
        ):
            main_module._prepare_torch_runtime_before_pyqt()


    def test_gui_runtime_self_test_loads_qt_and_requires_cuda(self):
        fake_logger = Mock()
        fake_qt_widgets = types.ModuleType("PyQt6.QtWidgets")
        fake_qt_widgets.QApplication = object
        stdout = io.StringIO()

        with (
            patch.object(main_module, "setup_chinese_environment"),
            patch.object(main_module, "get_logs_dir", return_value="logs"),
            patch.object(main_module, "setup_logger", return_value=fake_logger),
            patch("src.utils.gpu_utils.get_accelerator_type", return_value="cuda"),
            patch("src.utils.gpu_utils.get_device", return_value="cuda:0"),
            patch("src.utils.gpu_utils.ensure_accelerator_runtime_compatibility") as ensure_runtime,
            patch.dict(os.environ, {"MUSIC_TO_MIDI_ACCELERATOR": "cuda"}),
            patch.object(main_module, "_prepare_torch_runtime_before_pyqt") as prepare_runtime,
            patch.dict(
                sys.modules,
                {
                    "PyQt6.QtWidgets": fake_qt_widgets,
                },
            ),
            redirect_stdout(stdout),
        ):
            exit_code = main_module._run_gui_runtime_self_test()

        self.assertEqual(exit_code, 0)
        prepare_runtime.assert_called_once_with()
        ensure_runtime.assert_called_once_with("cuda:0")
        self.assertIn("GUI + Qt + PyTorch CUDA", stdout.getvalue())

    def test_gui_package_self_test_checks_cuda_stack_without_device_detection(self):
        fake_logger = Mock()
        fake_qt_widgets = types.ModuleType("PyQt6.QtWidgets")
        fake_qt_widgets.QApplication = object
        fake_torch = types.ModuleType("torch")
        fake_torch.__version__ = "2.7.0+cu128"
        stdout = io.StringIO()

        with (
            patch.object(main_module, "setup_chinese_environment"),
            patch.object(main_module, "get_logs_dir", return_value="logs"),
            patch.object(main_module, "setup_logger", return_value=fake_logger),
            patch.dict(os.environ, {"MUSIC_TO_MIDI_ACCELERATOR": "cuda"}),
            patch.object(main_module, "_prepare_torch_runtime_before_pyqt") as prepare_runtime,
            patch("src.utils.gpu_utils.get_device") as get_device,
            patch.dict(
                sys.modules,
                {
                    "PyQt6.QtWidgets": fake_qt_widgets,
                    "torch": fake_torch,
                },
            ),
            redirect_stdout(stdout),
        ):
            exit_code = main_module._run_gui_package_self_test()

        self.assertEqual(exit_code, 0)
        prepare_runtime.assert_called_once_with()
        get_device.assert_not_called()
        self.assertIn("device not executed", stdout.getvalue())
        self.assertIn("without accelerator device execution", fake_logger.info.call_args.args[0])

    def test_gui_package_self_test_checks_xpu_stack_without_device_detection(self):
        fake_logger = Mock()
        fake_qt_widgets = types.ModuleType("PyQt6.QtWidgets")
        fake_qt_widgets.QApplication = object
        fake_torch = types.ModuleType("torch")
        fake_torch.__version__ = "2.11.0+xpu"

        with (
            patch.object(main_module, "setup_chinese_environment"),
            patch.object(main_module, "get_logs_dir", return_value="logs"),
            patch.object(main_module, "setup_logger", return_value=fake_logger),
            patch.dict(os.environ, {"MUSIC_TO_MIDI_ACCELERATOR": "xpu"}),
            patch.object(main_module, "_prepare_torch_runtime_before_pyqt") as prepare_runtime,
            patch("src.utils.gpu_utils.get_device") as get_device,
            patch.dict(
                sys.modules,
                {
                    "PyQt6.QtWidgets": fake_qt_widgets,
                    "torch": fake_torch,
                },
            ),
        ):
            exit_code = main_module._run_gui_package_self_test()

        self.assertEqual(exit_code, 0)
        prepare_runtime.assert_called_once_with()
        get_device.assert_not_called()

    def test_self_test_succeeds_when_windowed_binary_has_no_stdout(self):
        fake_logger = Mock()

        class FakeMuscriptorTranscriber:
            def __init__(self, _config):
                pass

            @staticmethod
            def is_selected_model_available():
                return True

            def unload_model(self):
                pass

        with (
            patch.object(main_module, "setup_chinese_environment"),
            patch.object(main_module, "get_logs_dir", return_value="logs"),
            patch.object(main_module, "setup_logger", return_value=fake_logger),
            patch.object(sys, "stdout", None),
        ):
            exit_code = main_module._run_self_test(
                transcriber_cls=FakeMuscriptorTranscriber,
                load_model=False,
            )

        self.assertEqual(exit_code, 0)

    def test_self_test_loads_and_unloads_model_when_backend_is_available(self):
        fake_logger = Mock()
        calls = []

        class FakeMuscriptorTranscriber:
            def __init__(self, _config):
                calls.append("init")

            @staticmethod
            def is_selected_model_available():
                calls.append("is_available")
                return True

            def load_model(self):
                calls.append("load_model")

            def unload_model(self):
                calls.append("unload_model")

        stdout = io.StringIO()
        with (
            patch.object(main_module, "setup_chinese_environment"),
            patch.object(main_module, "get_logs_dir", return_value="logs"),
            patch.object(main_module, "setup_logger", return_value=fake_logger),
            redirect_stdout(stdout),
        ):
            exit_code = main_module._run_self_test(transcriber_cls=FakeMuscriptorTranscriber)

        self.assertEqual(exit_code, 0)
        self.assertEqual(calls, ["init", "is_available", "load_model", "unload_model"])
        self.assertIn("SELF-TEST OK", stdout.getvalue())

    def test_self_test_can_check_muscriptor_without_loading_model(self):
        fake_logger = Mock()
        calls = []

        class FakeMuscriptorTranscriber:
            def __init__(self, _config):
                calls.append("init")

            @staticmethod
            def is_selected_model_available():
                calls.append("is_available")
                return True

            def load_model(self):
                calls.append("load_model")

            def unload_model(self):
                calls.append("unload_model")

        stdout = io.StringIO()
        with (
            patch.object(main_module, "setup_chinese_environment"),
            patch.object(main_module, "get_logs_dir", return_value="logs"),
            patch.object(main_module, "setup_logger", return_value=fake_logger),
            redirect_stdout(stdout),
        ):
            exit_code = main_module._run_self_test(
                transcriber_cls=FakeMuscriptorTranscriber,
                success_message="SELF-TEST OK: MuScriptor Large available without model load",
                load_model=False,
            )

        self.assertEqual(exit_code, 0)
        self.assertEqual(calls, ["init", "is_available", "unload_model"])
        self.assertIn("without model load", stdout.getvalue())

    def test_self_test_returns_one_with_reason_when_muscriptor_unavailable(self):
        fake_logger = Mock()

        class FakeMuscriptorTranscriber:
            def __init__(self, config):
                pass

            @staticmethod
            def is_selected_model_available():
                return False

            @staticmethod
            def get_unavailable_reason():
                return "缺少打包依赖"

        stdout = io.StringIO()
        with (
            patch.object(main_module, "setup_chinese_environment"),
            patch.object(main_module, "get_logs_dir", return_value="logs"),
            patch.object(main_module, "setup_logger", return_value=fake_logger),
            redirect_stdout(stdout),
        ):
            exit_code = main_module._run_self_test(transcriber_cls=FakeMuscriptorTranscriber)

        self.assertEqual(exit_code, 1)
        self.assertIn("缺少打包依赖", stdout.getvalue())

    def test_main_help_exits_before_gui_startup_and_torch_preload(self):
        from src.i18n.translator import set_language

        set_language("zh_CN")
        stdout = io.StringIO()
        with (
            patch.object(sys, "argv", ["MusicToMidi.exe", "--help"]),
            patch.object(main_module, "_prepare_torch_runtime_before_pyqt") as prepare_torch,
            patch("PyQt6.QtWidgets.QApplication", create=True) as qapplication,
            redirect_stdout(stdout),
        ):
            with self.assertRaises(SystemExit) as cm:
                main_module.main()

        self.assertEqual(cm.exception.code, 0)
        self.assertIn("用法: python -m src.main", stdout.getvalue())
        self.assertIn("检查并加载 MuScriptor Large", stdout.getvalue())
        self.assertIn("--self-test", stdout.getvalue())
        self.assertIn("--self-test-no-load", stdout.getvalue())
        self.assertNotIn("--self-test-miros", stdout.getvalue())
        prepare_torch.assert_not_called()
        qapplication.assert_not_called()

    def test_main_dispatches_self_test_no_load_before_gui_startup_and_torch_preload(self):
        with (
            patch.object(sys, "argv", ["MusicToMidi.exe", "--self-test-no-load"]),
            patch.object(
                main_module,
                "_run_self_test",
                return_value=0,
            ) as self_test,
            patch.object(main_module, "_prepare_torch_runtime_before_pyqt") as prepare_torch,
            patch(
                "PyQt6.QtWidgets.QApplication",
                create=True,
            ) as qapplication,
        ):
            with self.assertRaises(SystemExit) as cm:
                main_module.main()

        self.assertEqual(cm.exception.code, 0)
        self_test.assert_called_once_with(
            success_message="SELF-TEST OK: MuScriptor Large available without model load",
            load_model=False,
        )
        prepare_torch.assert_not_called()
        qapplication.assert_not_called()

    def test_main_dispatches_gui_runtime_self_test_before_normal_gui_startup(self):
        with (
            patch.object(sys, "argv", ["MusicToMidi.exe", "--self-test-gui-runtime"]),
            patch.object(main_module, "_run_gui_runtime_self_test", return_value=0) as self_test,
            patch.object(main_module, "_prepare_torch_runtime_before_pyqt") as normal_prepare,
            patch("PyQt6.QtWidgets.QApplication", create=True) as qapplication,
        ):
            with self.assertRaises(SystemExit) as cm:
                main_module.main()

        self.assertEqual(cm.exception.code, 0)
        self_test.assert_called_once_with()
        normal_prepare.assert_not_called()
        qapplication.assert_not_called()

    def test_main_dispatches_gui_package_self_test_before_normal_gui_startup(self):
        with (
            patch.object(sys, "argv", ["MusicToMidi.exe", "--self-test-gui-package"]),
            patch.object(main_module, "_run_gui_package_self_test", return_value=0) as self_test,
            patch.object(main_module, "_prepare_torch_runtime_before_pyqt") as normal_prepare,
            patch("PyQt6.QtWidgets.QApplication", create=True) as qapplication,
        ):
            with self.assertRaises(SystemExit) as cm:
                main_module.main()

        self.assertEqual(cm.exception.code, 0)
        self_test.assert_called_once_with()
        normal_prepare.assert_not_called()
        qapplication.assert_not_called()
