"""How heavy a Visualizer is: one measured value a mode in the registry, one pill that shows it by shape and in words.

The values themselves are measurements (``Docs/Reference/Benchmarks.md``, "What each Visualizer costs") and are not
pinned here.
"""
from __future__ import annotations

from dataclasses import MISSING, fields

import pytest

from core.settings.visualizer_mode_registry import (
    MAX_SYSTEM_LOAD,
    VisualizerModeDescriptor,
    iter_all_visualizer_mode_descriptors,
)
from ui.widgets.load_pill import _CAPSULE, _GAP, _PAD, LOAD_WORDS, LoadPill, load_words


def _one_mode_for_each_load() -> dict[int, str]:
    return {descriptor.system_load: descriptor.mode_id for descriptor in iter_all_visualizer_mode_descriptors()}


def test_every_mode_says_how_heavy_it_is_and_a_new_one_cannot_forget() -> None:
    field = next(field for field in fields(VisualizerModeDescriptor) if field.name == "system_load")
    assert field.default is MISSING and field.default_factory is MISSING
    for descriptor in iter_all_visualizer_mode_descriptors():
        assert descriptor.system_load in range(1, MAX_SYSTEM_LOAD + 1), descriptor.mode_id


def test_every_value_has_words_of_its_own() -> None:
    assert len(set(LOAD_WORDS)) == len(LOAD_WORDS) == MAX_SYSTEM_LOAD
    assert all(words.strip() for words in LOAD_WORDS)


@pytest.mark.parametrize("load", range(1, MAX_SYSTEM_LOAD + 1))
def test_the_pill_fills_from_the_left_and_reads_without_colour(qt_app, load) -> None:
    mode = _one_mode_for_each_load().get(load)
    if mode is None:
        pytest.skip("no mode has this load now")
    pill = LoadPill(mode)
    try:
        pill.resize(pill.sizeHint())
        image = pill.grab().toImage()
        ratio = image.devicePixelRatio()
        middle = pill.height() / 2.0

        def grey(x: float) -> int:
            return image.pixelColor(round(x * ratio), round(middle * ratio)).lightness()

        between = grey(_PAD - 2.0)                                      # the pill's own surface, before the first
        centres = [grey(_PAD + i * (_CAPSULE[0] + _GAP) + _CAPSULE[0] / 2.0) for i in range(MAX_SYSTEM_LOAD)]
        assert [abs(value - between) > 40 for value in centres] == [i < load for i in range(MAX_SYSTEM_LOAD)]
    finally:
        pill.deleteLater()


def test_the_pill_says_it_in_words_and_follows_the_mode_it_is_given(qt_app) -> None:
    modes = _one_mode_for_each_load()
    light, heavy = modes[min(modes)], modes[max(modes)]
    pill = LoadPill(light)
    try:
        assert load_words(light) in pill.toolTip() and pill.accessibleName() == load_words(light)
        pill.set_mode(heavy)
        assert load_words(heavy) in pill.toolTip() and pill.accessibleName() == load_words(heavy)
        assert pill.load() == max(modes)
    finally:
        pill.deleteLater()
