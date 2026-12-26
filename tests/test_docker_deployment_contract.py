from __future__ import annotations

import re
import tomllib
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]


def _read(relative: str) -> str:
    return (ROOT / relative).read_text(encoding="utf-8")


def _yaml(relative: str) -> dict:
    payload = yaml.safe_load(_read(relative))
    assert isinstance(payload, dict)
    return payload


def test_noble_system_dependencies_select_concrete_t64_packages():
    dockerfile = _read("docker/backend.Dockerfile")
    assert "ubuntu24.04@sha256:" in dockerfile
    install = re.search(r"apt-get install -y --no-install-recommends(.*?)&&", dockerfile, re.S)
    assert install is not None
    packages = set(install.group(1).replace("\\", " ").split())
    # Noble's virtual ALSA name has multiple providers and cannot be installed
    # unattended. Both t64 libraries must be named explicitly for this base OS.
    assert {"libasound2t64", "libglib2.0-0t64"} <= packages
    assert not {"libasound2", "libglib2.0-0"} & packages


def test_quantization_controls_and_backend_are_baked_into_both_docker_images():
    backend = _read("docker/backend.Dockerfile")
    gateway = _read("docker/gateway.Dockerfile")
    engine = _read("src/web_api/engine.py")
    web_html = _read("web/index.html")
    web_js = _read("web/app.js")

    assert "COPY src ./src" in backend
    assert "from src.core.midi_quantization import quantize_midi_notes" in engine
    assert "_apply_requested_quantization" in engine
    assert "COPY web /srv/web" in gateway
    assert 'id="quantizeNotes"' in web_html
    assert 'id="quantizeGridSelect"' in web_html
    assert "quantize_notes:" in web_js
    assert "quantize_grid:" in web_js


def test_backend_image_is_pinned_headless_non_root_and_model_free():
    dockerfile = _read("docker/backend.Dockerfile")
    constraints = _read("docker/backend-constraints.txt")
    dockerignore = _read(".dockerignore")

    assert (
        "nvidia/cuda:12.8.1-cudnn-runtime-ubuntu24.04@sha256:"
        "ac55d124da4882b497f732d8dfd9a702d5447a5f29d08d56da6f64f0a1eb34bc" in dockerfile
    )
    assert "torch==2.7.0" in dockerfile
    assert "torchaudio==2.7.0" in dockerfile
    assert "torchvision==0.22.0" in dockerfile
    assert "--index-url https://download.pytorch.org/whl/cu128" in dockerfile
    for identity in (
        "numpy==1.26.4",
        "torch==2.7.0",
        "torchaudio==2.7.0",
        "torchvision==0.22.0",
        "transkun==2.0.1",
        "muscriptor==0.4.0",
    ):
        assert identity in constraints
    assert dockerfile.count("--constraint /tmp/backend-constraints.txt") == 1
    assert "USER 10001:10001" in dockerfile
    assert 'ENTRYPOINT ["/app/docker/backend-entrypoint.sh"]' in dockerfile
    assert "python -m src.utils.source_runtime" in dockerfile
    assert "validate_default_transkun_runtime" in dockerfile
    assert "THIRD_PARTY_SBOM.txt" in dockerfile
    assert "PyQt6" in dockerfile and "python-rtmidi" in dockerfile

    # Build stages must never prepare external checkpoints. The explicit
    # operator-only command lives in backend-entrypoint.sh instead.
    assert "src.model_profiles prepare" not in dockerfile
    assert not re.search(r"RUN\s+python\s+download_[A-Za-z0-9_]+\.py", dockerfile)
    for ignored in (
        ".env.*",
        "config/*.json",
        "models",
        "external",
        "*.ckpt",
        "*.safetensors",
        "*.onnx",
        "*.wav",
        "*.mid",
        "AGENTS.md",
    ):
        assert ignored in dockerignore


def test_entrypoint_fails_closed_and_model_download_is_operator_only():
    entrypoint = _read("docker/backend-entrypoint.sh")

    assert "set -euo pipefail" in entrypoint
    assert "model-init)" in entrypoint
    assert "verify-models)" in entrypoint
    assert "server)" in entrypoint
    assert "server-selfhost)" in entrypoint
    assert "src.model_profiles prepare" in entrypoint
    assert "src.model_profiles verify" in entrypoint
    assert "--require-ready" in entrypoint
    assert "MUSIC_TO_MIDI_REQUIRE_ENABLED_PROFILES must be 1" in entrypoint
    assert "MUSIC_TO_MIDI_PUBLIC_DEPLOYMENT must be 1" in entrypoint
    assert "MUSIC_TO_MIDI_EDGE_AUTH must be basic" in entrypoint
    assert "MUSIC_TO_MIDI_TLS_TERMINATED_AT_EDGE must be 1" in entrypoint
    assert "server-selfhost requires HF_HUB_OFFLINE=1" in entrypoint
    assert "server-selfhost requires TRANSFORMERS_OFFLINE=1" in entrypoint
    assert '--cors-origin "http://127.0.0.1:$SELF_HOST_PORT"' in entrypoint
    assert '--cors-origin "http://localhost:$SELF_HOST_PORT"' in entrypoint
    assert "unsupported command" in entrypoint
    assert 'exec "$@"' not in entrypoint


def test_compose_exposes_only_the_authenticated_gateway_and_reserves_one_gpu():
    compose = _yaml("compose.production.yaml")
    services = compose["services"]
    backend = services["backend"]
    model_init = services["model-init"]
    gateway = services["gateway"]

    assert "ports" not in backend
    assert backend["expose"] == ["8765"]
    assert gateway["ports"] == ["80:8080", "443:8443", "443:8443/udp"]
    assert compose["networks"]["inference"]["internal"] is True
    assert compose["networks"]["model-download"].get("internal", False) is False
    assert set(gateway["networks"]) == {"edge", "inference"}
    assert backend["networks"] == ["inference"]
    assert model_init["networks"] == ["model-download"]

    for service in (backend, model_init):
        device = service["deploy"]["resources"]["reservations"]["devices"][0]
        assert device["driver"] == "nvidia"
        assert device["capabilities"] == ["gpu"]
        assert device["device_ids"] == ["${GPU_DEVICE_ID:-0}"]
        assert service["read_only"] is True
        assert service["cap_drop"] == ["ALL"]
        assert "no-new-privileges:true" in service["security_opt"]
        assert "model_data:/models" in service["volumes"]
        assert "job_data:/data" in service["volumes"]

    assert "HF_TOKEN" not in backend["environment"]
    assert model_init["environment"]["HF_TOKEN"] == "${HF_TOKEN:-}"
    assert model_init["profiles"] == ["tools"]
    assert model_init["command"] == ["model-init"]
    assert backend["environment"]["MUSIC_TO_MIDI_REQUIRE_ENABLED_PROFILES"] == "1"
    assert backend["environment"]["MUSIC_TO_MIDI_PUBLIC_DEPLOYMENT"] == "1"
    assert backend["environment"]["HF_HUB_OFFLINE"] == "1"
    assert backend["environment"]["TRANSFORMERS_OFFLINE"] == "1"
    assert backend["healthcheck"]["test"] == [
        "CMD",
        "python",
        "/app/docker/healthcheck.py",
    ]
    assert gateway["depends_on"]["backend"]["condition"] == "service_healthy"


def test_gateway_is_pinned_non_root_same_origin_tls_and_argon2id_protected():
    dockerfile = _read("docker/gateway.Dockerfile")
    caddyfile = _read("docker/Caddyfile")
    entrypoint = _read("docker/gateway-entrypoint.sh")

    assert (
        "caddy:2.11.4-alpine@sha256:"
        "5f5c8640aae01df9654968d946d8f1a56c497f1dd5c5cda4cf95ab7c14d58648" in dockerfile
    )
    assert "USER 10001:10001" in dockerfile
    assert "http_port 8080" in caddyfile
    assert "https_port 8443" in caddyfile
    assert "basic_auth argon2id" in caddyfile
    assert "request_body" in caddyfile and "max_size {$MAX_REQUEST_BODY_SIZE}" in caddyfile
    assert "reverse_proxy backend:8765" in caddyfile
    assert "root * /srv/web" in caddyfile
    assert "handle /runtime-config.json" in caddyfile
    assert '"backend_url":"{$PUBLIC_ORIGIN}"' in caddyfile
    assert "Strict-Transport-Security" in caddyfile
    assert "Content-Security-Policy" in caddyfile
    assert "frame-ancestors 'none'" in caddyfile
    assert "admin off" in caddyfile
    assert "BASIC_AUTH_HASH must be an Argon2id hash" in entrypoint
    assert "BASIC_AUTH_HASH still contains the example placeholder" in entrypoint
    assert "PUBLIC_ADDRESS must be a public DNS hostname with valid labels" in entrypoint
    assert "ACME_EMAIL must be a syntactically valid email address" in entrypoint
    assert "MAX_REQUEST_BODY_SIZE must be a positive byte size" in entrypoint
    assert "PUBLIC_ORIGIN must exactly equal https://PUBLIC_ADDRESS" in entrypoint
    assert "caddy validate" in entrypoint


def test_docker_templates_and_both_guides_select_supported_profiles():
    from src.model_profiles import DIRECT_MIDI_PROFILE_IDS

    setting = "MUSIC_TO_MIDI_ENABLED_PROFILES="
    default = setting + "dettato,piano_transkun"
    for template in (".env.selfhost.example", ".env.production.example"):
        assert [line for line in _read(template).splitlines() if line.startswith(setting)] == [
            default
        ]
    for guide in ("docs/docker-deployment.md", "docs/docker-deployment.en.md"):
        lines = _read(guide).splitlines()
        assert default in lines
        assert setting + ",".join(DIRECT_MIDI_PROFILE_IDS) in lines


def test_default_selfhost_compose_is_versioned_loopback_only_and_model_external():
    compose = _yaml("compose.yaml")
    project_version = tomllib.loads(_read("pyproject.toml"))["project"]["version"]
    assert f"v{project_version}" in _read(".env.selfhost.example")
    production_template = _read(".env.production.example")
    for role in ("BACKEND", "GATEWAY"):
        assert (
            f"{role}_IMAGE=ghcr.io/mason369/music-to-midi-{role.lower()}:v{project_version}"
            in production_template
        )
    services = compose["services"]
    backend = services["backend"]
    model_init = services["model-init"]
    gateway = services["gateway"]

    assert "build" not in backend
    assert "build" not in model_init
    assert "build" not in gateway
    assert backend["image"] == f"ghcr.io/mason369/music-to-midi-backend:v{project_version}"
    assert model_init["image"] == backend["image"]
    assert gateway["image"] == f"ghcr.io/mason369/music-to-midi-gateway:v{project_version}"
    assert all(":latest" not in service["image"] for service in services.values())
    assert backend["command"] == ["server-selfhost"]
    assert "ports" not in backend
    assert backend["networks"] == ["inference"]
    assert compose["networks"]["inference"]["internal"] is True
    assert model_init["networks"] == ["model-download"]
    assert compose["networks"]["model-download"].get("internal", False) is False
    assert gateway["ports"] == ["127.0.0.1:${MUSIC_TO_MIDI_PORT:-7860}:8080"]
    assert gateway["environment"]["MUSIC_TO_MIDI_GATEWAY_MODE"] == "selfhost"
    assert backend["environment"]["MUSIC_TO_MIDI_PUBLIC_DEPLOYMENT"] == "0"
    assert backend["environment"]["HF_HUB_OFFLINE"] == "1"
    assert backend["environment"]["TRANSFORMERS_OFFLINE"] == "1"
    assert "HF_HUB_OFFLINE" not in model_init["environment"]
    assert "TRANSFORMERS_OFFLINE" not in model_init["environment"]
    assert model_init["profiles"] == ["tools"]
    assert model_init["environment"]["HF_TOKEN"] == "${HF_TOKEN:-}"
    assert backend["volumes"] == ["model_data:/models", "job_data:/data"]
    assert model_init["volumes"] == backend["volumes"]
    assert gateway["depends_on"]["backend"]["condition"] == "service_healthy"

    for service in (backend, model_init):
        device = service["deploy"]["resources"]["reservations"]["devices"][0]
        assert device == {
            "driver": "nvidia",
            "device_ids": ["${GPU_DEVICE_ID:-0}"],
            "capabilities": ["gpu"],
        }
        assert service["read_only"] is True
        assert service["cap_drop"] == ["ALL"]
        assert "no-new-privileges:true" in service["security_opt"]


def test_selfhost_gateway_is_http_only_same_origin_and_not_publicly_bound():
    dockerfile = _read("docker/gateway.Dockerfile")
    caddyfile = _read("docker/Caddyfile.selfhost")
    entrypoint = _read("docker/gateway-entrypoint.sh")

    assert "COPY docker/Caddyfile.selfhost /etc/caddy/Caddyfile.selfhost" in dockerfile
    assert "setcap -r /usr/bin/caddy" in dockerfile
    assert 'test -z "$(getcap /usr/bin/caddy)"' in dockerfile
    assert "auto_https off" in caddyfile
    assert ":8080" in caddyfile
    assert '"frontend_url":"http://{http.request.hostport}"' in caddyfile
    assert '"backend_url":"http://{http.request.hostport}"' in caddyfile
    assert "reverse_proxy backend:8765" in caddyfile
    assert "Content-Security-Policy" in caddyfile
    assert "basic_auth" not in caddyfile
    assert "Strict-Transport-Security" not in caddyfile
    assert "MUSIC_TO_MIDI_GATEWAY_MODE" in entrypoint
    assert "selfhost)" in entrypoint
    assert "Caddyfile.selfhost" in entrypoint


def test_selfhost_management_scripts_validate_real_gpu_models_and_readiness():
    bash = _read("scripts/docker_selfhost.sh")
    powershell = _read("scripts/docker_selfhost.ps1")

    for script in (bash, powershell):
        assert "src.model_profiles" in script
        assert "model-init" in script
        assert "torch.cuda.is_available" in script
        assert 'torch.ones(1, device="cuda")' in script
        assert "onnxruntime" not in script
        assert "/api/v1/ready" in script
        assert "runtime-config.json" in script
        assert "ReadonlyRootfs" in script
        assert "10001:10001" in script
        assert "down -v" not in script
        assert "ACME" not in script
        assert "PUBLIC_ADDRESS" not in script
        assert "SSH" not in script


def test_non_ascii_powershell_scripts_use_windows_powershell_safe_utf8():
    scripts = sorted(ROOT.glob("*.ps1")) + sorted((ROOT / "scripts").glob("*.ps1"))
    assert scripts

    for path in scripts:
        payload = path.read_bytes()
        if any(byte >= 0x80 for byte in payload):
            relative = path.relative_to(ROOT).as_posix()
            assert payload.startswith(b"\xef\xbb\xbf"), (
                f"{relative} contains non-ASCII messages and must keep its UTF-8 "
                "BOM for Windows PowerShell 5.1"
            )


def test_direct_midi_assets_are_prepared_explicitly_and_resolved_offline_at_runtime():
    profiles = _read("src/model_profiles.py")
    result_assets = _read("src/core/muscriptor_result_assets.py")
    downloader = _read("src/utils/muscriptor_soundfont_downloader.py")

    assert "download_muscriptor_soundfont" in profiles
    assert "get_fluidsynth_executable" in profiles
    assert "validate_muscriptor_soundfont" in result_assets
    assert "download_muscriptor_soundfont" not in result_assets
    assert "local_files_only=True" in downloader
    assert "run the explicit model initialization command" in downloader


def test_production_example_contains_no_token_or_plaintext_password():
    example = _read(".env.production.example")
    gitignore = _read(".gitignore")
    setup = _read("scripts/setup_docker_production.ps1")

    assert ".env.production" in gitignore
    assert "HF_TOKEN=" not in example
    assert "PASSWORD=" not in example.upper()
    assert "BASIC_AUTH_HASH='$argon2id$" in example
    assert "caddy hash-password --algorithm argon2id" in setup
    assert "不会写入明文" in setup
    assert "HF_TOKEN" not in re.search(r"\$Lines = @\((.*?)\n    \)", setup, flags=re.DOTALL).group(
        1
    )


def test_container_workflow_publishes_amd64_images_with_supply_chain_evidence():
    workflow = _read(".github/workflows/container.yml")

    for action in (
        "actions/checkout@d23441a48e516b6c34aea4fa41551a30e30af803",
        "actions/setup-python@ece7cb06caefa5fff74198d8649806c4678c61a1",
        "docker/setup-buildx-action@37fe631027851001ddb9b187196cc803df7f5f0e",
        "docker/login-action@dbcb813823bdd20940b903addbd779551569679f",
        "docker/metadata-action@dc802804100637a589fabce1cb79ff13a1411302",
        "docker/build-push-action@53b7df96c91f9c12dcc8a07bcb9ccacbed38856a",
        "actions/attest@1e69f48acb82d1966a394da916b4c1698aa569d6",
    ):
        assert action in workflow
    assert "platforms: linux/amd64" in workflow
    assert "ghcr.io" in workflow
    assert "provenance: mode=max" in workflow
    assert "sbom: true" in workflow
    assert "push-to-registry: true" in workflow
    assert "artifact-metadata: write" in workflow
    assert "镜像级烟雾验收" in workflow
    assert "tests/test_third_party_notice_packaging.py" in workflow
    assert "HF_TOKEN" not in workflow
    assert "验收公开镜像并组装自托管发行包" in workflow
    assert "docker pull --platform linux/amd64" in workflow
    assert "Public anonymous pull failed permanently" in workflow
    assert "IMAGE_DIGESTS.txt" in workflow
    assert "RELEASE-MANIFEST.json" in workflow
    assert "tools/release_assets.py record --role Docker" in workflow
    assert "gh release upload" not in workflow
    assert "MusicToMidi-Docker-SBOM-${TAG}.txt" not in workflow
    assert "release-manifest-Docker.json" in workflow
    assert "docker compose --env-file" in workflow
    assert "bash -n" in workflow
    assert "Language.Parser]::ParseFile" in workflow


def test_deployment_document_lists_every_supported_profile_and_real_acceptance_boundary():
    document = _read("docs/docker-deployment.md")
    english = _read("docs/docker-deployment.en.md")
    from src.model_profiles import ALL_PROFILE_IDS

    for profile_id in ALL_PROFILE_IDS:
        assert f"`{profile_id}`" in document
        assert f"`{profile_id}`" in english
    assert "`linux/amd64`" in document
    assert "当前没有 CPU、AMD/ROCm、Intel XPU" in document
    assert "不会触发自动下载或切换到其他模型" in document
    assert "面向单一所有者服务" in document
    assert "自动化结果不代表所有模型已经在每种实体 GPU 上完成真实音频推理" in document
    assert "docker compose down -v" in document


def test_public_docker_guides_cover_the_full_user_journey():
    chinese = _read("docs/docker-deployment.md")
    english = _read("docs/docker-deployment.en.md")
    workflow = _read(".github/workflows/container.yml")

    for variable in (
        "MUSIC_TO_MIDI_PORT",
        "GPU_DEVICE_ID",
        "MUSIC_TO_MIDI_ENABLED_PROFILES",
        "MAX_UPLOAD_BYTES",
        "MAX_REQUEST_BODY_SIZE",
        "MAX_QUEUED_JOBS",
        "MIN_FREE_BYTES",
        "RETENTION_DAYS",
        "RETENTION_MAX_JOBS",
        "RETENTION_MAX_BYTES",
        "SHM_SIZE",
        "LOG_LEVEL",
    ):
        assert f"`{variable}`" in chinese
        assert f"`{variable}`" in english

    for required in (
        "sha256sum",
        "Get-FileHash",
        "WSL2",
        "logs --follow",
        "music-to-midi_job_data",
        "ssh -L 7860:127.0.0.1:7860",
        "## 常见问题",
        "## 停止、重置与移除",
    ):
        assert required in chinese

    for required in (
        "sha256sum",
        "Get-FileHash",
        "WSL2",
        "logs --follow",
        "music-to-midi_job_data",
        "ssh -L 7860:127.0.0.1:7860",
        "## Troubleshooting",
        "## Stop, reset, and removal",
    ):
        assert required in english

    assert 'cp docs/docker-deployment.en.md "$BUNDLE_DIR/README_EN.md"' in workflow
    assert 'href="docker-deployment.en.md"' in chinese
    assert 'href="docker-deployment.md"' in english
    assert 'href="docker-deployment.en.md"/href="README_EN.md"' in workflow
    assert 'href="docker-deployment.md"/href="README.md"' in workflow


def test_public_docker_copy_does_not_expose_internal_release_notes():
    public_copy = "\n".join(
        (
            _read("README.md"),
            _read("docs/README_zh.md"),
            _read("docs/README.md"),
            _read("docs/docker-deployment.md"),
            _read("docs/docker-deployment.en.md"),
            _read(".env.selfhost.example"),
            _read(".github/workflows/container.yml"),
            _read(".github/workflows/release.yml"),
        )
    )

    for internal_phrase in (
        "不是一个孤立的公开镜像",
        "推理请求不会偷偷补模型",
        "不要把 `docker compose down -v` 当停止命令",
        "只有明确要把服务公开到互联网时才使用",
        "普通 Issue #9 使用者",
        "正式发版还必须",
        "完整版本说明仍由主发布流程更新",
        "公网部署请使用同版本 Docker 自托管发行",
        "Never store plaintext passwords or HF_TOKEN in this file",
        "# Edit .env to select the port, GPU, and model profiles",
        "# 编辑 .env，选择端口、GPU 和模型配置",
    ):
        assert internal_phrase not in public_copy
