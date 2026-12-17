"""A held camera key reaches the engine worker, and flies there as it does here (R-303).

A framed mode's flight carries the ground the eye stays above as a function. Neon Lake's closes over its whole land,
which no process message can hold: the first camera key refused the view message, twice, and the worker was off for the
rest of the run. The flight now crosses without its floor and takes the receiving side's own. Every framed mode.
"""
from __future__ import annotations

import pickle
from types import SimpleNamespace

import pytest

from core.settings.framed_camera import spec_for_mode
from core.settings.visualizer_mode_registry import iter_visualizer_mode_descriptors
from tests._visualizer_frozen_settings import frozen_visualizer_settings
from widgets.spotify_visualizer import view_orbit
from widgets.spotify_visualizer.logical_edges import apply_presentation_inputs, presentation_inputs_snapshot

FRAMED = tuple(d.mode_id for d in iter_visualizer_mode_descriptors() if d.framed_camera)


def _state(mode: str):
    """One side's presentation state for ``mode``, as its controller configures it."""
    from core.settings.models import SpotifyVisualizerSettings
    from widgets.spotify_visualizer.config_applier import apply_presentation_vis_mode_kwargs
    from widgets.spotify_visualizer.presentation_state import install_default_presentation_state
    from widgets.spotify_visualizer.runtime_controller import VisualizerRuntimeController

    controller = VisualizerRuntimeController(runtime_generation=0, initial_mode=mode, engine_factory=lambda _n: None)
    install_default_presentation_state(controller.presentation_state)
    model = SpotifyVisualizerSettings.from_mapping({**frozen_visualizer_settings(mode), "mode": mode},
                                                   apply_preset_overlay=False, resolve_preset_indices=False)
    values = {key.removeprefix("widgets.spotify_visualizer."): value for key, value in model.to_dict().items()}
    apply_presentation_vis_mode_kwargs(controller.presentation_state,
                                       {key: value for key, value in values.items() if key.startswith(mode)})
    return SimpleNamespace(controller=controller, state=controller.presentation_state)


@pytest.mark.parametrize("mode", FRAMED)
def test_a_flight_crosses_and_flies_the_same_course(qt_app, mode):
    here, worker = _state(mode), _state(mode)
    view_orbit.set_framed_flight_rates(here.state, mode, 0.4, -0.3, 0.5, 1.0, 10.0)
    sent = presentation_inputs_snapshot(here.state, mode)
    flight = sent["_view_framed_flight_motion"]
    has_floor = flight.floor is not None
    assert has_floor == (spec_for_mode(mode).floor_hook != "")
    received = pickle.loads(pickle.dumps(sent))
    arrived = received["_view_framed_flight_motion"]
    assert arrived == flight
    if has_floor:                                        # forgetting this side's floor is loud, never a sunk eye
        with pytest.raises(RuntimeError, match="floor"):
            arrived.floor(0.0, 0.0)
    apply_presentation_inputs(worker.state, received)
    held = worker.state._view_framed_flight_motion
    for now in (10.0, 10.4, 11.5, 14.0):
        assert view_orbit.framed_flight_position(held, now) == pytest.approx(
            view_orbit.framed_flight_position(flight, now), abs=1e-9), (mode, now)
