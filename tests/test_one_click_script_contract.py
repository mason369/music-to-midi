import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]


class OneClickScriptContractTests(unittest.TestCase):
    def test_installers_preflight_gated_models_before_model_bundle(self):
        for script_name in ("install.ps1", "install.sh"):
            script = (REPO_ROOT / script_name).read_text(encoding="utf-8")

            preflight = script.index("preflight_muscriptor_download_access")
            aggregate_download = script.index("download_sota_models.py")
            self.assertLess(preflight, aggregate_download)
            self.assertIn("Small/Medium/Large gated", script)

    def test_windows_launcher_checks_aria_amt_package_and_model(self):
        script = (REPO_ROOT / "run.ps1").read_text(encoding="utf-8")

        self.assertIn("find_spec('amt.run')", script)
        self.assertIn("download_aria_amt_model.py", script)
        self.assertIn("Aria-AMT", script)

    def test_windows_launcher_checks_bytedance_pedal_package_and_model(self):
        script = (REPO_ROOT / "run.ps1").read_text(encoding="utf-8")

        self.assertIn("ByteDancePianoTranscriber", script)
        self.assertIn("download_bytedance_piano_model.py", script)
        self.assertIn("ByteDance Piano", script)

    def test_windows_launcher_checks_muscriptor_and_real_playback_assets(self):
        script = (REPO_ROOT / "run.ps1").read_text(encoding="utf-8")

        for expected in (
            "MuscriptorTranscriber._runtime_unavailable_reason()",
            'for model_size in ("small", "medium", "large")',
            "validate_hashes=False",
            "download_muscriptor_soundfont",
            "get_fluidsynth_executable",
        ):
            self.assertIn(expected, script)

    def test_windows_installer_downloads_aria_amt_model(self):
        script = (REPO_ROOT / "install.ps1").read_text(encoding="utf-8")

        self.assertIn("download_aria_amt_model.py", script)
        self.assertIn("Aria-AMT", script)
        self.assertIn("Python 3.11", script)
        self.assertIn("music-to-midi-requirements-{0}.txt", script)
        self.assertIn("-m src.utils.install_inference --only aria-amt --repair", script)
        self.assertIn("AriaAmtTranscriber.get_unavailable_reason()", script)
        self.assertIn("--force-reinstall", script)

    def test_windows_installer_rebuilds_incompatible_venv_and_never_reports_cancel_as_success(self):
        script = (REPO_ROOT / "install.ps1").read_text(encoding="utf-8")

        self.assertIn("Python 3.11-3.12/x64", script)
        self.assertIn("-m venv --clear", script)
        self.assertIn("exit 1", script[script.index("是否仍要继续安装？"):])

    def test_windows_installer_uses_verified_unique_native_runtime_downloads(self):
        script = (REPO_ROOT / "install.ps1").read_text(encoding="utf-8")

        for expected in (
            "music-to-midi-ffmpeg-{0}",
            "music-to-midi-vcredist-{0}",
            "Get-AuthenticodeSignature -LiteralPath $vcPath",
            "Microsoft Corporation",
            "非成功退出码",
            "ffmpeg 安装后仍无法在当前进程执行",
        ):
            self.assertIn(expected, script)

    def test_source_launchers_check_the_pinned_beat_this_asset_before_start(self):
        for script_name in ("run.ps1", "run.sh"):
            script = (REPO_ROOT / script_name).read_text(encoding="utf-8")

            self.assertIn("validate_beat_this_checkpoint", script)
            self.assertIn("Beat This final0", script)
        self.assertNotIn('Join-Path $env:TEMP "ffmpeg_extract"', script)
        self.assertNotIn('Join-Path $env:TEMP "vc_redist.x64.exe"', script)

    def test_windows_installer_downloads_bytedance_pedal_model(self):
        script = (REPO_ROOT / "install.ps1").read_text(encoding="utf-8")

        self.assertIn("download_bytedance_piano_model.py", script)
        self.assertIn("ByteDance Piano", script)

    def test_installers_use_blackwell_compatible_cuda_torch_for_cuda12(self):
        for script_name in ("install.ps1", "install.sh"):
            script = (REPO_ROOT / script_name).read_text(encoding="utf-8")

            self.assertIn("torch==2.7.0", script)
            self.assertIn("torchaudio==2.7.0", script)
            self.assertIn("torchvision==0.22.0", script)
            self.assertIn("https://download.pytorch.org/whl/cu128", script)
            self.assertIn("CUDA 12.8", script)
            self.assertNotIn("torch==2.4.0", script)
            self.assertNotIn("https://download.pytorch.org/whl/cu121", script)

    def test_requirements_pin_the_exact_supported_torch_trio(self):
        requirements = (REPO_ROOT / "requirements.txt").read_text(encoding="utf-8")

        self.assertIn("torch==2.7.0", requirements)
        self.assertIn("torchaudio==2.7.0", requirements)
        self.assertIn("torchvision==0.22.0", requirements)
        self.assertNotIn("torch>=", requirements)
        self.assertNotIn("torchaudio>=", requirements)
        self.assertNotIn("torchvision>=", requirements)

    def test_installers_require_and_probe_the_complete_nvidia_cuda_runtime(self):
        for script_name in ("install.ps1", "install.sh"):
            script = (REPO_ROOT / script_name).read_text(encoding="utf-8")

            self.assertIn("CUDA 12.8", script)
            self.assertIn("torch.cuda.is_available()", script)
            self.assertIn("torch.cuda.synchronize()", script)
            self.assertIn("--force-reinstall", script)
            self.assertNotIn("https://download.pytorch.org/whl/cpu", script)
            self.assertNotIn("https://download.pytorch.org/whl/cu118", script)
            self.assertNotIn("intel_extension_for_pytorch", script)

    def test_fresh_installers_report_missing_torch_without_a_traceback(self):
        for script_name in ("install.ps1", "install.sh"):
            script = (REPO_ROOT / script_name).read_text(encoding="utf-8")

            self.assertIn("except metadata.PackageNotFoundError as exc:", script)
            self.assertIn("Missing pinned PyTorch runtime package", script)
            self.assertIn("raise SystemExit(2)", script)

    def test_launchers_recheck_exact_versions_cuda_tensor(self):
        for script_name in ("run.ps1", "run.sh"):
            script = (REPO_ROOT / script_name).read_text(encoding="utf-8")

            for expected in (
                '"torch": "2.7.0"' if script_name.endswith(".sh") else "'torch': '2.7.0'",
                "torch.cuda.is_available()",
                "torch.cuda.synchronize()",
                "ROCm runtime is unsupported",
            ):
                self.assertIn(expected, script)

    def test_windows_installer_stops_when_required_model_downloads_fail(self):
        script = (REPO_ROOT / "install.ps1").read_text(encoding="utf-8")

        for expected in (
            "download_sota_models.py",
            'Write-Err "统一模型集合下载或校验失败"',
            "download_transkun_v2_aug_model.py",
            'Write-Err "TransKun V2 Aug 模型下载或校验失败"',
        ):
            self.assertIn(expected, script)

        self.assertNotIn("按 Ctrl+C 可跳过", script)
        self.assertNotIn("稍后手动执行", script)

    def test_linux_launcher_checks_aria_amt_package_and_model(self):
        script = (REPO_ROOT / "run.sh").read_text(encoding="utf-8")

        self.assertIn("download_aria_amt_model.py", script)
        self.assertIn("Aria-AMT", script)

    def test_linux_launcher_checks_bytedance_pedal_package_and_model(self):
        script = (REPO_ROOT / "run.sh").read_text(encoding="utf-8")

        self.assertIn("ByteDancePianoTranscriber", script)
        self.assertIn("download_bytedance_piano_model.py", script)
        self.assertIn("ByteDance Piano", script)

    def test_linux_launcher_checks_muscriptor_and_real_playback_assets(self):
        script = (REPO_ROOT / "run.sh").read_text(encoding="utf-8")

        for expected in (
            "MuscriptorTranscriber._runtime_unavailable_reason()",
            'for model_size in ("small", "medium", "large")',
            "validate_hashes=False",
            "download_muscriptor_soundfont",
            "get_fluidsynth_executable",
        ):
            self.assertIn(expected, script)

    def test_linux_installer_downloads_aria_amt_model_and_requires_python_311(self):
        script = (REPO_ROOT / "install.sh").read_text(encoding="utf-8")

        self.assertIn("download_aria_amt_model.py", script)
        self.assertIn("python3.11", script)
        self.assertIn("Aria-AMT", script)
        self.assertIn("music-to-midi-requirements-without-aria-amt.XXXXXX", script)
        self.assertIn("-m src.utils.install_inference --only aria-amt --repair", script)
        self.assertIn("AriaAmtTranscriber.get_unavailable_reason()", script)
        self.assertIn("--force-reinstall", script)

    def test_linux_installer_enforces_exact_python_and_unique_temp_requirements(self):
        script = (REPO_ROOT / "install.sh").read_text(encoding="utf-8")

        for expected in (
            "Python 3.11-3.12",
            'struct.calcsize("P") * 8 != 64',
            '"$PYTHON_BIN" -m venv --clear "$VENV_DIR"',
            "mktemp",
            "music-to-midi-requirements-without-aria-amt.XXXXXX",
            "trap cleanup_requirements_file EXIT",
            'error "当前安装器只支持使用 apt/dpkg',
        ):
            self.assertIn(expected, script)
        self.assertNotIn('TMP_REQ="${TMPDIR:-/tmp}/requirements-without-aria-amt.txt"', script)

    def test_linux_installer_preserves_unmanaged_user_fontconfig(self):
        script = (REPO_ROOT / "install.sh").read_text(encoding="utf-8")

        self.assertIn('FONTCONFIG_FILE="${HOME}/.config/fontconfig/fonts.conf"', script)
        self.assertIn('if [ -e "$FONTCONFIG_FILE" ] && ! grep -q', script)
        self.assertIn("保留不覆盖", script)
        self.assertIn("Music to MIDI managed font fallback", script)

    def test_linux_installer_downloads_bytedance_pedal_model(self):
        script = (REPO_ROOT / "install.sh").read_text(encoding="utf-8")

        self.assertIn("download_bytedance_piano_model.py", script)
        self.assertIn("ByteDance Piano", script)

    def test_linux_installer_reports_dependency_import_failures_under_set_e(self):
        script = (REPO_ROOT / "install.sh").read_text(encoding="utf-8")

        self.assertIn('if dep_output=$("$PYTHON" -c', script)
        self.assertIn('error "  $name import failed (full error shown above)"', script)
        self.assertNotIn("DEPS_OK", script)
        self.assertIn('error "  ffmpeg 未找到；音频转换所需运行时不完整"', script)

    def test_linux_installer_stops_when_required_model_downloads_fail(self):
        script = (REPO_ROOT / "install.sh").read_text(encoding="utf-8")

        for expected in (
            'if ! "$PYTHON" "${REPO_DIR}/download_sota_models.py"; then',
            'error "统一模型集合下载或校验失败"',
            'if ! "$PYTHON" "${REPO_DIR}/download_transkun_v2_aug_model.py"; then',
            'error "TransKun V2 Aug model download or verification failed"',
        ):
            self.assertIn(expected, script)

        self.assertNotIn("Press Ctrl+C to skip", script)
        self.assertNotIn("可稍后手动运行", script)

    def test_project_requires_python_matches_aria_amt_requirement(self):
        pyproject = (REPO_ROOT / "pyproject.toml").read_text(encoding="utf-8")

        self.assertIn('requires-python = ">=3.11,<3.13"', pyproject)

    def test_project_metadata_does_not_advertise_a_dependencyless_cli_or_os_independence(self):
        pyproject = (REPO_ROOT / "pyproject.toml").read_text(encoding="utf-8")
        package_init = (REPO_ROOT / "src" / "__init__.py").read_text(encoding="utf-8")

        self.assertIn('version = "1.12.0"', pyproject)
        self.assertIn('__version__ = "1.12.0"', package_init)
        self.assertNotIn("Operating System :: OS Independent", pyproject)
        self.assertIn("Operating System :: Microsoft :: Windows", pyproject)
        self.assertIn("Operating System :: POSIX :: Linux", pyproject)
        self.assertNotIn("[project.scripts]", pyproject)
        self.assertNotIn('music-to-midi = "src.main:main"', pyproject)

    def test_requirements_pin_numpy(self):
        requirements = (REPO_ROOT / "requirements.txt").read_text(encoding="utf-8")

        self.assertIn("numpy>=1.26.0,<2", requirements)
        self.assertNotIn(
            "audio-separator",
            "\n".join(
                line for line in requirements.splitlines() if not line.lstrip().startswith("#")
            ),
        )

    def test_requirements_avoid_aria_amt_torchaudio_resolver_conflict(self):
        requirements = (REPO_ROOT / "requirements.txt").read_text(encoding="utf-8")
        active_requirements = "\n".join(
            line for line in requirements.splitlines() if not line.lstrip().startswith("#")
        )

        self.assertNotIn("aria-amt @", active_requirements)
        self.assertIn(
            "ariautils @ https://github.com/EleutherAI/aria-utils/archive/"
            "7c815755c6889a784b6a1b3343e9e8daa3e7d128.zip",
            active_requirements,
        )
        self.assertIn("safetensors>=0.4.0,<1", active_requirements)
        self.assertIn("orjson>=3.9.0,<4", active_requirements)

    def test_requirements_include_bytedance_pedal_transitive_runtime_dependency(self):
        requirements = (REPO_ROOT / "requirements.txt").read_text(encoding="utf-8")

        self.assertIn("piano-transcription-inference==0.0.6", requirements)
        self.assertIn("transkun==2.0.1", requirements)
        self.assertIn("ncls==0.0.68", requirements)
        self.assertIn("setuptools==80.10.2", requirements)
        self.assertIn("hf_xet==1.5.2", requirements)
        self.assertIn("torchlibrosa>=0.1.0,<0.2", requirements)
        self.assertIn("matplotlib", requirements)
        self.assertIn("beat-this==1.1.0", requirements)
        self.assertIn("download_beat_this_model.py", requirements)

    def test_launchers_require_exact_default_transkun_identity(self):
        for script_name in ("run.ps1", "run.sh"):
            script = (REPO_ROOT / script_name).read_text(encoding="utf-8")

            self.assertIn("validate_default_transkun_runtime", script)
            self.assertIn("TransKun default runtime:", script)
            self.assertIn("transkun==2.0.1", script)

    def test_installers_repair_and_revalidate_default_transkun_without_masking_failure(self):
        for script_name in ("install.ps1", "install.sh"):
            script = (REPO_ROOT / script_name).read_text(encoding="utf-8")

            self.assertIn("validate_default_transkun_runtime", script)
            self.assertIn("transkun==2.0.1", script)
            self.assertIn("--force-reinstall", script)

    def test_linux_installer_validates_official_muscriptor_after_installation(self):
        script = (REPO_ROOT / "install.sh").read_text(encoding="utf-8")

        install_command = '"$PYTHON" -m src.utils.install_inference'
        identity_check = '"$PYTHON" -m src.utils.source_runtime'
        for command in (install_command, identity_check):
            self.assertIn(command, script)
        self.assertLess(script.index(install_command), script.index(identity_check))
        self.assertIn("-m src.utils.install_inference", script)
        self.assertIn("MuscriptorTranscriber._runtime_unavailable_reason()", script)
        self.assertNotIn("patch_muscriptor_runtime.py", script)

    def test_source_launchers_gate_project_venv_and_use_exact_interpreter(self):
        windows = (REPO_ROOT / "run.ps1").read_text(encoding="utf-8")
        linux = (REPO_ROOT / "run.sh").read_text(encoding="utf-8")
        main_source = (REPO_ROOT / "src" / "main.py").read_text(encoding="utf-8")

        self.assertIn('& "$VENV_PYTHON" -m src.utils.source_runtime', windows)
        self.assertIn("CmdletBinding(PositionalBinding = $false)", windows)
        self.assertIn("ValueFromRemainingArguments = $true", windows)
        self.assertIn("[string[]]$AppArgs = @()", windows)
        self.assertIn('& "$VENV_PYTHON" -m src.main @AppArgs', windows)
        self.assertNotIn('& "$VENV_PYTHON" -m src.main @args', windows)
        self.assertIn('"$VENV_PYTHON" -m src.utils.source_runtime', linux)
        self.assertIn('exec "$VENV_PYTHON" -m src.main "$@"', linux)
        self.assertNotIn("exec python -m src.main", linux)
        self.assertLess(
            main_source.index("require_source_runtime_identity()"),
            main_source.index("from src import __version__"),
        )

    def test_installers_verify_compatible_wheels_and_source_identity(self):
        for script_name in ("install.ps1", "install.sh"):
            script = (REPO_ROOT / script_name).read_text(encoding="utf-8")

            self.assertIn("-m src.utils.install_inference", script)
            self.assertIn("src.utils.source_runtime", script)

    def test_linux_installer_rejects_unsupported_rocm_full_stack_explicitly(self):
        script = (REPO_ROOT / "install.sh").read_text(encoding="utf-8")

        self.assertIn("检测到 AMD/ROCm", script)
        self.assertIn("检测到 AMD/ROCm，安装已停止", script)
        self.assertIn("尚未支持 ROCm", script)
        self.assertNotIn("download.pytorch.org/whl/rocm5.7", script)
        self.assertNotIn("download.pytorch.org/whl/rocm6.3", script)

    def test_linux_installer_keeps_version_controlled_launcher_as_single_source(self):
        script = (REPO_ROOT / "install.sh").read_text(encoding="utf-8")

        self.assertIn("验证版本控制的启动脚本", script)
        self.assertNotIn("LAUNCH_EOF", script)
        self.assertNotIn('cat > "${REPO_DIR}/run.sh"', script)

    def test_batch_entry_points_expose_powershell_failures_and_forward_arguments(self):
        for script_name, target in (("run.bat", "run.ps1"), ("install.bat", "install.ps1")):
            script = (REPO_ROOT / script_name).read_text(encoding="utf-8")

            self.assertIn("-NoProfile", script)
            self.assertIn(f'-File "%~dp0{target}" %*', script)
            self.assertIn("exit /b", script)
            self.assertNotIn("SilentlyContinue", script)


if __name__ == "__main__":
    unittest.main()
