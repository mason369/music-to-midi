from pathlib import Path


def test_readme_documents_bytedance_pedal_selection_guidance_and_model_class():
    readme = Path("README.md").read_text(encoding="utf-8")

    for expected in (
        "### ByteDance Pedal",
        "## 钢琴后端选择建议",
        "#### 当前已集成后端总览",
        "ByteDance Pedal | 钢琴专精 / 踏板感知",
        "#### 钢琴同类模型质量对比",
        "需要踏板 CC64",
        "踏板 onset F1",
        "96.72% / 91.86%",
        "TransKun V2",
        "Aria-AMT",
        "MuScriptor 属于多乐器后端",
        "钢琴专精模型对比",
        "piano_bytedance_pedal",
        "download_bytedance_piano_model.py",
    ):
        assert expected in readme


def test_english_readme_documents_bytedance_pedal_model_comparisons():
    readme = Path("docs/README.md").read_text(encoding="utf-8")

    for expected in (
        "### ByteDance Pedal",
        "## Piano Backend Selection Guide",
        "#### Integrated Backend Overview",
        "ByteDance Pedal | Piano-specialized / pedal-aware",
        "#### Piano Model Quality Comparison",
        "needs sustain pedal CC64",
        "pedal onset F1",
        "96.72% / 91.86%",
        "PIANO_TRANSKUN",
        "Aria-AMT",
        "MuScriptor is a multi-instrument backend",
        "piano_bytedance_pedal",
        "download_bytedance_piano_model.py",
    ):
        assert expected in readme


def test_readmes_match_current_processing_routes_and_packaged_paths():
    zh_readme = Path("README.md").read_text(encoding="utf-8")
    en_readme = Path("docs/README.md").read_text(encoding="utf-8")
    docs_zh_readme = Path("docs/README_zh.md").read_text(encoding="utf-8")
    space_readme = Path("space/README.md").read_text(encoding="utf-8")
    combined = "\n".join([zh_readme, en_readme, docs_zh_readme, space_readme])
    aligned_routes = "\n".join([zh_readme, space_readme])

    for expected in (
        "song_piano_aria.mid",
        "song_piano_transkun_v2_aug.mid",
        "MuScriptor Large / Medium / Small",
        "PIANO_TRANSKUN_V2_AUG",
        "download_transkun_v2_aug_model.py",
        "models/bytedance_piano",
        "MUSIC_TO_MIDI_BUNDLE_BYTEDANCE_PIANO_DIR",
    ):
        assert expected in aligned_routes

    for mode in (
        "SMART",
        "DETTATO",
        "PIANO_TRANSKUN",
        "PIANO_TRANSKUN_V2_AUG",
        "PIANO_ARIA_AMT",
        "PIANO_BYTEDANCE_PEDAL",
    ):
        assert mode in zh_readme

    for stale_route in (
        "VOCAL_SPLIT", "SIX_STEM_SPLIT", "download_miros_model.py", "download_yourmt3_model.py",
        "one full-mix multi-instrument transcription",
        "route notes to stem MIDI by GM family",
        "按 GM 乐器族分配到 stem MIDI",
        "RoFormer `vocal_rvc` / `karaoke`",
    ):
        assert stale_route not in aligned_routes

    for stale in (
        "song_piano_aria_amt.mid",
        "_piano_aria_amt.mid",
        "fast / balanced / best",
        "torch==2.4.0",
        "https://download.pytorch.org/whl/cu121",
        "https://download.pytorch.org/whl/cu118",
        "CUDA 11.8:",
        "首次使用会检查 checkpoint",
        "YourMT3+ 多乐器转写",
        "selected_stems_merged",
        "vocal_harmony_separator.py",
        "only selected stems are transcribed",
        "Experimental lead/harmony model download",
    ):
        assert stale not in combined
