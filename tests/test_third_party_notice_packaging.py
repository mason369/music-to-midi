from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _read(relative_path: str) -> str:
    return (ROOT / relative_path).read_text(encoding="utf-8")


def test_zfturbo_mit_notice_is_present_and_attributed():
    notice = _read("THIRD_PARTY_NOTICES.md")
    assert "ZFTurbo/Music-Source-Separation-Training" in notice
    assert "Roman Solovyev" in notice
    assert "MIT License" in notice
    assert "Permission is hereby granted" in notice


def test_notice_is_in_pyinstaller_space_and_portable_release_outputs():
    spec = _read("MusicToMidi.spec")
    portable = _read("build_portable.ps1")
    sync = _read(".github/workflows/sync_to_hf.yml")
    build = _read(".github/workflows/build.yml")
    release = _read(".github/workflows/release.yml")

    assert "('THIRD_PARTY_NOTICES.md', '.')" in spec
    assert '"THIRD_PARTY_NOTICES.md"' in portable
    assert "cp THIRD_PARTY_NOTICES.md" in sync
    assert "THIRD_PARTY_NOTICES.md" in release
    assert "portable artifacts are release-only" in build
    assert "actions/upload-artifact" not in build


def test_musescore_runtime_is_pinned_staged_and_license_recorded():
    notice = _read("THIRD_PARTY_NOTICES.md")
    spec = _read("MusicToMidi.spec")
    portable = _read("build_portable.ps1")
    release = _read(".github/workflows/release.yml")
    sync = _read(".github/workflows/sync_to_hf.yml")
    docker = _read("docker/backend.Dockerfile")

    assert "PORTABLE_COMPONENT: musescore_studio" in notice
    assert "4.7.6.261022093" in notice
    assert "GPL-3.0-only" in notice
    assert "5fcbd1f292270eca5c3867d56b767c31a173a155216a415f5caee22553f8e7a6" in notice
    assert "MUSIC_TO_MIDI_BUNDLE_MUSESCORE_DIR" in spec
    assert "resources/musescore" in spec
    assert "download_musescore_runtime.py" in portable
    assert "MUSIC_TO_MIDI_BUNDLE_MUSESCORE_DIR" in portable
    assert "download_musescore_runtime.py" in release
    assert "cp download_musescore_runtime.py" in sync
    assert "download_musescore_runtime.py" in docker


def test_notice_covers_every_bundled_model_family_with_pinned_provenance():
    notice = _read("THIRD_PARTY_NOTICES.md")

    for expected in (
        "mimbres/YourMT3",
        "5e66c1ea173a8186e0d20432b841d3180cc015b5",
        "pcunwa/BS-Roformer-Leap",
        "bs_roformer_leap_inst.ckpt",
        "noblebarkrr/mvsepless_resources",
        "TransKun default V2 and V2 Aug",
        "EleutherAI/aria-amt",
        "loubb/aria-midi",
        "piano-transcription-inference 0.0.6",
        "10.5281/zenodo.4034264",
        "amt-os/ai4m-miros",
        "minzwon/MusicFM",
        "audio-separator 0.44.1",
        "ONNX Runtime GPU 1.23.2",
        "PyTorch, torchaudio, and torchvision",
        "PyQt6",
        "FFmpeg/ffprobe",
        "MuScriptor/muscriptor-small",
        "8c127f603b807520fa465c838e9bfee8a91ada4e",
        "MuScriptor/muscriptor-medium",
        "f32236969308476e01fd3aae67357de5feb05a2d",
        "MuScriptor/muscriptor-large",
        "8809fdfbed2affa7ade94a7059e746e3880720e7",
    ):
        assert expected in notice


def test_machine_inventory_is_closed_over_every_current_portable_component():
    notice = _read("THIRD_PARTY_NOTICES.md")
    workflow = _read(".github/workflows/release.yml")
    rows = [line for line in notice.splitlines() if line.startswith("PORTABLE_COMPONENT: ")]
    component_ids = {line.split(" |", 1)[0].split(": ", 1)[1] for line in rows}
    expected_ids = {
        "zfturbo_adapted_source",
        "yourmt3_checkpoints",
        "yourmt3_patched_source",
        "leap_xe",
        "leap_instrumental",
        "bs_roformer_sw_fixed",
        "audio_separator",
        "transkun_source",
        "transkun_default_v2_weight",
        "transkun_v2_aug",
        "aria_amt_source",
        "aria_amt_checkpoint",
        "bytedance_inference",
        "bytedance_checkpoint",
        "miros_source",
        "musicfm_pretrained",
        "miros_finetuned",
        "muscriptor_source",
        "tsumugi_chords",
        "beat_this_runtime_and_final0",
        "muscriptor_small_checkpoint",
        "muscriptor_medium_checkpoint",
        "muscriptor_large_checkpoint",
        "musescore_general_soundfont",
        "musescore_studio",
        "fluidsynth_runtime",
        "pytorch_cuda_runtime",
        "onnxruntime_gpu",
        "pyqt6_runtime",
        "ffmpeg_runtime",
        "frozen_dependency_set",
    }

    assert component_ids == expected_ids
    assert len(rows) == len(component_ids)
    for row in rows:
        assert " | bundle=" in row
        assert " | artifact=" in row
        assert " | revision=" in row
        assert " | license=" in row
        assert row.endswith((" | status=VERIFIED", " | status=OWNER_ACCEPTED", " | status=BLOCKED"))
    for component_id in expected_ids:
        assert component_id in workflow
    assert "Portable license inventory count mismatch" in workflow
    assert "contains an unreviewed component ID" in workflow
    assert "Malformed portable license inventory row" in workflow


def test_release_gate_requires_verified_or_owner_accepted_components():
    notice = _read("THIRD_PARTY_NOTICES.md")
    workflow = _read(".github/workflows/release.yml")

    # Every undeclared artifact requires its own explicit maintainer record.
    assert "RELEASE_BLOCKER_UNRESOLVED_LICENSE:" not in notice
    assert "Distribution record (2026-09-12): maintainer mason369" in notice
    assert "artifact=checkpoint+config" in notice

    rows = [line for line in notice.splitlines() if line.startswith("PORTABLE_COMPONENT: ")]
    owner_accepted = {
        line.split(" |", 1)[0].split(": ", 1)[1]
        for line in rows
        if line.endswith(" | status=OWNER_ACCEPTED")
    }
    assert owner_accepted == {
        "leap_xe",
        "leap_instrumental",
        "bs_roformer_sw_fixed",
        "miros_source",
        "miros_finetuned",
    }

    for component_id in sorted(owner_accepted):
        assert f"OWNER_ACCEPTED_NOTICE: {component_id}" in notice

    blocked = {
        line.split(" |", 1)[0].split(": ", 1)[1]
        for line in rows
        if line.endswith(" | status=BLOCKED")
    }
    assert blocked == set()

    # Owner-accepted records keep full attribution and the takedown route.
    assert "undeclared upstream" in notice
    assert "issue tracker" in notice
    assert "No license" in notice or "no license file" in notice

    # Declared-license components carry their compliance records.
    assert "CC BY-NC-SA 4.0" in notice
    assert "GPL-3.0" in notice
    assert "NVIDIA CUDA" in notice
    assert "THIRD_PARTY_SBOM.txt" in notice
    assert "FFMPEG_BUILD_AUDIT.txt" in notice

    # The workflow enforces both statuses and the distribution-record check.
    assert "status=(VERIFIED|BLOCKED|OWNER_ACCEPTED)" in workflow
    assert '"| status=BLOCKED"' in workflow
    assert "OWNER_ACCEPTED_NOTICE: ${component_id}" in workflow
    assert 'grep -n "^RELEASE_BLOCKER_UNRESOLVED_LICENSE:"' in workflow
    assert "Portable release is forbidden until every marker is resolved" in workflow


def test_verified_license_claims_name_the_primary_upstream_declaration():
    notice = _read("THIRD_PARTY_NOTICES.md")

    assert "license: apache-2.0" in notice
    assert "license: mit" in notice
    assert "CC BY-NC-SA 4.0" in notice
    assert "CC BY 4.0" in notice
    assert "publicly accessible does not by itself grant redistribution rights" in notice
