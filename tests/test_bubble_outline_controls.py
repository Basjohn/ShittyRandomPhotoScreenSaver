"""Bubble outline controls reach the native settings independently, including fullscreen."""

import pytest

from core.settings.visualizer_mode_settings import require_mode_settings
from tests.test_native_bubble import _card, _logical, _presentation, _settings
from ui.studio.bubble_adapter import build_schema, presentation_keys
from widgets.spotify_visualizer.presentation_geometry import resolve_expanded_visualizer_presentation


KEYS = ("bubble_big_border_width", "bubble_small_border_width", "bubble_border_scaling")


def test_settings_and_studio_expose_the_same_presentation_controls():
    spec = require_mode_settings("bubble")
    settings = {control.key: control for control in spec.presentation_controls()}
    studio = {prop.id: prop for prop in build_schema().properties}
    assert set(KEYS) <= set(presentation_keys())
    for key in KEYS:
        assert key in settings and key in studio
        assert studio[key].path == (key,)
        assert (studio[key].minimum, studio[key].maximum) == (settings[key].low, settings[key].high)


@pytest.mark.parametrize("expanded", (False, True))
def test_each_width_reaches_its_class_and_the_tile_bound(expanded):
    presentation = _presentation()
    if expanded:
        presentation = resolve_expanded_visualizer_presentation(presentation, display_size=(1920., 1080.))
    card = _card(presentation)

    def values(big, small, growth):
        return _settings(_logical(bubble_big_border_width=big, bubble_small_border_width=small,
                                  bubble_border_scaling=growth), presentation, card)

    base = values(0.5, 0.5, 1.0)
    big = values(2.5, 0.5, 1.0)
    small = values(0.5, 2.5, 1.0)
    growth = values(0.5, 0.5, 2.0)
    assert big["u_big_border_scale"] > base["u_big_border_scale"]
    assert big["u_small_border_scale"] == base["u_small_border_scale"]
    assert small["u_small_border_scale"] > base["u_small_border_scale"]
    assert small["u_big_border_scale"] == base["u_big_border_scale"]
    assert big["u_border_reach_px"] > base["u_border_reach_px"]
    assert small["u_border_reach_px"] > base["u_border_reach_px"]
    assert big["u_border_scale_max"] == small["u_border_scale_max"]
    assert growth["u_border_scaling"] > base["u_border_scaling"]
    assert growth["u_big_border_scale"] == base["u_big_border_scale"]
    assert growth["u_small_border_scale"] == base["u_small_border_scale"]


@pytest.mark.qt
@pytest.mark.parametrize("expanded", (False, True))
@pytest.mark.parametrize("big_class", (False, True))
def test_hidden_native_pixels_follow_only_the_hero_class(native_core, expanded, big_class):
    """A classified hero with ghost enabled responds only to its own width."""
    from dataclasses import replace

    import numpy as np

    from rendering.quick.visualizer.native_capture import CaptureIdentity, NativeFrameCapture
    from ui.studio.native_viewport import studio_presentation, studio_snapshot
    from widgets.spotify_visualizer.render_state import freeze_render_fields

    size = (960, 540) if expanded else (520, 280)
    presentation = studio_presentation("bubble", size, None, (), dpr=1.0)
    if expanded:
        presentation = resolve_expanded_visualizer_presentation(presentation, display_size=size)
    frame = _logical(ambient=False)
    state = frame.mode_state
    state = replace(state, bubble_count=1, positions=(0.5, 0.5, 0.085, 1.0),
                    extras=state.extras[:4], trails=(0.37, 0.5, 0.45, 0.41, 0.5, 0.3, 0.45, 0.5, 0.15),
                    big_class_bits=((1 if big_class else 0), 0, 0, 0))
    frame = replace(frame, mode_state=state)
    capture = NativeFrameCapture()

    def draw(big, small, revision, *, ghost=True, shift=0):
        params = dict(state.parameters)
        params.update(bubble_big_border_width=big, bubble_small_border_width=small,
                      bubble_ghosting_enabled=ghost)
        dx = shift / size[0]
        positions = (state.positions[0] + dx, *state.positions[1:])
        trails = tuple(v + dx if i % 3 == 0 else v for i, v in enumerate(state.trails))
        logical = replace(frame, mode_state=replace(state, positions=positions, trails=trails,
                                                   parameters=freeze_render_fields(params)))
        return capture.capture(studio_snapshot(logical, presentation, revision), CaptureIdentity("bubble"), size)

    try:
        baseline = draw(0.5, 0.5, 1)
        big = draw(2.5, 0.5, 2)
        small = draw(0.5, 2.5, 3)
        repeat = draw(0.5, 0.5, 4)
        no_ghost = draw(0.5, 0.5, 5, ghost=False)
        own_big, own_small = (2.5, 0.5) if big_class else (0.5, 2.5)
        own = big if big_class else small
        own_no_ghost = draw(own_big, own_small, 6, ghost=False)
        shifted_base = draw(0.5, 0.5, 7, ghost=False, shift=7)
        shifted_own = draw(own_big, own_small, 8, ghost=False, shift=7)
    finally:
        capture.close()
    assert np.array_equal(baseline, repeat), "native single-frame baseline was not repeatable"
    big_changed = np.count_nonzero(np.any(big != baseline, axis=2))
    small_changed = np.count_nonzero(np.any(small != baseline, axis=2))
    assert (big_changed > 0) == big_class
    assert (small_changed > 0) != big_class
    ghost_before = baseline.astype(np.int16) - no_ghost.astype(np.int16)
    ghost_after = own.astype(np.int16) - own_no_ghost.astype(np.int16)
    assert np.any(ghost_before), "the fixture must visibly draw a ghost"
    assert np.any(ghost_before != ghost_after), "the class width must affect the ghost"
    # The translated hero remains width-sensitive on both sides of at least one
    # tile seam. This is a reach witness, not a no-culling pixel oracle.
    shifted = np.any(shifted_own != shifted_base, axis=2)
    assert any(shifted[:, seam - 1].any() and shifted[:, seam].any()
               for seam in range(16, size[0], 16))
