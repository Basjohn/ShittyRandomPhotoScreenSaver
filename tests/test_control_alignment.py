"""Settings combo boxes and spin boxes: one shared rule, no per-tab widths.

Structure only. A combo is as wide as its longest item plus the style's padding, read from the model at run time
(items that arrive after construction included), never stretched by its row, never pinned by a tab; a spin box's
value starts at the left like every other control's text; a colour row is labelled like every other row. No test here names a pixel width, a label, a preset or a
default value.
"""
from __future__ import annotations

import pytest
from PySide6.QtCore import QCoreApplication, QEvent, Qt
from PySide6.QtGui import QFont, QIcon, QPixmap
from PySide6.QtWidgets import (
    QAbstractSpinBox, QComboBox, QDoubleSpinBox, QHBoxLayout, QLabel, QSizePolicy, QSpinBox, QWidget,
)

from tests._invisible_windows import keep_off_screen
from ui.styled_popup import ColorSwatchButton
from ui.tabs import shared_styles
from ui.widgets.styled_combo_box import StyledComboBox
from ui.widgets.styled_font_combo_box import StyledFontComboBox

QWIDGETSIZE_MAX = 16777215
VARIANTS = ("regular", "compact", "mini", "hero")


def _pump(qt_app, count=4):
    for _ in range(count):
        qt_app.processEvents()


def _row_host(qt_app, combo_factory, *, stretch_item=False):
    """A wide row hosting one combo the way a tab does: an HBox ending in a stretch.

    ``stretch_item`` also gives the combo itself a stretch factor (a row that asks the combo to fill)."""
    host = QWidget()
    shared_styles.bind_shared_styles(host, "COMBOBOX_STYLE")
    layout = QHBoxLayout(host)
    layout.setContentsMargins(11, 3, 11, 3)
    combo = combo_factory(host)
    layout.addWidget(combo, 1 if stretch_item else 0)
    layout.addStretch()
    host.resize(1400, 120)
    keep_off_screen(host)
    host.show()
    _pump(qt_app)
    return host, layout, combo


def _row_keeps_left(widget) -> bool:
    """True when the row layout holding ``widget`` cannot centre it: an expanding spacer follows it, or it is
    explicitly left-aligned. (A fixed-size widget alone in a box layout is centred by Qt.)"""
    from PySide6.QtWidgets import QBoxLayout, QLayout, QSpacerItem

    def find(layout):
        for index in range(layout.count()):
            item = layout.itemAt(index)
            if item.widget() is widget:
                return layout, index
            if item.layout() is not None:
                found = find(item.layout())
                if found is not None:
                    return found
        return None

    parent = widget.parentWidget()
    while parent is not None:
        top = parent.layout()
        found = find(top) if top is not None else None
        if found is not None:
            layout, index = found
            if not isinstance(layout, QBoxLayout):
                return True                      # flow/grid/form rows place from the start, or are checked elsewhere
            if layout.direction() not in (QBoxLayout.Direction.LeftToRight, QBoxLayout.Direction.RightToLeft):
                return True
            if layout.itemAt(index).alignment() & Qt.AlignmentFlag.AlignLeft:
                return True
            for later in range(index + 1, layout.count()):
                item = layout.itemAt(later)
                spacer = item.spacerItem() if hasattr(item, "spacerItem") else None
                if isinstance(spacer, QSpacerItem) and spacer.sizePolicy().horizontalPolicy() in (
                        QSizePolicy.Policy.Expanding, QSizePolicy.Policy.MinimumExpanding):
                    return True
                if item.widget() is not None and item.widget().sizePolicy().horizontalPolicy() in (
                        QSizePolicy.Policy.Expanding, QSizePolicy.Policy.MinimumExpanding):
                    return True
            return False
        parent = parent.parentWidget()
    return True


def _advance(combo, text):
    return combo.fontMetrics().horizontalAdvance(text)


def _qts_width(combo) -> int:
    """What Qt's own ``AdjustToContents`` makes of ``combo``: the width the shared rule has to give."""
    combo.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToContents)
    width = QComboBox.sizeHint(combo).width()
    combo.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToContentsOnFirstShow)
    return width


def _close(host):
    host.close()
    host.deleteLater()


@pytest.mark.parametrize("variant", VARIANTS)
@pytest.mark.parametrize("stretch", (False, True))
def test_combo_follows_its_model_and_stays_at_the_left_edge(qt_app, variant, stretch):
    host, layout, combo = _row_host(qt_app, lambda p: StyledComboBox(p, size_variant=variant), stretch_item=stretch)
    try:
        short, long_ = "ab", "a considerably longer entry that arrives after the combo was built"
        combo.addItem(short)
        _pump(qt_app)
        narrow = combo.width()
        assert combo.width() == combo.sizeHint().width()                 # the row did not stretch it
        assert combo.geometry().left() == layout.contentsMargins().left()  # and it sits at the row's left edge

        combo.addItem(long_)                                             # filled later, as fonts/monitors are
        _pump(qt_app)
        wide = combo.width()
        assert wide == combo.sizeHint().width()
        assert abs((wide - narrow) - (_advance(combo, long_) - _advance(combo, short))) <= 1  # padding is constant

        combo.removeItem(1)                                              # and it shrinks back with the model
        _pump(qt_app)
        assert combo.width() == narrow

        combo.setItemText(0, long_)                                      # an item changed in place
        _pump(qt_app)
        assert combo.width() == wide
    finally:
        _close(host)


@pytest.mark.parametrize("variant", VARIANTS)
def test_combo_is_never_clipped_and_carries_no_pinned_width(qt_app, variant):
    host, _layout, combo = _row_host(qt_app, lambda p: StyledComboBox(p, size_variant=variant))
    try:
        combo.addItems(["x", "a mid sized entry", "the longest entry of the three, by some distance"])
        _pump(qt_app)
        longest = max(_advance(combo, combo.itemText(i)) for i in range(combo.count()))
        assert combo.width() > longest                                   # text plus the style's padding
        assert combo.minimumWidth() == 0 and combo.maximumWidth() == QWIDGETSIZE_MAX
        assert combo.sizePolicy().horizontalPolicy() == QSizePolicy.Policy.Fixed
        # The same as Qt's own rule, with an icon, in another font and with nothing in it too.
        assert combo.sizeHint().width() == _qts_width(combo)
        picture = QPixmap(16, 16)
        picture.fill(Qt.GlobalColor.red)
        for change in (lambda: combo.setItemIcon(2, QIcon(picture)), lambda: combo.setStyleSheet("font-size: 23px;"),
                       lambda: combo.addItem("and then one that is longer than the longest entry of the three was"),
                       lambda: combo.setItemText(3, "W" * 50), combo.clear):
            before = combo.width()
            change()
            _pump(qt_app)
            assert combo.width() == combo.sizeHint().width() == _qts_width(combo) != before
    finally:
        _close(host)


def test_combo_minimum_hint_does_not_keep_a_stale_floor(qt_app):
    """Qt caches the minimum hint without invalidating it on row changes; a combo emptied after a long fill
    must not stay at the long fill's width."""
    host, _layout, combo = _row_host(qt_app, lambda p: StyledComboBox(p))
    try:
        combo.addItems(["a long first fill " * 4])
        _pump(qt_app)
        assert combo.minimumSizeHint().width() == combo.sizeHint().width()
        long_width = combo.width()
        combo.clear()
        combo.addItem("s")
        _pump(qt_app)
        assert combo.minimumSizeHint().width() == combo.sizeHint().width()
        assert combo.width() == combo.sizeHint().width()
        assert combo.width() < long_width
    finally:
        _close(host)


def test_font_combo_width_is_the_shown_family_never_cut_and_never_the_longest_installed(qt_app):
    host, layout, combo = _row_host(qt_app, lambda p: StyledFontComboBox(p, size_variant="hero"), stretch_item=True)
    try:
        assert combo.count() > 1
        advances = sorted((_advance(combo, combo.itemText(i)), i) for i in range(combo.count()))
        (short, short_index), (long, long_index) = advances[0], advances[-1]
        assert short < long
        widths = {}
        for name, index, advance in (("short", short_index, short), ("long", long_index, long)):
            combo.setCurrentIndex(index)
            _pump(qt_app)
            assert combo.width() == combo.sizeHint().width() == combo.minimumSizeHint().width()
            assert combo.width() > advance                               # the shown name fits whole, with padding
            assert combo.geometry().left() == layout.contentsMargins().left()
            assert combo.minimumWidth() == 0 and combo.maximumWidth() == QWIDGETSIZE_MAX
            widths[name] = combo.width()
        assert widths["short"] < widths["long"]                          # a short name does not hold the long one's room
        assert widths["long"] == QComboBox.sizeHint(combo).width()       # same padding as the shared rule
        # Control: the old rule gave every shown name the longest family's width.
        combo.setCurrentIndex(short_index)
        _pump(qt_app)
        assert QComboBox.sizeHint(combo).width() == widths["long"] > combo.width()
        # A tab loads with the box's signals blocked: the width still follows what is shown.
        combo.blockSignals(True)
        combo.setCurrentFont(QFont(combo.itemText(long_index)))
        combo.blockSignals(False)
        _pump(qt_app)
        assert combo.currentIndex() == long_index and combo.width() == widths["long"]
        combo.setCurrentIndex(short_index)
        _pump(qt_app)
        # The list still fits every name whole.
        keep_off_screen(combo.view().window())
        combo.showPopup()
        _pump(qt_app)
        assert combo.view().parentWidget().width() >= widths["long"] > combo.width()
        first_open = combo.view().parentWidget().width()
        combo.hidePopup()
        # The list is that width on every open: it grew by the difference each time in the real dialog (5 Dec).
        for _ in range(3):
            combo.showPopup()
            _pump(qt_app)
            assert combo.view().parentWidget().width() == first_open
            combo.hidePopup()
            _pump(qt_app)
    finally:
        _close(host)


def test_bounded_combo_keeps_one_width_for_any_entry_and_its_list_shows_the_longest_whole(qt_app):
    """A box fed with user data is a fixed character count wide whatever it holds; its list still shows every entry
    whole. Negative control: the shared longest-item rule widens with the same entry."""
    def fill(combo, text):
        combo.addItem(text)
        _pump(qt_app)

    host, _layout, bounded = _row_host(qt_app, lambda p: StyledComboBox(p))
    plain_host, _plain_layout, plain = _row_host(qt_app, lambda p: StyledComboBox(p))
    try:
        bounded.setEditable(True)
        bounded.use_bounded_width(28)
        assert bounded.has_bounded_width() and not plain.has_bounded_width()
        _pump(qt_app)
        empty_width = bounded.width()
        fill(bounded, "w" * 27)
        assert bounded.width() == empty_width
        long_text = "W" * 120
        fill(bounded, long_text)
        assert bounded.width() == empty_width < host.width()
        assert bounded.minimumWidth() == 0 and bounded.maximumWidth() == QWIDGETSIZE_MAX
        # Control: the longest-item rule takes the long entry's width.
        fill(plain, "w" * 27)
        before = plain.width()
        fill(plain, long_text)
        assert plain.width() > before
        # The list shows the longest entry whole, at the same width on every open, never past the screen.
        longest = _advance(bounded, long_text)
        keep_off_screen(bounded.view().window())
        widths = []
        for _ in range(3):
            bounded.showPopup()
            _pump(qt_app)
            widths.append(bounded.view().parentWidget().width())
            bounded.hidePopup()
            _pump(qt_app)
        from ui.widget_screen import widget_screen      # never host.screen(): R-278

        screen_width = widget_screen(host).availableGeometry().width()
        assert len(set(widths)) == 1 and widths[0] > bounded.width()
        assert widths[0] >= min(longest, screen_width) or widths[0] == screen_width
        # The long entry goes: the list is no longer held at the long entry's width.
        bounded.removeItem(bounded.count() - 1)
        bounded.removeItem(bounded.count() - 1)
        bounded.addItem("s")
        _pump(qt_app)
        bounded.showPopup()
        _pump(qt_app)
        assert bounded.view().parentWidget().width() < widths[0]
        bounded.hidePopup()
    finally:
        _close(host)
        _close(plain_host)


@pytest.mark.parametrize("spin_class", (QSpinBox, QDoubleSpinBox))
def test_spin_box_value_starts_at_the_left(qt_app, spin_class):
    host = QWidget()
    host.setStyleSheet(shared_styles.SPINBOX_STYLE)
    spin = spin_class(host)
    try:
        keep_off_screen(host)
        host.show()
        spin.ensurePolished()
        _pump(qt_app)
        assert bool(spin.alignment() & Qt.AlignmentFlag.AlignLeft)
        assert not bool(spin.alignment() & Qt.AlignmentFlag.AlignHCenter)
    finally:
        _close(host)


def _page_of(widget) -> str:
    """The Settings tab a widget sits in (its ``<key>_tab`` attribute on the dialog), for an offender's report."""
    dialog = widget.window()
    parent = widget
    while parent is not None:
        for key in getattr(dialog, "_tab_keys", ()):
            if dialog.__dict__.get(f"{key}_tab") is parent:
                return key
        parent = parent.parentWidget()
    return "?"


def _build_every_page(dialog, app, on_mode_body=None) -> None:
    """Visit every tab, then build every lazy page inside them by the tabs' own routes: the Widgets tab's lazy
    sections (``ensure_all_sections_built``), each transition's page (``_ensure_transition_page``, which builds
    only an activated transition, so each is activated first, as the operator would) and each Visualizer mode's body
    (``_select_mode_page``, the pill's own route). A mode body can be retired when another is selected, so
    ``on_mode_body(dialog)`` is called while each one is built."""
    for key in dialog._tab_keys:
        dialog._switch_tab(dialog._tab_index_for_key(key), animate=False)
        _pump(app, 6)
    widgets = dialog._get_tab_instance("widgets")
    if widgets is not None:
        widgets.ensure_all_sections_built()
    transitions = dialog._get_tab_instance("transitions")
    if transitions is not None:
        for name, box in dict(getattr(transitions, "_activation_checkboxes", {})).items():
            if not box.isChecked():
                box.setChecked(True)
            transitions._ensure_transition_page(name)
    visualizers = dialog._get_tab_instance("visualizers")
    if visualizers is not None:
        host = visualizers._vis_body_host
        for mode_id in sorted(host.enabled_modes):
            if mode_id in visualizers._modes_without_renderer:
                continue
            visualizers._select_mode_page(mode_id)
            _pump(app, 6)
            if on_mode_body is not None:
                on_mode_body(dialog)
    _pump(app, 6)


def _row_label(control):
    """The label that begins the row ``control`` sits in, or None (a control in a grid, or a row with no label)."""
    def chain(layout):
        for index in range(layout.count()):
            item = layout.itemAt(index)
            if item.widget() is control:
                return [layout]
            found = chain(item.layout()) if item.layout() is not None else None
            if found is not None:
                return [layout, *found]
        return None

    parent = control.parentWidget()
    for layout in (chain(parent.layout()) or []) if parent is not None and parent.layout() is not None else []:
        first = layout.itemAt(0).widget()
        if isinstance(layout, QHBoxLayout) and isinstance(first, QLabel):
            return first
    return None


def _alignment_offenders(dialog) -> list[str]:
    combos = [c for c in dialog.findChildren(QComboBox) if isinstance(c, (StyledComboBox, StyledFontComboBox))]
    spins = dialog.findChildren(QAbstractSpinBox)
    assert combos and spins
    offenders = []
    for combo in combos:
        if isinstance(combo, StyledFontComboBox):
            longest = _advance(combo, combo.currentText())           # a font box fits the family it shows
        else:
            longest = max((_advance(combo, combo.itemText(i)) for i in range(combo.count())), default=0)
        combo.ensurePolished()
        bounded = isinstance(combo, StyledComboBox) and combo.has_bounded_width()
        if bounded:                      # user-fed box: a fixed character count by policy, never pinned, never longest-item
            broken = combo.sizeHint().width() <= _advance(combo, "X")
        elif isinstance(combo, StyledFontComboBox):
            broken = combo.sizeHint().width() <= longest
        else:
            broken = combo.sizeHint().width() <= longest or combo.sizeHint().width() != _qts_width(combo)
        if (broken or combo.minimumWidth() != 0 or combo.maximumWidth() != QWIDGETSIZE_MAX
                or combo.sizePolicy().horizontalPolicy() != QSizePolicy.Policy.Fixed
                or not _row_keeps_left(combo)):
            offenders.append(f"{combo.objectName() or type(combo).__name__} (page {_page_of(combo)}, "
                             f"min {combo.minimumWidth()}, max {combo.maximumWidth()}, hint {combo.sizeHint().width()}, "
                             f"longest {longest})")
    for spin in spins:
        spin.ensurePolished()
        if spin.alignment() & Qt.AlignmentFlag.AlignHCenter:
            offenders.append(f"{type(spin).__name__} centred (page {_page_of(spin)})")
    # A colour row's label is the form row label every other row has: another style is another size and start.
    labels = [label for label in map(_row_label, dialog.findChildren(ColorSwatchButton)) if label is not None]
    assert labels
    for label in labels:
        if label.styleSheet() not in (shared_styles.FORM_ROW_LABEL_STYLE, shared_styles.FORM_ROW_LABEL_STYLE_DISABLED):
            offenders.append(f"colour row {label.text()!r} has its own label style (page {_page_of(label)})")
    # A form row's label stands on one line in the shared column: a wrapped one makes its row taller than the others.
    column = [label for label in dialog.findChildren(QLabel)
              if label.minimumWidth() == label.maximumWidth() == shared_styles.LABEL_WIDTH]
    assert column
    for label in column:
        label.ensurePolished()
        label.setWordWrap(False)
        needed = label.sizeHint().width()
        if needed > shared_styles.LABEL_WIDTH:
            offenders.append(f"label {label.text()!r} takes {needed} px (page {_page_of(label)})")
    return offenders


def test_every_control_of_the_real_settings_dialog_follows_the_shared_rule(tmp_path):
    """Whole-dialog guard: a tab that pins a combo's width, centres a spin box or gives a colour row a label of its own
    again fails here. Every lazily built page is built first (Steam, System Stats and the other Widgets sections, every transition's page)."""
    from PySide6.QtWidgets import QApplication
    from core.animation import AnimationManager
    from core.settings.settings_manager import SettingsManager
    from ui.settings_dialog import SettingsDialog

    app = QApplication.instance() or QApplication([])
    manager = SettingsManager(application="control_alignment", storage_base_dir=tmp_path)
    dialog = SettingsDialog(manager, AnimationManager())
    try:
        offenders = []
        _build_every_page(dialog, app, on_mode_body=lambda d: offenders.extend(
            item for item in _alignment_offenders(d) if item not in offenders))
        offenders.extend(item for item in _alignment_offenders(dialog) if item not in offenders)
        assert not offenders, offenders
    finally:
        dialog.close()
        QCoreApplication.processEvents()
        dialog.deleteLater()
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        QCoreApplication.processEvents()
        assert manager.flush(timeout=5.0)


def test_the_whole_dialog_guard_reaches_a_lazily_built_page(tmp_path):
    """Negative control: a combo that exists only after the lazy pages are built is seen by the guard. A minimum
    width pinned on one of them is reported, and the unpinned dialog reports nothing for it."""
    from PySide6.QtWidgets import QApplication
    from core.animation import AnimationManager
    from core.settings.settings_manager import SettingsManager
    from ui.settings_dialog import SettingsDialog

    app = QApplication.instance() or QApplication([])
    manager = SettingsManager(application="control_alignment_negative", storage_base_dir=tmp_path)
    dialog = SettingsDialog(manager, AnimationManager())
    try:
        for key in dialog._tab_keys:
            dialog._switch_tab(dialog._tab_index_for_key(key), animate=False)
            _pump(app, 6)
        before = {id(c) for c in dialog.findChildren(QComboBox)}
        _build_every_page(dialog, app)
        lazy = [c for c in dialog.findChildren(QComboBox)
                if id(c) not in before and isinstance(c, (StyledComboBox, StyledFontComboBox))]
        assert lazy, "no combo came from a lazily built page: the guard still cannot reach one"
        target = lazy[0]
        baseline = _alignment_offenders(dialog)
        target.setMinimumWidth(target.sizeHint().width() + 40)
        reported = _alignment_offenders(dialog)
        assert len(reported) == len(baseline) + 1, (baseline, reported)
    finally:
        dialog.close()
        QCoreApplication.processEvents()
        dialog.deleteLater()
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        QCoreApplication.processEvents()
        assert manager.flush(timeout=5.0)
