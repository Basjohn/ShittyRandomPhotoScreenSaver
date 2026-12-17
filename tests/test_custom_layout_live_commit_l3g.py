"""L3-g: an Edit Save that closes an ordinary widget its gesture moved to another display retires it live.

Before L3-g that Save classified the close as ``family_presence_changed`` and asked for the rebuild (``save_continue``),
though the store it had just written turns the widget off, and until that rebuild the moved card stayed on the other
display with its family still bound to the first. The end state a fresh start shows for that store is no card at all.

The rig is the two-display Edit rig of ``test_visualizer_expansion_two_display_edit`` (plain: two real clock displays,
the real ``QuickCustomLayoutOwner``, a real store in ``tmp_path``; nothing shown). Test-owned values only: the clock is
routed to the first display and the second display's copy retired through the Edit-disable route before Edit opens.
"""
from __future__ import annotations

import gc
import weakref

import pytest
from PySide6.QtCore import QCoreApplication, QEvent

from rendering.widget_stacking import DisplayStackObstacle

import tests.test_visualizer_expansion_two_display_edit as two
from tests.test_visualizer_expansion_two_display_edit import display, rig_factory  # noqa: F401  (fixtures)


@pytest.fixture
def one_clock(monkeypatch):
    real = two._settings

    def _settings(root):
        settings = real(root)
        settings.set("widgets.clock.monitor", "1")      # the first display only (test-owned)
        settings.save()
        return settings

    monkeypatch.setattr(two, "_settings", _settings)


def _moved_then_closed(rig):
    """Edit from the first display, move the clock onto the second (the scene coordinator's own transfer, as a drag
    across the edge makes it), then close it with X."""
    assert rig.view.presenter.retire_live_custom_layout_item("clock")
    assert rig.enter(rig.other, "menu")
    owner = rig.owner
    (item,) = owner.session.items()
    assert item.model_identity == "clock" and not item.is_duplicate
    source = owner._bindings[item.current_display_identity]
    target = next(binding for binding in owner._bindings.values() if binding.unit is rig.view)
    projected = owner._project_onto_display(item, source, target)
    item.set_current_display(target.identity, monitor_route=target.monitor_route)
    item.set_geometry(projected)
    owner.session.notify_item_changed(item)
    host = rig.view.runtime.scene_controller.ordinary_widget_host
    family = rig.other.presenter.presentation_for_widget_id("clock")
    assert host.presentation_for_model_identity("clock").item is family.item      # the gesture moved the card
    rig.view.runtime.scene_controller.custom_layout_overlay.model.closeItem(0)
    assert not item.current_enabled
    return family


def _remains(rig):
    found = []
    for unit in (rig.other, rig.view):
        presenter = unit.presenter
        if presenter.presentation_for_widget_id("clock") is not None:
            found.append((unit.screen_index, "family"))
        if unit.runtime.scene_controller.ordinary_widget_host.presentation_for_model_identity("clock") is not None:
            found.append((unit.screen_index, "item"))
        if "clock" in presenter._stack_order or "clock" in presenter._geometry_sinks:
            found.append((unit.screen_index, "layout"))
        if any(widget_id == "clock" for widget_id, _binding in presenter._geometry_bindings):
            found.append((unit.screen_index, "binding"))
    return found


def _settle(qt_app):
    for _ in range(4):
        qt_app.processEvents()
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)


@pytest.mark.qt
def test_a_moved_then_closed_widget_is_retired_live_and_nothing_of_it_remains(one_clock, rig_factory):  # noqa: F811
    rig = rig_factory(plain=True, view_index=1)
    _moved_then_closed(rig)
    assert rig.host._save_quick_custom_layout()
    assert rig.reloads == []
    assert rig.settings.get("widgets.clock.enabled") is False
    assert _remains(rig) == []                     # a fresh start of this store shows no clock on either display


@pytest.mark.qt
def test_negative_control_without_the_l3g_case_the_save_rebuilds(one_clock, rig_factory, monkeypatch):  # noqa: F811
    from rendering.quick.custom_layout_owner import QuickCustomLayoutOwner

    monkeypatch.setattr(QuickCustomLayoutOwner, "_retires_a_moved_ordinary_item", lambda self, item: False)
    rig = rig_factory(plain=True, view_index=1)
    _moved_then_closed(rig)
    assert rig.host._save_quick_custom_layout()
    assert rig.reloads == ["save_continue"]
    assert _remains(rig) != []                     # until that rebuild the card is still there


@pytest.mark.qt
def test_negative_control_an_inexact_move_keeps_the_rebuild(one_clock, rig_factory):  # noqa: F811
    """The target host no longer holds the very retained item: not this case, so the existing classification."""
    rig = rig_factory(plain=True, view_index=1)
    _moved_then_closed(rig)
    owner = rig.owner
    (item,) = owner.session.items()
    host = rig.view.runtime.scene_controller.ordinary_widget_host
    real = host.presentation_for_model_identity
    host.presentation_for_model_identity = lambda identity: None if identity == "clock" else real(identity)
    try:
        assert owner._retires_a_moved_ordinary_item(item) is False
        assert owner._live_commit_topology_reason() == "family_presence_changed"
    finally:
        del host.presentation_for_model_identity


@pytest.mark.qt
def test_the_retired_moved_widget_is_freed_without_a_collection(one_clock, rig_factory, qt_app):  # noqa: F811
    rig = rig_factory(plain=True, view_index=1)
    family = _moved_then_closed(rig)
    refs = [weakref.ref(family), weakref.ref(family.model), weakref.ref(family.item)]
    del family
    gc.disable()
    try:
        assert all(ref() is not None for ref in refs)
        assert rig.host._save_quick_custom_layout() and rig.reloads == []
        _settle(qt_app)
        assert [type(ref()).__name__ for ref in refs if ref() is not None] == []
    finally:
        gc.enable()


# --- several items in one Save: a duplicate closed, a move, a move then a close --------------------------------------

@pytest.fixture
def three_clocks(monkeypatch):
    """Test-owned: the shared clock on both displays (two copies), clock2 and clock3 on the first display only."""
    real = two._settings

    def _settings(root):
        settings = real(root)
        for widget_id in ("clock2", "clock3"):
            settings.set(f"widgets.{widget_id}.enabled", True)
            settings.set(f"widgets.{widget_id}.monitor", "1")
        settings.save()
        return settings

    monkeypatch.setattr(two, "_settings", _settings)


def _item(owner, identity, display_identity):
    return next(item for item in owner.session.items()
                if item.model_identity == identity and item.current_display_identity == display_identity)


def _move(owner, item, target_unit):
    """The scene coordinator's own transfer, as a drag across the edge makes it."""
    source = owner._bindings[item.current_display_identity]
    target = next(binding for binding in owner._bindings.values() if binding.unit is target_unit)
    projected = owner._project_onto_display(item, source, target)
    item.set_current_display(target.identity, monitor_route=target.monitor_route)
    item.set_geometry(projected)
    owner.session.notify_item_changed(item)


def _close_on(rig, unit, identity):
    rows = rig.rows(unit)
    unit.runtime.scene_controller.custom_layout_overlay.model.closeItem(rows.index(identity))


def _shown(rig):
    """Per display (by index): the clock-family instances it binds and the retained items its host holds."""
    shown = {}
    for unit in rig.units:
        host = unit.runtime.scene_controller.ordinary_widget_host
        shown[unit.screen_index] = (
            tuple(sorted(w for w in ("clock", "clock2", "clock3") if unit.presenter.presentation_for_widget_id(w))),
            tuple(sorted(w for w in ("clock", "clock2", "clock3") if host.presentation_for_model_identity(w))))
    return shown


def _routed(settings, indices):
    """What a fresh admission of the stored map binds per display: an enabled instance on every display its stored
    monitor route names (``ALL`` or the 1-based display number)."""
    widgets = settings.get_widgets_map()
    routed = {}
    for index in indices:
        ids = tuple(sorted(w for w in ("clock", "clock2", "clock3") if widgets[w].get("enabled")
                           and str(widgets[w].get("monitor")) in ("ALL", str(index + 1))))
        routed[index] = (ids, ids)
    return routed


def _three_item_save(rig):
    """One Edit, one Save: one copy of the shared clock closed, clock2 moved to the second display, clock3 moved there
    and closed."""
    first, second = rig.units                                  # display 0, display 1
    for widget_id in ("clock2", "clock3"):                     # the stored route "1": the second display's copies go
        assert second.presenter.retire_live_custom_layout_item(widget_id)
    assert _shown(rig) == {0: (("clock", "clock2", "clock3"),) * 2, 1: (("clock",),) * 2}
    assert rig.enter(rig.other, "menu")
    owner = rig.owner
    ident = {unit.screen_index: next(b.identity for b in owner._bindings.values() if b.unit is unit)
             for unit in rig.units}
    shared = _item(owner, "clock", ident[1])
    assert shared.is_duplicate
    _close_on(rig, second, "clock")                            # one copy of the shared clock
    _move(owner, _item(owner, "clock2", ident[0]), second)     # a move
    moved = _item(owner, "clock3", ident[0])
    _move(owner, moved, second)                                # a move ...
    _close_on(rig, second, "clock3")                           # ... then a close, in the same Save
    assert shared.removed and not moved.current_enabled
    assert rig.host._save_quick_custom_layout()


@pytest.mark.qt
def test_a_save_with_a_closed_duplicate_a_move_and_a_moved_then_closed_widget_equals_its_stored_routing(
        three_clocks, rig_factory):  # noqa: F811
    rig = rig_factory(plain=True, view_index=1)
    _three_item_save(rig)
    assert rig.reloads == []                                   # one live commit, no rebuild
    widgets = rig.settings.get_widgets_map()
    assert (widgets["clock"]["enabled"], str(widgets["clock"]["monitor"])) == (True, "1")
    assert (widgets["clock2"]["enabled"], str(widgets["clock2"]["monitor"])) == (True, "2")
    assert widgets["clock3"]["enabled"] is False
    assert _shown(rig) == _routed(rig.settings, (0, 1)) == {0: (("clock",),) * 2, 1: (("clock2",),) * 2}


@pytest.mark.qt
def test_negative_control_without_the_l3g_case_the_several_item_save_rebuilds_and_differs_until_then(
        three_clocks, rig_factory, monkeypatch):  # noqa: F811
    from rendering.quick.custom_layout_owner import QuickCustomLayoutOwner

    monkeypatch.setattr(QuickCustomLayoutOwner, "_retires_a_moved_ordinary_item", lambda self, item: False)
    rig = rig_factory(plain=True, view_index=1)
    _three_item_save(rig)
    assert rig.reloads == ["save_continue"]
    assert _shown(rig) != _routed(rig.settings, (0, 1))       # the comparison sees what is left until the rebuild


# --- R-276: the live retirement fences the retiring card against its own teardown signal (side defect, 7 Dec) ------

class _NoFence(set):
    """The pre-R-276 order: nothing is fenced while the family retires (the negative control)."""

    def add(self, _identity):
        return None


def _retire_a_displaced_card(rig, qtbot, widget_id, *, fenced: bool):
    """Retire ``widget_id`` on the second display through the real path while stacking holds it off its own rect (an
    external obstacle, the seam the Media+Visualizer block uses). Inside the presentation's retirement the host
    detaches the card's QML item, whose preferred-size signal reaches the card's own, still-connected binding; that
    is the real teardown signal, nothing here emits it. Returns the result, the card ids the authored-layout observer
    was handed and the exceptions raised at the Qt boundary."""
    presenter = rig.units[1].presenter
    own = dict(presenter._geometry_bindings)[widget_id]
    rect = own.current_geometry                               # wherever the stored layout puts the card
    presenter.set_external_stack_obstacles(
        [DisplayStackObstacle("block", rect.x - 40, rect.y - 40, rect.width + 80, rect.height + 80)])
    assert presenter.geometry_for(widget_id) != own.current_geometry, "stacking must hold the card off its own rect"
    observed = []
    presenter.set_layout_observer(lambda identity, _geometry: observed.append(identity) if identity == widget_id else None)
    if not fenced:
        presenter._retiring_widget_ids = _NoFence()
    try:
        with qtbot.captureExceptions() as exceptions:
            retired = presenter.retire_live_custom_layout_item(widget_id)
    finally:
        presenter.set_layout_observer(None)
    return retired, observed, [str(value) for _type, value, _tb in exceptions]


@pytest.mark.qt
def test_the_retiring_cards_own_teardown_signal_reaches_no_observer_sink_or_reflow(three_clocks, rig_factory,  # noqa: F811
                                                                                   qtbot):
    rig = rig_factory(plain=True, view_index=1)
    presenter = rig.units[1].presenter
    retired, observed, raised = _retire_a_displaced_card(rig, qtbot, "clock2", fenced=True)
    assert retired and observed == [] and raised == []
    assert "clock2" not in presenter._geometry_sinks and presenter.presentation_for_widget_id("clock2") is None
    assert not presenter._retiring_widget_ids


@pytest.mark.qt
def test_negative_control_unfenced_the_teardown_signal_reaches_the_observer_and_the_retired_cards_sink(
        three_clocks, rig_factory, qtbot):  # noqa: F811
    rig = rig_factory(plain=True, view_index=1)
    _retired, observed, raised = _retire_a_displaced_card(rig, qtbot, "clock2", fenced=False)
    assert observed == ["clock2"]
    assert any("retained overlay widget has retired" in text for text in raised), raised
