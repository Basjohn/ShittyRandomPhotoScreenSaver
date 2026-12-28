"""Retained whole-system CPU/RAM/Uptime/Network/GPU card presentation.

The model consumes one generation-shared immutable sample. It owns no timer,
worker, source handle or history and exposes only stable fixed-capacity card
state to QML.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, replace
from typing import Any

from PySide6.QtCore import QObject, Property, Signal
from PySide6.QtGui import QColor

from core.settings.default_contract import require_canonical_default
from core.settings.shadow_direction import (
    resolve_directional_extensions,
    resolve_signed_offset,
)
from core import gpu_load
from core.system_stats.source import CpuRamSample
from rendering.quick.shadow_snapshot import QuickShadowSnapshot

from .work_suspension import ProviderWorkSuspension
from .host import (
    ORDINARY_CARD_SHADOW_BASE,
    ORDINARY_TEXT_SHADOW_BASE,
    OrdinaryWidgetPresentationHost,
    OverlayCardStyle,
    OverlayWidgetGeometry,
)
from .logos import SYSTEM_STATS_ICON
from .card_scaffold import CustomChildren, RetainedCard, custom_child_geometry
from .card_values import as_bool, bounded_float, bounded_int, rgba, with_alpha
from .theme_projection import (
    drawn_card_corners,
    resolve_soft_text_shadow,
    tile_wash,
    resolve_card_surface_colors,
    resolve_header_colors,
    resolve_primary_text_color,
    resolve_rgba_role,
)


_DEFAULTS = require_canonical_default("widgets.system_stats")
if not isinstance(_DEFAULTS, Mapping):
    raise TypeError("Canonical System Stats defaults must be a mapping")


#: The rows from top to bottom, on the card and over the fullscreen Visualizer: the one place that says so. A card too
#: low for all of them drops them from the end, so the GPU's is among the last to go.
ROW_ORDER = ("cpu", "gpu", "memory", "uptime", "network")

#: What a row over the authored four adds to the card: a panel and its gap as they stand with four, so that every row
#: keeps its height when it comes.
EXTRA_ROW_HEIGHT = 83


@dataclass(frozen=True)
class SystemStatsPresentationConfig:
    font_family: str
    font_size: int
    text_color: tuple[int, int, int, int]
    show_background: bool
    background_color: tuple[int, int, int, int]
    background_opacity: float
    border_color: tuple[int, int, int, int]
    border_opacity: float
    header_fill_color: tuple[int, int, int, int]
    header_border_color: tuple[int, int, int, int]
    header_text_color: tuple[int, int, int, int]
    cpu_accent_color: tuple[int, int, int, int]
    ram_accent_color: tuple[int, int, int, int]
    metric_border_color: tuple[int, int, int, int]
    track_color: tuple[int, int, int, int]
    tip_surface_color: tuple[int, int, int, int]
    tip_border_color: tuple[int, int, int, int]
    tip_text_color: tuple[int, int, int, int]
    show_cpu: bool
    show_memory: bool
    show_uptime: bool
    show_network: bool
    show_gpu: bool
    metric_capacity: int
    authored_width: int

    @classmethod
    def from_widgets_mapping(
        cls, widgets: Mapping[str, object]
    ) -> "SystemStatsPresentationConfig":
        values = widgets.get("system_stats", {}) if isinstance(widgets, Mapping) else {}
        merged = dict(_DEFAULTS)
        if isinstance(values, Mapping):
            merged.update(values)
        config = cls(
            font_family=str(merged.get("font_family") or _DEFAULTS["font_family"]),
            font_size=bounded_int(
                merged.get("font_size"), int(_DEFAULTS["font_size"]), 8, 96
            ),
            text_color=rgba(merged.get("color"), tuple(_DEFAULTS["color"])),
            show_background=as_bool(
                merged.get("show_background"), bool(_DEFAULTS["show_background"])
            ),
            background_color=rgba(merged.get("bg_color"), tuple(_DEFAULTS["bg_color"])),
            background_opacity=bounded_float(
                merged.get("bg_opacity"),
                float(_DEFAULTS["bg_opacity"]),
                0.0,
                1.0,
            ),
            border_color=rgba(
                merged.get("border_color"), tuple(_DEFAULTS["border_color"])
            ),
            border_opacity=bounded_float(
                merged.get("border_opacity"),
                float(_DEFAULTS["border_opacity"]),
                0.0,
                1.0,
            ),
            header_fill_color=rgba(
                merged.get("header_fill_color"),
                tuple(_DEFAULTS["header_fill_color"]),
            ),
            header_border_color=rgba(
                merged.get("header_border_color"),
                tuple(_DEFAULTS["header_border_color"]),
            ),
            header_text_color=rgba(
                merged.get("header_text_color"),
                tuple(_DEFAULTS["header_text_color"]),
            ),
            cpu_accent_color=rgba(
                merged.get("cpu_accent_color"),
                tuple(_DEFAULTS["cpu_accent_color"]),
            ),
            ram_accent_color=rgba(
                merged.get("ram_accent_color"),
                tuple(_DEFAULTS["ram_accent_color"]),
            ),
            metric_border_color=(151, 187, 214, 128),
            track_color=(8, 14, 22, 176),
            tip_surface_color=(43, 43, 43, 255),
            tip_border_color=(154, 154, 154, 200),
            tip_text_color=(255, 255, 255, 255),
            show_cpu=as_bool(merged.get("show_cpu"), bool(_DEFAULTS["show_cpu"])),
            show_memory=as_bool(merged.get("show_memory"), bool(_DEFAULTS["show_memory"])),
            show_uptime=as_bool(merged.get("show_uptime"), bool(_DEFAULTS["show_uptime"])),
            show_network=as_bool(merged.get("show_network"), bool(_DEFAULTS["show_network"])),
            show_gpu=as_bool(merged.get("show_gpu"), bool(_DEFAULTS["show_gpu"])),
            metric_capacity=bounded_int(
                merged.get("metric_capacity"),
                int(_DEFAULTS["metric_capacity"]),
                4,
                4,
            ),
            authored_width=bounded_int(
                merged.get("preferred_width"),
                int(_DEFAULTS["preferred_width"]),
                440,
                900,
            ),
        )
        header_fill, header_border, header_text = resolve_header_colors(
            "system_stats",
            values=values if isinstance(values, Mapping) else {},
            defaults=_DEFAULTS,
            fill=config.header_fill_color,
            border=config.header_border_color,
            text=config.header_text_color,
        )
        card_background, card_border = resolve_card_surface_colors(
            values=values if isinstance(values, Mapping) else {},
            defaults=_DEFAULTS,
            background_color=config.background_color,
            background_opacity=config.background_opacity,
            border_color=config.border_color,
            border_opacity=config.border_opacity,
        )
        text_color = resolve_primary_text_color(
            values=values if isinstance(values, Mapping) else {},
            defaults=_DEFAULTS,
            text_color=config.text_color,
        )
        cpu = resolve_rgba_role(
            "system_stats.cpu.accent",
            local_roles={"local.accent": config.cpu_accent_color},
            fallback=config.cpu_accent_color,
        )
        ram = resolve_rgba_role(
            "system_stats.ram.accent",
            local_roles={"local.accent.alt": config.ram_accent_color},
            fallback=config.ram_accent_color,
        )
        metric_border = resolve_rgba_role(
            "system_stats.metric.border",
            local_roles={"local.border": config.metric_border_color},
            fallback=config.metric_border_color,
        )
        track = resolve_rgba_role(
            "system_stats.metric.track",
            local_roles={"local.surface": config.track_color},
            fallback=config.track_color,
        )
        # The one tooltip look the cards' themes know (the Steam cards' info tips wear it too).
        tip = {part: resolve_rgba_role(f"steam.tooltip.{part}", local_roles={local: colour}, fallback=colour)
               for part, local, colour in (("surface", "local.surface", config.tip_surface_color),
                                           ("border", "local.border", config.tip_border_color),
                                           ("text", "local.text", config.tip_text_color))}
        return replace(
            config,
            tip_surface_color=tip["surface"],
            tip_border_color=tip["border"],
            tip_text_color=tip["text"],
            text_color=text_color,
            background_color=card_background,
            background_opacity=1.0,
            border_color=card_border,
            border_opacity=1.0,
            header_fill_color=header_fill,
            header_border_color=header_border,
            header_text_color=header_text,
            cpu_accent_color=cpu,
            ram_accent_color=ram,
            metric_border_color=metric_border,
            track_color=track,
        )

    @property
    def authored_height(self) -> int:
        """The height for up to ``metric_capacity`` rows; the card's QML adds ``EXTRA_ROW_HEIGHT`` for one more."""
        return 110 + self.metric_capacity * 80


#: The least logical height a card with a row can be given (the descriptor's ``content_extent_minimum_size``).
LEAST_ROWS_HEIGHT = 190


def height_with_rows_again(widgets: Mapping[str, object], extent: tuple[float, float]) -> float | None:
    """The logical height of a box that was sized while the card had nothing to show, now that a row is chosen; None for
    every other box. Only that card is lower than ``LEAST_ROWS_HEIGHT``, and no row fits into it."""
    config = SystemStatsPresentationConfig.from_widgets_mapping(widgets)
    chosen = any(getattr(config, f"show_{row}") for row in ROW_ORDER)
    return float(config.authored_height) if chosen and round(extent[1]) < LEAST_ROWS_HEIGHT else None


def saved_box_extent(widgets: Mapping[str, object], width: float, height: float) -> tuple[float, float]:
    """The logical box of a card the user placed as ``width`` x ``height`` on the display and never gave one of its own
    (only its corner, the wheel or its parts were used): the authored width, and the height of the saved shape.

    Without it the card would take its height from the rows of today, and a box saved with four rows would draw a card of
    five smaller to fit. The shape is whole pixels, so a height within their rounding of a card of four or five rows is
    that card.
    """
    config = SystemStatsPresentationConfig.from_widgets_mapping(widgets)
    logical = config.authored_width * height / width
    rounding = logical * (1.0 / width + 1.0 / height)
    for rows in (config.authored_height, config.authored_height + EXTRA_ROW_HEIGHT):
        if abs(logical - rows) <= rounding:
            logical = float(rows)
    return float(config.authored_width), logical


@dataclass(frozen=True)
class SystemStatsPresentationStyle:
    card_style: OverlayCardStyle
    text_shadow_enabled: bool
    text_shadow_soft: bool
    text_shadow_color: QColor
    text_shadow_offset_x: float
    text_shadow_offset_y: float

    @classmethod
    def project(
        cls,
        config: SystemStatsPresentationConfig,
        shadow_values: Mapping[str, object],
        *,
        border_width: float = 4.0,
    ) -> "SystemStatsPresentationStyle":
        shadow = QuickShadowSnapshot.from_mapping(shadow_values)
        card_offset = resolve_signed_offset(
            shadow.direction, *ORDINARY_CARD_SHADOW_BASE
        )
        card_extensions = resolve_directional_extensions(
            shadow.direction, shadow.frame_extra_offset
        )
        text_offset = resolve_signed_offset(
            shadow.direction,
            ORDINARY_TEXT_SHADOW_BASE[0] + shadow.text_extra_offset,
            ORDINARY_TEXT_SHADOW_BASE[1] + shadow.text_extra_offset,
        )
        return cls(
            card_style=OverlayCardStyle(
                shell_enabled=config.show_background,
                background_color=with_alpha(
                    config.background_color, config.background_opacity
                ),
                border_color=with_alpha(config.border_color, config.border_opacity),
                border_width=max(0.0, float(border_width)),
                **drawn_card_corners("system_stats"),
                padding=0.0,
                shadow_enabled=config.show_background and shadow.enabled,
                shadow_color=with_alpha(shadow.color, shadow.frame_opacity),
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
            text_shadow_color=with_alpha(shadow.color, shadow.text_opacity),
            text_shadow_offset_x=text_offset[0],
            text_shadow_offset_y=text_offset[1],
        )


def _format_bytes(value: int | None) -> str:
    if value is None or value < 0:
        return "Unavailable"
    gib = value / float(1024**3)
    return f"{gib:.1f} GB"


def _format_rate(value: float | None) -> str:
    if value is None or value < 0.0:
        return "—"
    units = ("B/s", "KB/s", "MB/s", "GB/s")
    scaled = float(value)
    unit = units[0]
    for candidate in units[1:]:
        if scaled < 1024.0:
            break
        scaled /= 1024.0
        unit = candidate
    if unit == "B/s":
        return f"{scaled:.0f} {unit}"
    if scaled >= 100.0:
        return f"{scaled:.0f} {unit}"
    if scaled >= 10.0:
        return f"{scaled:.1f} {unit}"
    return f"{scaled:.2f} {unit}"


def _format_uptime(seconds: float | None) -> str:
    if seconds is None or seconds < 0.0:
        return "—"
    total_minutes = int(seconds // 60.0)
    days, remainder = divmod(total_minutes, 24 * 60)
    hours, minutes = divmod(remainder, 60)
    if days:
        return f"{days}d {hours}h"
    if hours:
        return f"{hours}h {minutes}m"
    return f"{minutes}m"


class SystemStatsPresentationModel(CustomChildren, QObject):
    # Dynamic samples are a high-frequency (10 s minimum) presentation edge.
    # Keep them separate from layout/style/config invalidation so one CPU/RAM
    # update does not make QML reevaluate the entire retained card.
    stateChanged = Signal()
    # CUSTOM logical extent is edited per pointer sample. It must not
    # invalidate the immutable colours, labels and metric-selection properties.
    contentExtentChanged = Signal()
    sampleChanged = Signal()
    #: The GPU row comes or goes. Its going is the only change of a sample that moves the card's geometry.
    gpuShownChanged = Signal()
    customGeometryChanged = Signal()
    customChildGeometry = Property("QVariantMap", custom_child_geometry, notify=customGeometryChanged)

    def __init__(
        self,
        config: SystemStatsPresentationConfig,
        style: SystemStatsPresentationStyle,
        *,
        runtime_generation: int | None = None,
        parent: QObject | None = None,
    ) -> None:
        super().__init__(parent)
        self.config = config
        self.style = style
        self._runtime_generation = runtime_generation
        self._runtime_service: Any | None = None
        self._runtime_attached = False
        self._thread_manager: Any | None = None
        self._sample = CpuRamSample("warming", None, "warming", None, None)
        self._gpu_shown = False
        #: Its place is kept from the start where a driver is installed, so the card does not grow as it fades in and
        #: Arrange measures it as the saver shows it. A reading that says there is none gives the place back.
        self._gpu_awaited = config.show_gpu and gpu_load.driver_present()
        #: The last good reading, kept while the row fades out.
        self._gpu_reading: tuple[float, int, float | None] = (0.0, 0, None)
        self._card_shown = False
        self._content_extent: tuple[int, int] | None = None
        self._admit_custom_children("system_stats")
        self._revision = 0
        self._active = False
        self._retired = False
        self._work_suspension = ProviderWorkSuspension("System Stats")
        self._covered = False
        #: Its rows are on screen over the fullscreen Visualizer (the scene controller says so at the overlay's edges).
        self._overlay_shown = False

    @property
    def is_active(self) -> bool:
        return self._active and not self._retired

    def is_system_stats_consumer_alive(self) -> bool:
        return self.is_active

    def set_runtime_service(self, service: Any) -> None:
        if self._retired or self._active:
            raise RuntimeError("cannot replace System Stats runtime after activation")
        if self._runtime_service is service:
            return
        if self._runtime_service is not None:
            raise RuntimeError("System Stats already has a runtime service")
        self._runtime_service = service

    def _admission_settled(self) -> bool:
        """Whether the model shows a loaded state (content, empty or error), not its initial loading one: the admission stops the provider at the first such state (``ProviderWorkSuspension.admitted``)."""
        return self._sample.ram_status != "warming"

    def set_presentation_covered(self, covered: bool) -> bool:
        """The display's widget work suspension edge (the Expanded Visualizer's cover, or the saver paused): the
        provider's cadence stops while suspended and refreshes once at resume if one fell due
        (``rendering.quick.widgets.work_suspension``). Bound by the retained presentation to its widget's cover edge."""
        self._covered = bool(covered)
        return self._apply_work_suspension()

    def set_overlay_shown(self, shown: bool) -> bool:
        """The rows appear over the fullscreen Visualizer, or are gone from it: while they are up this card's own lease
        goes on although the card is covered, so nothing reads a second time and nothing reads for nobody."""
        if self._retired:
            return False
        self._overlay_shown = bool(shown)
        if self._overlay_shown:
            self.card_shown()
        return self._apply_work_suspension()

    def _apply_work_suspension(self) -> bool:
        return self._work_suspension.apply(self._covered and not self._overlay_shown, self._runtime_service,
                                           active=self._active and not self._retired)

    def activate(self, thread_manager: Any | None = None) -> bool:
        if self._retired:
            raise RuntimeError("cannot activate retired System Stats model")
        if self._active:
            return True
        service = self._runtime_service
        if service is None or thread_manager is None:
            raise RuntimeError("System Stats activation requires its shared service")
        self._thread_manager = thread_manager
        service.set_thread_manager(thread_manager)
        service.attach_consumer(self)
        self._runtime_attached = True
        self._active = True
        if not service.start():
            self._active = False
            service.detach_consumer(self)
            self._runtime_attached = False
            raise RuntimeError("System Stats shared service failed to start")
        if self._card_shown:
            self._tell_card_shown()
        self._work_suspension.admitted(
            self._runtime_service, self.sampleChanged, active=lambda: self._active and not self._retired,
            settled=self._admission_settled,
        )
        return True

    def card_shown(self) -> None:
        """The card begins to fade in on its display: from here on a reading may cost the driver's library."""
        if self._card_shown or self._retired:
            return
        self._card_shown = True
        if self._active:
            self._tell_card_shown()

    def _tell_card_shown(self) -> None:
        told = getattr(self._runtime_service, "card_shown", None)
        if callable(told):
            told()

    def _accept_gpu(self, sample: CpuRamSample) -> None:
        """Only a whole reading shows the row; while one is awaited (a restart) the row stays as it is."""
        if sample.gpu_status == "warming":
            return
        shown = (self.config.show_gpu and sample.gpu_status == "ok"
                 and sample.gpu_load_pct is not None and sample.gpu_clock_mhz is not None)
        if shown:
            self._gpu_reading = (float(sample.gpu_load_pct), int(sample.gpu_clock_mhz), sample.gpu_power_w)
        if (shown, False) != (self._gpu_shown, self._gpu_awaited):
            self._gpu_shown, self._gpu_awaited = shown, False
            self.gpuShownChanged.emit()

    def apply_config(self, config: SystemStatsPresentationConfig) -> bool:
        """Live appearance entry (the family binder limits which fields may move)."""
        if self._retired or config == self.config:
            return False
        self.config = config
        self.stateChanged.emit()
        return True

    def apply_style(self, style: SystemStatsPresentationStyle) -> bool:
        if self._retired or style == self.style:
            return False
        self.style = style
        self.stateChanged.emit()
        return True

    def on_system_stats_runtime_snapshot(self, snapshot: Any) -> None:
        if not self.is_active:
            return
        revision = int(getattr(snapshot, "revision", 0))
        sample = getattr(snapshot, "sample", None)
        if revision <= self._revision or not isinstance(sample, CpuRamSample):
            return
        self._revision = revision
        self._sample = sample = self._with_last_rates(sample)
        self._accept_gpu(sample)
        self.sampleChanged.emit()

    def _with_last_rates(self, sample: CpuRamSample) -> CpuRamSample:
        """A reader that starts again needs a second to measure its rates: until then the last ones stay in their rows,
        so numbers that fade in over the fullscreen Visualizer are never dashes first."""
        last, kept = self._sample, {}
        if sample.cpu_status == "warming" and last.cpu_status == "ok":
            kept.update(cpu_status="ok", cpu_pct=last.cpu_pct)
        if sample.network_status == "warming" and last.network_status == "ok":
            kept.update(network_status="ok", network_rx_bps=last.network_rx_bps, network_tx_bps=last.network_tx_bps)
        return replace(sample, **kept) if kept else sample

    def set_content_extent(
        self, width: float | None, height: float | None
    ) -> bool:
        """Apply a CUSTOM-only reflow box without mutating System Stats settings."""

        if width is None or height is None:
            return self.clear_content_extent()
        try:
            resolved_width = int(round(float(width)))
            resolved_height = int(round(float(height)))
        except (TypeError, ValueError):
            return False
        # A Y-only resize may hide trailing *complete* panels.  Reserving a
        # minimum for every enabled metric prevents the requested compaction,
        # and makes the owner hit its floor while the card appears to shrink.
        resolved_width = max(440, min(1800, resolved_width))
        # Without a row the card is as low as its one line, and so may its box be.
        least = LEAST_ROWS_HEIGHT if self.enabled_metric_count or self.gpuPlaceKept else 1
        resolved_height = max(least, min(3000, resolved_height))
        extent = (resolved_width, resolved_height)
        if extent == self._content_extent:
            return False
        self._content_extent = extent
        self.contentExtentChanged.emit()
        return True

    def clear_content_extent(self) -> bool:
        if self._content_extent is None:
            return False
        self._content_extent = None
        self.contentExtentChanged.emit()
        return True

    def retire(self) -> None:
        if self._retired:
            return
        self._retired = True
        self._work_suspension.retire()          # no admission wait or queued stop outlives the model
        self._active = False
        if self._runtime_service is not None and self._runtime_attached:
            self._runtime_service.stop()
            self._runtime_service.detach_consumer(self)
        self._runtime_attached = False
        self._runtime_service = None
        self._thread_manager = None

    @Property(str, constant=True)
    def headerText(self) -> str:
        return "System Stats"

    @Property(str, constant=True)
    def iconSource(self) -> str:
        return SYSTEM_STATS_ICON

    @Property(str, notify=sampleChanged)
    def cpuValue(self) -> str:
        if self._sample.cpu_status != "ok" or self._sample.cpu_pct is None:
            return "—"
        return f"{round(self._sample.cpu_pct)}%"

    @Property(float, notify=sampleChanged)
    def cpuPercent(self) -> float:
        return (
            max(0.0, min(100.0, float(self._sample.cpu_pct)))
            if self._sample.cpu_status == "ok" and self._sample.cpu_pct is not None
            else 0.0
        )

    @Property(str, notify=sampleChanged)
    def cpuDetail(self) -> str:
        if self._sample.cpu_status == "warming":
            return "Measuring"
        if self._sample.cpu_status != "ok":
            return "Whole-system CPU unavailable"
        return "Across all logical processors"

    @Property(str, notify=sampleChanged)
    def ramValue(self) -> str:
        if (
            self._sample.ram_status != "ok"
            or self._sample.ram_used_bytes is None
            or self._sample.ram_total_bytes is None
        ):
            return "—"
        return f"{round(self.ramPercent)}%"

    @Property(float, notify=sampleChanged)
    def ramPercent(self) -> float:
        used = self._sample.ram_used_bytes
        total = self._sample.ram_total_bytes
        if (
            self._sample.ram_status != "ok"
            or used is None
            or total is None
            or total <= 0
        ):
            return 0.0
        return max(0.0, min(100.0, 100.0 * used / total))

    @Property(str, notify=sampleChanged)
    def ramDetail(self) -> str:
        if self._sample.ram_status != "ok":
            return "Whole-system memory unavailable"
        return f"{_format_bytes(self._sample.ram_used_bytes)} of {_format_bytes(self._sample.ram_total_bytes)} used"

    @Property(str, notify=sampleChanged)
    def uptimeValue(self) -> str:
        if self._sample.uptime_status != "ok":
            return "—"
        return _format_uptime(self._sample.uptime_seconds)

    @Property(str, notify=sampleChanged)
    def uptimeDetail(self) -> str:
        if self._sample.uptime_status != "ok":
            return "System uptime unavailable"
        return "Since system boot"

    @Property(str, notify=sampleChanged)
    def networkValue(self) -> str:
        if self._sample.network_status != "ok":
            return "—"
        return f"↓ {_format_rate(self._sample.network_rx_bps)}"

    @Property(str, notify=sampleChanged)
    def networkUpValue(self) -> str:
        """The upload beside ``networkValue``; none until both are read."""
        return f"↑ {_format_rate(self._sample.network_tx_bps)}" if self._sample.network_status == "ok" else ""

    @Property(str, notify=sampleChanged)
    def networkDetail(self) -> str:
        if self._sample.network_status == "warming":
            return "Measuring"
        if self._sample.network_status != "ok":
            return "Network throughput unavailable"
        return f"↑ {_format_rate(self._sample.network_tx_bps)}"

    @Property(bool, notify=gpuShownChanged)
    def gpuShown(self) -> bool:
        return self._gpu_shown

    @Property(bool, notify=gpuShownChanged)
    def gpuPlaceKept(self) -> bool:
        return self._gpu_shown or self._gpu_awaited

    @Property(str, notify=sampleChanged)
    def gpuValue(self) -> str:
        return f"{round(self._gpu_reading[0])}%"

    @Property(float, notify=sampleChanged)
    def gpuPercent(self) -> float:
        return max(0.0, min(100.0, self._gpu_reading[0]))

    @Property(str, constant=True)
    def gpuDetail(self) -> str:
        return "Of the card's full speed"

    @Property(str, notify=sampleChanged)
    def gpuTip(self) -> str:
        """The row's tooltip: what the card does now, then how its number comes about."""
        _load, clock, power = self._gpu_reading
        now = f"Right now: {clock} MHz" + (f", {power:.0f} W" if power is not None else "")
        return f"{now}.\n{gpu_load.GPU_LOAD_EXPLAINED}"

    @property
    def enabled_metric_count(self) -> int:
        """The rows that are there whatever is read; the GPU's comes and goes with its reading (``gpuShown``)."""
        return sum((self.config.show_cpu, self.config.show_memory, self.config.show_uptime, self.config.show_network))

    @Property(int, notify=stateChanged)
    def enabledMetricCount(self) -> int:
        return self.enabled_metric_count

    @Property("QStringList", notify=stateChanged)
    def rowOrder(self) -> list[str]:
        """The rows the user chose, top to bottom. The GPU's is in it whenever it may show."""
        return [row for row in ROW_ORDER if getattr(self.config, f"show_{row}")]

    @Property(str, notify=stateChanged)
    def emptyText(self) -> str:
        """What the card says when it has no row to show."""
        return "No graphics card can be read here." if self.config.show_gpu else "Nothing is chosen for this card."

    @Property(bool, notify=stateChanged)
    def showCpu(self) -> bool:
        return self.config.show_cpu

    @Property(bool, notify=stateChanged)
    def showMemory(self) -> bool:
        return self.config.show_memory

    @Property(bool, notify=stateChanged)
    def showUptime(self) -> bool:
        return self.config.show_uptime

    @Property(bool, notify=stateChanged)
    def showNetwork(self) -> bool:
        return self.config.show_network

    @Property(str, notify=stateChanged)
    def fontFamily(self) -> str:
        return self.config.font_family

    @Property(float, notify=stateChanged)
    def fontSize(self) -> float:
        return float(self.config.font_size)

    @Property(QColor, notify=stateChanged)
    def textColor(self) -> QColor:
        return QColor(*self.config.text_color)

    @Property(QColor, notify=stateChanged)
    def mutedTextColor(self) -> QColor:
        color = QColor(*self.config.text_color)
        color.setAlpha(max(90, int(color.alpha() * 0.64)))
        return color

    @Property(QColor, notify=stateChanged)
    def cpuAccentColor(self) -> QColor:
        return QColor(*self.config.cpu_accent_color)

    @Property(QColor, notify=stateChanged)
    def ramAccentColor(self) -> QColor:
        return QColor(*self.config.ram_accent_color)

    @Property(QColor, notify=stateChanged)
    def uptimeAccentColor(self) -> QColor:
        return QColor(*self.config.ram_accent_color)

    @Property(QColor, notify=stateChanged)
    def networkAccentColor(self) -> QColor:
        return QColor(*self.config.cpu_accent_color)

    @Property(QColor, notify=stateChanged)
    def gpuAccentColor(self) -> QColor:
        return QColor(*self.config.ram_accent_color)

    @Property(QColor, notify=stateChanged)
    def tileColor(self) -> QColor:
        # The Feed tile's fill: a faint wash of the body ink, not an opaque slab.
        return QColor(*tile_wash(self.config.text_color))

    @Property(QColor, notify=stateChanged)
    def metricBorderColor(self) -> QColor:
        return QColor(*self.config.metric_border_color)

    @Property(QColor, notify=stateChanged)
    def trackColor(self) -> QColor:
        return QColor(*self.config.track_color)

    @Property(QColor, notify=stateChanged)
    def tipSurfaceColor(self) -> QColor:
        return QColor(*self.config.tip_surface_color)

    @Property(QColor, notify=stateChanged)
    def tipBorderColor(self) -> QColor:
        return QColor(*self.config.tip_border_color)

    @Property(QColor, notify=stateChanged)
    def tipTextColor(self) -> QColor:
        return QColor(*self.config.tip_text_color)

    @Property(QColor, notify=stateChanged)
    def headerFillColor(self) -> QColor:
        return QColor(*self.config.header_fill_color)

    @Property(QColor, notify=stateChanged)
    def headerBorderColor(self) -> QColor:
        return QColor(*self.config.header_border_color)

    @Property(QColor, notify=stateChanged)
    def headerTextColor(self) -> QColor:
        return QColor(*self.config.header_text_color)

    @Property(float, notify=stateChanged)
    def headerBorderWidth(self) -> float:
        return max(1.0, self.style.card_style.border_width - 3.0)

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

    @Property(float, notify=contentExtentChanged)
    def authoredWidth(self) -> float:
        if self._content_extent is not None:
            return float(self._content_extent[0])
        return float(self.config.authored_width)

    @Property(float, constant=True)
    def baseAuthoredWidth(self) -> float:
        return float(self.config.authored_width)

    @Property(float, notify=contentExtentChanged)
    def authoredHeight(self) -> float:
        if self._content_extent is not None:
            return float(self._content_extent[1])
        return float(self.config.authored_height)

    @Property(float, constant=True)
    def baseAuthoredHeight(self) -> float:
        return float(self.config.authored_height)

    @Property(int, constant=True)
    def metricCapacity(self) -> int:
        """How many rows ``baseAuthoredHeight`` holds."""
        return self.config.metric_capacity

    @Property(float, constant=True)
    def extraRowHeight(self) -> float:
        return float(EXTRA_ROW_HEIGHT)

    @Property(bool, notify=contentExtentChanged)
    def contentExtentHeld(self) -> bool:
        """The user gave the card a box of its own (CUSTOM): it keeps that height whatever rows there are."""
        return self._content_extent is not None


class RetainedSystemStatsPresentation(RetainedCard[SystemStatsPresentationModel]):
    def __init__(
        self,
        *,
        host: OrdinaryWidgetPresentationHost,
        model: SystemStatsPresentationModel,
        geometry: OverlayWidgetGeometry,
    ) -> None:
        self._place(
            host, model, "system_stats", qml_property="systemStatsModel", widget_id="system_stats",
            geometry=geometry, card_style=model.style.card_style, fade_opacity=1.0,
        )
        self._connect("startupRevealOpacityChanged", self._tell_shown)
        self._tell_shown()

    def _tell_shown(self) -> None:
        """The display's shared reveal begins (after its first picture), or was over when the card was built."""
        if float(self._retained.item.property("startupRevealOpacity") or 0.0) > 0.0:
            self._model.card_shown()

    def activate(self, thread_manager: Any | None = None) -> bool:
        return self._model.activate(thread_manager)


__all__ = [
    "RetainedSystemStatsPresentation",
    "SystemStatsPresentationConfig",
    "SystemStatsPresentationModel",
    "SystemStatsPresentationStyle",
]
