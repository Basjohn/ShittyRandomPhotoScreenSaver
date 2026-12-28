"""Each Reddit card is on by its own tick alone, and everybody who asks which cards are on gives the same answer
(``core.settings.capability_activation.is_widget_switched_on``)."""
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
    (True, True, {"reddit", "reddit2"}), (True, False, {"reddit"}), (False, True, {"reddit2"}), (False, False, set())])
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
    said = describe_layout_slots(saved["layout_slots"], names={card: card for card in CARDS})[0].widgets
    assert set(said) & set(CARDS) == shown
    assert set(selected_setup_dependencies({"widgets": widgets})) & set(CARDS) == shown


@pytest.mark.parametrize("card, other", (CARDS, CARDS[::-1]))
@pytest.mark.parametrize("beside", (True, False))
def test_a_tick_is_about_its_own_card_alone(card, other, beside):
    """Guided Setup's ticks go this way."""
    for on in (True, False):
        before = _widgets(not on, beside) if card == "reddit" else _widgets(beside, not on)
        after = set_widget_switched_on(before, card, on)
        assert after == {**before, card: {**before[card], "enabled": on}}
        assert is_widget_switched_on(after, card) is on and is_widget_switched_on(after, other) is beside
