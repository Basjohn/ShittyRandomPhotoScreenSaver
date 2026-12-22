"""The controls of a Settings page in one state: under the pointer, pressed or disabled (preview process only).

A theme has colours a control only takes while it is used, and nobody can use the picture on the stage. So every control
on the page is told what the pointer and the keyboard would tell it, with the events they send: what it then paints is
its own answer. Undone the same way; a press ends outside its control, which is no click.
"""
from __future__ import annotations

from collections.abc import Callable, Iterable

from PySide6.QtCore import QEvent, QObject, QPoint, QPointF, Qt
from PySide6.QtGui import QEnterEvent, QHoverEvent, QMouseEvent
from PySide6.QtWidgets import (
    QAbstractButton, QAbstractItemView, QAbstractSpinBox, QApplication, QComboBox, QLineEdit, QScrollBar, QSlider,
    QStyle, QStyleOptionSlider, QStyleOptionSpinBox, QWidget,
)
import shiboken6

from ui.studio.appearance.preview_views import DISABLED, HOVER, PRESSED, REST
from ui.tabs.shared_styles import mark_last_moved_control
from ui.widgets.segmented_choice import SegmentedChoice

_CONTROLS = (QAbstractButton, QAbstractItemView, QAbstractSpinBox, QComboBox, QLineEdit, QSlider, SegmentedChoice)
#: What a control with a field in it is made of is not a control of its own.
_WHOLE = (QAbstractSpinBox, QComboBox, QLineEdit)
_FIELDS = (QLineEdit, QAbstractSpinBox)
_OUTSIDE = QPointF(-1.0, -1.0)


def _controls(root: QWidget) -> list[QWidget]:
    return [widget for widget in root.findChildren(QWidget)
            if isinstance(widget, _CONTROLS) and not isinstance(widget, QScrollBar)
            and not isinstance(widget.parentWidget(), _WHOLE) and widget.isVisibleTo(root)]


def _target(control: QWidget) -> tuple[QWidget, QPointF]:
    """What the pointer would be over in ``control``, and where: a slider's handle, a field's upper arrow, a list's second
    row, an unchosen segment; else the middle."""
    style = control.style()
    if isinstance(control, QAbstractItemView):
        under = control.viewport()
        first = control.indexAt(under.rect().topLeft() + QPoint(4, 4)).row()
        return under, QPointF(control.visualRect(control.model().index(first + 1, 0)).center())
    if isinstance(control, SegmentedChoice):
        each = control.width() / max(1, len(control.values()))
        at = (control.values().index(control.value()) + 1) % max(1, len(control.values()))
        return control, QPointF((at + 0.5) * each, control.height() / 2)
    if isinstance(control, QSlider):
        option = QStyleOptionSlider()
        control.initStyleOption(option)
        part, handle = QStyle.ComplexControl.CC_Slider, QStyle.SubControl.SC_SliderHandle
        return control, QPointF(style.subControlRect(part, option, handle, control).center())
    if isinstance(control, QAbstractSpinBox):
        option = QStyleOptionSpinBox()
        control.initStyleOption(option)
        part, arrow = QStyle.ComplexControl.CC_SpinBox, QStyle.SubControl.SC_SpinBoxUp
        return control, QPointF(style.subControlRect(part, option, arrow, control).center())
    return control, QPointF(control.rect().center())


class _HeldArrow(QObject):
    """A field's arrow held down counts on by itself. This one is held for its looks: the clock that would is stopped."""

    def eventFilter(self, field, event) -> bool:  # noqa: N802 - Qt override
        if event.type() != QEvent.Type.Timer:
            return False
        field.killTimer(event.timerId())
        return True


class ControlStates:
    """Puts what is on the stage in a state, and back."""

    def __init__(self) -> None:
        self._back: list[Callable[[], None]] = []
        self._held = _HeldArrow()

    def dress(self, window: QWidget, page: QWidget, guests: Iterable[QWidget], state: str) -> None:
        """``window``: with its bars, which no setting disables. ``page``: the shown one. ``guests``: windows over it."""
        self.undress()
        sliders = [control for control in _controls(page) if isinstance(control, QSlider)]
        mark_last_moved_control(sliders[0] if len(sliders) > 1 else None)       # as after any use of the page
        if state == REST:
            return
        if state == DISABLED:
            for root in (page, *guests):
                self._disable(root)
            return
        for root in (window, *guests):
            self._undo(root, lambda root=root: self._leave_focus(root))     # the last undone: a press takes the focus
            for control in _controls(root):
                if control.isEnabledTo(root):
                    self._hover(control)
                    if state == PRESSED:
                        self._press(control)
        if state == PRESSED:
            self._focus(page)

    def undress(self) -> None:
        while self._back:
            self._back.pop()()

    def _undo(self, widget: QWidget, back: Callable[[], None]) -> None:
        self._back.append(lambda: back() if shiboken6.isValid(widget) else None)

    def _disable(self, root: QWidget) -> None:
        root.setEnabled(False)
        self._undo(root, lambda: root.setEnabled(True))

    def _hover(self, control: QWidget) -> None:
        under, at = _target(control)
        send = QApplication.sendEvent
        there = QPointF(under.mapToGlobal(at))
        under.setAttribute(Qt.WidgetAttribute.WA_UnderMouse, True)
        send(under, QEnterEvent(at, at, there))
        hovers = under.testAttribute(Qt.WidgetAttribute.WA_Hover)
        if hovers:
            send(under, QHoverEvent(QEvent.Type.HoverEnter, at, there, _OUTSIDE))
            send(under, QHoverEvent(QEvent.Type.HoverMove, at, there, at))
        if under.hasMouseTracking():
            none = Qt.MouseButton.NoButton
            send(under, QMouseEvent(QEvent.Type.MouseMove, at, there, none, none, Qt.KeyboardModifier.NoModifier))

        def leave() -> None:
            under.setAttribute(Qt.WidgetAttribute.WA_UnderMouse, False)
            send(under, QEvent(QEvent.Type.Leave))
            if hovers:
                send(under, QHoverEvent(QEvent.Type.HoverLeave, _OUTSIDE, _OUTSIDE, at))
        self._undo(under, leave)

    def _press(self, control: QWidget) -> None:
        if isinstance(control, (QAbstractItemView, QComboBox, QLineEdit)):
            return                                          # a press opens or selects something there: no state of its own
        if isinstance(control, QAbstractButton):
            control.setDown(True)                           # what a press does to it, without painting it on the spot
            self._undo(control, lambda: control.setDown(False))
            return
        under, at = _target(control)
        left, none = Qt.MouseButton.LeftButton, Qt.MouseButton.NoButton
        plain = Qt.KeyboardModifier.NoModifier
        if isinstance(control, QAbstractSpinBox):
            self._hold_still(control)
        QApplication.sendEvent(under, QMouseEvent(QEvent.Type.MouseButtonPress, at, QPointF(under.mapToGlobal(at)), left,
                                                  left, plain))
        outside = QPointF(under.mapToGlobal(_OUTSIDE))
        self._undo(under, lambda: QApplication.sendEvent(
            under, QMouseEvent(QEvent.Type.MouseButtonRelease, _OUTSIDE, outside, left, none, plain)))

    def _hold_still(self, field: QAbstractSpinBox) -> None:
        """A press on a field's arrow counts one step at once, and more after a while: here none. It leaves the number
        selected."""
        step = field.singleStep()
        field.setSingleStep(0)
        field.installEventFilter(self._held)

        def back() -> None:
            field.removeEventFilter(self._held)
            field.setSingleStep(step)
            field.lineEdit().deselect()
        self._undo(field, back)

    def _focus(self, page: QWidget) -> None:
        """The page's first field is the one being typed in."""
        field = next((control for control in _controls(page) if isinstance(control, _FIELDS) and control.isEnabled()), None)
        if field is None:
            return
        field.setFocus(Qt.FocusReason.MouseFocusReason)     # one that selects nothing in it

    @staticmethod
    def _leave_focus(root: QWidget) -> None:
        focused = root.focusWidget()
        if focused is not None:
            focused.clearFocus()


__all__ = ["ControlStates", "DISABLED", "HOVER", "PRESSED", "REST"]
