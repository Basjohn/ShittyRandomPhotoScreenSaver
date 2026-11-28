"""A simulation reset inside one render activation never rewinds the drift step serial (R-266).

The capture resets its simulation when its (render identity, source identity) token changes or its clock steps back.
At the operator's Waveform Ribbon to Extruded Bubble switch (28 Nov 23:43:45) the activation's first frames were
captured before the audio source caught up; the catch-up reset the simulation, its drift log restarted at serial 1,
and the native route's projector (one per stream and activation) refused each record as "drift serial went backwards
within an activation" until the new steps passed the old ones: three failures and a fade-out.
"""
from __future__ import annotations

from types import SimpleNamespace

from core.visualizer_engine.extruded_bubble_native_schema import DriftRecordProjector
from widgets.spotify_visualizer.extruded_bubble_drift_log import STEP_INDEX, unpack_steps
from widgets.spotify_visualizer.extruded_bubble_frame_runtime import ExtrudedBubbleFrameRuntime
from widgets.spotify_visualizer.extruded_bubble_simulation import ExtrudedBubbleControls

_CONTROLS = ExtrudedBubbleControls(large_count=(2, 2), mid_count=(3, 3), bead_chains=(2., 3.), emission=(.2, .5),
                                   stream_path=(0., -1., 0., .2, 1., .1), emission_geometry='SCENE',
                                   drift=(.6, 1.), drift_chains=(1., 1.5), drift_snow=(1., 1.),
                                   drift_specks=(1., 1.), drift_direction='right', stream_speed=(.05, .2),
                                   collision_scope='off')


def _frame(state):
    """What the native route projects: the frame's source-free descriptors and its step window."""
    return SimpleNamespace(drift_families=tuple(f.render_descriptor for f in state.drift_families),
                           drift_steps=state.drift_steps, drift_knots=state.drift_knots)


def test_a_source_catch_up_reset_keeps_the_drift_serial_increasing_for_the_activations_projector():
    runtime = ExtrudedBubbleFrameRuntime(seed=11)
    projector = DriftRecordProjector(7, 3, 3)          # one per stream and activation, as ``DriftStream`` keeps them
    identity = (0, 3, 3)
    now = 100.0
    last_serials = {}
    # The activation's first frames: its audio source is still the previous activation's; then it catches up (the
    # token changes, the simulation resets) and the activation goes on.
    for source in [(2, 2)] * 30 + [(3, 3)] * 30:
        now += 1 / 60
        state = runtime.advance(onsets=(), now_ts=now, playing=True, identity=identity, source_identity=source,
                                controls=_CONTROLS, body_bands=(.6, .4, .3))
        if not state.drift_families:
            continue                                    # the projector checks no serial on a frame without drift
        projector.project(_frame(state))                # raised on the old code at the first frame after the reset
        last_serials.setdefault(source, []).append(int(unpack_steps(state.drift_steps)[-1, STEP_INDEX["serial"]]))
    before, after = last_serials.get((2, 2)), last_serials.get((3, 3))
    assert before and after, "drift is live on both sides of the reset"
    every = before + after
    assert every == sorted(set(every))                  # strictly increasing across the reset
