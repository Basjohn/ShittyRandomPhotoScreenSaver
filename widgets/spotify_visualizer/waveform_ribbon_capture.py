"""Descriptor-owned logical capture; no GUI/renderer/audio authority."""
from core.settings.visualizer_mode_settings import require_mode_settings, control_runtime_attr
from widgets.spotify_visualizer import config_applier
from widgets.spotify_visualizer.logical_frame_capture import (
    _mode_frame_runtime_type, _resolve_current_mode_runtime, _base_extras)
from widgets.spotify_visualizer.render_state import WaveformRibbonFrame
from widgets.spotify_visualizer.view_orbit import apply_view_orbit_motion, view_camera_operated
from core.waveform_ribbon_view import card_span
from core.settings.waveform_ribbon_camera import auto_zoom

MODE='waveform_ribbon'
_CAMERA_KEYS=frozenset(control.key for control in require_mode_settings(MODE).body_controls
                       if control.bucket=='camera' or not control.bucket)
_VIEW_KEYS=('waveform_ribbon_turn','waveform_ribbon_tilt','waveform_ribbon_scene_scale',
            'waveform_ribbon_scene_pan_x','waveform_ribbon_scene_pan_y')
_READS=[None,None]   # (spec, (reads, configuration keys, camera keys)), per spec object


def _reads(spec):
    """Each control's (key, read from the logical host, runtime attribute), and the configuration and camera key
    lists, all in the spec's order (every dict built from them keeps the order the per-tick comprehensions had). One
    resolve per spec object: control_runtime_attr is pure in the control, and the spec is immutable registry data."""
    if _READS[0] is not spec:
        controls=tuple(spec.body_controls)
        _READS[1]=(tuple((control.key,bool(control.logical),control_runtime_attr(control)) for control in controls),
                   tuple(control.key for control in controls if control.key not in _CAMERA_KEYS),
                   tuple(control.key for control in controls if control.key.startswith('waveform_ribbon_camera_')
                         or control.key in _VIEW_KEYS))
        _READS[0]=spec
    return _READS[1]


def capture_waveform_ribbon(widget,engine,context):
    controller=widget.runtime_controller
    runtime=_resolve_current_mode_runtime(controller,MODE,_mode_frame_runtime_type(MODE))
    if runtime is None:return None
    pres=config_applier._presentation_source(widget)
    reads,configuration_keys,camera_keys=_reads(require_mode_settings(MODE))
    # The two hosts' settings epochs (read first, so a write that lands mid-read is seen at the next tick): while
    # neither moved, no stored control was replaced, so the values read and the configuration compiled from them
    # are the ones of the last tick (a host that keeps no epoch is read in full every tick).
    epochs=(config_applier.settings_epoch(widget),config_applier.settings_epoch(pres))
    cached=runtime.settings_read
    if None not in epochs and cached is not None and cached[0]==epochs:
        values,configuration=cached[1],cached[2]
    else:
        values={key:getattr(widget if logical else pres,attr) for key,logical,attr in reads}
        configuration=runtime.configure({key:values[key] for key in configuration_keys})
        if configuration is None:return None
        runtime.settings_read=None if None in epochs else (epochs,values,configuration)
    onsets=engine.get_onset_events(runtime.onset_serial) if engine is not None else ()
    bands=(0.,0.,0.);intensity=loudness=presence=0.;ramping=False
    if engine is not None and context.playing:
        raw=engine.get_waveform_ribbon_body_bands()
        bands=(float(raw.bass),float(raw.mid),float(raw.high))
        intensity=float(engine.get_musical_intensity())
        loudness,presence=engine.get_musical_level()
        ramp_getter=getattr(engine,'is_reactivity_play_ramping',None)      # a preview's engine has no start ramp
        ramping=callable(ramp_getter) and bool(ramp_getter())
    # The renderer needs the resolved immutable scene and compact view parameters, not the complete authoring matrix.
    camera={key:values[key] for key in camera_keys}
    camera=apply_view_orbit_motion(pres,MODE,camera,context.now_ts,runtime.camera_admission)
    # Configuration only (as Bubble reads it): the part of the scene axis this card's camera shows, so Travelling
    # Pulse swells are born at its edge (core.waveform_ribbon_dynamics.VIEW_MARGIN). The drawn card's framed view: the
    # renderer's own camera inputs (N0.4); cached per camera/view.
    view_span=card_span(camera,controller.framed_view)
    snapshot=runtime.advance(onsets=onsets,now_ts=context.now_ts,playing=context.playing,
        identity=(context.runtime_generation,context.engine_generation,context.activation_id),
        source_identity=(context.source_generation,context.source_activation_id),controls=configuration.controls,
        body_bands=bands,intensity=intensity,loudness=loudness,presence=presence,
        auto_zoom=auto_zoom(values),zoom_hold=view_camera_operated(pres,MODE),
        view_span=view_span,play_ramping=ramping)
    if snapshot is None or controller.peek_logical_mode_state(MODE) is not runtime:return None
    frame=WaveformRibbonFrame(snapshot.packet,configuration.scene(snapshot),snapshot.time,snapshot.travel,
        snapshot.rotation_angle,snapshot.rotation_speed,snapshot.drives,snapshot.realized,
        ready=snapshot.ready,particles=snapshot.particles,particle_origin=snapshot.particle_origin,
        particle_serial=snapshot.particle_serial,passage=snapshot.passage,parameters=runtime.parameter_fields.freeze({**camera,'scene3d_vrs':bool(pres._scene3d_vrs)}),
        strands=snapshot.strands,strand_origin=snapshot.strand_origin,zoom=snapshot.zoom,truck=snapshot.truck,pulse=snapshot.pulse,
        beads=snapshot.beads,smoke=snapshot.smoke,
        framed_view=() if controller.framed_view is None else tuple(controller.framed_view))
    extra=_base_extras(widget,MODE,engine)
    extra['_quick_mode_changed']=True
    extra['_quick_mode_reveal_ready']=snapshot.ready
    return frame,extra
