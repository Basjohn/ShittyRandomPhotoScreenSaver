"""N5.8: the Studio's preview and snapshots draw through the screensaver's own native route.

The rules the Studio adds to the screensaver's route are tested against the route itself (control). Then the real
Studio (its controller and shell) is opened twice on the same in-memory values: on the hidden native surface
(``HiddenStudioSurface``: the scene is ``NativeStudioViewport``) and on the GL offscreen surface
(``OffscreenStudioSurface``: the mode's Python renderer). The two viewports are judged by the native parity rule (a).
The values are whatever the mode's activation resolves to; none is read, listed or pinned here.
"""
from __future__ import annotations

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

    core, calls, shells = object(), [], []
    hosted = {"answer": None}

    def host_or_quit(window, *, reason):
        calls.append((reason, window.isVisible()))
        return hosted["answer"]

    monkeypatch.setattr(bootstrap, "host_or_quit_quick_window", host_or_quit)
    monkeypatch.setattr(bootstrap, "native_core", lambda: core)
    monkeypatch.setattr(surface, "StudioShellHost",
                        lambda *args, **kwargs: shells.append(kwargs) or SimpleNamespace(viewport=None))
    controller = SimpleNamespace(bridge=None, adapter=SimpleNamespace(title="Studio", mode_id="bubble",
                                                                      create_renderer=None))
    windows = []
    for answer in (None, "hosted"):
        hosted["answer"] = answer
        windows.append(surface.StudioWindowSurface(controller).window)
    # Handed to the core before its first show; the scene is native only when the core hosts it (control: refused).
    assert calls == [("studio_window", False)] * 2
    assert [kwargs.get("native_core") for kwargs in shells] == [None, core]
    for window in windows:
        window.deleteLater()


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


def _viewport_pixels(mode, surface_type):
    controller, surface = _open(mode, surface_type)
    try:
        end, live = time.perf_counter() + 10.0, None
        while time.perf_counter() < end:
            surface.pump()
            if live is None and controller.bridge.viewportStatus == "live":
                live = time.perf_counter()
            if live is not None and time.perf_counter() - live > 0.5:
                break
            time.sleep(0.005)
        assert controller.bridge.viewportStatus == "live"
        pixels = surface.grab()
        viewport = surface.viewport
        origin = viewport.mapToScene(viewport.boundingRect().topLeft())
        x, y = int(round(origin.x())), int(round(origin.y()))
        w, h = int(viewport.width()), int(viewport.height())
        return type(viewport).__name__, np.ascontiguousarray(pixels[y:y + h, x:x + w, :3])
    finally:
        controller.close()
        surface.retire()


@pytest.fixture(scope="module")
def native_core():
    from rendering.quick import bootstrap

    try:
        core = bootstrap.native_core()
    except Exception as exc:  # noqa: BLE001 - a checkout without the built module
        pytest.skip(f"no native core: {exc}")
    yield core
    bootstrap.close_native_hidden_host()


@pytest.mark.parametrize("mode", ["spectrum", "bubble"])
def test_the_native_studio_preview_draws_what_the_python_preview_draws(native_core, mode):
    from tools.visualizer_replay.owner_render_parity import rule_a_frame
    from ui.studio.surface import HiddenStudioSurface, OffscreenStudioSurface

    native_type, native = _viewport_pixels(mode, HiddenStudioSurface)
    python_type, python = _viewport_pixels(mode, OffscreenStudioSurface)
    assert (native_type, python_type) == ("NativeStudioViewport", "StudioViewportItem")
    assert native.shape == python.shape and (python.max(axis=2) > 8).sum() > 1000
    # Rule (a) without its mask (the pixels the Python renderer draws translucent, which a Studio frame does not
    # report): the screensaver route's own proof against the same renderer differs by up to 2 levels there
    # (owner_render_parity, Bubble), so a frame that fails only on scattered pixels within that bound is the route's.
    verdict = rule_a_frame(native, python, None, mode)
    assert verdict["pass"] or (verdict["max_level"] <= TRANSLUCENT_LEVEL and not verdict["flips"]
                               and not verdict["ties"]), repr(verdict)
    blank = rule_a_frame(np.zeros_like(python), python, None, mode)                       # control: blank fails
    assert not blank["pass"] and blank["max_level"] > TRANSLUCENT_LEVEL


def test_a_smaller_capture_draws_in_the_kept_bigger_hidden_host(native_core):
    from rendering.quick import bootstrap
    from rendering.quick.visualizer.native_capture import _canvas_host

    bootstrap.close_native_hidden_host()
    big, _ = _canvas_host(640, 360)
    small, ratio = _canvas_host(320, 180)                                 # pre-fix: the host refused the size
    assert small is big and ratio == 1.0
    assert bootstrap.native_hidden_host_size()[:2] == (640, 360)
    grown, _ = _canvas_host(800, 360)                                     # control: a bigger capture grows it
    assert grown is not big and bootstrap.native_hidden_host_size()[:2] == (800, 360)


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
