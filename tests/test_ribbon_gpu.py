import math
import numpy as np
import pytest

from tools.gl_error_policy import disable_per_call_gl_error_checking
disable_per_call_gl_error_checking()
from OpenGL import GL as gl
from tests.test_ribbon_ring import PathSample, pack_ribbons, strip_frames
from core.settings.framed_camera import perspective_matrix
from core.ribbon_geometry import BOW_STATIONS, BOW_STRIPS
from tests._gl_draw_rig import DrawRig
from tools.labs.render_target import OffscreenRenderTarget


def centripetal_point(p0, p1, p2, p3, u: float) -> tuple[float, float, float]:
    """Barry-Goldman reference with the EB wake's sqrt(distance) knot rule.

    Repeated points have a positive knot interval, as in the admitted EB shader.
    This is a reference for new strips; existing EB arithmetic is untouched.
    """
    points = tuple(tuple(float(v) for v in p) for p in (p0, p1, p2, p3))
    if any(len(p) != 3 or not all(math.isfinite(v) for v in p) for p in points) or not math.isfinite(u) or not 0 <= u <= 1:
        raise ValueError('Finite 3D spline points and u in [0,1] required')
    p0, p1, p2, p3 = points
    if u == 0 or p1 == p2:
        return p1
    if u == 1:
        return p2
    t1 = math.sqrt(max(math.dist(p0, p1), 1e-6))
    t2 = t1 + math.sqrt(max(math.dist(p1, p2), 1e-6))
    t3 = t2 + math.sqrt(max(math.dist(p2, p3), 1e-6))
    t = t1 + u * (t2 - t1)
    def mix(a, b, f):
        return tuple(x + (y - x) * f for x, y in zip(a, b))
    a1 = mix(p0, p1, t / t1)
    a2 = mix(p1, p2, (t - t1) / (t2 - t1))
    a3 = mix(p2, p3, (t - t2) / (t3 - t2))
    b1 = mix(a1, a2, t / t2)
    b2 = mix(a2, a3, (t - t1) / (t3 - t1))
    result = mix(b1, b2, (t - t1) / (t2 - t1))
    if not all(math.isfinite(v) for v in result):
        raise ValueError('Spline evaluation exceeded finite arithmetic range')
    return result


pytestmark = pytest.mark.qt


def parallel_mvp(half_extent, near, far):
    """Test-only linear clip transform for exact primitive pixel geometry (not a camera projection)."""
    x, y = half_extent
    return (1. / x, 0., 0., 0., 0., 1. / y, 0., 0., 0., 0.,
            -2. / (far - near), 0., 0., 0., -(far + near) / (far - near), 1.)


def capture_vertices(rig, packet, matrix, **kwargs):
    """Instrument the real vertex stage with a test-owned SSBO, retaining all production calculations."""
    from rendering.gl_programs import ribbon as shaders
    source = shaders.RIBBON_VERTEX.replace('void main()', 'void ribbonMain()') + '''
layout(std430,binding=1) buffer Captured { vec4 captured[]; };
void main() { ribbonMain(); captured[2*gl_VertexID]=vec4(vWorld,vLocal); captured[2*gl_VertexID+1]=vec4(vNormal,vAcross); }'''
    rig.program('diagnostic', source, shaders.RIBBON_FRAGMENT)
    vertices = packet.vertices*(8 if kwargs['material'].cross_curve else 1)
    buffer = int(np.asarray(gl.glGenBuffers(1)).reshape(-1)[0])
    try:
        gl.glBindBuffer(gl.GL_SHADER_STORAGE_BUFFER, buffer)
        gl.glBufferData(gl.GL_SHADER_STORAGE_BUFFER, vertices*32, None, gl.GL_STREAM_READ)
        gl.glBindBufferBase(gl.GL_SHADER_STORAGE_BUFFER, 1, buffer)
        gl.glEnable(gl.GL_RASTERIZER_DISCARD)
        rig.ribbon(packet, matrix, **kwargs)
        gl.glMemoryBarrier(gl.GL_BUFFER_UPDATE_BARRIER_BIT)
        gl.glBindBuffer(gl.GL_SHADER_STORAGE_BUFFER, buffer)
        return np.frombuffer(gl.glGetBufferSubData(gl.GL_SHADER_STORAGE_BUFFER, 0, vertices*32), np.float32).reshape(-1,2,4).copy()
    finally:
        gl.glDisable(gl.GL_RASTERIZER_DISCARD)
        gl.glBindBufferBase(gl.GL_SHADER_STORAGE_BUFFER, 1, 0)
        gl.glBindBuffer(gl.GL_SHADER_STORAGE_BUFFER, 0)
        gl.glDeleteBuffers(1, [buffer])


def line(origin=0):
    return ([PathSample(origin, (-1, 0, -10), .25), PathSample(origin+1, (1, 0, -10), .25)], [(1, 0, 0)]*2, None)


def test_native_strip_bounds_normals_and_depth(qt_app):
    target = OffscreenRenderTarget(160, 120)
    rig = DrawRig()
    mvp = perspective_matrix((.2, .15), .1, 100)
    packet = pack_ribbons([line()])
    try:
        target.bind()
        gl.glEnable(gl.GL_DEPTH_TEST)
        gl.glDepthFunc(gl.GL_LESS)
        rig.ribbon(packet, mvp)
        pixels = target.read_rgba()
        yy, xx = np.where(pixels[:, :, 3] > 0)
        assert (xx.min(), xx.max(), yy.min(), yy.max()) == (40, 119, 50, 69)
        target.bind()
        rig.ribbon(packet, mvp, diagnostic=1)
        np.testing.assert_allclose(target.read_rgba()[60, 80, :3], (128, 128, 255), atol=1)
        # Closer strip wins through actual depth, independent of submission order.
        target.bind()
        rig.ribbon(packet, mvp)
        behind = ([PathSample(0, (-1, 0, -11), .25), PathSample(1, (1, 0, -11), .25)], [(1, 0, 0)]*2, None)
        rig.ribbon(pack_ribbons([behind], colour=(1, 0, 0, 1)), mvp)
        assert target.read_rgba()[60, 80, 1] > 100
    finally:
        rig.release()
        target.close()


def test_native_phase_survives_history_origin_rebase(qt_app):
    target = OffscreenRenderTarget(160, 120)
    rig = DrawRig()
    mvp = parallel_mvp((2, 1.5), .1, 100)
    origin = 1e9
    first = ([PathSample(origin+i*.25, (i-2, 0, -10), .2) for i in range(5)], [(1, 0, 0)]*5, None)
    second = (first[0][1:], first[1][1:], None)
    try:
        target.bind()
        rig.ribbon(pack_ribbons([first], period=.7), mvp, diagnostic=2)
        a = target.read_rgba()
        target.bind()
        rig.ribbon(pack_ribbons([second], period=.7), mvp, diagnostic=2)
        b = target.read_rgba()
        np.testing.assert_array_equal(a[53:67, 50:150], b[53:67, 50:150])
    finally:
        rig.release()
        target.close()


def test_native_large_world_translation_preserves_geometry(qt_app):
    target = OffscreenRenderTarget(160, 120)
    rig = DrawRig()
    mvp = parallel_mvp((2, 1.5), .1, 100)
    try:
        target.bind()
        rig.ribbon(pack_ribbons([line()]), mvp)
        expected = target.read_rgba()
        shifted = ([PathSample(0, (999998, 0, -10), .25), PathSample(1, (1000000, 0, -10), .25)], [(1, 0, 0)]*2, None)
        moved = list(mvp)
        moved[12] = -999999/2
        target.bind()
        rig.ribbon(pack_ribbons([shifted]), moved)
        np.testing.assert_array_equal(target.read_rgba(), expected)
    finally:
        rig.release()
        target.close()


def test_native_curved_twisted_strip_follows_cpu_centripetal_centres(qt_app):
    points = [(-1.5, 0., -10.), (-.5, 1., -10.), (.5, -1., -10.), (1.5, 0., -10.)]
    samples = [PathSample(i, p, .08, .4+i*.3) for i, p in enumerate(points)]
    target = OffscreenRenderTarget(320, 240)
    rig = DrawRig()
    matrix = perspective_matrix((.2, .15), .1, 100)
    packet = pack_ribbons([(samples, [(1, 0, 0)]*4, None)])
    try:
        target.bind()
        rig.ribbon(packet, matrix, diagnostic=1)
        pixels = target.read_rgba()
        for segment in range(3):
            b, c = np.array(points[segment]), np.array(points[segment+1])
            a = np.array(points[segment-1]) if segment else 2*b-c
            d = np.array(points[segment+2]) if segment+2 < 4 else 2*c-b
            for u in (.25, .5, .75):
                x, y, z = centripetal_point(a, b, c, d, u)
                w = matrix[11]*z+matrix[15]
                px = int((1+matrix[0]*x/w)*160)
                py = int((1-matrix[5]*y/w)*120)
                assert pixels[py-1:py+2, px-1:px+2, 3].any()
        normals = pixels[pixels[:, :, 3] > 0, :3]
        assert np.ptp(normals[:, 2]) > 10, 'twisted surface normals must not be constant plane normals'
    finally:
        rig.release()
        target.close()


def test_native_wrapped_ring_renders_like_the_stateless_oracle(qt_app):
    import math
    from core.ribbon_ring import RibbonRing
    # Dyadic positions keep both packets' float32 locals exact, so any pixel difference is ring addressing.
    points = [(i/16 - 2, round(math.sin(i*.6)*32)/64, -10.) for i in range(40)]
    ring = RibbonRing(1, capacity=16, subdivisions=4)
    for i, point in enumerate(points):
        ring.append(i/8, [point], .125)
    tangents = [np.subtract(points[1], points[0])] + [np.subtract(b, a) for a, b in zip(points, points[1:])]
    samples = [PathSample(i/8, p, .125) for i, p in enumerate(points)]
    anchor = strip_frames(samples, tangents)[-17]
    oracle = pack_ribbons([(samples[-16:], tangents[-16:], anchor)], subdivisions=4)
    packet = ring.packet()
    assert np.frombuffer(packet.payload, np.float32)[4+1] != 0  # ring start is mid-buffer
    target = OffscreenRenderTarget(320, 240)
    rig = DrawRig()
    mvp = parallel_mvp((2, 1.5), .1, 100)
    try:
        images = []
        for candidate in (oracle, packet):
            target.bind()
            rig.ribbon(candidate, mvp, diagnostic=1)
            images.append(target.read_rgba())
        assert images[0][:, :, 3].any()
        np.testing.assert_array_equal(images[0], images[1])
    finally:
        rig.release()
        target.close()


def test_native_strip_start_flag_cuts_the_joining_interval(qt_app):
    from core.ribbon_packet import RibbonPacket
    from core.ribbon_packet import KNOT_ROWS
    from core.ribbon_ring import HEADER_ROWS, RibbonRing
    ring = RibbonRing(1, capacity=8)
    for i in range(6):
        ring.append(i, [(i*.5 - 1.25, 0., -10.)], .2)
    packet = ring.packet()
    data = np.frombuffer(packet.payload, np.float32).copy().reshape(-1, 4)
    data[HEADER_ROWS + KNOT_ROWS*3 + 1, 3] = 1  # knot 3 starts a new strip
    cut = RibbonPacket(data.tobytes(), packet.instances, packet.vertices, packet.world_origin)
    target = OffscreenRenderTarget(160, 120)
    rig = DrawRig()
    mvp = parallel_mvp((2, 1.5), .1, 100)
    try:
        rows = []
        for candidate in (packet, cut):
            target.bind()
            rig.ribbon(candidate, mvp)
            rows.append(target.read_rgba()[60, :, 3] > 0)
        # Interval knot2 -> knot3 spans x in [-0.25, 0.25]: pixels 70..89 at 40 px per unit.
        assert rows[0][72:88].all() and not rows[1][72:88].any()
        assert rows[1][40:68].all() and rows[1][92:120].all()
    finally:
        rig.release()
        target.close()


def test_axial_sweep_cannot_fold_wide_inner_bends_back_along_the_path(qt_app):
    from core.ribbon_style import RibbonMaterial
    points = [(i, y, -10.) for i, y in enumerate((0., 1., 0., -1., 0.))]
    samples = [PathSample(i, point, 1.8, i*.4) for i, point in enumerate(points)]
    packet = pack_ribbons([(samples, [(1., 0., 0.)]*5, None)])
    target, rig = OffscreenRenderTarget(64, 64), DrawRig()
    try:
        target.bind()
        args = dict(material=RibbonMaterial(cross_curve=.35))
        fixed = capture_vertices(rig, packet, parallel_mvp((5,5), .1,100), sweep_axis=(1.,0.,0.), **args)
        # Equal chord lengths make centre X equal to the path coordinate. Every vertex must stay in that
        # cross-section plane, even when the half-width exceeds the inner bend radius.
        assert np.isfinite(fixed).all()
        assert np.max(np.abs(fixed[:,0,0]-fixed[:,0,3])) < 2e-6
        transported = capture_vertices(rig, packet, parallel_mvp((5,5), .1,100), **args)
        assert np.max(np.abs(transported[:,0,0]-transported[:,0,3])) > .2
    finally:
        rig.release()
        target.close()


def test_swept_normals_follow_the_emitted_cloth(qt_app):
    from core.ribbon_ring import RibbonRing
    from core.ribbon_style import RibbonMaterial
    ring = RibbonRing(1)
    for i in range(11):
        ring.append(.5*i, [(.5*i, 0., -10.)], .8+.05*i, i*.3, 1., 1.)
    packet = ring.packet()
    target, rig = OffscreenRenderTarget(64,64), DrawRig()
    matrix = parallel_mvp((6,6), .1,100)
    steps, strips = 2*BOW_STATIONS, BOW_STRIPS           # pieces a unit along, and across
    args = dict(material=RibbonMaterial(cross_curve=.35), sweep_axis=(1.,0.,0.))
    try:
        target.bind()
        data = capture_vertices(rig,packet,matrix,**args)
        grid = {(round(float(row[0,3])*steps), round(float(row[1,3])*strips)): row for row in data}
        errors = []
        for (t,a),row in grid.items():
            if 2 <= t <= 5*steps-2 and 1 <= a < strips:
                normal = row[1,:3]
                along = grid[t+1,a][0,:3]-grid[t-1,a][0,:3]
                across = grid[t,a+1][0,:3]-grid[t,a-1][0,:3]
                errors.extend(abs(np.dot(normal,v))/np.linalg.norm(v) for v in (along,across))
        assert max(errors) < .025, 'normals must follow changing width/twist, not just the centreline'
    finally:
        rig.release()
        target.close()


def test_axial_cloth_has_one_surface_slope_on_both_sides_of_each_knot(qt_app):
    from core.ribbon_ring import RibbonRing
    from core.ribbon_style import RibbonMaterial
    ring = RibbonRing(1)
    for i,(y,width) in enumerate(zip((0.,.4,1.8,1.7,-1.1,0.),(.3,.9,1.,.95,.4,.8))):
        ring.append(i,[(i,y,-10.)],width,i*.3,1.)
    target,rig = OffscreenRenderTarget(64,64),DrawRig()
    try:
        target.bind()
        data = capture_vertices(rig,ring.packet(),parallel_mvp((6,6),.1,100),
                                sweep_axis=(1.,0.,0.),material=RibbonMaterial(cross_curve=.35))
        # At each shared vertex the previous interval evaluates u=1 and the next u=0. Their surface normals
        # must agree. Testing only the centreline misses the visible kink on variable-width sheet edges.
        discrepancies = []
        for knot in range(1,5):
            for across in np.linspace(0.,1.,9):
                normals=data[(data[:,0,3]==knot) & (data[:,1,3]==across),1,:3]
                assert len(normals)>=2
                discrepancies.append(np.max(np.linalg.norm(normals-normals[0],axis=1)))
        assert max(discrepancies)<.015, 'shared knots must not leave corners in the swept surface'
    finally:
        rig.release()
        target.close()


def test_axial_sweep_stays_monotone_with_unequal_sample_spacing(qt_app):
    from core.ribbon_ring import RibbonRing
    from core.ribbon_style import RibbonMaterial
    ring=RibbonRing(1)
    for i,x in enumerate((0.,1.,1.01,2.)):
        ring.append(i,[(x,0.,-10.)],.8,i*.3)
    target,rig=OffscreenRenderTarget(64,64),DrawRig()
    try:
        target.bind()
        data=capture_vertices(rig,ring.packet(),parallel_mvp((4,4),.1,100),
                              sweep_axis=(1.,0.,0.),material=RibbonMaterial(cross_curve=.35))
        points=sorted(set((float(v[0,3]),float(v[0,0])) for v in data))
        assert np.min(np.diff([x for t,x in points]))>0., 'unequal spacing must not reintroduce a fold-back'
    finally:
        rig.release()
        target.close()
