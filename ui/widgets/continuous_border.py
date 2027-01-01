"""Seam-free rounded borders for Settings controls.

Qt style sheets draw a rounded border as separate edge and corner segments.
With the translucent border colours most Settings themes use, the overlapping
antialiased ends composite twice and leave bright or dark seams at every join.
Controls here keep an equally wide *transparent* stylesheet border (so padding,
size hints and fills are unchanged) and stroke the border themselves as one
continuous ``QPainterPath``.  See also ``ui/widgets/outlined_button.py``.
"""
from __future__ import annotations

from PySide6.QtCore import QEvent, QRect, QRectF, QSize, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import (
    QListWidget, QStackedWidget, QStyle, QStyleOptionToolButton, QStylePainter, QToolButton, QWidget,
)

from core.settings.surface_borders import settings_corner_radius
from ui.settings_theme import BUCKET_LARGE_PADDING, BUCKET_PADDING
from ui.settings_theme_runtime import get_active_settings_theme
from ui.widgets.material_relief import Relief, lay_panel_relief, lay_raised, lay_relief


def theme_color(token: str) -> QColor:
    return QColor(*get_active_settings_theme().color(token).as_tuple())


def rounded_border_path(bounds: QRectF, width: float, radius: float) -> QPainterPath:
    """The one continuous path whose ``width`` stroke draws ``bounds``' rounded outline fully inside it.

    Shared with the Studio's painted panel frames (``ui/studio/chrome.py``)."""
    inset = width / 2.0
    rect = QRectF(bounds).adjusted(inset, inset, -inset, -inset)
    radius = max(0.0, min(radius - inset, rect.height() / 2.0, rect.width() / 2.0))
    path = QPainterPath()
    path.addRoundedRect(rect, radius, radius)
    return path


def stroke_rounded_border(widget: QWidget, color: QColor, width: float, radius: float,
                          painter: QPainter | None = None) -> None:
    """Stroke ``widget.rect()``'s rounded outline as one path, fully inside the widget."""
    path = rounded_border_path(QRectF(widget.rect()), width, radius)
    own = painter is None
    if own:
        painter = QPainter(widget)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setPen(QPen(color, width))
    painter.setBrush(Qt.BrushStyle.NoBrush)
    painter.drawPath(path)
    if own:
        painter.end()


# Extra room between the arrow and the title, beyond Qt's native layout. The
# windows11 down arrow fills its box, so natively it sat almost against the text.
_BUCKET_TITLE_SHIFT = 1
_BUCKET_LARGE_TITLE_SHIFT = 2


class BucketToggle(QToolButton):
    """The shared collapsible-bucket header with a painted, seam-free border.

    Fill, font and colours stay in the theme QSS (``QToolButton[autoRaise]``),
    whose border is transparent; the state colours are the same bucket tokens.
    The contents follow Qt's own tool-button label layout exactly (the arrow in a
    box ``iconSize.width + 4`` wide by the full content height, the title right
    after it, both shifted when pressed), except that the title sits 1 px
    (normal) or 2 px (large) further from the arrow; the size hint grows by the
    same amount, so nothing clips. ``arrowType`` stays the public state other
    owners read.
    """

    BORDER_WIDTH = 1.5
    #: Headings under each other end at one place, whatever they are called; the large ones stand alone.
    LEAST_WIDTH = 240

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover, True)
        self._words: QWidget | None = None

    def set_words(self, words: QWidget) -> None:
        """What stands beside it while it is closed, and goes where it goes."""
        self._words = words
        self.toggled.connect(lambda _open: self._place_words())
        self._place_words()

    def _place_words(self) -> None:
        if self._words is not None and self._words.parentWidget() is not None:
            self._words.setVisible(not self.isHidden() and not self.isChecked())

    def setVisible(self, visible: bool) -> None:  # noqa: N802
        super().setVisible(visible)
        self._place_words()

    def checkStateSet(self) -> None:  # noqa: N802
        # Another heading closes this one, or a page opens it again, without the signal a click has.
        super().checkStateSet()
        self._place_words()

    def _large(self) -> bool:
        return self.property("bucketSize") == "large"

    def _radius(self) -> float:
        # Same numbers as the root sheet's bucket rules (the fill) so the outline and the fill agree.
        return settings_corner_radius(4.0, 12.0) if self._large() else settings_corner_radius(8.0, 15.0)

    def body_radius(self) -> float:
        """The radius of the header's fill (its shadow is cast from it)."""
        return self._radius()

    def _title_shift(self) -> int:
        return _BUCKET_LARGE_TITLE_SHIFT if self._large() else _BUCKET_TITLE_SHIFT

    def sizeHint(self) -> QSize:  # type: ignore[override]
        # The title is a plain label, never a mnemonic: an ampersand is drawn, so it is measured too.
        metrics = self.fontMetrics()
        literal = metrics.size(0, self.text()).width()
        stripped = metrics.size(int(Qt.TextFlag.TextShowMnemonic), self.text()).width()
        needs = super().sizeHint() + QSize(self._title_shift() + max(0, literal - stripped), 0)
        return needs if self._large() else needs.expandedTo(QSize(self.LEAST_WIDTH, 0))

    def minimumSizeHint(self) -> QSize:  # type: ignore[override]
        return self.sizeHint()  # never elide or clip the title

    def _border_token(self) -> str:
        if self.isChecked():
            return "bucket.open.border"
        return "bucket.closed.hover_border" if self.underMouse() else "bucket.closed.border"

    def paintEvent(self, event) -> None:  # type: ignore[override]
        option = QStyleOptionToolButton()
        self.initStyleOption(option)
        arrow = option.arrowType
        text = option.text
        # Panel only (surface, hover, pressed); the label is laid out below.
        option.arrowType = Qt.ArrowType.NoArrow
        option.features &= ~QStyleOptionToolButton.ToolButtonFeature.Arrow
        option.text = ""
        option.icon = QIcon()
        painter = QStylePainter(self)
        painter.drawComplexControl(QStyle.ComplexControl.CC_ToolButton, option)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        lay_raised(painter, self, QRectF(self.rect()).adjusted(1.0, 1.0, -1.0, -1.0), self._radius() - 1.0,
                   theme_color("bucket.open.surface" if self.isChecked() else "bucket.closed.surface"))

        # The stylesheet's content rect: integer border (Qt rounds 1.5 to 2) and padding.
        vertical, horizontal = BUCKET_LARGE_PADDING if self._large() else BUCKET_PADDING
        border = int(self.BORDER_WIDTH + 0.5)
        content = self.rect().adjusted(border + horizontal, border + vertical,
                                       -(border + horizontal), -(border + vertical))
        if option.state & (QStyle.StateFlag.State_Sunken | QStyle.StateFlag.State_On):
            content.translate(self.style().pixelMetric(QStyle.PixelMetric.PM_ButtonShiftHorizontal, option, self),
                              self.style().pixelMetric(QStyle.PixelMetric.PM_ButtonShiftVertical, option, self))
        if self.isChecked() and self.isEnabled():       # the palette only knows the closed header's text
            option.palette.setColor(self.foregroundRole(), theme_color("bucket.open.text"))
        arrow_box = QRect(content.left(), content.top(), self.iconSize().width() + 4, content.height())
        primitive = {
            Qt.ArrowType.DownArrow: QStyle.PrimitiveElement.PE_IndicatorArrowDown,
            Qt.ArrowType.RightArrow: QStyle.PrimitiveElement.PE_IndicatorArrowRight,
            Qt.ArrowType.UpArrow: QStyle.PrimitiveElement.PE_IndicatorArrowUp,
            Qt.ArrowType.LeftArrow: QStyle.PrimitiveElement.PE_IndicatorArrowLeft,
        }.get(arrow)
        if primitive is not None:
            arrow_option = QStyleOptionToolButton(option)
            arrow_option.rect = arrow_box
            painter.drawPrimitive(primitive, arrow_option)
        title = content.adjusted(arrow_box.width() + self._title_shift(), 0, 0, 0)
        painter.drawItemText(title, int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter),
                             option.palette, self.isEnabled(), text, self.foregroundRole())
        painter.end()
        stroke_rounded_border(self, theme_color(self._border_token()), self.BORDER_WIDTH, self._radius())


class OutlinedListWidget(QListWidget):
    """A Settings list whose rounded frame is painted as one continuous path."""

    BORDER_WIDTH = 1.5
    BASE_RADIUS = 8.0

    @property
    def RADIUS(self) -> float:  # noqa: N802 - the historical public name; now live with Borderless Settings
        return settings_corner_radius(self.BASE_RADIUS)

    def whole_rows(self, natural: int) -> int:
        """How high rows of at least ``natural`` are when whole ones fill the list, which then never ends in a sliver of
        the next. The few pixels that cannot be shared out stay free below the last."""
        margins = self.viewportMargins()
        room = self.viewport().height() + margins.bottom()
        rows = room // max(1, natural)
        height, rest = divmod(room, rows) if rows else (natural, 0)
        if margins.bottom() != rest:
            margins.setBottom(rest)
            self.setViewportMargins(margins)
        return height

    def event(self, event) -> bool:  # type: ignore[override]
        # QAbstractScrollArea paints its own frame from event(), not paintEvent()
        # (paintEvent is the viewport's); stroke after the stylesheet frame pass.
        handled = super().event(event)
        if event.type() == QEvent.Type.Paint:
            stroke_rounded_border(self, theme_color("control.list.border"), self.BORDER_WIDTH, self.RADIUS)
        return handled


CONTENT_BORDER_WIDTH = 1.75
BASE_CONTENT_RADIUS = 8.0


def content_radius() -> float:
    """The content area's (and sidebar's) corner radius: live with Borderless Settings."""
    return settings_corner_radius(BASE_CONTENT_RADIUS)


def paint_content_frame(widget: QWidget, *, veil: bool = False) -> None:
    """The Settings content area's border, and optionally a readability veil.

    Themes paint the content surface fully transparent over Glass/Acrylic, so a
    bright desktop behind the window can wash text out.  The veil is 20% black
    behind light text or 20% white behind dark text, clipped inside the border;
    on glass too clear for that it is what the panels of Settings have
    (``@content.veil``, ``ui/settings_surface_composition.py``).
    """
    painter = QPainter(widget)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    if veil:
        inset = CONTENT_BORDER_WIDTH
        inner = QRectF(widget.rect()).adjusted(inset, inset, -inset, -inset)
        radius = max(0.0, content_radius() - inset)
        path = QPainterPath()
        path.addRoundedRect(inner, radius, radius)
        lay_panel_relief(painter, inner, radius, border=0.0)
        painter.fillPath(path, QColor(*get_active_settings_theme().derived_color("content.veil").as_tuple()))
    stroke_rounded_border(widget, theme_color("panel.border"), CONTENT_BORDER_WIDTH, content_radius(), painter)
    painter.end()


class OutlinedStackedWidget(QStackedWidget):
    """The Settings content area (``#contentArea``) with a seam-free border."""

    def paintEvent(self, event) -> None:  # type: ignore[override]
        super().paintEvent(event)
        paint_content_frame(self)


#: A popup's body in faint relief, over its opaque fill: light from the upper left and a lit upper edge.
POPUP_RELIEF = Relief(edge=.14, sheen=.045)


class PopupSurface(QWidget):
    """The shared popup body: Settings panel semantics, seam-free.

    Fill is the theme's ``popup.container.surface`` (or the role the popup names) at full opacity and the outline is the same ``panel.border``
    stroke the Settings content area paints. A popup is its own window with no native material behind it, so a
    translucent body showed the Settings page through it unblurred (operator, 7 Dec: the pool popup); the combo list
    window is solid for the same reason.
    """

    BASE_RADIUS = 10.0

    @property
    def RADIUS(self) -> float:  # noqa: N802 - historical public name; live with Borderless Settings
        return settings_corner_radius(self.BASE_RADIUS)

    def __init__(self, parent=None, *, fill: str = "popup.container.surface") -> None:
        super().__init__(parent)
        self._fill = fill
        self.setProperty("settingsPanel", True)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)

    def paintEvent(self, _event) -> None:  # type: ignore[override]
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        inset = CONTENT_BORDER_WIDTH / 2.0
        radius = min(self.RADIUS, self.height() / 2.0)
        rect = QRectF(self.rect()).adjusted(inset, inset, -inset, -inset)
        path = QPainterPath()
        path.addRoundedRect(rect, max(0.0, radius - inset), max(0.0, radius - inset))
        fill = QColor(theme_color(self._fill))
        fill.setAlpha(255)
        painter.fillPath(path, fill)
        lay_relief(painter, rect, max(0.0, radius - inset), POPUP_RELIEF, line=1.0,
                   dots=painter.deviceTransform().m11())
        stroke_rounded_border(self, theme_color("panel.border"), CONTENT_BORDER_WIDTH, radius, painter)
        painter.end()
