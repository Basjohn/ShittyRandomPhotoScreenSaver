"""Neon Lake's native record and settings (Current_Plan.md N5.5, "The port": worker record and settings).

The record (``shockwave_grid_native_schema``) carries what follows the frame and the settings
(``shockwave_grid_values.settings``) what the Settings and the card decide; between them they fill every member of
the three programs' blocks exactly once (the per-draw flips are the native passes' variants). The byte-for-byte match
against the Python renderer's own blocks went with that renderer; what reaches the core is judged by the stored
digests (``native_record_identity.py --store compare``).

Negative controls: a member neither side fills is seen; a state member taken as a setting is seen (the settings,
read from a quiet frame, then differ from the live frame's); a record outside its checks is refused.
"""
from __future__ import annotations

from dataclasses import replace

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
                    terrain_bands=(0.3, 0.1, 0.6, 0.2, 0.5), terrain_phase=1.7, terrain_forms=(0.4, 0.2, 0.3),
                    terrain_trace=((0.3, 0.8), (0.9, 0.5)))
    common = replace(logical.common, bars=tuple(0.9 - 0.01 * i for i in range(len(logical.common.bars))))
    return replace(snapshot, logical=replace(logical, mode_state=state, common=common))


def _check_settings_frame_free(state_members) -> None:
    """Every member outside the state, from a live (moved) frame, is the quiet frame's: no frame state reaches the
    settings."""
    snapshot = _moved(_snapshot(shockwave_grid_sky_enabled=True, shockwave_grid_sun_enabled=True,
                                shockwave_grid_starscape_beat=True, shockwave_grid_sun_rays_enabled=True,
                                shockwave_grid_sun_rays_beams=1.0))
    geometry = values.card_geometry(snapshot.presentation)
    live = values._all_values(snapshot.logical, geometry)
    quiet = values._all_values(values.quiet_frame(snapshot.logical.mode_state.parameters), geometry)
    moved = sorted(f"{program}.{member}" for program in values.PROGRAMS for member in live[program]
                   if member not in state_members[program] and live[program][member] != quiet[program][member])
    assert not moved, f"frame state reaches the settings through {moved}"


def test_no_frame_state_reaches_the_settings():
    _check_settings_frame_free(values.STATE_MEMBERS)


def test_control_a_state_member_taken_as_a_setting_is_seen():
    misplaced = {**values.STATE_MEMBERS, "basin": values.STATE_MEMBERS["basin"] - {"uTime"}}
    with pytest.raises(AssertionError, match="uTime"):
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
        members["basin"]["uWaterReact"] = float("inf")
        return members, fields

    monkeypatch.setattr(values, "state_values", poisoned)
    with pytest.raises(NativeSchemaError, match="basin_u_water_react is not 1 finite"):
        schema.encode_drawn(_snapshot())


# ------------------------------------------------------------------------------- against the Python renderer


#: Members whose renderer value is set only by a draw the frame may skip, or is in another clip space: the marks'
#: diameter (set with the marks), the shaft source's spread (set with that pass), the skyline's outline lift (two
#: pixels of the renderer's window; the native scene's clip space is the card's).


