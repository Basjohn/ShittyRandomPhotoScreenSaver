"""Theme catalogue row decorations; palette data and favourites stay separate from activation."""
from __future__ import annotations

from collections import Counter
import math

from PySide6.QtCore import QEvent, QPoint, QPointF, QRect, QRectF, QSignalBlocker, Qt, Signal
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QApplication, QStyle, QStyledItemDelegate, QStyleOptionViewItem, QToolTip

from ui.settings_theme_runtime import get_active_settings_theme
from ui.theme_semantics import (THEME_COLOUR_FAMILIES, THEME_TONES, filter_words, theme_filter_terms,
                                theme_matches_filter)
from ui.widgets.continuous_border import OutlinedListWidget


PALETTE_ROLE = int(Qt.ItemDataRole.UserRole) + 1
FAVOURITE_ROLE = PALETTE_ROLE + 1
_ORDER_ROLE = FAVOURITE_ROLE + 1
# The row's derived filter terms (ui.theme_semantics.ThemeFilterTerms.terms): view data, never persisted.
FILTER_TERMS_ROLE = _ORDER_ROLE + 1
EMPTY_FILTER_TEXT = "No Themes Match the Filter"
# Stroke width of the glyphs painted in Settings content lists (this star, Sources' status marks).
LIST_GLYPH_STROKE = 1.25


def dominant_theme_colours(theme) -> tuple[tuple[int, int, int], ...]:
    """Four representative authored RGBs of an Appearance Theme, ranked by semantic-role prevalence. The Settings
    window and the widgets count the same, though the window has many more roles.

    Alpha weights translucent roles; invisible and shadow roles do not swamp the
    palette with effect black. Nearby shades share a cluster, represented by its
    most prevalent actual colour. This is preview data, never a rendering palette.
    Fully transparent palettes still preview their authored (latent) RGBs.
    """
    counts = Counter()
    for scope in (theme.settings, theme.widgets):
        colours = [colour for role, colour in scope.colors.items() if "shadow" not in role]
        visible = any(colour.a for colour in colours)
        total = sum(colour.a if visible else 1 for colour in colours)
        for colour in colours:
            weight = colour.a if visible else 1
            if weight:
                counts[(colour.r, colour.g, colour.b)] += weight / total
    ranked = sorted(counts, key=lambda rgb: (-counts[rgb], rgb))
    if not ranked:
        raise ValueError("A theme preview requires visible semantic colours")
    clusters = []
    for rgb in ranked:
        near = next((cluster for cluster in clusters
                     if sum((a - b) ** 2 for a, b in zip(rgb, cluster[0])) < 32 ** 2), None)
        if near is None:
            clusters.append([rgb, counts[rgb]])
        else:
            near[1] += counts[rgb]
    selected = [rgb for rgb, _ in sorted(clusters, key=lambda cluster: (-cluster[1], cluster[0]))[:4]]
    selected.extend(rgb for rgb in ranked if rgb not in selected)
    return tuple((selected * 4)[:4])


class _ThemeRowDelegate(QStyledItemDelegate):
    SIDE = 24
    MARGIN = 10
    GAP = 10
    STAR = 20

    def __init__(self, parent=None):
        super().__init__(parent)
        self.row_height = 0                  # what the list's height leaves for a row; 0: as high as it needs
        self._star_path = QPainterPath()
        for number in range(10):
            radius = self.STAR * (.46 if number % 2 == 0 else .21)
            angle = math.radians(number * 36 - 90)
            point = QPointF(radius * math.cos(angle), radius * math.sin(angle))
            if number == 0:
                self._star_path.moveTo(point)
            else:
                self._star_path.lineTo(point)
        self._star_path.closeSubpath()

    @classmethod
    def decoration_rects(cls, row: QRect) -> tuple[QRect, QRect]:
        square = QRect(row.right() - cls.MARGIN - cls.SIDE + 1,
                       row.center().y() - cls.SIDE // 2 + 1, cls.SIDE, cls.SIDE)
        star = QRect(square.left() - cls.GAP - cls.STAR,
                     row.center().y() - cls.STAR // 2 + 1, cls.STAR, cls.STAR)
        return star, square

    def sizeHint(self, option, index):
        result = super().sizeHint(option, index)
        result.setHeight(max(result.height(), self.SIDE + 8, self.row_height))
        # Names elide inside the viewport; their length must never push the
        # decorations beyond the visible right edge.
        result.setWidth(self.SIDE + self.STAR + self.GAP + 2 * self.MARGIN)
        return result

    def paint(self, painter, option, index):
        styled = QStyleOptionViewItem(option)
        self.initStyleOption(styled, index)
        star, square = self.decoration_rects(styled.rect)
        style = styled.widget.style() if styled.widget is not None else QApplication.style()
        text_rect = style.subElementRect(QStyle.SubElement.SE_ItemViewItemText, styled, styled.widget)
        styled.text = styled.fontMetrics.elidedText(styled.text, Qt.TextElideMode.ElideRight,
                                                   max(0, star.left() - self.GAP - text_rect.left()))
        style.drawControl(QStyle.ControlElement.CE_ItemViewItem, styled, painter, styled.widget)
        theme = get_active_settings_theme()
        painter.save()
        painter.setRenderHint(painter.RenderHint.Antialiasing)
        outer = QPainterPath()
        outer_rect = QRectF(square).adjusted(.5, .5, -.5, -.5)
        outer.addRoundedRect(outer_rect, 3., 3.)
        painter.fillPath(outer, QColor(*theme.color("swatch.border").as_tuple()))
        inner = QPainterPath()
        inner.addRoundedRect(outer_rect.adjusted(2., 2., -2., -2.), 1., 1.)
        painter.save()
        painter.setClipPath(inner, Qt.ClipOperation.IntersectClip)
        colours = index.data(PALETTE_ROLE) or ()
        for number, rgb in enumerate(colours[:4]):
            cell = QRect(square.left() + (number % 2) * self.SIDE // 2,
                         square.top() + (number // 2) * self.SIDE // 2, self.SIDE // 2, self.SIDE // 2)
            painter.fillRect(cell, QColor(*rgb))
        painter.restore()
        accent = QColor(*theme.color("control.list.selected_accent").as_tuple())
        painter.setPen(QPen(accent, LIST_GLYPH_STROKE))
        painter.setBrush(accent if index.data(FAVOURITE_ROLE) else Qt.BrushStyle.NoBrush)
        painter.translate(QRectF(star).center())
        painter.drawPath(self._star_path)
        painter.restore()


class ThemeListWidget(OutlinedListWidget):
    """One delegate per list, with star hit-testing before selection/activation.

    The type-in filter only hides rows (``set_filter_text``): selection, the current item, favourites and order
    are untouched, and no selection signal is emitted.
    """
    favouriteToggled = Signal(str)
    menuRequested = Signal(str, QPoint)                     # a row's menu: its theme's ID, where on the screen

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setItemDelegate(_ThemeRowDelegate(self))
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setMouseTracking(True)
        self._star_press = None
        self._filter_words: tuple[str, ...] = ()
        self._visible_rows = 0
        self._vocabulary_revision = 0

    def add_theme_item(self, item, theme, order: float | None = None):
        """``order``: its place among the rows' numbers (0, 1, 2 as they are added), taken by the next ``set_favourites``."""
        item.setData(_ORDER_ROLE, self.count() if order is None else order)
        self.addItem(item)
        self.update_theme_item(item, theme)
        if self.count() == 1:
            self._fill_with_whole_rows()     # its rows came after its size

    def update_theme_item(self, item, theme) -> None:
        """(Re)derive an item's palette preview and filter terms from ``theme``."""
        item.setData(PALETTE_ROLE, dominant_theme_colours(theme))
        item.setData(FILTER_TERMS_ROLE, theme_filter_terms(theme).terms)
        self._vocabulary_revision += 1
        self._apply_filter()

    def remove_theme_item(self, row: int):
        item = self.takeItem(row)
        self._vocabulary_revision += 1
        self._apply_filter()
        return item

    def resizeEvent(self, event):  # noqa: N802 - Qt override
        super().resizeEvent(event)
        self._fill_with_whole_rows()

    def _fill_with_whole_rows(self) -> None:
        rows = self.itemDelegate()
        held, rows.row_height = rows.row_height, 0
        rows.row_height = self.whole_rows(self.sizeHintForRow(0)) if self.count() else held
        if rows.row_height != held:
            self.scheduleDelayedItemsLayout()

    # -- type-in filter (view state only) ---------------------------------------------------------------

    @property
    def vocabulary_revision(self) -> int:
        return self._vocabulary_revision

    def filter_vocabulary(self) -> tuple[str, ...]:
        """Completions for the filter: the tones, materials and colours this list's themes have, then names."""
        from rendering.quick.widgets.surface_material import SURFACE_MATERIAL_LABELS, SURFACE_MATERIALS

        items = sorted((self.item(row) for row in range(self.count())), key=lambda item: item.data(_ORDER_ROLE))
        present = {term for item in items for term in (item.data(FILTER_TERMS_ROLE) or ())}
        kinds = [*THEME_TONES, *(SURFACE_MATERIAL_LABELS[material] for material in SURFACE_MATERIALS),
                 *THEME_COLOUR_FAMILIES]
        vocabulary, seen = [], set()
        for word in [*(kind for kind in kinds if kind in present), *(item.text() for item in items)]:
            if word.casefold() not in seen:
                seen.add(word.casefold())
                vocabulary.append(word)
        return tuple(vocabulary)

    def set_filter_text(self, text: str) -> None:
        words = filter_words(text)
        if words != self._filter_words:
            self._filter_words = words
            self._apply_filter()

    def filter_text_words(self) -> tuple[str, ...]:
        return self._filter_words

    def visible_theme_count(self) -> int:
        return self._visible_rows

    def _apply_filter(self) -> None:
        visible = 0
        for row in range(self.count()):
            item = self.item(row)
            shown = theme_matches_filter(self._filter_words, item.text(), item.data(FILTER_TERMS_ROLE) or ())
            if item.isHidden() == shown:
                item.setHidden(not shown)
            visible += shown
        self._visible_rows = visible
        self.viewport().update()

    def paintEvent(self, event):  # noqa: N802 - the viewport's paint
        super().paintEvent(event)
        if self._visible_rows or not self.count():
            return
        painter = QPainter(self.viewport())
        painter.setPen(QColor(*get_active_settings_theme().color("text.secondary").as_tuple()))
        painter.setFont(self.font())
        painter.drawText(self.viewport().rect().adjusted(12, 0, -12, 0), int(Qt.AlignmentFlag.AlignCenter),
                         EMPTY_FILTER_TEXT)
        painter.end()

    def set_favourites(self, favourites):
        current = self.currentItem()
        scroll = self.verticalScrollBar().value()
        blocker = QSignalBlocker(self)
        updates = self.updatesEnabled()
        self.setUpdatesEnabled(False)
        try:
            items = [self.item(row) for row in range(self.count())]
            for item in items:
                favourite = item.data(Qt.ItemDataRole.UserRole) in favourites
                item.setData(FAVOURITE_ROLE, favourite)
                item.setData(Qt.ItemDataRole.AccessibleDescriptionRole,
                             ("Favourite theme. " if favourite else "") + "Ctrl+D toggles favourite.")
            ordered = sorted(items, key=lambda item: (not item.data(FAVOURITE_ROLE), item.data(_ORDER_ROLE)))
            if ordered != items:
                while self.count():
                    self.takeItem(0)
                for item in ordered:
                    self.addItem(item)
                if current is not None:
                    self.setCurrentItem(current)
                # Re-added rows come back unhidden: the filter's row state follows the new order.
                self._apply_filter()
                self.verticalScrollBar().setValue(scroll)
        finally:
            self.setUpdatesEnabled(updates)
            del blocker

    def _star_at(self, point):
        index = self.indexAt(point)
        if index.isValid() and _ThemeRowDelegate.decoration_rects(self.visualRect(index))[0].adjusted(-3, -3, 3, 3).contains(point):
            return str(index.data(Qt.ItemDataRole.UserRole))
        return None

    def mousePressEvent(self, event):
        star = self._star_at(event.position().toPoint())
        if event.button() == Qt.MouseButton.LeftButton and star is not None:
            self._star_press = star
            event.accept()
            return
        if event.button() == Qt.MouseButton.RightButton:    # asks for the row's menu; choosing the row would use its theme
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event):
        pressed, self._star_press = self._star_press, None
        if pressed is not None:
            if event.button() == Qt.MouseButton.LeftButton and self._star_at(event.position().toPoint()) == pressed:
                self.favouriteToggled.emit(pressed)
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def mouseDoubleClickEvent(self, event):
        if self._star_at(event.position().toPoint()) is not None:
            self._star_press = None
            event.accept()
            return
        super().mouseDoubleClickEvent(event)

    def mouseMoveEvent(self, event):
        self.viewport().setCursor(Qt.CursorShape.PointingHandCursor if self._star_at(event.position().toPoint())
                                  else Qt.CursorShape.ArrowCursor)
        if self._star_press is not None:
            event.accept()
            return
        super().mouseMoveEvent(event)

    def contextMenuEvent(self, event):
        by_mouse = event.reason() == event.Reason.Mouse
        item = self.itemAt(event.pos()) if by_mouse else self.currentItem()
        if item is not None:
            at = event.globalPos() if by_mouse else self.viewport().mapToGlobal(self.visualItemRect(item).center())
            self.menuRequested.emit(str(item.data(Qt.ItemDataRole.UserRole)), at)
        event.accept()

    def keyPressEvent(self, event):
        if event.key() == Qt.Key.Key_D and event.modifiers() == Qt.KeyboardModifier.ControlModifier:
            if self.currentItem() is not None:
                self.favouriteToggled.emit(str(self.currentItem().data(Qt.ItemDataRole.UserRole)))
            event.accept()
            return
        super().keyPressEvent(event)

    def viewportEvent(self, event):
        if event.type() == QEvent.Type.ToolTip and self._star_at(event.pos()) is not None:
            index = self.indexAt(event.pos())
            message = "Remove favourite" if index.data(FAVOURITE_ROLE) else "Add favourite"
            QToolTip.showText(event.globalPos(), message + " (Ctrl+D)", self)
            return True
        return super().viewportEvent(event)
