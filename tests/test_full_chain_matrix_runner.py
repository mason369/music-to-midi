from __future__ import annotations

from pathlib import Path


from tools import full_chain_matrix_runner as runner


def test_matrix_runner_forwards_explicit_model_variants(tmp_path: Path) -> None:
    config = runner.build_case_config(
        {
            "name": "variant",
            "mode": "smart",
            "backend": "muscriptor",
            "multi_model": "muscriptor",
            "muscriptor_model": "medium",
        },
        tmp_path,
    )

    assert config.muscriptor_model == "medium"
