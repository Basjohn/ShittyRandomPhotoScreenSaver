"""Concrete Rain's logical capture (the descriptor's ``capture_module``)."""
from __future__ import annotations

from typing import Any

from widgets.spotify_visualizer import config_applier
from widgets.spotify_visualizer.concrete_rain_frame_runtime import flare_levels
from widgets.spotify_visualizer.heard_music import music_drive_target
from widgets.spotify_visualizer.logical_frame_capture import (
    _base_extras, _mode_frame_runtime_type, _resolve_current_mode_runtime)
from widgets.spotify_visualizer.render_state import ConcreteRainFrame

MODE = "concrete_rain"


def capture_concrete_rain(widget: Any, engine: Any, context: Any):
    """One step of the mode's weather on this capture's time, frozen with the renderer's parameters."""
    controller = widget.runtime_controller
    runtime = _resolve_current_mode_runtime(controller, MODE, _mode_frame_runtime_type(MODE))
    if runtime is None:
        return None
    parameters = config_applier.concrete_rain_parameters(widget, context.now_ts, runtime.camera_admission)
    bands, intensity, level, voice, spectrum, bins = (0.0, 0.0, 0.0), 0.0, 0.0, 0.0, (), 0
    if engine is not None and context.playing:
        raw = engine.get_waveform_ribbon_body_bands()
        bands, intensity = (float(raw.bass), float(raw.mid), float(raw.high)), float(engine.get_musical_intensity())
        level = float(engine.get_musical_level()[0])
        spectrum, bins = engine.get_pre_agc_analysis_spectrum(), engine.get_analysis_fft_bins()
        voice = music_drive_target(spectrum, bins, level)
    snapshot = runtime.advance(
        onsets=engine.get_onset_events(runtime.onset_serial) if engine is not None else (), now_ts=context.now_ts,
        playing=context.playing, identity=(context.runtime_generation, context.engine_generation, context.activation_id),
        source_identity=(context.source_generation, context.source_activation_id), intensity=intensity, level=level, body_bands=bands,
        voice=voice, tops=flare_levels(spectrum, bins), street=str(parameters["concrete_rain_street"]))
    if snapshot is None or controller.peek_logical_mode_state(MODE) is not runtime:
        return None
    extra = _base_extras(widget, MODE, engine)
    extra["_quick_mode_changed"] = True
    return ConcreteRainFrame(**{name: getattr(snapshot, name) for name in snapshot.__slots__},
                             parameters=runtime.parameter_fields.freeze(parameters)), extra


__all__ = ["capture_concrete_rain"]
