"""Settings action buttons whose rounded border is painted as one continuous path.

Qt style sheets draw a rounded border as separate edge and corner segments.
With a translucent border colour (most Settings themes) the overlaps are
composited twice, leaving bright or dark seams where the straight edges meet
the corners. This button keeps the stylesheet for its surface, text, padding and
metrics, makes the stylesheet border transparent, and strokes the border itself
with one antialiased ``QPainterPath``. That is seam-free at any opacity or width.
"""
from __future__ import annotations

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QPushButton

from core.settings.surface_borders import settings_corner_radius
from ui.settings_surface_composition import MAIN_BUTTON_FILL
from ui.settings_theme_qss import render_qss_rgba255
from ui.settings_theme_runtime import get_active_settings_theme
from ui.tabs import shared_styles
from ui.widgets.material_relief import raised_button

_BUTTON_BORDERS = ("control.button.border", "control.button.border",
                   "control.button.pressed_border", "control.ghost_action.disabled_border")

# role -> (shared style, radius, stroke width, stylesheet border width, border tokens:
# normal, hover, pressed, disabled). Every role uses the ordinary Settings button
# semantics; no button is painted as a permanently filled emphasis pill (a stuck
# hover in themes that fill it). ``None`` keeps the Settings root ``QPushButton``
# rule for surface, text, font and padding. The stylesheet border (transparent)
# keeps each look's original width so its size hint is unchanged; the painted
# stroke may be a little wider.
_ROLES = {
    "secondary": ("COMPACT_ACTION_BUTTON_STYLE", 7.0, 2.0, 2.0, _BUTTON_BORDERS),  # dense rows
    "standard": (None, 8.0, 1.5, 1.25, _BUTTON_BORDERS),  # the root Settings button
    "source": ("SOURCE_ACTION_BUTTON_STYLE", 8.0, 1.5, 1.0, _BUTTON_BORDERS),  # Sources actions
    # The Themes page's row of border choices and filter: their shape and colours.
    "themes": ("THEME_TWO_LINE_BUTTON_STYLE", float(shared_styles.TWO_LINE_RADIUS), 2.0,
               float(shared_styles.THEME_BUTTON_BORDER_PX),
               ("control.mode.border", "control.mode.border", "control.mode.checked_border",
                "control.mode.disabled_border")),
}

BORDER_WIDTH = 2.0  # the compact role's stroke
# Half the least height of each role's button (a stylesheet cannot clamp a radius): the borderless corner stops here.
_ROLE_CORNER_CAPS = {"secondary": 14.0, "standard": 15.0, "source": 15.0,
                     "themes": shared_styles.TWO_LINE_RADIUS + 2.0}


class OutlinedButton(QPushButton):
    """A shared-style Settings button with a seam-free painted border."""

    def __init__(self, text: str = "", parent=None, *, role: str = "secondary",
                 font_px: int | None = None, font_weight: int | None = None, main: bool = False) -> None:
        super().__init__(text, parent)
        if role not in _ROLES:
            raise ValueError(f"unknown OutlinedButton role: {role!r}")
        self._role = role
        # ``main``: the one of a popup's buttons that Enter presses. Filled as the chosen pill is, in bold and with a
        # stronger line of its own ink, which grows under the pointer.
        self.main = main
        if main and font_weight is None:
            font_weight = 700
        style, radius, _stroke, width, _tokens = _ROLES[role]
        # The stylesheet keeps an equally wide *transparent* border in every state
        # so padding, size hints and the surface fill are unchanged; paintEvent
        # strokes it. A widget's own sheet outranks the root sheet's hover border.
        # ``font_px`` enlarges one button's text over its role's (a launcher meant to
        # stand out in its row); the role's family, weight and colours stay. ``font_weight`` gives one button the
        # weight of the controls beside it (Revert Changes takes the sidebar buttons' weight).
        transparent = f"border: {width}px solid transparent;"
        size = "" if font_px is None else f" font-size: {int(font_px)}px;"
        if font_weight is not None:
            size += f" font-weight: {int(font_weight)};"

        states = (f" QPushButton:hover {{ {transparent} }}"
                  f" QPushButton:pressed {{ {transparent} }}"
                  f" QPushButton:checked {{ {transparent} }}"
                  f" QPushButton:disabled {{ {transparent} }}")

        def trailing(radius=radius, transparent=transparent, size=size, cap=_ROLE_CORNER_CAPS[role],
                     main=main) -> str:
            # Rendered at every refresh, so the corner follows Borderless Settings live (no reference to self).
            # A disabled button's text takes the disabled role paired with its disabled outline
            # (``control.ghost_action.disabled_border``, painted below): it must not read as clickable. The theme's
            # projection holds that role at 3:1 over the button fill (``ui.settings_surface_composition``,
            # ``DISABLED_TEXT_FLOOR``), so it still reads as a present, inactive label in light and Glass themes.
            corner = shared_styles._corner(radius, cap)
            disabled_text = shared_styles._theme_qss_color("control.ghost_action.disabled_text")
            filled = ""
            if main:
                theme = get_active_settings_theme()
                ink = render_qss_rgba255(theme.derived_color("popup.main.text"))
                fill = render_qss_rgba255(theme.derived_color(MAIN_BUTTON_FILL[1:]))
                filled = (f" QPushButton:enabled, QPushButton:enabled:hover, QPushButton:enabled:pressed "
                          f"{{ background-color: {fill}; color: {ink}; }}")
            return (f"QPushButton {{ {transparent} border-radius: {corner};{size} }}" + states + filled
                    + f" QPushButton:disabled {{ color: {disabled_text}; }}")

        if style is None:
            # Colours (the disabled text included: the root sheet's ``QPushButton:disabled``), font and the corner
            # (live) come from the root sheet's button rules: no radius here.
            self.setStyleSheet(f"QPushButton {{ {transparent}{size} }}" + states)
        else:
            shared_styles.bind_shared_styles(self, style, trailing_style=trailing)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover, True)

    def _border_color(self) -> QColor:
        normal, hover, pressed, disabled = _ROLES[self._role][4]
        if self.main:
            normal = hover = "control.button.text"
        if not self.isEnabled():
            token = disabled
        elif self.isDown() or self.isChecked():  # a latched button reads as held down
            token = pressed
        elif self.underMouse():
            token = hover
        else:
            token = normal
        return QColor(*get_active_settings_theme().color(token).as_tuple())

    def paintEvent(self, event) -> None:  # type: ignore[override]
        del event
        _style, radius, width, _css_width, _tokens = _ROLES[self._role]
        if self.main:
            width += 1.5 if self.underMouse() else 0.75
        radius = settings_corner_radius(radius, _ROLE_CORNER_CAPS[self._role])
        family = "control.mode" if self._role == "themes" else "control.button"
        fill = f"{family}.{'hover_surface' if self.underMouse() else 'surface'}"
        painter = raised_button(self, MAIN_BUTTON_FILL if self.main else fill, radius, width)
        inset = width / 2.0
        rect = QRectF(self.rect()).adjusted(inset, inset, -inset, -inset)
        radius = max(0.0, min(radius - inset, rect.height() / 2.0, rect.width() / 2.0))
        path = QPainterPath()
        path.addRoundedRect(rect, radius, radius)
        painter.setPen(QPen(self._border_color(), width))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawPath(path)
        if self.isChecked() and self.isEnabled():
            # Latched = pressed in: a shadow cast inside the rim by the top-left edge. The
            # shadow is the rim's own shape minus itself shifted down-right, clipped to the
            # button, so it follows the rounded corners and never leaves the border.
            inner = QPainterPath()
            inner.addRoundedRect(rect.adjusted(inset, inset, -inset, -inset), max(0.0, radius - inset),
                                 max(0.0, radius - inset))
            shadow = inner.subtracted(inner.translated(2.0, 2.5))
            painter.setClipPath(inner)
            painter.setPen(Qt.PenStyle.NoPen)
            # Under a dark theme's gloss, which lights this edge too, it has to be far darker to be seen.
            light = QColor(*get_active_settings_theme().color(fill).as_tuple()).lightness() > 128
            painter.setBrush(QColor(0, 0, 0, 150 if light else 220))
            painter.drawPath(shadow)
