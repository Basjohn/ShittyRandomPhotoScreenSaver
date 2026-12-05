"""Styled QFontComboBox that reuses the custom combobox chrome."""
from __future__ import annotations

from typing import Optional

from PySide6.QtCore import QSize, Qt
from PySide6.QtWidgets import QComboBox, QFontComboBox, QStyle, QStyleOptionComboBox

from ui.tabs import shared_styles
from ui.widgets.combo_knob_overlay import ComboKnobController
from ui.widgets.control_shadow import attach_control_shadow
from ui.widgets.styled_combo_box import SizeVariant, follow_model_width, style_combo_popup


class StyledFontComboBox(QFontComboBox):
    """Font picker that matches StyledComboBox visuals."""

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
        follow_model_width(self)
        self.currentTextChanged.connect(self._follow_shown_family)
        self._knob_overlay = ComboKnobController(self)
        attach_control_shadow(self)

    # ------------------------------------------------------------------
    # Qt overrides
    # ------------------------------------------------------------------
    def sizeHint(self) -> QSize:  # type: ignore[override]
        """As wide as the family it shows plus the style's padding: the shared combo rule (the box matches its
        text, nothing is cut), read against the shown name. The longest installed family can be twice the width
        of every neighbouring control, and no row needs room for a name it is not showing; the list below still
        opens as wide as its longest name."""
        hint = QComboBox.sizeHint(self)
        option = QStyleOptionComboBox()
        self.initStyleOption(option)
        text = QSize(self.fontMetrics().horizontalAdvance(self.currentText()), self.fontMetrics().height())
        fitted = self.style().sizeFromContents(QStyle.ContentsType.CT_ComboBox, option, text, self)
        hint.setWidth(min(hint.width(), fitted.width()))
        return hint

    def _follow_shown_family(self, _family: str = "") -> None:
        self.updateGeometry()   # the field's width is the shown family's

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

    def minimumSizeHint(self) -> QSize:  # type: ignore[override]
        return self.sizeHint()   # Qt caches the minimum hint without invalidating it on row changes

    def showPopup(self) -> None:  # type: ignore[override]
        """Ensure the popup keeps the themed background each time."""
        self._style_popup_view()
        super().showPopup()
        self._widen_popup_to_longest_family()

    def _widen_popup_to_longest_family(self) -> None:
        """Qt sizes the list from the field; the field now fits one name, the list must fit them all. It gets the
        width it had while the field held the longest family."""
        container = self.view().parentWidget()
        if container is None:
            return
        wanted = QComboBox.sizeHint(self).width()
        if wanted <= self.width():
            return
        screen = container.screen()
        if screen is not None:
            wanted = min(wanted, screen.availableGeometry().width())
        # An absolute width, never "the current width plus the difference": a fixed width outlives the popup, so
        # an increment grew the list on every open (418, 648, 878 px ... in the real dialog, 5 Dec).
        container.setFixedWidth(wanted)
        if screen is not None:
            available = screen.availableGeometry()
            left = min(container.x(), available.right() + 1 - container.width())
            container.move(max(left, available.left()), container.y())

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
