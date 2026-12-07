"""Family typography is carried by the Settings exit's renewal (plan: "Remove the remaining direct family typography
rebuild class"). ``font_size`` and ``font_family`` were refused (a full rebuild) because no in-place route moved a
card's typography together with its preferred size and layout. Every exit now re-admits each instance from the store,
and both leaves are read only at admission (the family's config, the CUSTOM size payload's hydration), so they are
``RENEWED_FAMILY_READ``: held while the dialog is open, carried by the close, and the result is a fresh start's (config,
card properties and geometry compared).

The real display manager (two offscreen displays, never shown) through the real session over a real store.
"""
from __future__ import annotations

import pytest

from engine import settings_live_apply as live
from tests.test_settings_exit_renewal import REBUILD, _visit
from tests.test_settings_live_edit_l2c import _deliver, real_rig  # noqa: F401  (fixtures)
from tests.test_settings_live_family_presence_l3a import (  # noqa: F401  (fixtures)
    _assert_equals_a_fresh_start,
    _projection,
    frig,
    two_displays,
)
from tests.test_settings_session_l2_journal import _close, rig  # noqa: F401  (fixture)


def test_typography_is_tabled_for_exactly_the_instances_that_have_it():
    from core.settings.default_contract import require_canonical_default

    widgets = require_canonical_default("widgets")
    having = {name for name, section in widgets.items()
              if isinstance(section, dict) and live.TYPOGRAPHY_LEAVES <= set(section)}
    assert set(live.TYPOGRAPHY_INSTANCE_IDS) == having
    for instance in live.TYPOGRAPHY_INSTANCE_IDS:
        plan, why = live.classify_changes({f"widgets.{instance}": ({"font_size": 12, "font_family": "A"},
                                                                   {"font_size": 14, "font_family": "B"})})
        assert plan is not None and plan.groups == {live.RENEWED_FAMILY_READ}, (instance, why)


def _family_on(m, instance):
    """Setup before the session under test: the instance bound on every display from the store."""
    from core.settings.widget_family_catalog import get_family_id_for_widget

    store = m.rig.manager
    store.set(f"widgets.family_activation.{get_family_id_for_widget(instance)}", True)
    store.set(f"widgets.{instance}.enabled", True)
    store.set(f"widgets.{instance}.monitor", "ALL")
    _visit(m)
    assert m.rig.stops == [] and all(unit.presenter.presentation_for_widget_id(instance) is not None
                                     for unit in m.manager.displays)


def _restyle_typography(m, instance):
    store = m.rig.manager
    size = int(store.get(f"widgets.{instance}.font_size"))
    store.set(f"widgets.{instance}.font_size", size + 4)
    store.set(f"widgets.{instance}.font_family", "Jost" if store.get(f"widgets.{instance}.font_family") != "Jost"
              else "Arial")


@pytest.mark.parametrize("instance", ["clock", "media", "weather", "gmail", "reddit", "system_stats",
                                      "feeds_news_world", "system_audio_osd"])
def test_a_typography_change_is_renewed_and_equals_a_fresh_start(frig, instance):
    m = frig
    _family_on(m, instance)
    before = [_projection(unit) for unit in m.manager.displays]
    m.rig.open()
    _restyle_typography(m, instance)
    _deliver()
    session = m.rig.engine._settings_session
    assert session.live_blocked is None and not session.live_failed and not session.live_disabled   # held, not refused
    assert [_projection(unit) for unit in m.manager.displays] == before                             # nothing moved yet
    _close(m.rig)
    _assert_equals_a_fresh_start(m)
    assert [_projection(unit) for unit in m.manager.displays] != before


def test_typography_beside_a_family_restyling_edit_is_carried_with_it(frig):
    m = frig
    _family_on(m, "media")
    m.rig.open()
    _restyle_typography(m, "media")
    _deliver()
    m.rig.manager.set("widgets.global.widget_opacity_adjust", 0.2)
    _deliver()
    session = m.rig.engine._settings_session
    assert not session.live_failed and session.live_blocked is not None      # the restyle waits for the close
    _close(m.rig)
    _assert_equals_a_fresh_start(m)


def test_negative_control_without_the_entry_a_typography_change_rebuilds(frig, monkeypatch):
    m = frig
    monkeypatch.delitem(live.APPEARANCE_TABLE["widgets.media"], "font_size")
    m.rig.open()
    _restyle_typography(m, "media")
    _deliver()
    _close(m.rig)
    assert m.rig.stops == REBUILD


def test_a_scaled_custom_clock_keeps_its_authored_font_size_when_the_section_typography_changes(frig):
    """The committed CUSTOM size payload owns the Clock's font size (``PAYLOAD_OWNED_FIELDS``): the renewal's hydration
    re-applies it over the section's new size, as a fresh start does; the new family still reaches the card."""
    from ui.onboarding.arrange import ArrangePage

    m = frig
    live_displays = ArrangePage._live_displays
    m.monkeypatch.setattr(ArrangePage, "_live_displays", lambda page: live_displays(page)[:1])
    page = ArrangePage(m.rig.manager)
    try:
        m.rig.open()
        item = next(item for item in page.model.session.items() if item.model_identity == "clock")
        page.model.scale(item.source_key, 1.7)
        assert page.apply()
        _close(m.rig)
        _assert_equals_a_fresh_start(m)
        scaled = m.manager.displays[0].presenter.presentation_for_widget_id("clock").model.config.font_size
        m.rig.open()
        _restyle_typography(m, "clock")
        _deliver()
        _close(m.rig)
        _assert_equals_a_fresh_start(m)
        config = m.manager.displays[0].presenter.presentation_for_widget_id("clock").model.config
        assert config.font_size == scaled and config.font_family == m.rig.manager.get("widgets.clock.font_family")
    finally:
        page.deleteLater()
