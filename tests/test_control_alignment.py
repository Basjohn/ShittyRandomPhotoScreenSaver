"""Settings combo boxes and spin boxes: one shared rule, no per-tab widths.

Structure only. A combo is as wide as its longest item plus the style's padding, read from the model at run time
(items that arrive after construction included), or as its column where that is a little wider, never stretched by its
row, never pinned by a tab; a spin box's
value starts at the left like every other control's text; a colour row is labelled like every other row. No test here names a pixel width, a label, a preset or a
default value.
"""
from __future__ import annotations

import pytest
from PySide6.QtCore import QCoreApplication, QEvent, QPoint, Qt
from PySide6.QtGui import QFont, QIcon, QPixmap
from PySide6.QtWidgets import (
    QAbstractSpinBox, QCheckBox, QComboBox, QDoubleSpinBox, QGridLayout, QHBoxLayout, QLabel, QLineEdit, QSizePolicy,
    QSpinBox, QStyleOptionComboBox, QVBoxLayout, QWidget,
)

from tests._invisible_windows import keep_off_screen
from ui.styled_popup import ColorSwatchButton
from ui.tabs import shared_styles
from ui.widgets.continuous_border import BucketToggle
from ui.widgets.control_shadow import apply_shadows_to_inputs
from ui.widgets.styled_combo_box import StyledComboBox
from ui.widgets.styled_font_combo_box import StyledFontComboBox

QWIDGETSIZE_MAX = 16777215
VARIANTS = ("regular", "compact")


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
    host, layout, combo = _row_host(qt_app, lambda p: StyledFontComboBox(p, size_variant="regular"), stretch_item=True)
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
    sections (as the search box has them built), each transition's page (``_ensure_transition_page``, which builds
    only an activated transition, so each is activated first, as the operator would) and each Visualizer mode's body
    (``_select_mode_page``, the pill's own route). A mode body can be retired when another is selected, so
    ``on_mode_body(dialog)`` is called while each one is built."""
    for key in dialog._tab_keys:
        dialog._switch_tab(dialog._tab_index_for_key(key))
        _pump(app, 6)
    widgets = dialog._get_tab_instance("widgets")
    if widgets is not None:
        for page in widgets.unbuilt_pages():
            widgets.build_page(page)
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
            broken = combo.sizeHint().width() <= longest and not combo.toolTip()       # shortened: the tooltip has it whole
        else:
            broken = combo.own_width() <= longest or combo.own_width() != _qts_width(combo)
        broken = broken or combo.sizeHint().width() < combo.own_width()    # its column can only widen it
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
    # What stands in the first half of a pair fits there: a wider one pushes its partner out of the page's column.
    halves = [half for half in dialog.findChildren(QVBoxLayout) if half.property("settingsPairHalf")]
    assert halves
    for half in halves:
        pair = half.parent()
        most = shared_styles.PAIR_FIRST_WIDTH + shared_styles.PAIR_SPACING
        if pair.itemAtPosition(0, 0).layout() is not half:
            continue
        page = _page_of(half.parentWidget())
        if half.minimumSize().width() > most:
            offenders.append(f"first half of a pair takes {half.minimumSize().width()} px (page {page})")
        # ... with its shadow, which the edge of the half would cut.
        for index in range(half.count()):
            row = half.itemAt(index).widget()
            for field in row.findChildren(QWidget) if row is not None else ():
                if (isinstance(field, (QComboBox, QAbstractSpinBox))
                        or type(field) is QLineEdit and not isinstance(field.parent(), QAbstractSpinBox)):
                    if max(field.sizeHint().width(), field.minimumWidth()) > shared_styles.PAIR_FIELD_WIDTH and not (
                            field.maximumWidth() <= shared_styles.PAIR_FIELD_WIDTH):
                        offenders.append(f"{type(field).__name__} in a first half is {field.sizeHint().width()} px wide "
                                         f"(page {page})")
    # A text field that fills its row keeps free what its shadow takes: the row's edge would cut it.
    for field in dialog.findChildren(QLineEdit):
        label = None if isinstance(field.parent(), (QAbstractSpinBox, QComboBox)) else _row_label(field)
        if label is None or field.maximumWidth() < QWIDGETSIZE_MAX:
            continue
        row = field.parentWidget()
        row.resize(700, row.sizeHint().height())
        row.layout().activate()
        if row.width() - field.geometry().right() - 1 < shared_styles.FIELD_SHADOW_ROOM:
            offenders.append(f"text field after {label.text()!r} cuts its shadow (page {_page_of(field)})")
    # The headers of one level keep their distance, however deep the level lies.
    for level in dialog.findChildren(QVBoxLayout):
        rows = [level.itemAt(index).layout() for index in range(level.count())]
        headers = [row.itemAt(0).widget().text() for row in rows
                   if row is not None and row.count() and isinstance(row.itemAt(0).widget(), BucketToggle)]
        if len(headers) > 1 and level.spacing() < shared_styles.BUCKET_HEADER_SPACING:
            offenders.append(f"bucket headers {headers} stand {level.spacing()} px apart")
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


def _read(layout):
    """The controls of ``layout`` that Tab stops at, as they are read: line by line, each line from the left."""
    from ui.widgets.bucket_tree import BucketTreeBody

    items = [layout.itemAt(index) for index in range(layout.count())]
    if isinstance(layout, QGridLayout):
        places = [layout.getItemPosition(index)[:2] for index in range(layout.count())]
        items = [item for _place, item in sorted(zip(places, items), key=lambda pair: pair[0])]
    for item in items:
        widget, inner = item.widget(), item.layout()
        if inner is None and widget is not None and not isinstance(widget, BucketTreeBody):
            if widget.focusPolicy() & Qt.FocusPolicy.TabFocus:
                yield widget
                continue
            inner = widget.layout()
        if inner is not None:
            yield from _read(inner)


def _tab_offenders(dialog) -> list[str]:
    """Where Tab does not follow the reading order on a page with pairs: a control built before the one it stands
    behind (Qt's order is the order of building; the place comes from the layout)."""
    stops, widget = {}, dialog.nextInFocusChain()
    while widget is not dialog:
        stops[widget] = len(stops)
        widget = widget.nextInFocusChain()
    hosts = {half.parentWidget() for half in dialog.findChildren(QVBoxLayout) if half.property("settingsPairHalf")}
    assert hosts
    offenders = []
    for host in hosts:
        controls = list(_read(host.layout()))
        for one, other in zip(controls, controls[1:]):
            if stops[one] > stops[other]:
                offenders.append(f"Tab reaches {_said(other)} before {_said(one)} (page {_page_of(host)})")
    return offenders


def _said(control) -> str:
    label = _row_label(control)
    return repr(label.text() if label is not None else getattr(control, "text", lambda: type(control).__name__)())


def test_every_control_of_the_real_settings_dialog_follows_the_shared_rule(tmp_path):
    """Whole-dialog guard: a tab that pins a combo's width, centres a spin box or gives a colour row a label of its own
    again fails here. Every lazily built page is built first (Steam, System Stats and the other Widgets sections, every transition's page)."""
    from PySide6.QtWidgets import QApplication
    from core.settings.settings_manager import SettingsManager
    from ui.settings_dialog import SettingsDialog

    app = QApplication.instance() or QApplication([])
    manager = SettingsManager(application="control_alignment", storage_base_dir=tmp_path)
    dialog = SettingsDialog(manager)
    try:
        offenders = []
        _build_every_page(dialog, app, on_mode_body=lambda d: offenders.extend(
            item for item in (*_alignment_offenders(d), *_tab_offenders(d)) if item not in offenders))
        offenders.extend(item for item in (*_alignment_offenders(dialog), *_tab_offenders(dialog))
                         if item not in offenders)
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
    from core.settings.settings_manager import SettingsManager
    from ui.settings_dialog import SettingsDialog

    app = QApplication.instance() or QApplication([])
    manager = SettingsManager(application="control_alignment_negative", storage_base_dir=tmp_path)
    dialog = SettingsDialog(manager)
    try:
        for key in dialog._tab_keys:
            dialog._switch_tab(dialog._tab_index_for_key(key))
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


def _top(widget, host) -> int:
    return widget.mapTo(host, QPoint(0, 0)).y()


def _left(widget, host) -> int:
    return widget.mapTo(host, QPoint(0, 0)).x()


def _pairs_host(qt_app, width=1100):
    host = QWidget()
    shared_styles.bind_shared_styles(host, "SPINBOX_STYLE", "COMBOBOX_STYLE", "CIRCLE_CHECKBOX_STYLE")
    rows = QVBoxLayout(host)
    host.resize(width, 420)
    keep_off_screen(host)
    return host, rows


def _row(half, text, control):
    row, label = shared_styles.add_aligned_row(half, text)
    row.addWidget(control)
    row.addStretch()
    return label


def test_the_second_halves_of_pairs_start_at_one_place_whatever_stands_before_them(qt_app):
    """Boxes of any kind, a bare check box and a hidden partner in the first half: the second never moves, and in a
    wider window the two do not drift apart."""
    host, rows = _pairs_host(qt_app)
    seconds, firsts = [], []
    for control in (QSpinBox(), StyledComboBox(size_variant="regular"), QCheckBox("On")):
        control.setProperty("circleIndicator", isinstance(control, QCheckBox))
        first, second = shared_styles.add_pair_row(rows)
        if isinstance(control, QCheckBox):
            first.addWidget(control)
            firsts.append(control)
        else:
            firsts.append(_row(first, "One:", control))
        seconds.append(_row(second, "Other:", QSpinBox()))
    checks = shared_styles.add_check_columns(rows, 2)
    boxes = [QCheckBox(name) for name in "abc"]
    for box in boxes:
        box.setProperty("circleIndicator", True)
        checks.addWidget(box)
    host.show()
    try:
        _pump(qt_app)
        starts = {_left(widget, host) for widget in (*seconds, boxes[1])}
        assert len(starts) == 1 and len({_left(widget, host) for widget in (*firsts, boxes[0], boxes[2])}) == 1
        firsts[0].parentWidget().hide()
        _pump(qt_app)
        assert {_left(widget, host) for widget in seconds} == starts
        host.resize(1700, 420)
        _pump(qt_app)
        assert {_left(widget, host) for widget in (*seconds, boxes[1])} == starts
    finally:
        _close(host)


def test_what_follows_a_colour_stands_close_behind_it_and_lines_up_from_row_to_row(qt_app):
    """A swatch in a column cut for drop-downs lay alone in empty space (operator, 2 Jan 2027)."""
    host = keep_off_screen(QWidget())
    rows = QVBoxLayout(host)
    followers = []
    for first, second in (("Track Colour:", "Width:"), ("A Longer Colour:", "Width:")):
        line, _label = shared_styles.add_aligned_row(rows, first)
        swatch, field = ColorSwatchButton(), QSpinBox()
        line.addWidget(swatch)
        shared_styles.add_beside_swatch(line, second, field)
        line.addStretch()
        followers.append((swatch, field))
    host.resize(1100, 200)
    host.show()
    _pump(qt_app)
    try:
        for swatch, field in followers:
            words = next(label for label in host.findChildren(QLabel)
                         if label.text() == "Width:" and abs(_top(label, host) - _top(field, host)) < field.height())
            assert 0 < _left(words, host) - _left(swatch, host) - swatch.width() < swatch.width()
            assert 0 < _left(field, host) - _left(words, host) - words.width() < swatch.width()
        assert len({_left(field, host) for _swatch, field in followers}) == 1
    finally:
        _close(host)


def test_a_pair_with_both_halves_hidden_takes_no_height(qt_app):
    host, rows = _pairs_host(qt_app)
    first, second = shared_styles.add_pair_row(rows)
    labels = [_row(first, "One:", QSpinBox()), _row(second, "Other:", QSpinBox())]
    host.show()
    try:
        _pump(qt_app)
        assert rows.itemAt(0).sizeHint().height() > 0
        for label in labels:
            label.parentWidget().hide()
        _pump(qt_app)
        assert rows.itemAt(0).sizeHint().height() == 0
    finally:
        _close(host)


def test_a_rows_note_never_widens_the_page_and_takes_no_room_while_hidden(qt_app):
    """"Conflicts with ..." grows with the number of widgets on one corner: beside its box it pushed the page wider than
    its window."""
    host, rows = _pairs_host(qt_app, width=600)
    _row(rows, "Position:", StyledComboBox())
    note = QLabel()
    shared_styles.add_row_note(rows, note)
    rows.addStretch()
    host.show()
    try:
        _pump(qt_app)
        bare = host.minimumSizeHint()
        note.setText("Conflicts with " + ", ".join(["Another Widget"] * 20))
        _pump(qt_app)
        assert host.minimumSizeHint() == bare                   # hidden: neither wider nor higher
        note.show()
        _pump(qt_app)
        assert host.minimumSizeHint().width() == bare.width()
        assert note.height() > 2 * note.fontMetrics().height()  # it wrapped instead
        assert _left(note, host) + note.width() <= host.width()
    finally:
        _close(host)


def test_a_note_stands_near_its_own_row_and_the_next_row_keeps_its_place_without_it(qt_app):
    host, rows = _pairs_host(qt_app)
    first, second = shared_styles.add_pair_row(rows)
    position, display, width = StyledComboBox(), StyledComboBox(), QSpinBox()
    _row(first, "Position:", position)
    _row(second, "Display:", display)
    note = QLabel("Conflicts with Media!")
    shared_styles.mark_label_annotation(note)
    shared_styles.add_row_note(rows, note)
    _row(rows, "Width:", width)
    plain_first, plain_second = shared_styles.add_pair_row(rows)
    reference = StyledComboBox()
    _row(plain_first, "Position:", reference)
    _row(rows, "Width:", after := QSpinBox())
    rows.addStretch()
    host.show()
    try:
        def top(widget):
            return widget.mapTo(host, QPoint(0, 0)).y()

        def bottom(widget):
            return top(widget) + widget.height()
        _pump(qt_app)
        assert top(width) - bottom(position) == top(after) - bottom(reference)     # hidden: like any two rows
        note.show()
        _pump(qt_app)
        above, below = top(note) - bottom(position), top(width) - bottom(note)
        assert 0 < above < below / 2                            # it belongs to the row above it
        # The row keeps the space its controls cast their shadows in.
        assert position.parentWidget().height() - position.geometry().bottom() - 1 >= shared_styles.ROW_MARGIN
    finally:
        _close(host)


def _columns_host(qt_app, rows_of, paired=()):
    host, rows = _pairs_host(qt_app)
    for half, (text, control) in zip(shared_styles.add_pair_row(rows) if paired else (), paired):
        _row(half, text, control)
    for text, control in rows_of:
        _row(rows, text, control)
    rows.addStretch()
    host.show()
    apply_shadows_to_inputs(host)
    _pump(qt_app)
    return host


def _filled(*entries):
    combo = StyledComboBox()
    combo.addItems(entries)
    return combo


def test_fields_of_one_column_are_equally_high_and_end_at_one_edge(qt_app):
    spin, near, short = QSpinBox(), _filled("Bottom Center"), _filled("1", "2")
    spin.setRange(0, 1200)
    spin.setSuffix(" px")
    field, family = QLineEdit(), StyledFontComboBox()
    shared_styles.end_with_column(field)
    family.keep_within(shared_styles.PAIR_FIELD_WIDTH)
    host = _columns_host(qt_app, (("A:", spin), ("B:", near), ("C:", field), ("D:", family), ("E:", short)))
    try:
        assert near.own_width() < spin.width()                  # it is widened, not wide by itself
        assert {near.width(), field.width(), family.width()} == {spin.width()}
        assert short.width() == short.own_width() < 0.7 * spin.width()     # short on purpose stays short
        assert len({box.height() for box in (spin, near, field, family, short)}) == 1
    finally:
        _close(host)


def test_a_page_built_later_has_each_of_its_columns_worked_out_once(qt_app, monkeypatch):
    """Every widget of a page that is built into a styled window gets a style pass of its own; its columns are not worked
    out again in each (Steam and Feeds opened 150 to 240 ms later that way)."""
    from ui import settings_control_columns

    host, rows = _pairs_host(qt_app)
    host.show()
    apply_shadows_to_inputs(host)
    _pump(qt_app)
    looked_at = []
    box_column = settings_control_columns.box_column
    monkeypatch.setattr(settings_control_columns, "box_column", lambda box, page: looked_at.append(box) or box_column(box, page))
    page = QWidget()
    form = QVBoxLayout(page)
    boxes = [_filled("Bottom Center"), *(QSpinBox() for _ in range(9))]
    for box in boxes:
        _row(form, "A:", box)
    rows.addWidget(page)
    _pump(qt_app)
    try:
        assert len({box.width() for box in boxes}) == 1             # it is one column, and it was equalised
        assert 1 <= len(looked_at) < len(boxes) / 2
    finally:
        _close(host)


def test_what_is_too_wide_for_the_pairs_of_a_column_widens_nothing_else(qt_app):
    spin, zones, near, number = QSpinBox(), _filled("America / Argentina / Buenos"), _filled("Bottom Center"), QSpinBox()
    number.setRange(0, 2_147_483_647)
    host = _columns_host(qt_app, (("A:", zones), ("B:", number)), paired=(("C:", spin), ("D:", near)))
    try:
        assert zones.own_width() > shared_styles.PAIR_FIELD_WIDTH < number.sizeHint().width()
        assert zones.width() >= zones.own_width() and number.width() >= number.sizeHint().width()
        assert spin.width() == near.width() <= shared_styles.PAIR_FIELD_WIDTH
    finally:
        _close(host)


def test_a_font_is_a_pair_and_a_long_family_is_shortened_with_its_name_in_the_tooltip(qt_app):
    host, rows = _pairs_host(qt_app)
    family, size, below = StyledFontComboBox(), QSpinBox(), QSpinBox()
    shared_styles.add_font_row(rows, family, size)
    _first, second = shared_styles.add_pair_row(rows)
    _row(second, "Other:", below)
    rows.addStretch()
    host.show()
    apply_shadows_to_inputs(host)
    try:
        by_length = sorted(range(family.count()), key=lambda i: _advance(family, family.itemText(i)))
        family.setCurrentIndex(by_length[0])
        _pump(qt_app)
        assert _left(size, host) == _left(below, host)          # the size stands in the page's second column
        assert (family.accessibleName(), size.accessibleName()) == ("Font", "Font Size")
        assert family.nextInFocusChain() is not None and not family.toolTip()
        family.setCurrentIndex(by_length[-1])
        _pump(qt_app)
        name = family.currentText()
        assert _advance(family, name) > shared_styles.PAIR_FIELD_WIDTH, "no installed family is long enough to test with"
        assert family.width() == shared_styles.PAIR_FIELD_WIDTH and family.toolTip() == name
        assert _left(size, host) == _left(below, host)          # and no family moves it
        option = QStyleOptionComboBox()
        family.initStyleOption(option)
        shown = option.currentText
        assert shown != name and name.startswith(shown[:-1]) and _advance(family, shown) < family.width()
        family.setToolTip("What the page says.")                # the page's own words stay, with a long name and a short
        assert family.toolTip().splitlines() == [name, "What the page says."]
        family.setCurrentIndex(by_length[0])
        _pump(qt_app)
        assert family.toolTip() == "What the page says."
    finally:
        _close(host)


def test_check_box_words_are_set_like_the_labels_beside_them(qt_app):
    """One typeface on a page: the base sheet once gave check boxes Windows' own."""
    from ui.settings_theme_runtime import get_active_settings_theme
    from ui.settings_theme import _build_settings_root_stylesheet

    host, rows = _pairs_host(qt_app)
    label = _row(rows, "Font:", QSpinBox())
    check = QCheckBox("Show Sender Name")
    check.setProperty("circleIndicator", True)
    rows.addWidget(check)
    outer = QWidget()
    outer.setStyleSheet(_build_settings_root_stylesheet(get_active_settings_theme()))
    QVBoxLayout(outer).addWidget(host)
    keep_off_screen(outer)
    outer.show()
    try:
        _pump(qt_app)
        words, beside = check.font(), label.font()
        assert words.families()[:1] == beside.families()[:1]
        assert (words.pixelSize(), words.weight()) == (beside.pixelSize(), beside.weight())
        assert _left(check, host) == _left(label, host)
    finally:
        _close(outer)


def test_a_button_at_the_right_edge_keeps_its_whole_shadow(qt_app) -> None:
    """Move To Custom ended exactly where its row does, and its shadow with it, cut off straight."""
    from dataclasses import replace

    from PySide6.QtCore import QPointF
    from PySide6.QtWidgets import QVBoxLayout, QWidget

    from ui.tabs.media.preset_slider import VisualizerPresetSlider
    from ui.widgets import control_shadow

    before = control_shadow.PILL_BUTTON_SHADOW
    control_shadow.PILL_BUTTON_SHADOW = replace(before, offset=QPointF(5.0, 6.0))
    page = QWidget()
    slider = VisualizerPresetSlider("bubble", page)
    QVBoxLayout(page).addWidget(slider)
    try:
        page.resize(900, 120)
        page.ensurePolished()
        control_shadow.apply_shadows_to_existing(page)
        page.layout().activate()
        slider.layout().activate()
        button = slider._custom_action_btn
        assert button.graphicsEffect() is not None
        assert slider.width() - button.geometry().right() - 1 >= 5
    finally:
        control_shadow.PILL_BUTTON_SHADOW = before
        page.deleteLater()


def test_the_label_of_the_monitors_stands_beside_all(qt_app, settings_manager) -> None:
    from PySide6.QtCore import QPoint
    from PySide6.QtWidgets import QLabel

    from ui.tabs.display_tab import DisplayTab

    tab = DisplayTab(settings_manager)
    try:
        tab.resize(900, 700)
        tab.grab()                                           # laid out as it is drawn
        label = next(label for label in tab.findChildren(QLabel) if label.text() == "Show Screensaver On:")
        middles = [widget.mapTo(tab, QPoint(0, widget.height() // 2)).y() for widget in (label, tab.show_all_check)]
        assert abs(middles[0] - middles[1]) <= 1
    finally:
        tab.deleteLater()
