import os
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


def test_gui_source_does_not_use_web_only_font_variant_numeric_property():
    editor_source = Path("src/gui/widgets/muscriptor_result.py").read_text(
        encoding="utf-8"
    )
    assert "font-variant-numeric" not in editor_source

def test_main_window_statusbar_labels_use_dark_theme_text_color():
    from src.gui.theme import STATUS_LABEL_STYLE

    source = Path("src/gui/main_window.py").read_text(encoding="utf-8")

    assert "QStatusBar QLabel" in source
    assert "background: transparent;" in STATUS_LABEL_STYLE
    assert "color:" in STATUS_LABEL_STYLE
    assert "status_label_style = STATUS_LABEL_STYLE" in source
    assert "label.setStyleSheet(status_label_style)" in source


def test_main_window_dark_theme_has_global_text_color_fallbacks():
    source = Path("src/gui/main_window.py").read_text(encoding="utf-8")

    assert "QMainWindow QLabel" in source
    assert "QMainWindow QCheckBox" in source
    assert "QToolBar QLabel" in source
    assert "QStatusBar QLabel" in source
