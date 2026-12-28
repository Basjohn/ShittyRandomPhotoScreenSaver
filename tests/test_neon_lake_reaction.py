"""GPU terrain/water invariants using the production basin surface and event layout."""
from copy import deepcopy

import numpy as np
import pytest
from OpenGL import GL as gl

from rendering.gl_programs.heightfield import (
    heightfield_bytes, heightfield_surface_bytes, normalize_heightfield,
)
from tests.test_heightfield import sample_heightfield, sample_heightfield_curve
from rendering.gl_programs.neon_lake_basin_program import NEON_VERTEX_SOURCE
from rendering.gl_programs.shockwave_grid_program import (
    SHOCKWAVE_DEPTH, SHOCKWAVE_EVENTS,
)
from tests.test_qtquick_shockwave_grid import shockwave_height
from tools.gl_reference.heightfield import HeightfieldTexture
from tests.test_scene3d_heightfield import _VERTEX
from tools.labs.render_target import OffscreenRenderTarget
from tools.gl_reference.gl_resources import delete_program

pytestmark = pytest.mark.qt


class _SurfaceProbe:
    """Evaluate the actual vertex surface function over a dense UV grid into floats."""

    SIZE = 65

    def __init__(self, terrain):
        from tools.gl_reference.gl_resources import compile_program
        from tools.labs.neon_growth_probe import GrowthSettler, ShoreTracer

        self.capture = OffscreenRenderTarget(self.SIZE, self.SIZE)
        self.settler = GrowthSettler()
        self.tracer = ShoreTracer()
        self.texture = HeightfieldTexture("basin reaction probe", components=2)
        self.events = int(gl.glGenBuffers(1))
        self.terrain = terrain
        self.texture.ensure(terrain["size"], heightfield_surface_bytes(terrain))
        # Retain every production function verbatim; replace only the vertex entry point.
        declarations = NEON_VERTEX_SOURCE.partition("out vec3 vWorld;")[0]
        declarations = declarations.replace("layout(location=0) in vec2 aUv;", "")
        fragment = declarations + f"""
        uniform vec4 uProbeUvRect;
        out vec4 FragColor;
        void main() {{
            vec2 uv = mix(uProbeUvRect.xy, uProbeUvRect.zw,
                          (gl_FragCoord.xy - vec2(0.5)) / {self.SIZE - 1}.0);
            float crest, energy;
            vec3 surface = basinSurface(uv, crest, energy);
            FragColor = vec4(surface.y, sceneHeightfieldWater(basinBase(uv)) ? 1.0 : 0.0, energy, crest);
        }}
        """
        self.program = compile_program(_VERTEX, fragment, label="basin reaction probe")
        self.vao = int(gl.glGenVertexArrays(1))
        self.target = int(gl.glGenTextures(1))
        self.fbo = int(gl.glGenFramebuffers(1))
        gl.glBindTexture(gl.GL_TEXTURE_2D, self.target)
        gl.glTexImage2D(gl.GL_TEXTURE_2D, 0, gl.GL_RGBA32F, self.SIZE, self.SIZE, 0, gl.GL_RGBA, gl.GL_FLOAT, None)
        gl.glBindFramebuffer(gl.GL_FRAMEBUFFER, self.fbo)
        gl.glFramebufferTexture2D(gl.GL_FRAMEBUFFER, gl.GL_COLOR_ATTACHMENT0, gl.GL_TEXTURE_2D, self.target, 0)
        assert gl.glCheckFramebufferStatus(gl.GL_FRAMEBUFFER) == gl.GL_FRAMEBUFFER_COMPLETE

    def draw(self, events=(), *, level=0.0, movement=1.0, detail=0.0, water_detail=0.0, time=0.0,
             uv_rect=(0.0, 0.0, 1.0, 1.0), bands=None, amounts=(1.0, 1.0, 0.0), phase=0.0,
             shaper=None, forms=(0.0, 0.0, 0.0), drives=(0.0, 0.0), eye=(0.0, 0.0, 100.0), place=(1.0, 0.0)):
        # Growth's sites settled on this land by the product's own entries, as the core hands them to the surface.
        forms_now = (movement * forms[0], forms[1], movement * forms[2], 0.0)
        sites = self.settler.settle(self.texture, {
            "uTerrainSize": self.terrain["size"], "uHalfWidth": 1.7, "uLand": (1.5, detail), "uReactionForms": forms_now,
            "uGrowthPlace": place})
        shore = self.trace_shore()
        gl.glBindFramebuffer(gl.GL_FRAMEBUFFER, self.fbo)
        gl.glViewport(0, 0, self.SIZE, self.SIZE)
        gl.glDisable(gl.GL_DEPTH_TEST)
        gl.glDisable(gl.GL_BLEND)
        gl.glUseProgram(self.program)
        def uniform(name):
            return gl.glGetUniformLocation(self.program, name)
        gl.glUniform1i(uniform("uTerrain"), 0)
        gl.glUniform1i(uniform("uGrowthSites"), 2)
        gl.glBindTextureUnit(2, sites)
        gl.glUniform1i(uniform("uShoreMap"), 3)
        gl.glBindTextureUnit(3, shore)
        gl.glUniform1i(uniform("uTerrainSize"), self.terrain["size"])
        gl.glUniform1f(uniform("uHalfWidth"), 1.7)
        gl.glUniform1i(uniform("uEventCount"), len(events))
        gl.glUniform2f(uniform("uWave"), 0.34, 1.3)
        gl.glUniform2f(uniform("uIdle"), 0.0, 0.0)
        gl.glUniform1f(uniform("uHorizon"), 0.6)
        gl.glUniform1f(uniform("uHeightScale"), 1.85)
        gl.glUniform1i(uniform("uBarCount"), 2)
        gl.glUniform1fv(uniform("uBars"), 2, np.asarray([level, level], dtype=np.float32))
        gl.glUniform2f(uniform("uLand"), 1.5, detail)
        # Terrain Reaction: ``movement`` is its strength (0 = off), ``level`` every lane's drive.
        from core.settings.default_contract import require_canonical_default
        from rendering.gl_programs.neon_terrain_reaction import REACTION_SAMPLES, bake_terrain_shaper
        from core.steady_clock import steady
        tables = bake_terrain_shaper(
            shaper or require_canonical_default("widgets.spotify_visualizer.shockwave_grid_terrain_shaper"))
        gl.glUniform4f(uniform("uReaction"), movement, *amounts)
        gl.glUniform1fv(uniform("uReactionBands"), 5,
                        np.asarray([level] * 5 if bands is None else bands, dtype=np.float32))
        gl.glUniform1f(uniform("uReactionPhase"), phase)
        gl.glUniform1f(uniform("uReactionMaximum"), max(self.terrain["heights"]))
        gl.glUniform1fv(uniform("uReactionLanes"), 5 * REACTION_SAMPLES, np.asarray(tables["lanes"], dtype=np.float32))
        gl.glUniform1fv(uniform("uReactionBias"), REACTION_SAMPLES, np.asarray(tables["bias"], dtype=np.float32))
        # Growth (amount, shape), Indents (amount) scaled by the strength as the renderer binds them, and their drives.
        gl.glUniform4f(uniform("uReactionForms"), *forms_now)
        gl.glUniform3f(uniform("uReactionDrives"), *drives, 0.0)      # no hit: Spire Glow lights, never moves
        gl.glUniform2f(uniform("uGrowthPlace"), *place)       # Growth's cell scale and region (the usual: 1, 0)
        gl.glUniform3f(uniform("uEye"), *eye)                  # far from the probed land unless a test places it
        gl.glUniform2f(uniform("uTime"), *steady(time))
        gl.glUniform1f(uniform("uWaterDetail"), water_detail)
        gl.glUniform4f(uniform("uProbeUvRect"), *uv_rect)
        records = [{"age": age, "x": x, "z": z, "strength": strength} for age, x, z, strength in events]
        payload = SHOCKWAVE_EVENTS.pack(records or [{"age": 0.0, "x": 0.0, "z": 0.0, "strength": 0.0}])
        gl.glBindVertexArray(self.vao)
        gl.glBindBuffer(gl.GL_SHADER_STORAGE_BUFFER, self.events)
        gl.glBufferData(gl.GL_SHADER_STORAGE_BUFFER, len(payload), payload, gl.GL_STREAM_DRAW)
        gl.glBindBufferBase(gl.GL_SHADER_STORAGE_BUFFER, 3, self.events)
        with self.texture.bound(0):
            gl.glDrawArrays(gl.GL_TRIANGLES, 0, 3)
        raw = gl.glReadPixels(0, 0, self.SIZE, self.SIZE, gl.GL_RGBA, gl.GL_FLOAT)
        return np.frombuffer(bytes(raw), dtype=np.float32).reshape(self.SIZE, self.SIZE, 4).copy()

    def trace_shore(self) -> int:
        """The smooth shoreline of this land, by the product's own entries."""
        return self.tracer.trace(self.texture, {"uTerrainSize": self.terrain["size"]})

    def texture_bytes(self):
        with self.texture.bound(0):
            return bytes(gl.glGetTexImage(gl.GL_TEXTURE_2D, 0, gl.GL_RED, gl.GL_FLOAT))

    def close(self):
        self.settler.close()
        self.tracer.close()
        gl.glDeleteBuffers(1, [self.events])
        self.texture.release()
        gl.glBindFramebuffer(gl.GL_FRAMEBUFFER, 0)
        gl.glDeleteFramebuffers(1, [self.fbo])
        gl.glDeleteTextures([self.target])
        gl.glDeleteVertexArrays(1, [self.vao])
        delete_program(self.program)
        self.capture.close()


@pytest.fixture
def surface(qt_app):
    # Test-owned flat water with a nonuniform bank and a low positive shore.
    terrain = normalize_heightfield({"version": 1, "size": 5, "heights": [
        0.0, 0.0, 0.0, 0.001, 0.2,
        0.0, 0.0, 0.0, 0.4, 0.7,
        0.0, 0.0, 0.0, 0.6, 1.0,
        0.0, 0.0, 0.0, 0.3, 0.8,
        0.0, 0.0, 0.0, 0.1, 0.5,
    ]})
    probe = _SurfaceProbe(terrain)
    try:
        yield probe
    finally:
        probe.close()


def test_gpu_water_membership_is_authored_and_both_materials_stay_bounded(surface):
    before = deepcopy(surface.terrain)
    packed = heightfield_bytes(before)
    quiet = surface.draw(detail=1.0)
    onset = surface.draw([(0.0, -0.8, -1.2, 2.0)], level=1.0, detail=1.0)
    # Maximum admitted event population, including overlapping crests.
    events = [(0.1 + i * 0.09, -0.8, -1.2, 2.0) for i in range(16)]
    sustained = surface.draw(events, level=1.0, detail=1.0, water_detail=1.0, time=1.0)
    bases = np.asarray([[sample_heightfield(before, x / 64.0, y / 64.0) for x in range(65)] for y in range(65)])
    water = bases == 0.0
    curves=np.asarray([[sample_heightfield_curve(before,x/64.,y/64.) for x in range(65)] for y in range(65)])
    dry_land=(~water)&(curves>=.0181)
    assert water.any() and (~water).any()
    for result in (quiet, onset, sustained):
        assert np.array_equal(result[..., 1], water.astype(np.float32))
        assert np.isfinite(result).all()
        from core.constants.neon_lake_world import WATER_PEAK
        assert np.max(np.abs(result[..., 0][water])) <= WATER_PEAK + 0.0025 + 2e-6   # soft crest cap + detail ripple
        # Terrain Reaction reshapes dry land both ways, bounded: never below its floor share of the
        # authored height, never above the largest lift (three parts at full drive and strength).
        # The shallow water-coloured fringe below the visible shore carries water waves.
        from rendering.gl_programs.neon_terrain_reaction import REACTION_FLOOR, REACTION_HEIGHT
        ratio = result[..., 0][dry_land] / quiet[..., 0][dry_land]
        lift = result[..., 0][dry_land] - quiet[..., 0][dry_land]
        assert ratio.min() >= REACTION_FLOOR - 2e-6 and lift.max() <= 1.5 * REACTION_HEIGHT * 3.0 + 2e-6
    assert np.max(np.abs(sustained[..., 0][water] - quiet[..., 0][water])) > 0.01
    assert np.max(sustained[..., 0][~water] - quiet[..., 0][~water]) > 0.01
    assert surface.terrain == before and heightfield_bytes(surface.terrain) == packed
    assert surface.texture_bytes() == packed


def test_gpu_wave_travel_uses_existing_event_age_and_origin(qt_app):
    # A bank of real cells: the waves settle over the last cell before it, which on the five-cell land is a quarter lake.
    surface = _SurfaceProbe(normalize_heightfield(
        {"version": 1, "size": 65, "heights": [0.0 if x < 40 else 0.5 for _y in range(65) for x in range(65)]}))
    try:
        _assert_the_wave_travels(surface)
    finally:
        surface.close()


def _assert_the_wave_travels(surface):
    water = surface.draw()[..., 1].astype(bool)
    water[:, 38:] = False                       # the bank's foot, and the last cell the waves settle over
    peaks = []
    for age in (0.12, 0.60):
        events = [(age, -0.8, -1.2, 2.0)]
        result = surface.draw(events)
        expected_wave = np.asarray([[shockwave_height((x / 64.0 * 2.0 - 1.0) * 1.7,
                                                      -y / 64.0 * SHOCKWAVE_DEPTH, events, 0.34, 1.3)[0]
                                    for x in range(65)] for y in range(65)])
        # The shared wave's interior peak is retained; only the bank's last cell tapers to zero.
        candidate = np.where(water, result[..., 0], -np.inf)
        peak = np.unravel_index(np.argmax(candidate), candidate.shape)
        assert expected_wave[peak] == pytest.approx(expected_wave[water].max(), abs=2e-5)
        peaks.append(peak)
        assert candidate[peak] > 0.001
    assert peaks[0] != peaks[1]
    birth = surface.draw([(0.0, -0.8, -1.2, 2.0)])
    assert np.max(np.abs(birth[..., 0][water])) == 0.0


def test_zero_terrain_movement_freezes_geometry_while_ridge_energy_still_responds(surface):
    quiet = surface.draw(movement=0.0, detail=1.0, time=0.0)
    active = surface.draw([(0.4, -0.8, -1.2, 2.0)], level=1.0, movement=0.0, detail=1.0, time=10.0)
    land = quiet[..., 1] == 0.0
    curves=np.asarray([[sample_heightfield_curve(surface.terrain,x/64.,y/64.) for x in range(65)] for y in range(65)])
    land &= curves>=.0181
    assert np.array_equal(quiet[..., 0][land], active[..., 0][land])
    assert np.max(quiet[..., 2][land]) == 0.0
    assert np.min(active[..., 2][land]) > 0.9
    assert np.max(active[..., 3]) > 0.0
    assert np.max(np.abs(active[..., 0][~land] - quiet[..., 0][~land])) > 0.001


def test_concave_shore_junction_has_no_dead_water_cell(qt_app):
    # Positive sites on opposite corners make every conservative distance
    # sample around this all-zero cell vanish, despite its open water interior.
    heights=[0.0]*25
    heights[1*5+1]=.6
    heights[4*5+4]=.6
    probe=_SurfaceProbe(normalize_heightfield({'version':1,'size':5,'heights':heights}))
    try:
        rect=(.5,.5,.75,.75)
        events=[(.4,.1,-1.2,2.)]
        active=probe.draw(events,uv_rect=rect)
        assert np.all(active[...,1]==1.)
        assert np.max(np.abs(active[8:-8,8:-8,0]))>.01
        assert np.isfinite(active).all()
    finally:
        probe.close()


def test_shallow_water_fringe_joins_the_visible_cubic_shore_and_leaves_dry_land_static(qt_app):
    terrain=normalize_heightfield({'version':1,'size':5,'heights':[0.,0.,0.,.01,.05]*5})
    # Locate the existing rendered .018 contour independently of mesh cells.
    low,high=.5,1.
    for _ in range(45):
        middle=(low+high)/2
        if sample_heightfield_curve(terrain,middle,.5)<.018:
            low=middle
        else:
            high=middle
    edge=(low+high)/2
    probe=_SurfaceProbe(terrain)
    try:
        events=[(.4,0.,-1.2,2.)]
        rect=(.49,0.,edge,1.)
        quiet=probe.draw(movement=0.,uv_rect=rect)
        active=probe.draw(events,movement=0.,uv_rect=rect)
        delta=np.abs(active[...,0]-quiet[...,0])
        # Substantial real wave motion continues into positive, visibly wet
        # authored cells. The outer visible shore and dry terrain do not move.
        positive=active[...,1]==0.
        assert np.max(delta[positive])>.01
        assert np.max(delta[:,-1])<1e-6
        dry=dict(movement=0.,uv_rect=(edge+.01,0.,1.,1.))
        assert np.array_equal(probe.draw(events,**dry)[...,0],probe.draw(**dry)[...,0])
        # A close view of the old square zero/nonzero boundary has no height step.
        near=probe.draw(events,movement=0.,uv_rect=(.499,0.,.501,1.))
        assert np.max(np.abs(near[:,33,0]-near[:,31,0]))<.001
        assert terrain['heights']==[0.,0.,0.,.01,.05]*5
    finally:
        probe.close()


def test_terrain_reaction_reshapes_dry_land_both_ways_and_leaves_water_and_shore_alone(qt_app):
    # A broad island in a ring of water, so the reshaping has room to rise in some places and sink in others.
    size = 9
    heights = []
    for y in range(size):
        for x in range(size):
            distance = max(abs(x - 4), abs(y - 4))
            heights.append(0.0 if distance >= 4 else round(1.0 - 0.2 * distance, 3))
    probe = _SurfaceProbe(normalize_heightfield({"version": 1, "size": size, "heights": heights}))
    try:
        events = [(0.6, 0.0, -1.0, 1.5)]
        off = probe.draw(events, level=1.0, movement=0.0)
        rest = probe.draw(events, level=0.0, movement=0.0)
        on = probe.draw(events, level=1.0, movement=1.0)
        water = off[..., 1] == 1.0
        # Off, the music moves no land (only the water's own waves differ by nothing here).
        assert np.array_equal(off[..., 0][~water], rest[..., 0][~water])
        # On, the land changes shape: some places rise and others sink.
        change = on[..., 0] - off[..., 0]
        assert (change[~water] > 1e-3).any() and (change[~water] < -1e-3).any()
        # Water and its membership are untouched; the shoreline does not move.
        assert np.array_equal(on[..., 1], off[..., 1])
        assert np.array_equal(on[..., 0][water], off[..., 0][water])
    finally:
        probe.close()
