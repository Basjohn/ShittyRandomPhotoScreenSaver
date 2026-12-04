"""Styled QFontComboBox that reuses the custom combobox chrome."""
from __future__ import annotations

from typing import Optional

from PySide6.QtCore import QSize, Qt
from PySide6.QtWidgets import QComboBox, QFontComboBox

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
        self._knob_overlay = ComboKnobController(self)
        attach_control_shadow(self)

    # ------------------------------------------------------------------
    # Qt overrides
    # ------------------------------------------------------------------
    def sizeHint(self) -> QSize:  # type: ignore[override]
        """QFontComboBox pins its hint to fourteen "m" widths; the shared rule is the longest item (the model)."""
        return QComboBox.sizeHint(self)

    def minimumSizeHint(self) -> QSize:  # type: ignore[override]
        return self.sizeHint()   # Qt caches the minimum hint without invalidating it on row changes

    def showPopup(self) -> None:  # type: ignore[override]
        """Ensure the popup keeps the themed background each time."""
        self._style_popup_view()
        super().showPopup()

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
