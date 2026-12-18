"""The Studio's brush box folds into one small button and opens again (operator, 18 Dec), through real clicks on the
shell; the brush stays active and keeps its settings either way."""
from __future__ import annotations

import pytest

from tests.test_studio_content_rotation import click, named, studio  # noqa: F401  (the shared hidden Studio)

pytestmark = pytest.mark.usefixtures("native_core")


def test_the_brush_box_folds_into_a_button_and_opens_again(studio):  # noqa: F811
    controller, surface, _draws = studio("shockwave_grid")
    controller.bridge.setBrushActive(True)
    controller.bridge.setBrushValue("mode", "Smooth")
    surface.pump(2)
    panel, column = named(surface, "brushPanel"), named(surface, "brushColumn")
    fold, open_ = named(surface, "brushPanelFold"), named(surface, "brushPanelOpen")
    assert panel.isVisible() and fold.isVisible() and not open_.isVisible()
    wide = panel.width()
    click(surface, fold)
    assert panel.width() < wide / 4 and open_.isVisible() and not fold.isVisible() and not column.isVisible()
    assert surface.host.root.hasActiveFocus()                            # B, Space, Esc and Ctrl+Z still reach it
    click(surface, open_)
    assert panel.width() == wide and fold.isVisible() and column.isVisible() and not open_.isVisible()
    assert surface.host.root.hasActiveFocus()
    assert "Smooth" in controller.bridge.brushState["modes"]
