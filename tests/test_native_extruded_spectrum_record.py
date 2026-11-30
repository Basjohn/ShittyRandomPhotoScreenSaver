"""Extruded Spectrum's native record and settings (Current_Plan.md N5.3, "The port, Extruded Spectrum first": worker
record and settings).

The record (``extruded_spectrum_native_schema``) carries what follows the frame and the settings
(``extruded_spectrum_values.settings_values``) what the Settings and the card decide; between them they fill every
member of the bar program's block exactly once (``uPass`` is each native pass's constant, ``uTargetSize`` the core's
``u_target_px``). The byte-for-byte match against the Python renderer's own blocks went with that renderer; what
reaches the core is judged by the stored digests (``native_record_identity.py --store compare``).

Negative controls: a member neither side fills is seen; a record outside its checks is refused; the card's smallest
viewport is not taken for the window's wallpaper map.
"""
from __future__ import annotations

import dataclasses

import pytest

from core.visualizer_engine import extruded_spectrum_native_schema as schema
from rendering.native import extruded_spectrum_values as values
from tests.test_qtquick_extruded_spectrum import _snapshot, _with_bar_alpha

pytestmark = pytest.mark.qt

#: Python's members the native block fills otherwise: the core's own (``uMatrix``), the passes' constant (``uPass``),
#: the core's ``u_target_px`` (``uTargetSize``) and the wallpaper map in the window's pixels (``uBackdropMap``: its
#: own check below).


def _every_setting(snapshot) -> dict:
    logical = snapshot.logical
    fill, border = values.style_colours(logical)
    return values.settings_values(logical.mode_state.parameters, values.card_geometry(snapshot.presentation),
                                  values._count(logical), fill, border)


def _state_names() -> set[str]:
    return {name for name, _kind, _count in schema.MEMBER_ENTRIES}


def _check_filled(state_names, settings) -> None:
    sides = {}
    for member in values.block_members():
        name = values.member_name(member)
        sides[name] = [side for side, names in (("record", state_names), ("settings", settings)) if name in names]
    unfilled = sorted(name for name, filled in sides.items() if not filled)
    twice = sorted(name for name, filled in sides.items() if len(filled) > 1)
    assert not unfilled, f"no side fills {unfilled}"
    assert not twice, f"both sides fill {twice}"


def test_the_record_and_the_settings_fill_every_member_once():
    _check_filled(_state_names(), _every_setting(_snapshot()))


def test_control_a_member_no_side_fills_is_seen():
    settings = dict(_every_setting(_snapshot()))
    settings.pop(values.member_name("uGloss"))
    with pytest.raises(AssertionError, match="no side fills"):
        _check_filled(_state_names(), settings)


def test_the_schema_is_a_runtime_schema_of_its_mode_and_round_trips():
    from core.visualizer_engine.native_schema import runtime_schemas, schema_for_mode

    assert schema_for_mode(schema.MODE_ID) is schema.SCHEMA
    assert schema.SCHEMA in runtime_schemas().values() or schema.MODE_ID in runtime_schemas()
    snapshot = _snapshot()
    decoded = schema.decode(schema.encode_drawn(snapshot))
    projected = schema.project(snapshot.logical, snapshot.presentation, values.card_geometry(snapshot.presentation))
    count = min(values.max_bars(), snapshot.logical.common.bar_count)
    assert decoded["bars"][:len(projected["bars"])] == projected["bars"]
    assert decoded["bars_floats"] == 3 * count and decoded["bars_u_bar_count"] == count
    assert decoded["drawn"] == 1 and decoded["bar_instances"] == count
    with pytest.raises(Exception):
        schema.encode(snapshot.logical)            # the bar field is the card's


def test_every_whole_number_field_is_bounded_for_the_core():
    bounded = {name for name, _rule, _limit in schema.FIELD_CHECKS}
    whole = {name for name, kind, _count in (*schema.MEMBER_ENTRIES, *schema.RECORD_ENTRIES) if kind == "u32"}
    assert whole <= bounded, f"unbounded u32 fields: {sorted(whole - bounded)}"


def test_control_a_non_finite_term_is_refused(monkeypatch):
    from core.visualizer_engine.native_schema import NativeSchemaError

    real = values.state_values

    def poisoned(*args):
        members, fields = real(*args)
        members["uHueShift"] = float("inf")
        return members, fields

    monkeypatch.setattr(values, "state_values", poisoned)
    with pytest.raises(NativeSchemaError, match="bars_u_hue_shift is not 1 finite"):
        schema.encode_drawn(_snapshot())


def test_nothing_is_drawn_when_the_content_has_faded_out_or_there_are_no_bars():
    snapshot = _snapshot()
    faded = dataclasses.replace(snapshot, presentation=dataclasses.replace(snapshot.presentation, content_fade=0.0))
    assert schema.decode(schema.encode_drawn(faded))["drawn"] == 0
    common = dataclasses.replace(snapshot.logical.common, bar_count=0)
    none = dataclasses.replace(snapshot, logical=dataclasses.replace(snapshot.logical, common=common))
    assert schema.decode(schema.encode_drawn(none))["drawn"] == 0


def test_nothing_is_drawn_and_no_instance_counted_when_nothing_of_a_bar_shows():
    """Python's frame reaches its draws but makes none (no fill, no edges, no reflection, no ghost): the record skips
    every pass and counts no instance; the wallpaper is still stepped there, as Python's is."""
    from tests.test_qtquick_extruded_spectrum import _with_bar_alpha

    invisible = _with_bar_alpha(_snapshot(extruded_spectrum_colouring="Bar Colours", extruded_spectrum_reflection=0.0,
                                          spectrum_ghosting_enabled=False), fill_alpha=0, border_alpha=0)
    decoded = schema.decode(schema.encode_drawn(invisible))
    assert (decoded["drawn"], decoded["bar_instances"]) == (0, 0)
    # Control: the same bars with an opaque fill are drawn, every bar an instance.
    shown = _with_bar_alpha(_snapshot(extruded_spectrum_colouring="Bar Colours", extruded_spectrum_reflection=0.0,
                                      spectrum_ghosting_enabled=False), fill_alpha=255, border_alpha=0)
    decoded = schema.decode(schema.encode_drawn(shown))
    assert decoded["drawn"] == 1 and decoded["bar_instances"] == decoded["bars_u_bar_count"] > 0


# ------------------------------------------------------------------------------- against the Python renderer


def _turned(snapshot, quarters: int):
    """The card turned by ``quarters`` (its content's aspect turned with it)."""
    presentation = snapshot.presentation
    width, height = presentation.viewport_extent
    aspect = height / width if quarters & 1 else width / height
    return dataclasses.replace(snapshot, presentation=dataclasses.replace(
        presentation, content_rotation_quarters=quarters, current_aspect_ratio=aspect))


def _window_cases(window_pixels: tuple[int, int]) -> list[tuple[dict, dict, tuple]]:
    """(the route's settings in a window of ``window_pixels``, the settings of the card's smallest viewport, the
    renderer's oriented viewport in that window) for an unturned and a quarter-turned card: the route's own card
    (``NativeVisualizerRoute.card``) handed to the mode's settings function, as ``_sync`` hands it."""
    from types import SimpleNamespace

    from rendering.native.composite import composite_geometry, window_pixel_ratio
    from rendering.quick.scene3d.frame import orient_visualizer_scene_frame
    from rendering.quick.visualizer.framed_view import drawn_card_frame
    from rendering.quick.visualizer.native_route import NativeVisualizerRoute

    window = tuple(float(v) for v in window_pixels)
    cases = []
    for quarters in (0, 1):
        snapshot = _turned(_snapshot(at=5.0, extruded_spectrum_face_mirror=1.0), quarters)
        presentation = snapshot.presentation
        geometry = composite_geometry(presentation, quad_aligned=True,
                                      pixel_ratio=window_pixel_ratio(window, window_pixels))
        route = NativeVisualizerRoute(None, SimpleNamespace())
        card = route.card(presentation, SimpleNamespace(presentation=presentation), geometry, (window, window_pixels))
        logical = snapshot.logical
        fill, border = values.style_colours(logical)
        smallest = values.settings_values(logical.mode_state.parameters, values.drawn_geometry(presentation),
                                          values._count(logical), fill, border)
        frame = orient_visualizer_scene_frame(drawn_card_frame(presentation, viewport=(0, 0, *window_pixels)))
        cases.append((values.settings(snapshot, card), smallest, tuple(float(v) for v in frame.viewport)))
    return cases


def _check_window_map(settings: dict, viewport: tuple) -> None:
    ours = tuple(settings[values.member_name("uBackdropMap")])
    assert ours == viewport, f"the native map {ours} is not the renderer's window viewport {viewport}"


def test_the_wallpaper_map_spans_the_window_not_the_card():
    """The Python renderer's frame is the window's (``frame.viewport``, Quick's framebuffer): Mirror Faces' wallpaper
    spans the window. The route's settings read the window from its card (``window_pixels``), so a card smaller than
    its window maps the wallpaper as Python does; every other setting is the card's alone."""
    from tests.test_qtquick_extruded_spectrum import H, W

    for settings, smallest, viewport in _window_cases((W + 412, H + 306)):
        _check_window_map(settings, viewport)
        name = values.member_name("uBackdropMap")
        assert {k: v for k, v in settings.items() if k != name} == {
            k: v for k, v in smallest.items() if k != name and k in settings}


def test_control_the_cards_smallest_viewport_is_not_the_windows_map():
    """The defect's control: the smallest viewport holding the card (the map before the window was read) maps the
    wallpaper across the faces several times faster than Python's, and is seen."""
    from tests.test_qtquick_extruded_spectrum import H, W

    for _settings, smallest, viewport in _window_cases((W + 412, H + 306)):
        with pytest.raises(AssertionError, match="not the renderer's window viewport"):
            _check_window_map(smallest, viewport)


