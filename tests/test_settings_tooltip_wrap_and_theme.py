"""Settings tooltips wrap to a readable block and follow the theme, on a dark and a light theme.

Defect (operator, 5 Dec 2026): the Borderless Settings button's tooltip was one unwrapped line running off the display
on an unthemed white box. A plain-text tooltip never wraps in Qt; ``shared_styles.wrapped_tooltip`` makes it rich text.
The real SettingsDialog runs in an offscreen subprocess (never a visible window); the tip window is read as pixels.
Subjects are one shipped dark and one shipped light theme chosen by ``settings_theme_is_light``; the expected colour is
the theme's own ``tooltip.surface``.
"""
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

pytestmark = pytest.mark.qt

ROOT = Path(__file__).resolve().parents[1]

_PROBE = r"""
import json, sys
from pathlib import Path
from PySide6.QtCore import QPoint
from PySide6.QtGui import QImage
from PySide6.QtWidgets import QApplication, QToolTip
app = QApplication(["tooltip-probe"]); app.setStyle("windows11")
assert app.platformName() == "offscreen"
from core.animation import AnimationManager
from core.settings.settings_manager import SettingsManager
from ui.settings_dialog import SettingsDialog
from ui.settings_theme_catalog import build_settings_theme_catalog
from ui.theme_semantics import settings_theme_is_light

root = Path(sys.argv[1]); tmp = Path(sys.argv[2])
catalog = build_settings_theme_catalog(root / "themes")


def pump():
    for _ in range(8):
        app.processEvents()


def pick(light):
    return next(e for e in catalog.entries if e.source_path is not None and settings_theme_is_light(e.theme) == light)


results = {}
for light in (False, True):
    entry = pick(light)
    settings = SettingsManager(application=f"tooltipprobe{int(light)}", storage_base_dir=tmp / f"profile{int(light)}")
    settings.set("sources.folders", [str(tmp)])
    settings.set("ui.last_tab_key", "themes")
    settings.set("ui.settings_theme_selection", f"file:{entry.source_path.name}")
    dialog = SettingsDialog(settings, AnimationManager(), themes_directory=root / "themes")
    dialog.resize(1280, 760); dialog.show(); pump()
    dialog._switch_tab(dialog._tab_index_for_key("themes"), animate=False); pump()
    dialog.themes_tab._select_page(0); pump()
    button = dialog.themes_tab.borderless_settings_btn
    if len(sys.argv) > 3:   # the control: the same words as plain text
        import html, re
        button.setToolTip(html.unescape(re.sub("<[^>]+>", "", button.toolTip())))
    QToolTip.showText(button.mapToGlobal(QPoint(10, button.height())), button.toolTip(), button)
    pump()
    tip = next(w for w in QApplication.topLevelWidgets() if w.metaObject().className() == "QTipLabel" and w.isVisible())
    image = tip.grab().toImage().convertToFormat(QImage.Format.Format_ARGB32)
    surface = entry.theme.color("tooltip.surface")
    probe = image.pixelColor(image.width() - 5, image.height() // 2)
    results["light" if light else "dark"] = {
        "word_wrap": bool(tip.wordWrap()),
        "width": tip.width(), "height": tip.height(), "screen": app.primaryScreen().geometry().width(),
        "pixel": [probe.red(), probe.green(), probe.blue(), probe.alpha()],
        "surface": [surface.r, surface.g, surface.b, surface.a],
    }
    QToolTip.hideText(); pump()
    dialog.close()
print("RESULT " + json.dumps(results), flush=True)
os._exit(0)
"""


def _probe(tmp_path, *extra: str) -> dict:
    env = dict(os.environ, QT_QPA_PLATFORM="offscreen", QT_QPA_FONTDIR="C:/Windows/Fonts", PYTHONPATH=str(ROOT))
    completed = subprocess.run([sys.executable, "-c", _PROBE, str(ROOT), str(tmp_path), *extra], cwd=ROOT, env=env,
                               capture_output=True, text=True, timeout=240)
    line = next((l for l in completed.stdout.splitlines() if l.startswith("RESULT ")), None)
    assert line is not None, completed.stderr[-3000:]
    return json.loads(line[len("RESULT "):])


def test_the_borderless_tooltip_wraps_and_wears_the_theme(tmp_path) -> None:
    results = _probe(tmp_path)
    for polarity, tip in results.items():
        # Wrapped: a few lines of a readable block, narrower than the (unwrapped) single line it was.
        assert tip["height"] > 40, (polarity, tip)
        assert tip["width"] < 520, (polarity, tip)
        # Themed: the tip's body is the theme's own tooltip surface, not Qt's default pale yellow or white box.
        for got, want in zip(tip["pixel"][:3], tip["surface"][:3]):
            assert abs(got - want) <= 8, (polarity, tip)


def test_a_plain_text_tooltip_is_the_unwrapped_line_this_fixes(tmp_path) -> None:
    """Control: the same words as plain text make a wider tip than the wrapped block (the plain tip's width is left to
    Qt and the platform: on a wide display it is as wide as the screen allows; the wrapped block is fixed by us)."""
    wrapped = _probe(tmp_path / "wrapped")
    plain = _probe(tmp_path / "plain", "plain")
    for polarity in wrapped:
        assert wrapped[polarity]["word_wrap"] is True, (polarity, wrapped)
        assert plain[polarity]["width"] > wrapped[polarity]["width"], (polarity, plain, wrapped)
