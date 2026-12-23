"""Styled QFontComboBox that reuses the custom combobox chrome."""
from __future__ import annotations

from typing import Optional

from PySide6.QtCore import QEvent, Qt
from PySide6.QtWidgets import QFontComboBox

from ui.tabs import shared_styles
from ui.widgets.combo_knob_overlay import ComboKnobController
from ui.widgets.control_shadow import attach_control_shadow
from ui.widgets.styled_combo_box import FollowsEntries, SizeVariant, style_combo_popup, widen_popup


class StyledFontComboBox(FollowsEntries, QFontComboBox):
    """Font picker that matches StyledComboBox visuals."""

    _most_width = 0
    _shortened = ""          # what the field paints of a name that does not fit in ``_most_width``
    _authored_tip = ""       # what the page says of the field; a shortened name is said before it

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
        self.currentTextChanged.connect(self._follow_shown_family)
        self._knob_overlay = ComboKnobController(self)
        attach_control_shadow(self)

    # ------------------------------------------------------------------
    # Qt overrides
    # ------------------------------------------------------------------
    def _shown_width(self) -> int:
        return self._with_padding(self.fontMetrics().horizontalAdvance(self.currentText())).width()

    def own_width(self) -> int:
        """As wide as the family it shows plus the style's padding: the shared combo rule (the box matches its
        text), read against the shown name. The longest installed family can be twice the width of every
        neighbouring control, and no row needs room for a name it is not showing; the list below still opens as wide
        as its longest name. ``keep_within`` caps it."""
        shown = min(self.entries_size().width(), self._shown_width())
        return min(shown, self._most_width) if self._most_width else shown

    def keep_within(self, width: int) -> None:
        """The most this box takes: a longer family name is shortened in it, and its tooltip says it whole, before what
        the page has to say."""
        self._most_width = int(width)
        self._follow_shown_family()

    def _follow_shown_family(self, _family: str = "") -> None:
        self.updateGeometry()   # the field's width is the shown family's
        if not self._most_width:
            return
        family, metrics, needed = self.currentText(), self.fontMetrics(), self._shown_width()
        self._shortened = "" if needed <= self._most_width else metrics.elidedText(
            family, Qt.TextElideMode.ElideRight, self._most_width - needed + metrics.horizontalAdvance(family))
        self._say()

    def setToolTip(self, text: str) -> None:  # type: ignore[override]
        self._authored_tip = text
        self._say()

    def _say(self) -> None:
        whole = self.currentText() if self._shortened else ""
        super().setToolTip("\n".join(part for part in (whole, self._authored_tip) if part))

    def changeEvent(self, event) -> None:  # type: ignore[override]
        super().changeEvent(event)
        if event.type() in (QEvent.Type.FontChange, QEvent.Type.StyleChange):
            self._follow_shown_family()

    def initStyleOption(self, option) -> None:  # type: ignore[override]
        super().initStyleOption(option)
        if self._shortened:
            option.currentText = self._shortened

    # A tab loads its values with this box's signals blocked, so the change signal alone misses the load.
    def setCurrentFont(self, font) -> None:  # type: ignore[override]
        super().setCurrentFont(font)
        self._follow_shown_family()

    def setCurrentIndex(self, index: int) -> None:  # type: ignore[override]
        super().setCurrentIndex(index)
        self._follow_shown_family()

    def setCurrentText(self, text: str) -> None:  # type: ignore[override]
        super().setCurrentText(text)
        self._follow_shown_family()

    def showPopup(self) -> None:  # type: ignore[override]
        """Ensure the popup keeps the themed background each time."""
        self._style_popup_view()
        super().showPopup()
        self._widen_popup_to_longest_family()

    def _widen_popup_to_longest_family(self) -> None:
        """Qt sizes the list from the field; the field now fits one name, the list must fit them all. It gets the
        width it had while the field held the longest family."""
        widen_popup(self, self.entries_size().width())

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------
    def _apply_base_properties(self) -> None:
        self.setProperty("customCombo", True)
        self.setProperty("comboFlavor", "font")
        self.setProperty("comboSize", self._size_variant)
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        # Filter out non-scalable bitmap fonts (e.g., "Small Fonts", "System") that
        # trigger DirectWrite CreateFontFaceFromHDC warnings on Windows.
        self.setFontFilters(QFontComboBox.FontFilter.ScalableFonts)
        # QFontComboBox defaults to editable; once we hide the drop-down arrow in QSS
        # there is no obvious click target to open the popup. Keep it non-editable so
        # the entire control behaves like a button and the popup can open normally.
        self.setEditable(False)

    def _style_popup_view(self) -> None:
        style_combo_popup(self, self._popup_stylesheet)
