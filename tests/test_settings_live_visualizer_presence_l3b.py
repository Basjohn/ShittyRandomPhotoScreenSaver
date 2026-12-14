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
from engine.pause_owner import PAUSE_SETTINGS_SESSION
from tests._display_manager_doubles import bound_pause_owner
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

        def refresh_stored_layout(self):
            """The real owner's stored-layout refresh (retained geometry runs it on the renewal's fresh owner)."""
            return None

        def retire(self):
            """The real owner's rule: a second retirement answers False (``QuickDisplayUnit.retire`` then blocks)."""
            if self.is_retired:
                return False
            return super().retire()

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
    # Media's activation turns the Media widget off too: since L3-a both halves are live (the family's group and this one).
    plan, why = live.classify_changes({"widgets.family_activation": (activation, {**activation, "media": False})})
    assert plan is not None and plan.groups == {live.FAMILY_PRESENCE, live.VISUALIZER_PRESENCE}, why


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
    # The session's pause released it at the open (Pause_Controls_and_Hidden_Work.md decision 2, 14 Dec).
    assert _running(m) is None and owner.is_retired and owner.retire_calls == 1
    _close(m.rig)
    assert owner.is_retired and owner.retire_calls == 1
    _assert_the_store_runs(m)
    assert _running(m) is None


def test_negative_control_a_retirement_that_keeps_the_owner_off_the_store(vrig, monkeypatch):
    m = vrig
    owner = _admit_at_start(m)
    monkeypatch.setattr(type(m.manager), "_commit_quick_visualizer_presence", lambda self, enabled: True)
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
    # The per-edit path no longer has a presence stage (the close's renewal owns every admission): without the hold it
    # would count the edit as applied while the display shows nothing of it, the state the hold exists to prevent.
    session = m.rig.engine._settings_session
    assert session.live_blocked is None and session.live_applies == 1 and m.owners == []


def test_on_off_on_inside_one_session_ends_with_a_fresh_owner_of_the_starting_state(vrig):
    """The close is a renewal: the net-unchanged presence still replaces the owner, with one a fresh start admits."""
    m = vrig
    owner = _admit_at_start(m)
    m.rig.open()
    m.rig.manager.set(_SWITCH, False)
    _deliver()
    m.rig.manager.set(_SWITCH, True)
    _deliver()
    _close(m.rig)
    assert owner.is_retired and _running(m) is not None and _running(m) is not owner and len(m.owners) == 2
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
    """The refusal is raised twice at the close: the open's release (``finish_live_presence``) and the renewal's
    retirement; swallowed at both, the refusing owner stays under a store that names none."""
    m = vrig
    owner = _admit_at_start(m)
    _unretirable(owner)
    manager_type = type(m.manager)
    real, real_finish = manager_type.renew_live_presentation, manager_type.finish_live_presence

    def _swallowing(self):
        try:
            return real(self)
        except RuntimeError:
            return ()

    def _finish_swallowing(self, admitted):
        try:
            return real_finish(self, admitted)
        except RuntimeError:
            return None

    monkeypatch.setattr(manager_type, "renew_live_presentation", _swallowing)
    monkeypatch.setattr(manager_type, "finish_live_presence", _finish_swallowing)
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


# === L3-b audit (6 Dec) =================================================================================================

# --- M1: a leaf the table does not name rebuilds with the flip -----------------------------------------------------------

# L7-a: the mode activation and the takeover's stored request are read by the Visualizer's admission, so a new owner
# carries them with the flip (they were the audit's real unnamed leaves; a synthetic one stands for the rule now).
_ADMISSION_REAL_LEAVES = ("mode_activation", "expanded_display_requested")
# Geometry (position, monitor, viewport, Arrange) is never a rebuild class: the table names these as geometry leaves and
# the retained owner is retargeted, so they join the flip's plan instead of rebuilding.
_GEOMETRY_REAL_LEAVES = ("monitor", "position")


def _moved(value):
    """Another value of the same kind (synthetic, never an operator's)."""
    if isinstance(value, bool):
        return not value
    if isinstance(value, (int, float)):
        return value + 1
    if isinstance(value, dict):
        return {**value, "synth_moved": True}
    return f"{value}-synth"


@pytest.mark.parametrize("leaf", ["synth_unnamed"])
def test_an_unnamed_leaf_changed_with_the_switch_still_rebuilds(real_rig, leaf):  # noqa: F811
    rig, _manager = real_rig
    _capable(rig.manager)
    section = dict(rig.manager.get(_SECTION))
    assert live._group_of_leaf(_SECTION, leaf) is None          # each is a rebuild on its own
    plan, why = live.classify_changes({_SECTION: (section, {**section, "enabled": False,
                                                           leaf: _moved(section.get(leaf, 0))})})
    assert plan is None and leaf in why


@pytest.mark.parametrize("leaf", _ADMISSION_REAL_LEAVES)
def test_an_admission_read_leaf_changed_with_the_switch_is_carried_by_the_presence(real_rig, leaf):  # noqa: F811
    rig, _manager = real_rig
    _capable(rig.manager)
    section = dict(rig.manager.get(_SECTION))
    assert live._group_of_leaf(_SECTION, leaf) == live.VISUALIZER_ADMISSION_READ
    plan, why = live.classify_changes({_SECTION: (section, {**section, "enabled": False,
                                                           leaf: _moved(section.get(leaf, 0))})})
    assert plan is not None, why
    assert plan.groups == {live.VISUALIZER_PRESENCE}


@pytest.mark.parametrize("leaf", _GEOMETRY_REAL_LEAVES)
def test_a_geometry_leaf_changed_with_the_switch_retargets_instead_of_rebuilding(real_rig, leaf):  # noqa: F811
    rig, _manager = real_rig
    _capable(rig.manager)
    section = dict(rig.manager.get(_SECTION))
    assert live._group_of_leaf(_SECTION, leaf) == live.GEOMETRY
    plan, why = live.classify_changes({_SECTION: (section, {**section, "enabled": False,
                                                           leaf: _moved(section.get(leaf, 0))})})
    assert plan is not None, why
    assert {live.GEOMETRY, live.VISUALIZER_PRESENCE} <= plan.groups      # the Visualizer's presence is its own group


@pytest.mark.parametrize("leaf", ["synth_unnamed"])
def test_negative_control_m1_every_changed_leaf_joining_the_presence_hot_applies_it(real_rig, monkeypatch, leaf):  # noqa: F811
    rig, _manager = real_rig
    _capable(rig.manager)
    section = dict(rig.manager.get(_SECTION))
    monkeypatch.setattr(live, "_presence_leaf_groups", lambda key, start, current, leaves: (
        {name: live.VISUALIZER_PRESENCE for name in leaves}
        if key == _SECTION and live._visualizer_switched_on(start) != live._visualizer_switched_on(current) else {}))
    plan, _why = live.classify_changes({_SECTION: (section, {**section, "enabled": False,
                                                            leaf: _moved(section.get(leaf, 0))})})
    assert plan is not None                                     # the pre-audit rule: the unnamed leaf hot-applies


def test_the_overlays_changed_with_the_switch_keep_their_own_group(real_rig):  # noqa: F811
    rig, _manager = real_rig
    _capable(rig.manager)
    section = dict(rig.manager.get(_SECTION))
    overlays = section.get("fullscreen_overlays")
    plan, why = live.classify_changes({_SECTION: (section, {**section, "enabled": False,
                                                           "fullscreen_overlays": _moved(overlays or {})})})
    assert plan is not None and plan.groups == {live.VISUALIZER_PRESENCE, live.VISUALIZER_HUD}, why


# --- S1: a construct that raises after the attach leaves no owner on the unit --------------------------------------------

def _raise_at(m, point: str, live: bool = False):
    from widgets.spotify_visualizer import visualizer_host_binding as binding_module

    def _boom(*_a, **_k):
        raise RuntimeError(f"synthetic failure at {point}")

    if point == "authored layout":
        m.monkeypatch.setattr(binding_module.VisualizerHostBinding, "install_authored_layout", _boom)
    elif point == "input admissions":
        m.monkeypatch.setattr(binding_module, "install_visualizer_input_admissions", _boom)
    elif live:
        # The close's renewal refreshes the menus after its family admissions too: only the Visualizer admission's
        # refresh (the construct's, after the attach) is the failure under test.
        armed = []
        real_admit = m.manager._admit_live_visualizer
        real_refresh = m.manager._refresh_all_quick_context_menus
        m.monkeypatch.setattr(m.manager, "_admit_live_visualizer",
                              lambda units: armed.append(True) or real_admit(units))
        m.monkeypatch.setattr(m.manager, "_refresh_all_quick_context_menus",
                              lambda *a, **k: _boom() if armed else real_refresh(*a, **k))
    else:
        m.monkeypatch.setattr(m.manager, "_refresh_all_quick_context_menus", _boom)


_RAISE_POINTS = ("authored layout", "input admissions", "context menus")


def _unit_retire_would_succeed(unit) -> bool:
    """``QuickDisplayUnit.retire``'s Visualizer step: blocked only by an attached owner whose retire answers False."""
    owner = unit.visualizer_owner
    return owner is None or bool(owner.retire())


@pytest.mark.parametrize("point", _RAISE_POINTS)
def test_s1_a_construct_raising_after_the_attach_releases_the_unit(vrig, point):
    m = vrig
    m.manager._widgets_config_snapshot = m.rig.manager.get_widgets_map()
    _raise_at(m, point)
    with pytest.raises(RuntimeError, match="synthetic failure"):
        m.manager._admit_quick_visualizer(list(m.manager._live_quick_units()))
    assert len(m.owners) == 1 and m.owners[0].is_retired
    assert _attached(m) == [] and m.manager._quick_visualizer_owner is None
    assert all(_unit_retire_would_succeed(unit) for unit in m.manager.displays)
    assert m.manager._quick_visualizer_construct_result == "exception"


@pytest.mark.parametrize("point", _RAISE_POINTS)
def test_s1_on_the_live_route_it_is_the_labelled_rebuild_with_the_unit_released(vrig, caplog, point):
    m = vrig
    _start_off(m)
    _raise_at(m, point, live=True)
    with caplog.at_level(logging.INFO):
        _session(m, True)
        _close(m.rig)
    assert m.rig.stops == REBUILD
    # The unpark's fresh admission raised (the renewal admits none while paused): the presence step raises it.
    assert "presence after the unpark: RuntimeError: the Visualizer's admission at the unpark raised" in caplog.text
    assert f"synthetic failure at {point}" in caplog.text
    assert _attached(m) == [] and all(_unit_retire_would_succeed(unit) for unit in m.manager.displays)
    assert m.manager._quick_visualizer_construct_result == "exception"


# --- S5: the REAL owner, admitted and retired live, is freed by reference counting --------------------------------------

@pytest.fixture
def real_owner_rig(real_rig):  # noqa: F811
    """The real ``QuickDisplayVisualizerOwner`` through the real ``construct`` (offscreen, never shown). With no process
    supervisor here its first configure runs in process (the engine-worker session is refused at its link)."""
    rig, manager = real_rig
    _capable(rig.manager)
    m = SimpleNamespace(rig=rig, manager=manager, owners=[], reloads=[], monkeypatch=None)
    try:
        yield m
    finally:
        if manager._quick_visualizer_owner is not None:
            manager._commit_quick_visualizer_presence(False)


def _real_cycles(m, count: int) -> list:
    from widgets.spotify_visualizer.quick_display_visualizer_owner import QuickDisplayVisualizerOwner

    refs = []
    _start_off(m)
    for _ in range(count):
        for value in (True, False):
            _session(m, value)
            _close(m.rig)
            assert m.rig.stops == []
            owner = _running(m)
            if owner is not None:
                assert type(owner) is QuickDisplayVisualizerOwner
                refs.append(weakref.ref(owner))
            del owner
    return refs


def test_s5_real_owners_retired_live_are_freed_without_a_collection(real_owner_rig):
    m = real_owner_rig
    gc.disable()
    try:
        refs = _real_cycles(m, 3)
        _deliver()
        assert len(refs) == 3
        assert [ref() for ref in refs] == [None] * 3
    finally:
        gc.enable()


@pytest.mark.parametrize("failure", ["retirement", "detach"])
@pytest.mark.parametrize("recovery", ["live", "cleanup"])
def test_failed_real_construct_keeps_existing_ownership_until_retry(real_owner_rig, monkeypatch, qtbot, failure, recovery):
    from rendering.quick.display_unit import QuickDisplayUnit
    from widgets.spotify_visualizer.quick_display_visualizer_owner import QuickDisplayVisualizerOwner

    m = real_owner_rig
    m.manager._widgets_config_snapshot = m.rig.manager.get_widgets_map()

    def original_failure(*_args, **_kwargs):
        raise RuntimeError("original construct failure")

    def refuse(*_args, **_kwargs):
        raise RuntimeError("injected cleanup failure")

    # Admitted unpaused: no owner is constructed while paused (decision 2: the admission refuses).
    with monkeypatch.context() as patch:
        patch.setattr(m.manager, "_refresh_all_quick_context_menus", original_failure)
        if failure == "retirement":
            patch.setattr(QuickDisplayVisualizerOwner, "retire", refuse)
        else:
            patch.setattr(QuickDisplayUnit, "detach_visualizer_owner", refuse)
        with pytest.raises(RuntimeError, match="^original construct failure$"):
            m.manager._admit_quick_visualizer(list(m.manager._live_quick_units()))
    owner, unit = m.manager._quick_visualizer_owner, m.manager._quick_visualizer_unit
    assert type(owner) is QuickDisplayVisualizerOwner
    assert unit is not None and unit.visualizer_owner is owner
    assert owner.is_retired == (failure == "detach")
    if recovery == "live":
        assert m.manager._commit_quick_visualizer_presence(False) is True
    else:
        m.manager.cleanup()
        qtbot.waitUntil(lambda: not m.manager._retiring_quick_units, timeout=3000)
        assert m.manager.displays == []
        assert unit.is_retired
        assert m.manager._retiring_quick_units == {}
    assert owner.is_retired and unit.visualizer_owner is None
    assert m.manager._quick_visualizer_owner is None and m.manager._quick_visualizer_unit is None


def test_no_owner_is_constructed_while_paused(real_owner_rig):
    """Decision 2: an admission while paused is refused before any construct (``released_while_paused``); the
    pause's end admits it."""
    m = real_owner_rig
    m.manager._widgets_config_snapshot = m.rig.manager.get_widgets_map()
    pause = bound_pause_owner(m.manager)
    pause.set_reason(PAUSE_SETTINGS_SESSION, True)
    try:
        assert m.manager._admit_quick_visualizer(list(m.manager._live_quick_units())) is False
        assert m.manager._quick_visualizer_construct_reject_reason == "released_while_paused"
        assert m.manager._quick_visualizer_owner is None and _attached(m) == []
    finally:
        pause.set_reason(PAUSE_SETTINGS_SESSION, False)
    assert _running(m) is not None                    # the pause's end admitted it fresh


def test_negative_control_s5_a_unit_that_keeps_the_detached_real_owner_keeps_it(real_owner_rig, monkeypatch):
    from rendering.quick.display_unit import QuickDisplayUnit

    m = real_owner_rig
    kept: list = []
    real = QuickDisplayUnit.detach_visualizer_owner
    monkeypatch.setattr(QuickDisplayUnit, "detach_visualizer_owner",
                        lambda self, owner: kept.append(owner) or real(self, owner))
    gc.disable()
    try:
        refs = _real_cycles(m, 2)
        assert len(refs) == 2 and all(ref() is not None for ref in refs)
    finally:
        gc.enable()
        kept.clear()


# --- S2: the close's one collection runs after the retire, before the unpark ----------------------------------------------

def _record_paused_edges(m, events: list):
    """The pause owner's paused edges as the manager applies them, recorded as the session's park ("park", paused)."""
    real_apply = type(m.manager).apply_pause_state

    def apply(self, state, previous):
        if previous is not None and state.paused != previous.paused:
            events.append(("park", state.paused))
        return real_apply(self, state, previous)

    m.monkeypatch.setattr(type(m.manager), "apply_pause_state", apply)


def _record_order(m, events: list):
    m.monkeypatch.setattr(m.rig.engine, "_gc_policy",
                          SimpleNamespace(thaw_for_runtime_retirement=lambda: events.append("thaw") or True,
                                          collect_closed_settings_session=lambda: events.append("collect"),
                                          freeze_stable_generation=lambda: events.append("freeze") or True),
                          raising=False)
    manager_type = type(m.manager)
    real_commit = manager_type._commit_quick_visualizer_presence
    m.monkeypatch.setattr(manager_type, "_commit_quick_visualizer_presence",
                          lambda self, enabled, **kw: events.append("retire") or real_commit(self, enabled, **kw))
    _record_paused_edges(m, events)


def test_s2_a_presence_close_thaws_first_collects_once_after_the_retire_and_freezes_last(vrig):
    """The Visualizer's retirement is the open's release now (decision 2, 14 Dec), so it precedes the close's one
    collection; the close thaws first, collects once before the unpark and freezes last."""
    m = vrig
    _admit_at_start(m)
    events: list = []
    _record_order(m, events)
    _session(m, False)
    assert events.index(("park", True)) < events.index("retire")       # released at the open
    del events[:]
    _close(m.rig)
    assert m.rig.stops == []
    assert events.count("collect") == 1 and "retire" not in events       # nothing left to retire at the close
    assert events.index("thaw") < events.index("collect") < events.index(("park", False))
    assert events[-1] == "freeze" and events.count("freeze") == 1       # the renewed owners are frozen after the close


def test_negative_control_s2_the_collection_first_runs_before_the_retire(vrig, monkeypatch):
    from engine import settings_session

    m = vrig
    _admit_at_start(m)
    events: list = []
    _record_order(m, events)
    # The collection moved to the front of the close (before the renewal's retirements), as the pre-S2 order had it.
    monkeypatch.setattr(settings_session, "_thaw_for_the_renewal",
                        lambda engine: settings_session._collect_closed_dialog(engine) and False)
    _session(m, False)
    del events[:]
    _close(m.rig)
    assert events[0] == "collect" and "thaw" not in events     # the positive test's thaw-first order is broken


# --- S4: the remaining mutations no test caught -------------------------------------------------------------------------

def _record_presence_order(m, events: list):
    manager_type = type(m.manager)
    real_ready = manager_type._expanded_display_ready
    real_admit = manager_type._admit_live_visualizer
    _record_paused_edges(m, events)
    m.monkeypatch.setattr(manager_type, "_expanded_display_ready",
                          lambda self: events.append("expanded ready") or real_ready(self))
    m.monkeypatch.setattr(manager_type, "_admit_live_visualizer",
                          lambda self, units: events.append("admit") or real_admit(self, units))


def test_s4e_the_expanded_display_is_evaluated_after_the_unpark(vrig):
    m = vrig
    _start_off(m)
    events: list = []
    _record_presence_order(m, events)
    _session(m, True)
    _close(m.rig)
    assert m.rig.stops == [] and _running(m) is not None
    assert events.index(("park", False)) < events.index("expanded ready")


def test_negative_control_s4e_without_the_admissions_own_evaluation_the_expanded_display_is_never_evaluated(
        vrig, monkeypatch):
    """The unpark's fresh admission evaluates the expanded display itself (``_rebuild_quick_visualizer``: not
    deferred); deferred, as the renewal's admission was, nothing evaluates it."""
    m = vrig
    _start_off(m)
    events: list = []
    _record_presence_order(m, events)
    manager_type = type(m.manager)
    real_admit = manager_type._admit_quick_visualizer
    monkeypatch.setattr(manager_type, "_admit_quick_visualizer",
                        lambda self, units, **_k: real_admit(self, units, defer_expanded_ready=True))
    _session(m, True)
    _close(m.rig)
    assert _running(m) is not None and "expanded ready" not in events


def test_s4f_the_presence_stage_runs_before_the_unpark(vrig):
    m = vrig
    _start_off(m)
    events: list = []
    _record_presence_order(m, events)
    _session(m, True)
    del events[:]
    _close(m.rig)
    assert events.index("admit") < events.index(("park", False))


def test_negative_control_s4f_a_presence_stage_after_the_unpark_is_seen(vrig, monkeypatch):
    m = vrig
    _start_off(m)
    events: list = []
    _record_presence_order(m, events)
    manager_type = type(m.manager)
    real_renew, real_finish = manager_type.renew_live_presentation, manager_type.finish_live_presence
    monkeypatch.setattr(manager_type, "renew_live_presentation", lambda self: ())
    monkeypatch.setattr(manager_type, "finish_live_presence",
                        lambda self, admitted: real_finish(self, real_renew(self)))
    _session(m, True)
    del events[:]
    _close(m.rig)
    assert events.index(("park", False)) < events.index("admit")


def test_s4g_a_dimming_only_close_replaces_the_running_owner_from_the_store(vrig):
    """The close no longer asks the kept owner whether it runs the stored mode: whatever the plan, the renewal replaces
    the owner with one a fresh start admits (an owner held failed is renewed too, not a rebuild reason)."""
    m = vrig
    owner = _admit_at_start(m)
    m.rig.open()
    m.rig.manager.set("accessibility.dimming.opacity", int(m.rig.manager.get("accessibility.dimming.opacity") or 0) + 1)
    _deliver()
    _close(m.rig)
    assert owner.is_retired and _running(m) is not owner
    _assert_the_store_runs(m)


@pytest.fixture
def display_log(caplog):
    """The display logger's records (it does not propagate to the root handler ``caplog`` reads)."""
    display = logging.getLogger("engine.display")
    display.addHandler(caplog.handler)
    try:
        yield caplog
    finally:
        display.removeHandler(caplog.handler)


def test_s4_no_unit_chosen_ends_with_no_owner_as_a_fresh_start_would(vrig, monkeypatch, display_log):
    caplog = display_log
    m = vrig
    _start_off(m)
    monkeypatch.setattr(m.manager, "_resolve_visualizer_requested_screen_index", lambda _widgets: 7)
    with caplog.at_level(logging.INFO):
        _session(m, True)
        _close(m.rig)
    assert m.rig.manager.get(_SWITCH) is True and _running(m) is None and m.owners == []
    assert _fresh_start_refuses(m)
    _assert_the_store_runs(m)
    assert "[PAUSE] Visualizer rebuilt: requested_display_not_participating" in caplog.text     # at the unpark


def test_s4_family_not_effective_ends_with_no_owner_as_a_fresh_start_would(vrig, display_log):
    caplog = display_log
    m = vrig
    _start_off(m)
    with caplog.at_level(logging.INFO):
        m.rig.open()
        m.rig.manager.set(_SWITCH, True)
        m.rig.manager.set("widgets.family_activation.visualizers", False)
        _deliver()
        _close(m.rig)
    assert m.rig.stops == [] and _running(m) is None and m.owners == []
    assert _fresh_start_refuses(m)
    _assert_the_store_runs(m)
    assert "[PAUSE] Visualizer rebuilt: visualizer_capability_not_effective" in caplog.text     # at the unpark


def test_negative_control_s4_an_admission_past_the_family_gate_builds_an_owner_the_store_refuses(vrig, monkeypatch):
    from engine import display_manager
    from widgets.spotify_visualizer import visualizer_host_binding

    m = vrig
    _start_off(m)
    m.rig.open()
    m.rig.manager.set(_SWITCH, True)
    m.rig.manager.set("widgets.family_activation.visualizers", False)
    _deliver()
    for module in (display_manager, visualizer_host_binding):     # both gates read the family as effective
        monkeypatch.setattr(module, "is_widget_family_effective", lambda _widgets, _family: True)
    _close(m.rig)
    assert _running(m) is not None                    # an owner under a store whose family switch is off


def test_the_overlay_config_at_a_kept_close_is_what_a_fresh_bind_publishes(vrig):
    """The close's Visualizer HUD group (after the renewal and the unpark) hands the scene what
    `_publish_expanded_overlays` (a takeover's creation) resolves from the final store; the renewal's fresh owner is the
    one the scene serves. (Moved from the L2-c file: it needs an admitted Visualizer unit, which this rig builds.)"""
    from core.settings.default_contract import require_canonical_default
    from widgets.spotify_visualizer.expanded_overlays import resolve_expanded_overlay_config

    m = vrig
    owner = _admit_at_start(m)
    unit = m.manager._quick_visualizer_unit
    key = f"{_SECTION}.fullscreen_overlays.font_size"
    m.rig.open()
    m.rig.manager.set(key, int(require_canonical_default(key)) + 6)
    _deliver()
    scene = unit.runtime.scene_controller          # released at the open: the unit is no longer recorded
    stale = dict(scene._visualizer_overlay_config)
    _close(m.rig)
    assert m.rig.stops == [] and owner.is_retired and _running(m) is not owner
    assert m.manager._quick_visualizer_unit is unit
    section = m.rig.manager.get(_SECTION)
    assert dict(scene._visualizer_overlay_config) == dict(resolve_expanded_overlay_config(section))
    assert dict(scene._visualizer_overlay_config) != stale


# --- L3 audit finding: a Media flip with the real Visualizer running ---------------------------------------------------

def _media_flip(m, enabled: bool):
    m.rig.open()
    m.rig.manager.set("widgets.media.enabled", enabled)
    _deliver()
    _close(m.rig)
    assert m.rig.stops == []


def _reaches_the_owner(m, model) -> bool:
    """Whether a playback edge of ``model`` reaches the running owner (a deleted model reaches nothing)."""
    owner = _running(m)
    seen: list = []
    owner.set_playing = lambda playing, **_kwargs: seen.append(playing)
    try:
        model.stateChanged.emit()
    except RuntimeError:
        return False
    finally:
        del owner.set_playing
    return bool(seen)


def test_a_media_flip_with_the_real_visualizer_running_never_leaves_it_bound_to_a_retired_media_model(real_owner_rig):
    """The renewal retires the Visualizer before the families and admits it after them (L3-a's order), so the running
    owner binds the Media model the renewal admitted, never the one it retired; with Media off it binds none."""
    m = real_owner_rig
    _media_flip(m, True)
    first = m.manager._quick_visualizer_media_model
    assert _running(m) is not None and first is not None
    assert first is m.manager._resolve_quick_visualizer_media_model(m.manager._quick_visualizer_unit)
    _media_flip(m, False)
    assert _running(m) is not None and m.manager._quick_visualizer_media_model is None   # on Media's slot, unbound
    assert not _reaches_the_owner(m, first)
    _media_flip(m, True)
    renewed = m.manager._quick_visualizer_media_model
    assert renewed is not None and renewed is not first
    assert renewed is m.manager._resolve_quick_visualizer_media_model(m.manager._quick_visualizer_unit)
    assert _reaches_the_owner(m, renewed) and not _reaches_the_owner(m, first)       # control: the live route reaches


@pytest.mark.parametrize("replayed", [True, False])
def test_a_failed_rebuild_at_an_abandoned_open_is_reconstructed_once_the_session_ends(vrig, caplog, replayed):
    """An open whose dialog cannot be built is abandoned: its unpark admits the released Visualizer fresh, while the
    session still holds the dialog gate. An admission that raises asks for the runtime's reconstruction, which the
    engine keeps for the session's end and asks for again once the gate is down (``replay_deferred_runtime_reload``),
    so the displays never stay without a Visualizer. The negative control (``replayed`` False: the replay taken out)
    leaves it kept and never asked for."""
    from engine import engine_handlers, settings_session

    m = vrig
    _admit_at_start(m)
    m.monkeypatch.setattr(m.rig.engine, "_display_initialized", True, raising=False)     # a live engine's displays
    m.manager.custom_layout_reload_requested.connect(
        lambda kind, generation, identity: engine_handlers.on_custom_layout_reload_requested(
            m.rig.engine, kind, generation, identity))
    if not replayed:
        m.monkeypatch.setattr(settings_session, "replay_deferred_runtime_reload", lambda _engine: None)
    _raise_at(m, "authored layout")             # the unpark's admission raises (the open only releases)

    def _boom(_rig):
        raise RuntimeError("constructor failed")
    m.rig.dialog_hook = _boom
    try:
        with caplog.at_level(logging.INFO):
            m.rig.open()
        assert m.rig.engine._settings_session is None and not m.rig.engine._settings_dialog_active
        assert m.reloads == ["visualizer_rebuild_failed"] and m.manager._quick_visualizer_owner is None
        assert "Runtime reconstruction visualizer_rebuild_failed deferred until the Settings session closes" in caplog.text
        pending = getattr(m.rig.engine, "_pending_custom_layout_reload_intent", None)
        if replayed:
            assert pending is not None and pending.request_kind == "visualizer_rebuild_failed"
            assert m.rig.engine._deferred_runtime_reload is None
        else:
            assert pending is None and m.rig.engine._deferred_runtime_reload is not None
    finally:
        m.rig.engine._pending_custom_layout_reload_intent = None       # its queued admission is then superseded
        m.rig.engine._deferred_runtime_reload = None
