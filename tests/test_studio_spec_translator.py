"""The one spec-to-Studio translator (``ui.studio.schema.spec_properties``): every registered Studio builds its spec
controls' rows through it, under one rule set.

The rules: a control with no Settings owner (no bucket, no Custom row, not placed, not the mode's own row) or of a
type nobody builds raises instead of vanishing; an unmapped bucket lands in the mode's fallback workspace under its
own title; a label is Settings' row label, else a checkbox's own words, else the key's words in Title Case; a
tooltip is the control's, else a checkbox's own words when they are not the label; decimals are Settings' own in
stored units (plus a display multiplier's places, at least two for a percent); a choice names its stored values; a
colour with alpha gets its Opacity row. Synthetic specs only: no preset is read.
"""
from __future__ import annotations

import pytest

from core.settings.visualizer_mode_settings import (
    Bucket, Choice, Colour, Custom, Direction, Gradient, ModeSettings, Range, Slider, Toggle, require_mode_settings,
)
from ui.studio.registry import create_adapter, studio_modes
from ui.studio.schema import (
    CHOICE, COLOUR, SCALAR, SWITCH, choice_entries, control_available, control_tooltip, slider_display,
    spec_properties,
)

MODES = tuple(entry.mode_id for entry in studio_modes())
PREFIX = "probe_"
BUCKETS = (Bucket("look", "Look"), Bucket("extra", "Extra Things"))


def _spec(*entries) -> ModeSettings:
    return ModeSettings("probe", BUCKETS, tuple(entries))


def _build(spec, **kwargs):
    return spec_properties(spec, PREFIX, buckets={"look": "main"}, fallback="spare", **kwargs)


# ------------------------------------------------------------------------- every registered Studio, one rule set
@pytest.mark.parametrize("mode", MODES)
def test_every_spec_control_row_follows_the_shared_rule(mode, vulkan_run):
    schema = create_adapter(mode).schema()
    by_id = {prop.id: prop for prop in schema.properties}
    spec = require_mode_settings(mode)
    checked = 0
    for control in spec.body_controls:
        if not control_available(control):
            assert control.key in schema.keys, control.key
            rows = [prop for prop in schema.properties if prop.path[0] == control.key]
            assert rows and all(not prop.enabled and prop.tooltip == control.availability[1] for prop in rows)
            continue
        assert control.key in schema.keys, f"{mode}: {control.key} vanished from the Studio"
        prop = by_id.get(control.key)
        if prop is None or prop.path != (control.key,) or prop.view_pose:
            continue                              # a mode's own row (view pose, visual editor, expanded type)
        checked += 1
        assert prop.tooltip == control_tooltip(control, prop.label), control.key
        if isinstance(control, (Slider, Range)):
            shown = {"decimals": prop.decimals, "units": prop.units, "shown_scale": prop.shown_scale}
            assert shown == slider_display(control), control.key
        if isinstance(control, Toggle):
            assert prop.instrument == SWITCH, control.key
        if isinstance(control, Choice):
            assert prop.instrument == CHOICE and tuple(prop.choice_values) == choice_entries(control)[1], control.key
        if isinstance(control, Colour):
            assert prop.instrument == COLOUR, control.key
            assert (f"{control.key}.3" in by_id) == control.alpha, control.key
    assert checked, mode


# ----------------------------------------------------------------------------------------- placement rules
def test_a_control_without_a_settings_owner_raises_instead_of_vanishing():
    spec = _spec(Slider(PREFIX + "lost", "Lost:", 0.0, 1.0))
    with pytest.raises(KeyError, match=PREFIX + "lost"):
        _build(spec)
    assert _build(spec, own={PREFIX + "lost"}) == []                       # the mode's own row: built elsewhere
    (prop,) = _build(spec, places={PREFIX + "lost": ("main", "Found")})
    assert (prop.workspace, prop.group) == ("main", "Found")


def test_a_control_of_a_type_nobody_builds_raises():
    spec = _spec(Direction(PREFIX + "aim", "Aim:", bucket="look"))
    with pytest.raises(TypeError, match=PREFIX + "aim"):
        _build(spec)
    (prop,) = _build(spec, expand={Direction: lambda control, label, common: [
        _build(_spec(Slider(control.key, label, 0.0, 1.0, bucket="look")))[0]]})
    assert prop.id == PREFIX + "aim"


def test_an_unmapped_bucket_lands_in_the_fallback_workspace_under_its_title():
    (mapped, unmapped) = _build(_spec(Toggle(PREFIX + "a", "A:", "On", bucket="look"),
                                      Toggle(PREFIX + "b", "B:", "On", bucket="extra")))
    assert (mapped.workspace, mapped.group) == ("main", "Look")
    assert (unmapped.workspace, unmapped.group) == ("spare", "Extra Things")


def test_a_bucketless_control_follows_the_custom_row_editing_it():
    spec = _spec(Custom("fill_colour", "extra"), Custom("swirl", "look"),
                 Colour(PREFIX + "fill_color", "Fill:", "Fill", alpha=False),
                 Choice(PREFIX + "drift", "", ("a", "b")))
    fill, drift = _build(spec, owners={PREFIX + "drift": "swirl"})
    assert fill.group == "Extra Things"                                    # the row of its name (either spelling)
    assert drift.group == "Look"                                           # the row the mode names
    with pytest.raises(KeyError, match=PREFIX + "drift"):
        _build(spec)


# ------------------------------------------------------------------------------- labels, tooltips, values
def test_labels_fall_back_to_the_checkbox_words_then_the_key_in_title_case():
    toggle, choice = _build(_spec(Toggle(PREFIX + "glow_on", " ", "Enable Glow", bucket="look"),
                                  Choice(PREFIX + "render_mode", "", ("x", "y"), bucket="look")))
    assert toggle.label == "Enable Glow"
    assert choice.label == "Render Mode"


def test_a_checkbox_without_a_tooltip_shows_its_words_unless_they_are_the_label():
    worded, plain, tipped = _build(_spec(
        Toggle(PREFIX + "filter", "Collision Filter:", "Same Bubbles Bounce Only", bucket="look"),
        Toggle(PREFIX + "sparks", "", "Sparks", bucket="look"),
        Toggle(PREFIX + "tip", "Tip:", "Words", "Its own tooltip.", bucket="look")))
    assert (worded.label, worded.tooltip) == ("Collision Filter", "Same Bubbles Bounce Only")
    assert (plain.label, plain.tooltip) == ("Sparks", "")
    assert tipped.tooltip == "Its own tooltip."


def test_a_value_box_says_what_the_controls_own_text_says():
    rows = _build(_spec(Slider(PREFIX + "thin", "Thin:", 0.0, 4.0, bucket="look", scale=10, decimals=1),
                        Slider(PREFIX + "pct", "Pct:", 0.0, 1.0, bucket="look", percent=True, decimals=0),
                        Slider(PREFIX + "size", "Size:", 0.0, 0.1, bucket="look", decimals=0,
                               display_multiplier=1000),
                        Slider(PREFIX + "count", "Count:", 1, 9, bucket="look", integer=True, decimals=2),
                        Range(PREFIX + "span", "Span:", 0.0, 1.0, bucket="look", percent=True, suffix="%")))
    assert [row.decimals for row in rows] == [1, 0, 0, 0, 0]
    assert [row.shown_scale for row in rows] == [1.0, 100.0, 1000.0, 1.0, 100.0]
    assert [row.units for row in rows] == ["", "%", "", "", "%"]            # a percent is a percentage


@pytest.mark.parametrize("mode", MODES)
def test_every_percent_control_reads_as_its_own_text(mode):
    """"Surface Texture ... 0% is a smooth, even floor" stood beside a box that read 0.70."""
    by_id = {prop.id: prop for prop in create_adapter(mode).schema().properties}
    for control in require_mode_settings(mode).body_controls:
        prop = by_id.get(control.key)
        if (isinstance(control, Slider) and not control.integer and prop is not None and prop.path == (control.key,)
                and not prop.view_pose):
            shown = f"{control.high * prop.shown_scale:.{prop.decimals}f}{prop.units}"
            assert shown == control.text(round(control.high * control.scale)).lstrip("+"), control.key


def test_every_choice_names_its_stored_values():
    plain, labelled, indexed = _build(_spec(
        Choice(PREFIX + "plain", "Plain:", ("One", "Two"), bucket="look"),
        Choice(PREFIX + "labelled", "Labelled:", ("one", "two"), bucket="look", labels=("One", "Two")),
        Choice(PREFIX + "indexed", "Indexed:", ("One", "Two"), bucket="look", indexed=True)))
    assert (plain.choices, plain.choice_values) == (("One", "Two"), ("One", "Two"))
    assert (labelled.choices, labelled.choice_values) == (("One", "Two"), ("one", "two"))
    assert (indexed.choices, indexed.choice_values) == (("One", "Two"), (0, 1))


def test_a_colour_with_alpha_gets_its_opacity_row():
    swatch, opacity, opaque = _build(_spec(Colour(PREFIX + "tint", "Tint:", "Tint", bucket="look"),
                                           Colour(PREFIX + "solid", "Solid:", "Solid", bucket="look", alpha=False)))
    assert (swatch.instrument, opacity.path, opacity.label) == (COLOUR, (PREFIX + "tint", 3), "Tint Opacity")
    assert (opacity.instrument, opacity.maximum, opacity.integer) == (SCALAR, 255.0, True)
    assert opaque.path == (PREFIX + "solid",)


def test_overrides_and_conditions_reach_the_row():
    (prop,) = _build(_spec(Choice(PREFIX + "finish", "", ("a", "b"), bucket="look", when=(PREFIX + "on", True))),
                     overrides={PREFIX + "finish": {"label": "Finish Preset", "choices": ("A", "B")}},
                     conditions={PREFIX + "finish": {"when_any": ((PREFIX + "x", (True,)),)}})
    assert (prop.label, prop.choices, prop.choice_values) == ("Finish Preset", ("A", "B"), ("a", "b"))
    assert prop.when == ((PREFIX + "on", (True,)),) and prop.when_any == ((PREFIX + "x", (True,)),)


def test_unavailable_controls_retain_derived_rows_conditions_and_the_canonical_reason(monkeypatch):
    from core.settings import visualizer_mode_registry
    monkeypatch.setattr(visualizer_mode_registry, "EXTRUDED_CAST_SHADOW_AVAILABLE", False)
    availability = ("core.settings.visualizer_mode_registry:EXTRUDED_CAST_SHADOW_AVAILABLE", "Capability reason")
    props = _build(_spec(
        Colour(PREFIX + "tint", "Tint:", "Colour help", bucket="look", availability=availability),
        Gradient(PREFIX + "gradient", "Gradient:", bucket="look", availability=availability),
        Slider(PREFIX + "amount", "Amount:", 0., 1., bucket="look", availability=availability,
               when=(PREFIX + "on", True))),
        overrides={PREFIX + "amount": {"enabled": True, "tooltip": "Other help"}})
    assert len(props) == 7 and len({prop.id for prop in props}) == 7
    assert all(not prop.enabled and prop.tooltip == availability[1] for prop in props)
    assert props[-1].when == ((PREFIX + "on", (True,)),)
