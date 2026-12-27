"""Native pixel equality and draw work for opt-in monotone-cloth culling."""
import numpy as np
import pytest

from core.ribbon_continuation import continuation_bounds,frustum_axial_span
from core.ribbon_ring import RibbonRing
from core.ribbon_style import RibbonMaterial
from core.waveform_ribbon_scene import FLOOR_CONTACT
from rendering.gl_programs.reflection import mirror_view
from rendering.quick.visualizer.implementations.waveform_ribbon import physical_view
from tests.test_waveform_ribbon_camera import camera


def full_packet():
    ring=RibbonRing(3,colours=[(.1,.5,.9,1.),(.5,.1,.9,1.),(.1,.9,.5,1.)])
    for i in range(256):
        x=-52.+i*(68./255)
        ring.append(i/6,[(x,2.+np.sin(x*.6+j),.65*(j-1)) for j in range(3)],
                    [.6,.5,.4],twists=.3*np.sin(x*.4))
    return ring.packet()


@pytest.mark.qt
@pytest.mark.parametrize('aspect,turn,position', (
    (1.5,0.,(0.,0.,0.)),
    (.3,0.,(0.,0.,0.)),
    (12.,.25,(1.,0.,1.)),
    (1.5,-.5,(1.,0.,0.)),
    (1.5,.5,(-1.,0.,0.)),
))
def test_culled_draws_keep_exact_old_pixels_and_vertex_ids(qt_app,monkeypatch,aspect,turn,position):
    from tools.gl_error_policy import disable_per_call_gl_error_checking
    disable_per_call_gl_error_checking()
    from OpenGL import GL as gl
    from tools.gl_reference.offscreen_target import OffscreenRenderTarget
    from tools.gl_reference import ribbon as owner
    packet=full_packet();target=OffscreenRenderTarget(192,144);primitive=owner.RibbonPrimitive()
    material=RibbonMaterial(cross_curve=.7)
    view,projection,_,_=physical_view(camera(turn=turn,camera_position=position),aspect)
    reflected=mirror_view(view,0.)
    transverse=continuation_bounds(packet,np.zeros(3),material.cross_curve)
    a,b=(frustum_axial_span(projection@v,transverse) for v in (view,reflected))
    span=(min(a[0],b[0]),max(a[1],b[1]),2048)
    ranges=owner._continuation_draw_ranges;draw=gl.glDrawArraysInstanced;calls=[]
    def recorded(mode,first,count,instances):
        calls.append((first,count,instances));return draw(mode,first,count,instances)
    def unculled(packet,continuation,frame_x,cross_divisions,stations):
        body,limits,extensions=ranges(packet,continuation,frame_x,cross_divisions,stations)
        return (0,packet.vertices*cross_divisions),limits,[
            (side,divisions,0,divisions*6*cross_divisions) for side,divisions,_,_ in extensions]
    def render(v):
        target.bind();gl.glEnable(gl.GL_DEPTH_TEST);gl.glDepthFunc(gl.GL_LESS);gl.glDepthMask(gl.GL_TRUE)
        calls.clear()
        primitive.draw(packet,tuple((projection@v).flatten(order='F')),material=material,
                       sweep_axis=(1.,0.,0.),floor=FLOOR_CONTACT,continuation=span)
        return target.read_rgba(),tuple(calls)
    monkeypatch.setattr(gl,'glDrawArraysInstanced',recorded)
    try:
        for v in (view,reflected):
            actual,culled=render(v)
            with monkeypatch.context() as change:
                # The primitive caches each packet's culled ranges (one query per frame for every pass), so the
                # unculled baseline replaces the primitive's own range lookup, not the module function behind it.
                change.setattr(primitive.values,'draw_ranges',unculled)
                expected,baseline=render(v)
            np.testing.assert_array_equal(actual,expected)
            new_vertices=sum(count*instances for first,count,instances in culled)
            old_vertices=sum(count*instances for first,count,instances in baseline)
            assert new_vertices<=old_vertices
            assert new_vertices<old_vertices or aspect==12.
            # Report actual submitted work, not an estimated replacement population.
            print(f'aspect={aspect} turn={turn} mirror={v is reflected}: '
                  f'{old_vertices}->{new_vertices} vertices; {baseline}->{culled}')
    finally:
        primitive.release();target.close()


def test_ring_wrap_culling_uses_original_station_indices():
    from rendering.quick.scene3d.ribbon_values import _continuation_draw_ranges
    ring=RibbonRing(1,capacity=32)
    for i in range(100):ring.append(i/6,[(i*.25,2.,0.)],[.5])
    packet=ring.packet()
    rows=np.frombuffer(packet.payload,np.float32).reshape(-1,4)
    assert rows[1,1]!=0  # chronological order straddles the physical ring end
    frame_x=packet.world_origin[0]
    body,span,extensions=_continuation_draw_ranges(packet,(20.,22.,2048),frame_x,8)
    assert body[0]>0 and body[1]>0 and not extensions
    assert body[0]%(8*6*8)==0 and body[1]%(8*6*8)==0


def _mixed_bounds_packet(layout, phase):
    """Test-owned chronological paths placed at distinct physical ring starts."""
    from core.ribbon_packet import RibbonPacket
    capacity=20;rows=[]
    for j,(count,start,visible) in enumerate(layout):
        path=np.zeros((4+capacity*5,4),np.float32)
        path[0,0]=count;path[1,1:4]=(start,capacity,phase)
        path[2,3]=float(visible);path[3,3]=.6+.1*j
        history=np.zeros((count,5,4),np.float32)
        x=np.cumsum(.25+.03*np.arange(count))
        history[:,0,0]=x;history[:,0,1]=1.+np.sin(x+j)
        history[:,0,2]=.4*j+.3*np.cos(x);history[:,0,3]=.4+.03*j
        history[:,1,1]=.15*np.sin(x*.4)
        path[4:].reshape(-1,5,4)[(start+np.arange(count))%capacity]=history
        rows.append(path)
    return RibbonPacket(b''.join(row.tobytes() for row in rows),len(rows),0,(1.2,-.1,.3))


@pytest.mark.parametrize('layout', (
    (), ((2,0,True),(3,19,True),(5,7,True),(9,17,False)),
    ((3,19,True),(6,0,True),(9,17,True),(5,7,True),(17,11,True),(8,18,False)),
))
@pytest.mark.parametrize('phase', (0.,.37,1.))
def test_bounds_match_each_path_alone_and_the_splines_own_jets(layout, phase):
    from core import ribbon_continuation as bounds
    from core.ribbon_packet import RibbonPacket
    packet=_mixed_bounds_packet(layout,phase);shift=np.array((1.25,-.2,.4));camber=.7
    rows=(np.frombuffer(packet.payload,np.float32).reshape(packet.instances,-1,4) if packet.instances else [])
    expected=((0.,.5),(0.,0.))
    for row in rows:
        single=RibbonPacket(row.tobytes(),1,0,packet.world_origin)
        y,z=bounds.continuation_bounds(single,shift,camber)
        expected=((0.,max(expected[0][1],y[1])),(min(expected[1][0],z[0]),max(expected[1][1],z[1])))
    actual=bounds.continuation_bounds(packet,shift,camber)
    assert np.isfinite(actual).all()
    assert np.asarray(actual).tobytes()==np.asarray(expected).tobytes()
    # Each end in plain numbers is the spline's own there, to the bit: value, slope, bend, and the knots' distance.
    for row in rows:
        count,start,capacity=int(row[0,0]),int(row[1,1]),int(row[1,2])
        if count<2*bounds.ANCHOR_INSET+2:continue
        ring=row[4:].reshape(-1,5,4);history=ring[(start+np.arange(count))%capacity]
        jets=bounds._jet_arithmetic(*bounds._prepare_jet(history,bounds.anchors(history,phase)))
        for end,before in enumerate((True,False)):
            *found,reach=bounds._anchored_end(ring,start,capacity,count,phase,before)
            assert [part[end,:3].tolist() for part in jets]==found
            i=bounds.ANCHOR_INSET if before else count-2-bounds.ANCHOR_INSET
            assert reach==float(history[i+1,0,0]-history[i,0,0])
