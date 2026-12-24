"""What each Visualizer mode can do while playback is paused, and which source its frame answers for.

A mode says these on its entry of the registry (``core/settings/visualizer_mode_registry.py``); every owner asks here.
They are different questions: a mode may move while paused by engine ticks, or rest in a scene presentation builds. Of
the second kind (Spectrum forced the split) everything shown in playback comes from the source, so it must prove that
its first reactive frame came from the current activation, while its resting scene never waits for one.
"""

from __future__ import annotations

from typing import Any

from core.settings.visualizer_mode_registry import (
    VISUALIZER_MODE_IDS,
    get_visualizer_mode_descriptor,
    iter_all_visualizer_mode_descriptors,
)


def _modes_with(capability: str) -> frozenset[str]:
    return frozenset(d.mode_id for d in iter_all_visualizer_mode_descriptors() if getattr(d, capability))


# Read once: the logical tick asks these several times a frame.
_IDLE_SELF_ANIMATING = _modes_with("animates_while_paused")
_PRESENTATION_OWNED_IDLE = frozenset(VISUALIZER_MODE_IDS) - _IDLE_SELF_ANIMATING
_SOURCE_INDEPENDENT_SCENE = _modes_with("source_independent_scene")
_WAVEFORM_SAMPLE_CONSUMERS = _modes_with("draws_waveform_samples")
_ENGINE_FRAME_READERS = _modes_with("reads_engine_frame")


def mode_key(mode: Any) -> str:
    """Normalize a mode name or mode-carrying widget attribute to its key."""

    return str(mode or "").strip().lower()


def is_idle_self_animating(mode: Any) -> bool:
    """True when paused motion comes from engine ticks rather than presentation."""

    return mode_key(mode) in _IDLE_SELF_ANIMATING


def has_presentation_owned_idle_scene(mode: Any) -> bool:
    """True when the idle scene is built by presentation with no source frame.

    Such a mode must still be allowed to publish while paused even though it is
    holding a fresh-source wait open for later reactive authority.
    """

    return mode_key(mode) in _PRESENTATION_OWNED_IDLE


def has_source_independent_scene(mode: Any) -> bool:
    """A persistent logical world may keep presenting while reactive input waits for its current source."""
    return mode_key(mode) in _SOURCE_INDEPENDENT_SCENE


def consumes_waveform_samples(mode: Any) -> bool:
    """True when the mode's renderer reads ``common.waveform`` samples."""

    return mode_key(mode) in _WAVEFORM_SAMPLE_CONSUMERS


def reads_engine_frame(mode: Any) -> bool:
    """True when the mode's frame answers for the engine's newest analysed frame, not for the bars shown."""

    return mode_key(mode) in _ENGINE_FRAME_READERS


def requires_authoritative_first_source(mode: Any) -> bool:
    """True when first visible reactive output must come from tracked source.

    A mode with no idle motion of its own has nothing legitimate to show from
    stale or absent source data during playback.
    """

    return not is_idle_self_animating(mode)


def widget_mode_key(widget: Any) -> str:
    """Convenience for the many call sites holding a widget rather than a name."""

    return mode_key(getattr(widget, "_vis_mode_str", ""))


def requests_unclipped_renderer_overflow(snapshot: Any) -> bool:
    """Return whether one immutable mode frame requests clip bypass.

    The generic render node owns the decision, but the capability and setting
    key are descriptor-declared. Accepted modes expose no overflow setting and
    therefore remain on the existing local stencil path byte-for-byte. The
    setting value itself comes only from the mode's canonical immutable
    parameter snapshot; this helper invents no default or fallback value.
    """

    logical = getattr(snapshot, "logical", None)
    mode_id = mode_key(getattr(logical, "mode_id", ""))
    if not mode_id:
        return False
    descriptor = get_visualizer_mode_descriptor(mode_id)
    key = str(descriptor.renderer_overflow_setting or "").strip()
    if not key:
        return False
    mode_state = getattr(logical, "mode_state", None)
    parameters = getattr(mode_state, "parameters", None)
    if parameters is None:
        return False
    try:
        return bool(parameters[key])
    except (KeyError, TypeError) as exc:
        raise KeyError(
            f"visualizer mode {mode_id!r} declares renderer overflow setting {key!r} "
            "but its immutable mode parameters do not contain that canonical key"
        ) from exc
