"""A change made in a Studio while a hit sounds: the step on screen runs again and hears that same hit's tick.

Operator, 24 Dec: "Caught a bug in Concrete Rain Studio when changing any setting and prevents changing to Preset 1 from 2 or
2 to 1." The hits are asked for by the last one heard. A tick run again asks after its own hits, which nobody had recorded,
and a mode of raw signals refuses to answer from an idle engine: the preview stopped there, and every later change failed on
the same instant.
"""
from __future__ import annotations

import dataclasses

import pytest

from ui.studio.replay_engine import RecordedEngineAnswers, encode_answer
from widgets.spotify_visualizer.transient_bus import MusicalOnset


def _onset(serial: int) -> MusicalOnset:
    return MusicalOnset(serial=serial, timestamp=0.01 * serial, kind="kick", strength=1.0, magnitude=2.0, loudness=0.5, presence=1.5)


def test_a_ticks_hits_are_answered_whichever_was_the_last_one_heard():
    class Idle:
        def get_onset_events(self, after_serial=0):
            raise RuntimeError("holds no sound to find a hit in")

        def get_musical_intensity(self):
            return 0.25

    view = RecordedEngineAnswers(Idle())
    view.serve({"get_onset_events[[4], []]": encode_answer((_onset(5), _onset(6)))})
    asked = {after: [one.serial for one in view.get_onset_events(after)] for after in (4, 5, 6, 9, 0)}
    assert asked == {4: [5, 6], 5: [6], 6: [], 9: [], 0: [5, 6]}
    assert view.unrecorded == 0 and view.get_musical_intensity() == 0.25 and view.unrecorded == 1
    view.serve({})                                   # a tick that asked for no hits: the engine's own refusal stands
    with pytest.raises(RuntimeError, match="holds no sound"):
        view.get_onset_events(0)


@pytest.mark.parametrize("mode", ("concrete_rain", "shockwave_grid"))
def test_every_instant_of_a_song_takes_a_change_and_another_preset(qt_app, mode):
    """At each tick a live change, the exact replay of it and back, as an edit, its release and an undo do."""
    from importlib import import_module

    from tests._visualizer_frozen_settings import frozen_visualizer_settings
    from ui.studio.registry import create_adapter
    from ui.studio.waveform_adapter import recordings_directory
    from ui.studio.waveform_recorded_inputs import studio_clips

    clips = studio_clips(recordings_directory())
    if not clips:
        pytest.skip("No shipped Studio clip in this checkout")
    worker, values = import_module(f"ui.studio.{mode}_recorded_inputs"), {**frozen_visualizer_settings(mode), "mode": mode}
    heard = worker.extract(clips[0].description, values, seconds=1.5)
    inputs = worker.to_inputs(heard, dataclasses.replace(clips[0], duration=float(heard["duration"])))
    evaluator = create_adapter(mode).create_evaluator()
    evaluator.add_recorded(inputs)
    evaluator.select(inputs.fixture.id)
    key = {"concrete_rain": "concrete_rain_haze", "shockwave_grid": "shockwave_grid_terrain_swell"}[mode]
    changed = [{**values, key: 0.1}, {**values, key: 0.9}]
    if mode == "concrete_rain":
        changed[1]["concrete_rain_street"] = "Alley"
    for tick in range(2, 134):
        at = tick / 90.0
        assert evaluator.evaluate(at, values) is not None
        for other in changed:
            for exact in (False, True):
                assert evaluator.evaluate(at, other, exact=exact) is not None
    assert evaluator.unrecorded_reads == 0
