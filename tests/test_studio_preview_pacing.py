"""A tile preview whose first render replays history spreads it over frames (13.2t, 12 Dec).

Waveform's private tile evaluator replays 3 s of the Mid reference before its first tile: 0.85 s held on the GUI thread
when the Appearance workspace opened. Within ``preview_budget_s`` it answers ``PREVIEW_PENDING`` until the replay
lands, and the frame it lands is the one-shot replay's byte for byte (``Docs/Reference/Visualizer_Studio.md`` →
Previews). No preset is involved: the values are the mode's resolved defaults.
"""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from ui.studio.adapter import PREVIEW_PENDING
from ui.studio.waveform_adapter import WaveformStudioAdapter

pytestmark = pytest.mark.usefixtures("native_core")

MODE = "waveform_ribbon"


def _values(**changes) -> dict:
    from core.settings.visualizer_presets import resolve_visualizer_activation_payload
    values = dict(resolve_visualizer_activation_payload({"mode": MODE}, mode=MODE).resolved_config)
    values.update({f"{MODE}_{key}": value for key, value in changes.items()})
    return values


def _paced(adapter, values, limit=100000):
    pending = 0
    for _ in range(limit):
        frame = adapter._preview_frame(values)
        if frame is not PREVIEW_PENDING:
            return frame, pending
        pending += 1
    raise AssertionError("the paced preview never landed")


def _bytes(frame) -> bytes:
    """The history's packet bytes (what the Waveform evaluator tests compare) and every other field's repr."""
    return bytes(frame.packet.payload) + repr(frame).encode()


def test_a_paced_first_fill_lands_the_one_shot_replays_frame_over_several_requests():
    once = WaveformStudioAdapter()                                   # preview_budget_s None: replays at once
    expected = once._preview_frame(_values())
    assert expected is not PREVIEW_PENDING
    paced = WaveformStudioAdapter()
    paced.preview_budget_s = 1e-6                                    # one step a request
    frame, pending = _paced(paced, _values())
    assert pending > 10                                              # spread over requests, not one GUI call
    assert _bytes(frame) == _bytes(expected)
    # Filled: the next request for the same structure re-publishes at once.
    assert paced._preview_frame(_values()) is not PREVIEW_PENDING
    once.release(), paced.release()


def test_another_tiles_request_during_the_fill_keeps_the_fill_under_the_first_values():
    first, second = _values(), _values(sparks_enabled=not _values().get(f"{MODE}_sparks_enabled", True))
    once = WaveformStudioAdapter()
    once._preview_frame(first)
    expected = once._preview_frame(second)
    paced = WaveformStudioAdapter()
    paced.preview_budget_s = 1e-6
    assert paced._preview_frame(first) is PREVIEW_PENDING
    frame, _pending = _paced(paced, second)                          # the second tile arrives mid-fill
    assert _bytes(frame) == _bytes(expected)
    once.release(), paced.release()


def test_the_controller_serves_a_pending_preview_job_first_on_the_next_frame():
    from ui.studio.controller import StudioController
    frames, snapshots, answers = [], [], [PREVIEW_PENDING, PREVIEW_PENDING, None]
    stub = SimpleNamespace(
        _preview_jobs=[("a", "sig-a", lambda: answers.pop(0)), ("b", "sig-b", lambda: None)],
        _preview_done={}, _preview_sent={}, _preview_crops={},
        viewport=SimpleNamespace(snapshot_queue=(), request_snapshot=lambda *args: snapshots.append(args)),
        surface=SimpleNamespace(request_frame=lambda: frames.append(1)))
    StudioController._serve_preview(stub)
    assert [job[0] for job in stub._preview_jobs] == ["a", "b"] and frames == [1]   # back at the head, a frame asked
    StudioController._serve_preview(stub)
    assert [job[0] for job in stub._preview_jobs] == ["a", "b"] and frames == [1, 1]
    StudioController._serve_preview(stub)                            # landed (None keeps the swatch): done
    assert [job[0] for job in stub._preview_jobs] == ["b"] and stub._preview_done == {"a": "sig-a"}
