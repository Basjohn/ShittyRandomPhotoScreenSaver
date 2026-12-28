"""Native proof of the ribbon filament material through the Visualizer-shaped scene scope (offscreen)."""
import math
from types import SimpleNamespace

import numpy as np
import pytest

from tools.gl_error_policy import disable_per_call_gl_error_checking
disable_per_call_gl_error_checking()
from OpenGL import GL as gl
from core.ribbon_ring import RibbonRing
from core.settings.framed_camera import perspective_matrix
from tests._gl_draw_rig import DrawRig
from tests.test_ribbon_gpu import parallel_mvp
from core.ribbon_style import RibbonMaterial
from tools.labs.render_target import OffscreenRenderTarget

pytestmark = pytest.mark.qt
W, H = 200, 120
VIEW = tuple(np.identity(4).flatten(order='F'))  # eye at the origin looking down -z
MVP = parallel_mvp((2.5, 1.5), .1, 100)


def strip(y, z, colour, *, width=.3, emission=1.):
    ring = RibbonRing(1, colours=[colour])
    for i in range(6):
        ring.append(i, [(i - 2.5, y, z)], width, 0., emission)
    return ring.packet()


@pytest.fixture
def scene(qt_app):
    target = OffscreenRenderTarget(W, H)
    parts = SimpleNamespace(target=target, rig=DrawRig())
    yield parts
    with target.current():
        parts.rig.release()
    target.close()


def test_a_draw_refuses_values_outside_the_material(scene):
    packet = strip(0., -10., (.1, .7, 1., 1.))
    with pytest.raises(ValueError, match='view matrix'):
        scene.rig.ribbon(packet, MVP, shading='light')
    with pytest.raises(ValueError):
        scene.rig.ribbon(packet, MVP, shading='glow', view=VIEW)
    for bad in (dict(strands=0), dict(body_alpha=1.), dict(rim_light=-1.), dict(strand_half_width=float('nan')),
                dict(cross_curve=1.1), dict(strand_variation=1.1)):
        with pytest.raises(ValueError):
            RibbonMaterial(**bad)
    from rendering.quick.scene3d.ribbon_values import _sweep_axis
    assert _sweep_axis((1e308,0.,0.)) == (1.,0.,0.)
    np.testing.assert_allclose(_sweep_axis((1.7e308,1.7e308,0.)), (2**-.5,2**-.5,0.))
    for axis in ((0.,0.,0.), (1.,2.), (1.,float('nan'),0.)):
        with pytest.raises(ValueError):
            scene.rig.ribbon(packet,MVP,sweep_axis=axis)


def test_native_filament_coordinates_never_reverse_even_at_maximum_gather(scene):
    from rendering.gl_programs.ribbon import RIBBON_STRAND_COORDINATE_GLSL
    # Evaluate the actual GLSL over width and phase; reversing this mapping produces sharp folds in the lines.
    source = '#version 460 core\n' + RIBBON_STRAND_COORDINATE_GLSL + '''
layout(local_size_x=64) in;
layout(std430,binding=1) buffer Results { float values[]; };
void main() {
    uint i=gl_GlobalInvocationID.x;
    float across=float(i%257U)/256.0, phase=float(i/257U)/32.0;
    values[i]=ribbonStrandCoordinate(across,phase,4.0,1.0,.9);
}
'''
    scene.target.bind()
    program = scene.rig.compute_program('monotone strands', source)
    count = 257*33
    allocation = ((count+63)//64)*64
    buffer = int(np.asarray(gl.glGenBuffers(1)).reshape(-1)[0])
    try:
        gl.glBindBuffer(gl.GL_SHADER_STORAGE_BUFFER,buffer)
        gl.glBufferData(gl.GL_SHADER_STORAGE_BUFFER,allocation*4,None,gl.GL_STREAM_READ)
        gl.glBindBufferBase(gl.GL_SHADER_STORAGE_BUFFER,1,buffer)
        gl.glUseProgram(program)
        gl.glDispatchCompute(allocation//64,1,1)
        gl.glMemoryBarrier(gl.GL_BUFFER_UPDATE_BARRIER_BIT)
        values = np.frombuffer(gl.glGetBufferSubData(gl.GL_SHADER_STORAGE_BUFFER,0,count*4),np.float32).reshape(33,257)
        assert np.isfinite(values).all() and (np.diff(values,axis=1)>0).all()
    finally:
        gl.glUseProgram(0)
        gl.glBindBufferBase(gl.GL_SHADER_STORAGE_BUFFER,1,0)
        gl.glBindBuffer(gl.GL_SHADER_STORAGE_BUFFER,0)
        gl.glDeleteBuffers(1,[buffer])



_FLOWS = {'low': dict(width=.11, width_pulse=.04, twist=1.1, emission=.9, spread=.32, amplitude=.55),
          'high': dict(width=.42, width_pulse=.14, twist=2.4, emission=1.25, spread=.8, amplitude=.65)}


def _flowing_ribbons(state, aspect):
    """(packet, mvp, view) of three ribbons whose history drifts left behind a synthetic head: 256 knots at 20 a second."""
    s, speed, rate, alpha = _FLOWS[state], 1.6, 20., 1 - math.exp(-1/20./.45)
    palette = (((.08, .62, 1., 1.), (.15, .42, 1., 1.)), ((.2, .28, 1., 1.), (.42, .24, 1., 1.)),
               ((.62, .2, 1., 1.), (.95, .2, .85, 1.)))
    ring = RibbonRing(3, colours=[c[0] for c in palette], edge_colours=[c[1] for c in palette], period=.5)
    stages = [[0., 0.] for _ in range(3)]
    for i in range(256):
        t = i/rate
        positions, widths, twists, light = [], [], [], []
        for r in range(3):
            phase = 2*math.pi*.4*t + r*1.1
            section = 1. if math.sin(2*math.pi*.3*t + r*2.) > .2 else 0.
            stages[r][0] += (section - stages[r][0])*alpha
            stages[r][1] += (stages[r][0] - stages[r][1])*alpha
            swell = stages[r][1]
            positions.append((speed*t, 2. + s['amplitude']*math.sin(phase) + (r-1)*s['spread']*math.cos(.37*phase),
                              (r-1)*.5 + .35*math.cos(phase*.8)))
            widths.append(s['width'] + s['width_pulse']*swell)
            twists.append(s['twist']*math.sin(2*math.pi*.07*t + r*2.))
            light.append(s['emission']*(.85 + .3*swell))
        ring.append(t, positions, widths, twists, light)
    # Fifteen degrees down on the pivot from 30 units away, the head a little inside the right edge.
    half, pitch = 4.975, math.radians(15.)
    view = np.identity(4)
    view[1, 1:3], view[2, 1:3] = (math.cos(pitch), -math.sin(pitch)), (math.sin(pitch), math.cos(pitch))
    view[:3, 3] = -view[:3, :3] @ (np.array((0., 2., 0.)) + 30*np.array((0., math.sin(pitch), math.cos(pitch))))
    model = np.identity(4)
    model[0, 3] = half*aspect + 1.5 - speed*255/rate
    view = view @ model
    projection = np.asarray(perspective_matrix((half*aspect/30., half/30.), .1, 80.)).reshape(4, 4, order='F')
    return ring.packet(), tuple((projection @ view).flatten(order='F')), tuple(view.flatten(order='F'))


def test_edge_on_slivers_never_burn(scene):
    # Three flowing, twisting ribbons fold their sheets edge-on: MSAA shades sliver pixels at centres far outside the
    # triangle. Unclamped across-width inputs there overflowed exp() to infinity and the bloom spread solid colour blocks.
    from rendering.gl_programs.ribbon import RIBBON_LIGHT_FRAGMENT, RIBBON_VERTEX
    clamped = 'float acrossClamped() { return clamp(vAcross,0.0,1.0); }'
    assert RIBBON_LIGHT_FRAGMENT.count(clamped) == 1

    def brightest(rig):
        found = []
        for state in _FLOWS:
            packet, mvp, view = _flowing_ribbons(state, 640/709)
            with rig.floating(640, 709, 4) as read:
                gl.glDisable(gl.GL_DEPTH_TEST)
                gl.glEnable(gl.GL_BLEND)
                gl.glBlendFunc(gl.GL_ONE, gl.GL_ONE)
                rig.ribbon(packet, mvp, shading='light', view=view, material=RibbonMaterial())
                gl.glDisable(gl.GL_BLEND)
                found.append(read()[:, :, :3].max())
        return found
    burnt = DrawRig()                       # negative control: the text without its clamp
    try:
        burnt.program('light', RIBBON_VERTEX, RIBBON_LIGHT_FRAGMENT.replace(clamped, 'float acrossClamped() { return vAcross; }'))
        without = brightest(burnt)
    finally:
        burnt.release()
    held = brightest(scene.rig)
    assert max(held) < 100. < max(without), (held, without)


def test_both_boundary_filaments_keep_their_light_on_a_curved_quiet_sheet(scene):
    # The two boundaries have different normals on a bowed sheet. Multiplying their light by the sheet's
    # grazing path length made one bright and the other disappear, despite identical authored boundary light.
    ring=RibbonRing(1,colours=[(1.,1.,1.,1.)])
    for i in range(6):
        ring.append(i,[(i-2.5,0.,-10.)],.6,.6,.2)
    material=RibbonMaterial(cross_curve=.35,strand_light=0.,fill_light=0.,rim_glow_light=0.,
                            glint_light=0.,rim_light=1.,rim_white=1.,lattice_light=0.)
    scene.target.bind(clear=(0.,0.,0.,0.))
    gl.glDisable(gl.GL_DEPTH_TEST)
    scene.rig.ribbon(ring.packet(),MVP,shading='light',view=VIEW,material=material,sweep_axis=(1.,0.,0.))
    profile=scene.target.read_rgba()[:,W//2,0].astype(float)
    rows=np.where(profile>2)[0]
    groups=np.split(rows,np.where(np.diff(rows)>1)[0]+1)
    assert len(groups)==2
    energies=[profile[g].sum() for g in groups]
    assert min(energies)>15 and max(energies)/min(energies)<1.25, energies


def test_surface_glints_stay_round_when_sheet_coordinates_are_skewed(scene):
    from rendering.gl_programs.ribbon import RIBBON_LIGHT_FRAGMENT
    # Feed the production fragment a sheared surface coordinate grid. Orthogonal per-coordinate fwidths
    # make its glint a diagonal dash; screen-space distance must recover a round point in the centre cell.
    vertex = '''#version 460 core
layout(location=0) out vec3 vWorld; layout(location=1) out vec3 vNormal; layout(location=2) out float vPhase;
layout(location=3) out float vAcross; layout(location=4) out float vEmission; layout(location=5) out float vLocal;
layout(location=6) out float vCoverage; layout(location=7) out float vExpanded; layout(location=8) out float vFaceScale; layout(location=9) centroid out vec3 vFacing;
layout(location=10) flat out vec4 vColour; layout(location=11) flat out vec4 vColourB; layout(location=12) out vec4 vTint;
void main() {
    vec2 p=vec2((gl_VertexID<<1)&2,gl_VertexID&2)*2.0-1.0;
    gl_Position=vec4(p,0,1);
    vec2 pixel=p*vec2(100,60);
    float h=fract(sin(3.1)*43758.5453);
    vPhase=.5-h*7.0+pixel.x*.01+pixel.y*.035;
    vAcross=.5+pixel.y*.01;
    vWorld=vec3(0,0,-10); vNormal=vec3(0,0,1); vEmission=.2; vLocal=0;
    vCoverage=1; vExpanded=0; vFaceScale=1; vFacing=vec3(1); vColour=vec4(1); vColourB=vec4(1); vTint=vec4(0);
}
'''
    material=RibbonMaterial(strands=1.,strand_warp=0.,strand_light=0.,rim_light=0.,rim_glow_light=0.,
                            fill_light=0.,glint_density=1.,glint_chance=1.,glint_light=1.,
                            glint_radius=.03,glint_min_pixels=3.)
    scene.target.bind(clear=(0.,0.,0.,0.))
    from rendering.gl_programs.portable import pack_block
    from rendering.gl_programs.ribbon import RIBBON_BLOCK
    program=scene.rig.program('skewed glint',vertex,RIBBON_LIGHT_FRAGMENT)
    gl.glUseProgram(program)
    gl.glDisable(gl.GL_DEPTH_TEST)
    gl.glDisable(gl.GL_BLEND)
    gl.glBindVertexArray(scene.target.vao)
    scene.rig.block(pack_block(RIBBON_BLOCK,{**material.uniforms(),'uEnds':(1e6,2e6,1.,0.)}))
    gl.glDrawArrays(gl.GL_TRIANGLES,0,3)
    crop=scene.target.read_rgba()[H//2-15:H//2+15,W//2-15:W//2+15,0].astype(float)
    y,x=np.indices(crop.shape,dtype=float)
    assert crop.sum()>30
    x-=np.sum(x*crop)/crop.sum(); y-=np.sum(y*crop)/crop.sum()
    covariance=np.array([[np.sum(x*x*crop),np.sum(x*y*crop)],
                         [np.sum(x*y*crop),np.sum(y*y*crop)]])/crop.sum()
    eigenvalues=np.linalg.eigvalsh(covariance)
    assert eigenvalues[-1]/eigenvalues[0]<1.3, eigenvalues


def _cell_hash_reference(k, j):
    """The integer glint-cell hash in numpy (uint32 arithmetic): what every backend must reproduce bit for bit."""
    with np.errstate(over='ignore'):
        x = (k.astype(np.uint32) * np.uint32(0x9e3779b9)) ^ (j.astype(np.uint32) * np.uint32(0x85ebca6b))
        x ^= x >> np.uint32(16); x *= np.uint32(0x7feb352d); x ^= x >> np.uint32(15); x *= np.uint32(0x846ca68b)
        x ^= x >> np.uint32(16)
    return x & np.uint32(0xffffff)


def _cell_draws(scene, hash_glsl):
    """Each column's glint-cell draw (24 bits) from ``hash_glsl``'s cellHash at strand k = column and phase cell
    j = 250000 + 997 k (the absolute path phase grows without bound)."""
    vertex = ('#version 460 core\nvoid main() { vec2 p=vec2((gl_VertexID<<1)&2,gl_VertexID&2)*2.0-1.0; '
              'gl_Position=vec4(p,0,1); }\n')
    fragment = '#version 460 core\nlayout(location=0) out vec4 FragColor;\n' + hash_glsl + '''
void main() {
    float k=floor(gl_FragCoord.x);
    uint b=uint(round(cellHash(k,250000.0+997.0*k)*16777215.0));
    FragColor=vec4(float(b&255u),float((b>>8)&255u),float((b>>16)&255u),255.0)/255.0;
}
'''
    scene.target.bind(clear=(0., 0., 0., 0.))
    program = scene.rig.program('cell hash ' + str(hash(hash_glsl)), vertex, fragment)
    gl.glUseProgram(program)
    gl.glDisable(gl.GL_DEPTH_TEST)
    gl.glDisable(gl.GL_BLEND)
    gl.glBindVertexArray(scene.target.vao)
    gl.glDrawArrays(gl.GL_TRIANGLES, 0, 3)
    row = scene.target.read_rgba()[H // 2, :, :3].astype(np.uint32)
    return row[:, 0] | (row[:, 1] << 8) | (row[:, 2] << 16)


def test_glint_cells_draw_bit_exactly_at_large_phase_cells(scene):
    # OpenGL and Vulkan lit different glint cells of one frame while the draw was fract(sin(large)*43758): each
    # compiler reduces a large sin its own way (N5.4 rule (b)). The integer hash is exact: it equals uint32 arithmetic.
    from rendering.gl_programs.ribbon import RIBBON_CELL_HASH_GLSL, RIBBON_LIGHT_FRAGMENT
    assert RIBBON_LIGHT_FRAGMENT.count(RIBBON_CELL_HASH_GLSL) == 1
    k = np.arange(W)
    np.testing.assert_array_equal(_cell_draws(scene, RIBBON_CELL_HASH_GLSL), _cell_hash_reference(k, 250000 + 997 * k))
    # Negative control: the former sin draw is not what an exact evaluation of its own formula gives.
    sin_glsl = 'float cellHash(float k, float j) { return fract(sin(k*12.9898+j*78.233+1.7)*43758.5453); }\n'
    exact = np.round(np.modf(np.sin(k * 12.9898 + (250000 + 997 * k) * 78.233 + 1.7) * 43758.5453)[0] % 1.0
                     * 16777215.0).astype(np.uint32)
    assert np.mean(_cell_draws(scene, sin_glsl) != exact) > .5


def _ground(scene, ground_glsl, heights):
    """Per column, ``ground_glsl``'s atmosphereGround at ``heights[column]`` (an exact float table), read in 8 bits."""
    vertex = ('#version 460 core\nvoid main() { vec2 p=vec2((gl_VertexID<<1)&2,gl_VertexID&2)*2.0-1.0; '
              'gl_Position=vec4(p,0,1); }\n')
    fragment = ('#version 460 core\nlayout(location=0) out vec4 FragColor;\nuniform float uHeights[' + str(W) + '];\n'
                + ground_glsl + '''
void main() {
    FragColor=vec4(atmosphereGround(uHeights[int(gl_FragCoord.x)]),0.0,0.0,1.0);
}
''')
    scene.target.bind(clear=(0., 0., 0., 0.))
    program = scene.rig.program('ground ' + str(hash(ground_glsl)), vertex, fragment)
    gl.glUseProgram(program)
    gl.glUniform1fv(gl.glGetUniformLocation(program, 'uHeights'), W, np.asarray(heights, np.float32))
    gl.glDisable(gl.GL_DEPTH_TEST)
    gl.glDisable(gl.GL_BLEND)
    gl.glBindVertexArray(scene.target.vao)
    gl.glDrawArrays(gl.GL_TRIANGLES, 0, 3)
    return scene.target.read_rgba()[H // 2, :, 0].astype(float) / 255.


def test_the_fog_fades_below_the_ground_plane_continuously(scene):
    # The mirror volume's cell rows sweep through the ground plane; a hard cut there flipped a whole row by each
    # compiler's rounding of its height (N5.4 rule (b), at y<0 and again at y<-1e-3). The fade is continuous: heights a
    # rounding apart get the same medium, wherever the row lies.
    from rendering.gl_programs.waveform_atmosphere import ATMOSPHERE_GROUND_BAND, ATMOSPHERE_GROUND_GLSL, MEDIUM_GLSL
    assert MEDIUM_GLSL.count(ATMOSPHERE_GROUND_GLSL) == 1
    band = ATMOSPHERE_GROUND_BAND
    heights = np.linspace(-1.5 * band, .5 * band, W).astype(np.float32)
    nudged = heights + np.float32(2e-6)                       # a rounding's worth higher, every column
    ground, again = _ground(scene, ATMOSPHERE_GROUND_GLSL, heights), _ground(scene, ATMOSPHERE_GROUND_GLSL, nudged)
    assert np.abs(ground - again).max() <= 1.5 / 255.
    assert (ground[heights >= 0.] == 1.).all() and (ground[heights <= -band] == 0.).all()
    assert (np.diff(ground) >= 0.).all() and np.abs(np.diff(ground)).max() < .05
    # Negative control: a hard cut at any height flips the columns a rounding apart from it.
    for cut in ('0.0', '-1e-3'):
        hard = 'float atmosphereGround(float y) { return y<' + cut + '?0.0:1.0; }\n'
        at = np.float32(float(cut))
        edge = np.array([at - np.float32(1e-6)] * (W // 2) + [at + np.float32(1e-6)] * (W - W // 2), np.float32)
        flipped = _ground(scene, hard, edge)
        assert flipped[:W // 2].max() == 0. and flipped[W // 2:].min() == 1.
        smooth = _ground(scene, ATMOSPHERE_GROUND_GLSL, edge)
        assert np.abs(smooth[:W // 2].max() - smooth[W // 2:].min()) <= 1.5 / 255.


def test_a_light_write_keeps_to_the_ceiling_with_its_hue(scene):
    # Group Wave stacked writes of thousands into one 4x half-float sample and OpenGL's resolve went infinite (the
    # bloom's squares, N5.4): each write is scaled to at most RIBBON_LIGHT_CEILING, its hue kept. A reflection's alpha
    # adds each write's luminance-weighted height and went infinite too (its mips NaN): one ceiling a write.
    from rendering.gl_programs import ribbon as programs

    def light(emission, rig=scene.rig):
        with rig.floating(W, H) as read:
            gl.glDisable(gl.GL_BLEND)
            gl.glDisable(gl.GL_DEPTH_TEST)
            rig.ribbon(strip(0., -10., (.2, .6, 1., 1.), emission=emission), MVP, shading='light', view=VIEW,
                       material=material, mist_frame=(0., 5., 0.))
            return read().reshape(-1, 4)

    # Light linear in the knot's emission (no lattice, glints not admitted by the music): 64x the quiet strip's light
    # would pass the ceiling wherever the quiet strip is past a 64th of it.
    material = RibbonMaterial(fill_light=100., lattice_light=0.)
    ceiling = programs.RIBBON_LIGHT_CEILING
    quiet_pixels, hot_pixels = light(1.), light(64.)
    quiet, hot = quiet_pixels[:, :3], hot_pixels[:, :3]
    assert 0. < quiet.max() < ceiling
    # The height weight (luminance x the strip's height, 5 +- its 0.3 half-width): under the ceiling unchanged, the hot
    # strip's held to it.
    luminance = quiet @ np.array((.2126, .7152, .0722))
    shown = luminance > .01 * luminance.max()
    heights = quiet_pixels[shown, 3] / luminance[shown]
    assert 4.65 < heights.min() and heights.max() < 5.35
    assert ceiling * .99 <= hot_pixels[:, 3].max() <= ceiling * 1.001
    assert ceiling * .99 <= hot.max() <= ceiling * 1.001
    lit = quiet.max(axis=1) > 1.1 * ceiling / 64.
    assert lit.sum() > 100 and (hot[lit].max(axis=1) >= ceiling * .99).all()
    np.testing.assert_allclose(hot[lit] / hot[lit].max(axis=1, keepdims=True),
                               quiet[lit] / quiet[lit].max(axis=1, keepdims=True), atol=.01)
    # Negative control: the light pass without its ceiling writes the hot strip far past it.
    unclipped = programs.RIBBON_LIGHT_FRAGMENT.replace(
        'const float RIBBON_LIGHT_CEILING=' + repr(ceiling), 'const float RIBBON_LIGHT_CEILING=6e4')
    assert unclipped != programs.RIBBON_LIGHT_FRAGMENT
    bare = DrawRig()
    try:
        bare.program('light', programs.RIBBON_VERTEX, unclipped)
        unclipped_pixels, quiet_again = light(64., bare), light(1., bare)
    finally:
        bare.release()
    assert unclipped_pixels[:, :3].max() > ceiling * 2 and unclipped_pixels[:, 3].max() > ceiling * 4
    np.testing.assert_array_equal(quiet_again, quiet_pixels)   # under the ceiling a write is exactly what it was


def test_light_pass_alpha_carries_luminance_weighted_world_height(scene):
    # Reflection receivers recover the height of reflected light as alpha/luminance (contact hardening).
    # The packet's own rebased origin and the caller's frame both count; scene targets keep their alpha.
    for height in (.6, 1.8):
        with scene.rig.floating(W, H) as read:
            gl.glEnable(gl.GL_BLEND)
            gl.glBlendFunc(gl.GL_ONE, gl.GL_ONE)
            gl.glDisable(gl.GL_DEPTH_TEST)
            scene.rig.ribbon(strip(height - 1., -10., (.1, .7, 1., 1.)), MVP, shading='light', view=VIEW,
                             mist_frame=(0., 1., 0.))
            gl.glDisable(gl.GL_BLEND)
            pixels = read()
        luminance = pixels[..., :3] @ np.array((.2126, .7152, .0722))
        lit = luminance > .05
        assert lit.sum() > 100
        np.testing.assert_allclose(pixels[..., 3][lit].sum()/luminance[lit].sum(), height, rtol=.02)


def _light_only(parts, packet, **draw):
    parts.target.bind(clear=(0., 0., 0., 0.))
    gl.glViewport(0, 0, W, H)
    gl.glDisable(gl.GL_DEPTH_TEST)
    gl.glEnablei(gl.GL_BLEND, 0)
    gl.glBlendFuncSeparatei(0, gl.GL_ONE, gl.GL_ONE, gl.GL_ONE, gl.GL_ONE)
    parts.rig.ribbon(packet, MVP, shading='light', view=VIEW, **draw)
    gl.glDisablei(gl.GL_BLEND, 0)
    return parts.target.read_rgba().astype(int)


def test_floor_contact_deforms_a_sheet_onto_the_floor_instead_of_through_it(scene):
    # The strip's centre is below the floor (world y 0, screen row H/2): without contact it is drawn there; with
    # contact every lit row stays above the floor and the sheet is still drawn (squashed, not culled).
    sunk = strip(-.5, -10., (.1, .7, 1., 1.))
    free = _light_only(scene, sunk)
    pressed = _light_only(scene, sunk, floor=(0., .03, .2))
    rows = lambda image: np.nonzero(image[..., :3].max(axis=(1, 2)) > 20)[0]
    assert rows(free).max() > H//2 + 10
    assert rows(pressed).size > 0 and rows(pressed).max() <= H//2
    with pytest.raises(ValueError):
        _light_only(scene, sunk, floor=(0., .03, 0.))


def test_grade_nodes_colour_the_sheet_across_world_x(scene):
    from rendering.quick.scene3d.ribbon_values import ribbon_grade
    nodes = ((0., (1., 0., 0.)), (.5, (0., 1., 0.)), (1., (0., 0., 1.)))
    image = _light_only(scene, strip(0., -10., (1., 1., 1., 1.)), grade=ribbon_grade(nodes, (-2., 2.), 1.))
    lit = image[..., :3].max(axis=2) > 20
    for column, channel in ((int(W*.12), 0), (W//2, 1), (int(W*.88), 2)):
        colour = image[lit[:, column], column, :3].sum(axis=0)
        assert colour.argmax() == channel
    for bad in (((.5, (1., 0., 0.)), (.5, (0., 1., 0.))), ((0., (2., 0., 0.)),), ()):
        with pytest.raises(ValueError):
            ribbon_grade(bad, (-2., 2.), 1.)


def test_free_strands_follow_sparkle_and_leave_the_sheet(scene):
    from core.ribbon_style import RibbonStrays

    def sheet(sparkle):
        ring = RibbonRing(1, colours=[(1., .5, .1, 1.)])
        for i in range(24):
            ring.append(i*.25, [(i*.2 - 2.3, 0., -10.)], .15, 0., 1., sparkle)
        return ring.packet()
    strays = RibbonStrays(per_knot=4, length=4., reach=.8, chance=1., width=2., light=4., peel_time=.5)
    rows = lambda image: np.nonzero(image[..., :3].max(axis=(1, 2)) > 20)[0]
    for sparkle, expect in ((0., False), (1., True)):
        scene.target.bind(clear=(0., 0., 0., 0.))
        gl.glViewport(0, 0, W, H)
        gl.glDisable(gl.GL_DEPTH_TEST)
        gl.glEnablei(gl.GL_BLEND, 0)
        gl.glBlendFuncSeparatei(0, gl.GL_ONE, gl.GL_ONE, gl.GL_ONE, gl.GL_ONE)
        scene.rig.ribbon(sheet(sparkle), MVP, shading='strays', strays=strays, now=12., view=VIEW)
        gl.glDisablei(gl.GL_BLEND, 0)
        lit = rows(scene.target.read_rgba().astype(int))
        assert (lit.size > 0) == expect
        if expect:  # the sheet spans 0.3 world units (12 rows); peeled strands reach well beyond it
            assert lit.max() - lit.min() > 24
    with pytest.raises(ValueError):
        RibbonStrays(per_knot=9)
