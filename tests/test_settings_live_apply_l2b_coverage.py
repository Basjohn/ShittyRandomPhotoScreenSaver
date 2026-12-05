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
    from core.feeds.news import NEWS_WIDGET_IDS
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
        widgets["global"] = _global(borderless=not bool(require_canonical_default("widgets.global.borderless")))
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
    meta = model.metaObject()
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


@pytest.mark.qt
def test_a_field_the_family_cannot_take_live_is_refused_before_anything_is_touched(qt_app):
    """System Stats' own text colour is not one of its live fields: the apply is refused and the bound card keeps its
    projection (the classifier never sends such a change here; this is the binder's own fence)."""
    from rendering.quick.widgets.family_binder import LiveApplyUnavailable
    from tests.test_settings_live_apply_l2b import _moved
    before, shadows = _store("system_stats")
    runtime, factory, binder, built = _bound_with_services(qt_app, 962, "system_stats", before, shadows)
    try:
        assert "system_stats" in built
        presentation = binder.presentation_for_widget_id("system_stats")
        stale = _projection(presentation)
        after = {**before, "system_stats": {"enabled": True, "color": _moved("system_stats", "color")}}
        with pytest.raises(LiveApplyUnavailable):
            binder.apply_live_appearance(after, shadows, ["system_stats"])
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
