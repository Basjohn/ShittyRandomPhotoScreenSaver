"""The logical replay's activation deadlines are a hang guard only (20 Dec).

The replay runs on a logical clock, the owner's activation deadlines on the wall clock; on a loaded machine the 6 s
deadline fired inside a run that had not hung. ``replay_hang_deadline`` raises it for the replay and restores it.
"""
from __future__ import annotations

import inspect

import pytest

from tools.visualizer_replay import owner_worker_gate as gate
from widgets.spotify_visualizer import quick_display_visualizer_owner as owner_module


def test_the_replay_raises_the_deadline_to_a_hang_bound_and_restores_it():
    product = owner_module.visualizer_mode_change.ACTIVATION_DEADLINE_MS
    with gate.replay_hang_deadline():
        assert owner_module.visualizer_mode_change.ACTIVATION_DEADLINE_MS > product
        assert owner_module.visualizer_mode_change.ACTIVATION_DEADLINE_MS >= 60_000     # minutes of load, not seconds
    assert owner_module.visualizer_mode_change.ACTIVATION_DEADLINE_MS == product


def test_the_deadline_comes_back_when_the_replay_raises():
    product = owner_module.visualizer_mode_change.ACTIVATION_DEADLINE_MS
    with pytest.raises(RuntimeError):
        with gate.replay_hang_deadline():
            raise RuntimeError("replay failed")
    assert owner_module.visualizer_mode_change.ACTIVATION_DEADLINE_MS == product


def test_a_shorter_bound_never_lowers_the_products_deadline():
    product = owner_module.visualizer_mode_change.ACTIVATION_DEADLINE_MS
    with gate.replay_hang_deadline(1):
        assert owner_module.visualizer_mode_change.ACTIVATION_DEADLINE_MS == product


def test_every_logical_replay_runs_under_the_hang_bound():
    source = inspect.getsource(gate.identity_run)
    assert "replay_hang_deadline()" in source
