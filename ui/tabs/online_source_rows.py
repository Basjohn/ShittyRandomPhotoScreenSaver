"""The rows of Sources' online wallpaper list: active Just Make It Work pools and the custom feeds in one order, each
with how likely it is to give the next picture and, at the right edge, a status mark painted from the theme.

A pool row reads ``JMIW POOL → <Pool Name>``: the ``JMIW POOL`` tag in the list's accent, the arrow glyph, then the
pool name in the row's normal text. A custom feed row is the URL without its scheme. Rows of both kinds are chosen,
moved (dragged, or by ``move_selected``) and removed alike; removing a pool unticks it in the pool chooser. The higher a
row, the likelier its source (``sources.rss.pools.shares``). The mark comes from the health the wallpaper
sources already persist (``sources.rss.source_health``): read on the tab's existing load and change edges only, never
by a fetch, a timer or polling.

The list wears the shared Settings list style (``shared_styles.apply_settings_list_style``: typography and row
geometry) over the root list colours; this delegate draws with the font the style gives the list and sets none.
"""
from __future__ import annotations

from datetime import datetime

from PySide6.QtCore import QPointF, QRect, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QFontMetricsF, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import (
    QAbstractItemView, QApplication, QListWidget, QListWidgetItem, QStyle, QStyledItemDelegate, QStyleOptionViewItem,
)

from sources.rss import source_health as health_owner
from sources.rss.pools import (
    WallpaperPoolSelection, get_wallpaper_pool, is_wallpaper_pool, online_sources, read_pool_selection, shares, write_online_order,
    write_pool_selection,
)
from ui.settings_theme_runtime import get_active_settings_theme
from ui.widgets.continuous_border import OutlinedListWidget
from ui.widgets.theme_list import LIST_GLYPH_STROKE

KIND_ROLE = Qt.ItemDataRole.UserRole
KEY_ROLE = Qt.ItemDataRole.UserRole + 1
STATUS_ROLE = Qt.ItemDataRole.UserRole + 2
NAME_ROLE = Qt.ItemDataRole.UserRole + 3
SHARE_ROLE = Qt.ItemDataRole.UserRole + 4

POOL = "pool"
FEED = "feed"
EMPTY = "empty"

POOL_TAG = "JMIW POOL"
POOL_ARROW = "→"
# The row's plain text (accessibility, tooltips, tests): the operator's wording.
POOL_ROW_PREFIX = f"{POOL_TAG} -> "
EMPTY_TEXT = "No pools or custom feeds yet."
LIST_HEADING = "Pools and Feeds, Most Used First: Drag to Reorder"
LIST_TOOLTIP = ("The higher a source, the more of your new wallpapers come from it. The number says how likely it is for "
                "each one.\nDrag a row, or choose it and use Move Up and Move Down (Alt+Up, Alt+Down).")

# Theme roles of the mark per status, and of each painted text part.
MARK_TOKENS = {
    health_owner.VALID: "popup.icon.success",
    health_owner.FAILING: "popup.icon.error",
    health_owner.UNTRIED: "text.tertiary",
}
TAG_TOKEN = "control.list.selected_accent"
ARROW_TOKEN = "text.secondary"
NAME_TOKEN = "control.list.text"
EMPTY_TOKEN = "text.secondary"
SHARE_TOKEN = "text.secondary"


def _when(stamp: float | None) -> str:
    return datetime.fromtimestamp(stamp).strftime("%d %b %Y, %H:%M") if stamp else ""


def status_tooltip(state: health_owner.SourceHealth) -> str:
    """Why the mark is what it is: the last success, or the failure reason, or that it has not been tried."""
    if state.status == health_owner.VALID:
        return f"Valid: last fetched {_when(state.last_success_at)}."
    if state.status == health_owner.FAILING:
        reason = state.reason or "unknown error"
        last_good = f" Last success {_when(state.last_success_at)}." if state.last_success_at else " Never succeeded."
        return f"Failing: {reason} (checked {_when(state.last_checked_at)}).{last_good}"
    return "Not tried yet: it is fetched when the screensaver next needs images."


def _tooltip(name: str, share: float, state: health_owner.SourceHealth) -> str:
    return f"{name}\n{share_text(share)} of new wallpapers come from here.\n{status_tooltip(state)}"


def share_text(share: float) -> str:
    return f"{round(100 * share)}%" if share >= 0.01 else "<1%"


class OnlineSourceList(OutlinedListWidget):
    """The one list. It holds the order while it is shown; who made it stores what ``orderChanged`` brings."""

    orderChanged = Signal(list)  # every source's key, first row first

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setDragDropMode(QAbstractItemView.DragDropMode.InternalMove)
        self.setDefaultDropAction(Qt.DropAction.MoveAction)
        self.setToolTip(LIST_TOOLTIP)
        self.model().rowsMoved.connect(self._moved)

    def populate(self, sources, *, cache_dir=None) -> None:
        """Rebuild the rows from ``sources`` (pool ids and feed URLs, the likeliest first), the chosen one kept."""
        chosen = selected_source(self)
        self.clear()
        for key, share in zip(sources, shares(len(sources))):
            kind = POOL if is_wallpaper_pool(key) else FEED
            if kind == POOL:
                name = get_wallpaper_pool(key).label
                state = health_owner.read_pool_health(key, cache_dir)
                item = QListWidgetItem(POOL_ROW_PREFIX + name)
                item.setData(NAME_ROLE, name)
            else:
                name = key
                state = health_owner.read_custom_feed_health(key, cache_dir)
                item = QListWidgetItem(key)
                item.setData(NAME_ROLE, key.split("://", 1)[-1].removeprefix("www.").rstrip("/"))
            # Dropped between rows only: a drop on a row would send the dragged one to the end of the list.
            item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsDropEnabled)
            item.setData(KIND_ROLE, kind)
            item.setData(KEY_ROLE, key)
            item.setData(STATUS_ROLE, state.status)
            item.setData(SHARE_ROLE, share)
            item.setToolTip(_tooltip(name, share, state))
            self.addItem(item)
            if chosen == (kind, key):
                self.setCurrentItem(item)
        if self.count() == 0:
            item = QListWidgetItem(EMPTY_TEXT)
            item.setFlags(Qt.ItemFlag.NoItemFlags)
            item.setData(KIND_ROLE, EMPTY)
            self.addItem(item)

    def keys(self) -> list[str]:
        return [self.item(row).data(KEY_ROLE) for row in range(self.count()) if self.item(row).data(KIND_ROLE) != EMPTY]

    def move_selected(self, step: int) -> None:
        """Move the chosen row up (-1) or down (1) by one."""
        row, to = self.currentRow(), self.currentRow() + step
        if selected_source(self) is None or not 0 <= to < self.count():
            return
        item = self.takeItem(row)
        self.insertItem(to, item)
        self.setCurrentItem(item)
        self._moved()

    def keyPressEvent(self, event) -> None:  # noqa: N802 - Qt's name
        step = {Qt.Key.Key_Up: -1, Qt.Key.Key_Down: 1}.get(event.key())
        if step is not None and event.modifiers() & Qt.KeyboardModifier.AltModifier:
            self.move_selected(step)
            return
        super().keyPressEvent(event)

    def _moved(self, *_args) -> None:
        keys = self.keys()
        for row, share in enumerate(shares(len(keys))):
            item = self.item(row)
            before = item.data(SHARE_ROLE)
            item.setData(SHARE_ROLE, share)
            item.setToolTip(item.toolTip().replace(f"\n{share_text(before)} of", f"\n{share_text(share)} of", 1))
        self.orderChanged.emit(keys)


def refresh_online_source_list(list_widget: OnlineSourceList, settings, *, cache_dir=None) -> tuple:
    """The one read both Settings' Sources tab and Guided Setup's sources page make: the active pools and the custom
    feeds of ``settings`` (a store or the draft) become the list's rows. Returns the active pools."""
    sources = online_sources(settings)
    list_widget.populate(sources, cache_dir=cache_dir)
    return tuple(get_wallpaper_pool(key) for key in sources if is_wallpaper_pool(key))


def build_online_source_list(min_height: int, settings) -> OnlineSourceList:
    """The online sources list as Settings shows it: the outlined list in the shared Settings list style, the row
    delegate, and URLs that elide inside the row instead of scrolling sideways. Its order is stored in ``settings``."""
    from ui.tabs import shared_styles
    list_widget = OnlineSourceList()
    list_widget.setMinimumHeight(min_height)
    list_widget.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
    shared_styles.apply_settings_list_style(list_widget)
    list_widget.setItemDelegate(OnlineSourceRowDelegate(list_widget))
    list_widget.orderChanged.connect(lambda keys: write_online_order(settings, keys))
    return list_widget


def bind_to_choice(list_widget: QListWidget, *buttons) -> None:
    """``buttons`` act on the chosen row: they are greyed while none is."""
    def update(*_args) -> None:
        for button in buttons:
            button.setEnabled(selected_source(list_widget) is not None)
    list_widget.currentItemChanged.connect(update)
    update()


def selected_source(list_widget: QListWidget) -> tuple[str, str] | None:
    """The chosen row's kind and key (a pool id or a custom feed's URL), or None."""
    item = list_widget.currentItem()
    if item is None or item.data(KIND_ROLE) == EMPTY:
        return None
    return item.data(KIND_ROLE), item.data(KEY_ROLE)


def remove_source(settings, kind: str, key: str) -> None:
    """Take one source out of a store or the draft: a custom feed goes, a pool is no longer ticked."""
    if kind == FEED:
        settings.set("sources.rss_feeds", [url for url in settings.get("sources.rss_feeds") or () if url != key])
        settings.save()
        return
    current = read_pool_selection(settings)
    left = tuple(pool_id for pool_id in current.selected if pool_id != key)
    write_pool_selection(settings, WallpaperPoolSelection(current.enabled and bool(left), left, current.discovery_order))


def rows_of_kind(list_widget: QListWidget, kind: str) -> list[QListWidgetItem]:
    return [list_widget.item(row) for row in range(list_widget.count()) if list_widget.item(row).data(KIND_ROLE) == kind]


def _token_colour(theme, token: str) -> QColor:
    return QColor(*theme.color(token).as_tuple())


class OnlineSourceRowDelegate(QStyledItemDelegate):
    """Rows drawn like the Themes list's: the style's own item panel (surface, hover, selection) and text, the
    status mark at the right edge where the Themes rows carry their palette square.

    A feed's address elides in the middle and stops short of the share. A pool row paints its tag, arrow and name in their
    theme roles with the list's font; nothing is slanted or emboldened.
    """

    MARGIN = 10  # the Themes rows' right margin
    GAP = 10     # the Themes rows' gap between text and decoration
    PART_GAP_EM = 0.35  # space between tag, arrow and name, in ems of the list's font

    def sizeHint(self, option, index):
        result = super().sizeHint(option, index)
        # Text elides inside the viewport; a long URL must never widen the row past it (as the Themes rows).
        result.setWidth(2 * self.MARGIN + self.GAP)
        return result

    @classmethod
    def mark_rect(cls, row: QRect, font) -> QRectF:
        """The mark's square: the font's cap height, its centre on the text's cap line (same box as the text's
        vertical centring), at the row's right margin."""
        metrics = QFontMetricsF(font)
        side = metrics.capHeight()
        baseline = row.top() + (row.height() - metrics.height()) / 2.0 + metrics.ascent()
        return QRectF(row.right() + 1 - cls.MARGIN - side, baseline - side, side, side)

    def paint(self, painter: QPainter, option, index) -> None:
        styled = QStyleOptionViewItem(option)
        self.initStyleOption(styled, index)
        kind = index.data(KIND_ROLE)
        status = index.data(STATUS_ROLE)
        style = styled.widget.style() if styled.widget is not None else QApplication.style()
        text_rect = style.subElementRect(QStyle.SubElement.SE_ItemViewItemText, styled, styled.widget)
        mark = self.mark_rect(styled.rect, styled.font) if status in MARK_TOKENS else None
        right = int(mark.left()) - self.GAP if mark is not None else styled.rect.right() + 1 - self.MARGIN
        share = index.data(SHARE_ROLE)
        share_right, room = right, 0
        if share is not None:
            room = styled.fontMetrics.horizontalAdvance("100%") + self.GAP
            right -= room
        area = QRect(text_rect.left(), text_rect.top(), max(0, right - text_rect.left()), text_rect.height())
        theme = get_active_settings_theme()
        if kind == FEED:
            styled.text = styled.fontMetrics.elidedText(str(index.data(NAME_ROLE)), Qt.TextElideMode.ElideMiddle, area.width())
            style.drawControl(QStyle.ControlElement.CE_ItemViewItem, styled, painter, styled.widget)
        else:
            styled.text = ""
            style.drawControl(QStyle.ControlElement.CE_ItemViewItem, styled, painter, styled.widget)
            if kind == POOL:
                parts = ((POOL_TAG, TAG_TOKEN), (POOL_ARROW, ARROW_TOKEN),
                         (str(index.data(NAME_ROLE) or ""), NAME_TOKEN))
            else:
                parts = ((str(index.data(Qt.ItemDataRole.DisplayRole) or ""), EMPTY_TOKEN),)
            # The style insets item text by the focus-frame margin + 1 inside the text rect; painted parts match it.
            inset = style.pixelMetric(QStyle.PixelMetric.PM_FocusFrameHMargin, None, styled.widget) + 1
            self._paint_parts(painter, styled, area.adjusted(inset, 0, -inset, 0), parts, theme)
        if share is not None:
            painter.save()
            painter.setFont(styled.font)
            painter.setPen(_token_colour(theme, SHARE_TOKEN))
            painter.drawText(QRect(share_right - room, text_rect.top(), room, text_rect.height()),
                             int(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter), share_text(share))
            painter.restore()
        if mark is not None:
            self._paint_mark(painter, mark, status, _token_colour(theme, MARK_TOKENS[status]))

    def _paint_parts(self, painter: QPainter, styled, area: QRect, parts, theme) -> None:
        painter.save()
        painter.setFont(styled.font)  # the list's own font, from the shared list style
        metrics = painter.fontMetrics()
        gap = round(metrics.height() * self.PART_GAP_EM)
        x = area.left()
        flags = int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        for number, (text, token) in enumerate(parts):
            room = area.right() + 1 - x
            if room <= 0:
                break
            last = number == len(parts) - 1
            shown = metrics.elidedText(text, Qt.TextElideMode.ElideRight, room) if last else text
            painter.setPen(_token_colour(theme, token))
            painter.drawText(QRect(x, area.top(), room, area.height()), flags, shown)
            x += metrics.horizontalAdvance(shown) + gap
        painter.restore()

    @staticmethod
    def _paint_mark(painter: QPainter, box: QRectF, status: str, colour: QColor) -> None:
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        pen = QPen(colour, LIST_GLYPH_STROKE)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        painter.setPen(pen)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        inner = box.adjusted(LIST_GLYPH_STROKE / 2, LIST_GLYPH_STROKE / 2,
                             -LIST_GLYPH_STROKE / 2, -LIST_GLYPH_STROKE / 2)
        path = QPainterPath()
        if status == health_owner.VALID:
            path.moveTo(QPointF(inner.left(), inner.center().y() + inner.height() * 0.08))
            path.lineTo(QPointF(inner.left() + inner.width() * 0.36, inner.bottom()))
            path.lineTo(QPointF(inner.right(), inner.top()))
        elif status == health_owner.FAILING:
            cross = inner.adjusted(inner.width() * 0.08, inner.height() * 0.08,
                                   -inner.width() * 0.08, -inner.height() * 0.08)
            path.moveTo(cross.topLeft())
            path.lineTo(cross.bottomRight())
            path.moveTo(cross.topRight())
            path.lineTo(cross.bottomLeft())
        else:
            path.addEllipse(inner.center(), inner.width() * 0.36, inner.height() * 0.36)
        painter.drawPath(path)
        painter.restore()
