"""The checkable pills of Settings' sub-navigation."""
from __future__ import annotations

from PySide6.QtCore import QRectF, QSize, Qt
from PySide6.QtGui import QFontMetrics, QPainterPath
from PySide6.QtWidgets import QPushButton, QWidget

from core.settings.surface_borders import settings_corner_radius
from ui.theme_typography import selected_tab_font
from ui.widgets.continuous_border import theme_color
from ui.widgets.material_relief import raised_button
from ui.widgets.segmented_choice import paint_marker_dot


class NavPill(QPushButton):
    """One look, size and weight on every page: it brings its own style. It is wide enough for its label in the selected,
    bolder font: Qt measures a button in its plain font, so a pill with a long label lost its first and last letters
    while it was selected.

    It can carry the house's marker, the dot after its name (the segmented choice's), in its name's ink. The dot sits in
    the pill's own padding: marking a pill moves nothing."""

    def __init__(self, text: str = "", parent: QWidget | None = None) -> None:
        super().__init__(text, parent)
        from ui.tabs.shared_styles import bind_shared_styles

        self._marked = False
        self.setCheckable(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        bind_shared_styles(self, "NAV_PILL_STYLE", base_style="")

    def sizeHint(self) -> QSize:  # noqa: N802
        hint = super().sizeHint()
        selected = selected_tab_font(self.font())
        text = self.text()
        extra = QFontMetrics(selected).horizontalAdvance(text) - self.fontMetrics().horizontalAdvance(text)
        return QSize(hint.width() + max(0, extra), hint.height())

    def minimumSizeHint(self) -> QSize:  # noqa: N802
        return self.sizeHint()

    def marked(self) -> bool:
        return self._marked

    def set_marked(self, marked: bool) -> None:
        if bool(marked) != self._marked:
            self._marked = bool(marked)
            self.update()

    def paintEvent(self, event) -> None:  # noqa: N802
        del event
        state = "selected_surface" if self.isChecked() else "hover_surface" if self.underMouse() else "surface"
        words = selected_tab_font(self.font()) if self.isChecked() else self.font()
        # A style sheet cannot make a light theme's font bolder (``font_at_weight``), so there the chosen pill writes its name.
        own = self.isChecked() and bool(words.variableAxisTags())
        radius = settings_corner_radius(8.0, 15.0)
        painter = raised_button(self, f"navigation.subtab.{state}", radius, 1.0, worded=not own)
        outline = theme_color("navigation.subtab.border" if self.isEnabled() else "control.mode.disabled_border")
        if outline.alpha():
            # Qt's one-pixel pen loses coverage around diagonals. Fill both contours in
            # one odd-even pass so neither the corners nor the joins get a second coat.
            ring = QPainterPath()
            bounds = QRectF(self.rect())
            ring.addRoundedRect(bounds, radius, radius)
            ring.addRoundedRect(bounds.adjusted(1, 1, -1, -1), radius - 1, radius - 1)
            painter.fillPath(ring, outline)
        if own:
            painter.setFont(words)
            painter.setPen(theme_color("navigation.subtab.text" if self.isEnabled() else "control.mode.disabled_text"))
            painter.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, self.text())
        if not self._marked:
            painter.end()
            return
        ink = theme_color("navigation.subtab.text" if self.isEnabled() else "control.mode.disabled_text")
        middle = QRectF(self.rect()).center()
        paint_marker_dot(painter, middle.x() + QFontMetrics(words).horizontalAdvance(self.text()) / 2.0, middle.y(), ink)
        painter.end()


__all__ = ["NavPill"]
