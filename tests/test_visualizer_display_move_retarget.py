"""A Visualizer display move retargets the live owner; it never rebuilds the runtime.

Operator, 11 Nov: "we do not want teardowns and rebuilds unless absolutely needed. They are a last resort." The small
card moves by its arrow (Edit's, and the hover arrow's, which opens Edit): one fade-through that hops at zero opacity,
then Save (``_arrow_move_and_save``). An expanded card moves by its glyph through the takeover coordinator.

The rig is the real ``QuickDisplayVisualizerOwner`` (Spectrum, an in-process replay engine, a test clock), the real
``QuickCustomLayoutOwner`` and the real takeover coordinator, across two real Quick display units that are never
shown. Each unit's screen is a stand-in so the two have distinct identities side by side; their sizes are test-owned.
Publications are driven at the owner's own edge (a logical tick, then ``sync_present``), never by a timer.
"""
from __future__ import annotations

from dataclasses import replace as _replace
from types import SimpleNamespace

import pytest
from PySide6.QtCore import QCoreApplication, QEvent, QRect

from rendering.quick.custom_layout_owner import QuickCustomLayoutOwner
from tests.test_qtquick_custom_layout_owner import (
    _LiveCommitEngine, _Settings, _clock_unit, _clock_widgets, _configure_visualizer,
)
from widgets.spotify_visualizer import tick_pipeline
from widgets.spotify_visualizer.expanded_display_coordinator import (
    ExpandedDisplayCoordinator, ExpandedDisplayServices, display_key,
)
from widgets.spotify_visualizer.quick_display_visualizer_owner import QuickDisplayVisualizerOwner

SHADOW = {"background_color": (0, 0, 0, 0), "border_color": (255, 255, 255, 255), "border_width": 4.,
          "corner_radius": 6., "content_inset": 14., "shadow_enabled": False, "shadow_color": (0, 0, 0, 0),
          "shadow_blur": 0., "shadow_offset": (0., 0.), "shadow_spread": 0., "shadow_extensions": (0., 0., 0., 0.)}


def _screen(name, rect):
    return SimpleNamespace(geometry=lambda r=QRect(rect): QRect(r), name=lambda: name, serialNumber=lambda: name,
                           manufacturer=lambda: "", model=lambda: "", devicePixelRatio=lambda: 1.0)


class _Window:
    def __init__(self, real, screen):
        self._real, self._screen = real, screen

    @property
    def bound_screen(self):
        return self._screen

    def __getattr__(self, name):
        return getattr(self._real, name)


class _Runtime:
    """The real runtime, seen through a stand-in screen (its identity and geometry on the virtual desktop)."""

    def __init__(self, real, screen, rect):
        self._real = real
        self.window = _Window(real.window, screen)
        self.display_identity = _replace(real.display_identity, screen_key=screen.name(),
                                         geometry=(rect.x(), rect.y(), rect.width(), rect.height()))
        self.visualizer_screen = screen
        self.visualizer_area = self.visualizer_exact_area = (float(rect.width()), float(rect.height()))

    def __getattr__(self, name):
        return getattr(self._real, name)


class _Unit:
    def __init__(self, real, screen, rect):
        self._real = real
        self.runtime = _Runtime(real.runtime, screen, rect)

    def __getattr__(self, name):
        return getattr(self._real, name)


class _Rig:
    #: Where a card with nothing stored would stand. The rig's own stands at 100, 100, so here somebody has placed it.
    planned = (40., 40.)

    def __init__(self, qt_app, target_rect: QRect, *, mode: str = "spectrum"):
        widgets = _clock_widgets()
        widgets["clock"]["enabled"] = False
        widgets["spotify_visualizer"] = {"enabled": True, "mode": mode, "monitor": "1"}
        self.qt_app = qt_app
        real0, self.factory = _clock_unit(qt_app, widgets, generation=1202, screen_index=0)
        real1, _ = _clock_unit(qt_app, widgets, generation=1202, screen_index=1, factory=self.factory)
        self.reals = (real0, real1)
        rects = (QRect(0, 0, 1280, 720), QRect(target_rect))
        self.units = tuple(_Unit(real, _screen(f"retarget-{index}", rect), rect)
                           for index, (real, rect) in enumerate(zip(self.reals, rects)))
        self.clock = [0.0]
        self.owner = QuickDisplayVisualizerOwner(
            self.units[0].runtime, initial_mode=mode, bar_count=24,
            engine_factory=lambda _count: _LiveCommitEngine(), card_shadow_kwargs=SHADOW,
            transition_clock=lambda: self.clock[0], planned_origin_resolver=lambda _owner, _host=None: self.planned)
        self.units[0].attach_visualizer_owner(self.owner)
        self.current = {"unit": self.units[0]}
        self.reloads: list[str] = []
        self.settings = _Settings(widgets)
        self.layout = QuickCustomLayoutOwner(
            settings_manager=self.settings, participants_provider=lambda: self.units,
            visualizer_provider=lambda: (self.owner, self.current["unit"]), reload_request=self.reloads.append,
            visualizer_unit_transfer=self._transfer, live_config_commit=lambda: None)
        _configure_visualizer(self.owner, playing=True)
        self.owner.place.set_authored_outer_origin(100., 100.)
        self.owner.bind(engine_generation=3, activation_id=5)
        self.owner.place.apply_presentation(self.owner.place.resolve_ordinary_presentation())
        self.owner.start(interval_s=10.)
        state = self.owner.controller.logical_tick_state
        state._mode_teardown_block_until_ready = False
        state._mode_transition_ready = True
        state._waiting_for_fresh_engine_frame = False
        state._display_bars_source_generation = 3
        state._display_bars_source_activation = 5

    refuse_transfer = False
    admission = None                 # the real ``VisualizerAdmission`` a test placed it with: it follows a transfer

    def _transfer(self, target) -> bool:
        """``VisualizerHostBinding.transfer``'s owner edge (``refuse_transfer``: the host binding refuses)."""
        if self.refuse_transfer:
            return False
        source = self.current["unit"]
        self.owner.set_host(target.runtime)
        source.detach_visualizer_owner(self.owner)
        target.attach_visualizer_owner(self.owner)
        self.current["unit"] = target
        if self.admission is not None:
            self.admission._admitted = self.admission._admitted._replace(display=target)
        return True

    def publish(self, seconds: float = 1.0 / 60.0) -> bool:
        """One publication at the owner's edge, the test clock ``seconds`` later."""
        self.clock[0] += seconds
        assert tick_pipeline.logical_tick(self.owner.controller.logical_tick_state) is not None
        return self.owner.sync_present()

    def identity(self) -> dict:
        controller = self.owner.controller
        return {"owner": id(self.owner), "controller": id(controller),
                "logical_runtime": id(controller.logical_runtime), "engine": id(controller.engine),
                "render_identity": self.owner.render_identity}

    def revision(self) -> int:
        return int(self.owner.controller.render_bridge._last_revision)

    def close(self) -> None:
        self.layout.retire()
        for real in self.reals:
            real.retire()
        self.factory.deleteLater()
        self.qt_app.processEvents()
        # processEvents never delivers a deferred delete posted at this loop level: deliver the factory's here, so it is
        # not left for a later test's flush, where its QML engine takes that test's scene objects down with it.
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)


@pytest.fixture
def quiet_ticks(monkeypatch):
    monkeypatch.setattr(tick_pipeline, "consume_engine_bars", lambda _o, _n: (True, True))
    monkeypatch.setattr(tick_pipeline, "record_tick_perf", lambda _o, _n: None)


def _arrow_move_and_save(rig: _Rig, direction: str) -> None:
    """The small card onto its neighbour as the product moves it: Edit, the arrow's fade-through, Save."""
    assert rig.layout.start() is True
    scene = rig.current["unit"].runtime.scene_controller
    assert scene.custom_layout_overlay.model.transferItem(_visualizer_row(scene), direction) is True
    _publish_until_moved(rig)
    assert rig.layout.save() is True


@pytest.mark.parametrize("target_rect", [QRect(1280, 0, 1280, 720), QRect(1280, 0, 1920, 1080)],
                         ids=["same-size", "larger"])
def test_the_arrows_move_keeps_the_live_owner_both_ways_and_rebuilds_nothing(qt_app, quiet_ticks, target_rect):
    rig = _Rig(qt_app, target_rect)
    try:
        assert rig.publish(2.0)                 # past the first-appearance fade: the card is fully shown
        before, revision = rig.identity(), rig.revision()
        _arrow_move_and_save(rig, "right")
        assert rig.reloads == [] and rig.current["unit"] is rig.units[1]
        assert rig.identity() == before
        assert rig.owner.host is rig.units[1].runtime
        assert rig.settings.widgets["spotify_visualizer"]["monitor"] == "2"
        assert not rig.layout.is_active
        assert all(unit.runtime.scene_controller._custom_layout_session is None for unit in rig.units)
        # The target shows the rect the move projected (relative position, same shape), not the source's.
        projected = rig.units[1].runtime.scene_controller.visualizer_surface.item.presentation.outer_rect
        assert projected[2:] == (420.0, 280.0)
        expected_x = round((100 + 210) / 1280 * target_rect.width() - 210)
        assert abs(projected[0] - expected_x) <= 1.0
        assert rig.publish() and rig.revision() > revision
        # And back.
        revision = rig.revision()
        _arrow_move_and_save(rig, "left")
        assert rig.reloads == [] and rig.current["unit"] is rig.units[0] and rig.identity() == before
        assert rig.publish() and rig.revision() > revision
    finally:
        rig.close()


def test_a_card_nobody_placed_goes_where_such_a_card_stands_on_the_other_display(qt_app, quiet_ticks):
    """At the same relative place it could lie on that display's Media card, which it stands beside."""
    rig = _Rig(qt_app, QRect(1280, 0, 1920, 1080))
    rig.planned = (100., 100.)
    try:
        assert rig.publish(2.0)
        _arrow_move_and_save(rig, "right")
        assert rig.current["unit"] is rig.units[1]
        projected = rig.units[1].runtime.scene_controller.visualizer_surface.item.presentation.outer_rect
        assert projected == (100.0, 100.0, 420.0, 280.0)
    finally:
        rig.close()


def test_a_refused_move_leaves_the_source_exactly_and_writes_nothing(qt_app, quiet_ticks):
    """The host refuses the transfer at the arrow's zero-opacity hop: the retained scene stays on the source, fully
    shown again, the same owner and activation, and nothing is stored."""
    from copy import deepcopy

    rig = _Rig(qt_app, QRect(1280, 0, 1280, 720))
    try:
        assert rig.publish(2.0)
        before = deepcopy(rig.settings.widgets)
        identity = rig.identity()
        rig.refuse_transfer = True
        assert rig.layout.start() is True
        scene = rig.units[0].runtime.scene_controller
        commits = _record_commits(rig)
        assert scene.custom_layout_overlay.model.transferItem(_visualizer_row(scene), "right") is True
        _publish_until_moved(rig)
        assert rig.current["unit"] is rig.units[0] and rig.identity() == identity
        assert scene.visualizer_surface.render_identity == identity["render_identity"]   # the retained scene came back
        shown = [fade for index, fade, _wide in commits if index == 0]
        assert 0.0 in shown and shown[-1] == 1.0
        rig.layout.cancel()
        assert rig.current["unit"] is rig.units[0]
        assert rig.settings.widgets == before and rig.reloads == []
        assert not rig.layout.is_active
    finally:
        rig.close()


@pytest.fixture
def worker_run(monkeypatch):
    """The engine worker's own rules for a test (as ``test_visualizer_owner_engine_worker``): no device, a fresh run."""
    from core.visualizer_engine.engine_worker import EngineSession
    from widgets.spotify_visualizer import engine_worker_link

    def _device(_config=None):
        raise AssertionError("a test opened an audio device")

    monkeypatch.setattr("widgets.spotify_visualizer.audio_worker.create_audio_capture", _device)
    monkeypatch.setattr(EngineSession, "LIVE_EDGE_TIMEOUT_S", 10.0)
    engine_worker_link.reset_run_state_for_testing()
    yield
    engine_worker_link.reset_run_state_for_testing()


@pytest.mark.qt
def test_on_the_engine_worker_a_move_keeps_the_session_both_ways(qt_app, worker_run):
    """The product's default path: the owner on the engine worker (an in-process stand-in for the supervisor, so the
    order is deterministic). A display move in each direction, through the owner's own fade-through and the retained
    scene transfer, keeps the worker link, its session mapping, the owner, its controller and render identity, and
    the session keeps publishing with rising revisions. (The pre-1C.2 owner had no such move: the glyph's move ended
    in a runtime reload, a new owner on a new session; the in-process tests above prove that reload is gone.)"""
    from rendering.quick.runtime import QuickDisplayRuntime
    from rendering.quick.scene_controller import QuickSceneFactory
    from rendering.quick.state import QuickWindowPolicy
    from tests.test_visualizer_owner_engine_worker import _InProcessSupervisor, _pump
    from tools.visualizer_replay import owner_worker_gate as gate
    from tools.visualizer_replay.live_engine_gate import paced_pcm
    from widgets.spotify_visualizer import engine_worker_link

    pcm = paced_pcm(3.0)
    stand_in = _InProcessSupervisor()
    clock = [0.0]
    rig = gate.OwnerRig("spectrum", worker=True, supervisor=stand_in, cadence="thread", clock=clock)
    runtimes: list = []
    try:
        with engine_worker_link.recorded_capture_for_testing(pcm=pcm[0], pcm_rate=pcm[1]):
            owner = rig.build()
            home = owner.host
            factory = QuickSceneFactory()
            away = QuickDisplayRuntime(screen_index=1, runtime_generation=gate.GENERATION, screen=qt_app.primaryScreen(),
                                       scene_factory=factory,
                                       window_policy=QuickWindowPolicy(always_on_top=False, blank_cursor=False))
            runtimes.append((away, factory))
            link = owner._worker
            assert link is not None
            before = (id(owner), id(owner.controller), owner.render_identity, link, link.mapping_name)

            def run(target):
                done: list = []

                def hop() -> bool:
                    owner.host.scene_controller.visualizer_surface.hand_to(target.scene_controller.visualizer_surface)
                    return owner.set_host(target)
                assert owner.full_display.move_display(target, end_expanded=False, hop=hop, on_complete=done.append)
                for step in range(400):
                    clock[0] += 0.02
                    _pump(rig, 0.02)
                    if done:
                        break
                assert done == [True] and owner.host is target

            for target in (away, home):
                revision = int(owner.controller.render_bridge._last_revision)
                run(target)
                assert (id(owner), id(owner.controller), owner.render_identity, owner._worker,
                        owner._worker.mapping_name) == before
                for _ in range(10):
                    clock[0] += 0.02
                    _pump(rig, 0.02)
                assert int(owner.controller.render_bridge._last_revision) > revision
    finally:
        rig.close()
        for runtime, factory in runtimes:
            runtime.close_runtime()
            factory.deleteLater()
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)   # as ``_Rig.close``
        stand_in.close()


class _PrewarmTrace:
    """What the target display's item is told: prewarms begun, released and fed. (The Python renderer's inactive
    release went with it: the native core builds a mode's renderer at its first draw and keeps no prepared one.)"""

    def __init__(self, scene) -> None:
        self.scene = scene
        self.begun: list = []
        self.ended = 0
        self.fed = 0
        item = scene.visualizer_surface.attach()
        for name, record in (("begin_prewarm", self.begun.append), ("end_prewarm", None), ("feed_prewarm", None)):
            method = getattr(item, name)

            def spy(*args, _method=method, _name=name, _record=record, **kwargs):
                if _name == "begin_prewarm":
                    _record(args[0])
                elif _name == "end_prewarm" and item.prewarming:
                    self.ended += 1
                elif _name == "feed_prewarm" and args[0] is not None:
                    self.fed += 1
                return _method(*args, **kwargs)
            setattr(item, name, spy)

    @property
    def root(self):
        return self.scene.visualizer_surface.shell


def _visualizer_row(scene) -> int:
    model = scene.custom_layout_overlay.model
    return next(index for index, item in enumerate(model._items) if item.model_identity == "spotify_visualizer")


def _publish_until_moved(rig: _Rig, limit: int = 600) -> int:
    """An arrow's hop is one fade-through (``transfer_display``): publications until the move has completed."""
    for count in range(1, limit + 1):
        rig.publish()
        if not rig.owner.full_display.display_move_active and not rig.owner.full_display.fading:
            return count
    raise AssertionError("the display move never completed")


def test_edits_hop_swaps_into_the_display_its_arrow_prepared(qt_app, quiet_ticks):
    """Edit's display hop (1C.2): hovering the transfer arrow prepares the target's renderer on the target (the same
    prewarm a glyph move runs), and the hop's retained transfer adopts that prepared item: the identity it was
    prepared for becomes its render source and nothing it prepared is released in between, so the target's first
    visible frame draws with the renderer it prepared. Negative
    control (pre-change): the arrow prepared nothing, the target item first heard of the identity at the hop."""
    rig = _Rig(qt_app, QRect(1280, 0, 1280, 720))
    try:
        assert rig.publish(2.0)
        target_scene = rig.units[1].runtime.scene_controller
        trace = _PrewarmTrace(target_scene)
        assert rig.layout.start() is True
        source_scene = rig.units[0].runtime.scene_controller
        model, row = source_scene.custom_layout_overlay.model, _visualizer_row(source_scene)
        identity = rig.owner.render_identity
        model.setTransferHover(row, "right", True)
        assert trace.begun == [identity] and target_scene.visualizer_surface.item.prewarming
        assert rig.owner.full_display.prepared_display is rig.units[1].runtime
        assert trace.root.property("prepareOnly") is True
        rig.publish()
        rig.publish()
        # The native item reports its renderer prepared at once (the core builds it at its first draw), so the first
        # publication's feed is the prepared edge and the target rests from then on (a held renderer_prepared that
        # stays False feeds every publication: test_a_prepared_neighbour_redraws_nothing_until_the_hop_binds_...).
        assert trace.fed == 1
        assert model.transferItem(row, "right") is True
        assert rig.current["unit"] is rig.units[0]       # the hop waits for the fade-out's zero opacity
        _publish_until_moved(rig)
        assert rig.current["unit"] is rig.units[1] and rig.reloads == []
        item = target_scene.visualizer_surface.item
        assert item.render_identity == identity and not item.prewarming
        assert trace.ended == 0                    # adopted, never released
        assert rig.owner.full_display.prepared_display is None
        assert trace.root.property("prepareOnly") is False
        model.setTransferHover(row, "right", False)    # the arrow's leave after the hop releases nothing
        assert trace.ended == 0
        rig.layout.cancel()
    finally:
        rig.close()


def test_a_prepared_neighbour_redraws_nothing_until_the_hop_binds_the_live_source(qt_app, quiet_ticks):
    """A held arrow (1C.2): every publication feeds the neighbour while its renderer prepares; from the publication
    that finds it prepared it is fed nothing and asked for no redraw (its renderer kept, nothing released), however
    long the pointer rests; the hop then binds the live source with nothing older pending, so its first visible frame
    is the bridge's newest (rendered on two hidden hosts: evidence ``display/move_timing/20261114_save_cost/
    prepared_neighbour_after.json``). The never-shown units do not render, so the render thread's report is stood in
    for at the item's own query. Negative control (pre-change): fed and redrawn on every publication."""
    rig = _Rig(qt_app, QRect(1280, 0, 1280, 720))
    try:
        assert rig.publish(2.0)
        target_scene = rig.units[1].runtime.scene_controller
        trace = _PrewarmTrace(target_scene)
        item = target_scene.visualizer_surface.item
        updates = [0]
        update = item.update

        def counting_update():
            updates[0] += 1
            return update()
        item.update = counting_update
        reported = {"prepared": False}
        item.renderer_prepared = lambda mode_id, activation_id: reported["prepared"]
        assert rig.layout.start() is True
        source_scene = rig.units[0].runtime.scene_controller
        model, row = source_scene.custom_layout_overlay.model, _visualizer_row(source_scene)
        identity = rig.owner.render_identity
        model.setTransferHover(row, "right", True)
        rig.publish()
        rig.publish()
        assert trace.fed >= 2 and updates[0] >= 2                 # preparing: fed and redrawn
        reported["prepared"] = True
        rig.publish()                                             # the prepared edge
        fed, redrawn = trace.fed, updates[0]
        for _ in range(30):
            assert rig.publish()
        assert trace.fed == fed and updates[0] == redrawn         # resting: nothing fed, no redraw requested
        assert item.prewarming and trace.ended == 0
        assert rig.owner.full_display.prepared_display is rig.units[1].runtime
        assert model.transferItem(row, "right") is True
        _publish_until_moved(rig)
        assert rig.current["unit"] is rig.units[1] and rig.reloads == []
        assert item.render_identity == identity and not item.prewarming
        assert item._bridge is rig.owner.controller.render_bridge and updates[0] > redrawn
        rig.layout.cancel()
    finally:
        rig.close()


@pytest.mark.parametrize("hop", ["fade-through", "control-at-once"])
def test_an_arrow_hop_is_one_fade_through_that_carries_the_gpu_history(qt_app, quiet_ticks, monkeypatch, hop):
    """The small card's arrow (Edit's, and the hover arrow's, both ``transferItem``) moves as a fullscreen swap does
    (the operator, 7 Dec: fullscreen swaps kept Extruded Bubble's drift, the small card's swaps lost it): out where it
    is, the source's GPU-held history asked once as the fade-out begins, Edit's hop at zero opacity (its scene transfer
    takes the history before the clear and hands it to the target's item before its bind), in on the target at the
    rect the hop projected; Save then commits the target display. Control (the hop at full opacity, the old path): the
    card moves at once and no capture is ever asked, so the target's drift starts afresh."""
    from rendering.quick.visualizer.item import VisualizerRenderItem
    from rendering.quick.visualizer.surface import VisualizerSurface

    asked: list = []
    checks = {"n": 0}

    def captured(self):
        checks["n"] += 1
        return checks["n"] > 2

    monkeypatch.setattr(VisualizerSurface, "capture_history", lambda self: asked.append(self) or True)
    monkeypatch.setattr(VisualizerSurface, "history_captured", captured)
    events: list = []
    clear, bind = VisualizerRenderItem.clear_render_source, VisualizerRenderItem.bind_render_source
    monkeypatch.setattr(VisualizerRenderItem, "take_held_history",
                        lambda self: events.append(("take", len(asked))) or ("history", self.render_identity))
    monkeypatch.setattr(VisualizerRenderItem, "carry_held_history",
                        lambda self, carried: events.append(("carry", carried)))
    monkeypatch.setattr(VisualizerRenderItem, "clear_render_source",
                        lambda self: events.append(("clear",)) or clear(self))
    monkeypatch.setattr(VisualizerRenderItem, "bind_render_source",
                        lambda self, b, i: events.append(("bind", i)) or bind(self, b, i))
    rig = _Rig(qt_app, QRect(1280, 0, 1280, 720))
    try:
        assert rig.publish(2.0)
        if hop == "control-at-once":
            monkeypatch.setattr(rig.owner.full_display, "move_display", lambda *_a, **_k: False)
        assert rig.layout.start() is True
        source_scene = rig.units[0].runtime.scene_controller
        model, row = source_scene.custom_layout_overlay.model, _visualizer_row(source_scene)
        identity = rig.owner.render_identity
        model.setTransferHover(row, "right", True)
        rig.publish()
        commits = _record_commits(rig)
        events.clear()
        assert model.transferItem(row, "right") is True
        if hop == "control-at-once":
            assert rig.current["unit"] is rig.units[1]
            assert asked == [] and events[:2] == [("take", 0), ("clear",)]     # nothing captured to carry
            rig.layout.cancel()
            return
        assert rig.current["unit"] is rig.units[0] and events == []
        _publish_until_moved(rig)
        assert rig.current["unit"] is rig.units[1] and rig.reloads == [] and rig.owner.render_identity == identity
        assert asked == [source_scene.visualizer_surface]                                          # once, on the source
        assert events[:4] == [("take", 1), ("clear",), ("carry", ("history", identity)), ("bind", identity)], events
        on_source = [fade for index, fade, _wide in commits if index == 0]
        on_target = [fade for index, fade, _wide in commits if index == 1]
        visible_source = [fade for fade in on_source if fade > 0.0]
        assert visible_source and visible_source == sorted(visible_source, reverse=True)   # only fading out
        assert on_source[-1] == 0.0                                             # never shown again on the source
        visible_target = [fade for fade in on_target if fade > 0.0]
        assert visible_target == sorted(visible_target) and visible_target[-1] == 1.0
        local = rig.units[1].runtime.scene_controller.visualizer_surface.item.presentation.outer_rect
        assert 0.0 <= local[0] and local[0] + local[2] <= 1280.0                # on the target, inside it
        rig.layout.save()
        assert rig.settings.widgets["spotify_visualizer"]["monitor"] == "2" and rig.reloads == []
        # The way back carries it the same way.
        events.clear()
        checks["n"] = 0
        _arrow_move_and_save(rig, "left")
        assert rig.current["unit"] is rig.units[0] and rig.reloads == [] and rig.owner.render_identity == identity
        assert asked == [unit.runtime.scene_controller.visualizer_surface for unit in rig.units]
        assert events[:4] == [("take", 2), ("clear",), ("carry", ("history", identity)), ("bind", identity)], events
    finally:
        rig.close()


@pytest.mark.parametrize("meanwhile", ["edit-cancelled", "dragged-across"])
def test_an_arrow_hop_that_no_longer_stands_at_zero_opacity_fades_back_where_it_is(qt_app, quiet_ticks, meanwhile):
    """The arrow's move is re-checked at its zero-opacity edge: Edit cancelled during the fade-out, or the card dragged
    across meanwhile (its own hop already moved it), and the arrow's hop changes nothing; the view fades back in
    where it is, the same owner and activation. Control (nothing meanwhile): ``test_an_arrow_hop_is_one_fade_through_
    that_carries_the_gpu_history``."""
    rig = _Rig(qt_app, QRect(1280, 0, 1280, 720))
    try:
        assert rig.publish(2.0)
        before = rig.identity()
        assert rig.layout.start() is True
        source_scene = rig.units[0].runtime.scene_controller
        model, row = source_scene.custom_layout_overlay.model, _visualizer_row(source_scene)
        assert model.transferItem(row, "right") is True
        rig.publish()
        assert rig.owner.full_display.display_move_active
        if meanwhile == "edit-cancelled":
            rig.layout.cancel()
            expected = rig.units[0]
        else:
            item = next(entry for entry in rig.layout.session.items() if entry.model_identity == "spotify_visualizer")
            proposed = QRect(1280 + 200, 100, item.current_global_rect.width(), item.current_global_rect.height())
            item.set_geometry(rig.layout.resolve_move(item, proposed, proposed.center()))
            rig.layout.session.notify_item_changed(item)                        # as the overlay's drag sample does
            assert rig.current["unit"] is rig.units[1]                         # the drag's own hop, at once
            expected = rig.units[1]
        commits = _record_commits(rig)
        _publish_until_moved(rig)
        assert rig.current["unit"] is expected and rig.owner.host is expected.runtime
        assert rig.identity() == before and rig.reloads == []
        shown = [fade for index, fade, _wide in commits if rig.units[index] is expected]
        assert shown and shown[-1] == 1.0                                       # back in, fully, where it is
        if rig.layout.is_active:
            rig.layout.cancel()
    finally:
        rig.close()


def _switch_mode(rig: _Rig, mode: str) -> None:
    """A change of mode from the click to the last frame of its fade."""
    from widgets.spotify_visualizer.feature_replay import offline_activation_request

    assert rig.owner.mode_change.request_mode(mode, **offline_activation_request(mode))
    _finish_the_change(rig)


def _finish_the_change(rig: _Rig) -> None:
    owner = rig.owner
    for _ in range(400):
        if owner.mode_change.phase == "waiting_target":
            # The in-process stand-in engine's first frame of the target activation (as the rig's own start).
            identity, state = owner._render_identity, owner.controller.logical_tick_state
            state._waiting_for_fresh_engine_frame = False
            state._display_bars_source_generation = identity.engine_generation
            state._display_bars_source_activation = identity.activation_id
        rig.publish()
        if owner.mode_change.phase == "idle":
            break
    assert owner.mode_change.phase == "idle"


@pytest.mark.parametrize("first", ["the-move", "the-change"])
def test_a_move_to_another_display_during_a_change(qt_app, quiet_ticks, first):
    """Both run to their end whichever began first: one picture, of the new mode, fully shown on the other display."""
    rig = _Rig(qt_app, QRect(1280, 0, 1280, 720))
    try:
        owner = rig.owner
        assert rig.publish(2.0) and rig.layout.start() is True
        source_scene = rig.units[0].runtime.scene_controller
        model, row = source_scene.custom_layout_overlay.model, _visualizer_row(source_scene)
        before, target = owner.controller.mode_id, "oscilloscope"
        assert before != target
        if first == "the-move":
            assert model.transferItem(row, "right") is True
            rig.publish()
            assert owner.full_display.display_move_active
            _switch_mode(rig, target)
        else:
            from widgets.spotify_visualizer.feature_replay import offline_activation_request

            assert owner.mode_change.request_mode(target, **offline_activation_request(target))
            rig.publish()
            assert model.transferItem(row, "right") is True and not owner.is_settled
            _finish_the_change(rig)
        _publish_until_moved(rig)
        assert rig.current["unit"] is rig.units[1] and owner.host is rig.units[1].runtime and rig.reloads == []
        assert owner.controller.mode_id == target == owner.render_identity.mode_id and not owner.mode_change.is_requested
        record = owner.host.scene_controller.visualizer_surface.item.presentation
        assert record.scene_fade == record.content_fade == 1.0
        rig.layout.cancel()
    finally:
        rig.close()


@pytest.mark.parametrize("moved", [True, False], ids=["after-an-arrow-move", "same-display"])
def test_an_edit_mode_switch_to_a_framed_3d_profile_publishes_with_the_targets_shell(qt_app, quiet_ticks, moved):
    """Inside Edit (the hover arrow opens it), a mode switch from a planar card to a framed 3D mode exchanges Edit's
    draft profile while hidden; a display with no saved pose for the new profile starts it at the canonical baseline,
    the outgoing card's own extent. The owner reused Edit's live working stage whenever the extent matched, so the
    target was resolved with the outgoing card's shell (CARD, CARD_INTERIOR) and the controller refused every
    snapshot for its policy: nothing drawn until the activation deadline rebuilt the runtime (7 Dec, the operator's
    log: after an arrow move, Extruded Spectrum in Edit). Now the target publishes, completes, and lands on Edit's
    working rect for the new profile, frameless. Negative control (checked on the pre-fix owner): every one of the
    target's snapshots refused, the activation held in ``waiting_target``; the same switch outside Edit completed."""
    rig = _Rig(qt_app, QRect(1280, 0, 1280, 720))
    try:
        owner = rig.owner
        # The product's activator (display_manager): Edit exchanges its draft profile at the hidden edge.
        owner.mode_change._switch_edit_profile = (
            lambda target: not rig.layout.is_editing or rig.layout.activate_edit_visualizer_profile(target))
        assert rig.publish(2.0)
        assert rig.layout.start() is True
        source_scene = rig.units[0].runtime.scene_controller
        if moved:
            model, row = source_scene.custom_layout_overlay.model, _visualizer_row(source_scene)
            assert model.transferItem(row, "right") is True
            _publish_until_moved(rig)
        for _ in range(3):
            rig.publish()
        scene = owner.host.scene_controller
        outgoing = scene.visualizer_surface.item.presentation
        refused = []
        publish = owner.controller.publish_render_snapshot
        monkey = (lambda logical, presentation, **kwargs:
                  publish(logical, presentation, **kwargs) or refused.append(presentation.shell_policy) or False)
        owner.controller.publish_render_snapshot = monkey
        _switch_mode(rig, "extruded_spectrum")
        assert refused == [] and rig.reloads == []
        record = scene.visualizer_surface.item.presentation
        draft = next(entry for entry in rig.layout.session.items() if entry.model_identity == "spotify_visualizer"
                     and not entry.profile_parked and not entry.removed)
        assert draft.source_key.geometry_variant == "3d:extruded_spectrum"
        assert tuple(record.viewport_extent) == tuple(outgoing.viewport_extent)   # the case: the extent is shared
        assert record.shell_policy is owner.controller.presentation_policy.shell_policy is not outgoing.shell_policy
        x, y = rig.units[1 if moved else 0].runtime.display_identity.geometry[:2]
        rect = draft.current_global_rect
        assert record.outer_rect == pytest.approx((rect.x() - x, rect.y() - y, rect.width(), rect.height()))
        rig.layout.cancel()
    finally:
        rig.close()


class _Manager:
    """What ``VisualizerAdmission.layout_profile`` asks its manager for."""

    def __init__(self, rig: _Rig) -> None:
        self._rig, self._quick_custom_layout_owner = rig, rig.layout

    @property
    def look(self):
        return SimpleNamespace(widgets=self._rig.settings.get_widgets_map())


def _admit(rig: _Rig) -> None:
    """The product's answers about what is stored and drafted for a mode, over the rig's own settings and Edit."""
    from engine.visualizer_admission import VisualizerAdmission, _Admitted

    rig.manager = _Manager(rig)                  # the admission holds it weakly
    rig.admission = VisualizerAdmission(rig.manager)
    rig.admission._admitted = _Admitted(rig.owner, rig.units[0])
    rig.owner.place._stored_place = rig.admission.layout_profile
    rig.owner.mode_change._switch_edit_profile = (
        lambda target: not rig.layout.is_editing or rig.layout.activate_edit_visualizer_profile(target))
    assert rig.publish(2.0)


def _drag_card(rig: _Rig, dx: int, dy: int) -> None:
    item = next(entry for entry in rig.layout.session.active_items() if entry.model_identity == "spotify_visualizer")
    item.set_geometry(item.current_global_rect.translated(dx, dy))
    rig.layout.session.notify_item_changed(item)
    rig.publish()


def _store_place(rig: _Rig) -> None:
    assert rig.layout.start() is True
    _drag_card(rig, 40, 30)
    assert rig.layout.save() is True
    rig.publish()


@pytest.mark.parametrize("stored", [True, False], ids=["a-stored-place", "the-authored-place"])
@pytest.mark.parametrize("modes, hopped", [
    (("extruded_spectrum", "spectrum"), False), (("extruded_spectrum",), False),
    (("extruded_spectrum", "spectrum"), True)], ids=["and-back", "stays", "and-back-on-the-other-display"])
def test_cancel_after_a_mode_switch_inside_edit_leaves_no_place_of_the_cancelled_one(
        qt_app, quiet_ticks, stored, modes, hopped):
    """Inside Edit the card is moved and the mode changes to another layout profile; then Cancel. The card stands where
    the same changes of mode without that Edit put it, and the authored place is heard again where nothing is stored.
    Before, the change of profile left the cancelled Edit's place behind as the stored one: every case failed."""
    def run(edited: bool):
        rig = _Rig(qt_app, QRect(1280, 0, 1280, 720))
        try:
            _admit(rig)
            if stored:
                _store_place(rig)
            if edited:
                assert rig.layout.start() is True
                _drag_card(rig, 90, 60)
                if hopped:
                    scene = rig.units[0].runtime.scene_controller
                    assert scene.custom_layout_overlay.model.transferItem(_visualizer_row(scene), "right") is True
                    _publish_until_moved(rig)
                    assert rig.current["unit"] is rig.units[1]
            for mode in modes:
                _switch_mode(rig, mode)
                if edited:
                    _drag_card(rig, 15, 10)
            if edited:
                assert rig.layout.cancel() is True
            for _ in range(3):
                rig.publish()
            assert rig.reloads == [] and rig.current["unit"] is rig.units[0]
            heard = rig.owner.place.set_authored_outer_origin(120., 130.)
            rig.publish()
            record = rig.owner.host.scene_controller.visualizer_surface.item.presentation
            return heard, record.outer_rect, record.viewport_extent, record.content_rotation_quarters
        finally:
            rig.close()

    plain, cancelled = run(False), run(True)
    assert cancelled[0] is plain[0]
    assert cancelled[1] == pytest.approx(plain[1]) and cancelled[2:] == plain[2:]


@pytest.mark.parametrize("found", ["by-the-baseline", "by-the-stored-place"])
def test_cancel_over_a_card_that_is_gone_closes_edit_and_asks_for_one_rebuild(qt_app, quiet_ticks, monkeypatch, found):
    """The layout profile changed inside Edit and the retained item is gone by then, before the session's baseline is
    drawn or after it. Going back to the stored place raised through Cancel, and nobody asked for the rebuild."""
    rig = _Rig(qt_app, QRect(1280, 0, 1280, 720))
    try:
        _admit(rig)
        assert rig.layout.start() is True
        _switch_mode(rig, "extruded_spectrum")
        scene, session = rig.units[0].runtime.scene_controller, rig.layout.session

        def gone(*_args, **_kwargs):
            raise RuntimeError("Internal C++ object already deleted.")

        baseline = session.restore_baseline
        with monkeypatch.context() as patch:
            if found == "by-the-baseline":
                patch.setattr(scene.visualizer_surface, "apply_presentation", gone)
                patch.setattr(session, "restore_baseline", gone)
            else:
                patch.setattr(session, "restore_baseline",
                              lambda: (baseline(), patch.setattr(scene.visualizer_surface, "apply_presentation", gone)))
            assert rig.layout.cancel() is True
        assert not rig.layout.is_active and rig.reloads == ["cancel_corrupt_retained_runtime"]
    finally:
        rig.close()


@pytest.mark.parametrize("wide", [False, True], ids=["ordinary", "display-wide"])
def test_a_refused_first_snapshot_costs_a_stored_place_nothing_of_its_world(qt_app, quiet_ticks, monkeypatch, wide):
    """A change to a mode with a stored world of its own, whose first snapshot the render bridge refuses. Over the whole
    display that snapshot's world is the display's: it was committed before the bridge was asked, and the stored
    300 x 300 became 534.6 x 300 for good."""
    from copy import deepcopy

    rig = _Rig(qt_app, QRect(1280, 0, 1280, 720))
    try:
        _admit(rig)
        _store_place(rig)
        widgets = deepcopy(dict(rig.settings.get_widgets_map()))
        for layouts in widgets["custom_layout"]["displays"].values():
            entry = deepcopy(layouts["spotify_visualizer"]["planar"])
            entry["size_payload"]["viewport_extent"] = [300., 300.]
            layouts["spotify_visualizer"]["3d:extruded_spectrum"] = entry
        rig.settings.set_widgets_map(widgets)
        if wide:
            rig.owner.full_display.set_expanded_display(True, animate=False)
            rig.publish()
        bridge, refused = type(rig.owner.controller.render_bridge), []
        publish = bridge.publish

        def refusing(asked, snapshot):
            if snapshot.logical.mode_id == "extruded_spectrum" and not refused:
                refused.append(snapshot.presentation.viewport_extent)
                return False
            return publish(asked, snapshot)

        monkeypatch.setattr(bridge, "publish", refusing)
        _switch_mode(rig, "extruded_spectrum")
        assert len(refused) == 1 and (refused[0] != (300., 300.)) is wide
        rig.owner.full_display.set_expanded_display(False, animate=False)
        rig.publish()
        assert rig.owner.host.visualizer_item.presentation.viewport_extent == (300., 300.)
        assert rig.owner.controller.committed_viewport_extent == (300., 300.)
    finally:
        rig.close()


def test_a_new_render_identity_while_the_arrow_is_held_is_prepared_again(qt_app, quiet_ticks):
    """The prepared edge belongs to one render identity: when the identity changes while the arrow is held (a mode
    change), the neighbour is fed again until the new identity's renderer reports prepared, then rests again.
    Negative control (a prepared flag not keyed to the identity): the new identity is never fed."""
    import dataclasses

    rig = _Rig(qt_app, QRect(1280, 0, 1280, 720))
    try:
        assert rig.publish(2.0)
        target_scene = rig.units[1].runtime.scene_controller
        trace = _PrewarmTrace(target_scene)
        item = target_scene.visualizer_surface.item
        prepared: set[int] = set()
        item.renderer_prepared = lambda mode_id, activation_id: int(activation_id) in prepared
        assert rig.layout.start() is True
        source_scene = rig.units[0].runtime.scene_controller
        model, row = source_scene.custom_layout_overlay.model, _visualizer_row(source_scene)
        first = rig.owner.render_identity
        model.setTransferHover(row, "right", True)
        rig.publish()
        prepared.add(int(first.activation_id))
        rig.publish()                                             # the first identity's prepared edge
        fed = trace.fed
        rig.publish()
        assert trace.fed == fed                                   # resting
        second = dataclasses.replace(first, activation_id=int(first.activation_id) + 1)
        rig.owner._render_identity = second                       # the identity changes while the arrow is held
        rig.publish()
        rig.publish()
        assert trace.fed >= fed + 2                               # the new identity is prepared again
        prepared.add(int(second.activation_id))
        rig.publish()                                             # its prepared edge
        fed = trace.fed
        for _ in range(5):
            rig.publish()
        assert trace.fed == fed                                   # resting again
        rig.owner._render_identity = first
        rig.layout.cancel()
    finally:
        rig.close()


def test_an_abandoned_arrow_hover_releases_the_prepared_display_exactly_once(qt_app, quiet_ticks):
    """Leaving the arrow without clicking ends the target's preparation once (its renderer released, its card no
    longer drawn); a repeated leave and Edit's end release nothing more. Negative control: nothing was prepared."""
    rig = _Rig(qt_app, QRect(1280, 0, 1280, 720))
    try:
        assert rig.publish(2.0)
        target_scene = rig.units[1].runtime.scene_controller
        trace = _PrewarmTrace(target_scene)
        assert rig.layout.start() is True
        source_scene = rig.units[0].runtime.scene_controller
        model, row = source_scene.custom_layout_overlay.model, _visualizer_row(source_scene)
        model.setTransferHover(row, "right", True)
        model.setTransferHover(row, "right", True)     # a repeated entry edge prepares nothing twice
        assert len(trace.begun) == 1
        model.setTransferHover(row, "right", False)
        assert trace.ended == 1
        assert not target_scene.visualizer_surface.item.prewarming
        assert trace.root.property("presentationActive") is False and trace.root.property("prepareOnly") is False
        model.setTransferHover(row, "right", False)
        rig.layout.cancel()
        assert trace.ended == 1
        assert rig.current["unit"] is rig.units[0] and rig.owner.full_display.prepared_display is None
    finally:
        rig.close()


def test_a_drag_nearing_the_seam_prepares_the_neighbour_and_turning_back_releases_it(qt_app, quiet_ticks):
    """A Visualizer drag's own move samples (no poll): within one card width of the seam the neighbour prepares,
    past one and a half it is released (once), and a drag that ends near the seam without crossing releases it."""
    rig = _Rig(qt_app, QRect(1280, 0, 1280, 720))
    try:
        assert rig.publish(2.0)
        target_scene = rig.units[1].runtime.scene_controller
        trace = _PrewarmTrace(target_scene)
        assert rig.layout.start() is True
        item = next(entry for entry in rig.layout.session.items() if entry.model_identity == "spotify_visualizer")
        width, height = item.current_global_rect.width(), item.current_global_rect.height()

        def drag_to(x: int) -> None:
            proposed = QRect(x, 100, width, height)
            rig.layout.resolve_move(item, proposed, proposed.center())

        drag_to(100)                                    # far from the seam: nothing
        assert trace.begun == []
        drag_to(1280 - width - width // 2)              # within one card width of the seam
        assert len(trace.begun) == 1 and rig.owner.full_display.prepared_display is rig.units[1].runtime
        drag_to(1280 - width - width)                   # between the two distances: kept
        assert trace.ended == 0
        drag_to(1280 - width - 2 * width)               # turned back past one and a half widths
        assert trace.ended == 1 and rig.owner.full_display.prepared_display is None
        drag_to(1280 - width - 10)
        assert len(trace.begun) == 2
        rig.layout.clear_move_guides()                  # the drag ends without crossing
        assert trace.ended == 2 and rig.current["unit"] is rig.units[0]
        rig.layout.cancel()
    finally:
        rig.close()


def _coordinator(rig: _Rig, covers: list, writes: list) -> ExpandedDisplayCoordinator:
    intent_path = "widgets.spotify_visualizer.expanded_display_requested"

    def persist(value: bool) -> None:
        rig.settings.set(intent_path, value)
        rig.settings.save()
        writes.append(bool(value))

    def cover(unit, covered, fade_s):
        covers.append((display_key(unit), bool(covered)))
        unit.runtime.scene_controller.set_ordinary_widgets_covered(covered, fade_s=fade_s)

    coordinator = ExpandedDisplayCoordinator(ExpandedDisplayServices(
        admitted_owner=lambda: rig.owner, admitted_unit=lambda: rig.current["unit"],
        requested=lambda: rig.settings.get(intent_path, False), persist_requested=persist,
        mode_capable=lambda _mode: True, edit_active=lambda: rig.layout.is_active,
        publish_glyph=lambda unit, available, expanded: unit.runtime.scene_controller.set_visualizer_expand_glyph(
            available, expanded),
        cover_widgets=cover,
        move_to_display=lambda key: rig.layout.transfer_visualizer_presentation_to(
            next(unit for unit in rig.units if display_key(unit) == key)),
        display_unit=lambda key: next((unit for unit in rig.units if display_key(unit) == key), None)))
    coordinator.generation_ready()
    return coordinator


def _record_commits(rig: _Rig) -> list:
    """Every record each display's scene is given: (display index, scene_fade, display-wide?)."""
    seen: list = []
    for index, unit in enumerate(rig.units):
        scene = unit.runtime.scene_controller
        apply = scene.visualizer_surface.apply_presentation

        def recording(presentation, *, active=True, _apply=apply, _index=index):
            seen.append((_index, round(float(presentation.scene_fade), 4),
                         presentation.outer_rect[2] > 1000.0))
            return _apply(presentation, active=active)
        scene.visualizer_surface.apply_presentation = recording
    return seen


@pytest.mark.parametrize("start_expanded", [False, True], ids=["from-ordinary", "from-expanded"])
def test_a_diagonal_is_one_fade_through_that_ends_expanded_on_the_target(qt_app, quiet_ticks, start_expanded):
    """The move is one fade-through across the displays: out where it is, the move at zero opacity, in display-wide
    on the target. The ordinary card is never shown on either display in between, nothing is rebuilt, and a move
    from an ordinary card ends expanded with the intent persisted (it used to end ordinary: the reload the move
    requested replaced the generation before the enter could commit)."""
    from core.expanded_visualizer_takeover import Phase

    rig = _Rig(qt_app, QRect(1280, 0, 1920, 1080))
    covers: list = []
    writes: list = []
    try:
        assert rig.publish(2.0)                 # past the first-appearance fade: the card is fully shown
        coordinator = _coordinator(rig, covers, writes)
        source, target = rig.units
        if start_expanded:
            assert coordinator.glyph_pressed(source, True)
            for _ in range(240):
                rig.publish()
                if coordinator.phase is Phase.EXPANDED:
                    break
            assert coordinator.phase is Phase.EXPANDED and writes == [True]
        before = rig.identity()
        commits = _record_commits(rig)
        assert coordinator.expand_on_display(source, target)
        assert coordinator.phase is Phase.TRANSFER_PENDING
        for _ in range(600):
            rig.publish()
            if coordinator.phase is not Phase.TRANSFER_PENDING:
                break
        assert coordinator.phase is Phase.EXPANDED, coordinator.phase
        assert rig.reloads == [] and rig.identity() == before and rig.current["unit"] is target
        assert rig.owner.full_display.expanded_display and writes == [True]
        # The source: only fading out (display-wide when it started so), then once at zero on its ordinary card
        # (the record the move commits), never visible again.
        on_source = [(fade, wide) for index, fade, wide in commits if index == 0]
        on_target = [(fade, wide) for index, fade, wide in commits if index == 1]
        visible_source = [fade for fade, _wide in on_source if fade > 0.0]
        assert visible_source == sorted(visible_source, reverse=True)
        assert all(wide is start_expanded for fade, wide in on_source if fade > 0.0)
        # The target: from zero up to full, display-wide whenever anything of it shows.
        visible_target = [fade for fade, wide in on_target if fade > 0.0]
        assert visible_target and visible_target == sorted(visible_target) and visible_target[-1] == 1.0
        assert all(wide for fade, wide in on_target if fade > 0.0)
        # Widgets: the source's come back (if they were covered) and the target's leave with the arrival.
        assert covers[-1] == (display_key(target), True)
    finally:
        rig.close()


@pytest.mark.parametrize("lands_after", [3, None], ids=["lands", "never-lands"])
def test_a_move_captures_the_gpu_history_as_the_fade_out_begins_and_holds_the_source_until_it_lands(
        qt_app, quiet_ticks, monkeypatch, lands_after):
    """N3.9 on the real owner: the source's GPU-held history (Extruded Bubble's drift) is asked for once, as the fade-out
    begins, while the source still draws. If it has not landed when the fade-out reaches zero, the source is held under
    one 8-bit level yet still drawn (``_PREWARM_SCENE_FADE``: above Qt's render cut, so its capture lands), and the hop
    follows the landing; a capture that never lands holds it no longer than ``_HISTORY_CAPTURE_DEADLINE_S`` and the
    move completes (the target starts its history afresh). Control: a mode with no GPU history holds nothing."""
    from core.expanded_visualizer_takeover import Phase
    from rendering.quick.visualizer.surface import VisualizerSurface
    from widgets.spotify_visualizer import visualizer_full_display as part

    asked: list = []
    checks = {"n": 0}

    def capture(self):
        asked.append(self)
        return True

    def captured(self):
        checks["n"] += 1
        return lands_after is not None and checks["n"] > lands_after

    monkeypatch.setattr(VisualizerSurface, "capture_history", capture)
    monkeypatch.setattr(VisualizerSurface, "history_captured", captured)
    rig = _Rig(qt_app, QRect(1280, 0, 1920, 1080))      # last: its threads end with the try alone
    try:
        assert rig.publish(2.0)
        coordinator = _coordinator(rig, [], [])
        source, target = rig.units
        commits = _record_commits(rig)
        assert coordinator.expand_on_display(source, target)
        for _ in range(600):
            rig.publish()
            if coordinator.phase is not Phase.TRANSFER_PENDING:
                break
        assert coordinator.phase is Phase.EXPANDED and rig.current["unit"] is target
        assert asked == [source.runtime.scene_controller.visualizer_surface]   # once, on the source
        on_source = [fade for index, fade, _wide in commits if index == 0]
        held = [fade for fade in on_source if fade == round(part._PREWARM_SCENE_FADE, 4)]
        assert held                                                   # the source held, still drawn
        assert on_source[0] > held[0]                                 # asked while the fade-out showed the source
        if lands_after is None:
            # Bounded: the hold spans the deadline at the rig's publication step (1/60 s), then the move goes on.
            assert len(held) <= int(part._HISTORY_CAPTURE_DEADLINE_S * 60) + 2
    finally:
        rig.close()


def test_control_a_move_with_no_gpu_history_holds_nothing(qt_app, quiet_ticks, monkeypatch):
    from core.expanded_visualizer_takeover import Phase
    from rendering.quick.visualizer.surface import VisualizerSurface
    from widgets.spotify_visualizer import visualizer_full_display as part

    monkeypatch.setattr(VisualizerSurface, "capture_history", lambda self: False)
    monkeypatch.setattr(VisualizerSurface, "history_captured", lambda self: False)
    rig = _Rig(qt_app, QRect(1280, 0, 1920, 1080))
    try:
        assert rig.publish(2.0)
        coordinator = _coordinator(rig, [], [])
        commits = _record_commits(rig)
        assert coordinator.expand_on_display(*rig.units)
        for _ in range(600):
            rig.publish()
            if coordinator.phase is not Phase.TRANSFER_PENDING:
                break
        assert coordinator.phase is Phase.EXPANDED
        assert round(part._PREWARM_SCENE_FADE, 4) not in [fade for index, fade, _w in commits if index == 0]
    finally:
        rig.close()


@pytest.mark.parametrize("collapse_with", ["glyph", "key"])
@pytest.mark.parametrize("route", ["while-away", "after-return-hop", "restored-at-startup"])
def test_fullscreen_excursion_returns_to_the_ordinary_card(qt_app, quiet_ticks, collapse_with, route):
    """Use the retained move, then collapse from either physical display through the two production input routes."""
    from core.expanded_visualizer_takeover import Phase
    from tests._display_manager_doubles import bare_display_manager

    rig = _Rig(qt_app, QRect(1280, 60, 900, 580))
    try:
        assert rig.publish(2.0)
        assert rig.owner.place.set_authored_outer_origin(793., 363.)
        source, target = rig.units
        source_scene = source.runtime.scene_controller
        before = source_scene.visualizer_surface.item.presentation.outer_rect
        if route == "restored-at-startup":
            rig.settings.set("widgets.spotify_visualizer.expanded_display_requested", True)
        placement = rig.settings.get_widgets_map()
        placement["spotify_visualizer"]["expanded_display_requested"] = False
        identity = rig.identity()
        covers, writes = [], []
        coordinator = _coordinator(rig, covers, writes)

        def finish():
            for _ in range(600):
                rig.publish()
                if coordinator.phase in (Phase.ORDINARY, Phase.EXPANDED):
                    return
            pytest.fail(f"takeover did not settle: {coordinator.phase}")

        if route == "after-return-hop":
            assert coordinator.glyph_pressed(source, True)
            finish()
        if route == "restored-at-startup":
            assert coordinator.phase is Phase.EXPANDED and writes == []

        assert coordinator.expand_on_display(source, target)
        finish()
        assert rig.current["unit"] is target and coordinator.phase is Phase.EXPANDED
        assert target.runtime.scene_controller.visualizer_expanded_overlays_drawn
        assert target.runtime.scene_controller.ordinary_widgets_covered
        if route == "after-return-hop":
            assert coordinator.expand_on_display(target, source)
            finish()

        live_unit = rig.current["unit"]
        manager = bare_display_manager(_retired=False, visualizer_on=live_unit,
                                       _expanded_display_coordinator=coordinator)

        def collapse():
            if collapse_with == "key":
                assert manager.expanded_view.press_key(live_unit)
            else:
                assert manager.expanded_view.press_glyph(live_unit, False)
            finish()

        if route in {"while-away", "restored-at-startup"}:
            # A retained host refusal must fade back to expanded; a missing ordinary display is rejected before
            # warming a target. Neither failure can commit the false intent or consume the ordinary placement.
            rig.refuse_transfer = True
            collapse()
            assert coordinator.phase is Phase.EXPANDED and rig.current["unit"] is target
            assert target.runtime.scene_controller.visualizer_expanded_overlays_drawn
            assert target.runtime.scene_controller.ordinary_widgets_covered
            rig.refuse_transfer = False
            units = rig.units
            rig.units = (target,)
            collapse()
            assert coordinator.phase is Phase.EXPANDED and rig.current["unit"] is target
            assert rig.settings.get("widgets.spotify_visualizer.expanded_display_requested") is True
            rig.units = units

        collapse()
        assert coordinator.phase is Phase.ORDINARY
        assert rig.current["unit"] is source
        assert source_scene.visualizer_surface.item.presentation.outer_rect == before
        assert rig.settings.get_widgets_map() == placement
        assert rig.identity() == identity and rig.reloads == []
        assert coordinator.covered_unit is None
        assert writes == ([False] if route == "restored-at-startup" else [True, False])
        assert rig.settings.save_calls == len(writes)
        assert not rig.owner.full_display.expanded_display
        for unit in rig.units:
            scene = unit.runtime.scene_controller
            assert not scene.visualizer_expanded_overlays_drawn
            assert not scene.ordinary_widgets_covered
    finally:
        rig.close()


def test_a_fullscreen_excursion_comes_back_on_its_display_after_a_settings_return(qt_app, quiet_ticks):
    """Operator, 8 Dec: the view sent full display onto the other display came back on the Visualizer's own after a
    Settings close. The return admits the owner at its ordinary placement; the readiness moves it back through the
    real retained transfer at once (before reveal), display-wide with its overlays and the target's widgets covered,
    writing nothing; the collapse then returns the card to its ordinary display and rect."""
    from core.expanded_visualizer_takeover import Phase

    rig = _Rig(qt_app, QRect(1280, 60, 900, 580))
    try:
        assert rig.publish(2.0)
        assert rig.owner.place.set_authored_outer_origin(793., 363.)
        source, target = rig.units
        before = source.runtime.scene_controller.visualizer_surface.item.presentation.outer_rect
        covers, writes = [], []
        coordinator = _coordinator(rig, covers, writes)

        def settle():
            for _ in range(600):
                rig.publish()
                if coordinator.phase in (Phase.ORDINARY, Phase.EXPANDED):
                    return
            pytest.fail(f"takeover did not settle: {coordinator.phase}")

        assert coordinator.expand_on_display(source, target)
        settle()
        assert rig.current["unit"] is target and writes == [True]
        # Settings: the owner retires (the view collapses unanimated, the widgets return) and its close admits the
        # owner at its ordinary placement again (here the retained admission moved back, scene and all).
        coordinator.owner_retired("settings")
        assert rig.layout.transfer_visualizer_presentation_to(source) and not rig.owner.full_display.expanded_display
        assert rig.current["unit"] is source
        coordinator.generation_ready()
        assert coordinator.phase is Phase.EXPANDED and rig.current["unit"] is target
        assert rig.owner.full_display.expanded_display and coordinator.state.ordinary_display == display_key(source)
        assert target.runtime.scene_controller.ordinary_widgets_covered
        assert not source.runtime.scene_controller.ordinary_widgets_covered
        assert rig.publish()
        assert target.runtime.scene_controller.visualizer_expanded_overlays_drawn
        assert writes == [True] and rig.reloads == []
        assert coordinator.glyph_pressed(target, False)
        settle()
        assert coordinator.phase is Phase.ORDINARY and rig.current["unit"] is source
        assert source.runtime.scene_controller.visualizer_surface.item.presentation.outer_rect == before
        assert writes == [True, False]
    finally:
        rig.close()


@pytest.mark.parametrize("mode", ["sphere", "extruded_spectrum"])
def test_3d_fullscreen_return_hop_preserves_ordinary_display_geometry(qt_app, quiet_ticks, mode):
    """D1 -> fullscreen D0 -> D1 -> collapse keeps both displays' ordinary records."""
    from copy import deepcopy
    from core.expanded_visualizer_takeover import Phase
    from core.settings.layout_slots import save_layout_slot
    from core.settings.visualizer_mode_registry import get_visualizer_layout_profile
    from rendering.custom_layout_contract import (
        CustomLayoutEntry, NormalizedRect, get_screen_signature, load_custom_layout_map,
        set_screen_layout_entry, write_custom_layout_map,
    )
    from rendering.quick.custom_layout_hydration import resolve_committed_visualizer_rect, resolve_visualizer_custom_entry

    rig = _Rig(qt_app, QRect(1280, 60, 900, 580), mode=mode)
    try:
        assert rig.publish(2.0)
        d0, d1 = rig.units
        _arrow_move_and_save(rig, "right")
        assert rig.publish()
        ordinary = rig.owner.place.ordinary_presentation
        rect = ordinary.outer_rect
        extent = ordinary.viewport_extent
        widgets = rig.settings.get_widgets_map()
        custom = load_custom_layout_map(widgets)
        profile = get_visualizer_layout_profile(mode)
        for unit, box, world in ((d0, NormalizedRect(.12, .18, .28, .25), (317., 193.)),
                                 (d1, NormalizedRect(rect[0] / 900, rect[1] / 580,
                                                     rect[2] / 900, rect[3] / 580), extent)):
            set_screen_layout_entry(custom, get_screen_signature(unit.runtime.window.bound_screen),
                                    "spotify_visualizer", CustomLayoutEntry(
                                        "spotify_visualizer", profile, box,
                                        {"viewport_extent": list(world)}, "uniform"))
        write_custom_layout_map(widgets, custom)
        widgets = save_layout_slot(widgets, "1")
        assert widgets is not None
        rig.settings.set_widgets_map(widgets)
        entries = [resolve_visualizer_custom_entry(widgets, unit.runtime.window.bound_screen, mode)
                   for unit in (d0, d1)]
        assert all(entry is not None and entry.geometry_variant == profile for entry in entries)
        assert entries[0].size_payload["viewport_extent"] != entries[1].size_payload["viewport_extent"]
        resolved = [resolve_committed_visualizer_rect(entry, unit.runtime.window.bound_screen.geometry().size()).getRect()
                    for entry, unit in zip(entries, (d0, d1))]
        assert resolved[0] != resolved[1]
        assert resolved[1] == tuple(round(value) for value in rect)
        before_settings = deepcopy(rig.settings.get_widgets_map())
        before_identity = rig.identity()
        params = rig.owner.controller.presentation_state
        orbit_keys = (f"_{mode}_turn", f"_{mode}_tilt")
        for key, value in zip(orbit_keys, (0.37, 0.21)):
            setattr(params, key, value)
        orbit = tuple(getattr(params, key) for key in orbit_keys)
        coordinator = _coordinator(rig, [], [])

        def finish(expected):
            for _ in range(600):
                rig.publish()
                if coordinator.phase is expected:
                    return
            pytest.fail(f"takeover did not settle: {coordinator.phase}")

        assert coordinator.glyph_pressed(d1, True)
        finish(Phase.EXPANDED)
        for source, target in ((d1, d0), (d0, d1)):
            assert coordinator.expand_on_display(source, target)
            finish(Phase.EXPANDED)
            assert rig.current["unit"] is target
            assert rig.owner.place.ordinary_presentation.outer_rect == rect
            assert rig.owner.place.ordinary_presentation.viewport_extent == extent
            assert rig.settings.get_widgets_map()["custom_layout"] == before_settings["custom_layout"]
        assert coordinator.glyph_pressed(d1, False)
        finish(Phase.ORDINARY)
        assert rig.current["unit"] is d1
        assert d1.runtime.scene_controller.visualizer_surface.item.presentation.outer_rect == rect
        assert rig.owner.place.ordinary_presentation.viewport_extent == extent
        assert rig.settings.get_widgets_map() == before_settings | {"spotify_visualizer": {
            **before_settings["spotify_visualizer"], "expanded_display_requested": False}}
        assert tuple(getattr(params, key) for key in orbit_keys) == orbit
        assert rig.identity() == before_identity and not rig.reloads
    finally:
        rig.close()
