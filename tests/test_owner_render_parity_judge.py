"""The cheaper judge (fast long-clip proof, part 2 step 1) never changes a verdict: ``pixel_tolerance.judge`` reads the
reference's content edges only at its ties and flips (``content_edges_at``), and its verdicts equal the whole-frame path
(``judge_delta`` with ``content_edges`` of the whole reference). The owner replay's placements and its deadline watch
are pinned here too. (Rule (a)'s live judge of native frames against the Python run went with the Python renderer.)

Frames are synthetic (seeded): content with hard edges, scatter, ties on and off edges, flips, translucent masks, a
region that differs and a whole-display-only difference. Control: a judge that read no edges would differ (seen
failing: its ties off isolation fail where the whole-frame path passes them on an edge).
"""
from __future__ import annotations

import numpy as np
import pytest

from tools import pixel_tolerance as pt


def _reference(rng, shape=(48, 64)):
    h, w = shape
    frame = np.zeros((h, w, 4), np.uint8)
    frame[..., 3] = 255
    for _ in range(6):                                     # hard-edged blocks: content edges
        y, x = rng.integers(0, h - 8), rng.integers(0, w - 8)
        frame[y:y + rng.integers(4, 12), x:x + rng.integers(4, 16), :3] = rng.integers(40, 255, 3)
    frame[..., :3] += rng.integers(0, 3, (h, w, 3)).astype(np.uint8)    # a soft gradient-like texture
    frame[2:8, 2:8, 3] = 140                               # a translucent block (audit 9 L2's alpha case)
    return frame


def _candidate(rng, reference, kind):
    out = reference.astype(np.int16).copy()
    h, w = reference.shape[:2]
    if kind == "scatter":
        for _ in range(rng.integers(1, 30)):
            out[rng.integers(0, h), rng.integers(0, w), rng.integers(0, 3)] += 1
    elif kind == "ties":
        for _ in range(rng.integers(1, 14)):
            out[rng.integers(0, h), rng.integers(0, w), 0] += int(rng.integers(2, 4))
    elif kind == "patch":
        y, x = rng.integers(0, h - 6), rng.integers(0, w - 6)
        out[y:y + 5, x:x + 5, 1] += 1
        out[y + 2, x + 2, 1] += 2
    elif kind == "flips":
        out[rng.integers(0, h), rng.integers(0, w), 2] += 9
    elif kind == "alpha":
        # Audit 9 L2: the translucent block's alpha alone differs, by 1 and 2 levels (RGB equal on both sides).
        out[3, 3, 3] += 1
        out[5, 6, 3] += 2
    elif kind == "shift":
        out[..., :3] += 1
    return np.clip(out, 0, 255).astype(np.uint8)


#: The synthetic differences, cycled through the cases.
KINDS = ("scatter", "ties", "patch", "flips", "shift", "alpha", "same")


def test_the_alpha_case_differs_only_in_alpha_and_the_judge_sees_it():
    # Audit 9 L2's control: an RGB-only judge sees nothing in the alpha case; the judge (all four channels) does.
    from tools.visualizer_replay import owner_render_parity as parity

    rng = np.random.default_rng(2)
    reference = _reference(rng)
    candidate = _candidate(rng, reference, "alpha")
    assert pt.levels(candidate[..., :3], reference[..., :3]).max() == 0
    verdict = pt.judge(candidate, reference, parity.composite_tolerance("bubble"))
    assert verdict["differing"] == 2 and verdict["max_level"] == 2


TOLERANCES = [
    pt.Tolerance("composite", masked_level=1, tie_pixels=10, tie_level=3, edge_class=True),
    pt.Tolerance("scatter spread", masked_level=1, scatter_pixels=68, tie_pixels=10, tie_level=3, edge_class=True,
                 scatter_cluster_pixels=22),
    pt.Tolerance("flips", tie_pixels=4, flip_pixels=1),
    pt.EXACT,
]


def _whole_frame_judge(candidate, reference, tolerance, mask=None):
    """The judge before step 1: the reference's content edges over the whole frame."""
    delta = pt.levels(candidate, reference)
    edges = pt.content_edges(reference, tolerance.edge_contrast) if delta.any() else None
    return pt.judge_delta(delta, tolerance, mask=mask, edges=edges)


def _cases(seed=7, count=60):
    rng = np.random.default_rng(seed)
    kinds = KINDS
    for index in range(count):
        reference = _reference(rng)
        candidate = _candidate(rng, reference, kinds[index % len(kinds)])
        mask = rng.random(reference.shape[:2]) < 0.1 if index % 3 == 0 else None
        yield candidate, reference, mask


@pytest.mark.parametrize("tolerance", TOLERANCES, ids=lambda t: t.name)
def test_the_judge_reads_edges_only_where_it_needs_them_and_never_changes_a_verdict(tolerance):
    judged = 0
    for candidate, reference, mask in _cases():
        assert pt.judge(candidate, reference, tolerance, mask=mask) == \
            _whole_frame_judge(candidate, reference, tolerance, mask)
        judged += 1
    assert judged == 60


def test_edges_at_flagged_pixels_equal_the_whole_frame_edges_there():
    rng = np.random.default_rng(3)
    reference = _reference(rng)
    flags = rng.random(reference.shape[:2]) < 0.3
    flags[0, :] = flags[-1, :] = flags[:, 0] = flags[:, -1] = True        # the replicated borders
    whole = pt.content_edges(reference)
    assert (pt.content_edges_at(reference, flags) == (whole & flags)).all()
    assert whole[flags].any() and (~whole[flags]).any()


def test_control_a_judge_reading_no_edges_differs():
    tolerance = TOLERANCES[0]
    differs = sum(pt.judge_delta(pt.levels(c, r), tolerance, mask=m) != _whole_frame_judge(c, r, tolerance, m)
                  for c, r, m in _cases())
    assert differs > 0


def test_overscan_offer_requires_an_explicit_placement_key():
    from tools.visualizer_replay.owner_render_parity import PLACEMENTS, _placed_runs

    suffix = ":bubble_stream_direction=2"
    runs = [("", {}), (":b", {}), (suffix, {"bubble_stream_direction": 2})]
    default_keys = [key for key, *_ in _placed_runs("bubble", runs, PLACEMENTS, ())]
    assert default_keys == ["bubble", "bubble:b", f"bubble{suffix}", "bubble@overscan", "bubble:b@overscan"]

    requested = (f"bubble{suffix}", f"bubble{suffix}@overscan")
    assert [key for key, *_ in _placed_runs("bubble", runs, PLACEMENTS, requested)] == list(requested)
    with pytest.raises(ValueError, match="unavailable run keys"):
        _placed_runs("bubble", runs, ("display",), requested)


@pytest.mark.parametrize("placement", ["odd", "turned1", "turned2", "turned3"])
def test_an_extra_placement_commits_its_extent_and_turn_and_restores_the_controller(placement):
    # N5.6 "Open code": the extra placements start every runtime controller built inside with ODD_EXTENT (odd device
    # sides at 150 %) and every rotation-capable mode turned by the placement's quarters; outside, the controller is
    # the product's own again.
    from core.settings.visualizer_mode_registry import iter_visualizer_mode_descriptors
    from tools.visualizer_replay.owner_render_parity import (
        EXTRA_PLACEMENTS, ODD_EXTENT, PLACEMENTS, _placed_runs, card_placement, placement_quarters)
    from widgets.spotify_visualizer.runtime_controller import VisualizerRuntimeController

    def built():
        controller = VisualizerRuntimeController(runtime_generation=0, engine_factory=lambda _n: None)
        return controller._committed_viewport_extent, dict(controller._committed_content_rotations)

    own = built()
    capable = {d.mode_id for d in iter_visualizer_mode_descriptors() if d.presentation_policy.content_rotation_capable}
    assert "extruded_bubble" in capable
    assert all(round(v * 1.5) % 2 == 1 for v in ODD_EXTENT) and ODD_EXTENT != own[0]
    with card_placement(placement):
        extent, rotations = built()
    assert extent == ODD_EXTENT
    quarters = placement_quarters(placement)
    assert rotations == ({mode: quarters for mode in capable} if quarters else {})
    assert built() == own
    # Never in the default set, drawn only when named.
    assert placement in EXTRA_PLACEMENTS and placement not in PLACEMENTS
    assert [k for k, *_ in _placed_runs("extruded_bubble", [("", {})], PLACEMENTS, ())] == [
        "extruded_bubble", "extruded_bubble@overscan"]
    assert [k for k, *_ in _placed_runs("extruded_bubble", [("", {})], (placement,), ())] == [
        f"extruded_bubble@{placement}"]


def test_a_deadline_that_cancels_a_fade_out_is_recorded_and_an_extension_is_not():
    # The replay's logical clock against the owner's wall-clock activation deadline (the shift control's defect, 21
    # Nov): a deadline that cancels the fade-out keeps the outgoing mode live, so the run is not the logical run.
    from tools.visualizer_replay.owner_worker_gate import watch_transition_deadlines

    class Owner:
        _mode_transition_phase = "fading_out"
        _pending_mode_activation = object()

        def _on_transition_deadline(self, serial):
            if self._mode_transition_phase == "fading_out":       # the product's cancel
                self._pending_mode_activation = None
                self._mode_transition_phase = "idle"

    owner = Owner()
    fired = watch_transition_deadlines(owner)
    assert fired == []
    owner._on_transition_deadline(1)                              # what the armed single-shot calls
    assert fired == ["cancelled fading_out"]
    other = Owner()
    other._mode_transition_phase = "waiting_target"               # slow but alive: extended, nothing cancelled
    quiet = watch_transition_deadlines(other)
    other._on_transition_deadline(1)
    assert quiet == []
