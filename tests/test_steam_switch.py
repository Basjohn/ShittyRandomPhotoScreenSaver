"""The Steam switch governs all four Steam cards, and a profile from before it did keeps every card it showed."""
import json
import uuid
from copy import deepcopy
from itertools import product

import pytest

from core.settings.default_settings import DEFAULT_SETTINGS
from core.settings.capability_activation import is_widget_switched_on, set_widget_switched_on
from core.settings.layout_slots import apply_layout_slot, layout_slot_cards, save_layout_slot, stored_layout_slot
from core.settings.settings_manager import SettingsManager
from core.settings.sst_io import (
    available_snapshot_categories, export_to_sst, import_from_sst,
)
from core.settings.steam_switch_input_compat import STEAM_SWITCH_VERSION_KEY, bridge_steam_switch
from rendering.quick.widgets.family_binder import default_ordinary_family_adapters
from rendering.quick.widgets.preferred_size_measurement import ordinary_instance_order

STEAM = ("steam_progress", "achievement_pulse", "abandonment_issues", "friend_pulse")
EVERY_CHOICE = [(switch, tuple(card for card, on in zip(STEAM, cards) if on))
                for switch in (False, True) for cards in product((False, True), repeat=4)]


def _shown(widgets):
    return {card for card in ordinary_instance_order(widgets, default_ordinary_family_adapters()) if card in STEAM}


def _shown_before(switch, cards):
    """What the older version showed: the switch hid Friend Pulse alone."""
    return {card for card in cards if switch or card != "friend_pulse"}


def _widgets(switch, cards, **sections):
    """A whole ``widgets`` root of the older version, as stored: it has no mark."""
    widgets = deepcopy(DEFAULT_SETTINGS["widgets"])
    del widgets["steam"][STEAM_SWITCH_VERSION_KEY]
    widgets["steam"]["enabled"] = switch
    for card in STEAM:
        widgets[card]["enabled"] = card in cards
    return widgets | sections


def _load(tmp_path, name):
    return SettingsManager(organization="Test", application=name, storage_base_dir=tmp_path)


def _profile(tmp_path, widgets=None):
    """A stored profile with these widgets, written past every guard as another version wrote it."""
    name = f"steam_switch_{uuid.uuid4().hex}"
    manager = _load(tmp_path, name)
    if widgets is not None:
        with manager._lock:
            manager._settings.setValue("widgets", widgets)
            manager._settings.sync()
    return name


@pytest.mark.parametrize("card", STEAM)
def test_the_switch_governs_every_steam_card(card):
    assert _shown(_widgets(True, (card,))) == {card}
    assert _shown(_widgets(False, (card,))) == set()


@pytest.mark.parametrize("switch, cards", EVERY_CHOICE)
def test_the_same_cards_are_shown_after_the_older_profile_is_read(switch, cards):
    older = _widgets(switch, cards)
    kept = deepcopy(older)
    bridged, _changed = bridge_steam_switch(older)
    assert _shown(bridged) == _shown_before(switch, cards)
    assert older == kept, "the stored value itself is never changed"
    assert bridge_steam_switch(bridged) == (bridged, False)
    # Only the switches move, and only where a card would have gone.
    if switch or _shown_before(switch, cards) == set():
        assert bridged == older | {"steam": older["steam"] | {STEAM_SWITCH_VERSION_KEY: 1}}


def test_a_profile_with_the_switch_off_keeps_its_card_and_the_switch_governs_from_then_on(tmp_path):
    name = _profile(tmp_path, _widgets(False, ("steam_progress", "friend_pulse")))
    manager = _load(tmp_path, name)
    assert manager.get("widgets.steam.enabled") is True
    assert _shown(manager.get("widgets")) == {"steam_progress"}

    manager.set("widgets.steam.enabled", False)
    manager.save()
    for _start in range(2):
        manager = _load(tmp_path, name)
        assert manager.get("widgets.steam.enabled") is False, "switched on once, not at every start"
        assert manager.get("widgets.steam_progress.enabled") is True
        assert _shown(manager.get("widgets")) == set()


def test_a_profile_without_a_steam_card_keeps_the_switch_off(tmp_path):
    fresh = _load(tmp_path, _profile(tmp_path))
    older = _load(tmp_path, _profile(tmp_path, _widgets(False, ("friend_pulse",))))
    for manager in (fresh, older):
        assert manager.get("widgets.steam.enabled") is False
        assert STEAM_SWITCH_VERSION_KEY in manager.get("widgets.steam")
    assert older.get("widgets.friend_pulse.enabled") is True, "nothing was shown, so nothing is touched"


def test_a_profile_from_before_the_switch_was_stored_keeps_its_card(tmp_path):
    widgets = _widgets(False, ("achievement_pulse",))
    del widgets["steam"]
    manager = _load(tmp_path, _profile(tmp_path, widgets))
    assert _shown(manager.get("widgets")) == {"achievement_pulse"}
    assert manager.get("widgets.steam.refresh_minutes") == DEFAULT_SETTINGS["widgets"]["steam"]["refresh_minutes"]


@pytest.mark.parametrize("switch, cards", EVERY_CHOICE)
def test_a_stored_layout_shows_the_same_cards_when_it_is_loaded(switch, cards):
    saved = save_layout_slot(_widgets(switch, cards), "1")["layout_slots"]
    bridged, _changed = bridge_steam_switch(_widgets(False, (), layout_slots=saved))
    assert bridged["steam"]["enabled"] is False, "a stored layout does not switch today's cards"
    assert _shown(apply_layout_slot(bridged, "1")) == _shown_before(switch, cards)


def _older_file(tmp_path, widgets):
    path = tmp_path / "older.sst"
    path.write_text(json.dumps({"settings_version": 2, "snapshot": {"widgets": widgets}}), encoding="utf-8")
    return str(path)


@pytest.mark.parametrize("merge", (True, False))
def test_an_older_settings_file_brings_its_cards_along(tmp_path, merge):
    manager = _load(tmp_path, _profile(tmp_path))
    path = _older_file(tmp_path, _widgets(False, ("abandonment_issues", "friend_pulse")))
    assert _shown(manager.get("widgets")) == set()
    assert import_from_sst(manager, path, merge=merge) is True
    assert _shown(manager.get("widgets")) == {"abandonment_issues"}


def test_a_newer_settings_file_keeps_its_switch_off(tmp_path):
    source = _load(tmp_path, _profile(tmp_path))
    source.set("widgets.steam_progress.enabled", True)
    path = str(tmp_path / "newer.sst")
    assert export_to_sst(source, path) is True
    target = _load(tmp_path, _profile(tmp_path))
    assert import_from_sst(target, path) is True
    assert target.get("widgets.steam.enabled") is False
    assert _shown(target.get("widgets")) == set()


def test_a_settings_file_that_says_nothing_of_steam_changes_nothing_of_it(tmp_path):
    manager = _load(tmp_path, _profile(tmp_path))
    before = manager.get("widgets.steam")
    path = _older_file(tmp_path, {"clock": {"position": "Top Left"}})
    assert available_snapshot_categories(path) == ("geometry",), "a place alone is no Widget Settings"
    assert import_from_sst(manager, path) is True
    assert manager.get("widgets.steam") == before


@pytest.mark.parametrize("part", (
    {"widgets": {"abandonment_issues": {"enabled": True}}},
    {"widgets.abandonment_issues.enabled": True},
    {"widgets": {"steam": {"refresh_minutes": 9}, "abandonment_issues": {"enabled": True}}},
), ids=("nested", "dotted", "steam without its switch"))
def test_a_part_of_a_profile_leaves_the_users_off_alone(tmp_path, part):
    manager = _load(tmp_path, _profile(tmp_path))
    for card in ("steam_progress", "friend_pulse"):
        manager.set(f"widgets.{card}.enabled", True)
    path = tmp_path / "part.sst"
    path.write_text(json.dumps({"snapshot": part}), encoding="utf-8")
    assert import_from_sst(manager, str(path)) is True
    assert manager.get("widgets.steam.enabled") is False
    assert _shown(manager.get("widgets")) == set()
    assert [manager.get(f"widgets.{card}.enabled") for card in STEAM] == [True, False, True, True], "each as chosen"


def test_what_the_older_switch_became_is_told(tmp_path, caplog):
    with caplog.at_level("INFO", logger=bridge_steam_switch.__module__):
        for a_file in (False, True):
            caplog.clear()
            bridge_steam_switch(_widgets(False, ("steam_progress", "friend_pulse")), a_file=a_file)
            assert "Friend Pulse" in caplog.text
        caplog.clear()
        bridge_steam_switch(_widgets(True, STEAM))
        assert caplog.text == "", "nothing changed for the cards"


@pytest.mark.parametrize("switch, cards", EVERY_CHOICE)
def test_every_reader_gives_the_displays_answer(switch, cards):
    """Stacking, a stored layout's contents and Quick Start show the cards the displays show."""
    from rendering.widget_descriptors import widgets_routed_off_monitors
    from ui.onboarding.state import selected_setup_dependencies
    from ui.widget_stack_predictor import build_widget_estimates

    widgets = _widgets(switch, cards)
    for card in STEAM:
        widgets[card] |= {"monitor": "2", "position": "Top Left"}
    shown = _shown(widgets)
    assert {card for card in STEAM if is_widget_switched_on(widgets, card)} == shown
    estimates = build_widget_estimates(widgets, defaults=DEFAULT_SETTINGS["widgets"])
    assert {estimate.widget_type.value for estimate in estimates} & set(STEAM) == shown
    assert set(widgets_routed_off_monitors(widgets, STEAM, {1})) == shown
    slot = stored_layout_slot(save_layout_slot(widgets, "1"), "1")
    assert {card for card, _section in layout_slot_cards(slot)} & set(STEAM) == shown
    settings = {"widgets": widgets}
    assert ("steam" in selected_setup_dependencies(settings)) is bool(shown)


@pytest.mark.parametrize("switch, cards", EVERY_CHOICE)
@pytest.mark.parametrize("card", STEAM)
@pytest.mark.parametrize("enabled", (True, False))
def test_switching_one_card_moves_no_other(switch, cards, card, enabled):
    widgets = _widgets(switch, cards)
    kept = deepcopy(widgets)
    assert _shown(set_widget_switched_on(widgets, card, enabled)) == \
        (_shown(kept) | {card} if enabled else _shown(kept) - {card})
    assert widgets == kept, "the stored value itself is never changed"


@pytest.mark.qt
def test_the_settings_page_leaves_the_mark_to_the_load(qt_app, tmp_path):
    from types import SimpleNamespace
    from unittest.mock import MagicMock, patch
    from ui.tabs import widgets_tab_steam

    tab = MagicMock()
    tab.steam_refresh_minutes = SimpleNamespace(value=lambda: 6)
    with patch.object(widgets_tab_steam, "_save_card", return_value={}):
        steam, *_cards = widgets_tab_steam.save_steam_settings(tab)
    assert set(steam) == set(DEFAULT_SETTINGS["widgets"]["steam"]) - {STEAM_SWITCH_VERSION_KEY}
    for older in ({}, {"steam": {"enabled": False}}, {"steam": {"enabled": False}, "friend_pulse": {"enabled": True}}):
        assert _load(tmp_path, _profile(tmp_path, older)).get(f"widgets.steam.{STEAM_SWITCH_VERSION_KEY}") == 1
