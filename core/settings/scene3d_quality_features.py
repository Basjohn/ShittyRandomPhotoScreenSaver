"""The 3D quality features: one descriptor per feature, the one resolver of a mode's feature.

Docs/Future_Work/Scene3D_Quality_Architecture.md 3.2-3.5 and 5. The tier stays ``scene3d_quality``'s; a feature owns
its semantics here (its label, its kind and its default), a mode's descriptor owns membership
(``VisualizerModeDescriptor.quality_features``: the features it admits, each with the recipe the page states), and the
values live flat in the canonical ``scene3d`` section beside the tiers: ``<mode>_<feature>``. A missing or malformed
stored value means Auto. Import-safe: no Qt, no GL.

A feature never changes the tier (``Custom`` and ``feature_departures`` are retired, 19 Dec 2026): its control shows its
own value, and a stored ``Auto`` reads as the feature's ``default`` (no migration, no stored value rewritten). The page
draws a feature by its ``kind``: ``toggle`` (an on/off switch) or ``method`` (a segmented choice among ``choices``;
reserved: no method feature is shown until Render Method's settings land).

VRS (operator, 18 Dec 2026): On at every tier until Waveform runs at about 40 % GPU or less fullscreen on the
RTX 4090; Off is one toggle away, so a recipe needs no acceptance gate.

Upscale (19 Dec 2026, Docs/Guides/Upscalers_DLSS_FSR.md): the whole scene drawn at two thirds and upscaled. Under
evaluation: Off by default and its control is not shown (``shown``) until it is accepted; a stored choice or a
harness still resolves it.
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
    choices: tuple[str, ...] = ()   # a ``method``'s entries (reserved)
    backend: str = ""          # the graphics backend the feature draws on ("vulkan"); "" = any
    note: str = ""             # what the page says while the feature is on but the active backend is not ``backend``

    def __post_init__(self) -> None:
        if self.kind not in FEATURE_KINDS:
            raise ValueError(f"quality feature {self.feature_id!r} has unknown kind {self.kind!r}")
        if self.kind == "method" and len(self.choices) < 2:
            raise ValueError(f"method feature {self.feature_id!r} needs at least two choices")


VRS = QualityFeature(
    "vrs", "Variable Rate Shading", "VRS",
    "Shades broad, smooth surfaces at a coarser rate on Vulkan where the graphics card supports it; edges, lines and "
    "highlights stay at full rate. On by default at every tier.",
    True, backend="vulkan", note="OpenGL draws at full rate; Vulkan shades coarser.")

UPSCALE = QualityFeature(
    "upscale", "DLSS Upscaling", "DLSS",
    "Draws the 3D scene at two thirds of its size and upscales it with NVIDIA DLSS (Quality) on Vulkan where the "
    "graphics card supports it.",
    False, shown=False)

QUALITY_FEATURES: dict[str, QualityFeature] = {VRS.feature_id: VRS, UPSCALE.feature_id: UPSCALE}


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


def resolve_quality_feature(section: Mapping[str, Any] | None, mode: str, feature_id: str) -> bool:
    """Whether ``mode`` draws with ``feature_id`` on: its stored choice, or for Auto the feature's default (the device
    may still not offer it: the renderer reports that). The tier plays no part."""
    if feature_id not in dict(mode_quality_features(mode)):
        return False
    choice = stored_feature_choice(section, mode, feature_id)
    if choice != "Auto":
        return choice == "On"
    return QUALITY_FEATURES[feature_id].default


def resolved_quality_features(section: Mapping[str, Any] | None, mode: str) -> dict[str, bool]:
    """Every admitted feature of ``mode``, resolved: what an activation hands its renderer (``scene3d_<feature>``)."""
    return {f"{SCENE3D_SECTION}_{feature_id}": resolve_quality_feature(section, mode, feature_id)
            for feature_id, _recipe in mode_quality_features(mode)}


__all__ = [
    "FEATURE_CHOICES",
    "FEATURE_KINDS",
    "QUALITY_FEATURES",
    "QualityFeature",
    "UPSCALE",
    "VRS",
    "mode_quality_features",
    "resolve_quality_feature",
    "resolved_quality_features",
    "scene3d_feature_key",
    "stored_feature_choice",
]
