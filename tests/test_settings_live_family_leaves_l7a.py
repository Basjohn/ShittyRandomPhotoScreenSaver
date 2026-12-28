"""L7-a: a family instance's own leaves are carried by the Settings exit's renewal instead of the full rebuild.

Every leaf of an instance's section that its config, model, card or runtime service reads at admission is
``RENEWED_FAMILY_READ``: held while the dialog is open, and the close's renewal retires each instance with its services
and admits it from the snapshot, so the result is a fresh start's. A family on two or more displays shares one runtime
owner per generation; the renewal retires on every display before it admits on any, so that owner retires with its last
lease and is built from the snapshot too (proved here with System Stats' sampler, whose owner refuses a lease with
another interval). Leaves with no runtime reader are ``INERT_LEAVES``: no change to present.

The real display manager (two offscreen displays, never shown) through the real session over a real store. Controls:
without the entries the close rebuilds; an instance's projection moved (the close did carry the edit).
"""
from __future__ import annotations

import pytest

from core.settings import session_changes
from engine import settings_live_apply as live
from tests.test_settings_exit_renewal import REBUILD
from tests.test_settings_live_edit_l2c import _deliver, real_rig  # noqa: F401  (fixtures)
from tests.test_settings_live_family_presence_l3a import (  # noqa: F401  (fixtures)
    _assert_equals_a_fresh_start,
    _projection,
    frig,
    two_displays,
)
from tests.test_settings_live_typography_renewal import _family_on
from tests.test_settings_session_l2_journal import _close, rig  # noqa: F401  (fixture)

#: Valid other values for the string leaves whose default is one of a few choices (test-owned inputs).
_OTHER_STRINGS = {
    "display_mode": "digital", "format": "12h", "timezone": "UTC", "icon_alignment": "LEFT", "location": "Paris",
    "subreddit": "python", "filter_label": "STARRED", "view_mode": "list", "headline_alignment": "center",
    "feed_url": "https://example.invalid/feed.xml", "name": "Test Feed",
}


def _other(leaf: str, value):
    if isinstance(value, bool):
        return not value
    if isinstance(value, int):
        return value + 1
    if isinstance(value, float):
        return round(value * 0.5 + 0.05, 3)
    if isinstance(value, list):
        if value and all(isinstance(part, int) for part in value):          # an RGBA colour
            return [max(0, part - 9) for part in value]
        return value[1:] if len(value) > 1 else ["730"]                     # a provider or app-id list
    if isinstance(value, dict):
        return {"test-display": "digital"}
    if isinstance(value, str):
        return _OTHER_STRINGS.get(leaf, value)
    raise AssertionError((leaf, value))


def _own_leaves() -> dict:
    """What each instance's card reads when it is made: listed, or said by the widget's spec."""
    from core.settings.widget_settings import WIDGET_SETTINGS

    return live._ADMISSION_READ_LEAVES | {name: spec.renewed_keys for name, spec in WIDGET_SETTINGS.items()}


def _write_every_admission_leaf(m, instance) -> list[str]:
    store = m.rig.manager
    written = []
    for leaf in sorted(_own_leaves()[instance]):
        key = f"widgets.{instance}.{leaf}"
        current = store.get(key)
        wanted = _other(leaf, current if current is not None else {})
        if wanted != current:
            store.set(key, wanted)
            written.append(leaf)
    return written


def test_every_tabled_leaf_is_a_default_leaf_of_its_section_and_every_default_leaf_is_classified():
    from core.settings.default_contract import require_canonical_default

    widgets = require_canonical_default("widgets")
    for instance, leaves in _own_leaves().items():
        section = widgets[instance]
        assert leaves - {"display_mode_overrides"} <= set(section), (instance, leaves - set(section))
        inert = session_changes.INERT_LEAVES.get(f"widgets.{instance}", frozenset())
        unclassified = {leaf for leaf in section
                        if leaf not in live.APPEARANCE_TABLE[f"widgets.{instance}"] and leaf not in inert}
        assert unclassified == set(), (instance, unclassified)
    for key, leaves in session_changes.INERT_LEAVES.items():
        tabled = live.APPEARANCE_TABLE.get(key, {})
        assert not set(leaves) & set(tabled), key                          # inert, never also presented


@pytest.mark.parametrize("instance", ["clock", "clock2", "weather", "media", "reddit", "reddit2", "gmail",
                                      "system_stats", "system_audio_osd", "steam_progress", "abandonment_issues",
                                      "achievement_pulse", "friend_pulse", "feeds_custom_1", "feeds_news_world"])
def test_an_instances_own_leaves_are_renewed_and_equal_a_fresh_start(frig, instance):
    m = frig
    if instance in ("steam_progress", "achievement_pulse", "abandonment_issues", "friend_pulse"):
        m.rig.manager.set("widgets.steam.enabled", True)          # their adapters admit them behind the Steam switch
    if instance.startswith("feeds_custom_"):
        m.rig.manager.set(f"widgets.{instance}.feed_url", "https://example.invalid/start.xml")   # admitted once set
    _family_on(m, instance)
    before = [_projection(unit) for unit in m.manager.displays]
    m.rig.open()
    written = _write_every_admission_leaf(m, instance)
    assert written
    _deliver()
    session = m.rig.engine._settings_session
    assert session.live_blocked is None and not session.live_failed and not session.live_disabled   # held, not refused
    assert [_projection(unit) for unit in m.manager.displays] == before                             # nothing moved yet
    _close(m.rig)
    _assert_equals_a_fresh_start(m)
    assert [_projection(unit) for unit in m.manager.displays] != before


def test_negative_control_without_the_entries_an_instances_own_leaf_rebuilds(frig, monkeypatch):
    m = frig
    _family_on(m, "weather")
    monkeypatch.delitem(live.APPEARANCE_TABLE["widgets.weather"], "show_forecast")
    store = m.rig.manager
    m.rig.open()
    store.set("widgets.weather.show_forecast", not store.get_bool("widgets.weather.show_forecast"))
    _deliver()
    _close(m.rig)
    assert m.rig.stops == REBUILD


def _system_stats_owners(m):
    owners = []
    for unit in m.manager.displays:
        model = unit.presenter.presentation_for_widget_id("system_stats").model
        owners.append(model._runtime_service.shared_owner)
    return owners


def test_a_shared_owner_on_two_displays_is_rebuilt_from_the_snapshot_by_the_renewal(frig, thread_manager):
    """System Stats on both displays shares one sampler owner per generation; a joining lease with another interval is
    refused (``widgets/system_stats_runtime.py``). The renewal retires both displays' leases before it admits either,
    so the old owner retires with its last lease and the admissions share one new owner at the new interval."""
    m = frig
    m.rig.manager.set("widgets.family_activation.media", False)    # no media session behind the real ThreadManager
    for unit in m.manager.displays:
        m.monkeypatch.setattr(unit.presenter._binder, "_thread_manager", thread_manager)
    _family_on(m, "system_stats")
    assert not any(unit.presenter.presentation_for_widget_id("media") for unit in m.manager.displays)
    old = _system_stats_owners(m)
    assert old[0] is not None and all(owner is old[0] for owner in old)
    store = m.rig.manager
    interval = int(store.get("widgets.system_stats.sample_interval_seconds")) + 1
    m.rig.open()
    store.set("widgets.system_stats.sample_interval_seconds", interval)
    store.set("widgets.system_stats.show_cpu", not store.get_bool("widgets.system_stats.show_cpu"))
    _deliver()
    _close(m.rig)
    assert m.rig.stops == []
    new = _system_stats_owners(m)
    assert new[0] is not old[0] and old[0]._retired
    assert all(owner is new[0] for owner in new) and new[0]._sample_interval_ms == interval * 1000


def test_the_renewal_retires_on_every_display_before_it_admits_on_any(frig, monkeypatch):
    from rendering.quick.display_presenter import QuickDisplayPresenter

    m = frig
    events: list[str] = []
    retire, admit = QuickDisplayPresenter.retire_live_family_widget, QuickDisplayPresenter.admit_live_family_widgets

    def recording_retire(presenter, widget_id):
        events.append("retire")
        return retire(presenter, widget_id)

    def recording_admit(presenter, *args, **kwargs):
        events.append("admit")
        return admit(presenter, *args, **kwargs)

    monkeypatch.setattr(QuickDisplayPresenter, "retire_live_family_widget", recording_retire)
    monkeypatch.setattr(QuickDisplayPresenter, "admit_live_family_widgets", recording_admit)
    m.rig.open()
    m.rig.manager.set("widgets.clock.show_seconds", not m.rig.manager.get_bool("widgets.clock.show_seconds"))
    _deliver()
    _close(m.rig)
    assert m.rig.stops == []
    assert events.count("admit") == len(m.manager.displays) and "retire" in events
    assert events == sorted(events, key=lambda event: event != "retire")     # every retirement first


@pytest.mark.parametrize("key, leaf", [(key, leaf) for key, leaves in sorted(session_changes.INERT_LEAVES.items())
                                       if key != "widgets.global" for leaf in sorted(leaves)])
def test_a_leaf_with_no_runtime_reader_is_no_change_for_the_close(frig, key, leaf):
    m = frig
    store = m.rig.manager
    current = store.get(f"{key}.{leaf}")
    m.rig.open()
    store.set(f"{key}.{leaf}", _other(leaf, current) if not isinstance(current, str) else f"{current}1")
    _deliver()
    session = m.rig.engine._settings_session
    assert session.net_changed_keys(store) == []
    _close(m.rig)
    assert m.rig.stops == []


def test_negative_control_without_the_inert_entry_the_leaf_rebuilds(frig, monkeypatch):
    m = frig
    monkeypatch.setitem(session_changes.INERT_LEAVES, "widgets.gmail", frozenset())
    store = m.rig.manager
    m.rig.open()
    store.set("widgets.gmail.account_slot", f"{store.get('widgets.gmail.account_slot')}1")
    _deliver()
    _close(m.rig)
    assert m.rig.stops == REBUILD
