"""What is thin and far brighter than white on Waveform's ribbons and in their water ends smoothly (offscreen)."""
import numpy as np
import pytest

from rendering.gl_error_policy import disable_per_call_gl_error_checking
disable_per_call_gl_error_checking()
from OpenGL import GL as gl
from core.ribbon_ring import RibbonRing
from rendering.gl_programs.light_view_glsl import LIGHT_VIEW_GLSL
from rendering.gl_programs.portable import pack_block
from rendering.gl_programs.ribbon import RIBBON_BLOCK, RIBBON_LIGHT_FRAGMENT
from rendering.gl_programs.waveform_cloth_mirror import RIBBON_MIRROR_GLSL
from rendering.quick.scene3d.ribbon import RibbonMaterial, RibbonStrays
from tests.test_ribbon_lattice import H, SURFACE_VERTEX, W, scene  # noqa: F401  (the fixture)

pytestmark = pytest.mark.qt
DARK = dict(strand_light=0., rim_light=0., fill_light=0., rim_glow_light=0., glint_light=0., lattice_light=0.,
            strand_warp=0., strand_jitter=0.)
#: The same flat sheet, lying a little askew in the picture.
ASKEW = SURFACE_VERTEX.replace("vAcross=.5+pixel.y*uSheet.y;", "vAcross=.5+(pixel.y+pixel.x*uSheet.x)*uSheet.y;")


def _askew(parts, material, tilt, across_per_pixel):
    """The sheet's own light, each pixel's phase left alone, its lines rising ``tilt`` pixels a pixel."""
    parts.target.bind(clear=(0., 0., 0., 0.))
    program = parts.resources.program("askew sheet", ASKEW.replace("vPhase=uSheet.z+pixel.x*uSheet.x;", "vPhase=uSheet.z;"),
                                      RIBBON_LIGHT_FRAGMENT)
    gl.glUseProgram(program)
    gl.glUniform3f(gl.glGetUniformLocation(program, "uSheet"), tilt, across_per_pixel, 0.)
    gl.glDisable(gl.GL_DEPTH_TEST)
    gl.glDisable(gl.GL_BLEND)
    gl.glBindVertexArray(parts.target.vao)
    with parts.resources.pass_blocks.bound(pack_block(RIBBON_BLOCK, {**material.uniforms(), "uEnds": (1e6, 2e6, 1., 0.)})):
        gl.glDrawArrays(gl.GL_TRIANGLES, 0, 3)
    return parts.target.read_rgba()[:, :, 0].astype(float)


@pytest.mark.parametrize("line", ("thread", "rim"))
def test_a_line_far_brighter_than_white_runs_straight_and_not_in_stairs(scene, line):  # noqa: F811
    light = dict(strand_light=8., strands=1., strand_half_width=.03) if line == "thread" else dict(rim_light=8., rim_half_width=.03)
    tilt, across = .06, 1./60.                       # one pixel up every 17: each stair would be 17 pixels long
    picture = _askew(scene, RibbonMaterial(**{**DARK, **light}), tilt, across)
    rows = np.arange(H)[:, None]
    middle = H/2 - .5 + tilt*(np.arange(W) + .5 - W/2) - (0. if line == "thread" else .47/across)
    near = np.abs(rows - middle[None]) < 9.          # this line and nothing else
    shown = np.where(near, picture, 0.)[:, 30:-30]   # what the eye gets: nothing above white
    assert shown.max(axis=0).min() > 200.
    height = (shown*rows).sum(0)/shown.sum(0)
    columns = np.arange(height.size)
    off = height - np.polyval(np.polyfit(columns, height, 1), columns)
    wide = shown.sum(0)/255.
    assert off.std() < .05 and wide.std() < .07*wide.mean(), (off.std(), wide.std()/wide.mean())


def _view(eye, at):
    eye, at = np.asarray(eye, float), np.asarray(at, float)
    back = (eye-at)/np.linalg.norm(eye-at)
    right = np.cross((0., 1., 0.), back)
    right /= np.linalg.norm(right)
    view = np.eye(4)
    view[:3, :3] = np.array((right, np.cross(back, right), back))
    view[:3, 3] = -view[:3, :3] @ eye
    scale, near, far = 1.9, .1, 200.
    lens = np.array(((scale*H/W, 0, 0, 0), (0, scale, 0, 0), (0, 0, (far+near)/(near-far), 2*far*near/(near-far)),
                     (0, 0, -1, 0)))
    return tuple((lens @ view).flatten(order="F")), tuple(view.flatten(order="F"))


@pytest.mark.parametrize("turn", (0., 25., 40.))
def test_a_bowed_sheet_of_light_has_no_dark_lane_from_any_side(scene, turn):  # noqa: F811
    """23 Dec: where a camera from the side saw the bow fold was guessed by height, a sixth of the width off.
    (Twisted this far it does fold, in each of these views.)"""
    ring = RibbonRing(1, colours=[(1., 1., 1., 1.)])
    for i in range(9):
        ring.append(i, [((i-4)*1.1, .45*(i-4), -10.)], 1.1, 1.25, 1.)
    around = np.radians(turn)
    mvp, view = _view((5.*np.sin(around), .6, -10.+5.*np.cos(around)), (0., 0., -10.))
    material = RibbonMaterial(**{**DARK, "fill_light": .06}, fill_centre=1., cross_curve=.35)
    parts = scene
    parts.target.bind(clear=(0., 0., 0., 0.))
    gl.glDisable(gl.GL_DEPTH_TEST)
    gl.glEnable(gl.GL_BLEND)                                # the part folded back adds its light, as in the scene
    gl.glBlendFunc(gl.GL_ONE, gl.GL_ONE)
    parts.primitive.draw(ring.packet(), mvp, shading="light", view=view, viewport=(W, H), material=material)
    gl.glDisable(gl.GL_BLEND)
    picture = parts.target.read_rgba()[:, :, :3].astype(float).max(axis=2)
    lanes = []
    for column in range(W//2-30, W//2+31, 10):
        lit = np.flatnonzero(picture[:, column] > 4.)
        assert lit.size > 12
        inside = picture[lit[0]:lit[-1]+1, column]           # to its very edges: the lane lay right beside the outline
        # The deepest dip between two brighter places, as a share of the lower of them.
        sides = np.minimum(np.maximum.accumulate(inside), np.maximum.accumulate(inside[::-1])[::-1])
        lanes.append(float((1.-inside/sides).max()))
    assert max(lanes) < .1, lanes


@pytest.mark.parametrize("turn", (0., 15., 30.))
def test_a_bowed_ribbon_keeps_its_rim_on_both_outlines_where_its_edge_folds_away(scene, turn):  # noqa: F811
    """23 Dec: the fade of a fold took the whole rim of an edge that lay just behind it, and a ribbon had one rim left."""
    ring = RibbonRing(1, colours=[(1., 1., 1., 1.)])
    for i in range(9):
        ring.append(i, [((i-4)*1.1, .45*(i-4), -10.)], 1.1, .9, 1.)
    around = np.radians(turn)
    mvp, view = _view((9.*np.sin(around), .6, -10.+9.*np.cos(around)), (0., 0., -10.))
    material = RibbonMaterial(**{**DARK, "rim_light": 3., "rim_half_width": .006}, fill_centre=1., cross_curve=.35)
    scene.target.bind(clear=(0., 0., 0., 0.))
    gl.glDisable(gl.GL_DEPTH_TEST)
    gl.glEnable(gl.GL_BLEND)
    gl.glBlendFunc(gl.GL_ONE, gl.GL_ONE)
    scene.primitive.draw(ring.packet(), mvp, shading="light", view=view, viewport=(W, H), material=material)
    picture = scene.target.read_rgba()[:, :, :3].astype(float).max(axis=2)
    for column in range(W//2-30, W//2+31, 6):
        lit = np.flatnonzero(picture[:, column] > 12.)
        assert lit.size, column
        ends = picture[lit[0]:lit[0]+5, column].max(), picture[lit[-1]-4:lit[-1]+1, column].max()
        assert min(ends) > 150. and lit[-1]-lit[0] > 6, (turn, column, ends)


def test_a_free_strand_is_one_line_and_not_a_row_of_dots(scene):  # noqa: F811
    """23 Dec: its quad ended where its halo still shone, so along a ribbon's edge it lit whichever pixels it caught."""
    ring = RibbonRing(1, colours=[(1., 1., 1., 1.)])
    for i in range(24):                              # one strand, lying along the edge of a sheet that rises a little
        ring.append(i*.25, [((i-12)*.25, .03*(i-12), -10.)], .5, 0., 1., 1. if i == 2 else 0.)
    mvp, view = _view((0., 0., -1.), (0., 0., -10.))
    strand = RibbonStrays(per_knot=1, length=20., reach=0., chance=1., width=1.2, light=1.5, beads=0., halo=.5)
    scene.target.bind(clear=(0., 0., 0., 0.))
    gl.glDisable(gl.GL_DEPTH_TEST)
    gl.glEnable(gl.GL_BLEND)
    gl.glBlendFunc(gl.GL_ONE, gl.GL_ONE)
    scene.primitive.draw(ring.packet(), mvp, shading="strays", strays=strand, now=12., view=view, viewport=(W, H))
    gl.glDisable(gl.GL_BLEND)
    shown = scene.target.read_rgba()[:, :, 0].astype(float)
    lit = np.flatnonzero(shown.max(axis=0) > 8.)
    assert lit.size > 60
    columns = lit[lit.size//4:-lit.size//3]          # past its root, before its tip
    light = shown[:, columns].sum(axis=0)
    even = light - np.polyval(np.polyfit(columns, light, 2), columns)
    assert even.std() < .06*light.mean(), (even.std(), light.mean())


_WATER_VERTEX = """#version 460 core
void main() { gl_Position=vec4(vec2((gl_VertexID<<1)&2,gl_VertexID&2)*2.0-1.0,0.0,1.0); }
"""
_WATER_FRAGMENT = """#version 460 core
#define SRPSS_CLOTH_MIRROR
layout(location=0) out vec4 Shown;
uniform sampler2D uClothPicture;
uniform float uApart;    // how many of the picture's pixels lie between what two neighbours look at
""" + LIGHT_VIEW_GLSL + RIBBON_MIRROR_GLSL + """
void main() {
    vec2 size=vec2(textureSize(uClothPicture,0));
    vec2 there=(gl_FragCoord.xy*uApart+0.5)/size, along=vec2(0.0,2.0)/size;
    Shown=vec4(mirrorDrawn(there,-along,along,vec4(uApart,0.0,0.0,uApart)/size.xyxy).rgb,1.0);
}
"""


def test_water_shows_one_tone_where_a_ripple_throws_neighbouring_pixels_far_apart(scene):  # noqa: F811
    """Lines of light a few pixels wide in the mirrored picture: seen at their own size they are lines; where a ripple's
    flank squeezes twenty of them into two pixels, they are their average and not one pixel lit and the next dark."""
    side = 1024
    lines = np.zeros((side, side, 4), np.float32)
    lines[:, np.arange(side) % 11 < 4] = (.4, .4, .4, 1.)
    texture = gl.glGenTextures(1)
    gl.glActiveTexture(gl.GL_TEXTURE0)
    gl.glBindTexture(gl.GL_TEXTURE_2D, texture)
    gl.glTexImage2D(gl.GL_TEXTURE_2D, 0, gl.GL_RGBA16F, side, side, 0, gl.GL_RGBA, gl.GL_FLOAT, lines)
    gl.glGenerateMipmap(gl.GL_TEXTURE_2D)
    gl.glTexParameteri(gl.GL_TEXTURE_2D, gl.GL_TEXTURE_MIN_FILTER, gl.GL_LINEAR_MIPMAP_LINEAR)
    gl.glTexParameteri(gl.GL_TEXTURE_2D, gl.GL_TEXTURE_MAG_FILTER, gl.GL_LINEAR)

    def shown(apart):
        scene.target.bind(clear=(0., 0., 0., 0.))
        program = scene.resources.program("water", _WATER_VERTEX, _WATER_FRAGMENT)
        gl.glUseProgram(program)
        gl.glUniform1i(gl.glGetUniformLocation(program, "uClothPicture"), 0)
        gl.glUniform1f(gl.glGetUniformLocation(program, "uApart"), apart)
        gl.glDisable(gl.GL_DEPTH_TEST)
        gl.glDisable(gl.GL_BLEND)
        gl.glBindVertexArray(scene.target.vao)
        gl.glDrawArrays(gl.GL_TRIANGLES, 0, 3)
        return scene.target.read_rgba()[4:40, 4:40, 0].astype(float)

    try:
        still, flank = shown(1.), shown(19.)
    finally:
        gl.glDeleteTextures([texture])
    assert np.ptp(still) > 100.                                          # still water keeps the lines
    assert flank.mean() > 5. and flank.std() < .15*flank.mean(), (flank.std(), flank.mean())
