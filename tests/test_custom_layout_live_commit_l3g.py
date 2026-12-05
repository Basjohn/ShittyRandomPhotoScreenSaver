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
