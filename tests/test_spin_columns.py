"""Settings spin boxes: never narrower than their own hint; a stacked column ends at one right edge.

Structure only: no pixel width, label, preset or default value is named. The columns are read from the real
layouts the boxes sit in (the shared form rows), by the shared Settings style pass, with no per-tab width.
"""
from __future__ import annotations

import pytest
from PySide6.QtCore import QCoreApplication, QEvent, QPoint
from PySide6.QtWidgets import (
    QAbstractSpinBox, QDoubleSpinBox, QGroupBox, QHBoxLayout, QSpinBox, QVBoxLayout, QWidget,
)

from tests._invisible_windows import keep_off_screen
from ui.tabs import shared_styles
from ui.widgets.control_shadow import apply_shadows_to_inputs


def _pump(qt_app, count=6):
    for _ in range(count):
        qt_app.processEvents()


def _spin(kind, high, suffix=""):
    spin = kind()
    spin.setRange(0, high)
    if suffix:
        spin.setSuffix(suffix)
    return spin


def _right_edge(spin, host):
    return spin.mapTo(host, QPoint(0, 0)).x() + spin.width()


def _left_edge(spin, host):
    return spin.mapTo(host, QPoint(0, 0)).x()


def _form(qt_app, rows, title="group"):
    """A group box of shared aligned rows (the way every Settings tab builds them), each row holding spin boxes."""
    host = QGroupBox(title)
    shared_styles.bind_shared_styles(host, "SPINBOX_STYLE")
    column = QVBoxLayout(host)
    for label, spins in rows:
        row, _label = shared_styles.add_aligned_row(column, label)
        for spin in spins:
            row.addWidget(spin)
        row.addStretch()
    host.resize(1100, 60 * len(rows) + 40)
    keep_off_screen(host)
    host.show()
    apply_shadows_to_inputs(host)                                  # the shared Settings style pass
    _pump(qt_app)
    return host


def _close(host):
    host.close()
    host.deleteLater()
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)


def test_a_stacked_column_ends_at_one_right_edge_and_no_box_is_under_its_hint(qt_app):
    spins = [_spin(QSpinBox, 9), _spin(QDoubleSpinBox, 999999, " seconds"), _spin(QSpinBox, 99999)]
    host = _form(qt_app, [("A", [spins[0]]), ("B", [spins[1]]), ("C", [spins[2]])])
    try:
        assert len({_left_edge(s, host) for s in spins}) == 1
        assert len({_right_edge(s, host) for s in spins}) == 1
        for spin in spins:
            assert spin.width() >= spin.sizeHint().width()
        assert spins[0].width() >= max(s.sizeHint().width() for s in spins)   # the narrow one took the widest hint
    finally:
        _close(host)


def test_columns_inside_one_row_are_separate_columns(qt_app):
    first = [_spin(QSpinBox, 9), _spin(QSpinBox, 99999)]
    second = [_spin(QSpinBox, 999999999), _spin(QSpinBox, 99)]
    host = _form(qt_app, [("A", [first[0], second[0]]), ("B", [first[1], second[1]])])
    try:
        assert first[0].width() == first[1].width()
        assert second[0].width() == second[1].width()
        assert first[0].width() != second[0].width()               # each column took its own widest hint
        for spin in first + second:
            assert spin.width() >= spin.sizeHint().width()
    finally:
        _close(host)


def test_the_two_boxes_of_a_pair_are_as_wide_as_each_other_and_as_their_neighbours(qt_app):
    """Minimum beside maximum with boxes of two widths looked like two unrelated settings."""
    host = QGroupBox("pairs")
    shared_styles.bind_shared_styles(host, "SPINBOX_STYLE")
    column = QVBoxLayout(host)
    above, low, high, lone = (_spin(QSpinBox, 9999, " px"), *(_spin(QSpinBox, most) for most in (9, 99, 9)))
    row, _label = shared_styles.add_aligned_row(column, "Above:")
    row.addWidget(above)
    row.addStretch()
    for boxes in ((low, high), (None, lone)):
        for half, spin in zip(shared_styles.add_pair_row(column), boxes):
            if spin is not None:
                row, _label = shared_styles.add_aligned_row(half, "Half:")
                row.addWidget(spin)
                row.addStretch()
    host.resize(1100, 300)
    keep_off_screen(host)
    host.show()
    try:
        apply_shadows_to_inputs(host)
        _pump(qt_app)
        assert len({spin.width() for spin in (above, low, high, lone)}) == 1
        assert _left_edge(low, host) == _left_edge(above, host) and _left_edge(high, host) == _left_edge(lone, host)
    finally:
        _close(host)


def test_separate_groups_are_not_forced_to_one_width(qt_app):
    wide = _form(qt_app, [("A", [_spin(QSpinBox, 999999999, " frames")])], "one")
    narrow = _form(qt_app, [("A", [_spin(QSpinBox, 9)])], "two")
    try:
        a = wide.findChildren(QAbstractSpinBox)[0]
        b = narrow.findChildren(QAbstractSpinBox)[0]
        assert a.width() > b.width()
        assert b.width() >= b.sizeHint().width()
    finally:
        _close(wide)
        _close(narrow)


def test_a_column_follows_its_boxes_when_a_hint_shrinks(qt_app):
    wide, other = _spin(QSpinBox, 99999999, " frames"), _spin(QSpinBox, 9)
    host = _form(qt_app, [("A", [wide]), ("B", [other])])
    try:
        before = other.width()
        wide.setSuffix("")
        wide.setRange(0, 9)
        apply_shadows_to_inputs(host)
        _pump(qt_app)
        assert other.width() < before
        assert other.width() == wide.width() >= wide.sizeHint().width()
    finally:
        _close(host)


def test_no_settings_spin_box_is_pinned_under_its_hint_or_split_from_its_column(tmp_path):
    """Whole-dialog guard: a tab that pins a spin box narrower than its hint (or one column that ends ragged) fails."""
    from PySide6.QtWidgets import QApplication
    from core.animation import AnimationManager
    from core.settings.settings_manager import SettingsManager
    from ui.settings_control_columns import _QWIDGETSIZE_MAX, box_column
    from ui.settings_dialog import SettingsDialog
    from ui.tabs.shared_styles import PAIR_FIELD_WIDTH

    app = QApplication.instance() or QApplication([])
    manager = SettingsManager(application="spin_columns", storage_base_dir=tmp_path)
    dialog = SettingsDialog(manager, AnimationManager())
    try:
        for key in dialog._tab_keys:
            dialog._switch_tab(dialog._tab_index_for_key(key), animate=False)
            _pump(app, 8)
        spins = dialog.findChildren(QAbstractSpinBox)
        assert spins
        offenders = []
        for spin in spins:
            spin.ensurePolished()
            hint = spin.sizeHint().width()
            name = (spin.objectName() or type(spin).__name__)
            if spin.maximumWidth() < hint or spin.minimumWidth() < hint:
                offenders.append(f"{name}: pinned under its hint")
            if spin.maximumWidth() < _QWIDGETSIZE_MAX:
                offenders.append(f"{name}: its tab fixes its width")
            column, paired = box_column(spin)
            members = [box for box in column if isinstance(box, QAbstractSpinBox)]
            if len({m.minimumWidth() for m in members if not paired or m.minimumWidth() <= PAIR_FIELD_WIDTH}) > 1:
                offenders.append(f"{name}: column minimum widths differ")
        assert not offenders, offenders
    finally:
        dialog.close()
        QCoreApplication.processEvents()
        dialog.deleteLater()
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        QCoreApplication.processEvents()
        assert manager.flush(timeout=5.0)
