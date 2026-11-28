"""Neon Lake's waves leave the water and the land by fading out, never by vanishing (N5.5, the terrain judder).

Operator, 21 Nov: on Preset 1 "terrain near the camera jumps up or down suddenly instead of moving smoothly". The
cause was the drawn records (``shockwave_event_records``): a wave was dropped outright at its lifetime, when the
land's ground roll (``basinGroundPulses``, decaying more slowly than the water's crest) still stood at an eighth of
its strength and had travelled just far enough to be under the camera; and dense music that kept more waves alive
than the old cap of 16 dropped them mid-life. The GPU test evaluates the production ``basinSurface`` verbatim.
"""
from __future__ import annotations

import numpy as np
import pytest

from rendering.gl_programs import shockwave_grid_program as waves
from rendering.gl_programs.shockwave_grid_program import (
    SHOCKWAVE_CAPACITY, SHOCKWAVE_LIFETIME, SHOCKWAVE_MIN_GAP, shockwave_event_records,
)

FRAME = 1.0 / 90.0       # the recorded takes' capture cadence: one logical frame


def _drawn_strength(age: float, strength: float = 1.0) -> float:
    records = shockwave_event_records(((age, 0.0, -1.2, strength),), 1.7)
    return records[0]["strength"] if records else 0.0


def test_a_drawn_wave_fades_out_and_is_never_dropped_while_it_shows():
    """Frame by frame through a wave's whole drawn life its record's strength changes by a small share at most (a
    drop at the lifetime took the whole of what was left in one frame), ends at zero, and is unchanged before the
    fade begins."""
    ages = np.arange(0.0, SHOCKWAVE_LIFETIME + 0.5, FRAME)
    drawn = np.asarray([_drawn_strength(float(age)) for age in ages])
    assert np.abs(np.diff(drawn)).max() < 0.05, float(np.abs(np.diff(drawn)).max())
    assert drawn[-1] == 0.0 and drawn[0] == 1.0
    early = ages < waves.SHOCKWAVE_FADE_OUT
    assert (drawn[early] == 1.0).all()


def test_every_wave_the_admission_gap_lets_live_is_drawn():
    """Waves admitted as densely as the loudest passage allows, filling a whole lifetime: every one is drawn (a cap
    below that count dropped mid-life waves whenever the music was dense)."""
    events = [(age, 0.0, -1.2, 1.0) for age in np.arange(0.0, SHOCKWAVE_LIFETIME, SHOCKWAVE_MIN_GAP)]
    assert len(shockwave_event_records(events, 1.7)) == len(events)
    assert SHOCKWAVE_CAPACITY <= waves.SHOCKWAVE_EVENT_RING     # the onset ring holds at least what is drawn


@pytest.mark.qt
def test_the_land_under_a_ground_roll_moves_smoothly_as_the_wave_leaves(qt_app):
    """One wave's ground roll (Pulses only) on level land, frame by frame from before its fade until after it is
    gone: the land never steps by more than a small share of the roll's own height there (the drop at the lifetime
    stepped by about all of it)."""
    from tests.test_neon_lake_reaction import _SurfaceProbe
    from tests.test_neon_terrain_smooth import _plain

    surface = _SurfaceProbe(_plain())
    try:
        rest = surface.draw(movement=0.0)[..., 0]
        land = surface.draw(movement=0.0)[..., 1] < 0.5
        frames = []
        for age in np.arange(SHOCKWAVE_LIFETIME - 1.0, SHOCKWAVE_LIFETIME + 0.2, FRAME):
            records = shockwave_event_records(((float(age), 0.0, -1.2, 1.0),), 1.7)
            events = [(r["age"], r["x"], r["z"], r["strength"]) for r in records]
            frames.append(surface.draw(events, movement=1.0, amounts=(0.0, 1.0, 0.0), bands=(0.0,) * 5)[..., 0])
    finally:
        surface.close()
    moved = np.asarray(frames)[:, land] - rest[land]
    roll = np.abs(moved).max()
    assert roll > 1e-3                                          # the roll does move the land in this window
    step = np.abs(np.diff(moved, axis=0)).max()
    assert step < 0.15 * roll, (step, roll)
    assert np.abs(moved[-1]).max() == 0.0                       # gone, and the land at rest
