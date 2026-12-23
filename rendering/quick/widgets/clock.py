"""Stable retained Clock-family presentation model and geometry seam.

The model owns presentation-ready time text, calendar text, hand angles and
resolved style values. It deliberately owns no SettingsManager, QWidget,
provider or persistence object. ``GlobalClockTicker`` remains the sole cadence
owner and the model subscribes only while its retained presentation is live.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass, replace
from datetime import datetime, timedelta, timezone, tzinfo
import time
from typing import Any

from PySide6.QtCore import QDateTime, QTimeZone, QObject, Property, Signal
from PySide6.QtGui import QColor

from core.settings.default_contract import require_canonical_default
from core.settings.shadow_direction import (
    resolve_directional_extensions,
    resolve_signed_offset,
)
from rendering.quick.shadow_snapshot import QuickShadowSnapshot
from rendering.custom_child_geometry import CustomChildSize, child_role_map, clamp_child_geometry
from rendering.custom_layout_contract import saved_screen_signature_aliases
from rendering.widget_descriptors import get_widget_runtime_descriptor
from widgets.clock_ticker import GlobalClockTicker, get_global_clock_ticker
from widgets.timezone_utils import resolve_timezone

from .theme_projection import (
    ReadsThemeColours,
    drawn_card_corners,
    resolve_soft_text_shadow,
    resolve_card_surface_colors,
    resolve_primary_text_color,
    resolve_rgba_role,
)

from .host import (
    ORDINARY_CARD_SHADOW_BASE,
    ORDINARY_TEXT_SHADOW_BASE,
    OrdinaryWidgetPresentationHost,
    OverlayCardStyle,
    OverlayWidgetGeometry,
)

_WEEKDAYS = (
    "MONDAY",
    "TUESDAY",
    "WEDNESDAY",
    "THURSDAY",
    "FRIDAY",
    "SATURDAY",
    "SUNDAY",
)

# Family-authored analogue relationships protected by the F1 Clock contract.
_ANALOG_RING_SHADOW_BASE = (3.0, 3.0)
_ANALOG_HAND_SHADOW_BASE = (4.0, 4.0)
_ANALOG_NUMERAL_CONTACT_BASE = (1.0, 1.0)


def _bounded_float(value: object, default: float, low: float, high: float) -> float:
    try:
        parsed = float(value)
    except (TypeError, ValueError):
        parsed = float(default)
    return max(low, min(high, parsed))


def _bounded_int(value: object, default: int, low: int, high: int) -> int:
    try:
        parsed = int(value)
    except (TypeError, ValueError):
        parsed = int(default)
    return max(low, min(high, parsed))


def _as_bool(value: object, default: bool) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        normalized = value.strip().lower()
        if normalized in {"true", "1", "yes", "on"}:
            return True
        if normalized in {"false", "0", "no", "off"}:
            return False
    if value is None:
        return default
    return bool(value)


def _rgba(value: object, default: tuple[int, int, int, int]) -> tuple[int, int, int, int]:
    if isinstance(value, QColor):
        color = QColor(value)
    elif isinstance(value, (tuple, list)) and len(value) in {3, 4}:
        channels = list(value)
        if len(channels) == 3:
            channels.append(255)
        try:
            color = QColor(*(max(0, min(255, int(channel))) for channel in channels))
        except (TypeError, ValueError):
            color = QColor(*default)
    else:
        color = QColor(str(value)) if value is not None else QColor()
    if not color.isValid():
        color = QColor(*default)
    return color.red(), color.green(), color.blue(), color.alpha()


def _with_alpha(
    rgba: tuple[int, int, int, int],
    alpha_scale: float,
) -> QColor:
    color = QColor(*rgba)
    color.setAlpha(
        max(0, min(255, int(round(color.alpha() * float(alpha_scale)))))
    )
    return color


def normalize_clock_display_mode(value: object) -> str:
    return "analog" if str(value or "").strip().lower() == "analog" else "digital"


@dataclass(frozen=True)
class ClockPresentationConfig:
    """Resolved presentation inputs for one logical Clock instance."""

    widget_id: str
    time_format: str
    show_seconds: bool
    timezone_name: str
    show_timezone: bool
    show_day_of_week: bool
    show_date: bool
    show_separator: bool
    separator_thickness: float
    calendar_layout: str
    calendar_font_size: int
    font_family: str
    font_size: int
    text_color: tuple[int, int, int, int]
    show_background: bool
    background_color: tuple[int, int, int, int]
    background_opacity: float
    border_color: tuple[int, int, int, int]
    border_opacity: float
    display_mode: str
    show_numerals: bool
    analog_face_shadow: bool

    @classmethod
    def from_mapping(
        cls,
        widget_id: str,
        values: Mapping[str, object],
    ) -> "ClockPresentationConfig":
        """Normalize resolved Clock state using canonical repair values only."""

        normalized_id = str(widget_id or "clock")
        if normalized_id not in {"clock", "clock2", "clock3"}:
            raise ValueError(f"unsupported Clock widget id: {normalized_id}")
        canonical = require_canonical_default(f"widgets.{normalized_id}")
        base_canonical = require_canonical_default("widgets.clock")
        if not isinstance(canonical, Mapping) or not isinstance(base_canonical, Mapping):
            raise TypeError("Canonical Clock defaults must be mappings")

        def resolved(key: str) -> object:
            if key in values:
                return values[key]
            if key in canonical:
                return canonical[key]
            if key in base_canonical:
                return base_canonical[key]
            raise KeyError(f"Canonical Clock defaults are missing {key!r}")

        default_format = str(canonical.get("format", base_canonical["format"]))
        # Honour either canonical format token explicitly; fall back to the
        # canonical default only for genuinely invalid input. (Special-casing
        # only "24h" made a "12h" selection unreachable whenever the canonical
        # default was itself "24h".)
        raw_format = str(resolved("format")).strip().lower()
        time_format = raw_format if raw_format in {"12h", "24h"} else default_format
        default_calendar_layout = str(base_canonical["calendar_layout"])
        calendar_layout = (
            "two_lines"
            if str(resolved("calendar_layout")).lower() == "two_lines"
            else default_calendar_layout
        )
        default_display_mode = normalize_clock_display_mode(
            canonical.get("display_mode", base_canonical["display_mode"])
        )
        raw_display_mode = str(resolved("display_mode") or "").strip().lower()
        display_mode = (
            raw_display_mode
            if raw_display_mode in {"analog", "digital"}
            else default_display_mode
        )
        return cls(
            widget_id=normalized_id,
            time_format=time_format,
            show_seconds=_as_bool(resolved("show_seconds"), bool(canonical.get("show_seconds", base_canonical["show_seconds"]))),
            timezone_name=str(resolved("timezone") or canonical.get("timezone", base_canonical["timezone"])),
            show_timezone=_as_bool(resolved("show_timezone"), bool(canonical.get("show_timezone", base_canonical["show_timezone"]))),
            show_day_of_week=_as_bool(resolved("show_day_of_week"), bool(base_canonical["show_day_of_week"])),
            show_date=_as_bool(resolved("show_date"), bool(base_canonical["show_date"])),
            show_separator=_as_bool(resolved("show_separator"), bool(base_canonical["show_separator"])),
            separator_thickness=_bounded_float(
                resolved("separator_thickness"), float(base_canonical["separator_thickness"]), 1.0, 8.0
            ),
            calendar_layout=calendar_layout,
            calendar_font_size=_bounded_int(
                resolved("calendar_font_size"), int(base_canonical["calendar_font_size"]), 8, 256
            ),
            font_family=str(resolved("font_family") or canonical.get("font_family", base_canonical["font_family"])),
            font_size=_bounded_int(
                resolved("font_size"), int(canonical.get("font_size", base_canonical["font_size"])), 8, 512
            ),
            text_color=_rgba(
                resolved("color"), tuple(canonical.get("color", base_canonical["color"]))
            ),
            show_background=_as_bool(resolved("show_background"), bool(base_canonical["show_background"])),
            background_color=_rgba(resolved("bg_color"), tuple(base_canonical["bg_color"])),
            background_opacity=_bounded_float(
                resolved("bg_opacity"), float(base_canonical["bg_opacity"]), 0.0, 1.0
            ),
            border_color=_rgba(resolved("border_color"), tuple(base_canonical["border_color"])),
            border_opacity=_bounded_float(
                resolved("border_opacity"), float(base_canonical["border_opacity"]), 0.0, 1.0
            ),
            display_mode=display_mode,
            show_numerals=_as_bool(resolved("show_numerals"), bool(canonical.get("show_numerals", base_canonical["show_numerals"]))),
            analog_face_shadow=_as_bool(resolved("analog_face_shadow"), bool(base_canonical["analog_face_shadow"])),
        )

    @classmethod
    def from_widgets_mapping(
        cls,
        widget_id: str,
        widgets: Mapping[str, object],
        *,
        display_signature: str | None = None,
    ) -> "ClockPresentationConfig":
        """Project canonical Clock-family settings into detached presentation state.

        Secondary clocks retain the established base-Clock style inheritance while
        keeping their own timezone and per-display mode override.  The caller feeds
        plain resolved mappings only; no SettingsManager or persistence owner crosses
        the presentation boundary.
        """

        normalized_id = str(widget_id or "clock")
        if normalized_id not in {"clock", "clock2", "clock3"}:
            raise ValueError(f"unsupported Clock widget id: {normalized_id}")

        values = widgets.get(normalized_id, {})
        base_values = widgets.get("clock", {})
        canonical = require_canonical_default(f"widgets.{normalized_id}")
        base_canonical = require_canonical_default("widgets.clock")
        if not isinstance(values, Mapping):
            values = {}
        if not isinstance(base_values, Mapping):
            base_values = {}
        if not isinstance(canonical, Mapping) or not isinstance(base_canonical, Mapping):
            raise TypeError("Canonical Clock defaults must be mappings")

        def inherited(key: str) -> object:
            if key in canonical:
                canonical_value = canonical[key]
            elif key in base_canonical:
                canonical_value = base_canonical[key]
            else:
                raise KeyError(f"Canonical Clock defaults are missing {key!r}")
            if normalized_id == "clock":
                return values.get(key, canonical_value)
            if key in base_values:
                return base_values.get(key, canonical_value)
            return values.get(key, canonical_value)

        projected = {
            key: inherited(key)
            for key in (
                "format",
                "show_seconds",
                "show_timezone",
                "show_day_of_week",
                "show_date",
                "show_separator",
                "separator_thickness",
                "calendar_layout",
                "calendar_font_size",
                "font_family",
                "font_size",
                "color",
                "show_background",
                "bg_color",
                "bg_opacity",
                "border_color",
                "border_opacity",
                "display_mode",
                "show_numerals",
                "analog_face_shadow",
            )
        }
        projected["timezone"] = values.get("timezone", canonical["timezone"])

        overrides = values.get("display_mode_overrides", {})
        if display_signature and isinstance(overrides, Mapping):
            for alias in saved_screen_signature_aliases((display_signature,), overrides):
                if alias in overrides:
                    projected["display_mode"] = overrides[alias]
                    break
        config = cls.from_mapping(normalized_id, projected)
        style_defaults_source = canonical if normalized_id == "clock" else base_canonical
        style_defaults = {
            key: style_defaults_source.get(key)
            for key in ("color", "bg_color", "bg_opacity", "border_color", "border_opacity")
            if key in style_defaults_source
        }
        card_background, card_border = resolve_card_surface_colors(
            values=projected,
            defaults=style_defaults,
            background_color=config.background_color,
            background_opacity=config.background_opacity,
            border_color=config.border_color,
            border_opacity=config.border_opacity,
        )
        text_color = resolve_primary_text_color(
            values=projected,
            defaults=style_defaults,
            text_color=config.text_color,
        )
        if config.display_mode == "analog" and not config.show_background:
            # A cardless analogue face sits on the photograph, not on a theme
            # card: a light theme's dark card text would not belong there.
            text_color = config.text_color
        return replace(
            config,
            text_color=text_color,
            background_color=card_background,
            background_opacity=1.0,
            border_color=card_border,
            border_opacity=1.0,
        )


@dataclass(frozen=True)
class ClockPresentationStyle:
    """Fully resolved retained Clock shadow and card presentation values."""

    card_style: OverlayCardStyle
    text_shadow_enabled: bool
    text_shadow_soft: bool
    text_shadow_color: QColor
    text_shadow_offset_x: float
    text_shadow_offset_y: float
    analog_shadow_color: QColor
    analog_ring_offset_x: float
    analog_ring_offset_y: float
    analog_numeral_main_offset_x: float
    analog_numeral_main_offset_y: float
    analog_numeral_contact_offset_x: float
    analog_numeral_contact_offset_y: float
    analog_hand_offset_x: float
    analog_hand_offset_y: float

    @classmethod
    def project(
        cls,
        config: ClockPresentationConfig,
        shadow_values: Mapping[str, object],
        *,
        border_width: float = 4.0,
    ) -> "ClockPresentationStyle":
        """Resolve canonical settings into signed retained presentation values."""

        shadow = QuickShadowSnapshot.from_mapping(shadow_values)
        card_offset = resolve_signed_offset(shadow.direction, *ORDINARY_CARD_SHADOW_BASE)
        card_extensions = resolve_directional_extensions(
            shadow.direction, shadow.frame_extra_offset
        )
        text_offset = resolve_signed_offset(
            shadow.direction,
            ORDINARY_TEXT_SHADOW_BASE[0] + shadow.text_extra_offset,
            ORDINARY_TEXT_SHADOW_BASE[1] + shadow.text_extra_offset,
        )
        ring_offset = resolve_signed_offset(shadow.direction, *_ANALOG_RING_SHADOW_BASE)
        numeral_drop = 3.0 if config.show_background else 2.0
        numeral_main_offset = resolve_signed_offset(
            shadow.direction, numeral_drop, numeral_drop
        )
        numeral_contact_offset = resolve_signed_offset(
            shadow.direction, *_ANALOG_NUMERAL_CONTACT_BASE
        )
        hand_offset = resolve_signed_offset(shadow.direction, *_ANALOG_HAND_SHADOW_BASE)

        shadow_rgba = shadow.color
        frame_opacity = shadow.frame_opacity
        text_opacity = shadow.text_opacity
        frame_shadow_enabled = shadow.enabled
        text_shadow_enabled = shadow.text_enabled

        return cls(
            card_style=OverlayCardStyle(
                shell_enabled=config.show_background,
                background_color=_with_alpha(
                    config.background_color, config.background_opacity
                ),
                border_color=_with_alpha(
                    config.border_color, config.border_opacity
                ),
                border_width=max(0.0, float(border_width)),
                **drawn_card_corners("clock"),
                padding=10.0,
                shadow_enabled=(
                    config.show_background and frame_shadow_enabled
                ),
                shadow_color=_with_alpha(shadow_rgba, frame_opacity),
                shadow_blur=min(80.0, shadow.blur_radius),
                shadow_offset_x=card_offset[0],
                shadow_offset_y=card_offset[1],
                shadow_spread=0.0,
                shadow_extend_left=card_extensions[0],
                shadow_extend_top=card_extensions[1],
                shadow_extend_right=card_extensions[2],
                shadow_extend_bottom=card_extensions[3],
            ),
            text_shadow_enabled=text_shadow_enabled,
            text_shadow_soft=resolve_soft_text_shadow(
                shadow, bare_ink=None if config.show_background else config.text_color),
            text_shadow_color=_with_alpha(shadow_rgba, text_opacity),
            text_shadow_offset_x=text_offset[0],
            text_shadow_offset_y=text_offset[1],
            # Analogue depth is family-authored; General Card/Text opacity and
            # magnitude do not become a third analogue tuning authority.
            analog_shadow_color=QColor(0, 0, 0, 230),
            analog_ring_offset_x=ring_offset[0],
            analog_ring_offset_y=ring_offset[1],
            analog_numeral_main_offset_x=numeral_main_offset[0],
            analog_numeral_main_offset_y=numeral_main_offset[1],
            analog_numeral_contact_offset_x=numeral_contact_offset[0],
            analog_numeral_contact_offset_y=numeral_contact_offset[1],
            analog_hand_offset_x=hand_offset[0],
            analog_hand_offset_y=hand_offset[1],
        )


@dataclass(frozen=True)
class ClockPresentationSnapshot:
    config: ClockPresentationConfig
    style: ClockPresentationStyle
    time_text: str
    calendar_text: str
    timezone_text: str
    hour_angle: float
    minute_angle: float
    second_angle: float


def _parse_timezone(name: str) -> QTimeZone | tzinfo | None:
    """Resolve persisted Clock timezone values through Qt or a fixed UTC offset."""

    return resolve_timezone(name)


def _datetime_in_timezone(
    zone: QTimeZone | tzinfo | None,
    instant: datetime | None = None,
) -> datetime:
    """Return a Python datetime projected through Qt's named-zone backend.

    QTimeZone is deliberately kept as the named-zone authority rather than
    pretending it is a Python ``tzinfo``.  For display/hand math we convert the
    requested instant to a normal fixed-offset Python datetime whose wall clock
    and abbreviation came from Qt for that instant.
    """

    if isinstance(zone, QTimeZone):
        if instant is None:
            qdt = QDateTime.currentDateTime(zone)
        else:
            if instant.tzinfo is None:
                raise ValueError("Named-zone conversion requires an aware datetime")
            utc_instant = instant.astimezone(timezone.utc)
            epoch_ms = int(utc_instant.timestamp() * 1000)
            qdt = QDateTime.fromMSecsSinceEpoch(epoch_ms, zone)

        if not qdt.isValid():
            raise ValueError("Qt failed to resolve named timezone datetime")

        qdate = qdt.date()
        qtime = qdt.time()
        offset = timedelta(seconds=int(qdt.offsetFromUtc()))
        abbreviation = zone.abbreviation(qdt)
        python_zone = timezone(offset, abbreviation) if abbreviation else timezone(offset)
        return datetime(
            qdate.year(),
            qdate.month(),
            qdate.day(),
            qtime.hour(),
            qtime.minute(),
            qtime.second(),
            qtime.msec() * 1000,
            tzinfo=python_zone,
        )

    if instant is None:
        return datetime.now() if zone is None else datetime.now(zone)
    if instant.tzinfo is None:
        raise ValueError("Timezone conversion requires an aware datetime")
    return instant.astimezone() if zone is None else instant.astimezone(zone)


def _standardize_timezone_abbreviation(abbreviation: str) -> str:
    return {
        "CAT": "SAST",
        "South Africa Standard Time": "SAST",
        "GMT Standard Time": "GMT",
        "GMT Daylight Time": "BST",
        "Pacific Standard Time": "PST",
        "Pacific Daylight Time": "PDT",
        "Eastern Standard Time": "EST",
        "Eastern Daylight Time": "EDT",
        "Central Standard Time": "CST",
        "Central Daylight Time": "CDT",
        "Mountain Standard Time": "MST",
        "Mountain Daylight Time": "MDT",
        "Japan Standard Time": "JST",
        "China Standard Time": "CST",
        "India Standard Time": "IST",
        "Australian Eastern Standard Time": "AEST",
        "Australian Eastern Daylight Time": "AEDT",
    }.get(abbreviation, abbreviation)


def _hand_angles(now: datetime) -> tuple[float, float, float]:
    second = float(now.second)
    minute = float(now.minute) + second / 60.0
    hour = float(now.hour % 12) + minute / 60.0
    return (
        hour * 30.0,
        minute * 6.0,
        second * 6.0,
    )


def clock_config_with_size_payload(
    config: ClockPresentationConfig,
    payload: Mapping[str, object] | None,
) -> ClockPresentationConfig:
    """A committed CUSTOM size payload's font replaces the Settings font (clock_font)."""

    if not isinstance(payload, Mapping):
        return config
    try:
        font_size = int(payload.get("font_size", config.font_size))
    except (TypeError, ValueError):
        return config
    return replace(config, font_size=max(8, font_size))


class ClockPresentationModel(ReadsThemeColours, QObject):
    """One stable presentation-oriented model per logical Clock instance.

    Two semantic notify epochs: ``timeChanged`` carries the once-per-second
    values (texts, hand angles, separator visibility); ``stateChanged`` carries
    config/style and fires only when those change. A tick therefore re-evaluates
    only the time bindings, not the ~27 style bindings. Edit/CUSTOM role lists
    depend on config (display mode), never on ``timeChanged``.
    """

    THEME_COLOURS = ("separatorColor",)
    stateChanged = Signal()
    timeChanged = Signal()
    customGeometryChanged = Signal()

    def __init__(
        self,
        config: ClockPresentationConfig,
        style: ClockPresentationStyle,
        *,
        now_provider: Callable[[QTimeZone | tzinfo | None], datetime] | None = None,
        ticker_provider: Callable[[], GlobalClockTicker] = get_global_clock_ticker,
        parent: QObject | None = None,
    ) -> None:
        super().__init__(parent)
        self._now_provider = now_provider or _datetime_in_timezone
        self._ticker_provider = ticker_provider
        self._ticker: GlobalClockTicker | None = None
        self._active = False
        # Expanded Visualizer cover (plan 01 M3): nobody can see this Clock, so it holds no ticker subscription.
        self._covered = False
        self._timezone = _parse_timezone(config.timezone_name)
        self._snapshot = self._build_snapshot(config, style)
        # A read-only reference to the Settings-authored primary font, not an
        # additional size/persistence authority. The existing clock_font payload
        # changes only the primary font; QML uses its ratio to keep authored
        # calendar/footer/face chrome proportional during CUSTOM wheel/corner.
        self._authored_font_size = max(8, int(config.font_size))
        descriptor = get_widget_runtime_descriptor(config.widget_id)
        if descriptor is None:
            raise RuntimeError(f"Missing runtime descriptor for {config.widget_id!r}")
        self._custom_child_roles = child_role_map(descriptor.custom_child_roles)
        self._custom_child_geometry: dict[str, CustomChildSize] = {
            role_id: CustomChildSize() for role_id in self._custom_child_roles
        }

    @property
    def config(self) -> ClockPresentationConfig:
        return self._snapshot.config

    @property
    def style(self) -> ClockPresentationStyle:
        return self._snapshot.style

    @property
    def is_active(self) -> bool:
        return self._active

    def activate(self, thread_manager: Any) -> None:
        """Subscribe this model to the existing process-global one-second owner."""

        if self._active:
            return
        ticker = self._ticker_provider()
        ticker.set_thread_manager(thread_manager)
        self._ticker = ticker
        self._active = True
        self._publish_tick()
        if not self._covered:
            ticker.subscribe(self._publish_tick)

    @property
    def is_covered(self) -> bool:
        return self._covered

    def set_presentation_covered(self, covered: bool) -> bool:
        """Pause the one-second publication while this Clock's display is covered; resume exactly on uncover.

        The tick exists only to draw, so a covered Clock drops its subscription to the process-global ticker (the
        ticker stops when no visible Clock remains). Uncovering publishes the current time at once, before the
        lanes fade back in, then rejoins the shared tick, so it never shows a stale second and never runs a burst.
        Bound by ``RetainedClockPresentation`` to its widget's cover edge. Returns whether the state changed.
        """

        covered = bool(covered)
        if covered == self._covered:
            return False
        self._covered = covered
        ticker = self._ticker
        if not self._active or ticker is None:
            return True
        if covered:
            ticker.unsubscribe(self._publish_tick)
        else:
            self._publish_tick()
            ticker.subscribe(self._publish_tick)
        return True

    def retire(self) -> None:
        """Stop publication without constructing a replacement ticker."""

        ticker = self._ticker
        self._ticker = None
        self._active = False
        if ticker is not None:
            ticker.unsubscribe(self._publish_tick)

    def apply_config(self, config: ClockPresentationConfig) -> bool:
        """Atomically apply settings-derived presentation inputs in place."""

        if config == self._snapshot.config:
            return False
        self._timezone = _parse_timezone(config.timezone_name)
        next_snapshot = self._build_snapshot(config, self._snapshot.style)
        self._replace_snapshot(next_snapshot)
        return True

    def apply_style(self, style: ClockPresentationStyle) -> bool:
        """Atomically update resolved retained style properties in place."""

        if style == self._snapshot.style:
            return False
        self._replace_snapshot(replace(self._snapshot, style=style))
        return True

    def set_display_mode(self, mode: object) -> bool:
        normalized = normalize_clock_display_mode(mode)
        if normalized == self._snapshot.config.display_mode:
            return False
        return self.apply_config(
            replace(self._snapshot.config, display_mode=normalized)
        )

    def set_custom_child_geometry(self, child_geometry: object) -> bool:
        """Project variant-local Clock child geometry without touching ticker cadence."""

        raw = child_geometry if isinstance(child_geometry, Mapping) else {}
        resolved: dict[str, CustomChildSize] = {}
        for role_id, role in self._custom_child_roles.items():
            value = raw.get(role_id) if isinstance(raw, Mapping) else None
            if not isinstance(value, Mapping):
                resolved[role_id] = CustomChildSize()
                continue
            resolved[role_id] = clamp_child_geometry(
                role,
                value.get("width_scale", 1.0),
                value.get("height_scale", 1.0),
                value.get("x_offset", 0.0),
                value.get("y_offset", 0.0),
                value.get("alignment"),
                value.get("anchor"),
            )
        if resolved == self._custom_child_geometry:
            return False
        self._custom_child_geometry = resolved
        self.customGeometryChanged.emit()
        return True

    @Property("QVariantMap", notify=customGeometryChanged)
    def customChildGeometry(self) -> dict[str, dict[str, object]]:
        return {
            role_id: geometry.to_mapping()
            for role_id, geometry in self._custom_child_geometry.items()
            if not geometry.is_authored
        }

    def _publish_tick(self) -> None:
        next_snapshot = self._build_snapshot(
            self._snapshot.config,
            self._snapshot.style,
        )
        self._replace_snapshot(next_snapshot)

    def _replace_snapshot(self, snapshot: ClockPresentationSnapshot) -> None:
        if snapshot == self._snapshot:
            return
        previous = self._snapshot
        self._snapshot = snapshot
        if snapshot.config != previous.config or snapshot.style != previous.style:
            self.stateChanged.emit()
        self.timeChanged.emit()

    def _build_snapshot(
        self,
        config: ClockPresentationConfig,
        style: ClockPresentationStyle,
    ) -> ClockPresentationSnapshot:
        now = self._now_provider(self._timezone)
        if config.time_format == "12h":
            time_text = now.strftime(
                "%I:%M:%S %p" if config.show_seconds else "%I:%M %p"
            ).lstrip("0")
        else:
            time_text = now.strftime(
                "%H:%M:%S" if config.show_seconds else "%H:%M"
            )

        weekday = _WEEKDAYS[now.weekday()] if config.show_day_of_week else ""
        date_text = now.strftime("%d/%m/%Y") if config.show_date else ""
        if weekday and date_text:
            calendar_text = (
                f"{weekday}\n{date_text}"
                if config.calendar_layout == "two_lines"
                else f"{weekday} - {date_text}"
            )
        else:
            calendar_text = weekday or date_text

        timezone_text = ""
        if config.show_timezone:
            if self._timezone is None:
                timezone_text = _standardize_timezone_abbreviation(
                    time.tzname[time.daylight]
                )
            elif isinstance(self._timezone, timezone):
                offset = self._timezone.utcoffset(None) or timedelta(0)
                if offset == timedelta(0):
                    timezone_text = "UTC"
                else:
                    total_seconds = int(offset.total_seconds())
                    hours = int(total_seconds / 3600)
                    minutes = abs(total_seconds) % 3600 // 60
                    timezone_text = (
                        f"UTC{hours:+d}"
                        if minutes == 0
                        else f"UTC{hours:+d}:{minutes:02d}"
                    )
            else:
                timezone_text = _standardize_timezone_abbreviation(
                    now.strftime("%Z")
                )
        hour_angle, minute_angle, second_angle = _hand_angles(now)
        return ClockPresentationSnapshot(
            config=config,
            style=style,
            time_text=time_text,
            calendar_text=calendar_text,
            timezone_text=timezone_text,
            hour_angle=hour_angle,
            minute_angle=minute_angle,
            second_angle=second_angle,
        )

    @Property(str, notify=timeChanged)
    def timeText(self) -> str:
        return self._snapshot.time_text

    @Property(str, notify=timeChanged)
    def calendarText(self) -> str:
        return self._snapshot.calendar_text

    @Property(str, notify=timeChanged)
    def timezoneText(self) -> str:
        return self._snapshot.timezone_text

    @Property(str, notify=stateChanged)
    def displayMode(self) -> str:
        return self._snapshot.config.display_mode

    @Property(str, notify=stateChanged)
    def geometryVariant(self) -> str:
        return self._snapshot.config.display_mode

    @Property(bool, notify=stateChanged)
    def showSeconds(self) -> bool:
        return self._snapshot.config.show_seconds

    @Property(bool, notify=stateChanged)
    def showNumerals(self) -> bool:
        return self._snapshot.config.show_numerals

    # Depends on the calendar text as well as config, so it rides the time epoch
    # (every config change also emits timeChanged).
    @Property(bool, notify=timeChanged)
    def showSeparator(self) -> bool:
        return (
            self._snapshot.config.show_separator
            and bool(self._snapshot.calendar_text)
        )

    @Property(bool, notify=stateChanged)
    def analogFaceShadow(self) -> bool:
        return self._snapshot.config.analog_face_shadow

    @Property(str, notify=stateChanged)
    def fontFamily(self) -> str:
        return self._snapshot.config.font_family

    @Property(float, notify=stateChanged)
    def fontSize(self) -> float:
        return float(self._snapshot.config.font_size)

    @Property(float, notify=stateChanged)
    def fontResizeFactor(self) -> float:
        return float(max(8, self._snapshot.config.font_size)) / float(self._authored_font_size)

    def update_authored_font_reference(self, font_size: int) -> None:
        """Rebase the transient proportional reference on an actual Settings edit."""
        resolved = max(8, int(font_size))
        if self._authored_font_size != resolved:
            self._authored_font_size = resolved
            self.stateChanged.emit()

    @Property(float, notify=stateChanged)
    def calendarFontSize(self) -> float:
        return float(self._snapshot.config.calendar_font_size)

    @Property(float, notify=stateChanged)
    def secondaryFontSize(self) -> float:
        return float(max(8, self._snapshot.config.font_size // 4))

    @Property(QColor, notify=stateChanged)
    def textColor(self) -> QColor:
        return QColor(*self._snapshot.config.text_color)

    @Property(bool, notify=stateChanged)
    def textShadowEnabled(self) -> bool:
        return self._snapshot.style.text_shadow_enabled

    @Property(bool, notify=stateChanged)
    def textShadowSoft(self) -> bool:
        return self._snapshot.style.text_shadow_soft

    @Property(QColor, notify=stateChanged)
    def textShadowColor(self) -> QColor:
        return QColor(self._snapshot.style.text_shadow_color)

    @Property(float, notify=stateChanged)
    def textShadowOffsetX(self) -> float:
        return self._snapshot.style.text_shadow_offset_x

    @Property(float, notify=stateChanged)
    def textShadowOffsetY(self) -> float:
        return self._snapshot.style.text_shadow_offset_y

    @Property(float, notify=stateChanged)
    def separatorThickness(self) -> float:
        return float(self._snapshot.config.separator_thickness)

    @Property(QColor, notify=stateChanged)
    def separatorColor(self) -> QColor:
        color = QColor(*self._snapshot.config.text_color)
        color.setAlpha(max(0, min(255, int(round(color.alpha() * 0.80)))))
        fallback = (color.red(), color.green(), color.blue(), color.alpha())
        resolved = resolve_rgba_role(
            "clock.separator",
            local_roles={"local.separator": fallback},
            fallback=fallback,
        )
        return QColor(*resolved)

    @Property(float, notify=timeChanged)
    def hourAngle(self) -> float:
        return self._snapshot.hour_angle

    @Property(float, notify=timeChanged)
    def minuteAngle(self) -> float:
        return self._snapshot.minute_angle

    @Property(float, notify=timeChanged)
    def secondAngle(self) -> float:
        return self._snapshot.second_angle

    @Property(QColor, notify=stateChanged)
    def analogShadowColor(self) -> QColor:
        return QColor(self._snapshot.style.analog_shadow_color)

    @Property(float, notify=stateChanged)
    def analogRingOffsetX(self) -> float:
        return self._snapshot.style.analog_ring_offset_x

    @Property(float, notify=stateChanged)
    def analogRingOffsetY(self) -> float:
        return self._snapshot.style.analog_ring_offset_y

    @Property(float, notify=stateChanged)
    def analogNumeralMainOffsetX(self) -> float:
        return self._snapshot.style.analog_numeral_main_offset_x

    @Property(float, notify=stateChanged)
    def analogNumeralMainOffsetY(self) -> float:
        return self._snapshot.style.analog_numeral_main_offset_y

    @Property(float, notify=stateChanged)
    def analogNumeralContactOffsetX(self) -> float:
        return self._snapshot.style.analog_numeral_contact_offset_x

    @Property(float, notify=stateChanged)
    def analogNumeralContactOffsetY(self) -> float:
        return self._snapshot.style.analog_numeral_contact_offset_y

    @Property(float, notify=stateChanged)
    def analogHandOffsetX(self) -> float:
        return self._snapshot.style.analog_hand_offset_x

    @Property(float, notify=stateChanged)
    def analogHandOffsetY(self) -> float:
        return self._snapshot.style.analog_hand_offset_y


@dataclass(frozen=True)
class ClockGeometryVariantState:
    """One mode-specific Clock CUSTOM shape, font scale, and child geometry."""

    geometry: OverlayWidgetGeometry
    font_size: int
    child_geometry: dict[str, dict[str, object]]


class ClockGeometryVariantStore:
    """Session-owned exact Clock geometry/scale keyed by display and variant."""

    def __init__(self) -> None:
        self._states: dict[
            tuple[str, str, str], ClockGeometryVariantState
        ] = {}

    @staticmethod
    def _key(widget_id: str, display_identity: str, variant: object) -> tuple[str, str, str]:
        return (
            str(widget_id),
            str(display_identity),
            normalize_clock_display_mode(variant),
        )

    def remember(
        self,
        widget_id: str,
        display_identity: str,
        variant: object,
        geometry: OverlayWidgetGeometry,
        *,
        font_size: int,
        child_geometry: Mapping[str, object] | None = None,
    ) -> None:
        key = self._key(widget_id, display_identity, variant)
        previous = self._states.get(key)
        if child_geometry is None and previous is not None:
            resolved_child_geometry = dict(previous.child_geometry)
        else:
            raw = child_geometry if isinstance(child_geometry, Mapping) else {}
            resolved_child_geometry = {
                str(role_id): dict(value)
                for role_id, value in raw.items()
                if isinstance(value, Mapping)
            }
        self._states[key] = ClockGeometryVariantState(
            geometry=geometry,
            font_size=max(8, int(font_size)),
            child_geometry=resolved_child_geometry,
        )

    def state_for(
        self,
        widget_id: str,
        display_identity: str,
        variant: object,
    ) -> ClockGeometryVariantState | None:
        return self._states.get(self._key(widget_id, display_identity, variant))

    def geometry_for(
        self,
        widget_id: str,
        display_identity: str,
        variant: object,
    ) -> OverlayWidgetGeometry | None:
        state = self.state_for(widget_id, display_identity, variant)
        return None if state is None else state.geometry


def _natural_geometry(config: ClockPresentationConfig) -> tuple[float, float]:
    font_size = float(max(8, config.font_size))
    if config.display_mode == "analog":
        width = max(160.0, round(font_size * 4.5))
        footer_rows = int(bool(config.show_day_of_week or config.show_date)) + int(
            config.show_timezone
        )
        footer_height = footer_rows * max(16.0, float(config.calendar_font_size))
        return width, max(width * 1.3, width + footer_height + 20.0)
    characters = 11 if config.time_format == "12h" and config.show_seconds else 8
    if config.time_format == "12h" and not config.show_seconds:
        characters = 8
    elif config.time_format == "24h" and not config.show_seconds:
        characters = 5
    width = max(160.0, font_size * characters * 0.62 + 28.0)
    footer_rows = int(bool(config.show_day_of_week or config.show_date)) + int(
        config.show_timezone
    )
    height = max(72.0, font_size * 1.45 + footer_rows * 28.0 + 16.0)
    return width, height


def derive_clock_variant_geometry(
    current: OverlayWidgetGeometry,
    bounds: OverlayWidgetGeometry,
    config: ClockPresentationConfig,
) -> OverlayWidgetGeometry:
    target_width, target_height = _natural_geometry(config)
    width = min(max(1.0, target_width), max(1.0, bounds.width))
    height = min(max(1.0, target_height), max(1.0, bounds.height))
    center_x = current.x + current.width / 2.0
    center_y = current.y + current.height / 2.0
    x = max(bounds.x, min(center_x - width / 2.0, bounds.x + bounds.width - width))
    y = max(bounds.y, min(center_y - height / 2.0, bounds.y + bounds.height - height))
    return OverlayWidgetGeometry(x, y, width, height)


class RetainedClockPresentation:
    """One retained Clock item, stable model, and exact variant geometry owner."""

    def __init__(
        self,
        *,
        host: OrdinaryWidgetPresentationHost,
        model: ClockPresentationModel,
        geometry: OverlayWidgetGeometry,
        display_bounds: OverlayWidgetGeometry,
        display_identity: str,
        geometry_store: ClockGeometryVariantStore | None = None,
        fade_opacity: float = 1.0,
        on_mode_toggle: Callable[
            [str, OverlayWidgetGeometry, Mapping[str, object]], None
        ] | None = None,
    ) -> None:
        self._model = model
        self._display_bounds = display_bounds
        self._display_identity = str(display_identity)
        self._geometry_store = geometry_store or ClockGeometryVariantStore()
        self._on_mode_toggle = on_mode_toggle
        self._geometry_commit_handler: (
            Callable[[OverlayWidgetGeometry], object] | None
        ) = None
        self._retained = host.create_family_widget(
            "clocks",
            initial_properties={"clockModel": model},
            object_name=model.config.widget_id,
            model_identity=model.config.widget_id,
            geometry=geometry,
            fade_opacity=fade_opacity,
            card_style=model.style.card_style,
        )
        self._geometry_store.remember(
            model.config.widget_id,
            self._display_identity,
            model.config.display_mode,
            geometry,
            font_size=model.config.font_size,
        )
        self._retained.add_retirement_callback(model.retire)
        # The Expanded Visualizer cover pauses the tick (presentation only) and resumes it on uncover.
        self._retained.set_cover_handler(model.set_presentation_covered)
        self._retained.set_custom_layout_size_payload_handler(
            self._apply_custom_layout_size_payload
        )
        toggle_signal = getattr(self._retained.item, "toggleModeRequested", None)
        if toggle_signal is not None and hasattr(toggle_signal, "connect"):
            toggle_signal.connect(self.toggle_display_mode)

    @property
    def item(self):
        return self._retained.item

    @property
    def model(self) -> ClockPresentationModel:
        return self._model

    @property
    def geometry(self) -> OverlayWidgetGeometry:
        item = self._retained.item
        return OverlayWidgetGeometry(item.x(), item.y(), item.width(), item.height())

    def activate(self, thread_manager: Any) -> None:
        self._model.activate(thread_manager)

    def set_fade_opacity(self, opacity: float) -> None:
        self._retained.set_fade_opacity(opacity)

    def set_geometry(self, geometry: OverlayWidgetGeometry) -> None:
        self._retained.set_geometry(geometry)
        self._geometry_store.remember(
            self._model.config.widget_id,
            self._display_identity,
            self._model.config.display_mode,
            geometry,
            font_size=self._model.config.font_size,
        )

    def _apply_custom_layout_size_payload(
        self,
        payload: Mapping[str, object],
    ) -> None:
        if self._model.apply_config(
            clock_config_with_size_payload(self._model.config, payload)
        ):
            self._geometry_store.remember(
                self._model.config.widget_id,
                self._display_identity,
                self._model.config.display_mode,
                self.geometry,
                font_size=self._model.config.font_size,
            )
        child_geometry = payload.get("child_geometry") if isinstance(payload, Mapping) else None
        self._model.set_custom_child_geometry(child_geometry)

    @property
    def display_identity(self) -> str:
        return self._display_identity

    def set_display_context(self, identity: str, bounds: OverlayWidgetGeometry) -> None:
        """Retarget variant lookup and semantic actions after a live display move."""
        self._display_identity = str(identity)
        self._display_bounds = bounds

    def set_geometry_commit_handler(
        self,
        handler: Callable[[OverlayWidgetGeometry], object] | None,
    ) -> None:
        """Bind the display-owned committed-geometry seam for CUSTOM variants."""

        self._geometry_commit_handler = handler

    def seed_geometry_variant(
        self,
        mode: object,
        geometry: OverlayWidgetGeometry,
        size_payload: Mapping[str, object] | None = None,
    ) -> None:
        """Seed one committed mode-specific CUSTOM state without changing pixels."""

        payload = size_payload if isinstance(size_payload, Mapping) else {}
        font_size = int(payload.get("font_size", self._model.config.font_size))
        child_geometry = payload.get("child_geometry") if isinstance(payload, Mapping) else None
        self._geometry_store.remember(
            self._model.config.widget_id,
            self._display_identity,
            mode,
            geometry,
            font_size=max(8, font_size),
            child_geometry=child_geometry if isinstance(child_geometry, Mapping) else {},
        )

    def set_display_mode(self, mode: object) -> bool:
        target = normalize_clock_display_mode(mode)
        current_mode = self._model.config.display_mode
        if target == current_mode:
            return False
        current_geometry = self.geometry
        self._geometry_store.remember(
            self._model.config.widget_id,
            self._display_identity,
            current_mode,
            current_geometry,
            font_size=self._model.config.font_size,
            child_geometry=self._model.customChildGeometry,
        )
        target_state = self._geometry_store.state_for(
            self._model.config.widget_id,
            self._display_identity,
            target,
        )
        target_font_size = (
            self._model.config.font_size
            if target_state is None
            else target_state.font_size
        )
        self._model.apply_config(
            replace(
                self._model.config,
                display_mode=target,
                font_size=target_font_size,
            )
        )
        self._model.set_custom_child_geometry(
            {} if target_state is None else target_state.child_geometry
        )
        if target_state is None:
            target_geometry = derive_clock_variant_geometry(
                current_geometry,
                self._display_bounds,
                self._model.config,
            )
            self._geometry_store.remember(
                self._model.config.widget_id,
                self._display_identity,
                target,
                target_geometry,
                font_size=self._model.config.font_size,
            )
        else:
            target_geometry = target_state.geometry
        geometry_commit = self._geometry_commit_handler
        if geometry_commit is not None:
            geometry_commit(target_geometry)
        else:
            self.set_geometry(target_geometry)
        return True

    def toggle_display_mode(self) -> None:
        target = (
            "digital"
            if self._model.config.display_mode == "analog"
            else "analog"
        )
        if self.set_display_mode(target) and self._on_mode_toggle is not None:
            payload: dict[str, object] = {
                "font_size": int(self._model.config.font_size)
            }
            child_geometry = self._model.customChildGeometry
            if child_geometry:
                payload["child_geometry"] = child_geometry
            self._on_mode_toggle(target, self.geometry, payload)

    def apply_config(
        self,
        config: ClockPresentationConfig,
        shadow_values: Mapping[str, object],
        *,
        border_width: float = 4.0,
    ) -> None:
        target_mode = config.display_mode
        current_mode = self._model.config.display_mode
        self._model.update_authored_font_reference(config.font_size)
        self._model.apply_config(replace(config, display_mode=current_mode))
        style = ClockPresentationStyle.project(
            self._model.config,
            shadow_values,
            border_width=border_width,
        )
        self._model.apply_style(style)
        self._retained.set_card_style(style.card_style)
        if target_mode != current_mode:
            self.set_display_mode(target_mode)

    def retire(self) -> bool:
        self._geometry_commit_handler = None
        return self._retained.retire()


__all__ = [
    "ClockGeometryVariantState",
    "ClockGeometryVariantStore",
    "ClockPresentationConfig",
    "ClockPresentationModel",
    "ClockPresentationSnapshot",
    "ClockPresentationStyle",
    "derive_clock_variant_geometry",
    "RetainedClockPresentation",
    "normalize_clock_display_mode",
]
