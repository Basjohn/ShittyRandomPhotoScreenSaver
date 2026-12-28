"""An anchored scene's target after an Edit resize is the one a fresh activation allocates (operator, 6 Dec).

After a runtime Edit resize + Save, Extruded Bubble drew its bubbles cut flat and lost its small ones; a mode switch away
and back (a new allocation) repaired it, a same-mode re-activation did not. Everything the route sends is a pure function
of the drawn presentation. The one history-dependent number was the core's scene-target allocation: the shrink rule
(``nextAllocation``: grown at once, shrunk only two buckets below) kept a larger target than the scene the passes place
and read over (``sceneAnchor``: the item's bucket, ``u_target_px``). Reproduced on the hidden host: a card shrunk
900 -> 883 (one bucket) drew the cuts, one grown 742 -> 883 did not.

An anchored scene's surface-sized targets now take ``anchoredAllocation`` (the bucket, never kept larger). No display
window, no GPU: the built core answers with its own rules (``scene_target_next_allocation``).
"""
from __future__ import annotations

import pytest

from core.settings.visualizer_mode_registry import get_visualizer_presentation_policy
from tests._native_module import BUILT, MODULE_DIR, NOT_BUILT
from tests._visualizer_presentation import resolve_presentation

pytestmark = pytest.mark.skipif(not BUILT, reason=NOT_BUILT)

# The operator's card: logical 752 wide at DPR 1.5 on a 2560x1440 display.
_DPR = 1.5
_DISPLAY = (2560.0, 1440.0)
#: Edit drags ending at 883: one that overshoots and shrinks back a bucket, one straight shrink, one grow.
_DRAGS = {
    "overshoot": (742.0, 780.0, 840.0, 900.0, 883.0),
    "shrink": (900.0, 883.0),
    "grow": (742.0, 800.0, 883.0),
}


@pytest.fixture(scope="module")
def anchored():
    """The core's rule for an anchored scene's surface-sized target."""
    from rendering import native

    core = native.load(MODULE_DIR)
    return lambda current, needed: core.scene_target_next_allocation(current, needed, anchored=True)


@pytest.fixture(scope="module")
def kept():
    """The rule of every other target, which keeps an allocation up to two buckets larger."""
    from rendering import native

    return native.load(MODULE_DIR).scene_target_next_allocation


def _scene(mode: str, height: float) -> tuple[int, int]:
    """The anchored scene's needed size (the item's device pixels; the core buckets it)."""
    if mode == "extruded_bubble":
        from rendering.native.extruded_bubble_values import card_geometry
    else:
        from rendering.native.shockwave_grid_values import card_geometry
    presentation = resolve_presentation(policy=get_visualizer_presentation_policy(mode), display_size=_DISPLAY,
                                        viewport_extent=(752.0, float(height)), outer_origin=(528.0, 219.0), dpr=_DPR)
    return card_geometry(presentation)["size"]


def _after(rule, mode: str, drag) -> tuple[int, int]:
    allocation = (0, 0)
    for height in drag:
        allocation, _why = rule(allocation, _scene(mode, height))
    return allocation


@pytest.mark.parametrize("drag", sorted(_DRAGS))
@pytest.mark.parametrize("mode", ["extruded_bubble", "shockwave_grid"])
def test_the_target_after_an_edit_drag_is_a_fresh_activations(mode, drag, anchored):
    fresh = _after(anchored, mode, (_DRAGS[drag][-1],))
    assert _after(anchored, mode, _DRAGS[drag]) == fresh


@pytest.mark.parametrize("drag", ["overshoot", "shrink"])
def test_negative_control_the_shrink_rule_keeps_a_larger_target_than_a_fresh_activation(drag, anchored, kept):
    """The rule an anchored scene used before: after a one-bucket shrink the target stays a bucket taller."""
    fresh = _after(anchored, "extruded_bubble", (_DRAGS[drag][-1],))
    held = _after(kept, "extruded_bubble", _DRAGS[drag])
    assert held[1] > fresh[1] and held[0] == fresh[0]


def test_the_anchored_rule_names_its_edges(anchored):
    assert anchored((0, 0), (100, 70)) == ((128, 128), "made")
    assert anchored((128, 128), (129, 70)) == ((192, 128), "grown")
    assert anchored((192, 128), (128, 70)) == ((128, 128), "shrunk")      # one bucket below: shrunk at once
    assert anchored((128, 128), (120, 100)) == ((128, 128), "")
    assert anchored((1408, 1408), (1325, 1400)) == ((1344, 1408), "shrunk")
