"""Where the keyboard stands: the edge the window's buttons have (``ui/widgets/window_button.py``) on the push buttons, the
folding heads and the circle ticks of Settings and of its popups. A slider's handle gets the look of the one moved last
instead.

Inside a button it is a line of its own. A circle tick's ring and the smallest buttons have no room for a second line:
there it lies on their own edge, heavier than it, so that one line shows (also where its colour is the edge's).

One owner for each window, one edge that goes with the focus. It shows only where a key moved the focus: not after a click,
not because a window opened or came back, and not where Qt passes the focus on because its button was hidden or switched
off (which Qt reports as a Tab). So the window is asked what its user did last, not Qt for its reason. The buttons keep
their focus policy: a click on one ends the typing in the field beside it.
"""
from __future__ import annotations

import weakref

from PySide6.QtCore import QEvent, QObject, QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QWindow
from PySide6.QtWidgets import QApplication, QCheckBox, QPushButton, QSlider, QStyle, QStyleOptionButton, QWidget
from shiboken6 import isValid

from core.settings.surface_borders import settings_corner_radius
from ui.settings_theme_runtime import get_active_settings_theme
from ui.tabs.shared_styles import CIRCLE_RING_PX, mark_last_moved_control
from ui.widgets.continuous_border import BucketToggle
from ui.widgets.control_shadow import _body_radius
from ui.widgets.window_button import WindowButton, into_device_pixels, paint_focus_edge

_POINTER = (QEvent.Type.MouseButtonPress, QEvent.Type.TouchBegin, QEvent.Type.TabletPress)
_MODIFIERS = (Qt.Key.Key_Shift, Qt.Key.Key_Control, Qt.Key.Key_Alt, Qt.Key.Key_AltGr, Qt.Key.Key_Meta)
_WITHIN = 4.5               # clear of the button's own border, whose twin it would be beside it
_TIGHTEST = 2.0             # of its corners, where the button's own are nearly square
_SMALLEST = 40              # a button no wider than this has the line on its own edge
_ON_BUTTON, _ON_RING = 4.0, 3.0     # wide enough to differ from a 2 px border; a ring's dot stays clear of it


class _Edge(QWidget):
    """The edge: a child of its button, so that it scrolls, is cut and disappears with it."""

    def __init__(self, button: QPushButton | BucketToggle | QCheckBox) -> None:
        super().__init__()
        self.setProperty("settingsShadowInternal", True)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground, True)
        self.setParent(button)
        self.resize(button.size())
        button.installEventFilter(self)
        self.show()

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:  # noqa: N802
        if event.type() == QEvent.Type.Resize:
            self.resize(event.size())
        return False

    def paintEvent(self, _event) -> None:  # noqa: N802
        button = self.parentWidget()
        page = button.objectName() == "tabButton"
        # A popup's main button, ours or the one Qt's colour dialog made.
        main = getattr(button, "main", False) or button.objectName() == "mainButton"
        kind = "page" if page else "main" if main else getattr(button, "focus_kind", "button")
        if tick := isinstance(button, QCheckBox):
            option = QStyleOptionButton()
            button.initStyleOption(option)
            # The style gives the indicator with its margins; the ring stands at its left, in the middle of its height.
            box = QRectF(button.style().subElementRect(QStyle.SubElement.SE_CheckBoxIndicator, option, button))
            body = QRectF(box.x(), box.center().y() - CIRCLE_RING_PX / 2, CIRCLE_RING_PX, CIRCLE_RING_PX)
            radius = CIRCLE_RING_PX / 2
        elif (drawn := getattr(button, "focus_body", None)) is not None:    # one that draws itself knows its shape
            body, radius = drawn()
        else:
            if isinstance(button, BucketToggle):
                kind, body = "fold", QRectF(button.rect())
            else:
                option = QStyleOptionButton()
                option.initFrom(button)
                body = QRectF(button.style().subElementRect(QStyle.SubElement.SE_PushButtonBevel, option, button))
            radius = settings_corner_radius(6.0) if page else _body_radius(button, body.height())
        # Both stand on a chosen fill; a tick's ring never does.
        chosen = not tick and (main or button.isChecked())
        color, halo = (QColor(*part.as_tuple()) for part in get_active_settings_theme().focus_edge(kind, chosen))
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        dots, body = into_device_pixels(painter, body)
        if tick or (kind == "button" and button.width() <= _SMALLEST):
            wide = _ON_RING if tick else _ON_BUTTON
            paint_focus_edge(painter, body, max(_TIGHTEST, radius - wide / 2) * dots, dots, color, halo, 0, wide)
        else:
            paint_focus_edge(painter, body, max(_TIGHTEST, radius - _WITHIN) * dots, dots, color, halo, _WITHIN)
        painter.end()


class KeyboardFocus(QObject):
    """Follows the focus of one window (its parent)."""

    def __init__(self, window: QWidget) -> None:
        super().__init__(window)
        self._by_key = False
        self._stands_on: weakref.ref[QWidget] | None = None     # kept while the window is away, and shown again after it
        self._edge: _Edge | None = None
        window.installEventFilter(self)
        QApplication.instance().focusChanged.connect(self._moved)

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:  # noqa: N802
        kind = event.type()
        if isinstance(watched, QWindow):
            if kind == QEvent.Type.KeyPress:
                self._by_key = self._by_key or event.key() not in _MODIFIERS
            elif kind in _POINTER:
                self._by_key, self._stands_on = False, None
                self._take_off()
        elif kind == QEvent.Type.Show:
            watched.windowHandle().installEventFilter(self)     # what its user does arrives there, whatever has the focus
        elif kind == QEvent.Type.WindowActivate:
            self._by_key = False
        return False

    def _moved(self, _before: QWidget | None, now: QWidget | None) -> None:
        if now is None or now.window() is not self.parent():
            self._take_off()
            return
        if self._stands_on is None or self._stands_on() is not now:
            if self._by_key and isinstance(now, QSlider):
                mark_last_moved_control(now)
            marked = self._by_key and not isinstance(now, WindowButton) and (
                isinstance(now, (QPushButton, BucketToggle))
                or (isinstance(now, QCheckBox) and bool(now.property("circleIndicator"))))
            self._stands_on = weakref.ref(now) if marked else None
        if self._stands_on is None:
            self._take_off()
        else:
            self.stand_on(now)

    def stand_on(self, button: QPushButton | BucketToggle | QCheckBox) -> None:
        self._take_off()
        self._edge = _Edge(button)

    def _take_off(self) -> None:
        edge, self._edge = self._edge, None
        if edge is not None and isValid(edge):                  # it goes with its button
            edge.hide()
            edge.deleteLater()


def show_keyboard_focus(window: QWidget) -> None:
    """Show in ``window`` where the keyboard stands."""
    window._keyboard_focus = KeyboardFocus(window)


__all__ = ["KeyboardFocus", "show_keyboard_focus"]
