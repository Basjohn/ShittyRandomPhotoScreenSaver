"""Central Settings drop-shadow rendering for controls, text, buttons and frames.

Shadow *values* come from the semantic Settings theme.  This module continues
owning the proven QWidget rendering mechanisms and widget classification.
"""
from __future__ import annotations

import math
import re
import weakref
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field, replace
from functools import lru_cache
from typing import Optional, Sequence, Tuple, Type

from PySide6.QtCore import QObject, QPoint, QPointF, QEvent, QRectF, QTimer, Qt, QSize
from PySide6.QtGui import QColor, QFont, QFontInfo, QFontMetricsF, QImage, QPainter, QPainterPath, QTransform
from PySide6.QtWidgets import (
    QAbstractButton,
    QAbstractSpinBox,
    QCheckBox,
    QComboBox,
    QGraphicsDropShadowEffect,
    QGraphicsEffect,
    QGroupBox,
    QLabel,
    QLineEdit,
    QPushButton,
    QStyle,
    QStyleOptionButton,
    QStyleOptionComboBox,
    QStyleOptionGroupBox,
    QToolButton,
    QWidget,
)

from shiboken6 import isValid

from ui.layout_reading import holder_of
from ui.settings_theme_runtime import (
    get_active_settings_theme,
    subscribe_settings_theme,
)
from ui.settings_theme_spec import SettingsThemeSpec
from ui.settings_unseen import restyle_when_shown, seen_widgets
from ui.widgets.material_relief import lay_panel_relief
from ui.widgets.weak_widget_slot import WeakWidgetSlot


def _active_input_style():
    """Return the currently active semantic input shadow."""

    return get_active_settings_theme().shadow("input.spin_combo")


@dataclass(slots=True)
class ShadowConfig:
    """One bounded renderer-facing widget-shadow style.

    Default construction remains compatible with provisional input shadows,
    but those defaults are resolved from the active theme at construction time
    rather than being frozen when this module is imported.
    """

    blur_radius: float = field(
        default_factory=lambda: _active_input_style().blur_radius
    )
    offset: QPointF = field(
        default_factory=lambda: QPointF(
            _active_input_style().offset_x,
            _active_input_style().offset_y,
        )
    )
    color: QColor = field(
        default_factory=lambda: QColor(*_active_input_style().color.as_tuple())
    )
    disabled_alpha_scale: float = field(
        default_factory=lambda: _active_input_style().disabled_alpha_scale
    )
    #: Words on clear glass: a tight shadow of this colour around them, in place of the cast one.
    halo: QColor | None = None
    #: Words that cast nothing on other glass: a panel's title, the small lines between the panels.
    halo_only: bool = False


def _theme_shadow_config(
    token: str,
    theme: SettingsThemeSpec | None = None,
) -> ShadowConfig:
    """Adapt one semantic theme shadow into the existing QWidget renderer type."""

    resolved_theme = theme or get_active_settings_theme()
    style = resolved_theme.shadow(token)
    halo = resolved_theme.derived_color("text.halo") if token.startswith("text.") else None
    return ShadowConfig(
        halo=QColor(*halo.as_tuple()) if halo is not None and halo.a else None,
        blur_radius=style.blur_radius,
        offset=QPointF(style.offset_x, style.offset_y),
        color=QColor(*style.color.as_tuple()),
        disabled_alpha_scale=style.disabled_alpha_scale,
    )


# These names remain stable renderer vocabulary for the rest of this module.
# Their values are replaced atomically whenever the active ThemeSpec changes.
SPIN_COMBO_SHADOW: ShadowConfig
PILL_BUTTON_SHADOW: ShadowConfig
NAV_TAB_SHADOW: ShadowConfig
BUCKET_CLOSED_SHADOW: ShadowConfig
BUCKET_OPEN_SHADOW: ShadowConfig
SECTION_TEXT_SHADOW: ShadowConfig
NAV_ICON_SHADOW: ShadowConfig
PAGE_TEXT_SHADOW: ShadowConfig
TITLE_TEXT_SHADOW: ShadowConfig
SHELL_PANEL_SHADOW: ShadowConfig
GROUP_FRAME_SHADOW: ShadowConfig


def _install_theme_shadow_configs(theme: SettingsThemeSpec) -> None:
    """Replace renderer-facing shadow configs from one resolved ThemeSpec."""

    global SPIN_COMBO_SHADOW
    global PILL_BUTTON_SHADOW
    global NAV_TAB_SHADOW
    global BUCKET_CLOSED_SHADOW
    global BUCKET_OPEN_SHADOW
    global SECTION_TEXT_SHADOW
    global NAV_ICON_SHADOW
    global PAGE_TEXT_SHADOW
    global TITLE_TEXT_SHADOW
    global SHELL_PANEL_SHADOW
    global GROUP_FRAME_SHADOW

    SPIN_COMBO_SHADOW = _theme_shadow_config("input.spin_combo", theme)

    # Entry boxes deliberately share the same crisp input cast as combo/spin
    # shells. There is no separate blurred line-edit visual authority anymore.

    PILL_BUTTON_SHADOW = _theme_shadow_config("button.pill", theme)

    # Main left-nav tabs are translucent; the renderer still uses the proven
    # outside-only body cast rather than an alpha-following graphics effect.
    NAV_TAB_SHADOW = _theme_shadow_config("navigation.tab", theme)

    BUCKET_CLOSED_SHADOW = _theme_shadow_config("bucket.closed", theme)
    BUCKET_OPEN_SHADOW = _theme_shadow_config("bucket.open", theme)
    SECTION_TEXT_SHADOW = _theme_shadow_config("text.section", theme)
    NAV_ICON_SHADOW = SECTION_TEXT_SHADOW
    PAGE_TEXT_SHADOW = _theme_shadow_config("text.page", theme)
    TITLE_TEXT_SHADOW = _theme_shadow_config("text.title", theme)
    SHELL_PANEL_SHADOW = _theme_shadow_config("shell.panel", theme)
    GROUP_FRAME_SHADOW = _theme_shadow_config("panel.group", theme)


_install_theme_shadow_configs(get_active_settings_theme())


# Settings roots that have actually used this renderer. Weak references keep
# the runtime theme authority from extending any dialog/widget lifetime.
_THEMED_ROOT_REFS: list[weakref.ReferenceType[QWidget]] = []


_RADIUS_RE = re.compile(r"border-radius\s*:\s*([0-9]+(?:\.[0-9]+)?)px", re.IGNORECASE)
_SHADOW_PAD = 2.0


def fill_band(widget: QWidget) -> float:
    """How far a style-sheet fill sits inside its widget's rectangle, in logical px (0 while bordered).

    A style sheet fills only to the middle of a border whose colour is not opaque, and Borderless Settings projects
    every decorative border to transparent: the fill then ends half the (whole-pixel) border width inside the
    widget's rectangle, on a radius smaller by the same amount, and that band is left unpainted. A cast that falls
    from the full rectangle then parts from the fill by a ring of bare backdrop, and the cast reads as a second box
    beside the control. Bordered, the painted stroke covers the band and the cast touches the control."""
    from core.settings.surface_borders import settings_borderless
    if not settings_borderless():
        return 0.0
    try:
        width = widget.style().pixelMetric(QStyle.PixelMetric.PM_DefaultFrameWidth, None, widget)
    except RuntimeError:
        return 0.0
    return min(4.0, max(0.0, width / 2.0))


def visible_body(widget: QWidget) -> QRectF:
    """The rectangle the widget's visible fill occupies: its rect less the style sheet's own margins.

    A combo's style sheet may keep a margin round its frame (Settings' own did until 23 Dec), so the widget is taller
    than the pill that is drawn. A cast taken from the widget's rect then fell from a pill that is not there: it began
    that margin below the visible body, a bare gap and a second box. The cast falls from what is visible."""
    rect = QRectF(widget.rect())
    if isinstance(widget, QComboBox):
        option = QStyleOptionComboBox()
        option.initFrom(widget)
        option.rect = widget.rect()
        frame = widget.style().subControlRect(
            QStyle.ComplexControl.CC_ComboBox, option, QStyle.SubControl.SC_ComboBoxFrame, widget)
        if frame.isValid() and not frame.isEmpty():
            return QRectF(frame)
    return rect


def fitted_cast_path(base_rect: QRectF, radius: float, offset: QPointF, band: float = 0.0) -> QPainterPath:
    """The exposed part of a hard cast shadow, the same cast bordered or borderless.

    The shadow is always the full rectangle's outline moved by ``offset`` (so its offset, size and far edge are the
    same in both modes); what it is cut by is the control's *visible* body, which is ``band`` in from the rectangle
    while borderless (see ``fill_band``). The cast then runs right up to the fill with no bare ring between.

    Kept, like ``cast_shadow_path``'s: every control asks for the same one at each paint. Nobody changes what it gets."""
    return _fitted_cast_path(base_rect.getRect(), radius, offset.toTuple(), band)


@lru_cache(maxsize=512)
def _fitted_cast_path(rect: tuple[float, float, float, float], radius: float, by: tuple[float, float],
                      band: float) -> QPainterPath:
    base_rect, offset = QRectF(*rect), QPointF(*by)
    if band <= 0.0:
        return cast_shadow_path(base_rect, radius, offset)
    inner = base_rect.adjusted(band, band, -band, -band)
    if inner.width() <= 0.0 or inner.height() <= 0.0:
        return cast_shadow_path(base_rect, radius, offset)
    shadow = QPainterPath()
    shadow.addRoundedRect(QRectF(base_rect).translated(offset), radius, radius)
    body = QPainterPath()
    body.addRoundedRect(inner, max(0.0, radius - band), max(0.0, radius - band))
    return shadow.subtracted(body)


@lru_cache(maxsize=512)
def _grown_cast_path(rect: tuple[float, float, float, float], radius: float, by: tuple[float, float], band: float,
                     grow: float) -> QPainterPath:
    """One step of a soft cast: ``grow`` larger all round, and still nothing of it on the visible body."""
    base, body = QRectF(*rect), QPainterPath()
    body.addRoundedRect(base.adjusted(band, band, -band, -band), max(0.0, radius - band), max(0.0, radius - band))
    grown = _fitted_cast_path(base.adjusted(-grow, -grow, grow, grow).getRect(), radius + grow, by, band)
    return grown.subtracted(body)


def _corner(radius: float) -> float:
    """A cast shadow's body radius: rounder while Borderless Settings is on (the one source in surface_borders)."""
    from core.settings.surface_borders import settings_corner_radius
    return settings_corner_radius(radius)


def _body_radius(widget: QWidget, height: float) -> float:
    """The corner radius of the widget's visible body (its fill), which is the shape its shadow is cast from.

    A field has the radius its shared style sheet draws (``shared_styles.field_radius_px``, the one source); one the
    shared sheets do not style is a pill. A bucket header knows its own radius. Any other control reads the ``border-radius`` its own
    stylesheet gives it (the shared button styles all set one) and otherwise has the root button radius. Never more
    than half the height, as the stylesheet itself cannot draw one."""
    from core.settings.surface_borders import settings_corner_radius
    if isinstance(widget, (QLineEdit, QAbstractSpinBox, QComboBox)):
        from ui.tabs.shared_styles import field_radius_px
        styled = field_radius_px(widget)
        return height / 2.0 if styled is None else min(styled, height / 2.0)
    radius = None
    bucket_radius = getattr(widget, "body_radius", None)
    if callable(bucket_radius):
        radius = float(bucket_radius())
    else:
        matches = _RADIUS_RE.findall(widget.styleSheet() or "")
        if matches:
            radius = float(matches[0])
    if radius is None:
        radius = settings_corner_radius(8.0)
    return max(0.0, min(radius, height / 2.0))


class _BodyShadowEffect(QGraphicsEffect):
    """A control's drop shadow cast from its *body* (the rounded fill) and nothing else.

    ``QGraphicsDropShadowEffect`` casts the whole painted widget: with a translucent fill (every light theme's
    fields and buttons) the shadow of the placeholder or label text was seen through the fill as a second, offset
    copy of the text and of the box. This effect paints only the exposed part of the body's cast (the body moved by
    the offset, minus the body itself: the same outside-only convention as the panel and tab casts), then the
    widget as it is. Blur is approximated by a few widening, fainter layers of the same outline."""

    def __init__(self, widget: QWidget) -> None:
        super().__init__(widget)
        self._widget_ref = weakref.ref(widget)
        self._blur = 0.0
        self._offset = QPointF(0.0, 0.0)
        self._color = QColor(0, 0, 0, 0)

    def configure(self, blur: float, offset: QPointF, color: QColor) -> None:
        if blur == self._blur and offset == self._offset and color == self._color:
            return
        self._blur, self._offset, self._color = blur, QPointF(offset), QColor(color)
        self.updateBoundingRect()
        self.update()

    def boundingRectFor(self, rect: QRectF) -> QRectF:  # noqa: N802
        reach = self._blur + _SHADOW_PAD
        return rect.united(rect.translated(self._offset)).adjusted(-reach, -reach, reach, reach)

    def draw(self, painter: QPainter) -> None:
        widget = self._widget_ref()
        if widget is not None and self._color.alpha() > 0:
            base = visible_body(widget)
            radius = _body_radius(widget, base.height())
            band = fill_band(widget)
            painter.save()
            painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
            steps = max(1, min(6, int(math.ceil(self._blur / 2.0))))
            for step in range(steps, 0, -1):
                grow = self._blur * step / steps if self._blur > 0 else 0.0
                color = QColor(self._color)
                color.setAlpha(max(1, int(round(self._color.alpha() / steps))))
                painter.fillPath(_grown_cast_path(base.getRect(), radius, self._offset.toTuple(), band, grow), color)
            painter.restore()
        if widget is None or not (_rendering_window or _inside_another_effect(widget)):
            self.drawSource(painter)            # exact: the control's own painting, unchanged
            return
        # Through a painter Qt shares between widgets (inside another effect, such as a StyledPopup's body, or under
        # render_window) drawSource() renders the widget with its offset applied twice, so a popup's pills and combo were
        # drawn displaced or not at all while their casts stayed in place (operator, 7 Dec). There the control is drawn
        # as Qt's own effects draw their source: its device-coordinate pixmap under an identity transform.
        offset = QPoint()
        source = self.sourcePixmap(Qt.CoordinateSystem.DeviceCoordinates, offset, QGraphicsEffect.PixmapPadMode.NoPad)
        if not source.isNull():
            painter.save()
            painter.setWorldTransform(QTransform())
            painter.drawPixmap(offset, source)
            painter.restore()


_rendering_window = False


def render_window(window: QWidget, target: QImage) -> None:
    """Draw ``window`` into ``target`` at the image's own scale (its device pixel ratio), controls in their places.

    ``QWidget.render`` hands every widget one painter, which Qt's effect source then moves twice; ``QWidget.grab`` has no
    such painter, and no scale but the screen's.

    Below 1:1 the window is drawn some whole number of times larger and shrunk: Qt's own drop shadow gives only the share
    of its picture the ratio says its colour there, and the rest of it stayed as light as what casts it."""
    global _rendering_window
    ratio = target.devicePixelRatio()
    times = math.ceil(1.0 / ratio)
    drawn = target
    if times > 1:
        drawn = QImage(target.size() * times, target.format())
        drawn.fill(0)
        drawn.setDevicePixelRatio(ratio * times)
    _rendering_window = True
    try:
        window.render(drawn)
    finally:
        _rendering_window = False
    if drawn is not target:
        painter = QPainter(target)
        drawn.setDevicePixelRatio(ratio)
        size = drawn.size() / times
        shrunk = drawn.scaled(size, Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.SmoothTransformation)
        painter.drawImage(QPoint(0, 0), shrunk)
        painter.end()


def _inside_another_effect(widget: QWidget) -> bool:
    """Whether an ancestor in the same window paints through a graphics effect (the nested case)."""
    parent = widget.parentWidget()
    while parent is not None:
        if parent.graphicsEffect() is not None:
            return True
        if parent.isWindow():
            return False
        parent = parent.parentWidget()
    return False


class _ControlShadowHelper(QObject):
    """Own the shadow effect attached to one widget: the body-only cast, or (silhouette) the whole painting."""

    _widget = WeakWidgetSlot()

    def __init__(
        self,
        widget: QWidget,
        config: ShadowConfig,
        *,
        checked_config: ShadowConfig | None = None,
        silhouette: bool = False,
    ) -> None:
        super().__init__(widget)
        self._widget = widget
        self._config = config
        self._checked_config = checked_config
        self._silhouette = silhouette
        self._effect = QGraphicsDropShadowEffect(widget) if silhouette else _BodyShadowEffect(widget)
        self._toggled_connected = False
        widget.installEventFilter(self)
        self._ensure_toggle_connection()
        self._apply()

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:  # type: ignore[override]
        # A late Qt event can reach this override after Python-side teardown has
        # cleared the tracked widget (terminal Exit / Settings teardown). Read the
        # target through a guarded local reference and tolerate an already-invalid
        # widget so the override can never raise during retirement.
        target = getattr(self, "_widget", None)
        if target is None:
            return super().eventFilter(watched, event)
        if watched is target:
            etype = event.type()
            if etype in (
                QEvent.Type.EnabledChange,
                QEvent.Type.StyleChange,
                QEvent.Type.UpdateRequest,
            ):
                self._apply()
            elif etype == QEvent.Type.Destroy:
                try:
                    target.removeEventFilter(self)
                except RuntimeError:
                    pass
        return super().eventFilter(watched, event)

    def reconfigure(
        self,
        config: ShadowConfig,
        *,
        checked_config: ShadowConfig | None = None,
    ) -> None:
        """Replace an early/provisional policy with the central Settings one."""

        self._config = config
        self._checked_config = checked_config
        self._ensure_toggle_connection()
        self._apply()

    def _ensure_toggle_connection(self) -> None:
        widget = self._widget
        if (
            self._checked_config is not None
            and isinstance(widget, QAbstractButton)
            and not self._toggled_connected
        ):
            widget.toggled.connect(self._apply)
            self._toggled_connected = True

    def _active_config(self, widget: QWidget) -> ShadowConfig:
        if (
            self._checked_config is not None
            and isinstance(widget, QAbstractButton)
            and widget.isChecked()
        ):
            return self._checked_config
        return self._config

    def _apply(self, *_args) -> None:
        widget = self._widget
        if widget is None:
            return
        config = self._active_config(widget)
        color = QColor(config.color)
        if not widget.isEnabled():
            color.setAlpha(int(color.alpha() * config.disabled_alpha_scale))
        blur = max(0.0, float(config.blur_radius))
        if self._silhouette:
            tight = config.halo is not None
            if tight:           # as strong beside the sidebar's words as their own ring
                color = QColor(config.halo)
                color.setAlphaF(color.alphaF() * _SILHOUETTE_HALO * (1.0 if widget.isEnabled() else config.disabled_alpha_scale))
            self._effect.setBlurRadius(5.0 if tight else blur)
            self._effect.setOffset(QPointF(0.0, .5) if tight else config.offset)
            self._effect.setColor(color)
        else:
            self._effect.configure(blur, config.offset, color)
        if widget.graphicsEffect() is not self._effect:
            widget.setGraphicsEffect(self._effect)


def attach_control_shadow(
    widget: QWidget,
    config: Optional[ShadowConfig] = None,
    *,
    checked_config: ShadowConfig | None = None,
    replace_existing: bool = False,
    silhouette: bool = False,
) -> None:
    """Attach one owned shadow, optionally replacing an early owned policy.

    The shadow is cast from the widget's body only; ``silhouette`` (an icon, which is all shape) casts the whole
    painting instead.

    Custom combo controls attach during construction. The Settings post-pass
    therefore needs ``replace_existing=True`` to normalize any early helper to
    the central spin/combo policy instead of preserving stale old defaults.
    """

    cfg = config or SPIN_COMBO_SHADOW
    existing = getattr(widget, "_control_shadow_helper", None)
    if isinstance(existing, _ControlShadowHelper):
        if replace_existing:
            existing.reconfigure(cfg, checked_config=checked_config)
        return

    helper = _ControlShadowHelper(widget, cfg, checked_config=checked_config, silhouette=silhouette)
    setattr(widget, "_control_shadow_helper", helper)


def follow_checked_state(widget: QWidget) -> None:
    """``widget`` was checked or unchecked without its ``toggled``: its shadow becomes the one of that state."""

    helper = getattr(widget, "_control_shadow_helper", None)
    if isinstance(helper, _ControlShadowHelper):
        helper._apply()


class _HardShadowHelper(QObject):
    """Track a widget with a sibling that paints its hard shadow; the widget itself stays untouched."""

    owner = WeakWidgetSlot()
    _OVERLAY: Type[QWidget]
    #: What moves, shows or restyles the shadow with its widget.
    _FOLLOWED = (
        QEvent.Type.Move,
        QEvent.Type.Resize,
        QEvent.Type.Show,
        QEvent.Type.Hide,
        QEvent.Type.EnabledChange,
        QEvent.Type.StyleChange,
    )

    def __init__(self, owner: QWidget, config: ShadowConfig) -> None:
        super().__init__(owner)
        self.owner = owner
        self.config = config
        self.overlay: QWidget | None = None
        owner.installEventFilter(self)
        self._sync()

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:  # type: ignore[override]
        if watched is self.owner:
            etype = event.type()
            if etype in self._FOLLOWED:
                self._sync()
        return super().eventFilter(watched, event)

    def before(self) -> int:
        """How far the overlay begins above and to the left of its widget."""
        return 0

    def _ensure_overlay_parent(self, owner: QWidget) -> None:
        parent = owner.parentWidget()
        if parent is None:
            if self.overlay is not None:
                self.overlay.hide()
            return
        if self.overlay is None:
            self.overlay = self._OVERLAY(self, parent)
            # It is the parent's child, not the widget's: without this it stayed behind, with its picture.
            owner.destroyed.connect(self.overlay.hide)
            owner.destroyed.connect(self.overlay.deleteLater)
        elif self.overlay.parentWidget() is not parent:
            self.overlay.setParent(parent)

    def _sync(self) -> None:
        owner = self.owner
        if owner is None:
            return
        self._ensure_overlay_parent(owner)
        overlay = self.overlay
        if overlay is None:
            return
        offset = self.config.offset
        before = self.before()
        pad_x = max(before, int(math.ceil(max(0.0, float(offset.x())))) + 2)
        pad_y = max(before, int(math.ceil(max(0.0, float(offset.y())))) + 2)
        geom = owner.geometry()
        overlay.setGeometry(geom.x() - before, geom.y() - before, geom.width() + pad_x + before,
                            geom.height() + pad_y + before)
        overlay.setVisible(not owner.isHidden())
        # Keep the shadow behind the source even when a hidden/lazy widget is
        # shown and Qt rebuilds child z-order.
        overlay.stackUnder(owner)
        overlay.update()


class _TextShadowOverlay(QWidget):
    """Paint one hard antialiased text shadow without rasterizing the source QLabel."""

    def __init__(self, helper: "_TextShadowHelper", parent: QWidget) -> None:
        super().__init__(parent)
        self._helper = helper
        self._kept: tuple[tuple, QImage] | None = None
        self.setProperty("settingsShadowInternal", True)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setStyleSheet("background: transparent; border: none;")

    def paintEvent(self, event) -> None:  # noqa: N802
        del event
        helper = self._helper
        owner = helper.owner
        if owner is None or owner.isHidden():
            return
        halo = helper.config.halo
        text, text_rect, flags = _drawn_words(owner)
        if not text or halo is None and helper.config.halo_only:
            return
        color = QColor(helper.config.color)
        if not owner.isEnabled():
            color.setAlpha(int(color.alpha() * helper.config.disabled_alpha_scale))

        painter = QPainter(self)
        if halo is not None:
            text_rect.translate(helper.before(), helper.before())
            tick = _tick_rect(owner)
            if (isinstance(owner, QLabel) and helper.config.halo_only
                    and QFontInfo(owner.font()).pixelSize() < _SMALL_WORDS):
                strip = QFontMetricsF(owner.font()).boundingRect(text_rect, flags, text)
                strip.adjust(-_STRIP_X, -_STRIP_Y, _STRIP_X, _STRIP_Y)
                path = QPainterPath()
                radius = min(_corner(8.0), strip.height() / 2)
                path.addRoundedRect(strip, radius, radius)
                painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
                painter.fillPath(path, QColor(*get_active_settings_theme().color("panel.group.surface").as_tuple()))
                painter.end()
                return
            strength = halo.alphaF() * (1.0 if owner.isEnabled() else helper.config.disabled_alpha_scale)
            painter.drawImage(0, 0, self._ringed(text, text_rect, flags, owner.font(), halo, strength,
                                                 None if tick is None else tick.translated(helper.before(), helper.before())))
            painter.end()
            return
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)
        painter.setFont(owner.font())
        painter.setPen(color)
        painter.drawText(text_rect.translated(helper.config.offset), flags, text)
        painter.end()

    def _ringed(self, text: str, rect: QRectF, flags: int, font: QFont, halo: QColor, strength: float,
                tick: QRectF | None) -> QImage:
        """The tight shadow of these words, drawn once: the glass behind them repaints them far more often than they change."""
        dots = self.devicePixelRatioF()
        made_of = (text, rect.getRect(), flags, font.key(), halo.rgb(), strength, dots, self.width(), self.height(),
                   None if tick is None else tick.getRect())
        if self._kept is None or self._kept[0] != made_of:
            image = QImage(math.ceil(self.width() * dots), math.ceil(self.height() * dots),
                           QImage.Format.Format_ARGB32_Premultiplied)
            image.setDevicePixelRatio(dots)
            image.fill(0)
            painter = QPainter(image)
            painter.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)
            painter.setFont(font)
            for reach, share in _TEXT_HALO:
                ring = QColor(halo)
                ring.setAlphaF(share * strength)
                painter.setPen(ring)
                for x, y in _ALL_AROUND:
                    painter.drawText(rect.translated(x * reach, y * reach), flags, text)
            if tick is not None:
                painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
                painter.setPen(Qt.PenStyle.NoPen)
                for reach, share in _TICK_HALO:
                    ring = QColor(halo)
                    ring.setAlphaF(share * strength)
                    painter.setBrush(ring)
                    painter.drawEllipse(tick.adjusted(-reach, -reach, reach, reach))
            painter.end()
            self._kept = (made_of, image)
        return self._kept[1]


#: (how far from a word, how strong) of each ring of its tight shadow, and the places of a ring.
_TEXT_HALO = ((2.0, .08), (1.0, .20))
#: Around and behind a round tick: as dark as the words' at its edge.
_TICK_HALO = ((2.4, .12), (1.7, .20), (1.0, .30))
_TICK_ROOM = (0.0, 6.0, 12.0, 6.0)      # what the style sheet keeps free around it (``_build_circle_checkbox_style``)
#: Smaller words than this (pixels) get a strip of the panels' own glass: a ring would smudge every letter.
_SMALL_WORDS = 13
#: An icon's, which is one blur and not two rings.
_SILHOUETTE_HALO = 200 / 255
_STRIP_X, _STRIP_Y = 8.0, 4.0
_ALL_AROUND = ((1, 0), (-1, 0), (0, 1), (0, -1), (.7, .7), (-.7, .7), (.7, -.7), (-.7, -.7))


def _tick_rect(owner: QWidget) -> QRectF | None:
    if not isinstance(owner, QCheckBox):
        return None
    option = QStyleOptionButton()
    owner.initStyleOption(option)
    rect = QRectF(owner.style().subElementRect(QStyle.SubElement.SE_CheckBoxIndicator, option, owner))
    left, top, right, bottom = _TICK_ROOM
    if rect.width() < 2 * (left + right):               # a tick of another style, which keeps no room of its own
        return rect
    return rect.adjusted(left, top, -right, -bottom)


def _drawn_words(owner: QWidget) -> tuple[str, QRectF, int]:
    """What ``owner`` writes on the glass, and where Qt draws it."""
    if isinstance(owner, QGroupBox):
        option = QStyleOptionGroupBox()
        owner.initStyleOption(option)
        rect = owner.style().subControlRect(QStyle.ComplexControl.CC_GroupBox, option,
                                            QStyle.SubControl.SC_GroupBoxLabel, owner)
        # Qt centres the words in this rectangle made as wide as they are with a space behind them.
        metrics, mnemonic = owner.fontMetrics(), Qt.TextFlag.TextShowMnemonic
        rect.setSize(rect.size().expandedTo(QSize(metrics.size(mnemonic, owner.title() + " ").width(), metrics.height())))
        return owner.title(), QRectF(rect), int(Qt.AlignmentFlag.AlignCenter | mnemonic)
    if isinstance(owner, QCheckBox):
        option = QStyleOptionButton()
        owner.initStyleOption(option)
        rect = owner.style().subElementRect(QStyle.SubElement.SE_CheckBoxContents, option, owner)
        return owner.text(), QRectF(rect), int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter
                                               | Qt.TextFlag.TextShowMnemonic)
    text_rect = QRectF(owner.contentsRect())
    margin = max(0, int(owner.margin()))
    if margin:
        text_rect.adjust(margin, margin, -margin, -margin)
    # QLabel's contents rect already includes stylesheet padding, including the title bar's inset. Applying it again
    # displaces the shadow glyphs. Its independent indent still applies inside that rect. Negative indent is QLabel's
    # documented half-x-width when it has a frame.
    indent = owner.indent()
    if indent < 0:
        indent = owner.fontMetrics().horizontalAdvance("x") // 2 if owner.frameWidth() > 0 else 0
    alignment = QStyle.visualAlignment(owner.layoutDirection(), owner.alignment())
    if alignment & Qt.AlignmentFlag.AlignLeft:
        text_rect.adjust(indent, 0, 0, 0)
    elif alignment & Qt.AlignmentFlag.AlignRight:
        text_rect.adjust(0, 0, -indent, 0)
    if alignment & Qt.AlignmentFlag.AlignTop:
        text_rect.adjust(0, indent, 0, 0)
    elif alignment & Qt.AlignmentFlag.AlignBottom:
        text_rect.adjust(0, 0, 0, -indent)
    flags = int(owner.alignment())
    if owner.wordWrap():
        flags |= int(Qt.TextFlag.TextWordWrap)
    return owner.text(), text_rect, flags


class _TextShadowHelper(_HardShadowHelper):
    """A QLabel's shadow: the overlay paints the text again, so a change of its text or font is followed too."""

    _OVERLAY = _TextShadowOverlay
    _FOLLOWED = (
        *_HardShadowHelper._FOLLOWED,
        QEvent.Type.FontChange,
        QEvent.Type.PaletteChange,
        QEvent.Type.UpdateRequest,
    )

    def before(self) -> int:
        return 0 if self.config.halo is None else 9

    def reconfigure(self, config: ShadowConfig) -> None:
        self.config = config
        self._sync()


def attach_text_shadow(
    label: QLabel,
    config: ShadowConfig,
    *,
    replace_existing: bool = True,
) -> None:
    """Attach a crisp sibling-painted text shadow while keeping source text native/crisp."""

    if replace_existing and label.graphicsEffect() is not None:
        # QLabel graphics effects rasterize the source glyphs and are the cause
        # of the jagged/soft text seen in the Settings screenshots.
        label.setGraphicsEffect(None)

    existing = getattr(label, "_settings_text_shadow_helper", None)
    if isinstance(existing, _TextShadowHelper):
        existing.reconfigure(config)
        return
    helper = _TextShadowHelper(label, config)
    setattr(label, "_settings_text_shadow_helper", helper)


def cast_shadow_path(base_rect: QRectF, radius: float, offset: QPointF) -> QPainterPath:
    """The exposed part of a hard cast shadow: the rounded base moved by ``offset``, minus the base itself.

    Outside-only, so a translucent surface never shows its own shadow through it. Shared with the Studio's
    painted panel frames (``ui/studio/chrome.py``)."""
    return _cast_shadow_path(base_rect.getRect(), radius, offset.toTuple())


@lru_cache(maxsize=512)
def _cast_shadow_path(rect: tuple[float, float, float, float], radius: float, by: tuple[float, float]) -> QPainterPath:
    base_rect, offset = QRectF(*rect), QPointF(*by)
    shadow_rect = QRectF(base_rect)
    shadow_rect.translate(offset)
    base_path = QPainterPath()
    base_path.addRoundedRect(base_rect, radius, radius)
    shadow_path = QPainterPath()
    shadow_path.addRoundedRect(shadow_rect, radius, radius)
    return shadow_path.subtracted(base_path)


class _CastShadowOverlay(QWidget):
    """Sibling overlay that paints only the exposed portion of a hard cast shadow."""

    def __init__(self, helper: "_CastShadowHelper", parent: QWidget) -> None:
        super().__init__(parent)
        self._helper = helper
        self.setProperty("settingsShadowInternal", True)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setStyleSheet("background: transparent; border: none;")
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)

    def paintEvent(self, event) -> None:  # noqa: N802
        del event
        helper = self._helper
        owner = helper.owner
        if owner is None or owner.isHidden():
            return

        base_rect = helper.base_rect()
        if base_rect.isEmpty() or base_rect.width() <= 0.0 or base_rect.height() <= 0.0:
            return

        config = helper.config
        cast_path = fitted_cast_path(base_rect, helper.radius, config.offset, fill_band(owner))

        color = QColor(config.color)
        if not owner.isEnabled():
            color.setAlpha(int(color.alpha() * config.disabled_alpha_scale))

        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.fillPath(cast_path, color)
        if helper.panel:
            lay_panel_relief(painter, base_rect, helper.radius)
        painter.end()


class _CastShadowHelper(_HardShadowHelper):
    """A widget's outside-only cast: it is a sibling in the parent's stack, so a new parent or order is followed too."""

    _OVERLAY = _CastShadowOverlay
    _FOLLOWED = (
        *_HardShadowHelper._FOLLOWED,
        QEvent.Type.ParentChange,
        QEvent.Type.ZOrderChange,
    )

    def __init__(
        self,
        owner: QWidget,
        config: ShadowConfig,
        *,
        radius: float,
        insets: tuple[float, float, float, float] = (0.0, 0.0, 0.0, 0.0),
        panel: bool = False,
    ) -> None:
        self.radius = float(radius)
        self.insets = tuple(float(value) for value in insets)
        self.panel = bool(panel)
        super().__init__(owner, config)

    def base_rect(self) -> QRectF:
        owner = self.owner
        if owner is None:
            return QRectF()
        if self.panel and isinstance(owner, QGroupBox):
            # The Settings theme uses a 20 px title margin and 12 px bottom
            # margin for the visible rounded frame. Paint the cast against that
            # frame rather than against the full QGroupBox allocation/title area.
            rect = QRectF(owner.rect())
            return rect.adjusted(0.0, 20.0, 0.0, -12.0)

        left, top, right, bottom = self.insets
        return QRectF(owner.rect()).adjusted(left, top, -right, -bottom)

    def reconfigure(
        self,
        config: ShadowConfig,
        *,
        radius: float,
        insets: tuple[float, float, float, float],
        panel: bool,
    ) -> None:
        """Apply new semantic values without changing the render mechanism."""

        self.config = config
        self.radius = float(radius)
        self.insets = tuple(float(value) for value in insets)
        self.panel = bool(panel)
        self._sync()


def _reserve_parent_layout_shadow_clearance(widget: QWidget, config: ShadowConfig, *, below: bool = True) -> None:
    """Reserve right (and bottom) room when a cast would otherwise be clipped by layout bounds."""

    required_right = int(math.ceil(max(0.0, float(config.offset.x())))) + 2
    required_bottom = int(math.ceil(max(0.0, float(config.offset.y())))) + 2 if below else 0
    child: QWidget = widget
    parent = widget.parentWidget()
    while parent is not None:
        layout = parent.layout()
        target_layout = (
            holder_of(layout, child)
            if layout is not None
            else None
        )
        if target_layout is not None:
            margins = target_layout.contentsMargins()
            next_right = max(margins.right(), required_right)
            next_bottom = max(margins.bottom(), required_bottom)
            if next_right != margins.right() or next_bottom != margins.bottom():
                target_layout.setContentsMargins(
                    margins.left(),
                    margins.top(),
                    next_right,
                    next_bottom,
                )
                parent.updateGeometry()
            return
        child = parent
        parent = parent.parentWidget()


def attach_cast_shadow(
    widget: QWidget,
    config: ShadowConfig,
    *,
    radius: float,
    insets: tuple[float, float, float, float] = (0.0, 0.0, 0.0, 0.0),
    panel: bool = False,
    reserve_layout: bool = False,
) -> None:
    """Attach an independent solid cast shadow without affecting widget opacity."""

    existing = getattr(widget, "_settings_cast_shadow_helper", None)
    if isinstance(existing, _CastShadowHelper):
        existing.reconfigure(
            config,
            radius=radius,
            insets=insets,
            panel=panel,
        )
        if reserve_layout:
            _reserve_parent_layout_shadow_clearance(widget, config)
        return
    helper = _CastShadowHelper(
        widget,
        config,
        radius=radius,
        insets=insets,
        panel=panel,
    )
    setattr(widget, "_settings_cast_shadow_helper", helper)
    if reserve_layout:
        _reserve_parent_layout_shadow_clearance(widget, config)


_DEFAULT_TARGET_TYPES: Tuple[Type[QWidget], ...] = (
    QAbstractSpinBox,
    QLineEdit,
    QComboBox,
)


_FONT_SIZE_RE = re.compile(r"font-size\s*:\s*([0-9]+(?:\.[0-9]+)?)px", re.IGNORECASE)


def _input_shadow_config(widget: QWidget) -> ShadowConfig:
    if isinstance(widget, (QAbstractSpinBox, QComboBox, QLineEdit)):
        return SPIN_COMBO_SHADOW
    return SPIN_COMBO_SHADOW


def _is_bucket_toggle(button: QToolButton) -> bool:
    """Recognize the shared build_bucket_toggle() contract without tab coupling."""

    return bool(
        button.isCheckable()
        and button.autoRaise()
        and button.toolButtonStyle() == Qt.ToolButtonStyle.ToolButtonTextBesideIcon
        and button.arrowType() in (Qt.ArrowType.RightArrow, Qt.ArrowType.DownArrow)
    )


def _label_font_size_px(label: QLabel) -> float:
    style = label.styleSheet() or ""
    match = _FONT_SIZE_RE.search(style)
    if match is not None:
        try:
            return float(match.group(1))
        except ValueError:
            pass

    font = label.font()
    pixel_size = font.pixelSize()
    if pixel_size > 0:
        return float(pixel_size)
    point_size = font.pointSizeF()
    if point_size > 0:
        return float(point_size) * (96.0 / 72.0)
    return 0.0


def _heading_shadow_config(label: QLabel) -> ShadowConfig | None:
    text = (label.text() or "").strip()
    if not text and not (label.pixmap().isNull() and SECTION_TEXT_SHADOW.halo is not None and _stands_on_glass(label)):
        return None             # but on clear glass a line that is filled in later needs its strip then
    # This helper paints plain text. Leave rich/HTML labels to their existing
    # presentation rather than risking literal markup in the shadow backing.
    if "<" in text and ">" in text:
        return None

    if label.objectName() == "titleBarLabel":
        # Typography/geometry are established synchronously by SettingsDialog.
        # This renderer owns only the shadow and must never move the title.
        return TITLE_TEXT_SHADOW

    size_px = _label_font_size_px(label)
    if size_px >= 17.0:
        return PAGE_TEXT_SHADOW
    if size_px >= 15.0:
        return SECTION_TEXT_SHADOW
    return replace(SECTION_TEXT_SHADOW, halo_only=True) if _wants_halo(label) and _stands_on_glass(label) else None


def _wants_halo(widget: QWidget) -> bool:
    """In a theme of clear glass, and from then on: another theme's turns it off by its config."""
    return SECTION_TEXT_SHADOW.halo is not None or hasattr(widget, "_settings_text_shadow_helper")


def _stands_on_glass(label: QWidget) -> bool:
    """Whether nothing but the page of Settings lies under ``label``: no button and no panel (a group box, or what says
    so itself: ``settingsPanel``). A page is styled before it stands in the window."""
    parent = label.parentWidget()
    while parent is not None:
        if isinstance(parent, (QGroupBox, QAbstractButton)) or parent.property("settingsPanel"):
            return False
        parent = None if parent.objectName() == "contentArea" else parent.parentWidget()
    return True


def _reserve_flow_shadow_clearance(widget: QWidget, config: ShadowConfig) -> None:
    """Give a FlowContainer's last wrapped row room for an outside shadow."""

    try:
        from ui.flow_layout import FlowContainer
    except Exception:
        return

    parent = widget.parentWidget()
    while parent is not None:
        if isinstance(parent, FlowContainer):
            margins = parent.flow.contentsMargins()
            required_right = int(math.ceil(max(0.0, float(config.offset.x())))) + 1
            required_bottom = int(math.ceil(max(0.0, float(config.offset.y())))) + 1
            next_right = max(margins.right(), required_right)
            next_bottom = max(margins.bottom(), required_bottom)
            if next_right != margins.right() or next_bottom != margins.bottom():
                parent.flow.setContentsMargins(
                    margins.left(),
                    margins.top(),
                    next_right,
                    next_bottom,
                )
                parent.updateGeometry()
            return
        parent = parent.parentWidget()


def _is_shadow_internal(widget: QWidget) -> bool:
    return bool(widget.property("settingsShadowInternal"))


def _style_one_widget(
    widget: QWidget,
    target_types: tuple[Type[QWidget], ...],
) -> None:
    """Apply the current Settings shadow policy to one widget if applicable."""

    if _is_shadow_internal(widget):
        return

    if widget.property("settingsNavIcon"):
        # Widget construction owns icon geometry. This module owns only the
        # semantic shadow attachment/rendering.
        attach_control_shadow(
            widget,
            NAV_ICON_SHADOW,
            replace_existing=True,
            silhouette=True,
        )
        return

    if isinstance(widget, target_types):
        if isinstance(widget, QLineEdit) and isinstance(widget.parent(), (QAbstractSpinBox, QComboBox)):
            pass                         # a box's own text field: an effect inside its box's effect draws nothing
        else:
            _ensure_styled_background(widget)
            if isinstance(widget, QAbstractSpinBox):
                editor = widget.findChild(QLineEdit)
                if editor is not None:
                    _ensure_styled_background(editor)
            attach_control_shadow(
                widget,
                _input_shadow_config(widget),
                replace_existing=True,
            )

    if isinstance(widget, QPushButton):
        if widget.property("shadowDirectionCell"):
            return
        if widget.objectName() in ("titleBarButton", "titleBarCloseButton", "shaderStripButton", "openglNote"):
            return
        nav_tab = widget.objectName() == "tabButton"
        if nav_tab or widget.property("settingsNavCast"):
            # Never return to a whole-button graphics effect: the tab surface is
            # translucent and that treatment produces a hollow alpha-following
            # shadow. Keep only the proven outside-only body cast here.
            #
            # TabButton owns icon/text layout only. Its child text and icon are
            # discovered by this centralized pass and receive their shadows here.
            # ``settingsNavCast``: another sidebar button (Revert Changes) casts the
            # same shadow into the sidebar's margin; its visible body is its whole
            # rect, rounded as its own stylesheet draws it.
            if widget.graphicsEffect() is not None:
                widget.setGraphicsEffect(None)
            attach_cast_shadow(
                widget,
                NAV_TAB_SHADOW,
                radius=_corner(6.0) if nav_tab else _body_radius(
                    widget, float(max(widget.height(), widget.sizeHint().height()))),
                insets=(3.0, 3.0, 5.0, 5.0) if nav_tab else (0.0, 0.0, 0.0, 0.0),            )
        else:
            attach_control_shadow(widget, PILL_BUTTON_SHADOW, replace_existing=True)
            _reserve_flow_shadow_clearance(widget, PILL_BUTTON_SHADOW)
            if widget.property("endsItsRow"):               # at its container's right edge, where the shadow would be cut
                _reserve_parent_layout_shadow_clearance(widget, PILL_BUTTON_SHADOW, below=False)

    elif isinstance(widget, QToolButton) and _is_bucket_toggle(widget):
        attach_control_shadow(
            widget,
            BUCKET_CLOSED_SHADOW,
            checked_config=BUCKET_OPEN_SHADOW,
            replace_existing=True,
        )
        active = BUCKET_OPEN_SHADOW if widget.isChecked() else BUCKET_CLOSED_SHADOW
        _reserve_flow_shadow_clearance(widget, active)

    if isinstance(widget, QLabel):
        config = _heading_shadow_config(widget)
        if config is not None:
            # Do not use QGraphicsDropShadowEffect for labels: it rasterizes
            # the source glyphs and is what produced the jagged/soft text seen
            # in the previous screenshots.
            attach_text_shadow(widget, config, replace_existing=True)

    if isinstance(widget, QCheckBox) and _wants_halo(widget) and _stands_on_glass(widget):
        attach_text_shadow(widget, replace(SECTION_TEXT_SHADOW, halo_only=True), replace_existing=True)

    if isinstance(widget, QGroupBox):
        if _wants_halo(widget):
            attach_text_shadow(widget, replace(SECTION_TEXT_SHADOW, halo_only=True), replace_existing=True)
        attach_cast_shadow(
            widget,
            GROUP_FRAME_SHADOW,
            radius=_corner(18.0),
            panel=True,
            reserve_layout=True,
        )

    # Scrollbars cast no shadow: the themed bar (``shared_styles._settings_scrollbar_qss``) is an inset capsule, and
    # a rectangle cast from the widget's box would read as a stray line beside it.

    name = widget.objectName()
    if name in ("sidebar", "contentArea"):
        attach_cast_shadow(
            widget,
            SHELL_PANEL_SHADOW,
            radius=_corner(8.0),
        )
    elif name == "ratioFrame":
        attach_cast_shadow(
            widget,
            GROUP_FRAME_SHADOW,
            radius=_corner(18.0),
            panel=True,
            reserve_layout=True,
        )
    elif name == "aboutKeysBox":                # a slight lift: a folding heading's, not a panel's
        attach_cast_shadow(widget, BUCKET_CLOSED_SHADOW, radius=_corner(8.0))


def _style_scope(
    scope: QWidget,
    target_types: tuple[Type[QWidget], ...],
) -> None:
    _style_widgets(scope, target_types)
    _settle_pages(scope)


def _settle_pages(*scopes: QWidget) -> None:
    """What a page owes as a whole, once its widgets have their style: the columns of its boxes, what its fields are called
    and the way Tab goes."""
    from ui.settings_control_columns import equalise_columns, outermost
    from ui.settings_reading_order import follow_the_page

    equalise_columns(*scopes)
    follow_the_page(outermost(scopes))


def _style_widgets(
    scope: QWidget,
    target_types: tuple[Type[QWidget], ...],
) -> None:
    # Font policy has its own adapter; share this existing one-shot/lazy style
    # pass so it does not need a second QObject watcher or recurring work.
    from ui.theme_typography import apply_settings_typography
    apply_settings_typography(scope, get_active_settings_theme())
    for widget in seen_widgets(scope):
        _style_one_widget(widget, target_types)


class _SettingsShadowWatcher(QObject):
    """Style lazy Settings children when they are built after the initial scan."""

    def __init__(
        self,
        root: QWidget,
        target_types: tuple[Type[QWidget], ...],
    ) -> None:
        super().__init__(root)
        self._root_ref = weakref.ref(root)
        self._target_types = target_types
        self._columns_due: list[weakref.ReferenceType[QWidget]] = []
        self._install_tree(root)

    def reconfigure(self, target_types: tuple[Type[QWidget], ...]) -> None:
        self._target_types = target_types
        root = self._root_ref()
        if root is not None:
            self._install_tree(root)

    def _install_tree(self, widget: QWidget) -> None:
        if _is_shadow_internal(widget):
            return
        if not widget.property("settingsShadowWatcherInstalled"):
            widget.installEventFilter(self)
            widget.setProperty("settingsShadowWatcherInstalled", True)
        for child in widget.findChildren(
            QWidget, options=Qt.FindChildOption.FindDirectChildrenOnly
        ):
            self._install_tree(child)

    def _defer_style(self, widget: QWidget) -> None:
        try:
            ref = weakref.ref(widget)
        except TypeError:
            return

        def _apply() -> None:
            target = ref()
            if target is None:
                return
            try:
                if _is_shadow_internal(target):
                    return
                self._install_tree(target)
                _style_widgets(target, self._target_types)
                self._defer_columns(ref)
            except RuntimeError:
                # C++ object may have been deleted before the queued polish.
                return

        QTimer.singleShot(0, _apply)

    def _defer_columns(self, ref: weakref.ReferenceType[QWidget]) -> None:
        """A page that is being built queues a pass for each of its widgets; its columns are worked out once, when the
        last of them has its style."""
        self._columns_due.append(ref)
        if len(self._columns_due) > 1:
            return
        watcher = weakref.ref(self)

        def _settle() -> None:
            owner = watcher()
            if owner is None:
                return
            due, owner._columns_due = owner._columns_due, []
            _settle_pages(*(scope for scope in (held() for held in due) if scope is not None and isValid(scope)))

        QTimer.singleShot(0, _settle)

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:  # type: ignore[override]
        if isinstance(watched, QWidget):
            etype = event.type()
            if etype == QEvent.Type.ChildAdded:
                child = event.child() if hasattr(event, "child") else None
                if isinstance(child, QWidget) and not _is_shadow_internal(child):
                    self._install_tree(child)
                    self._defer_style(child)
            elif etype in (QEvent.Type.Show, QEvent.Type.Polish):
                if not _is_shadow_internal(watched):
                    self._defer_style(watched)
        return super().eventFilter(watched, event)


@contextmanager
def watchers_rest(part: QWidget) -> Iterator[None]:
    """While sheets are put on the whole of ``part``: Qt sends every widget in it a dozen events then, no child comes and
    nothing is shown, and asking the watchers about each was a third of the time (350 of 930 ms with every page built)."""

    scopes = [(watcher, watcher.parent()) for watcher in part.findChildren(_SettingsShadowWatcher)]
    above = part.parentWidget()
    while above is not None:
        if isinstance(watcher := getattr(above, "_settings_shadow_scope_watcher", None), _SettingsShadowWatcher):
            scopes.append((watcher, part))
        above = above.parentWidget()
    watched = [(watcher, widget) for watcher, scope in scopes for widget in (scope, *scope.findChildren(QWidget))
               if widget.property("settingsShadowWatcherInstalled")]
    for watcher, widget in watched:
        widget.removeEventFilter(watcher)
    try:
        yield
    finally:
        for watcher, widget in watched:
            widget.installEventFilter(watcher)


def _register_shadow_root(root: QWidget) -> None:
    """Remember the owning Settings window without extending its lifetime."""

    try:
        window = root.window()
    except RuntimeError:
        return
    candidate = window if isinstance(window, QWidget) else root

    live_refs: list[weakref.ReferenceType[QWidget]] = []
    found = False
    for ref in _THEMED_ROOT_REFS:
        existing = ref()
        if existing is None:
            continue
        live_refs.append(ref)
        if existing is candidate:
            found = True

    if not found:
        try:
            live_refs.append(weakref.ref(candidate))
        except TypeError:
            return

    _THEMED_ROOT_REFS[:] = live_refs


def _iter_shadow_roots() -> tuple[QWidget, ...]:
    """Return live registered roots while pruning dead weak references."""

    roots: list[QWidget] = []
    live_refs: list[weakref.ReferenceType[QWidget]] = []
    seen: set[int] = set()

    for ref in _THEMED_ROOT_REFS:
        root = ref()
        if root is None:
            continue
        live_refs.append(ref)
        identity = id(root)
        if identity not in seen:
            roots.append(root)
            seen.add(identity)

    _THEMED_ROOT_REFS[:] = live_refs
    return tuple(roots)


def apply_shadows_to_existing(
    root: Optional[QWidget],
    *,
    include_types: Sequence[Type[QWidget]] | None = None,
) -> None:
    """Synchronously apply Settings shadows to the widgets that exist now.

    This performs no delayed work and installs no watcher.  It is the correct
    path for the fully assembled Settings shell before first paint, and is also
    suitable for a future live-theme refresh of existing widgets.
    """

    if root is None:
        return

    _register_shadow_root(root)

    target_types_list: list[Type[QWidget]] = list(_DEFAULT_TARGET_TYPES)
    if include_types:
        for cls in include_types:
            if cls not in target_types_list:
                target_types_list.append(cls)
    _style_scope(root, tuple(target_types_list))


def apply_shadows_to_inputs(
    root: Optional[QWidget],
    *,
    include_types: Sequence[Type[QWidget]] | None = None,
) -> None:
    """Apply and maintain the centralized Settings shadow language.

    The historical function name remains because SettingsDialog already calls
    it after a tab is built. The installed watcher extends that policy to lazy
    section/page children created later.
    """

    if root is None:
        return

    target_types_list: list[Type[QWidget]] = list(_DEFAULT_TARGET_TYPES)
    if include_types:
        for cls in include_types:
            if cls not in target_types_list:
                target_types_list.append(cls)
    target_types = tuple(target_types_list)

    apply_shadows_to_existing(root, include_types=include_types)

    existing_watcher = getattr(root, "_settings_shadow_scope_watcher", None)
    if isinstance(existing_watcher, _SettingsShadowWatcher):
        existing_watcher.reconfigure(target_types)
    else:
        watcher = _SettingsShadowWatcher(root, target_types)
        setattr(root, "_settings_shadow_scope_watcher", watcher)

    window = root.window()
    if isinstance(window, QWidget) and window is not root:
        # Static shell surfaces (title, sidebar and right content frame) are
        # siblings of the tab root, so style them in the same idempotent pass. The columns are the tab's own: the
        # window's pass would work out those of every page opened before.
        _style_widgets(window, target_types)


def _ensure_styled_background(widget: QWidget) -> None:
    if not widget.testAttribute(Qt.WidgetAttribute.WA_StyledBackground):
        widget.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)


def _refresh_registered_shadows(theme: SettingsThemeSpec) -> None:
    """Reconfigure every existing Settings shadow for a live theme change."""

    _install_theme_shadow_configs(theme)
    for root in _iter_shadow_roots():
        try:
            _restyle_part(root)
        except RuntimeError:
            # A QWidget may have been deleted at C++ level just before its
            # Python weakref disappears. Dead roots are harmless on refresh.
            continue


def _restyle_part(part: QWidget) -> None:
    """The active theme's shadows and fonts for what is in sight of ``part``, and its columns, whose boxes are as wide as
    their words. What its fields are called and the way Tab goes, no theme changes."""

    from ui.settings_control_columns import equalise_columns

    _style_widgets(part, _DEFAULT_TARGET_TYPES)
    equalise_columns(part)


# Stable module-level subscription. The runtime authority calls this
# synchronously and will invoke it again with the previous ThemeSpec if another
# renderer fails and the overall theme transaction rolls back.
_THEME_UNSUBSCRIBE = subscribe_settings_theme(_refresh_registered_shadows)
restyle_when_shown(_restyle_part)


__all__ = [
    "ShadowConfig",
    "SPIN_COMBO_SHADOW",
    "PILL_BUTTON_SHADOW",
    "NAV_TAB_SHADOW",
    "BUCKET_CLOSED_SHADOW",
    "BUCKET_OPEN_SHADOW",
    "SECTION_TEXT_SHADOW",
    "NAV_ICON_SHADOW",
    "PAGE_TEXT_SHADOW",
    "TITLE_TEXT_SHADOW",
    "SHELL_PANEL_SHADOW",
    "GROUP_FRAME_SHADOW",
    "attach_control_shadow",
    "follow_checked_state",
    "attach_text_shadow",
    "attach_cast_shadow",
    "apply_shadows_to_existing",
    "apply_shadows_to_inputs",
    "watchers_rest",
    "render_window",
]
