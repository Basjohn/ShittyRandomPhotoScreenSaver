"""Arrange Apply crosses the real Settings journal and retained display owners, with hidden Quick windows."""
from __future__ import annotations

from PySide6.QtCore import QRect
import pytest

from tests.test_settings_live_family_presence_l3a import (  # noqa: F401
    two_displays, frig, _assert_equals_a_fresh_start,
)
from tests.test_settings_live_edit_l2c import real_rig, _deliver  # noqa: F401
from tests.test_settings_session_l2_journal import rig, _close  # noqa: F401
from tests.test_settings_live_visualizer_presence_l3b import vrig, _admit_at_start  # noqa: F401


def _renewed(before):
    """Every owner of ``before`` was replaced by the close's renewal (a new card, never the retained one)."""
    return all(unit.presenter.presentation_for_widget_id(wid) not in (None, owner)
               for (unit, wid), owner in before.items())


def test_arrange_apply_keeps_generation_and_renews_the_cards(frig):
    from ui.onboarding.arrange import ArrangePage

    m = frig
    # The hidden two-unit rig repeats one physical screen; Arrange must see its unique physical identity once.
    live_displays = ArrangePage._live_displays
    m.monkeypatch.setattr(ArrangePage, "_live_displays", lambda page: live_displays(page)[:1])
    m.rig.open()
    owners = {(unit, wid): unit.presenter.presentation_for_widget_id(wid)
              for unit in m.manager.displays for wid in unit.presenter.bound_widget_ids}
    page = ArrangePage(m.rig.manager)
    try:
        item = next(item for item in page.model.session.items() if item.model_identity == "clock")
        for offset in (47, 23):
            item = next(item for item in page.model.session.items() if item.model_identity == "clock")
            page.model.move(item.source_key, QRect(item.current_global_rect).translated(offset, 31), snap=False)
            page.model.scale(item.source_key, 1.1)
            assert page.model.pending and page.apply()
            _deliver()
        _close(m.rig)
        assert m.rig.stops == []
        assert _renewed(owners)                     # the close renews every card; each equals a fresh start's
        _assert_equals_a_fresh_start(m)
    finally:
        page.deleteLater()


def test_ordinary_position_and_margin_renew_every_owner_to_a_fresh_starts(frig):
    m = frig
    before = {(u, wid): u.presenter.presentation_for_widget_id(wid)
              for u in m.manager.displays for wid in u.presenter.bound_widget_ids}
    m.rig.open()
    m.rig.manager.set("widgets.clock.position", "Bottom Left")
    m.rig.manager.set("widgets.clock.margin", 39)
    _deliver()
    _close(m.rig)
    assert _renewed(before)
    _assert_equals_a_fresh_start(m)


def test_geometry_and_presence_admit_the_new_instance_and_renew_the_rest(frig):
    m = frig
    before = {(u, wid): u.presenter.presentation_for_widget_id(wid)
              for u in m.manager.displays for wid in u.presenter.bound_widget_ids}
    m.rig.open()
    m.rig.manager.set("widgets.clock3.enabled", True)
    m.rig.manager.set("widgets.clock3.position", "Bottom Left")
    _deliver()
    _close(m.rig)
    assert _renewed(before)
    _assert_equals_a_fresh_start(m)


def test_unavailable_ordinary_route_retires_the_affected_instance_and_readmits(frig):
    m = frig
    unrelated = {(u, wid): u.presenter.presentation_for_widget_id(wid)
                 for u in m.manager.displays for wid in u.presenter.bound_widget_ids if wid != "clock2"}
    m.rig.open()
    m.rig.manager.set("widgets.clock2.monitor", "99")
    _close(m.rig)
    assert all(u.presenter.presentation_for_widget_id("clock2") is None for u in m.manager.displays)
    _assert_equals_a_fresh_start(m)
    m.rig.open()
    m.rig.manager.set("widgets.clock2.monitor", "ALL")
    _close(m.rig)
    assert all(u.presenter.presentation_for_widget_id("clock2") is not None for u in m.manager.displays)
    assert _renewed(unrelated)
    _assert_equals_a_fresh_start(m)


def test_a_binding_only_change_is_geometry_the_renewal_carries():
    from engine.settings_live_apply import classify_changes, GEOMETRY
    before = {"clock": {"monitor": "1", "screen": "screen:a"}}
    after = {"clock": {"monitor": "1", "screen": "screen:b"}}
    plan, why = classify_changes({"widgets.monitor_bindings": (before, after)})
    assert plan is not None, why
    assert plan.groups == {GEOMETRY}


def test_reset_scaled_custom_clock_restores_authored_payload_and_fresh_geometry(frig):
    from ui.onboarding.arrange import ArrangePage

    m = frig
    live_displays = ArrangePage._live_displays
    m.monkeypatch.setattr(ArrangePage, "_live_displays", lambda page: live_displays(page)[:1])
    page = ArrangePage(m.rig.manager)
    try:
        m.rig.open()
        item = next(item for item in page.model.session.items() if item.model_identity == "clock")
        page.model.scale(item.source_key, 1.7)
        assert page.apply()
        _close(m.rig)
        _assert_equals_a_fresh_start(m)
        m.rig.open()
        item = next(item for item in page.model.session.items() if item.model_identity == "clock")
        page.model.reset(item.source_key)
        assert page.apply()
        _close(m.rig)
        _assert_equals_a_fresh_start(m)
    finally:
        page.deleteLater()


def test_unavailable_visualizer_route_retires_locally_and_return_readmits_after_unpark(vrig):
    m = vrig
    owner = _admit_at_start(m)
    ready = []
    m.monkeypatch.setattr(m.manager, "_expanded_display_ready", lambda: ready.append(
        m.manager._quick_visualizer_owner.session_parked))
    m.rig.open()
    m.rig.manager.set("widgets.spotify_visualizer.monitor", "99")
    m.rig.manager.set("widgets.media.monitor", "99")
    _close(m.rig)
    assert owner.is_retired and m.manager._quick_visualizer_owner is None and m.rig.stops == []
    m.rig.open()
    m.rig.manager.set("widgets.spotify_visualizer.monitor", "ALL")
    m.rig.manager.set("widgets.media.monitor", "ALL")
    _close(m.rig)
    new = m.manager._quick_visualizer_owner
    assert new is not None and new is not owner and not new.session_parked
    assert m.rig.stops == [] and ready == [False]


def _record_transfers(m, *, run=True):
    """The retained transfer owner's calls (``run``: pass each on; the stand-in owner cannot be moved for real)."""
    owner = m.manager._quick_custom_layout_owner
    transfers: list = []
    real = owner.transfer_visualizer_presentation_to
    m.monkeypatch.setattr(owner, "transfer_visualizer_presentation_to",
                          lambda target: transfers.append(target) or (real(target) if run else True))
    return transfers


def _distinct_screens(m):
    """The rig's two displays stand on one physical screen, so both carry its signature and a numbered route bound to
    it matches twice (unresolved). The second display gets its own identity; the first keeps the real one, so every
    stored binding to it still resolves."""
    from core.settings import monitor_routes

    real = monitor_routes.current_screen_identities()
    m.monkeypatch.setattr(monitor_routes, "current_screen_identities", lambda: (real[0], "rig:second-display"))


def _visualizer_on(m, index):
    m.rig.manager.set("widgets.spotify_visualizer.monitor", str(index + 1))
    m.rig.manager.set("widgets.media.monitor", str(index + 1))      # outside CUSTOM the Visualizer follows Media's route


def test_a_released_visualizer_moved_to_another_display_is_admitted_there_with_no_retained_transfer(vrig):
    """The box's "retained transfer" premise predates the renewal: the open releases the owner
    (Pause_Controls_and_Hidden_Work.md decision 2) and the close admits a fresh one on the stored display (the
    start-up's unit choice), so nothing is transferred."""
    m = vrig
    _distinct_screens(m)
    old = _admit_at_start(m)
    first = m.manager._quick_visualizer_unit
    other = next(unit for unit in m.manager.displays if unit is not first)
    transfers = _record_transfers(m)
    m.rig.open()
    _visualizer_on(m, other.screen_index)
    _deliver()
    assert m.manager._quick_visualizer_owner is None and old.is_retired     # released at the open, none admitted
    _close(m.rig)
    new = m.manager._quick_visualizer_owner
    assert m.rig.stops == [] and m.reloads == [] and transfers == []
    assert old.is_retired and new is not None and new is not old and not new.session_parked
    assert m.manager._quick_visualizer_unit is other and other.visualizer_owner is new
    assert first.visualizer_owner is None


def test_control_the_geometry_stage_alone_moves_no_owner_the_renewal_places_it(vrig):
    """Control: with the owner left on the old display (as without the renewal) and the store naming the other, the
    geometry stage leaves it there and transfers nothing (L7-b retired its transfer and retirement branches, which only
    an owner kept through the close needed): placing the owner on the stored display is the renewal's alone."""
    m = vrig
    _distinct_screens(m)
    owner = _admit_at_start(m)
    first = m.manager._quick_visualizer_unit
    other = next(unit for unit in m.manager.displays if unit is not first)
    transfers = _record_transfers(m, run=False)
    _visualizer_on(m, other.screen_index)
    m.manager._widgets_config_snapshot = m.rig.manager.get_widgets_map()
    m.manager.apply_live_geometry()
    assert transfers == [] and m.manager._quick_visualizer_owner is owner
    assert m.manager._quick_visualizer_unit is first and first.visualizer_owner is owner


def test_geometry_owner_failure_logs_stage_and_uses_existing_recovery(frig, caplog):
    m = frig
    m.rig.open()
    m.rig.manager.set("widgets.clock.position", "Bottom Left")
    def refuse(_config):
        raise RuntimeError("injected retained binding failure")
    m.monkeypatch.setattr(m.manager.displays[0].presenter, "refresh_live_geometry", refuse)
    with caplog.at_level("WARNING"):
        _close(m.rig)
    assert m.rig.stops == [{"exit_app": False, "reason": "settings"}]
    assert "retained geometry" in caplog.text and "injected retained binding failure" in caplog.text


def test_arrange_updates_the_visualizer_rect_through_the_renewed_owner_without_replacing_the_display(frig):
    from PySide6.QtGui import QGuiApplication
    from tests._visualizer_presentation import make_visualizer_owner
    from tests.test_qtquick_custom_layout_owner import _configure_visualizer, _LiveCommitEngine
    from ui.onboarding.arrange import ArrangePage

    m = frig
    physical = list(QGuiApplication.screens())[:1]
    m.monkeypatch.setattr(QGuiApplication, "screens", staticmethod(lambda: physical))
    settings = m.rig.manager
    for key, value in {"family_activation.visualizers": True, "spotify_visualizer.enabled": True,
                       "spotify_visualizer.visualizers_enabled": True, "spotify_visualizer.mode": "spectrum",
                       "spotify_visualizer.monitor": "ALL", "media.monitor": "ALL"}.items():
        settings.set(f"widgets.{key}", value)
    m.manager.replace_widgets_snapshots()
    unit = m.manager.displays[0]
    engine = _LiveCommitEngine()
    owner = make_visualizer_owner(unit.runtime, initial_mode="spectrum", bar_count=24,
                                  engine_factory=lambda _count: engine,
                                  committed_layout_profile_resolver=m.manager._resolve_quick_visualizer_layout_profile)
    _configure_visualizer(owner)
    owner.bind(engine_generation=3, activation_id=5)
    owner._apply_resolved_presentation(owner._resolve_current_presentation())
    owner.start(interval_s=1000.)
    unit.attach_visualizer_owner(owner)
    m.manager._quick_visualizer_owner, m.manager._quick_visualizer_unit = owner, unit
    live_displays = ArrangePage._live_displays
    m.monkeypatch.setattr(ArrangePage, "_live_displays", lambda page: live_displays(page)[:1])
    page = ArrangePage(settings)
    try:
        identities = (unit.runtime, unit.runtime.window)
        m.rig.open()
        assert "paused" in owner.park_reasons
        item = next(item for item in page.model.session.items() if item.model_identity == "spotify_visualizer")
        page.model.move(item.source_key, QRect(item.current_global_rect).translated(83, 41), snap=False)
        page.model.scale(item.source_key, 1.13)
        assert page.apply()
        _deliver()
        _close(m.rig)
        # The close renews the Visualizer (a fresh owner from the store, unparked); the display's runtime and window stay.
        renewed = m.manager._quick_visualizer_owner
        assert m.rig.stops == [] and owner.is_retired and renewed is not None and renewed is not owner
        assert not renewed.is_retired and "paused" not in renewed.park_reasons
        assert (unit.runtime, unit.runtime.window) == identities
        actual = renewed._resolve_current_presentation()
        # A fresh owner's normal startup hydration is the oracle (planar viewports fit uniformly, so their
        # projected height can differ from the integer persisted rect by more than half a pixel). The renewed owner was
        # admitted at the unpark, after the geometry stage: its record reaches the item with its first publication, so
        # the record its route resolves is compared.
        from widgets.spotify_visualizer.visualizer_host_binding import VisualizerHostBinding
        fresh = make_visualizer_owner(unit.runtime, initial_mode="spectrum", bar_count=24,
                                      engine_factory=lambda _count: _LiveCommitEngine())
        try:
            _configure_visualizer(fresh)
            VisualizerHostBinding._configure_committed_layout(unit, fresh, settings.get_widgets_map(), "spectrum")
            expected = fresh._resolve_current_presentation()
            assert actual.outer_rect == expected.outer_rect
            assert actual.viewport_extent == expected.viewport_extent
        finally:
            fresh.retire()
    finally:
        page.deleteLater()
        for held in {owner, m.manager._quick_visualizer_owner} - {None}:
            if not held.is_retired:
                held.retire()
            if unit.visualizer_owner is held:
                unit.detach_visualizer_owner(held)
        m.manager._quick_visualizer_owner = m.manager._quick_visualizer_unit = None


@pytest.mark.parametrize("key,previous,current", [
    ("widgets", {"clock": {}}, {"clock": {"position": "Custom"}}),
    ("widgets.clock", {"position": "Top Left"}, {"position": "Custom", "unknown_layout_option": True}),
    ("widgets.custom_layout", {"version": 1, "displays": {}}, {"version": 1, "displays": {}, "unknown": True}),
])
def test_unknown_geometry_keys_remain_fail_closed(key, previous, current):
    from engine.settings_live_apply import classify_changes
    assert classify_changes({key: (previous, current)})[0] is None
