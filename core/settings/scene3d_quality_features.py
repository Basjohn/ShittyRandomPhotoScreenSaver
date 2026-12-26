"""The 3D quality features: one descriptor per feature, the one resolver of a mode's feature.

Docs/Future_Work/Scene3D_Quality_Architecture.md 3.2-3.5 and 5. The tier stays ``scene3d_quality``'s; a feature owns
its semantics here (its label, its kind and its default), a mode's descriptor owns membership
(``VisualizerModeDescriptor.quality_features``: the features it admits, each with the recipe the page states), and the
values live flat in the canonical ``scene3d`` section beside the tiers: ``<mode>_<feature>``. A missing or malformed
stored value means Auto. Import-safe: no Qt, no GL.

A feature never changes the tier (``Custom`` and ``feature_departures`` are retired, 19 Dec 2026): its control shows its
own value, and a stored ``Auto`` reads as the feature's ``default`` (no migration, no stored value rewritten). The page
draws a feature by its ``kind``: ``toggle`` (an on/off switch) or ``method`` (a segmented choice among ``choices``, the
first its default, each choice's device ability in ``choice_needs``: where this run lacks it, the choice draws as the
first and the page shows it disabled with the ability's reason).

VRS (operator, 18 Dec 2026): On at every tier until Waveform runs at about 40 % GPU or less fullscreen on the
RTX 4090; Off is one toggle away, so a recipe needs no acceptance gate.

Render Method (19 Dec 2026, Docs/Guides/Upscalers_DLSS_FSR.md P3): how the 3D scene reaches the card's size. Native
draws it whole; DLSS draws the opaque scene at two thirds and NVIDIA DLSS (Quality only: Balanced measured not worth
it) upscales it. FSR is the third choice (AMD FidelityFX 3.1.6, built into the core and, on Linux, from AMD's
source). Stored explicitly (``Native`` by default; this row has no Auto, though the tier and feature rows keep
theirs: Scene3D_Quality_Architecture 8.2, superseded); the run carries the resolved choice as
``scene3d_render_method``.

DLSS Model (27 Dec 2026, the guide's "DLSS's models"): which of DLSS's models draws. It stands ``within`` Render
Method's DLSS: under another method it is neither shown nor resolved, and its stored choice waits for DLSS.
"""
from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from core.settings.scene3d_quality import SCENE3D_SECTION

FEATURE_CHOICES: tuple[str, ...] = ("Auto", "Off", "On")     # what may be stored; Auto reads as the feature's default
FEATURE_KINDS: tuple[str, ...] = ("toggle", "method")


@dataclass(frozen=True)
class QualityFeature:
    """A quality feature's semantics: what the page calls it and what Auto resolves to at each tier."""

    feature_id: str
    label: str
    short: str          # the row's name after the mode's ("Waveform Ribbon VRS")
    tip: str
    default: bool              # what a stored Auto reads as (and what the control shows until a choice is made)
    kind: str = "toggle"       # how the page draws it: an on/off switch, or a segmented ``method`` choice
    shown: bool = True         # False: resolved, but no control on the pages yet (a feature under evaluation)
    choices: tuple[str, ...] = ()   # a ``method``'s entries, the first its default
    choice_needs: tuple[tuple[str, str], ...] = ()   # (choice, graphics ability) a ``method``'s choice draws only with
    backend: str = ""          # the graphics backend the feature draws on ("vulkan"); "" = any
    note: str = ""             # what the page says while the feature is on but the active backend is not ``backend``
    saving_choices: tuple[str, ...] = ()   # the ``method``'s choices that spare the card enough to count as a saving
    within: tuple[str, str] | tuple[()] = ()   # (feature id, choice): shown and resolved only while that one draws so

    def __post_init__(self) -> None:
        if self.kind not in FEATURE_KINDS:
            raise ValueError(f"quality feature {self.feature_id!r} has unknown kind {self.kind!r}")
        if self.kind == "method" and len(self.choices) < 2:
            raise ValueError(f"method feature {self.feature_id!r} needs at least two choices")
        if any(choice not in self.choices[1:] for choice, _ability in self.choice_needs):
            raise ValueError(f"method feature {self.feature_id!r}: a choice with needs is one of its later choices")

    @property
    def off(self) -> Any:
        """The feature's value while no activation has passed one: a toggle off, a method at its first choice (a frame
        drawn without it, as the reference and replay harnesses draw, is at full rate and size)."""
        return self.choices[0] if self.kind == "method" else False

    def saves(self, value: Any) -> bool:
        """Whether drawing with this value lightens the load: a toggle that is on, a method's ``saving_choices``."""
        return value in self.saving_choices if self.kind == "method" else bool(value)

    def host_value(self, value: Any) -> Any:
        """A resolved value as the renderer's host holds it: a toggle as a bool, a method's choice as a str."""
        return str(value) if self.kind == "method" else bool(value)


VRS = QualityFeature(
    "vrs", "Variable Rate Shading", "VRS",
    "Shades broad, smooth surfaces at a coarser rate on Vulkan where the graphics card supports it; edges, lines and "
    "highlights stay at full rate. On by default at every tier.",
    True, backend="vulkan", note="OpenGL draws at full rate; Vulkan shades coarser.")

def _render_method() -> QualityFeature:
    from core.settings.graphics_abilities import DLSS, FSR

    return QualityFeature(
        "render_method", "Render Method", "Render Method",
        "Native draws the 3D scene at full size. DLSS and FSR draw it at two thirds and upscale it, with NVIDIA DLSS or "
        "AMD FSR (Quality), on Vulkan where the graphics card supports it.",
        False, kind="method", choices=("Native", "DLSS", "FSR"), choice_needs=(("DLSS", DLSS), ("FSR", FSR)),
        backend="vulkan", saving_choices=("FSR",))


RENDER_METHOD = _render_method()
#: Render Method's upscaling choices and the core's upscale method each draws with (``upscale_prepare``, the step's
#: ``"upscale"``); Native is none.
RENDER_METHOD_UPSCALERS = {"DLSS": "dlss", "FSR": "fsr"}

DLSS_MODEL = QualityFeature(
    "dlss_model", "DLSS Model", "DLSS Model",
    "Light is about half the work of Transformer and saves the most. Transformer is NVIDIA's newer model, and in many "
    "scenes as much work as drawing at full size.",
    False, kind="method", choices=("Light", "Transformer"), backend="vulkan", saving_choices=("Light",),
    within=("render_method", "DLSS"))
#: The letter of NVIDIA's model each choice asks for (the step's ``"model"``; "": the library's own choice, a transformer).
#: A library that has no such model draws with its own choice, and the core's ``upscale_state`` says which one runs.
DLSS_MODEL_LETTERS = {"Light": "e", "Transformer": ""}

QUALITY_FEATURES: dict[str, QualityFeature] = {feature.feature_id: feature for feature in (VRS, RENDER_METHOD, DLSS_MODEL)}


def scene3d_feature_key(mode: str, feature_id: str) -> str:
    """A mode's feature setting under ``scene3d``."""
    return f"{mode}_{feature_id}"


def mode_quality_features(mode: str) -> tuple[tuple[str, str], ...]:
    """(feature id, the mode's recipe) for each quality feature ``mode`` admits, from its descriptor."""
    from core.settings.visualizer_mode_registry import get_visualizer_mode_descriptor

    features = tuple(get_visualizer_mode_descriptor(mode).quality_features)
    unknown = [feature for feature, _recipe in features if feature not in QUALITY_FEATURES]
    if unknown:
        raise KeyError(f"mode {mode!r} admits unknown quality features {unknown}")
    return features


def stored_feature_choice(section: Mapping[str, Any] | None, mode: str, feature_id: str) -> str:
    """The stored choice, Auto when missing or malformed."""
    value = section.get(scene3d_feature_key(mode, feature_id)) if isinstance(section, Mapping) else None
    return str(value) if value in FEATURE_CHOICES else "Auto"


def method_choice_unmet_reason(feature_id: str, choice: str) -> str:
    """"" where this run can draw ``choice`` of the method ``feature_id``, else the reason (its device ability's)."""
    needs = dict(QUALITY_FEATURES[feature_id].choice_needs).get(choice)
    if not needs:
        return ""
    from core.settings.graphics_abilities import ability_unmet_reason

    return ability_unmet_reason(needs)


def feature_applies(section: Mapping[str, Any] | None, mode: str, feature_id: str) -> bool:
    """Whether ``feature_id`` means anything as ``mode`` is set: the feature it stands ``within`` draws with its choice."""
    within = QUALITY_FEATURES[feature_id].within
    return not within or resolve_method_feature(section, mode, within[0]) == within[1]


def resolve_method_feature(section: Mapping[str, Any] | None, mode: str, feature_id: str) -> str:
    """The choice ``mode`` draws with for the method ``feature_id``: its stored choice, else the first; a choice this
    run cannot draw (its device ability missing) draws as the first, and so does one that does not apply. The tier plays
    no part."""
    feature = QUALITY_FEATURES[feature_id]
    if feature_id not in dict(mode_quality_features(mode)) or not feature_applies(section, mode, feature_id):
        return feature.choices[0]
    stored = section.get(scene3d_feature_key(mode, feature_id)) if isinstance(section, Mapping) else None
    choice = str(stored) if stored in feature.choices else feature.choices[0]
    return choice if not method_choice_unmet_reason(feature_id, choice) else feature.choices[0]


def resolve_quality_feature(section: Mapping[str, Any] | None, mode: str, feature_id: str) -> bool:
    """Whether ``mode`` draws with the toggle ``feature_id`` on: its stored choice, or for Auto the feature's default
    (the device may still not offer it: the renderer reports that). The tier plays no part."""
    if QUALITY_FEATURES[feature_id].kind == "method":
        raise ValueError(f"{feature_id!r} is a method: resolve_method_feature")
    if feature_id not in dict(mode_quality_features(mode)):
        return False
    choice = stored_feature_choice(section, mode, feature_id)
    if choice != "Auto":
        return choice == "On"
    return QUALITY_FEATURES[feature_id].default


def resolved_quality_features(section: Mapping[str, Any] | None, mode: str) -> dict[str, Any]:
    """Every admitted feature of ``mode``, resolved: what an activation hands its renderer (``scene3d_<feature>``: a
    toggle's bool, a method's choice)."""
    return {f"{SCENE3D_SECTION}_{feature_id}": (resolve_method_feature(section, mode, feature_id)
                                                if QUALITY_FEATURES[feature_id].kind == "method"
                                                else resolve_quality_feature(section, mode, feature_id))
            for feature_id, _recipe in mode_quality_features(mode)}


def estimated_system_load(section: Mapping[str, Any] | None, mode: str) -> int:
    """How heavy ``mode`` is as it is set, 1 to ``MAX_SYSTEM_LOAD``: its descriptor's ``system_load``, one less for each
    saving it draws with in this run (Variable Rate Shading; FSR, or DLSS with its light model). DLSS's transformer is none:
    it takes as long as the smaller picture spares in most scenes (Docs/Tasks/Performance.md). An estimate (operator, 26 Dec
    2026)."""
    from core.settings.graphics_abilities import backend_unmet_reason
    from core.settings.visualizer_mode_registry import get_visualizer_mode_descriptor

    values = resolved_quality_features(section, mode)
    savings = sum(feature_applies(section, mode, feature_id)
                  and QUALITY_FEATURES[feature_id].saves(values[f"{SCENE3D_SECTION}_{feature_id}"])
                  and not backend_unmet_reason((QUALITY_FEATURES[feature_id].backend,))
                  for feature_id, _recipe in mode_quality_features(mode))
    return max(1, get_visualizer_mode_descriptor(mode).system_load - savings)


__all__ = [
    "DLSS_MODEL",
    "DLSS_MODEL_LETTERS",
    "FEATURE_CHOICES",
    "FEATURE_KINDS",
    "QUALITY_FEATURES",
    "RENDER_METHOD_UPSCALERS",
    "QualityFeature",
    "RENDER_METHOD",
    "VRS",
    "estimated_system_load",
    "feature_applies",
    "method_choice_unmet_reason",
    "resolve_method_feature",
    "mode_quality_features",
    "resolve_quality_feature",
    "resolved_quality_features",
    "scene3d_feature_key",
    "stored_feature_choice",
]
