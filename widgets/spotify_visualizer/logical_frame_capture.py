"""Authoritative logical-frame capture for the retained Quick visualizer.

The controller-owned logical tick state and mode runtimes are copied into one
detached immutable ``VisualizerLogicalFrame``.  This module owns no QWidget,
QQuickItem, paint callback, render cadence, or compatibility presenter.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, replace
from typing import Any

from core.logging.logger import get_logger, is_viz_diagnostics_enabled
from widgets.spotify_visualizer import config_applier, mode_capabilities
from widgets.spotify_visualizer.logical_runtime import coerce_identity
from widgets.spotify_visualizer.spectrum_decor import advance_decor_fade, spectrum_decor_parameters
from widgets.spotify_visualizer.transient_bus import musical_weight, passage_ramp
from widgets.spotify_visualizer.reactivity_diagnostics import (
    maybe_log_reactivity_boundary,
)
from widgets.spotify_visualizer.render_state import (
    BubbleFrame,
    DevCurveFrame,
    ExtrudedSpectrumFrame,
    ShockwaveGridFrame,
    ModeFrame,
    OscilloscopeFrame,
    SpectrumFrame,
    VisualizerCommonState,
    VisualizerEnergyState,
    VisualizerLogicalFrame,
    VisualizerProtectedEdge,
    VisualizerTransientState,
    FrozenFieldsMemo,
    freeze_render_fields,
)

# The five mode frame-runtime classes are NOT imported at module scope: doing so
# would load every mode's frame runtime as soon as this common capture module is
# imported (including Lead-C's activation-time warm), breaking V4 dormancy for
# disabled modes. Each per-mode capture below resolves ONLY its own mode's frame
# runtime lazily, through the single canonical descriptor wiring, so a sole-Bubble
# runtime imports only the Bubble frame runtime.


def _mode_frame_runtime_type(mode_id: str) -> type:
    """Lazily resolve one mode's frame-runtime class via the canonical descriptor.

    Reuses the single per-mode wiring source (`visualizer_mode_registry`
    descriptor `frame_runtime_module`/`frame_runtime_class`, the same seam
    `quick_display_visualizer_owner._mode_runtime_factory` uses) rather than a
    second hard-coded mode->class table. Importing this module imports no frame
    runtime; only the active mode's runtime loads, when its capture runs.
    """

    from importlib import import_module

    from core.settings.visualizer_mode_registry import (
        get_visualizer_mode_descriptor,
    )

    descriptor = get_visualizer_mode_descriptor(mode_id)
    module = import_module(descriptor.frame_runtime_module)
    return getattr(module, descriptor.frame_runtime_class)


logger = get_logger(__name__)


_SIGNAL_FIELDS = {
    "activation_id",
    "engine_generation",
    "latest_frame_generation",
    "latest_waveform_generation",
    "waveform",
    "waveform_count",
    "energy_bands",
    "transient_energy",
}


def _identity_from_engine(engine: Any, method_name: str, fallback: object) -> int:
    if engine is not None:
        getter = getattr(engine, method_name, None)
        if callable(getter):
            try:
                return coerce_identity(getter())
            except Exception:
                pass
    return coerce_identity(fallback)


def _source_identity(
    widget: Any,
    engine: Any,
    mode_id: str,
) -> tuple[int, int, float | None]:
    if mode_capabilities.reads_engine_frame(mode_id):
        getter = getattr(engine, "get_latest_authoritative_frame", None)
        if callable(getter):
            try:
                timestamp, generation, activation_id = getter()
                return (
                    coerce_identity(generation),
                    coerce_identity(activation_id),
                    float(timestamp),
                )
            except Exception:
                pass
        generation = _identity_from_engine(
            engine,
            "get_latest_generation_with_frame",
            None,
        )
        activation_id = (
            _identity_from_engine(engine, "get_activation_id", None)
            if generation >= 0
            else -1
        )
    elif mode_capabilities.consumes_waveform_samples(mode_id):
        generation = _identity_from_engine(
            engine,
            "get_latest_generation_with_waveform",
            None,
        )
        activation_id = (
            _identity_from_engine(engine, "get_activation_id", None)
            if generation >= 0
            else -1
        )
    else:
        generation = coerce_identity(
            getattr(widget, "_display_bars_source_generation", None)
        )
        activation_id = coerce_identity(
            getattr(widget, "_display_bars_source_activation", None)
        )
    timestamp: float | None = None
    getter = getattr(engine, "get_latest_authoritative_frame", None)
    if callable(getter):
        try:
            raw_timestamp, frame_generation, frame_activation = getter()
            if (
                coerce_identity(frame_generation) == generation
                and coerce_identity(frame_activation) == activation_id
                and generation >= 0
                and activation_id >= 0
            ):
                timestamp = float(raw_timestamp)
        except Exception:
            timestamp = None
    return generation, activation_id, timestamp


def _energy_state(value: Any) -> VisualizerEnergyState:
    return VisualizerEnergyState(
        bass=float(getattr(value, "bass", 0.0) if value is not None else 0.0),
        mid=float(getattr(value, "mid", 0.0) if value is not None else 0.0),
        high=float(getattr(value, "high", 0.0) if value is not None else 0.0),
        overall=float(getattr(value, "overall", 0.0) if value is not None else 0.0),
    )


def _transient_state(value: Any) -> VisualizerTransientState:
    if isinstance(value, VisualizerTransientState):
        return value
    return VisualizerTransientState(
        bass=float(
            getattr(value, "bass_transient", getattr(value, "bass", 0.0))
            if value is not None
            else 0.0
        ),
        mid=float(
            getattr(value, "mid_transient", getattr(value, "mid", 0.0))
            if value is not None
            else 0.0
        ),
        high=float(
            getattr(value, "high_transient", getattr(value, "high", 0.0))
            if value is not None
            else 0.0
        ),
        onset_detected=bool(
            getattr(value, "onset_detected", False) if value is not None else False
        ),
        onset_type=str(
            getattr(value, "onset_type", "") if value is not None else ""
        ),
        onset_strength=float(
            getattr(value, "onset_strength", 0.0) if value is not None else 0.0
        ),
    )


def _base_extras(widget: Any, mode_id: str, engine: Any) -> dict[str, Any]:
    """Build a fresh dict; never mutate Spectrum's legacy cached payload."""

    extra: dict[str, Any] = {}
    config_applier._populate_shared_visualizer_extras(extra, widget)
    if engine is None:
        return extra

    def _safe_call(name: str, default: object = None) -> object:
        getter = getattr(engine, name, None)
        if not callable(getter):
            return default
        try:
            return getter()
        except Exception:
            return default

    extra["activation_id"] = _safe_call("get_activation_id")
    extra["engine_generation"] = _safe_call("get_generation_id")
    extra["latest_frame_generation"] = _safe_call(
        "get_latest_generation_with_frame"
    )
    extra["latest_waveform_generation"] = _safe_call(
        "get_latest_generation_with_waveform"
    )
    # Only sample-consuming modes copy the 256 samples (VZ-04); the count stays
    # live for every mode exactly as before.
    consumes_samples = mode_capabilities.consumes_waveform_samples(mode_id)
    waveform = _safe_call("get_waveform", ()) if consumes_samples else None
    waveform_count = _safe_call("get_waveform_count")
    if waveform is None and waveform_count is None:
        # A count-less engine has always derived the count from the samples.
        waveform = _safe_call("get_waveform", ())
    samples = waveform if waveform is not None else ()
    extra["waveform"] = samples if consumes_samples else ()
    extra["waveform_count"] = (
        len(samples)
        if waveform_count is None
        else int(waveform_count)
    )
    energy = _safe_call("get_energy_bands")
    if energy is None and mode_id == "bubble":
        energy = _safe_call("get_bubble_energy_bands")
    extra["energy_bands"] = energy
    extra["transient_energy"] = _safe_call("get_transient_energy_bands")
    floor_snapshot = _safe_call("get_floor_snapshot")
    if floor_snapshot is not None:
        extra["floor_snapshot"] = floor_snapshot

    return extra


def _render_parameters(
    extra: Mapping[str, object],
    *,
    omit: set[str] | frozenset[str] = frozenset(),
    memo=None,
):
    """The renderer parameters of a capture's ``extra``, frozen (through the owner's ``FrozenFieldsMemo`` when it
    keeps one: the same result, without refreezing the fields that did not change)."""
    excluded = _SIGNAL_FIELDS | set(omit)
    values = {name: value for name, value in extra.items() if name not in excluded}
    return freeze_render_fields(values) if memo is None else memo.freeze(values)


@dataclass(frozen=True, slots=True)
class _CaptureContext:
    now_ts: float
    runtime_generation: int
    engine_generation: int
    activation_id: int
    source_generation: int
    source_activation_id: int
    source_timestamp: float | None
    playing: bool
    first_frame: bool


def _spectrum_segment_count(viewport_height: float) -> int:
    inner_height = max(0.0, float(viewport_height) - 12.0)
    return max(8, min(64, int(inner_height // 5.0)))


def _resolve_current_mode_runtime(
    controller: Any,
    mode_id: str,
    factory: Callable[[], Any],
) -> Any | None:
    """Resolve only while this capture still belongs to the current mode."""

    if controller.mode_id != mode_id:
        return None
    try:
        return controller.resolve_logical_mode_state(mode_id, factory)
    except ValueError:
        # Mode replacement may win after the check but before the controller
        # takes its lock.  Only that expected ownership loss is a no-op.
        if controller.mode_id != mode_id:
            return None
        raise


def _capture_spectrum(
    widget: Any,
    engine: Any,
    context: _CaptureContext,
) -> tuple[ModeFrame, dict[str, Any]] | None:
    # The optional decorations' fade envelopes advance on this capture's own timestamp (no other clock).
    pres = config_applier._presentation_source(widget)
    fading = advance_decor_fade(pres, context.now_ts)
    captured = _capture_spectrum_family(widget, engine, context, mode_id="spectrum", frame_type=SpectrumFrame,
                                        extra_parameters=spectrum_decor_parameters(pres))
    if captured is not None and fading:
        captured[1]["_quick_mode_changed"] = True      # a fade in progress is a visible change
    return captured


def _capture_extruded_spectrum(
    widget: Any,
    engine: Any,
    context: _CaptureContext,
) -> tuple[ModeFrame, dict[str, Any]] | None:
    """Spectrum's capture under the Extruded identity, plus its presentation keys."""

    parameters = config_applier.extruded_spectrum_parameters(widget, context.now_ts)
    return _capture_spectrum_family(
        widget, engine, context, mode_id="extruded_spectrum", frame_type=ExtrudedSpectrumFrame,
        extra_parameters=parameters,
        animation_enabled=bool(parameters["extruded_spectrum_hue_drift"] > 0.0
                               and (parameters["extruded_spectrum_colouring"] != "Bar Colours"
                                    or (parameters["extruded_spectrum_rainbow_ghost"]
                                        and widget._spectrum_ghosting_enabled))),
    )


def _capture_shockwave_grid(
    widget: Any,
    engine: Any,
    context: _CaptureContext,
) -> tuple[ModeFrame, dict[str, Any]] | None:
    """Spectrum's capture under the Shockwave identity, plus the live onset events (admitted
    and aged by the mode's frame runtime on this tick's logical time) and its presentation keys."""

    controller = getattr(widget, "runtime_controller", None)
    if controller is None:
        raise RuntimeError("Shockwave Grid logical capture requires its runtime controller owner")
    runtime_type = _mode_frame_runtime_type("shockwave_grid")
    runtime = _resolve_current_mode_runtime(controller, "shockwave_grid", runtime_type)
    if runtime is None:
        return None
    getter = getattr(engine, "get_onset_events", None) if engine is not None else None
    onsets = getter(runtime.onset_serial) if callable(getter) else ()
    intensity = float(engine.get_musical_intensity())
    events = runtime.record_onsets(onsets=onsets, now_ts=context.now_ts, playing=context.playing,
                                   passage_intensity=intensity)
    if events is None:
        return None
    parameters = config_applier.shockwave_grid_parameters(widget, context.now_ts)
    swell_on = float(parameters["shockwave_grid_water_swell"]) > 0.0
    heard = {}
    if swell_on:
        from widgets.spotify_visualizer.neon_swell_runtime import light_path
        from widgets.spotify_visualizer.heard_music import music_drive_target

        loudness, voice, bands = 0.0, 0.0, (0.0, 0.0, 0.0)
        if context.playing:
            raw, loudness = engine.get_waveform_ribbon_body_bands(), float(engine.get_musical_level()[0])
            bands = (float(raw.bass), float(raw.mid), float(raw.high))
            voice = music_drive_target(engine.get_pre_agc_analysis_spectrum(), engine.get_analysis_fft_bins(), loudness)
        heard = {"now_ts": context.now_ts, "playing": context.playing, "intensity": intensity, "loudness": loudness,
                 "onsets": onsets, "voice": voice, "bands": bands, "path": light_path(parameters)}
    swell = runtime.advance_water_swell(enabled=swell_on, **heard)
    if swell is None:
        return None
    reaction_on = (bool(parameters["shockwave_grid_terrain_reaction_enabled"])
                   and float(parameters["shockwave_grid_terrain_reaction_strength"]) > 0.0)
    lanes_enabled = reaction_on and any(float(parameters[f"shockwave_grid_terrain_{part}"]) > 0.0
                                        for part in ("peaks", "pulses", "swell"))
    # Growth / Indents read only the passage's fixed-scale intensity and the onsets (the runtime's own step).
    forms_enabled = reaction_on and any(float(parameters[f"shockwave_grid_terrain_{part}"]) > 0.0
                                        for part in ("growth", "indents"))
    trace_enabled = (bool(parameters["shockwave_grid_terrain_reaction_enabled"])
                     and float(parameters["shockwave_grid_vertex_trace"]) > 0.0)
    sky_drifting = (bool(parameters["shockwave_grid_sky_enabled"])
                    and ((bool(parameters["shockwave_grid_volumetric_clouds"])
                          and float(parameters["shockwave_grid_cloud_drift"]) > 0.0)
                         or (bool(parameters["shockwave_grid_nebula_enabled"])
                             and float(parameters["shockwave_grid_nebula_drift"]) > 0.0)))
    reaction_enabled = lanes_enabled or forms_enabled or trace_enabled
    reaction_gain = 0.0
    reaction_spectrum = ()
    if lanes_enabled:
        loudness, presence = engine.get_musical_level()
        reaction_gain = passage_ramp(intensity, 0.15) * musical_weight(loudness, presence)
        reaction_spectrum = engine.get_pre_agc_analysis_spectrum()
    captured = _capture_spectrum_family(
        widget, engine, context, mode_id="shockwave_grid", frame_type=ShockwaveGridFrame,
        extra_parameters=parameters,
        # Waves move (and the grid may scroll, the swell drift) on Spectrum's animation clock.
        animation_enabled=(bool(events) or swell.moving or float(parameters["shockwave_grid_scroll"]) > 0.0
                           or float(parameters["shockwave_grid_idle"]) > 0.0
                           or (parameters["shockwave_grid_sun_enabled"]
                               and parameters["shockwave_grid_sun_orbit_enabled"]
                               and float(parameters["shockwave_grid_sun_orbit_speed"]) > 0.0)
                           or (parameters["shockwave_grid_sky_enabled"]
                               and parameters["shockwave_grid_volumetric_clouds"]
                               and float(parameters["shockwave_grid_cloud_drift"]) > 0.0)
                           or (parameters["shockwave_grid_sky_enabled"]
                               and parameters["shockwave_grid_nebula_enabled"]
                               and float(parameters["shockwave_grid_nebula_drift"]) > 0.0)
                           or (reaction_enabled and runtime.terrain_reaction_pending)),
        frame_fields={"events": events},
    )
    if captured is None:
        return None
    frame, extra = captured
    # The music drive (the voice: Vertex Trace's pace, the sky's drift) is read only while one of them runs.
    music_drive = 0.0
    if trace_enabled or sky_drifting:
        from widgets.spotify_visualizer.heard_music import music_drive_target

        target = 0.0
        if context.playing:
            spectrum = reaction_spectrum if lanes_enabled else engine.get_pre_agc_analysis_spectrum()
            target = music_drive_target(spectrum, engine.get_analysis_fft_bins(), engine.get_musical_level()[0])
        music_drive = runtime.advance_music_drive(target, now_ts=context.now_ts)
        if music_drive is None:
            return None
    sky_time = runtime.advance_sky_drift(frame.animation_time, music_drive)
    if sky_time is None:
        return None
    reaction = runtime.advance_terrain_reaction(
        reaction_spectrum, now_ts=context.now_ts, playing=context.playing,
        identity=(context.runtime_generation, context.engine_generation, context.activation_id),
        source_identity=(context.source_generation, context.source_activation_id),
        attack=float(parameters["shockwave_grid_terrain_growth_attack"]),
        release=float(parameters["shockwave_grid_terrain_growth_release"]),
        motion_speed=float(parameters["shockwave_grid_terrain_motion_speed"]),
        enabled=reaction_enabled,
        musical_gain=reaction_gain,
        forms=forms_enabled,
        trace=float(parameters["shockwave_grid_vertex_trace_length"]) if trace_enabled else 0.0,
        passage_intensity=intensity,
        music_drive=music_drive,
    )
    if reaction is None or controller.peek_logical_mode_state("shockwave_grid") is not runtime:
        return None
    extra["_quick_mode_changed"] = bool(extra.get("_quick_mode_changed", False) or reaction.changed or swell.moving)
    return replace(frame, terrain_bands=reaction.bands, terrain_phase=reaction.phase,
                   terrain_forms=reaction.forms, terrain_trace=reaction.trace, sky_drift_time=sky_time,
                   water_swell=swell), extra


def _capture_extruded_bubble(
    widget: Any,
    engine: Any,
    context: _CaptureContext,
) -> tuple[ModeFrame, dict[str, Any]] | None:
    """Advance Extruded Bubble's own simulation on this capture's logical time with the onsets published since
    its last serial and the passage intensity, and freeze its snapshot with the renderer parameters."""
    from widgets.spotify_visualizer.render_state import ExtrudedBubbleFrame, wake_record_bytes

    controller = getattr(widget, "runtime_controller", None)
    if controller is None:
        raise RuntimeError("Extruded Bubble logical capture requires its runtime controller owner")
    runtime_type = _mode_frame_runtime_type("extruded_bubble")
    runtime = _resolve_current_mode_runtime(controller, "extruded_bubble", runtime_type)
    if runtime is None:
        return None
    parameters = config_applier.extruded_bubble_parameters(widget, context.now_ts)
    getter = getattr(engine, "get_onset_events", None) if engine is not None else None
    onsets = getter(runtime.onset_serial) if callable(getter) else ()
    # EB's own fixed-scale body feed (see get_extruded_bubble_body_bands): 2D's feed pins
    # at its ceilings with the floor OFF and learns a drifting level with it ON.
    # The runtime derives passage from this same tuple for all EB audio Ranges.
    body_bands = (0.0, 0.0, 0.0)
    if engine is not None and context.playing:
        bands = engine.get_extruded_bubble_body_bands()
        body_bands = (float(bands.bass), float(bands.mid), float(bands.high))
    ramp_getter = getattr(engine, "is_reactivity_play_ramping", None) if engine is not None else None
    snapshot = runtime.advance(
        onsets=onsets, now_ts=context.now_ts, playing=context.playing,
        body_bands=body_bands,
        play_ramping=bool(ramp_getter()) if context.playing and callable(ramp_getter) else False,
        identity=(context.runtime_generation, context.engine_generation, context.activation_id),
        source_identity=(context.source_generation, context.source_activation_id),
        controls=runtime.controls_for(parameters), eye=runtime.eye_for(parameters, controller.framed_view),
    )
    if snapshot is None or controller.peek_logical_mode_state("extruded_bubble") is not runtime:
        return None
    extra = _base_extras(widget, "extruded_bubble", engine)
    extra.update(parameters)
    frame = ExtrudedBubbleFrame(
        bubbles=snapshot.bubbles, clusters=snapshot.clusters, time=snapshot.time, level=snapshot.level,
        flash=snapshot.flash, sustain=snapshot.sustain, drift=snapshot.drift,
        emission=snapshot.emission, stream=snapshot.stream, stream_speed=snapshot.stream_speed,
        travel=snapshot.travel, particle_travel=snapshot.particle_travel,
        microbubble_travel=snapshot.microbubble_travel, rays=snapshot.rays, shimmer=snapshot.shimmer,
        # The float32 records the renderer uploads, cast once here (as it cast them itself) rather than as a
        # thousands-long float tuple converted and checked at every boundary.
        motion_phase=snapshot.motion_phase, wakes=wake_record_bytes(snapshot.wakes), passage=snapshot.passage,
        chain_activity=snapshot.chain_activity, chain_drive=snapshot.chain_drive,
        drift_families=tuple(family.render_descriptor for family in snapshot.drift_families),
        drift_steps=snapshot.drift_steps, drift_knots=snapshot.drift_knots, lanterns=snapshot.lanterns,
        ice=snapshot.ice, ice_ways=snapshot.ice_ways, ice_joins=snapshot.ice_joins, ice_course=snapshot.ice_course, leans=snapshot.leans, dissolved=snapshot.dissolved, surface=snapshot.surface,
        parameters=_render_parameters({name: value for name, value in extra.items() if not name.startswith("_quick_")},
                                      memo=runtime.parameter_fields),
    )
    return frame, extra


def _capture_spectrum_family(
    widget: Any,
    engine: Any,
    context: _CaptureContext,
    *,
    mode_id: str,
    frame_type: type[SpectrumFrame],
    extra_parameters: Mapping[str, object] | None = None,
    animation_enabled: bool | None = None,
    frame_fields: Mapping[str, object] | None = None,
) -> tuple[ModeFrame, dict[str, Any]] | None:
    """One Spectrum-runtime capture for ``mode_id`` (Spectrum, or a mode that borrows its
    frame runtime through its descriptor)."""

    extra = _base_extras(widget, mode_id, engine)
    if extra_parameters:
        extra.update(extra_parameters)
    controller = getattr(widget, "runtime_controller", None)
    if controller is None:
        raise RuntimeError(
            "Spectrum logical capture requires its runtime controller owner"
        )
    SpectrumFrameRuntime = _mode_frame_runtime_type(mode_id)
    runtime = _resolve_current_mode_runtime(
        controller,
        mode_id,
        SpectrumFrameRuntime,
    )
    if runtime is None:
        return None
    if not isinstance(runtime, SpectrumFrameRuntime):
        raise TypeError("Spectrum logical mode state has the wrong type")
    _viewport_width, viewport_height = (
        controller.presentation_viewport_extent
    )
    source_bars = tuple(getattr(widget, "_display_bars", ()) or ())
    resolved = runtime.resolve(
        source_bars,
        bar_count=int(widget._bar_count),
        now_ts=context.now_ts,
        runtime_generation=context.runtime_generation,
        engine_generation=context.engine_generation,
        activation_id=context.activation_id,
        source_generation=context.source_generation,
        source_activation_id=context.source_activation_id,
        playing=context.playing,
        first_frame=context.first_frame,
        smoothing_enabled=bool(widget._spectrum_visual_smoothing_enabled),
        smoothing_strength=float(widget._spectrum_visual_smoothing),
        filter_kind='shared_display_radius' if mode_id == 'spectrum' else 'one_pole',
        display_motion_span_px=controller.display_motion_span_px if mode_id == 'spectrum' else None,
        extra_calm=float(widget._spectrum_extra_calm) if mode_id == 'spectrum' else 0.0,
        single_piece=bool(widget._spectrum_single_piece),
        segments=_spectrum_segment_count(viewport_height),
        viewport_height=viewport_height,
        ghosting_enabled=bool(widget._spectrum_ghosting_enabled),
        ghost_decay=float(widget._spectrum_ghost_decay),
        # Rainbow is presentation-owned.  The logical host intentionally does
        # not receive renderer styling, so drive Spectrum's existing animation
        # clock from the presentation snapshot already captured in ``extra``.
        animation_enabled=bool(
            extra["rainbow_enabled"]
            or extra["rainbow_per_bar"]
            or (extra["spectrum_rainbow_ghost"] and extra["spectrum_ghosting_enabled"])
        ) if animation_enabled is None else animation_enabled,
    )
    if resolved is None:
        if controller.peek_logical_mode_state(mode_id) is not runtime:
            return None
        raise RuntimeError("Spectrum logical state retired during capture")
    if controller.peek_logical_mode_state(mode_id) is not runtime:
        return None
    if is_viz_diagnostics_enabled():
        maybe_log_reactivity_boundary(
            widget,
            logger,
            now_ts=context.now_ts,
            mode=mode_id,
            playing=context.playing,
            source_ready=resolved.reactive_source_ready,
            runtime_generation=context.runtime_generation,
            engine_generation=context.engine_generation,
            engine_activation=context.activation_id,
            source_generation=context.source_generation,
            source_activation=context.source_activation_id,
            source_timestamp=context.source_timestamp,
            input_values=source_bars,
            resolved_values=resolved.bars,
        )
    from widgets.spotify_visualizer.spectrum_solid_hysteresis import (
        compute_spectrum_height_scale,
    )

    extra["spectrum_height_scale"] = compute_spectrum_height_scale(
        viewport_height
    )
    extra["_quick_resolved_bars"] = resolved.bars
    extra["_quick_spectrum_changed"] = resolved.changed
    return (
        frame_type(
            peaks=resolved.peaks,
            ghost_bars=resolved.ghost_bars,
            animation_time=resolved.animation_time,
            parameters=_render_parameters(
                {
                    name: value
                    for name, value in extra.items()
                    if not name.startswith("_quick_")
                }
            ),
            **dict(frame_fields or {}),
        ),
        extra,
    )


def _capture_oscilloscope(
    widget: Any,
    engine: Any,
    context: _CaptureContext,
) -> tuple[ModeFrame, dict[str, Any]] | None:
    """The newest audio as the live trace and its afterglow, the beam's reactions to onsets and
    loudness, and the body's renderer values (``visualizer_mode_settings``)."""
    extra = _base_extras(widget, "oscilloscope", engine)
    controller = getattr(widget, "runtime_controller", None)
    if controller is None:
        raise RuntimeError(
            "Oscilloscope logical capture requires its runtime controller owner"
        )
    OscilloscopeFrameRuntime = _mode_frame_runtime_type("oscilloscope")
    runtime = _resolve_current_mode_runtime(
        controller,
        "oscilloscope",
        OscilloscopeFrameRuntime,
    )
    if runtime is None:
        return None
    if not isinstance(runtime, OscilloscopeFrameRuntime):
        raise TypeError("Oscilloscope logical mode state has the wrong type")

    def engine_value(name: str, default: Any, *args: Any) -> Any:
        getter = getattr(engine, name, None) if engine is not None else None
        return getter(*args) if callable(getter) else default

    loudness, presence = engine_value("get_musical_level", (0.0, 0.0))
    resolved = runtime.resolve(
        history=engine_value("get_waveform_history", None),
        waveform=tuple(extra.get("waveform", ()) or ()),
        waveform_count=int(extra.get("waveform_count", 0) or 0),
        now_ts=context.now_ts,
        runtime_generation=context.runtime_generation,
        engine_generation=context.engine_generation,
        activation_id=context.activation_id,
        source_generation=context.source_generation,
        source_activation_id=context.source_activation_id,
        source_timestamp=context.source_timestamp,
        playing=context.playing,
        display=str(widget._osc_display),
        span_ms=float(widget._osc_span),
        gain=float(widget._osc_gain),
        delay_ms=float(widget._osc_delay),
        afterglow=float(widget._osc_afterglow),
        detail=float(widget._osc_detail),
        calm=float(widget._osc_calm),
        onsets=engine_value("get_onset_events", (), runtime.onset_serial),
        loudness=float(loudness),
        presence=float(presence),
        intensity=float(engine_value("get_musical_intensity", 0.0)),
        spectrum=engine_value("get_pre_agc_analysis_spectrum", ()),
        sample_rate=int(engine_value("get_waveform_history_rate", 48000)),
    )
    if resolved is None:
        if controller.peek_logical_mode_state("oscilloscope") is not runtime:
            return None
        raise RuntimeError("Oscilloscope logical state retired during capture")
    if controller.peek_logical_mode_state("oscilloscope") is not runtime:
        return None
    raw_energy = _energy_state(extra.get("energy_bands"))
    if is_viz_diagnostics_enabled():
        maybe_log_reactivity_boundary(
            widget,
            logger,
            now_ts=context.now_ts,
            mode="oscilloscope",
            playing=context.playing,
            source_ready=resolved.reactive_source_ready,
            runtime_generation=context.runtime_generation,
            engine_generation=context.engine_generation,
            engine_activation=context.activation_id,
            source_generation=context.source_generation,
            source_activation=context.source_activation_id,
            source_timestamp=context.source_timestamp,
            input_energy=raw_energy,
            resolved_energy=raw_energy,
            event_summary=f"flare={resolved.flare:.3f},drive={resolved.drive:.3f},tone={resolved.tone:.3f}",
        )
    # The traces travel in the mode frame; the shared waveform stays empty.
    extra["_quick_resolved_waveform"] = ()
    extra["_quick_resolved_waveform_count"] = 0
    extra["_quick_resolved_energy"] = raw_energy
    extra["_quick_mode_changed"] = resolved.changed
    parameters = config_applier.spec_mode_parameters(config_applier._presentation_source(widget), "oscilloscope")
    parameters["osc_display"] = str(widget._osc_display)
    return (
        OscilloscopeFrame(
            points=resolved.points,
            trace_alphas=resolved.trace_alphas,
            flare=resolved.flare,
            drive=resolved.drive,
            tone=resolved.tone,
            animation_time=resolved.animation_time,
            parameters=_render_parameters(parameters),
        ),
        extra,
    )


def _capture_bubble(
    widget: Any,
    engine: Any,
    _context: _CaptureContext,
) -> tuple[ModeFrame, dict[str, Any]] | None:
    extra = _base_extras(widget, "bubble", engine)
    extra.update(config_applier.spec_mode_parameters(config_applier._presentation_source(widget), "bubble"))
    # Tail history is a logical input also consumed by rendering; arrays/count
    # already come from the retained frame runtime below, never a second copy.
    extra["bubble_trail_strength"] = widget._bubble_trail_strength
    controller = getattr(widget, "runtime_controller", None)
    if controller is None:
        raise RuntimeError("Bubble logical capture requires its runtime controller")
    BubbleFrameRuntime = _mode_frame_runtime_type("bubble")
    runtime = _resolve_current_mode_runtime(
        controller,
        "bubble",
        BubbleFrameRuntime,
    )
    if runtime is None:
        return None
    if not isinstance(runtime, BubbleFrameRuntime):
        raise TypeError("Bubble logical mode state has the wrong type")
    resolved = runtime.latest
    if controller.peek_logical_mode_state("bubble") is not runtime:
        return None
    extra["_quick_protected_edges"] = resolved.protected_edges
    if resolved.engine_generation >= 0 and resolved.activation_id >= 0:
        extra["_quick_resolved_identity"] = (
            resolved.runtime_generation,
            resolved.engine_generation,
            resolved.activation_id,
            resolved.source_generation,
            resolved.source_activation_id,
            resolved.source_timestamp,
            resolved.simulation_timestamp,
            resolved.playing,
        )
    return (
        BubbleFrame(
            positions=resolved.positions,
            extras=resolved.extras,
            trails=resolved.trails,
            bubble_count=resolved.bubble_count,
            big_class_bits=resolved.big_class_bits,
            ambient_points=resolved.ambient_points,
            ambient_occluders=resolved.ambient_occluders,
            source_timestamp=resolved.source_timestamp,
            simulation_timestamp=resolved.simulation_timestamp,
            geometry_diagnostics=freeze_render_fields(
                dict(resolved.geometry_diagnostics)
            ),
            parameters=_render_parameters(
                {
                    name: value
                    for name, value in extra.items()
                    if not name.startswith("_quick_")
                },
            ),
            world_scale=resolved.world_scale,
        ),
        extra,
    )


def _capture_devcurve(
    widget: Any,
    engine: Any,
    _context: _CaptureContext,
) -> tuple[ModeFrame, dict[str, Any]] | None:
    extra = _base_extras(widget, "devcurve", engine)
    controller = getattr(widget, "runtime_controller", None)
    if controller is None:
        raise RuntimeError("DevCurve logical capture requires its runtime controller")
    DevCurveFrameRuntime = _mode_frame_runtime_type("devcurve")
    runtime = _resolve_current_mode_runtime(
        controller,
        "devcurve",
        DevCurveFrameRuntime,
    )
    if runtime is None:
        return None
    if not isinstance(runtime, DevCurveFrameRuntime):
        raise TypeError("DevCurve logical mode state has the wrong type")
    resolved = runtime.latest
    if controller.peek_logical_mode_state("devcurve") is not runtime:
        return None
    if not resolved.parameters:
        # A switch into this mode creates its runtime here, before the logical tick has stepped it once: ``latest``
        # is still the empty default, with none of the solver parameters the drawn frame is built from. Hold the
        # frame until the first step has resolved them (the next tick captures it); never draw or default one.
        return None
    extra["_quick_resolved_energy"] = resolved.energy
    extra["transient_energy"] = resolved.transient
    extra["_quick_mode_changed"] = resolved.changed
    if resolved.engine_generation >= 0 and resolved.activation_id >= 0:
        extra["_quick_resolved_identity"] = (
            resolved.runtime_generation,
            resolved.engine_generation,
            resolved.activation_id,
            resolved.source_generation,
            resolved.source_activation_id,
            resolved.source_timestamp,
            resolved.logical_timestamp,
            resolved.playing,
        )
    # DevCurve's solver parameters are authored-logical, but rainbow is a pure
    # presentation style owned by VisualizerPresentationState.  Do not read it
    # from the logical tick host (which intentionally never receives renderer
    # styling); merge the presentation-owned values only at immutable-frame
    # capture, matching the other Quick renderers' ownership boundary.
    renderer_parameters = dict(resolved.parameters)
    renderer_parameters["rainbow_enabled"] = bool(
        extra["rainbow_enabled"]
    )
    renderer_parameters["rainbow_speed"] = float(
        extra["rainbow_speed"]
    )
    return (
        DevCurveFrame(
            curves=resolved.curves,
            ghost_curves=resolved.ghost_curves,
            draw_order=resolved.draw_order,
            foreground_layer_id=resolved.foreground_layer_id,
            specular_slots=resolved.specular_slots,
            parameters=_render_parameters(renderer_parameters),
        ),
        extra,
    )


ModeCapture = Callable[
    [Any, Any, _CaptureContext],
    tuple[ModeFrame, dict[str, Any]] | None,
]

_BUILTIN_MODE_CAPTURE: dict[str, ModeCapture] = {
    "spectrum": _capture_spectrum,
    "extruded_spectrum": _capture_extruded_spectrum,
    "shockwave_grid": _capture_shockwave_grid,
    "extruded_bubble": _capture_extruded_bubble,
    "oscilloscope": _capture_oscilloscope,
    "bubble": _capture_bubble,
    "devcurve": _capture_devcurve,
}


def _mode_capture(mode_id: str) -> ModeCapture | None:
    """Resolve descriptor-owned capture lazily, retaining established callbacks."""
    capture = _BUILTIN_MODE_CAPTURE.get(mode_id)
    if capture is not None:
        return capture
    from importlib import import_module
    from core.settings.visualizer_mode_registry import get_visualizer_mode_descriptor

    descriptor = get_visualizer_mode_descriptor(mode_id)
    if not descriptor.capture_module or not descriptor.capture_factory:
        return None
    return getattr(import_module(descriptor.capture_module), descriptor.capture_factory)


def _common_style(widget: Any) -> dict[str, object]:
    # Renderer styling from the presentation owner; single_piece is authored-logical.
    pres = config_applier._presentation_source(widget)
    style: dict[str, object] = {
        "ghosting_enabled": bool(widget._spectrum_ghosting_enabled),
        "ghost_alpha": float(pres._spectrum_ghost_alpha),
        "ghost_decay": float(widget._spectrum_ghost_decay),
        "single_piece": bool(widget._spectrum_single_piece),
        "border_radius": float(pres._spectrum_border_radius),
        "bar_gap": float(pres._spectrum_bar_gap),
    }
    # Shared bar colours exist only for a mode that owns or borrows them (the descriptor's
    # shared_bar_appearance / shared_bar_profile_mode); Oscilloscope draws none.
    for key, attr in (("fill_color", "_bar_fill_color"), ("border_color", "_bar_border_color")):
        value = getattr(pres, attr, None)
        if value is not None:
            style[key] = value
    return style


_STYLE_MEMO = "_common_style_fields"


def _frozen_common_style(widget: Any):
    """The common style, frozen through the capture host's own ``FrozenFieldsMemo`` (one host, one capture thread, as
    the EB and Waveform frame runtimes keep theirs): the same result as freezing afresh, without refreezing the fields
    that did not change. A host that cannot keep one (a test double) freezes afresh."""
    values = _common_style(widget)
    memo = getattr(widget, _STYLE_MEMO, None)
    if not isinstance(memo, FrozenFieldsMemo):
        memo = FrozenFieldsMemo()
        try:
            setattr(widget, _STYLE_MEMO, memo)
        except (AttributeError, TypeError):
            return freeze_render_fields(values)
    return memo.freeze(values)


def capture_visualizer_logical_frame(
    widget: Any,
    *,
    now_ts: float,
    changed: bool,
    mode_reveal_ready: bool,
    present_frame: bool = True,
    protected_edges: Sequence[VisualizerProtectedEdge] = (),
) -> VisualizerLogicalFrame | None:
    """Copy one old-runtime step, or discard it after concurrent replacement."""

    mode_id = mode_capabilities.widget_mode_key(widget)
    capture = _mode_capture(mode_id)
    if capture is None:
        raise ValueError(f"unsupported visualizer mode: {mode_id}")

    engine = getattr(widget, "_engine", None)
    runtime_generation = coerce_identity(
        getattr(widget, "_runtime_generation", None)
    )
    engine_generation = _identity_from_engine(
        engine,
        "get_generation_id",
        getattr(widget, "_last_engine_generation_seen", None),
    )
    activation_id = _identity_from_engine(
        engine,
        "get_activation_id",
        getattr(widget, "_last_engine_activation_seen", None),
    )
    source_generation, source_activation, source_timestamp = _source_identity(
        widget,
        engine,
        mode_id,
    )
    context = _CaptureContext(
        now_ts=float(now_ts),
        runtime_generation=runtime_generation,
        engine_generation=engine_generation,
        activation_id=activation_id,
        source_generation=source_generation,
        source_activation_id=source_activation,
        source_timestamp=source_timestamp,
        playing=bool(getattr(widget, "_spotify_playing", False)),
        first_frame=not bool(getattr(widget, "_has_pushed_first_frame", False)),
    )
    captured = capture(widget, engine, context)
    if captured is None:
        return None
    # The first-frame edge ends with the first captured frame. Spectrum-family
    # visual smoothing snaps to source while ``first_frame`` holds, so a flag
    # nothing clears (the retired GL overlay push was its only writer) turned
    # the one-pole into a pass-through on every tick.
    widget._has_pushed_first_frame = True
    mode_state, extra = captured
    # Keep the complete frame identity on the same atomic capture snapshot.
    # Re-reading the live playback flag here allowed a pause/play edge to land
    # after mode resolution but before frame assembly, producing impossible
    # mixed frames (for example Spectrum bars resolved as playing while the
    # outer logical frame said paused).  Async-resolved modes may still replace
    # the complete identity below via _quick_resolved_identity.
    playing = context.playing
    logical_timestamp = float(now_ts)
    resolved_identity = extra.get("_quick_resolved_identity")
    if isinstance(resolved_identity, tuple) and len(resolved_identity) == 8:
        (
            raw_runtime_generation,
            raw_engine_generation,
            raw_activation_id,
            raw_source_generation,
            raw_source_activation,
            raw_source_timestamp,
            raw_logical_timestamp,
            raw_playing,
        ) = resolved_identity
        runtime_generation = coerce_identity(raw_runtime_generation)
        engine_generation = coerce_identity(raw_engine_generation)
        activation_id = coerce_identity(raw_activation_id)
        source_generation = coerce_identity(raw_source_generation)
        source_activation = coerce_identity(raw_source_activation)
        source_timestamp = (
            float(raw_source_timestamp or 0.0)
            if source_generation >= 0 and source_activation >= 0
            else None
        )
        logical_timestamp = float(raw_logical_timestamp)
        playing = bool(raw_playing)

    waveform = tuple(
        extra.get(
            "_quick_resolved_waveform",
            extra.get("waveform", ()) or (),
        )
    )
    waveform_count = int(
        extra.get(
            "_quick_resolved_waveform_count",
            extra.get("waveform_count", len(waveform)) or 0,
        )
    )
    common = VisualizerCommonState(
        bars=tuple(
            extra.get(
                "_quick_resolved_bars",
                getattr(widget, "_display_bars", ()) or (),
            )
        ),
        bar_count=int(widget._bar_count),
        waveform=waveform,
        waveform_count=waveform_count,
        energy=_energy_state(
            extra.get(
                "_quick_resolved_energy",
                extra.get("energy_bands"),
            )
        ),
        transient=_transient_state(extra.get("transient_energy")),
        style=_frozen_common_style(widget),
    )
    return VisualizerLogicalFrame(
        runtime_generation=runtime_generation,
        engine_generation=engine_generation,
        activation_id=activation_id,
        source_generation=source_generation,
        source_activation_id=source_activation,
        mode_id=mode_id,
        playing=playing,
        logical_timestamp=logical_timestamp,
        source_timestamp=source_timestamp,
        changed=bool(
            changed
            or extra.get("_quick_spectrum_changed", False)
            or extra.get("_quick_mode_changed", False)
        ),
        present_frame=bool(present_frame),
        mode_reveal_ready=bool(mode_reveal_ready and extra.get('_quick_mode_reveal_ready',True)),
        common=common,
        mode_state=mode_state,
        protected_edges=(
            tuple(protected_edges)
            + tuple(extra.get("_quick_protected_edges", ()) or ())
        ),
    )


__all__ = ["capture_visualizer_logical_frame"]
