"""A custom combo popup shows one rounded outline: the view's, never a framed container around it.

Qt's private popup container is a QFrame that the native style frames and fills (the Windows 11
style draws a StyledPanel). Left alone, its opaque rectangle shows around the view's rounded
border as a second, nested outline. The real SettingsDialog's 3D Visualizers selectors and a
font combo are opened in an offscreen subprocess (never a visible window) under the production
``windows11`` style, and the popup windows are read as pixels. No theme colour is asserted: only
that everything outside the view's own rounded border is see-through.
"""
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

pytestmark = pytest.mark.qt

_PROBE = r"""
import json, sys
from pathlib import Path
from PySide6.QtCore import QPoint, Qt
from PySide6.QtWidgets import QApplication, QVBoxLayout, QWidget
app = QApplication(["combo-popup-probe"]); app.setStyle("windows11")
assert app.platformName() == "offscreen"
from core.animation import AnimationManager
from core.settings.settings_manager import SettingsManager
from ui.settings_dialog import SettingsDialog
from ui.tabs import shared_styles
from ui.widgets import StyledComboBox, StyledFontComboBox


def pump():
    for _ in range(8):
        app.processEvents()


def measure(combo):
    combo.showPopup(); pump()
    view = combo.view(); container = view.parentWidget()
    assert container.inherits("QComboBoxPrivateContainer") and container.isVisible()
    image = container.grab().toImage()
    g = view.geometry()
    # Pixels the view does not cover, plus the view's own corners (outside its rounded border).
    outside = [(x, y) for y in range(image.height()) for x in range(image.width())
               if not g.contains(x, y)]
    corners = [(g.left(), g.top()), (g.right(), g.top()), (g.left(), g.bottom()), (g.right(), g.bottom())]
    alpha = lambda p: image.pixelColor(*p).alpha() if image.hasAlphaChannel() else 255
    mid_y = g.center().y()
    # Opaque runs on the middle row from the left edge to the first interior pixel.
    row = [alpha((x, mid_y)) for x in range(0, g.left() + 4)]
    result = {
        "frame_width": container.frameWidth(),
        "opaque_outside": sum(1 for p in outside if alpha(p) > 0),
        "outside": len(outside),
        "opaque_corners": sum(1 for p in corners if alpha(p) > 0),
        "row": row,
        # The popup window must not get the native Windows drop shadow (a square frame beside the rounded list),
        # and the outline is one painted overlay over the view.
        "no_native_shadow": bool(container.windowFlags() & Qt.WindowType.NoDropShadowWindowHint),
        # Without the frameless flag the real window keeps an opaque backing: black squares outside the rounded
        # list (seen on Display 1, 5 Dec; an offscreen grab cannot show it, so the flag itself is checked).
        "frameless": bool(container.windowFlags() & Qt.WindowType.FramelessWindowHint),
        "centre_alpha": alpha((g.center().x(), g.top() + 6)),
        "outlines": [c.metaObject().className() for c in view.children()].count("ComboPopupOutline"),
        "outline_covers_view": all(c.geometry() == view.rect() for c in view.children()
                                   if c.metaObject().className() == "ComboPopupOutline"),
    }
    combo.hidePopup(); pump()
    return result


# The test's tmp_path (argv[1]): pytest removes it; a never-deleted %TEMP% root leaked on every run.
settings = SettingsManager(application="combopopupprobe", storage_base_dir=Path(sys.argv[1]) / "profile")
settings.set("sources.folders", [str(Path(sys.argv[1]) / "images")])
dialog = SettingsDialog(settings, AnimationManager()); dialog.resize(1280, 900); dialog.show(); pump()
# The first Settings combo a user can open: each tab in turn, each of its section pills in turn (a page redesign
# moves combos between tabs and sections; the 3D Quality page of 19 Dec has none, which stranded a fixed lookup).
def first_visible_combo():
    for index in range(dialog.content_stack.count()):
        dialog._switch_tab(index, animate=False); pump()
        tab = dialog.content_stack.widget(index)
        for pill in (getattr(tab, "_section_buttons", None) or [None]):
            if pill is not None:
                pill.click(); pump()
            combos = [c for c in tab.findChildren(StyledComboBox) if c.isVisible()]
            if combos:
                return combos[0]
    return None
combo = first_visible_combo()
assert combo is not None, "no visible combo on any Settings tab or section"
results = {"settings": measure(combo)}

host = QWidget(); host.resize(420, 120); QVBoxLayout(host)
shared_styles.bind_shared_styles(host, "COMBOBOX_STYLE")
font_combo = StyledFontComboBox(size_variant="compact")
host.layout().addWidget(font_combo); host.show(); pump()
results["font"] = measure(font_combo)
print("RESULT " + json.dumps(results), flush=True)
import os; os._exit(0)  # skip Qt teardown; the answer is already out
"""


def _probe(tmp_path) -> dict:
    root = Path(__file__).resolve().parents[1]
    env = dict(os.environ, QT_QPA_PLATFORM="offscreen", QT_QPA_FONTDIR="C:/Windows/Fonts", PYTHONPATH=str(root))
    completed = subprocess.run([sys.executable, "-c", _PROBE, str(tmp_path)], cwd=root, env=env,
                               capture_output=True, text=True, timeout=240)
    line = next((l for l in completed.stdout.splitlines() if l.startswith("RESULT ")), None)
    assert line is not None, completed.stderr[-3000:]
    return json.loads(line[len("RESULT "):])


def test_custom_combo_popups_draw_one_rounded_outline(tmp_path):
    results = _probe(tmp_path)
    for name, popup in results.items():
        # The container contributes no frame and no fill: nothing outside the view is painted ...
        assert popup["frame_width"] == 0, (name, popup)
        assert popup["opaque_outside"] == 0, (name, popup)
        # ... and the view's own corners, outside its rounded border, stay see-through.
        assert popup["opaque_corners"] == 0, (name, popup)
        # From the window edge inward the first painted pixel is the view's own border: a single
        # transparent -> opaque step, with no opaque band (a second outline) in front of it.
        row = popup["row"]
        first = next(i for i, a in enumerate(row) if a > 0)
        assert all(a == 0 for a in row[:first]), (name, popup)
        # No native drop shadow around the rounded list; the outline is one painted overlay filling the view.
        assert popup["no_native_shadow"], (name, popup)
        # The window is see-through outside the list, so the list's own surface is solid: nothing backs it.
        assert popup["frameless"], (name, popup)
        assert popup["centre_alpha"] == 255, (name, popup)
        assert popup["outlines"] == 1 and popup["outline_covers_view"], (name, popup)


def test_the_popup_view_style_sheet_draws_no_border_colour_of_its_own():
    """The style sheet only reserves the border width (transparent); the outline is painted once, over the view.
    A coloured style-sheet border (what it was) is drawn as segments: thinner and uneven at the corners."""
    import re
    from ui.tabs import shared_styles

    view = shared_styles._build_combobox_popup_view_style()
    rule = next(block for block in view.split("}") if "QListView[customComboPopup='true']," in block)
    match = re.search(r"border:\s*(\d+(?:\.\d+)?)px\s+solid\s+([^;]+);", rule)
    assert match is not None, rule
    assert match.group(2).strip() == "transparent"
    field = shared_styles._build_combobox_style()
    field_widths = {float(w) for w in re.findall(r"\bborder:\s*(\d+(?:\.\d+)?)px\s+solid", field)}
    # The reserved width, the painted width and the field's own border width are one number.
    assert field_widths == {float(match.group(1))} == {float(shared_styles.COMBOBOX_BORDER_PX)}


@pytest.mark.parametrize("alpha", [0, 120, 255])
def test_the_list_is_the_themes_own_colour_whatever_its_density(alpha):
    """Nothing backs the list's window: blended with black, as it once was, a cream list came out grey."""
    import re
    from dataclasses import replace
    from ui.settings_theme_spec import DEFAULT_DARK_SETTINGS_THEME, Rgba
    from ui.tabs import shared_styles

    theme = replace(DEFAULT_DARK_SETTINGS_THEME, colors={
        **DEFAULT_DARK_SETTINGS_THEME.colors, "combo.popup.surface": Rgba(250, 248, 236, alpha)})
    rule = next(block for block in shared_styles._build_combobox_popup_view_style(theme).split("}")
                if "QListView[customComboPopup='true']," in block)
    fill = re.search(r"\bbackground-color:\s*([^;]+);", rule).group(1)
    assert [int(part) for part in re.findall(r"\d+", fill)][:3] == [250, 248, 236] and "rgba" not in fill


def test_the_outline_is_one_stroke_of_the_field_width_all_the_way_round():
    """Painted alone, the overlay covers exactly the area of a ring ``COMBOBOX_BORDER_PX`` wide: straight edges and
    corner arcs alike (a segmented border is thinner at the corners, so its coverage falls short)."""
    import math
    from PySide6.QtGui import QImage
    from PySide6.QtWidgets import QApplication, QWidget
    from core.settings.surface_borders import settings_corner_radius
    from ui.tabs import shared_styles
    from ui.widgets.styled_combo_box import ComboPopupOutline

    QApplication.instance() or QApplication([])
    view = QWidget()
    view.resize(220, 140)
    outline = ComboPopupOutline(view)
    image = QImage(view.size(), QImage.Format.Format_ARGB32)
    image.fill(0)
    outline.render(image)
    colour_alpha = max(1, max(image.pixelColor(x, y).alpha() for y in range(image.height())
                              for x in range(image.width())))
    coverage = sum(image.pixelColor(x, y).alpha() for y in range(image.height()) for x in range(image.width())) / colour_alpha

    def area(w, h, r):
        return w * h - (4.0 - math.pi) * r * r

    b = float(shared_styles.COMBOBOX_BORDER_PX)
    r = min(settings_corner_radius(ComboPopupOutline.BASE_RADIUS), 70.0)
    expected = area(220, 140, r) - area(220 - 2 * b, 140 - 2 * b, max(0.0, r - b))
    assert abs(coverage - expected) / expected < 0.03, (coverage, expected)
