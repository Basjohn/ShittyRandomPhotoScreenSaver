"""Neon Lake: all the land the Studio's preview shows is paintable with the terrain brush (1B.5).

Operator, 11 Nov: "Visible land is not editable with the brush, the limits are constrained despite it being part of the
scene." The scene draws land past the authored grid (the generated continuation and far hills), which had no stored
cells for the brush to paint. A stroke there now grows the grid under it (``neon_terrain_extent.grow_heightfield``:
invisibly, see ``tests/test_neon_terrain_growth.py``), carries its path across the growth and commits once; only land
past the largest grid's reach is refused, and that out loud.

These checks drive a live (hidden, offscreen) Neon Lake Studio on test-owned terrains (the stored shapes the brush
meets; presets are mutable content and never fixtures) under the canonical settings. The land on screen is found
independently of the brush (``_ground_hits``: the camera's ray marched against the scene's CPU surface).
"""
from __future__ import annotations

import time

import numpy as np
import pytest

pytestmark = pytest.mark.usefixtures("native_core")

MODE = "shockwave_grid"
TERRAIN = "shockwave_grid_terrain"


def _hilly(size: int = 65) -> dict:
    """A test-owned terrain: rough land round a lake with a stream to the back edge (presets are mutable content and
    never fixtures)."""
    from rendering.gl_programs.heightfield import normalize_heightfield
    rng = np.random.default_rng(11)
    yy, xx = np.mgrid[0:size, 0:size] / (size - 1)
    heights = 0.15 + 0.35 * np.sin(5.0 * xx) ** 2 * np.cos(3.0 * yy) ** 2 + 0.1 * rng.random((size, size))
    heights[(xx - 0.5) ** 2 + (yy - 0.45) ** 2 < 0.06] = 0.0             # a lake
    heights[(np.abs(xx - 0.5) < 0.03) & (yy > 0.45)] = 0.0                # its stream, out through the back edge
    return normalize_heightfield({"version": 1, "size": size, "heights": heights.round(6).ravel().tolist()})


def _terrains() -> dict[str, dict]:
    """The stored terrain shapes the brush meets: the whole grid as the basin, and a basin inside a larger grid."""
    from rendering.gl_programs.neon_terrain_extent import extend_heightfield
    whole = _hilly()
    return {"whole": whole, "basin_inside": extend_heightfield(whole, 8, 8, 16, 0)}


_TERRAIN_NAMES = tuple(_terrains())


class _Store:
    def __init__(self, terrain: str, overrides=None):
        from core.settings.default_contract import require_canonical_default
        from core.settings.visualizer_mode_settings import mode_settings
        self.values = {**require_canonical_default("widgets.spotify_visualizer"), "mode": MODE,
                       TERRAIN: _terrains()[terrain]}
        self.values.update(overrides or {})
        spec = mode_settings(MODE)
        self.values.update({c.key: c.admit(self.values[c.key], self.values[c.key])
                            for c in spec.controls if c.key in self.values})

    def snapshot(self):
        return dict(self.values)

    def commit(self, values, changed):
        self.values.update(values)
        return dict(self.values)

    def preset_label(self):
        return "Preset"


class _Presence:
    concealed = False

    def conceal(self):
        pass

    def reveal(self):
        pass


@pytest.fixture
def neon(qt_app):
    from tools.gl_error_policy import disable_per_call_gl_error_checking
    from ui.studio.controller import StudioController
    from ui.studio.registry import create_adapter
    from ui.studio.surface import HiddenStudioSurface
    disable_per_call_gl_error_checking()
    opened = []

    def open_preset(terrain, overrides=None):
        adapter = create_adapter(MODE)
        adapter.recorded_clips = lambda: ()
        surfaces = []

        def factory(controller):
            surfaces.append(HiddenStudioSurface(controller, size=(1600, 900), present_on_show=False))
            return surfaces[0]
        controller = StudioController(adapter, _Store(terrain, overrides), _Presence(), factory)
        assert controller.open()
        opened.append(controller)
        surface = surfaces[0]
        for _ in range(3000):
            surface.pump()
            if controller.bridge.viewportStatus == "live" and controller.last_frame is not None \
                    and not getattr(controller.evaluator, "analysing", False):
                break
            time.sleep(0.005)
        assert controller.bridge.viewportStatus == "live", controller.bridge.viewportError
        return controller, surface
    yield open_preset
    for controller in opened:
        controller.close()


def _ground_hits(frame, values, points, geometry):
    """March every original ray independently; batch only the tiny refinement reads of this captured scene."""
    from core.constants.neon_lake_world import FAR_PLANE
    from rendering.gl_programs import neon_terrain_pick as pick
    from ui.studio import shockwave_grid_adapter as adapter
    view, terrain = adapter.terrain_view(frame, geometry), adapter._terrain_surface(values)
    fx, fy, fw, fh = view.field
    eye = np.asarray(view.eye, dtype=np.float64)
    # Keep the pick's sampling: a finer march finds grazing ridges it steps over, testing resolution rather than reach.
    samples = np.geomspace(0.01, FAR_PLANE, pick.PICK_SAMPLES)
    result = [None] * len(points)
    indices, directions, lower, upper = [], [], [], []
    for index, point in enumerate(points):
        u, v = (float(point[0]) - fx) / fw, (float(point[1]) - fy) / fh
        if not (0.0 <= u <= 1.0 and 0.0 <= v <= 1.0):
            continue
        direction = np.asarray(view.ray(u, v), dtype=np.float64)
        p = eye + np.multiply.outer(samples, direction)
        gu, gv = pick.grid_uv(terrain.size, terrain.basin, p[..., 0], p[..., 2])
        below = np.flatnonzero(p[..., 1] - pick.ground(terrain, gu, gv) <= 0.0)
        if below.size == 0:
            continue
        first = int(below[0])
        indices.append(index)
        directions.append(direction)
        lower.append(0.0 if first == 0 else float(samples[first - 1]))
        upper.append(float(samples[first]))
    if not indices:
        return result
    directions = np.asarray(directions, dtype=np.float64)
    near, far = np.asarray(lower, dtype=np.float64), np.asarray(upper, dtype=np.float64)
    for _ in range(pick.PICK_REFINE):
        middle = 0.5 * (near + far)
        p = eye + middle[:, None] * directions
        gu, gv = pick.grid_uv(terrain.size, terrain.basin, p[..., 0], p[..., 2])
        above = p[..., 1] - pick.ground(terrain, gu, gv) > 0.0
        near, far = np.where(above, middle, near), np.where(above, far, middle)
    for index, direction, distance in zip(indices, directions, far):
        hit = eye + float(distance) * direction
        gu, gv = pick.grid_uv(terrain.size, terrain.basin, float(hit[0]), float(hit[2]))
        result[index] = (float(gu), float(gv))
    return result


def _on_grid(uv) -> bool:
    return 0.0 <= uv[0] <= 1.0 and 0.0 <= uv[1] <= 1.0


def _land(controller, columns=48, rows=27):
    """(screen point, grid uv) of the land on the presented frame, found without the brush."""
    frame, values, geometry = controller.brush_scene()
    width, height = geometry[0]
    points = [((col + 0.5) * width / columns, (row + 0.5) * height / rows)
              for row in range(rows) for col in range(columns)]
    hits = _ground_hits(frame, values, points, geometry)
    return [(point, hit) for point, hit in zip(points, hits) if hit is not None]


def _cells(record) -> np.ndarray:
    return np.asarray(record["heights"], dtype=np.float64).reshape(record["size"], record["size"])


def _drawn_height(record, values, uv) -> float:
    """The drawn ground's height at grid uv of ``record`` (the scene's own CPU surface)."""
    from rendering.gl_programs import neon_terrain_pick as pick
    from ui.studio import shockwave_grid_adapter as neon
    return float(pick.ground(neon._terrain_surface({**values, TERRAIN: record}), np.array(uv[0]), np.array(uv[1])))


def _dolly_back(controller, surface, steps=-6.0):
    """Dolly the preview back and wait until the frame on screen shows it: the evaluator replays a pose change to the
    instant over a number of frames (24 here) and keeps presenting the old view until it has converged, so a fixed
    pump count leaves the land picked on one camera and the stroke painted under another."""
    controller.bridge.zoomBy(steps, True)
    deadline = time.perf_counter() + 60.0
    while time.perf_counter() < deadline:
        surface.pump()
        if not (controller._eval_dirty or getattr(controller.evaluator, "converging", False)):
            break
        time.sleep(0.005)
    else:
        raise AssertionError("the dolly never reached the frame on screen")
    surface.pump(2)


def _stroke(controller, surface, points, mode="Raise"):
    """Paint through the bridge as the viewport does: a press, moves and a release, frames pumped between."""
    bridge = controller.bridge
    bridge.setBrushActive(True)
    bridge.setBrushValue("mode", mode)
    bridge.setBrushValue("strength", 1.0)
    bridge.setBrushValue("radius", 0.08)
    bridge.brushPress(*points[0])
    surface.pump(2)
    for point in points[1:]:
        bridge.brushMove(*point)
        surface.pump(2)
    bridge.brushRelease()
    surface.pump(2)
    bridge.setBrushActive(False)


@pytest.mark.parametrize("preset", _TERRAIN_NAMES)
def test_every_visible_land_point_is_paintable(neon, preset):
    """Dollied back (a preview pose, as the wheel leaves it) a sizeable share of the land on screen lies past the
    authored grid; the brush lands on every land point, on the grid or past it, and can paint there."""
    from ui.studio.shockwave_grid_adapter import pick_terrain, terrain_reachable
    controller, surface = neon(preset)
    _dolly_back(controller, surface)
    frame, values, geometry = controller.brush_scene()
    size = int(values[TERRAIN]["size"])
    land = _land(controller)
    past = [hit for _point, hit in land if not _on_grid(hit)]
    assert len(past) / len(land) > 0.05, f"{preset}: no visible land past the grid"
    missed, refused = [], []
    for point, hit in land:
        uv = pick_terrain(frame, values, point, geometry)
        if uv is None or max(abs(uv[0] - hit[0]), abs(uv[1] - hit[1])) > 1e-6:
            missed.append((point, hit, uv))
        elif not (_on_grid(uv) or terrain_reachable(size, uv)):
            refused.append((point, uv))
    assert missed == [], f"{preset}: land the brush does not land on: {missed[:5]}"
    assert refused == [], f"{preset}: land the brush refuses: {refused[:5]}"


@pytest.mark.parametrize("preset", _TERRAIN_NAMES)
def test_a_stroke_on_far_land_grows_the_grid_and_is_one_undoable_step(neon, preset):
    from rendering.gl_programs.heightfield import heightfield_basin, heightfield_origin
    from ui.studio.shockwave_grid_adapter import pick_terrain
    controller, surface = neon(preset)
    _dolly_back(controller, surface)
    session = controller.session
    before = session.values[TERRAIN]
    n = int(before["size"])
    frame, values, geometry = controller.brush_scene()
    # The land point farthest past the grid (in cells): the stroke must grow the grid to reach it.
    point, hit = max(((p, h) for p, h in _land(controller) if not _on_grid(h)),
                     key=lambda item: max(-item[1][0], item[1][0] - 1.0, -item[1][1], item[1][1] - 1.0))
    ground = _drawn_height(before, values, hit)
    commits = session.commit_count
    _stroke(controller, surface, [point, (point[0] + 3.0, point[1]), (point[0] + 6.0, point[1])])
    after = session.values[TERRAIN]
    m = int(after["size"])
    assert n < m <= 257 and session.commit_count == commits + 1
    assert controller.bridge.brush.refusals == 0
    # The growth kept the basin's cells in place and recorded the grid it grew from as the authored origin.
    x0, y0, span = heightfield_basin(after)
    ox, oy, origin_span = heightfield_origin(after)
    bx, by, _span = heightfield_basin(before)
    assert span == heightfield_basin(before)[2] and origin_span == heightfield_origin(before)[2]
    left, front = x0 - bx, y0 - by
    assert (ox, oy) == (heightfield_origin(before)[0] + left, heightfield_origin(before)[1] + front)
    # The land under the pointer rose (the picture's own surface, at the same place on the ground) ...
    placed = ((hit[0] * (n - 1) + left) / (m - 1), (hit[1] * (n - 1) + front) / (m - 1))
    assert _drawn_height(after, values, placed) > ground + 0.02
    # ... and the brush now lands there on stored cells.
    frame, values, geometry = controller.brush_scene()
    assert _on_grid(pick_terrain(frame, values, point, geometry))
    # Every old cell out of the brush's reach is exactly as stored.
    old, new = _cells(before), _cells(after)[front:front + n, left:left + n]
    yy, xx = np.mgrid[0:n, 0:n]
    far = np.hypot(xx - hit[0] * (n - 1), yy - hit[1] * (n - 1)) > 0.16 * span + 4
    assert far.any() and np.array_equal(old[far], new[far])
    # One undo takes the paint and the growth back together.
    assert session.undo() and session.values[TERRAIN] == before
    assert session.redo() and session.values[TERRAIN] == after


def test_a_stroke_carries_on_across_a_growth(neon):
    """A stroke that starts on the stored grid and runs out past it: the grid grows mid-stroke, the path painted so
    far stays where it was on the ground, and the whole stroke is one commit."""
    from rendering.gl_programs.heightfield import heightfield_basin
    controller, surface = neon("whole")
    _dolly_back(controller, surface)
    session = controller.session
    before = session.values[TERRAIN]
    n = int(before["size"])
    _frame, values, _geometry = controller.brush_scene()
    land = _land(controller)
    # From a land point well inside the grid to the nearest land point well past it, along the screen.
    inside = [(p, h) for p, h in land if 0.15 < h[0] < 0.85 and 0.15 < h[1] < 0.85
              and _drawn_height(before, values, h) > 0.0]
    outside = [(p, h) for p, h in land if not (-0.3 < h[0] < 1.3 and -0.3 < h[1] < 1.3)]
    assert inside and outside
    start, start_hit = inside[len(inside) // 2]
    end, end_hit = min(outside, key=lambda item: np.hypot(item[0][0] - start[0], item[0][1] - start[1]))
    path = [(start[0] + (end[0] - start[0]) * k / 12.0, start[1] + (end[1] - start[1]) * k / 12.0) for k in range(13)]
    grounds = (_drawn_height(before, values, start_hit), _drawn_height(before, values, end_hit))
    commits, previews = session.commit_count, controller.bridge.brush.previews
    _stroke(controller, surface, path)
    after = session.values[TERRAIN]
    m = int(after["size"])
    assert m > n and session.commit_count == commits + 1
    assert controller.bridge.brush.previews - previews <= len(path) + 1          # one preview a frame at most
    left, front = (heightfield_basin(after)[k] - heightfield_basin(before)[k] for k in (0, 1))

    def placed(hit):
        return (hit[0] * (n - 1) + left) / (m - 1), (hit[1] * (n - 1) + front) / (m - 1)
    assert _drawn_height(after, values, placed(start_hit)) > grounds[0] + 0.02     # the stroke's first dabs, in place
    assert _drawn_height(after, values, placed(end_hit)) > grounds[1] + 0.02       # and its last, past the old grid
    assert session.undo() and session.values[TERRAIN] == before


def test_land_past_the_largest_grids_reach_is_refused_out_loud(neon):
    """At the cap the brush says so: the cursor's refused state while the pointer is over land it cannot reach, and
    one notice when a stroke is tried there; nothing is painted or saved. Reachable land paints as ever."""
    from rendering.gl_programs.neon_terrain_extent import MAX_GRID_SIZE, grow_heightfield
    preset = "whole"
    terrain = _Store(preset).values[TERRAIN]
    room = MAX_GRID_SIZE - int(terrain["size"])
    assert room > 0
    capped = grow_heightfield(terrain, 0, room, 0, room)           # all the room spent to the right and the back
    controller, surface = neon(preset, {TERRAIN: capped})
    _dolly_back(controller, surface)
    bridge, session = controller.bridge, controller.session
    land = _land(controller)
    unreachable = [p for p, h in land if h[0] < -0.01 or h[1] < -0.01]
    reachable = [p for p, h in land if 0.1 < h[0] < 0.9 and 0.1 < h[1] < 0.9]
    assert unreachable and reachable
    bridge.setBrushActive(True)
    bridge.brushHover(*reachable[0])
    surface.pump(2)
    assert bridge.brushState["refused"] is False and bridge.brushCursor
    bridge.brushHover(*unreachable[0])
    surface.pump(2)
    assert bridge.brushState["refused"] is True and bridge.brushCursor        # the footprint is still drawn there
    before, commits = session.values[TERRAIN], session.commit_count
    refusal = bridge.brush.target.refusal
    assert refusal and bridge.message != refusal
    bridge.brushPress(*unreachable[0])
    surface.pump(2)
    bridge.brushMove(unreachable[0][0] + 4.0, unreachable[0][1])
    surface.pump(2)
    bridge.brushRelease()
    surface.pump(2)
    assert bridge.message == refusal and bridge.brush.refusals > 0
    assert session.values[TERRAIN] == before and session.commit_count == commits and not session.gesture_active
    # Back over reachable land the state clears, and a stroke there paints (clipped at the cap, never refused).
    bridge.brushHover(*reachable[0])
    surface.pump(2)
    assert bridge.brushState["refused"] is False
    bridge.setBrushActive(False)
    _stroke(controller, surface, [reachable[0], (reachable[0][0] + 5.0, reachable[0][1])])
    assert session.commit_count == commits + 1 and int(session.values[TERRAIN]["size"]) == MAX_GRID_SIZE
