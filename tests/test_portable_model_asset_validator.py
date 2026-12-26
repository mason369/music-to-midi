from __future__ import annotations

import hashlib
import re
from pathlib import Path

import pytest

from tools import validate_portable_model_assets as validator
from tools.stage_dettato_assets import stage_assets


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _write(root: Path, relative_path: Path | str, data: bytes) -> Path:
    path = root / relative_path
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    return path


def _patch_identity(monkeypatch, module, prefix: str, data: bytes) -> None:
    monkeypatch.setattr(module, f"{prefix}_SIZE", len(data))
    monkeypatch.setattr(module, f"{prefix}_SHA256", _sha256(data))


def _prepare_valid_assets(tmp_path: Path, monkeypatch) -> dict[str, object]:
    aria_amt_dir = tmp_path / "aria_amt"
    bytedance_piano_dir = tmp_path / "bytedance_piano"
    beat_this_dir = tmp_path / "beat_this"
    dettato_dir = tmp_path / "dettato"
    files: dict[str, Path] = {}

    aria_checkpoint = b"pinned-aria-checkpoint"
    files["aria"] = _write(
        aria_amt_dir, validator.aria_amt.ARIA_AMT_CHECKPOINT_NAME, aria_checkpoint
    )
    _patch_identity(monkeypatch, validator.aria_amt, "ARIA_AMT_CHECKPOINT", aria_checkpoint)

    bytedance_checkpoint = b"pinned-bytedance-checkpoint"
    files["bytedance"] = _write(
        bytedance_piano_dir,
        validator.bytedance_piano.BYTEDANCE_PIANO_CHECKPOINT_NAME,
        bytedance_checkpoint,
    )
    _patch_identity(
        monkeypatch,
        validator.bytedance_piano,
        "BYTEDANCE_PIANO_CHECKPOINT",
        bytedance_checkpoint,
    )

    beat_this_checkpoint = b"pinned-beat-this-final0"
    files["beat_this"] = _write(
        beat_this_dir,
        validator.beat_this.BEAT_THIS_CHECKPOINT_NAME,
        beat_this_checkpoint,
    )
    _patch_identity(
        monkeypatch,
        validator.beat_this,
        "BEAT_THIS_CHECKPOINT",
        beat_this_checkpoint,
    )

    stages = []
    for stage in validator.dettato.STAGES:
        config = stage.name.encode()
        weights = b"weights-" + config
        stages.append(
            validator.dettato.Stage(
                stage.name,
                stage.revision,
                len(config),
                _sha256(config),
                len(weights),
                _sha256(weights),
            )
        )
        for name, payload in (("config.json", config), ("model.safetensors", weights)):
            key = f"{stage.name}/{name}"
            files[key] = _write(dettato_dir, key, payload)
    monkeypatch.setattr(validator.dettato, "STAGES", tuple(stages))
    return {
        "aria_amt_dir": aria_amt_dir,
        "bytedance_piano_dir": bytedance_piano_dir,
        "beat_this_dir": beat_this_dir,
        "dettato_dir": dettato_dir,
        "files": files,
    }


def _validate(layout: dict[str, object]) -> dict[str, tuple[Path, ...]]:
    return validator.validate_portable_model_assets(
        aria_amt_dir=layout["aria_amt_dir"],
        bytedance_piano_dir=layout["bytedance_piano_dir"],
        beat_this_dir=layout["beat_this_dir"],
        dettato_dir=layout["dettato_dir"],
    )


def _mutate_without_changing_size(path: Path) -> None:
    payload = bytearray(path.read_bytes())
    assert payload
    payload[0] ^= 0xFF
    path.write_bytes(payload)


def test_validator_accepts_every_pinned_portable_asset(tmp_path, monkeypatch):
    layout = _prepare_valid_assets(tmp_path, monkeypatch)

    validated = _validate(layout)

    assert set(validated) == {
        "aria_amt",
        "bytedance_piano",
        "beat_this",
        "dettato",
    }
    assert len(validated["aria_amt"]) == 1
    assert len(validated["bytedance_piano"]) == 1
    assert len(validated["beat_this"]) == 1
    assert len(validated["dettato"]) == 8


@pytest.mark.parametrize("hardlink", [False, True])
def test_dettato_staging_is_offline_and_excludes_unrelated_files(tmp_path, monkeypatch, hardlink):
    layout = _prepare_valid_assets(tmp_path, monkeypatch)
    root = layout["dettato_dir"]
    _write(root, "dettato/.cache/download.log", b"local metadata")
    dest = tmp_path / "bundle"
    monkeypatch.setenv("DETTATO_WEIGHTS", str(root))
    stage_assets(dest, hardlink=hardlink)
    staged = list(p for p in dest.rglob("*") if p.is_file())
    assert len(staged) == 8
    for path in staged:
        assert path.samefile(root / path.relative_to(dest)) == hardlink

    # A stale staged hard link must not cause a write into a previous model.
    previous = _write(tmp_path, "previous", b"keep")
    stale = dest / "dettato" / "config.json"
    stale.unlink()
    stale.hardlink_to(previous)
    stage_assets(dest, source=root, hardlink=hardlink)
    assert previous.read_bytes() == b"keep"
    validator.dettato.validate_dettato_weights(dest)


@pytest.mark.parametrize("stage", [s.name for s in validator.dettato.STAGES])
@pytest.mark.parametrize("filename", ["config.json", "model.safetensors"])
def test_invalid_staged_dettato_never_uses_valid_cache(tmp_path, monkeypatch, stage, filename):
    layout = _prepare_valid_assets(tmp_path, monkeypatch)
    monkeypatch.setenv("DETTATO_WEIGHTS", str(layout["dettato_dir"]))
    bundle = tmp_path / "bundle"
    stage_assets(bundle)
    layout["dettato_dir"] = bundle
    asset = bundle / stage / filename
    _mutate_without_changing_size(asset)
    with pytest.raises(RuntimeError, match="SHA-256 mismatch"):
        _validate(layout)
    asset.unlink()
    with pytest.raises(RuntimeError, match="missing"):
        _validate(layout)


@pytest.mark.parametrize(
    ("asset_key", "expected_error"),
    [
        ("aria", "Aria-AMT checkpoint SHA-256 mismatch"),
        ("bytedance", "ByteDance Piano checkpoint SHA-256 mismatch"),
        ("beat_this", "Beat This final0 checkpoint SHA-256 mismatch"),
    ],
)
def test_validator_rejects_same_size_wrong_identity(
    tmp_path, monkeypatch, asset_key, expected_error
):
    layout = _prepare_valid_assets(tmp_path, monkeypatch)
    files = layout["files"]
    _mutate_without_changing_size(files[asset_key])

    with pytest.raises(RuntimeError, match=re.escape(expected_error)):
        _validate(layout)


def test_cli_returns_nonzero_and_reports_identity_failure(tmp_path, monkeypatch, capsys):
    layout = _prepare_valid_assets(tmp_path, monkeypatch)
    _mutate_without_changing_size(layout["files"]["aria"])

    exit_code = validator.main(
        [
            "--aria-amt-dir",
            str(layout["aria_amt_dir"]),
            "--bytedance-piano-dir",
            str(layout["bytedance_piano_dir"]),
            "--beat-this-dir",
            str(layout["beat_this_dir"]),
            "--dettato-dir",
            str(layout["dettato_dir"]),
            "--label",
            "test bundle",
        ]
    )

    assert exit_code == 1
    assert "[error] test bundle identity validation failed" in capsys.readouterr().err


def test_validator_rejects_missing_required_asset(tmp_path, monkeypatch):
    layout = _prepare_valid_assets(tmp_path, monkeypatch)
    layout["files"]["aria"].unlink()

    with pytest.raises(RuntimeError, match="Aria-AMT checkpoint is missing"):
        _validate(layout)


def test_validator_rejects_truncated_required_asset(tmp_path, monkeypatch):
    layout = _prepare_valid_assets(tmp_path, monkeypatch)
    checkpoint = layout["files"]["bytedance"]
    checkpoint.write_bytes(checkpoint.read_bytes()[:-1])

    with pytest.raises(RuntimeError, match="ByteDance Piano checkpoint size mismatch"):
        _validate(layout)


def _patch_valid_runtime_identities(monkeypatch, *, accelerator="cuda"):
    monkeypatch.setenv("MUSIC_TO_MIDI_ACCELERATOR", accelerator)
    versions = {
        "beat-this": "1.1.0",
        "dettato": "2.0.1",
    }
    monkeypatch.setattr(validator.metadata, "version", versions.__getitem__)
    monkeypatch.setattr(validator.importlib, "import_module", lambda _name: object())
    monkeypatch.setattr(validator.aria_amt, "get_aria_amt_runtime_unavailable_reason", lambda: "")
    monkeypatch.setattr(
        validator.bytedance_piano.ByteDancePianoTranscriber,
        "get_unavailable_reason",
        staticmethod(lambda: ""),
    )
    monkeypatch.setattr(
        validator.transkun.TranskunTranscriber,
        "get_unavailable_reason",
        staticmethod(lambda: ""),
    )
    monkeypatch.setattr(
        validator.transkun.TranskunTranscriber,
        "is_model_available",
        lambda _self: True,
    )
    monkeypatch.setattr(
        validator.musescore,
        "validate_pinned_musescore_distribution",
        lambda: Path("/verified/MuseScore4.exe"),
    )
    return versions


def test_runtime_validator_accepts_exact_pinned_packages_and_sources(monkeypatch):
    expected_versions = _patch_valid_runtime_identities(monkeypatch)

    identities = validator.validate_portable_runtime_identities()

    assert identities["beat-this"] == expected_versions["beat-this"]
    assert identities["aria-amt-source"] == validator.aria_amt.ARIA_AMT_SOURCE_REVISION
    assert identities["piano-transcription-inference"] == "0.0.6"
    assert identities["transkun"] == "2.0.1"
    assert identities["musescore-studio"] == validator.musescore.MUSESCORE_VERSION


def test_runtime_validator_accepts_exact_xpu_distribution(monkeypatch):
    expected_versions = _patch_valid_runtime_identities(monkeypatch, accelerator="xpu")

    identities = validator.validate_portable_runtime_identities()

    assert identities["beat-this"] == expected_versions["beat-this"]


def test_runtime_validator_rejects_unknown_accelerator(monkeypatch):
    monkeypatch.setenv("MUSIC_TO_MIDI_ACCELERATOR", "unknown")

    with pytest.raises(RuntimeError, match="Unsupported portable accelerator"):
        validator.validate_portable_runtime_identities()


@pytest.mark.parametrize("package_name", ["beat-this", "dettato"])
def test_runtime_validator_rejects_wrong_distribution_version(monkeypatch, package_name):
    versions = _patch_valid_runtime_identities(monkeypatch)
    versions[package_name] = "0.0.0-wrong"

    with pytest.raises(RuntimeError, match=f"version mismatch for {package_name}"):
        validator.validate_portable_runtime_identities()


@pytest.mark.parametrize("package_name", ["beat-this", "dettato"])
def test_runtime_validator_rejects_wrong_xpu_distribution_version(monkeypatch, package_name):
    versions = _patch_valid_runtime_identities(monkeypatch, accelerator="xpu")
    versions[package_name] = "0.0.0-wrong"

    with pytest.raises(RuntimeError, match=f"version mismatch for {package_name}"):
        validator.validate_portable_runtime_identities()


@pytest.mark.parametrize(
    ("runtime_name", "patch_target"),
    [
        ("Aria-AMT", "aria"),
        ("ByteDance Piano", "bytedance"),
        ("TransKun", "transkun"),
    ],
)
def test_runtime_validator_rejects_backend_source_or_package_mismatch(
    monkeypatch, runtime_name, patch_target
):
    _patch_valid_runtime_identities(monkeypatch)
    if patch_target == "aria":
        monkeypatch.setattr(
            validator.aria_amt,
            "get_aria_amt_runtime_unavailable_reason",
            lambda: "wrong direct_url revision",
        )
    elif patch_target == "bytedance":
        monkeypatch.setattr(
            validator.bytedance_piano.ByteDancePianoTranscriber,
            "get_unavailable_reason",
            staticmethod(lambda: "wrong package version"),
        )
    else:
        monkeypatch.setattr(
            validator.transkun.TranskunTranscriber,
            "get_unavailable_reason",
            staticmethod(lambda: "wrong package version"),
        )

    with pytest.raises(RuntimeError, match=f"{runtime_name} runtime identity"):
        validator.validate_portable_runtime_identities()


def test_runtime_validator_rejects_wrong_transkun_packaged_resources(monkeypatch):
    _patch_valid_runtime_identities(monkeypatch)
    monkeypatch.setattr(
        validator.transkun.TranskunTranscriber,
        "is_model_available",
        lambda _self: False,
    )

    with pytest.raises(RuntimeError, match="TransKun packaged V2 resources failed"):
        validator.validate_portable_runtime_identities()


def test_runtime_validator_rejects_invalid_musescore_distribution(monkeypatch):
    _patch_valid_runtime_identities(monkeypatch)
    monkeypatch.setattr(
        validator.musescore,
        "validate_pinned_musescore_distribution",
        lambda: (_ for _ in ()).throw(RuntimeError("MuseScore license mismatch")),
    )

    with pytest.raises(RuntimeError, match="MuseScore license mismatch"):
        validator.validate_portable_runtime_identities()


def test_build_portable_validates_source_and_staged_assets_before_packaging():
    script = (Path(__file__).resolve().parents[1] / "build_portable.ps1").read_text(
        encoding="utf-8"
    )

    source_check = script.index('-Label "portable source assets"')
    first_model_copy = script.index("Copy-Tree -Source $AriaAmtSource")
    staged_check = script.index('-Label "staged portable model assets"')
    last_model_copy = script.index("Copy-Tree -Source $BeatThisSource")
    pyinstaller = script.index("-m PyInstaller")

    assert source_check < first_model_copy
    assert last_model_copy < staged_check < pyinstaller
    assert script.count("tools\\validate_portable_model_assets.py") == 1
    assert "validate_transkun_v2_aug_model_files" in script

    source_block = script[source_check - 500 : source_check + 100]
    staged_block = script[staged_check - 500 : staged_check + 100]
    for source_name in (
        "$AriaAmtSource",
        "$ByteDancePianoSource",
        "$BeatThisSource",
        "$DettatoSource",
    ):
        assert source_name in source_block
    for bundle_name in (
        "$AriaAmtBundle",
        "$ByteDancePianoBundle",
        "$BeatThisBundle",
        "$DettatoBundle",
    ):
        assert bundle_name in staged_block

    repo_root = Path(__file__).resolve().parents[1]
    requirements = (repo_root / "requirements.txt").read_text(encoding="utf-8")
    assert f"dettato=={validator.DETTATO_VERSION}" in requirements.splitlines()
    assert "tools.stage_dettato_assets" in script
    assert "MUSIC_TO_MIDI_BUNDLE_DETTATO_DIR" in script
    release_workflow = (repo_root / ".github/workflows/release.yml").read_text(encoding="utf-8")
    assert "tests/test_portable_model_asset_validator.py" in release_workflow


def test_linux_release_validates_staged_assets_before_pyinstaller():
    release_workflow = (
        Path(__file__).resolve().parents[1] / ".github/workflows/release.yml"
    ).read_text(encoding="utf-8")

    staged_copy = release_workflow.index(
        'cp -al "$HOME/.music-to-midi/models/beat_this" "$BUILD_ASSET_ROOT/beat_this"'
    )
    staged_validation = release_workflow.index("python tools/validate_portable_model_assets.py")
    pyinstaller = release_workflow.index("pyinstaller MusicToMidi.spec")

    assert staged_copy < staged_validation < pyinstaller
    assert release_workflow.index("python -m tools.stage_dettato_assets") < staged_validation
    assert "MUSIC_TO_MIDI_BUNDLE_DETTATO_DIR" in release_workflow[staged_validation:pyinstaller]
    for argument in (
        '--aria-amt-dir "$BUILD_ASSET_ROOT/aria_amt"',
        '--bytedance-piano-dir "$BUILD_ASSET_ROOT/bytedance_piano"',
        '--beat-this-dir "$BUILD_ASSET_ROOT/beat_this"',
        '--dettato-dir "$BUILD_ASSET_ROOT/dettato"',
    ):
        assert argument in release_workflow
    assert "validate_transkun_v2_aug_model_files" in release_workflow[staged_validation:pyinstaller]


@pytest.mark.parametrize("accelerator", ["cuda", "xpu"])
@pytest.mark.parametrize("valid_selected_bundle", [True, False])
def test_runtime_validator_checks_selected_musescore_without_substituting_system_install(
    tmp_path, monkeypatch, accelerator, valid_selected_bundle
):
    _patch_valid_runtime_identities(monkeypatch, accelerator=accelerator)
    selected = tmp_path / "selected bundle" / "bin" / "MuseScore4.exe"
    checked = []

    def validate_selected(executable=None):
        checked.append(executable)
        assert executable == selected, "The explicitly selected bundle must be validated"
        if not valid_selected_bundle:
            raise RuntimeError("Selected MuseScore license mismatch")
        return selected

    monkeypatch.setattr(
        validator.musescore, "validate_pinned_musescore_distribution", validate_selected
    )
    if valid_selected_bundle:
        identities = validator.validate_portable_runtime_identities(musescore_executable=selected)
        assert identities["musescore-studio"] == validator.musescore.MUSESCORE_VERSION
    else:
        with pytest.raises(RuntimeError, match="Selected MuseScore license mismatch"):
            validator.validate_portable_runtime_identities(musescore_executable=selected)
    assert checked == [selected]


def test_cli_validates_the_explicit_musescore_executable(tmp_path, monkeypatch, capsys):
    layout = _prepare_valid_assets(tmp_path, monkeypatch)
    _patch_valid_runtime_identities(monkeypatch)
    selected = tmp_path / "staged distribution" / "AppRun"
    checked = []

    def validate_selected(executable=None):
        checked.append(executable)
        assert executable == selected
        return selected

    monkeypatch.setattr(
        validator.musescore, "validate_pinned_musescore_distribution", validate_selected
    )
    arguments = []
    for name in (
        "aria_amt_dir",
        "bytedance_piano_dir",
        "beat_this_dir",
        "dettato_dir",
    ):
        arguments.extend(["--" + name.replace("_", "-"), str(layout[name])])
    arguments.extend(["--musescore-executable", str(selected)])

    assert validator.main(arguments) == 0
    assert checked == [selected]
    assert "passed strict pinned identity validation" in capsys.readouterr().out


def test_portable_builds_bind_musescore_validation_to_the_selected_bundle():
    root = Path(__file__).resolve().parents[1]
    windows = (root / "build_portable.ps1").read_text(encoding="utf-8")
    function = windows.split("function Assert-PortableModelIdentities {", 1)[1].split(
        "function Remove-PathIfExists", 1
    )[0]
    assert "[string]$MuseScoreDir" in function
    assert '--musescore-executable (Join-Path $MuseScoreDir "bin\\MuseScore4.exe")' in function
    for stage in ("Source", "Bundle"):
        for asset in ("BeatThis", "Dettato", "MuseScore"):
            assert f"-{asset}Dir ${asset}{stage} `" in windows
    linux = (root / ".github/workflows/release.yml").read_text(encoding="utf-8")
    assert '--musescore-executable "$BUILD_ASSET_ROOT/musescore/AppRun"' in linux
