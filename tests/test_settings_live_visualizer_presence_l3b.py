"""L3-b: a Settings session that turns the Visualizer on or off closes WITHOUT a rebuild.

The real display manager (two offscreen displays, never shown) driven through the real session over a real store. The
owner class is the host binding tests' stand-in (``tests.test_visualizer_host_binding._owner_class``): the real
``VisualizerHostBinding.construct`` and ``retire`` run (gates, unit choice, media binding, authored layout, input
admissions, routing record), only the GL owner itself is a stand-in, since the native core is not built here.

The ruling every end state is held to: the close ends with the store's Visualizer (admitted exactly as a fresh start
from the same store admits it, or none) or in the labelled rebuild, never with the old presence under a store that
names another. Expectations are derived from the store and from the fresh-start route (``construct`` itself).
"""
from __future__ import annotations

import gc
import logging
import weakref
from types import SimpleNamespace

import pytest

from engine import settings_live_apply as live
from tests.test_settings_live_edit_l2c import _deliver, real_rig  # noqa: F401  (fixtures)
from tests.test_settings_live_apply_l2b_manager import two_displays  # noqa: F401  (fixture)
from tests.test_settings_live_mode_switch_l3d import _fresh_start
from tests.test_settings_session_l2_journal import _close, rig  # noqa: F401  (fixture)
from tests.test_visualizer_host_binding import _owner_class

REBUILD = [{"exit_app": False, "reason": "settings"}]
_SECTION = "widgets.spotify_visualizer"
_SWITCH = f"{_SECTION}.enabled"


def _capable(settings) -> None:
    """Everything a fresh start's admission reads except the section's own switch (setup writes, before any session):
    the Visualizer family and the families it requires activated, both of the section's switches on."""
    from core.settings.widget_family_catalog import get_widget_family_descriptor

    descriptor = get_widget_family_descriptor("visualizers")
    for family_id in ("visualizers", *descriptor.required_family_ids):
        settings.set(f"widgets.family_activation.{family_id}", True)
    settings.set(f"{_SECTION}.visualizers_enabled", True)
    settings.set(_SWITCH, True)
    # Routed to a display this rig has (the first participant; a numbered route binds a monitor identity this
    # offscreen rig does not carry).
    from rendering.widget_descriptors import get_effective_monitor_settings_key_for_widget

    route = get_effective_monitor_settings_key_for_widget("spotify_visualizer", settings.get_widgets_map())
    settings.set(f"widgets.{route}.monitor", "ALL")


@pytest.fixture
def vrig(real_rig, monkeypatch):  # noqa: F811
    import widgets.spotify_visualizer.quick_display_visualizer_owner as owner_module

    rig, manager = real_rig
    owners: list = []

    class _Owner(_owner_class(owners)):
        """The binding tests' stand-in, plus the presentation edges the real manager's services read."""

        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            self.controller.presentation_policy = SimpleNamespace(content_rotation_capable=False)

        def set_edit_orbit_publication_callback(self, _callback):
            return None

    monkeypatch.setattr(owner_module, "QuickDisplayVisualizerOwner", _Owner)
    _capable(rig.manager)
    reloads: list[str] = []
    manager.custom_layout_reload_requested.connect(lambda kind, _generation, _identity: reloads.append(kind))
    m = SimpleNamespace(rig=rig, manager=manager, owners=owners, reloads=reloads, monkeypatch=monkeypatch)
    try:
        yield m
    finally:
        for unit in manager.displays:
            owner = unit.visualizer_owner
            if owner is not None:
                unit.detach_visualizer_owner(owner)
        manager._quick_visualizer_owner = None
        manager._quick_visualizer_unit = None


def _admit_at_start(m):
    """The generation's Visualizer as a fresh start admits it from the current store (setup, before any session)."""
    m.manager._widgets_config_snapshot = m.rig.manager.get_widgets_map()
    assert m.manager._admit_quick_visualizer(list(m.manager._live_quick_units())) is True
    return m.manager._quick_visualizer_owner


def _start_off(m):
    m.rig.manager.set(_SWITCH, False)
    m.manager._widgets_config_snapshot = m.rig.manager.get_widgets_map()
    assert m.manager._quick_visualizer_owner is None


def _running(m):
    owner = m.manager._quick_visualizer_owner
    return None if owner is None or owner.is_retired else owner


def _attached(m):
    return [unit.visualizer_owner for unit in m.manager.displays if unit.visualizer_owner is not None]


def _session(m, value: bool):
    m.rig.open()
    m.rig.manager.set(_SWITCH, value)
    _deliver()


def _expected_unit(m):
    from rendering.quick.visualizer_admission import resolve_quick_visualizer_owner_unit

    widgets = m.rig.manager.get_widgets_map()
    return resolve_quick_visualizer_owner_unit(m.manager._resolve_visualizer_requested_screen_index(widgets),
                                               list(m.manager._live_quick_units()))


def _fresh_start_refuses(m) -> bool:
    """A fresh start from the current store builds no owner: no unit chosen, or ``construct`` itself refuses over a new
    snapshot."""
    from engine.display_manager import _visualizer_host_binding

    if _expected_unit(m) is None:
        return True
    class _Built(Exception):
        pass

    def _build(*_args, **_kwargs):
        raise _Built

    admitted, snapshot = m.manager._quick_visualizer_owner, m.manager._widgets_config_snapshot
    with m.monkeypatch.context() as patch:
        import widgets.spotify_visualizer.quick_display_visualizer_owner as owner_module

        patch.setattr(owner_module, "QuickDisplayVisualizerOwner", _build)
        m.manager._quick_visualizer_owner = None
        m.manager._widgets_config_snapshot = m.rig.manager.get_widgets_map()
        try:
            return _visualizer_host_binding(m.manager).construct(_expected_unit(m)) is False
        except _Built:
            return False
        finally:
            m.manager._quick_visualizer_owner, m.manager._widgets_config_snapshot = admitted, snapshot


def _assert_the_store_runs(m):
    """The ruling's applied branch: the generation kept, and its Visualizer is the store's."""
    assert m.rig.stops == [] and m.rig.engine.display_manager is m.manager and m.reloads == []
    owner = _running(m)
    if _fresh_start_refuses(m):
        assert owner is None and _attached(m) == []
        return
    assert owner is not None and _attached(m) == [owner]
    assert m.manager._quick_visualizer_unit is _expected_unit(m)
    assert owner.is_started and not owner.session_parked          # built parked, reached by the session's resume
    fresh = _fresh_start(m.manager, m.monkeypatch)
    assert owner.controller.mode_id == fresh["init"]["initial_mode"]
    assert owner.configured["logical_kwargs"] == fresh["logical_kwargs"]
    assert owner.configured["presentation_kwargs"] == fresh["presentation_kwargs"]
    assert owner.configured["activation"]["technical_cache"] == fresh["activation"]["technical_cache"]
    assert owner.card_shadow_kwargs == fresh["init"]["card_shadow_kwargs"]


# --- classification ----------------------------------------------------------------------------------------------------

def test_the_section_switch_and_the_family_activation_classify_as_presence(real_rig):  # noqa: F811
    rig, _manager = real_rig
    _capable(rig.manager)
    section = dict(rig.manager.get(_SECTION))
    for leaf in live.VISUALIZER_PRESENCE_LEAVES:
        plan, why = live.classify_changes({_SECTION: (section, {**section, leaf: False})})
        assert plan is not None and plan.groups == {live.VISUALIZER_PRESENCE}, why
    activation = dict(rig.manager.get("widgets.family_activation"))
    plan, why = live.classify_changes({"widgets.family_activation": (activation, {**activation, "visualizers": False})})
    assert plan is not None and plan.groups == {live.VISUALIZER_PRESENCE}, why
    # Media's activation turns the Media widget off too: not this box's group, so it still rebuilds.
    plan, _why = live.classify_changes({"widgets.family_activation": (activation, {**activation, "media": False})})
    assert plan is None


def test_negative_control_without_the_table_entries_the_switch_rebuilds(real_rig, monkeypatch):  # noqa: F811
    rig, _manager = real_rig
    _capable(rig.manager)
    section = dict(rig.manager.get(_SECTION))
    rules = {k: v for k, v in live.APPEARANCE_TABLE[_SECTION].items() if v != live.VISUALIZER_PRESENCE}
    monkeypatch.setitem(live.APPEARANCE_TABLE, _SECTION, rules)
    monkeypatch.setattr(live, "_presence_leaf_groups", lambda *_a: {})
    plan, _why = live.classify_changes({_SECTION: (section, {**section, "enabled": False})})
    assert plan is None


def test_a_look_leaf_changed_with_the_switch_is_carried_by_the_presence(real_rig):  # noqa: F811
    rig, _manager = real_rig
    _capable(rig.manager)
    section = dict(rig.manager.get(_SECTION))
    look = next(leaf for leaf in sorted(section) if live._group_of_leaf(_SECTION, leaf) == live.VISUALIZER_LOOK
                and isinstance(section[leaf], (int, float)) and not isinstance(section[leaf], bool))
    plan, why = live.classify_changes({_SECTION: (section, {**section, "enabled": False, look: section[look] + 1})})
    assert plan is not None and plan.groups == {live.VISUALIZER_PRESENCE}, why
    # Without the switch the same leaf is the running owner's look change.
    plan, why = live.classify_changes({_SECTION: (section, {**section, look: section[look] + 1})})
    assert plan is not None and plan.groups == {live.VISUALIZER_LOOK}, why


# --- gate 1: on -> off retires the owner live ----------------------------------------------------------------------------

def test_turning_the_visualizer_off_retires_it_and_keeps_the_generation(vrig):
    m = vrig
    owner = _admit_at_start(m)
    _session(m, False)
    assert _running(m) is owner                     # nothing retires while the dialog is open
    _close(m.rig)
    assert owner.is_retired and owner.retire_calls == 1
    _assert_the_store_runs(m)
    assert _running(m) is None


def test_negative_control_a_retirement_that_keeps_the_owner_off_the_store(vrig, monkeypatch):
    m = vrig
    owner = _admit_at_start(m)
    monkeypatch.setattr(type(m.manager), "_reconcile_live_visualizer", lambda self: False)
    _session(m, False)
    _close(m.rig)
    assert _running(m) is owner                     # the old presence under a store that names none
    with pytest.raises(AssertionError):
        _assert_the_store_runs(m)


# --- gate 2: off -> on admits the store's owner live -------------------------------------------------------------------

def test_turning_the_visualizer_on_admits_a_fresh_starts_owner_and_keeps_the_generation(vrig):
    m = vrig
    _start_off(m)
    _session(m, True)
    assert m.owners == [] and _running(m) is None   # nothing is admitted while the dialog is open
    session = m.rig.engine._settings_session
    assert session.live_blocked is not None and session.live_blocked[0] == _SECTION
    _close(m.rig)
    assert len(m.owners) == 1
    _assert_the_store_runs(m)
    assert _running(m) is m.owners[0]


def test_negative_control_an_admission_from_the_session_start_snapshot_leaves_the_visualizer_off(vrig, monkeypatch):
    m = vrig
    _start_off(m)
    monkeypatch.setattr(type(m.manager), "replace_widgets_snapshots", lambda self: None)
    _session(m, True)
    _close(m.rig)
    assert _running(m) is None
    with pytest.raises(AssertionError):
        _assert_the_store_runs(m)


def test_negative_control_without_the_hold_the_owner_is_admitted_while_the_dialog_is_open(vrig, monkeypatch):
    from engine import settings_live_edit

    m = vrig
    _start_off(m)
    monkeypatch.setattr(settings_live_edit, "_holds_presence_for_the_close", lambda *_a: False)
    _session(m, True)
    assert m.owners != []                           # the per-edit path admitted it under the open dialog


def test_on_off_on_inside_one_session_is_the_starting_state(vrig):
    m = vrig
    owner = _admit_at_start(m)
    m.rig.open()
    m.rig.manager.set(_SWITCH, False)
    _deliver()
    m.rig.manager.set(_SWITCH, True)
    _deliver()
    _close(m.rig)
    assert _running(m) is owner and len(m.owners) == 1      # no net presence change: nothing replaced
    _assert_the_store_runs(m)


def test_the_family_activation_turns_it_off_live(vrig):
    m = vrig
    owner = _admit_at_start(m)
    m.rig.open()
    m.rig.manager.set("widgets.family_activation.visualizers", False)
    _deliver()
    _close(m.rig)
    assert owner.is_retired
    _assert_the_store_runs(m)


# --- gate 3: a refusal is the labelled rebuild ---------------------------------------------------------------------------

def _unretirable(owner):
    owner.retire = lambda: None                     # the retirement is unconfirmed: the binding keeps ownership


def test_a_refused_retirement_is_a_logged_rebuild(vrig, caplog):
    m = vrig
    _unretirable(_admit_at_start(m))
    _session(m, False)
    with caplog.at_level(logging.INFO):
        _close(m.rig)
    assert m.rig.stops == REBUILD
    assert "refused its retirement" in caplog.text


def test_negative_control_a_swallowed_refusal_keeps_the_owner_under_a_store_that_names_none(vrig, monkeypatch):
    m = vrig
    owner = _admit_at_start(m)
    _unretirable(owner)
    real = type(m.manager).apply_live_presence

    def _swallowing(self, plan):
        try:
            return real(self, plan)
        except RuntimeError:
            return ()

    monkeypatch.setattr(type(m.manager), "apply_live_presence", _swallowing)
    _session(m, False)
    _close(m.rig)
    assert m.rig.stops == [] and _running(m) is owner and m.rig.manager.get(_SWITCH) is False


# --- release: retired owners are freed by reference counting alone ------------------------------------------------------

def _cycles(m, count: int) -> list:
    refs = []
    _start_off(m)
    for _ in range(count):
        for value in (True, False):
            _session(m, value)
            _close(m.rig)
            assert m.rig.stops == []
            m.owners.clear()                        # the stand-in class's own record is not a product reference
            owner = _running(m)
            if owner is not None:
                refs.append(weakref.ref(owner))
            del owner
    return refs


def test_owners_retired_live_are_freed_without_a_collection(vrig):
    m = vrig
    gc.disable()
    try:
        refs = _cycles(m, 4)
        assert len(refs) == 4
        assert [ref() for ref in refs] == [None] * 4
    finally:
        gc.enable()


def test_negative_control_a_retained_route_keeps_every_retired_owner(vrig, monkeypatch):
    from rendering.quick.display_unit import QuickDisplayUnit

    m = vrig
    kept: list = []
    real = QuickDisplayUnit.detach_visualizer_owner
    monkeypatch.setattr(QuickDisplayUnit, "detach_visualizer_owner",
                        lambda self, owner: kept.append(owner) or real(self, owner))
    gc.disable()
    try:
        refs = _cycles(m, 2)
        assert len(refs) == 2 and all(ref() is not None for ref in refs)
    finally:
        gc.enable()
        kept.clear()
