"""Stable retained Weather presentation model and packaged-icon bridge.

``WeatherRuntimeService`` keeps provider, cache, refresh, retry and generation
ownership.  This module implements only its detached consumer protocol and
projects accepted state into one retained QML item.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass, replace
from html import escape
from typing import Any

from PySide6.QtCore import QObject, Property, Signal
from PySide6.QtGui import QColor

from core.settings.default_contract import require_canonical_default
from ui.resources.assets import resource_exists, resource_url
from core.settings.shadow_direction import (
    resolve_directional_extensions,
    resolve_signed_offset,
)
from rendering.quick.shadow_snapshot import QuickShadowSnapshot
from rendering.custom_child_geometry import CustomChildSize, child_role_map, clamp_child_geometry
from rendering.widget_descriptors import get_widget_runtime_descriptor

from .theme_projection import (
    ReadsThemeColours,
    drawn_card_corners,
    resolve_soft_text_shadow,
    resolve_card_surface_colors,
    resolve_primary_text_color,
    resolve_rgba_role,
)

from .work_suspension import ProviderWorkSuspension
from .host import (
    ORDINARY_CARD_SHADOW_BASE,
    ORDINARY_TEXT_SHADOW_BASE,
    OrdinaryWidgetPresentationHost,
    OverlayCardStyle,
    OverlayWidgetGeometry,
    RetainedOverlayWidget,
)


_WEATHER_SETTINGS_TARGET = "weather_location"
_WEATHER_CODE_ICON_MAP: tuple[tuple[frozenset[int], str], ...] = (
    (frozenset({0}), "clear-day.png"),
    (frozenset({1, 2}), "partly-cloudy-day.png"),
    (frozenset({3}), "overcast-day.png"),
    (frozenset({45, 48}), "fog-day.png"),
    (frozenset({51, 53, 55, 56, 57}), "drizzle.png"),
    (frozenset({61, 63, 65, 80, 81, 82}), "rain.png"),
    (frozenset({66, 67}), "hail.png"),
    (frozenset({71, 73, 75, 77, 85, 86}), "snow.png"),
    (frozenset({95, 96, 99}), "thunderstorms-day.png"),
)
_CONDITION_ICON_MAP: tuple[tuple[str, str], ...] = (
    ("clear", "clear-day.png"),
    ("partly", "partly-cloudy-day.png"),
    ("overcast", "overcast-day.png"),
    ("cloud", "partly-cloudy-day.png"),
    ("fog", "fog-day.png"),
    ("haze", "haze-day.png"),
    ("smoke", "smoke.png"),
    ("drizzle", "drizzle.png"),
    ("rain", "rain.png"),
    ("snow", "snow.png"),
    ("sleet", "partly-cloudy-day-sleet.png"),
    ("thunder", "thunderstorms-day-rain.png"),
)
_DETAIL_ICON_FILES = {
    "rain": "detail/umbrella.png",
    "humidity": "detail/humidity.png",
    "wind": "detail/wind.png",
}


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


def _with_alpha(rgba: tuple[int, int, int, int], scale: float) -> QColor:
    color = QColor(*rgba)
    color.setAlpha(max(0, min(255, int(round(color.alpha() * float(scale))))))
    return color


def _optional_float(value: object) -> float | None:
    try:
        return None if value is None else float(value)
    except (TypeError, ValueError):
        return None


def _file_source(filename: str, *, presented: bool = False) -> str:
    """Return one packaged Weather asset URI without runtime image processing.

    Dynamic condition/detail art uses pre-presented PNGs (shadow/tint already
    baked into the asset), so the retained QML path performs no colour-overlay,
    blur or per-frame image effect work.
    """

    prefix = "weather/presented" if presented else "weather"
    name = f"{prefix}/{filename}"
    return resource_url(name) if resource_exists(name) else ""


def _condition_icon_source(
    weather_code: object,
    condition: str,
    is_day: bool,
) -> str:
    icon_name = ""
    try:
        code = int(weather_code) if weather_code is not None else None
    except (TypeError, ValueError):
        code = None
    if code is not None:
        for codes, candidate in _WEATHER_CODE_ICON_MAP:
            if code in codes:
                icon_name = candidate
                break
    if not icon_name:
        lowered = condition.lower()
        for keyword, candidate in _CONDITION_ICON_MAP:
            if keyword in lowered:
                icon_name = candidate
                break
    if not icon_name:
        return ""
    candidates = [icon_name]
    if not is_day:
        if "-day" in icon_name:
            candidates.insert(0, icon_name.replace("-day", "-night"))
        elif icon_name.endswith(".png"):
            candidates.insert(0, f"{icon_name[:-4]}-night.png")
    for candidate in candidates:
        source = _file_source(candidate, presented=True)
        if source:
            return source
    return ""


@dataclass(frozen=True)
class WeatherPresentationConfig:
    """Resolved presentation inputs for one Weather instance."""

    widget_id: str
    location: str
    font_family: str
    font_size: int
    text_color: tuple[int, int, int, int]
    show_background: bool
    background_color: tuple[int, int, int, int]
    background_opacity: float
    border_color: tuple[int, int, int, int]
    border_opacity: float
    show_forecast: bool
    show_five_day_forecast: bool
    show_condition_icon: bool
    icon_alignment: str
    icon_size: int
    show_details_row: bool
    detail_icon_size: int

    @classmethod
    def from_mapping(
        cls,
        values: Mapping[str, object],
        *,
        widget_id: str = "weather",
    ) -> "WeatherPresentationConfig":
        """Normalize Weather state with canonical defaults as the repair baseline."""

        defaults = require_canonical_default("widgets.weather")
        if not isinstance(defaults, Mapping):
            raise TypeError("Canonical widgets.weather default must be a mapping")
        merged = dict(defaults)
        merged.update(values if isinstance(values, Mapping) else {})

        default_alignment = str(defaults["icon_alignment"]).upper()
        alignment = str(merged["icon_alignment"] or default_alignment).upper()
        if alignment not in {"LEFT", "RIGHT", "NONE"}:
            alignment = default_alignment
        return cls(
            widget_id=str(widget_id or "weather"),
            location=str(merged["location"] or defaults["location"]).strip(),
            font_family=str(merged["font_family"] or defaults["font_family"]),
            font_size=_bounded_int(merged["font_size"], int(defaults["font_size"]), 8, 256),
            text_color=_rgba(merged["color"], tuple(defaults["color"])),
            show_background=_as_bool(merged["show_background"], bool(defaults["show_background"])),
            background_color=_rgba(merged["bg_color"], tuple(defaults["bg_color"])),
            background_opacity=_bounded_float(merged["bg_opacity"], float(defaults["bg_opacity"]), 0.0, 1.0),
            border_color=_rgba(merged["border_color"], tuple(defaults["border_color"])),
            border_opacity=_bounded_float(merged["border_opacity"], float(defaults["border_opacity"]), 0.0, 1.0),
            show_forecast=_as_bool(merged["show_forecast"], bool(defaults["show_forecast"])),
            show_five_day_forecast=_as_bool(merged["show_five_day_forecast"], bool(defaults["show_five_day_forecast"])),
            show_condition_icon=_as_bool(merged["show_condition_icon"], bool(defaults["show_condition_icon"])),
            icon_alignment=alignment,
            icon_size=_bounded_int(merged["icon_size"], int(defaults["icon_size"]), 32, 256),
            show_details_row=_as_bool(merged["show_details_row"], bool(defaults["show_details_row"])),
            detail_icon_size=_bounded_int(merged["detail_icon_size"], int(defaults["detail_icon_size"]), 8, 96),
        )

    @classmethod
    def from_widgets_mapping(
        cls,
        widgets: Mapping[str, object],
    ) -> "WeatherPresentationConfig":
        """Project canonical Weather settings without leaking persistence ownership."""

        defaults = require_canonical_default("widgets.weather")
        values = widgets.get("weather", {})
        if not isinstance(defaults, Mapping):
            raise TypeError("Canonical widgets.weather default must be a mapping")
        if not isinstance(values, Mapping):
            values = {}
        merged = dict(defaults)
        merged.update(values)
        config = cls.from_mapping(merged)
        card_background, card_border = resolve_card_surface_colors(
            values=values,
            defaults=defaults,
            background_color=config.background_color,
            background_opacity=config.background_opacity,
            border_color=config.border_color,
            border_opacity=config.border_opacity,
        )
        text_color = resolve_primary_text_color(
            values=values,
            defaults=defaults,
            text_color=config.text_color,
        )
        return replace(
            config,
            text_color=text_color,
            background_color=card_background,
            background_opacity=1.0,
            border_color=card_border,
            border_opacity=1.0,
        )


@dataclass(frozen=True)
class WeatherPresentationStyle:
    card_style: OverlayCardStyle
    text_shadow_enabled: bool
    text_shadow_soft: bool
    text_shadow_color: QColor
    text_shadow_offset_x: float
    text_shadow_offset_y: float

    @classmethod
    def project(
        cls,
        config: WeatherPresentationConfig,
        shadow_values: Mapping[str, object],
        *,
        border_width: float = 4.0,
    ) -> "WeatherPresentationStyle":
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
        shadow_rgba = shadow.color
        frame_opacity = shadow.frame_opacity
        text_opacity = shadow.text_opacity
        return cls(
            card_style=OverlayCardStyle(
                shell_enabled=config.show_background,
                background_color=_with_alpha(
                    config.background_color, config.background_opacity
                ),
                border_color=_with_alpha(config.border_color, config.border_opacity),
                border_width=max(0.0, float(border_width)),
                **drawn_card_corners("weather"),
                padding=14.0,
                shadow_enabled=(
                    config.show_background
                    and shadow.enabled
                ),
                shadow_color=_with_alpha(shadow_rgba, frame_opacity),
                shadow_blur=min(80.0, shadow.blur_radius),
                shadow_offset_x=card_offset[0],
                shadow_offset_y=card_offset[1],
                shadow_extend_left=card_extensions[0],
                shadow_extend_top=card_extensions[1],
                shadow_extend_right=card_extensions[2],
                shadow_extend_bottom=card_extensions[3],
            ),
            text_shadow_enabled=shadow.text_enabled,
            text_shadow_soft=resolve_soft_text_shadow(
                shadow, bare_ink=None if config.show_background else config.text_color),
            text_shadow_color=_with_alpha(shadow_rgba, text_opacity),
            text_shadow_offset_x=text_offset[0],
            text_shadow_offset_y=text_offset[1],
        )


@dataclass(frozen=True)
class WeatherPresentationSnapshot:
    config: WeatherPresentationConfig
    style: WeatherPresentationStyle
    view_state: str
    location_text: str
    condition_text: str
    temperature_text: str
    forecast_text: str
    forecast_days: tuple[str, ...]
    forecast_cards: tuple[tuple[str, str, str], ...]
    error_text: str
    condition_icon_source: str
    rain_text: str
    humidity_text: str
    wind_text: str
    from_cache: bool


# Neutral data shaped like a real fetch: one row of each kind, five daily lines.
_MEASUREMENT_SAMPLE: Mapping[str, Any] = {
    "temperature": 20,
    "condition": "partly cloudy",
    "weather_code": 2,
    "is_day": 1,
    "precipitation_probability": 10,
    "humidity": 50,
    "windspeed": 10.0,
    "forecast": "Tomorrow: 20°C / Partly Cloudy",
    "forecast_days": [f"{day}: 20°C / Partly Cloudy" for day in ("MON", "TUE", "WED", "THU", "FRI")],
}


def _initial_snapshot(
    config: WeatherPresentationConfig,
    style: WeatherPresentationStyle,
) -> WeatherPresentationSnapshot:
    missing = not bool(config.location)
    return WeatherPresentationSnapshot(
        config=config,
        style=style,
        view_state="missing" if missing else "loading",
        location_text="Weather location required" if missing else config.location.title(),
        condition_text="Open Weather Settings" if missing else "Loading weather…",
        temperature_text="",
        forecast_text="",
        forecast_days=(),
        forecast_cards=(),
        error_text="",
        condition_icon_source="",
        rain_text="0%",
        humidity_text="0%",
        wind_text="0.0 km/h",
        from_cache=False,
    )


class WeatherPresentationModel(ReadsThemeColours, QObject):
    """Stable Weather runtime consumer and QML-facing state model."""

    THEME_COLOURS = ("separatorColor",)
    stateChanged = Signal()
    # Forecast delegates are stable while content extent and presentation
    # settings change during live editing; refresh the Repeater only on data.
    forecastDaysChanged = Signal()
    customGeometryChanged = Signal()

    def __init__(
        self,
        config: WeatherPresentationConfig,
        style: WeatherPresentationStyle,
        runtime_service: Any | None = None,
        *,
        parent: QObject | None = None,
    ) -> None:
        super().__init__(parent)
        self._runtime_service = runtime_service
        self._snapshot = _initial_snapshot(config, style)
        self._active = False
        self._retired = False
        self._work_suspension = ProviderWorkSuspension("Weather")
        self._content_extent: tuple[int, int] | None = None
        descriptor = get_widget_runtime_descriptor(config.widget_id)
        if descriptor is None:
            raise RuntimeError(f"Missing runtime descriptor for {config.widget_id!r}")
        self._custom_child_roles = child_role_map(descriptor.custom_child_roles)
        self._custom_child_geometry: dict[str, CustomChildSize] = {
            role_id: CustomChildSize() for role_id in self._custom_child_roles
        }

    def set_runtime_service(self, runtime_service: Any) -> None:
        """Accept the neutral owner injected by ``WidgetRuntimeManager``."""

        if self._retired:
            raise RuntimeError("cannot inject a retired Weather presentation model")
        if self._active and runtime_service is not self._runtime_service:
            raise RuntimeError("cannot replace the active Weather runtime service")
        self._runtime_service = runtime_service

    @property
    def config(self) -> WeatherPresentationConfig:
        return self._snapshot.config

    @property
    def style(self) -> WeatherPresentationStyle:
        return self._snapshot.style

    @property
    def is_active(self) -> bool:
        return self._active and not self._retired

    def _admission_settled(self) -> bool:
        """Whether the model shows a loaded state (content, empty or error), not its initial loading one: the admission stops the provider at the first such state (``ProviderWorkSuspension.admitted``)."""
        return self._snapshot.view_state != "loading"

    def set_presentation_covered(self, covered: bool) -> bool:
        """The display's widget work suspension edge (the Expanded Visualizer's cover, or the saver paused): the
        provider's cadence stops while suspended and refreshes once at resume if one fell due
        (``rendering.quick.widgets.work_suspension``). Bound by the retained presentation to its widget's cover edge."""
        return self._work_suspension.apply(covered, self._runtime_service, active=self._active and not self._retired)

    def activate(self, thread_manager: Any) -> None:
        if self._retired:
            raise RuntimeError("cannot activate a retired Weather presentation model")
        if self._active:
            return
        service = self._runtime_service
        if service is None:
            raise RuntimeError("Weather runtime service is not configured")
        service.attach_consumer(self)
        service.set_thread_manager(thread_manager)
        current_location = str(getattr(service, "location", "") or "").strip()
        if current_location.casefold() != self.config.location.casefold():
            service.set_location(self.config.location)
        self._active = True
        if not self.config.location:
            service.stop()
            self._replace_snapshot(_initial_snapshot(self.config, self.style))
            return
        if not service.has_cached_data():
            self._replace_snapshot(_initial_snapshot(self.config, self.style))
        if not service.start(immediate_refresh_on_miss=False):
            self.on_weather_error("Weather runtime service failed to start")
            return
        self._work_suspension.admitted(
            self._runtime_service, self.stateChanged, active=lambda: self._active and not self._retired, settled=self._admission_settled
        )

    def retire(self) -> None:
        if self._retired:
            return
        self._retired = True
        self._work_suspension.retire()          # no admission wait or queued stop outlives the model
        self._active = False
        service = self._runtime_service
        if service is None:
            return
        service.stop()
        service.detach_consumer(self)

    def apply_config(self, config: WeatherPresentationConfig) -> bool:
        if config == self.config:
            return False
        previous_location = self.config.location
        if config.location != previous_location:
            # Publish the new location and its loading/missing state as one
            # coherent snapshot; never expose new config with old-place data.
            self._snapshot = replace(self._snapshot, config=config)
            self._apply_location_change(config.location)
        else:
            self._replace_snapshot(replace(self._snapshot, config=config))
        return True

    def _apply_location_change(self, location: str) -> None:
        service = self._runtime_service
        if service is None:
            self._replace_snapshot(_initial_snapshot(self.config, self.style))
            return
        was_running = service.is_running()
        service.set_location(location)
        self._replace_snapshot(_initial_snapshot(self.config, self.style))
        if not self.is_active or not location:
            service.stop()
            return
        if was_running and service.is_running():
            service.fetch_weather()
        elif not service.start(immediate_refresh_on_miss=True):
            self.on_weather_error("Weather runtime service failed to start")

    def apply_style(self, style: WeatherPresentationStyle) -> bool:
        if style == self.style:
            return False
        self._replace_snapshot(replace(self._snapshot, style=style))
        return True

    def is_weather_consumer_alive(self) -> bool:
        return self.is_active

    def weather_pending_first_show(self) -> bool:
        return self.is_active and self._snapshot.view_state == "loading"

    def set_content_extent(
        self, width: float | None, height: float | None
    ) -> bool:
        """Apply one CUSTOM-only Weather reflow box."""

        if width is None or height is None:
            return self.clear_content_extent()
        try:
            resolved_width = int(round(float(width)))
            resolved_height = int(round(float(height)))
        except (TypeError, ValueError):
            return False
        resolved_width = max(420, min(4000, resolved_width))
        resolved_height = max(220, min(4000, resolved_height))
        extent = (resolved_width, resolved_height)
        if extent == self._content_extent:
            return False
        self._content_extent = extent
        self.stateChanged.emit()
        return True

    def clear_content_extent(self) -> bool:
        if self._content_extent is None:
            return False
        self._content_extent = None
        self.stateChanged.emit()
        return True

    def set_custom_child_geometry(self, child_geometry: object) -> bool:
        """Project persisted Weather child geometry into retained presentation state."""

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

    @Property(bool, notify=stateChanged)
    def contentExtentActive(self) -> bool:
        return self._content_extent is not None

    @Property(float, notify=stateChanged)
    def contentExtentWidth(self) -> float:
        return float(self._content_extent[0]) if self._content_extent is not None else 0.0

    @Property(float, notify=stateChanged)
    def contentExtentHeight(self) -> float:
        return float(self._content_extent[1]) if self._content_extent is not None else 0.0

    def request_refresh(self) -> bool:
        """Request the existing runtime owner to perform a manual refresh."""

        if (
            not self.is_active
            or not self.config.location
            or self._runtime_service is None
        ):
            return False
        try:
            self._runtime_service.fetch_weather()
        except Exception:
            return False
        return True

    def on_weather_state(self, data: Mapping[str, Any], *, from_cache: bool) -> None:
        if not self.is_weather_consumer_alive():
            return
        self._publish_data(data, from_cache=from_cache)

    def present_measurement_sample(self) -> None:
        """Show the steady state a configured card reaches once data arrives.

        Used only to measure the card's size (Settings Arrange measures through
        this family's own QML): the ready rows and, when enabled, the 5-day band
        are laid out from neutral values through the normal data path. A card
        with no location stays in its "location required" state, as it would.
        """

        if self._snapshot.view_state == "missing":
            return
        self._publish_data(_MEASUREMENT_SAMPLE, from_cache=True)

    def apply_weather_data(self, data: Mapping[str, Any]) -> None:
        if not self.is_weather_consumer_alive():
            return
        self._publish_data(data, from_cache=self._snapshot.from_cache)

    def on_weather_error(self, error: str) -> None:
        if not self.is_weather_consumer_alive():
            return
        if self._snapshot.view_state == "ready":
            self._replace_snapshot(replace(self._snapshot, error_text=str(error)))
            return
        self._replace_snapshot(
            replace(
                self._snapshot,
                view_state="error",
                condition_text="Weather unavailable",
                error_text=str(error),
            )
        )

    @staticmethod
    def _daily_cards(rows: object) -> tuple[tuple[str, str, str], ...]:
        """Project existing retained daily lines into weekday, temperature and packaged icon.

        Both fresh provider data and older on-disk caches use these same lines;
        this adds no network request, cache schema or background processing.
        """
        if not isinstance(rows, (list, tuple)):
            return ()
        cards: list[tuple[str, str, str]] = []
        days = {"MON", "TUE", "WED", "THU", "FRI", "SAT", "SUN"}
        for row in rows[:5]:
            label, separator, detail = str(row).partition(":")
            weekday = label.strip().upper()[:3]
            if not separator or weekday not in days:
                return ()
            temperature, separator, condition = detail.partition("/")
            if not separator or not temperature.strip():
                return ()
            icon = _condition_icon_source(None, condition.strip(), True)
            cards.append((weekday, temperature.strip().replace("°C", "°"), icon))
        return tuple(cards) if len(cards) == 5 else ()

    def _publish_data(self, data: Mapping[str, Any], *, from_cache: bool) -> None:
        temperature = data.get("temperature")
        condition = data.get("condition")
        location = data.get("location") or data.get("name") or self.config.location
        weather_code = data.get("weather_code")
        is_day = data.get("is_day", 1)
        if temperature is None and isinstance(data.get("main"), Mapping):
            temperature = data["main"].get("temp")
        if condition is None and isinstance(data.get("weather"), list) and data["weather"]:
            weather_entry = data["weather"][0]
            if isinstance(weather_entry, Mapping):
                condition = weather_entry.get("main") or weather_entry.get("description")
                weather_code = weather_entry.get("id") or weather_code
                is_day = weather_entry.get("is_day", is_day)
        temp = _optional_float(temperature)
        temp = 0.0 if temp is None else temp
        condition_text = str(condition or "Unknown").title()
        try:
            is_day_value = bool(int(is_day))
        except (TypeError, ValueError):
            is_day_value = bool(is_day)
        precipitation = _optional_float(data.get("precipitation_probability"))
        humidity = _optional_float(data.get("humidity"))
        wind = _optional_float(data.get("windspeed"))
        if humidity is None and isinstance(data.get("main"), Mapping):
            humidity = _optional_float(data["main"].get("humidity"))
        if wind is None and isinstance(data.get("wind"), Mapping):
            wind = _optional_float(data["wind"].get("speed"))
        self._replace_snapshot(
            replace(
                self._snapshot,
                view_state="ready",
                location_text=str(location or self.config.location).title(),
                condition_text=condition_text,
                temperature_text=f"{temp:.0f}°C",
                forecast_text=str(data.get("forecast") or ""),
                forecast_days=tuple(
                    str(row).strip()
                    for row in (data.get("forecast_days") or ())[:5]
                    if str(row).strip()
                ) if isinstance(data.get("forecast_days"), (tuple, list)) else (),
                forecast_cards=self._daily_cards(data.get("forecast_days")),
                error_text="",
                condition_icon_source=_condition_icon_source(
                    weather_code, condition_text, is_day_value
                ),
                rain_text=f"{(precipitation or 0.0):.0f}%",
                humidity_text=f"{(humidity or 0.0):.0f}%",
                wind_text=f"{(wind or 0.0):.1f} km/h",
                from_cache=bool(from_cache),
            )
        )

    def _replace_snapshot(self, snapshot: WeatherPresentationSnapshot) -> None:
        if snapshot == self._snapshot:
            return
        daily_changed = snapshot.forecast_cards != self._snapshot.forecast_cards
        self._snapshot = snapshot
        if daily_changed:
            self.forecastDaysChanged.emit()
        self.stateChanged.emit()

    @Property(str, notify=stateChanged)
    def viewState(self) -> str:
        return self._snapshot.view_state

    @Property(str, notify=stateChanged)
    def locationText(self) -> str:
        return self._snapshot.location_text

    @Property(str, notify=stateChanged)
    def conditionText(self) -> str:
        if self._snapshot.view_state == "ready":
            return f"{self._snapshot.temperature_text} - {self._snapshot.condition_text}"
        return self._snapshot.condition_text

    @Property(str, notify=stateChanged)
    def temperatureText(self) -> str:
        return self._snapshot.temperature_text

    @Property(float, notify=stateChanged)
    def temperatureFontSize(self) -> float:
        return self.conditionFontSize * 0.81

    @Property(str, notify=stateChanged)
    def conditionMarkup(self) -> str:
        # Two requested 10% reductions; condition text retains its authored size.
        # Escape provider text before admitting it to Qt's rich-text parser.
        if self._snapshot.view_state != "ready":
            return escape(self.conditionText)
        return (
            f'<span style="font-size: {self.temperatureFontSize:g}pt">'
            f'{escape(self._snapshot.temperature_text)}</span> - '
            f'{escape(self._snapshot.condition_text)}'
        )

    @Property(str, notify=stateChanged)
    def forecastText(self) -> str:
        return self._snapshot.forecast_text

    @Property(str, notify=stateChanged)
    def extendedForecastText(self) -> str:
        return "\n".join(self._snapshot.forecast_days)

    @Property("QVariantList", notify=forecastDaysChanged)
    def forecastDayCards(self) -> list[dict[str, str]]:
        return [
            {"day": day, "temperature": temperature, "icon": icon}
            for day, temperature, icon in self._snapshot.forecast_cards
        ]

    @Property(bool, notify=stateChanged)
    def extendedForecastAvailable(self) -> bool:
        """Whether retained data can populate Weather's expanded forecast band.

        The presentation owns the geometry admission threshold because only QML
        knows the current compact intrinsic height. This prevents a horizontal-only
        CUSTOM edit from accidentally revealing richer vertical content.
        """

        return bool(
            self._snapshot.view_state == "ready"
            and self.config.show_five_day_forecast
            and len(self._snapshot.forecast_cards) == 5
        )

    @Property(str, notify=stateChanged)
    def errorText(self) -> str:
        return self._snapshot.error_text

    @Property(str, notify=stateChanged)
    def conditionIconSource(self) -> str:
        return self._snapshot.condition_icon_source

    def _detail_icon_source(self, name: str) -> str:
        # Dark text means a light card: the pale glyphs vanish there, so it takes their pre-made dark twins.
        dark_ink = QColor(*self.config.text_color).lightnessF() < 0.5
        return _file_source(_DETAIL_ICON_FILES[name].replace("detail/", "detail/dark/" if dark_ink else "detail/"),
                            presented=True)

    @Property(str, notify=stateChanged)
    def rainIconSource(self) -> str:
        return self._detail_icon_source("rain")

    @Property(str, notify=stateChanged)
    def humidityIconSource(self) -> str:
        return self._detail_icon_source("humidity")

    @Property(str, notify=stateChanged)
    def windIconSource(self) -> str:
        return self._detail_icon_source("wind")

    @Property(str, notify=stateChanged)
    def rainText(self) -> str:
        return self._snapshot.rain_text

    @Property(str, notify=stateChanged)
    def humidityText(self) -> str:
        return self._snapshot.humidity_text

    @Property(str, notify=stateChanged)
    def windText(self) -> str:
        return self._snapshot.wind_text

    @Property(str, notify=stateChanged)
    def fontFamily(self) -> str:
        return self.config.font_family

    @Property(float, notify=stateChanged)
    def fontSize(self) -> float:
        return float(self.config.font_size)

    @Property(float, notify=stateChanged)
    def conditionFontSize(self) -> float:
        return float(max(10, int(self.config.font_size * 0.8)))

    @Property(float, notify=stateChanged)
    def detailFontSize(self) -> float:
        return float(max(8, int(self.config.font_size * 0.5)))

    @Property(QColor, notify=stateChanged)
    def textColor(self) -> QColor:
        return QColor(*self.config.text_color)

    @Property(str, notify=stateChanged)
    def iconAlignment(self) -> str:
        return self.config.icon_alignment

    @Property(float, notify=stateChanged)
    def iconSize(self) -> float:
        return float(self.config.icon_size)

    @Property(float, notify=stateChanged)
    def detailIconSize(self) -> float:
        return float(max(30, self.config.detail_icon_size))

    @Property(bool, notify=stateChanged)
    def showConditionIcon(self) -> bool:
        return (
            self._snapshot.view_state == "ready"
            and self.config.show_condition_icon
            and self.config.icon_alignment != "NONE"
            and bool(self._snapshot.condition_icon_source)
        )

    @Property(bool, notify=stateChanged)
    def showDetails(self) -> bool:
        return self._snapshot.view_state == "ready" and self.config.show_details_row

    @Property(bool, notify=stateChanged)
    def showForecast(self) -> bool:
        return (
            self._snapshot.view_state == "ready"
            and self.config.show_forecast
            and bool(self._snapshot.forecast_text)
        )

    @Property(bool, notify=stateChanged)
    def textShadowEnabled(self) -> bool:
        return self.style.text_shadow_enabled

    @Property(bool, notify=stateChanged)
    def textShadowSoft(self) -> bool:
        return self.style.text_shadow_soft

    @Property(QColor, notify=stateChanged)
    def textShadowColor(self) -> QColor:
        return QColor(self.style.text_shadow_color)

    @Property(float, notify=stateChanged)
    def textShadowOffsetX(self) -> float:
        return self.style.text_shadow_offset_x

    @Property(float, notify=stateChanged)
    def textShadowOffsetY(self) -> float:
        return self.style.text_shadow_offset_y

    @Property(QColor, notify=stateChanged)
    def separatorColor(self) -> QColor:
        color = QColor(*self.config.text_color)
        color.setAlpha(max(0, min(255, int(round(color.alpha() * 0.55)))))
        fallback = (color.red(), color.green(), color.blue(), color.alpha())
        resolved = resolve_rgba_role(
            "weather.separator",
            local_roles={"local.separator": fallback},
            fallback=fallback,
        )
        return QColor(*resolved)


class RetainedWeatherPresentation:
    """One retained Weather item bound to one neutral runtime service."""

    def __init__(
        self,
        *,
        host: OrdinaryWidgetPresentationHost,
        model: WeatherPresentationModel,
        geometry: OverlayWidgetGeometry,
        fade_opacity: float = 1.0,
        on_settings_requested: Callable[[str], None] | None = None,
    ) -> None:
        self._model = model
        self._on_settings_requested = on_settings_requested
        self._retained: RetainedOverlayWidget = host.create_family_widget(
            "weather",
            initial_properties={"weatherModel": model},
            object_name=model.config.widget_id,
            model_identity=model.config.widget_id,
            geometry=geometry,
            fade_opacity=fade_opacity,
            card_style=model.style.card_style,
        )
        self._retained.add_retirement_callback(model.retire)
        # Suspended work (Expanded cover, or paused) stops the provider's cadence; nothing is retired.
        self._retained.set_cover_handler(model.set_presentation_covered)
        self._retained.set_custom_layout_size_payload_handler(
            self._apply_custom_layout_size_payload
        )
        signal = getattr(self._retained.item, "settingsRequested", None)
        if signal is not None and hasattr(signal, "connect"):
            signal.connect(self._handle_settings_requested)
        refresh_signal = getattr(self._retained.item, "refreshRequested", None)
        if refresh_signal is not None and hasattr(refresh_signal, "connect"):
            refresh_signal.connect(self._model.request_refresh)

    @property
    def item(self):
        return self._retained.item

    @property
    def model(self) -> WeatherPresentationModel:
        return self._model

    def activate(self, thread_manager: Any) -> None:
        self._model.activate(thread_manager)

    def set_geometry(self, geometry: OverlayWidgetGeometry) -> None:
        self._retained.set_geometry(geometry)

    def _apply_custom_layout_size_payload(
        self,
        payload: Mapping[str, object],
    ) -> None:
        # Side handles may carry one logical content box. Current-format older
        # per-value size keys stay ignored so Settings retains authored values.
        extent = payload.get("content_extent") if isinstance(payload, Mapping) else None
        if isinstance(extent, (tuple, list)) and len(extent) == 2:
            self._model.set_content_extent(extent[0], extent[1])
        else:
            self._model.clear_content_extent()
        child_geometry = payload.get("child_geometry") if isinstance(payload, Mapping) else None
        self._model.set_custom_child_geometry(child_geometry)

    def set_fade_opacity(self, opacity: float) -> None:
        self._retained.set_fade_opacity(opacity)

    def apply_config(
        self,
        config: WeatherPresentationConfig,
        shadow_values: Mapping[str, object],
        *,
        border_width: float = 4.0,
    ) -> None:
        self._model.apply_config(config)
        style = WeatherPresentationStyle.project(
            config,
            shadow_values,
            border_width=border_width,
        )
        self._model.apply_style(style)
        self._retained.set_card_style(style.card_style)

    def _handle_settings_requested(self, target: str) -> None:
        if self._on_settings_requested is not None:
            self._on_settings_requested(str(target))

    def retire(self) -> bool:
        return self._retained.retire()


__all__ = [
    "RetainedWeatherPresentation",
    "WeatherPresentationConfig",
    "WeatherPresentationModel",
    "WeatherPresentationSnapshot",
    "WeatherPresentationStyle",
]
