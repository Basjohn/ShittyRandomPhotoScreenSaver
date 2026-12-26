"""How heavy a Visualizer is: one measured value a mode in the registry, less one for each saving that is on, and one pill
that shows it by shape and in words.

The values themselves are measurements (``Docs/Reference/Benchmarks.md``, "What each Visualizer costs") and are not
pinned here.
"""
from __future__ import annotations

from dataclasses import MISSING, fields

import pytest

from core.settings import graphics_abilities
from core.settings.scene3d_quality_features import (
    QUALITY_FEATURES,
    estimated_system_load,
    mode_quality_features,
    scene3d_feature_key,
)
from core.settings.visualizer_mode_registry import (
    MAX_SYSTEM_LOAD,
    VisualizerModeDescriptor,
    iter_all_visualizer_mode_descriptors,
)
from ui.widgets.load_pill import _CAPSULE, _GAP, _PAD, LOAD_WORDS, LoadPill, load_words


def _set(mode: str, *on: str) -> dict:
    """The ``scene3d`` section with ``mode``'s features named in ``on`` turned on (a method at a choice that saves, and what it
    stands within at the choice it wants), its others off."""
    section = {scene3d_feature_key(mode, feature): ("On" if feature in on else "Off") if QUALITY_FEATURES[feature].kind == "toggle"
               else (QUALITY_FEATURES[feature].saving_choices if feature in on else QUALITY_FEATURES[feature].choices)[0] for feature, _recipe in mode_quality_features(mode)}
    for within in (QUALITY_FEATURES[feature].within for feature in on if QUALITY_FEATURES[feature].within):
        section[scene3d_feature_key(mode, within[0])] = within[1]
    return section


def _one_mode_for_each_load() -> dict[int, str]:
    return {descriptor.system_load: descriptor.mode_id for descriptor in iter_all_visualizer_mode_descriptors()}


@pytest.fixture
def vulkan(monkeypatch):
    monkeypatch.setattr(graphics_abilities, "_run_abilities",
                        lambda: frozenset((graphics_abilities.VULKAN, *graphics_abilities.UPSCALERS)))


@pytest.mark.parametrize("mode", [d.mode_id for d in iter_all_visualizer_mode_descriptors() if d.quality_features])
def test_each_saving_that_is_on_takes_one_capsule_away(vulkan, monkeypatch, mode) -> None:
    features = [feature for feature, _recipe in mode_quality_features(mode)]
    plain = estimated_system_load(_set(mode), mode)
    assert plain == next(d.system_load for d in iter_all_visualizer_mode_descriptors() if d.mode_id == mode)
    for feature in features:
        assert estimated_system_load(_set(mode, feature), mode) == plain - 1, feature
    # One that stands within another's choice is that one's saving, not a second.
    alone = [feature for feature in features if not QUALITY_FEATURES[feature].within]
    assert estimated_system_load(_set(mode, *alone), mode) == estimated_system_load(_set(mode, *features), mode) == plain - len(alone)
    # A method's choice that spares nothing takes none away.
    for feature in features:
        for choice in set(QUALITY_FEATURES[feature].choices) - set(QUALITY_FEATURES[feature].saving_choices):
            section = {**_set(mode, feature), scene3d_feature_key(mode, feature): choice}
            deeper = any(QUALITY_FEATURES[other].within == (feature, choice) and QUALITY_FEATURES[other].saves(section[scene3d_feature_key(mode, other)]) for other in features)
            assert estimated_system_load(section, mode) == plain - deeper, choice
    # Where the run cannot draw with them nothing is saved.
    monkeypatch.setattr(graphics_abilities, "_run_abilities", lambda: frozenset((graphics_abilities.OPENGL,)))
    assert estimated_system_load(_set(mode, *features), mode) == plain


@pytest.mark.parametrize("mode", [d.mode_id for d in iter_all_visualizer_mode_descriptors() if "dlss_model" in dict(d.quality_features)])
def test_dlss_saves_with_its_light_model_and_not_with_its_transformer(vulkan, mode) -> None:
    """The transformer takes as long as the smaller picture spares in most scenes; the light model takes half of that."""
    def load(method: str, model: str) -> int:
        return estimated_system_load({**_set(mode), scene3d_feature_key(mode, "render_method"): method, scene3d_feature_key(mode, "dlss_model"): model}, mode)

    plain = load("Native", "Transformer")
    assert load("DLSS", "Transformer") == plain and load("DLSS", "Light") == plain - 1
    assert load("Native", "Light") == plain and load("FSR", "Light") == load("FSR", "Transformer") == plain - 1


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
    pill = LoadPill(mode, _set(mode))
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
    pill = LoadPill(light, _set(light))
    said = []
    pill.words_changed.connect(said.append)
    try:
        assert load_words(light, _set(light)) in pill.toolTip() and pill.accessibleName() == load_words(light, _set(light))
        pill.set_mode(heavy, _set(heavy))
        words = load_words(heavy, _set(heavy))
        assert words in pill.toolTip() and pill.accessibleName() == words and said == [words]
        assert pill.load() == max(modes)
    finally:
        pill.deleteLater()
