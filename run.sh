#!/usr/bin/env bash
# Music to MIDI 启动脚本
# 自动检查依赖，不完整时运行 install.sh，然后启动应用

set -euo pipefail

REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
VENV_PYTHON="${REPO_DIR}/venv/bin/python"

GREEN='\033[0;32m'; YELLOW='\033[1;33m'; BLUE='\033[0;34m'; NC='\033[0m'
info() { echo -e "${BLUE}[INFO]${NC}  $*"; }
warn() { echo -e "${YELLOW}[WARN]${NC}  $*"; }
ok()   { echo -e "${GREEN}[OK]${NC}    $*"; }

if grep -qi microsoft /proc/version 2>/dev/null; then
    [ -z "${DISPLAY:-}" ] && export DISPLAY=:0
    WAYLAND_SOCK="/run/user/$(id -u)/wayland-0"
    [ -z "${WAYLAND_DISPLAY:-}" ] && [ -e "$WAYLAND_SOCK" ] && \
        export WAYLAND_DISPLAY=wayland-0
fi

[ -d "/run/user/$(id -u)" ] && chmod 700 "/run/user/$(id -u)" 2>/dev/null || true

NEED_INSTALL=false

if [ ! -f "$VENV_PYTHON" ]; then
    warn "Python virtual environment missing"
    NEED_INSTALL=true
fi

if ! $NEED_INSTALL; then
    info "Checking isolated source interpreter and official MuScriptor identity..."
    if ! (cd "$REPO_DIR" && "$VENV_PYTHON" -m src.utils.source_runtime); then
        warn "Source runtime identity check failed (root cause shown above)"
        NEED_INSTALL=true
    else
        ok "Source interpreter and official MuScriptor identity verified"
    fi
fi

if ! $NEED_INSTALL; then
    info "Checking core Python packages..."
    if ! "$VENV_PYTHON" -c "import PyQt6, librosa, mido, beat_this, fastapi; print('core imports OK')"; then
        warn "Core Python packages missing (full error shown above)"
        NEED_INSTALL=true
    fi
fi

if ! $NEED_INSTALL; then
    info "Checking exact NVIDIA CUDA 12.8 / PyTorch contract..."
    if ! "$VENV_PYTHON" -c '
from importlib import metadata
expected = {"torch": "2.7.0", "torchaudio": "2.7.0", "torchvision": "0.22.0"}
actual = {name: metadata.version(name) for name in expected}
base = {name: version.split("+", 1)[0] for name, version in actual.items()}
if base != expected:
    raise RuntimeError(f"PyTorch trio mismatch: expected={expected}, actual={actual}")
import torch, torchaudio, torchvision
if getattr(torch.version, "hip", None):
    raise RuntimeError(f"ROCm runtime is unsupported for the complete six-mode stack: HIP={torch.version.hip}")
if torch.version.cuda != "12.8":
    raise RuntimeError(f"Expected PyTorch CUDA 12.8 runtime, got {torch.version.cuda!r}")
if not torch.cuda.is_available():
    raise RuntimeError("torch.cuda.is_available() is False; a working NVIDIA CUDA GPU is required")
probe = torch.ones(1, device="cuda")
probe.add_(1)
torch.cuda.synchronize()
print("PyTorch trio:", actual)
print("PyTorch CUDA runtime:", torch.version.cuda)
print("NVIDIA device:", torch.cuda.get_device_name(0))
'; then
        warn "Complete six-mode exact PyTorch/CUDA GPU contract failed"
        NEED_INSTALL=true
    else
        ok "NVIDIA CUDA 12.8 runtime probe passed"
    fi
fi

if ! $NEED_INSTALL && ! "$VENV_PYTHON" -c "
import sys; sys.path.insert(0, '${REPO_DIR}')
from download_sota_models import validate_default_transkun_runtime
identity = validate_default_transkun_runtime()
print('TransKun default runtime:', identity)
"; then
    warn "TransKun 2.0.1 default V2 package/resources failed exact identity validation"
    warn "  The installer will force-reinstall and revalidate transkun==2.0.1"
    NEED_INSTALL=true
fi

if ! $NEED_INSTALL && ! "$VENV_PYTHON" -c "
import sys; sys.path.insert(0, '${REPO_DIR}')
from download_transkun_v2_aug_model import is_transkun_v2_aug_model_available, resolve_transkun_v2_aug_model_dir
model_dir = resolve_transkun_v2_aug_model_dir()
print('TransKun V2 Aug model directory:', model_dir)
print('TransKun V2 Aug model available:', is_transkun_v2_aug_model_available())
exit(0 if is_transkun_v2_aug_model_available() else 1)
"; then
    warn "TransKun V2 Aug model missing or checksum validation failed"
    warn "  资源准备命令: python download_transkun_v2_aug_model.py"
    NEED_INSTALL=true
fi

if ! $NEED_INSTALL && ! "$VENV_PYTHON" -c "
import sys; sys.path.insert(0, '${REPO_DIR}')
from src.core.aria_amt_transcriber import AriaAmtTranscriber
transcriber = AriaAmtTranscriber()
import importlib.util
print('amt.run spec:', importlib.util.find_spec('amt.run'))
print('Aria-AMT package:', AriaAmtTranscriber.is_available())
print('Aria-AMT model:', transcriber.is_model_available())
exit(0 if AriaAmtTranscriber.is_available() and transcriber.is_model_available() else 1)
"; then
    warn "Aria-AMT backend or model missing"
    warn "  资源准备命令: python download_aria_amt_model.py"
    NEED_INSTALL=true
fi

if ! $NEED_INSTALL && ! "$VENV_PYTHON" -c "
import sys; sys.path.insert(0, '${REPO_DIR}')
from src.core.bytedance_piano_transcriber import ByteDancePianoTranscriber
transcriber = ByteDancePianoTranscriber()
print('ByteDance Piano package:', ByteDancePianoTranscriber.is_available())
print('ByteDance Piano model:', transcriber.is_model_available())
exit(0 if ByteDancePianoTranscriber.is_available() and transcriber.is_model_available() else 1)
"; then
    warn "ByteDance Piano backend or model missing"
    warn "  资源准备命令: python download_bytedance_piano_model.py"
    NEED_INSTALL=true
fi

if ! $NEED_INSTALL && ! "$VENV_PYTHON" -c "
import sys; sys.path.insert(0, '${REPO_DIR}')
from src.core.muscriptor_transcriber import MuscriptorTranscriber
from src.core.beat_this_tracker import validate_beat_this_checkpoint
from src.utils.fluidsynth_runtime import get_fluidsynth_executable
from src.utils.muscriptor_downloader import get_cached_muscriptor_paths
from src.utils.muscriptor_soundfont_downloader import download_muscriptor_soundfont
from src.core.dettato_transcriber import unavailable_reason as dettato_error
reason = dettato_error() or MuscriptorTranscriber._runtime_unavailable_reason()
if reason:
    raise RuntimeError(reason)
beat_this = validate_beat_this_checkpoint()
print('Beat This final0:', beat_this)
# Each actual model load performs the full SHA-256 gate. Avoid reading the full
# 7.1 GB checkpoint set twice by keeping launcher preflight to path/size checks.
for model_size in ("small", "medium", "large"):
    weights, config = get_cached_muscriptor_paths(
        model_size,
        validate_hashes=False,
    )
    print(f"MuScriptor {model_size} model:", weights)
    print(f"MuScriptor {model_size} config:", config)
soundfont = download_muscriptor_soundfont(printer=print)
fluidsynth = get_fluidsynth_executable()
print('MuScriptor SoundFont:', soundfont)
print('FluidSynth:', fluidsynth)
"; then
    warn "Beat This, Dettato, MuScriptor Small/Medium/Large, or their real SoundFont playback assets are missing/invalid"
    warn "  Accept the Hugging Face model terms, then run: python download_sota_models.py"
    NEED_INSTALL=true
fi

if $NEED_INSTALL; then
    info "Dependencies are incomplete, running installer..."
    bash "${REPO_DIR}/install.sh"
    ok "Install complete, restarting launcher..."
    exec bash "${BASH_SOURCE[0]}" "$@"
fi

ok "All dependencies are ready"
cd "$REPO_DIR"
exec "$VENV_PYTHON" -m src.main "$@"
