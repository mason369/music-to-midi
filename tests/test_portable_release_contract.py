import unittest
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]


class PortableReleaseContractTests(unittest.TestCase):
    def test_pyinstaller_spec_imports_project_in_isolated_interpreter(self):
        spec_path = REPO_ROOT / "MusicToMidi.spec"
        script = (
            "import pathlib, sys, types\n"
            "for name in ('PyInstaller', 'PyInstaller.utils', 'PyInstaller.utils.hooks'):\n"
            "    sys.modules[name] = types.ModuleType(name)\n"
            "sys.modules['PyInstaller.utils.hooks'].copy_metadata = lambda *args, **kwargs: []\n"
            "path = pathlib.Path(sys.argv[1]).resolve()\n"
            "source = path.read_text(encoding='utf-8')\n"
            "prefix = source.split('if not tsumugi_source_dir:', 1)[0]\n"
            "namespace = {'SPEC': str(path)}\n"
            "exec(compile(prefix, str(path), 'exec'), namespace)\n"
            "assert namespace['ROOT_DIR'] in sys.path\n"
        )
        result = subprocess.run(
            [sys.executable, "-I", "-c", script, str(spec_path)],
            cwd=REPO_ROOT.parent,
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_pyinstaller_spec_removes_only_conflicting_pyqt_vc_runtime_copies(self):
        spec = (REPO_ROOT / "MusicToMidi.spec").read_text(encoding="utf-8")

        self.assertIn("_remove_conflicting_pyqt_vc_runtime_binaries", spec)
        self.assertIn("_require_root_vc_runtime_binaries", spec)
        self.assertIn('"pyqt6/qt6/bin/msvcp140.dll"', spec)
        self.assertIn('"pyqt6/qt6/bin/vcruntime140.dll"', spec)
        self.assertIn('"pyqt6/qt6/bin/vcruntime140_1.dll"', spec)
        self.assertNotIn('"pyqt6/qt6/bin/msvcp140_1.dll"', spec)
        self.assertNotIn('"pyqt6/qt6/bin/msvcp140_2.dll"', spec)

    def test_portable_build_preloads_coherent_vc_runtime_in_pyinstaller_children(self):
        script = (REPO_ROOT / "build_portable.ps1").read_text(encoding="utf-8")
        bootstrap = REPO_ROOT / "tools" / "pyinstaller_bootstrap" / "sitecustomize.py"

        self.assertTrue(bootstrap.is_file())
        bootstrap_source = bootstrap.read_text(encoding="utf-8")
        self.assertIn("MUSIC_TO_MIDI_BUILD_VC_RUNTIME_DIR", bootstrap_source)
        self.assertIn("ctypes.WinDLL", bootstrap_source)
        self.assertIn("os._exit(86)", bootstrap_source)
        self.assertIn("tools\\pyinstaller_bootstrap", script)
        self.assertIn("MUSIC_TO_MIDI_BUILD_VC_RUNTIME_DIR", script)
        self.assertIn("$env:PYTHONPATH", script)

    def test_torch_openmp_repair_helper_exists(self):
        helper = REPO_ROOT / "tools" / "repair_torch_openmp.py"

        self.assertTrue(helper.exists(), "Expected reusable Torch OpenMP repair helper to exist")
        source = helper.read_text(encoding="utf-8")
        self.assertIn("libomp140.x86_64.dll", source)
        self.assertIn("def main(", source)

    def test_release_workflow_invokes_torch_openmp_repair_helper(self):
        workflow = (REPO_ROOT / ".github" / "workflows" / "release.yml").read_text(encoding="utf-8")

        self.assertIn("repair_torch_openmp.py", workflow)

    def test_release_workflow_runs_official_midi_route_contract(self):
        workflow = (REPO_ROOT / ".github" / "workflows" / "release.yml").read_text(encoding="utf-8")

        self.assertIn("tests/test_official_midi_routes.py", workflow)

    def test_build_portable_invokes_torch_openmp_repair_helper(self):
        script = (REPO_ROOT / "build_portable.ps1").read_text(encoding="utf-8")

        self.assertIn("repair_torch_openmp.py", script)

    def test_pyinstaller_spec_excludes_test_only_submodule_trees(self):
        spec = (REPO_ROOT / "MusicToMidi.spec").read_text(encoding="utf-8")

        self.assertIn("_exclude_submodule_prefixes", spec)
        self.assertIn("'torch.testing'", spec)
        self.assertIn("'matplotlib.tests'", spec)

    def test_pyinstaller_spec_bundles_aria_amt_package_config(self):
        spec = (REPO_ROOT / "MusicToMidi.spec").read_text(encoding="utf-8")

        self.assertIn("_collect_aria_amt_config_datas", spec)
        self.assertIn('"config"', spec)
        self.assertIn("aria_amt_config_datas", spec)
        self.assertIn("copy_metadata('aria-amt')", spec)

    def test_pyinstaller_spec_bundles_pinned_piano_backend_metadata(self):
        spec = (REPO_ROOT / "MusicToMidi.spec").read_text(encoding="utf-8")

        self.assertIn("copy_metadata('piano-transcription-inference')", spec)
        self.assertIn("copy_metadata('transkun')", spec)

    def test_pyinstaller_spec_bundles_bytedance_pedal_backend(self):
        spec = (REPO_ROOT / "MusicToMidi.spec").read_text(encoding="utf-8")

        self.assertIn("MUSIC_TO_MIDI_BUNDLE_BYTEDANCE_PIANO_DIR", spec)
        self.assertIn("models/bytedance_piano", spec)
        self.assertIn("collect_all('piano_transcription_inference')", spec)
        self.assertIn("collect_all('torchlibrosa')", spec)

    def test_pyinstaller_spec_bundles_the_only_beat_this_runtime_and_checkpoint(self):
        spec = (REPO_ROOT / "MusicToMidi.spec").read_text(encoding="utf-8")

        self.assertIn("MUSIC_TO_MIDI_BUNDLE_BEAT_THIS_DIR", spec)
        self.assertIn("models/beat_this", spec)
        self.assertIn("copy_metadata('beat-this')", spec)
        self.assertIn("collect_all('beat_this')", spec)

    def test_pyinstaller_spec_bundles_bytedance_pedal_matplotlib_dependency(self):
        spec = (REPO_ROOT / "MusicToMidi.spec").read_text(encoding="utf-8")
        excludes_section = spec.split("excludes=[", 1)[1].split("],", 1)[0]

        self.assertIn(
            "matplotlib_datas, matplotlib_binaries, matplotlib_hiddenimports = collect_all(",
            spec,
        )
        self.assertIn("_exclude_submodule_prefixes('matplotlib.tests')", spec)
        self.assertIn("matplotlib_hiddenimports", spec)
        self.assertNotIn("'matplotlib'", excludes_section)

    def test_pyinstaller_spec_does_not_exclude_pillow(self):
        spec = (REPO_ROOT / "MusicToMidi.spec").read_text(encoding="utf-8")
        excludes_section = spec.split("excludes=[", 1)[1].split("],", 1)[0]

        self.assertNotIn("'PIL'", excludes_section)

    def test_pyinstaller_spec_bundles_complete_muscriptor_runtime(self):
        spec = (REPO_ROOT / "MusicToMidi.spec").read_text(encoding="utf-8")

        for expected in (
            "MUSIC_TO_MIDI_BUNDLE_MUSCRIPTOR_SMALL_DIR",
            "MUSIC_TO_MIDI_BUNDLE_MUSCRIPTOR_MEDIUM_DIR",
            "MUSIC_TO_MIDI_BUNDLE_MUSCRIPTOR_LARGE_DIR",
            "MUSIC_TO_MIDI_BUNDLE_MUSCRIPTOR_DIR",
            "MUSIC_TO_MIDI_BUNDLE_MUSCRIPTOR_ASSETS_DIR",
            "MUSIC_TO_MIDI_BUNDLE_FLUIDSYNTH_DIR",
            "models/muscriptor_small",
            "models/muscriptor_medium",
            "models/muscriptor_large",
            "models/muscriptor_assets",
            "resources/fluidsynth",
            "copy_metadata('muscriptor')",
            "collect_all('muscriptor')",
        ):
            self.assertIn(expected, spec)

    def test_pyinstaller_spec_includes_conditional_source_runtime_gate(self):
        spec = (REPO_ROOT / "MusicToMidi.spec").read_text(encoding="utf-8")

        self.assertIn("'src.utils.source_runtime'", spec)

    def test_pyinstaller_spec_bundles_xpu_web_inference_worker(self):
        spec = (REPO_ROOT / "MusicToMidi.spec").read_text(encoding="utf-8")

        self.assertIn("'src.web_api.inference_process'", spec)

    def test_release_notes_describe_gpu_compatibility_without_overpromising_specific_generations(
        self,
    ):
        workflow = (REPO_ROOT / "docs" / "releases" / "v1.8.0.md").read_text(encoding="utf-8")

        self.assertIn("与内置 PyTorch/CUDA 兼容的 NVIDIA 显卡", workflow)
        self.assertIn("当前显卡与内置 PyTorch/CUDA 不兼容", workflow)
        self.assertNotIn("GTX 750 Ti 及以上", workflow)

    def test_release_workflow_checks_version_tag_parity_before_mutating_release(self):
        workflow = (REPO_ROOT / ".github" / "workflows" / "release.yml").read_text(encoding="utf-8")

        self.assertIn("Release tag, project version and runtime version must agree", workflow)
        self.assertIn("Path('pyproject.toml')", workflow)
        self.assertIn("Path('src/__init__.py')", workflow)
        self.assertIn("Release tag must point to this exact workflow commit", workflow)
        self.assertLess(
            workflow.index("校验版本、标签与源码提交"),
            workflow.index("uses: ./.github/workflows/release-publish.yml"),
        )
        self.assertIn("needs: [preflight, source, build, containers, space]", workflow)

    def test_portable_usage_and_asset_log_cover_all_six_modes_and_backends(self):
        workflow = (REPO_ROOT / ".github" / "workflows" / "release.yml").read_text(encoding="utf-8")

        for mode in (
            "SMART",
            "DETTATO",
            "PIANO_TRANSKUN",
            "PIANO_TRANSKUN_V2_AUG",
            "PIANO_ARIA_AMT",
            "PIANO_BYTEDANCE_PEDAL",
        ):
            self.assertGreaterEqual(workflow.count(mode), 2)
        self.assertIn(
            "MuScriptor Small/Medium/Large (three checkpoints + configs + SoundFont + FluidSynth)",
            workflow,
        )
        self.assertIn("TransKun 2.0.1 默认 V2", workflow)

    def test_release_uploads_are_bounded_and_fail_without_retries(self):
        workflow = (REPO_ROOT / ".github" / "workflows" / "release-publish.yml").read_text(
            encoding="utf-8"
        )
        publisher = (REPO_ROOT / "tools" / "release_assets.py").read_text(encoding="utf-8")
        self.assertIn("tools/release_assets.py publish", workflow)
        self.assertIn("timeout=1800", publisher)
        self.assertNotIn("upload_asset_with_retry", workflow)
        self.assertNotIn("--clobber", publisher)

    def test_release_workflow_cleans_build_cache_before_compressing_large_bundles(self):
        workflow = (REPO_ROOT / ".github" / "workflows" / "release.yml").read_text(encoding="utf-8")

        self.assertIn("rm -rf build", workflow)
        self.assertIn('"$HOME/.cache/music_ai_models"', workflow)
        self.assertIn('tar -czf - -C dist "${LINUX_ROLE_NAMES[@]}"', workflow)
        self.assertIn(
            '| split -b 1900M - "${LINUX_SHARED_NAME}-Portable.tar.gz.part"',
            workflow,
        )
        self.assertIn(
            'tar -czf "${LINUX_FRONTEND_NAME}-Portable.tar.gz"',
            workflow,
        )
        self.assertNotIn("Linux 当前只发布桌面 App", workflow)

    def test_release_workflow_tests_real_archives_and_incremental_upgrade(self):
        workflow = (REPO_ROOT / ".github" / "workflows" / "release.yml").read_text(encoding="utf-8")

        self.assertIn("-mx=5", workflow)
        self.assertIn("7z a -twim -snh -mx=5 -mmt=on -v1900m", workflow)
        self.assertIn("python -m tools.build_portable_update", workflow)
        self.assertIn("MusicToMidi-${{ matrix.platform }}-GPU-Update-*", workflow)
        self.assertLess(workflow.index("tools.build_portable_update"), workflow.index("7z a -twim"))
        self.assertIn("-mmt=on", workflow)
        self.assertIn("-twim", workflow)
        self.assertIn("-snh", workflow)
        self.assertIn("-v1900m", workflow)
        self.assertIn("7z t", workflow)
        self.assertIn('"${WINDOWS_SHARED_NAME}-Portable.wim.001"', workflow)
        self.assertIn("HARDLINK_PROBE_REL", workflow)
        self.assertIn("os.path.samefile", workflow)
        self.assertEqual(
            workflow.count(
                'HARDLINK_PROBE_REL="_internal/models/beat_this/final0.ckpt"'
            ),
            3,
        )
        self.assertNotIn("download_checks.json", workflow)
        self.assertIn('"${WINDOWS_FRONTEND_NAME}-Portable.zip"', workflow)
        self.assertNotIn('for WINDOWS_NAME in "${WINDOWS_NAMES[@]}"', workflow)

    def test_release_workflow_uses_python_311_for_portable_builds(self):
        workflow = (REPO_ROOT / ".github" / "workflows" / "release.yml").read_text(encoding="utf-8")

        self.assertIn("python-version: '3.11'", workflow)
        self.assertNotIn("cache: 'pip'", workflow)

    def test_release_workflow_builds_portable_backend_and_frontend_on_windows(self):
        workflow = (REPO_ROOT / ".github" / "workflows" / "release.yml").read_text(encoding="utf-8")
        web_build = (REPO_ROOT / "build_web_executables.ps1").read_text(encoding="utf-8")

        self.assertIn(
            "$pythonExe = Join-Path $env:pythonLocation 'python.exe'",
            workflow,
        )
        self.assertIn("& .\\build_web_executables.ps1 -PythonExe $pythonExe", workflow)
        self.assertIn('Join-Path $Root "build_portable.ps1"', web_build)
        self.assertIn('Join-Path $ResolvedDistRoot "MusicToMidi-WebFrontend"', web_build)
        self.assertIn("Join-Path $ResolvedDistRoot $AppName", web_build)
        self.assertIn("Join-Path $ResolvedDistRoot $BackendName", web_build)

    def test_release_separates_package_stack_checks_from_real_gpu_device_acceptance(self):
        workflow = (REPO_ROOT / ".github" / "workflows" / "release.yml").read_text(encoding="utf-8")
        build_script = (REPO_ROOT / "build_portable.ps1").read_text(encoding="utf-8")
        main_source = (REPO_ROOT / "src" / "main.py").read_text(encoding="utf-8")
        package_self_test = main_source.split("def _run_gui_package_self_test", 1)[1].split(
            "def _run_gui_runtime_self_test", 1
        )[0]

        self.assertIn("--self-test-gui-package", build_script)
        self.assertNotIn("--self-test-gui-runtime", build_script)
        self.assertIn("device execution is a separate hardware gate", build_script)
        self.assertIn("MUSIC_TO_MIDI_ACCELERATOR=cuda", workflow)
        self.assertIn('"$SMOKE_EXE" --self-test-gui-package', workflow)
        self.assertIn("PACKAGE_TEST_TIMEOUT_SECONDS=120", workflow)
        self.assertIn("--self-test-gui-runtime", main_source)
        self.assertNotIn("get_accelerator_type", package_self_test)
        self.assertNotIn("get_device", package_self_test)
        self.assertNotIn('os.environ.get("CI"', package_self_test)

    def test_release_workflow_stages_linux_bundle_assets_before_pyinstaller(self):
        workflow = (REPO_ROOT / ".github" / "workflows" / "release.yml").read_text(encoding="utf-8")

        self.assertIn("build/portable_assets", workflow)
        self.assertIn("MUSIC_TO_MIDI_BUNDLE_FFMPEG_DIR", workflow)
        self.assertIn("download_aria_amt_model.py", workflow)
        self.assertIn("download_bytedance_piano_model.py", workflow)
        self.assertIn("MUSIC_TO_MIDI_BUNDLE_BYTEDANCE_PIANO_DIR", workflow)
        self.assertIn("MUSIC_TO_MIDI_BUNDLE_BEAT_THIS_DIR", workflow)
        self.assertIn("MUSIC_TO_MIDI_BUNDLE_MUSCRIPTOR_SMALL_DIR", workflow)
        self.assertIn("MUSIC_TO_MIDI_BUNDLE_MUSCRIPTOR_MEDIUM_DIR", workflow)
        self.assertIn("MUSIC_TO_MIDI_BUNDLE_MUSCRIPTOR_LARGE_DIR", workflow)
        self.assertIn("MUSIC_TO_MIDI_BUNDLE_MUSCRIPTOR_DIR", workflow)
        self.assertIn("MUSIC_TO_MIDI_BUNDLE_MUSCRIPTOR_ASSETS_DIR", workflow)
        self.assertIn("MUSIC_TO_MIDI_BUNDLE_FLUIDSYNTH_DIR", workflow)
        self.assertIn("gated MuScriptor Small/Medium/Large", workflow)
        self.assertIn(".music-to-midi/models/beat_this/final0.ckpt", workflow)

    def test_release_workflow_downloads_and_packages_gated_muscriptor_assets(self):
        workflow = (REPO_ROOT / ".github" / "workflows" / "release.yml").read_text(encoding="utf-8")

        self.assertIn("HF_TOKEN: ${{ secrets.HF_TOKEN }}", workflow)
        self.assertIn("python download_sota_models.py", workflow)
        self.assertIn("python download_fluidsynth_runtime.py", workflow)
        self.assertIn('for model_size in ("small", "medium", "large")', workflow)
        self.assertIn("validate_hashes=True", workflow)
        self.assertIn("Packaged MuScriptor Small/Medium/Large assets verified", workflow)
        self.assertIn("download_muscriptor_soundfont", workflow)
        linux_staging = workflow.split("BUILD_ASSET_ROOT=\"$BUILD_ASSET_ROOT\" python - <<'PY'", 1)[
            1
        ].split("\n          PY", 1)[0]
        self.assertIn("MUSCRIPTOR_SF2_FILENAME", linux_staging)
        self.assertIn("assets_dir / MUSCRIPTOR_SF2_FILENAME", linux_staging)
        self.assertNotIn("assets_dir / soundfont.name", linux_staging)
        self.assertIn("command -v fluidsynth", workflow)
        linux_system_packages = workflow.split("sudo apt-get install -y \\", 1)[1].split("\n\n", 1)[
            0
        ]
        self.assertIn("fluidsynth \\", linux_system_packages)
        self.assertIn("pip install pyinstaller pytest pytest-timeout", workflow)
        self.assertIn("pytest -vv --timeout=60 --timeout-method=thread", workflow)

    def test_build_portable_collects_and_validates_muscriptor_assets(self):
        script = (REPO_ROOT / "build_portable.ps1").read_text(encoding="utf-8")

        for expected in (
            "MUSIC_TO_MIDI_BUNDLE_MUSCRIPTOR_SMALL_DIR",
            "MUSIC_TO_MIDI_BUNDLE_MUSCRIPTOR_MEDIUM_DIR",
            "MUSIC_TO_MIDI_BUNDLE_MUSCRIPTOR_LARGE_DIR",
            "MUSIC_TO_MIDI_BUNDLE_MUSCRIPTOR_DIR",
            "MUSIC_TO_MIDI_BUNDLE_MUSCRIPTOR_ASSETS_DIR",
            "MUSIC_TO_MIDI_BUNDLE_FLUIDSYNTH_DIR",
            "Copy-RequiredFileAsset",
            "'filename': MUSCRIPTOR_SF2_FILENAME",
            "-DestinationName $MuscriptorSoundFontName",
            "MuScriptor Small/Medium/Large portable assets verified",
            "Packaged MuScriptor Small/Medium/Large assets verified",
            "download_sota_models.py after accepting all three Hugging Face model terms",
        ):
            self.assertIn(expected, script)
        self.assertNotIn(
            "download_muscriptor_soundfont(printer=lambda _message: None).parent", script
        )
        self.assertNotIn("Copy-Tree -Source $MuscriptorAssetsSource", script)

    def test_release_workflow_smoke_tests_built_binary(self):
        workflow = (REPO_ROOT / ".github" / "workflows" / "release.yml").read_text(encoding="utf-8")

        self.assertIn("--self-test-no-load", workflow)
        for role in ("${{ matrix.platform }}-${{ matrix.variant }}-App",
                     "${{ matrix.platform }}-${{ matrix.variant }}-WebBackend",
                     "${{ matrix.platform }}-WebFrontend"):
            self.assertIn(f'Resolve-Path -LiteralPath ".\\dist\\MusicToMidi-{role}"', workflow)
        self.assertLess(workflow.index("Move-Item -LiteralPath 'dist/MusicToMidi-WebBackend'"),
                        workflow.index("$backendProcess = Start-Process"))
        self.assertIn("$serviceProcess.Kill($true)", workflow)
        self.assertIn("$listener.WaitForExit(10000)", workflow)
        self.assertIn("foreach ($runtimeRoot in $runtimeRoots)", workflow)
        self.assertNotIn(
            "Copy-Item -LiteralPath '.\\dist\\MusicToMidi-App' -Destination",
            workflow,
        )
        self.assertIn('APP_SMOKE_DIR="$(pwd)/dist/MusicToMidi-App"', workflow)
        self.assertIn(
            'BACKEND_SMOKE_DIR="$(pwd)/dist/MusicToMidi-WebBackend"',
            workflow,
        )
        self.assertIn(
            'FRONTEND_SMOKE_DIR="$(pwd)/dist/MusicToMidi-WebFrontend"',
            workflow,
        )
        self.assertIn('SMOKE_EXE="$APP_SMOKE_DIR/MusicToMidi"', workflow)
        self.assertIn('BACKEND_EXE="$BACKEND_SMOKE_DIR/MusicToMidiBackend"', workflow)
        self.assertIn('FRONTEND_EXE="$FRONTEND_SMOKE_DIR/MusicToMidiFrontend"', workflow)
        self.assertIn("QT_QPA_PLATFORM=offscreen", workflow)
        self.assertNotIn('cp -a ./dist/MusicToMidi/. "$SMOKE_DIR/"', workflow)
        self.assertIn('rm -rf "${RUNTIME_ROOTS[@]}" "$WEB_JOB_DIR"', workflow)
        self.assertIn(
            "Packaged Linux App, WebBackend, and WebFrontend smoke passed",
            workflow,
        )
        self.assertIn('"http://127.0.0.1:18765/api/v1/health"', workflow)
        self.assertIn('"http://127.0.0.1:15173/runtime-config.json"', workflow)

    def test_release_workflow_self_test_has_timeout_and_log_diagnostics(self):
        workflow = (REPO_ROOT / ".github" / "workflows" / "release.yml").read_text(encoding="utf-8")

        self.assertIn("$SelfTestTimeoutSeconds = 900", workflow)
        self.assertIn("$proc.WaitForExit($SelfTestTimeoutSeconds * 1000)", workflow)
        self.assertIn("$proc.Kill($true)", workflow)
        self.assertIn("Portable self-test timed out after ${SelfTestTimeoutSeconds}s", workflow)
        self.assertIn("SELF_TEST_TIMEOUT_SECONDS=900", workflow)
        self.assertIn("timeout-minutes: 20", workflow)
        self.assertIn(
            'timeout --signal=TERM --kill-after=30s "${SELF_TEST_TIMEOUT_SECONDS}s"', workflow
        )
        self.assertIn('"$SMOKE_EXE" --self-test-no-load', workflow)
        self.assertIn('2>&1 | tee "$SELF_TEST_OUTPUT"', workflow)
        self.assertIn("SELF_TEST_EXIT=${PIPESTATUS[0]}", workflow)
        self.assertIn('[ "$SELF_TEST_EXIT" -eq 137 ]', workflow)
        self.assertIn("dump_linux_portable_logs", workflow)
        self.assertIn(
            "Portable self-test did not write the success marker to runtime logs", workflow
        )
    def test_release_workflow_smokes_windows_roles_without_copying_large_trees(self):
        workflow = (REPO_ROOT / ".github" / "workflows" / "release.yml").read_text(encoding="utf-8")

        self.assertIn("$runtimeRoots = @(", workflow)
        self.assertNotIn("MusicToMidi-smoke", workflow)
        self.assertNotIn("Copy-Item -LiteralPath '.\\dist\\MusicToMidi-App'", workflow)
        self.assertNotIn("Copy-Item -LiteralPath '.\\dist\\MusicToMidi-WebBackend'", workflow)
        self.assertIn("Move-Item -LiteralPath 'dist/MusicToMidi-App'", workflow)
        self.assertIn("Move-Item -LiteralPath 'dist/MusicToMidi-WebBackend'", workflow)
        self.assertIn("Move-Item -LiteralPath 'dist/MusicToMidi-WebFrontend'", workflow)

    def test_release_workflow_windows_smoke_test_checks_runtime_log(self):
        workflow = (REPO_ROOT / ".github" / "workflows" / "release.yml").read_text(encoding="utf-8")

        self.assertIn("$selfTestExe = Join-Path $appSmokeDir 'MusicToMidi.exe'", workflow)
        self.assertIn("Start-Process -FilePath $selfTestExe", workflow)
        self.assertIn("$logs = Join-Path $appSmokeDir 'runtime\\logs'", workflow)
        self.assertIn("Get-ChildItem -LiteralPath $logs -File", workflow)
        self.assertIn("便携包自检通过", workflow)

    def test_release_workflow_matches_supported_torch_runtime(self):
        workflow = (REPO_ROOT / ".github" / "workflows" / "release.yml").read_text(encoding="utf-8")

        self.assertIn("torch==2.7.0 torchaudio==2.7.0 torchvision==0.22.0", workflow)
        self.assertIn("https://download.pytorch.org/whl/cu128", workflow)
        self.assertNotIn("https://download.pytorch.org/whl/cpu", workflow)
        self.assertNotIn("torch==2.4.0", workflow)
        self.assertNotIn("cu121", workflow)

    def test_release_workflow_builds_only_gpu_portable_variants(self):
        workflow = (REPO_ROOT / ".github" / "workflows" / "release.yml").read_text(encoding="utf-8")

        self.assertIn("variant: GPU", workflow)
        self.assertIn("platform: Windows", workflow)
        self.assertIn("platform: Linux", workflow)
        self.assertNotIn("variant: CPU", workflow)
        self.assertNotIn("MusicToMidi-Windows-CPU", workflow)
        self.assertNotIn("MusicToMidi-Linux-CPU", workflow)

    def test_release_rejects_unexpected_assets_without_mutating_public_versions(self):
        workflow = (REPO_ROOT / ".github" / "workflows" / "release.yml").read_text(encoding="utf-8")
        publisher = (REPO_ROOT / "tools" / "release_assets.py").read_text(encoding="utf-8")
        self.assertNotIn("gh release delete-asset", workflow)
        self.assertIn("Draft contains an unexpected or mismatched asset", publisher)
        self.assertIn("Refusing to overwrite an already published release", publisher)

    def test_release_workflow_updates_existing_release_notes(self):
        workflow = (REPO_ROOT / ".github" / "workflows" / "release-publish.yml").read_text(
            encoding="utf-8"
        )
        notes = (REPO_ROOT / "docs" / "releases" / "v1.8.0.md").read_text(encoding="utf-8")

        publisher = (REPO_ROOT / "tools" / "release_assets.py").read_text(encoding="utf-8")
        self.assertIn('--notes "release-source/docs/releases/${TAG}.md"', workflow)
        self.assertIn("ref: ${{ steps.source.outputs.revision }}", workflow)
        self.assertIn('"--notes-file"', publisher)
        self.assertIn("str(notes)", publisher)
        self.assertIn('"--draft=false"', publisher)
        self.assertIn("Refusing to overwrite an already published release", publisher)
        self.assertIn("## 音乐转 MIDI v1.8.0", notes)
        self.assertIn("## Music to MIDI v1.8.0", notes)
        self.assertIn("不能匿名全自动下载", notes)
        self.assertIn("anonymous fully automatic download is not available", notes)
        self.assertLess(
            publisher.index("Remote release asset digest/size/state verification failed"),
            publisher.index('"--draft=false"'),
        )

    def test_release_notes_describe_split_archives_generically(self):
        workflow = (REPO_ROOT / ".github" / "workflows" / "release.yml").read_text(encoding="utf-8")
        notes = (REPO_ROOT / "docs" / "releases" / "v1.8.0.md").read_text(encoding="utf-8")
        for expected in (
            "全部声部的 MIDI ZIP",
            "ChordMini BTC",
            "Space / Colab",
            "WinRAR 不支持 WIM",
            "WinRAR does not support WIM",
            "打开 `.wim.001`，解压至 NTFS",
            "七种既有处理模式",
        ):
            self.assertIn(expected, notes)
        for filename in (
            "MusicToMidi-Windows-GPU-Portable.wim.*",
            "MusicToMidi-Windows-WebFrontend-Portable.zip",
            "MusicToMidi-Linux-GPU-Portable.tar.gz.part*",
            "MusicToMidi-Linux-WebFrontend-Portable.tar.gz",
        ):
            self.assertIn(filename, notes)
        self.assertIn("Linux unified archive restored App, WebBackend, and WebFrontend", workflow)
        self.assertNotIn("MusicToMidi-Windows-CPU-Portable.*", workflow)
        self.assertNotIn("MusicToMidi-Linux-CPU-Portable.*", workflow)

    def test_build_portable_replaces_asset_directories_instead_of_merging_stale_files(self):
        script = (REPO_ROOT / "build_portable.ps1").read_text(encoding="utf-8")

        self.assertIn(
            "Refusing to replace $Label because source and destination are identical",
            script,
        )
        self.assertIn(
            "Remove-Item -LiteralPath $destinationPath -Recurse -Force -ErrorAction Stop",
            script,
        )

    def test_build_portable_supports_disjoint_roots_and_same_volume_hardlinks(self):
        script = (REPO_ROOT / "build_portable.ps1").read_text(encoding="utf-8")
        xpu_wrapper = (REPO_ROOT / "build_portable_xpu.ps1").read_text(encoding="utf-8")

        for expected in (
            '[string]$BuildRoot = ""',
            '[string]$DistRoot = ""',
            "Resolve-BuildOutputRoot",
            "Assert-DisjointOutputRoots",
            'Join-Path $ResolvedBuildRoot "portable_assets"',
            'Join-Path $ResolvedBuildRoot "pyinstaller-$Accelerator"',
            "$PyInstallerDistPath = $ResolvedDistRoot",
            "New-Item -ItemType HardLink",
            "[IO.Path]::GetPathRoot($sourcePath)",
            "[IO.Path]::GetPathRoot($destinationPath)",
            "-HardlinkSameVolume:$HardlinkAssetStaging",
        ):
            self.assertIn(expected, script)
        copy_tree = script.split("function Copy-Tree", 1)[1].split(
            "function Assert-XpuPortableRuntimeDlls", 1
        )[0]
        self.assertNotIn("catch", copy_tree)
        for expected in (
            '$hardlinkSource.LinkType -eq "SymbolicLink"',
            "$linkTargets = @($hardlinkSource.Target)",
            "[IO.Path]::GetFullPath($linkTarget)",
            "Symbolic-link target for ${Label} is missing",
            "-Target $hardlinkSource.FullName -ErrorAction Stop",
            "$totalBytes += $hardlinkSource.Length",
        ):
            self.assertIn(expected, copy_tree)
        self.assertIn("-HardlinkAssetStaging", xpu_wrapper)

    def test_build_portable_fails_when_clean_or_pyinstaller_fails(self):
        script = (REPO_ROOT / "build_portable.ps1").read_text(encoding="utf-8")

        self.assertIn("function Remove-PathIfExists", script)
        self.assertIn("Remove-Item -LiteralPath $Path -Recurse -Force -ErrorAction Stop", script)
        self.assertIn("$PyInstallerExitCode = $LASTEXITCODE", script)
        self.assertIn("PyInstaller build failed with exit code", script)
        self.assertNotIn(
            'Remove-Item -Recurse -Force -ErrorAction SilentlyContinue (Join-Path $Root "build")',
            script,
        )
        self.assertNotIn(
            'Remove-Item -Recurse -Force -ErrorAction SilentlyContinue (Join-Path $Root "dist")',
            script,
        )

    def test_packaging_fails_when_required_assets_or_ffmpeg_tools_are_missing(self):
        spec = (REPO_ROOT / "MusicToMidi.spec").read_text(encoding="utf-8")
        workflow = (REPO_ROOT / ".github" / "workflows" / "release.yml").read_text(encoding="utf-8")

        self.assertIn("Required portable bundle directory is missing", spec)
        self.assertIn("_require_ffmpeg_tools(ffmpeg_dir)", spec)
        self.assertIn('FFMPEG_SOURCE="$(command -v ffmpeg)" || {', workflow)
        self.assertIn('FFPROBE_SOURCE="$(command -v ffprobe)" || {', workflow)
        self.assertIn('test -s "$BUILD_ASSET_ROOT/ffmpeg/bin/ffprobe"', workflow)

    def test_release_records_exact_ffmpeg_license_build_and_hash_evidence(self):
        workflow = (REPO_ROOT / ".github" / "workflows" / "release.yml").read_text(encoding="utf-8")

        for expected in (
            "FFMPEG_BUILD_AUDIT.txt",
            "Package source:",
            "Package version:",
            "ffmpeg -version",
            "ffmpeg -buildconf",
            "ffmpeg -L",
            "sha256sum",
            "--enable-nonfree",
            "is not redistributable; refusing portable build",
        ):
            self.assertIn(expected, workflow)
        self.assertGreaterEqual(workflow.count("FFMPEG_BUILD_AUDIT.txt"), 4)

    def test_windows_ffmpeg_download_is_immutable_and_hash_verified(self):
        workflow = (REPO_ROOT / ".github" / "workflows" / "release.yml").read_text(encoding="utf-8")
        installer = (REPO_ROOT / "install.ps1").read_text(encoding="utf-8")
        release_tag = "autobuild-2026-07-31-14-10"
        asset_name = "ffmpeg-n7.1.5-12-g1fdbca85aa-win64-gpl-7.1.zip"
        sha256 = "c067a1ca58f4fc4449f4bab0890fbcd65cbb3e5f46e066cf9c768e06c0c1d4d9"

        for source in (workflow, installer):
            self.assertIn(release_tag, source)
            self.assertIn(asset_name, source)
            self.assertIn(sha256, source)
            self.assertIn("Get-FileHash", source)
        self.assertNotIn("choco install ffmpeg", workflow)
        self.assertNotIn("releases/download/latest/ffmpeg", installer)

    def test_build_portable_collects_aria_amt_bundle_assets(self):
        script = (REPO_ROOT / "build_portable.ps1").read_text(encoding="utf-8")

        self.assertIn("MUSIC_TO_MIDI_BUNDLE_ARIA_AMT_DIR", script)
        self.assertIn("MUSIC_TO_MIDI_BUNDLE_ARIA_DIR", script)
        self.assertIn("aria_amt", script)

    def test_build_portable_collects_bytedance_pedal_bundle_assets(self):
        script = (REPO_ROOT / "build_portable.ps1").read_text(encoding="utf-8")

        self.assertIn("MUSIC_TO_MIDI_BUNDLE_BYTEDANCE_PIANO_DIR", script)
        self.assertIn("bytedance_piano", script)
        self.assertIn("ByteDance Piano models", script)

    def test_build_portable_collects_and_validates_beat_this_final0(self):
        script = (REPO_ROOT / "build_portable.ps1").read_text(encoding="utf-8")

        self.assertIn("MUSIC_TO_MIDI_BUNDLE_BEAT_THIS_DIR", script)
        self.assertIn("download_beat_this_model.py", script)
        self.assertIn("Beat This final0 model", script)
        self.assertIn("Packaged Beat This final0 asset verified", script)

    def test_build_portable_collects_real_ffmpeg_binaries_into_bin_layout(self):
        script = (REPO_ROOT / "build_portable.ps1").read_text(encoding="utf-8")

        self.assertIn('Join-Path $FfmpegBundle "bin"', script)
        self.assertIn("lib\\ffmpeg\\tools\\ffmpeg\\bin", script)

    def test_build_portable_requires_cuda_enabled_torch_runtime(self):
        script = (REPO_ROOT / "build_portable.ps1").read_text(encoding="utf-8")

        self.assertIn("torch.version.cuda", script)
        self.assertIn("CPU-only PyTorch runtime", script)
        self.assertIn('"torch": "2.7.0"', script)
        self.assertIn('"torchaudio": "2.7.0"', script)
        self.assertIn('"torchvision": "0.22.0"', script)
        self.assertIn('cuda_version != "12.8"', script)
        self.assertIn('installed_version.split("+", 1)[0]', script)
        self.assertNotIn("torch_tuple <", script)
        self.assertNotIn("cuda_tuple <", script)
        self.assertIn("https://download.pytorch.org/whl/cu128", script)

    def test_build_portable_script_uses_ascii_only(self):
        script = (REPO_ROOT / "build_portable.ps1").read_text(encoding="utf-8")

        self.assertEqual(script, script.encode("ascii").decode("ascii"))


if __name__ == "__main__":
    unittest.main()
