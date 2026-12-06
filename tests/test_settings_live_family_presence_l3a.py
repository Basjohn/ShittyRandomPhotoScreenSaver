"""L3-a: a Settings session that turns a widget family or one instance on or off closes WITHOUT a rebuild.

The real display manager (two offscreen displays, never shown) driven through the real session over a real store, as
L3-b's tests drive it. The reference for every end state is a FRESH START: a second real ``DisplayManager`` built from
the same store (``initialize_displays``, the start-up bind), never a value the test hands to both sides. Values are
test-owned switches moved from what the store holds, never an operator's.
"""
from __future__ import annotations

import gc
import logging
import weakref
from types import SimpleNamespace

import pytest
from PySide6.QtCore import QCoreApplication

from engine import settings_live_apply as live
from tests.test_settings_live_apply_l2b import _card_properties
from tests.test_settings_live_edit_l2c import _deliver, real_rig  # noqa: F401  (fixtures)
from tests.test_settings_live_apply_l2b_manager import _two_displays
from tests.test_settings_session_l2_journal import _close, rig  # noqa: F401  (fixture)

REBUILD = [{"exit_app": False, "reason": "settings"}]
_INSTANCE = "clock3"
_SWITCH = f"widgets.{_INSTANCE}.enabled"
_FAMILY = "widgets.family_activation.clocks"
_CLOCKS = ("clock", "clock2", "clock3")


@pytest.fixture
def two_displays(qt_app, settings_manager, monkeypatch, qtbot):
    """Test-owned presence, independent of the operator-editable default switches."""
    from core.settings.widget_family_catalog import get_widget_family_catalog

    settings_manager.set("widgets.family_activation", {
        family.family_id: family.family_id in {"clocks", "media"}
        for family in get_widget_family_catalog()
    })
    for widget_id, enabled in {"clock": True, "clock2": True, "clock3": False,
                               "media": True, "spotify_visualizer": False}.items():
        settings_manager.set(f"widgets.{widget_id}.enabled", enabled)
    yield from _two_displays(qt_app, settings_manager, monkeypatch, qtbot, unentried=False)


@pytest.fixture
def frig(real_rig, monkeypatch, qt_app):  # noqa: F811
    rig_, manager = real_rig
    # No Visualizer owner on this rig (a Media flip replaces it: its admission refuses on the section's own switch).
    rig_.manager.set("widgets.spotify_visualizer.enabled", False)
    reloads: list[str] = []
    manager.custom_layout_reload_requested.connect(lambda kind, _generation, _identity: reloads.append(kind))
    fresh: list = []
    m = SimpleNamespace(rig=rig_, manager=manager, reloads=reloads, monkeypatch=monkeypatch, app=qt_app, fresh=fresh)
    try:
        yield m
    finally:
        for other in fresh:
            _retire_manager(qt_app, other)


def _retire_manager(qt_app, manager):
    manager._quick_visualizer_owner = None
    manager._quick_visualizer_unit = None
    manager._expanded_display_coordinator = None
    if manager.displays:
        manager.cleanup()
        for _ in range(200):
            qt_app.processEvents()
            if not manager._retiring_quick_units:
                break
    if not manager._retired:
        manager.retire_runtime()
    qt_app.processEvents()


def _settle(m):
    from PySide6.QtCore import QEvent

    for _ in range(4):
        m.app.processEvents()
        QCoreApplication.sendPostedEvents()
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)


def _projection(unit):
    """What a display shows of its ordinary families: bound order, stack order, and per instance the model's config and
    style, the card's QML properties and the presented geometry."""
    presenter = unit.presenter
    shown = []
    for widget_id in presenter.bound_widget_ids:
        presentation = presenter.presentation_for_widget_id(widget_id)
        geometry = presenter.geometry_for(widget_id)
        shown.append((widget_id, presentation.model.config, getattr(presentation.model, "style", None),
                      _card_properties(presentation),
                      None if geometry is None else (geometry.x, geometry.y, geometry.width, geometry.height)))
    return shown, list(presenter._stack_order), _paint_and_input_order(unit)


def _paint_and_input_order(unit):
    """Actual Quick sibling order (cards and external shadows), plus the host's semantic-input traversal.

    Equal-z siblings paint in this order and receive pointer delivery in reverse. Layout bookkeeping alone cannot
    prove it: live-created roots start as the last sibling even when the binder puts their identity earlier.
    """
    host = unit.runtime.scene_controller.ordinary_widget_host
    groups = {}
    for widget_id in unit.presenter.bound_widget_ids:
        overlay = host.presentation_for_model_identity(widget_id)
        for item in (overlay.item, overlay.shadow_item):
            if item is not None:
                groups.setdefault(item.parentItem(), {})[item] = widget_id
    painted = tuple(tuple(items[child] for child in parent.childItems() if child in items)
                    for parent, items in groups.items())
    return painted, tuple(widget.model_identity for widget in host._live)


def _fresh_start(m):
    """A fresh start from the current store: a second real manager, its start-up bind."""
    from engine.display_manager import DisplayManager

    other = DisplayManager(settings_manager=m.rig.manager, runtime_generation=int(m.manager._runtime_generation) + 1)
    m.fresh.append(other)
    assert other.initialize_displays() == len(m.manager.displays)
    _settle(m)
    return other


def _assert_equals_a_fresh_start(m):
    assert m.rig.stops == [] and m.rig.engine.display_manager is m.manager and m.reloads == []
    _settle(m)
    other = _fresh_start(m)
    for live_unit, fresh_unit in zip(m.manager.displays, other.displays):
        assert _projection(live_unit) == _projection(fresh_unit)


def _session(m, key, value):
    m.rig.open()
    m.rig.manager.set(key, value)
    _deliver()


def _bound(m, widget_id):
    return [unit.presenter.presentation_for_widget_id(widget_id) for unit in m.manager.displays]


def test_live_multi_admission_builds_every_new_card_before_activating_any(frig, thread_manager):
    from rendering.quick.widgets.family_binder import ClockFamilyAdapter
    from rendering.quick.widgets.clock import RetainedClockPresentation

    m = frig
    _session(m, _FAMILY, False)
    _close(m.rig)
    for unit in m.manager.displays:
        m.monkeypatch.setattr(unit.presenter._binder, "_thread_manager", thread_manager)
    events, hosts = {}, {}
    build, activate = ClockFamilyAdapter.build, RetainedClockPresentation.activate

    def recording_build(adapter, **kwargs):
        host = id(kwargs["host"])
        retained = build(adapter, **kwargs)
        events.setdefault(host, []).append(("build", kwargs["widget_id"]))
        hosts[id(retained)] = (host, kwargs["widget_id"])
        return retained

    def recording_activate(retained, thread_manager):
        host, widget_id = hosts[id(retained)]
        events[host].append(("activate", widget_id))
        return activate(retained, thread_manager)

    m.monkeypatch.setattr(ClockFamilyAdapter, "build", recording_build)
    m.monkeypatch.setattr(RetainedClockPresentation, "activate", recording_activate)
    _session(m, _FAMILY, True)
    _close(m.rig)
    assert m.rig.stops == []
    assert len(events) == len(m.manager.displays)
    for ordered in events.values():
        built = [widget_id for action, widget_id in ordered if action == "build"]
        assert len(built) >= 2
        assert ordered == [("build", widget_id) for widget_id in built] + [
            ("activate", widget_id) for widget_id in built]


def test_second_display_batch_build_failure_rebuilds_and_retires_partial_owners(frig, thread_manager, qtbot, caplog):
    from rendering.quick.widgets.family_binder import ClockFamilyAdapter

    m = frig
    _session(m, _FAMILY, False)
    _close(m.rig)
    for unit in m.manager.displays:
        m.monkeypatch.setattr(unit.presenter._binder, "_thread_manager", thread_manager)
    first, second = m.manager.displays
    host = second.runtime.scene_controller.ordinary_widget_host
    build = ClockFamilyAdapter.build

    def fail_second_batch(adapter, **kwargs):
        if kwargs["host"] is host and kwargs["widget_id"] == "clock2":
            return None
        return build(adapter, **kwargs)

    m.monkeypatch.setattr(ClockFamilyAdapter, "build", fail_second_batch)
    _session(m, _FAMILY, True)
    _close(m.rig)
    assert m.rig.stops == REBUILD
    assert "refused the build" in caplog.text
    assert first.presenter.presentation_for_widget_id("clock2").model.is_active
    partial = second.presenter._binder.presentation_for_widget_id("clock")
    assert partial is not None and not partial.model.is_active
    m.manager.cleanup()
    qtbot.waitUntil(lambda: not m.manager._retiring_quick_units, timeout=3000)
    assert not partial.model.is_active
    assert m.manager.displays == []


# --- classification ------------------------------------------------------------------------------------------------------

def test_family_and_instance_switches_classify_as_presence(real_rig):  # noqa: F811
    rig_, _manager = real_rig
    activation = dict(rig_.manager.get("widgets.family_activation"))
    plan, why = live.classify_changes({"widgets.family_activation": (activation, {**activation, "clocks": False})})
    assert plan is not None and plan.groups == {live.FAMILY_PRESENCE} and plan.presence_families == {"clocks"}, why
    section = dict(rig_.manager.get(f"widgets.{_INSTANCE}"))
    plan, why = live.classify_changes({f"widgets.{_INSTANCE}": (section, {**section, "enabled": not section["enabled"]})})
    assert plan is not None and plan.groups == {live.FAMILY_PRESENCE} and plan.presence_instances == {_INSTANCE}, why
    media = dict(rig_.manager.get("widgets.media"))
    plan, why = live.classify_changes({"widgets.media": (media, {**media, "enabled": not media["enabled"]})})
    assert plan is not None and plan.groups == {live.FAMILY_PRESENCE, live.VISUALIZER_PRESENCE}, why


def test_negative_control_without_the_table_entry_the_switch_rebuilds(real_rig, monkeypatch):  # noqa: F811
    rig_, _manager = real_rig
    section = dict(rig_.manager.get(f"widgets.{_INSTANCE}"))
    monkeypatch.setitem(live.APPEARANCE_TABLE, f"widgets.{_INSTANCE}",
                        {k: v for k, v in live.APPEARANCE_TABLE[f"widgets.{_INSTANCE}"].items() if k != "enabled"})
    plan, _why = live.classify_changes({f"widgets.{_INSTANCE}": (section, {**section, "enabled": not section["enabled"]})})
    assert plan is None


def test_the_presence_table_names_exactly_what_the_binder_presents():
    from core.settings.widget_family_catalog import get_widget_family_catalog
    from rendering.quick.widgets.family_binder import default_ordinary_family_adapters

    adapters = default_ordinary_family_adapters()
    catalog = get_widget_family_catalog()
    members = {member for family in catalog for member in family.member_widget_ids}
    presented = {member for member in members
                 if any(adapter.presentation_component(member) is not None for adapter in adapters)}
    assert set(live.PRESENCE_INSTANCE_IDS) == presented
    assert set(live.PRESENCE_FAMILY_IDS) == {family.family_id for family in catalog} - {live.VISUALIZER_FAMILY_ID}


def test_a_leaf_the_table_does_not_name_still_rebuilds_with_the_flip(real_rig):  # noqa: F811
    rig_, _manager = real_rig
    section = dict(rig_.manager.get(f"widgets.{_INSTANCE}"))
    moved = {**section, "enabled": not section["enabled"], "synth_unnamed": f"{section.get('synth_unnamed', '')}-synth"}
    plan, why = live.classify_changes({f"widgets.{_INSTANCE}": (section, moved)})
    assert plan is None and "synth_unnamed" in why


@pytest.mark.parametrize("leaf", ["position", "monitor"])
def test_a_geometry_leaf_changed_with_the_flip_retargets_instead_of_rebuilding(real_rig, leaf):  # noqa: F811
    # Geometry (position, monitor, viewport, Arrange) is never a rebuild class: it retargets the retained owner.
    rig_, _manager = real_rig
    section = dict(rig_.manager.get(f"widgets.{_INSTANCE}"))
    moved = {**section, "enabled": not section["enabled"], leaf: f"{section.get(leaf, '')}-synth"}
    plan, why = live.classify_changes({f"widgets.{_INSTANCE}": (section, moved)})
    assert plan is not None, why
    assert live.GEOMETRY in plan.groups
    assert _INSTANCE in plan.geometry_instances and _INSTANCE in plan.presence_instances


# --- gate 1: a live enable equals a fresh start ----------------------------------------------------------------------------

def _start_without_the_instance(m):
    """Setup before any session: the instance off, and the live generation re-bound to that store."""
    assert m.rig.manager.get(_SWITCH) is not None
    if bool(m.rig.manager.get(_SWITCH)):
        m.rig.open()
        m.rig.manager.set(_SWITCH, False)
        _deliver()
        _close(m.rig)
    assert all(p is None for p in _bound(m, _INSTANCE))


def test_a_live_instance_enable_equals_a_fresh_start(frig):
    m = frig
    _start_without_the_instance(m)
    _session(m, _SWITCH, True)
    assert all(p is None for p in _bound(m, _INSTANCE))          # nothing is admitted while the dialog is open
    _close(m.rig)
    assert all(p is not None for p in _bound(m, _INSTANCE))
    _assert_equals_a_fresh_start(m)


def test_negative_control_a_close_that_skips_the_admission_differs_from_a_fresh_start(frig):
    m = frig
    _start_without_the_instance(m)
    m.monkeypatch.setattr(type(m.manager), "_reconcile_live_families", lambda self, plan, **_k: None)
    _session(m, _SWITCH, True)
    _close(m.rig)
    with pytest.raises(AssertionError):
        _assert_equals_a_fresh_start(m)


def test_negative_control_an_admission_out_of_the_bind_order_differs_from_a_fresh_start(frig):
    from rendering.quick.widgets.family_binder import OrdinaryFamilyPresentationBinder

    m = frig
    _start_without_the_instance(m)
    real = OrdinaryFamilyPresentationBinder._build_live_widget

    def _first(self, widget_id, *args):
        retained = real(self, widget_id, *args)
        index = self._bound_widget_ids.index(widget_id)
        self._bound_widget_ids.insert(0, self._bound_widget_ids.pop(index))
        self._bound.insert(0, self._bound.pop(index))
        return retained

    m.monkeypatch.setattr(OrdinaryFamilyPresentationBinder, "_build_live_widget", _first)
    _session(m, _SWITCH, True)
    _close(m.rig)
    with pytest.raises(AssertionError):
        _assert_equals_a_fresh_start(m)


def _commit_a_custom_size_payload(m):
    """Setup before any session: a committed CUSTOM entry for the (off) instance, its font size moved from the canonical
    default. The secondary clock's position lives under the base clock's leaf, written here outside a session, so only
    the admitted instance is compared (the bound base clocks keep the generation's start-up geometry until a rebuild)."""
    from core.settings.default_contract import require_canonical_default
    from rendering.custom_layout_contract import CUSTOM_LAYOUT_VERSION, get_screen_signature_aliases
    from rendering.widget_descriptors import CUSTOM_POSITION_OPTION_LABEL, get_effective_position_settings_key_for_widget

    settings = m.rig.manager
    key = get_effective_position_settings_key_for_widget(_INSTANCE, settings.get_widgets_map())
    settings.set(f"widgets.{key}.position", CUSTOM_POSITION_OPTION_LABEL)
    font = int(require_canonical_default("widgets.clock.font_size")) + 17
    entry = {"rect": {"x": 0.2, "y": 0.2, "width": 0.2, "height": 0.1}, "size_payload": {"font_size": font}}
    displays = {}
    for unit in m.manager.displays:
        alias = get_screen_signature_aliases(unit.runtime.window.screen())[0]
        displays[alias] = {_INSTANCE: {variant: dict(entry) for variant in ("default", "analog", "digital")}}
    settings.set("widgets.custom_layout", {"version": CUSTOM_LAYOUT_VERSION, "displays": displays})
    return font


def test_a_live_enable_hydrates_the_committed_custom_payload_as_a_fresh_start_does(frig):
    m = frig
    _start_without_the_instance(m)
    font = _commit_a_custom_size_payload(m)
    _session(m, _SWITCH, True)
    _close(m.rig)
    assert m.rig.stops == [] and m.reloads == []
    assert all(p.model.config.font_size == font for p in _bound(m, _INSTANCE))
    _settle(m)
    other = _fresh_start(m)
    for live_unit, fresh_unit in zip(m.manager.displays, other.displays):
        live_row = [row for row in _projection(live_unit)[0] if row[0] == _INSTANCE]
        fresh_row = [row for row in _projection(fresh_unit)[0] if row[0] == _INSTANCE]
        assert live_row and live_row == fresh_row


def test_a_family_turned_on_again_equals_a_fresh_start(frig):
    m = frig
    m.rig.open()
    m.rig.manager.set(_FAMILY, False)
    _deliver()
    _close(m.rig)
    assert all(p is None for w in _CLOCKS for p in _bound(m, w))
    _session(m, _FAMILY, True)
    _close(m.rig)
    _assert_equals_a_fresh_start(m)


# --- gate 2: a live disable leaves nothing of the family -----------------------------------------------------------------

def _remains(m, widget_id):
    from rendering.widget_runtime_services import get_runtime_service_ids_for_presentation

    found = []
    for unit in m.manager.displays:
        presenter = unit.presenter
        host = unit.runtime.scene_controller.ordinary_widget_host
        if presenter.presentation_for_widget_id(widget_id) is not None:
            found.append("family")
        if host.presentation_for_model_identity(widget_id) is not None:
            found.append("item")
        if widget_id in presenter._stack_order or widget_id in presenter._geometry_sinks:
            found.append("stack")
        if any(bound_id == widget_id for bound_id, _b in presenter._geometry_bindings):
            found.append("binding")
        if widget_id in presenter._base_geometries or widget_id in presenter._custom_widget_ids:
            found.append("geometry record")
        if widget_id in presenter._binder._presented_inputs:
            found.append("presented inputs")
        if any(getattr(o, "key", None) == widget_id for o in presenter._external_stack_obstacles):
            found.append("stack obstacle")
        manager_ = unit.runtime.widget_runtime_manager
        for service_id in get_runtime_service_ids_for_presentation(widget_id):
            if manager_.get_widget_service(service_id) is not None:
                found.append(f"service {service_id}")
    return found


@pytest.mark.parametrize("key, value, widget_ids", [
    ("widgets.media.enabled", False, ("media",)),
    (_FAMILY, False, ("clock", "clock2")),
])
def test_a_live_disable_leaves_nothing_of_the_family_and_equals_a_fresh_start(frig, key, value, widget_ids):
    m = frig
    assert all(p is not None for w in widget_ids for p in _bound(m, w))
    # Establish a real per-instance appearance baseline first; without this the presented-input release check
    # was vacuous because a fresh bind keeps only its shared baseline, not these per-instance records.
    m.manager.apply_live_family_appearance(widget_ids=widget_ids)
    assert all(widget_id in unit.presenter._binder._presented_inputs
               for unit in m.manager.displays for widget_id in widget_ids)
    _session(m, key, value)
    _close(m.rig)
    for widget_id in widget_ids:
        assert _remains(m, widget_id) == [], widget_id
    _assert_equals_a_fresh_start(m)


def test_mixed_retire_and_admit_removes_old_inputs_before_building_the_replacement(frig):
    from rendering.quick.display_presenter import QuickDisplayPresenter

    m = frig
    m.manager.apply_live_family_appearance(widget_ids=("clock2",))
    assert all("clock2" in unit.presenter._binder._presented_inputs for unit in m.manager.displays)
    admitted = []
    real = QuickDisplayPresenter.admit_live_family_widgets

    def check_retirement(presenter, widget_ids, *args):
        assert presenter.presentation_for_widget_id("clock2") is None
        assert "clock2" not in presenter._binder._presented_inputs
        admitted.extend((presenter, widget_id) for widget_id in widget_ids)
        return real(presenter, widget_ids, *args)

    m.monkeypatch.setattr(QuickDisplayPresenter, "admit_live_family_widgets", check_retirement)
    m.rig.open()
    m.rig.manager.set("widgets.clock2.enabled", False)
    m.rig.manager.set(_SWITCH, True)
    _deliver()
    _close(m.rig)
    # The close's renewal admits every instance the snapshot admits, anew, per display (not only the new one).
    for unit in m.manager.displays:
        mine = [widget_id for presenter, widget_id in admitted if presenter is unit.presenter]
        assert sorted(mine) == sorted(unit.presenter.bound_widget_ids)
        assert _INSTANCE in mine and "clock2" not in mine
    _assert_equals_a_fresh_start(m)


def test_negative_control_the_presence_stage_skipped_keeps_the_family_under_a_store_that_names_none(frig):
    m = frig
    m.monkeypatch.setattr(type(m.manager), "_reconcile_live_families", lambda self, plan, **_k: None)
    _session(m, "widgets.media.enabled", False)
    _close(m.rig)
    assert "family" in _remains(m, "media")


# --- gate 3: the hold keeps a presence edit off the open dialog's display ------------------------------------------------

def test_negative_control_without_the_hold_a_presence_edit_counts_as_applied_with_nothing_shown(frig):
    from engine import settings_live_edit

    m = frig
    before = _bound(m, "media")
    m.monkeypatch.setattr(settings_live_edit, "_holds_presence_for_the_close", lambda *_a: False)
    m.rig.open()
    for value in (False, True):
        m.rig.manager.set("widgets.media.enabled", value)
        _deliver()
    # The per-edit path has no presence stage any more: unheld, the edit is counted as applied while the display
    # shows nothing of it (the state the hold prevents; held, the edit is blocked for the close's renewal).
    session = m.rig.engine._settings_session
    assert session.live_blocked is None and session.live_applies >= 1
    assert all(a is b for a, b in zip(_bound(m, "media"), before))


# --- gate 4: a refused admission or retirement is the labelled rebuild -------------------------------------------------------

def test_a_refused_admission_is_a_logged_rebuild(frig, caplog):
    from rendering.quick.widgets import family_binder

    m = frig
    _start_without_the_instance(m)
    m.monkeypatch.setattr(family_binder.ClockFamilyAdapter, "build", lambda self, **_k: None)
    _session(m, _SWITCH, True)
    with caplog.at_level(logging.INFO):
        _close(m.rig)
    assert m.rig.stops == REBUILD
    assert "presentation renewal: " in caplog.text and "refused the build" in caplog.text


def test_a_refused_retirement_is_a_logged_rebuild(frig, caplog):
    from rendering.quick.display_presenter import QuickDisplayPresenter

    m = frig
    m.monkeypatch.setattr(QuickDisplayPresenter, "retire_live_family_widget", lambda self, widget_id: False)
    _session(m, "widgets.media.enabled", False)
    with caplog.at_level(logging.INFO):
        _close(m.rig)
    assert m.rig.stops == REBUILD and "was not retired" in caplog.text


@pytest.mark.parametrize("attribute, value", [("_retired", True), ("_binder", None), ("_bound_once", False)])
def test_an_invalid_live_presenter_is_a_logged_rebuild(frig, caplog, attribute, value):
    m = frig
    _session(m, _SWITCH, True)
    presenter = m.manager.displays[0].presenter
    with m.monkeypatch.context() as patch:
        patch.setattr(presenter, attribute, value)
        with caplog.at_level(logging.INFO):
            _close(m.rig)
    assert m.rig.stops == REBUILD
    assert "presentation renewal:" in caplog.text and "live family binder" in caplog.text


def test_negative_control_a_swallowed_refusal_keeps_the_old_presence_under_the_store(frig):
    from rendering.quick.display_presenter import QuickDisplayPresenter

    m = frig
    m.monkeypatch.setattr(QuickDisplayPresenter, "retire_live_family_widget", lambda self, widget_id: True)
    real = type(m.manager).renew_live_presentation

    def _swallowing(self):
        try:
            return real(self)          # the retirement that kept the old instances makes the readmission refuse
        except Exception:
            return ()

    m.monkeypatch.setattr(type(m.manager), "renew_live_presentation", _swallowing)
    _session(m, "widgets.media.enabled", False)
    _close(m.rig)
    assert m.rig.stops == [] and "family" in _remains(m, "media")      # the ruling's forbidden end state


# --- release: the real family objects die by reference counting ---------------------------------------------------------------

def _release_cycles(m, count):
    refs = []
    for _ in range(count):
        for value in (False, True):
            if value is False:
                for unit in m.manager.displays:
                    presentation = unit.presenter.presentation_for_widget_id("media")
                    retained = unit.runtime.scene_controller.ordinary_widget_host.presentation_for_model_identity(
                        "media")
                    services = [unit.runtime.widget_runtime_manager.get_widget_service(sid)
                                for sid in _media_service_ids()]
                    refs += [weakref.ref(presentation), weakref.ref(presentation.model), weakref.ref(retained)]
                    refs += [weakref.ref(service) for service in services if service is not None]
                    del presentation, retained, services
            _session(m, "widgets.media.enabled", value)
            _close(m.rig)
            assert m.rig.stops == []
    _settle(m)
    return refs


def _media_service_ids():
    from rendering.widget_runtime_services import get_runtime_service_ids_for_presentation

    return tuple(get_runtime_service_ids_for_presentation("media"))


def test_retired_family_objects_are_freed_without_a_collection(frig):
    m = frig
    gc.disable()
    try:
        refs = _release_cycles(m, 3)
        assert len(refs) >= 3 * len(m.manager.displays) * 3
        assert [r for r in refs if r() is not None] == []
    finally:
        gc.enable()


def test_negative_control_a_binder_that_keeps_the_retired_presentation_keeps_it(frig):
    from rendering.quick.widgets.family_binder import OrdinaryFamilyPresentationBinder

    m = frig
    kept: list = []
    real = OrdinaryFamilyPresentationBinder.retire_widget
    m.monkeypatch.setattr(OrdinaryFamilyPresentationBinder, "retire_widget",
                          lambda self, widget_id: kept.append(self.presentation_for_widget_id(widget_id))
                          or real(self, widget_id))
    gc.disable()
    try:
        refs = _release_cycles(m, 2)
        assert any(r() is not None for r in refs)
    finally:
        gc.enable()
        kept.clear()


# --- the close's one collection runs after the retire (L3-b audit S2, reused) ------------------------------------------------

def test_a_family_presence_close_thaws_first_collects_once_after_the_retire_and_freezes_last(frig):
    m = frig
    events: list = []
    m.monkeypatch.setattr(m.rig.engine, "_gc_policy",
                          SimpleNamespace(thaw_for_runtime_retirement=lambda: events.append("thaw") or True,
                                          collect_closed_settings_session=lambda: events.append("collect"),
                                          freeze_stable_generation=lambda: events.append("freeze") or True),
                          raising=False)
    from rendering.quick.display_presenter import QuickDisplayPresenter

    real = QuickDisplayPresenter.retire_live_family_widget
    m.monkeypatch.setattr(QuickDisplayPresenter, "retire_live_family_widget",
                          lambda self, widget_id: events.append("retire") or real(self, widget_id))
    _session(m, "widgets.media.enabled", False)
    events.clear()
    _close(m.rig)
    assert events.count("collect") == 1 and events.index("thaw") < events.index("retire")
    assert events.index("collect") > max(i for i, e in enumerate(events) if e == "retire")
    assert events[-1] == "freeze" and events.count("freeze") == 1


@pytest.mark.parametrize("widget_id", ["clock2", "media"])
def test_reveal_freeze_retry_does_not_pin_retired_card_after_deferred_delete(frig, widget_id):
    """Freeze is allowed before Qt delivers deleteLater only if the retired graph still releases by refcount."""
    m = frig
    refs, display_refs = [], []
    for unit in m.manager.displays:
        presentation = unit.presenter.presentation_for_widget_id(widget_id)
        overlay = unit.runtime.scene_controller.ordinary_widget_host.presentation_for_model_identity(widget_id)
        assert presentation is not None and overlay is not None and overlay.item is not None
        sampled = [weakref.ref(owner) for owner in (presentation, presentation.model, overlay, overlay.item,
                                                   overlay.shadow_item) if owner is not None]
        refs.extend(sampled)
        display_refs.append(sampled)
        del presentation, overlay
    freezes = []

    def freeze_revealed():
        alive = [sum(ref() is not None for ref in sampled) for sampled in display_refs]
        gc.freeze()
        freezes.append(alive)
        m.rig.engine._reveal_freeze_skipped_for_session = False

    m.monkeypatch.setattr(m.rig.engine, "_freeze_revealed_generation", freeze_revealed)
    m.rig.engine._reveal_freeze_skipped_for_session = True
    try:
        _session(m, f"widgets.{widget_id}.enabled", False)
        _close(m.rig)
        assert m.rig.stops == [] and len(freezes) == 1
        assert len(freezes[0]) == len(m.manager.displays) and all(count > 0 for count in freezes[0])
        _settle(m)
        assert [ref() for ref in refs] == [None] * len(refs)
    finally:
        gc.unfreeze()
