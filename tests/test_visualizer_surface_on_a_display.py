"""What a display adds to the card of its Visualizer's surface the moment it is made, and what it must have said before
the card takes its first record. The display is the product's own scene, drawn by the core and shown to nobody."""
from __future__ import annotations

import pytest

SIZE = (900, 600)


@pytest.fixture
def host(qt_app):
    if qt_app.platformName().lower() != "windows":
        pytest.skip("the core's hidden host needs the Windows QPA")
    from tools.expanded_visualizer_evidence import HiddenDisplayHost

    made = HiddenDisplayHost(*SIZE, dpr=1.0)
    yield made
    made.close()


def _card():
    from core.settings.visualizer_mode_registry import get_visualizer_presentation_policy
    from tests._visualizer_presentation import resolve_presentation

    return resolve_presentation(policy=get_visualizer_presentation_policy("sphere"), display_size=SIZE,
                                outer_origin=(40.0, 40.0), viewport_extent=(420.0, 280.0))


@pytest.mark.qt
def test_a_first_record_that_fills_the_display_is_drawn_at_its_edges_at_once(host):
    """R-221: the shift is taken back from the card before what draws in it takes the record, which reads where it
    stands. Said after it, the first picture stood off the display's edge by the shift."""
    from PySide6.QtCore import QPointF

    from rendering.quick.auxiliary import QuickAuxiliaryState
    from widgets.spotify_visualizer.presentation_geometry import resolve_expanded_visualizer_presentation

    scene, shift = host.scene, (4, -3)
    assert scene.apply_auxiliary_state(QuickAuxiliaryState(
        screen_index=0, runtime_generation=host.window.runtime_generation, pixel_shift_enabled=True,
        pixel_shift_x=shift[0], pixel_shift_y=shift[1]))
    surface = scene.visualizer_surface
    item, stood, update = surface.attach(), [], surface.item.update

    def taken() -> None:
        at = item.parentItem().mapToScene(QPointF(0.0, 0.0))
        stood.append((at.x(), at.y()))
        update()

    item.update = taken
    surface.apply_presentation(resolve_expanded_visualizer_presentation(
        _card(), display_size=SIZE, dpr=1.0, display_style="borders_to_edge"))
    assert stood and set(stood) == {(0.0, 0.0)}
    surface.apply_presentation(_card())                                  # an ordinary card goes with the shift again
    place = surface.shell.parentItem().mapToScene(QPointF(0.0, 0.0))
    assert (place.x(), place.y()) == shift


@pytest.mark.qt
def test_a_card_first_made_while_edit_is_open_is_edits(host):
    """Edit has the wheel, the size and the glyphs' place of every card on its display, one that comes late too."""
    from rendering.custom_layout_session import CustomLayoutSession

    scene, surface = host.scene, host.scene.visualizer_surface
    scene.bind_custom_layout_session(CustomLayoutSession(), display_identity="here")
    surface.apply_presentation(_card())
    assert surface.shell.property("volumeWheelEnabled") is False
    assert surface.item._custom_layout_presentation_authority is True
    scene.clear_custom_layout_session()
    assert surface.shell.property("volumeWheelEnabled") is True
    assert surface.item._custom_layout_presentation_authority is False


@pytest.mark.qt
def test_a_new_card_is_given_what_already_stands_on_its_display(host):
    """The backdrop another card had made, PAUSED's dim as it is set, and the window that ends a held turn with it."""
    scene, watched = host.scene, []
    host.window.watch_plain_orbit_card = watched.append
    host.set_wallpaper((40, 60, 80, 255))
    assert scene.apply_context_menu_surface_material("glass") is True
    backdrop = scene.surface_backdrop_owner
    assert backdrop is not None
    scene.scene_root.setProperty("pausedDimOpacity", 0.3)
    shell = scene.visualizer_surface.attach() and scene.visualizer_surface.shell
    assert shell.property("cardSurfaceBackdrop") is backdrop.item
    assert watched == [shell]
    assert shell.property("quietDim") == pytest.approx(0.3)
    scene.scene_root.setProperty("pausedDimOpacity", 0.6)
    assert shell.property("quietDim") == pytest.approx(0.6)


def test_edit_opens_without_a_visualizer_that_has_no_record_and_says_so(monkeypatch):
    from types import SimpleNamespace

    from rendering.quick import custom_layout_owner as edit

    said = []
    monkeypatch.setattr(edit.logger, "warning", said.append)
    surface = SimpleNamespace(presentation=None)
    unit = SimpleNamespace(runtime=SimpleNamespace(scene_controller=SimpleNamespace(visualizer_surface=surface)))
    owner = SimpleNamespace(_visualizer_provider=lambda: (object(), unit))
    session = object()                                          # nothing is asked of it: it gets no item
    edit.QuickCustomLayoutOwner._admit_visualizer_item(owner, session, {}, {"one": SimpleNamespace(unit=unit)}, {})
    assert len(said) == 1 and "without the Visualizer" in said[0]


@pytest.mark.parametrize("material", ("glass", "normal"))
def test_the_look_of_a_display_gives_its_visualizer_the_cards_material(qt_app, material):
    from dataclasses import asdict
    from unittest.mock import Mock

    from core.settings.models import ShadowSettings
    from rendering.quick.display_look import apply_card_chrome

    scene = Mock()
    apply_card_chrome(scene, {"global": {"surface_material": material}}, asdict(ShadowSettings()))
    scene.visualizer_surface.set_material.assert_called_once()
    assert scene.visualizer_surface.set_material.call_args.args[0] == material
