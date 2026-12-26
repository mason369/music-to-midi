# -*- mode: python ; coding: utf-8 -*-
"""
PyInstaller 打包配置文件

用法: pyinstaller MusicToMidi.spec
"""

import os
import sys
from pathlib import Path
import importlib.util
from PyInstaller.utils.hooks import copy_metadata

# 项目根目录
ROOT_DIR = os.path.dirname(os.path.abspath(SPEC))
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)
USER_HOME = str(Path.home())
ACCELERATOR = os.environ.get("MUSIC_TO_MIDI_ACCELERATOR", "cuda").strip().lower()
if ACCELERATOR not in {"cuda", "xpu"}:
    raise RuntimeError(f"Unsupported portable accelerator: {ACCELERATOR!r}")
IS_XPU = ACCELERATOR == "xpu"
gui_name='MusicToMidi'
backend_name='MusicToMidiBackend'
cli_name='MusicToMidiCLI'
collection_name = "MusicToMidi"
if IS_XPU:
    gui_name = "MusicToMidiXpu"
    backend_name = "MusicToMidiBackendXpu"
    cli_name = "MusicToMidiCLIXpu"
    collection_name = "MusicToMidi-XPU"


def _collect_tree(source_dir, target_root):
    items = []
    if not source_dir or not os.path.isdir(source_dir):
        raise FileNotFoundError(
            f"Required portable bundle directory is missing for {target_root}: {source_dir}"
        )
    source_dir = os.path.abspath(source_dir)
    for current_root, dirs, files in os.walk(source_dir):
        dirs[:] = [name for name in dirs if name not in {".git", "__pycache__", ".pytest_cache"}]
        rel = os.path.relpath(current_root, source_dir)
        dest = target_root if rel == "." else os.path.join(target_root, rel)
        for name in files:
            items.append((os.path.join(current_root, name), dest))
    if not items:
        raise RuntimeError(
            f"Required portable bundle directory is empty for {target_root}: {source_dir}"
        )
    return items


def _resolve_existing_dir(*candidates):
    for candidate in candidates:
        if candidate and os.path.exists(candidate):
            return os.path.abspath(candidate)
    return None


def _collect_aria_amt_config_datas():
    amt_spec = importlib.util.find_spec("amt")
    if not amt_spec or not amt_spec.origin:
        raise RuntimeError("Required aria-amt package is not installed")

    config_dir = os.path.abspath(os.path.join(os.path.dirname(amt_spec.origin), "..", "config"))
    config_file = os.path.join(config_dir, "config.json")
    if not os.path.exists(config_file):
        raise FileNotFoundError(f"Required Aria-AMT config is missing: {config_file}")

    return _collect_tree(config_dir, "config")


def _remove_conflicting_pyqt_vc_runtime_binaries(binaries):
    """Keep one process-wide VC runtime instead of Qt's older private copies."""
    conflicting_destinations = {
        "pyqt6/qt6/bin/msvcp140.dll",
        "pyqt6/qt6/bin/vcruntime140.dll",
        "pyqt6/qt6/bin/vcruntime140_1.dll",
    }
    filtered = []
    for entry in binaries:
        destination = str(entry[0]).replace("\\", "/").lower()
        if destination in conflicting_destinations:
            continue
        filtered.append(entry)
    return filtered


def _require_root_vc_runtime_binaries(binaries):
    required = {
        "msvcp140.dll",
        "vcruntime140.dll",
        "vcruntime140_1.dll",
    }
    destinations = {
        str(entry[0]).replace("\\", "/").lower()
        for entry in binaries
    }
    missing = sorted(required - destinations)
    if missing:
        raise RuntimeError(
            "PyInstaller did not collect the required root Visual C++ runtime DLLs: "
            + ", ".join(missing)
        )


XPU_REQUIRED_LIBRARY_BIN_DLLS = {
    "common_clang64.dll",
    "intelocl64.dll",
    "mkl_sycl_blas.5.dll",
    "mkl_sycl_dft.5.dll",
    "mkl_sycl_lapack.5.dll",
    "mkl_sycl_rng.5.dll",
    "mkl_sycl_sparse.5.dll",
    "opencl.dll",
    "sycl8.dll",
    "ur_adapter_level_zero.dll",
    "ur_adapter_opencl.dll",
    "ur_loader.dll",
    "ur_win_proxy_loader.dll",
}


def _collect_xpu_library_bin_binaries(source_dir):
    """Collect the complete pinned native XPU runtime, including dynamic plugins."""
    if not source_dir or not os.path.isdir(source_dir):
        raise FileNotFoundError(
            f"Required PyTorch XPU Library/bin directory is missing: {source_dir}"
        )
    dll_paths = sorted(
        (
            os.path.join(source_dir, name)
            for name in os.listdir(source_dir)
            if name.lower().endswith(".dll")
        ),
        key=lambda path: os.path.basename(path).lower(),
    )
    available = {os.path.basename(path).lower() for path in dll_paths}
    missing = sorted(XPU_REQUIRED_LIBRARY_BIN_DLLS - available)
    if missing:
        raise RuntimeError(
            "Pinned PyTorch XPU Library/bin is missing required native runtime DLLs: "
            + ", ".join(missing)
        )
    return [(path, ".") for path in dll_paths]


def _require_xpu_library_bin_binaries(binaries, source_dir):
    expected = {
        name.lower()
        for name in os.listdir(source_dir)
        if name.lower().endswith(".dll")
    }
    destinations = {
        str(entry[0]).replace("\\", "/").rsplit("/", 1)[-1].lower()
        for entry in binaries
    }
    missing = sorted(expected - destinations)
    if missing:
        raise RuntimeError(
            "PyInstaller did not collect the complete pinned XPU Library/bin DLL set: "
            + ", ".join(missing)
        )


aria_amt_models_dir = _resolve_existing_dir(
    os.environ.get("MUSIC_TO_MIDI_BUNDLE_ARIA_AMT_DIR"),
    os.path.join(USER_HOME, ".cache", "music_ai_models", "aria_amt"),
)
bytedance_piano_models_dir = _resolve_existing_dir(
    os.environ.get("MUSIC_TO_MIDI_BUNDLE_BYTEDANCE_PIANO_DIR"),
    os.path.join(USER_HOME, ".cache", "music_ai_models", "bytedance_piano"),
)
beat_this_models_dir = _resolve_existing_dir(
    os.environ.get("MUSIC_TO_MIDI_BUNDLE_BEAT_THIS_DIR"),
    os.path.join(USER_HOME, ".music-to-midi", "models", "beat_this"),
)
transkun_v2_aug_models_dir = _resolve_existing_dir(
    os.environ.get("MUSIC_TO_MIDI_BUNDLE_TRANSKUN_V2_AUG_DIR"),
    os.path.join(USER_HOME, ".cache", "music_ai_models", "transkun_v2_aug"),
)
from src.utils.tsumugi_runtime import tsumugi_cache_dir, validate_tsumugi

tsumugi_source_dir = _resolve_existing_dir(
    os.environ.get("MUSIC_TO_MIDI_BUNDLE_TSUMUGI_DIR"),
    tsumugi_cache_dir(),
)
if not tsumugi_source_dir:
    raise RuntimeError("Tsumugi-Chords runtime missing; run python download_tsumugi_model.py")
validate_tsumugi(tsumugi_source_dir)
muscriptor_small_models_dir = _resolve_existing_dir(
    os.environ.get("MUSIC_TO_MIDI_BUNDLE_MUSCRIPTOR_SMALL_DIR"),
    os.path.join(ROOT_DIR, "build", "portable_assets", "muscriptor_small"),
)
muscriptor_medium_models_dir = _resolve_existing_dir(
    os.environ.get("MUSIC_TO_MIDI_BUNDLE_MUSCRIPTOR_MEDIUM_DIR"),
    os.path.join(ROOT_DIR, "build", "portable_assets", "muscriptor_medium"),
)
muscriptor_large_models_dir = _resolve_existing_dir(
    os.environ.get("MUSIC_TO_MIDI_BUNDLE_MUSCRIPTOR_LARGE_DIR"),
    os.environ.get("MUSIC_TO_MIDI_BUNDLE_MUSCRIPTOR_DIR"),
    os.path.join(ROOT_DIR, "build", "portable_assets", "muscriptor_large"),
)
muscriptor_assets_dir = _resolve_existing_dir(
    os.environ.get("MUSIC_TO_MIDI_BUNDLE_MUSCRIPTOR_ASSETS_DIR"),
    os.path.join(ROOT_DIR, "build", "portable_assets", "muscriptor_assets"),
)
fluidsynth_dir = _resolve_existing_dir(
    os.environ.get("MUSIC_TO_MIDI_BUNDLE_FLUIDSYNTH_DIR"),
    os.path.join(USER_HOME, ".cache", "music_ai_models", "fluidsynth", "2.5.6"),
    os.path.join(ROOT_DIR, "build", "portable_assets", "fluidsynth"),
)
musescore_dir = _resolve_existing_dir(
    os.environ.get("MUSIC_TO_MIDI_BUNDLE_MUSESCORE_DIR"),
    os.path.join(USER_HOME, ".cache", "music_ai_models", "musescore", "4.7.6"),
    os.path.join(ROOT_DIR, "build", "portable_assets", "musescore"),
)
ffmpeg_dir = _resolve_existing_dir(
    os.environ.get("MUSIC_TO_MIDI_BUNDLE_FFMPEG_DIR"),
    os.path.join(ROOT_DIR, "tools", "ffmpeg"),
    os.path.join(ROOT_DIR, "ffmpeg"),
)
torch_lib_dir = None
torch_spec = importlib.util.find_spec("torch")
if torch_spec and torch_spec.origin:
    torch_lib_dir = _resolve_existing_dir(
        os.path.join(os.path.dirname(torch_spec.origin), "lib"),
    )
xpu_library_bin_dir = None
if IS_XPU:
    xpu_library_bin_dir = _resolve_existing_dir(
        os.path.join(sys.prefix, "Library", "bin"),
    )


def _require_ffmpeg_tools(source_dir):
    if not source_dir:
        raise FileNotFoundError("Required FFmpeg bundle directory is missing")
    executable_suffix = ".exe" if os.name == "nt" else ""
    for tool_name in ("ffmpeg", "ffprobe"):
        executable_name = tool_name + executable_suffix
        candidates = (
            os.path.join(source_dir, "bin", executable_name),
            os.path.join(source_dir, executable_name),
        )
        if not any(os.path.isfile(candidate) and os.path.getsize(candidate) > 0 for candidate in candidates):
            raise FileNotFoundError(
                f"Required FFmpeg executable is missing: {executable_name} under {source_dir}"
            )


def _require_musescore_tree(source_dir):
    if not source_dir:
        raise FileNotFoundError("Required MuseScore Studio bundle directory is missing")
    executable = (
        os.path.join(source_dir, "bin", "MuseScore4.exe")
        if os.name == "nt"
        else os.path.join(source_dir, "AppRun")
    )
    license_path = os.path.join(source_dir, "LICENSE.txt")
    for label, path in (("executable", executable), ("GPL license", license_path)):
        if not os.path.isfile(path) or os.path.getsize(path) <= 0:
            raise FileNotFoundError(f"Required MuseScore Studio {label} is missing: {path}")


_require_ffmpeg_tools(ffmpeg_dir)
_require_musescore_tree(musescore_dir)

datas = [
    # 翻译文件
    ('src/i18n/zh_CN.json', 'src/i18n'),
    ('src/i18n/en_US.json', 'src/i18n'),
    ('resources/tsumugi-chords.json', 'resources'),
    # 资源文件（图标等）
    ('resources/icons', 'resources/icons'),
    # Project and embedded third-party license notices.
    ('LICENSE', '.'),
    ('THIRD_PARTY_NOTICES.md', '.'),
]
aria_amt_config_datas = _collect_aria_amt_config_datas()
# Preserve required empty directories in read-only portable installations.
# A nested documentation file is ignored by upstream's immediate audio scan.
datas += [
    (os.path.join(ROOT_DIR, "resources", "aria_amt", "README.txt"),
     f"amt/assets/{name}/.inference-runtime")
    for name in ("impulse", "noise", "applause")
]
datas += _collect_tree(aria_amt_models_dir, "models/aria_amt")
datas += _collect_tree(bytedance_piano_models_dir, "models/bytedance_piano")
datas += _collect_tree(beat_this_models_dir, "models/beat_this")
datas += _collect_tree(transkun_v2_aug_models_dir, "models/transkun_v2_aug")
datas += _collect_tree(tsumugi_source_dir, "models/tsumugi-chords")
# Only the eight pinned files, excluding local Hub metadata and unrelated files.
from src.utils.dettato_downloader import STAGES, validate_dettato_weights
from importlib.metadata import version

if version("dettato") != "2.0.1":
    raise RuntimeError("Install dettato==2.0.1 before packaging")
dettato_bundle = os.environ.get("MUSIC_TO_MIDI_BUNDLE_DETTATO_DIR")
dettato_root = validate_dettato_weights(Path(dettato_bundle) if dettato_bundle else None)
for stage in STAGES:
    for filename, _, _ in stage.files:
        datas.append((str(dettato_root / stage.name / filename), f"models/dettato/{stage.name}"))
datas += copy_metadata("dettato")
datas += _collect_tree(muscriptor_small_models_dir, "models/muscriptor_small")
datas += _collect_tree(muscriptor_medium_models_dir, "models/muscriptor_medium")
datas += _collect_tree(muscriptor_large_models_dir, "models/muscriptor_large")
datas += _collect_tree(muscriptor_assets_dir, "models/muscriptor_assets")
fluidsynth_files = _collect_tree(fluidsynth_dir, "resources/fluidsynth")
if sys.platform == "linux":
    # Locally staged trees can predate the CI filter. Keep glibc with the host loader.
    glibc_names = ("ld-linux", "libc.so.", "libm.so.", "libmvec.so.", "libpthread.so.",
                   "libdl.so.", "librt.so.", "libresolv.so.", "libutil.so.", "libanl.so.")
    fluidsynth_files = [
        (path, folder) for path, folder in fluidsynth_files
        if not os.path.basename(path).startswith(glibc_names)
    ]
datas += fluidsynth_files
musescore_files = _collect_tree(musescore_dir, "resources/musescore")
private_runtime = []
if sys.platform == "linux":
    # AppRun manages its own ELF search path. Feeding the AppImage into
    # Analysis can promote its older libbrotlicommon into the main Qt process.
    from tools.musescore_bundle import linux_musescore_toc
    private_runtime = linux_musescore_toc(musescore_dir, musescore_files)
else:
    datas += musescore_files
datas += _collect_tree(ffmpeg_dir, "tools/ffmpeg")
datas += aria_amt_config_datas
datas += copy_metadata('aria-amt')
datas += copy_metadata('ariautils')
datas += copy_metadata('piano-transcription-inference')
datas += copy_metadata('beat-this')
datas += copy_metadata('transkun')
datas += copy_metadata('torchlibrosa')
datas += copy_metadata('muscriptor')

hiddenimports = [
    # The second executable in this shared portable folder runs the versioned
    # inference API instead of importing the Qt desktop frontend.
    'src.web_api.__main__',
    'src.web_api.inference_process',
    'src.web_api.server_config',
    'src.cli.__main__',
    'src.cli.app',
    'src.projects.cli',
    'src.projects.runner',
    'src.projects.results',
    'src.gui.widgets.project_panel',
    'uvicorn.protocols.websockets.websockets_sansio_impl',
    # Conditional source-runtime gate import in src/main.py. PyInstaller cannot
    # discover imports guarded by ``if __name__ == "__main__"`` reliably.
    'src.utils.source_runtime',
    # PyQt6 相关
    'PyQt6.QtCore',
    'PyQt6.QtGui',
    'PyQt6.QtWidgets',
    # 音频处理
    'librosa',
    'soundfile',
    'audioread',
    'PIL',
    'rotary_embedding_torch',
    'pydub',
    'mir_eval',
    # 钢琴专用转写
    'transkun',
    'transkun.transcribe',
    'amt',
    'amt.run',
    'piano_transcription_inference',
    'beat_this',
    'beat_this.inference',
    'torchlibrosa',
    'matplotlib',
    'matplotlib.pyplot',
    # MuScriptor large multi-instrument transcription
    'dettato',
    'dettato.drums',
    'dettato.evidence',
    'dettato.grouper',
    'dettato.transcriber',
    'muscriptor',
    'muscriptor.events',
    'muscriptor.tokenizer.mt3',
    # 数值计算
    'numpy',
    'scipy',
    # 其他
    'mido',
]
if importlib.util.find_spec("torch_directml") is not None:
    hiddenimports.append("torch_directml")

# 收集 PyTorch 完整包（含 CUDA 运行时 DLL）
from PyInstaller.utils.hooks import collect_all


def _exclude_submodule_prefixes(*prefixes):
    normalized = tuple(prefix.rstrip(".") for prefix in prefixes)

    def include(name):
        return not any(
            name == prefix or name.startswith(prefix + ".") for prefix in normalized
        )

    return include

torch_datas, torch_binaries, torch_hiddenimports = collect_all(
    'torch',
    filter_submodules=_exclude_submodule_prefixes('torch.testing'),
)
torchaudio_datas, torchaudio_binaries, torchaudio_hiddenimports = collect_all('torchaudio')
torchvision_datas, torchvision_binaries, torchvision_hiddenimports = collect_all('torchvision')
pil_datas, pil_binaries, pil_hiddenimports = collect_all('PIL')
mir_eval_datas, mir_eval_binaries, mir_eval_hiddenimports = collect_all('mir_eval')
transkun_datas, transkun_binaries, transkun_hiddenimports = collect_all('transkun')
muscriptor_datas, muscriptor_binaries, muscriptor_hiddenimports = collect_all('muscriptor')
aria_amt_datas, aria_amt_binaries, aria_amt_hiddenimports = collect_all('amt')
bytedance_piano_datas, bytedance_piano_binaries, bytedance_piano_hiddenimports = collect_all('piano_transcription_inference')
beat_this_datas, beat_this_binaries, beat_this_hiddenimports = collect_all('beat_this')
torchlibrosa_datas, torchlibrosa_binaries, torchlibrosa_hiddenimports = collect_all('torchlibrosa')
matplotlib_datas, matplotlib_binaries, matplotlib_hiddenimports = collect_all(
    'matplotlib',
    filter_submodules=_exclude_submodule_prefixes('matplotlib.tests'),
)
einops_datas, einops_binaries, einops_hiddenimports = collect_all('einops')
soundfile_datas, soundfile_binaries, soundfile_hiddenimports = collect_all('soundfile')
pretty_midi_datas, pretty_midi_binaries, pretty_midi_hiddenimports = collect_all('pretty_midi')
soxr_datas, soxr_binaries, soxr_hiddenimports = collect_all('soxr')
mido_datas, mido_binaries, mido_hiddenimports = collect_all('mido')
datas += (
    torch_datas
    + torchaudio_datas
    + torchvision_datas
    + pil_datas
    + mir_eval_datas
    + transkun_datas
    + muscriptor_datas
    + aria_amt_datas
    + bytedance_piano_datas
    + beat_this_datas
    + torchlibrosa_datas
    + matplotlib_datas
    + einops_datas
    + soundfile_datas
    + pretty_midi_datas
    + soxr_datas
    + mido_datas
)
hiddenimports += (
    torch_hiddenimports
    + torchaudio_hiddenimports
    + torchvision_hiddenimports
    + pil_hiddenimports
    + mir_eval_hiddenimports
    + transkun_hiddenimports
    + muscriptor_hiddenimports
    + aria_amt_hiddenimports
    + bytedance_piano_hiddenimports
    + beat_this_hiddenimports
    + torchlibrosa_hiddenimports
    + matplotlib_hiddenimports
    + einops_hiddenimports
    + soundfile_hiddenimports
    + pretty_midi_hiddenimports
    + soxr_hiddenimports
    + mido_hiddenimports
)

all_binaries = (
    (_collect_xpu_library_bin_binaries(xpu_library_bin_dir) if IS_XPU else [])
    + torch_binaries
    + torchaudio_binaries
    + torchvision_binaries
    + pil_binaries
    + mir_eval_binaries
    + transkun_binaries
    + muscriptor_binaries
    + aria_amt_binaries
    + bytedance_piano_binaries
    + beat_this_binaries
    + torchlibrosa_binaries
    + matplotlib_binaries
    + einops_binaries
    + soundfile_binaries
    + pretty_midi_binaries
    + soxr_binaries
    + mido_binaries
)
if torch_lib_dir and not IS_XPU:
    libomp_dll = os.path.join(torch_lib_dir, "libomp140.x86_64.dll")
    if os.path.exists(libomp_dll):
        all_binaries.append((libomp_dll, "torch/lib"))

# 分析主入口
a = Analysis(
    ['src/main.py'],
    pathex=[ROOT_DIR],
    binaries=all_binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[
        # 排除不需要的大型模块以减小体积
        'tkinter',
        'cv2',
        'tensorflow',
    ],
    noarchive=False,
    optimize=0,
)

if os.name == "nt":
    a.binaries = _remove_conflicting_pyqt_vc_runtime_binaries(a.binaries)
    _require_root_vc_runtime_binaries(a.binaries)
    if IS_XPU:
        _require_xpu_library_bin_binaries(a.binaries, xpu_library_bin_dir)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name=gui_name,
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=False,  # 无控制台窗口
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon='resources/icons/app.ico',  # 应用图标
)

backend_exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name=backend_name,
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=True,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon='resources/icons/app.ico',
)

cli_exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name=cli_name,
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=True,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon='resources/icons/app.ico',
)

coll = COLLECT(
    exe,
    backend_exe,
    cli_exe,
    a.binaries,
    a.datas,
    private_runtime,
    strip=False,
    upx=True,
    upx_exclude=[],
    name=collection_name,
)
