"""Each Visualizer mode's own Settings, declared once.

A mode's spec lists the controls its Settings body offers, in order, grouped into its collapsible
buckets: the persisted key, label, range, tooltip and who consumes the value (the renderer, by
default, or the mode's authored logical evolution). From the spec:

- the settings model gains the fields, reads, clamps and serializes them
  (the slice models, ``core/settings/models/visualizer/``);
- the logical and presentation appliers store them on their owner, so canonical defaults install
  through the same path (``widgets/spotify_visualizer/config_applier.py``);
- the renderer receives every presentation value in the mode's parameters under its own key;
- the Visualizers tab builds, loads and saves the body (``ui/tabs/media/spec_mode_builder.py``);
- ``tests/test_visualizer_mode_settings_spec.py`` checks each spec against the canonical defaults,
  the registry and the real Settings body.

Values never live here: defaults stay in the canonical defaults and presets stay authored. A body
part no control type describes (Spectrum's shape editor, smoothing controls) is a ``Custom`` entry
naming its own build/load/collect functions by import path, so this module stays free of Qt.

``source=True`` delegates a control to the existing descriptor source-profile projection, without
creating private logical or presentation attributes under its authored mode key. That projection
owns the aliases: source shaping reaches BeatEngine, while ordinary ghost aliases reach the existing
shared logical and presentation consumers. It introduces no new runtime owner.

``authoring=True`` choices persist convenience metadata without installing a runtime attribute.
``enabled_when`` keeps dependent controls visible and preserves their values while disabling them;
``when`` hides irrelevant rows without changing saved values. Both accept an AND tuple of predicate
pairs; Choice predicates may admit a tuple of alternative values;
``when`` hides their rows. Runtime aliases and strict admission remain configuration-only. Immutable
specs cache their derived control/consumer tuples; frame extraction does not rebuild membership.

Visual controls (``Range``, ``Triangle``, ``Direction``) persist short lists and are edited in the Studio
(``Range`` and ``Direction`` also have a widget in ``ui/widgets/visual_controls.py``); prefer them to number pairs for
spans, proportions and directions.

Adding a setting to a spec'd mode is its default plus one control here; the renderer reads it by key.

Each mode's audio-analysis ("technical") controls are ordinary entries too, in the non-body ``technical`` bucket
(``TECHNICAL_BUCKET``), built by ``audio_analysis_entries``: the registry keeps membership (which keys a mode owns,
and with ``technical_hidden_suffixes`` which of them are offered); the spec keeps label, range and the per-mode
recommended marks. They feed the shared beat engine through the technical profile routing, so they install no
private logical or presentation attribute and reach no renderer; the model, the Settings value cache, the Studio
and the preset guard all admit and list them from here. The page-level shared families (Bar Appearance: fill,
border and border opacity; Rainbow: Taste the Rainbow and its speed) are spec entries the same way, in the non-body
``bar_appearance`` and ``rainbow`` buckets (``shared_family_entries``), for each mode the registry says owns them.
A control may also be shown only while another control holds a value (``when``), so a group that only
matters while its toggle is on hides with it.

``needs`` (``core.settings.graphics_abilities.Needs``) goes on the one control that turns a new effect on: what the
effect needs to draw and the value that leaves it undrawn. Everything new is Vulkan only. Where the run cannot draw it
the effect runs at that value, this control and those waiting on it are greyed with the reason, and presets turning it
on are stepped over (``core/settings/visualizer_drawable.py``); what is stored stays. A choice with only some looks that
need it splits: the new look is its own switch.
"""
from __future__ import annotations

from collections.abc import Mapping
from copy import deepcopy
from dataclasses import dataclass
import math
from functools import cached_property
from importlib import import_module
from types import MappingProxyType
from typing import Union

from core.settings.graphics_abilities import VULKAN, Needs
from rendering.gl_programs.extruded_spectrum_options import EXTRUDED_COLOURINGS
from rendering.gl_programs.spectrum_options import (
    SPECTRUM_GEOMETRIC_PATTERNS, SPECTRUM_GHOST_COLOUR_SOURCES, SPECTRUM_MAX_BARS, SPECTRUM_PATTERN_ANCHORS,
    SPECTRUM_PATTERNS, SPECTRUM_RIM_PLACEMENTS,
)
from rendering.gl_programs.neon_lake_basin_options import (
    BASIN_BODY_MODES, BASIN_GROWTH_REGIONS, BASIN_MOON_STYLES, BASIN_SURFACE_STYLES, BASIN_TRACE_STARTS, NEON_LAKE_MAX_BANDS,
)
from core.constants.neon_lake_world import TILT_RANGE as NEON_TILT_RANGE, TURN_RANGE as NEON_TURN_RANGE
# The Field of View sliders admit exactly their framed camera spec's lens range (one owner per mode).
from core.settings import concrete_rain_camera
from core.settings.concrete_rain_streets import NAMES as CONCRETE_RAIN_STREETS
from core.settings.extruded_bubble_camera import SPEC as EB_CAMERA_SPEC
from core.settings.neon_lake_camera import SPEC as NEON_CAMERA_SPEC
from core.settings.visualizer_settings_contract import SPHERE_FINISH_VALUES


def _finite(value: object) -> float | None:
    try:
        number = float(value)
    except (TypeError, ValueError, OverflowError):
        return None
    return number if math.isfinite(number) else None


@dataclass(frozen=True)
class Bucket:
    """A collapsible group of controls. ``advanced`` places it under the mode's Advanced toggle."""

    key: str
    title: str
    helper: str = ""
    advanced: bool = False


Predicate = tuple[str, bool | str | int | tuple[str, ...]]
When = Predicate | tuple[Predicate, ...]
EnabledWhen = When | tuple[Predicate, ...]


@dataclass(frozen=True)
class Slider:
    """A float shown on a slider of ``scale`` positions per unit (0.01 steps by default).

    Its value reads as ``decimals`` places plus ``suffix``, or as a whole percent (``percent``);
    ``integer`` keeps it a whole number; ``tick`` marks every that many positions under it;
    ``signed`` shows a plus sign for nonnegative values. ``source`` delegates consumption to the
    existing descriptor source-profile projection; it creates no private logical/renderer value.
    ``availability`` optionally names an import-safe capability flag and its disabled tooltip.
    ``truncate`` retains a body's existing integer admission (a stored integer value is truncated, not rounded);
    a slider position is always the nearest one (``position``), so a stored value reloads exactly. Admission bounds
    preserve a wider stored domain than the slider; runtime bounds independently retain existing
    consumer caps. ``display_multiplier`` changes only the label's units."""

    key: str
    label: str
    low: float
    high: float
    tooltip: str = ""
    bucket: str = ""
    logical: bool = False
    scale: int = 100
    decimals: int = 2
    suffix: str = ""
    percent: bool = False
    integer: bool = False
    tick: int = 0
    when: When = ()
    signed: bool = False
    source: bool = False
    availability: tuple[str, str] = ()
    truncate: bool = False
    admission_high: float | None = None
    bottom_padding: int = 0
    enabled_when: EnabledWhen = ()
    recommended: float | None = None
    runtime_strict: bool = False
    admission_low: float | None = None
    runtime_low: float | None = None
    runtime_high: float | None = None
    display_multiplier: float = 1.0
    needs: Needs | None = None

    def position(self, value: object) -> int:
        # The nearest position: a value the slider stored (position / scale) maps back to that same position. A
        # truncating conversion moved a stored 0.29 (28.999... positions) to 0.28 on every reload.
        return round(float(value) * self.scale)

    def _admit_bounds(self, value: object, default: object, low: float, high: float) -> float | int:
        number = _finite(value)
        if number is None:
            number = float(default)
        number = max(float(low), min(float(high), number))
        if self.integer:
            return int(number) if self.truncate else int(round(number))
        return number

    def admit(self, value: object, default: object) -> float | int:
        low = self.low if self.admission_low is None else self.admission_low
        high = self.high if self.admission_high is None else self.admission_high
        return self._admit_bounds(value, default, low, high)

    def coerce(self, value: object) -> float | int:
        return int(value) if self.integer else float(value)

    def admit_runtime(self, value: object, default: object) -> float | int:
        if self.runtime_strict:
            try:
                number = float(value)
            except (TypeError, ValueError) as exc:
                raise ValueError(f"{self.key} must be numeric") from exc
            if not math.isfinite(number):
                raise ValueError(f"{self.key} must be finite")
            value = number
        low = self.low if self.admission_low is None else self.admission_low
        high = self.high if self.admission_high is None else self.admission_high
        return self._admit_bounds(value, default,
                                  low if self.runtime_low is None else self.runtime_low,
                                  high if self.runtime_high is None else self.runtime_high)

    def text(self, position: int) -> str:
        """The value label for a slider position."""
        if self.percent:
            return f"{round(position * 100 / self.scale)}%"
        sign = "+" if self.signed else ""
        return f"{position / self.scale * self.display_multiplier:{sign}.{self.decimals}f}{self.suffix}"


@dataclass(frozen=True)
class Toggle:
    """A checkbox; ``text`` is the checkbox's own words, ``label`` its row label (none: the checkbox
    stands alone across the bucket). ``row_group`` places toggles together in one aligned row.
    ``also_presentation`` lets a logical setting feed both existing consumers from one intent."""

    key: str
    label: str
    text: str
    tooltip: str = ""
    bucket: str = ""
    logical: bool = False
    when: When = ()
    row_group: str = ""
    source: bool = False
    availability: tuple[str, str] = ()
    runtime_attr: str = ""
    read: str = ""
    input_aliases: tuple[str, ...] = ()
    enabled_when: EnabledWhen = ()
    runtime_bool: bool = False
    also_presentation: bool = False
    needs: Needs | None = None

    def admit(self, value: object, default: object) -> bool:
        if isinstance(value, bool):
            return value
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            return bool(value)
        if isinstance(value, str) and value.strip().lower() in {"true", "1", "on", "yes"}:
            return True
        if isinstance(value, str) and value.strip().lower() in {"false", "0", "off", "no"}:
            return False
        return bool(default)

    def coerce(self, value: object) -> bool:
        return bool(value)

    def admit_runtime(self, value: object, default: object) -> bool:
        return bool(value) if self.runtime_bool else self.admit(value, default)


@dataclass(frozen=True)
class Choice:
    """A drop-down of fixed labels; an unknown stored value becomes the default. It persists the
    label, or its position among ``choices`` when ``indexed`` (a number outside them is clamped in).
    Optional ``labels`` display friendly text while ``choices`` remain the persisted values."""

    key: str
    label: str
    choices: tuple[str, ...]
    tooltip: str = ""
    bucket: str = ""
    logical: bool = False
    indexed: bool = False
    when: When = ()
    source: bool = False
    availability: tuple[str, str] = ()
    compact: bool = True
    runtime_attr: str = ""
    runtime_values: tuple[object, ...] = ()
    read: str = ""
    input_aliases: tuple[str, ...] = ()
    enabled_when: EnabledWhen = ()
    authoring: bool = False
    runtime_strict: bool = False
    ingress_strict: bool = False
    normalizer: str = ""
    uppercase: bool = False
    labels: tuple[str, ...] = ()
    direction_mapper: bool = False
    # Authoring availability only: preserve stored experimental values during
    # hydration/import/repair rather than destructively normalizing them away.
    unavailable_choices: tuple[tuple[str, str], ...] = ()
    # The persisted values are the whole numbers in ``choices`` themselves (an audio block size), shown by
    # ``labels``; a stored number outside them becomes the default.
    numeric: bool = False
    needs: Needs | None = None

    def _normalize(self, value: object) -> object:
        if self.normalizer:
            module, _, name = self.normalizer.partition(":")
            return getattr(import_module(module), name)(value)
        return str(value).strip().upper() if self.uppercase else value

    def admit(self, value: object, default: object) -> str | int:
        try:
            value = self._normalize(value)
        except ValueError:
            if self.ingress_strict:
                raise
            return str(default)
        if self.indexed:
            number = None if isinstance(value, bool) else _finite(value)
            if number is None or number != int(number):
                return int(default)
            return max(0, min(len(self.choices) - 1, int(number)))
        if self.numeric:
            number = None if isinstance(value, bool) else _finite(value)
            if number is not None and number == int(number) and int(number) in self.choices:
                return int(number)
            return int(default)
        if isinstance(value, str) and value in self.choices:
            return value
        if self.ingress_strict:
            raise ValueError(f"invalid {self.key} {value!r}")
        return str(default)

    def coerce(self, value: object) -> str | int:
        return int(value) if self.indexed or self.numeric else str(value)

    def admit_runtime(self, value: object, default: object) -> str | int:
        value = self._normalize(value)
        if self.runtime_strict and value not in self.choices:
            raise ValueError(f"invalid {self.key} {value!r}")
        return self.admit(value, default)


@dataclass(frozen=True)
class Colour:
    """An RGBA swatch persisted as four 0-255 integers (``alpha`` False hides the alpha channel)."""

    key: str
    label: str
    title: str
    tooltip: str = ""
    bucket: str = ""
    logical: bool = False
    alpha: bool = True
    when: When = ()
    source: bool = False
    availability: tuple[str, str] = ()
    swatch_row: bool = True
    runtime_strict: bool = False
    enabled_when: EnabledWhen = ()

    def admit(self, value: object, default: object) -> list[int]:
        channels = list(value) if isinstance(value, (list, tuple)) else []
        numbers = [_finite(channel) for channel in channels[:4]]
        if len(numbers) < 3 or any(number is None for number in numbers):
            numbers = [float(channel) for channel in list(default)[:4]]
        while len(numbers) < 4:
            numbers.append(255.0)
        return [max(0, min(255, int(round(number)))) for number in numbers]

    def coerce(self, value: object) -> list:
        return list(value)

    def admit_runtime(self, value: object, default: object) -> list[int] | tuple[int, ...]:
        if self.runtime_strict:
            if not isinstance(value, (list, tuple)) or len(value) < 3:
                raise ValueError(f"{self.key} must be an RGB/RGBA sequence")
            if any(_finite(channel) is None for channel in value[:4]):
                raise ValueError(f"{self.key} must contain numeric RGB/RGBA channels")
            return tuple(self.admit(value, default))
        return self.admit(value, default)


@dataclass(frozen=True)
class Range:
    """Two floats on one bar, ``low <= high``, persisted as ``[low, high]`` and shown as the shared range
    slider (``ui/widgets/visual_controls.py``) of ``scale`` positions per unit. The usual reactive use: what an
    amount is with quiet music (low) and with loud music (high). Labels read as ``Slider`` values do.
    ``scalar`` admits a stored single number x as ``[x, x]`` (a former ``Slider`` keeps its value exactly: equal
    ends are the constant it was)."""

    key: str
    label: str
    low: float
    high: float
    tooltip: str = ""
    bucket: str = ""
    logical: bool = False
    scale: int = 100
    decimals: int = 2
    suffix: str = ""
    percent: bool = False
    integer: bool = False
    when: When = ()
    enabled_when: EnabledWhen = ()
    source: bool = False
    availability: tuple[str, str] = ()
    scalar: bool = False
    needs: Needs | None = None

    def admit(self, value: object, default: object) -> list[float | int]:
        if self.scalar and not isinstance(value, (list, tuple, bool)) and _finite(value) is not None:
            value = (value, value)
        if self.scalar and not isinstance(default, (list, tuple, bool)) and _finite(default) is not None:
            default = (default, default)
        pair = list(value) if isinstance(value, (list, tuple)) else []
        numbers = [_finite(v) for v in pair[:2]]
        if len(numbers) != 2 or any(number is None for number in numbers):
            numbers = [float(v) for v in list(default)[:2]]
        numbers = sorted(max(float(self.low), min(float(self.high), number)) for number in numbers)
        return [int(round(number)) for number in numbers] if self.integer else numbers

    def coerce(self, value: object) -> list:
        return list(value)

    def admit_runtime(self, value: object, default: object) -> tuple:
        return tuple(self.admit(value, default))

    def positions(self, value: object) -> tuple[int, int]:
        low, high = self.admit(value, value)
        return round(low * self.scale), round(high * self.scale)

    def text(self, positions: tuple[int, int]) -> str:
        def one(position: int) -> str:
            if self.percent:
                return f"{round(position * 100 / self.scale)}%"
            if self.integer:
                return f"{round(position / self.scale)}{self.suffix}"
            return f"{position / self.scale:.{self.decimals}f}{self.suffix}"
        return f"{one(positions[0])} – {one(positions[1])}"


@dataclass(frozen=True)
class Triangle:
    """Three shares placed by one node inside a triangle (``corners`` name its top, bottom-left and
    bottom-right), persisted as three fractions summing to 1; shown as the shared triangle mapper."""

    key: str
    label: str
    corners: tuple[str, str, str]
    tooltip: str = ""
    bucket: str = ""
    logical: bool = False
    when: When = ()
    enabled_when: EnabledWhen = ()
    source: bool = False
    availability: tuple[str, str] = ()

    def admit(self, value: object, default: object) -> list[float]:
        shares = list(value) if isinstance(value, (list, tuple)) else []
        numbers = [_finite(v) for v in shares[:3]]
        if len(numbers) != 3 or any(n is None or n < 0.0 for n in numbers) or sum(numbers) <= 0.0:
            numbers = [float(v) for v in list(default)[:3]]
        total = sum(numbers)
        return [round(n / total, 4) for n in numbers]

    def coerce(self, value: object) -> list:
        return list(value)

    def admit_runtime(self, value: object, default: object) -> tuple:
        return tuple(self.admit(value, default))

    def text(self, value: object) -> str:
        shares = self.admit(value, value)
        return " · ".join(f"{name} {round(share * 100)}%" for name, share in zip(self.corners, shares))


@dataclass(frozen=True)
class Gradient:
    """Dark/Light XY endpoints in normalized top-left coordinates."""
    key: str
    label: str
    tooltip: str = ""
    bucket: str = ""
    logical: bool = False
    when: When = ()
    enabled_when: EnabledWhen = ()
    source: bool = False
    availability: tuple[str, str] = ()

    def admit(self, value: object, default: object) -> list[float]:
        from core.gradient_geometry import admit_gradient_endpoints
        try:
            return list(admit_gradient_endpoints(value))
        except ValueError:
            return list(admit_gradient_endpoints(default))

    def coerce(self, value: object) -> list:
        return list(value)

    def admit_runtime(self, value: object, default: object) -> tuple:
        return tuple(self.admit(value, default))

    def text(self, value: object) -> str:
        x, y, u, v = self.admit(value, value)
        return f'Dark {x:.2f}, {y:.2f} · Light {u:.2f}, {v:.2f}'


@dataclass(frozen=True)
class Direction:
    """A direction persisted as ``[around, height]`` degrees and placed on the shared direction mapper's
    disc: ``around`` is the angle round it (0 up, clockwise, wrapped to [-180, 180)), ``height`` its
    distance from the rim (the disc's centre is ``height_high``, its rim ``height_low``). ``centre_text``
    names the centre ("Overhead", "Into Scene"); ``marker`` is "arrow" (a stream) or "light". Equal height
    bounds make it a plain angle dial (2D directions: gradients, shadows, screen-plane rays)."""

    key: str
    label: str
    height_low: float = 0.0
    height_high: float = 90.0
    centre_text: str = ""
    marker: str = "arrow"
    midline: bool = False  # optional horizontal horizon/height guide, not a value
    tooltip: str = ""
    bucket: str = ""
    logical: bool = False
    when: When = ()
    enabled_when: EnabledWhen = ()
    source: bool = False
    availability: tuple[str, str] = ()

    def admit(self, value: object, default: object) -> list[float]:
        pair = list(value) if isinstance(value, (list, tuple)) else []
        numbers = [_finite(v) for v in pair[:2]]
        if len(numbers) != 2 or any(number is None for number in numbers):
            numbers = [float(v) for v in list(default)[:2]]
        around = (numbers[0] + 180.0) % 360.0 - 180.0
        height = max(float(self.height_low), min(float(self.height_high), numbers[1]))
        return [round(around, 1), round(height, 1)]

    def coerce(self, value: object) -> list:
        return list(value)

    def admit_runtime(self, value: object, default: object) -> tuple:
        return tuple(self.admit(value, default))

    def text(self, value: object) -> str:
        around, height = self.admit(value, value)
        if self.height_high - self.height_low < 1e-6:
            return f"{round(around)}°"               # a plain angle dial
        return f"Around {round(around)}°, Height {round(height)}°"


@dataclass(frozen=True)
class ScenePath(Direction):
    """Two independently placed 3D endpoints in a fixed world box (normalized xyz).

    Old [around, height] presets are interpreted, never overwritten. The Settings
    control shows screen x/y plus independent source/end depth handles.
    """
    legacy_kind: str = "stream"

    def admit(self, value: object, default: object) -> list[float]:
        from core.settings.visualizer_paths import admit_path
        return list(admit_path(value, default, self.legacy_kind))

    def text(self, value: object) -> str:
        x = self.admit(value, value)
        return f"Source ({x[0]:+.2f}, {x[1]:+.2f}, {x[2]:+.2f}) → End ({x[3]:+.2f}, {x[4]:+.2f}, {x[5]:+.2f})"


@dataclass(frozen=True)
class SceneVolumePath(ScenePath):
    """EB-specific oblique 3D world-path editor; persists the SAME six coordinates."""


@dataclass(frozen=True)
class SceneCameraPosition(Direction):
    """User camera world translation in world-box units, separate from orbit/FOV.

    Values are offsets from the existing physical eye, not an alternate camera;
    Settings composes the current live pose into the visible camera marker.
    """

    def admit(self, value: object, default: object) -> list[float]:
        try:
            nums = [float(v) for v in value]
            if len(nums) != 3 or any(not math.isfinite(v) for v in nums):
                raise ValueError('Camera offset requires finite xyz')
        except (TypeError, ValueError, OverflowError):
            nums = [float(v) for v in default]
        return [round(max(-8.0, min(8.0, v)), 6) for v in nums]

    def text(self, value: object) -> str:
        x, y, z = self.admit(value, value)
        return f'Camera translation x {x:+.2f}, y {y:+.2f}, depth {z:+.2f}'


@dataclass(frozen=True)
class Custom:
    """A row the mode's Studio edits as one record (a shape editor, the layers, the terrain, the rainbow
    surface...), named so adapters can place it, with the persisted ``keys`` it owns beyond the spec's controls.
    ``admit`` (``"module:function(key, value, default)"``) is the model's admission of the record's keys when it
    repairs or migrates them; without it a stored record passes through."""

    name: str
    bucket: str
    keys: tuple[str, ...] = ()
    admit: str = ""


@dataclass(frozen=True)
class VisualEditor:
    """A typed structured value with a lazy editor and strict neutral admission owner."""
    key: str
    label: str
    editor: str
    validator: str
    tooltip: str = ""
    bucket: str = ""
    logical: bool = False
    when: When = ()
    enabled_when: EnabledWhen = ()
    source: bool = False
    availability: tuple[str, str] = ()
    ingress_strict: bool = True

    def admit(self, value, default):
        module, _, name = self.validator.partition(':')
        return getattr(import_module(module),name)(value)

    def coerce(self, value):
        return self.admit(value,value)

    def admit_runtime(self, value, default):
        return self.admit(value,default)

    def text(self, value):
        return ''


Control = Union[Slider, Toggle, Choice, Colour, Range, Triangle, Gradient, Direction, SceneVolumePath, SceneCameraPosition, VisualEditor]
Entry = Union[Slider, Toggle, Choice, Colour, Range, Triangle, Gradient, Direction, SceneVolumePath, SceneCameraPosition, VisualEditor, Custom]
# Controls shown by a shared visual control (``ui/widgets/visual_controls.py``) rather than a stock widget.
VISUAL_CONTROLS = (Range, Triangle, Gradient, Direction, ScenePath, SceneVolumePath, SceneCameraPosition, VisualEditor)


@dataclass(frozen=True)
class ModeSettings:
    """One mode's Settings body. ``attr_prefix`` names the body's scaffold attributes
    (``_<prefix>_settings_container``, ``_<prefix>_normal``...), the mode id unless older code
    already names them otherwise."""

    mode_id: str
    buckets: tuple[Bucket, ...]
    entries: tuple[Entry, ...]
    attr_prefix: str = ""
    auto_switch: bool = True

    @property
    def prefix(self) -> str:
        return self.attr_prefix or self.mode_id

    @cached_property
    def controls(self) -> tuple[Control, ...]:
        return tuple(entry for entry in self.entries if not isinstance(entry, Custom))

    @cached_property
    def needing_controls(self) -> tuple[Control, ...]:
        """The controls that turn on an effect not every run can draw (``needs``)."""
        return tuple(control for control in self.controls if getattr(control, "needs", None) is not None)

    @cached_property
    def body_entries(self) -> tuple[Entry, ...]:
        """The entries the mode body and its Studio buckets lay out: everything outside the non-body buckets
        (technical, and the page's shared Bar Appearance and Rainbow families)."""
        return tuple(entry for entry in self.entries if entry.bucket not in NON_BODY_BUCKETS)

    def family_controls(self, family: str) -> tuple[Control, ...]:
        """The mode's controls of one page-level shared family (``bar_appearance`` or ``rainbow``); () when the
        mode does not own it."""
        return tuple(control for control in self.controls if control.bucket == family)

    @cached_property
    def body_controls(self) -> tuple[Control, ...]:
        return tuple(entry for entry in self.body_entries if not isinstance(entry, Custom))

    @cached_property
    def _technical(self) -> tuple[tuple[Control, ...], tuple[Control, ...]]:
        from core.settings.visualizer_mode_registry import get_visualizer_mode_descriptor
        owned = tuple(control for control in self.controls if control.bucket == TECHNICAL_BUCKET)
        hidden = {f"{self.mode_id}_{suffix}"
                  for suffix in get_visualizer_mode_descriptor(self.mode_id).technical_hidden_suffixes}
        return owned, tuple(control for control in owned if control.key not in hidden)

    def technical_controls(self, *, offered: bool = True) -> tuple[Control, ...]:
        """The mode's audio-analysis controls in Settings' order: those Settings and the Studio offer, or with
        ``offered=False`` every one the mode owns (hidden ones stay stored, serialized and admitted)."""
        owned, shown = self._technical
        return shown if offered else owned

    def control(self, key: str) -> Control:
        for control in self.controls:
            if control.key == key:
                return control
        raise KeyError(f"{self.mode_id} declares no control {key!r}")

    def custom_row(self, key: str) -> Custom | None:
        """The Custom row whose record owns ``key`` (a shape, the layers, the terrain...); None when no row owns it."""
        return next((entry for entry in self.entries if isinstance(entry, Custom) and key in entry.keys), None)

    def admit_custom(self, key: str, value: object, default: object) -> object:
        """One key of a Custom row's record as the model admits it: the row's ``admit`` when it declares one, else
        the stored record passes through (a copy). The one admission for record keys; KeyError when no row owns it."""
        row = self.custom_row(key)
        if row is None:
            raise KeyError(f"{self.mode_id} declares no record key {key!r}")
        if not row.admit:
            return deepcopy(value)
        module, _, name = row.admit.partition(":")
        return getattr(import_module(module), name)(key, value, default)

    def keys(self) -> tuple[str, ...]:
        return tuple(control.key for control in self.controls)

    def bucket(self, key: str) -> Bucket:
        for bucket in self.buckets:
            if bucket.key == key:
                return bucket
        raise KeyError(f"{self.mode_id} declares no bucket {key!r}")

    def presentation_controls(self) -> tuple[Control, ...]:
        return self._presentation_controls

    @cached_property
    def _presentation_controls(self) -> tuple[Control, ...]:
        return tuple(control for control in self.body_controls
                     if (not control.logical or getattr(control, "also_presentation", False)) and not control.source
                     and not getattr(control, "authoring", False))

    @cached_property
    def presentation_runtime_attrs(self) -> tuple[tuple[str, str], ...]:
        """(key, runtime attribute) of every presentation control, resolved once (captures read them every tick)."""
        return tuple((control.key, control_runtime_attr(control)) for control in self._presentation_controls)

    def logical_controls(self) -> tuple[Control, ...]:
        return self._logical_controls

    @cached_property
    def _logical_controls(self) -> tuple[Control, ...]:
        return tuple(control for control in self.body_controls if control.logical and not control.source
                     and not getattr(control, "authoring", False))

    def authoring_controls(self) -> tuple[Control, ...]:
        return self._authoring_controls

    @cached_property
    def _authoring_controls(self) -> tuple[Control, ...]:
        return tuple(control for control in self.controls if getattr(control, "authoring", False))

    def source_controls(self) -> tuple[Control, ...]:
        return self._source_controls

    @cached_property
    def _source_controls(self) -> tuple[Control, ...]:
        return tuple(control for control in self.controls if control.source)


# ---- Audio analysis (technical) ----------------------------------------------------------------

TECHNICAL_BUCKET = "technical"
BAR_APPEARANCE_BUCKET = "bar_appearance"
RAINBOW_BUCKET = "rainbow"
# Buckets outside every mode body: they install no private logical or presentation attribute (each is consumed
# through its own registry routing: the technical profile, the shared bar profile, the active-mode rainbow).
NON_BODY_BUCKETS = frozenset({TECHNICAL_BUCKET, BAR_APPEARANCE_BUCKET, RAINBOW_BUCKET})

_BAR_COUNT_TIP = "How many bars are drawn: the audio is split into this many frequency bands, one bar each."
_ANALYSIS_BANDS_TIP = ("How finely the audio is split into frequency bands before this mode reads it. It draws no bars, "
                       "but more or fewer bands change how bass, mids and treble are measured, so the picture moves "
                       "a little differently.")
_BLOCK_SIZES = ((0, "Auto (Driver)"), (128, "128 samples"), (256, "256 samples"), (512, "512 samples"),
                (1024, "1024 samples"))
# The transient mix keys a mode owns beyond the shared suffixes (``SPECIAL_PER_MODE_KEYS``), by suffix.
_MIX_PRESENTATION = {
    "lane_transient_mix": ("Kick Lane Mix:", "How much transient energy feeds the kick express lane (0%-100%).\n"
                                             "Higher = snappier kick response."),
    "transient_mix_bass": ("Transient Bass Mix:", "Transient bass energy weight for the pulse (0%-100%).\n"
                                                  "Higher = stronger kick punch."),
    "transient_mix_vocal": ("Transient Vocal Mix:", "Transient vocal/mid energy weight for the pulse (0%-100%).\n"
                                                    "Higher = more mid-range response."),
}


#: The most analysis bands a mode that only aggregates the bands admits.
ANALYSIS_MAX_BANDS = 96
#: Modes whose renderer reads the bands one by one into a fixed array: they admit no more bands than it holds.
RENDERED_BAND_LIMITS = MappingProxyType({"shockwave_grid": NEON_LAKE_MAX_BANDS})


def audio_analysis_entries(mode_id: str, *, block_size: int, agc: float) -> tuple[Control, ...]:
    """The mode's audio-analysis controls, one per technical key the registry says it owns (its suffix map, plus
    its transient mix keys), in Settings' order, in the non-body ``technical`` bucket. ``block_size`` and ``agc``
    are the mode's recommended Audio Block Size and AGC Strength marks (never defaults). Qt-free."""
    from core.settings.visualizer_mode_registry import get_owned_mode_setting_keys, get_visualizer_mode_descriptor
    from core.settings.visualizer_settings_contract import SPECIAL_PER_MODE_KEYS

    descriptor = get_visualizer_mode_descriptor(mode_id)
    owned = get_owned_mode_setting_keys(mode_id, "technical")
    name = descriptor.display_name
    t = TECHNICAL_BUCKET
    if descriptor.draws_bars:
        # A mode that draws one bar per band admits no more bands than its renderer draws (the one owner).
        bars = dict(label="Bar Count:", suffix=" bars", tooltip=_BAR_COUNT_TIP, high=SPECTRUM_MAX_BARS)
    else:
        # A mode whose renderer reads each band admits no more than it reads (its renderer's one owner).
        bars = dict(label="Analysis Bands:", suffix=" bands", tooltip=_ANALYSIS_BANDS_TIP,
                    high=RENDERED_BAND_LIMITS.get(mode_id, ANALYSIS_MAX_BANDS))
    candidates = {
        # The worker accepts any count of at least one; Settings, the Studio and the model admit 8 to ``bars["high"]``.
        "bar_count": lambda key: Slider(key, bars["label"], 8, bars["high"], bars["tooltip"], bucket=t, scale=1,
                                        decimals=0,
                                        integer=True, truncate=True, suffix=bars["suffix"], runtime_low=1),
        "audio_block_size": lambda key: Choice(
            key, "Audio Block Size:", tuple(size for size, _label in _BLOCK_SIZES),
            "How many PCM samples the visualizer groups into each FFT update.\n"
            "Lower = faster, twitchier reaction with more jitter risk.\n"
            "Higher = steadier bars with more latency and softer kick pickup.\n"
            f"Recommended for {name}: {block_size} samples.",
            bucket=t, numeric=True, labels=tuple(label for _size, label in _BLOCK_SIZES)),
        "adaptive_sensitivity": lambda key: Toggle(
            key, "", "Use Recommended Sensitivity",
            f"Use the curated fixed sensitivity target for {name}.\n"
            "This is not live adaptive analysis; it simply uses the tuned recommended multiplier.\n"
            "Turn it off to author the manual Sensitivity slider directly.", bucket=t),
        "sensitivity": lambda key: Slider(
            key, "Sensitivity:", 0.25, 2.5,
            f"Manual FFT sensitivity multiplier for {name}.\n"
            "Lower = calmer bars and more headroom.\n"
            "Higher = stronger motion but easier clipping/noise pickup.\n"
            "This only takes ownership when 'Use Recommended Sensitivity' is off.", bucket=t, tick=25, suffix="x"),
        "dynamic_range_enabled": lambda key: Toggle(
            key, "", "Output Lift",
            f"Apply a small output lift to {name}'s post-FFT bar energy.\n"
            "Off = calmer default headroom.\n"
            "On = a brighter, slightly louder visual read without changing the authored shaper.", bucket=t),
        "agc_strength": lambda key: Slider(
            key, "AGC Strength:", 0.0, 1.0,
            f"AGC normalization aggressiveness for {name} (0%=off, 100%=max compression).\n"
            "Lower values preserve more dynamic range and punch. Higher values level quiet/loud phrases more "
            f"aggressively.\nRecommended for {name}: {agc:.0%}, the small mark on the slider.",
            bucket=t, percent=True, tick=10, recommended=agc),
        "input_gain": lambda key: Slider(
            key, "Input Gain:", 0.05, 2.0,
            f"Pre-FFT signal gain for {name} (5%-200%).\n"
            "This behaves like changing the source volume before analysis, without changing actual playback "
            "volume.\nLower = calmer visualizer, higher = stronger pickup. 100% = no change."
            # A mode that owns no Sensitivity reads only lanes ahead of it (raw signals): this is its sensitivity.
            + ("" if "sensitivity" in owned else f"\n{name} reads the music ahead of the noise floor: this scales "
                                                 "everything it hears, quiet and loud alike."),
            bucket=t, percent=True, tick=25),
        "kick_lane_gain": lambda key: Slider(
            key, "Kick Lane Gain:", 0.0, 2.0,
            "Kick event gain (0%-200%). Controls how strongly discrete kick help\n"
            "pushes the mode's fast-react path. 0% = disabled, 100% = unity, 200% = double.",
            bucket=t, percent=True, tick=25),
        "transient_pulse_gain": lambda key: Slider(
            key, "Transient Pulse:", 0.0, 3.0,
            "Transient pulse gain (0%-300%). Controls how strongly transient\n"
            "bass energy mixes into the pulse amplitude.\n0% = disabled, 100% = unity, 300% = triple.",
            bucket=t, percent=True, tick=50),
        "transient_clamp": lambda key: Slider(
            key, "Transient Clamp:", 0.0, 3.0,
            "Maximum transient-boosted bass energy (0%-300%). Prevents\n"
            "transient spikes from blowing out the visualizer.", bucket=t, percent=True, tick=50),
        "dynamic_floor": lambda key: Toggle(
            key, "", "Dynamic Noise Floor",
            f"Let {name} move its technical noise floor with the incoming signal.\n"
            "On = better resilience across quiet/loud tracks.\n"
            "Off = use the fixed Noise Floor Baseline slider exactly.", bucket=t),
        # One domain with the worker and the startup repair (0.0-1.0): a stored floor below 0.05 runs as authored,
        # and a Settings or Studio save keeps it.
        "manual_floor": lambda key: Slider(
            key, "Noise Floor Baseline:", 0.0, 1.0,
            "The technical noise floor: the fixed floor when Dynamic Noise Floor is off, its baseline when on.\n"
            "Lower = more low-level pickup and more jitter risk.\n"
            "Higher = calmer floor and stronger noise rejection.", bucket=t, tick=10),
    }
    entries: list[Control] = [candidates[suffix](owned[suffix]) for suffix in candidates if suffix in owned]
    if owned:
        for mode, suffix, key, _coerce in SPECIAL_PER_MODE_KEYS:
            if mode == descriptor.mode_id:
                label, tooltip = _MIX_PRESENTATION[suffix]
                entries.append(Slider(key, label, 0.0, 1.0, tooltip, bucket=t, percent=True, tick=10))
    return tuple(entries)


def shared_family_entries(mode_id: str) -> tuple[Control, ...]:
    """The page-level shared families the registry says ``mode_id`` owns, as spec controls: Bar Appearance (fill,
    border, border opacity) and Rainbow (Taste the Rainbow and its speed), stored per mode. Qt-free."""
    from core.settings.visualizer_mode_registry import get_owned_mode_setting_keys

    entries: list[Control] = []
    bar = get_owned_mode_setting_keys(mode_id, "shared_bar")
    if bar:
        b = BAR_APPEARANCE_BUCKET
        entries += [
            Colour(bar["bar_fill_color"], "Bar Fill Colour:", "Choose Bar Fill Colour", bucket=b),
            Colour(bar["bar_border_color"], "Bar Border Colour:", "Choose Bar Border Colour", bucket=b),
            Slider(bar["bar_border_opacity"], "Bar Border Opacity:", 0.0, 1.0, "Opacity of the bar borders.",
                   bucket=b, percent=True, tick=5),
        ]
    rainbow = get_owned_mode_setting_keys(mode_id, "rainbow")
    if rainbow:
        r = RAINBOW_BUCKET
        enabled = rainbow["rainbow_enabled"]
        entries += [
            Toggle(enabled, "", "Taste the Rainbow",
                   "Slowly shift the hue of visualiser colours through the spectrum. Saved independently per "
                   "visualizer mode.", bucket=r),
            Slider(rainbow["rainbow_speed"], "Speed:", 0.01, 1.0, "How fast the hue cycles through the spectrum.",
                   bucket=r, tick=10, when=(enabled, True)),
        ]
    return tuple(entries)


# ---- Neon Lake (`shockwave_grid`) ----------------------------------------------------------

_BASIN_WIRE_CHOICES = tuple(BASIN_SURFACE_STYLES)
NEON_GROWTH_REGIONS = tuple(BASIN_GROWTH_REGIONS)
NEON_TRACE_STARTS = tuple(BASIN_TRACE_STARTS)
_BASIN_GLASS = tuple(value for value,bits in BASIN_SURFACE_STYLES.items() if bits&4)
_BASIN_PLAIN_POINTS = tuple(value for value,bits in BASIN_SURFACE_STYLES.items() if bits&2 and not bits&4)
_BASIN_GLASS_POINTS = tuple(value for value,bits in BASIN_SURFACE_STYLES.items() if bits&6==6)
_BASIN_BODY = ("shockwave_grid_sun_enabled", True)
_TERRAIN_REACTION = ("shockwave_grid_terrain_reaction_enabled", True)
_SKY = ("shockwave_grid_sky_enabled", True)
_CLOUDS = (_SKY, ("shockwave_grid_volumetric_clouds", True))
_NEBULA = (_SKY, ("shockwave_grid_nebula_enabled", True))


_NEON_AUTO_ROTATE = ("shockwave_grid_auto_rotate", True)

_SHOCKWAVE_GRID = ModeSettings(
    "shockwave_grid",
    buckets=(
        Bucket("terrain", "Terrain", "Sculpt mountains and islands; exact base-level regions are the lake's water."),
        Bucket("waves", "Water", "The lake's colours, its musical waves, flow, idle swell and reflection."),
        Bucket("rain", "Rain", "Rain on the lake: every drop sends real rings across the water, and beats land as large ones."),
        Bucket("reaction", "Terrain Reaction",
               "Let the music reshape the land for a moment: ground waves from each hit, landforms that rise "
               "and sink with their part of the spectrum, and an optional slow swell. The shoreline never moves."),
        Bucket("render", "Surface", "How the land and water are drawn: vertices, glass or both, and the horizon line.",
               advanced=True),
        Bucket("sky", "Sky", "Atmosphere, clouds and stars, and stars that flare on strong beats.", advanced=True),
        Bucket("celestial", "Sun & Moon", "The Sun or Moon, its halo, placement, orbit and light rays.", advanced=True),
        Bucket("glow", "Glow", "How brightly the land, ridges and water lines glow.", advanced=True),
        Bucket("camera", "Camera", "The camera's lens; fly the view itself with the keyboard and mouse.",
               advanced=True),
        Bucket("response", "Frequency Response",
               "This independent audio profile routes frequency lanes into water and ridge energy; it does not author terrain.",
               advanced=True),
    ),
    entries=(
        Custom("terrain", "terrain", keys=("shockwave_grid_terrain",),
               admit="core.settings.models._visualizer_helpers:admit_heightfield_key"),
        Slider("shockwave_grid_terrain_height", "Terrain Height:", 0.0, 1.5,
               "Vertical scale of the authored solid land. Authored zero regions remain water.", bucket="terrain"),
        Slider("shockwave_grid_terrain_detail", "Terrain Detail:", 0.0, 1.0,
               "Fine surface definition on solid terrain, without moving its water boundary.", bucket="terrain"),
        Colour("shockwave_grid_terrain_fill_color", "Terrain Fill:", "Choose Terrain Fill Colour", bucket="terrain"),
        Colour("shockwave_grid_water_color", "Water Colour:", "Choose Lake Water Colour",
               "The water's authored base colour, including alpha.", bucket="waves"),
        Colour("shockwave_grid_line_color", "Ripple / Shore Colour:", "Choose Ripple and Shore Colour",
               "Base colour of water ripple lines and shoreline accents. Wave crests blend toward Wave / Ridge Glow. "
               "Alpha controls the ripple lines' opacity.", bucket="waves"),
        Colour("shockwave_grid_crest_color", "Wave / Ridge Glow:", "Choose Wave and Ridge Glow Colour",
               "Colour of musical water crests and energized terrain ridges, including alpha.",
               bucket="waves"),
        Slider("shockwave_grid_wave_height", "Wave Height:", 0.0, 1.0,
               "How high musical waves lift the water surface.", bucket="waves"),
        Slider("shockwave_grid_wave_speed", "Wave Speed:", 0.0, 1.0,
               "How fast musical waves propagate across the water.", bucket="waves"),
        Slider("shockwave_grid_water_swell", "Water Swell:", 0.0, 1.0,
               "A sea that runs in from the far shore and rises with the music: calm in quiet passages, high in loud "
               "ones, roughened by the voice, each hit sending rings across it. It takes the place of Wave Height's "
               "lone waves. 0 turns it off.", bucket="waves"),
        Slider("shockwave_grid_water_detail", "Water Detail:", 0.0, 1.0,
               "Small surface details on the lake, separate from musical wave height.", bucket="waves"),
        Slider("shockwave_grid_water_lines", "Water Lines:", 0.0, 1.0,
               "The lines on the water and along its edge, with their glow. Lower fades them; 0 hides them "
               "completely, leaving the water's colour, reflection, shine, Sun / Moon path and Water Reaction.",
               bucket="waves"),
        Slider("shockwave_grid_scroll", "Water Flow:", 0.0, 1.0,
               "Slow surface flow across the water, without moving authored terrain.", bucket="waves"),
        Slider("shockwave_grid_idle", "Idle Swell:", 0.0, 1.0,
               "Subtle water swell between musical waves.", bucket="waves"),
        Slider("shockwave_grid_water_reflection", "Water Reflection:", 0.0, 1.0,
               "Reflection strength on the water surface.", bucket="waves"),
        Slider("shockwave_grid_water_shine", "Water Shine:", 0.0, 1.0,
               "The water's own surface, whatever the land's style: a tinted body under a rippled mirror of the sky, "
               "dark looking down and bright at grazing angles, with the Sun or Moon glinting in it.", bucket="waves"),
        Slider("shockwave_grid_water_glint", "Sun / Moon Path:", 0.0, 1.0,
               "A glittering path of light on the water below the Sun or Moon, brightening with its halo's "
               "music. 0 turns it off.", bucket="waves", enabled_when=_BASIN_BODY),
        Slider("shockwave_grid_water_reaction", "Water Reaction:", 0.0, 1.0,
               "How strongly the lake lights up with the music: a glowing net of ripple lines over the water, a "
               "brighter shore and island glow and Sun / Moon path. Loud passages light it more, beats swing it. "
               "0 turns it off.", bucket="waves"),
        Slider("shockwave_grid_rain", "Rain:", 0.0, 1.0,
               "How hard it rains on the lake. Each drop strikes the water itself: its rings spread, cross, and turn back "
               "at the shore. 0 turns the rain off, with no work at all.", bucket="rain"),
        Slider("shockwave_grid_rain_drop", "Drop Size:", 0.0, 1.0,
               "How heavy the drops are: how deep their rings run.", bucket="rain"),
        Slider("shockwave_grid_rain_reaction", "Rain Reaction:", 0.0, 1.0,
               "How the rain follows the music: each beat lands as a large drop where its wave begins, and loud passages "
               "rain harder. 0 leaves the rain to itself.", bucket="rain"),
        Slider("shockwave_grid_rain_splashes", "Splashes:", 0.0, 1.0,
               "How high the water stands up where drops land. 0 leaves only the rings.", bucket="rain"),
        Toggle("shockwave_grid_terrain_reaction_enabled", "React to Music:", "Reshape the land with the music",
               "Off keeps the land exactly as authored, with no reaction work at all.", bucket="reaction"),
        Slider("shockwave_grid_terrain_reaction_strength", "Strength:", 0.0, 1.0,
               "How far the land moves, as a share of Terrain Height.", bucket="reaction",
               when=_TERRAIN_REACTION),
        Slider("shockwave_grid_terrain_pulses", "Pulses:", 0.0, 1.0,
               "Ground waves: each hit sends a broad roll through the land, rising and sinking as it passes.",
               bucket="reaction", when=_TERRAIN_REACTION),
        Slider("shockwave_grid_terrain_peaks", "Peaks:", 0.0, 1.0,
               "Landforms answer their part of the spectrum: bass heaves the low ground, mids roll the slopes, "
               "treble lifts the peaks. Each part is weighed by its share and its change, so no one band drowns "
               "the rest.", bucket="reaction", when=_TERRAIN_REACTION),
        Slider("shockwave_grid_terrain_swell", "Swell:", 0.0, 1.0,
               "A broad, slow rise and fall across the whole land.", bucket="reaction", when=_TERRAIN_REACTION),
        Slider("shockwave_grid_terrain_growth", "Growth:", 0.0, 1.0,
               "Mounds and spires that stand only while the music holds them up: none in quiet passages, more and "
               "taller the louder it gets, each hit lifting them further. 0 turns it off.",
               bucket="reaction", when=_TERRAIN_REACTION),
        Slider("shockwave_grid_terrain_growth_shape", "Growth Shape:", 0.0, 1.0,
               "What Growth raises: broad low mounds at 0, slender tall spires at 100%.",
               bucket="reaction", when=_TERRAIN_REACTION),
        Slider("shockwave_grid_terrain_growth_density", "Growth Density:", 0.0, 1.0,
               "How closely Growth's mounds or spires stand: fewer and wider toward 0, more and narrower toward "
               "100%. 50% is the usual spacing.", bucket="reaction", when=_TERRAIN_REACTION),
        Choice("shockwave_grid_terrain_growth_region", "Growth Region:", NEON_GROWTH_REGIONS,
               "Where Growth may rise: everywhere on the land, only on the far land past the authored terrain, "
               "or by elevation, following the Reaction Shaper's curve.", bucket="reaction",
               when=_TERRAIN_REACTION),
        Slider("shockwave_grid_terrain_spire_glow", "Spire Glow:", 0.0, 1.0,
               "What Growth raises lights up on each hit and fades again, brightest at the tallest tips. "
               "Needs Growth above 0. 0 turns it off.", bucket="reaction", when=_TERRAIN_REACTION),
        Colour("shockwave_grid_terrain_spire_glow_color", "Spire Glow Colour:", "Choose Spire Glow Colour",
               "The colour Growth's mounds and spires light up in.", bucket="reaction", when=_TERRAIN_REACTION),
        Slider("shockwave_grid_terrain_indents", "Indents:", 0.0, 1.0,
               "Dents pressed into the land with the music: hollows open in loud passages and deepen on each hit, "
               "never below the land's floor. 0 turns it off.", bucket="reaction", when=_TERRAIN_REACTION),
        Slider("shockwave_grid_vertex_trace", "Vertex Trace:", 0.0, 1.0,
               "Hits send fronts of colour through the land's points and contour lines: the voice sets their pace, a "
               "crawl when it is soft and a race when it soars, and each hit how deep the colour goes. This is how far "
               "they take the colour. 0 turns it off.", bucket="reaction",
               when=_TERRAIN_REACTION),
        Colour("shockwave_grid_vertex_trace_color", "Trace Colour:", "Choose Trace Colour",
               "The colour a trace runs in.", bucket="reaction", when=_TERRAIN_REACTION),
        Choice("shockwave_grid_vertex_trace_start", "Trace Start:", NEON_TRACE_STARTS,
               "Where a trace begins and which way it runs, as the camera sees it. Random lights scattered points "
               "instead.", bucket="reaction", when=_TERRAIN_REACTION),
        Slider("shockwave_grid_vertex_trace_length", "Trace Length:", 0.1, 1.0,
               "How long the colour trails behind a trace's front, as a share of its whole run.", bucket="reaction",
               when=_TERRAIN_REACTION),
        Custom("terrain_shaper", "reaction", keys=("shockwave_grid_terrain_shaper",)),
        Slider("shockwave_grid_terrain_motion_speed", "Motion Speed:", 0.0, 1.0,
               "How quickly the reshaping wanders while the music plays; it holds still in silence.",
               bucket="reaction", when=_TERRAIN_REACTION),
        Slider("shockwave_grid_terrain_growth_attack", "Rise:", 0.08, 2.0,
               "Seconds for the land to answer the music.", bucket="reaction", suffix=" s", when=_TERRAIN_REACTION),
        Slider("shockwave_grid_terrain_growth_release", "Settle:", 0.2, 4.0,
               "Seconds for the land to settle back after the music eases.", bucket="reaction", suffix=" s",
               when=_TERRAIN_REACTION),
        Choice("shockwave_grid_wire_display", "Surface Style:", _BASIN_WIRE_CHOICES,
               "Choose vertices, glass or both; lake and mountain outlines are always independent.", bucket="render"),
        Colour("shockwave_grid_glass_tint", "Glass Tint:", "Choose Glass Tint", bucket="render",
               when=("shockwave_grid_wire_display", _BASIN_GLASS)),
        Slider("shockwave_grid_glass_strength", "Glass Strength:", 0.0, 1.0, bucket="render",
               when=("shockwave_grid_wire_display", _BASIN_GLASS)),
        Slider("shockwave_grid_glass_roughness", "Glass Roughness:", 0.05, 0.5, bucket="render",
               when=("shockwave_grid_wire_display", _BASIN_GLASS)),
        Colour("shockwave_grid_vertex_color", "Vertex Colour:", "Choose Vertex Colour", bucket="render",
               when=("shockwave_grid_wire_display", _BASIN_PLAIN_POINTS)),
        Colour("shockwave_grid_vertex_accent_color", "Vertex Accent:", "Choose Vertex Accent Colour", bucket="render",
               when=("shockwave_grid_wire_display", _BASIN_PLAIN_POINTS)),
        Colour("shockwave_grid_vertex_outline_color", "Vertex Outline:", "Choose Glass Vertex Outline Colour", bucket="render",
               when=("shockwave_grid_wire_display", _BASIN_GLASS_POINTS)),
        Slider("shockwave_grid_density", "Surface Detail:", 0.0, 1.0, "Vertex density and water-surface detail (also affects render workload).",
               bucket="render"),
        Slider("shockwave_grid_depth_scale", "Depth Scale:", 0.0, 1.0,
               "Vertices and ridge lines grow toward the camera, as if drawn on the land itself (up to three "
               "times their size). 0 keeps them one size on screen.", bucket="render"),
        Slider("shockwave_grid_contour_lines", "Contour Lines:", 0.0, 1.0,
               "Level lines over the land's slopes, like a contour map, fading where they would crowd. 0 draws none.",
               bucket="render"),
        Slider("shockwave_grid_floor", "Base Opacity:", 0.0, 1.0,
               "Shared base visibility of land and water before their independent colour alpha.", bucket="render",
               percent=True),
        Slider("shockwave_grid_horizon_thickness", "Horizon Thickness:", 0.0, 4.0,
               "Distant horizon width in physical pixels; inherits Ridge/Shore Colour. Zero hides its highlight, not land occlusion.",
               bucket="render", scale=10, decimals=1, suffix=" px"),
        Toggle("shockwave_grid_sky_enabled", "Sky:", "Enable neon sky", bucket="sky"),
        Slider("shockwave_grid_sky_strength", "Sky Strength:", 0.0, 1.0,
               "Sky intensity behind the basin.", bucket="sky", enabled_when=("shockwave_grid_sky_enabled", True)),
        # Never greyed: the far land fades into it with the Sky off too.
        Colour("shockwave_grid_sky_color", "Sky Colour:", "Choose Basin Sky Colour", bucket="sky",
               tooltip="The sky's own colour. The far land fades into it too, even while the Sky is off."),
        Colour("shockwave_grid_horizon_color", "Horizon:", "Choose Horizon Colour", bucket="sky",
               enabled_when=("shockwave_grid_sky_enabled", True)),
        Colour("shockwave_grid_cloud_color", "Clouds:", "Choose Cloud Colour", bucket="sky",
               enabled_when=("shockwave_grid_sky_enabled", True)),
        Colour("shockwave_grid_star_color", "Stars:", "Choose Star Colour", bucket="sky",
               enabled_when=("shockwave_grid_sky_enabled", True)),
        Toggle("shockwave_grid_volumetric_clouds", "Volumetric Clouds:", "Draw lit, drifting clouds",
               "Soft clouds across the sky, lit from the Sun or Moon's side and drifting slowly. They replace the "
               "thin cloud bands and take the Cloud Colour.", bucket="sky", when=_SKY, enabled_when=_SKY),
        Slider("shockwave_grid_cloud_coverage", "Cloud Coverage:", 0.0, 1.0, "How much of the sky the clouds cover.",
               bucket="sky", when=_CLOUDS, enabled_when=_CLOUDS),
        Slider("shockwave_grid_cloud_softness", "Cloud Softness:", 0.0, 1.0,
               "Crisp-edged clouds at 0, soft wispy ones at 1.", bucket="sky", when=_CLOUDS, enabled_when=_CLOUDS),
        Slider("shockwave_grid_cloud_threads", "Cloud Threads:", 0.0, 1.0,
               "Round, billowing clouds at 0; high cloud the wind has drawn out into long fine threads at 1.",
               bucket="sky", when=_CLOUDS, enabled_when=_CLOUDS),
        Slider("shockwave_grid_cloud_scale", "Cloud Size:", 0.0, 1.0, "Large, near clouds at 0; small, far ones at 1.",
               bucket="sky", when=_CLOUDS, enabled_when=_CLOUDS),
        Slider("shockwave_grid_cloud_opacity", "Cloud Opacity:", 0.0, 1.0, "How solid the clouds are.",
               bucket="sky", percent=True, when=_CLOUDS, enabled_when=_CLOUDS),
        Slider("shockwave_grid_cloud_drift", "Cloud Drift:", 0.0, 1.0,
               "How fast the clouds drift, up to a third faster while the music swells; 0 holds them still.",
               bucket="sky", when=_CLOUDS, enabled_when=_CLOUDS),
        Toggle("shockwave_grid_nebula_enabled", "Nebula:", "Paint a nebula into the sky",
               "Wisps of two colours behind the stars.", bucket="sky", when=_SKY, enabled_when=_SKY),
        Slider("shockwave_grid_nebula_intensity", "Nebula Intensity:", 0.0, 1.0, "How bright the nebula is.",
               bucket="sky", when=_NEBULA, enabled_when=_NEBULA),
        Slider("shockwave_grid_nebula_scale", "Nebula Detail:", 0.0, 1.0, "Broad clouds of colour at 0, fine wisps at 1.",
               bucket="sky", when=_NEBULA, enabled_when=_NEBULA),
        Slider("shockwave_grid_nebula_filaments", "Nebula Filaments:", 0.0, 1.0,
               "Soft billowing gas at 0; thin bright strands at 1.", bucket="sky", when=_NEBULA, enabled_when=_NEBULA),
        Slider("shockwave_grid_nebula_dust", "Nebula Dust:", 0.0, 1.0,
               "Dark lanes of dust through the gas that hide the stars behind them.", bucket="sky", when=_NEBULA,
               enabled_when=_NEBULA),
        Slider("shockwave_grid_nebula_position", "Nebula Position:", 0.0, 1.0,
               "Where around the sky the nebula sits; 0 is above the far shore.", bucket="sky", when=_NEBULA,
               enabled_when=_NEBULA),
        Slider("shockwave_grid_nebula_drift", "Nebula Drift:", 0.0, 1.0,
               "How fast the gas streams along its bands, folding as it goes, up to a third faster while the music "
               "swells; 0 holds it still.", bucket="sky", when=_NEBULA,
               enabled_when=_NEBULA),
        Colour("shockwave_grid_nebula_color_a", "Nebula Rim Colour:", "Choose Nebula Rim Colour",
               "The outer gas and its filaments.", bucket="sky", when=_NEBULA, enabled_when=_NEBULA),
        Colour("shockwave_grid_nebula_color_b", "Nebula Core Colour:", "Choose Nebula Core Colour",
               "The dense heart of the gas, which burns toward white.", bucket="sky", when=_NEBULA,
               enabled_when=_NEBULA),
        Toggle("shockwave_grid_starscape_beat", "Starscape Beat:",
               "On stronger admitted beats, briefly brighten three widely separated stars across the sky. Gentle decay; no separate DSP clock.",
               bucket="sky", when=("shockwave_grid_sky_enabled", True), enabled_when=("shockwave_grid_sky_enabled", True)),
        Slider("shockwave_grid_star_glow_strength", "Star Glow Intensity:", 0.0, 2.0,
               "Brightened stars on admitted strong beats.", bucket="sky",
               when=(("shockwave_grid_sky_enabled", True), ("shockwave_grid_starscape_beat", True)),
               enabled_when=(("shockwave_grid_sky_enabled", True), ("shockwave_grid_starscape_beat", True))),
        Slider("shockwave_grid_star_glow_reactivity", "Star Glow Reactivity:", 0.0, 2.0,
               "Brightness response of the three selected beat stars.", bucket="sky",
               when=(("shockwave_grid_sky_enabled", True), ("shockwave_grid_starscape_beat", True)),
               enabled_when=(("shockwave_grid_sky_enabled", True), ("shockwave_grid_starscape_beat", True))),
        Slider("shockwave_grid_star_size", "Star Size:", 0.0, 1.0,
               "How large beat stars burst at their peak: a small diamond at 0, long four-point spikes with "
               "shorter diagonals at 1.", bucket="sky",
               when=(("shockwave_grid_sky_enabled", True), ("shockwave_grid_starscape_beat", True)),
               enabled_when=(("shockwave_grid_sky_enabled", True), ("shockwave_grid_starscape_beat", True))),
        Colour("shockwave_grid_star_glow_color", "Star Glow Colour:", "Choose Beat Star Glow Colour",
               "The colour beat stars light up in. Alpha is how far they move from the Stars colour toward "
               "this one (0 keeps the Stars colour); their brightness stays with Star Glow Intensity.", bucket="sky",
               when=(("shockwave_grid_sky_enabled", True), ("shockwave_grid_starscape_beat", True)),
               enabled_when=(("shockwave_grid_sky_enabled", True), ("shockwave_grid_starscape_beat", True))),
        Toggle("shockwave_grid_sun_enabled", "Celestial Body:", "Show Sun / Moon", bucket="celestial"),
        Choice("shockwave_grid_sun_mode", "Body:", tuple(BASIN_BODY_MODES), bucket="celestial", enabled_when=_BASIN_BODY),
        Colour("shockwave_grid_sun_color", "Sun Colour:", "Choose Neon Sun Colour", bucket="celestial",
               when=("shockwave_grid_sun_mode", "Sun"), enabled_when=_BASIN_BODY),
        Colour("shockwave_grid_moon_color", "Moon Colour:", "Choose Moon Colour", bucket="celestial",
               when=("shockwave_grid_sun_mode", "Moon"), enabled_when=_BASIN_BODY),
        Choice("shockwave_grid_moon_style", "Moon Style:", tuple(BASIN_MOON_STYLES),
               "Disc shows the whole Moon: an even glowing face and a shaded side in the sky's own dusk, with a bright rim. "
               "Crescent shows only the light: its tips reach round as Moon Phase fills it, until it is full. "
               "Eclipse is a black Moon with its lit side white-hot, and the Light Rays pass behind it.",
               bucket="celestial", when=("shockwave_grid_sun_mode", "Moon"), enabled_when=_BASIN_BODY),
        Slider("shockwave_grid_moon_phase", "Moon Phase:", 0.0, 1.0,
               "Manually chosen lunar phase: 0/1 New, 0.125 waxing crescent, 0.25 first quarter, "
               "0.5 Full, 0.75 last quarter, 0.875 waning crescent. Not based on real date, "
               "time or celestial orbit speed.", bucket="celestial",
               when=("shockwave_grid_sun_mode", "Moon"), enabled_when=_BASIN_BODY),
        Slider("shockwave_grid_moon_tilt", "Moon Tilt:", -90.0, 90.0,
               "Leans the Moon's lit side: down above 0, up below it.", bucket="celestial", signed=True, scale=1, decimals=0,
               suffix="°", when=("shockwave_grid_sun_mode", "Moon"), enabled_when=_BASIN_BODY),
        Slider("shockwave_grid_sun_size", "Size:", 0.1, 1.0,
               "Celestial body size in scene units.", bucket="celestial", enabled_when=_BASIN_BODY),
        Slider("shockwave_grid_sun_x", "Position X:", -2.0, 2.0,
               "Horizontal position in basin half-widths. Easiest placed by dragging the Sun / Moon in the Studio's Sky & Light; this fine-tunes it.", bucket="celestial", signed=True, enabled_when=_BASIN_BODY),
        Slider("shockwave_grid_sun_y", "Position Y:", 0.1, 3.0,
               "Height above the basin in scene units. Easiest placed by dragging the Sun / Moon in the Studio's Sky & Light.", bucket="celestial", enabled_when=_BASIN_BODY),
        Slider("shockwave_grid_sun_z", "Position Z:", -6.0, 2.0,
               "Scene depth: negative positions lie farther into the basin. Easiest placed by dragging the Sun / Moon in the Studio's Sky & Light.", bucket="celestial", signed=True, enabled_when=_BASIN_BODY),
        Toggle("shockwave_grid_sun_orbit_enabled", "Orbit:", "Orbit around basin centre", bucket="celestial", enabled_when=_BASIN_BODY),
        Slider("shockwave_grid_sun_orbit_speed", "Orbit Speed:", 0.0, 0.025, bucket="celestial", scale=1000, decimals=3, suffix=" rev/s",
               enabled_when=(_BASIN_BODY, ("shockwave_grid_sun_orbit_enabled", True))),
        Toggle("shockwave_grid_celestial_glow_enabled", "Celestial Halo:",
               "Show a halo surrounding the Sun or Moon without changing its light or reflections.",
               bucket="celestial", when=_BASIN_BODY),
        Slider("shockwave_grid_celestial_glow_strength", "Halo Intensity:", 0.0, 2.0,
               "Baseline brightness of the Sun/Moon glow.", bucket="celestial",
               when=(_BASIN_BODY, ("shockwave_grid_celestial_glow_enabled", True)), enabled_when=_BASIN_BODY),
        Slider("shockwave_grid_celestial_glow_reactivity", "Halo Reactivity:", 0.0, 2.0,
               "Musical halo pulse from existing midband presence and recent beats; higher values retain beat contrast.", bucket="celestial",
               when=(_BASIN_BODY, ("shockwave_grid_celestial_glow_enabled", True)), enabled_when=_BASIN_BODY),
        Toggle("shockwave_grid_celestial_rim_vertices", "Celestial Rim Vertices:",
               "Experimental sparse glowing marks along the illuminated outer rim of the Sun or Moon.",
               bucket="celestial", when=(_BASIN_BODY, ("shockwave_grid_celestial_glow_enabled", True)),
               enabled_when=_BASIN_BODY),
        Toggle("shockwave_grid_sun_rays_enabled", "Light Rays:", "Show light rays streaming from the Sun or Moon",
               "Visible rays from the Sun or Moon that the mountains, water and clouds block.", bucket="celestial",
               when=_BASIN_BODY, enabled_when=_BASIN_BODY),
        Slider("shockwave_grid_sun_rays_strength", "Ray Strength:", 0.0, 2.0, bucket="celestial",
               when=(_BASIN_BODY, ("shockwave_grid_sun_rays_enabled", True)),
               enabled_when=(_BASIN_BODY, ("shockwave_grid_sun_rays_enabled", True))),
        Colour("shockwave_grid_sun_rays_color", "Ray Colour:", "Choose Light Ray Colour", bucket="celestial",
               when=(_BASIN_BODY, ("shockwave_grid_sun_rays_enabled", True)),
               enabled_when=(_BASIN_BODY, ("shockwave_grid_sun_rays_enabled", True))),
        Slider("shockwave_grid_sun_rays_length", "Ray Length:", 0.0, 1.0,
               "How far the rays stream from the light: short beams at 0, across the whole card at 1.",
               bucket="celestial", when=(_BASIN_BODY, ("shockwave_grid_sun_rays_enabled", True)),
               enabled_when=(_BASIN_BODY, ("shockwave_grid_sun_rays_enabled", True))),
        Slider("shockwave_grid_sun_rays_spread", "Ray Spread:", 0.0, 1.0,
               "How wide a glow round the Sun or Moon the rays stream from: narrow beams at 0, broad at 1.",
               bucket="celestial", when=(_BASIN_BODY, ("shockwave_grid_sun_rays_enabled", True)),
               enabled_when=(_BASIN_BODY, ("shockwave_grid_sun_rays_enabled", True))),
        Slider("shockwave_grid_sun_rays_beams", "Separate Beams:", 0.0, 1.0,
               "How far the rays part into single beams that slowly come and go: 0 is one even light.",
               bucket="celestial", percent=True, when=(_BASIN_BODY, ("shockwave_grid_sun_rays_enabled", True)),
               enabled_when=(_BASIN_BODY, ("shockwave_grid_sun_rays_enabled", True))),
        Slider("shockwave_grid_glow", "Surface Glow:", 0.0, 1.0,
               "Emission from terrain, shoreline, skyline and wave highlights; distinct from body and star halos.", bucket="glow"),
        Slider("shockwave_grid_horizon", "Ridge Light Response:", 0.0, 1.0,
               "How strongly the frequency response lights up terrain ridges.", bucket="glow"),
        Colour("shockwave_grid_water_line_glow_color", "Water Line Glow:", "Choose Water Line Glow Colour",
               "The colour the lines on the water glow in. Alpha is how far their glow moves from the ripple "
               "colours toward this one (0 keeps the ripple colours). Glows only while Surface Glow is above zero.",
               bucket="glow"),
        Slider("shockwave_grid_water_line_glow", "Water Line Glow Strength:", 0.0, 3.0,
               "How brightly the lines on the water glow, on top of Surface Glow; 1 is the shared surface glow.",
               bucket="glow"),
        Slider("shockwave_grid_shore_glow", "Shore Glow:", 0.0, 2.0,
               "Light along the water's edge, spreading out over the water and a little up the bank; it swells "
               "with the music. 0 keeps only the shoreline. Glows only while Surface Glow is above zero.",
               bucket="glow"),
        Colour("shockwave_grid_shore_glow_color", "Shore Glow Colour:", "Choose Shore Glow Colour",
               "The colour of the water's edge glow. Alpha is how far it moves from the shoreline's own colours "
               "toward this one (0 keeps the shoreline colours).", bucket="glow"),
        Custom("shape", "response", keys=("shockwave_grid_mirrored", "shockwave_grid_shape_nodes",
                     "shockwave_grid_notch_positions_mirrored", "shockwave_grid_notch_positions_linear",
                     "shockwave_grid_lane_strengths_mirrored", "shockwave_grid_lane_strengths_linear")),
        Slider("shockwave_grid_wave_amplitude", "Reactivity:", 0.0, 1.0,
               "Overall musical drive after the independent frequency lane routing.", bucket="response", source=True),
        Slider("shockwave_grid_profile_floor", "Response Floor:", 0.05, 0.30,
               "Minimum retained body of the audio response profile.", bucket="response", source=True),
        Slider("shockwave_grid_drop_speed", "Falloff:", 0.5, 3.0,
               "How quickly the frequency response falls after the music softens.", bucket="response", source=True),
        Custom("smoothing", "response", keys=("shockwave_grid_visual_smoothing_enabled", "shockwave_grid_visual_smoothing", "shockwave_grid_solid_bar_hysteresis_enabled")),
        Slider("shockwave_grid_camera_fov", "Camera Field of View:", *NEON_CAMERA_SPEC.fov_range,
               scale=1, integer=True, suffix="\u00b0", decimals=0, bucket="camera",
               tooltip="Change the vertical viewing angle without moving the camera. Narrow angles frame distant "
                       "land like a long lens; W/A/S/D fly, Q/E turn, Shift+W/S look up or down, R returns home."),
        Toggle("shockwave_grid_auto_rotate", "", "Auto Rotate", bucket="camera",
               tooltip="Let the camera pan slowly back and forth across the landscape by itself after a while "
                       "without camera input."),
        Slider("shockwave_grid_auto_rotate_after", "Auto Rotate After:", 1.0, 120.0, scale=1, integer=True,
               suffix=" s", decimals=0, bucket="camera", when=_NEON_AUTO_ROTATE,
               tooltip="Wait this many seconds after the last camera interaction before Auto Rotate begins."),
        Slider("shockwave_grid_auto_rotate_speed", "Auto Rotate Speed:", 1.0, 30.0, scale=1, integer=True,
               suffix="\u00b0/s", decimals=0, bucket="camera", when=_NEON_AUTO_ROTATE,
               tooltip="Set how fast the camera pans across the middle of its sweep, in degrees per second; it "
                       "slows to a stop at each end before turning back."),
        # The shared framed camera (core.settings.framed_camera), moved live: W/A/S/D flight, Q/E yaw,
        # Shift+W/S pitch, held-left orbit, Alt+right pan, Alt+wheel dolly and R home. Tilt 0 is a level
        # horizon; the eye itself never enters the land or water.
        Slider("shockwave_grid_tilt", "", NEON_TILT_RANGE[0], NEON_TILT_RANGE[1], bucket=""),
        Slider("shockwave_grid_turn", "", NEON_TURN_RANGE[0], NEON_TURN_RANGE[1], bucket=""),
        SceneCameraPosition("shockwave_grid_camera_position", "Camera Position:", bucket="camera",
               tooltip="Move the real camera eye over the landscape without changing the lens. It stays above the "
                       "land and water. Drag the diamond to move, Shift+drag for depth, drag the Aim point to turn; "
                       "W/A/S/D fly the same eye in the card and R returns to the preset's view."),
        Slider("shockwave_grid_scene_scale", "", 0.25, 4.0),
        Slider("shockwave_grid_scene_pan_x", "", -2.0, 2.0),
        Slider("shockwave_grid_scene_pan_y", "", -2.0, 2.0),
    ) + audio_analysis_entries("shockwave_grid", block_size=256, agc=0.4),
)


# ---- Oscilloscope (`oscilloscope`) ---------------------------------------------------------------

def _oscilloscope() -> ModeSettings:
    from rendering.gl_programs.oscilloscope_options import OSC_DISPLAYS, OSC_GRATICULES

    return ModeSettings(
        "oscilloscope",
        attr_prefix="osc",
        buckets=(
            Bucket("display", "Display",
                   "How the audio is drawn: the triggered trace, the trace around a ring, or the signal against "
                   "itself as an X/Y figure."),
            Bucket("beam", "Beam", "The beam's colours, width and glow, and how long its afterglow lasts."),
            Bucket("reaction", "Reaction", "How the beam answers the music beyond the waveform itself."),
            Bucket("screen", "Screen", "The scope's faint scale behind the beam.", advanced=True),
        ),
        entries=(
            Choice("osc_display", "Display:", OSC_DISPLAYS,
                   "Trace: the waveform across the screen, held steady by a trigger. Ring: the same trace around a "
                   "circle. Phase: the signal against itself a moment later, the swirling figures of an X/Y scope.",
                   bucket="display", logical=True),
            Slider("osc_span", "Time Span:", 5.0, 60.0,
                   "How much audio the trace shows: a few cycles of a note at 5 ms, a dense sweep at 60 ms.",
                   bucket="display", logical=True, scale=1, decimals=0, suffix=" ms"),
            Slider("osc_detail", "Detail:", 0.0, 1.0,
                   "How much of the music's fine detail the trace draws: smooth flowing waves at 0, every "
                   "cymbal and breath at 1.", bucket="display", logical=True),
            Slider("osc_calm", "Trace Calm:", 0.0, 1.0,
                   "Carries the shape from frame to frame, as a scope's averaging does, so busy music reads as a "
                   "moving wave (or, in Phase, a turning figure) instead of static. Loudness and hits still arrive "
                   "at once. Zero draws each capture as it comes.",
                   bucket="display", logical=True),
            Slider("osc_gain", "Gain:", 0.25, 4.0,
                   "How tall the waveform is drawn. High gain squeezes loud passages softly at the edges.",
                   bucket="display", logical=True),
            Slider("osc_delay", "Phase Delay:", 0.1, 6.0,
                   "Phase display only: how far apart the two moments it compares are. Short delays draw tight "
                   "loops, long ones wide knots.",
                   bucket="display", logical=True, scale=10, decimals=1, suffix=" ms", when=("osc_display", "Phase")),
            Colour("osc_beam_color", "Beam Colour:", "Choose Beam Colour",
                   "The beam's colour; its centre burns toward white.", bucket="beam", alpha=False),
            Colour("osc_beam_glow_color", "Glow Colour:", "Choose Glow Colour",
                   "The colour of the light around the beam.", bucket="beam", alpha=False),
            Slider("osc_beam_width", "Beam Width:", 0.5, 4.0, "The beam's thickness in pixels at normal size.",
                   bucket="beam", scale=10, decimals=1, suffix=" px"),
            Slider("osc_glow", "Glow:", 0.0, 1.0, "How much light spreads around the beam; zero turns it off.",
                   bucket="beam"),
            Slider("osc_afterglow", "Afterglow:", 0.0, 1.0,
                   "How long earlier traces linger and fade, like a scope's phosphor. Zero shows only the live trace.",
                   bucket="beam", logical=True),
            Slider("osc_analog", "Analog Beam:", 0.0, 1.0,
                   "Dims the beam where it moves fast, as a real scope's beam does, so steep strokes read fainter "
                   "than slow ones.", bucket="beam"),
            Slider("osc_spectral", "Spectral Colour:", 0.0, 1.0,
                   "Tints the beam by how bright the music sounds: warm for bass, cool for treble.",
                   bucket="reaction"),
            Slider("osc_flare", "Hit Flare:", 0.0, 1.0,
                   "How much the beam thickens and flares on each beat; big hits flare most.", bucket="reaction"),
            Slider("osc_pulse", "Loudness Glow:", 0.0, 1.0,
                   "How much louder passages make the beam burn and glow brighter.", bucket="reaction"),
            Choice("osc_graticule", "Graticule:", OSC_GRATICULES,
                   "The scale behind the beam: the classic grid, only the centre axes, or none.", bucket="screen"),
            Colour("osc_graticule_color", "Graticule Colour:", "Choose Graticule Colour",
                   "The scale's colour; its alpha sets how faint it is.", bucket="screen",
                   when=("osc_graticule", ("Grid", "Crosshair"))),
        ) + audio_analysis_entries("oscilloscope", block_size=128, agc=0.4),
    )


# ---- Spline Curve (`devcurve`) -------------------------------------------------------------------

# DevCurve solves its full visual snapshot on the logical clock, including styling.

_DEVCURVE = ModeSettings(
    "devcurve",
    buckets=(
        Bucket("shaper", "Shaper", "Layer-first spline editor with per-layer shape and energy arrows."),
        Bucket("core", "Core", "Global curve motion and fill styling."),
        Bucket("foreground_fx", "Foreground FX", "Optional dynamic shadow/specular effects for the current top layer."),
        Bucket("ghost", "Ghost", "Optional fading trail behind the curves.", advanced=True),
    ),
    entries=(
        Custom("layers", "shaper", keys=(
                   'devcurve_active_layer',
                   'devcurve_layer_bass_shape_nodes',
                   'devcurve_layer_bass_enabled',
                   'devcurve_layer_bass_color',
                   'devcurve_layer_bass_alpha',
                   'devcurve_layer_bass_power',
                   'devcurve_layer_bass_offset',
                   'devcurve_layer_bass_outline_color',
                   'devcurve_layer_bass_outline_width',
                   'devcurve_layer_bass_order',
                   'devcurve_layer_vocals_shape_nodes',
                   'devcurve_layer_vocals_enabled',
                   'devcurve_layer_vocals_color',
                   'devcurve_layer_vocals_alpha',
                   'devcurve_layer_vocals_power',
                   'devcurve_layer_vocals_offset',
                   'devcurve_layer_vocals_outline_color',
                   'devcurve_layer_vocals_outline_width',
                   'devcurve_layer_vocals_order',
                   'devcurve_layer_mids_shape_nodes',
                   'devcurve_layer_mids_enabled',
                   'devcurve_layer_mids_color',
                   'devcurve_layer_mids_alpha',
                   'devcurve_layer_mids_power',
                   'devcurve_layer_mids_offset',
                   'devcurve_layer_mids_outline_color',
                   'devcurve_layer_mids_outline_width',
                   'devcurve_layer_mids_order',
                   'devcurve_layer_transients_shape_nodes',
                   'devcurve_layer_transients_enabled',
                   'devcurve_layer_transients_color',
                   'devcurve_layer_transients_alpha',
                   'devcurve_layer_transients_power',
                   'devcurve_layer_transients_offset',
                   'devcurve_layer_transients_outline_color',
                   'devcurve_layer_transients_outline_width',
                   'devcurve_layer_transients_order',
               )),
        Slider('devcurve_base_level', 'Base Level:', 0.1, 0.9,
               'Global baseline height for all Spline Curve layers.', bucket='core', logical=True, percent=True),
        Slider('devcurve_motion_power', 'Motion Power:', 0.0, 3.0,
               'Master reactive deformation gain for all layers.', bucket='core', logical=True, suffix="x"),
        Slider('devcurve_idle_motion', 'Idle Motion:', 0.0, 1.5,
               'Constant low-energy wobble while idle or between beats.', bucket='core', logical=True),
        Slider('devcurve_idle_speed', 'Idle Speed:', 0.05, 2.0,
               'Travel speed of the low-energy idle wobble.', bucket='core', logical=True, suffix="x"),
        Slider('devcurve_smoothness', 'Smoothness:', 0.0, 1.0,
               'Extra curve smoothing. Higher values reduce lumpiness while keeping spline motion reactive.', bucket='core', logical=True, percent=True),
        Slider('devcurve_swell_strength', 'Swell Strength:', 0.0, 2.0,
               'How much each beat swells the curves as it travels across them. 0 keeps only the height reaction.', bucket='core', logical=True, suffix="x"),
        Slider('devcurve_swell_speed', 'Swell Speed:', 0.2, 2.0,
               'How fast beat swells travel across the curves (screen widths per second in a usual passage).', bucket='core', logical=True, suffix="x"),
        Toggle('devcurve_foreground_shadow_enabled', '', 'Shadow',
               'Enable a dynamic full-width shadow fill tied to the current foreground layer.', bucket='foreground_fx', logical=True, row_group='foreground'),
        Toggle('devcurve_foreground_specular_enabled', '', 'Specular',
               'Enable a dynamic crest-following specular highlight on the foreground layer.', bucket='foreground_fx', logical=True, row_group='foreground'),
        Slider('devcurve_foreground_shadow_alpha', 'Shadow Alpha:', 0.0, 1.0,
               'Opacity of the dynamic foreground shadow.', bucket='foreground_fx', logical=True, percent=True, when=("devcurve_foreground_shadow_enabled", True)),
        Slider('devcurve_foreground_shadow_darken', 'Shadow Darken:', 0.0, 1.0,
               'How much darker the shadow is than the foreground layer colour.', bucket='foreground_fx', logical=True, percent=True, when=("devcurve_foreground_shadow_enabled", True)),
        Slider('devcurve_foreground_shadow_offset', 'Shadow Offset:', 0.0, 0.45,
               'Vertical offset of the foreground shadow below the foreground spline.', bucket='foreground_fx', logical=True, when=("devcurve_foreground_shadow_enabled", True)),
        Slider('devcurve_foreground_specular_alpha', 'Specular Alpha:', 0.0, 1.0,
               'Opacity of the foreground specular highlight.', bucket='foreground_fx', logical=True, percent=True, when=("devcurve_foreground_specular_enabled", True)),
        Slider('devcurve_foreground_specular_width', 'Specular Width:', 0.002, 0.12,
               'Thickness of the specular band around the foreground spline.', bucket='foreground_fx', logical=True, scale=1000, decimals=3, when=("devcurve_foreground_specular_enabled", True)),
        Slider('devcurve_foreground_specular_offset', 'Specular Offset:', -0.2, 0.2,
               'Vertical offset for the specular band relative to the foreground spline.', bucket='foreground_fx', logical=True, signed=True, when=("devcurve_foreground_specular_enabled", True)),
        Slider('devcurve_foreground_specular_crest_bias', 'Specular Crest Bias:', 0.0, 2.0,
               'Bias toward crest zones based on local curvature.', bucket='foreground_fx', logical=True, suffix="x", when=("devcurve_foreground_specular_enabled", True)),
        Toggle('devcurve_ghosting_enabled', ' ', 'Enable Ghosting',
               'Enable a lightweight trail to inspect motion history.', bucket='ghost', logical=True),
        Slider('devcurve_ghost_alpha', 'Ghost Opacity:', 0.0, 1.0,
               'Opacity of the trail overlay.', bucket='ghost', logical=True, percent=True),
        Slider('devcurve_ghost_decay', 'Ghost Decay:', 0.1, 1.0,
               'How quickly the trail fades.', bucket='ghost', logical=True, suffix="x"),
    ) + audio_analysis_entries("devcurve", block_size=256, agc=0.4) + shared_family_entries("devcurve"),
)


# ---- Extruded Spectrum (`extruded_spectrum`) -----------------------------------------------------

# Source controls project through the descriptor onto the existing Spectrum source/ghost owners.
_EXTRUDED_SPECTRUM = ModeSettings(
    "extruded_spectrum",
    buckets=(
        Bucket("appearance", "Appearance",
               "Rainbow participation and hue drift are authored explicitly here. Fill and border colour/alpha "
               "live in this mode's Bar Appearance bucket rather than behind a colouring preset."),
        Bucket("shape", "Shape", "3D bar geometry plus this mode's mirrored/linear silhouette and lane-energy mapping."),
        Bucket("response", "Response", "Tune global reactivity, shape-floor support, falloff and smoothing after the authored lane mapping."),
        Bucket("effects", "3D Effects", "Material finish, floor reflection, directional shadow, overflow and trailing ghosts.", advanced=True),
    ),
    entries=(
        Choice("extruded_spectrum_colouring", "", EXTRUDED_COLOURINGS),
        Custom("rainbow", "appearance"),
        Slider('extruded_spectrum_hue_drift', 'Hue Drift:', 0.0, 1.0,
               'How fast Rainbow hues drift across the bars; zero holds the spectral colours still.', bucket='appearance'),
        Slider('extruded_spectrum_depth', 'Bar Depth:', 0.25, 3.0,
               'How deep each bar is, as a multiple of its width.', bucket='shape'),
        Custom("shape", "shape", keys=tuple(f"extruded_spectrum_{suffix}" for suffix in (
                   "mirrored", "shape_nodes", "notch_positions_mirrored", "notch_positions_linear",
                   "lane_strengths_mirrored", "lane_strengths_linear"))),
        Slider('extruded_spectrum_wave_amplitude', 'Reactivity:', 0.0, 1.0,
               'Overall motion scaling after the authored lane routing.', bucket='response', source=True),
        Slider('extruded_spectrum_profile_floor', 'Shape Floor:', 0.05, 0.3,
               'Minimum body retained by the authored bar profile.', bucket='response', source=True),
        Slider('extruded_spectrum_drop_speed', 'Falloff:', 0.5, 3.0,
               'How quickly the shared bar field falls after an energy drop.', bucket='response', source=True),
        Custom("smoothing", "response", keys=("extruded_spectrum_visual_smoothing_enabled", "extruded_spectrum_visual_smoothing",
                     "extruded_spectrum_solid_bar_hysteresis_enabled")),
        Slider('extruded_spectrum_gloss', 'Gloss:', 0.0, 1.0,
               "Shine on the bars' faces.", bucket='effects'),
        Slider('extruded_spectrum_face_mirror', 'Mirror Faces:', 0.0, 1.0,
               "Gives the bars' faces (not their edges) a polished, mirror surface reflecting the wallpaper, sharper with Gloss; zero leaves them plain.", bucket='effects'),
        Toggle('extruded_spectrum_smooth_edges', 'Smooth Edges:', "Anti-alias the bars' edge lines at an angle",
               'On: edge lines keep an even, smoothed width however the bars are turned or tilted. Off: lines are sized as if seen head-on, which thins and roughens them on faces seen at an angle.', bucket="effects"),
        Slider('extruded_spectrum_reflection', 'Reflection:', 0.0, 1.0,
               'How strongly the bars reflect in the floor beneath them; zero shows no floor.', bucket='effects'),
        Toggle('extruded_spectrum_shadow_enabled', 'Cast Shadow:', 'The bars throw a shadow on the floor behind them',
               "A flat shadow on the far side of the bars, from the foot of each straight away from you, longer the higher the bar stands at that moment. Tilt the view to see more of it.", bucket="effects", availability=("core.settings.visualizer_mode_registry:EXTRUDED_CAST_SHADOW_AVAILABLE", "Cast shadows are not available.")),
        Choice("extruded_spectrum_shadow_reach", "Shadow Reach:", ("Nearby", "Distant"),
               "How long it lies: Nearby makes it as long as the bars are high, Distant nearly twice as long.",
               bucket="effects", compact=False, when=("extruded_spectrum_shadow_enabled", True), availability=("core.settings.visualizer_mode_registry:EXTRUDED_CAST_SHADOW_AVAILABLE", "Cast shadows are not available.")),
        Slider('extruded_spectrum_shadow_strength', 'Shadow Strength:', 0.0, 1.0,
               'How dark the cast shadow is.', bucket='effects', when=("extruded_spectrum_shadow_enabled", True), availability=("core.settings.visualizer_mode_registry:EXTRUDED_CAST_SHADOW_AVAILABLE", "Cast shadows are not available.")),
        Toggle('extruded_spectrum_allow_overflow', 'Allow Overflow:', "Let the 3D leave the visualizer's rectangle",
               "On: the bars keep Spectrum's size and tilted tops, the turn and the reflection may reach past the rectangle. Off: the whole 3D scene is fitted inside it.", bucket="effects"),
        Toggle('extruded_spectrum_ghosting_enabled', 'Enable Ghosting:', 'Draw trailing bar ghosts',
               '', bucket="effects", source=True),
        Toggle('extruded_spectrum_rainbow_ghost', 'Rainbow Ghost:', 'Colour trailing ghosts with rainbow hues',
               'Colour only the existing 3D ghost columns; faces and edges retain their independently authored Rainbow/Bar Colours presentation.', bucket="effects"),
        Slider('extruded_spectrum_ghost_alpha', 'Ghost Opacity:', 0.0, 1.0,
               'Opacity of the bar-history ghosts.', bucket='effects', source=True, percent=True,
               when=('extruded_spectrum_ghosting_enabled', True)),
        Slider('extruded_spectrum_ghost_decay', 'Ghost Decay:', 0.1, 1.0,
               'How quickly ghosts descend after a bar falls.', bucket='effects', source=True, when=('extruded_spectrum_ghosting_enabled', True)),
        Slider("extruded_spectrum_turn", "", -1.0, 1.0),
        Slider("extruded_spectrum_tilt", "", 0.0, 1.0),
    ) + audio_analysis_entries("extruded_spectrum", block_size=128, agc=0.34)
      + shared_family_entries("extruded_spectrum"),
)


# ---- Spectrum (`spectrum`) -----------------------------------------------------------------------

_SPECTRUM = ModeSettings(
    "spectrum",
    auto_switch=False,
    buckets=(
        Bucket("appearance", "Appearance", "Spectrum colours and rim-glow styling still apply when hidden."),
        Bucket("shape", "Shape", "Spectrum layout and authored silhouette still apply when hidden."),
        Bucket("render", "Render", "Render-style controls still apply when hidden.", advanced=True),
        Bucket("audio", "Audio", "Creative motion controls live here. Technical noise-floor and signal tuning live in Technical.", advanced=True),
        Bucket("ghost", "Ghost", "Ghost controls still apply when hidden.", advanced=True),
        Bucket("finish", "Finish", "Optional fill gradient, gloss and peak caps.", advanced=True),
        Bucket("pattern", "Pattern", "An optional second-colour pattern over the bar fill.", advanced=True),
    ),
    entries=(
        Toggle('spectrum_glow_enabled', " ", 'Enable Rim Glow',
               'Add a thin emissive rim around Spectrum bars without adding bloom smear.', bucket='appearance'),
        Colour("spectrum_glow_color", "Glow Colour:", "Choose Spectrum Rim Glow Colour",
               bucket="appearance", when=("spectrum_glow_enabled", True), swatch_row=False),
        Slider('spectrum_glow_intensity', 'Glow Intensity:', 0.0, 1.5,
               'How bright the thin Spectrum rim glow appears. Higher = stronger emissive edge.', bucket='appearance', truncate=True, percent=True, tick=10, when=('spectrum_glow_enabled', True)),
        Choice('spectrum_glow_placement', 'Rim Placement:', SPECTRUM_RIM_PLACEMENTS,
               'Which sides of each bar carry the rim glow; the top edge always does.',
               bucket='appearance', when=('spectrum_glow_enabled', True)),
        Slider('spectrum_glow_sharpness', 'Rim Sharpness:', 0.0, 1.0,
               'Low fades the rim gently into the bar; high gives it a crisp, solid edge.',
               bucket='appearance', percent=True, tick=25, when=('spectrum_glow_enabled', True)),
        Custom("shape", "shape", keys=("spectrum_mirrored", "spectrum_shape_nodes", "spectrum_notch_positions_mirrored",
                     "spectrum_notch_positions_linear", "spectrum_lane_strengths_mirrored", "spectrum_lane_strengths_linear"),
               admit="core.settings.models._visualizer_helpers:admit_spectrum_shape_key"),
        Choice("spectrum_render_mode", "", ("segment", "bars"), logical=True,
               runtime_attr="_spectrum_single_piece", runtime_values=(False, True),
               read="core.settings.visualizer_settings_contract:resolve_spectrum_render_mode",
               input_aliases=("spectrum_single_piece",)),
        Custom("render_mode", "render"),
        Custom("smoothing", "render", keys=("spectrum_visual_smoothing_enabled", "spectrum_visual_smoothing")),
        Slider('spectrum_extra_calm', 'Extra Calm:', 0.0, 1.0, bucket='render', logical=True,
               tooltip='Widen the display reversal band in response to repeated small direction changes. '
                       'Does not change the audio or add a release envelope.',
               percent=True, when=('spectrum_visual_smoothing_enabled', True)),
        Toggle('spectrum_unique_colors', " ", 'Unique Colours Per Bar',
               "When 'Taste the Rainbow' is enabled: each bar gets its own unique colour spread across the rainbow. Off = all bars share one shifting colour.", bucket='render', runtime_attr='_rainbow_per_bar', read='core.settings.visualizer_settings_contract:resolve_spectrum_unique_colors', input_aliases=('spectrum_rainbow_per_bar', 'rainbow_per_bar')),
        Toggle('spectrum_rainbow_fill', " ", 'Rainbow Fill',
               'When rainbow/unique colours are active: bar fill participates in the colour shift. Off = keep the configured fill colour while rainbow ghost and optional rainbow borders remain independent.', bucket='render'),
        Toggle('spectrum_rainbow_border', " ", 'Rainbow Borders',
               'When rainbow/unique colours are active: bar borders also participate in the colour shift. Off = borders keep their configured border colour.', bucket='render'),
        Slider('spectrum_border_radius', 'Border Radius:', 0.0, 12.0,
               'Round bar corners (0 = square, 6 = nicely rounded).', bucket='render', truncate=True, scale=1, decimals=0, suffix=' px', admission_high=20.0),
        Slider('spectrum_bar_gap', 'Bar Gap:', 0.0, 4.0,
               'Space between bars (2 px is the classic look; 0 joins the bars into one continuous field).',
               bucket='render', decimals=1, suffix=' px', tick=5),
        Slider('spectrum_wave_amplitude', 'Reactivity:', 0.0, 1.0,
               'Overall Spectrum motion scaling after lane routing.\nLower = calmer, more reserved movement.\nHigher = punchier motion and stronger lane response.\nThis is creative reactivity, not the Technical sensitivity/noise-floor path.', bucket='audio', truncate=True, source=True, percent=True, tick=25),
        Slider('spectrum_profile_floor', 'Shape Floor:', 0.05, 0.3,
               'Minimum visual shape floor for the authored Spectrum silhouette.\nLower = bars can collapse more deeply into the drawn profile.\nHigher = bars keep more body even when a lane is quiet.\nThis is separate from the Technical noise-floor controls.', bucket='audio', truncate=True, source=True, tick=5),
        Slider('spectrum_drop_speed', 'Drop Speed:', 0.5, 3.0,
               'How fast Spectrum bars fall after a peak.\nLower = stickier sustain and softer release.\nHigher = sharper, snappier drops.\n1.0x is the current neutral baseline.', bucket='audio', truncate=True, source=True, decimals=1, suffix='x', tick=25),
        Toggle('spectrum_ghosting_enabled', " ", 'Enable Ghosting',
               'When enabled, the visualizer draws trailing ghost bars above the current height.', bucket='ghost', logical=True),
        Toggle('spectrum_rainbow_ghost', " ", 'Rainbow Ghost',
               'Colour only the existing falling peak trails with a per-bar rainbow, independently of Rainbow Fill and Rainbow Borders.', bucket='ghost'),
        Slider('spectrum_ghost_alpha', 'Ghost Opacity:', 0.0, 1.0,
               '', bucket='ghost', truncate=True, percent=True, tick=5, when=('spectrum_ghosting_enabled', True)),
        Slider('spectrum_ghost_decay', 'Ghost Decay Speed:', 0.1, 1.0,
               '', bucket='ghost', truncate=True, logical=True, suffix='x', tick=5, when=('spectrum_ghosting_enabled', True)),
        Choice('spectrum_ghost_color_source', 'Ghost Colour:', SPECTRUM_GHOST_COLOUR_SOURCES,
               "Bar Colour: ghosts take the bar border colour. Bar Fill: they continue the bar's own fill "
               '(its gradient, pattern or flag) and fade out. Custom: their own colour (and opacity).\n'
               'Rainbow Ghost, when on, colours them instead.', bucket='ghost',
               when=('spectrum_ghosting_enabled', True), enabled_when=('spectrum_rainbow_ghost', False)),
        Colour('spectrum_ghost_color', 'Custom Ghost Colour:', 'Choose Spectrum Ghost Colour',
               "The ghosts' own colour; its alpha scales Ghost Opacity.", bucket='ghost',
               when=(('spectrum_ghosting_enabled', True), ('spectrum_ghost_color_source', 'Custom')),
               enabled_when=('spectrum_rainbow_ghost', False), swatch_row=False),
        Toggle('spectrum_ghost_gradient', ' ', 'Ghost Gradient',
               'Shade each ghost from its colour at the bar top to a tip colour at the peak.', bucket='ghost',
               when=('spectrum_ghosting_enabled', True)),
        Colour('spectrum_ghost_tip_color', 'Ghost Tip Colour:', 'Choose Spectrum Ghost Tip Colour',
               "The colour ghosts reach at the peak; its alpha sets how far they turn to it.", bucket='ghost',
               when=(('spectrum_ghosting_enabled', True), ('spectrum_ghost_gradient', True)), swatch_row=False),
        Slider('spectrum_gloss', 'Gloss:', 0.0, 1.0,
               'A soft glassy highlight down each bar, shaded toward its sides (0 = flat).', bucket='finish',
               truncate=True, percent=True, tick=10),
        Toggle('spectrum_fill_gradient', ' ', 'Fill Gradient',
               'Shade the fill from the fill colour at the base to a tip colour at the top of the field, '
               'so taller bars reach further into it.', bucket='finish'),
        Colour('spectrum_fill_tip_color', 'Fill Tip Colour:', 'Choose Spectrum Fill Tip Colour',
               'The fill colour at the top of the field.', bucket='finish', when=('spectrum_fill_gradient', True),
               swatch_row=False),
        Toggle('spectrum_peak_caps', ' ', 'Peak Caps',
               "A thin line resting on each bar's recent peak that falls back at the Ghost Decay Speed.",
               bucket='finish'),
        Colour('spectrum_peak_cap_color', 'Cap Colour:', 'Choose Spectrum Peak Cap Colour', '', bucket='finish',
               when=('spectrum_peak_caps', True), swatch_row=False),
        Slider('spectrum_peak_cap_thickness', 'Cap Thickness:', 1.0, 6.0,
               'Cap height in Bars mode (Segments mode lights one whole segment).', bucket='finish',
               scale=1, decimals=0, suffix=' px', integer=True, when=('spectrum_peak_caps', True)),
        Choice('spectrum_pattern', 'Pattern:', SPECTRUM_PATTERNS,
               'A pattern drawn over the bar fill in its own colour, or a flag laid across the whole field and seen '
               'through the bars as they rise. It stays in place while the bars move.',
               bucket='pattern'),
        Choice('spectrum_pattern_anchor', 'Pattern Anchor:', SPECTRUM_PATTERN_ANCHORS,
               'Per Bar: each bar carries its own copy of the pattern. Shared: one sheet laid over the whole field, '
               'running through every bar and seen only inside the bar fills.', bucket='pattern',
               when=('spectrum_pattern', SPECTRUM_GEOMETRIC_PATTERNS)),
        Colour('spectrum_pattern_color', 'Pattern Colour:', 'Choose Spectrum Pattern Colour',
               "The pattern's colour; its alpha and Strength set how strongly it shows.", bucket='pattern',
               when=('spectrum_pattern', SPECTRUM_GEOMETRIC_PATTERNS), swatch_row=False),
        Slider('spectrum_pattern_scale', 'Pattern Scale:', 0.5, 3.0,
               'Size of the pattern (1.00x = the standard size).', bucket='pattern', suffix='x', tick=25,
               when=('spectrum_pattern', SPECTRUM_GEOMETRIC_PATTERNS)),
        Slider('spectrum_pattern_strength', 'Pattern Strength:', 0.0, 1.0, '', bucket='pattern', truncate=True,
               percent=True, tick=10, when=('spectrum_pattern', SPECTRUM_PATTERNS[1:]), bottom_padding=12),
    ) + audio_analysis_entries("spectrum", block_size=128, agc=0.42) + shared_family_entries("spectrum"),
)


# ---- Voxel Sphere (`sphere`) ---------------------------------------------------------------------

# Styling and response belong to Sphere's configure-owned frozen logical bundle. Finish is authoring only.
_SPHERE = ModeSettings(
    "sphere",
    buckets=(
        Bucket("analysis", "Frequency Zones", "Sphere's own bass, mid and treble boundaries for spatial response and source events."),
        Bucket("appearance", "Appearance", "Literal voxel colours, finish and fixed-light presentation. These are Sphere-local presentation controls and do not author audio response."),
        Bucket("particle_flow", "Particle Flow", "Blocks that break off the ball and fly. Sub-options keep their authored values when Particle Flow is off."),
        Bucket("reaction", "Reactivity", "Music-driven geometry response. These controls affect Sphere only; they do not retune shared visualizer analysis.", advanced=True),
        Bucket("rotation", "Rotation", "Base Rotation is the continuous floor; Velocity Reaction adds music-driven speed without changing phase or direction.", advanced=True),
        Bucket("effects", "Effects", "Optional Sphere-only render effects. None may become a shared visualizer setting family; Sphere keeps these controls mode-owned.", advanced=True),
    ),
    entries=(
        Custom("analysis", "analysis", keys=("sphere_analysis_notch_positions",)),
        Choice("sphere_finish", "", SPHERE_FINISH_VALUES, authoring=True, ingress_strict=True,
               normalizer="core.settings.visualizer_settings_contract:normalize_sphere_finish"),
        Custom("finish", "appearance"),
        Colour("sphere_fill_color", 'Fill Colour:', 'Choose Sphere Fill Colour',
               'Literal voxel base RGBA. No finish preset or per-cube pseudo-material multiplier changes this colour.', logical=True, runtime_strict=True, swatch_row=False),
        Custom("fill_colour", "appearance"),
        Colour("sphere_edge_color", 'Edge Colour:', 'Choose Sphere Edge Colour',
               'Independent cube bevel/ink RGBA. Its alpha is authored separately from Fill Colour alpha.', logical=True, runtime_strict=True, swatch_row=False),
        Custom("edge_colour", "appearance"),
        Slider('sphere_edge_weight', 'Edge Weight:', 0.25, 1.75,
               'Controls how much of each existing cube face is treated as the authored Edge Colour. 1.0 is the accepted current edge width; lower values thin it and higher values thicken it without adding geometry or another draw.', bucket='appearance', logical=True, runtime_strict=True, suffix='x', recommended=1.0),
        Slider('sphere_voxel_size_variation', 'Voxel Size Variation:', 0.0, 1.0,
               'Exposes the existing deterministic per-voxel size variation. 0.35 is the accepted current appearance; zero makes every cube uniform and higher values increase the existing variation without changing voxel count or audio response.', bucket='appearance', logical=True, runtime_strict=True, recommended=0.35),
        Toggle('sphere_taste_the_rainbow_enabled', 'Taste the Rainbow:', 'Enable Sphere-local voxel rainbow',
               "Sphere-only presentation effect. It uses the voxel renderer's own colour field and does not opt Sphere into the shared Rainbow settings family.", bucket='appearance', logical=True, runtime_bool=True),
        Toggle('sphere_taste_the_rainbow_surfaces', 'Rainbow Surfaces:', 'Apply rainbow to voxel surfaces',
               'Replaces Fill RGB with one coherent moving partial-spectrum gradient across blocks while preserving the authored Fill alpha.', bucket='appearance', logical=True, runtime_bool=True, enabled_when=('sphere_taste_the_rainbow_enabled', True)),
        Toggle('sphere_taste_the_rainbow_edges', 'Rainbow Edges:', 'Apply rainbow to voxel edges',
               'Replaces Edge RGB with the same coherent moving partial-spectrum gradient while preserving the independently authored Edge alpha.', bucket='appearance', logical=True, runtime_bool=True, enabled_when=('sphere_taste_the_rainbow_enabled', True)),
        Slider('sphere_taste_the_rainbow_speed', 'Rainbow Speed:', 0.0, 1.0,
               'How fast the voxel colour field travels. Zero holds its colours still.', bucket='appearance', logical=True, runtime_strict=True, scale=1000, decimals=3, suffix=' cycles/s', enabled_when=('sphere_taste_the_rainbow_enabled', True)),
        Slider('sphere_taste_the_rainbow_extent', 'Rainbow Extent:', 0.0, 1.0,
               'How much of the colour wheel spans the voxel field; zero gives one uniform hue.', bucket='appearance', logical=True, runtime_strict=True, enabled_when=('sphere_taste_the_rainbow_enabled', True)),
        Choice("sphere_light_direction", "Light Direction:", ("N", "NE", "E", "SE", "S", "SW", "W", "NW"),
               bucket="appearance", logical=True, compact=False, uppercase=True, runtime_strict=True, ingress_strict=True, direction_mapper=True),
        Slider('sphere_perspective_strength', 'Perspective Strength:', 0.0, 1.0,
               'Controls only the existing voxel camera perspective. 1.0 is the accepted current projection; lower values flatten toward orthographic. The range cannot exceed the current golden perspective.', bucket='appearance', logical=True, runtime_strict=True, suffix='x', recommended=1.0),
        Slider('sphere_gloss', 'Gloss:', 0.0, 1.0,
               'Controls per-face highlight width/smoothness. It does not select or brighten a special cube.', bucket='appearance', logical=True, runtime_strict=True, recommended=0.75),
        Slider('sphere_specular', 'Specular:', 0.0, 2.0,
               'Controls per-face reflected sheen strength. Zero is matte; high values increase face shine without a shell-space glow lobe.', bucket='appearance', logical=True, runtime_strict=True, recommended=1.08),
        Slider('sphere_mirror', 'Mirror Cubes:', 0.0, 1.0,
               "Gives the cubes' faces (not their edges) a polished mirror surface reflecting the wallpaper, sharper with Gloss; zero leaves them plain. Needs a 3D Detail tier with reflections.", bucket='appearance', logical=False, runtime_strict=True),
        Slider('sphere_inner_glow', 'Inner Glow:', 0.0, 1.0,
               'A warm light inside the ball that follows the singing: it shines through the gaps, and the places that sing glow as they move. Zero leaves it dark.', bucket='appearance', logical=True, runtime_strict=True),
        Slider('sphere_edge_glints', 'Edge Glints:', 0.0, 1.0,
               'Cymbals and other high sounds flash on the edges of a few scattered blocks without moving them. Zero turns the glints off.', bucket='appearance', logical=True, runtime_strict=True),
        Slider('sphere_body_light', 'Body Light:', 0.0, 1.0,
               'A light around the ball that grows as the music gets louder, over blocks that shade one another where they meet. Zero keeps the plain light.', bucket='appearance', logical=True, runtime_strict=True),
        Toggle('sphere_fade_incoming_blocks', 'Particle Flow:', 'Blocks break off the ball and fly',
               'Hits send single blocks flying: they break off, tumble outward and come home to their places. With Particle Outtake they break off where the hit lands and fly away. The ball itself stays whole.', bucket='particle_flow', logical=True, runtime_bool=True),
        Toggle('sphere_incoming_density_response_enabled', 'Particle Density Response:', 'Scale detached voxel count with live energy',
               'Quiet or slight sounds launch only a few detached voxels, strong ones many, most of them around the place the sound struck. Silence launches none, even when this is off.', bucket='particle_flow', logical=True, runtime_bool=True, enabled_when=('sphere_fade_incoming_blocks', True)),
        Toggle('sphere_incoming_transient_velocity_enabled', 'Particle Velocity:', 'Use transient-responsive detached-voxel travel speed',
               'Uses real cohort travel progress. Speed is captured from Sphere-local acoustic contrast at launch; in-flight cohorts do not globally chase later audio.', bucket='particle_flow', logical=True, runtime_bool=True, enabled_when=('sphere_fade_incoming_blocks', True)),
        Toggle('sphere_particle_outtake_enabled', 'Particle Outtake:', 'Blocks fly outward instead of home',
               'Blocks break off where a hit lands, and round the place that sings, tumble outward and vanish. Blocks already flying finish their way when you change this.', bucket='particle_flow', logical=True, runtime_bool=True, enabled_when=('sphere_fade_incoming_blocks', True)),
        Slider('sphere_particle_amount', 'Particle Amount:', 0.25, 1.75,
               'Scales the number of voxels selected after a qualified cohort has already been admitted. It never changes onset thresholds, event qualification, acoustic impact or particle velocity.', bucket='particle_flow', logical=True, runtime_strict=True, suffix='x', recommended=1.0, enabled_when=('sphere_fade_incoming_blocks', True)),
        Slider('sphere_particle_energy_floor', 'Particle Energy Floor:', 0.0, 1.0,
               "How loud the passage must be, on a fixed loudness scale, for a qualified event to launch particles: 0 near-silence, 1 loud passages. Raise it to keep particles for the louder moments. Real silence never launches particles.", bucket='particle_flow', logical=True, runtime_strict=True, scale=1000, decimals=3, enabled_when=('sphere_fade_incoming_blocks', True)),
        Toggle('sphere_fragment_interpolation_enabled', 'Fragment Interpolation:', 'Smooth fragment travel (visual only)',
               'Keeps audio/onset admission instantaneous but interpolates detached cube displacement over a few rendered frames. It does not smooth the audio signal, reduce packet strength, blur frames, or add motion blur.', bucket='reaction', logical=True, runtime_bool=True),
        Slider('sphere_fragment_energy_floor', 'Fragment Energy Floor:', 0.0, 1.0,
               "How loud the passage must be, on a fixed loudness scale, for a qualified event to fragment the sphere: 0 near-silence, 1 loud passages. Raise it to keep fragmentation for the louder moments. Does not change particles or the tracer.", bucket='reaction', logical=True, runtime_strict=True, scale=1000, decimals=3),
        Slider('sphere_fragment_strength', 'Fragment Strength:', 0.0, 9.0,
               'Single authority for earned local sectional displacement. Existing settings migrate exactly from the former Deformation × Block Reactivity product.', bucket='reaction', logical=True, runtime_strict=True, recommended=3.6),
        Slider('sphere_particle_distance', 'Particle Distance:', 0.0, 4.5,
               'Controls detached intake/outtake travel distance only. It no longer changes local fragment strength.', bucket='reaction', logical=True, runtime_strict=True, recommended=2.25),
        Slider('sphere_size_response', 'Size Response:', 0.0, 2.54,
               'How far the whole body grows as the music gets louder: small in quiet passages, largest at the loudest moments. It follows the loudness and never pulses on the beat.', bucket='reaction', logical=True, runtime_strict=True, recommended=2.25),
        Slider('sphere_vocal_response', 'Vocal Response:', 0.0, 1.35,
               'Controls the dominant vocal/mid-high sectional event voice. The range ends at the existing effective maximum rather than exposing a dead tail.', bucket='reaction', logical=True, runtime_strict=True, recommended=1.35),
        Choice("sphere_spin_direction", "Spin Direction:", ("Default", "Reverse", "Y Clockwise", "Y Counterclockwise"),
               "Choose the shell rotation axis/direction. Default keeps the original compound rotation; the velocity floor remains continuous.",
               bucket="rotation", logical=True, compact=False, runtime_strict=True),
        Slider('sphere_base_rotation_speed', 'Base Rotation:', 0.0, 0.5,
               'Continuous authored rotation floor/idle velocity.', bucket='rotation', logical=True, runtime_strict=True, suffix='x', recommended=0.02),
        Slider('sphere_rotation_speed', 'Velocity Reaction:', 0.0, 2.0,
               'Additional rotation velocity driven by current articulation; phase/direction remain continuous.', bucket='rotation', logical=True, runtime_strict=True, suffix='x', recommended=0.99),
        Toggle('sphere_shadow_enabled', 'Drop Shadow:', 'Enable projected voxel drop shadow',
               'Draws a Sphere-local flat-colour projection of the same rotating/deforming voxel instances. It follows detached particles without shadow maps, mutual lighting, an FBO blur, or another cadence.', bucket='effects', logical=True, runtime_bool=True),
        Slider('sphere_shadow_opacity', 'Shadow Opacity:', 0.0, 2.0,
               'Scales the inherited shadow-colour alpha. 1.00x preserves the previous Sphere shadow intensity curve; lower values soften it and values above 1.00x deliberately strengthen it.', bucket='effects', logical=True, runtime_strict=True, suffix='x', recommended=1.0, enabled_when=('sphere_shadow_enabled', True)),
        Slider('sphere_shadow_softness', 'Shadow Softness:', 0.0, 0.45,
               'Controls one cheap expanded feather layer around the projected voxel silhouette. 0 disables that extra layer; 0.18 is the suggested starting point without an offscreen blur pass.', bucket='effects', logical=True, runtime_strict=True, recommended=0.18, enabled_when=('sphere_shadow_enabled', True)),
        Slider('sphere_shadow_distance', 'Shadow Distance:', 0.0, 2.5,
               'Scales the existing light-opposite Sphere shadow offset. 1.00x preserves the previous distance response, including its small whole-body pulse accent.', bucket='effects', logical=True, runtime_strict=True, suffix='x', recommended=1.0, enabled_when=('sphere_shadow_enabled', True)),
        Slider('sphere_shadow_size', 'Shadow Size:', 0.6, 1.6,
               'Scales the projected silhouette around the Sphere centre. 1.00x follows the actual voxel projection; detached particle positions remain represented rather than collapsing back to a circular proxy.', bucket='effects', logical=True, runtime_strict=True, suffix='x', recommended=1.0, enabled_when=('sphere_shadow_enabled', True)),
        Toggle('sphere_depth_shading_enabled', 'Depth Shading:', 'Darken rear voxels to reinforce sphere depth',
               'Cheap Sphere-only luminance cue derived from the existing transformed voxel depth. It does not cast shadows, sample neighbouring voxels, desaturate colours, or add a render pass.', bucket='effects', logical=True, runtime_bool=True),
        Slider('sphere_depth_shading_strength', 'Depth Strength:', 0.0, 0.5,
               'Maximum rear-hemisphere darkening. 0.20 is the suggested restrained value; the front remains unchanged and authored/Rainbow colour hue and alpha are preserved.', bucket='effects', logical=True, runtime_strict=True, recommended=0.2, enabled_when=('sphere_depth_shading_enabled', True)),
        Toggle('sphere_cel_shading', 'Toon Shading:', 'Enable hard toon bands + inked cube edges',
               'Uses deliberately hard light bands and strong edge ink. It changes presentation only, never voxel motion or audio reactivity.', bucket='effects', logical=True, runtime_bool=True),
        Toggle('sphere_light_tracer_enabled', 'Light Tracer:', 'Enable music-driven light snake',
               'The sole moving bright-block effect. Each accepted audio onset queues one bounded step; travel is speed-capped and settles before fading. Gloss/Specular are per-face finish controls and cannot create a competing bright block.', bucket='effects', logical=True, runtime_bool=True),
        Colour("sphere_tracer_color", "Tracer Colour:", "Choose Sphere Tracer Colour",
               'Styles the existing causal tracer only. The default warm cream exactly matches the accepted hard-coded tracer colour; alpha may soften its blend without changing tracer timing or admission.', logical=True, runtime_strict=True, swatch_row=False),
        Custom("tracer_colour", "effects"),
        Toggle('sphere_allow_overflow', 'Scene Overflow:', 'Allow blocks outside the visualizer bounds',
               'Sphere-only render capability. Other visualizer modes remain on the existing clipped path.', bucket='effects', logical=True, runtime_bool=True),
        Slider("sphere_turn", "", -1.0, 1.0, runtime_strict=True),
        Slider("sphere_tilt", "", 0.0, 1.0, runtime_strict=True),
    ) + audio_analysis_entries("sphere", block_size=256, agc=0.4),
)


# ---- Bubble (`bubble`) ---------------------------------------------------------------------------

def _bubble_choice(value: object) -> str:
    return str(value).strip().lower()


def _bubble_stream_direction(value: object) -> str:
    value = _bubble_choice(value)
    return "top_right" if value == "diagonal" else value


_BUBBLE = ModeSettings(
    "bubble",
    buckets=(
        Bucket("appearance", "Appearance", "Bubble shading, gradient direction, and colour styling still apply when hidden."),
        Bucket("motion", "Motion", "Streaming, drift, swirl, and motion-tail controls still apply when hidden."),
        Bucket("particles", "Particles", "Optional background microbubble streams and small fixed-size glow particles."),
        Bucket("bounce", "Bounce", "Adjust collision rebound probability and speed by bubble class."),
        Bucket("reactivity", "Reactivity", "Audio-driven pulse behavior still applies when hidden.", advanced=True),
        Bucket("population", "Population", "Bubble counts, size limits, and lifecycle controls still apply when hidden.", advanced=True),
        Bucket("layout", "Layout", "Card sizing still applies when hidden.", advanced=True),
        Bucket("ghost", "Ghost", "Bubble ghosting still applies when hidden.", advanced=True),
    ),
    entries=(
        Choice("bubble_specular_direction", "Specular Direction:",
               ("top", "bottom", "left", "right", "top_left", "top_right", "bottom_left", "bottom_right"),
               bucket="appearance",
               labels=("Top", "Bottom", "Left", "Right", "Top Left", "Top Right", "Bottom Left", "Bottom Right"),
               normalizer="core.settings.bubble_gradient_semantics:normalize_bubble_specular_direction", direction_mapper=True),
        Choice("bubble_gradient_direction", "Gradient Direction:",
               ("top", "bottom", "left", "right", "top_left", "top_right", "bottom_left", "bottom_right",
                "center_out", "center_out_reverse", "custom"), bucket="appearance",
               labels=("Top", "Bottom", "Left", "Right", "Top Left", "Top Right", "Bottom Left", "Bottom Right",
                       "Center Out", "Center Out Reverse", "Custom"),
               normalizer="core.settings.bubble_gradient_semantics:normalize_bubble_gradient_direction"),
        Gradient("bubble_gradient_endpoints", "Custom Gradient:", bucket="appearance",
                 tooltip="Drag Dark and Light independently to set direction, blend span and placement. Moving a node selects Custom; named recipes retain their existing appearance. Other recipes keep your custom nodes for later.",
                 when=("bubble_gradient_direction", ("top", "bottom", "left", "right", "top_left", "top_right",
                                                     "bottom_left", "bottom_right", "custom"))),
        Colour("bubble_outline_color", "Outline Colour:", "Choose Bubble Outline Colour", bucket="appearance"),
        Colour("bubble_specular_color", "Specular Colour:", "Choose Bubble Specular Colour", bucket="appearance"),
        Colour("bubble_gradient_light", "Gradient Light:", "Choose Bubble Gradient Light", bucket="appearance"),
        Colour("bubble_gradient_dark", "Gradient Dark:", "Choose Bubble Gradient Dark", bucket="appearance"),
        Colour("bubble_pop_color", "Pop Colour:", "Choose Bubble Pop Colour", bucket="appearance"),
        Choice("bubble_stream_direction", "Stream Direction:",
               ("none", "up", "down", "left", "right", "top_left", "top_right", "bottom_left", "bottom_right", "random"),
               bucket="motion", logical=True,
               labels=("None", "Up", "Down", "Left", "Right", "Top Left", "Top Right", "Bottom Left", "Bottom Right", "Random"),
               normalizer="core.settings.visualizer_mode_settings:_bubble_stream_direction", direction_mapper=True),
        Slider("bubble_stream_constant_speed", "Stream Constant Speed:", 0.0, 2.0, bucket="motion",
               logical=True, percent=True, tick=25, truncate=True),
        Slider("bubble_stream_speed_cap", "Stream Speed Cap:", 0.5, 4.0, bucket="motion",
               logical=True, percent=True, tick=25, truncate=True, admission_low=0.1),
        Slider("bubble_stream_reactivity", "Stream Reactivity:", 0.0, 2.0, bucket="motion",
               logical=True, percent=True, tick=50, truncate=True, runtime_high=1.25),
        Slider("bubble_rotation_amount", "Rotation Amount:", 0.0, 1.0, bucket="motion",
               logical=True, percent=True, truncate=True),
        Slider("bubble_drift_amount", "Drift Amount:", 0.0, 1.0, bucket="motion",
               logical=True, percent=True, truncate=True),
        Toggle("bubble_group_drift", "Group Drift:", "Enable", bucket="motion", logical=True,
               tooltip="Uses one shared drift carrier for non-swirl Bubble drift modes, while still "
                       "keeping per-bubble force variation so the field moves together without becoming robotic."),
        Slider("bubble_drift_speed", "Drift Speed:", 0.0, 1.0, bucket="motion",
               logical=True, percent=True, truncate=True),
        Slider("bubble_drift_frequency", "Drift Frequency:", 0.0, 1.0, bucket="motion",
               logical=True, percent=True, truncate=True),
        Choice("bubble_drift_direction", "",
               ("none", "left", "right", "diagonal", "swish_horizontal", "swish_vertical", "random", "swirl_cw", "swirl_ccw"),
               logical=True,
               labels=("None", "Left", "Right", "Diagonal", "Swish (Horizontal)", "Swish (Vertical)", "Random",
                       "Clockwise", "Counter-Clockwise"),
               normalizer="core.settings.visualizer_mode_settings:_bubble_choice"),
        Custom("swirl", "motion"),
        Slider("bubble_trail_strength", "Tail Length:", 0.0, 1.5, bucket="motion",
               logical=True, percent=True, tick=10, truncate=True,
               tooltip="How long the motion tail stretches behind each bubble (0 = off)."),
        Slider("bubble_tail_opacity", "Tail Opacity:", 0.0, 0.85, bucket="motion",
               percent=True, tick=5, truncate=True,
               tooltip="Maximum opacity of the tail gradient (0 = off). Always somewhat translucent."),
        Slider("bubble_bounce_big_pct", "Big Bounce Chance:", 0, 100, bucket="bounce",
               logical=True, scale=1, integer=True, decimals=0, suffix="%", tick=10, truncate=True),
        Slider("bubble_bounce_small_pct", "Small Bounce Chance:", 0, 100, bucket="bounce",
               logical=True, scale=1, integer=True, decimals=0, suffix="%", tick=10, truncate=True),
        Slider("bubble_bounce_big_speed", "Big Bounce Speed:", 0.0, 2.0, bucket="bounce",
               logical=True, suffix="x", tick=10, truncate=True),
        Slider("bubble_bounce_small_speed", "Small Bounce Speed:", 0.0, 2.0, bucket="bounce",
               logical=True, suffix="x", tick=10, truncate=True),
        Toggle("bubble_bounce_same_only", "Collision Filter:", "Same Bubbles Bounce Only",
               bucket="bounce", logical=True),
        Choice("bubble_collision_pop_mode", "Pop on Collision:", ("off", "one", "all"),
               bucket="bounce", logical=True, labels=("Off", "One Bubble", "All Bubbles"),
               normalizer="core.settings.visualizer_mode_settings:_bubble_choice"),
        Slider("bubble_big_bass_pulse", "Big Bubble Bass Pulse:", 0.0, 2.0, bucket="reactivity",
               logical=True, percent=True, tick=50, truncate=True, runtime_high=1.0),
        Slider("bubble_small_freq_pulse", "Small Bubble Freq Pulse:", 0.0, 2.0, bucket="reactivity",
               logical=True, percent=True, tick=50, truncate=True, runtime_high=1.0),
        Slider("bubble_big_visual_smoothing", "Hero Visual Smoothing:", 0.0, 1.0, bucket="reactivity",
               logical=True, percent=True, tick=10, truncate=True,
               tooltip="Display-only smoothing for big/hero bubble size: hides frame-to-frame wobble while swells on a beat "
                       "still arrive at once. 0% = the raw size. Does not smooth the audio signal or Bubble loud-path authority."),
        Slider("bubble_small_visual_smoothing", "Small Bubble Visual Smoothing:", 0.0, 1.0, bucket="reactivity",
               logical=True, percent=True, tick=10, truncate=True,
               tooltip="Display-only smoothing for small bubble size, the same filter as Hero Visual Smoothing. "
                       "0% = the raw size (no smoothing); raise it if small bubbles judder."),
        Slider("bubble_extra_calm", "Extra Calm:", 0.0, 1.0, bucket="reactivity",
               logical=True, percent=True, tick=10, truncate=True,
               tooltip="Extra display-only calm on top of Visual Smoothing (heroes and small bubbles): the wobble a bubble "
                       "has shown lately is held back more, while swells and falls on a beat still arrive at once. "
                       "0% = off. Works only where Visual Smoothing is above 0%."),
        Slider("bubble_decay", "Decay:", 0.0, 1.0, bucket="reactivity",
               logical=True, percent=True, tick=10, truncate=True,
               tooltip="How slowly a bubble's drawn size falls back after a swell (heroes and small bubbles): swells "
                       "still arrive at once, and the quick shrink-and-grow between beats becomes a gentle sag. "
                       "0% = falls as fast as the music. Display-only. Works only where Visual Smoothing is above 0%."),
        Slider("bubble_big_size_max", "Big Bubble Size:", 0.010, 0.060, bucket="population",
               logical=True, scale=1000, decimals=0, tick=10, truncate=True, display_multiplier=1000,
               tooltip="Base starting radius for big bubbles. Actual size varies ±40% around this value."),
        Slider("bubble_small_size_max", "Small Bubble Size:", 0.004, 0.030, bucket="population",
               logical=True, scale=1000, decimals=0, tick=5, truncate=True, display_multiplier=1000,
               tooltip="Base starting radius for small bubbles. Actual size varies ±45% around this value."),
        Slider("bubble_big_specular_max_size", "Specular Max Size:", 0.5, 5.0, bucket="population",
               logical=True, decimals=1, suffix="x", tick=50, truncate=True,
               tooltip="Maximum specular highlight scale for big bubbles. "
                       "Caps pulse-driven specular growth so highlights stay visually sane at large radii."),
        Slider("bubble_big_size_clamp", "Max Pulse Clamp:", 1.5, 8.0, bucket="population",
               logical=True, decimals=1, suffix="x", tick=50, truncate=True,
               tooltip="Maximum pulse multiplier for big bubbles. Caps how large a bubble can grow "
                       "during bass hits (e.g. 4.0x = bubble can grow up to 4× its base radius)."),
        Slider("bubble_big_contraction_bias", "Contraction Bias:", 0.0, 1.0, bucket="population",
               logical=True, percent=True, tick=10, truncate=True, admission_high=2.0,
               tooltip="How much big bubbles shrink during quiet passages. "
                       "100% = no contraction (default). Lower values make bubbles visibly breathe."),
        Slider("bubble_big_border_width", "Big Bubble Border:", 0.25, 3.0, bucket="population",
               decimals=2, scale=100, suffix="x", tick=25, truncate=True,
               tooltip="Thickness of the big bubbles' shell (outline and ghost). 1.00x = the standard shell."),
        Slider("bubble_small_border_width", "Small Bubble Border:", 0.25, 3.0, bucket="population",
               decimals=2, scale=100, suffix="x", tick=25, truncate=True,
               tooltip="Thickness of the small bubbles' shell (outline and ghost). 1.00x = the standard shell."),
        Slider("bubble_border_scaling", "Border Scaling:", 0.0, 2.0, bucket="population",
               decimals=2, scale=100, suffix="x", tick=25, truncate=True,
               tooltip="How much thicker the shell gets on larger viewports and fullscreen. 1.00x = the standard growth; "
                       "0.00x keeps the shell as on a standard card; higher values thicken it faster."),
        Slider("bubble_big_count", "Big Bubbles:", 0, 30, bucket="population",
               logical=True, scale=1, integer=True, decimals=0, truncate=True),
        Slider("bubble_small_count", "Small Bubbles:", 5, 80, bucket="population",
               logical=True, scale=1, integer=True, decimals=0, truncate=True),
        Slider("bubble_surface_reach", "Surface Reach:", 0.0, 1.0, bucket="population",
               logical=True, percent=True, truncate=True),
        Toggle("bubble_microbubble_stream", "Microbubbles:", "Stream", bucket="particles", logical=True, row_group="ambient_micro",
               tooltip="A separate, randomized stream of tiny decorative circles. Inherits Bubble's resolved stream speed/direction; does not enter its collision or reactivity pool."),
        Toggle("bubble_microbubble_drift", "", "Drift", bucket="particles", logical=True, row_group="ambient_micro",
               tooltip="Apply the authored small-bubble drift style to the decorative microbubble field."),
        Slider("bubble_microbubble_density", "Microbubble Density:", 0.0, 1.0, bucket="particles",
               logical=True, percent=True, truncate=True,
               tooltip="Up to 96 independently seeded microbubbles beneath Bubble and above the background gradient."),
        Slider("bubble_microbubble_size", "Microbubble Size:", 1.0, 9.0, bucket="particles",
               logical=True, decimals=1, scale=10, suffix=" px", truncate=True,
               tooltip="Base diameter in content pixels. Grows gently with overall viewport area, without distortion at extreme aspect ratios."),
        Choice("bubble_microbubble_direction_mode", "Microbubble Direction:",
               choices=("same", "reversed"), labels=("Same", "Reversed"),
               bucket="particles", logical=True,
               tooltip="Whether decorative microbubbles follow the same overall transport direction as Bubble, or intentionally invert it for a stylistic counter-flow."),
        Slider("bubble_microbubble_columnarity", "Microbubble Columns:", 0.0, 1.0, bucket="particles",
               logical=True, percent=True, truncate=True,
               tooltip="0 keeps the current soft clumped chains. Higher values tighten them into more column-like lines while retaining seeded variation."),
        Toggle("bubble_particle_stream", "Particles:", "Stream", bucket="particles", logical=True, row_group="ambient_particles",
               tooltip="Small background specks inherit the existing Bubble stream velocity/direction."),
        Toggle("bubble_particle_drift", "", "Drift", bucket="particles", logical=True, row_group="ambient_particles",
               tooltip="Small background specks inherit the authored Bubble drift direction and strength."),
        Slider("bubble_particle_size", "Particle Size:", 1.0, 7.0, bucket="particles",
               logical=True, decimals=1, scale=10, suffix=" px", truncate=True,
               tooltip="Fixed core diameter, unaffected by music. Grows gently only with overall card size; glow affects its halo, never its core."),
        Slider("bubble_particle_density", "Particle Density:", 0.0, 1.0, bucket="particles",
               logical=True, percent=True, truncate=True,
               tooltip="Up to 96 lightweight specks, independent of the existing Bubble population."),
        Choice("bubble_particle_direction_mode", "Particle Direction:",
               choices=("same", "reversed"), labels=("Same", "Reversed"),
               bucket="particles", logical=True,
               tooltip="Whether decorative particles follow Bubble's overall transport direction or intentionally invert it for a counter-moving ambience layer."),
        Colour("bubble_particle_color", "Particle Colour:", "Choose Particle Colour", bucket="particles"),
        Toggle("bubble_particle_glow", "", "Glow", bucket="particles", logical=True, also_presentation=True, row_group="ambient_particles",
               tooltip="Optional glow on fixed-size particles. Uses the admitted small-bubble breathing response to change light intensity, never particle size."),
        Slider("bubble_particle_glow_intensity", "Glow Intensity:", 0.0, 3.0, bucket="particles",
               logical=True, percent=True, when=("bubble_particle_glow", True),
               tooltip="Brightness of the particle halo. Does not expand the particle body."),
        Slider("bubble_particle_glow_reactivity", "Glow Reactivity:", 0.0, 3.0, bucket="particles",
               logical=True, percent=True, when=("bubble_particle_glow", True),
               tooltip="How strongly the existing small-bubble breathing envelope modulates particle glow, especially across sustained loud passages."),
        Slider("bubble_particle_glow_brightness", "Glow Brightness:", 1.0, 4.0, bucket="particles",
               decimals=2, scale=100, suffix="x", when=("bubble_particle_glow", True),
               tooltip="Optional emitted-light gain above the original glow. 1x preserves the original appearance; higher values brighten the core and halo without changing the breathing envelope, particle size or glow spread."),
        Slider("bubble_particle_glow_spread", "Glow Spread:", 0.6, 2.0, bucket="particles",
               decimals=2, scale=100, suffix="x", when=("bubble_particle_glow", True),
               tooltip="Width of the translucent light aura only. Particle body remains fixed-size; higher values spread light rather than turning the core into a solid orb."),
        Slider("bubble_particle_glow_release_ms", "Glow Release:", 60, 800, bucket="particles",
               logical=True, integer=True, decimals=0, scale=1, suffix=" ms", when=("bubble_particle_glow", True),
               tooltip="How quickly particle light fades after the small-bubble reaction subsides. Default 160 ms; does not alter the original small-bubble breathing or size release."),
        Toggle("bubble_ghosting_enabled", "", "Enable Ghosting", bucket="ghost",
               logical=True, also_presentation=True, row_group="enable",
               tooltip="Show a fading afterimage trail behind moving bubbles."),
        Slider("bubble_ghost_alpha", "Ghost Opacity:", 0.0, 1.0, bucket="ghost",
               percent=True, tick=5, truncate=True, when=("bubble_ghosting_enabled", True)),
        Slider("bubble_ghost_decay", "Ghost Decay:", 0.1, 1.0, bucket="ghost",
               suffix="x", tick=5, bottom_padding=12, when=("bubble_ghosting_enabled", True)),
    ) + audio_analysis_entries("bubble", block_size=256, agc=0.5) + shared_family_entries("bubble"),
)


# ---- Extruded Bubble (`extruded_bubble`) ---------------------------------------------------------
# Its own control set (original Bubble's is only a guideline). Extruded_Bubble_Target_Attempts.md section 9: nested buckets,
# visual controls (direction mappers, the collision triangle, range sliders for every quiet..loud amount) and
# conditionals so only what the current choices use is shown.

_EB_RAYS = ("extruded_bubble_rays_enabled", True)
_EB_BEAM_RAYS = (_EB_RAYS, ("extruded_bubble_lighting_coverage", "BEAM"))
_EB_SURFACE = ("extruded_bubble_light_type", "Sunlit Surface")
_EB_SURFACE_RAYS = (_EB_RAYS, _EB_SURFACE)
_EB_EVEN_FADE = (_EB_SURFACE, ("extruded_bubble_dissolve", False))
_EB_BANDS = ("extruded_bubble_particle_bands", True)
_EB_BEAM_EMISSION = ("extruded_bubble_emission_geometry", "BEAM")   # greyed under SCENE (whole inlet faces)
_EB_AUTO_ROTATE = ("extruded_bubble_auto_rotate", True)
_EB_KELP = ("extruded_bubble_kelp", True)
_EB_LANTERNS = ("extruded_bubble_lanterns", True)
_EB_ICE = ("extruded_bubble_ice", True)
# The Shelf is a sunlit ground: under a Deep Light the habitat keeps its valley, whatever Ground holds. What only the valley
# has is the Studio's to show then too (``extruded_bubble_adapter._extra_conditions``: an either-or, which ``when`` has not).
_EB_SHELF = (_EB_KELP, _EB_SURFACE, ("extruded_bubble_kelp_ground", "Shelf"))

_EXTRUDED_BUBBLE = ModeSettings(
    "extruded_bubble",
    buckets=(
        Bucket("light", "Light", "Where the scene's light comes from, its colour and strength."),
        Bucket("rays", "Light Rays", "Rays of light through the water and how they answer the music."),
        Bucket("bubbles", "Bubbles", "How many bubbles there are, quiet to loud, and how varied their sizes."),
        Bucket("motion", "Motion", "The stream's path and speed, how fast the particles and microbubbles ride it, and the drift around it."),
        Bucket("drift", "Population Drift", "How much of Drift each population follows, quiet to loud: 1 in full, 0 not at all, below 0 the other way. And Sway."),
        Bucket("reaction", "Reaction", "Breathing, pulse and the response to sustained loud passages."),
        Bucket("collision", "Collision", "What happens when bubbles meet: fuse, pop or bounce."),
        Bucket("camera", "Camera", "Turn the view slowly on its own after a while without camera input.", advanced=True),
        Bucket("habitat", "Kelp Habitat", "Rock slopes with rooted kelp on the seabed, and how the current moves it."),
        Bucket("lanterns", "Abyssal Lanterns", "Chains of glowing lanterns that swim among the bubbles and light the glass near them."),
        Bucket("ice", "Ice", "Frost that creeps over the bubbles with the music."),
        Bucket("water", "Water", "The water's colours, haze and veils of light.", advanced=True),
        Bucket("glass", "Glass", "How the bubbles' glass looks: clarity, rim glow, iridescence.", advanced=True),
        Bucket("particles", "Particles", "Specks, dust and their glow, quiet to loud.", advanced=True),
        Bucket("lens", "Lens", "Focus, depth of field and exposure.", advanced=True),
    ),
    entries=(
        Choice("extruded_bubble_light_type", "Light Type:", ("Sunlit Surface", "Deep Light"), bucket="light",
               tooltip='Choose an overhead Sunlit Surface light or a submerged Deep Light source. Surface mode draws the water surface; Deep Light does not.'),
        Toggle("extruded_bubble_light_fixed", "", "Fixed Light Place", bucket="light",
               when=("extruded_bubble_light_type", "Sunlit Surface"), needs=Needs(VULKAN, off=False, optional=True),
               tooltip="Keep the bright opening in the surface over one place in the scene, with every ray coming down from it, so the light looks right from every side as you move round. Off, the sun stands far away in one direction. Light Source → End moves the place. The Kelp Habitat's Shelf always has the far sun."),
        Slider("extruded_bubble_light_width", "Opening Width:", 0.5, 3.0, bucket="light",
               when=(_EB_SURFACE, ("extruded_bubble_light_fixed", True)), decimals=2, suffix="x",
               tooltip="Set how wide the light comes in. Narrow is a near light: thin crisp beams under one bright opening. Wide is a farther one: broad soft beams over the whole scene, and each bubble's glint out at its rim."),
        Choice("extruded_bubble_lighting_coverage", "Lighting Coverage:", ("BEAM", "SCENE"), labels=("Beam", "Scene"), bucket="light",
               tooltip="Beam keeps light shafts within the authored ray beam. Scene lights the water broadly, shaped by Ray Source → End: sunlight reaches Ray End's depth; a Deep Light reaches as far as Ray End, brightest toward it. This does not change where bubbles or particles are emitted."),
        SceneVolumePath("extruded_bubble_light_direction", "Light Source → End:", bucket="light", legacy_kind="light",
                  tooltip='Deep Light: Source is where the lamp stands; rays, highlights and glints all come from it, and Ray End sets where they reach. Sunlit Surface: only the direction from Source to End counts, bent by the water; with Fixed Light Place it also sets where the opening in the surface stands. On the Shelf it sets the side the sun shines from.'),
        Colour("extruded_bubble_light_colour", "Light Colour:", "Light Colour", bucket="light", alpha=False,
               tooltip='Choose the colour of the scene light; it also tints the illuminated water and bubble highlights.'),
        Slider("extruded_bubble_light_strength", "Light Strength:", 0.0, 2.0, bucket="light",
               tooltip='Set direct light intensity on bubbles, shafts, water glow and particles. Ambient water and faint resting particles remain visible at zero.'),
        Slider("extruded_bubble_light_tint", "Light Tint:", 0.0, 1.0, bucket="light",
               tooltip="Set how much of the Light Colour the water's shafts and glow carry: 0 the water's own hue, 1 the light's. Around 0.45 suits a sunlit surface, 0.85 a deep light."),
        Toggle("extruded_bubble_rays_enabled", "", "Light Rays", bucket="rays",
               tooltip='Show or hide the light shafts. Ray intensity, fan shape and musical response are configured in the rest of this bucket.'),
        Range("extruded_bubble_rays", "Ray Strength:", 0.0, 1.0, percent=True, bucket="rays", when=_EB_RAYS,
              tooltip='Set the actual quiet and loud ray strengths. Ray Modulation 0 holds the upper handle; 1 uses the whole musical range. Equal handles give constant brightness; both at 0 turns rays off.'),
        Slider("extruded_bubble_ray_softness", "Ray Softness:", 0.0, 1.0, bucket="rays", when=_EB_RAYS,
               tooltip='Control how softly the edges of the light shafts blend into the surrounding water.'),
        Slider("extruded_bubble_beam_width", "Beam Width:", 0.25, 3.0, bucket="rays", when=_EB_BEAM_RAYS,
               decimals=2, suffix="x", tooltip='Widen or narrow the BEAM light footprint. The default 1x retains the accepted original footprint. This does not move the source or change stream emission.'),
        SceneVolumePath("extruded_bubble_ray_path", "Ray Source → End:", bucket="rays", legacy_kind="light",
                  when=_EB_RAYS, tooltip="BEAM: the physical beam's Source and End in all three axes; End controls how far it extends. SCENE: sunlight enters through the water surface and End's depth is how deep it reaches; a Deep Light lights out to End (its range), brightest toward it. Deep Light shares the physical Light Source."),
        Slider("extruded_bubble_ray_reach", "Ray Fan Spread:", 0.0, 1.0, bucket="rays", when=_EB_SURFACE_RAYS,
               tooltip='Change how far the sunlight fan spreads from the light direction. BEAM Source and End limit its illuminated path; in SCENE it spreads through the lit water.'),
        Slider("extruded_bubble_ray_modulation", "Ray Modulation:", 0.0, 1.0, bucket="rays", when=_EB_RAYS,
               tooltip='0 holds the upper Ray Strength continuously, including pauses. 1 follows music between the strength handles. Intermediate values narrow excursions toward the upper handle. Light Strength, disabled rays and physical occlusion still apply.'),
        Slider("extruded_bubble_ray_shimmer", "Ray Shimmer:", 0.0, 1.0, bucket="rays", when=_EB_RAYS,
               tooltip='Cosmetic shaft shimmer, independent of brightness modulation. 0 removes shimmer without changing the authored Ray Strength.'),
        Range("extruded_bubble_large_bubbles", "Large Bubbles:", 0.0, 40.0, scale=1, integer=True, bucket="bubbles",
               tooltip='Set the quiet-to-loud number of large bubbles: quiet passages head for the left handle, loud ones for the right. Bubbles leave by travelling out, never popping, so the count follows a section over seconds.'),
        Range("extruded_bubble_mid_bubbles", "Small Bubbles:", 0.0, 150.0, scale=1, integer=True, bucket="bubbles",
               tooltip='Set the quiet-to-loud number of small bubbles: quiet passages head for the left handle, loud ones for the right. Bubbles leave by travelling out, never popping, so the count follows a section over seconds.'),
        Range("extruded_bubble_bead_chains", "Bead Chains:", 0.0, 20.0, scale=1, integer=True, bucket="bubbles",
               tooltip='Set the quiet-to-loud amount of free bead chains in the current stream: quiet passages sit near the left handle, loud ones near the right.'),
        Slider("extruded_bubble_large_size", "Large Size:", 0.5, 2.0, bucket="bubbles",
               tooltip='Set the nominal physical radius of large bubbles; 1.0 is the original size, before musical breathing and per-bubble variation.'),
        Slider("extruded_bubble_small_size", "Small Size:", 0.5, 2.0, bucket="bubbles",
               tooltip='Set the nominal physical radius of small bubbles, independently of Large Size and the musical pulse.'),
        Slider("extruded_bubble_bead_size", "Bead/Wake Size:", 0.5, 2.0, bucket="bubbles",
               tooltip='Set the size of procedural beads and parent-attached wake bubbles. Does not change ordinary large or small bubble sizes.'),
        Slider("extruded_bubble_bead_scatter", "Bead Scatter:", 0.0, 1.0, bucket="bubbles",
               tooltip='Loosen bead chains into plumes of microbubbles that widen as they rise. 0 keeps each chain a single file.'),
        Slider("extruded_bubble_stream_lanes", "Stream Lanes:", 0.0, 1.0, bucket="bubbles",
               tooltip='Gather the bead chains into a few lanes running along the stream near its Source to End axis, so they read as dense chains in distinct lanes. 0 leaves each chain where its inlet falls.'),
        Slider("extruded_bubble_lane_count", "Lane Count:", 2, 12, scale=1, integer=True, decimals=0, bucket="bubbles",
               needs=Needs(VULKAN, off=12, optional=True),
               tooltip='Set how many lanes Stream Lanes gathers the bead chains into: fewer lanes make denser columns.'),
        Slider("extruded_bubble_stream_wander", "Stream Wander:", 0.0, 1.0, bucket="bubbles",
               needs=Needs(VULKAN, off=0.0, optional=True),
               tooltip='Set how far moving water carries the microbubble chains off their lines: higher values bunch the beads, swing the chains and mix in a few larger ones. 0 keeps every chain straight.'),
        Slider("extruded_bubble_wake_trails", "Wake Trails:", 0.0, 1.0, bucket="bubbles",
               tooltip='Let bubbles trail translucent sheets of disturbed water with fine light-catching strands and small beads: long, clear-edged and along the way the bubble came. Higher values give more bubbles a trail, fill it with more beads and, up to two thirds, make it stronger. Soft Tails are the short glow without edges.'),
        Slider("extruded_bubble_trail_opacity", "Trail Opacity:", 0.0, 1.0, bucket="bubbles",
               needs=Needs(VULKAN, off=1.0, optional=True),
               tooltip='Set how much of each wake trail shows: its sheet of water and the strands in it. Its beads stay as they are. 1 shows a trail as strong as Wake Trails makes it, 0 leaves only the beads. Soft Tails are not changed.'),
        Slider("extruded_bubble_soft_tails", "Soft Tails:", 0.0, 1.0, bucket="bubbles",
               needs=Needs(VULKAN, off=0.0, optional=True),
               tooltip='Let bubbles trail a short soft glow of stirred water: without edges or beads, brightest at the bubble and straight behind it, where Wake Trails are long clear sheets along the way it came. A bubble can have both. Higher values give more bubbles a tail and, up to two thirds, make it stronger. 0 draws none.'),
        Slider("extruded_bubble_wake_tint", "Wake Tint:", 0.0, 1.0, bucket="bubbles",
               tooltip="Colour the fine strands of the wake trails and the soft tails with the Light Colour instead of their own cyan and violet glass tint. 0 keeps the glass tint."),
        Slider("extruded_bubble_doublets", "Doublets:", 0.0, 1.0, bucket="bubbles",
               tooltip='Set the chance that a bubble rises already fused with a smaller companion, now and then two, as merged doublets and triplets.'),
        Slider("extruded_bubble_size_variety", "Size Variety:", 0.0, 1.0, bucket="bubbles",
               tooltip='Vary individual bubble birth sizes within a population; low values are more uniform, high values produce a wider range.'),
        Toggle("extruded_bubble_leader", "", "One Bubble Leads", bucket="bubbles",
               enabled_when=(_EB_ICE, ("extruded_bubble_emission_geometry", "SCENE")),
               tooltip='Let one large bubble lead through the middle of the picture, the others smaller and clear of its way and of the ice chunks. Off, all of them come as they do in a scene without ice. A bubble under way stays as it is; the change comes with the next ones. Needs Ice Sheet or Ice Chunks above 0.'),
        Slider("extruded_bubble_columns", "Columns:", 0.0, 1.0, bucket="bubbles", enabled_when=_EB_BEAM_EMISSION,
               tooltip='In BEAM, gather a share of bubble births into stream-aligned columns. SCENE uses full-area inlet faces and does not quantize them into columns.'),
        Slider("extruded_bubble_bubble_spread", "Bubble Spread:", 0.0, 4.0, bucket="bubbles",
               enabled_when=_EB_BEAM_EMISSION,
               tooltip='In BEAM, widen or narrow bubble births around the local Stream Source; over a sunlit shelf 1 lets them rise from all of the ledge. SCENE instead uses complete inlet faces; this does not change the population limits.'),
        SceneVolumePath("extruded_bubble_stream_direction", "Stream Source → End:", bucket="motion", legacy_kind="stream",
                  tooltip="Beam: bubbles start round Source and fade out past End; under a Sunlit Surface a rising stream carries on to the water's surface. Scene: only the direction to End counts, and bubbles fade at the far walls. A Source close to a wall, floor or corner limits the inlet to those faces; anywhere else they enter from every upstream face."),
        Choice("extruded_bubble_emission_geometry", "Emission Geometry:", ("BEAM", "SCENE"), labels=("Beam", "Scene"), bucket="motion",
               tooltip="Beam sends bubbles out from round Stream Source. Scene fills the whole tank: they enter through its upstream faces and leave through the far ones, or at the water's surface. Counts, sizes and collisions are the same in both."),
        Range("extruded_bubble_stream_speed", "Stream Speed:", 0.0, 1.0, percent=True, bucket="motion", scalar=True,
               tooltip='Set the quiet-to-loud travel speed along the authored stream: a quiet passage sits near the left handle, a loud one near the right, and phrase changes swing it around that. Silence drifts slowly (Idle).'),
        Range("extruded_bubble_particle_reactivity", "Particle Reactivity:", 0.0, 2.0, bucket="motion", suffix="x",
              tooltip="Set how fast the specks and marine snow ride the stream, as a multiple of its speed: the left handle in quiet passages, the right in loud ones; 1x on both keeps them with the stream."),
        Range("extruded_bubble_microbubble_reactivity", "Microbubble Reactivity:", 0.0, 2.0, bucket="motion",
              suffix="x",
              tooltip="Set how fast the bead chains, their plumes and the wake fizz ride the stream, as a multiple of its speed: the left handle in quiet passages, the right in loud ones; 1x on both keeps them with the stream."),
        Range("extruded_bubble_drift", "Drift:", 0.0, 1.0, percent=True, bucket="motion",
               tooltip="How far everything wanders sideways and in depth around the stream: quiet passages sit near the "
                      "left handle, loud ones near the right. Population Drift sets each population's own share of it; "
                      "a share of 0 (free microbubbles, unless a preset raises them) does not drift."),
        Choice("extruded_bubble_drift_direction", "Drift Direction:",
               ("Wander", "Left", "Right", "Diagonal", "Swish (Across)", "Swish (Depth)", "Random",
                "Clockwise", "Counter-Clockwise"), bucket="motion",
               labels=("Wander", "Left", "Right", "Diagonal", "Swish (Across)", "Swish (Near And Far)", "Random",
                       "Clockwise", "Counter-Clockwise"),
               tooltip='Choose how Drift moves bubbles around the stream. Wander meanders each bubble; Left, Right and Diagonal steer the field across the stream; Swish sways it together, Across it (up and down where the stream runs sideways, side to side where it rises) or Near And Far, toward you and away; Random gives each bubble its own heading; Clockwise and Counter-Clockwise spiral bubbles outward around the stream (seen from its end).'),
        Range("extruded_bubble_drift_large", "Large Bubble Drift:", -1.0, 2.0, bucket="drift", suffix="x",
              tooltip="Large bubbles' share of Drift: 1 follows it fully, 2 doubles it, 0 stays with the stream, below "
                      "0 goes the other way. Quiet passages use the left handle, loud ones the right."),
        Range("extruded_bubble_drift_small", "Small Bubble Drift:", -1.0, 2.0, bucket="drift", suffix="x",
              tooltip="Small bubbles' share of Drift: 1 follows it fully, 2 doubles it, 0 stays with the stream, below "
                      "0 goes the other way. Quiet passages use the left handle, loud ones the right."),
        Range("extruded_bubble_drift_fused", "Fused Bubble Drift:", -1.0, 2.0, bucket="drift", suffix="x",
              tooltip="Fused bubbles' share of Drift, moving each joined group as one: 1 follows it fully, 2 doubles "
                      "it, 0 stays with the stream, below 0 goes the other way. Quiet passages use the left handle, "
                      "loud ones the right."),
        Range("extruded_bubble_drift_ice", "Ice Chunk Drift:", -1.0, 2.0, bucket="drift", suffix="x", when=_EB_ICE,
              tooltip="The ice chunks' share of Drift, with the dust behind them and the finest bubbles of Ice Dust: 1 "
                      "follows it fully, 2 doubles it, 0 stays with the stream, below 0 goes the other way. Large "
                      "chunks are carried a little less. Quiet passages use the left handle, loud ones the right."),
        Range("extruded_bubble_drift_chains", "Free Microbubble Drift:", -1.0, 2.0, bucket="drift", suffix="x",
              tooltip="Free microbubbles' share of Drift (the rising chains and their plumes): 1 follows it fully, 2 "
                      "doubles it, 0 stays with the stream, below 0 goes the other way. Wakes follow their own bubble "
                      "instead. Quiet passages use the left handle, loud ones the right."),
        Range("extruded_bubble_drift_snow", "Marine Snow Drift:", -1.0, 2.0, bucket="drift", suffix="x",
              tooltip="Marine snow's share of Drift: 1 follows it fully, 2 doubles it, 0 stays with the stream, below 0"
                      " goes the other way. Quiet passages use the left handle, loud ones the right."),
        Range("extruded_bubble_drift_specks", "Particle Drift:", -1.0, 2.0, bucket="drift", suffix="x",
              tooltip="The small particles' share of Drift: 1 follows it fully, 2 doubles it, 0 stays with the stream, "
                      "below 0 goes the other way. Wakes follow their own bubble instead. Quiet passages use the left "
                      "handle, loud ones the right."),
        Slider("extruded_bubble_sway", "Sway:", 0.0, 1.0, bucket="drift",
               tooltip='Increase the gentle side-to-side oscillation of rising bubbles without altering their forward stream direction.'),
        Range("extruded_bubble_breathing", "Breathing:", 0.0, 1.0, percent=True, bucket="reaction",
              tooltip="Set quiet contraction and loud expansion of large bubbles independently: the left handle is how far they shrink at rest and in silence (deepest from half way), the right handle how far a loud swell grows them."),
        Range("extruded_bubble_small_pulse", "Small Bubble Pulse:", 0.0, 1.0, percent=True, bucket="reaction",
              tooltip='Set quiet contraction and loud expansion of small bubbles independently: the left handle is how far they shrink at rest and in silence (deepest from half way, still a readable shell), the right handle how far a loud swell grows them.'),
        Slider("extruded_bubble_sustained", "Sustained Response:", 0.0, 1.0, bucket="reaction",
               tooltip='Choose how much extended musical energy supports the large-bubble body and influences other ongoing reactions.'),
        Slider("extruded_bubble_smoothing", "Smoothing:", 0.0, 1.0, bucket="reaction",
               tooltip='Display-only smoothing of each bubble’s drawn size: hides frame-to-frame wobble while swells and falls on a beat still arrive at once. 0% = the raw size. Does not change music analysis, physical contacts or emission targets.'),
        Slider("extruded_bubble_extra_calm", "Extra Calm:", 0.0, 1.0, bucket="reaction",
               tooltip='Extra display-only calm for small bubbles on top of Smoothing: the wobble a bubble has shown lately is held back more, while swells and falls on a beat still arrive at once (at most a frame later at 100%). Big bubbles are already calm and keep Smoothing alone. 0% = off. Works only where Smoothing is above 0%.'),
        Slider("extruded_bubble_decay", "Decay:", 0.0, 1.0, bucket="reaction",
               tooltip='How slowly a bubble’s drawn size falls back after a swell: swells still arrive at once, and the '
                       'quick shrink-and-grow between beats becomes a gentle sag. 0% = falls as fast as the music. '
                       'Display-only. Works only where Smoothing is above 0%.'),
        Slider("extruded_bubble_soft_fall", "Soft Fall:", 0.0, 1.0, bucket="reaction",
               tooltip='How gently a large bubble begins to shrink after a swell. At 0 it keeps its size until the music '
                       'has clearly fallen and is then let go at once, which can look like a judder on a very large one; '
                       'higher, it eases into the fall. Swells still arrive at once. Decay says how slowly it falls. '
                       'Display-only. Works only where Smoothing is above 0%.'),
        Slider("extruded_bubble_swell_push", "Swell Push:", 0.0, 2.0, bucket="reaction", suffix="x",
               tooltip='How far its breath carries a large bubble on, the way it already goes, over about as long as it takes to '
                       'shrink. At 0 it breathes to all sides alike, so its front edge comes back whenever it shrinks and it '
                       'seems to stand; at 1x that edge hardly comes back; above that each breath is a stroke forward.'),
        Slider("extruded_bubble_swell_pace", "Swell Pace:", 0.0, 2.0, bucket="reaction", suffix="x",
               tooltip='How much faster a large bubble goes while the music holds it large, stream and drift alike. 0 moves it as fast as the small ones, which looks slow for its size; 1x quickens it as much as it has grown. For sustained passages; Swell Push is for the beats.'),
        Slider("extruded_bubble_idle", "Idle Energy:", 0.0, 1.0, bucket="reaction",
               tooltip='Set gentle baseline movement while music is quiet or stopped; it is not an audio sensitivity or gain control. Excludes surface-water animation.'),
        Triangle("extruded_bubble_collision", "Collision:", ("Fuse", "Pop", "Bounce"), bucket="collision",
                 tooltip='Choose the relative blend of Fuse, Pop and Bounce when bubbles collide. Move the point nearer the desired outcome.'),
        Choice("extruded_bubble_collision_scope", "Applies To:", ("All", "Big", "Small", "Off"), bucket="collision",
               tooltip='Choose which ordinary bubbles can participate in collision behavior: All, Big, Small, or Off.'),
        SceneCameraPosition("extruded_bubble_camera_position", "Camera Position:", bucket="camera",
               tooltip='Move the camera through the tank without changing the field of view. It stays clear of the walls and, under a Sunlit Surface, below the water. W/S and A/D fly along the view, Shift with them looks round, Q/E turn and R resets.'),
        Slider("extruded_bubble_camera_fov", "Camera Field of View:", *EB_CAMERA_SPEC.fov_range,
               scale=1, integer=True, suffix="°", decimals=0, bucket="camera",
               tooltip='Change the vertical viewing angle independently of camera travel and zoom/dolly. Narrower angles usually reduce peripheral perspective stretch.'),
        Toggle("extruded_bubble_auto_rotate", "", "Auto Rotate", bucket="camera",
               tooltip='Allow the camera to rotate by itself after the configured period without manual camera input.'),
        Slider("extruded_bubble_auto_rotate_after", "Auto Rotate After:", 1.0, 120.0, scale=1, integer=True,
               suffix=" s", decimals=0, bucket="camera", when=_EB_AUTO_ROTATE,
               tooltip='Wait this many seconds after the last camera interaction before Auto Rotate begins.'),
        Slider("extruded_bubble_auto_rotate_speed", "Auto Rotate Speed:", 1.0, 30.0, scale=1, integer=True,
               suffix="\u00b0/s", decimals=0, bucket="camera", when=_EB_AUTO_ROTATE,
               tooltip='Set the slow automatic camera orbit rate in degrees per second.'),
        Colour("extruded_bubble_water_colour", "Water Colour:", "Water Colour", bucket="water", alpha=False,
               tooltip='Choose the primary colour tint of the water and the nearer visible water volume.'),
        Colour("extruded_bubble_depth_colour", "Depth Colour:", "Depth Colour", bucket="water", alpha=False,
               tooltip='Choose the colour of deeper water and the distant fading background.'),
        Slider("extruded_bubble_haze", "Haze:", 0.0, 1.0, bucket="water",
               tooltip='Control how strongly the water obscures objects with depth; higher values create a murkier scene.'),
        Slider("extruded_bubble_floor", "Floor:", 0.0, 1.0, bucket="water",
               tooltip='Show a floor far below, lit by a moving caustic net of focused light over darker rocky patches and fading into the haze with distance.'),
        Slider("extruded_bubble_dust", "Dust:", 0.0, 1.0, bucket="water",
               tooltip='Add glowing clouds of fine dust in the water, stretched along the stream and brightest toward the light.'),
        Slider("extruded_bubble_ember_grain", "Ember Grain:", 0.0, 1.0, bucket="water",
               tooltip='Break the dust clouds into burning grit and torn filaments with dark water between them, deep red where they smoulder and orange at their hottest. 0 keeps smooth glowing clouds.'),
        Slider("extruded_bubble_ember_band", "Ember Band:", 0.0, 1.0, bucket="water",
               tooltip="Keep the glowing dust in a frayed band along the stream's Source to End axis and leave the water beside it dark. 0 lets the dust clouds fall anywhere."),
        Slider("extruded_bubble_veils", "Light Veils:", 0.0, 1.0, bucket="water",
               tooltip='Control the subtle layered veils of light visible through the water, independently of individual light-ray shafts.'),
        Slider("extruded_bubble_surface_brightness", "Surface Brightness:", 0.0, 2.0, bucket="water",
               when=_EB_SURFACE,
               tooltip='Set how bright the visible overhead water surface appears. Available only with Sunlit Surface lighting.'),
        Choice("extruded_bubble_surface_style", "Water Surface:", ("Ripples", "Wavelets"), bucket="water", when=_EB_SURFACE,
               needs=Needs(VULKAN, off="Ripples", optional=True),
               tooltip="Choose how the surface overhead is drawn: soft ripples with loose glints, or crisp wavelets that catch the light round its opening."),
        Slider("extruded_bubble_murk", "Murk:", 0.0, 1.0, bucket="water", when=_EB_RAYS, needs=Needs(VULKAN, off=0.0, optional=True),
               tooltip="Set how unevenly clear the water is: cloudier and clearer parts drift through the light rays, near and far. 0 keeps the water even."),
        Slider("extruded_bubble_clarity", "Clarity:", 0.0, 1.0, bucket="glass",
               tooltip='Control the intended clearness and visibility of the bubble glass and the scene seen through it.'),
        Slider("extruded_bubble_atmosphere", "Atmosphere:", 0.0, 1.0, bucket="glass", needs=Needs(VULKAN, off=0.0, optional=True),
               tooltip='Set how much the bubbles belong to the water where they are: dimmer away from the light and deeper down, and veiled by the haze with distance. 0 lights every bubble alike, but frosted bubbles always keep at least 0.4 of it.'),
        Slider("extruded_bubble_rim_glow", "Rim Glow:", 0.0, 2.0, bucket="glass",
               tooltip='Set the strength of luminous light around bubble rims.'),
        Slider("extruded_bubble_iridescence", "Iridescence:", 0.0, 1.0, bucket="glass",
               tooltip='Control the strength of subtle rainbow-film colours on the bubble glass.'),
        Slider("extruded_bubble_softness", "Softness:", 0.0, 1.0, bucket="glass",
               tooltip='Control the apparent softness or diffusion of bubble-glass highlights and surface detail.'),
        Slider("extruded_bubble_sparkle", "Sparkle:", 0.0, 2.0, bucket="glass",
               tooltip="Adjust the bright specular glints on the bubbles' glass (and the sparkle of glittering specks); 0 removes them, 1 is the original look."),
        Slider("extruded_bubble_lit_glass", "Lit Glass:", 0.0, 1.0, bucket="glass",
               tooltip="Light the bubbles' glass in the Light Colour: burning rims brightest on the side facing the light, an inset hot spot, a warm crescent inside and a faint inner glow, on bubbles and beads alike. 0 keeps the traced glass alone."),
        Toggle("extruded_bubble_dissolve", "", "Dissolve At The Surface", bucket="glass", when=_EB_SURFACE,
               tooltip='Let a bubble that reaches the surface open at its top and dissolve down to its bottom, with a wet edge running over it. The thickest ice of a frosted one goes last. Off, it fades.'),
        Toggle("extruded_bubble_fade_down", "", "Fade From The Top", bucket="glass", when=_EB_EVEN_FADE,
               tooltip='Let a bubble at the surface fade softly from its top down to its bottom. Off, all of it fades alike.'),
        Slider("extruded_bubble_surface_below", "Leaves Below Surface:", 0.0, 0.5, percent=True, bucket="glass", when=_EB_SURFACE,
               tooltip="How far under the surface a bubble starts to go, by its top, as a share of the water's depth. Seen from below, a bubble looks as if it were at the surface long before it is: raise this when bubbles stand out there for too long. 0% waits until its middle is at the surface."),
        Slider("extruded_bubble_surface_seconds", "Surface Fade:", 0.2, 3.0, bucket="glass", suffix=" s", when=_EB_SURFACE,
               tooltip='How long a bubble takes to go at the surface, whether it fades or dissolves.'),
        Range("extruded_bubble_particles", "Particles:", 0.0, 1.0, percent=True, bucket="particles",
               tooltip='Set quiet-to-loud particle density: quiet passages sit near the left handle, loud ones near the right. Individual speck radiance stays constant while size and glow release separately.'),
        Slider("extruded_bubble_particle_spread", "Particle Spread:", 0.0, 4.0, bucket="particles",
               enabled_when=_EB_BEAM_EMISSION,
               tooltip='In BEAM, widen or narrow decorative specks, free beads and snow around the stream. SCENE distributes them across actual inlet faces instead. Attached wakes always keep their parent bubble source.'),
        Slider("extruded_bubble_particle_size", "Particle Size:", 0.5, 2.0, bucket="particles",
               tooltip='Set the apparent size of floating decorative specks. It does not resize ordinary bubbles.'),
        Colour("extruded_bubble_particle_colour", "Particle Colour:", "Particle Colour", bucket="particles",
               alpha=False,
               tooltip='Choose the base colour used by decorative specks, distinct from the primary scene light colour.'),
        Slider("extruded_bubble_particle_warmth", "Warm Share:", 0.0, 1.0, bucket="particles",
               tooltip='Choose what fraction of the particle/speck lighting appears warm rather than cool.'),
        Slider("extruded_bubble_particle_glow", "Particle Glow:", 0.0, 1.0, bucket="particles",
               tooltip='Set baseline luminous glow around decorative specks. The separate Glow Reactivity slider can add musical lifts.'),
        Slider("extruded_bubble_particle_glow_reactivity", "Glow Reactivity:", 0.0, 1.0, bucket="particles",
               tooltip='Add an optional gentle musical lift to the baseline particle glow; zero keeps constant authored glow.'),
        Toggle("extruded_bubble_particle_bands", "", "Particle Bands", bucket="particles",
               tooltip='Enable or disable spatial banding/clustering of floating specks; does not control audio frequency bands.'),
        Slider("extruded_bubble_band_contrast", "Band Contrast:", 0.0, 1.0, bucket="particles", when=_EB_BANDS,
               tooltip='Control how distinctly the particle bands stand out from the surrounding speck field. Shown when Particle Bands is enabled.'),
        Slider("extruded_bubble_band_gather", "Band Gathering:", 0.0, 1.0, bucket="particles", when=_EB_BANDS,
               tooltip='Gather the background dust into the bands, and with SCENE emission the specks themselves too, leaving dark water between them. 0 keeps the whole field and lets the bands vary its glow.'),
        Slider("extruded_bubble_focus", "Focus:", 0.0, 1.0, bucket="lens",
               tooltip='Choose the focus distance: bubbles nearer than it soften. The lower half softens only very close bubbles; the upper half reaches the bubbles in view.'),
        Slider("extruded_bubble_aperture", "Aperture:", 0.0, 1.0, bucket="lens",
               tooltip='Set how strongly bubbles nearer than the Focus distance soften; 0 keeps everything sharp.'),
        Slider("extruded_bubble_exposure", "Exposure:", 0.5, 1.5, bucket="lens",
               tooltip='Scale the overall scene exposure/brightness; it does not alter musical input gain, sensitivity or ray-response timing.'),
        Toggle("extruded_bubble_kelp", "", "Kelp Habitat", bucket="habitat", needs=Needs(VULKAN, off=False),
               tooltip='Stand the bubbles over rock with rooted kelp. Ground chooses a forest on the slopes of an open valley, or one stand beside a pale sunlit ledge.'),
        Choice("extruded_bubble_kelp_ground", "Ground:", ("Valley", "Shelf"), bucket="habitat", when=(_EB_KELP, _EB_SURFACE),
               tooltip='Choose what the kelp stands on. Valley: dark rock slopes climb at both sides of open water. Shelf: a pale ledge in low sun, with one stand of long blades whose shadows lie across it.'),
        Slider("extruded_bubble_kelp_density", "Kelp Density:", 0.0, 1.0, bucket="habitat", when=_EB_KELP,
               tooltip='Set how much kelp grows: in the valley the stands and low tufts, on the Shelf the blades of its one stand. 0 leaves bare rock.'),
        Slider("extruded_bubble_kelp_height", "Kelp Height:", 0.4, 1.4, bucket="habitat", when=_EB_KELP,
               tooltip='Set how far the kelp reaches for the surface. Kelp that reaches it trails along under it.'),
        Slider("extruded_bubble_kelp_leaf_size", "Leaf Size:", 0.5, 1.6, bucket="habitat", when=_EB_KELP,
               tooltip='Set the size of the leaves, on the kelp and the low tufts alike.'),
        Colour("extruded_bubble_kelp_colour", "Kelp Colour:", "Kelp Colour", bucket="habitat", alpha=False,
               when=_EB_KELP, tooltip='Choose the colour of the kelp where the light comes through it.'),
        Slider("extruded_bubble_kelp_glow", "Leaf Glow:", 0.0, 2.0, bucket="habitat", when=_EB_KELP,
               tooltip='Set how strongly light shines through a leaf that stands between you and the light.'),
        Slider("extruded_bubble_kelp_current", "Current:", 0.0, 1.0, bucket="habitat", when=_EB_KELP,
               tooltip='Set how far the water leans and sways the kelp. 0 keeps it still between the music\'s own moves.'),
        Slider("extruded_bubble_kelp_bend", "Phrase Bend:", 0.0, 1.0, bucket="habitat", when=_EB_KELP,
               tooltip='Set how far a held loud passage leans the kelp over; it rises again as the passage ends.'),
        Slider("extruded_bubble_kelp_flutter", "Hit Flutter:", 0.0, 1.0, bucket="habitat", when=_EB_KELP,
               tooltip='Set how much a hit in the music shakes the leaves.'),
        Choice("extruded_bubble_kelp_near", "Near Kelp:", ("Withers", "Blurs"), bucket="habitat", when=_EB_KELP,
               tooltip="Choose what kelp does as it comes between you and the scene. Withers: it sinks away into the rock and grows back behind you. Blurs: it keeps its place, and the lens softens it until you see through it. Focus sets where the blur begins, Aperture how far it spreads."),
        Slider("extruded_bubble_kelp_slopes", "Rock Slopes:", 0.2, 1.6, bucket="habitat", when=_EB_KELP,
               tooltip='Set how steeply the rock climbs at both sides of the valley.'),
        Slider("extruded_bubble_kelp_boulders", "Boulders:", 0.0, 1.5, bucket="habitat", when=_EB_KELP,
               tooltip='Set how broken the rock is: in the valley from smooth slopes to ledges and packed boulders, on the Shelf how high the boulders stand before its broken edge.'),
        Slider("extruded_bubble_kelp_layout", "Layout:", 1, 24, scale=1, integer=True, decimals=0, bucket="habitat", when=_EB_KELP,
               tooltip='Choose another arrangement of rocks and kelp.'),
        Slider("extruded_bubble_shelf_sun_height", "Sun Height:", 15.0, 60.0, scale=1, decimals=0, suffix="°", bucket="habitat", when=_EB_SHELF,
               tooltip='Set how high the sun stands over the ledge. A low sun draws long shadows, a high one short ones. Light Source → End sets the side it shines from.'),
        Slider("extruded_bubble_shelf_shadow", "Leaf Shadows:", 0.0, 1.0, bucket="habitat", when=_EB_SHELF,
               tooltip='Set how dark the shadows of the kelp lie on the ledge and on the blades behind. 0 removes them.'),
        Slider("extruded_bubble_shelf_shadow_softness", "Shadow Softness:", 0.0, 1.0, bucket="habitat", when=_EB_SHELF,
               tooltip='Set how fast a shadow loses its edge the farther its blade is from the rock. 0 keeps every shadow crisp.'),
        Colour("extruded_bubble_shelf_stone", "Stone Colour:", "Stone Colour", bucket="habitat", alpha=False, when=_EB_SHELF,
               tooltip='Choose the colour of the ledge in sunlight.'),
        Slider("extruded_bubble_shelf_caustics", "Caustics:", 0.0, 1.0, bucket="habitat", when=_EB_SHELF,
               tooltip='Set how strongly the moving surface gathers the sun into bright lines on the ledge. 0 lights it evenly.'),
        Slider("extruded_bubble_shelf_caustic_size", "Caustic Size:", 0.4, 2.0, bucket="habitat", suffix="x", when=_EB_SHELF,
               tooltip='Set how wide the net of bright lines on the ledge is meshed.'),
        Toggle("extruded_bubble_lanterns", "", "Abyssal Lanterns", bucket="lanterns", needs=Needs(VULKAN, off=False),
               tooltip='Send chains of glowing lanterns swimming among the bubbles. The voice opens the lanterns and swings the chains, drum hits run down them, and glass near a lantern mirrors its light.'),
        Slider("extruded_bubble_lanterns_colonies", "Colonies:", 1, 6, scale=1, integer=True, decimals=0, bucket="lanterns", when=_EB_LANTERNS,
               tooltip='Set how many chains swim at once. Every hit runs down the first, kicks run down the second and snares down the third; three more start over in the same order.'),
        Slider("extruded_bubble_lanterns_size", "Lantern Size:", 0.5, 2.0, bucket="lanterns", suffix="x", when=_EB_LANTERNS,
               tooltip='Set the size of the lanterns, the threads and lights between them and the motes beside them. The voice makes them larger still.'),
        Slider("extruded_bubble_lanterns_speed", "Drift Speed:", 0.0, 3.0, bucket="lanterns", suffix="x", when=_EB_LANTERNS,
               tooltip='Set how fast the chains swim. A full phrase in the music carries them a little faster. 0 holds them where they are.'),
        Range("extruded_bubble_lanterns_glow", "Glow:", 0.0, 2.5, bucket="lanterns", suffix="x", when=_EB_LANTERNS,
              tooltip='Set how brightly the chains glow: the lower handle while the voice is quiet, the upper one while it stands out loud from the music.'),
        Slider("extruded_bubble_lanterns_pulse", "Pulse On Hits:", 0.0, 2.0, bucket="lanterns", suffix="x", when=_EB_LANTERNS,
               tooltip='Set how strongly a drum hit flares as it runs down a chain, from its head to its tail. 0 leaves only the held glow.'),
        Slider("extruded_bubble_lanterns_reach", "Reach:", 0.5, 8.0, bucket="lanterns", decimals=1, when=_EB_LANTERNS,
               tooltip='Set how far from a lantern its light still shows on glass, rock and kelp. At twice this distance none is left on glass.'),
        Slider("extruded_bubble_lanterns_on_glass", "Light On Glass:", 0.0, 2.0, bucket="lanterns", suffix="x", when=_EB_LANTERNS,
               tooltip='Set how strongly bubbles mirror the lanterns near them. 0 leaves the glass as it is without them.'),
        Slider("extruded_bubble_lanterns_in_water", "Glow In Water:", 0.0, 2.0, bucket="lanterns", suffix="x", when=_EB_LANTERNS,
               tooltip='Set how strongly the water close round each lantern glows. 0 leaves only the lantern itself.'),
        Colour("extruded_bubble_lanterns_voice_colour", "Voice Colour:", "Voice Lanterns", bucket="lanterns", alpha=False, when=_EB_LANTERNS,
               tooltip='Choose the colour of the chains that every hit runs down.'),
        Colour("extruded_bubble_lanterns_bass_colour", "Bass Colour:", "Bass Lanterns", bucket="lanterns", alpha=False, when=_EB_LANTERNS,
               tooltip='Choose the colour of the chains that kicks run down.'),
        Colour("extruded_bubble_lanterns_highs_colour", "Highs Colour:", "Highs Lanterns", bucket="lanterns", alpha=False, when=_EB_LANTERNS,
               tooltip='Choose the colour of the chains that snares run down.'),
        Toggle("extruded_bubble_lanterns_hold_colours", "", "Hold Colours", bucket="lanterns", when=_EB_LANTERNS,
               tooltip='Keep each chain in its own colour. Off, the three colours slowly wander from chain to chain.'),
        Toggle("extruded_bubble_ice", "", "Ice", bucket="ice", needs=Needs(VULKAN, off=False),
               tooltip='Let the water freeze: rime grows over the bubbles while the music is loud and draws back in quiet, broken ice lies on the surface and worn lumps of it drift by.'),
        Range("extruded_bubble_frost", "Frost:", 0.0, 1.0, bucket="ice", when=_EB_ICE,
              tooltip='Set how much of the bubbles is frozen: the lower handle in quiet passages, the upper one in loud ones. It grows on the side turned away from the light, so moving the light moves it; the side that faces the light stays clear. No two bubbles freeze alike. Both at 0 leave the glass bare.'),
        Slider("extruded_bubble_freeze_speed", "Freeze Speed:", 0.2, 4.0, bucket="ice", suffix="x", when=_EB_ICE,
               tooltip='Set how fast the frost creeps over the glass and draws back. Every drum hit gives it a small push.'),
        Slider("extruded_bubble_frost_grows", "Grows On The Way:", 0.0, 1.0, bucket="ice", when=_EB_ICE,
               tooltip='Set how clear a bubble sets out: at 1 it starts as bare glass and freezes as it travels, at 0 it arrives as frozen as the rest. Frost still decides how much of it is frozen in the end, with the music, and Freeze Speed how soon that is.'),
        Slider("extruded_bubble_rime_sparkle", "Rime Sparkle:", 0.0, 2.0, bucket="ice", suffix="x", when=_EB_ICE,
               tooltip='Set how brightly single grains in the frost catch the light. High notes wake more of them. 0 leaves the frost still.'),
        Colour("extruded_bubble_rime_colour", "Rime Colour:", "Rime Colour", bucket="ice", alpha=False, when=_EB_ICE,
               tooltip='Choose the colour of the frost in white light.'),
        Slider("extruded_bubble_ice_sheet", "Ice Sheet:", 0.0, 1.0, bucket="ice", when=(_EB_ICE, _EB_SURFACE),
               tooltip='Set how much broken ice lies on the water, from single floes to slabs all over it. The daylight comes softly through the ice, and the rays stand under its gaps. 0 leaves the water open. The sunlit shelf has none.'),
        Range("extruded_bubble_ice_chunks", "Ice Chunks:", 0.0, 1.0, bucket="ice", when=_EB_ICE,
              tooltip='Set how many worn lumps of ice drift along with the bubbles: the lower handle in quiet passages, the upper one in loud ones. They melt on their way and are gone before the stream ends. Both at 0 leave none.'),
        Slider("extruded_bubble_chunk_rotation", "Chunk Rotation:", 0.0, 3.0, bucket="ice", suffix="x", when=_EB_ICE,
               tooltip='Set how fast the lumps turn as they drift, the large ones slowest. 0 stops them turning.'),
        Slider("extruded_bubble_ice_dust", "Ice Dust:", 0.0, 1.0, bucket="ice", when=_EB_ICE,
               tooltip='Set how dense a trail of ice dust and tiny bubbles each lump and each bubble leaves in the water behind it, and how many tiny bubbles drift through the water near and far. Particles strews its own specks. 0 leaves none.'),
        # The live view pose (set by orbiting, scrolling and panning inside the card, not from the body).
        Slider("extruded_bubble_turn", "", -1.0, 1.0, bucket=""),
        Slider("extruded_bubble_tilt", "", -0.5, 0.5, bucket=""),
        Slider("extruded_bubble_scene_scale", "", 0.2, 5.0),  # physical dolly: 75..3 world units at default pivot, FOV unchanged
        Slider("extruded_bubble_scene_pan_x", "", -0.5, 0.5),
        Slider("extruded_bubble_scene_pan_y", "", -0.5, 0.5),
    ) + audio_analysis_entries("extruded_bubble", block_size=256, agc=0.4),
)


# ---- Waveform Ribbon (`waveform_ribbon`) ---------------------------------------------------------

def _waveform_ribbon() -> ModeSettings:
    from core.waveform_ribbon_authoring import RIBBON_CAPACITY
    from core.ribbon_bursts import MAX_BURST
    from core.settings.waveform_ribbon_camera import (
        AUTO_ZOOM_MODES, DEPTH_RANGE, FOV_RANGE, FULL_TURN, ORBIT_WIDTH_RANGE, RAISE_RANGE, SHIFT_RANGE,
        ZOOM_AMOUNT_RANGE, ZOOM_FOCUS_RANGE)
    from core.waveform_ribbon_reach import LIFT_RANGE, SHEET_CAMBER_RANGE, STRAND_REACH_RANGE
    from core.waveform_ribbon_beads import MAX_ECHOES, MIN_SPACING, MOST_BREATHING, PATHS
    from core.waveform_ribbon_dynamics import stream_speed_ceiling
    from core.waveform_ribbon_scene import REFLECTION_STYLES, TRAVEL_WAYS
    prefix = 'waveform_ribbon_'
    buckets = tuple(Bucket(key,title,helper,advanced=advanced) for key,title,helper,advanced in (
        ('ribbons','Ribbons','Four retained ribbon identities, colours and character.',False),
        ('shape','Shape & Reactivity','Elastic body, local twisting and quiet to peak targets.',False),
        ('pulse','Reaction','How music swells the waveform, like waves on water: always with its own shape.',False),
        ('stream','Stream','The whole waveform travelling across the view: its speed with the music, and its direction.',
         False),
        ('flow','Flow & Axial Roll','The head wave\'s rate and swell; axial roll turns the waveform like a skewer.',False),
        ('colour','Colour','Colour nodes and shifts in the most powerful musical regions.',False),
        ('surface','Sheet & Highlights','Silk, fine strands, glowing rims and localized dense highlights.',False),
        ('sparks','Sparks','Bounded particles born from musical history.',False),
        ('strands','Free Strands','Smooth filaments peel from the ribbon rims.',False),
        ('bead','Bead','A small glass sphere that travels down the waveform.',False),
        ('mist','Mist','One continuous night atmosphere displaced by the actual waveform.',False),
        ('smoke','Smoke','Sheets of smoke that leave the ribbons, rise and roll up on their own.',False),
        ('floor','Floor','Wet concrete tint, brightness and reflection.',False),
        ('key','Key Light & Shadow','One far light over the floor, and the shadow the waveform casts in it.',False),
        ('reaction','Response','Elastic timing, attack and decay on the logical clock.',True),
        ('camera','Camera','Navigate the physical eye; waveform roll is independent.',True),
        ('lens','Lens & Quality','Exposure, bloom and bounded rendering quality.',True)))
    entries = [
        Slider(prefix+'count','Ribbon Count:',1,RIBBON_CAPACITY,bucket='ribbons',integer=True,scale=1,logical=True),
        VisualEditor(prefix+'ribbons','Ribbon Cards:','ui.widgets.waveform_ribbon_editors:RibbonCardsEditor',
                     'core.waveform_ribbon_authoring:admit_ribbons',bucket='ribbons',logical=True),
        VisualEditor(prefix+'routing','Source Matrix:','ui.widgets.waveform_ribbon_editors:RoutingEditor',
                     'core.waveform_ribbon_authoring:admit_routing',bucket='shape',logical=True),
        VisualEditor(prefix+'palette','Gradient Nodes:','ui.widgets.waveform_ribbon_editors:GradientNodesEditor',
                     'core.waveform_ribbon_authoring:admit_palette',bucket='colour'),
    ]
    targets = (
        ('height','Carrier Height',0.,3.,'shape'),('width','Sheet Width',.05,2.,'shape'),
        ('bend','Pulse Strength',0.,3.,'pulse'),('torsion','Elastic Torsion',0.,4.,'shape'),
        ('twist','Local Twisting',0.,4.,'shape'),('stretch','Elastic Stretch',0.,2.,'shape'),
        ('lift','Vertical Lift',*LIFT_RANGE,'shape'),('spread','Ribbon Separation',0.,3.,'shape'),
        ('depth','Depth Bending',0.,3.,'shape'),('rotation','Axial Speed',0.,360.,'flow'),
        ('light','Musical Light',0.,3.,'surface'),('sparkle','Particle Admission',0.,1.,'sparks'),
        ('colour','Colour Shift',0.,1.,'colour'),('highlights','Highlight Packing',0.,1.,'surface'))
    # A feature's rows show while its switch is on (as the Bead's and the Key Light's do).
    switched = {'sparks':(prefix+'sparks_enabled',True),'strands':(prefix+'strands_enabled',True),
                'mist':(prefix+'mist_enabled',True)}
    rolling = (prefix+'rotation_enabled',True)
    for key,label,low,high,bucket in targets:
        entries.append(Range(prefix+key,label+':',low,high,bucket=bucket,logical=True,
            when=rolling if key=='rotation' else switched.get(bucket,()),
            tooltip='Quiet → peak '+label.lower()+'. Source routing is set in the matrix.',
            suffix='°/s' if key=='rotation' else ''))
    for key,label,low,high,bucket in (
        ('wave_rate','Wave Rate',.08,.6,'flow'),
        ('wave_swell','Wave Swell',0.,1.,'flow'),('height_swell','Height Swell',0.,1.,'flow'),
        ('elastic_frequency','Elastic Frequency',.05,4.,'reaction'),('damping','Elastic Damping',.1,.95,'reaction'),
        ('impulse','Hit Impulse',0.,3.,'reaction'),('attack','Attack',.01,.5,'reaction'),
        ('idle_motion','Idle Motion',0.,1.,'reaction'),
        ('release','Decay',.1,4.,'reaction'),('rotation_attack','Roll Attack',.01,.5,'flow'),
        ('rotation_release','Roll Decay',.1,6.,'flow'),('colour_threshold','Power Threshold',0.,.95,'colour')):
        entries.append(Slider(prefix+key,label+':',low,high,bucket=bucket,logical=True,
                              when=rolling if key.startswith('rotation_') else ()))
    for key,label,low,high,tip in (
        ('gather','Gather',0.,1.,'Draws the ribbons together at waists along the waveform, into a knot at 1, with broad '
         'open folds between them. The waists travel with the ribbons. 0 leaves the bundle as it is.'),
        ('gather_open','Open Crossings',0.,1.,'How far every second waist stays open, the ribbons rolling past each other '
         'there instead of drawing together. Acts with Gather.'),
        ('gather_spacing','Fold Length',4.,40.,'How long a fold is from waist to waist (world units).'),
        ('gather_turn','Fold Turn',0.,2.,'Half turns the whole bundle rolls from one fold to the next, evenly along its '
         'length, so the ribbons turn over and show their other side. Works with Gather at 0 too.'),
        ('gather_variety','Fold Variety',0.,1.,'How unlike each other the folds are: one wide and high, the next '
         'narrow and low, one waist tight and deep, the next loose and high. 0 makes every fold the same. Acts once '
         'Gather, Fold Turn, Fold Fan, Fold Arch or Waist Sink shapes the folds.'),
        ('gather_lean','Fold Lean',-1.,1.,'Where a fold is widest: 0 the middle, to either side nearer one of its waists. '
         'Acts once Gather, Fold Turn, Fold Fan, Fold Arch or Waist Sink shapes the folds.'),
        ('gather_fan','Fold Fan',-1.,1.,'Turns each ribbon a little past the one before, so their edges cross one after '
         'the other and each takes the light at an angle of its own. Below 0 the other way round.'),
        ('gather_sink','Waist Sink',0.,1.,'How far the waists come down to the floor. At 1 they all but rest on '
         'it, and their shadow meets them there. Works with Gather at 0 too.'),
        ('gather_arch','Fold Arch',0.,5.,'How high the waveform rises between its waists (world units).')):
        entries.append(Slider(prefix+key,label+':',low,high,bucket='flow',logical=True,tooltip=tip))
    entries.append(Choice(prefix+'reaction_mode','Reaction Mode:',('Travelling Pulse','Frozen Past','Whole Swell','Group Wave'),
        bucket='pulse',logical=True,tooltip='Travelling Pulse: swells travel along the waveform. Frozen Past: the parts a '
        'swell shaped keep that look until the next swell reaches them. Whole Swell: the whole waveform swells at once '
        '(ignores direction, width and speed). Group Wave: swells travel as groups that rise toward their leading edge.'))
    entries.append(Slider(prefix+'frozen_deflate','Freeze Deflate:',0.,120.,bucket='pulse',logical=True,suffix=' s',
        when=(prefix+'reaction_mode','Frozen Past'),tooltip='Frozen Past: seconds over which the held shape eases back '
        'toward the current body where no pulse reaches it. 0 keeps it frozen until a pulse arrives.'))
    entries.append(Choice(prefix+'height_mode','Floor Clearance:',('Dynamic Height Shift','Static Height'),
        bucket='shape',logical=True,tooltip='Dynamic Height Shift: a ribbon whose lower edge nears the floor rises as a '
        'whole, then settles back down. Static Height: every ribbon holds the highest safe point all the time.'))
    entries.append(Toggle(prefix+'tilt_shift','','Tilt Shift',bucket='shape',logical=True,
        when=(prefix+'height_mode','Dynamic Height Shift'),tooltip='While a ribbon shifts height, the side it travels '
        'toward moves first: it lifts earlier when rising and dips earlier when settling.'))
    entries.append(Slider(prefix+'breathing','Breathing:',0.,1.,bucket='pulse',logical=True,tooltip='How much soft '
        'passages let go between their swells: the body releases faster the softer the music, so quiet phrases rise '
        'and fall instead of holding, and a quieter passage after a loud one stays quieter instead of growing back to '
        'full size. Loud passages keep the Decay set in Response.'))
    entries.append(Slider(prefix+'reaction_sensitivity','Sensitivity:',.5,2.,bucket='pulse',logical=True,tooltip='How much '
        'quiet music moves the waveform: higher lets soft passages move it, lower keeps it for loud music. The loudest '
        'moments stay the same size.'))
    entries.append(Slider(prefix+'kick_accent','Kick Accent:',0.,1.,bucket='reaction',logical=True,tooltip='How much '
        'of a kick the ribbon cannot show (a loud, full passage, or every pulse already on screen) goes to a brief '
        'faster roll and twist, a burst of sparks at the swell and free strands leaning toward it; 0 leaves those '
        'kicks to the swell alone.'))
    entries.append(Choice(prefix+'pulse_direction','Pulse Direction:',TRAVEL_WAYS,bucket='pulse',
        logical=True,tooltip='Where musical swells start and which way they travel. Both Centre ways send a pair.'))
    for key,label,low,high,tip in (
        ('pulse_width','Pulse Width',.5,24.,'Length of each travelling swell along the waveform (world units); Pulse '
         'Falloff softens its sides.'),
        ('pulse_count','Pulse Count',1.,3.,'How many pulses may be on screen at once (Travelling Pulse and Frozen '
         'Past; a Centre Out pair counts as one). Music between launches strengthens the newest pulse.'),
        ('pulse_falloff','Pulse Falloff',.25,12.,'How far each pulse fades out at each side of its width (world units): '
         'low is a crisp band, high a soft one. In Frozen Past the cloth follows the music fully inside the width and '
         'partly in the falloff.'),
        ('pulse_speed','Pulse Speed',0.,30.,'How fast swells travel along the waveform (world units per second).'),
        ('pulse_colour','Pulse Colour Shift',0.,1.,'How far a passing swell shifts the ribbon toward its peak colour.'),
        ('pulse_fade','Pulse Fade',.2,20.,'Seconds a travelling swell takes to fade to about a third.'),
        ('pulse_saturation','Pulse Saturation',0.,1.,'How much a passing swell deepens the ribbon colour where it is. '
         'Hue and brightness are kept; neutral colours stay neutral.'),
        ('pulse_particles','Pulse Particles',0.,2.,'Extra sparks a swell carries, born on the swell as it travels; '
         'ordinary sparks also gather toward it. Needs Particles on.'),
        ('pulse_strands','Pulse Strands',0.,1.,'Gently leans free strands toward a passing swell and lifts their '
         'chance and glow there. Never adds strands of its own. Needs Free Strands on.'),
        ('pulse_rim','Pulse Rim',0.,4.,'Makes the ribbon edges brighter still where a swell is, fading softly along '
         'the edge on either side, so the eye can follow the pulse. 0 leaves the edges as they are.')):
        entries.append(Slider(prefix+key,label+':',low,high,bucket='pulse',logical=True,tooltip=tip,
                              suffix=' s' if key=='pulse_fade' else '',
                              enabled_when={'pulse_particles':switched['sparks'],
                                            'pulse_strands':switched['strands']}.get(key,()),
                              **({'integer':True,'scale':1,'decimals':0} if key=='pulse_count' else {})))
    entries.append(Choice(prefix+'travel_direction','Travel Direction:',('Right To Left','Left To Right'),
        bucket='stream',logical=True,tooltip='Which way the waveform history travels across the view: new history '
        'enters on one side and flows to the other. Pulse Direction, held swells, sparks, strands and the floor all '
        'follow it. Changing it fades the ribbons out and back in.'))
    # The stream (12 Dec): the former History Speed slider, now quiet -> loud; a stored single speed is equal ends.
    # Its loud end tops out at the fastest stream the history ring holds (stream_speed_ceiling, 3.0 at 6 knots/s); its
    # floor is the former slider's bottom until slow streams stop throwing arcs past the frame's top.
    entries.append(Range(prefix+'flow_speed','Stream Speed:',.8,stream_speed_ceiling(),bucket='stream',logical=True,
        scalar=True,
        tooltip='How fast the whole waveform travels across the view, from quiet (left handle) to loud music (right '
        'handle). Equal handles keep one steady speed. Pulses travel along the waveform separately (Pulse Speed).'))
    entries.append(Slider(prefix+'stream_attack','Stream Attack:',.05,3.,bucket='stream',logical=True,suffix=' s',
        tooltip='Seconds the stream takes to speed up as the music gets louder. Acts only when the Stream Speed '
        'handles differ.'))
    entries.append(Slider(prefix+'stream_decay','Stream Decay:',.1,10.,bucket='stream',logical=True,suffix=' s',
        tooltip='Seconds the stream takes to slow down again as the music gets quieter; longer coasts more gently. '
        'Acts only when the Stream Speed handles differ.'))
    entries.extend((Toggle(prefix+'rotation_enabled','','Axial Roll',bucket='flow',logical=True),
                    Range(prefix+'twist_speed','Twist Rate:',0.,5.,bucket='flow',logical=True,
                          tooltip='Quiet → peak local rolling twist rate in radians per second.')))
    cloth = {'strand_body':'Quiet → peak filament body: how far the sheet is cloth, woven of filaments with a thickness of '
                           'their own. A sheet in front then hides the one behind it. 0 is an even sheet of light.',
             'strand_gap':'Quiet → peak filament gaps: how much shows through between the filaments of cloth. They close as '
                          'the sheet turns away. Acts with Filament Body.',
             'strand_sheen':'Quiet → peak filament sheen: how brightly cloth catches the Key Light where it turns '
                            'through it. Acts with Filament Body.',
             'lattice_light':'Quiet → peak cross threads: the fine diagonal net woven through a ribbon of light. 0 leaves '
                             'only the filaments that run along it. Acts below half Filament Body.'}
    for name,label,low,high,integer in (
        ('strands','Filament Count',1.,256.,True),('strand_half_width','Filament Fineness',.001,.5,False),
        ('strand_light','Filament Light',0.,8.,False),('strand_warp','Filament Weave',0.,1.,False),
        ('warp_frequency','Weave Rate',.01,2.,False),('rim_half_width','Rim Width',.001,.5,False),
        ('rim_light','Rim Light',0.,10.,False),('body_alpha','Body Coverage',0.,.95,False),
        ('body_tint','Body Tint',0.,1.,False),('fill_light','Fill Light',0.,3.,False),
        ('fill_centre','Centre Fill',0.,1.,False),('rim_glow_width','Rim Glow Width',.001,.5,False),
        ('rim_glow_light','Rim Glow Light',0.,5.,False),('glint_density','Highlight Density',0.,10.,False),
        ('glint_chance','Highlight Chance',0.,1.,False),('glint_light','Highlight Light',0.,15.,False),
        ('glint_reactivity','Highlight Response',0.,3.,False),
        ('glint_radius','Highlight Size',.01,1.,False),('strand_white','Filament Whiteness',0.,1.,False),
        ('rim_white','Rim Whiteness',0.,1.,False),('strand_jitter','Filament Variety',0.,.9,False),
        ('strand_variation','Filament Contrast',0.,1.,False),('cross_curve','Sheet Camber',*SHEET_CAMBER_RANGE,False),
        ('glow','Sheet Glow',0.,4.,False),('hot','White-Hot Cores',0.,1.,False),
        ('strand_body','Filament Body',0.,1.,False),('strand_gap','Filament Gaps',0.,1.,False),
        ('strand_sheen','Filament Sheen',0.,2.,False),('lattice_light','Cross Threads',0.,1.,False)):
        entries.append(Range(prefix+'material_'+name,label+':',low,high,bucket='surface',integer=integer,
                             scale=1 if integer else 1000,decimals=0 if integer else 3,
                             enabled_when=(prefix+'key_enabled',True) if name=='strand_sheen' else (),
                             tooltip=cloth.get(name,'Quiet → peak '+label.lower()+'.')))
    entries.extend((Toggle(prefix+'sparks_enabled','','Particles',bucket='sparks'),
                    Toggle(prefix+'strands_enabled','','Free Strands',bucket='strands'),
                    Toggle(prefix+'mist_enabled','','Night Atmosphere',bucket='mist')))
    entries.append(Choice(prefix+'floor_style','Reflection Style:',REFLECTION_STYLES,bucket='floor',
        needs=Needs(VULKAN,off=REFLECTION_STYLES[0],optional=True),
        tooltip='How the floor shows the waveform. Streaks: its light drawn out into columns, as on wet concrete. Mirror: a '
        'crisp picture of it. Soft Mirror: that picture, softer the higher it hangs. Light Pools: round pools of its '
        'light, like a city at night on a wet street. Reflectivity sets how strong it is.'))
    more = {'floor_wetness':' The wetter, the more a floor seen from above still mirrors.',
            'floor_streak':' How far a reflection is drawn out: the length of Streaks, the softness of a Soft Mirror, the '
                           'size of Light Pools. A Mirror stays crisp.',
            'floor_ripples':' How far the puddles\' surface bends what they reflect: calm between beats, stirred on one.'}
    for key,label,low,high,bucket in (
        ('spark_count','Count',0.,float(MAX_BURST),'sparks'),('strand_count','Count',0.,8.,'strands'),
        ('spark_lifetime','Lifetime',.2,8.,'sparks'),('spark_drift','Drift',0.,3.,'sparks'),
        ('spark_rise','Rise',0.,2.,'sparks'),('spark_size','Size',.5,12.,'sparks'),
        ('spark_light','Light',0.,60.,'sparks'),('spark_white','Whiteness',0.,1.,'sparks'),
        ('spark_glow','Glow',0.,3.,'sparks'),('spark_span','Emitter Span',8.,128.,'sparks'),
        ('strand_eol','Lifetime',.5,30.,'strands'),('strand_fade','Tip Fade Share',.1,1.,'strands'),
        ('strand_pulse_growth','Repeat Stretch',0.,1.,'strands'),
        ('strand_pulse_glow','Repeat Glow',0.,4.,'strands'),('strand_span','Emitter Span',8.,128.,'strands'),
        ('strand_length','Length',1.,16.,'strands'),('strand_reach','Reach',*STRAND_REACH_RANGE,'strands'),
        ('strand_chance','Admission',0.,1.,'strands'),('strand_width','Width',.1,4.,'strands'),
        ('strand_light','Light',0.,10.,'strands'),('strand_beads','Droplets',0.,8.,'strands'),
        ('strand_peel','Peel Time',.1,4.,'strands'),('strand_halo','Halo',0.,2.,'strands'),
        ('strand_glow','Glow',0.,4.,'strands'),('fog_density','Density',0.,.15,'mist'),
        ('fog_clearance','Displacement',0.,2.,'mist'),
        ('fog_height','Ground Diffusion',.1,4.,'mist'),('fog_softness','Displacement Softness',.1,3.,'mist'),
        ('fog_light','Local Light',0.,20.,'mist'),('fog_variation','Soft Variation',0.,1.,'mist'),
        ('fog_drift','Atmosphere Drift',0.,2.,'mist'),('floor_reflection','Reflectivity',0.,8.,'floor'),
        ('floor_brightness','Surface Brightness',0.,3.,'floor'),('floor_wetness','Wetness',0.,1.,'floor'),
        ('floor_streak','Reflection Spread',0.,1.,'floor'),('floor_column','Column Fade',.1,20.,'floor'),
        ('floor_ripples','Ripples',0.,1.,'floor'),
        ('bloom','Bloom',0.,1.,'lens')):
        entries.append(Range(prefix+key,label+':',low,high,bucket=bucket,when=switched.get(bucket,()),
                             logical=key.startswith('strand_'),percent=key=='strand_fade',scale=10000 if key=='fog_density' else 100,
                             decimals=4 if key=='fog_density' else 1 if key.endswith(('_count','_beads')) else 2,
                             tooltip='Quiet → peak '+label.lower()+'.'+more.get(key,'')))
    beads = (prefix+'bead_enabled',True)
    bead = dict(bucket='bead',when=beads)
    moving = dict(bead,logical=True)
    entries.extend((
        Toggle(prefix+'bead_enabled','','Bead',bucket='bead',logical=True,
               tooltip='A small glass sphere runs down the waveform, the way the waveform travels.'),
        Choice(prefix+'bead_path','Travels On:',PATHS,**moving,tooltip='Which waveform the bead travels down. Shuffle '
               'picks another one on every pass. W1 to W4 keep to that ribbon (the last one shown when there are '
               'fewer). All sends one down every ribbon.'),
        Choice(prefix+'bead_direction','Bead Direction:',TRAVEL_WAYS,**moving,tooltip='Which way the bead runs along the '
               'waveform. Both Centre ways send a pair, each with its own echoes; coming in, they meet and pass through '
               'each other.'),
        Slider(prefix+'bead_size','Size:',.15,1.5,**moving,
               tooltip='How wide the bead is (world units). It draws in where the ribbon is narrower, so it never '
                       'leaves the waveform.'),
        Toggle(prefix+'bead_breathing','','Breathing',**moving,
               tooltip='The bead swells and settles with the music, as the big bubbles of Extruded Bubble breathe. It '
                       'still never leaves the waveform.'),
        Slider(prefix+'bead_breathing_amount','Breathing Intensity:',0.,MOST_BREATHING,percent=True,bucket='bead',
               logical=True,when=(beads,(prefix+'bead_breathing',True)),
               tooltip='How far a breath changes its size. 100% swings between 75% and 125% of Size, 150% between '
                       '62.5% and 137.5%; lower values stay closer to it.'),
        Slider(prefix+'bead_clarity','Clarity:',0.,1.,percent=True,**bead,
               tooltip='From a softly lit pearl to clear glass that bends the ribbons behind it.'),
        Toggle(prefix+'bead_match_colour','','Match Waveform Colour',**bead,
               tooltip='The bead takes the colour of the ribbon where it is.'),
        Colour(prefix+'bead_colour','Bead Colour:','Bead Colour',alpha=False,bucket='bead',
               when=(beads,(prefix+'bead_match_colour',False))),
        Toggle(prefix+'bead_glow_match','','Match Glow To Bead',**bead,
               tooltip="The glow takes the bead's own colour."),
        Colour(prefix+'bead_glow_colour','Glow Colour:','Bead Glow Colour',alpha=False,bucket='bead',
               when=(beads,(prefix+'bead_glow_match',False))),
        Slider(prefix+'bead_glow','Glow Intensity:',0.,3.,**bead,
               tooltip='How brightly the bead glows. 0 is glass alone.'),
        Slider(prefix+'bead_glow_reactivity','Glow Reactivity:',0.,2.,**bead,tooltip='How much brighter and wider the '
               'glow gets with the music: at once on a hit, then slowly back. 0 keeps it steady.'),
        Slider(prefix+'bead_speed','Speed:',.5,20.,**moving,tooltip='How fast the bead runs along the waveform (world '
               "units per second), on top of the waveform's own travel."),
        Slider(prefix+'bead_speed_reactivity','Speed Reactivity:',0.,3.,**moving,tooltip='How much faster louder music '
               'makes it run: at once, then slowly back. 0 keeps one speed; at 3 the loudest moments run about '
               'seven times as fast.'),
        Slider(prefix+'bead_echoes','Echo Count:',0,MAX_ECHOES,integer=True,scale=1,decimals=0,**moving,
               tooltip='Smaller beads that follow behind it, evenly spaced, each smaller than the one ahead.'),
        Slider(prefix+'bead_echo_spacing','Echo Spacing:',MIN_SPACING,5.,bucket='bead',logical=True,when=beads,
               suffix='x',tooltip='The distance between the bead and each echo, in bead widths.'),
        Toggle(prefix+'bead_idle','','Bead While Idle',**moving,
               tooltip='With no music playing, a smaller, softly lit bead keeps travelling, without echoes. Off fades it '
                       'out.'),
        Slider(prefix+'bead_idle_speed','Idle Speed:',.1,20.,bucket='bead',logical=True,
               when=(beads,(prefix+'bead_idle',True)),
               tooltip='How fast the bead runs while no music plays (world units per second), on top of the '
                       "waveform's own travel. It eases into Speed when music starts."),
    ))
    smoking = dict(bucket='smoke',when=(prefix+'smoke_enabled',True))
    entries.extend((
        Toggle(prefix+'smoke_enabled','','Smoke',bucket='smoke',logical=True,needs=Needs(VULKAN,off=False),
               tooltip='Thin sheets of smoke leave two ribbons in their own light, rise, roll up and thin out. Smoke that has '
                       'left goes its own way, whatever the ribbon does next.'),
        Range(prefix+'smoke_amount','Amount:',0.,3.,logical=True,**smoking,
              tooltip='How much smoke the ribbons let go of with quiet music and with loud. What is already in the air stays.'),
        Range(prefix+'smoke_rise','Rise:',0.,3.,logical=True,**smoking,
              tooltip='How fast the smoke climbs (world units a second), quiet → loud.'),
        Slider(prefix+'smoke_wind','Wind:',-3.,3.,signed=True,logical=True,**smoking,
               tooltip='How fast it drifts across the picture (world units a second): behind the ribbons, away from where they travel. Below 0 it runs ahead of them.'),
        Range(prefix+'smoke_curl','Curl:',0.,3.,logical=True,**smoking,
              tooltip='How strongly the air rolls it up, quiet → loud. 0 lets it rise in straight veils.'),
        Slider(prefix+'smoke_whirls','Whirls On Hits:',0.,3.,logical=True,**smoking,
               tooltip='A hit lets a slow whirl go beside the smoke that winds it into a spiral as they drift off together. '
                       '0 lets none go.'),
        Slider(prefix+'smoke_place','Source Place:',0.,1.,percent=True,logical=True,**smoking,
               tooltip='Where along the picture the smoke leaves the ribbons: 0% at the side they travel to, 100% where they come from.'),
        Slider(prefix+'smoke_length','Source Length:',0.,4.,**smoking,
               tooltip='How far the smoke\'s source runs along the ribbon (world units). Short gives narrow wisps, long broad veils.'),
        Slider(prefix+'smoke_life','Lifetime:',1.,12.,suffix=' s',decimals=1,**smoking,
               tooltip='How long smoke stays in the air before it is gone.'),
        Slider(prefix+'smoke_strands','Threads:',0.,1.,percent=True,**smoking,
               tooltip='From even, soft sheets to smoke drawn in fine threads.'),
        Slider(prefix+'smoke_body','Body:',0.,1.,percent=True,**smoking,
               tooltip='How much of what is behind it the thickest smoke hides. 0% is light alone.'),
        Slider(prefix+'smoke_light','Light:',0.,4.,**smoking,tooltip='How brightly the smoke shines.'),
        Slider(prefix+'smoke_cooling','Cooling:',.2,6.,suffix=' s',decimals=1,**smoking,
               tooltip='How soon it gives up the ribbon\'s light for its own colour.'),
        Colour(prefix+'smoke_colour','Smoke Colour:','Smoke Colour',alpha=False,**smoking)))
    lit = (prefix+'key_enabled',True)
    orbiting = (prefix+'auto_rotate',True)
    entries.extend((
        Toggle(prefix+'key_enabled','','Key Light',bucket='key',needs=Needs(VULKAN,off=False),
               tooltip='A far light over the floor, like a low sun or a stage lamp. It lights the floor and lets the '
                       'waveform cast its shadow there. Ribbons with a Filament Body are lit by it too; ribbons of light keep their own.'),
        Slider(prefix+'key_light','Light Strength:',0.,6.,bucket='key',when=lit,
               tooltip='How bright the light falls on the open floor.'),
        Colour(prefix+'key_colour','Light Colour:','Key Light Colour',alpha=False,bucket='key',when=lit),
        Slider(prefix+'key_turn','Light Direction:',-180.,180.,bucket='key',when=lit,scale=1,decimals=0,suffix='°',
               tooltip='Where the shadow falls. 0 is straight toward you, 90 to the right, -90 to the left, 180 away '
                       'from you.'),
        Slider(prefix+'key_height','Light Height:',10.,85.,bucket='key',when=lit,scale=1,decimals=0,suffix='°',
               tooltip='How high the light stands. Low throws a long shadow, high a short one close under the ribbons.'),
        Slider(prefix+'key_shadow','Shadow:',0.,1.,percent=True,bucket='key',when=lit,
               tooltip='How much of the light one ribbon stops. 0 casts none.'),
        Slider(prefix+'key_layers','Fold Shade:',0.,1.,percent=True,bucket='key',when=lit,
               tooltip='How much darker the shadow gets where ribbons and folds overlap. 0% is one even shadow; '
                       '100% shows every fold inside it, like panes of glass.'),
        Slider(prefix+'key_softness','Shadow Softness:',0.,1.,percent=True,bucket='key',when=lit,
               tooltip='How much softer and lighter the shadow gets the higher the ribbon stands above the floor. Where it '
                       'touches, the shadow is always sharp and deep.')))
    entries.extend((Colour(prefix+'floor_tint','Surface Tint:','Floor Surface Tint',bucket='floor',alpha=False),
                    Slider(prefix+'floor_texture','Surface Texture:',0.,1.,percent=True,bucket='floor',
                           tooltip='How strongly the concrete shows its grain and relief. 0% is a smooth, even floor.'),
                    Slider(prefix+'floor_glow_limit','Reflection Ceiling:',.02,2.,bucket='floor',decimals=2,
                           tooltip='Strong reflected light eases toward this level, so bright scenes keep coloured '
                                   'reflections under the ribbons instead of flooding the floor.'),
                    Slider(prefix+'floor_contrast','Reflection Contrast:',.5,8.,bucket='floor',
                           tooltip='Reflected light below this multiple of the scene\'s average fades away, leaving '
                                   'dark wet ground between the brightest reflections.'),
                    Slider(prefix+'floor_colour','Reflection Colour:',0.,4.,bucket='floor',
                           tooltip='How strongly reflections keep the ribbons\' own hue (1 as reflected).'),
                    Slider(prefix+'floor_light_reach','Light Reach:',2.,200.,bucket='floor',scale=1,decimals=0,
                           tooltip='How far the ribbons light the concrete before it falls into darkness.'),
                    Slider(prefix+'floor_give','Floor Give:',0.,1.,bucket='floor',
                           tooltip='Lets the wet floor yield in a soft dent where a ribbon comes down onto it, so the '
                                   'ribbon dips in instead of flattening along the surface. 0 is a rigid floor.'),
                    Slider(prefix+'floor_puddles','Puddles:',0.,1.,percent=True,bucket='floor',
                           tooltip='How much water stands in the floor\'s hollows. The puddles mirror the ribbons and the '
                                   'ground between them stays dark and rough. 0% is a floor without puddles.'),
                    Slider(prefix+'floor_puddle_size','Puddle Size:',2.,20.,bucket='floor',decimals=1,
                           tooltip='How wide the hollows are (world units).'),
                    Slider(prefix+'floor_puddle_edge','Shore Roughness:',0.,1.,percent=True,bucket='floor',
                           tooltip='From smooth, rounded puddles to shores broken up by stones and grit.'),
                    Slider(prefix+'floor_stones','Stones:',0.,1.,percent=True,bucket='floor',
                           tooltip='How much loose wet rock lies on the floor, from grit to large stones. It leaves the '
                                   'puddles clear and piles up along their shores. 0% is a floor without any.'),
                    Slider(prefix+'floor_stone_size','Stone Size:',.6,3.,bucket='floor',decimals=1,
                           tooltip='How large the stones are, all sizes together.'),
                    Slider(prefix+'floor_light_far','Far Surface Level:',0.,1.,bucket='floor',
                           tooltip='Concrete brightness far from the ribbons, as a share of its lit level.'),
                    Slider(prefix+'exposure','Exposure:',.2,2.,bucket='lens'),
                    Slider(prefix+'gradient_share','Sheet Gradient:',0.,1.,bucket='colour'),
                    Slider(prefix+'mist_gradient_share','Mist Gradient:',0.,1.,bucket='colour'),
                    Choice(prefix+'quality','Quality:',('Low','Medium','High'),bucket='lens'),
                    SceneCameraPosition(prefix+'camera_position','Camera Position:',bucket='camera'),
                    Slider(prefix+'camera_fov','Field of View:',*FOV_RANGE,bucket='camera',scale=1,integer=True,
                           suffix='°'),
                    Slider(prefix+'camera_raise','Look Down:',*RAISE_RANGE,bucket='camera',scale=1,decimals=0,
                           suffix='°',tooltip='Lifts the camera up and over the waveform to look down on it and the '
                                              'floor. 0 is the low view along the ground.'),
                    Slider(prefix+'camera_depth','Perspective:',*DEPTH_RANGE,bucket='camera',percent=True,
                           tooltip='Brings the camera close with a wider lens: near folds grow and far ones shrink, '
                                   'while the middle of the waveform keeps its size. Turn the view for the strongest '
                                   'depth. 0 is the long, flat lens.'),
                    Slider(prefix+'camera_shift','Frame Shift:',*SHIFT_RANGE,bucket='camera',percent=True,
                           tooltip='Raises the waveform in the frame, or lowers it below 0. The camera stays above '
                                   'the floor, so the low view moves only a little; Look Down gives it room.'),
                    Toggle(prefix+'auto_rotate','','Auto Orbit',bucket='camera'),
                    Choice(prefix+'dynamic_zoom','Auto-Zoom:',AUTO_ZOOM_MODES,bucket='camera',
                           normalizer='core.settings.waveform_ribbon_camera:auto_zoom_mode',
                           tooltip='Let the music move the zoom. Follow Loudness widens the view in heavy sustained '
                                   'passages and narrows it slowly when soft or idle. Follow Pulse draws the view in '
                                   'toward the lit pulse and lets it back out as the pulse travels to the edge. '
                                   'Paused while you move the camera.'),
                    Slider(prefix+'zoom_amount','Zoom Amount:',*ZOOM_AMOUNT_RANGE,bucket='camera',percent=True,
                           enabled_when=(prefix+'dynamic_zoom',('Follow Loudness','Follow Pulse')),
                           tooltip='How far Auto-Zoom may move the view from your framing, as a share of it.'),
                    Slider(prefix+'zoom_focus','Focus:',*ZOOM_FOCUS_RANGE,bucket='camera',percent=True,
                           enabled_when=(prefix+'dynamic_zoom','Follow Pulse'),
                           tooltip='How tightly Follow Pulse frames the lit pulse: higher draws the view in closer '
                                   'around it. The lit pulse always stays in view.'),
                    Slider(prefix+'auto_rotate_after','Orbit After:',0.,120.,bucket='camera',when=orbiting,suffix=' s',
                           tooltip='How long the view rests after you move it before Auto Orbit takes it on.'),
                    Slider(prefix+'auto_rotate_speed','Orbit Speed:',0.,30.,bucket='camera',when=orbiting,suffix='°/s'),
                    Slider(prefix+'auto_rotate_width','Orbit Width:',*ORBIT_WIDTH_RANGE,bucket='camera',when=orbiting,scale=1,decimals=0,
                           suffix='°',tooltip='How far Auto Orbit swings to each side. At 180 it goes all the way round.'),
                    Slider(prefix+'turn','',-FULL_TURN,FULL_TURN),Slider(prefix+'tilt','',-.5,.5),
                    Slider(prefix+'scene_scale','',.25,4.),Slider(prefix+'scene_pan_x','',-.5,.5),
                    Slider(prefix+'scene_pan_y','',-.5,.5)))
    return ModeSettings('waveform_ribbon',buckets,
                        tuple(entries)+audio_analysis_entries('waveform_ribbon',block_size=256,agc=0.4))


_WAVEFORM_RIBBON = _waveform_ribbon()

# ---- Concrete Rain (`concrete_rain`) -------------------------------------------------------------
_CONCRETE_RAIN = ModeSettings(
    mode_id="concrete_rain",
    buckets=(
        Bucket("rain", "Rain", "How hard it rains, and what the music does to the water."),
        Bucket("light", "Light", "The colour and brightness of the lamps, how strongly they pulse with the highest notes, and how the beat turns up the lit windows."),
        Bucket("street", "Street", "Which street it is, how wet its ground is and how thick the night air."),
        Bucket("camera", "Camera", "The camera's lens and place; fly the view itself with the keyboard and mouse.",
               advanced=True),
    ),
    entries=(
        Slider("concrete_rain_rain", "Rain:", 0.0, 1.0, bucket="rain", percent=True,
               tooltip="How hard it rains while nothing plays: a light drizzle by itself. At 0% the air is dry until the music brings rain."),
        Slider("concrete_rain_rain_reactivity", "Rain Reactivity:", 0.0, 1.0, bucket="rain", percent=True,
               tooltip="How much harder it rains as the passage gets loud, over seconds. 0% keeps the rain even."),
        Slider("concrete_rain_stir", "Stir:", 0.0, 1.0, bucket="rain", percent=True,
               tooltip="How far the water's skin breaks up the reflections. Louder music stirs it more."),
        Slider("concrete_rain_waves", "Beat Waves:", 0.0, 2.0, bucket="rain",
               tooltip="How high the waves stand that the bass and the beat send over the road, from the lamps to you: each is one hit "
                       "you heard, or a held bass. 0 leaves them out."),
        Slider("concrete_rain_kick_size", "Kick Splashes:", 0.0, 2.0, bucket="rain",
               tooltip="How large the splash and its rings are where a kick lands on the water. 0 leaves them out."),
        Slider("concrete_rain_snare_size", "Snare Splashes:", 0.0, 2.0, bucket="rain",
               tooltip="How large the row of small splashes is that a snare or a clap throws up. 0 leaves them out."),
        Slider("concrete_rain_splashes", "Rain Splashes:", 0.0, 2.0, bucket="rain",
               tooltip="How large the small splashes are that the falling rain makes by itself, with or without music. 0 leaves them out."),
        Slider("concrete_rain_voice_ripples", "Voice Bends:", 0.0, 2.0, bucket="rain",
               tooltip="How far a voice bends the lamps' reflections to the side, each syllable the other way. 0 keeps them straight."),
        Slider("concrete_rain_glitter", "Hi-Hat Glitter:", 0.0, 2.0, bucket="rain",
               tooltip="How much the falling rain glitters with the hi-hats and the top of the music. 0 leaves it out."),
        Slider("concrete_rain_surge", "Pipe Surge:", 0.0, 2.0, bucket="rain", when=("concrete_rain_street", ("Corner",)),
               tooltip="How far a kick swells the water that pours from the corner's pipe. 0 keeps it even."),
        Slider("concrete_rain_flares", "Lamp Pulse:", 0.0, 2.0, bucket="light", percent=True,
               tooltip="How strongly the lamps flare up with the highest notes, each lamp with notes of its own. 0% leaves only "
                       "their steady light. The right end of Lamp Brightness is the most a pulse may reach."),
        Range("concrete_rain_lamp_brightness", "Lamp Brightness:", 0.2, 3.0, bucket="light", percent=True,
              tooltip="Left: how bright the lamps are between pulses. Right: the brightest a pulse may make them. "
                      "Put both together for lamps that never pulse."),
        Slider("concrete_rain_window_beat", "Window Beat:", 0.0, 1.0, bucket="light", percent=True,
               tooltip="How much the drums turn up the light in the windows: up to 40% in the street's own lit window, up to 20% in "
                       "every other one, up with the beat and gently down again. They never give less than their own light. 0% keeps "
                       "them even."),
        Colour("concrete_rain_street_lamp_color", "Street Lamp Colour:", "Choose Street Lamp Colour", bucket="light",
               alpha=False, tooltip="The near street lamp: the broad light on the ground and the walls."),
        Colour("concrete_rain_side_lamp_color", "Side Lamp Colour:", "Choose Side Lamp Colour", bucket="light",
               alpha=False, tooltip="At the corner the lamp down the side street and the one behind you; in the alley the lit window's glow."),
        Colour("concrete_rain_far_lamp_color", "Far Lamp Colour:", "Choose Far Lamp Colour", bucket="light",
               alpha=False, tooltip="The lamps further off."),
        Colour("concrete_rain_signal_light_color", "Signal Colour:", "Choose Signal Colour", bucket="light",
               alpha=False, tooltip="The small cold lights: the signals, or the lamp over the alley's far door."),
        Choice("concrete_rain_street", "Street:", CONCRETE_RAIN_STREETS, bucket="street",
               labels=("Street Corner", "Back Alley"),
               tooltip="Where it rains: a street corner with a crossing, a pipe and a kerb, or a flooded alley between brick "
                       "walls. Each street's presets bring the lamp colours it was made with."),
        Slider("concrete_rain_leaves", "Leaves:", 0.0, 1.0, bucket="street", percent=True,
               tooltip="How many autumn leaves lie on the wet ground and float down the gutter to the grate. 0% sweeps the street."),
        Slider("concrete_rain_leaf_drift", "Drifting Leaves:", 0.0, 1.0, bucket="street", percent=True,
               tooltip="How many leaves come down through the rain and settle. 0% keeps the air free of them."),
        Slider("concrete_rain_grass", "Grass:", 0, 4, bucket="street", scale=1, decimals=0, integer=True,
               when=("concrete_rain_street", ("Corner",)),
               tooltip="How many tufts of grass grow at the wall's foot and in the corner's seams. 0 leaves none."),
        Choice("concrete_rain_silhouette", "In the Window:", ("None", "Human", "SBR"), bucket="street",
               labels=("Nobody", "Human", "SBR"),
               tooltip="Whose shadow stands behind the lit window's glass: nobody's, a person's, or a square figure's that hangs from a rope."),
        Slider("concrete_rain_silhouette_rock", "Slow Rock:", 0.0, 1.0, bucket="street", percent=True,
               when=("concrete_rain_silhouette", ("Human", "SBR")),
               tooltip="How far the shadow rocks from side to side, very slowly and with or without music. 0% keeps it still."),
        Slider("concrete_rain_haze", "Haze:", 0.0, 1.0, bucket="street", percent=True,
               tooltip="How thick the night air is, and how much of the lamps' light hangs in it."),
        Slider("concrete_rain_wetness", "Wetness:", 0.0, 1.0, bucket="street", percent=True,
               tooltip="How much of the ground stands under water. The street is drawn anew when this changes."),
        SceneCameraPosition("concrete_rain_camera_position", "Camera Position:", bucket="camera",
               tooltip="Move the camera itself over the road, in metres. It stays above the ground and close to its home."),
        Slider("concrete_rain_camera_fov", "Camera Field of View:", *concrete_rain_camera.SPEC.fov_range, scale=10,
               decimals=1, suffix="\u00b0", bucket="camera",
               tooltip="Change the vertical viewing angle without moving the camera."),
        Slider("concrete_rain_turn", "", *concrete_rain_camera.TURN_RANGE),
        Slider("concrete_rain_tilt", "", *concrete_rain_camera.TILT_RANGE),
        Slider("concrete_rain_scene_scale", "", *concrete_rain_camera.DOLLY_RANGE),
        Slider("concrete_rain_scene_pan_x", "", -concrete_rain_camera.PAN_LIMIT, concrete_rain_camera.PAN_LIMIT),
        Slider("concrete_rain_scene_pan_y", "", -concrete_rain_camera.PAN_LIMIT, concrete_rain_camera.PAN_LIMIT),
        *audio_analysis_entries("concrete_rain", block_size=256, agc=0.4),
    ),
)

_SPECS: tuple[ModeSettings, ...] = (_oscilloscope(), _SHOCKWAVE_GRID, _DEVCURVE, _EXTRUDED_SPECTRUM, _SPECTRUM, _SPHERE, _BUBBLE,
                                    _EXTRUDED_BUBBLE, _WAVEFORM_RIBBON, _CONCRETE_RAIN)
_BY_MODE: Mapping[str, ModeSettings] = MappingProxyType({spec.mode_id: spec for spec in _SPECS})
_CONTROLS = tuple(control for spec in _SPECS for control in spec.controls)


def iter_mode_settings() -> tuple[ModeSettings, ...]:
    return _SPECS


def mode_settings(mode_id: str) -> ModeSettings | None:
    return _BY_MODE.get(str(mode_id))


def require_mode_settings(mode_id: str) -> ModeSettings:
    spec = mode_settings(mode_id)
    if spec is None:
        raise KeyError(f"no Settings spec for Visualizer mode {mode_id!r}")
    return spec


def spec_controls() -> tuple[Control, ...]:
    """Every spec'd mode's controls (the settings model gains a field for each)."""
    return _CONTROLS


def spec_control(key: str) -> Control | None:
    for control in spec_controls():
        if control.key == key:
            return control
    return None


def control_condition(control: Control, attribute: str = "when") -> tuple:
    """A control's ``when`` (or ``enabled_when``) as terms that must all hold: ((key, (accepted values...)), ...)."""
    when = getattr(control, attribute, None)
    if not when:
        return ()
    terms = (when,) if isinstance(when[0], str) else when
    return tuple((key, tuple(value) if isinstance(value, tuple) else (value,)) for key, value in terms)


def control_runtime_attr(control: Control) -> str:
    return getattr(control, "runtime_attr", "") or f"_{control.key}"


def control_runtime_value(control: Control, value: object) -> object:
    if isinstance(control, Choice) and control.runtime_values:
        return control.runtime_values[control.choices.index(value)]
    return value


def read_control_value(control: Control, read_value, default: object) -> object:
    """Reuse a declared canonical input migration when a setting has historical aliases."""
    path = getattr(control, "read", "")
    if path:
        module, _, name = path.partition(":")
        return getattr(import_module(module), name)(read_value, fallback=default)
    return read_value(control.key, default)


__all__ = [
    "Bucket",
    "Choice",
    "Colour",
    "Control",
    "Custom",
    "Direction",
    "Gradient",
    "ScenePath",
    "SceneVolumePath",
    "SceneCameraPosition",
    "VisualEditor",
    "ModeSettings",
    "Range",
    "Slider",
    "Toggle",
    "Triangle",
    "VISUAL_CONTROLS",
    "TECHNICAL_BUCKET",
    "BAR_APPEARANCE_BUCKET",
    "RAINBOW_BUCKET",
    "NON_BODY_BUCKETS",
    "audio_analysis_entries",
    "shared_family_entries",
    "iter_mode_settings",
    "mode_settings",
    "require_mode_settings",
    "spec_control",
    "spec_controls",
    "control_runtime_attr",
    "control_runtime_value",
    "read_control_value",
]
