"""L2-b coverage: the families a global chrome, frame or shadow change reaches on a default profile (System Audio OSD,
Feeds, System Stats, Achievement Pulse, Friend Pulse) are presented live, held to the family gate: the live-applied
projection equals a fresh bind's of the same store. Values come from the canonical defaults and are moved, never pinned.
"""
from __future__ import annotations

import pytest

from core.settings.default_contract import require_canonical_default
from tests.test_settings_live_apply_l2b import _bound, _card_properties, _chrome_moves, _close_runtime, _global, _shadows


def _feed_id() -> str:
    # A NEWS category is configured without a URL (a CUSTOM slot is not admitted until it has one). The rig gives no
    # thread manager, so nothing is fetched.
    from core.feeds.config import NEWS_WIDGET_IDS
    return NEWS_WIDGET_IDS[0]


_COVERED = ("system_audio_osd", "feed", "system_stats", "achievement_pulse", "friend_pulse")
_KINDS = ("global_chrome", "border_width", "borderless", "shadow")


def _bound_with_services(qt_app, generation, widget_id, widgets, shadows):
    # The OSD's shared system-mute lease needs the runtime generation.
    return _bound(qt_app, generation, widget_id, widgets, shadows, runtime_generation=generation)


def _store(widget_id: str, kind: str | None = None):
    """``(widgets, shadows)``: the default global section and shadows, moved by ``kind``. The Feeds family and the
    shared Steam section are switched on so their cards are admitted (both are off by default)."""
    widgets: dict[str, object] = {widget_id: {"enabled": True}, "global": _global(),
                                  "family_activation": {"feeds": True}, "steam": {"enabled": True}}
    shadows = _shadows()
    if kind == "global_chrome":
        widgets["global"] = _global(**_chrome_moves())
    elif kind == "border_width":
        width = require_canonical_default("widgets.global.card_border_width_px")
        widgets["global"] = _global(card_border_width_px=float(width) + 3.0)
    elif kind == "borderless":
        widgets["global"] = _global(borders="borderless")
    elif kind == "shadow":
        shadows = _shadows(3)
        if "text_opacity" in shadows:
            shadows["text_opacity"] = 0.25 if abs(float(shadows["text_opacity"]) - 0.25) > 1e-6 else 0.5
    return widgets, shadows


def _projection(presentation):
    model = presentation.model
    return model.config, getattr(model, "style", None), _card_properties(presentation)


def _constant_properties(model) -> dict[str, object]:
    """The model's QML properties declared constant: QML never re-reads them, so a live apply must not move one."""
    # The class's own, never ``model.metaObject()``: PySide ends that one with a model its C++ parent deletes, and with
    # it the class's ``staticMetaObject`` for every later test of the process.
    meta = type(model).staticMetaObject
    values: dict[str, object] = {}
    for index in range(meta.propertyOffset(), meta.propertyCount()):
        prop = meta.property(index)
        if prop.isConstant():
            value = prop.read(model)
            values[prop.name()] = value if not hasattr(value, "metaObject") else type(value).__name__
    return values


@pytest.mark.qt
@pytest.mark.parametrize("family", _COVERED)
@pytest.mark.parametrize("kind", _KINDS)
def test_a_global_change_presents_the_family_live_as_a_fresh_bind_would(qt_app, family, kind):
    widget_id = _feed_id() if family == "feed" else family
    before, before_shadows = _store(widget_id)
    after, after_shadows = _store(widget_id, kind)
    runtime, factory, binder, built = _bound_with_services(qt_app, 960, widget_id, before, before_shadows)
    fresh_runtime, fresh_factory, fresh_binder, fresh_built = _bound_with_services(qt_app, 961, widget_id, after,
                                                                                    after_shadows)
    try:
        assert widget_id in built and widget_id in fresh_built       # admitted: an unbound card would prove nothing
        presentation = binder.presentation_for_widget_id(widget_id)
        fresh = fresh_binder.presentation_for_widget_id(widget_id)
        stale = _projection(presentation)
        stale_constants = _constant_properties(presentation.model)
        assert binder.apply_live_appearance(after, after_shadows, [widget_id]) == (widget_id,)
        assert binder.presentation_for_widget_id(widget_id) is presentation        # the same owner, not a rebuilt one
        assert _projection(presentation) == _projection(fresh)
        # A constant property is never re-read by QML: the fresh bind must hold the value the live card already shows.
        assert _constant_properties(fresh.model) == stale_constants
        if _projection(fresh) == stale:
            # Only the OSD is untouched by a change (it has no surface material and no shadow); every other pair moves.
            assert family == "system_audio_osd" and kind in {"global_chrome", "shadow"}, (family, kind)
    finally:
        _close_runtime(qt_app, fresh_runtime, fresh_factory)
        _close_runtime(qt_app, runtime, factory)


def _qml_facing_objects(presentation):
    """The objects QML reads the card from: the model (every property it declares) and the retained card item (the
    style properties the host pushes onto it)."""
    from rendering.quick.widgets.host import _CARD_STYLE_BINDINGS
    return [(presentation.model, None), (presentation.item, {name for name, _attribute in _CARD_STYLE_BINDINGS})]


def _watch_notifies(presentation):
    """``{(object index, property name): (object, value before, [fired])}`` with the property's notify signal (taken from
    the meta-object) connected to a recorder, for every notifying property the QML side can read."""
    watched: dict[tuple[int, str], tuple[object, object, list[int]]] = {}
    for position, (obj, only) in enumerate(_qml_facing_objects(presentation)):
        meta = type(obj).staticMetaObject if only is None else obj.metaObject()      # as in ``_constant_properties``
        for index in range(meta.propertyCount()):
            prop = meta.property(index)
            name = prop.name()
            if (only is not None and name not in only) or not prop.hasNotifySignal() or prop.isConstant():
                continue
            fired: list[int] = []
            getattr(obj, bytes(prop.notifySignal().name()).decode()).connect(lambda *_args, _f=fired: _f.append(1))
            watched[(position, name)] = (obj, obj.property(name), fired)
    return watched


def _moved_without_notify(watched) -> list[str]:
    """The properties whose value differs from before the apply and whose notify signal did not fire (QML would keep
    painting the old value)."""
    return sorted(name for (_position, name), (obj, before, fired) in watched.items()
                  if not fired and obj.property(name) != before)


@pytest.mark.qt
@pytest.mark.parametrize("family", _COVERED)
@pytest.mark.parametrize("kind", _KINDS)
def test_every_qml_property_a_live_apply_moves_announces_its_change(qt_app, family, kind):
    """QML repaints only on a notify signal: a property whose value differs after the live apply must have fired its own
    notify signal (the equality gate above reads values through Python and cannot see a missing or wrong signal)."""
    widget_id = _feed_id() if family == "feed" else family
    before, before_shadows = _store(widget_id)
    after, after_shadows = _store(widget_id, kind)
    runtime, factory, binder, built = _bound_with_services(qt_app, 965, widget_id, before, before_shadows)
    try:
        assert widget_id in built
        presentation = binder.presentation_for_widget_id(widget_id)
        watched = _watch_notifies(presentation)
        assert watched                                                  # the walk found properties to watch
        assert binder.apply_live_appearance(after, after_shadows, [widget_id]) == (widget_id,)
        moved = [name for (_position, name), (obj, was, _fired) in watched.items() if obj.property(name) != was]
        if not (family == "system_audio_osd" and kind in {"global_chrome", "shadow"}):
            assert moved, (family, kind)                                # the pair moves something, so the gate is not vacuous
        assert _moved_without_notify(watched) == []
    finally:
        _close_runtime(qt_app, runtime, factory)


@pytest.mark.qt
def test_every_live_family_names_the_fields_it_may_move_live():
    """A family without an entry would take any moved field live (``movable is None``): each of the five has one."""
    from rendering.quick.widgets.family_binder import LIVE_APPLY_COMPONENTS, LIVE_MOVABLE_FIELDS
    expected = {"feeds", "system_stats", "achievement_pulse", "friend_pulse", "system_audio_osd"}
    assert expected <= LIVE_APPLY_COMPONENTS
    for component in expected:
        assert LIVE_MOVABLE_FIELDS.get(component), component


@pytest.mark.qt
@pytest.mark.parametrize("family", _COVERED)
def test_a_field_the_family_cannot_take_live_is_refused_before_anything_is_touched(qt_app, family, monkeypatch):
    """A moved field outside the family's ``LIVE_MOVABLE_FIELDS`` entry is refused and no owner is touched (the classifier
    never sends such a change here; this is the binder's own fence). The entry is narrowed to exclude one field the
    store moves, so the control needs no per-family store leaf."""
    from rendering.quick.widgets import family_binder
    from rendering.quick.widgets.family_binder import LiveApplyUnavailable, LIVE_MOVABLE_FIELDS
    widget_id = _feed_id() if family == "feed" else family
    component = {"feed": "feeds"}.get(family, family)
    before, shadows = _store(widget_id)
    # The borderless latch is the global change that moves config fields of every one of the five (border colours, the
    # OSD's card style); chrome, width and shadow move only style or nothing.
    after, after_shadows = _store(widget_id, "borderless")
    runtime, factory, binder, built = _bound_with_services(qt_app, 962, widget_id, before, shadows)
    try:
        assert widget_id in built
        presentation = binder.presentation_for_widget_id(widget_id)
        model = presentation.model
        stale = _projection(presentation)
        touched: list[str] = []
        real_apply = model.apply_config
        monkeypatch.setattr(model, "apply_config", lambda *a, **k: (touched.append("apply_config"), real_apply(*a, **k)))
        retained = binder._host.presentation_for_model_identity(widget_id)
        real_card = retained.set_card_style
        monkeypatch.setattr(retained, "set_card_style", lambda *a, **k: (touched.append("card"), real_card(*a, **k)))
        # Every field the live apply would move is taken out of the entry: the apply must refuse.
        monkeypatch.setitem(family_binder.LIVE_MOVABLE_FIELDS, component, frozenset({"__no_such_field__"}))
        assert component in LIVE_MOVABLE_FIELDS
        with pytest.raises(LiveApplyUnavailable):
            binder.apply_live_appearance(after, after_shadows, [widget_id])
        assert touched == []
        assert _projection(presentation) == stale
    finally:
        _close_runtime(qt_app, runtime, factory)


@pytest.mark.qt
def test_a_default_profiles_global_change_reaches_every_bound_family_live(qt_app):
    """The default store's bound families (the OSD among them) plus a Feed, System Stats and both Pulses: one global
    change applies to every one of them (before this, the OSD alone sent the whole change to a rebuild)."""
    before = {"global": _global(), "family_activation": {"feeds": True}, "steam": {"enabled": True},
              **{i: {"enabled": True} for i in (_feed_id(), "system_stats", "achievement_pulse", "friend_pulse")}}
    after = {**before, "global": _global(**_chrome_moves())}
    runtime, factory, binder, built = _bound_with_services(qt_app, 964, "clock", before, _shadows())
    try:
        bound = set(binder.bound_widget_ids)
        assert set(_COVERED) - {"feed"} | {_feed_id(), "clock"} <= bound
        applied = binder.apply_live_appearance(after, _shadows(), None)
        assert set(applied) == bound
    finally:
        _close_runtime(qt_app, runtime, factory)
