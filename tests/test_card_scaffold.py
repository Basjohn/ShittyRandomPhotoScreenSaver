"""What every retained card does alike: child geometry from CUSTOM, input admission, and the wrapper the host talks to.

Each card is built by its own family adapter over a stand-in for the display's scene, so nothing is drawn. What a card
does with its own state is in its own test file.
"""
from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from PySide6.QtQml import QQmlComponent, QQmlEngine

from core.settings.default_contract import require_canonical_default
from rendering.quick.media_artwork import MediaArtworkImageProvider
from rendering.quick.widgets.family_binder import default_ordinary_family_adapters
from rendering.quick.widgets.host import OverlayWidgetGeometry
from rendering.widget_descriptors import get_widget_runtime_descriptor

pytestmark = pytest.mark.usefixtures("qt_app")

CARDS = (
    "clock", "weather", "media", "reddit", "feeds_custom_1", "gmail", "steam_progress", "achievement_pulse",
    "abandonment_issues", "friend_pulse", "system_stats", "system_audio_osd",
)
WITH_CHILDREN = tuple(card for card in CARDS if card != "system_audio_osd")
#: These three give QML one property per child value; the others one map.
ONE_PROPERTY_EACH = ("achievement_pulse", "abandonment_issues", "friend_pulse")
#: Media and the volume display go on under the Expanded Visualizer and while paused: they show what is playing.
NEVER_SUSPENDED = ("media", "system_audio_osd")
WITH_INPUT = ("media", "reddit", "feeds_custom_1", "gmail", "achievement_pulse", "abandonment_issues", "friend_pulse")


@pytest.fixture
def build():
    """``build(widget_id)``: the card as the display makes it, and the stand-ins it was given."""
    models = []

    def make(widget_id):
        adapter = next(a for a in default_ordinary_family_adapters() if a.presentation_component(widget_id))
        host, retained = MagicMock(name="host"), MagicMock(name="retained")
        retained.is_retired = False
        host.create_family_widget.return_value = retained
        host.registered_image_provider.return_value = MediaArtworkImageProvider()
        card = adapter.build(
            widget_id=widget_id,
            widgets_config={"feeds_custom_1": {"enabled": True, "name": "A", "feed_url": "https://a.example/feed"}},
            host=host,
            geometry=OverlayWidgetGeometry(10.0, 20.0, 600.0, 300.0),
            display_bounds=OverlayWidgetGeometry(0.0, 0.0, 1920.0, 1080.0),
            display_identity="screen:a",
            shadow_values=dict(require_canonical_default("widgets.shadows")),
            runtime_manager=SimpleNamespace(has_runtime_service=lambda _widget_id: False),
            runtime_generation=7,
        )
        models.append(card.model)
        return SimpleNamespace(card=card, model=card.model, host=host, retained=retained)

    yield make
    for model in models:
        model.retire()


def _role(widget_id):
    roles = get_widget_runtime_descriptor(widget_id).custom_child_roles
    return next(role.role_id for role in roles if role.role_id in ("header", "separator", "location_text", "artwork"))


@pytest.mark.parametrize("widget_id", WITH_CHILDREN)
def test_qml_sees_a_child_change_once_and_its_return_to_the_authored_size(build, widget_id):
    model, role = build(widget_id).model, _role(widget_id)
    name = "customHeaderWidthScale" if widget_id in ONE_PROPERTY_EACH else "customChildGeometry"
    engine = QQmlEngine()
    component = QQmlComponent(engine)
    component.setData(f"""import QtQml
        QtObject {{ required property var card; property int reads: 0
                    property string seen: {{ reads += 1; return JSON.stringify(card.{name}) }} }}""".encode(), "")
    item = component.createWithInitialProperties({"card": model})
    assert item is not None, component.errorString()
    told = []
    model.customGeometryChanged.connect(lambda: told.append(1))
    authored = item.property("seen")

    for nothing in (None, "damaged", {}, {role: "damaged"}, {role: {}}, {"no_such_role": {"width_scale": 1.2}}):
        assert model.set_custom_child_geometry(nothing) is False
    assert told == []

    payload = {role: {"width_scale": 1.2, "height_scale": 1.2}}
    assert model.set_custom_child_geometry(payload) is True
    assert model.set_custom_child_geometry(payload) is False
    assert told == [1] and "1.2" in item.property("seen") and item.property("reads") == 2

    assert model.set_custom_child_geometry(None) is True
    assert told == [1, 1] and item.property("seen") == authored
    item.deleteLater()


@pytest.mark.parametrize("widget_id", (*ONE_PROPERTY_EACH, "media"))
def test_a_property_for_one_value_of_one_child_follows_that_child_alone(build, widget_id):
    model = build(widget_id).model
    meta = model.metaObject()
    own = [name for name in (meta.property(i).name() for i in range(meta.propertyCount()))
           if name.startswith("custom") and name != "customChildGeometry"]
    assert own and all(meta.property(meta.indexOfProperty(name)).notifySignal().name() == b"customGeometryChanged"
                       for name in own)
    ends = {"width_scale": ("WidthScale", "HeightScale", "Scale"), "height_scale": ("WidthScale", "HeightScale", "Scale"),
            "x_offset": ("XOffset",), "y_offset": ("YOffset",), "alignment": ("Alignment",), "anchor": ("Anchor",)}
    followed: dict[str, str] = {}
    moved: set[str] = set()
    authored = {name: getattr(model, name) for name in own}
    for role in get_widget_runtime_descriptor(widget_id).custom_child_roles:
        side = "left" if role.authored_alignment == "right" else "right"
        for field, value in {"width_scale": 1.2, "height_scale": 1.2, "x_offset": 0.2, "y_offset": 0.2,
                             "alignment": side, "anchor": "top_right"}.items():
            model.set_custom_child_geometry({role.role_id: {field: value}})
            for name in own:
                if getattr(model, name) != authored[name]:
                    assert getattr(model, name) == (pytest.approx(value) if isinstance(value, float) else value)
                    end = next(end for end in ends[field] if name.endswith(end))
                    # Every Property of one name (customSeek...) follows the same child.
                    assert followed.setdefault(name.removesuffix(end), role.role_id) == role.role_id
                    moved.add(name)
                    if field == "alignment":
                        assert authored[name] == role.authored_alignment
            model.set_custom_child_geometry(None)
            assert {name: getattr(model, name) for name in own} == authored
    assert moved == set(own) and len(set(followed.values())) == len(followed)


@pytest.mark.parametrize("widget_id", WITH_CHILDREN)
def test_a_layout_hands_the_card_its_box_and_its_children(build, widget_id, monkeypatch):
    """CUSTOM's live edit, a saved layout and a slot all come through the one handler the card gave its item."""
    built, role = build(widget_id), _role(widget_id)
    handler, = built.retained.set_custom_layout_size_payload_handler.call_args.args
    order = []
    for name in ["set_custom_child_geometry"] + ([] if widget_id == "clock" else ["set_content_extent"]):
        monkeypatch.setattr(built.model, name, lambda *args, _name=name: order.append((_name, args)))

    children = {role: {"width_scale": 1.2}}
    handler({"content_extent": (640, 420), "child_geometry": children})
    expected = [("set_custom_child_geometry", (children,))]
    if widget_id == "achievement_pulse":
        # A trimmed width is valid only once the saved Header is known to be on the right.
        expected = expected + [("set_content_extent", (640, 420))]
    elif widget_id != "clock":
        expected = [("set_content_extent", (640, 420))] + expected
    assert order == expected

    order.clear()
    handler({})
    assert ("set_custom_child_geometry", (None,)) in order
    assert widget_id == "clock" or ("set_content_extent", (None, None)) in order


@pytest.mark.parametrize("widget_id", [card for card in CARDS if card != "clock"])
def test_a_layout_without_a_box_gives_the_size_back_to_settings(build, widget_id):
    built = build(widget_id)
    handler, = built.retained.set_custom_layout_size_payload_handler.call_args.args
    size = [name for name in ("authoredWidth", "preferredWidth", "contentExtentWidth") if hasattr(built.model, name)][0]
    authored = getattr(built.model, size)
    handler({"content_extent": (1500, 900)})
    assert getattr(built.model, size) == pytest.approx(1500) and authored != pytest.approx(1500)
    for nothing in ({"content_extent": (1500,)}, {"font_size": 72}, {}):
        handler(nothing)
        assert getattr(built.model, size) == authored


@pytest.mark.parametrize("widget_id", ("gmail", "reddit"))
def test_a_layout_hands_a_card_with_columns_their_order(build, widget_id):
    from rendering.quick.column_rails import COLUMN_RAIL_IDS

    built = build(widget_id)
    handler, = built.retained.set_custom_layout_size_payload_handler.call_args.args
    order = tuple(reversed(COLUMN_RAIL_IDS[widget_id]))
    handler({"column_rails": list(order)})
    assert built.model._custom_column_order == order
    handler({})
    assert built.model._custom_column_order is None


@pytest.mark.parametrize("as_mapping", (True, False))
@pytest.mark.parametrize("widget_id", WITH_INPUT)
def test_a_card_takes_the_pointer_only_while_the_display_lets_it(build, widget_id, as_mapping):
    built = build(widget_id)
    widget, handler = built.host.set_widget_input_state_handler.call_args.args
    assert widget is built.retained
    for state, takes in (
        ({}, False),
        ({"ctrl_held": True}, True),
        ({"ctrl_held": True, "exiting": True}, False),
        ({"interaction_mode_enabled": True}, True),
        ({"interaction_mode_enabled": True, "admission_open": False}, False),
    ):
        before = built.model.interactionEnabled
        changed = handler(state if as_mapping else SimpleNamespace(**state))
        assert built.model.interactionEnabled is takes and changed is (before != takes), state


@pytest.mark.parametrize("widget_id", sorted(set(CARDS) - set(WITH_INPUT)))
def test_the_other_cards_take_no_input_state(build, widget_id):
    assert not build(widget_id).host.set_widget_input_state_handler.called


@pytest.mark.parametrize("widget_id", CARDS)
def test_the_host_moves_fades_and_retires_a_card_through_its_item(build, widget_id):
    built = build(widget_id)
    card, retained = built.card, built.retained
    assert card.item is retained.item
    assert built.host.create_family_widget.call_args.kwargs["initial_properties"] != {}
    retained.add_retirement_callback.assert_any_call(built.model.retire)
    cover = [call.args for call in retained.set_cover_handler.call_args_list]
    assert cover == ([] if widget_id in NEVER_SUSPENDED else [(built.model.set_presentation_covered,)])

    geometry = OverlayWidgetGeometry(1.0, 2.0, 300.0, 200.0)
    card.set_geometry(geometry)
    retained.set_geometry.assert_called_once_with(geometry)
    card.set_fade_opacity(0.25)
    retained.set_fade_opacity.assert_called_with(0.25)

    retained.retire.return_value = True
    assert card.retire() is True
    retained.retire.assert_called_once_with()
