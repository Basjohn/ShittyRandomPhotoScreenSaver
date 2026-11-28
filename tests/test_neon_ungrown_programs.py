"""Neon Lake: a grid the terrain brush never grew pays nothing for the grown grid's overlay (1C.10 a, 1B.5's dormancy).

1B.5 taught the basin, skyline and sky programs to draw a grown grid: the generated land past the authored origin plus
the brush's overlay on it, chosen per fragment by the origin rect. An ungrown grid (no overlay, the whole grid as the
origin) still paid for that choice in every fragment, about a tenth of the pass. The renderer now draws such a grid with
the programs compiled without it (``neon_program(name, grown=False)``): the same pixels at the pre-1B.5 cost.

Negative controls: the old renderer drew an ungrown grid with programs that keep the origin rect live (the first
test fails on it), and the identity oracle tells a grown origin from an ungrown one (the second test's last assertion).
"""
from __future__ import annotations

from dataclasses import replace

import numpy as np
import pytest
from OpenGL import GL as gl

from rendering.quick.visualizer.render_host import QuickVisualizerRenderHost
from tests._msaa_render_noise import assert_same_msaa_render, msaa_render_difference
from tests.test_neon_lake_renderer import _snapshot
from tests.test_qtquick_extruded_spectrum import _Target

# The origin rect every grown-capable fragment reads to choose between the stored cells and the generated land under
# the overlay. (The overlay's sampler is no oracle: the driver reports it active even where the build never reads it.)
_OVERLAY_UNIFORMS = ("uTerrainOrigin",)


@pytest.fixture
def target(qt_app):
    capture, host = _Target(), QuickVisualizerRenderHost()
    try:
        yield capture, host
    finally:
        assert capture.capture.context.makeCurrent(capture.capture.surface)
        host.release_resources()
        capture.close()


def _with_terrain(snapshot, **fields):
    state = snapshot.logical.mode_state
    terrain = {**dict(state.parameters["shockwave_grid_terrain"]), **fields}
    return replace(snapshot, logical=replace(snapshot.logical, mode_state=replace(
        state, parameters={**dict(state.parameters), "shockwave_grid_terrain": terrain})))


def _grown(snapshot):
    """The same land as a grid the brush grew: its authored origin inset in the grid, an unpainted overlay."""
    size = int(snapshot.logical.mode_state.parameters["shockwave_grid_terrain"]["size"])
    return _with_terrain(snapshot, origin_rect=[0.2, 0.2, 0.8, 0.8], painted=None,
                         delta=np.zeros(size * size, dtype="<f4").tobytes())


def _settled(capture, host, snapshot):
    for _ in range(6):
        pixels = capture.render(host, snapshot)
    return pixels


def _overlay_uniforms_live(capture, host, snapshot, monkeypatch) -> set[str]:
    """The overlay uniforms any program the frame draws with keeps live (the linker drops what a build never reads)."""
    _settled(capture, host, snapshot)
    used = set()
    real = gl.glUseProgram
    def use(program):
        used.add(int(program))
        return real(program)
    with monkeypatch.context() as patch:
        patch.setattr(gl, "glUseProgram", use)
        capture.render(host, snapshot)
    return {name for program in used if program for name in _OVERLAY_UNIFORMS
            if gl.glGetUniformLocation(program, name) >= 0}


def test_an_ungrown_grid_draws_with_programs_built_without_the_overlay(target, monkeypatch):
    capture, host = target
    snapshot = _snapshot()
    assert "delta" not in snapshot.logical.mode_state.parameters["shockwave_grid_terrain"]
    assert _overlay_uniforms_live(capture, host, snapshot, monkeypatch) == set()
    # The grown grid's programs keep it live, and an ungrown grid after it drops it again.
    assert _overlay_uniforms_live(capture, host, _grown(snapshot), monkeypatch) == set(_OVERLAY_UNIFORMS)
    assert _overlay_uniforms_live(capture, host, snapshot, monkeypatch) == set()


def test_the_ungrown_build_draws_the_grown_build_s_pixels(target, monkeypatch):
    from rendering.quick.visualizer.implementations import shockwave_grid
    capture, host = target
    snapshot = _snapshot()
    ungrown = _settled(capture, host, snapshot)
    adopt = shockwave_grid.QuickShockwaveGridRenderer._adopt_terrain
    def grown_build(self, terrain):
        adopt(self, terrain)
        self._grown = True           # the grown-capable programs, on the same ungrown grid (the pre-repair frame)
    with monkeypatch.context() as patch:
        patch.setattr(shockwave_grid.QuickShockwaveGridRenderer, "_adopt_terrain", grown_build)
        before = _settled(capture, host, snapshot)
        grown_origin = _settled(capture, host, _grown(snapshot))
    assert_same_msaa_render(ungrown, before)
    # Control: the oracle sees the overlay path's work where it changes the picture (an origin inset in the grid).
    largest, share = msaa_render_difference(ungrown, grown_origin)
    assert largest > 8 and share > 0.02
