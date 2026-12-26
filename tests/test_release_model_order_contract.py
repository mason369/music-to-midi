from pathlib import Path


def test_release_verifies_aggregate_assets_before_staging_and_packaging():
    workflow = Path(".github/workflows/release.yml").read_text(encoding="utf-8")
    assert workflow.index("python download_sota_models.py") < workflow.index(
        "python tools/validate_portable_model_assets.py"
    ) < workflow.index("pyinstaller MusicToMidi.spec")
    for retired in ("yourmt3", "miros", "audio-separator", "download_multistem_model"):
        assert retired not in workflow.lower()
