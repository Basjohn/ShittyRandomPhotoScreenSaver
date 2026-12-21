"""``ui/studio/pages.py``: the one table a Studio's tabs, panels, groups and row order come from (operator, 21 Dec: "do a
UX pass for where each control is placed", "Plenty of room for more control sections in the bar", all Studios)."""
from __future__ import annotations

import dataclasses

import pytest

from core.settings.visualizer_mode_settings import require_mode_settings
from ui.studio.pages import Group, Layout, Page, Panel
from ui.studio.registry import create_adapter, studio_modes
from ui.studio.schema import condition_hidden, group_waiting

MODES = tuple(entry.mode_id for entry in studio_modes())


def _layout(mode):
    return __import__(type(create_adapter(mode)).__module__, fromlist=["LAYOUT"]).LAYOUT


@pytest.mark.parametrize("mode", MODES)
def test_the_table_names_real_controls_and_every_control_has_a_panel(mode):
    layout, spec, schema = _layout(mode), require_mode_settings(mode), create_adapter(mode).schema()
    assert set(layout.places) <= set(spec.keys()) | {key for prop in schema.properties for key in prop.path[:1]}
    shown = {(page.id, title) for page in schema.workspaces for column in page.columns for title in column.groups}
    assert {(prop.workspace, prop.group) for prop in schema.properties} <= shown
    rows = {key for prop in schema.properties for key in (prop.id, *prop.path[:1])}
    assert not {control.key for control in spec.body_controls} - rows      # none left to a row nobody built
    for page in schema.workspaces:
        assert page.help and page.icon and len(page.columns) <= 4, page.id


@pytest.mark.parametrize("mode", MODES)
def test_no_studio_page_is_one_long_list(mode):
    """A group beyond this many rows is several groups (Neon Lake's Sky once held 33)."""
    rows: dict = {}
    for prop in create_adapter(mode).schema().properties:
        if not prop.instrument_only and prop.id == prop.path[0]:        # a value's own row, not its parts
            rows.setdefault((prop.workspace, prop.group), set()).add(prop.id)
    assert max(len(ids) for ids in rows.values()) <= 18


def _spec_with(mode, key, bucket):
    spec = require_mode_settings(mode)
    base = next(control for control in spec.body_controls if control.bucket == bucket)
    extra = dataclasses.replace(base, key=key)
    return dataclasses.replace(spec, entries=(*spec.entries, extra))


def test_a_control_the_table_does_not_name_still_appears_after_its_bucket():
    layout = _layout("oscilloscope")
    spec = _spec_with("oscilloscope", "osc_brand_new", "beam")
    prop = next(prop for prop in layout.rows(spec) if prop.id == "osc_brand_new")
    assert (prop.workspace, prop.group) in set(layout.places.values())
    assert prop.priority > max(layout.priority.values())
    bare = Layout("osc_", (Page("only", "Only", "wave", "help", (Panel("Elsewhere"),)),), fallback="only")
    pages = bare.workspaces(bare.rows(spec))
    beam = next(bucket.title for bucket in spec.buckets if bucket.key == "beam")
    assert beam in pages[0].groups and any(column.groups == (beam,) for column in pages[0].columns)


def test_a_key_in_two_places_and_an_unknown_fallback_are_refused():
    twice = (Page("a", "A", "", "", (Panel("One", keys=("x",)), Panel("Two", groups=(Group("Three", ("x",)),)))),)
    with pytest.raises(ValueError, match="two places"):
        Layout("m_", twice, fallback="a")
    with pytest.raises(ValueError, match="fallback"):
        Layout("m_", (Page("a", "A", "", "", ()),), fallback="b")


def test_a_group_whose_rows_all_wait_says_for_what():
    schema = create_adapter("shockwave_grid").schema()
    from core.settings.default_contract import require_canonical_default
    values = dict(require_canonical_default("widgets.spotify_visualizer"))
    switch = "shockwave_grid_terrain_reaction_enabled"
    label = next(prop.label for prop in schema.properties if prop.id == switch)
    for on in (False, True):
        values[switch] = on
        waiting = group_waiting(schema, values, condition_hidden(schema, values))
        assert ("music/Growth" in waiting) is not on
        if not on:
            assert label in waiting["music/Growth"]
