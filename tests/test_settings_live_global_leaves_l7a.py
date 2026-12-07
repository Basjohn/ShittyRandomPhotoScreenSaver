"""L7-a: three ``widgets.global`` leaves no longer take the full rebuild at the Settings exit.

* ``stacking_enabled`` is read by each display's presenter at its bind; the renewal keeps the presenters, so the apply
  sets it on each (``QuickDisplayPresenter.set_stacking_enabled``): on, one reflow of the ordinary cards; off, every
  ordinary card back on its unstacked base rectangle. Equal to a fresh start from the same store, both ways.
* ``child_collision_enabled`` is Edit's: read from the store when an Edit session starts and refreshed by an active
  one, so the close has nothing to present.
* ``opacity_base_version`` marks the Widget Opacity meaning; only the store's load and import bridges read it.

The real display manager (two offscreen displays, never shown) through the real session over a test-owned store with
two clocks on one anchor, so stacking moves one of them. Controls: without the entries the close rebuilds.
"""
from __future__ import annotations

import pytest

from engine import settings_live_apply as live
from tests.test_settings_exit_renewal import REBUILD
from tests.test_settings_live_apply_l2b_manager import _two_displays
from tests.test_settings_live_edit_l2c import _deliver, real_rig  # noqa: F401  (fixture)
from tests.test_settings_live_family_presence_l3a import _fresh_start, _settle, frig  # noqa: F401  (fixture)
from tests.test_settings_session_l2_journal import _close, rig  # noqa: F401  (fixture)

pytestmark = pytest.mark.qt

_STACKING = "widgets.global.stacking_enabled"
_CLOCKS = ("clock", "clock2")


@pytest.fixture
def two_displays(qt_app, settings_manager, monkeypatch, qtbot):
    """This module's rig: two clocks on both displays at the same anchor, nothing else."""
    from core.settings.widget_family_catalog import get_widget_family_catalog

    settings_manager.set("widgets.family_activation", {
        family.family_id: family.family_id == "clocks" for family in get_widget_family_catalog()})
    anchor = settings_manager.get("widgets.clock.position")
    for widget_id in _CLOCKS:
        settings_manager.set(f"widgets.{widget_id}.enabled", True)
        settings_manager.set(f"widgets.{widget_id}.monitor", "ALL")
        settings_manager.set(f"widgets.{widget_id}.position", anchor)
    settings_manager.set("widgets.clock3.enabled", False)
    settings_manager.set("widgets.spotify_visualizer.enabled", False)
    yield from _two_displays(qt_app, settings_manager, monkeypatch, qtbot, unentried=False)


def _geometries(manager):
    return [{widget_id: unit.presenter.geometry_for(widget_id) for widget_id in _CLOCKS} for unit in manager.displays]


def _session_writing(m, values, *, live_while_open: bool = True) -> None:
    m.rig.open()
    for key, value in values.items():
        m.rig.manager.set(key, value)
    _deliver()
    session = m.rig.engine._settings_session
    assert (session.live_blocked is None and not session.live_disabled) is live_while_open
    _close(m.rig)


@pytest.mark.parametrize("stacked_at_start", [True, False], ids=["turned_off", "turned_on"])
def test_the_stacking_switch_reaches_every_kept_presenter_as_a_fresh_start_has_it(frig, stacked_at_start):
    m = frig
    store = m.rig.manager
    if store.get_bool(_STACKING) is not stacked_at_start:
        _session_writing(m, {_STACKING: stacked_at_start})          # setup through the same route
    _settle(m)
    before = _geometries(m.manager)
    assert all(shown["clock"] != shown["clock2"] or not stacked_at_start for shown in before)
    _session_writing(m, {_STACKING: not stacked_at_start})
    assert m.rig.stops == []
    _settle(m)
    kept = _geometries(m.manager)
    assert kept != before                                           # the switch moved a card
    assert [unit.presenter._stacking_enabled for unit in m.manager.displays] == [not stacked_at_start] * 2
    assert kept == _geometries(_fresh_start(m))


def test_negative_control_without_the_entry_the_stacking_switch_rebuilds(frig, monkeypatch):
    m = frig
    monkeypatch.delitem(live.APPEARANCE_TABLE["widgets.global"], "stacking_enabled")
    _session_writing(m, {_STACKING: not m.rig.manager.get_bool(_STACKING)}, live_while_open=False)
    assert m.rig.stops == REBUILD


@pytest.mark.parametrize("leaf, group", [("child_collision_enabled", live.EDIT_READ),
                                         ("opacity_base_version", live.STORE_MARKER)])
def test_the_read_at_use_global_leaves_keep_the_generation(frig, monkeypatch, leaf, group):
    m = frig
    store = m.rig.manager
    key = f"widgets.global.{leaf}"
    current = store.get(key)
    _session_writing(m, {key: (not current) if isinstance(current, bool) else int(current or 0) + 1})
    assert m.rig.stops == []
    plan, _why = live.classify_changes({"widgets.global": ({leaf: current}, {leaf: store.get(key)})})
    assert plan is not None and plan.groups == {group}


@pytest.mark.parametrize("leaf", ["child_collision_enabled", "opacity_base_version"])
def test_negative_control_without_the_entries_the_read_at_use_leaves_rebuild(frig, monkeypatch, leaf):
    m = frig
    monkeypatch.delitem(live.APPEARANCE_TABLE["widgets.global"], leaf)
    store = m.rig.manager
    key = f"widgets.global.{leaf}"
    current = store.get(key)
    _session_writing(m, {key: (not current) if isinstance(current, bool) else int(current or 0) + 1},
                     live_while_open=False)
    assert m.rig.stops == REBUILD
