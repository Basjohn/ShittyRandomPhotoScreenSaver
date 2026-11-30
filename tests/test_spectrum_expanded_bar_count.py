"""Spectrum draws 20% more bars while the Visualizer is expanded and its content is horizontal (operator, 8 Nov).

The rule has one owner (``widgets/spotify_visualizer/spectrum_display_bar_count.py``) and is read from the record the
card is drawn from (``ResolvedVisualizerPresentation.expanded_display``), so the count changes only where the
fade-through swaps records (its midpoint, card invisible). Authored counts are never test values: the renders use
synthetic bars and the bounds come from the Settings control.
"""
from __future__ import annotations



from widgets.spotify_visualizer.spectrum_display_bar_count import (
    SPECTRUM_MAX_DISPLAY_BARS, resample_levels, resolve_display_bar_count,
)


def _scaled(count: int) -> int:
    return min(SPECTRUM_MAX_DISPLAY_BARS, int(count * 1.2 + 0.5))


def _spectrum_bar_bounds() -> range:
    from core.settings.visualizer_mode_settings import require_mode_settings
    control = require_mode_settings("spectrum").control("spectrum_bar_count")
    return range(max(1, int(control.low)), min(SPECTRUM_MAX_DISPLAY_BARS, int(control.high)) + 1)


def test_expanded_horizontal_spectrum_draws_a_fifth_more_bars_and_nothing_else_changes():
    for count in _spectrum_bar_bounds():
        for quarters in (0, 2):                                    # horizontal: upright or half-turned
            assert resolve_display_bar_count("spectrum", count, expanded=True,
                                             content_rotation_quarters=quarters) == _scaled(count)
        # Negative controls: a quarter-turned card, the ordinary card and Extruded Spectrum keep the authored count.
        for quarters in (1, 3):
            assert resolve_display_bar_count("spectrum", count, expanded=True,
                                             content_rotation_quarters=quarters) == count
        for quarters in range(4):
            assert resolve_display_bar_count("spectrum", count, expanded=False,
                                             content_rotation_quarters=quarters) == count
            assert resolve_display_bar_count("extruded_spectrum", count, expanded=True,
                                             content_rotation_quarters=quarters) == count
    assert any(_scaled(count) > count for count in _spectrum_bar_bounds())


def test_resampling_keeps_the_ends_and_stays_between_neighbours():
    values = [0.1, 0.9, 0.3, 0.7, 0.2]
    out = resample_levels(values, 6)
    assert len(out) == 6 and out[0] == values[0] and out[-1] == values[-1]
    assert min(values) <= min(out) and max(out) <= max(values)
    assert resample_levels(values, len(values)) == values


def test_only_the_display_wide_record_is_marked_expanded():
    from core.settings.visualizer_mode_registry import get_visualizer_presentation_policy
    from tests._visualizer_presentation import resolve_presentation
    from widgets.spotify_visualizer.presentation_geometry import (
        resize_visualizer_presentation, resolve_expanded_visualizer_presentation,
    )

    ordinary = resolve_presentation(policy=get_visualizer_presentation_policy("spectrum"),
                                    display_size=(420.0, 280.0), viewport_extent=(420.0, 280.0))
    expanded = resolve_expanded_visualizer_presentation(ordinary, display_size=(2560.0, 1440.0))
    assert ordinary.expanded_display is False and expanded.expanded_display is True
    assert resize_visualizer_presentation(expanded, display_size=(2560.0, 1440.0), outer_origin=(0.0, 0.0),
                                          relative_scale=1.0).expanded_display is True


# ------------------------------------------------------------------------------- the production renderer
WIDTH, HEIGHT = 1260, 280
COUNT = 20
BARS = tuple(0.3 + 0.02 * i for i in range(COUNT))


