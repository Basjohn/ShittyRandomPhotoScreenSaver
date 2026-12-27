"""Waveform's pass values, as the native route draws them: every pass's block members of a logical frame (its plan's
owners, ``rendering.quick.scene3d.waveform_plan``), the packs in the scene's order and the framed camera."""
from __future__ import annotations
from functools import lru_cache

from core.waveform_ribbon_view import physical_view  # noqa: F401  the camera owner; re-exported for its consumers

#: The ribbons' history capacity the renderer draws with (``_draw``'s ``capacity``).
HISTORY_CAPACITY=256
#: The Python scene's pack order of a frame (``WaveformScene._render_packet``): the yielding floor, the field, each
#: camera's medium and volume, the reflection's sky, light, strays and sparks, then the scene's sky, floor (pre-pass
#: first), ribbon body and light, strays and sparks. Each name is a pass id (``waveform_shader_files.PASS_FILES``) but
#: ``ribbon_body``, the body draw of the ``ribbon`` pass's members.
PYTHON_PACK_ORDER=("give_section","give_blur","field","medium","integrate","medium_mirror","integrate_mirror",
                   "sky_mirror","ribbon_mirror","strays_mirror","bursts_mirror","sky","floor_prepass","floor",
                   "ribbon_body","ribbon","strays","bursts")


def pass_layout(name):
    """The Python block layout a pass (a ``PYTHON_PACK_ORDER`` name) is packed with."""
    from rendering.gl_programs.fog_volume import FOG_VOLUME_BLOCK
    from rendering.gl_programs.ribbon import RIBBON_BLOCK, RIBBON_COHORT_STRAY_BLOCK
    from rendering.gl_programs.ribbon_bursts import BURSTS_BLOCK
    from rendering.gl_programs.waveform_atmosphere import FIELD_BLOCK, MEDIUM_BLOCK, SKY_BLOCK
    from rendering.gl_programs.waveform_floor_give import FLOOR_GIVE_BLUR_BLOCK, FLOOR_GIVE_SECTION_BLOCK
    from rendering.gl_programs.waveform_ribbon import FLOOR_BLOCK
    layouts={"give_section":FLOOR_GIVE_SECTION_BLOCK,"give_blur":FLOOR_GIVE_BLUR_BLOCK,"field":FIELD_BLOCK,
             "medium":MEDIUM_BLOCK,"integrate":FOG_VOLUME_BLOCK,"sky":SKY_BLOCK,"ribbon":RIBBON_BLOCK,
             "strays":RIBBON_COHORT_STRAY_BLOCK,"bursts":BURSTS_BLOCK,"floor":FLOOR_BLOCK}
    return layouts[name.replace("_mirror","").replace("_prepass","").replace("ribbon_body","ribbon")]


def named_packs(packs,variant):
    """The Python scene's packs of one frame (``(layout name, bytes)`` in pack order, its scene target's aside) by pass
    name (``PYTHON_PACK_ORDER``), for the program ``variant`` it drew (``native_route.waveform_variant``: the mist, the
    strays, the sparks, the yielding floor, the pre-pass); None when they are not that variant's sequence (the ribbons'
    and strays' packs are left out of a frame with no drawn range)."""
    fog,strays,sparks,give,prepass=(bool(v) for v in tuple(variant)[:5])
    stage={"give_section":give,"give_blur":give,"field":fog,"medium":fog,"integrate":fog,"medium_mirror":fog,
           "integrate_mirror":fog,"sky_mirror":fog,"sky":fog,"strays_mirror":strays,"strays":strays,
           "bursts_mirror":sparks,"bursts":sparks,"floor_prepass":prepass}
    named,at={},0
    for name in PYTHON_PACK_ORDER:
        if at<len(packs) and stage.get(name,True) and packs[at][0]==pass_layout(name).name:
            named[name]=bytes(packs[at][1]);at+=1
    return named if at==len(packs) else None


def python_packs(passes):
    """The packs ``passes`` (``waveform_pass_values``'s) stand for, in the Python scene's order: (name, bytes). The
    body draw leaves the light's Pulse Rim members unset (it reads none)."""
    from rendering.gl_programs.portable import pack_block
    packs=[]
    for name in PYTHON_PACK_ORDER:
        key="ribbon" if name=="ribbon_body" else name
        if key not in passes:continue
        values=passes[key]
        if name=="ribbon_body":values={**values,"uPulseRim":(0.,0.,0.,0.),"uPulseRimShape":(0.,0.)}
        packs.append((name,pack_block(pass_layout(name),values)))
    return packs


def waveform_camera(state):
    """(view, projection, eye, lens) of a Waveform frame: its framed view's camera
    (``framed_view_camera.waveform_ribbon_camera``, the renderer's own ``physical_view``), or None before a card is
    drawn (no framed view)."""
    if not state.framed_view:return None
    return _camera_of(state.parameters.entries,tuple(state.framed_view),state.zoom,state.truck)


@lru_cache(maxsize=4)                                        # a card on each of four displays
def _camera_of(fields,framed_view,zoom,truck):
    """One camera's matrices: its picture asks for them twice, and a camera that holds with every picture."""
    from core.framed_view import FramedView
    from widgets.spotify_visualizer.framed_view_camera import waveform_ribbon_camera
    camera=waveform_ribbon_camera(dict(fields),FramedView(*framed_view),zoom=zoom,truck=truck)
    for matrix in camera[:3]:matrix.setflags(write=False)
    return camera


def waveform_pass_values(state,size,*,camera=None,values=None):
    """Every pass's block members (unprefixed, by pass id: ``waveform_shader_files.PASS_FILES``) of a Waveform logical
    frame drawn at ``size`` (the card's device pixels), the very values the Python scene draws with (N5.4: its plan's
    owners, ``rendering.quick.scene3d.waveform_plan``), and the draws' counts: ``(passes, counts)``. ``camera``: the
    frame's (``waveform_camera``'s when None); ``values``: a ``RibbonValues`` to keep its per-packet caches across
    frames. Only the stages the recipe draws are present: the yielding floor, the fog (field, media, volumes, skies),
    the strays, the event sparks and the floor's pre-pass."""
    import numpy as np
    from core.ribbon_style import RibbonSparks
    from core.waveform_ribbon_beads import STRIDE as BEAD_STRIDE
    from core.waveform_ribbon_scene import FLOOR_CONTACT
    from rendering.gl_programs.mist import FOG_OFF
    from rendering.quick.scene3d.ribbon_values import RibbonValues, STRAY_SEGMENTS, _sweep_axis, burst_values
    from rendering.quick.scene3d.waveform_values import (colour_grade, field_values, floor_give_values,
                                                         fog_volume_values, pulse_rim_values)
    from rendering.quick.scene3d.waveform_plan import (field_receiver_values, floor_light_pass, floor_prepass,
                                                       floor_values, fog_focus, fog_grid, frame_geometry,
                                                       history_mist, history_mvp, medium_values, reflection_size, ribbons_drawn_out,
                                                       shadow_values, sky_values, smoke_values)
    if camera is None:camera=waveform_camera(state)
    if camera is None:raise ValueError('a Waveform frame without a framed view has no camera')
    view,projection,eye,lens=camera
    values=values if values is not None else RibbonValues()
    recipe,packet,now=state.scene,state.packet,state.time
    size=(int(size[0]),int(size[1]))
    fog=recipe.fog
    fogged,giving=fog is not None,recipe.floor.give>0.
    rim=recipe.pulse_rim>0. and bool(state.pulse)
    grade=colour_grade(recipe,state.passage)
    side=-1. if recipe.flow.direction<0. else 1.
    passes,counts={},{}
    give=None
    if giving:
        passes['give_section'],passes['give_blur'],give=floor_give_values(
            packet,translation=(recipe.flow.head_x-state.travel,0.,0.),floor=recipe.floor,contact=FLOOR_CONTACT,
            camber=recipe.material.cross_curve,side=side)
        counts['give_samples']=int(recipe.floor.give_span[2])
    frame=frame_geometry(packet,capacity=HISTORY_CAPACITY,now=now,travel=state.travel,recipe=recipe,size=size,
                         view=view,projection=projection,grade=grade,
                         pulse_rim=pulse_rim_values(recipe.pulse_rim) if rim else None,floor_give=give)
    mirrored_size=reflection_size(size,recipe.floor)
    receivers={'':dict(FOG_OFF),'_mirror':dict(FOG_OFF)}
    if fogged:
        passes['field']=field_values(packet,translation=frame.scroll[:3,3],span=fog.field_span,grade=grade,side=side)
        counts['field_samples']=int(fog.field_span[2])
        medium=medium_values(recipe,now=now,origin=frame.continuation_origin,count=frame.continuation_count,
                             mirror=frame.mirror,grade=grade,away=frame.away)
        for name,camera_view,cell,slices in (('',view,fog.cell,fog.slices),
                                             ('_mirror',frame.mirrored,fog.reflection_cell,fog.reflection_slices)):
            grid=fog_grid(size,cell,slices)
            dispatch,receivers[name]=fog_volume_values(view=camera_view,lens=lens,depth_range=fog.depth_range,
                                                       grid=grid,focus_depth=fog_focus(camera_view))
            passes['medium'+name]={**medium,**dispatch}
            passes['integrate'+name]=dict(dispatch)
            passes['sky'+name]=sky_values(receivers[name],backdrop=recipe.environment.backdrop,
                                          reflection=bool(name),size=mirrored_size if name else size)
            counts['fog_grid'+name]=grid
    draws={'':{**frame.draw,'mist':history_mist({**frame.draw['mist'],**receivers['']},frame.mirror)},
           '_mirror':{**frame.draw,'mist':history_mist({**frame.draw['mist'],**receivers['_mirror']},frame.mirror),
                      'view':tuple(frame.reflected_view.flatten(order='F')),'viewport':mirrored_size}}
    for name,mvp in (('',frame.ribbon_mvp),('_mirror',frame.reflected_mvp)):
        draw=draws[name]
        found=values.ribbon(packet,mvp,shading='light',**draw)
        if found is not None:
            passes['ribbon'+name],counts['ribbon_vertices']=found
            way=recipe.key.direction
            found[0].update(uKey=tuple(recipe.key.light),uKeyWay=(side*way[0],*way[1:]))
            # Drawn out into columns, cloth is light like any ribbon. Light Pools' picture shares these values: its lamps
            # are cells of light many strands wide, where a weave could not be seen.
            if name and ribbons_drawn_out(recipe):found[0]['uWeave']=(0.,*found[0]['uWeave'][1:])
        if recipe.strays is not None:
            stray=values.sparks(packet,mvp,RibbonSparks(),now,draw['mist'],draw['mist_frame'],draw['grade'],
                                recipe.material,_sweep_axis(draw['sweep_axis']),draw['floor'],recipe.strays,
                                state.strands,state.strand_origin,draw['continuation'],draw['floor_give'],
                                draw['viewport'])
            if stray is not None:
                passes['strays'+name]=stray[0]
                counts['strays_vertices']=stray[2]*recipe.strays.per_knot*STRAY_SEGMENTS*6
        if recipe.sparks is not None and state.particles:
            matrix=(np.asarray(frame.mvp,float).reshape(4,4,order='F') if not name
                    else projection@frame.mirrored)
            passes['bursts'+name]=burst_values(mvp=tuple(history_mvp(matrix,frame.mirror).flatten(order='F')),
                                               now=now-state.particle_origin,viewport=draw['viewport'],
                                               mist=draw['mist'],grade=draw['grade'])
    if state.beads:
        look=recipe.bead
        def own(colour):return (*colour,1.) if colour is not None else (0.,0.,0.,0.)
        # The records stand on the history axis, so the eyes do too: the camera's, and its mirror in the floor.
        eye_x=float(eye[0])*side
        for name,camera_view,height in (('beads',view,float(eye[1])),
                                        ('bead_glow_mirror',frame.mirrored,-float(eye[1]))):
            draw=draws['_mirror' if name=='bead_glow_mirror' else '']
            mvp=tuple(history_mvp(projection@camera_view,frame.mirror).flatten(order='F'))
            passes[name]={**burst_values(mvp=mvp,now=0.,viewport=draw['viewport'],mist=draw['mist'],
                                         grade=draw['grade']),
                          'uEye':(eye_x,height,float(eye[2])),
                          'uBeadLook':(look.glow,look.glow_reactivity,look.clarity,0.),
                          'uBeadColour':own(look.colour),'uBeadGlowColour':own(look.glow_colour),
                          'uBackdrop':tuple(recipe.environment.backdrop)}
            del passes[name]['uNow']
        passes['bead_glow']=passes['beads']
        counts['beads_instances']=len(state.beads)//(4*BEAD_STRIDE)
    if state.smoke is not None and recipe.smoke is not None:
        source,air,look=smoke_values(recipe,state.smoke,eye=eye,side=side)
        cloth=field_values(packet,translation=frame.scroll[:3,3],span=recipe.fog.field_span if fogged else (-1.,1.,2),grade=grade,side=side)
        passes['smoke_source']={**{k:v for k,v in cloth.items() if k!='uFieldSpan'},**source}
        passes['smoke_carry']=air
        for name,camera_view,height in (('smoke',view,float(eye[1])),('smoke_mirror',frame.mirrored,-float(eye[1]))):
            draw=draws['_mirror' if name=='smoke_mirror' else '']
            mvp=tuple(history_mvp(projection@camera_view,frame.mirror).flatten(order='F'))
            passes[name]={**burst_values(mvp=mvp,now=0.,viewport=draw['viewport'],mist=draw['mist'],grade=draw['grade']),
                          'uEye':(float(eye[0])*side,height,float(eye[2])),**look}
            del passes[name]['uNow']
    counts['ribbon_instances']=packet.instances
    passes['floor']=floor_values(recipe,mvp=frame.mvp,eye=eye,view=view,size=size,lit=fogged,give_span=give,
                                 field=field_receiver_values(recipe,origin=frame.continuation_origin,
                                                             count=frame.continuation_count,mirror=frame.mirror,
                                                             grade=grade) if fogged else None,
                                 fog_uniforms=receivers[''] if fogged else None,beads=state.beads,now=now)
    if frame.casting is not None and 'ribbon' in passes:
        light,shadow=shadow_values(recipe,frame.casting)
        passes['floor'].update(light)
        # The ribbons' own members, seen from the light.
        passes['ribbon_shadow']={**passes['ribbon'],**light,**shadow}
    prepass=floor_light_pass(size,recipe,state.beads)[1]
    if prepass is not None:
        passes['floor_prepass']=floor_prepass(passes['floor'],prepass)
    counts['reflection_size']=mirrored_size
    counts['prepass_size']=prepass
    return passes,counts
