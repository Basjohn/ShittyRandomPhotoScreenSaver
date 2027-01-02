"""The kinds of value a setting can be, each with its admission: what a page shows, a model reads and the store keeps.

A setting is declared once, with one of these, in the spec of what owns it: a Visualizer mode's
(``core/settings/visualizer_mode_settings.py``, which adds the kinds only its Studio edits), a widget's
(``core/settings/widget_settings.py``), a transition's (``rendering/transition_settings.py``)
or any other owner's (``core/settings/section_spec.py``). ``admit(value, default)`` turns anything a file can hold into a value of the kind.
Free of Qt; defaults never live here (``core/settings/default_settings.py``).
"""
from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from importlib import import_module
import math

from core.settings.graphics_abilities import Needs


def finite_number(value: object) -> float | None:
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


#: A key and the value it must have, or one of several. On a widget's page also several keys, any one of which will do.
Predicate = tuple[str | tuple[str, ...], bool | str | int | tuple[str, ...]]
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
    consumer caps. ``display_multiplier`` changes only the label's units. ``step``: how many positions one press of an arrow
    moves, where a page shows the value as a number box; ``accelerated``: it runs faster while the arrow is held; ``lowest``: what the box says in place of its lowest
    number."""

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
    enabled_when: EnabledWhen = ()
    recommended: float | None = None
    runtime_strict: bool = False
    admission_low: float | None = None
    runtime_low: float | None = None
    runtime_high: float | None = None
    display_multiplier: float = 1.0
    step: int = 1
    accelerated: bool = False
    lowest: str = ""
    needs: Needs | None = None

    def position(self, value: object) -> int:
        # The nearest position: a value the slider stored (position / scale) maps back to that same position. A
        # truncating conversion moved a stored 0.29 (28.999... positions) to 0.28 on every reload.
        return round(float(value) * self.scale)

    def _admit_bounds(self, value: object, default: object, low: float, high: float) -> float | int:
        number = finite_number(value)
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
    stands alone across the bucket).
    ``also_presentation`` lets a logical setting feed both existing consumers from one intent."""

    key: str
    label: str
    text: str
    tooltip: str = ""
    bucket: str = ""
    logical: bool = False
    when: When = ()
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
        if isinstance(value, str) and value.strip().lower() in {"true", "1", "on", "yes", "enabled"}:
            return True
        if isinstance(value, str) and value.strip().lower() in {"false", "0", "off", "no", "disabled"}:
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
            number = None if isinstance(value, bool) else finite_number(value)
            if number is None or number != int(number):
                return int(default)
            return max(0, min(len(self.choices) - 1, int(number)))
        if self.numeric:
            number = None if isinstance(value, bool) else finite_number(value)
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
    """An RGBA swatch persisted as four 0-255 integers (``alpha`` False hides the alpha channel). ``or_enabled_when``: what
    leaves it free where ``enabled_when`` would grey it."""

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
    runtime_strict: bool = False
    enabled_when: EnabledWhen = ()
    or_enabled_when: EnabledWhen = ()

    def admit(self, value: object, default: object) -> list[int]:
        channels = list(value) if isinstance(value, (list, tuple)) else []
        numbers = [finite_number(channel) for channel in channels[:4]]
        if not self.alpha and None in numbers[3:]:      # nobody sees or draws that one: the colour is the first three
            del numbers[3:]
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
            if any(finite_number(channel) is None for channel in value[:4]):
                raise ValueError(f"{self.key} must contain numeric RGB/RGBA channels")
            return tuple(self.admit(value, default))
        return self.admit(value, default)


@dataclass(frozen=True)
class Range:
    """Two floats on one bar, ``low <= high``, persisted as ``[low, high]`` and shown as the Studio's range
    slider of ``scale`` positions per unit. The usual reactive use: what an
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
        if self.scalar and not isinstance(value, (list, tuple, bool)) and finite_number(value) is not None:
            value = (value, value)
        if self.scalar and not isinstance(default, (list, tuple, bool)) and finite_number(default) is not None:
            default = (default, default)
        pair = list(value) if isinstance(value, (list, tuple)) else []
        numbers = [finite_number(v) for v in pair[:2]]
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
class FontFamily:
    """The name of a font family."""

    key: str
    label: str
    tooltip: str = ""

    def admit(self, value: object, default: object) -> str:
        name = value.strip() if isinstance(value, str) else ""
        return name or str(default)


@dataclass(frozen=True)
class Text:
    """A line the user writes, without the blanks around it; an empty one is the default. ``placeholder`` stands in the
    empty field. ``helped_by``: ``module:class`` that is given the field and offers what fits while it is written.
    ``longest``: so many letters at most. ``wide``: the field fills its row."""

    key: str
    label: str
    placeholder: str = ""
    tooltip: str = ""
    helped_by: str = ""
    longest: int = 0
    wide: bool = False

    def admit(self, value: object, default: object) -> str:
        written = isinstance(value, (str, int, float)) and not isinstance(value, bool)
        return (str(value).strip()[:self.longest or None].strip() if written else "") or str(default)


#: So many of a closed heading's controls are named beside it; more would be a second line.
_NAMED_BESIDE = 6


def names_beside(names: Iterable[str]) -> str:
    """What stands beside a closed heading: ``names`` of what is in it, short and each once."""
    short = (name.partition(" (")[0].rstrip(":").removeprefix("Show ").removeprefix("Enable ") for name in names)
    named = list(dict.fromkeys(filter(None, short)))
    return ", ".join(named[:_NAMED_BESIDE]) + (" and more" if len(named) > _NAMED_BESIDE else "")


def name_of(control: object) -> str:
    """The words a control has on its page: its label's, or a switch's own."""
    return getattr(control, "label", "") or getattr(control, "text", "")


def control_condition(control: object, attribute: str = "when") -> tuple:
    """A control's ``when`` (or ``enabled_when``) as terms that must all hold: ((key, (accepted values...)), ...)."""
    when = getattr(control, attribute, None)
    if not when:
        return ()
    terms = (when,) if isinstance(when[0], str) else when
    return tuple((key, tuple(value) if isinstance(value, tuple) else (value,)) for key, value in terms)


def read_control_value(control: object, read_value, default: object) -> object:
    """Reuse a declared canonical input migration when a setting has historical aliases."""
    path = getattr(control, "read", "")
    if path:
        module, _, name = path.partition(":")
        return getattr(import_module(module), name)(read_value, fallback=default)
    return read_value(control.key, default)


__all__ = ["Bucket", "Choice", "Colour", "EnabledWhen", "FontFamily", "Predicate", "Range", "Slider", "Text", "Toggle", "When", "name_of", "names_beside",
           "control_condition", "finite_number", "read_control_value"]
