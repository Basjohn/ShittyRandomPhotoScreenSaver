"""Sphere's native record and settings (Current_Plan.md N5.3, "Sphere's port": worker record and settings).

The record (``sphere_native_schema``) carries what follows the frame and the settings (``sphere_values.settings_values``)
what the Settings and the card decide; between them they fill every native member of the frame block exactly once
(the five members Python patches between its layers once per layer: ``sphere_values.LAYERED_MEMBERS``; ``uRenderPass``
each native pass's constant, ``uTargetSize`` the core's ``u_target_px``). The byte-for-byte match against the Python
renderer's own blocks went with that renderer; what reaches the core is judged by the stored digests
(``native_record_identity.py --store compare``).

Negative controls: a member neither side fills is seen; a non-finite term is refused.
"""
from __future__ import annotations

import dataclasses

import pytest

from core.visualizer_engine import sphere_native_schema as schema
from rendering.native import sphere_values as values
from tests.test_qtquick_extruded_spectrum import H, W
from tests.test_qtquick_extruded_spectrum import _snapshot as _any_snapshot

pytestmark = pytest.mark.qt

#: Python's members the native block fills otherwise: the core's own (``uMatrix``, ``uItemSize``), the passes'
#: constant (``uRenderPass``), the core's ``u_target_px`` (``uTargetSize``) and the wallpaper map in the window's
#: pixels (``uBackdropMap``: its own check below), and the content fade (``uFade``: the core's ``u_fade``, the card's
#: scene-faded content fade; layer L compares it).


def _snapshot(at: float | None = None, cohorts=None, **parameters):
    snapshot = _any_snapshot(mode="sphere", at=at, **parameters)
    if cohorts is not None:
        state = dataclasses.replace(snapshot.logical.mode_state, particle_cohorts=tuple(cohorts))
        snapshot = dataclasses.replace(snapshot, logical=dataclasses.replace(snapshot.logical, mode_state=state))
    return snapshot


def _cohorts(outtake: bool):
    from widgets.spotify_visualizer.render_state import SphereParticleCohort

    return [SphereParticleCohort(progress=0.2 + 0.15 * i, strength=0.8, density=0.9 - 0.1 * i, section=i, lane=3 - i,
                                 velocity_accent=0.3, vocal_bounce=0.25 * i, outtake=outtake and i % 2 == 0)
            for i in range(4)]


def _every_setting(snapshot) -> dict:
    frame = values.card_frame(snapshot.presentation, viewport=(0, 0, W, H))
    return values.settings_values(snapshot.logical.mode_state.parameters, snapshot.presentation, frame)


def _state_names() -> set[str]:
    return {name for name, _kind, _count in schema.MEMBER_ENTRIES}


def _check_filled(state_names, settings) -> None:
    sides = {}
    for name in values.native_fields():
        sides[name] = [side for side, names in (("record", state_names), ("settings", settings)) if name in names]
    unfilled = sorted(name for name, filled in sides.items() if not filled)
    twice = sorted(name for name, filled in sides.items() if len(filled) > 1)
    assert not unfilled, f"no side fills {unfilled}"
    assert not twice, f"both sides fill {twice}"


def test_the_record_and_the_settings_fill_every_member_once():
    _check_filled(_state_names(), _every_setting(_snapshot()))


def test_control_a_member_no_side_fills_is_seen():
    settings = dict(_every_setting(_snapshot()))
    settings.pop(values.layer_member_name("soft", "uVoxelScale"))
    with pytest.raises(AssertionError, match="no side fills"):
        _check_filled(_state_names(), settings)


def test_the_schema_is_a_runtime_schema_of_its_mode_and_round_trips():
    from core.visualizer_engine.native_schema import runtime_schemas, schema_for_mode

    assert schema_for_mode(schema.MODE_ID) is schema.SCHEMA
    assert schema.SCHEMA in runtime_schemas().values() or schema.MODE_ID in runtime_schemas()
    snapshot = _snapshot(cohorts=_cohorts(True), sphere_fade_incoming_blocks=True)
    decoded = schema.decode(schema.encode_drawn(snapshot))
    projected = schema.project(snapshot.logical, snapshot.presentation)
    assert decoded.keys() == projected.keys()
    for name, value in projected.items():
        assert decoded[name] == pytest.approx(value), name
    assert decoded["outtake"] == 1 and decoded["sphere_u_cohort_count"] == 4
    with pytest.raises(Exception):
        schema.encode(snapshot.logical)            # the shadow's offset is the card's


def test_the_outtake_draws_follow_fade_incoming_and_a_departing_cohort():
    for fade, outtake, expected in ((True, True, 1), (False, True, 0), (True, False, 0)):
        snapshot = _snapshot(cohorts=_cohorts(outtake), sphere_fade_incoming_blocks=fade)
        assert schema.decode(schema.encode_drawn(snapshot))["outtake"] == expected, (fade, outtake)


def test_every_whole_number_field_is_bounded_for_the_core():
    bounded = {name for name, _rule, _limit in schema.FIELD_CHECKS}
    whole = {name for name, kind, _count in (*schema.MEMBER_ENTRIES, *schema.RECORD_ENTRIES) if kind == "u32"}
    assert whole <= bounded, f"unbounded u32 fields: {sorted(whole - bounded)}"


def test_control_a_non_finite_term_is_refused(monkeypatch):
    from core.visualizer_engine.native_schema import NativeSchemaError

    real = values.state_values

    def poisoned(*args):
        members, fields = real(*args)
        members["uSizePulse"] = float("inf")
        return members, fields

    monkeypatch.setattr(values, "state_values", poisoned)
    with pytest.raises(NativeSchemaError, match="sphere_u_size_pulse is not 1 finite"):
        schema.encode_drawn(_snapshot())


# ------------------------------------------------------------------------------- against the Python renderer


def _passes(snapshot) -> set[str]:
    parameters, presentation = snapshot.logical.mode_state.parameters, snapshot.presentation
    layers = {"hero"}
    if values.shadow_shown(presentation, parameters):
        layers.add("shadow")
    if values.soft_shown(presentation, parameters):
        layers.add("soft")
    return layers


_SHADOW = dict(sphere_shadow_enabled=True, sphere_shadow_opacity=0.8, sphere_shadow_distance=1.2,
               sphere_shadow_size=1.15, sphere_light_direction="NW")
_SCENES = {
    "default": (lambda: _snapshot(at=2.5), None),
    "shadow, soft": (lambda: _snapshot(at=4.0, sphere_shadow_softness=0.3, **_SHADOW), {"hero", "soft", "shadow"}),
    "shadow, hard": (lambda: _snapshot(at=4.0, sphere_shadow_softness=0.0, **_SHADOW), {"hero", "shadow"}),
    "shadow off": (lambda: _snapshot(sphere_shadow_enabled=False), {"hero"}),
    "outtake cohorts, soft shadow": (lambda: _snapshot(at=6.0, cohorts=_cohorts(True), sphere_fade_incoming_blocks=True,
                                                       sphere_shadow_softness=0.45, **_SHADOW),
                                     {"hero", "soft", "shadow"}),
    "intake cohorts": (lambda: _snapshot(at=6.0, cohorts=_cohorts(False), sphere_fade_incoming_blocks=False),
                       None),
    "rainbow, cel, depth, reverse spin": (lambda: _snapshot(
        at=11.0, sphere_taste_the_rainbow_enabled=True, sphere_taste_the_rainbow_surfaces=True,
        sphere_taste_the_rainbow_edges=True, sphere_taste_the_rainbow_speed=0.4, sphere_cel_shading=True,
        sphere_depth_shading_enabled=True, sphere_depth_shading_strength=0.7, sphere_spin_direction="Reverse",
        sphere_shadow_enabled=False), {"hero"}),
    "rainbow off with its sub-switches on, Y clockwise": (lambda: _snapshot(
        at=3.0, sphere_taste_the_rainbow_enabled=False, sphere_taste_the_rainbow_surfaces=True,
        sphere_taste_the_rainbow_edges=True, sphere_depth_shading_enabled=False, sphere_spin_direction="Y Clockwise",
        sphere_shadow_enabled=False), {"hero"}),
    "turned and tilted, light right": (lambda: _snapshot(
        at=7.0, sphere_turn=0.4, sphere_tilt=-0.3, sphere_spin_direction="Y Counterclockwise",
        sphere_light_direction="SE", sphere_shadow_softness=0.2,
        **{k: v for k, v in _SHADOW.items() if k != "sphere_light_direction"}), {"hero", "soft", "shadow"}),
}


def _window_settings(window_pixels: tuple[int, int]) -> dict:
    """The route's settings in a window of ``window_pixels``: the route's own card handed to the settings function."""
    from types import SimpleNamespace

    from rendering.native.composite import composite_geometry, window_pixel_ratio
    from rendering.quick.visualizer.native_route import NativeVisualizerRoute

    window = tuple(float(v) for v in window_pixels)
    snapshot = _snapshot(at=5.0, sphere_mirror=1.0)
    presentation = snapshot.presentation
    geometry = composite_geometry(presentation, quad_aligned=True, pixel_ratio=window_pixel_ratio(window, window_pixels))
    route = NativeVisualizerRoute(None, SimpleNamespace())
    card = route.card(presentation, SimpleNamespace(presentation=presentation), geometry, (window, window_pixels))
    return values.settings(snapshot, card)


def test_the_wallpaper_map_spans_the_window_not_the_card():
    """Python's frame is the window's (``frame.viewport``): Mirror Cubes' wallpaper spans the window. The route's
    settings read the window from its card (``window_pixels``), as Extruded Spectrum's do."""
    window = (W + 412, H + 306)
    settings = _window_settings(window)
    assert tuple(settings[values.member_name("uBackdropMap")]) == (0.0, 0.0, float(window[0]), float(window[1]))


