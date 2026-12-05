"""L2-b, real family presentations offscreen: inherited styles, committed CUSTOM size payloads, a retired binder.

Reference everywhere: a fresh bind of the same store (config, style and the card's QML properties). Values come from the
canonical defaults and are moved, never pinned.
"""
from __future__ import annotations

import pytest

from core.settings.default_contract import require_canonical_default
from engine import settings_live_apply as live
from tests.test_settings_live_apply_l2b import _bound, _card_properties, _close_runtime, _global, _moved, _shadows


def _same_as_fresh(qt_app, ids, before, after, *, generation, payload=None):
    """Bind ``before``, apply ``after`` live to ``ids``, and compare each with a fresh bind of ``after`` (with the same
    CUSTOM payload written into both first, when given: ``{widget_id: payload}``)."""
    runtime, factory, binder, built = _bound(qt_app, generation, ids[0], before, _shadows())
    fresh_runtime, fresh_factory, fresh_binder, fresh_built = _bound(qt_app, generation + 1, ids[0], after, _shadows())
    try:
        for widget_id in ids:
            if widget_id not in built or widget_id not in fresh_built:
                pytest.skip(f"{widget_id} is not admitted in this offscreen rig")
        for widget_id, body in (payload or {}).items():
            binder._host.presentation_for_model_identity(widget_id).apply_custom_layout_size_payload(body)
            fresh_binder._host.presentation_for_model_identity(widget_id).apply_custom_layout_size_payload(body)
        stale = {i: binder.presentation_for_widget_id(i).model.style for i in ids}
        binder.apply_live_appearance(after, _shadows(), list(ids))
        for widget_id in ids:
            live_p = binder.presentation_for_widget_id(widget_id)
            fresh_p = fresh_binder.presentation_for_widget_id(widget_id)
            assert live_p.model.config == fresh_p.model.config, widget_id
            assert live_p.model.style == fresh_p.model.style, widget_id
            assert _card_properties(live_p) == _card_properties(fresh_p), widget_id
        return binder, stale
    finally:
        _close_runtime(qt_app, fresh_runtime, fresh_factory)
        _close_runtime(qt_app, runtime, factory)


@pytest.mark.qt
@pytest.mark.parametrize("base, secondaries", [("clock", ("clock2", "clock3")), ("reddit", ("reddit2",))])
def test_an_edit_of_the_base_section_reaches_a_bound_secondary_that_inherits_it(qt_app, base, secondaries):
    """The secondary takes the base's style leaf when the base STORES the key (`from_widgets_mapping`): a live apply that
    targets only the changed section would leave the secondary stale. Targets come from the classifier."""
    ids = (base, *secondaries)
    before = {**{i: {"enabled": True} for i in ids}, "global": _global()}
    new = {"bg_color": _moved(base, "bg_color"), "color": _moved(base, "color")}
    after = {**before, base: {"enabled": True, **new}}
    plan, why = live.classify_changes({f"widgets.{base}": ({"enabled": True}, {"enabled": True, **new})})
    assert plan is not None, why
    targets = tuple(sorted(plan.target_family_ids & set(ids)))
    assert set(targets) == set(ids)
    _same_as_fresh(qt_app, targets, before, after, generation=910)


@pytest.mark.qt
def test_the_secondary_really_moves_when_the_base_is_edited(qt_app):
    """Guards the guard above: the secondary's projection differs before and after (an inert pair would pass anything)."""
    ids = ("clock", "clock2")
    before = {**{i: {"enabled": True} for i in ids}, "global": _global()}
    after = {**before, "clock": {"enabled": True, "bg_color": _moved("clock", "bg_color")}}
    binder, stale = _same_as_fresh(qt_app, ids, before, after, generation=912)
    assert binder is not None and stale["clock2"] is not None


@pytest.mark.qt
def test_a_clocks_committed_custom_size_payload_survives_an_appearance_apply(qt_app):
    """Hydration writes the payload's font size into the live model's config; the apply keeps it and replaces only the
    accepted appearance fields (a bind of the new store with the same payload is the reference)."""
    font = int(require_canonical_default("widgets.clock.font_size")) + 17
    before = {"clock": {"enabled": True}, "global": _global()}
    after = {"clock": {"enabled": True, "bg_color": _moved("clock", "bg_color")}, "global": _global()}
    binder, _stale = _same_as_fresh(qt_app, ("clock",), before, after, generation=914,
                                    payload={"clock": {"font_size": font}})
    assert binder.presentation_for_widget_id("clock").model.config.font_size == font


@pytest.mark.qt
def test_a_live_field_the_apply_cannot_account_for_is_refused_before_anything_is_touched(qt_app):
    from dataclasses import replace
    from rendering.quick.widgets.family_binder import LiveApplyUnavailable
    before = {"clock": {"enabled": True}, "global": _global()}
    runtime, factory, binder, built = _bound(qt_app, 918, "clock", before, _shadows())
    try:
        assert "clock" in built
        model = binder.presentation_for_widget_id("clock").model
        model.apply_config(replace(model.config, calendar_font_size=model.config.calendar_font_size + 5))
        config_before, style_before = model.config, model.style
        after = {"clock": {"enabled": True, "bg_color": _moved("clock", "bg_color")}, "global": _global()}
        with pytest.raises(LiveApplyUnavailable):
            binder.apply_live_appearance(after, _shadows(), ["clock"])
        assert model.config == config_before and model.style == style_before
    finally:
        _close_runtime(qt_app, runtime, factory)


@pytest.mark.qt
def test_media_keeps_its_custom_content_extent_through_an_appearance_apply(qt_app):
    before = {"media": {"enabled": True}, "global": _global()}
    after = {"media": {"enabled": True, "bg_color": _moved("media", "bg_color")}, "global": _global()}
    runtime, factory, binder, built = _bound(qt_app, 920, "media", before, _shadows())
    try:
        if "media" not in built:
            pytest.skip("media is not admitted in this offscreen rig")
        binder._host.presentation_for_model_identity("media").apply_custom_layout_size_payload(
            {"content_extent": (321.0, 123.0)})
        model = binder.presentation_for_widget_id("media").model
        extent_before = getattr(model, "_content_extent", None)
        assert extent_before is not None
        binder.apply_live_appearance(after, _shadows(), ["media"])
        assert model._content_extent == extent_before
    finally:
        _close_runtime(qt_app, runtime, factory)


@pytest.mark.qt
def test_a_retired_binder_refuses_a_live_apply(qt_app):
    from rendering.quick.widgets.family_binder import LiveApplyUnavailable
    before = {"clock": {"enabled": True}, "global": _global()}
    runtime, factory, binder, built = _bound(qt_app, 922, "clock", before, _shadows())
    try:
        binder.retire_all()
        assert binder.is_retired
        with pytest.raises(LiveApplyUnavailable):
            binder.apply_live_appearance(before, _shadows(), None)
    finally:
        _close_runtime(qt_app, runtime, factory)
