import ast
import json
import re
import unittest
from pathlib import Path


class TestColabNotebookDependencies(unittest.TestCase):
    @staticmethod
    def _load_notebook_source_text():
        notebook_path = Path("colab_notebook.ipynb")
        notebook = json.loads(notebook_path.read_text(encoding="utf-8"))

        sources = []
        for cell in notebook.get("cells", []):
            if cell.get("cell_type") == "code":
                sources.append("".join(cell.get("source", [])))
        return "\n".join(sources)

    def test_colab_launches_the_shared_interface_with_the_same_output_guards(self):
        source = self._load_notebook_source_text()
        ast.parse(source)
        self.assertIn("from space import app as ui", source)
        self.assertIn("ui.demo.launch(", source)
        self.assertIn("allowed_paths=ui.gradio_allowed_paths(ui.SPACE_OUTPUT_INSTANCE)", source)
        self.assertIn("head=ui.muscriptor_result_head()", source)
        self.assertIn("ui.configure_uvicorn_websocket_protocol()", source)
        self.assertIn("share=True", source)
        self.assertNotIn("gr.Blocks(", source)

    def test_direct_inference_runtime(self):
        source = self._load_notebook_source_text()
        for dependency in ("beat-this==1.1.0", "rotary-embedding-torch==0.6.5",
                           "gradio==6.17.3", "preflight_muscriptor_download_access",
                           "Critical Colab runtime import failed", "Colab NumPy preserved"):
            self.assertIn(dependency, source)
        for retired in ("yourmt3", "miros", "audio-separator", "onnxruntime", "six_stem_split"):
            self.assertNotIn(retired, source.lower())

    def test_colab_pins_piano_backend_packages_and_verifies_aria_source(self):
        source_text = self._load_notebook_source_text()

        self.assertIn('"transkun==2.0.1"', source_text)
        self.assertIn('"ncls==0.0.68"', source_text)
        self.assertIn('"setuptools==80.10.2"', source_text)
        self.assertIn('"piano-transcription-inference==0.0.6"', source_text)
        self.assertIn("python -m src.utils.install_inference", source_text)
        self.assertIn("get_aria_amt_runtime_unavailable_reason", source_text)
        self.assertIn(
            "Aria-AMT source identity verified at " "a1ab73fc901d1759ec3bc173c146b3c6a3040261",
            source_text,
        )

    def test_existing_colab_checkout_must_be_clean_and_fast_forwarded_to_origin_master(self):
        source_text = self._load_notebook_source_text()

        self.assertIn('"status", "--porcelain"', source_text)
        self.assertIn("Existing /content/music-to-midi worktree is dirty", source_text)
        self.assertIn("git -C /content/music-to-midi pull --ff-only origin master", source_text)
        self.assertIn('"rev-parse", "HEAD"', source_text)
        self.assertIn('"rev-parse", "origin/master"', source_text)
        self.assertIn("if head_commit != origin_master_commit:", source_text)
        self.assertIn("Colab source identity mismatch", source_text)

    def test_notebook_preserves_preinstalled_torch_and_avoids_reinstall(self):
        source_text = self._load_notebook_source_text()
        package_block_match = re.search(
            r"packages = \[\n(?P<block>.*?)\n\]",
            source_text,
            flags=re.S,
        )
        self.assertIsNotNone(package_block_match)
        package_block = package_block_match.group("block")

        self.assertIn(
            "检测 Colab 预装 torch / NumPy 版本",
            source_text,
        )
        self.assertIn(
            'log(f"torch=={torch.__version__}")',
            source_text,
        )
        self.assertIn(
            'log(f"CUDA available: {torch.cuda.is_available()}, CUDA version: {torch.version.cuda}")',
            source_text,
        )
        self.assertNotIn('"torchaudio"', package_block)

    def test_pip_install_uses_shell_safe_quoting(self):
        source_text = self._load_notebook_source_text()
        self.assertIn("import shlex", source_text)
        self.assertIn(
            'quoted_packages = " ".join(shlex.quote(pkg) for pkg in packages)',
            source_text,
        )
        self.assertIn(
            'run_cmd("python -m pip install " + quoted_packages)',
            source_text,
        )

    def test_post_install_logs_torch_family_versions(self):
        source_text = self._load_notebook_source_text()
        self.assertIn(
            "关键包版本",
            source_text,
        )
        self.assertIn(
            'for module_name in ["torch", "torchaudio", "torchvision", "gradio", "huggingface_hub", "librosa"]:',
            source_text,
        )
        self.assertIn(
            "importlib.import_module(module_name)",
            source_text,
        )
        self.assertIn(
            'log(f"{module_name}=={version}")',
            source_text,
        )

if __name__ == "__main__":
    unittest.main()
