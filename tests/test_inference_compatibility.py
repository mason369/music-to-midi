import tomllib

import pytest

from src.core.transkun_transcriber import _requires_inline_transkun, _transkun_inline
from src.utils import install_inference as installer


@pytest.mark.parametrize("version", ["2.7.0+cu128", "2.8.0", "2.11.0+xpu"])
def test_aria_wheel_uses_the_installed_accelerator_pair(monkeypatch, version):
    monkeypatch.setattr(installer.metadata, "version", lambda name: version)
    project = """[project]
name = "aria-amt"
version = "0.0.1"
dependencies = ["torch>=2.3", "torchaudio <= 2.5", "ariautils @ git+https://github.com/EleutherAI/aria-utils.git", "librosa"]
"""
    parsed = tomllib.loads(installer._configure("aria-amt", project))["project"]
    assert parsed["version"] == "0.0.1+mtm.1"
    assert parsed["dependencies"] == [
        f"torch=={version}",
        f"torchaudio=={version}",
        "ariautils==0.0.1",
        "librosa",
    ]
    monkeypatch.setattr(
        installer.metadata, "version", {"torch": version, "torchaudio": "2.5.0"}.get
    )
    with pytest.raises(RuntimeError, match="must match"):
        installer._configure("aria-amt", project)


def test_muscriptor_keeps_platform_marker_and_rejects_unexpected_upstream():
    project = """[project]
name = "muscriptor"
version = "0.4.0"
dependencies = ["numpy>=2 ; sys_platform != 'darwin' or platform_machine != 'x86_64'", "beat-this>=1.1"]
"""
    parsed = tomllib.loads(installer._configure("muscriptor", project))["project"]
    assert parsed["dependencies"] == [
        "numpy>=1.26.4,<2.5 ; sys_platform != 'darwin' or platform_machine != 'x86_64'",
        "beat-this>=1.1",
    ]
    with pytest.raises(RuntimeError, match="Unexpected upstream"):
        installer._configure("muscriptor", project.replace("numpy>=2", "numpy>=3"))


def test_installation_rejects_bad_source_before_extraction(tmp_path):
    (tmp_path / "aria-amt.zip").write_bytes(b"not the official revision")
    with pytest.raises(RuntimeError, match="SHA-256 mismatch"):
        installer._build("aria-amt", tmp_path, tmp_path)


def test_zerogpu_inline_transkun_streams_and_observes_cancellation(monkeypatch):
    monkeypatch.setenv("SPACES_ZERO_GPU", "true")
    assert _requires_inline_transkun()
    events = []

    def worker(path, sink):
        sink.put({"event": "notes"})
        sink.put({"ok": path})

    assert _transkun_inline(worker, ("song.mid",), lambda: None, events.append) == {
        "ok": "song.mid"
    }
    assert events == ["notes"]
    events.clear()

    def cancel():
        if events:
            raise InterruptedError

    with pytest.raises(InterruptedError):
        _transkun_inline(worker, ("song.mid",), cancel, events.append)


def test_inline_transkun_never_fabricates_success():
    with pytest.raises(RuntimeError, match="did not return"):
        _transkun_inline(lambda sink: None, (), lambda: None, None)
