"""The Themes page's two-line choice buttons.

One button whose label is two centred lines: the first (the choice, "Borderless") is lighter and a little smaller; the
second (what it is about, "Settings" / "Widgets") is the button's normal weight and size. Each click moves to the next
choice. The button looks latched while the choice is the user's own and plain while it follows the theme, whose part
then stands in the first line ("Theme: Bordered"). Lines are painted inside the one button by the active style (so the
checked, hover, pressed and disabled inks and fills are the shared ``THEME_TWO_LINE_BUTTON_STYLE`` ones, live with the
Settings theme); no child label exists to eat clicks. Its accessible name is the two lines read as one phrase.
"""
from __future__ import annotations

from collections.abc import Sequence

from PySide6.QtCore import QEvent, QRect, QRectF, QSize, Signal
from PySide6.QtGui import QFont, QFontMetrics
from PySide6.QtWidgets import QPushButton, QStyle, QStyleOptionButton, QStylePainter, QWidget

from core.settings.surface_borders import settings_corner_radius
from ui.tabs import shared_styles
from ui.widgets.continuous_border import theme_color
from ui.widgets.material_relief import lay_raised

QUALIFIER_SCALE = 0.82      # the first line's size relative to the button font
QUALIFIER_OPACITY = 0.84 # ... and how much lighter it reads
LINE_OVERLAP_PX = 2         # tight spacing: the lines' boxes overlap by this much


class ThemeChoiceButton(QPushButton):
    """``follow`` is the value that leaves the choice to the theme; ``own`` the user's own ones as (value, label)."""

    chosen = Signal(str)            # the user moved to this value

    def __init__(self, target: str, follow: str, own: Sequence[tuple[str, str]],
                 parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._target = target
        self._follow = follow
        self._own = dict(own)
        self.setCheckable(True)
        self.clicked.connect(self._advance)
        shared_styles.bind_shared_styles(self, "THEME_TWO_LINE_BUTTON_STYLE", base_style="")
        self.show_choice(follow, next(iter(self._own)))

    def show_choice(self, value: str, theme: str) -> None:
        """Show the stored ``value`` over what the theme says (one of the own values); announces nothing."""
        self._value, self._theme = value, theme
        self._lines = (self._own.get(value) or self._theme_label(theme), self._target)
        self.setText("\n".join(self._lines))
        self.setAccessibleName(f"{self._target} {self._lines[0]}")
        self.setChecked(value != self._follow)
        self.update()

    def value(self) -> str:
        return self._value

    def drawn(self) -> str:
        """Which of the own values is drawn now, whoever said it."""
        return self._theme if self._value == self._follow else self._value

    def lines(self) -> tuple[str, str]:
        return self._lines

    def _theme_label(self, theme: str) -> str:
        return f"Theme: {self._own[theme]}"

    def _advance(self) -> None:
        # From the theme's choice the unlike one comes first, so the first click always changes something.
        order = [self._follow, *(value for value in self._own if value != self._theme), self._theme]
        value = order[(order.index(self._value) + 1) % len(order)]
        self.show_choice(value, self._theme)
        self.chosen.emit(value)

    def _fonts(self) -> tuple[QFont, QFont]:
        main = QFont(self.font())
        qualifier = QFont(main)
        qualifier.setPointSizeF(max(1.0, main.pointSizeF() * QUALIFIER_SCALE)) if main.pointSizeF() > 0 else \
            qualifier.setPixelSize(max(1, round(main.pixelSize() * QUALIFIER_SCALE)))
        return qualifier, main

    def _margins(self) -> tuple[int, int]:
        border = shared_styles.THEME_BUTTON_BORDER_PX
        return shared_styles.TWO_LINE_PAD_X + border, shared_styles.TWO_LINE_PAD_Y + border

    def _line_heights(self) -> tuple[int, int]:
        qualifier, main = self._fonts()
        return QFontMetrics(qualifier).height(), QFontMetrics(main).height()

    def sizeHint(self) -> QSize:  # noqa: N802
        qualifier, main = self._fonts()
        pad_x, pad_y = self._margins()
        # The widest label any choice has: a click never moves the row.
        labels = (*self._own.values(), *(self._theme_label(value) for value in self._own))
        width = max(QFontMetrics(main).horizontalAdvance(self._target),
                    *(QFontMetrics(qualifier).horizontalAdvance(label) for label in labels))
        h1, h2 = self._line_heights()
        return QSize(width + 2 * pad_x, h1 + h2 - LINE_OVERLAP_PX + 2 * pad_y)

    def minimumSizeHint(self) -> QSize:  # noqa: N802
        return self.sizeHint()

    def event(self, event) -> bool:
        # The hint depends on the font the style resolves at polish; tell the layout when that changes.
        if event.type() in (QEvent.Type.FontChange, QEvent.Type.StyleChange, QEvent.Type.Polish):
            self.updateGeometry()
        return super().event(event)

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QStylePainter(self)
        option = QStyleOptionButton()
        self.initStyleOption(option)
        option.text = ""
        painter.setRenderHint(QStylePainter.RenderHint.Antialiasing)
        painter.drawControl(QStyle.ControlElement.CE_PushButtonBevel, option)
        if self.isEnabled():
            state = "checked_surface" if self.isChecked() else "hover_surface" if self.underMouse() else "surface"
            inset = float(shared_styles.THEME_BUTTON_BORDER_PX)
            lay_raised(painter, self, QRectF(self.rect()).adjusted(inset, inset, -inset, -inset),
                       settings_corner_radius(shared_styles.TWO_LINE_RADIUS, shared_styles.TWO_LINE_RADIUS + 2.0) - inset,
                       theme_color(f"control.mode.{state}"))
        pad_x, pad_y = self._margins()
        h1, h2 = self._line_heights()
        top = (self.height() - (h1 + h2 - LINE_OVERLAP_PX)) // 2
        qualifier, main = self._fonts()
        for text, font, y, height, opacity in ((self._lines[0], qualifier, top, h1, QUALIFIER_OPACITY),
                                               (self._lines[1], main, top + h1 - LINE_OVERLAP_PX, h2, 1.0)):
            line = QStyleOptionButton(option)
            line.text = text
            # The style reads the label inside the content box; hand it the line grown back by the box margins.
            line.rect = QRect(0, y, self.width(), height).adjusted(-pad_x, -pad_y, pad_x, pad_y)
            painter.setFont(font)
            painter.setOpacity(opacity)
            painter.drawControl(QStyle.ControlElement.CE_PushButtonLabel, line)
        painter.setOpacity(1.0)
