"""Settings' search box: it finds a setting by its words, goes to it and marks it (``Docs/Architecture/Settings_Architecture.md``,
"Find a setting"). What it knows is ``ui/settings_search_index.py``'s; this is the field, its list and the way there.
Of all that a magnifier in the title bar is seen (operator, 29 Dec); the field opens under it, and goes when it is left.

It never changes a setting, and it passes the gates every other way through Settings passes: an unapplied Arrange draft and
the leaving of a widget's page can both keep the user where they are. Nothing runs before the first letter. After that the
pages nobody has opened yet are built and read, one at a time, whenever the keys rest; the last of them ends it, and so does
leaving the box. What was typed is written nowhere.
"""
from __future__ import annotations

from collections.abc import Iterator

from PySide6.QtCore import (
    QAbstractListModel, QCoreApplication, QEvent, QModelIndex, QPoint, QRect, QRectF, QSize, Qt, QVariantAnimation,
)
from PySide6.QtGui import QColor, QFont, QFontMetrics, QKeySequence, QPainter, QShortcut
from PySide6.QtWidgets import (
    QAbstractButton, QApplication, QBoxLayout, QCheckBox, QGridLayout, QLayout, QScrollArea, QStyle, QStyledItemDelegate,
    QStyleOptionViewItem, QWidget,
)
from shiboken6 import isValid

from core.settings.surface_borders import settings_corner_radius
from core.settings.window_motion import read_window_motion
from ui.layout_reading import LayoutReading, Member
from ui.settings_reading_order import fold_header
from ui.settings_search_index import Entry, SettingsIndex, Target
from ui.settings_theme_runtime import get_active_settings_theme
from ui.tabs.shared_styles import field_radius_px
from ui.theme_typography import font_at_weight
from ui.widgets.bucket_tree import BucketTreeBody
from ui.widgets.continuous_border import rounded_border_path, theme_color
from ui.widgets.theme_filter import FilterField, ThemedCompleterPopup
from ui.widgets.window_button import WindowButton

PLACEHOLDER = "Find a Setting"
_HEIGHT, _WIDTH = 34, 420
_LINES = 10                 # in sight at once
_MOST = 100                 # in the list
_READ_AFTER_MS, _BUILD_AFTER_MS = 30, 300       # a letter; over 20 ms, as every wait of Settings (``_idle_step_delay_ms``)
_COMES_MS, _STANDS_MS, _GOES_MS = 250, 2000, 450


class _Hits(QAbstractListModel):
    """The lines of the list: each setting's label, and under it where it is and what it waits for."""

    WHERE = Qt.ItemDataRole.UserRole + 1

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.entries: list[Entry] = []
        self._where: list[str | None] = []
        self._note = ""
        self._index: SettingsIndex | None = None
        self._now = None

    def show(self, index: SettingsIndex, entries: list[Entry], note: str) -> None:
        self.beginResetModel()
        self.entries, self._where, self._note = entries, [None] * len(entries), note
        self._index, self._now = index, index.standing() if entries else None
        self.endResetModel()

    def rowCount(self, parent=QModelIndex()) -> int:  # noqa: B008, N802
        return 0 if parent.isValid() else len(self.entries) + bool(self._note)

    def flags(self, index) -> Qt.ItemFlag:
        return super().flags(index) if index.row() < len(self.entries) else Qt.ItemFlag.NoItemFlags

    def data(self, index, role=Qt.ItemDataRole.DisplayRole):
        row = index.row()
        if row >= len(self.entries):
            return self._note if role in (Qt.ItemDataRole.DisplayRole, Qt.ItemDataRole.AccessibleTextRole) else None
        if role == Qt.ItemDataRole.DisplayRole:
            return self.entries[row].label
        if role == self.WHERE:
            return self.where(row)
        return f"{self.entries[row].label}. {self.where(row)}" if role == Qt.ItemDataRole.AccessibleTextRole else None

    def where(self, row: int) -> str:
        if (said := self._where[row]) is None:                  # asked for the lines in sight alone
            entry = self.entries[row]
            governor = self._index.governor(entry, self._now)
            waits = governor.words if governor is not None else entry.edited_in
            said = self._where[row] = ", ".join(entry.place) + (f"  ·  {waits}" if waits else "")
        return said


class _Line(QStyledItemDelegate):
    """One line: the label, and small under it where it is."""

    SIDE, ABOVE, BETWEEN = 10, 5, 1

    @staticmethod
    def fonts(font: QFont) -> tuple[QFont, QFont]:
        small = font_at_weight(font, QFont.Weight.Medium)
        small.setPointSizeF(font.pointSizeF() * 0.84)
        return font, small

    def sizeHint(self, option, index) -> QSize:  # noqa: N802
        styled = QStyleOptionViewItem(option)
        self.initStyleOption(styled, index)
        font, small = (QFontMetrics(one) for one in self.fonts(styled.font))
        width = max(font.horizontalAdvance(styled.text), small.horizontalAdvance(index.data(_Hits.WHERE) or ""))
        return QSize(width + 2 * self.SIDE, font.height() + small.height() + self.BETWEEN + 2 * self.ABOVE)

    def paint(self, painter, option, index) -> None:
        styled = QStyleOptionViewItem(option)
        self.initStyleOption(styled, index)
        words, styled.text = styled.text, ""
        style = styled.widget.style() if styled.widget is not None else QApplication.style()
        style.drawControl(QStyle.ControlElement.CE_ItemViewItem, styled, painter, styled.widget)
        chosen = bool(styled.state & QStyle.StateFlag.State_Selected)
        ink = theme_color("combo.popup.selection_text" if chosen else "combo.popup.text")
        inside = styled.rect.adjusted(self.SIDE, self.ABOVE, -self.SIDE, -self.ABOVE)
        font, small = self.fonts(styled.font)
        where = index.data(_Hits.WHERE)
        painter.save()
        for text, one, alpha, side in ((words, font, 1.0, Qt.AlignmentFlag.AlignTop),
                                       (where, small, 0.72, Qt.AlignmentFlag.AlignBottom)):
            if text is None:
                continue
            color = QColor(ink)
            color.setAlphaF(ink.alphaF() * (alpha if where is not None else 0.72))
            painter.setPen(color)
            painter.setFont(one)
            shown = QFontMetrics(one).elidedText(text, Qt.TextElideMode.ElideRight, inside.width())
            painter.drawText(inside, side if where is not None else Qt.AlignmentFlag.AlignVCenter, shown)
        painter.restore()


class _Mark(QWidget):
    """The accent around a setting's row. It comes softly, stands and goes softly, once; without motion it only stands."""

    WIDTH, ROOM = 2.5, 8

    def __init__(self, page: QWidget, control: QWidget) -> None:
        super().__init__()
        self.setProperty("settingsShadowInternal", True)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground, True)
        self.setParent(page)
        self._control = control
        self._strength = 1.0
        page.installEventFilter(self)
        self.follow()
        self.show()
        self.raise_()

    def come_and_go(self) -> None:
        whole = _COMES_MS + _STANDS_MS + _GOES_MS
        self._strength = 0.0
        animation = QVariantAnimation(self)
        animation.setDuration(whole)
        for at, value in ((0, 0.0), (_COMES_MS, 1.0), (_COMES_MS + _STANDS_MS, 1.0), (whole, 0.0)):
            animation.setKeyValueAt(at / whole, value)
        animation.valueChanged.connect(self._shine)
        animation.finished.connect(self.deleteLater)
        animation.start()

    def _shine(self, strength: float) -> None:
        self._strength = float(strength)
        self.update()

    def follow(self) -> None:
        """Stand around the row where it is now."""
        room = row_rect(self._control, self.parentWidget()).adjusted(-self.ROOM, -self.ROOM, self.ROOM, self.ROOM)
        self.setGeometry(room.intersected(self.parentWidget().rect()))

    def eventFilter(self, watched, event) -> bool:  # noqa: N802
        if event.type() == QEvent.Type.Resize and isValid(self._control):
            self.follow()
        return False

    def paintEvent(self, _event) -> None:  # noqa: N802
        color = QColor(*get_active_settings_theme().color("control.list.selected_accent").as_tuple())
        color.setAlphaF(self._strength)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        pen = painter.pen()
        pen.setColor(color)
        pen.setWidthF(self.WIDTH)
        painter.setPen(pen)
        painter.drawPath(rounded_border_path(QRectF(self.rect()), self.WIDTH, settings_corner_radius(10.0)))
        painter.end()


def _widgets_in(member: Member | None, page: LayoutReading) -> Iterator[QWidget]:
    if isinstance(member, QWidget):
        yield member
    elif isinstance(member, QLayout):
        for one in page.members(member):
            yield from _widgets_in(one, page)


def row_rect(control: QWidget, page: QWidget) -> QRect:
    """What stands on one line with ``control``, its label included, as it lies on ``page``. A button says itself what it is
    for; a tick is no wider than its words."""
    if isinstance(control, QAbstractButton) and control.text():
        wide = min(control.width(), control.sizeHint().width()) if isinstance(control, QCheckBox) else control.width()
        return QRect(control.mapTo(page, QPoint(0, 0)), QSize(wide, control.height()))
    reading, held, row = LayoutReading(), control, [control]
    while (parent := held.parentWidget()) is not None and parent is not page.parentWidget():
        top = parent.layout()
        lines = [line for layout, line in (reading.path(top, held) if top is not None else ())
                 if isinstance(layout, QGridLayout) or not isinstance(layout, QBoxLayout)
                 or layout.direction() == QBoxLayout.Direction.TopToBottom]
        if lines:
            line = lines[-1]
            row = [control] if line is control else list(_widgets_in(
                line.layout() if isinstance(line, QWidget) and line.layout() is not None else line, reading))
            break
        held = parent
    whole = QRect()
    for one in row:
        if one.isVisible():
            whole = whole.united(QRect(one.mapTo(page, QPoint(0, 0)), one.size()))
    return whole


class SettingsSearch(FilterField):
    """The box that the magnifier in the title bar opens, and Ctrl+F."""

    field_kind = "search"                       # the corners of the buttons, not of the round fields

    def __init__(self, dialog) -> None:
        super().__init__(dialog)
        self.hide()
        self._dialog = dialog
        self._index: SettingsIndex | None = None
        self._letters = 0                       # what waits for the keys to rest waits for the last key's rest
        self._tried: set[tuple[str, object]] = set()    # the pages that were asked for: none is asked for twice
        self._entering = False
        self._mark: _Mark | None = None
        self._from: QWidget | None = None       # what had the keyboard before the box
        self.setPlaceholderText(PLACEHOLDER)
        self.setAccessibleName(PLACEHOLDER)
        self.setToolTip("Type a word of a setting's name, then choose it with the arrows and Enter.")
        self.setFixedSize(_WIDTH, _HEIGHT)
        self.button = WindowButton("find")
        self.button.setToolTip("Find a Setting (Ctrl+F)")
        self.button.clicked.connect(lambda: self._come_here() if self.isHidden() else self._go())
        self.button.hide()                      # until the pages stand: Guided Setup may come first
        dialog.title_bar.add_button(self.button)
        self._hits = _Hits(self)
        self._list = ThemedCompleterPopup(dialog)
        self._list.setObjectName("settingsFound")
        self._list.BASE_RADIUS = field_radius_px(self)          # the box's own corners
        self._list.setAccessibleName("Settings Found")
        self._list.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self._list.setMouseTracking(True)
        self._list.setModel(self._hits)
        self._list.setItemDelegate(_Line(self._list))
        self._list.entered.connect(self._list.setCurrentIndex)
        self._list.clicked.connect(lambda index: self._choose(index.row()))
        self._list.hide()
        self.textChanged.connect(self._typed)
        dialog.installEventFilter(self)
        dialog._shell_content.installEventFilter(self)
        self._shortcut = QShortcut(QKeySequence(QKeySequence.StandardKey.Find), dialog)
        self._shortcut.activated.connect(self._come_here)

    # ------------------------------------------------------------------------------------------------------------ the box

    def _come_here(self) -> None:
        if not self._dialog._shell_content.isVisible():         # Guided Setup stands in place of the pages
            return
        if self.isHidden():
            self._from = self._dialog.focusWidget()
            self._stand()
            self.show()
            self.raise_()
        self.setFocus(Qt.FocusReason.ShortcutFocusReason)
        self.selectAll()

    def _stand(self) -> None:
        """In the page's free upper edge, its right side under the window's buttons."""
        page = self._dialog.content_stack
        corner = page.mapTo(self._dialog, QPoint(page.width() - 12, 10))
        self.move(corner.x() - self.width(), corner.y())

    def _go(self) -> None:
        """Back to the magnifier alone. What was typed is there again the next time."""
        back, self._from = self._from if self.hasFocus() else None, None
        self.hide()                             # which leaves the box: this is asked again, and has nothing to do then
        if back is not None and isValid(back) and back.isVisible():
            back.setFocus(Qt.FocusReason.OtherFocusReason)

    def keyPressEvent(self, event) -> None:  # noqa: N802
        """The arrows and Enter are the list's; Escape empties the box, then closes it, and only then closes Settings."""
        key = event.key()
        if key in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self._entering = self._entering or not event.isAutoRepeat()
        elif key == Qt.Key.Key_Escape:
            if self.text():
                self.clear()
            elif not event.isAutoRepeat():
                self._go()
        elif key in (Qt.Key.Key_Down, Qt.Key.Key_Up, Qt.Key.Key_PageDown, Qt.Key.Key_PageUp) and self._list.isVisible():
            step = {Qt.Key.Key_Down: 1, Qt.Key.Key_Up: -1, Qt.Key.Key_PageDown: _LINES}.get(key, -_LINES)
            self._stand_on(self._list.currentIndex().row() + step)
            self._letters += 1
            self._read_on()
        else:
            super().keyPressEvent(event)
            return
        event.accept()

    def keyReleaseEvent(self, event) -> None:  # noqa: N802
        """Enter chooses as it is let go: held down, it would press the button it leads to."""
        if event.key() not in (Qt.Key.Key_Return, Qt.Key.Key_Enter) or event.isAutoRepeat() or not self._entering:
            super().keyReleaseEvent(event)
            return
        self._entering = False
        event.accept()
        if self._list.isVisible():
            self._choose(self._list.currentIndex().row())
        else:
            self._typed(self.text())

    def focusInEvent(self, event) -> None:  # noqa: N802
        super().focusInEvent(event)
        if not self.text():
            return
        if event.reason() != Qt.FocusReason.ActiveWindowFocusReason:
            self._typed(self.text())
        elif self._index is not None:
            self._read_on()

    def focusOutEvent(self, event) -> None:  # noqa: N802
        super().focusOutEvent(event)
        self._list.hide()
        self._entering = False
        self._letters += 1                      # nothing is built under the hands of who works elsewhere
        if event.reason() not in (Qt.FocusReason.ActiveWindowFocusReason, Qt.FocusReason.PopupFocusReason):
            self._go()

    def eventFilter(self, watched, event) -> bool:  # noqa: N802
        kind = event.type()
        if watched is self._dialog._shell_content:
            if kind in (QEvent.Type.Show, QEvent.Type.Hide):
                self.button.setVisible(kind == QEvent.Type.Show)
                if kind == QEvent.Type.Hide:
                    self._go()
        elif kind in (QEvent.Type.MouseButtonPress, QEvent.Type.Resize):
            self._list.hide()                   # a click on nothing in particular; and the list knows its place anew
            if kind == QEvent.Type.MouseButtonPress:
                self._go()
            elif not self.isHidden():
                self._stand()
        return super().eventFilter(watched, event)

    # ----------------------------------------------------------------------------------------------------------- the list

    def _tab(self, key: str) -> QWidget | None:
        return self._dialog.__dict__.get(f"{key}_tab")          # one that is built; asking never builds it

    def _typed(self, text: str) -> None:
        self._letters += 1
        if not text.strip():
            self._tried.clear()
            self._list.hide()
            return
        self._know()
        self._show_found()
        self._read_on()

    def _know(self) -> SettingsIndex:
        if self._index is None:
            self._index = SettingsIndex(self._dialog._settings, self._tab)
        return self._index

    def _show_found(self) -> None:
        chosen = self._hits.entries[row] if 0 <= (row := self._list.currentIndex().row()) < len(self._hits.entries) else None
        entries, more = self._index.find(self.text(), _MOST)
        note = f"{more} more. Another word narrows them." if more else ""
        if not entries:
            note = "Nothing found so far. Some pages are still being read." if self._to_read() else "Nothing found."
        self._hits.show(self._index, entries, note)
        self._stand_on(entries.index(chosen) if chosen in entries[1:] else 0)
        self._place_list()

    def _stand_on(self, row: int) -> None:
        if self._hits.entries:
            self._list.setCurrentIndex(self._hits.index(max(0, min(row, len(self._hits.entries) - 1))))

    def _place_list(self) -> None:
        view, rows = self._list, self._hits.rowCount()
        view.ensurePolished()
        lines = min(_LINES, rows)
        frame = view.size() - view.viewport().size()
        height = view.sizeHintForRow(0) * lines + frame.height()
        width = max(view.sizeHintForIndex(self._hits.index(row)).width() for row in range(lines))
        width += frame.width() + (0 if view.verticalScrollBar().isVisible() else view.verticalScrollBar().sizeHint().width())
        box = self.geometry()
        top, room = box.bottom() + 5, self._dialog.rect().adjusted(16, 0, 0, -16)
        width = min(max(width, box.width()), box.right() + 1 - room.left())
        view.setGeometry(box.right() + 1 - width, top, width, min(height, room.bottom() - top))
        view.show()
        view.raise_()

    # ------------------------------------------------------------------------------------------------ the pages still to read

    def _to_read(self) -> tuple[str, object] | None:
        """The next tab to read, and the page of it to build first, if one: what stands comes before what is to be built,
        and the costliest tab last."""
        dialog = self._dialog
        offered = [key for index, key in enumerate(dialog._tab_keys) if dialog._admit_top_level_tab_index(index) == index]
        if unread := self._index.unread(offered):
            return unread[0], None
        steps = [(key, None) for key in offered if self._tab(key) is None]
        steps += [(key, page) for key in offered if hasattr(self._tab(key), "unbuilt_pages")
                  for page in self._tab(key).unbuilt_pages()]
        return next(iter(sorted((step for step in steps if step not in self._tried), key=lambda step: step[0] == "themes")), None)

    def _read_on(self) -> None:
        if (step := self._to_read()) is None:
            return
        letters, (key, page) = self._letters, step
        stands = self._tab(key) is not None and page is None

        def read() -> None:
            if letters != self._letters or not isValid(self) or self._dialog._closing:
                return                          # the typing went on: its last letter asks again
            if not stands:
                self._tried.add(step)
            self._dialog._ensure_tab_built(self._dialog._tab_index_for_key(key))
            if page is not None:
                self._tab(key).build_page(page)
            self._index.read(key)
            if self._list.isVisible():
                self._show_found()
            self._read_on()

        self._dialog._schedule_runtime_single_shot(_READ_AFTER_MS if stands else _BUILD_AFTER_MS, read)

    # ------------------------------------------------------------------------------------------------------------ the way there

    def _choose(self, row: int) -> None:
        if 0 <= row < len(self._hits.entries):
            entry = self._hits.entries[row]
            self._letters += 1                  # nothing more is read behind the page that opens
            self._list.hide()
            if self.go_to(entry):
                self._go()

    def go_to(self, entry: Entry) -> bool:
        """Open the page of ``entry`` with its folds and mark it; or what keeps it out of sight, where something does. False
        when a gate kept the user where they were."""
        governor = self._know().governor(entry)
        target = governor.target if governor is not None else entry.target
        if not self._open(target):
            return False
        tab = self._tab(target.tab)
        control = target.control(tab)
        if governor is None and (late := self._index.governor(entry)) is not None:
            control = late.target.control(tab) or control       # what only the page itself could say
        if control is not None:
            self._bring(control, tab)
        return True

    def _open(self, target: Target) -> bool:
        """Go to the page as a click would: through the same gates, and not at all where it is open already."""
        dialog, index = self._dialog, self._dialog._tab_index_for_key(target.tab)
        if index < 0 or dialog._admit_top_level_tab_index(index) != index:
            return False
        here = dialog.content_stack.currentIndex() == index
        if not here:
            dialog._switch_tab(index)
            if dialog.content_stack.currentIndex() != index:
                return False
        tab = self._tab(target.tab)
        shown = tab.get_view_state() if hasattr(tab, "get_view_state") else {}
        if all(shown.get(name) == value for name, value in target.view.items()):
            return True
        if here and not dialog._resolve_leaving_widget_page():
            return False
        tab.restore_view_state(dict(target.view))
        return True

    def _bring(self, control: QWidget, tab: QWidget) -> None:
        around, one = [], control
        while one is not None and one is not tab:
            around.append(one)
            one = one.parentWidget()
        for body in reversed(around):
            header = fold_header(body) if isinstance(body, BucketTreeBody) else None
            if header is not None and not header.isHidden() and not header.isChecked():
                header.setChecked(True)
        control = next((one for one in around if one.isVisibleTo(tab)), None)
        if control is None:
            return
        control.setFocus(Qt.FocusReason.OtherFocusReason)
        scroll = next((one for one in reversed(around) if isinstance(one, QScrollArea)), None)
        page = scroll.widget() if scroll is not None else tab
        self._to_middle(control, scroll, page)
        if self._mark is not None and isValid(self._mark):
            if self._mark._control is control:  # it stands there still
                return
            self._mark.deleteLater()
        self._mark = mark = _Mark(page, control)
        if read_window_motion(self._dialog._settings).fade:
            mark.come_and_go()
        else:
            self._dialog._schedule_runtime_single_shot(_COMES_MS + _STANDS_MS, lambda: isValid(mark) and mark.deleteLater())

        def settled() -> None:                  # what was opened just now is styled in the next turn, and moves a little
            if isValid(mark) and isValid(control):
                self._to_middle(control, scroll, page)
                mark.follow()

        self._dialog._schedule_runtime_single_shot(_READ_AFTER_MS, settled)

    @staticmethod
    def _to_middle(control: QWidget, scroll: QScrollArea | None, page: QWidget) -> None:
        for _pass in range(3):                  # a height that follows a width takes a second one
            QCoreApplication.sendPostedEvents(None, QEvent.Type.LayoutRequest)
        if scroll is not None:
            bar, row = scroll.verticalScrollBar(), row_rect(control, page)
            bar.setValue(row.center().y() - scroll.viewport().height() // 2)


__all__ = ["PLACEHOLDER", "SettingsSearch", "row_rect"]
