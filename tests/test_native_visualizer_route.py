"""N2.5 box 7: the Visualizer's native route (``rendering.quick.visualizer.native_route``, D10 point 4).

On either API the Visualizer item never draws itself; each of its update requests is the route's GUI-thread take (NF:
one renderer). These tests hold the item's side of that seam with a recording route (no native module): a route is
attached whenever a core hosts the window, every mode's update is the route's sync (never Qt's), and the preparation
and retained-snapshot queries answer for the route. The route's own drawing is proved on the module by
``tools/visualizer_replay/owner_render_parity.py --native`` (its hidden production scene attaches this route).
"""
from __future__ import annotations

import dataclasses
from types import SimpleNamespace

import pytest


class _RecordingRoute:
    def __init__(self) -> None:
        self.calls: list = []
        self.identity = None

    def sync(self, **kwargs):
        self.calls.append(("sync", kwargs["identity"]))
        self.identity = kwargs["identity"]
        return True

    def unbind(self):
        self.calls.append(("unbind", None))
        self.identity = None

    def drop(self):
        self.calls.append(("drop", None))

    def retained_snapshot(self, identity):
        return ("retained", identity)

    prepared = False
    progress = 0

    def renderer_prepared(self, identity):
        self.calls.append(("prepared", identity))
        return self.prepared

    def renderer_preparation_progress(self, identity):
        return self.progress

    def renderer_preparation_running(self, identity):
        return self.progress > 100

    def close(self):
        self.calls.append(("close", None))


def _identity(mode_id: str):
    return SimpleNamespace(mode_id=mode_id, runtime_generation=1, engine_generation=1, activation_id=1)


@pytest.mark.parametrize("api", ("vulkan", "opengl"))
def test_the_route_is_attached_on_either_api_and_never_without_a_core(api, monkeypatch):
    """NF: one renderer. The route draws the Visualizer on both APIs; a process without a native core (the degraded
    display) gets no route and creates nothing."""
    from rendering.quick import bootstrap
    from rendering.quick.visualizer import native_route

    made: list = []

    class _Route:
        def __init__(self, core, host):
            made.append(core)

        def prepare(self):
            pass

    window = object()
    host = SimpleNamespace(window=lambda: window)
    monkeypatch.setattr(native_route, "NativeVisualizerRoute", _Route)
    monkeypatch.setattr(bootstrap._owner, "backend", bootstrap.QuickBackend(api, api))
    attached: list = []
    item = SimpleNamespace(attach_native_route=attached.append)
    monkeypatch.setattr(bootstrap._owner, "core", None)
    assert native_route.attach_native_route(item, host) is None and attached == [] and made == []
    core = object()
    monkeypatch.setattr(bootstrap._owner, "core", core)
    assert native_route.attach_native_route(item, host) is not None
    assert made == [core] and len(attached) == 1


def test_a_window_the_core_did_not_host_gets_no_route(monkeypatch):
    """N5.2h audit side defect: the core is loaded but did not host this window (its degraded display): no route is
    made on it. Control: the same call on a hosted window makes one."""
    from rendering.quick import bootstrap
    from rendering.quick.visualizer import native_route

    made: list = []

    class _Route:
        def __init__(self, core, host):
            made.append((core, host))

        def prepare(self):
            pass

    class _Host:
        def __init__(self, window):
            self._window = window

        def window(self):
            return self._window

    class _Window:
        pass

    refused, hosted = _Window(), _Window()
    core = object()
    monkeypatch.setattr(bootstrap._owner, "core", core)
    bootstrap._owner.unhosted_windows.add(refused)
    monkeypatch.setattr(native_route, "NativeVisualizerRoute", _Route)
    attached: list = []
    item = SimpleNamespace(attach_native_route=attached.append)
    try:
        assert native_route.attach_native_route(item, _Host(refused)) is None
        assert made == [] and attached == []
        assert native_route.attach_native_route(item, _Host(hosted)) is not None   # control
        assert len(made) == 1 and len(attached) == 1
    finally:
        bootstrap._owner.unhosted_windows.discard(refused)


def _not_drawn_natively(monkeypatch) -> str:
    """A registered mode the route does not draw (derived from both owners, never named here). Since Sphere's port
    (N5.3) the route draws every registered mode, so the last registered mode is withdrawn from the route for the
    test: the stand-in for a mode without a native renderer."""
    from core.settings import visualizer_mode_registry as modes
    from rendering.quick.visualizer import native_route

    registered = [d.mode_id for d in modes.iter_all_visualizer_mode_descriptors()]
    undrawn = [mode for mode in registered if mode not in native_route.NATIVE_MODE_IDS]
    if undrawn:
        return undrawn[0]
    withdrawn = registered[-1]
    monkeypatch.setattr(native_route, "NATIVE_MODE_IDS", native_route.NATIVE_MODE_IDS - {withdrawn})
    return withdrawn


def test_a_mode_without_a_native_renderer_is_refused_before_anything_is_created(monkeypatch):
    from rendering.quick.visualizer.native_route import NativeVisualizerRoute

    class _NoCore:
        def spectrum(self, _host):
            raise AssertionError("nothing is created for a mode the route does not draw")

    route = NativeVisualizerRoute(_NoCore(), object())
    with pytest.raises(ValueError, match="never offered"):
        route.bind(_identity(_not_drawn_natively(monkeypatch)))


def _offered_on_vulkan() -> frozenset[str]:
    from core.settings import visualizer_mode_registry as modes

    return frozenset(d.mode_id for d in modes.iter_all_visualizer_mode_descriptors()
                     if "vulkan" in d.renderer_backends)


def test_vulkan_offers_exactly_the_modes_the_route_draws(monkeypatch):
    # D10: a mode is offered on Vulkan (its renderer_backends) only once the route draws it, and the route draws only
    # an offered mode: one answer, read from both owners, never a list here.
    import dataclasses

    from core.settings import visualizer_mode_registry as modes
    from rendering.quick.visualizer.native_route import NATIVE_MODE_IDS

    assert NATIVE_MODE_IDS and _offered_on_vulkan() == NATIVE_MODE_IDS
    # Control: a registered mode the route draws whose descriptor drops Vulkan is caught (Sphere audit F5: claiming
    # Vulkan for a withdrawn mode that already claims it changed nothing).
    dropped = sorted(NATIVE_MODE_IDS)[-1]
    monkeypatch.setattr(modes, "_ALL_DESCRIPTORS", tuple(
        dataclasses.replace(d, renderer_backends=tuple(b for b in d.renderer_backends if b != "vulkan"))
        if d.mode_id == dropped else d for d in modes._ALL_DESCRIPTORS))
    assert dropped not in _offered_on_vulkan() and _offered_on_vulkan() != NATIVE_MODE_IDS


@pytest.mark.qt
def test_every_update_is_the_routes_take_and_the_item_never_draws(qt_app, monkeypatch):
    from PySide6.QtQuick import QQuickItem

    from core.settings import visualizer_mode_registry as modes
    from rendering.quick.visualizer.item import VisualizerRenderItem

    qt_updates: list = []
    monkeypatch.setattr(QQuickItem, "update", lambda self: qt_updates.append(self))
    item = VisualizerRenderItem()
    has_contents = lambda: bool(item.flags() & QQuickItem.Flag.ItemHasContents)   # noqa: E731
    assert not has_contents()
    item.update()                                                           # no route (degraded): nothing at all
    assert qt_updates == []
    route = _RecordingRoute()
    item.attach_native_route(route)
    assert not has_contents()

    for descriptor in modes.iter_all_visualizer_mode_descriptors():         # every registered mode, one renderer
        identity = _identity(descriptor.mode_id)
        item._identity = identity
        route.calls.clear()
        item.update()
        assert route.calls == [("sync", identity)] and qt_updates == []    # the route's take, never a Qt sync
        assert not has_contents()                                           # never a Python render node
    spectrum = _identity("spectrum")
    item._identity = spectrum
    route.calls.clear()
    item.update()
    assert route.calls == [("sync", spectrum)] and qt_updates == []         # the route's take, never a Qt sync
    assert not has_contents()                                               # never a Python render node
    # Step 6: the bound activation's prepared reveal is the route's drawn edge, asked for that identity; another
    # activation (one the route has not bound, a prewarm) reports prepared as before.
    route.progress = 7
    assert item.renderer_prepared("spectrum", 1) is False and route.calls[-1] == ("prepared", spectrum)
    assert item.renderer_preparation_progress("spectrum", 1) == 7
    assert item.renderer_preparation_running("spectrum", 1) is False
    route.progress = 101
    assert item.renderer_preparation_running("spectrum", 1) is True
    assert item.renderer_preparation_running("spectrum", 2) is False
    route.progress = 7
    route.prepared = True
    assert item.renderer_prepared("spectrum", 1) is True
    assert item.renderer_prepared("spectrum", 2) is True and item.renderer_preparation_progress("spectrum", 2) == 0
    del route.calls[1:]
    item._presentation = object()
    assert item.retained_snapshot(spectrum) == ("retained", spectrum)
    item._drop_retained = True
    item.update()
    assert route.calls[-2:] == [("drop", None), ("sync", spectrum)] and not item._drop_retained

    item.close_native_route()
    assert route.calls[-1] == ("close", None)


# ------------------------------------------------------------------- the route itself (audit 14 Nov, M4, M1, H1)

class _Composite:
    def __init__(self, log: list) -> None:
        from rendering.native.composite import ContentStatus

        self.log = log
        self.destroyed = False
        self.pixels: tuple | None = (2560, 1440)   # Qt's own framebuffer of the 1707x960 window at 150 % (L1)
        self.status = ContentStatus(draws=0, failures=0, refused_run=0, failing=False)

    def set(self, **config):
        self.log.append(("set", config))

    def place(self, geometry, origin, **config):
        self.log.append(("place", geometry.item_config(origin), config))

    def destroy(self):
        self.destroyed = True
        self.log.append(("destroy", None))
        return True

    def window_pixels(self):
        return self.pixels                     # None: the native item has not synchronised with the window (M3)

    def update(self):
        self.log.append(("composite_update", ()))

    def content_status(self):
        return self.status                     # read at every sync: never logged

    def label(self, label):
        self.log.append(("label", label))


class _Spectrum:
    """A stand-in NativeSpectrum: records what the route hands the native item."""

    def __init__(self, log: list, *, fail_bind: int = 0, fail_program: int = 0, fail_settings: int = 0,
                 fail_unbind: int = 0) -> None:
        self.log = log
        self.composite = _Composite(log)
        self.fail_bind = fail_bind
        self.fail_program = fail_program
        self.fail_settings = fail_settings
        self.fail_unbind = fail_unbind

    def program(self, pack):
        self.log.append(("program", bool(pack)))
        if self.fail_program:
            self.fail_program -= 1
            raise FileNotFoundError("no pack")

    def bind(self, name, *, expect=None):
        self.log.append(("bind", name))
        if self.fail_bind:
            self.fail_bind -= 1
            raise ValueError("the reader refused the mapping")

    def settings(self, values):
        self.log.append(("settings", (values,)))
        if self.fail_settings:
            self.fail_settings -= 1
            raise ValueError("a settings value the core refuses")

    def unbind(self):
        self.log.append(("unbind", ()))
        if self.fail_unbind:
            self.fail_unbind -= 1
            raise BufferError("cannot close exported pointers exist")

    def __getattr__(self, name):
        if name in ("present_raw", "update", "drop_retained_frame"):
            return lambda *args: self.log.append((name, args))
        raise AttributeError(name)


class _Core:
    def __init__(self, **failures) -> None:
        self.log: list = []
        self.made: list = []
        self.failures = failures

    def spectrum(self, _host):
        spectrum = _Spectrum(self.log, **self.failures)
        self.made.append(spectrum)
        return spectrum


class _Bridge:
    label = "visualizer/spectrum/First"

    def __init__(self) -> None:
        self.snapshots: list = []

    def admit_at_sync(self):
        pass

    def take_for_render(self, **_kwargs):
        return self.snapshots.pop(0) if self.snapshots else None


def _route_presentation(window_size, dpr, **overrides):
    from core.settings.visualizer_mode_registry import get_visualizer_presentation_policy
    from tests._visualizer_presentation import resolve_presentation

    kwargs = dict(policy=get_visualizer_presentation_policy("spectrum"), display_size=window_size,
                  viewport_extent=(820.0, 210.0), outer_origin=(803.0, 517.0), dpr=dpr)
    kwargs.update(overrides)
    return resolve_presentation(**kwargs)


@pytest.fixture
def route_world(monkeypatch):
    """A route on a stand-in core in a 2560x1440 window at 150 % (logical 1707x960: the H1 case), with the frame
    record and the settings arithmetic stubbed (both have their own parity tests)."""
    from core.visualizer_engine import spectrum_native_schema
    from rendering.native import program_values
    from rendering.quick.visualizer.implementations import spectrum as implementation
    from rendering.quick.visualizer.native_route import NativeVisualizerRoute

    size = {"width": 1707, "height": 960}
    window = SimpleNamespace(width=lambda: size["width"], height=lambda: size["height"],
                             afterSynchronizing=_Signal("afterSynchronizing"), afterRendering=_Signal("afterRendering"))
    host = SimpleNamespace(window=lambda: window)
    monkeypatch.setattr(spectrum_native_schema, "encode", lambda logical: b"record %d" % logical.value)
    monkeypatch.setattr(program_values, "mode_fragment_pack", lambda _mode: b"pack")
    monkeypatch.setattr(implementation, "spectrum_settings_values",
                        lambda logical, presentation, **card: {"u_test": float(card["oriented_size"][0])})
    names: list = []
    from core.visualizer_engine import packet_abi

    create = packet_abi.create_frame_mapping

    def recording_create(**kwargs):
        memory = create(**kwargs)
        names.append(memory.name)
        return memory

    monkeypatch.setattr(packet_abi, "create_frame_mapping", recording_create)
    routes: list = []

    def make(**failures):
        core = _Core(**failures)
        route = NativeVisualizerRoute(core, host)
        routes.append(route)
        return route, core

    world = SimpleNamespace(make=make, names=names, presentation=_route_presentation((1707.0, 960.0), 1.5),
                            window=window, size=size)
    yield world
    for route in routes:
        route.close()


class _Signal:
    """A stand-in window signal: the route's edge connects a queued receiver; ``emit`` delivers it (the GUI thread's
    queued call)."""

    def __init__(self, name: str) -> None:
        self.name = name
        self.slots: list = []
        self.connections = 0

    def connect(self, slot, _type=None):
        self.slots.append(slot)
        self.connections += 1

    def disconnect(self, slot):
        self.slots.remove(slot)

    def emit(self):
        for slot in list(self.slots):
            slot()


def _snapshot(presentation, value: int):
    logical = SimpleNamespace(value=value, logical_timestamp=float(value), present_frame=True)
    return SimpleNamespace(logical=logical, presentation=presentation)


def _sync(route, bridge, identity, presentation):
    return route.sync(bridge=bridge, identity=identity, presentation=presentation, authority=True)


def _mapping_opens(name: str) -> bool:
    from multiprocessing.shared_memory import SharedMemory

    try:
        memory = SharedMemory(name=name)
    except FileNotFoundError:
        return False
    memory.close()
    return True


def test_the_record_is_encoded_from_the_scene_folded_content_fade(route_world, monkeypatch):
    # Sphere audit F3: the Python node folds the scene's opacity into the content fade before its host gates the draw
    # (prepare, not render, at a folded fade of 0), so the record (Sphere's drawn, Extruded Spectrum's reached and the
    # held history they step) is encoded from the folded snapshot: scene opacity 0 over a content fade above 0 encodes
    # a hidden frame.
    import dataclasses

    from rendering.quick.visualizer import native_route

    @dataclasses.dataclass(frozen=True)
    class _Drawn:
        logical: object
        presentation: object

    encoded: list = []
    monkeypatch.setattr(native_route._SpectrumContent, "encode",
                        lambda self, snapshot: (encoded.append(snapshot.presentation.content_fade) or b"r", 1))
    route, _core = route_world.make()
    bridge = _Bridge()
    identity = _identity("spectrum")
    presentation = route_world.presentation
    assert presentation.content_fade > 0.0
    logical = SimpleNamespace(value=1, logical_timestamp=1.0, present_frame=True)
    bridge.snapshots = [_Drawn(logical, presentation)]
    route.sync(bridge=bridge, identity=identity, presentation=presentation, authority=True, scene_opacity=0.0)
    assert encoded == [0.0]
    # Control: a shown scene encodes the content fade itself.
    bridge.snapshots = [_Drawn(SimpleNamespace(value=2, logical_timestamp=2.0, present_frame=True), presentation)]
    route.sync(bridge=bridge, identity=identity, presentation=presentation, authority=True, scene_opacity=1.0)
    assert encoded == [0.0, presentation.content_fade]


def test_the_route_publishes_new_snapshots_and_sends_an_unchanged_card_once(route_world):
    route, core = route_world.make()
    bridge = _Bridge()
    identity = _identity("spectrum")
    presentation = route_world.presentation
    bridge.snapshots = [_snapshot(presentation, 1)]
    assert _sync(route, bridge, identity, presentation) is True and not route.failed
    # H1 through the route: placed on the window's own ratio (2560 / 1707 across), the card's map whole pixels.
    place = next(entry for entry in core.log if entry[0] == "place")
    assert place[1]["pixel_ratio"] == [2560 / 1707, 1440 / 960]
    # A new activation's first frame shows at once: its fade-in is the card's own content fade (the Python renderer's,
    # so rule (a) holds from the first frame); a composite fade on top would fade it twice.
    assert place[2] == {"visible": True, "fade_ms": 0}
    card = next(entry[1][0] for entry in core.log if entry[0] == "present_raw")
    assert all(value == round(value) for value in card["window_from_target"])
    # No new snapshot: nothing published, nothing sent.
    before = list(core.log)
    assert _sync(route, bridge, identity, presentation) is False and core.log == before and route.published == 1
    # A new snapshot under the same card: published, the card and settings not sent again.
    bridge.snapshots = [_snapshot(presentation, 2)]
    assert _sync(route, bridge, identity, presentation) is True and route.published == 2
    sent = [entry[0] for entry in core.log[len(before):]]
    assert sent == ["update"]
    # Control: another card (a re-placed record) is sent again.
    moved = _route_presentation((1707.0, 960.0), 1.5, outer_origin=(601.0, 333.0))
    bridge.snapshots = [_snapshot(moved, 3)]
    mark = len(core.log)
    assert _sync(route, bridge, identity, moved) is True
    assert {"place", "present_raw", "update"} <= {entry[0] for entry in core.log[mark:]}


def test_an_activations_label_is_said_before_the_core_is_handed_anything_of_it(route_world):
    """A preset of the same mode keeps its program: what stands is noted under the new preset too."""
    route, core = route_world.make()
    bridge = _Bridge()
    first, second = _identity("spectrum"), _identity("spectrum")
    second.activation_id = 2

    def said():
        """What was handed over since the last look, up to the first settings."""
        names = [entry[1] if entry[0] == "label" else entry[0] for entry in core.log]
        del core.log[:]
        return [name for name in names if name.startswith("visualizer/") or name == "settings"]

    bridge.snapshots.append(_snapshot(route_world.presentation, 0))
    assert _sync(route, bridge, first, route_world.presentation) is True
    assert said() == ["visualizer/spectrum/First", "settings"]
    bridge.snapshots.append(_snapshot(route_world.presentation, 1))
    assert _sync(route, bridge, first, route_world.presentation) is True
    assert said() == []                                       # nothing new was handed over
    bridge.label = "visualizer/spectrum/Second"
    bridge.snapshots.append(_snapshot(route_world.presentation, 2))
    assert _sync(route, bridge, second, route_world.presentation) is True
    assert said() == ["visualizer/spectrum/Second", "settings"]


def test_the_perf_hud_reads_the_cores_draw_count_and_the_last_published_revision(route_world):
    """The --perf HUD's native reading (operator, 28 Nov: the Vulkan HUD showed no Visualizer values): the bound mode,
    the core's own draw count of the bound composite and the last published frame's revision and timestamp; nothing
    while unbound."""
    from rendering.native.composite import ContentStatus

    route, core = route_world.make()
    assert route.hud_reading() is None
    bridge = _Bridge()
    identity = _identity("spectrum")
    presentation = route_world.presentation
    snapshot = _snapshot(presentation, 7)
    snapshot.logical_revision = 41
    bridge.snapshots = [snapshot]
    assert _sync(route, bridge, identity, presentation) is True
    composite = core.made[0].composite
    composite.status = ContentStatus(draws=12, failures=0, refused_run=0, failing=False)
    reading = route.hud_reading()
    assert (reading.mode_id, reading.draws, reading.revision, reading.logical_timestamp) == ("spectrum", 12, 41, 7.0)
    assert reading.composite is composite
    route.unbind()
    assert route.hud_reading() is None


def test_the_native_item_lies_on_whole_window_pixels_in_the_drawn_card_host(route_world):
    """R-217: the scene puts the content host at the drawn card (``resolve_card_drawn_rect``, the loader's place in
    ``QuickSceneController._apply_visualizer_presentation_items``), so the item's rect is relative to that origin and
    lands on whole window pixels even when the record's outer origin is half a device pixel off them (803 x 1.5 here).
    Before the fix the rect was relative to the outer origin: the item sat half a pixel off and the composite's quad
    broke the bars along its diagonal."""
    from rendering.native.composite import composite_geometry
    from widgets.spotify_visualizer.presentation_geometry import resolve_card_drawn_rect

    route, core = route_world.make()
    bridge = _Bridge()
    moved = 0
    for origin in ((803.0, 517.0), (32.3333333, 318.6667), (27.3, 301.9)):
        presentation = _route_presentation((1707.0, 960.0), 1.5, outer_origin=origin)
        # The drawn card is off the record's own origin here (what makes the test see the old placement).
        moved += int(any(abs(a - b) > 1e-3 for a, b in zip(resolve_card_drawn_rect(presentation)[:2],
                                                              presentation.outer_rect[:2])))
        bridge.snapshots = [_snapshot(presentation, 1)]
        mark = len(core.log)
        identity = _identity("spectrum")
        assert _sync(route, bridge, identity, presentation) is True and not route.failed
        place = next(entry for entry in core.log[mark:] if entry[0] == "place")
        ratio = place[1]["pixel_ratio"]
        host = resolve_card_drawn_rect(presentation)[:2]
        geometry = composite_geometry(presentation, quad_aligned=True, pixel_ratio=ratio)
        for axis in (0, 1):
            device = (host[axis] + place[1]["rect"][axis]) * ratio[axis]
            assert device == pytest.approx(round(device), abs=1e-6), (origin, axis, device)
            assert device == pytest.approx(geometry.rect[axis] * ratio[axis], abs=1e-6)
        route.unbind()
    assert moved == 3


def test_unbind_closes_and_unlinks_the_mapping_and_close_destroys_the_composite(route_world):
    route, core = route_world.make()
    bridge = _Bridge()
    bridge.snapshots = [_snapshot(route_world.presentation, 1)]
    _sync(route, bridge, _identity("spectrum"), route_world.presentation)
    name = route_world.names[-1]
    assert _mapping_opens(name)                                   # control: open while bound
    route.unbind()
    assert not _mapping_opens(name) and ("unbind", ()) in core.log
    assert not core.made[0].composite.destroyed                   # control: an unbind keeps the native item
    route.close()
    assert core.made[0].composite.destroyed


@pytest.mark.parametrize("held", ["a mode", "what a refused program was sent", None])
def test_spectrum_taking_over_frees_what_the_last_mode_drew_with(route_world, held):
    """Hidden, the generic modes' item is never recorded, so its targets, maps and meshes stayed for the rest of the
    run (36 MB on Spectrum after Waveform Ribbon, 16 Dec): it is made anew, ready for the next mode."""
    route, core = route_world.make()
    core.mode = lambda _host: SimpleNamespace(composite=_Composite(core.log), unbind=lambda: None)
    generic = route._content_of("mode")
    if held == "a mode":
        generic._program_mode = "extruded_bubble"
    elif held is not None:
        generic._resources = ("waveform_ribbon", "key", None, {("texture", "floor")}, set())
    bridge = _Bridge()
    bridge.snapshots = [_snapshot(route_world.presentation, 1)]
    del core.log[:]
    _sync(route, bridge, _identity("spectrum"), route_world.presentation)
    assert route.identity == _identity("spectrum") and route._content is not generic
    if held is None:
        assert route._contents["mode"] is generic and not generic.composite.destroyed      # it holds nothing: kept
        return
    renewed = route._contents["mode"]
    assert generic.composite.destroyed and renewed is not generic and renewed.holds_mode is False
    assert not renewed.composite.destroyed
    last = [entry for entry in core.log if entry[0] in ("destroy", "composite_update")]
    assert last == [("destroy", None), ("composite_update", ())]                            # it reads its window at once


def test_a_failed_bind_fails_closed_with_no_mapping_left(route_world):
    # M1: the core's bind refuses the stream. The route never raises, leaves no mapping, hides, and does not try again
    # at every update while nothing changed; another identity tries again.
    route, core = route_world.make(fail_bind=2)
    bridge = _Bridge()
    identity = _identity("spectrum")
    bridge.snapshots = [_snapshot(route_world.presentation, 1)]
    assert _sync(route, bridge, identity, route_world.presentation) is False
    assert route.failed and route.failures == 1 and route_world.names
    assert not any(_mapping_opens(name) for name in route_world.names)
    binds = sum(1 for entry in core.log if entry[0] == "bind")
    for _ in range(3):
        assert _sync(route, bridge, identity, route_world.presentation) is False
    assert sum(1 for entry in core.log if entry[0] == "bind") == binds and route.failures == 1
    # Another identity is a changed input: tried again (and refused again, still no mapping left).
    other = SimpleNamespace(mode_id="spectrum", runtime_generation=1, engine_generation=1, activation_id=2)
    assert _sync(route, bridge, other, route_world.presentation) is False
    assert sum(1 for entry in core.log if entry[0] == "bind") == binds + 1
    assert not any(_mapping_opens(name) for name in route_world.names)
    # Control: the bind accepted at the next identity draws.
    third = SimpleNamespace(mode_id="spectrum", runtime_generation=1, engine_generation=1, activation_id=3)
    bridge.snapshots = [_snapshot(route_world.presentation, 2)]
    assert _sync(route, bridge, third, route_world.presentation) is True and not route.failed
    assert _mapping_opens(route_world.names[-1])


def test_a_program_that_did_not_load_is_loaded_again(route_world):
    # M1: the pack failed to load (a frozen build without it): no mapping is made, and the next bind loads it again
    # instead of drawing with no program.
    route, core = route_world.make(fail_program=1)
    bridge = _Bridge()
    bridge.snapshots = [_snapshot(route_world.presentation, 1)]
    assert _sync(route, bridge, _identity("spectrum"), route_world.presentation) is False and route.failed
    assert route_world.names == []                                # the program first: no mapping was made
    other = SimpleNamespace(mode_id="spectrum", runtime_generation=1, engine_generation=1, activation_id=2)
    bridge.snapshots = [_snapshot(route_world.presentation, 2)]
    assert _sync(route, bridge, other, route_world.presentation) is True
    assert [entry for entry in core.log if entry[0] == "program"] == [("program", True), ("program", True)]
    assert len(core.made) == 1                                    # one native item, its program retried


def test_a_window_that_is_gone_fails_closed(route_world, monkeypatch):
    # H1/M1: no exception reaches the item's update, whatever the window says.
    route, core = route_world.make()
    route._content_host = SimpleNamespace(window=lambda: None)
    bridge = _Bridge()
    bridge.snapshots = [_snapshot(route_world.presentation, 1)]
    assert _sync(route, bridge, _identity("spectrum"), route_world.presentation) is False
    assert route.failed and route.published == 0


def test_a_refused_frame_fades_the_card_out_and_the_next_new_snapshot_draws_again(route_world, monkeypatch):
    # Audit N29 M1: a frame's own failure (here its settings, refused once) is not latched for the activation: the card
    # fades out (never set invisible at once) and the next new snapshot, with its own settings, draws again.
    from rendering.quick.visualizer.implementations import spectrum as implementation
    from rendering.quick.visualizer.native_route import FAILURE_FADE_MS

    route, core = route_world.make()
    bridge = _Bridge()
    identity = _identity("spectrum")
    presentation = route_world.presentation
    bridge.snapshots = [_snapshot(presentation, 1)]
    assert _sync(route, bridge, identity, presentation) is True                 # placed and shown
    monkeypatch.setattr(implementation, "spectrum_settings_values",
                        lambda logical, presentation, **card: {"u_test": float(logical.value)})
    core.made[0].fail_settings = 1
    bridge.snapshots = [_snapshot(presentation, 2)]
    assert _sync(route, bridge, identity, presentation) is False and route.failed and route.failures == 1
    hide = _hides(core)
    assert hide and all(entry[1].get("fade_ms") == FAILURE_FADE_MS for entry in hide)
    bridge.snapshots = [_snapshot(presentation, 3)]
    assert _sync(route, bridge, identity, presentation) is True and not route.failed
    shown = [entry for entry in core.log if entry[0] == "place"]
    assert len(shown) == 2 and shown[-1][2] == {"visible": True, "fade_ms": FAILURE_FADE_MS}   # faded in again
    # Control: a setup failure (a refused bind) with the same inputs is not tried at the next snapshot.
    latched, latched_core = route_world.make(fail_bind=1)
    bridge.snapshots = [_snapshot(presentation, 4)]
    assert _sync(latched, bridge, identity, presentation) is False and latched.failed
    binds = sum(1 for entry in latched_core.log if entry[0] == "bind")
    bridge.snapshots = [_snapshot(presentation, 5)]
    assert _sync(latched, bridge, identity, presentation) is False
    assert sum(1 for entry in latched_core.log if entry[0] == "bind") == binds


def test_the_routes_teardown_branches_never_raise_and_a_missing_window_logs_at_debug(route_world, caplog):
    # Audit N29 L2: the unbind (here the native item's own unbind raising) runs guarded, and the route's mapping is
    # still closed and unlinked; a window that is not there yet is an ordinary startup state, logged at debug.
    import logging

    route, core = route_world.make(fail_unbind=1)
    bridge = _Bridge()
    bridge.snapshots = [_snapshot(route_world.presentation, 1)]
    assert _sync(route, bridge, _identity("spectrum"), route_world.presentation) is True
    name = route_world.names[-1]
    assert _mapping_opens(name)                                   # control: open while bound
    assert route.sync(bridge=bridge, identity=None, presentation=route_world.presentation, authority=True) is False
    assert ("unbind", ()) in core.log and not _mapping_opens(name) and route.identity is None
    # Control: unguarded, the same raising unbind reaches the caller (the guard is what keeps the update alive).
    raising, _raising_core = route_world.make(fail_unbind=1)
    bridge.snapshots = [_snapshot(route_world.presentation, 2)]
    assert _sync(raising, bridge, _identity("spectrum"), route_world.presentation) is True
    with pytest.raises(BufferError):
        raising.unbind()
    waiting, _core = route_world.make()
    waiting._content_host = SimpleNamespace(window=lambda: None)
    with caplog.at_level(logging.DEBUG, logger="rendering.quick.visualizer.native_route"):
        assert _sync(waiting, bridge, _identity("spectrum"), route_world.presentation) is False
    native = [record for record in caplog.records if "native route" in record.getMessage().lower()]
    assert native and all(record.levelno == logging.DEBUG for record in native)


def test_the_parity_tools_route_draws_as_the_products_route(route_world):
    # The owner replay's route (owner_render_parity) is the product's with its setup refusals kept: it draws a card as
    # the product's does (an override of card() that disagreed with the route's call once failed every parity run's
    # native item closed, found 14 Nov, N2.9 round 2).
    from tools.visualizer_replay.owner_render_parity import _ParityRoute

    probe, core = route_world.make()
    route = _ParityRoute.make(core, probe._content_host, None)
    try:
        bridge = _Bridge()
        bridge.snapshots = [_snapshot(route_world.presentation, 1)]
        assert _sync(route, bridge, _identity("spectrum"), route_world.presentation) is True and not route.failed
        assert route.published == 1
    finally:
        route.close()


def test_the_parity_tools_route_names_a_latched_setup_failure_at_once(route_world):
    # N5.5: the core refusing the program latched the route's setup failure and the parity run judged every frame of
    # the faded-out card until the 900 s timeout. The parity route keeps the failure; ``refused_setup`` names it while
    # it is latched (the run raises at the next frame), and not once the route recovered.
    from tools.visualizer_replay.owner_render_parity import _ParityRoute, refused_setup

    probe, _core = route_world.make()
    refusing = _ParityRoute.make(_Core(fail_bind=1), probe._content_host, None)
    healthy = _ParityRoute.make(_Core(), probe._content_host, None)
    try:
        bridge = _Bridge()
        bridge.snapshots = [_snapshot(route_world.presentation, 1)]
        assert _sync(refusing, bridge, _identity("spectrum"), route_world.presentation) is False
        refused = refused_setup(refusing)
        assert isinstance(refused, ValueError) and "refused the mapping" in str(refused)
        # Control: a route that draws holds nothing.
        bridge.snapshots = [_snapshot(route_world.presentation, 2)]
        assert _sync(healthy, bridge, _identity("spectrum"), route_world.presentation) is True
        assert refused_setup(healthy) is None
        # Control: the refusing route recovers when an input changes (another identity): nothing held any more.
        bridge.snapshots = [_snapshot(route_world.presentation, 3)]
        again = SimpleNamespace(**dict(vars(_identity("spectrum")), activation_id=2))
        assert _sync(refusing, bridge, again, route_world.presentation) is True
        assert refused_setup(refusing) is None
    finally:
        refusing.close()
        healthy.close()


# ------------------------------------------------------------------- N2.9 round 2's audit (M1 to M5, L3, L5)

def _places(core) -> list:
    return [entry for entry in core.log if entry[0] == "place"]


def _hides(core) -> list:
    """The hides of a made native item (its creation, made hidden, is not one)."""
    return [entry for entry in core.log if entry[0] == "set" and entry[1].get("visible") is False
            and "surface_format" not in entry[1]]


def _wired(route, bridge, identity, presentation_of):
    """The item's update as the route's request (``VisualizerRenderItem.attach_native_route``)."""
    calls: list = []

    def update():
        calls.append(1)
        _sync(route, bridge, identity, presentation_of())

    # (getattr: the same test runs against the pre-fix route as its negative control, which has no request at all)
    getattr(route, "set_update_request", lambda request: None)(update)
    return calls


def test_a_failed_take_is_a_frame_failure_tried_again_at_the_next_update(route_world):
    # M1: the take raising once (a rebase refusal, a bridge error at an engine handover) fades the card out, and the next
    # update takes again and fades it back in. Before, the take was the setup's stage: latched, nothing taken again.
    from rendering.quick.visualizer.native_route import FAILURE_FADE_MS

    route, core = route_world.make()
    identity = _identity("spectrum")
    presentation = route_world.presentation

    class _RaisingOnce(_Bridge):
        raises = 0
        takes = 0

        def take_for_render(self, **kwargs):
            self.takes += 1
            if self.raises:
                self.raises -= 1
                raise RuntimeError("a presentation rebase refused")
            return super().take_for_render(**kwargs)

    bridge = _RaisingOnce()
    bridge.snapshots = [_snapshot(presentation, 1)]
    assert _sync(route, bridge, identity, presentation) is True
    bridge.raises = 1
    bridge.snapshots = [_snapshot(presentation, 2)]
    assert _sync(route, bridge, identity, presentation) is False and route.failed
    assert _hides(core) and _hides(core)[-1][1]["fade_ms"] == FAILURE_FADE_MS
    takes = bridge.takes
    published = [_sync(route, bridge, identity, presentation) for _ in range(1)]
    assert bridge.takes == takes + 1 and published == [True] and not route.failed
    assert _places(core)[-1][2] == {"visible": True, "fade_ms": FAILURE_FADE_MS}      # faded back in


def test_a_card_never_shown_fades_in_when_its_first_frame_comes_late(route_world):
    # M2: a setup failure before the first placement (a refused bind), retried at a changed input: the first frame is
    # late, so it fades in (it popped in at full opacity before).
    from rendering.quick.visualizer.native_route import FAILURE_FADE_MS

    route, core = route_world.make(fail_bind=1)
    bridge = _Bridge()
    identity = _identity("spectrum")
    bridge.snapshots = [_snapshot(route_world.presentation, 1)]
    assert _sync(route, bridge, identity, route_world.presentation) is False and route.failed
    moved = _route_presentation((1707.0, 960.0), 1.5, outer_origin=(804.0, 517.0))      # one pixel right: retried
    bridge.snapshots = [_snapshot(moved, 2)]
    assert _sync(route, bridge, identity, moved) is True and not route.failed
    assert [entry[2] for entry in _places(core)] == [{"visible": True, "fade_ms": FAILURE_FADE_MS}]
    # The native item was made hidden, so that fade-in fades from nothing (an item made shown pops in whatever the
    # placement's fade_ms says: the --unprimed rule (a) run on the ABI 12 build).
    made = [entry[1] for entry in core.log if entry[0] == "set" and "surface_format" in entry[1]]
    assert made and made[0].get("visible") is False
    # Control: an activation whose first frame is on time shows at once (its fade-in is the card's content fade).
    on_time, on_time_core = route_world.make()
    bridge.snapshots = [_snapshot(route_world.presentation, 3)]
    assert _sync(on_time, bridge, _identity("spectrum"), route_world.presentation) is True
    assert [entry[2] for entry in _places(on_time_core)] == [{"visible": True, "fade_ms": 0}]


def test_an_update_waiting_for_the_framebuffer_is_redone_at_the_windows_synchronisation(route_world):
    # M3 case 1: the native item has not read its window's framebuffer yet (before the window's first frame). The
    # update is not dropped: the route asks for the item's synchronisation and the window's afterSynchronizing re-runs
    # the update, which draws the frame the bridge holds with no new revision. Not a failure; nothing hidden.
    route, core = route_world.make()
    bridge = _Bridge()
    identity = _identity("spectrum")
    presentation = route_world.presentation
    calls = _wired(route, bridge, identity, lambda: presentation)
    route._content_of("spectrum")                    # the native item made (the route's prepare at attach)
    composite = core.made[0].composite
    composite.pixels = None
    bridge.snapshots = [_snapshot(presentation, 1)]
    assert _sync(route, bridge, identity, presentation) is False
    assert not route.failed and route.published == 0 and route.waits == 1 and _hides(core) == []
    signal = route_world.window.afterSynchronizing
    assert signal.slots and ("composite_update", ()) in core.log
    composite.pixels = (2560, 1440)                 # the item's sync read the framebuffer
    signal.emit()
    assert calls == [1] and route.published == 1 and signal.slots == []           # drawn; the edge fired once
    assert _places(core)                                                            # shown (it fades in: late)


class _FrameEdge:
    """A stand-in for the window's polish: ``frame`` is the next frame's edge."""

    made: list = []

    def __init__(self, _host, begins) -> None:
        self.begins, self.asked, self.ended = begins, False, False
        self.made.append(self)

    def polish(self) -> None:
        self.asked = True

    def frame(self) -> None:
        if self.asked:
            self.asked = False
            self.begins()

    def deleteLater(self) -> None:
        self.ended = True


@pytest.mark.parametrize("told", ((1920, 1080), (1919, 1080)), ids=("as foreseen", "a pixel less"))
def test_a_resized_windows_very_next_frame_has_its_card_and_what_the_item_then_reads_wins(route_world, monkeypatch, told):
    # M3 case 2: the window resized while nothing new is published. The card stays shown (no fade-out for a resize) and
    # the retained frame is carded and placed for the coming size before that frame, not after it. Once it has rendered
    # the item's own reading is compared: the same asks for no further frame, another one is carded.
    from rendering.quick.visualizer import frame_edge

    monkeypatch.setattr(frame_edge, "FrameEdge", _FrameEdge)
    _FrameEdge.made = []
    vars(route_world.window).update(effectiveDevicePixelRatio=lambda: 1.5, isVisible=lambda: False)
    route, core = route_world.make()
    bridge = _Bridge()
    identity = _identity("spectrum")
    current = {"presentation": route_world.presentation}
    calls = _wired(route, bridge, identity, lambda: current["presentation"])
    bridge.snapshots = [_snapshot(current["presentation"], 1)]
    assert _sync(route, bridge, identity, current["presentation"]) is True
    first_card = next(entry[1][0] for entry in core.log if entry[0] == "present_raw")
    composite = core.made[0].composite
    route_world.size.update(width=1280, height=720)
    current["presentation"] = _route_presentation((1280.0, 720.0), 1.5, outer_origin=(201.0, 300.0))
    composite.pixels = None                          # stale: the item has not synchronised since the resize
    route_world.window.afterRendering.emit()          # what the first frame was still looked at for
    calls.clear()
    mark = len(core.log)
    assert _sync(route, bridge, identity, current["presentation"]) is False
    assert not route.failed and _hides(core) == [] and not _places_after(core, mark)
    assert route_world.window.afterSynchronizing.slots == []                           # it waits for no frame
    _FrameEdge.made[0].frame()
    assert calls == [1] and route.published == 1                                      # no new revision published
    cards = [entry[1][0] for entry in core.log[mark:] if entry[0] == "present_raw"]
    assert cards and cards[-1]["item_from_window"] != first_card["item_from_window"]   # the new window's map
    assert len(_places_after(core, mark)) == 1
    composite.pixels, mark = told, len(core.log)
    route_world.window.afterRendering.emit()
    assert calls == [1, 1] and not route.failed
    if told == (1920, 1080):
        assert core.log[mark:] == []                  # nothing sent and no frame asked for
    else:
        assert len(_places_after(core, mark)) == 1
    route.close()
    assert _FrameEdge.made[0].ended                       # it lies in the host's scene, which may live on


def test_an_item_that_never_read_its_window_is_not_drawn_on_a_guess(route_world):
    # A window whose size Qt never told rightly: before the item has once read the framebuffer, also a frame's own edge
    # waits for that reading. Control: the same edge once it has read one (a resize since).
    vars(route_world.window).update(effectiveDevicePixelRatio=lambda: 1.5, isVisible=lambda: False)
    route, core = route_world.make()
    bridge, identity = _Bridge(), _identity("spectrum")
    _wired(route, bridge, identity, lambda: route_world.presentation)
    route._content_of("spectrum")
    composite = core.made[0].composite
    composite.pixels = None
    bridge.snapshots = [_snapshot(route_world.presentation, 1)]
    route._frame_begins()
    assert route.published == 0 and not _places(core) and route_world.window.afterSynchronizing.slots
    composite.pixels = (2560, 1440)
    route_world.window.afterSynchronizing.emit()
    assert route.published == 1
    composite.pixels = None
    bridge.snapshots = [_snapshot(route_world.presentation, 2)]
    route._frame_begins()
    assert route.published == 2


def _places_after(core, mark: int) -> list:
    return [entry for entry in core.log[mark:] if entry[0] == "place"]


def test_the_cores_failed_build_fades_the_card_out_once_and_back_in_when_it_draws(route_world, caplog):
    # M4: the core's content failed (its first build, a program that does not build): the route reads the item's status
    # at its sync, fades the card out (logged once) and keeps publishing; once the core draws again it fades back in.
    import logging

    from rendering.native.composite import ContentStatus
    from rendering.quick.visualizer.native_route import FAILURE_FADE_MS

    route, core = route_world.make()
    bridge = _Bridge()
    identity = _identity("spectrum")
    presentation = route_world.presentation
    bridge.snapshots = [_snapshot(presentation, 1)]
    assert _sync(route, bridge, identity, presentation) is True
    composite = core.made[0].composite
    composite.status = ContentStatus(draws=0, failures=1, refused_run=0, failing=True)
    with caplog.at_level(logging.ERROR, logger="rendering.quick.visualizer.native_route"):
        for value in (2, 3, 4):
            bridge.snapshots = [_snapshot(presentation, value)]
            assert _sync(route, bridge, identity, presentation) is True             # still published for the core
    assert route.failed and route.published == 4
    assert len([r for r in caplog.records if "build failed" in r.getMessage()]) == 1
    assert len(_hides(core)) == 1 and _hides(core)[0][1]["fade_ms"] == FAILURE_FADE_MS
    composite.status = ContentStatus(draws=1, failures=1, refused_run=0, failing=False)
    bridge.snapshots = [_snapshot(presentation, 5)]
    assert _sync(route, bridge, identity, presentation) is True and not route.failed
    assert _places(core)[-1][2] == {"visible": True, "fade_ms": FAILURE_FADE_MS}


def test_the_cores_verdict_is_read_after_the_frame_renders_with_no_new_frame(route_world):
    # M4 with a paused source: the card is placed, the core's build of it fails at the next frame, and nothing new is
    # published. The window's afterRendering (armed when the route sent the core something to build) re-runs the
    # update, which reads the failure and fades the card out.
    from rendering.native.composite import ContentStatus

    route, core = route_world.make()
    bridge = _Bridge()
    identity = _identity("spectrum")
    presentation = route_world.presentation
    calls = _wired(route, bridge, identity, lambda: presentation)
    bridge.snapshots = [_snapshot(presentation, 1)]
    assert _sync(route, bridge, identity, presentation) is True
    signal = route_world.window.afterRendering
    assert len(signal.slots) == 1
    core.made[0].composite.status = ContentStatus(draws=0, failures=1, refused_run=0, failing=True)
    signal.emit()
    assert calls == [1] and route.failed and len(_hides(core)) == 1 and signal.slots == []
    # Control: an update at rest with no edge fired reads nothing and sends nothing.
    before = list(core.log)
    healthy, healthy_core = route_world.make()
    bridge.snapshots = [_snapshot(presentation, 2)]
    assert _sync(healthy, bridge, identity, presentation) is True
    mark = len(healthy_core.log)
    assert _sync(healthy, bridge, identity, presentation) is False and healthy_core.log[mark:] == []
    assert core.log == before


def test_the_route_tells_how_many_pipelines_the_bound_content_still_makes(route_world):
    from rendering.native.composite import ContentStatus

    route, core = route_world.make()
    bridge, identity = _Bridge(), _identity("spectrum")
    assert route.renderer_units_left(identity) == (0, 0)                      # nothing bound
    bridge.snapshots = [_snapshot(route_world.presentation, 1)]
    _sync(route, bridge, identity, route_world.presentation)
    status = ContentStatus(draws=0, failures=0, refused_run=0, failing=False)
    composite = core.made[0].composite
    composite.status = status._replace(build_units=8, warm_pending=3)
    assert route.renderer_units_left(identity) == (3, 8)
    assert route.renderer_units_left(_identity("bubble")) == (0, 0)           # another activation's are not its own
    composite.status = status._replace(build_units=8)
    assert route.renderer_units_left(identity) == (0, 0)


def test_a_lasting_run_of_refused_frames_fades_the_card_out(route_world):
    # M5: a frame the core refuses keeps the last drawn one; a run of them past REFUSED_RUN_FADE (a value that stays
    # non-finite) fades the card out instead of freezing it, and the next drawn frame fades it back in.
    from rendering.native.composite import ContentStatus
    from rendering.quick.visualizer import native_route
    from rendering.quick.visualizer.native_route import FAILURE_FADE_MS

    REFUSED_RUN_FADE = getattr(native_route, "REFUSED_RUN_FADE", 30)   # (the pre-fix route, the control, has none)

    route, core = route_world.make()
    bridge = _Bridge()
    identity = _identity("spectrum")
    presentation = route_world.presentation
    bridge.snapshots = [_snapshot(presentation, 1)]
    assert _sync(route, bridge, identity, presentation) is True
    composite = core.made[0].composite
    composite.status = ContentStatus(draws=1, failures=0, refused_run=REFUSED_RUN_FADE - 1, failing=False)
    bridge.snapshots = [_snapshot(presentation, 2)]
    assert _sync(route, bridge, identity, presentation) is True and not route.failed and _hides(core) == []
    composite.status = ContentStatus(draws=1, failures=0, refused_run=REFUSED_RUN_FADE, failing=False)
    bridge.snapshots = [_snapshot(presentation, 3)]
    assert _sync(route, bridge, identity, presentation) is True and route.failed
    assert len(_hides(core)) == 1 and _hides(core)[0][1]["fade_ms"] == FAILURE_FADE_MS
    composite.status = ContentStatus(draws=2, failures=0, refused_run=0, failing=False)
    bridge.snapshots = [_snapshot(presentation, 4)]
    assert _sync(route, bridge, identity, presentation) is True and not route.failed
    assert _places(core)[-1][2] == {"visible": True, "fade_ms": FAILURE_FADE_MS}


def test_the_prepared_reveal_waits_for_the_cores_drawn_frame_of_the_bound_stream(route_world):
    # Step 6 (the 3D swap fade): the owner holds a prepared reveal's fade at zero until the renderer is prepared, so on
    # the native route that is the core's drawn edge (ABI 53): a frame of the stream this activation bound, drawn with
    # every pipeline of its build made. Before it the warm units it ran are the reveal's progress (its bound's liveness).
    from rendering.native.composite import ContentStatus

    route, core = route_world.make()
    bridge = _Bridge()
    identity = _identity("spectrum")
    other = SimpleNamespace(mode_id="spectrum", runtime_generation=1, engine_generation=1, activation_id=2)
    presentation = route_world.presentation
    assert route.renderer_prepared(identity) is False and route.renderer_preparation_progress(identity) == 0
    bridge.snapshots = [_snapshot(presentation, 1)]
    assert _sync(route, bridge, identity, presentation) is True
    composite = core.made[0].composite

    def status(**values):
        composite.status = ContentStatus(**{"draws": 0, "failures": 0, "refused_run": 0, "failing": False, **values})

    status(binds=2, drawn_bind=0, warm_done=3, warm_pending=9)        # bound, its build still warming: held
    assert route.renderer_prepared(identity) is False and route.renderer_preparation_progress(identity) == 3
    assert route.renderer_preparation_running(identity) is False
    # ABI 59: the units primed on the job thread are progress too (each take and end), and one not ended yet (queued
    # or priming) keeps the preparation running.
    status(binds=2, drawn_bind=0, warm_done=3, warm_pending=9, prime_edges=5, prime_unfinished=1)
    assert route.renderer_preparation_progress(identity) == 8 and route.renderer_preparation_running(identity) is True
    assert route.renderer_preparation_running(other) is False
    status(draws=40, binds=2, drawn_bind=1, warm_done=12)             # the content's earlier stream was drawn: held
    assert route.renderer_prepared(identity) is False
    status(draws=41, binds=2, drawn_bind=2, warm_done=12)             # this stream's frame drawn: the fade starts
    assert route.renderer_prepared(identity) is True
    # Another activation is never prepared by this one's frame, and reports no progress.
    assert route.renderer_prepared(other) is False and route.renderer_preparation_progress(other) == 0
    # A failing content reveals at once: the route fades its card out itself (M4), never a held reveal.
    status(failures=1, failing=True, binds=2, drawn_bind=1)
    assert route.renderer_prepared(identity) is True
    route.unbind()
    assert route.renderer_prepared(identity) is False


def test_an_unbind_hides_the_card_even_when_the_native_unbind_raises(route_world):
    # L3: the hide is its own step, before the stream retires; a raising native unbind still leaves the card hidden,
    # never shown with its last frame. At once, as the Python item stops drawing the activation at this edge (the
    # owner's fades have run; rule (a) on the ABI 12 build round: a fade of the route's own drew the last frame on).
    route, core = route_world.make(fail_unbind=1)
    bridge = _Bridge()
    bridge.snapshots = [_snapshot(route_world.presentation, 1)]
    assert _sync(route, bridge, _identity("spectrum"), route_world.presentation) is True
    route.sync(bridge=bridge, identity=None, presentation=route_world.presentation, authority=True)
    hides = [index for index, entry in enumerate(core.log) if entry[0] == "set" and entry[1].get("visible") is False
             and "surface_format" not in entry[1]]
    unbinds = [index for index, entry in enumerate(core.log) if entry[0] == "unbind"]
    assert hides and unbinds and hides[0] < unbinds[0]
    assert core.log[hides[0]][1]["fade_ms"] == 0


def test_a_card_hidden_with_its_presentation_returns_without_a_second_fade(route_world):
    # L5: the owner hid the Visualizer (no presentation) and fades it back in itself; the native item's return adds no
    # fade of its own on top (before, it faded twice).
    route, core = route_world.make()
    bridge = _Bridge()
    identity = _identity("spectrum")
    presentation = route_world.presentation
    bridge.snapshots = [_snapshot(presentation, 1)]
    assert _sync(route, bridge, identity, presentation) is True
    assert route.sync(bridge=bridge, identity=identity, presentation=None, authority=True) is False
    assert len(_hides(core)) == 1
    bridge.snapshots = [_snapshot(presentation, 2)]
    assert _sync(route, bridge, identity, presentation) is True
    assert [entry[2] for entry in _places(core)] == [{"visible": True, "fade_ms": 0}] * 2


@dataclasses.dataclass(frozen=True)
class _Frame:
    """A snapshot the scene fade can fold (``render_contract.scene_faded_snapshot`` replaces its presentation)."""
    logical: object
    presentation: object


def _frame(presentation, value: int) -> _Frame:
    return _Frame(SimpleNamespace(value=value, logical_timestamp=float(value), present_frame=True), presentation)


def _retired_then_renewed(route_world, *, released: bool):
    """One owner's activation drew a frame; it retires (its item's source cleared when ``released``: the host binding's
    ``discard_unowned_visualizer_admission`` at a confirmed retirement) and the next owner's bridge is bound under the
    SAME identity (a renewal's same mode on a fresh engine starts its ids where the last one did), nothing published
    yet, the reveal fading the scene in."""
    route, core = route_world.make()
    identity = _identity("spectrum")
    presentation = route_world.presentation
    retired = _Bridge()
    retired.snapshots = [_frame(presentation, 1)]
    assert _sync(route, retired, identity, presentation) is True
    retired_frame = route.retained_snapshot(identity)
    if released:
        route.sync(bridge=None, identity=None, presentation=None, authority=False)       # the item's clear_render_source
    mark = len(core.log)
    renewed = _Bridge()
    route.sync(bridge=renewed, identity=identity, presentation=presentation, authority=True, scene_opacity=0.5)
    return route, core, identity, renewed, retired_frame, mark


def test_a_cleared_source_draws_nothing_of_the_retired_activation_until_the_new_owners_first_frame(route_world):
    """A7 (L6-b): the cleared source unbinds the route (the card hidden at once, the held history forgotten), so the
    renewed owner's activation, under the same identity, draws nothing until a frame of its own is published, which then
    shows at once (a new activation's fade-in is its card's content fade)."""
    route, core, identity, renewed, retired_frame, mark = _retired_then_renewed(route_world, released=True)
    assert _hides(core) and route.retained_snapshot(identity) is None
    assert not [entry for entry in core.log[mark:] if entry[0] in ("place", "present_raw")]
    renewed.snapshots = [_frame(route_world.presentation, 2)]
    assert _sync(route, renewed, identity, route_world.presentation) is True
    assert route.retained_snapshot(identity).logical.value == 2
    assert _places(core)[-1][2] == {"visible": True, "fade_ms": 0}


def test_control_an_uncleared_source_keeps_the_retired_activations_frame_for_the_same_identity(route_world):
    """Why the clear matters: without it the route is never unbound (the identity did not change), so the retired
    owner's last frame stays shown, retained, and is what the reveal would fade in until the new owner's first frame."""
    route, core, identity, _renewed, retired_frame, _mark = _retired_then_renewed(route_world, released=False)
    assert not _hides(core) and route.retained_snapshot(identity) is retired_frame
    assert retired_frame.logical.value == 1


@pytest.mark.qt
def test_the_item_hands_the_route_its_update(qt_app):
    from rendering.quick.visualizer.item import VisualizerRenderItem

    handed: list = []
    route = _RecordingRoute()
    route.set_update_request = handed.append
    item = VisualizerRenderItem()
    item.attach_native_route(route)
    assert handed == [item.update]


# ----------------------------------------------- a cleared source releases the held history (Sphere audit F2)

class _HeldItem:
    """The native item's resource calls, recorded (the texture names sent)."""

    def __init__(self) -> None:
        self.textures: list = []

    def mesh(self, *_args, **_kwargs):
        pass

    def texture(self, name, *_args, **_kwargs):
        self.textures.append(name)

    def on_textures_lost(self, callback):
        self.lost = callback


_MIRRORS = {"sphere": ("sphere_mirror", "sphere_u_mirror", "core.visualizer_engine.sphere_native_schema"),
            "extruded_spectrum": ("extruded_spectrum_face_mirror", "bars_u_mirror",
                                  "core.visualizer_engine.extruded_spectrum_native_schema")}


def _held_content(mode):
    from rendering.quick.visualizer import native_route

    content = native_route._ModeContent.__new__(native_route._ModeContent)
    content.item = _HeldItem()
    content._resources, content._pending, content._program_mode, content._held = None, None, mode, None
    content._bound = False
    route = native_route.NativeVisualizerRoute(None, SimpleNamespace())
    route._contents = {"mode": content}
    return route, content


def _mirror_after(content, mode, at, wallpaper):
    import importlib

    from tests.test_qtquick_extruded_spectrum import _snapshot

    switch, field, schema_module = _MIRRORS[mode]
    snapshot = _snapshot(mode=mode, at=at, backdrop=wallpaper, **{switch: 1.0})
    content.resources(snapshot)
    payload, _schema_id = content.encode(snapshot)
    return importlib.import_module(schema_module).decode(payload)[field]


def _settled_history(mode):
    from tests.test_qtquick_extruded_spectrum import _wallpaper

    route, content = _held_content(mode)
    wallpaper = _wallpaper("first", (255, 128, 0))
    for at in (0.5, 1.5, 3.0):
        settled = _mirror_after(content, mode, at, wallpaper)
    assert settled == 1.0                                       # the wallpaper's reflection faded in and settled
    content.item.textures.clear()
    return route, content, wallpaper


@pytest.mark.parametrize("mode", sorted(_MIRRORS))
def test_a_cleared_source_draws_nothing_it_held_again(mode):
    # A cleared source (the owner's retirement, a move's source after its history was taken): the item forgets what it
    # held, so a later activation drawn on it fades the reflection in again and sends the textures again.
    route, content, wallpaper = _settled_history(mode)
    assert route.sync(bridge=None, identity=None, presentation=None, authority=False) is False
    assert _mirror_after(content, mode, 3.5, wallpaper) == 0.0
    assert content.item.textures                                # the textures sent again


def _bindable(content, mode):
    """A held content the route's real ``bind`` can bind (its pack read, a composite to hide at the unbind)."""
    content._pack = (mode, b"")
    content.composite = SimpleNamespace(set=lambda **_kwargs: None)
    return content


def _moved(mode, *, carry=True, target_activation=1):
    """A display move as the scene makes it: the source's history taken before its source is cleared, carried to the
    target's route, which binds the activation (``target_activation``: the same one, unless a test says otherwise)."""
    source, content, wallpaper = _settled_history(mode)
    source._identity, source._content = _identity(mode), content
    carried = source.take_history()
    assert source.sync(bridge=None, identity=None, presentation=None, authority=False) is False
    target, target_content = _held_content(mode)
    _bindable(target_content, mode)
    if carry:
        target.carry_history(carried)
    identity = SimpleNamespace(**{**vars(_identity(mode)), "activation_id": target_activation})
    target.bind(identity)
    target_content._pending = None                              # bound with its first settings
    return target, target_content, wallpaper, carried


@pytest.mark.parametrize("mode", sorted(_MIRRORS))
def test_a_display_move_carries_the_wallpaper_history_to_the_target(mode):
    # Flipping the Visualizer to another display keeps its history (7 Dec, the operator): the target draws the settled
    # reflection on, with no second fade-in, and its own item is sent the textures that history shows.
    target, content, wallpaper, carried = _moved(mode)
    try:
        assert carried is not None and carried.mode_id == mode
        assert _mirror_after(content, mode, 3.5, wallpaper) == 1.0
        assert content.item.textures
        assert target._carried is None                          # drawn on once, never again
    finally:
        target.unbind()


@pytest.mark.parametrize("mode", sorted(_MIRRORS))
def test_control_a_display_move_without_the_carry_restarts_the_history(mode):
    # The move before the carry: the target's bind starts the history from nothing (the operator's lost history).
    target, content, wallpaper, _carried = _moved(mode, carry=False)
    try:
        assert _mirror_after(content, mode, 3.5, wallpaper) == 0.0
    finally:
        target.unbind()


@pytest.mark.parametrize("mode", sorted(_MIRRORS))
def test_a_carried_history_is_never_drawn_by_another_activation(mode):
    # A Settings generation or a preset cycle binds a new activation: a history carried for the old one is dropped.
    target, content, wallpaper, carried = _moved(mode, target_activation=2)
    try:
        assert carried is not None
        assert _mirror_after(content, mode, 3.5, wallpaper) == 0.0
        assert target._carried is None
    finally:
        target.unbind()


def _program_on_another_modes_item(content, mode, monkeypatch):
    """``_ModeContent._program`` for ``mode`` on an item that drew another mode: the real method, its program build
    stubbed (it needs the core's packs and a native item)."""
    from rendering.quick.visualizer import native_route

    monkeypatch.setitem(native_route.GENERIC_MODE_PROGRAM_VARIANTS, mode,
                        (lambda _snapshot: None, lambda _variant: {"passes": [], "targets": [], "streams": []}))
    monkeypatch.delitem(native_route.GENERIC_MODE_TARGET_SIZES, mode, raising=False)
    monkeypatch.delitem(native_route.GENERIC_MODE_RESOURCES, mode, raising=False)
    content.item.program = lambda *_args, **_kwargs: None
    content._program_mode, content._program_variant, content._sizes = "spectrum", None, None
    content._program(mode, {}, None, None)
    assert content._program_mode == mode


@pytest.mark.parametrize("mode", sorted(_MIRRORS))
def test_the_targets_first_program_of_the_mode_keeps_the_carried_history(mode, monkeypatch):
    # The target's item drew another mode: its first program of this mode starts a history from nothing (checkpoint
    # audit 14 F1), but a history a move carried in is this activation's own and is drawn on.
    content = _bindable(_held_content(mode)[1], mode)
    content.bind(mode, "mapping", {})
    content.adopt_history(mode, "carried")
    _program_on_another_modes_item(content, mode, monkeypatch)
    assert content._held == (mode, "carried")


@pytest.mark.parametrize("mode", sorted(_MIRRORS))
def test_control_a_mode_drawn_again_without_a_carry_starts_from_nothing(mode, monkeypatch):
    content = _bindable(_held_content(mode)[1], mode)
    content._held = (mode, "left from an earlier showing")
    _program_on_another_modes_item(content, mode, monkeypatch)
    assert content._held is None


def _reactivate(content, mode):
    """A same-mode re-activation as the route makes it (``NativeVisualizerRoute.bind``: unbind, then bind)."""
    content.unbind()
    content.bind(mode, "mapping", {})
    content._pending = None                                     # bound with its first settings


@pytest.mark.parametrize("mode", sorted(_MIRRORS))
def test_a_same_mode_reactivation_restarts_the_wallpaper_history(mode):
    # An activation holds no history (7 Dec, the operator): a preset cycle or a per-mode edit fades the reflection in
    # again and sends the textures again, as a display move away and back does.
    route, content, wallpaper = _settled_history(mode)
    _reactivate(content, mode)
    assert _mirror_after(content, mode, 3.5, wallpaper) == 0.0
    assert content.item.textures                                # the textures sent again


@pytest.mark.parametrize("mode", sorted(_MIRRORS))
def test_control_the_same_activation_keeps_its_wallpaper_history(mode, monkeypatch):
    # Within one activation the history steps on (settled, nothing sent again); and a re-activation whose bind forgets
    # nothing keeps it, so the restart above is the bind's.
    route, content, wallpaper = _settled_history(mode)
    assert _mirror_after(content, mode, 3.5, wallpaper) == 1.0
    assert not content.item.textures
    from rendering.quick.visualizer import native_route

    monkeypatch.setattr(native_route._ModeContent, "forget_history", lambda self: None)
    _reactivate(content, mode)
    assert _mirror_after(content, mode, 4.0, wallpaper) == 1.0
    assert not content.item.textures


@pytest.mark.parametrize("mode", sorted(_MIRRORS))
def test_a_scene_faded_out_over_a_shown_content_steps_no_history(mode):
    # Sphere audit F3: scene opacity 0 over a content fade above 0, folded as the route encodes it: no history step.
    from rendering.quick.visualizer.render_contract import scene_faded_snapshot
    from tests.test_qtquick_extruded_spectrum import _snapshot, _wallpaper

    switch, _field, _schema = _MIRRORS[mode]
    _route, content = _held_content(mode)
    snapshot = _snapshot(mode=mode, at=0.5, backdrop=_wallpaper("first", (255, 128, 0)), **{switch: 1.0})
    assert snapshot.presentation.content_fade > 0.0
    content.encode(scene_faded_snapshot(snapshot, 0.0))
    assert content._held[1].current is None
    # Control: the shown scene steps it.
    content.encode(scene_faded_snapshot(snapshot, 1.0))
    assert content._held[1].current is not None


class _StorageItem(_HeldItem):
    """A native item's N3.9 calls, recorded in order: its storage capture (and its state), its program and bind, and the
    carries it is given. As the core does (``modeOf``: "draws no generic mode"), an item that has not been programmed or
    bound has no mode source and refuses a carry."""

    def __init__(self, state: str = "none", *, holds_mode: bool = False) -> None:
        super().__init__()
        self.capture_state = state
        self.captures = 0
        self.carries: list = []
        self.calls: list[str] = []
        self.holds_mode = holds_mode

    def capture_storage(self):
        self.captures += 1
        self.capture_state = "pending"

    def storage_capture_state(self):
        return self.capture_state

    def program(self, *_args, **_kwargs):
        self.holds_mode = True
        self.calls.append("program")

    def settings(self, *_args, **_kwargs):
        self.calls.append("settings")

    def bind(self, *_args, **_kwargs):
        self.holds_mode = True
        self.calls.append("bind")

    def unbind(self):
        self.calls.append("unbind")

    def carry_storage_from(self, source):
        if not self.holds_mode:
            raise RuntimeError("composite 3 draws no generic mode")
        self.carries.append(source)
        self.calls.append("carry" if source is not None else "withdraw")
        return 0 if source is None else 10


def _storage_source(mode="extruded_bubble", *, storage=True):
    route, content = _held_content(mode)
    content.item = _StorageItem()
    content._program_storage = storage
    route._identity, route._content = _identity(mode), content
    return route, content


def _storage_target(carried, mode="extruded_bubble", activation=1, *, drew_the_mode=False):
    """A move's target route bound to ``activation`` (``carried`` handed to it first). Its item never held a program
    (a first move onto that display) unless ``drew_the_mode``."""
    target, content = _held_content(mode)
    content.item = _StorageItem(holds_mode=drew_the_mode)
    content._program_variant = None
    if not drew_the_mode:
        content._program_mode = None
    _bindable(content, mode)
    target.carry_history(carried)
    target.bind(SimpleNamespace(**{**vars(_identity(mode)), "activation_id": activation}))
    return target, content


def _first_settings(content, mode="extruded_bubble"):
    """The pending bind applied as the route's first sync with a snapshot does (the real ``settings``; its program
    build, which needs the core's packs, is the item's ``program`` call alone)."""

    def program(mode_id, values, _snapshot, variant):
        content.item.program([], values)
        content._program_mode, content._program_variant = mode_id, variant

    content._program = program
    content.settings({}, None)
    assert content._pending is None


def test_a_display_move_carries_the_gpu_history_inside_the_core():
    # N3.9: the source's storage capture is asked as the fade-out begins; once landed, the hop's transfer names the
    # source's item, and the target hands it to its own item inside the core once that item holds the activation's
    # program and stream (its pending bind), in the same call, before any record. The bytes never pass through Python.
    source, content = _storage_source()
    assert source.capture_history() is True and content.item.captures == 1
    assert source.history_captured() is False                       # pending: the owner holds the faded source
    content.item.capture_state = "landed"
    assert source.history_captured() is True
    carried = source.take_history()
    assert carried is not None and carried.storage is content.item and carried.state is None
    target, target_content = _storage_target(carried)
    try:
        assert target_content.item.carries == []                     # no mode source yet: the carry waits
        _first_settings(target_content)
        assert target_content.item.carries == [content.item]
        assert target_content.item.calls == ["program", "bind", "carry"]
    finally:
        target.unbind()


def test_control_a_carry_at_the_adopt_is_refused_by_a_target_that_never_drew_the_mode():
    # The defect the core proof found (7 Dec): a first move's target item has no mode source until its program or bind,
    # so the carry made at the adopt was refused and the drift restarted. The fake refuses as the core does.
    source, content = _storage_source()
    source.capture_history()
    content.item.capture_state = "landed"
    fresh = _StorageItem()
    with pytest.raises(RuntimeError, match="draws no generic mode"):
        fresh.carry_storage_from(content.item)


def test_a_target_that_drew_the_mode_withdraws_an_old_seed_then_carries_after_its_bind():
    source, content = _storage_source()
    source.capture_history()
    content.item.capture_state = "landed"
    carried = source.take_history()
    target, target_content = _storage_target(carried, drew_the_mode=True)
    try:
        assert target_content.item.carries == [None]                 # the bind's withdrawal of an older seed
        _first_settings(target_content)
        assert target_content.item.carries == [None, content.item]
        assert target_content.item.calls[-2:] == ["bind", "carry"]
    finally:
        target.unbind()


def test_control_a_capture_not_landed_at_the_hop_carries_nothing():
    source, content = _storage_source()
    assert source.capture_history() is True
    assert source.take_history() is None                            # still pending: the target starts afresh
    target, target_content = _storage_target(None)
    try:
        _first_settings(target_content)
        assert target_content.item.carries == []
    finally:
        target.unbind()


def test_a_gpu_history_is_never_carried_to_another_activation():
    source, content = _storage_source()
    source.capture_history()
    content.item.capture_state = "landed"
    carried = source.take_history()
    target, target_content = _storage_target(carried, activation=2)
    try:
        _first_settings(target_content)
        assert target_content.item.carries == []
    finally:
        target.unbind()


def test_an_unbind_before_the_first_settings_drops_the_waiting_source():
    # The waiting source item is never kept past its activation's bind on this item (no reference to another
    # display's item outlives the move).
    source, content = _storage_source()
    source.capture_history()
    content.item.capture_state = "landed"
    target, target_content = _storage_target(source.take_history())
    assert target_content._storage_source is content.item
    target.unbind()
    assert target_content._storage_source is None
    assert target_content.item.carries == []


def test_a_mode_without_gpu_history_asks_no_capture():
    source, content = _storage_source("sphere", storage=False)
    assert source.capture_history() is False and content.item.captures == 0
    assert source.history_captured() is True                        # nothing to wait for
    assert source.take_history() is None


def _renewals(route, monkeypatch) -> list:
    renewed: list = []
    monkeypatch.setattr(route, "_renew_content", lambda kind: renewed.append(kind))
    return renewed


def _clear(route) -> None:
    assert route.sync(bridge=None, identity=None, presentation=None, authority=False) is False


def test_a_display_the_visualizer_left_lets_its_item_go(monkeypatch):
    # 19 Dec, D1: a display Extruded Bubble moved away from kept 1.1-1.4 GB of its targets, maps and meshes. Its route's
    # cleared source renews every item that holds a mode; an item that holds none is left alone (the control).
    route, content = _held_content("extruded_bubble")
    route._identity, route._content = _identity("extruded_bubble"), content
    renewed = _renewals(route, monkeypatch)
    _clear(route)
    assert renewed == ["mode"]
    idle, idle_content = _held_content("extruded_bubble")
    idle_content._program_mode = None
    idle_renewed = _renewals(idle, monkeypatch)
    _clear(idle)
    assert idle_renewed == []


def test_an_item_lent_to_a_moves_target_is_let_go_only_once_the_target_carried_it(monkeypatch):
    # The target takes the drift from the source's item at its own first settings: the source keeps the item until
    # then (renewing it at the cleared source restarted the drift), and lets it go at the hand-back.
    source, content = _storage_source()
    source.capture_history()
    content.item.capture_state = "landed"
    carried = source.take_history()
    renewed = _renewals(source, monkeypatch)
    _clear(source)
    assert renewed == []
    target, target_content = _storage_target(carried)
    try:
        assert renewed == []                                            # adopted, its first settings not yet run
        _first_settings(target_content)
        assert target_content.item.carries == [content.item] and renewed == ["mode"]
    finally:
        target.unbind()
    assert renewed == ["mode"]                                          # handed back once


def test_a_withdrawn_or_dropped_carry_hands_the_item_back(monkeypatch):
    for drop in ("withdraw", "other_activation"):
        source, content = _storage_source()
        source.capture_history()
        content.item.capture_state = "landed"
        carried = source.take_history()
        renewed = _renewals(source, monkeypatch)
        _clear(source)
        if drop == "withdraw":
            target, _content = _held_content("extruded_bubble")
            target.carry_history(carried)
            target.carry_history(None)
        else:
            target, _content = _storage_target(carried, activation=2)  # another activation's bind drops it
            target.unbind()
        assert renewed == ["mode"], drop


def test_a_lent_item_its_route_draws_with_again_is_kept(monkeypatch):
    # A move back before the hand-back: the source's route draws with the same item again, so it is not renewed.
    source, content = _storage_source()
    source.capture_history()
    content.item.capture_state = "landed"
    carried = source.take_history()
    renewed = _renewals(source, monkeypatch)
    source._content = content
    carried.release()
    assert renewed == [] and content not in source._lent
