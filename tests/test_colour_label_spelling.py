"""Settings and the Studios spell "Colour" one way in everything they show (operator, 16 Dec). Keys keep their names."""
from __future__ import annotations

import ast
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
_OLD = re.compile(r"\bColor(s|ed)?\b")


def _shown_strings(path: Path):
    """The string literals of ``path`` that are not docstrings."""
    tree = ast.parse(path.read_text(encoding="utf-8-sig"))
    documents = {id(node.body[0].value) for node in ast.walk(tree)
                 if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef))
                 and node.body and isinstance(node.body[0], ast.Expr)}
    for node in ast.walk(tree):
        if isinstance(node, ast.Constant) and isinstance(node.value, str) and id(node) not in documents:
            yield node.lineno, node.value


def test_no_label_or_picker_title_says_color():
    files = [*(ROOT / "ui").rglob("*.py"), *(ROOT / "core" / "settings").rglob("*.py"),
             ROOT / "rendering" / "transition_settings.py"]
    assert len(files) > 50
    old = [f"{path.relative_to(ROOT)}:{line}: {text[:80]!r}" for path in files for line, text in _shown_strings(path)
           if _OLD.search(text)]
    assert old == []


def test_no_studio_label_made_from_a_key_says_color():
    """A control without a row label is named after its key (``control_label``), and the keys say ``color``."""
    from core.settings.visualizer_mode_registry import VISUALIZER_MODE_IDS
    from core.settings.visualizer_mode_settings import mode_settings
    from ui.studio.schema import control_label

    labels = [(mode, control.key, control_label(control, f"{mode}_"))
              for mode in VISUALIZER_MODE_IDS for control in mode_settings(mode).controls if hasattr(control, "label")]
    assert labels and [row for row in labels if _OLD.search(row[2])] == []


def test_the_guard_sees_the_old_spelling(tmp_path):
    source = tmp_path / "tab.py"
    source.write_text('"""Text Color"""\nrow("Text Color:", key="text_color")\n', encoding="utf-8")
    assert [text for _line, text in _shown_strings(source) if _OLD.search(text)] == ["Text Color:"]
