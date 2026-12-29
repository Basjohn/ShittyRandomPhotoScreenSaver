"""Per-run fracture geometry is prepared off the render thread with identical bytes (TX-01)."""

from __future__ import annotations

import ctypes
from importlib import import_module
from types import SimpleNamespace

import numpy as np
import pytest

from rendering.quick.transitions.fracture_geometry import crumble_cells, fracture_cells, fracture_vertex_array
from rendering.quick.scene3d.resources import pack_floats
from rendering.quick.transitions.run_geometry import (
    PREPARED_GEOMETRY,
    PreparedGeometryCache,
    build_crumble_geometry,
    build_glass_geometry,
    crumble_geometry_key,
    crumble_vertices,
    debris_instances,
    glass_geometry_key,
    prepare_display_run_geometry,
    prepare_run_geometry,
)

_ASPECT = 2560 / 1440
_GLASS = {"seed": 417, "shards": 95, "depth": 1.0}
_DIRECTION = "left"
_CRUMBLE = {
    "seed": 123.25,
    "piece_count": 35,
    "crack_complexity": 1.0,
    "weight_mode": 3.0,
    "depth": 0.85,
    "thickness": 0.65,
    "debris": 0.65,
}


def _ctypes_reference(values) -> bytes:
    """The render-thread packing used before TX-01."""
    return bytes((ctypes.c_float * len(values))(*values))


@pytest.fixture(autouse=True)
def _clean_prepared_store():
    PREPARED_GEOMETRY.clear()
    yield
    PREPARED_GEOMETRY.clear()


def test_pack_floats_is_byte_identical_to_ctypes_constructor() -> None:
    values = fracture_vertex_array(fracture_cells(9, 40, _ASPECT), _ASPECT).ravel().tolist()
    assert pack_floats(values) == _ctypes_reference(values)


def test_glass_geometry_matches_the_previous_render_thread_build() -> None:
    # With collisions and re-shattering off, every vertex carries exactly the
    # previous prism data followed by neutral (never-firing) event floats and
    # its shard's depth layer.
    from rendering.quick.transitions.glass_dynamics import LAYER_RANGE

    key = glass_geometry_key(_GLASS, _ASPECT, _DIRECTION)
    reference = fracture_vertex_array(fracture_cells(417, 95, _ASPECT), _ASPECT).ravel().tolist()
    rows = np.frombuffer(build_glass_geometry(key).vertices, dtype=np.float32).reshape(-1, 35)
    assert rows[:, :12].tobytes() == _ctypes_reference(reference)
    stage = np.array((0.0, 0.0, 0.0, 9.0, 1.0, 0.0, 0.0, 0.0), dtype=np.float32)
    assert np.array_equal(rows[:, 12:14], np.broadcast_to((0.0, 9.0), (len(rows), 2)))
    for start in (14, 24):  # both event stages are neutral
        assert np.array_equal(rows[:, start:start + 8], np.broadcast_to(stage, (len(rows), 8)))
        assert np.array_equal(rows[:, start + 8:start + 10], rows[:, 2:4])
    layers = rows[:, 34]
    assert np.all(np.abs(layers) <= LAYER_RANGE + 1e-6) and np.any(layers != 0.0)
    # One layer per shard: every vertex of a shard shares its centre and its layer.
    by_centre = {}
    for centre, layer in zip(map(tuple, rows[:, 2:4]), layers):
        by_centre.setdefault(centre, set()).add(float(layer))
    assert all(len(values) == 1 for values in by_centre.values())


def test_glass_geometry_keys_on_direction_and_depth() -> None:
    # Depth layers (always on), collisions and splits all follow the paths.
    dynamic = {**_GLASS, "depth": 1.0, "collisions": True}
    assert glass_geometry_key(_GLASS, _ASPECT, "left") != glass_geometry_key(_GLASS, _ASPECT, "right")
    assert (glass_geometry_key(_GLASS, _ASPECT, "left")
            != glass_geometry_key({**_GLASS, "depth": 0.4}, _ASPECT, "left"))
    assert glass_geometry_key(dynamic, _ASPECT, "left") != glass_geometry_key(dynamic, _ASPECT, "right")
    assert (glass_geometry_key(dynamic, _ASPECT, "left")
            != glass_geometry_key({**dynamic, "depth": 0.4}, _ASPECT, "left"))
    prepare_run_geometry("glass_shatter", dynamic, (_ASPECT,), "left")
    assert PREPARED_GEOMETRY.get(glass_geometry_key(dynamic, _ASPECT, "left")) is not None


def test_crumble_geometry_matches_the_ctypes_packing_of_its_pure_builders() -> None:
    from rendering.quick.transitions.crumble_dynamics import MOTION_FRAMES, release_motions

    key = crumble_geometry_key(_CRUMBLE, _ASPECT)
    shards = crumble_cells(123.25, 35, _ASPECT, 1.0)
    motions = release_motions(shards, 123.25, 3.0)
    geometry = build_crumble_geometry(key)
    vertices = crumble_vertices(shards, _ASPECT)
    width = vertices.shape[1]
    motion_width = len(motions[0].floats(0))  # aRelease (begin, drift, table row, 0) + aAxis
    rows = np.frombuffer(geometry.chunks, dtype=np.float32).reshape(-1, width + motion_width)
    # Prism and crack columns are exactly the pure builder's; every vertex then
    # carries its own chunk's motion constants, including its motion-table row.
    assert rows[:, :width].tobytes() == _ctypes_reference(vertices.ravel().tolist())
    by_centre = {shard.center: motion.floats(index) for index, (shard, motion) in enumerate(zip(shards, motions))}
    reference = np.asarray([by_centre[(float(x), float(y))] for x, y in vertices[:, 2:4]], dtype=np.float32)
    assert np.array_equal(rows[:, width:], reference)
    # Collisions off: the baked motion table exists (one row per chunk) and is all zero.
    table = np.frombuffer(geometry.motion, dtype=np.float32)
    assert table.size == geometry.chunk_count * MOTION_FRAMES * 4 and not table.any()
    releases = [motion.begin for motion in motions]
    assert geometry.debris == _ctypes_reference(debris_instances(123.25, shards, 0.65, releases=releases))

    no_debris = build_crumble_geometry(crumble_geometry_key({**_CRUMBLE, "debris": 0.0}, _ASPECT))
    assert no_debris.chunks == geometry.chunks
    assert no_debris.debris == b""


def test_prepared_geometry_is_used_without_rebuilding() -> None:
    prepare_run_geometry("glass_shatter", _GLASS, (_ASPECT, _ASPECT, 16 / 10), _DIRECTION)
    key = glass_geometry_key(_GLASS, _ASPECT, _DIRECTION)
    prepared = PREPARED_GEOMETRY.get(key)
    assert prepared is not None
    assert PREPARED_GEOMETRY.get(glass_geometry_key(_GLASS, 16 / 10, _DIRECTION)) is not None

    def _must_not_build(_key):
        raise AssertionError("render thread rebuilt prepared geometry")

    assert PREPARED_GEOMETRY.get_or_build(key, _must_not_build) is prepared


def test_missing_preparation_builds_the_same_bytes_synchronously() -> None:
    key = crumble_geometry_key(_CRUMBLE, _ASPECT)
    built = PREPARED_GEOMETRY.get_or_build(key, build_crumble_geometry)
    assert built == build_crumble_geometry(key)
    assert PREPARED_GEOMETRY.get(key) is built


def test_preparation_failure_is_silent_and_stores_nothing() -> None:
    prepare_run_geometry("crumble", {**_CRUMBLE, "piece_count": 999}, (_ASPECT,))
    prepare_run_geometry("crossfade", {}, (_ASPECT,))
    prepare_run_geometry("glass_shatter", {"seed": 1}, (_ASPECT,), _DIRECTION)
    assert PREPARED_GEOMETRY.get(glass_geometry_key(_GLASS, _ASPECT, _DIRECTION)) is None


def test_prepared_store_is_bounded() -> None:
    cache = PreparedGeometryCache(capacity=2)
    cache.put("a", 1)
    cache.put("b", 2)
    assert cache.get("a") == 1  # refresh "a"
    cache.put("c", 3)
    assert cache.get("b") is None
    assert cache.get("a") == 1 and cache.get("c") == 3


def test_display_manager_prepares_geometry_once_per_batch_on_compute(qt_app) -> None:
    from engine.display_manager import DisplayManager
    from rendering.quick.transitions.request_resolution import RandomTransitionSelection

    submitted: list[tuple] = []

    class _Threads:
        def submit_compute_task(self, func, *args, **kwargs):
            submitted.append((func, args, kwargs))
            return "task"

    class _Settings:
        def get(self, key, default=None):
            if key == "transitions":
                return {
                    "type": "Crossfade",
                    "random_always": True,
                    "pool": {"Crumble": True, "Slide": True},
                }
            if key == "display.hw_accel":
                return True
            return default

        def get_bool(self, key, default=False):
            return bool(self.get(key, default))

    from tests._display_manager_doubles import display_runtime_double, display_unit_double, quick_display_identity

    def _unit(index: int, x: int, width: float, height: float):
        # R-63: the window (and the background item the renderer reads its
        # aspect from) is one logical pixel taller than the monitor rectangle.
        identity = quick_display_identity(index, f"hidden-key-{index}", (x, 0, int(width), int(height)))
        return display_unit_double(
            display_runtime_double(display_identity=identity),
            screen_index=x,
            transition_logical_size=lambda: (width, height + 1.0),
        )

    manager = DisplayManager(settings_manager=_Settings(), thread_manager=_Threads(), runtime_generation=705)
    try:
        manager.displays = [_unit(0, 0, 2560.0, 1440.0), _unit(1, 2560, 1920.0, 1200.0)]
        manager.set_random_transition_selection(RandomTransitionSelection("Crumble"))
        spec = manager.image_batch.resolve()
        assert spec is not None and spec.transition_id == "crumble"
        manager.image_batch.resolve()

        assert len(submitted) == 1
        func, args, kwargs = submitted[0]
        assert func is prepare_display_run_geometry
        assert args[0] == "crumble"
        # Regression (2026-09-23 23:47 trace): keyed on the monitor rectangle,
        # no run ever found its prepared geometry and every Glass/Crumble run
        # built it on the render thread (43-141 ms first moving frames).
        render_aspects = (2560.0 / 1441.0, 1920.0 / 1201.0)
        # Plan 1D.15: each display's own run (its own seed), in display order.
        own = [manager.image_batch.spec_for(unit, spec, manager.image_batch._seed)
               for unit in manager.displays]
        assert args[1] == tuple((dict(display_spec.parameters), aspect)
                                for display_spec, aspect in zip(own, render_aspects))
        assert dict(own[0].parameters)["seed"] != dict(own[1].parameters)["seed"]
        assert args[2] == spec.direction
        assert kwargs == {"category": "transition_geometry"}
        func(*args)
        for display_spec, aspect in zip(own, render_aspects):  # the key QuickCrumbleRenderer asks for
            assert PREPARED_GEOMETRY.get(crumble_geometry_key(dict(display_spec.parameters), aspect)) is not None

        manager.image_batch._forget()
        manager.set_random_transition_selection(RandomTransitionSelection("Slide"))
        assert manager.image_batch.resolve().transition_id == "slide"
        assert len(submitted) == 1
    finally:
        manager.displays = []
        manager.disconnect_monitor_detection()
        manager.deleteLater()
        qt_app.processEvents()


def test_render_thread_takes_the_in_flight_preparation_instead_of_rebuilding() -> None:
    # Regression (2026-09-23 trace): Glass runs started before their COMPUTE
    # preparation finished, so each render thread rebuilt the same geometry
    # under GIL contention (100-130 ms first frames). A render thread that needs
    # a key being prepared must wait for that build, not duplicate it.
    import threading
    import time

    cache = PreparedGeometryCache()
    assert cache.claim("key")
    assert not cache.claim("key")  # one preparation per key

    def finish_later():
        time.sleep(0.05)
        cache.settle("key", "prepared")

    worker = threading.Thread(target=finish_later)
    worker.start()

    def must_not_build(_key):
        raise AssertionError("duplicated an in-flight preparation")

    assert cache.get_or_build("key", must_not_build) == "prepared"
    worker.join()
    assert cache.claim("other") and not cache.claim("key")  # ready keys are not re-claimed


def test_a_failed_preparation_releases_the_waiting_render_thread_at_once() -> None:
    import time

    cache = PreparedGeometryCache()
    assert cache.claim("key")
    cache.settle("key", None)
    built = []
    start = time.perf_counter()
    assert cache.get_or_build("key", lambda key: built.append(key) or "local") == "local"
    assert built == ["key"] and time.perf_counter() - start < 0.05


def test_a_stuck_preparation_only_delays_the_render_thread_by_the_bound() -> None:
    import time

    cache = PreparedGeometryCache()
    assert cache.claim("key")  # never settled
    start = time.perf_counter()
    assert cache.get_or_build("key", lambda key: "local", wait_s=0.05) == "local"
    assert 0.04 < time.perf_counter() - start < 0.5


def test_preparation_always_settles_its_claim() -> None:
    prepare_run_geometry("glass_shatter", _GLASS, (_ASPECT,), _DIRECTION)
    assert PREPARED_GEOMETRY.get(glass_geometry_key(_GLASS, _ASPECT, _DIRECTION)) is not None
    assert not PREPARED_GEOMETRY._in_flight
    # A builder failure settles too, so nothing waits on a dead claim.
    prepare_run_geometry("glass_shatter", {"seed": 1, "shards": 95, "depth": 1.0,
                                           "collisions": True}, (_ASPECT,), "not-a-direction")
    assert not PREPARED_GEOMETRY._in_flight


def test_native_jigsaw_run_finds_the_compute_preparation(qt_app, monkeypatch) -> None:
    # Fix 7 (N5.2h): build_jigsaw_geometry costs ~100 ms of Python. On the product path the display manager builds it
    # on COMPUTE under the key the native run asks for (its own parameters, the background item's aspect), so the GUI
    # thread's run start uploads it and never builds; the native layer's own build is only the fallback.
    from engine.display_manager import DisplayManager
    from rendering.quick.transitions.implementations import jigsaw
    from tests._display_manager_doubles import display_runtime_double, display_unit_double, quick_display_identity

    submitted: list[tuple] = []

    class _Threads:
        def submit_compute_task(self, func, *args, **kwargs):
            submitted.append((func, args, kwargs))
            return "task"

    class _Settings:
        def get(self, key, default=None):
            if key == "transitions":
                return {"type": "Jigsaw Piece Flip", "random_always": False, "activation": {"Jigsaw Piece Flip": True}}
            if key == "display.hw_accel":
                return True
            return default

        def get_bool(self, key, default=False):
            return bool(self.get(key, default))

    width, height = 2560.0, 1441.0  # the background item (R-63 window), the native layer's _logical()
    identity = quick_display_identity(0, "hidden-key-0", (0, 0, 2560, 1440))
    unit = display_unit_double(
        display_runtime_double(display_identity=identity),
        screen_index=0,
        transition_logical_size=lambda: (width, height),
    )
    manager = DisplayManager(settings_manager=_Settings(), thread_manager=_Threads(), runtime_generation=706)
    try:
        manager.displays = [unit]
        spec = manager.image_batch.resolve()
        assert spec is not None and spec.transition_id == "jigsaw"
        assert len(submitted) == 1
        func, args, _kwargs = submitted[0]
        func(*args)  # the COMPUTE task

        def must_not_build(_key):
            raise AssertionError("the native run built the jigsaw geometry on the GUI thread")

        monkeypatch.setattr(jigsaw, "build_jigsaw_geometry", must_not_build)
        own = manager.image_batch.spec_for(unit, spec, manager.image_batch._seed)
        run = SimpleNamespace(request=SimpleNamespace(parameter_dict=lambda: dict(own.parameters)))
        geometry, aspect = jigsaw._run_geometry(run, (width, height))
        assert geometry is not None and aspect == width / height
    finally:
        manager.displays = []
        manager.disconnect_monitor_detection()
        manager.deleteLater()
        qt_app.processEvents()


# --- Page Curl's grid ---------------------------------------------------------------------------------------------------

_PAGE = {"gloss": 0.5, "size": 0.5, "seed": 7, "detail": "High", "samples": 4}
_WIDE, _UPRIGHT = (2560.0, 1441.0), (1440.0, 2561.0)


def _page(size: tuple[float, float], transition: str = "page_curl") -> bytes:
    """The page (Page Curl) or sheet (Membrane Turnover) a start on a display of ``size`` hands to the core."""
    scene = import_module(f"rendering.quick.transitions.implementations.{transition}")

    run = SimpleNamespace(request=SimpleNamespace(parameter_dict=lambda: dict(_PAGE)))
    (grid,) = scene.create_transition_renderer().native_scene(run, size).meshes
    return grid.vertices


def _whole_page(size: tuple[float, float], detail: str = "High") -> bytes:
    from rendering.gl_programs.scene3d import scene3d_detail, scene3d_grid_size, scene3d_grid_vertices

    return pack_floats(scene3d_grid_vertices(*scene3d_grid_size(scene3d_detail(detail), size[0] / size[1])))


@pytest.mark.parametrize("detail", ("High", "Balanced", "Performance", "KAK"))
@pytest.mark.parametrize("size", (_WIDE, _UPRIGHT))
def test_the_page_made_ahead_is_the_shared_grid_to_the_bit(size, detail) -> None:
    from rendering.quick.transitions.run_geometry import build_page_grid, page_grid_key

    assert build_page_grid(page_grid_key({"detail": detail}, size[0] / size[1])) == _whole_page(size, detail)


@pytest.mark.parametrize("transition", ("page_curl", "membrane"))
def test_a_start_takes_the_page_made_ahead_and_makes_a_whole_one_without_it(monkeypatch, transition) -> None:
    from rendering.quick.transitions.run_geometry import has_run_geometry

    assert _page(_WIDE, transition) == _whole_page(_WIDE) and _page(_UPRIGHT, transition) == _whole_page(_UPRIGHT)    # nothing was made ahead
    PREPARED_GEOMETRY.clear()
    assert has_run_geometry(transition)
    prepare_display_run_geometry(transition, [(_PAGE, w / h) for w, h in (_WIDE, _UPRIGHT)], "left")

    def must_not_build(_key):
        raise AssertionError("the start made the page on the GUI thread")

    monkeypatch.setattr(f"rendering.quick.transitions.implementations.{transition}.build_page_grid", must_not_build)
    assert _page(_WIDE, transition) == _whole_page(_WIDE) and _page(_UPRIGHT, transition) == _whole_page(_UPRIGHT)


def test_a_page_still_being_made_as_the_engine_closes_is_finished_and_leaves_nobody_waiting(qt_app, monkeypatch) -> None:
    """Two displays start while the pool makes their page, and the pool is shut down under it: both get the whole page,
    from that one build."""
    import threading

    from core.threading.manager import ThreadManager
    from rendering.quick.transitions import run_geometry
    from rendering.quick.transitions.implementations import page_curl

    key_of, build = run_geometry._BUILDERS["page_curl"]
    begun, go, built = threading.Event(), threading.Event(), []

    def slow(key):
        begun.set()
        go.wait(10.0)
        built.append(key)
        return build(key)

    monkeypatch.setitem(run_geometry._BUILDERS, "page_curl", (key_of, slow))
    monkeypatch.setattr(page_curl, "build_page_grid", lambda key: built.append(key) or build(key))
    threads = ThreadManager()
    try:
        threads.submit_compute_task(prepare_display_run_geometry, "page_curl", ((_PAGE, _WIDE[0] / _WIDE[1]),), "left")
        assert begun.wait(10.0)
        threads.shutdown(wait=False)
        release = threading.Timer(0.05, go.set)
        release.start()
        assert [_page(_WIDE), _page(_WIDE)] == [_whole_page(_WIDE)] * 2
        release.join()
        assert len(built) == 1 and not PREPARED_GEOMETRY._in_flight
    finally:
        go.set()
        threads.shutdown()
