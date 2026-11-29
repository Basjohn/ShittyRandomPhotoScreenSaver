"""Neon Lake's native record and settings (Current_Plan.md N5.5, "The port": worker record and settings).

The record (``shockwave_grid_native_schema``) carries what follows the frame and the settings
(``shockwave_grid_values.settings``) what the Settings and the card decide; between them they fill every member of
the three programs' blocks exactly once (the per-draw flips are the native passes' variants), and together they are
the Python renderer's own blocks: the producer to match is ``QuickShockwaveGridRenderer.render``, whose packed blocks
are captured at each draw and compared byte for byte.

Negative controls: a member neither side fills is seen; a state member taken as a setting is seen (the settings,
read from a quiet frame, then differ from the live frame's); a record that drops a frame term differs from the
renderer's packed block; a record outside its checks is refused.
"""
from __future__ import annotations

from dataclasses import replace

import numpy as np
import pytest

from core.visualizer_engine import shockwave_grid_native_schema as schema
from rendering.native import shockwave_grid_values as values
from tests.test_neon_lake_renderer import _snapshot


def _every_setting(snapshot) -> dict:
    """Every variant's settings (``settings_values``; the route's ``settings`` keeps the drawn variant's)."""
    return values.settings_values(snapshot.logical.mode_state.parameters, values.card_geometry(snapshot.presentation))


def _filled(state_names: set[str], settings: dict) -> dict[str, list[str]]:
    """Each program member's filling sides (``record``, ``settings``)."""
    out = {}
    for program in values.PROGRAMS:
        for member in values.block_members(program):
            name = values.member_name(program, member)
            out[name] = [side for side, names in (("record", state_names), ("settings", settings)) if name in names]
    return out


def _check_filled(state_names, settings) -> None:
    sides = _filled(set(state_names), settings)
    unfilled = sorted(name for name, filled in sides.items() if not filled)
    twice = sorted(name for name, filled in sides.items() if len(filled) > 1)
    assert not unfilled, f"no side fills {unfilled}"
    assert not twice, f"both sides fill {twice}"


def test_the_record_and_the_settings_fill_every_member_once():
    snapshot = _snapshot()
    _check_filled(schema.MEMBER_ENTRIES and {name for name, _k, _c in schema.MEMBER_ENTRIES},
                  _every_setting(snapshot))


def test_control_a_member_no_side_fills_is_seen():
    snapshot = _snapshot()
    settings = dict(_every_setting(snapshot))
    settings.pop(values.member_name("basin", "uWaterShine"))
    with pytest.raises(AssertionError, match="no side fills"):
        _check_filled({name for name, _k, _c in schema.MEMBER_ENTRIES}, settings)


def _moved(snapshot):
    """The same Settings later in the music: other bars, events, drives and time."""
    logical, state = snapshot.logical, snapshot.logical.mode_state
    state = replace(state, animation_time=float(state.animation_time) + 7.25,
                    events=((0.2, 0.3, 0.4, 0.9), (1.1, -0.5, 0.7, 0.6)),
                    terrain_bands=(0.3, 0.1, 0.6, 0.2, 0.5), terrain_phase=1.7, terrain_forms=(0.4, 0.2))
    common = replace(logical.common, bars=tuple(0.9 - 0.01 * i for i in range(len(logical.common.bars))))
    return replace(snapshot, logical=replace(logical, mode_state=state, common=common))


def _check_settings_frame_free(state_members) -> None:
    """Every member outside the state, from a live (moved) frame, is the quiet frame's: no frame state reaches the
    settings."""
    snapshot = _moved(_snapshot(shockwave_grid_sky_enabled=True, shockwave_grid_sun_enabled=True,
                                shockwave_grid_starscape_beat=True))
    geometry = values.card_geometry(snapshot.presentation)
    live = values._all_values(snapshot.logical, geometry)
    quiet = values._all_values(values.quiet_frame(snapshot.logical.mode_state.parameters), geometry)
    moved = sorted(f"{program}.{member}" for program in values.PROGRAMS for member in live[program]
                   if member not in state_members[program] and live[program][member] != quiet[program][member])
    assert not moved, f"frame state reaches the settings through {moved}"


def test_no_frame_state_reaches_the_settings():
    _check_settings_frame_free(values.STATE_MEMBERS)


def test_control_a_state_member_taken_as_a_setting_is_seen():
    misplaced = {**values.STATE_MEMBERS, "basin": values.STATE_MEMBERS["basin"] - {"uScroll"}}
    with pytest.raises(AssertionError, match="uScroll"):
        _check_settings_frame_free(misplaced)


def test_the_schema_is_a_runtime_schema_of_its_mode_and_round_trips():
    from core.visualizer_engine.native_schema import runtime_schemas

    assert schema.SCHEMA in runtime_schemas().values() or schema.MODE_ID in runtime_schemas()
    snapshot = _snapshot()
    payload = schema.encode_drawn(snapshot)
    decoded = schema.decode(payload)
    projected = schema.project(snapshot.logical, snapshot.presentation, values.card_geometry(snapshot.presentation))
    assert decoded["events"][:len(projected["events"])] == projected["events"]
    assert decoded["events_floats"] == projected["events_floats"] == 4 * len(snapshot.logical.mode_state.events)
    assert decoded["drawn"] == 1
    with pytest.raises(Exception):
        schema.encode(snapshot.logical)            # the camera is seen through the card


def test_every_whole_number_field_is_bounded_for_the_core():
    bounded = {name for name, _rule, _limit in schema.FIELD_CHECKS}
    whole = {name for name, kind, _count in (*schema.MEMBER_ENTRIES, *schema.RECORD_ENTRIES) if kind == "u32"}
    assert whole <= bounded, f"unbounded u32 fields: {sorted(whole - bounded)}"


def test_control_a_non_finite_term_is_refused(monkeypatch):
    from core.visualizer_engine.native_schema import NativeSchemaError

    real = values.state_values

    def poisoned(*args):
        members, fields = real(*args)
        members["basin"]["uScroll"] = float("inf")
        return members, fields

    monkeypatch.setattr(values, "state_values", poisoned)
    with pytest.raises(NativeSchemaError, match="basin_u_scroll is not 1 finite"):
        schema.encode_drawn(_snapshot())


# ------------------------------------------------------------------------------- against the Python renderer

def _python_form(program: str, filled: dict) -> dict:
    """``filled`` (the record's and the settings' numbers by member) in the renderer's value form: arrays as their
    std140 bytes (``_set_array``)."""
    out = {}
    for member, kind in values.block_members(program).items():
        value = filled[member]
        base, count = values.member_type(kind)
        if "[" in kind:
            width = values._NUMBERS[base]
            array = np.zeros((count, 4), np.float32)
            array[:, :width] = np.asarray(value, np.float32).reshape(count, width)
            value = array.tobytes()
        out[member] = value
    return out


def _native_members(snapshot) -> dict[str, dict]:
    """Each program's members by unprefixed name, from the decoded record and the settings."""
    decoded = schema.decode(schema.encode_drawn(snapshot))
    settings = _every_setting(snapshot)
    out = {}
    for program in values.PROGRAMS:
        filled = {}
        for member, kind in values.block_members(program).items():
            name = values.member_name(program, member)
            value = decoded[name] if name in decoded else settings[name]
            filled[member] = value
        out[program] = filled
    return out


@pytest.fixture
def target(qt_app):
    from rendering.quick.visualizer.render_host import QuickVisualizerRenderHost
    from tests.test_qtquick_extruded_spectrum import _Target

    capture, host = _Target(), QuickVisualizerRenderHost()
    try:
        yield capture, host
    finally:
        assert capture.capture.context.makeCurrent(capture.capture.surface)
        host.release_resources()
        capture.close()


def _python_blocks(capture, host, snapshot, monkeypatch) -> dict[str, tuple[dict, int]]:
    """The renderer's values at each program's last draw of a settled frame, and the marks' and the shaft source's
    draws (whether ``uPointPx`` and ``uShaftSpread`` were set this frame)."""
    from rendering.quick.visualizer.implementations import shockwave_grid as ng

    for _ in range(6):
        capture.render(host, snapshot)
    drawn: dict[str, tuple[dict, int]] = {}
    draw = ng.QuickShockwaveGridRenderer._draw

    def recording(self, key, program_values, mode, first, count):
        drawn[key] = (dict(program_values), int(program_values.get("uSkyPass", 0)))
        return draw(self, key, program_values, mode, first, count)

    with monkeypatch.context() as patch:
        patch.setattr(ng.QuickShockwaveGridRenderer, "_draw", recording)
        capture.render(host, snapshot)
    return drawn


#: Members whose renderer value is set only by a draw the frame may skip, or is in another clip space: the marks'
#: diameter (set with the marks), the shaft source's spread (set with that pass), the skyline's outline lift (two
#: pixels of the renderer's window; the native scene's clip space is the card's).
_DRAW_SCOPED = {"basin": ("uPointPx",), "sky": ("uShaftSpread",), "skyline": ("uOutlineLiftNdc",)}


def _check_blocks(python: dict, native: dict) -> None:
    from rendering.gl_programs.portable import pack_block

    differing = {}
    for program, (python_values, _sky_pass) in python.items():
        ours = _python_form(program, native[program])
        for member in (*values.VARIANT_MEMBERS, *_DRAW_SCOPED.get(program, ())):
            if member in python_values:
                ours[member] = python_values[member]
            else:
                ours.pop(member, None)             # never set this frame: both pack its initial value
        layout = values.block_layout(program)
        theirs = {**{m: v for m, v in python_values.items() if m in dict(layout.fields)}}
        for member in dict(layout.fields):
            if member not in ours and member in theirs:
                ours[member] = theirs[member]      # the core's own (uMatrix): the core fills it per pass
        if pack_block(layout, ours) != pack_block(layout, theirs):
            differing[program] = [m for m in values.block_members(program)
                                  if pack_block(layout, {**theirs, m: ours[m]}) != pack_block(layout, theirs)]
    assert not differing, f"the native values differ from the renderer's blocks: {differing}"


_SCENES = {
    "default": {},
    "sky, sun and rays": {"shockwave_grid_sky_enabled": True, "shockwave_grid_sun_enabled": True,
                          "shockwave_grid_sun_rays_enabled": True, "shockwave_grid_starscape_beat": True,
                          "shockwave_grid_glow": 0.8},
}


@pytest.mark.parametrize("scene", sorted(_SCENES))
def test_the_record_and_the_settings_are_the_python_renderers_blocks(target, monkeypatch, scene):
    capture, host = target
    snapshot = _snapshot(**_SCENES[scene])
    python = _python_blocks(capture, host, snapshot, monkeypatch)
    assert set(python) >= {"basin", "skyline"}
    _check_blocks(python, _native_members(snapshot))


def test_control_a_record_that_drops_a_frame_term_differs_from_the_renderer(target, monkeypatch):
    capture, host = target
    snapshot = _snapshot()
    python = _python_blocks(capture, host, snapshot, monkeypatch)
    native = _native_members(snapshot)
    native["basin"]["uScroll"] = 0.0
    with pytest.raises(AssertionError, match="uScroll"):
        _check_blocks(python, native)
