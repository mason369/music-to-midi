"""Pinned Dettato 2.0.1 assets. Only explicit preparation may access the Hub."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from tempfile import TemporaryDirectory

from src.utils.artifact_identity import validate_file_identity
from src.utils.runtime_paths import get_resource_path, get_runtime_data_dir


@dataclass(frozen=True)
class Stage:
    name: str
    revision: str
    config_size: int
    config_sha256: str
    weights_size: int
    weights_sha256: str

    @property
    def files(self):
        return (
            ("config.json", self.config_size, self.config_sha256),
            ("model.safetensors", self.weights_size, self.weights_sha256),
        )


STAGES = (
    Stage(
        "dettato",
        "a0d1e354d282c4ed458b83b287065587979b053e",
        915,
        "d56621d0485d9372c96a5a49279217bed7848b3a6c0290af44caf9f63facb0ff",
        61227952,
        "696d22c5341c6e3df1bdb5670cb7945b65aa36f06811dfa5dfe73dc06cd53be5",
    ),
    Stage(
        "dettato-evidence",
        "5633f28ee330a48bc31bdd3f9f98bb1a71206141",
        251,
        "5052292c6442556ffc86a849842b227f8a78a31580caa69b63057b2462c769cd",
        19731388,
        "25f06767a6ad72a9d409701b11ae500bd54622b3d7ddde8dd51152a148a3833a",
    ),
    Stage(
        "dettato-grouper",
        "5a94cea2329f53228d7bcf1fd6a9f8d9778cc75b",
        2229,
        "025e37426753b3b6b648d905d004bad94d4bce49f81511d7125fc37dd468e667",
        11603972,
        "4d46f18dc59201d4392b5ee31a3e0640ea89268cf1fa7b8b087dcd910193e07c",
    ),
    Stage(
        "dettato-drums",
        "97801f2328e32e4c87b12586aa81121f62cacacb",
        1539,
        "99e1e546a015c9527cde1e58d52e0a6f00ba41f375c685604abd54dd4a0b61e2",
        20195244,
        "fbdf6243f721dc2e445270671a9361104028d331b6b9d4641ce24102cdef9613",
    ),
)


def weights_root() -> Path:
    override = os.environ.get("DETTATO_WEIGHTS")
    if override:
        return Path(override).expanduser().resolve()
    bundled = get_resource_path("models/dettato")
    if bundled.is_dir():
        return bundled
    return get_runtime_data_dir() / "models" / "dettato"


def _validate_asset(path: Path, stage: Stage, size: int, digest: str) -> None:
    validate_file_identity(
        path,
        expected_size=size,
        expected_sha256=digest,
        label=f"Dettato {stage.name}/{path.name}",
    )


def validate_dettato_weights(root: Path | None = None) -> Path:
    root = root if root is not None else weights_root()
    for stage in STAGES:
        for filename, size, digest in stage.files:
            _validate_asset(root / stage.name / filename, stage, size, digest)
    return root


def download_dettato_model(*, printer=print) -> Path:
    """Repair pinned assets only during explicit preparation, never at inference."""

    root = weights_root()
    for stage in STAGES:
        for filename, size, digest in stage.files:
            path = root / stage.name / filename
            if path.is_file():
                try:
                    _validate_asset(path, stage, size, digest)
                except RuntimeError as exc:
                    printer(str(exc))
                else:
                    continue
            if path.is_symlink() or (path.exists() and not path.is_file()):
                raise RuntimeError(f"Dettato: cannot replace non-regular file: {path}")

            from huggingface_hub import hf_hub_download

            printer(f"Dettato: {stage.name}/{filename}")
            path.parent.mkdir(parents=True, exist_ok=True)
            # Keep downloads on the destination volume. Even a truncated response
            # or an interrupted retry must leave the previous file untouched.
            with TemporaryDirectory(dir=path.parent, prefix=".dettato-") as staging:
                hf_hub_download(
                    repo_id=f"kobimusic/{stage.name}",
                    filename=filename,
                    revision=stage.revision,
                    local_dir=staging,
                )
                candidate = Path(staging) / filename
                _validate_asset(candidate, stage, size, digest)
                candidate.replace(path)
    return root
