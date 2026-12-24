"""N5.8: the Studio's preview and snapshots draw through the screensaver's own native route.

The rules the Studio adds to the screensaver's route are tested against the route itself (control). Then the real
Studio (its controller and shell) is opened on the hidden native surface (``HiddenStudioSurface``: the scene is
``NativeStudioViewport``, the only Studio scene there is). The values are whatever the mode's activation resolves to;
none is read, listed or pinned here.
"""
from __future__ import annotations

import sys
import time
from types import SimpleNamespace

import numpy as np
import pytest

SIZE = (960, 540)
#: The largest level the screensaver route's own parity proof shows in translucent pixels (unmasked here).
TRANSLUCENT_LEVEL = 2


# ------------------------------------------------------------------------------------------------- the rules

def test_studio_reflection_introduces_a_new_wallpaper_settled_and_keeps_it_through_a_reset():
    from rendering.native.extruded_spectrum_values import Reflection
    from ui.studio.native_viewport import StudioReflection

    first, second = {"identity": "a"}, {"identity": "b"}
    studio = StudioReflection()
    assert studio.step(first, 10.0, 2.0) == (1.0, None)
    assert studio.step(second, 11.0, 2.0) == (1.0, None)          # a later wallpaper is settled too
    assert studio.step(second, 11.0, 2.0) == (1.0, None)          # the same frame again changes nothing
    studio.reset()                                                # released; the introduced identity is kept
    assert studio.settled == "b" and studio.step(second, 12.0, 2.0)[0] == 0.0
    control = Reflection()                                        # the screensaver's fades a first one in
    assert control.step(first, 10.0, 2.0)[0] == 0.0


def test_the_studio_route_admits_its_frame_as_present_and_current():
    from core.settings.visualizer_mode_registry import VISUALIZER_MODE_IDS
    from core.visualizer_engine.packet_abi import FLAG_PRESENT_FRAME, FLAG_SOURCE_CURRENT
    from rendering.quick.visualizer.native_route import NativeVisualizerRoute
    from ui.studio.native_viewport import StudioVisualizerRoute
    from widgets.spotify_visualizer.mode_capabilities import requires_authoritative_first_source

    gated = [mode_id for mode_id in VISUALIZER_MODE_IDS if requires_authoritative_first_source(mode_id)]
    assert gated
    # A Studio frame: no live source of its own activation, not marked present.
    logical = SimpleNamespace(mode_id=gated[0], playing=True, present_frame=False, changed=True,
                              mode_reveal_ready=True, engine_generation=1, activation_id=1,
                              source_generation=7, source_activation_id=1)
    studio = StudioVisualizerRoute.admission_flags(object.__new__(StudioVisualizerRoute), logical)
    assert studio & FLAG_PRESENT_FRAME and studio & FLAG_SOURCE_CURRENT
    control = NativeVisualizerRoute.admission_flags(object.__new__(NativeVisualizerRoute), logical)
    assert not control & FLAG_PRESENT_FRAME and not control & FLAG_SOURCE_CURRENT


def test_a_late_first_frame_fades_in_on_the_screensaver_and_never_in_the_studio_or_a_capture():
    from rendering.quick.visualizer.native_capture import capture_route_type
    from rendering.quick.visualizer.native_route import NativeVisualizerRoute
    from ui.studio.native_viewport import StudioVisualizerRoute

    assert NativeVisualizerRoute.late_first_frame_fades                                       # control
    assert not StudioVisualizerRoute.late_first_frame_fades
    assert not capture_route_type().late_first_frame_fades
    assert issubclass(StudioVisualizerRoute, NativeVisualizerRoute)                          # one route, not two
    assert issubclass(capture_route_type(), NativeVisualizerRoute)


def test_a_capture_makes_a_build_in_one_record_only_once_the_core_has_compiled_it(monkeypatch):
    """24 Dec (the drawing core's audit, finding 5): asked for at the publication, the first record compiled the whole
    program in its one hidden frame. Every build is treated so, a second program of the same mode as well."""
    from rendering.quick.visualizer import native_route
    from rendering.quick.visualizer.native_capture import capture_route_type

    calls, status = [], SimpleNamespace(warm_pending=0, prime_unfinished=0)
    item = SimpleNamespace(diagnostic_warm_all=calls.append)
    monkeypatch.setattr(native_route.NativeVisualizerRoute, "sync", lambda self, *, published=True: published)
    capture, live = (object.__new__(kind) for kind in (capture_route_type(), native_route.NativeVisualizerRoute))
    capture._content = None
    assert not capture.sync(published=False)                              # nothing bound yet
    for route in (capture, live):
        route._content = SimpleNamespace(item=item, composite=SimpleNamespace(content_status=lambda: status))
    for _program in range(2):
        del calls[:]
        assert capture.sync() and calls == []                             # the next record is the build's
        status.warm_pending, status.prime_unfinished = 9, 9
        for left in (9, 5, 1):                                            # compiling on the core's own threads
            status.prime_unfinished = left
            capture.sync()
            assert calls == []
        status.prime_unfinished = 0
        live.sync()
        assert calls == []                                                # a live card keeps its small records
        capture.sync()
        capture.sync()
        assert calls == [True]
        status.warm_pending = 0                                           # that record made them all
        capture.sync()
        assert calls == [True, False]
    status = None
    capture.sync()                                                        # the content draws no mode


def test_a_mode_frame_alone_is_carried_as_one_present_instant():
    from ui.studio.native_viewport import studio_presentation, studio_snapshot
    from widgets.spotify_visualizer.render_state import OscilloscopeFrame, VisualizerLogicalFrame

    state = OscilloscopeFrame(points=np.zeros((2, 2), np.float32).tobytes(), trace_alphas=(1.0,))
    snapshot = studio_snapshot(SimpleNamespace(mode_state=state),
                               studio_presentation(state.mode_id, (320.0, 180.0), None, (), dpr=1.0), 3)
    logical = snapshot.logical
    assert isinstance(logical, VisualizerLogicalFrame) and logical.mode_state is state
    assert (logical.mode_id, logical.present_frame, logical.mode_reveal_ready) == (state.mode_id, True, True)
    assert snapshot.logical_revision == 3
    again = studio_snapshot(logical, snapshot.presentation, 4)                               # a whole frame as is
    assert again.logical is logical


def test_the_studio_window_is_hosted_on_the_native_core(monkeypatch):
    from rendering.quick import bootstrap
    from ui.studio import surface

    core, calls, shells, errors = object(), [], [], []
    hosted = {"answer": None, "core": core}

    def host_or_quit(window, *, reason, degraded):
        calls.append((reason, window.isVisible(), "Bubble Studio" in degraded))
        return hosted["answer"]

    monkeypatch.setattr(bootstrap, "host_or_quit_quick_window", host_or_quit)
    monkeypatch.setattr(bootstrap, "native_core", lambda: hosted["core"])
    monkeypatch.setattr(surface, "StudioShellHost",
                        lambda *args, **kwargs: shells.append(kwargs) or SimpleNamespace(viewport=None))
    monkeypatch.setattr(surface.logger, "error", lambda message, *args: errors.append(message % args))
    controller = SimpleNamespace(bridge=None, adapter=SimpleNamespace(title="Bubble", mode_id="bubble"))
    windows = []
    for answer, held in ((None, core), ("hosted", core), (None, None)):
        hosted["answer"], hosted["core"] = answer, held
        windows.append(surface.StudioWindowSurface(controller).window)
    # Handed to the core before its first show, a refusal logged as the Studio's; the shell is given the core only
    # when the core hosts the window (control: refused, and no core at all).
    assert calls == [("studio_window", False, True)] * 3
    assert [kwargs.get("native_core") for kwargs in shells] == [None, core, None]
    # A degraded display (no core) says once that the Studio does not open; a loaded core says nothing here (a
    # refused window is the host's to log).
    assert len(errors) == 1 and "Bubble Studio does not open" in errors[0]
    for window in windows:
        window.deleteLater()


def test_a_studio_shell_with_no_native_core_does_not_open():
    from ui.studio.surface import StudioShellHost

    with pytest.raises(RuntimeError, match="native core"):
        StudioShellHost(None, None, native_core=None, mode_id="bubble")
    with pytest.raises(Exception) as other:            # control: given a core, the guard passes (no window here)
        StudioShellHost(None, None, native_core=object(), mode_id="bubble")
    assert "native core" not in str(other.value)


def test_a_refused_window_is_logged_as_what_it_shows_instead(monkeypatch):
    from rendering.quick import bootstrap

    class Refusing:
        def attach_host(self, _window):
            raise RuntimeError("refused")

    errors = []
    monkeypatch.setattr(bootstrap._owner, "core", Refusing())
    monkeypatch.setattr(bootstrap._owner, "backend", SimpleNamespace(api="opengl"))
    monkeypatch.setattr(bootstrap._owner, "unhosted_windows", set())
    monkeypatch.setattr(bootstrap, "_logger", lambda: SimpleNamespace(
        error=lambda m, *a: errors.append(m % a), critical=lambda m, *a: errors.append(m % a)))
    if sys.platform == "linux":
        # Linux refuses a window the core cannot host (and asks the application to quit) instead of degrading, so
        # there is no "what it shows instead" wording to log: the refusal names the cause.
        quits = []
        monkeypatch.setattr("engine.runtime_destruction.request_application_quit", quits.append)
        with pytest.raises(RuntimeError, match="could not be hosted"):
            bootstrap.host_quick_window(object(), degraded="the X Studio does not open")
        assert quits == ["quick_backend_start_failed"] and "refused" in errors[0]
        return
    assert bootstrap.host_quick_window(object(), degraded="the X Studio does not open") is None
    assert bootstrap.host_quick_window(object()) is None                       # control: a display window's wording
    assert "X Studio does not open" in errors[0] and "photos" not in errors[0]
    assert "photos" in errors[1]


# --------------------------------------------------------------------------------------- the real Studio drawn

def _open(mode, surface_type):
    from core.settings.visualizer_presets import resolve_visualizer_activation_payload
    from tools.waveform_studio_capture import MemoryStore, NoPresence
    from ui.studio.controller import StudioController
    from ui.studio.registry import create_adapter
    from ui.studio.theme import studio_theme

    values = dict(resolve_visualizer_activation_payload({"mode": mode}, mode=mode).resolved_config)
    adapter = create_adapter(mode)
    adapter.recorded_clips = lambda: ()
    surfaces = []

    def factory(controller):
        surfaces.append(surface_type(controller, size=SIZE, present_on_show=False))
        return surfaces[0]

    controller = StudioController(adapter, MemoryStore(values, "fixture"), NoPresence(), factory,
                                  theme_provider=studio_theme)
    assert controller.open()
    return controller, surfaces[0]


@pytest.fixture(scope="module")
def spectrum_frame(native_core):
    """One real Studio frame of Spectrum (its adapter's evaluator on the mode's resolved values)."""
    from core.settings.visualizer_presets import resolve_visualizer_activation_payload
    from ui.studio.registry import create_adapter

    values = dict(resolve_visualizer_activation_payload({"mode": "spectrum"}, mode="spectrum").resolved_config)
    evaluator = create_adapter("spectrum").create_evaluator()
    evaluator.select(evaluator.fixtures()[0].id)
    yield evaluator.evaluate(1.0, values)
    evaluator.release()


def _snapshot(frame, dpr):
    from ui.studio.native_viewport import studio_presentation, studio_snapshot

    return studio_snapshot(frame, studio_presentation("spectrum", (200.0, 120.0), None, (), dpr=dpr), 1)


def _capture(capture, frame, dpr):
    from rendering.quick.visualizer.native_capture import CaptureIdentity

    return capture.capture(_snapshot(frame, dpr), CaptureIdentity("spectrum"), (round(200 * dpr), round(120 * dpr)),
                           dpr=dpr)


def test_the_product_grows_the_hidden_host_only_for_new_supported_screen_bounds(native_core, monkeypatch):
    from rendering.quick import bootstrap
    from rendering.quick.visualizer import native_capture as captures

    captures._close_host()
    extent = [320, 180]
    monkeypatch.setattr(captures, "product_capture_extent", lambda: tuple(extent))
    host, ratio = captures._canvas_host(320, 180)
    assert ratio == 1.0 and bootstrap.native_hidden_host_size()[:2] == tuple(extent)
    assert captures._canvas_host(64, 64)[0] is host
    with pytest.raises(RuntimeError, match="smaller than the capture"):
        captures._canvas_host(321, 180)
    assert not host.closed
    extent[:] = [480, 270]
    replacement, ratio = captures._canvas_host(400, 240)
    assert host.closed and replacement is not host and ratio == 1.0
    assert bootstrap.native_hidden_host_size()[:2] == (480, 270)
    extent[:] = [320, 360]
    taller, _ = captures._canvas_host(300, 300)
    assert replacement.closed and bootstrap.native_hidden_host_size()[:2] == (480, 360)
    assert captures._canvas_host(64, 64)[0] is taller
    # Current screens cannot authorize a width miss, even if their height has grown.
    extent[:] = [320, 400]
    with pytest.raises(RuntimeError, match="smaller than the capture"):
        captures._canvas_host(481, 380)
    assert not taller.closed and bootstrap.native_hidden_host_size()[:2] == (480, 360)


def _finish_started(capture):
    from rendering.quick import bootstrap
    from rendering.quick.visualizer.native_capture import CAPTURE_FRAMES

    for _ in range(CAPTURE_FRAMES):
        rows = capture.step()
        if rows is not None:
            return rows
        bootstrap.native_core().wait_jobs_idle(2000)
    pytest.fail("started native capture never completed")


def test_supported_growth_retires_real_scenes_and_draws_again(native_core, spectrum_frame, monkeypatch):
    from rendering.quick import bootstrap
    from rendering.quick.visualizer import native_capture as captures
    from ui.studio.native_viewport import StudioVisualizerRoute

    captures._close_host()
    extent, checked = [320, 180], []
    monkeypatch.setattr(captures, "product_capture_extent", lambda: checked.append(True) or tuple(extent))
    first, second = [captures.NativeFrameCapture(StudioVisualizerRoute) for _ in range(2)]
    try:
        reference = _capture(first, spectrum_frame, 1.0)
        assert (reference[:, :, :3].max(axis=2) > 8).sum() > 500
        _capture(second, spectrum_frame, 1.0)
        host, routes, retired = first._host, (first.route, second.route), []
        close = bootstrap.close_native_hidden_host

        def retiring():
            retired.append((first.route is None, second.route is None, all(route.closed for route in routes),
                            not host.closed))
            close()

        monkeypatch.setattr(bootstrap, "close_native_hidden_host", retiring)
        extent[:] = [480, 270]
        rows = _capture(first, spectrum_frame, 2.0)
        assert rows.shape == (240, 400, 4) and (rows[:, :, :3].max(axis=2) > 8).sum() > 2000
        assert retired == [(True, True, True, True)] and host.closed
        replacement = first._host
        assert np.array_equal(_capture(second, spectrum_frame, 1.0), reference)
        assert second._host is replacement and len(checked) == 2
        assert captures._host_ratio(replacement, 1.0) == 1.0
    finally:
        first.close()
        second.close()


def test_growth_waits_for_another_real_job_and_keeps_multiple_waiters(native_core, spectrum_frame, monkeypatch):
    from rendering.quick import bootstrap
    from rendering.quick.visualizer import native_capture as captures
    from ui.studio.native_viewport import StudioVisualizerRoute

    captures._close_host()
    extent = [320, 180]
    monkeypatch.setattr(captures, "product_capture_extent", lambda: tuple(extent))
    active, first, second = [captures.NativeFrameCapture(StudioVisualizerRoute) for _ in range(3)]
    try:
        reference = _capture(active, spectrum_frame, 1.0)
        _capture(first, spectrum_frame, 1.0)          # idle requester already owns a retained scene
        _capture(second, spectrum_frame, 1.0)
        active.begin(_snapshot(spectrum_frame, 1.5), captures.CaptureIdentity("spectrum"), (300, 180), dpr=1.5)
        assert active.step() is None
        host, job, route = active._host, active._job, active.route
        extent[:] = [480, 270]
        for waiter in (first, second):
            waiter.begin(_snapshot(spectrum_frame, 2.0), captures.CaptureIdentity("spectrum"), (400, 240), dpr=2.0)
            assert waiter.busy and waiter.step() is None
        assert active._job is job and active.route is route and not host.closed
        assert captures._host_ratio(host, 1.0) == 1.5
        assert _finish_started(active).shape == (180, 300, 4)
        assert not active.busy and captures._host_ratio(host, 1.0) == 1.0
        assert _finish_started(first).shape == (240, 400, 4) and host.closed and route.closed
        assert second.busy                         # another growth's scene retirement kept this pending request
        assert _finish_started(second).shape == (240, 400, 4)
        assert first._host is second._host
        assert np.array_equal(_capture(active, spectrum_frame, 1.0), reference)
    finally:
        for capture in (active, first, second):
            capture.close()


def test_fitting_overlap_and_self_replacement_serialize_the_shared_host(native_core, spectrum_frame, monkeypatch):
    from rendering.quick import bootstrap
    from rendering.quick.visualizer import native_capture as captures
    from ui.studio.native_viewport import StudioVisualizerRoute

    captures._close_host()
    checked = []
    monkeypatch.setattr(captures, "product_capture_extent", lambda: checked.append(True) or (480, 270))
    first, second = [captures.NativeFrameCapture(StudioVisualizerRoute) for _ in range(2)]
    try:
        reference_first = _capture(first, spectrum_frame, 1.5)
        reference_second = _capture(second, spectrum_frame, 2.0)
        first.begin(_snapshot(spectrum_frame, 1.5), captures.CaptureIdentity("spectrum"), (300, 180), dpr=1.5)
        assert first.step() is None
        host, job = first._host, first._job
        second.begin(_snapshot(spectrum_frame, 2.0), captures.CaptureIdentity("spectrum"), (400, 240), dpr=2.0)
        assert second.busy and second._job is None and second.step() is None
        assert not second._root.isVisible() and first._root.isVisible()
        assert captures._active() is first and first._job is job and captures._host_ratio(host, 1.0) == 1.5
        # Direct tool host calls require exclusivity, including fitting reservations and claims.
        for operation in (captures._close_host, lambda: captures.reserve_hidden_host(480, 270),
                          lambda: captures.claim_hidden_host(object(), 480, 270)):
            with pytest.raises(RuntimeError, match="finish it before tool host changes"):
                operation()
            assert first._job is job and not host.closed and captures._active() is first
        # Explicit replacement of the active owner's job restores its old ratio before its next begin.
        first.begin(_snapshot(spectrum_frame, 1.0), captures.CaptureIdentity("spectrum"), (200, 120), dpr=1.0)
        assert first._job is not job and second.busy and captures._host_ratio(host, 1.0) == 1.0
        first.begin(_snapshot(spectrum_frame, 1.5), captures.CaptureIdentity("spectrum"), (300, 180), dpr=1.5)
        assert np.array_equal(_finish_started(first), reference_first)
        assert captures._active() is None and not first._root.isVisible()
        assert np.array_equal(_finish_started(second), reference_second)
        assert captures._active() is None and captures._host_ratio(host, 1.0) == 1.0
        assert first._host is second._host and len(checked) == 1
        assert bootstrap.native_hidden_host_size()[:2] == (480, 270)
    finally:
        first.close()
        second.close()


def test_first_capture_retains_explicit_tool_extent_contract(native_core, monkeypatch):
    from rendering.quick import bootstrap
    from rendering.quick.visualizer import native_capture as captures

    captures._close_host()
    monkeypatch.setattr(captures, "product_capture_extent", lambda: (320, 180))
    host, ratio = captures._canvas_host(400, 240)
    assert ratio == 1.0 and bootstrap.native_hidden_host_size()[:2] == (400, 240)
    # Subsequent product growth still needs screen support; this original tool allocation grants no override.
    with pytest.raises(RuntimeError, match="do not support"):
        captures._canvas_host(401, 240)
    assert not host.closed


def test_pending_growth_close_timeout_and_replacement_preserve_active_ratio(native_core, spectrum_frame, monkeypatch):
    from rendering.quick.visualizer import native_capture as captures
    from ui.studio.native_viewport import StudioVisualizerRoute

    captures._close_host()
    extent = [320, 180]
    monkeypatch.setattr(captures, "product_capture_extent", lambda: tuple(extent))
    active, waiting = [captures.NativeFrameCapture(StudioVisualizerRoute) for _ in range(2)]
    try:
        _capture(waiting, spectrum_frame, 1.0)
        active.begin(_snapshot(spectrum_frame, 1.5), captures.CaptureIdentity("spectrum"), (300, 180), dpr=1.5)
        host, job = active._host, active._job
        extent[:] = [480, 270]
        for finish in ("timeout", "replace", "close"):
            waiting.begin(_snapshot(spectrum_frame, 2.0), captures.CaptureIdentity("spectrum"), (400, 240), dpr=2.0)
            assert waiting.busy and captures._host_ratio(host, 1.0) == 1.5
            if finish == "timeout":
                monkeypatch.setattr(captures, "CAPTURE_FRAMES", 1)
                assert waiting.step() is None
                with pytest.raises(RuntimeError, match="remained busy"):
                    waiting.step()
                monkeypatch.setattr(captures, "CAPTURE_FRAMES", 600)
            elif finish == "replace":
                with pytest.raises(RuntimeError, match="do not support"):
                    waiting.begin(_snapshot(spectrum_frame, 2.0), captures.CaptureIdentity("spectrum"), (481, 240))
            else:
                waiting.close()
            assert not waiting.busy and active._job is job and not host.closed
            assert captures._host_ratio(host, 1.0) == 1.5
        assert _finish_started(active).shape == (180, 300, 4)
    finally:
        active.close()
        waiting.close()


def test_growth_refuses_residents_and_synchronous_contention_without_losing_jobs(native_core, spectrum_frame,
                                                                                monkeypatch):
    from rendering.quick.visualizer import native_capture as captures
    from ui.studio.native_viewport import StudioVisualizerRoute

    captures._close_host()
    extent = [320, 180]
    monkeypatch.setattr(captures, "product_capture_extent", lambda: tuple(extent))
    active, waiting = [captures.NativeFrameCapture(StudioVisualizerRoute) for _ in range(2)]
    owner = object()
    try:
        host = captures.claim_hidden_host(owner, 320, 180)
        extent[:] = [480, 270]
        with pytest.raises(RuntimeError, match="resident hidden host"):
            _capture(waiting, spectrum_frame, 2.0)
        assert not host.closed and not waiting.busy
        captures.release_hidden_host(owner)
        active.begin(_snapshot(spectrum_frame, 1.0), captures.CaptureIdentity("spectrum"), (200, 120))
        job = active._job
        with pytest.raises(RuntimeError, match="before synchronous capture"):
            _capture(waiting, spectrum_frame, 2.0)
        assert active._job is job and not host.closed and not waiting.busy
        waiting.begin(_snapshot(spectrum_frame, 2.0), captures.CaptureIdentity("spectrum"), (400, 240))
        assert waiting.busy
        active.close()                              # owner close releases a pending growth, too
        assert _finish_started(waiting).shape == (240, 400, 4)
    finally:
        captures.release_hidden_host(owner)
        active.close()
        waiting.close()


def test_a_closed_resident_claim_refuses_capture_until_released(native_core, spectrum_frame, monkeypatch):
    from rendering.quick import bootstrap
    from rendering.quick.visualizer import native_capture as captures
    from ui.studio.native_viewport import StudioVisualizerRoute

    captures._close_host()
    monkeypatch.setattr(captures, "product_capture_extent", lambda: (320, 180))
    owner = object()
    capture = captures.NativeFrameCapture(StudioVisualizerRoute)
    try:
        host = captures.claim_hidden_host(owner, 320, 180)
        bootstrap.close_native_hidden_host()        # stale owner claim must not authorize a replacement
        with pytest.raises(RuntimeError, match="owner must release"):
            _capture(capture, spectrum_frame, 1.0)
        assert host.closed and bootstrap.native_hidden_host_size() is None and not capture.busy
        captures.release_hidden_host(owner)
        assert _capture(capture, spectrum_frame, 1.0).shape == (120, 200, 4)
    finally:
        captures.release_hidden_host(owner)
        capture.close()


def test_a_tool_close_drops_every_capture_scene_before_the_host_goes(native_core, spectrum_frame, monkeypatch):
    from rendering.quick import bootstrap
    from rendering.quick.visualizer.native_capture import NativeFrameCapture, claim_hidden_host, release_hidden_host
    from ui.studio.native_viewport import StudioVisualizerRoute

    capture = NativeFrameCapture(StudioVisualizerRoute)
    owner = object()
    try:
        assert (_capture(capture, spectrum_frame, 1.0)[:, :, :3].max(axis=2) > 8).sum() > 500
        route, seen = capture.route, []
        close = bootstrap.close_native_hidden_host

        def recording_close():
            seen.append((capture.route is None, route.closed))
            close()

        monkeypatch.setattr(bootstrap, "close_native_hidden_host", recording_close)
        size = bootstrap.native_hidden_host_size()
        claim_hidden_host(owner, size[0] + 8, size[1])                            # a tool's other size: a close
        # The scene's route (its composites) went while the host lived (pre-fix: closed with the host, then dropped).
        assert seen == [(True, True)]
    finally:
        release_hidden_host(owner)
        capture.close()


def test_a_capture_ended_mid_tile_at_another_ratio_leaves_the_host_at_its_own(native_core, spectrum_frame):
    from rendering.quick.visualizer.native_capture import CaptureIdentity, NativeFrameCapture, _host_ratio
    from ui.studio.native_viewport import StudioVisualizerRoute

    reference_capture = NativeFrameCapture(StudioVisualizerRoute)
    reference = _capture(reference_capture, spectrum_frame, 1.0)
    reference_capture.close()
    # Closed while its 1.5 tile is pending (pre-fix: the host stayed at 1.5 and the next 1.0 crop was wrong).
    pending = NativeFrameCapture(StudioVisualizerRoute)
    pending.begin(_snapshot(spectrum_frame, 1.5), CaptureIdentity("spectrum"), (300, 180), dpr=1.5)
    host = pending._host
    assert _host_ratio(host, 1.0) == 1.5                                          # control: the tile's ratio was set
    assert pending.step() is None
    pending.close()
    assert _host_ratio(host, 1.0) == 1.0
    # A frame that raises mid-tile restores it too.
    failing = NativeFrameCapture(StudioVisualizerRoute)
    failing.begin(_snapshot(spectrum_frame, 1.5), CaptureIdentity("spectrum"), (300, 180), dpr=1.5)

    def broken(_count=1):
        raise RuntimeError("frame failed")

    failing._host.frames = broken
    with pytest.raises(RuntimeError, match="frame failed"):
        failing.step()
    del failing._host.frames
    assert _host_ratio(host, 1.0) == 1.0
    failing.close()
    after = NativeFrameCapture(StudioVisualizerRoute)
    try:
        assert np.array_equal(_capture(after, spectrum_frame, 1.0), reference)
    finally:
        after.close()


def test_closing_a_capture_runs_one_host_frame_once_its_scene_is_gone(native_core, spectrum_frame):
    from rendering.quick.visualizer.native_capture import NativeFrameCapture
    from ui.studio.native_viewport import StudioVisualizerRoute

    capture = NativeFrameCapture(StudioVisualizerRoute)
    _capture(capture, spectrum_frame, 1.0)
    host, calls = capture._host, []
    frames = host.frames

    def recording(count=1):
        calls.append(capture.route is None)
        frames(count)

    host.frames = recording
    try:
        capture.close()
    finally:
        del host.frames
    # The snapshot's nodes (textures, meshes) are released now, not at the next capture (pre-fix: no frame).
    assert calls == [True]


class _Composite:
    def __init__(self):
        self.draws, self.accepted, self.rejected = 0, 0, 0

    def content_status(self):
        return SimpleNamespace(draws=self.draws)

    def state(self):
        return {"mode": {"accepted": self.accepted, "admission_rejected": self.rejected}, "spectrum": None}


def test_a_draw_counts_only_once_the_published_frame_was_accepted():
    from rendering.quick.visualizer.native_capture import DrawWatch

    composite = _Composite()
    composite.draws, composite.accepted = 5, 3
    route = SimpleNamespace(trace_composite=composite)
    watch = DrawWatch()
    watch.arm(route)
    composite.draws = 6                       # a retained older record drew (a card change before the accept)
    naive = composite.content_status().draws > 5
    assert naive and not watch.drew(route)    # control: the draw count alone takes the older frame
    composite.accepted = 4                    # accepted with no draw yet
    assert not watch.drew(route)
    composite.draws = 7                       # the accepted frame's record drew
    assert watch.drew(route)
    # A composite made after the arm (no status at the publish) never takes a first count of 0 as a draw.
    route.trace_composite = None
    watch.arm(route)
    fresh = _Composite()
    route.trace_composite = fresh
    assert not watch.drew(route)
    fresh.draws, fresh.accepted = 1, 1
    assert watch.drew(route)
    # A frame the admission rule rejected is reported, never waited on as if it might draw.
    watch.arm(route)
    fresh.draws, fresh.rejected = 2, 1
    with pytest.raises(RuntimeError, match="admission"):
        watch.drew(route)


@pytest.mark.parametrize("mode", ["waveform_ribbon", "extruded_bubble"])
def test_the_native_studio_preview_publishes_every_ported_modes_frame(native_core, mode):
    # Waveform's frame carries the Studio card's framed view (the route holds a frame without it) and Extruded
    # Bubble's drift families their source-free descriptors (the core refuses a live source): both drawn, none failed.
    from ui.studio.surface import HiddenStudioSurface

    controller, surface = _open(mode, HiddenStudioSurface)
    try:
        end, live = time.perf_counter() + 15.0, None
        route = surface.viewport.route
        while time.perf_counter() < end:
            surface.pump()
            if live is None and route.published:
                live = time.perf_counter()
            if live is not None and time.perf_counter() - live > 0.5:
                break
            time.sleep(0.005)
        assert type(surface.viewport).__name__ == "NativeStudioViewport"
        assert route.published and not route.failed, (route.published, route.failed, route.failures)
        pixels = surface.grab()
        viewport = surface.viewport
        origin = viewport.mapToScene(viewport.boundingRect().topLeft())
        x, y = int(round(origin.x())), int(round(origin.y()))
        crop = pixels[y:y + int(viewport.height()), x:x + int(viewport.width()), :3]
        assert (crop.max(axis=2) > 8).sum() > 1000
    finally:
        controller.close()
        surface.retire()


@pytest.mark.parametrize("ratio", (1.0, 1.25, 1.5, 2.0))
@pytest.mark.parametrize("slot_origin, slot_size, extent", (
    ((0.0, 0.0), (1001.0, 540.0), (16.0, 9.0)),        # the reported failure: a frame 16.5 px in
    ((312.4, 57.3), (977.0, 611.0), (16.0, 9.0)),      # a slot itself between pixels
    ((0.0, 0.0), (640.0, 999.0), (4.0, 3.0)),          # letterboxed vertically, odd remainder
    ((10.0, 20.0), (800.0, 450.0), None),               # no extent: the whole slot
))
def test_the_studio_viewport_lies_on_whole_device_pixels(slot_origin, slot_size, extent, ratio):
    from ui.studio.surface import whole_pixel_frame

    x, y, width, height = whole_pixel_frame(slot_origin, slot_size, extent, ratio)
    for value in (slot_origin[0] + x, slot_origin[1] + y, width, height):
        assert abs(value * ratio - round(value * ratio)) < 1e-9
    # Still the letterbox: centred and fitting the slot to within a device pixel.
    assert -1.0 / ratio <= x and x + width <= slot_size[0] + 1.0 / ratio
    assert -1.0 / ratio <= y and y + height <= slot_size[1] + 1.0 / ratio
    assert abs((x + width / 2.0) - slot_size[0] / 2.0) <= 1.0 / ratio
    assert abs((y + height / 2.0) - slot_size[1] / 2.0) <= 1.0 / ratio
    if extent is not None:
        assert min(abs(width - slot_size[0]), abs(height - slot_size[1])) <= 1.0 / ratio


@pytest.mark.parametrize("mode", ["bubble", "spectrum", "extruded_bubble"])
def test_the_studio_card_is_whole_pixels_in_a_window_whose_framebuffer_is_not_its_size_times_the_ratio(mode):
    # The operator's Studio (30 Nov): 805 logical rows at 150 % are 1208 framebuffer rows, so the route counts pixels
    # at 1208 / 805, not 1.5. A viewport snapped at 1.5 lay 224 px down at 1.5 but 224.07 at the framebuffer's ratio:
    # "not a whole-pixel image of the window's: [0.0, -1.0, 983.907...]" (screensaver.log), every Studio, both APIs.
    from rendering.native.composite import composite_geometry, window_pixel_ratio
    from rendering.native.spectrum import spectrum_presentation
    from rendering.quick.visualizer.native_route import content_host_origin
    from ui.studio.native_viewport import studio_presentation
    from ui.studio.surface import whole_pixel_frame, window_framebuffer_ratio

    window, dpr = (1500.0, 805.0), 1.5
    ratio = window_framebuffer_ratio(window, dpr)
    pixels = (2250, 1208)
    assert ratio == window_pixel_ratio(window, pixels)

    def card(snap_ratio, slot_origin, slot_size):
        x, y, width, height = whole_pixel_frame(slot_origin, slot_size, (16.0, 9.0), snap_ratio)
        presentation = studio_presentation(mode, (width, height), None, (), dpr=dpr)
        geometry = composite_geometry(presentation, quad_aligned=True, pixel_ratio=ratio)
        return spectrum_presentation(presentation, geometry, window_size=window, window_pixels=pixels,
                                     host_origin=content_host_origin(presentation),
                                     item_origin=(slot_origin[0] + x, slot_origin[1] + y), scene_item=True)

    with pytest.raises(ValueError, match="whole-pixel"):          # control: snapped at the device pixel ratio
        card(dpr, (300.0, 149.0 + 1.0 / 3.0), (1100.0, 611.0))
    for slot_y in [v / 3.0 for v in range(0, 600, 7)]:
        for slot_height in (500.0, 533.0, 611.0):
            card(ratio, (300.0, slot_y), (1100.0, slot_height))


@pytest.mark.parametrize("size, dpr", [((1500, 805), 1.5), ((1501, 803), 1.5), ((1333, 777), 1.75)])
@pytest.mark.parametrize("mode", ["bubble", "oscilloscope"])
def test_the_native_studio_preview_draws_in_a_window_whose_framebuffer_is_not_its_size_times_the_ratio(
        native_core, mode, size, dpr):
    # Live, through the real shell: the shell's layout moves the slot's ancestors after the first fit (scene y 41 to
    # 149), and the window's framebuffer is its own rounding of size x ratio (Qt's half up; the hidden host's
    # Python round), so the viewport is refitted on both. Pre-fix: "the native route failed drawing", every mode.
    from ui.studio.surface import HiddenStudioSurface

    def surface_type(controller, **kwargs):
        return HiddenStudioSurface(controller, **dict(kwargs, size=size, dpr=dpr))

    controller, surface = _open(mode, surface_type)
    errors = []
    surface.viewport.renderError.connect(errors.append)
    try:
        route, end = surface.viewport.route, time.perf_counter() + 15.0
        while time.perf_counter() < end and not route.published:
            surface.pump()
            time.sleep(0.005)
        surface.pump(3)
        assert route.published and not route.failed and not errors, (route.failed, errors)
        viewport = surface.viewport
        origin = viewport.mapToScene(viewport.boundingRect().topLeft())
        x, y = int(round(origin.x() * dpr)), int(round(origin.y() * dpr))
        crop = surface.grab()[y:y + int(viewport.height() * dpr), x:x + int(viewport.width() * dpr), :3]
        assert (crop.max(axis=2) > 8).sum() > 1000
    finally:
        controller.close()
        surface.retire()
