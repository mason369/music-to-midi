import hashlib
from dataclasses import replace
from pathlib import Path

import huggingface_hub
import httpx
import pytest
from huggingface_hub.errors import GatedRepoError

from src.utils import muscriptor_downloader


@pytest.mark.parametrize("size", ["small", "medium", "large"])
def test_download_uses_verified_bundled_weights_offline(tmp_path, monkeypatch, size):
    module = muscriptor_downloader
    artifact = module.get_muscriptor_artifact(size)
    root = tmp_path / "models" / f"muscriptor_{size}"
    root.mkdir(parents=True)
    weights = root / module.MUSCRIPTOR_MODEL_FILENAME
    config = root / module.MUSCRIPTOR_CONFIG_FILENAME
    weights.write_bytes(b"weights")
    config.write_bytes(b"config")
    monkeypatch.setitem(
        module.MUSCRIPTOR_ARTIFACTS,
        size,
        replace(
            artifact,
            model_bytes=weights.stat().st_size,
            model_sha256=hashlib.sha256(weights.read_bytes()).hexdigest(),
            config_bytes=config.stat().st_size,
            config_sha256=hashlib.sha256(config.read_bytes()).hexdigest(),
        ),
    )
    monkeypatch.setattr(module, "get_resource_path", lambda name: tmp_path / name)
    monkeypatch.setattr(
        huggingface_hub, "hf_hub_download", lambda **kwargs: pytest.fail("unexpected download")
    )
    assert module.download_muscriptor_model(size) == (weights, config)
    config.write_bytes(b"corrupt")
    with pytest.raises(RuntimeError, match="config.json"):
        module.download_muscriptor_model(size)


def test_gated_preflight_skips_network_for_complete_cached_models(monkeypatch):
    messages = []

    monkeypatch.setattr(
        muscriptor_downloader,
        "get_cached_muscriptor_paths",
        lambda model_size, validate_hashes: (
            Path(f"/cache/{model_size}/model.safetensors"),
            Path(f"/cache/{model_size}/config.json"),
        ),
    )

    def unexpected_metadata_request(*args, **kwargs):
        raise AssertionError("complete caches must not trigger a gated network preflight")

    monkeypatch.setattr(
        huggingface_hub,
        "get_hf_file_metadata",
        unexpected_metadata_request,
    )

    muscriptor_downloader.preflight_muscriptor_download_access(printer=messages.append)

    assert len(messages) == 3
    assert all("完整本地缓存" in message for message in messages)


def test_gated_preflight_reports_every_required_repository(monkeypatch):
    monkeypatch.setattr(
        muscriptor_downloader,
        "get_cached_muscriptor_paths",
        lambda *args, **kwargs: (_ for _ in ()).throw(RuntimeError("not cached")),
    )

    def reject_metadata_request(*args, **kwargs):
        response = httpx.Response(403, request=httpx.Request("HEAD", "https://huggingface.co/"))
        raise GatedRepoError("gated", response=response)

    monkeypatch.setattr(
        huggingface_hub,
        "get_hf_file_metadata",
        reject_metadata_request,
    )

    with pytest.raises(RuntimeError, match="无法匿名全自动下载") as raised:
        muscriptor_downloader.preflight_muscriptor_download_access()

    error = str(raised.value)
    assert "命令行登录不能代替网页接受条款" in error
    assert "HF_TOKEN" in error
    for artifact in muscriptor_downloader.MUSCRIPTOR_ARTIFACTS.values():
        assert f"https://huggingface.co/{artifact.repo_id}" in error
