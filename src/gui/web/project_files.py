"""Publish verified project assets through Gradio's content-addressed cache."""

from pathlib import Path
from urllib.parse import quote


def cache_project_file(path: str | Path) -> str:
    from gradio.context import Context, LocalContext
    from gradio.processing_utils import save_file_to_cache

    source = Path(path)
    if not source.is_file():
        raise FileNotFoundError(source)
    blocks = LocalContext.blocks.get(None) or Context.root_block
    if blocks is None:
        raise RuntimeError("项目文件只能在当前 Gradio 应用中发布")
    # Gradio rejects Windows device namespaces in public file URLs. Keep the
    # verified original in the project and serve its cached, ordinary path.
    cached = save_file_to_cache(source, blocks.GRADIO_CACHE)
    blocks.temp_files.add(cached)
    return cached


def track_file_url(path: str | Path) -> str:
    """Return the Gradio ``/gradio_api/file=`` URL for one absolute audio path.

    Gradio 6 serves uploaded and generated files only under ``/gradio_api``;
    the legacy ``/file=`` route answers 404. The matching output root must be
    listed in ``demo.launch(allowed_paths=...)`` or Gradio refuses to serve
    the file. Forward slashes are enforced so the URL form is identical on
    every build platform.
    """
    posix_path = str(path).replace("\\", "/")
    return "/gradio_api/file=" + quote(posix_path, safe="/")


def gradio_allowed_paths(*roots: str | Path) -> list[str]:
    """Allow each output root in both native and Windows extended-path form.

    Gradio compares pathlib parents without equating the two Windows namespaces.
    Both entries refer to the same directory; no additional directory is exposed.
    """
    from src.projects.store import project_path

    paths = []
    for root in roots:
        extended = str(project_path(root))
        native = extended
        if native.startswith("\\\\?\\UNC\\"):
            native = "\\\\" + native[8:]
        elif native.startswith("\\\\?\\"):
            native = native[4:]
        for path in (native, extended):
            if path not in paths:
                paths.append(path)
    return paths
