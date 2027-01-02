"""Settings by keyboard and screen reader (``ui/settings_reading_order.py``): every field says what it is called, and Tab
goes the way the page is read. No label, order or count of a page is named here."""
from __future__ import annotations

import gc

import pytest
from PySide6.QtCore import QCoreApplication, QEvent, Qt
from PySide6.QtGui import QAccessible
from PySide6.QtWidgets import (
    QAbstractButton, QAbstractSlider, QAbstractSpinBox, QCheckBox, QComboBox, QHBoxLayout, QLabel, QLineEdit, QScrollBar,
    QSlider, QSpacerItem, QSpinBox, QVBoxLayout, QWidget, QWidgetItem,
)

from tests.test_control_alignment import _build_every_page
from ui.flow_layout import FlowLayout
from ui.settings_reading_order import follow_the_page
from ui.tabs.shared_styles import build_bucket_toggle

pytestmark = pytest.mark.qt
FIELDS = (QAbstractSpinBox, QComboBox, QAbstractSlider, QLineEdit)


def _line(page: QVBoxLayout, *parts) -> None:
    line = QHBoxLayout()
    for part in parts:
        line.addWidget(QLabel(part) if isinstance(part, str) else part)
    line.addStretch()
    page.addLayout(line)


def _layout_items() -> list:
    """The Python objects of Qt's layout items. One that outlives its item kills the process (``ui/layout_reading.py``)."""
    gc.collect()
    return [item for item in gc.get_objects() if type(item) in (QWidgetItem, QSpacerItem)]


def _stops(window: QWidget) -> list[QWidget]:
    stops, at = [], window.nextInFocusChain()
    while at is not window:
        if at.focusPolicy() & Qt.FocusPolicy.TabFocus and not isinstance(at.parentWidget(), FIELDS):
            stops.append(at)
        at = at.nextInFocusChain()
    return stops


def test_a_field_is_called_by_the_words_that_begin_its_line(qt_app):
    page = QWidget()
    lines = QVBoxLayout(page)
    size, slider, turns, thickness, own, below = (QSpinBox(), QSlider(), QSpinBox(), QSpinBox(), QComboBox(), QLineEdit())
    own.setAccessibleName("Its own")
    rule = QCheckBox("Show a line")
    _line(lines, "Size:", size)
    _line(lines, "Speed:", slider, "40 %", turns)               # what follows a field without a colon is its value
    _line(lines, rule, thickness)
    _line(lines, "Words beside it:", own)
    lines.addWidget(QLabel("Address:"))
    lines.addWidget(below)
    nameless = QSpinBox()
    lines.addWidget(nameless)
    follow_the_page([page])
    assert [field.accessibleName() for field in (size, slider, turns, thickness, own, below, nameless)] == [
        "Size", "Speed", "Speed", "Show a line", "Its own", "Address", ""]
    assert not rule.accessibleName()                            # its words are its name already


def test_tab_goes_from_a_folds_header_into_its_own_body(qt_app):
    """Built as a page builds: every header first, then the bodies, the last one before the first."""
    page = QWidget()
    lines = QVBoxLayout(page)
    folds = [build_bucket_toggle(lines, title, expanded=True) for title in ("One", "Two")]
    fields = {}
    for number, (_header, _body, inside) in reversed(list(enumerate(folds))):
        second, first = QSpinBox(), QSpinBox()
        _line(inside, "First:", first)
        _line(inside, "Second:", second)
        fields[number] = [first, second]
    follow_the_page([folds[1][1], fields[0][0]])                # a whole body, and a field that came by itself
    assert _stops(page) == [folds[0][0], *fields[0], folds[1][0], *fields[1]]


def test_every_field_of_the_real_settings_says_what_it_is_called_and_every_fold_leads_into_itself(tmp_path, qt_app):
    from core.settings.settings_manager import SettingsManager
    from ui.settings_dialog import SettingsDialog
    from ui.widgets.bucket_tree import BucketTreeBody
    from ui.widgets.continuous_border import BucketToggle

    manager = SettingsManager(application="reading_order", storage_base_dir=tmp_path)
    before = _layout_items()                                    # held, so that no new one can have the place of one of these
    dialog, nameless, strays = SettingsDialog(manager), [], []

    def look(_dialog=None) -> None:
        for field in dialog.findChildren(QWidget):
            if not isinstance(field, (*FIELDS, QAbstractButton)) or isinstance(field, QScrollBar) \
                    or field.focusPolicy() == Qt.FocusPolicy.NoFocus or isinstance(field.parentWidget(), FIELDS):
                continue
            if not QAccessible.queryAccessibleInterface(field).text(QAccessible.Text.Name).strip():
                nameless.append((type(field).__name__, field.objectName(), type(field.parentWidget()).__name__))
        stops = _stops(dialog)
        for header, after in zip(stops, stops[1:]):
            body = getattr(header, "_srpss_bucket_body", None) if isinstance(header, BucketToggle) else None
            if body is not None and any(body.isAncestorOf(stop) for stop in stops) and not body.isAncestorOf(after):
                strays.append((header.text(), type(after).__name__))

    try:
        _build_every_page(dialog, qt_app, on_mode_body=look)
        look()
        # About measures the room for its pictures only while it is shown: asked here, so that what it reads counts.
        from ui.settings_about_tab import _header_room
        _header_room(dialog, dialog._about_content_card.parentWidget())
        assert not nameless and not strays
        for fold in dialog.findChildren(BucketTreeBody):        # its rail reads its rows while it is drawn
            fold.grab()
        kept = [item for item in _layout_items() if not any(item is older for older in before)]
        flows = [item for flow in dialog.findChildren(FlowLayout) for item in flow._items]
        assert [item for item in kept if not any(item is own for own in flows)] == [], "read it with ui/layout_reading.py"
    finally:
        dialog.close()
        dialog.deleteLater()
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        assert manager.flush(timeout=5.0)
