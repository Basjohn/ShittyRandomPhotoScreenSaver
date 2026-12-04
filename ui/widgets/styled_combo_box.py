"""Specialized QComboBox used by the Cursor Halo prototype.

The widget centralizes all the styling boilerplate required to make the
closed control and popup view reuse the SVG skin.  Keeping this logic in
one place avoids copy/paste in every tab and guarantees the popup is always
re-styled when Qt recreates its internal view.
"""
from __future__ import annotations

from typing import Literal, Optional

from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QColor, QFont
from PySide6.QtWidgets import QComboBox, QSizePolicy

from ui.tabs import shared_styles
from ui.widgets.combo_knob_overlay import ComboKnobController
from ui.widgets.control_shadow import attach_control_shadow


SizeVariant = Literal["regular", "compact", "mini", "hero"]


def follow_model_width(combo: QComboBox) -> None:
    """The one width rule of every styled combo: as wide as its longest item plus the style's padding.

    Qt's ``AdjustToContents`` re-measures the model whenever rows are inserted, removed or changed and when the
    font or style changes (fonts, monitors and presets that arrive after construction included), so nothing here
    caches a width, polls or schedules. The Fixed horizontal policy keeps a layout from stretching the box past
    that hint, which also leaves it at the row's left edge like every other control. The stylesheet carries no
    min-width or max-width for the same reason.
    """
    combo.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToContents)
    policy = combo.sizePolicy()
    policy.setHorizontalPolicy(QSizePolicy.Policy.Fixed)
    combo.setSizePolicy(policy)


class StyledComboBox(QComboBox):
    """ComboBox that preloads the Jost font and styles its popup view."""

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
    def minimumSizeHint(self) -> QSize:  # type: ignore[override]
        # Qt caches the minimum hint and does not invalidate it when rows change, so a combo filled after
        # construction would keep a stale floor above (or below) the model-driven hint.
        return self.sizeHint()

    def showPopup(self) -> None:  # type: ignore[override]
        """Ensure the popup picks up our stylesheet every time it opens."""
        self._style_popup_view()
        super().showPopup()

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


def style_combo_popup(combo: QComboBox, popup_stylesheet: Optional[str] = None) -> None:
    """Skin a custom combo's popup: one rounded outline, drawn by the view only.

    Called from ``showPopup`` (never the constructor: ``view()`` creates Qt's
    popup container, and constructor-time containers caused Settings flicker).
    """
    popup_view = combo.view()
    if popup_view is None:
        return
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
        if container.styleSheet() != shared_styles.COMBOBOX_POPUP_CONTAINER_STYLE:
            container.setStyleSheet(shared_styles.COMBOBOX_POPUP_CONTAINER_STYLE)
