"""Unavailable Studio controls retain their row and explanation but cannot author values."""
from copy import deepcopy
from dataclasses import replace

import pytest
from PySide6.QtCore import QCoreApplication, QEvent, QPoint, QPointF, Qt
from PySide6.QtGui import QKeyEvent, QMouseEvent, QWheelEvent
from PySide6.QtQml import QQmlEngine, QQmlExpression

from tests.test_studio_control_alignment import _items, _settle, studio_root  # noqa: F401
from tests.test_waveform_studio_session import MemoryStore, _schema
from ui.studio.session import StudioEditSession


def _disabled_schema(**kwargs):
    schema = _schema()
    return replace(schema, properties=(replace(schema.properties[0], enabled=False, tooltip="Capability unavailable"),
                                       schema.properties[1]), **kwargs)


@pytest.mark.parametrize("method", ["preview", "set", "reset", "compound"])
def test_disabled_paths_are_rejected_before_any_gesture_or_partial_compound_edit(method):
    store = MemoryStore({"size": 2., "pair": [.2, .8]})
    session = StudioEditSession(_disabled_schema(), store)
    before = deepcopy(session.values)
    with pytest.raises(ValueError, match="unavailable"):
        if method == "preview":
            session.preview(("size",), 5.)
        elif method == "set":
            session.set(("size",), 5., "Blocked")
        elif method == "reset":
            session.reset_property(("size",), "Blocked reset")
        else:
            session.set_many({("pair", 0): .4, ("size",): 5.}, "Blocked compound")
    assert session.values == before and not session.gesture_active
    assert not session.dirty and not store.commits and not session.undo_label


def test_dependent_edits_cannot_change_unavailable_controls_and_enabled_edits_keep_history():
    store = MemoryStore({"size": 2., "pair": [.2, .8]})
    schema = _disabled_schema(follow=lambda *_args: {"size": 7.})
    session = StudioEditSession(schema, store)
    assert session.set(("pair", 0), .4, "Enabled")
    assert session.get(("size",)) == 2. and store.commits[-1][1] == frozenset(("pair",))
    assert session.undo() and session.get(("pair", 0)) == .2
    assert session.redo() and session.get(("pair", 0)) == .4


def test_unavailable_nested_element_blocks_parent_replacement_but_retains_sibling_editing():
    schema = _schema()
    schema = replace(schema, properties=(*schema.properties,
        replace(schema.properties[1], id="quiet", path=("pair", 0), enabled=False)))
    session = StudioEditSession(schema, MemoryStore({"size": 2., "pair": [.2, .8]}))
    assert not schema.edits(("pair",)) and not schema.edits(("pair", 0))
    with pytest.raises(ValueError, match="unavailable"):
        session.set(("pair",), [.1, .9], "Whole value")
    assert session.set(("pair", 1), .9, "Enabled sibling")
    assert session.get(("pair",)) == [.2, .9]


def test_unavailable_rows_retain_layout_tooltips_and_block_qml_and_bridge_edits(studio_root, monkeypatch):
    from core.settings import visualizer_mode_registry
    monkeypatch.setattr(visualizer_mode_registry, "EXTRUDED_CAST_SHADOW_AVAILABLE", False)
    shown = {"extruded_spectrum_shadow_enabled": True}         # the shadow's own rows show only with it on
    root = studio_root("extruded_spectrum", values=shown)
    bridge = studio_root.bridge
    session = bridge._c.session
    schema = bridge._schema
    blocked = [prop for prop in schema.properties if not prop.enabled]
    assert blocked
    bridge._schema = replace(schema, workspaces=tuple(
        replace(workspace, open_groups=workspace.groups) for workspace in schema.workspaces))
    before = deepcopy(session.values)
    heights = {}
    for prop in blocked:
        bridge.setWorkspace(prop.workspace)
        bridge._rebuild_inspector()
        _settle(root)
        row = next(item for item in _items(root, "inspectorRow") if item.property("rowData")["id"] == prop.id)
        assert row.isVisible() and row.height() > 0 and 0 < row.opacity() < 1
        instrument = row.property("item")
        assert instrument is not None and not instrument.isEnabled()
        hints = _items(row, "unavailableControlHint")
        assert len(hints) == 1 and hints[0].isEnabled()
        expression = QQmlExpression(QQmlEngine.contextForObject(hints[0]), hints[0], "C.ToolTip.text")
        text, undefined = expression.evaluate()
        assert not undefined and text == prop.tooltip and text
        assert not expression.hasError(), expression.error().toString()
        heights[prop.id] = row.height()
        flick = row.parentItem()
        while flick is not None and flick.property("contentY") is None:
            flick = flick.parentItem()
        if flick is not None:
            offset = row.mapToItem(flick, QPointF()).y()
            flick.setProperty("contentY", max(0., flick.property("contentY") + offset - flick.height() / 3.))
            _settle(root)
        # Real window events on a never-shown surface: the disabled item cannot take focus or clicks.
        point = row.mapToScene(QPointF(row.width() * .7, row.height() * .5))
        # A release reports the buttons still held after it: none. One that reported the left button held left the
        # mouse device pressed for every later window in the process (20 Dec: the next module's clicks never landed).
        for kind, held in ((QEvent.Type.MouseButtonPress, Qt.MouseButton.LeftButton),
                           (QEvent.Type.MouseButtonRelease, Qt.MouseButton.NoButton)):
            QCoreApplication.sendEvent(root.window(), QMouseEvent(kind, point, point, Qt.MouseButton.LeftButton,
                held, Qt.KeyboardModifier.NoModifier))
        instrument.forceActiveFocus()
        assert not instrument.hasActiveFocus()
        QCoreApplication.sendEvent(root.window(), QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_Right,
                                                          Qt.KeyboardModifier.NoModifier))
        wheel = QWheelEvent(point, point, QPoint(), QPoint(0, 120), Qt.MouseButton.NoButton,
                            Qt.KeyboardModifier.NoModifier, Qt.ScrollPhase.NoScrollPhase, False)
        QCoreApplication.sendEvent(hints[0], wheel)
        assert not wheel.isAccepted(), "the explanation layer must leave wheel scrolling to the inspector"
        bridge.beginEdit(prop.id, "Blocked")
        bridge.previewValue(prop.id, 0, 1.)
        assert bridge.pending_previews == 0
        bridge.endEdit()
        bridge.commitValue(prop.id, 0, 1.)
        bridge.commitText(prop.id, 0, "1")
        bridge.resetProperty(prop.id)
        assert session.values == before and session.commit_count == 0 and not session.gesture_active

    # The same controls, now available, occupy exactly the same layout and have no hover blocker.
    monkeypatch.setattr(visualizer_mode_registry, "EXTRUDED_CAST_SHADOW_AVAILABLE", True)
    enabled_root = studio_root("extruded_spectrum", values=shown)
    enabled_bridge = studio_root.bridge
    enabled_schema = enabled_bridge._schema
    enabled_bridge._schema = replace(enabled_schema, workspaces=tuple(
        replace(workspace, open_groups=workspace.groups) for workspace in enabled_schema.workspaces))
    for prop in blocked:
        enabled_bridge.setWorkspace(prop.workspace)
        enabled_bridge._rebuild_inspector()
        _settle(enabled_root)
        row = next(item for item in _items(enabled_root, "inspectorRow")
                   if item.property("rowData")["id"] == prop.id)
        assert row.height() == heights[prop.id] and row.opacity() == 1
        assert row.property("item").isEnabled() and not _items(row, "unavailableControlHint")
        # Availability must preserve another rule that had already disabled the instrument itself.
        instrument = row.property("item")
        instrument.setEnabled(False)
        data = dict(row.property("rowData"))
        row.setProperty("rowData", {**data, "enabled": False})
        _settle(enabled_root)
        row.setProperty("rowData", data)
        _settle(enabled_root)
        assert not instrument.isEnabled()
