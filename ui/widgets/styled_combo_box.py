"""Specialized QComboBox used by the Cursor Halo prototype.

The widget centralizes all the styling boilerplate required to make the
closed control and popup view reuse the SVG skin.  Keeping this logic in
one place avoids copy/paste in every tab and guarantees the popup is always
re-styled when Qt recreates its internal view.
"""
from __future__ import annotations

import math
from typing import Literal, Optional

from PySide6.QtCore import QEvent, QSize, Qt
from PySide6.QtGui import QColor, QFont, QFontMetricsF
from PySide6.QtWidgets import QComboBox, QSizePolicy, QStyle, QStyleOptionComboBox, QWidget

from ui.tabs import shared_styles
from ui.widgets.combo_knob_overlay import ComboKnobController
from ui.widgets.continuous_border import stroke_rounded_border, theme_color
from ui.widgets.control_shadow import attach_control_shadow
from ui.widget_screen import widget_screen


#: ``regular`` is as high as a form's spin boxes and text fields; ``compact`` is for a row of tools (a popup, a toolbar).
SizeVariant = Literal["regular", "compact"]


class FollowsEntries:
    """The one width rule of every styled combo (mixed in before its Qt class): as wide as its longest entry plus the
    style's padding.

    The width is measured from the entries when a layout asks, kept, and dropped when rows come, go or change and when
    the font or the style changes (fonts, monitors and presets that arrive after construction included). Qt's own
    ``AdjustToContents`` gives the same width and is not used: at every row inserted, and when it is set, it starts a
    20 ms timer on the list, and Windows has 16 such timers for the whole process. A page of combos, built without the
    event loop between them, took them all; Qt's window update and SRPSS's animations then ran on coarse ones (R-311).

    The Fixed horizontal policy keeps a layout from stretching the box past that hint, which also leaves it at the row's
    left edge like every other control. The stylesheet carries no min-width or max-width for the same reason.
    """

    _entries_hint: QSize | None = None
    _entries_model = None
    _column_width = 0

    def _follow_entries(self) -> None:
        """Once, at the end of the box's construction."""
        policy = self.sizePolicy()
        policy.setHorizontalPolicy(QSizePolicy.Policy.Fixed)
        self.setSizePolicy(policy)
        self._watch_entries()

    def _watch_entries(self) -> None:
        model = self.model()
        if model is self._entries_model:
            return
        for each, wire in ((self._entries_model, "disconnect"), (model, "connect")):
            if each is not None:
                for signal in (each.rowsInserted, each.rowsRemoved, each.dataChanged, each.modelReset):
                    getattr(signal, wire)(self._entries_changed)
        self._entries_model = model

    def _entries_changed(self, *_what) -> None:
        if self._entries_hint is not None:              # else no layout has asked since the last change
            self._entries_hint = None
            self.updateGeometry()

    def setModel(self, model) -> None:  # type: ignore[override]
        super().setModel(model)
        self._watch_entries()
        self._entries_changed()

    def changeEvent(self, event) -> None:  # type: ignore[override]
        if event.type() in (QEvent.Type.FontChange, QEvent.Type.StyleChange):
            self._entries_hint = None                   # before Qt tells the layout
        super().changeEvent(event)

    def entries_size(self) -> QSize:
        """What the box needs for its longest entry."""
        if self._entries_hint is None:
            self._entries_hint = self._measured()
        return QSize(self._entries_hint)

    def _measured(self) -> QSize:
        metrics, icon = self.fontMetrics(), self.iconSize()
        rows, width, icons = self.count(), 0, False
        for row in range(rows):
            wide = metrics.boundingRect(self.itemText(row)).width()
            if not self.itemIcon(row).isNull():
                wide, icons = wide + icon.width() + 4, True
            width = max(width, wide)
        return self._with_padding(width if rows else 7 * metrics.horizontalAdvanceChar("x"), icons)

    def _with_padding(self, width: int, icons: bool = False) -> QSize:
        height = max(math.ceil(QFontMetricsF(self.fontMetrics()).height()), 14) + 2
        if icons:
            height = max(height, self.iconSize().height() + 2)
        option = QStyleOptionComboBox()
        self.initStyleOption(option)
        return self.style().sizeFromContents(QStyle.ContentsType.CT_ComboBox, option, QSize(width, height), self)

    def own_width(self) -> int:
        """What this box asks for by itself, before its column."""
        return self.entries_size().width()

    def end_with_column(self, width: int) -> None:
        """End where the other boxes of the column end (``ui/settings_control_columns.py``); never narrower than what the
        box needs itself."""
        if width != self._column_width:
            self._column_width = width
            self.updateGeometry()

    def sizeHint(self) -> QSize:  # type: ignore[override]
        hint = self.entries_size()
        hint.setWidth(max(self.own_width(), self._column_width))
        return hint

    def minimumSizeHint(self) -> QSize:  # type: ignore[override]
        return self.sizeHint()


def widen_popup(combo: QComboBox, wanted: int) -> None:
    """Open ``combo``'s list at ``wanted`` px when that is wider than the field, capped at the screen's available width.

    Qt sizes the list from the field; a field that does not hold its longest entry (a font box showing one family, a
    bounded box fed with user data) still needs a list that shows every entry whole. An absolute width, never "the
    current width plus the difference": a fixed width outlives the popup, so an increment grew the list on every open
    (418, 648, 878 px ... in the real dialog, 5 Dec). Call after ``QComboBox.showPopup``."""
    container = combo.view().parentWidget()
    if container is None:
        return
    if wanted <= combo.width():
        # The entries got shorter since a wider open: drop the old fixed width, or the list stays that wide.
        if container.minimumWidth() == container.maximumWidth():
            container.setMinimumWidth(0)
            container.setMaximumWidth(16777215)
            container.resize(combo.width(), container.height())
        return
    screen = widget_screen(container)      # never container.screen(): the popup would own the shared wrapper (R-278)
    if screen is not None:
        wanted = min(wanted, screen.availableGeometry().width())
    container.setFixedWidth(wanted)
    if screen is not None:
        available = screen.availableGeometry()
        left = min(container.x(), available.right() + 1 - container.width())
        container.move(max(left, available.left()), container.y())


class StyledComboBox(FollowsEntries, QComboBox):
    """ComboBox that preloads the Jost font and styles its popup view."""

    _bounded_chars = 0

    def __init__(
        self,
        parent: Optional[object] = None,
        *,
        popup_stylesheet: Optional[str] = None,
        size_variant: SizeVariant = "regular",
    ) -> None:
        super().__init__(parent)
        shared_styles.ensure_custom_fonts()
        self._size_variant: SizeVariant = size_variant
        self._popup_stylesheet = popup_stylesheet
        self._apply_base_properties()
        self._follow_entries()
        # Dedicated overlay renders the right-hand knob at runtime so it never blurs when scaled.
        self._knob_overlay = ComboKnobController(self)
        attach_control_shadow(self)

    def set_item_foreground_by_data(self, data: object, color: QColor | str) -> None:
        """Tint a popup item identified by its user data without forking popup QSS."""
        index = self.findData(data)
        if index < 0:
            return
        brush_color = QColor(color) if not isinstance(color, QColor) else color
        self.setItemData(index, brush_color, Qt.ItemDataRole.ForegroundRole)

    # ------------------------------------------------------------------
    # Qt overrides
    # ------------------------------------------------------------------
    def use_bounded_width(self, chars: int) -> None:
        """The width rule for a box fed with user data (game titles): ``chars`` characters and an icon wide whatever it
        holds, so one very long entry cannot widen the row past its page. The list still opens wide enough for the
        longest entry (capped at the screen)."""
        self._bounded_chars = max(1, int(chars))
        self._entries_hint = None
        self.updateGeometry()

    def has_bounded_width(self) -> bool:
        return self._bounded_chars > 0

    def _measured(self) -> QSize:
        if not self._bounded_chars:
            return super()._measured()
        return self._with_padding(self._bounded_chars * self.fontMetrics().horizontalAdvanceChar("X")
                                  + self.iconSize().width() + 4, icons=True)

    def showPopup(self) -> None:  # type: ignore[override]
        """Ensure the popup picks up our stylesheet every time it opens."""
        self._style_popup_view()
        super().showPopup()
        if self.has_bounded_width():
            self._widen_popup_to_longest_entry()

    def _widen_popup_to_longest_entry(self) -> None:
        longest = max((self.fontMetrics().horizontalAdvance(self.itemText(i)) for i in range(self.count())), default=0)
        widen_popup(self, self._with_padding(longest).width())

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------
    def _apply_base_properties(self) -> None:
        font = QFont("Jost", 14)
        font.setBold(True)
        font.setFamilies(["Jost", "Segoe UI", "Arial", "Sans Serif"])
        self.setFont(font)
        self.setProperty("customCombo", True)
        self.setProperty("comboFlavor", "default")
        self.setProperty("comboSize", self._size_variant)

    def _style_popup_view(self) -> None:
        style_combo_popup(self, self._popup_stylesheet)


class ComboPopupOutline(QWidget):
    """The combo list's one outline, stroked as a single continuous path of the field's own border width.

    The view's style-sheet border is transparent (it only reserves the width), because a style sheet draws a rounded
    border as separate edge and corner segments: thinner and uneven at the corners, with seams on translucent
    colours. This overlay sits over the view and strokes ``combo.popup.border`` once, fully inside the view, at
    ``COMBOBOX_BORDER_PX`` (the field's ``border: Npx``) and the view's own corner radius."""

    BASE_RADIUS = 14.0          # the radius of ``COMBOBOX_POPUP_VIEW_STYLE``'s ``@@radius:14@@``

    def __init__(self, view: QWidget) -> None:
        super().__init__(view)
        self._view = view
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground, True)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        view.installEventFilter(self)
        self._fit()

    def _fit(self) -> None:
        self.setGeometry(self._view.rect())
        self.raise_()

    def eventFilter(self, watched, event) -> bool:  # type: ignore[override]
        if watched is self._view and event.type() in (QEvent.Type.Resize, QEvent.Type.Show,
                                                      QEvent.Type.ChildAdded, QEvent.Type.Polish):
            self._fit()
        return False

    def paintEvent(self, _event) -> None:  # type: ignore[override]
        from core.settings.surface_borders import settings_corner_radius
        stroke_rounded_border(self, theme_color("combo.popup.border"), float(shared_styles.COMBOBOX_BORDER_PX),
                              settings_corner_radius(self.BASE_RADIUS))


def style_combo_popup(combo: QComboBox, popup_stylesheet: Optional[str] = None) -> None:
    """Skin a custom combo's popup: one rounded outline, painted once over the view.

    Called from ``showPopup`` (never the constructor: ``view()`` creates Qt's
    popup container, and constructor-time containers caused Settings flicker).
    """
    popup_view = combo.view()
    if popup_view is None:
        return
    if popup_view.findChild(ComboPopupOutline) is None:
        ComboPopupOutline(popup_view)
    popup_view.setProperty("customComboPopup", True)
    popup_view.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
    if popup_stylesheet:
        popup_view.setStyleSheet(popup_stylesheet)
    else:
        # Do not snapshot the construction-time rendered string. Bind the
        # popup view to the live semantic role so theme switches propagate.
        shared_styles.bind_shared_styles(
            popup_view,
            "COMBOBOX_POPUP_VIEW_STYLE",
            base_style="",
        )
    container = popup_view.parentWidget()
    if container is not None and container.inherits("QComboBoxPrivateContainer"):
        # The container is a top-level popup window: its corners outside the
        # view's rounded border must be see-through, not the style's framed fill.
        container.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        # A Popup window gets the native Windows drop shadow unless told not to: a rectangle that ignores the
        # rounded outline and showed as a square frame outside the list's top corners. The window is hidden
        # here (this runs before the popup opens), so setting the flag does not flicker it.
        # It must also be frameless: without that flag the real window keeps an opaque backing, and the corners
        # outside the rounded list showed as black squares (large in Borderless, where the list is rounder).
        flags = container.windowFlags()
        wanted = flags | Qt.WindowType.NoDropShadowWindowHint | Qt.WindowType.FramelessWindowHint
        if flags != wanted:
            container.setWindowFlags(wanted)
        if container.styleSheet() != shared_styles.COMBOBOX_POPUP_CONTAINER_STYLE:
            container.setStyleSheet(shared_styles.COMBOBOX_POPUP_CONTAINER_STYLE)
