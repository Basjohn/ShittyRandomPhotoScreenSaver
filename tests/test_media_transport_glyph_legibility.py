"""The Control Bar's glyphs read on any wallpaper (Docs/Architecture/Card_Surface_Materials.md 3.3).

On a material the bar shows the wallpaper through and has no text panel, so a pale glyph vanished over a bright one
(Black Marble, 22 Dec 2026). A glyph now brings its own ground where it does not read, and draws nothing where it does.
"""
from __future__ import annotations

import numpy
import pytest

from tests.test_card_surface_panels import _find, _flat, _media, _rect, material_scene  # noqa: F401

BUTTONS = ("mediaPreviousButton", "mediaPlayPauseButton", "mediaNextButton")
FLOOR = 3.0             # WCAG's bar for a graphic


def _all(root, name):
    found, pending = [], [root]
    while pending:
        node = pending.pop()
        pending.extend(node.childItems())
        if node.objectName() == name:
            found.append(node)
    return found


def _contrasts(scene) -> list[float]:
    """Each glyph's contrast at its drawn opacity, over the pixels the frame has under it (5th percentile)."""
    from tools.surface_material_capture import _relative_luminance

    root = scene.scene.root
    glyphs = [_all(_find(root, name), "mediaTransportGlyph")[0] for name in BUTTONS]
    scene.render(3)
    drawn = numpy.asarray(scene.read(), numpy.float64)
    for glyph in glyphs:
        glyph.setOpacity(0.0)
    scene.render(3)
    ground = numpy.asarray(scene.read(), numpy.float64)
    found = []
    for name, glyph in zip(BUTTONS, glyphs):
        glyph.setOpacity(1.0)
        ink, box = glyph.property("glyphColor"), _rect(glyph).toAlignedRect()
        alpha = ink.alphaF() * _find(root, name).opacity()
        rows, columns = slice(box.top(), box.bottom() + 1), slice(box.left(), box.right() + 1)
        under = ground[rows, columns, :3]
        over = alpha * numpy.array([ink.red(), ink.green(), ink.blue()]) + (1.0 - alpha) * under
        inked = numpy.abs(drawn[rows, columns, :3] - over).max(axis=2) <= 6.0
        assert inked.sum() > 20, (name, int(inked.sum()))
        light, dark = _relative_luminance(over[inked]), _relative_luminance(under[inked])
        contrast = (numpy.maximum(light, dark) + 0.05) / (numpy.minimum(light, dark) + 0.05)
        found.append(float(numpy.percentile(contrast, 5)))
    return found


@pytest.mark.parametrize("material", ["glass", "acrylic", "smoked"])
def test_every_glyph_reads_over_a_white_wallpaper(material_scene, tmp_path, material) -> None:  # noqa: F811
    scene = material_scene
    scene.set_wallpaper(_flat(900, 520, (255, 255, 255, 255), "white"))
    _media(scene, tmp_path)
    scene.set_material(material)
    assert min(_contrasts(scene)) >= FLOOR


def test_a_glyph_that_reads_already_keeps_every_pixel_of_the_bar(material_scene, tmp_path) -> None:  # noqa: F811
    scene = material_scene
    scene.set_wallpaper(_flat(900, 520, (12, 14, 20, 255), "dark"))
    _media(scene, tmp_path)
    scene.set_material("glass")
    scene.render(4)
    root = scene.scene.root
    box = _rect(_find(root, "mediaControlsRow")).toAlignedRect()

    def bar():
        scene.render(3)
        return numpy.asarray(scene.read())[box.top():box.bottom() + 1, box.left():box.right() + 1].copy()

    with_plates = bar()
    plates = _all(root, "materialGlyphPlate")
    assert len(plates) == len(BUTTONS) and all(plate.property("item") is not None for plate in plates)
    for plate in plates:
        plate.setProperty("glyphColor", "#00ffffff")                # nothing to read: no plate
    without = bar()
    assert all(plate.property("item") is None for plate in plates)
    assert numpy.array_equal(with_plates, without)


def test_no_plate_exists_on_normal_or_where_the_bar_has_its_own_panel(material_scene, tmp_path) -> None:  # noqa: F811
    scene = material_scene
    scene.set_wallpaper(_flat(900, 520, (255, 255, 255, 255), "white"))
    _media(scene, tmp_path)
    root = scene.scene.root
    plates = _all(root, "materialGlyphPlate")
    assert plates and all(plate.property("item") is None for plate in plates)
    scene.set_material("glass")
    scene.render(3)
    assert all(plate.property("item") is not None for plate in plates)
    _find(root, "mediaControlsRow").setProperty("materialGuard", True)
    scene.render(3)
    assert all(plate.property("item") is None for plate in plates)
