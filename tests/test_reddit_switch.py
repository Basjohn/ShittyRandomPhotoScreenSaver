"""Reddit's tick is the family's: a card of it is on while that tick and the card's own are. One function says so
(``core.settings.capability_activation.is_widget_switched_on``), out of ``shared_switch_section`` in the family catalogue,
and whoever asks goes through it."""
from __future__ import annotations

from copy import deepcopy

import pytest

from core.settings.capability_activation import is_widget_switched_on, set_widget_switched_on
from core.settings.default_settings import DEFAULT_SETTINGS

CARDS = ("reddit", "reddit2")


def _widgets(first: bool, second: bool) -> dict:
    widgets = deepcopy(DEFAULT_SETTINGS["widgets"])
    for card, on in zip(CARDS, (first, second), strict=True):
        widgets[card] |= {"enabled": on, "monitor": "2", "position": "Top Left"}
    widgets.setdefault("family_activation", {})["reddit"] = True
    return widgets


@pytest.mark.parametrize("first, second, shown", [
    (True, True, {"reddit", "reddit2"}), (True, False, {"reddit"}), (False, True, set()), (False, False, set())])
def test_everybody_who_asks_what_is_on_gives_the_same_answer(first, second, shown):
    from core.settings.layout_slots import describe_layout_slots, layout_slot_cards, save_layout_slot, stored_layout_slot
    from rendering.quick.widgets.family_binder import RedditFamilyAdapter
    from rendering.widget_descriptors import widgets_routed_off_monitors
    from ui.onboarding.state import selected_setup_dependencies
    from ui.widget_stack_predictor import build_widget_estimates

    widgets = _widgets(first, second)
    assert {card for card in CARDS if is_widget_switched_on(widgets, card)} == shown
    assert set(RedditFamilyAdapter().enabled_instance_ids(widgets)) == shown       # what is built, and so what fetches
    estimates = build_widget_estimates(widgets, defaults=DEFAULT_SETTINGS["widgets"])
    assert {estimate.widget_type.value for estimate in estimates} & set(CARDS) == shown
    assert set(widgets_routed_off_monitors(widgets, CARDS, {1})) == shown
    saved = save_layout_slot(widgets, "1")
    slot = stored_layout_slot(saved, "1")
    assert {card for card, _section in layout_slot_cards(slot)} & set(CARDS) == shown
    assert slot["widgets"]["reddit2"]["enabled"] is second, "a layout keeps the card's own choice"
    said = describe_layout_slots(saved["layout_slots"], names={card: card for card in CARDS})[0].widgets
    assert set(said) & set(CARDS) == shown
    assert set(selected_setup_dependencies({"widgets": widgets})) & set(CARDS) == shown


def test_the_first_cards_tick_writes_its_own_value_alone_and_the_second_ones_brings_reddit_with_it():
    off = _widgets(False, True)
    back = set_widget_switched_on(off, "reddit", True)
    assert back == {**off, "reddit": {**off["reddit"], "enabled": True}}
    assert set_widget_switched_on(back, "reddit", False) == off
    asked = set_widget_switched_on(_widgets(False, False), "reddit2", True)
    assert all(is_widget_switched_on(asked, card) for card in CARDS)
