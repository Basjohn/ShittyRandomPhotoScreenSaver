"""L7-a: the shared family sections and the layout slots no longer take the full rebuild at the Settings exit.

* ``widgets.steam`` (the switch, privacy mode, refresh and the connection icon) and ``widgets.feeds.refresh_minutes``
  are read at admission (the Steam and Feed cards' configs, the Steam cards' switch, the Friend Pulse, Games
  You Follow and feed services): ``RENEWED_FAMILY_READ``, carried by the close's renewal, equal to a fresh start.
* ``widgets.layout_slots`` is read by the slot save and load actions when used (``LAYOUT_SLOTS_READ``).

The real display manager (two offscreen displays, never shown) through the real session over a real store. Controls:
without the entries the close rebuilds.
"""
from __future__ import annotations

import pytest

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


def _session_writing(m, values: dict, *, live_while_open: bool = True) -> None:
    m.rig.open()
    for key, value in values.items():
        m.rig.manager.set(key, value)
    _deliver()
    session = m.rig.engine._settings_session
    assert (session.live_blocked is None and not session.live_disabled) is live_while_open
    _close(m.rig)


def _bound(m, widget_id):
    return [unit.presenter.presentation_for_widget_id(widget_id) for unit in m.manager.displays]


STEAM_CARDS = ("friend_pulse", "abandonment_issues", "achievement_pulse")


def _steam_cards_on(m):
    m.rig.manager.set("widgets.steam.enabled", True)
    for widget_id in STEAM_CARDS:
        _family_on(m, widget_id)


def test_the_shared_steam_leaves_are_renewed_and_equal_a_fresh_start(frig):
    m = frig
    _steam_cards_on(m)
    store = m.rig.manager
    before = [_projection(unit) for unit in m.manager.displays]
    privacy = "Strict" if str(store.get("widgets.steam.privacy_mode")).title() != "Strict" else "Rich"
    _session_writing(m, {"widgets.steam.privacy_mode": privacy,
                         "widgets.steam.refresh_minutes": int(store.get("widgets.steam.refresh_minutes")) + 1,
                         "widgets.steam.show_connection_info_icon":
                             not store.get_bool("widgets.steam.show_connection_info_icon")})
    _assert_equals_a_fresh_start(m)
    assert [_projection(unit) for unit in m.manager.displays] != before
    assert all(presentation.model.config.privacy_mode == privacy for presentation in _bound(m, "friend_pulse"))


def test_the_steam_switch_takes_every_steam_card_out_at_the_close_as_a_fresh_start_does(frig):
    m = frig
    _steam_cards_on(m)
    _session_writing(m, {"widgets.steam.enabled": False})
    _assert_equals_a_fresh_start(m)
    for widget_id in STEAM_CARDS:
        assert _bound(m, widget_id) == [None] * len(m.manager.displays)


def test_the_feeds_refresh_reaches_every_renewed_feed_service(frig):
    m = frig
    _family_on(m, "feeds_news_world")
    store = m.rig.manager
    minutes = int(store.get("widgets.feeds.refresh_minutes")) + 5
    _session_writing(m, {"widgets.feeds.refresh_minutes": minutes})
    _assert_equals_a_fresh_start(m)
    services = [presentation.model._runtime_service for presentation in _bound(m, "feeds_news_world")]
    assert services and all(service.config.refresh_minutes == minutes for service in services)


def test_the_layout_slots_keep_the_generation(frig):
    m = frig
    store = m.rig.manager
    _session_writing(m, {"widgets.layout_slots.version": int(store.get("widgets.layout_slots.version") or 0) + 1})
    assert m.rig.stops == []


@pytest.mark.parametrize("root, leaf", [("widgets.steam", "refresh_minutes"), ("widgets.feeds", "refresh_minutes"),
                                        ("widgets.layout_slots", "version")])
def test_negative_control_without_the_entries_a_shared_section_rebuilds(frig, monkeypatch, root, leaf):
    m = frig
    monkeypatch.delitem(live.APPEARANCE_TABLE[root], leaf)
    store = m.rig.manager
    _session_writing(m, {f"{root}.{leaf}": int(store.get(f"{root}.{leaf}") or 0) + 1}, live_while_open=False)
    assert m.rig.stops == REBUILD
