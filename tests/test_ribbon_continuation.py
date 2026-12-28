"""C2 joins, view-independent world field and conservative physical frustum culling."""
from dataclasses import replace
import numpy as np
import pytest
from core.ribbon_continuation import (_jet_arithmetic,_prepare_jet,anchors,endpoint_jet,continued_values,cloth_points,
                                      cloth_values,frustum_axial_span)
from core.ribbon_ring import RibbonRing
from core.waveform_ribbon_scene import SPEC,FLOOR_CONTACT,Recipe,VIEW_SLOPE
from rendering.quick.visualizer.implementations.waveform_ribbon import physical_view
from tests.test_waveform_ribbon_camera import camera


def packet_and_knots():
    ring=RibbonRing(1,colours=[(.1,.5,.9,1.)])
    for i in range(32):
        ring.append(i/6,[(i*.25,2.+np.sin(i*.25),.5*np.cos(i*.2))], [.5+.1*np.sin(i*.15)],twists=.1*i)
    packet=ring.packet();path=np.frombuffer(packet.payload,np.float32).reshape(-1,4)
    count,start,capacity=int(path[0,0]),int(path[1,1]),int(path[1,2])
    return packet,path[4:].reshape(-1,5,4)[(start+np.arange(count))%capacity].astype(float)


@pytest.mark.parametrize('before',(True,False))
def test_continuation_matches_actual_cloth_value_slope_and_curvature(before):
    _,knots=packet_and_knots()
    origin,value,first,second,reach=endpoint_jet(knots,before)
    direction=-1 if before else 1;step=1e-4
    values=continued_values(knots,origin+direction*step*np.arange(4),before)
    np.testing.assert_allclose(values[0],value,atol=1e-12)
    np.testing.assert_allclose(direction*(-11*values[0]+18*values[1]-9*values[2]+2*values[3])/(6*step),first,atol=2e-6)
    np.testing.assert_allclose((2*values[0]-5*values[1]+4*values[2]-values[3])/step**2,second,atol=2e-5)
    inside=cloth_values(knots,origin-direction*step*np.arange(4))
    np.testing.assert_allclose(inside[0],value,atol=1e-12)
    np.testing.assert_allclose(-direction*(-11*inside[0]+18*inside[1]-9*inside[2]+2*inside[3])/(6*step),first,atol=2e-6)
    np.testing.assert_allclose((2*inside[0]-5*inside[1]+4*inside[2]-inside[3])/step**2,second,atol=2e-5)
    distant=continued_values(knots,np.linspace(origin,origin+direction*10000,10000),before)
    assert np.isfinite(distant).all() and (distant[:,2]>0).all()


@pytest.mark.parametrize('before',(True,False))
def test_a_wave_goes_on_at_its_own_number_and_never_as_a_row_of_copies(before):
    """At one number for every ribbon they all ended in the same small locked zigzag; at its own, the last wave stood
    there over and over, each pinched where it swings toward a turned camera (operator, 22 Dec, twice)."""
    wave,x=.45,np.arange(64)*.2
    def path(x):return np.stack((2.*np.sin(wave*x+.7),1.5*np.cos(wave*x+.7)),-1)
    knots=np.zeros((64,5,4));knots[:,0,0],knots[:,0,3]=x,.5
    knots[:,0,1:3]=path(x)*3./(2.+np.cos(.2*wave))                        # the controls whose B-spline is the wave
    beyond=np.linspace(0.,120.,2400);xs=x[0]-beyond if before else x[-1]+beyond
    values=cloth_values(knots,xs,phase=.3,wave=wave)[:,:2]
    near=beyond<2.5
    np.testing.assert_allclose(values[near],path(xs[near]),atol=.12)          # it leaves the history as the wave it was
    assert np.abs(cloth_values(knots,xs,phase=.3)[near,:2]-path(xs[near])).max()>.3       # at another number it would not
    assert (np.abs(values)<=np.array((2.,1.5))+.02).all()                                      # and it never grows past it
    level=values[:,0];top=np.flatnonzero((level[1:-1]>level[:-2])&(level[1:-1]>=level[2:]))+1
    apart=np.diff(beyond[top])*wave/(2*np.pi)
    assert len(top)>5 and np.ptp(level[top])>.6 and np.ptp(apart)>.1 and .95<apart.min()<apart.max()<1.6
    far=beyond>60.
    assert np.ptp(values[far,1])<.4*np.ptp(values[beyond<14.,1])


def test_each_ribbon_goes_on_with_its_own_wave():
    from core.waveform_ribbon_dynamics import Gather,LONGEST_CARRIED_WAVE,WaveformDynamics,continuation_waves
    from tests.test_waveform_ribbon_dynamics import controls
    chosen=controls()
    waves=continuation_waves(chosen);rates=[abs(card['rate']) for card in chosen.cards]
    assert len(set(waves))>1 and np.argsort(waves).tolist()==np.argsort(rates).tolist()
    still=replace(chosen,cards=tuple({**card,'rate':0.} for card in chosen.cards))
    assert continuation_waves(still)==pytest.approx((2*np.pi/LONGEST_CARRIED_WAVE,)*len(waves))
    folded=Gather(amount=.8,spacing=5.)
    assert continuation_waves(replace(chosen,gather=folded))==pytest.approx(np.maximum(waves,2*np.pi/5.))
    assert continuation_waves(replace(chosen,gather=replace(folded,amount=0.)))==waves
    model=WaveformDynamics(chosen)
    while not model.ready:model.advance(1/90,bands=(0.,0.,0.),intensity=0.,presence=1.)
    packet=model.snapshot().packet
    path=np.frombuffer(packet.payload,np.float32).reshape(packet.instances,-1,4)
    np.testing.assert_allclose(path[:,3,3],waves,rtol=1e-6)


def test_continuation_phase_survives_packet_coordinate_rebase():
    _,knots=packet_and_knots();rebased=knots.copy();rebased[:,0,0]-=128.
    xs=np.linspace(-200.,200.,1000)
    np.testing.assert_allclose(cloth_values(knots,xs),cloth_values(rebased,xs-128.),atol=1e-11)


@pytest.mark.parametrize('aspect',(.2,1.5,12.))
def test_frustum_culling_contains_every_visible_fixed_world_point(aspect):
    transverse=((0.,9.),(-8.,8.))
    points=np.array([(x,y,z,1.) for x in np.linspace(-400,400,81) for y in (0.,4.,9.) for z in (-8.,0.,8.)])
    for turn in (-1.,-.5,0.,.5,1.):
        view,matrix,_,_=physical_view(camera(turn=turn,scene_scale=.25),aspect)
        mvp=matrix@view;low,high=frustum_axial_span(mvp,transverse)
        clip=points@mvp.T
        visible=(clip[:,3]>0)&(np.abs(clip[:,:3])<=clip[:,3,None]+1e-9).all(1)
        assert ((points[visible,0]>=low-1e-8)&(points[visible,0]<=high+1e-8)).all()


@pytest.mark.qt
def test_native_continuation_vertices_and_atmosphere_share_one_world_field(qt_app):
    from OpenGL import GL as gl
    from tools.gl_error_policy import disable_per_call_gl_error_checking
    disable_per_call_gl_error_checking()
    from tools.gl_reference.offscreen_target import OffscreenRenderTarget
    from tools.gl_reference.ribbon import RibbonPrimitive
    from tools.gl_reference.waveform_field import WaveformField
    from rendering.quick.scene3d.waveform_values import colour_grade
    from core.ribbon_geometry import BOW_STRIPS
    from rendering.gl_programs.ribbon import RIBBON_CONTINUOUS_VERTEX,RIBBON_FRAGMENT
    from core.ribbon_style import RibbonMaterial
    packet,knots=packet_and_knots();target=OffscreenRenderTarget(80,60);primitive=RibbonPrimitive();gpu=WaveformField()
    # Capture the real extension draw's world positions without replacing surface calculations.
    source=RIBBON_CONTINUOUS_VERTEX.replace('void main() {','void ribbonMain() {',1)+'''
layout(std430,binding=1) buffer Captured { vec4 captured[]; };
void main(){ribbonMain();if(drawnContinuation.w>0.0)captured[drawnVertex]=vec4(vWorld,1);}
'''
    # One draw holds the body and both extensions (N5.4); the +x extension's vertices are captured by their index in
    # the extension's strip.
    segments=256;vertices=segments*6*BOW_STRIPS;buffer=0;distance_buffer=0
    try:
        primitive.resources.program('diagnostic_continuous',source,RIBBON_FRAGMENT)
        buffer=int(np.asarray(gl.glGenBuffers(1)).reshape(-1)[0]);gl.glBindBuffer(gl.GL_SHADER_STORAGE_BUFFER,buffer)
        gl.glBufferData(gl.GL_SHADER_STORAGE_BUFFER,vertices*16,None,gl.GL_STREAM_READ)
        gl.glBindBufferBase(gl.GL_SHADER_STORAGE_BUFFER,1,buffer)
        gl.glEnable(gl.GL_RASTERIZER_DISCARD)
        matrix=tuple(np.identity(4).flatten(order='F'));age=(10.,0.,100.,0.)
        recipe=Recipe();fog=recipe.fog
        with primitive.packet_scope(packet):
            primitive.draw(packet,matrix,material=RibbonMaterial(cross_curve=1.),sweep_axis=(1.,0.,0.),
                           floor=FLOOR_CONTACT,continuation=(float(packet.world_origin[0]+knots[0,0,0]),200.,segments))
            gl.glMemoryBarrier(gl.GL_BUFFER_UPDATE_BARRIER_BIT)
            gl.glBindBuffer(gl.GL_SHADER_STORAGE_BUFFER,buffer)
            points=np.frombuffer(gl.glGetBufferSubData(gl.GL_SHADER_STORAGE_BUFFER,0,vertices*16),np.float32).reshape(-1,4)[:,:3]
            points+=np.asarray(packet.world_origin)
            gpu.update(packet,translation=(0.,0.,0.),span=fog.field_span,grade=colour_grade(recipe,.4))
        gl.glDisable(gl.GL_RASTERIZER_DISCARD);gl.glMemoryBarrier(gl.GL_TEXTURE_UPDATE_BARRIER_BIT)
        table=np.empty((8,1024,4),np.float32);gl.glGetTextureImage(gpu.texture,0,gl.GL_RGBA,gl.GL_FLOAT,table.nbytes,table)
        xs=np.linspace(*fog.field_span)
        phase=float(np.frombuffer(packet.payload,np.float32).reshape(packet.instances,-1,4)[0,1,3])
        expected=cloth_values(knots,xs-packet.world_origin[0],phase=phase)  # the anchored history and its continuation
        expected[:,:2]+=np.asarray(packet.world_origin)[None,1:]
        expected[:,3]+=np.frombuffer(packet.payload,np.float32).reshape(packet.instances,-1,4)[0,1,0]
        np.testing.assert_allclose(table[0],expected,atol=4e-4,rtol=4e-4)
        assert not table[2:].any()  # absent ribbons neither clear nor illuminate the atmosphere
        with primitive.packet_scope(packet):
            gpu.update(packet,translation=(0.,0.,0.),span=fog.field_span,grade=colour_grade(recipe,.4))
            gl.glMemoryBarrier(gl.GL_TEXTURE_UPDATE_BARRIER_BIT)
            after=np.empty_like(table);gl.glGetTextureImage(gpu.texture,0,gl.GL_RGBA,gl.GL_FLOAT,after.nbytes,after)
            np.testing.assert_array_equal(after,table)  # API has no camera input to distort the field
        assert np.min(points[:,1])>=FLOOR_CONTACT[0]+FLOOR_CONTACT[1]-1e-5
        assert points[:,0].max()==pytest.approx(200.,abs=1e-5)
        # Last extension draw is the +x side; it joins at the head anchor (the drawn history's end) without a cap.
        assert points[:,0].min()==pytest.approx(anchors(knots,phase)[1]+packet.world_origin[0],abs=1e-5)
        # Run the actual mist's far-table clearance function over the real raster vertex-stage output.
        from rendering.gl_programs.waveform_atmosphere import WORLD_FIELD_GLSL
        shader='#version 460 core\n'+WORLD_FIELD_GLSL+'''
layout(local_size_x=64) in;
layout(std430,binding=1) readonly buffer Samples { vec4 samples[]; };
layout(std430,binding=2) writeonly buffer Distances { float distances[]; };
uniform float uCount;
void main(){int i=int(gl_GlobalInvocationID.x);if(i<int(uCount))distances[i]=bodyField(samples[i].xyz+uFieldOrigin.xyz).a;}
'''
        program=gpu.resources.compute_program('far physical clearance test',shader);gl.glUseProgram(program)
        gl.glBindTextureUnit(14,gpu.texture)
        gl.glUniform1i(gl.glGetUniformLocation(program,'uBodyField'),14)
        step=(fog.field_span[1]-fog.field_span[0])/(fog.field_span[2]-1)
        gl.glUniform2f(gl.glGetUniformLocation(program,'uBodySpan'),fog.field_span[0]-.5*step,
                       1/(fog.field_span[1]-fog.field_span[0]+step))
        gl.glUniform4f(gl.glGetUniformLocation(program,'uFieldOrigin'),*packet.world_origin,1.)
        gl.glUniform4f(gl.glGetUniformLocation(program,'uBodyShape'),FLOOR_CONTACT[0]+FLOOR_CONTACT[1],FLOOR_CONTACT[2],1.,.3)
        gl.glUniform1f(gl.glGetUniformLocation(program,'uCount'),vertices)
        distance_buffer=int(np.asarray(gl.glGenBuffers(1)).reshape(-1)[0])
        gl.glBindBuffer(gl.GL_SHADER_STORAGE_BUFFER,distance_buffer)
        gl.glBufferData(gl.GL_SHADER_STORAGE_BUFFER,vertices*4,None,gl.GL_STREAM_READ)
        gl.glBindBufferBase(gl.GL_SHADER_STORAGE_BUFFER,2,distance_buffer)
        with primitive.packet_scope(packet):gl.glDispatchCompute(-(-vertices//64),1,1)
        gl.glMemoryBarrier(gl.GL_BUFFER_UPDATE_BARRIER_BIT)
        distances=np.frombuffer(gl.glGetBufferSubData(gl.GL_SHADER_STORAGE_BUFFER,0,vertices*4),np.float32)
        assert distances.max()<.04  # interpolation/polyline error stays inside the .3-unit physical clearance
        # Exact continuation beyond the fixed texture, no side-wall fade: at the corners the drawn sheet shares with the
        # mist's eight pieces across it (the sheet's others lie on the curve between them).
        drawn=np.arange(vertices);across=drawn//6%BOW_STRIPS+np.isin(drawn%6,(2,3,5))
        shared=(across*8%BOW_STRIPS==0)&(points[:,0]>81.)
        assert np.count_nonzero(shared)>1000 and distances[shared].max()<1e-4
        gl.glUseProgram(0)
    finally:
        gl.glDisable(gl.GL_RASTERIZER_DISCARD);gl.glBindBufferBase(gl.GL_SHADER_STORAGE_BUFFER,1,0)
        gl.glBindBufferBase(gl.GL_SHADER_STORAGE_BUFFER,2,0)
        gl.glBindBuffer(gl.GL_SHADER_STORAGE_BUFFER,0)
        if buffer:gl.glDeleteBuffers(1,[buffer])
        if distance_buffer:gl.glDeleteBuffers(1,[distance_buffer])
        gpu.release();primitive.release();target.close()


def test_the_point_solve_is_the_cloths_exact_value():
    """``cloth_points`` (the Bead's) is ``_jet_arithmetic``'s value for uneven knots, the history's ends included."""
    rng=np.random.default_rng(5)
    knots=rng.uniform(-1.,1.,(40,5,4));knots[:,0,0]=np.cumsum(rng.uniform(.06,.5,40))
    xs=np.concatenate((knots[[0,1,-2,-1],0,0],rng.uniform(knots[0,0,0],knots[-1,0,0],200)))
    prepared=_prepare_jet(knots,xs)
    np.testing.assert_allclose(cloth_points(*prepared),_jet_arithmetic(*prepared)[0],atol=1e-9)
