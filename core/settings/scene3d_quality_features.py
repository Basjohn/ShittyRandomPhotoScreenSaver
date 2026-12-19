"""The 3D quality features: one descriptor per feature, the one resolver of a mode's feature.

Docs/Future_Work/Scene3D_Quality_Architecture.md 3.2-3.5 and 5. The tier stays ``scene3d_quality``'s; a feature owns
its semantics here (its label, its choices and its Auto policy per resolved tier), a mode's descriptor owns membership
(``VisualizerModeDescriptor.quality_features``: the features it admits, each with the recipe the page states), and the
values live flat in the canonical ``scene3d`` section beside the tiers: ``<mode>_<feature>``. A missing or malformed
stored value means Auto. Import-safe: no Qt, no GL.

VRS (operator, 18 Dec 2026): Auto is On at every tier until Waveform runs at about 40 % GPU or less fullscreen on the
RTX 4090; Off is one toggle away, so a recipe needs no acceptance gate. A choice that departs from what Auto gives
shows the tier as Custom.

Upscale (19 Dec 2026, Docs/Guides/Upscalers_DLSS_FSR.md): the whole scene drawn at two thirds and upscaled. Under
evaluation: Auto is Off at every tier and its row is not shown (``shown``) until it is accepted; a stored choice or a
harness still resolves it.
"""
from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from core.settings.scene3d_quality import SCENE3D_SECTION, resolve_visualizer_tier

FEATURE_CHOICES: tuple[str, ...] = ("Auto", "Off", "On")


@dataclass(frozen=True)
class QualityFeature:
    """A quality feature's semantics: what the page calls it and what Auto resolves to at each tier."""

    feature_id: str
    label: str
    short: str          # the row's name after the mode's ("Waveform Ribbon VRS")
    tip: str
    auto: Mapping[str, bool]   # the resolved tier -> On
    shown: bool = True         # False: resolved, but no row on the pages yet (a feature under evaluation)

    def auto_on(self, tier: str) -> bool:
        return bool(self.auto.get(tier, False))


VRS = QualityFeature(
    "vrs", "Variable Rate Shading", "VRS",
    "Shades broad, smooth surfaces at a coarser rate on Vulkan where the graphics card supports it; edges, lines and "
    "highlights stay at full rate. Auto is On at every tier.",
    {"High": True, "Balanced": True, "Performance": True, "KAK": True})

UPSCALE = QualityFeature(
    "upscale", "DLSS Upscaling", "DLSS",
    "Draws the 3D scene at two thirds of its size and upscales it with NVIDIA DLSS (Quality) on Vulkan where the "
    "graphics card supports it.",
    {}, shown=False)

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


def resolve_quality_feature(section: Mapping[str, Any] | None, mode: str, feature_id: str, *,
                            gpu: tuple[str, str] | None = None) -> bool:
    """Whether ``mode`` draws with ``feature_id`` on: its stored choice, or for Auto the feature's policy at the tier the
    mode resolves (the device may still not offer it: the renderer reports that)."""
    if feature_id not in dict(mode_quality_features(mode)):
        return False
    choice = stored_feature_choice(section, mode, feature_id)
    if choice != "Auto":
        return choice == "On"
    return QUALITY_FEATURES[feature_id].auto_on(resolve_visualizer_tier(section, mode, gpu=gpu))


def feature_departures(section: Mapping[str, Any] | None, mode: str, *,
                       gpu: tuple[str, str] | None = None) -> tuple[str, ...]:
    """The features whose stored choice gives what Auto would not at the mode's tier: the tier then reads Custom."""
    tier = resolve_visualizer_tier(section, mode, gpu=gpu)
    departed = []
    for feature_id, _recipe in mode_quality_features(mode):
        choice = stored_feature_choice(section, mode, feature_id)
        if choice != "Auto" and (choice == "On") != QUALITY_FEATURES[feature_id].auto_on(tier):
            departed.append(feature_id)
    return tuple(departed)


def resolved_quality_features(section: Mapping[str, Any] | None, mode: str, *,
                              gpu: tuple[str, str] | None = None) -> dict[str, bool]:
    """Every admitted feature of ``mode``, resolved: what an activation hands its renderer (``scene3d_<feature>``)."""
    return {f"{SCENE3D_SECTION}_{feature_id}": resolve_quality_feature(section, mode, feature_id, gpu=gpu)
            for feature_id, _recipe in mode_quality_features(mode)}


__all__ = [
    "FEATURE_CHOICES",
    "QUALITY_FEATURES",
    "QualityFeature",
    "UPSCALE",
    "VRS",
    "feature_departures",
    "mode_quality_features",
    "resolve_quality_feature",
    "resolved_quality_features",
    "scene3d_feature_key",
    "stored_feature_choice",
]
