"""What the twelve card families do alike when a display takes their cards: who presents a card, when it is on, and in
which order its model, its services and its item come. Nothing is drawn: the display and the services are stand-ins.
"""
from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from core.settings.default_contract import require_canonical_default
from rendering.quick.media_artwork import MediaArtworkImageProvider
from rendering.quick.widgets.family_binder import default_ordinary_family_adapters
from rendering.quick.widgets.host import OverlayWidgetGeometry
from rendering.widget_runtime_services import get_runtime_service_ids_for_presentation, get_runtime_service_spec

pytestmark = pytest.mark.usefixtures("qt_app")

STEAM = ("steam_progress", "achievement_pulse", "abandonment_issues", "friend_pulse")
FEEDS = ("feeds_custom_1", "feeds_news_world")
WITH_SERVICE = ("weather", "media", "reddit", "reddit2", *FEEDS, "gmail", *STEAM, "system_stats", "system_audio_osd")
CARDS = ("clock", "clock2", "clock3", *WITH_SERVICE)
#: One service for all displays of a generation: such a card's model must know its generation.
SHARED_SERVICE = ("media", *FEEDS, "gmail", "steam_progress", "friend_pulse", "system_stats", "system_audio_osd")


def _adapter(widget_id, **actions):
    adapter, = [a for a in default_ordinary_family_adapters(**actions) if a.presentation_component(widget_id)]
    return adapter


def _widgets(widget_id, enabled=True):
    card = {"enabled": enabled, "name": "A", "feed_url": "https://a.example/feed"}
    return {"steam": {"enabled": True}, widget_id: card}


class _Display:
    """The stand-ins one build is given, and what it did with them in order."""

    def __init__(self, *, refuses=None, breaks=False):
        self.did, self.models, self.owned = [], [], set()
        self.refuses = refuses
        self.host = MagicMock(name="host")
        self.host.registered_image_provider.return_value = MediaArtworkImageProvider()

        def create(*_args, **_kwargs):
            self.did.append("item")
            if breaks:
                raise RuntimeError("the component does not load")
            return MagicMock(name="retained")
        self.host.create_family_widget.side_effect = create
        self.services = SimpleNamespace(
            has_runtime_service=lambda widget_id: widget_id in get_runtime_service_ids_for_presentation(widget_id)
            or widget_id in ("spotify_volume", "mute_button"),
            ensure_widget_service=self._ensure, retire_widget_service=self._retire)

    def _ensure(self, service_id, model, _widgets_config):
        self.did.append(service_id)
        self.models.append(model)
        if service_id == self.refuses:
            return None
        self.owned.add(service_id)
        return object()

    def _retire(self, service_id):
        found = service_id in self.owned
        self.owned.discard(service_id)
        return found

    def build(self, widget_id, **actions):
        return _adapter(widget_id, **actions).build(
            widget_id=widget_id, widgets_config=_widgets(widget_id), host=self.host,
            geometry=OverlayWidgetGeometry(10.0, 20.0, 600.0, 300.0),
            display_bounds=OverlayWidgetGeometry(0.0, 0.0, 1920.0, 1080.0), display_identity="screen:a",
            shadow_values=dict(require_canonical_default("widgets.shadows")),
            runtime_manager=self.services, runtime_generation=7)


@pytest.mark.parametrize("widget_id", CARDS)
def test_a_card_is_on_by_its_own_switch(widget_id):
    adapter = _adapter(widget_id)
    assert widget_id in adapter.enabled_instance_ids(_widgets(widget_id))
    assert widget_id not in adapter.enabled_instance_ids(_widgets(widget_id, enabled=False))
    assert widget_id not in adapter.enabled_instance_ids(_widgets(widget_id, enabled="off"))
    assert adapter.presentation_component("no_such_card") is None


@pytest.mark.parametrize("widget_id", STEAM)
def test_of_the_steam_cards_only_friend_pulse_asks_for_the_shared_switch_too(widget_id):
    widgets = _widgets(widget_id) | {"steam": {"enabled": False}}
    assert _adapter(widget_id).enabled_instance_ids(widgets) == (() if widget_id == "friend_pulse" else (widget_id,))


@pytest.mark.parametrize("widget_id", CARDS)
def test_a_card_has_its_services_before_its_item(widget_id):
    display = _Display()
    card = display.build(widget_id)
    assert display.did == [*get_runtime_service_ids_for_presentation(widget_id), "item"]
    assert all(model is card.model for model in display.models)
    assert display.host.create_family_widget.call_args.args == (_adapter(widget_id).presentation_component(widget_id),)
    if widget_id in SHARED_SERVICE:
        assert card.model._runtime_generation == 7
    card.model.retire()


@pytest.mark.parametrize("breaks", ("a service", "the item"))
@pytest.mark.parametrize("widget_id", WITH_SERVICE)
def test_a_card_that_cannot_be_built_leaves_nothing_behind(widget_id, breaks):
    """No service that nobody shows or retires before the display goes, and no model that still listens."""
    last = get_runtime_service_ids_for_presentation(widget_id)[-1]
    display = _Display(refuses=last if breaks == "a service" else None, breaks=breaks == "the item")
    if breaks == "the item":
        with pytest.raises(RuntimeError, match="does not load"):
            display.build(widget_id)
    else:
        assert display.build(widget_id) is None and "item" not in display.did
    assert display.owned == set()
    assert display.models and all(model._retired for model in display.models)


@pytest.mark.parametrize("widget_id", ("reddit", "reddit2", *FEEDS, *STEAM))
def test_a_click_says_which_card_it_was_on(widget_id):
    said = []
    action = {name: lambda *what: said.append(what) or 1
              for name in ("reddit_open_requested", "feed_open_requested", "steam_open_requested")}
    for actions in (action, {}):
        card = _Display().build(widget_id, **actions)
        handler = (card.model._article_action if widget_id == "steam_progress" else
                   vars(card)["_on_steam_action_requested" if widget_id in STEAM else "_on_open_requested"])
        what = ("store", "440") if widget_id in STEAM else ("https://a.example/1",)
        if actions:
            assert handler(*what) is True and said == [(widget_id, *what)]
        else:
            assert handler is None
        card.model.retire()


@pytest.mark.parametrize("widget_id", WITH_SERVICE)
def test_a_cards_model_takes_every_service_the_registry_names_for_it(widget_id):
    """The registry names the method; a name no model has would leave the card out without a word but a debug line."""
    model = _Display().build(widget_id).model
    for service_id in get_runtime_service_ids_for_presentation(widget_id):
        assert callable(getattr(model, get_runtime_service_spec(service_id).setter))
    model.retire()
