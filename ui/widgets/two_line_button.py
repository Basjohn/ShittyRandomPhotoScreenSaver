"""The shared two-line toggle button of the theme pages.

One checkable button whose label is two centred lines: the first ("Borderless") is the qualifier, lighter and a little
smaller; the second ("Settings" / "Widgets") is the button's normal weight and size. Lines are painted inside the one
button by the active style (so the checked, hover, pressed and disabled inks and fills are the shared
``THEME_TWO_LINE_BUTTON_STYLE`` ones, live with the Settings theme); no child label exists to eat clicks.
Its accessible name is the two lines read as one phrase.
"""
from __future__ import annotations

from PySide6.QtCore import QEvent, QRect, QSize
from PySide6.QtGui import QFont, QFontMetrics
from PySide6.QtWidgets import QPushButton, QStyle, QStyleOptionButton, QStylePainter, QWidget

from ui.tabs import shared_styles

QUALIFIER_SCALE = 0.82      # the first line's size relative to the button font
QUALIFIER_OPACITY = 0.84 # ... and how much lighter it reads
LINE_OVERLAP_PX = 2         # tight spacing: the lines' boxes overlap by this much


class TwoLineButton(QPushButton):
    def __init__(self, first: str, second: str, parent: QWidget | None = None) -> None:
        super().__init__(f"{first}\n{second}", parent)
        self._lines = (first, second)
        self.setCheckable(True)
        self.setAccessibleName(f"{first} {second}")
        shared_styles.bind_shared_styles(self, "THEME_TWO_LINE_BUTTON_STYLE", base_style="")

    def lines(self) -> tuple[str, str]:
        return self._lines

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
        width = max(QFontMetrics(qualifier).horizontalAdvance(self._lines[0]),
                    QFontMetrics(main).horizontalAdvance(self._lines[1]))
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
        painter.drawControl(QStyle.ControlElement.CE_PushButtonBevel, option)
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
