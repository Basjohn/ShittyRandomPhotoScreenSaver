"""One Visualizer surface, any host (``Docs/Future_Work/ShittyMusicPlayer/Hosts.md``, 8.5): a bare item in a bare window
carries the same surface a display does, and it knows nothing of a display."""
from __future__ import annotations

import ast
import gc
import time
import weakref
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace

import numpy
import pytest

ROOT = Path(__file__).resolve().parents[1]
SIZE = (420, 300)


def test_the_surface_asks_for_nothing_of_a_display():
    tree = ast.parse((ROOT / "rendering/quick/visualizer/surface.py").read_text(encoding="utf-8"))
    asked = {node.module or "" for node in ast.walk(tree) if isinstance(node, ast.ImportFrom)}
    asked |= {alias.name for node in ast.walk(tree) if isinstance(node, ast.Import) for alias in node.names}
    of_a_display = [name for name in asked if name.startswith(("engine", "ui", "rendering.quick.", "widgets."))
                    and not name.startswith(("rendering.quick.visualizer.", "widgets.spotify_visualizer.render_",
                                             "widgets.spotify_visualizer.presentation_geometry"))
                    and name not in ("rendering.quick.bootstrap", "rendering.quick.widgets.surface_material")]
    assert of_a_display == []


class _BareHost:
    """A plain item in the core's hidden window, a QML engine and five listeners: all that a second host has."""

    def __init__(self) -> None:
        from PySide6.QtQml import QQmlEngine
        from PySide6.QtQuick import QQuickItem

        from rendering.quick.visualizer import native_capture
        from rendering.quick.visualizer.surface import VisualizerSurface
        from tools.tool_backend import start_tool_backend

        start_tool_backend()
        self.native = native_capture.claim_hidden_host(self, *SIZE)
        self.window = native_capture.hidden_window(self.native)
        self.window.setColor("black")
        self.engine = QQmlEngine()
        self.engine.addImportPath(str(ROOT / "rendering/quick/qml"))
        self.place = QQuickItem(self.window.contentItem())
        self.place.setSize(self.window.size().toSizeF())
        self.told: list[str] = []
        self.surface = VisualizerSurface(
            window=self.window, parent_item=self.place, engine=self.engine,
            shell_changed=self.shell_changed, placed=self.placed, presented=self.presented,
            material_wanted=self.material_wanted, left=self.left)

    def shell_changed(self, shell) -> None:
        self.told.append("gone" if shell is None else "made")

    def placed(self, _record) -> None:
        self.told.append("placed")

    def presented(self) -> None:
        self.told.append("presented")

    def material_wanted(self) -> None:
        self.told.append("material")

    def left(self) -> None:
        self.told.append("left")

    def frames(self, count: int = 1) -> None:
        from PySide6.QtWidgets import QApplication

        for _ in range(count):
            QApplication.processEvents()
            self.native.frames(1)

    def drawn(self) -> None:
        """Frames until the core has made the mode's pipelines and drawn it once."""
        deadline = time.perf_counter() + 30.0
        while True:
            status = self.surface.native_route.trace_composite.content_status()
            if status.draws > 0 and status.warm_pending == 0:
                return
            assert time.perf_counter() < deadline, status
            self.frames()

    def picture(self):
        frame = self.native.read()
        return numpy.frombuffer(frame.rgba, dtype=numpy.uint8).reshape(frame.height, frame.width, 4)[..., :3].copy()

    def close(self) -> None:
        from PySide6.QtCore import QCoreApplication, QEvent
        from PySide6.QtGui import QColor

        from rendering.quick.visualizer import native_capture

        try:
            self.surface.detach()
            self.place.setParentItem(None)
            self.place.deleteLater()
            self.engine.deleteLater()
            QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
            self.native.frames(1)
            self.window.setColor(QColor(0, 0, 0, 0))
        finally:
            native_capture.release_hidden_host(self)


@pytest.fixture
def bare(qt_app):
    if qt_app.platformName().lower() != "windows":
        pytest.skip("the core's hidden host needs the Windows QPA")
    host = _BareHost()
    yield host
    host.close()


def _record(width: float, height: float, **more):
    from core.settings.visualizer_mode_registry import get_visualizer_presentation_policy
    from tests._visualizer_presentation import resolve_presentation

    return resolve_presentation(policy=get_visualizer_presentation_policy("spectrum"), display_size=SIZE,
                                outer_origin=(10.0, 10.0), viewport_extent=(width, height), **more)


def _playing(host, record: list):
    """A song for Spectrum, as a display's owner gives it: the source bound, and a step that publishes one frame."""
    from rendering.quick.visualizer.framed_view import resolve_spectrum_motion_span_px
    from tests._visualizer_frozen_settings import frozen_visualizer_settings
    from tools.expanded_visualizer_evidence import shipped_clip
    from tools.visualizer_replay.engine import ReplayBeatEngine
    from widgets.spotify_visualizer.feature_replay import configure_offline_controller
    from widgets.spotify_visualizer.quick_presentation_sync import QuickVisualizerPresentationSync
    from widgets.spotify_visualizer.runtime_controller import VisualizerRuntimeController
    from widgets.spotify_visualizer.tick_pipeline import logical_tick

    engine = ReplayBeatEngine(32)
    controller = VisualizerRuntimeController(runtime_generation=1, initial_mode="spectrum",
                                             engine_factory=lambda _count: engine)
    controller.engine = engine
    configure_offline_controller(controller, "spectrum", settings=frozen_visualizer_settings("spectrum"))
    controller.set_display_motion_span_px(resolve_spectrum_motion_span_px(record[0]))
    host.surface.bind_source(controller.render_bridge, controller.begin_render_activation(
        engine_generation=engine.get_generation_id(), activation_id=engine.get_activation_id()))
    sync = QuickVisualizerPresentationSync(
        controller, resolve_presentation=lambda: record[0], request_present=lambda: host.surface.request_present(),
        commit_presentation=lambda shown: host.surface.apply_presentation(shown, active=True))
    frames = iter(shipped_clip(4.0).frames)

    def play(clock, count: int) -> None:
        for _ in range(count):
            feature = next(frames)
            clock[0] = feature.timestamp_us / 1_000_000.0
            controller.playing = feature.playing
            engine.set_playback_state(feature.playing)
            engine.accept_feature_frame(feature)
            assert logical_tick(controller.logical_tick_state) is not None
            sync.sync_latest()
            host.frames()

    return controller, play


@pytest.mark.qt
def test_a_bare_item_in_a_bare_window_carries_it_is_sized_rests_and_ends(bare):
    from shiboken6 import isValid

    from widgets.spotify_visualizer.feature_replay import deterministic_clock

    surface, heard = bare.surface, []
    assert surface.shell is None and bare.told == []                     # nobody pays before there is a Visualizer
    record = [_record(300.0, 200.0)]
    surface.bind_view(framed_view_sink=heard.append, motion_span_sink=lambda _span: None)
    with deterministic_clock() as clock:
        controller, play = _playing(bare, record)
        shell, item = surface.shell, surface.item
        assert bare.told[0] == "made" and "placed" not in bare.told      # the host dresses it before it stands
        play(clock, 100)
        bare.drawn()
        assert "placed" in bare.told and "presented" in bare.told and len(heard) == 1

        card = bare.picture()
        inside, outside = card[20:200, 20:300], card[230:, :]
        assert inside.any() and not outside.any()      # this card has no fill and no frame: it draws, and only there

        # A host's own size is a record: the card and what it draws in follow in the same call.
        record[0] = _record(390.0, 270.0)
        play(clock, 5)
        assert (shell.width(), shell.height()) == (item.width(), item.height())
        assert shell.width() > 380.0 and len(heard) == 2
        assert bare.picture()[230:280, 20:380].any()

        # Rest: it dims, and what it drew stays; then it is not shown at all, and comes back as it was.
        lit = bare.picture().sum()
        surface.set_quiet(True, 0.0)
        bare.frames(4)
        assert 0 < bare.picture().sum() < lit
        surface.set_quiet(False, 0.0)
        surface.apply_presentation(record[0], active=False)
        bare.frames(4)
        assert not bare.picture().any()
        surface.apply_presentation(record[0], active=True)
        bare.frames(4)
        assert bare.picture().any()

        # The end: nothing begins, every question has an answer, the window is empty and nobody is held.
        surface.quiesce()
        with pytest.raises(RuntimeError):
            surface.apply_presentation(record[0])
        assert surface.begin_prewarm(SimpleNamespace(), record[0]) is False
        assert surface.takes_double_click_at(None) is False and surface.show_preparation("", 0.0) is None
        surface.detach()
        assert bare.told[-1] == "gone" and surface.shell is None and surface.native_route is None
        bare.frames(2)
        assert not isValid(shell) and bare.place.childItems() == [] and not bare.picture().any()
        controller.close_render_admission()


@pytest.mark.qt
def test_a_visualizer_that_went_and_came_back_is_seen_again(bare):
    """Docked, popped out, docked again: three moves between two bare hosts, and after each it is where it should be and
    nowhere else. A host's own switch that the giving surface turned off would stay off here (audit, 2 January)."""
    from PySide6.QtQuick import QQuickItem

    from rendering.quick.visualizer.surface import VisualizerSurface
    from widgets.spotify_visualizer.feature_replay import deterministic_clock

    place = QQuickItem(bare.window.contentItem())
    place.setSize(bare.window.size().toSizeF())
    nobody = dict.fromkeys(("shell_changed", "placed", "presented", "material_wanted", "left"), lambda *_told: None)
    there = VisualizerSurface(window=bare.window, parent_item=place, engine=bare.engine, **nobody)
    here, record = bare.surface, [_record(300.0, 200.0)]
    try:
        with deterministic_clock() as clock:
            controller, play = _playing(bare, record)
            play(clock, 60)
            bare.drawn()
            for source, target in ((here, there), (there, here), (here, there)):
                source.hand_to(target)
                bare.surface = target                                    # where its owner goes on from now
                play(clock, 20)
                bare.drawn()
                assert target.shell.isVisible() and not source.shell.isVisible()
                assert target.contains_scene_position(_middle(target)) and not source.contains_scene_position(
                    _middle(target))
                assert bare.picture()[20:200, 20:300].any()
            controller.close_render_admission()
    finally:
        bare.surface = here
        there.detach()
        place.setParentItem(None)
        place.deleteLater()


def _middle(surface):
    from PySide6.QtCore import QPointF

    return surface.shell.mapToScene(QPointF(surface.shell.width() / 2, surface.shell.height() / 2))


@pytest.mark.qt
def test_a_surface_whose_place_ended_first_says_so(bare):
    """The host's item outlives the surface. A section that ends with the card still in it gets a plain refusal, not
    Qt's "already deleted" from somewhere inside, and its end still passes."""
    from PySide6.QtCore import QCoreApplication, QEvent, QPointF
    from PySide6.QtQuick import QQuickItem

    from rendering.quick.visualizer.surface import VisualizerSurface

    nobody = dict.fromkeys(("shell_changed", "placed", "presented", "material_wanted", "left"), lambda *_told: None)
    for card_was_made in (True, False):
        place = QQuickItem(bare.window.contentItem())
        surface = VisualizerSurface(window=bare.window, parent_item=place, engine=bare.engine, **nobody)
        if card_was_made:
            surface.apply_presentation(_record(300.0, 200.0))
            surface.native_route.close()
        place.setParentItem(None)
        place.deleteLater()
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        with pytest.raises(RuntimeError, match="host's item ended"):
            surface.apply_presentation(_record(300.0, 200.0))
        assert (surface.shell, surface.active, surface.request_present()) == (None, False, False)
        assert surface.contains_scene_position(QPointF(20.0, 20.0)) is False
        surface.detach()


def test_an_ended_surface_holds_none_of_its_host(qt_app):
    """A host's listeners are its own methods, and its window, its item and its engine hang together with it: one kept
    after the end would keep the whole host."""
    from tests._visualizer_surface_doubles import surface_over

    class Host:
        def hears(self, *_told) -> None:
            pass

    host = Host()
    surface = surface_over(shell_changed=host.hears, placed=host.hears, presented=host.hears,
                           material_wanted=host.hears, left=host.hears)
    surface.admit_input(double_click=host, middle_click=host, volume_wheel=host.hears)
    surface.bind_view(framed_view_sink=host.hears, motion_span_sink=host.hears)
    surface._window = surface._parent_item = surface._engine = host
    gone = weakref.ref(host)
    surface.detach()
    del host
    gc.collect()
    assert gone() is None


def test_what_one_surface_gives_another_shows_in_its_own_pixels(qt_app):
    """``give`` and ``take``: the running Visualizer changes its host, and only one of them has it."""
    from PySide6.QtCore import QObject

    from rendering.quick.visualizer.item import VisualizerRenderItem
    from tests._visualizer_surface_doubles import RecordingShell, surface_over
    from widgets.spotify_visualizer.render_bridge import VisualizerSnapshotBridge

    hears = QObject()
    one = surface_over(RecordingShell(), VisualizerRenderItem())
    other = surface_over(RecordingShell(), VisualizerRenderItem(),
                         window=SimpleNamespace(devicePixelRatio=lambda: 2.0))
    bridge = VisualizerSnapshotBridge()
    identity = bridge.begin_activation(runtime_generation=0, engine_generation=0, activation_id=0, mode_id="spectrum")
    record = _record(300.0, 200.0)
    one.bind_source(bridge, identity)
    one.apply_presentation(record)
    one.admit_input(double_click=hears, middle_click=None, volume_wheel=None)
    with pytest.raises(RuntimeError):
        other.give()                                                     # it has nothing

    given = one.give()
    assert one.render_identity is None and one.active is False and one._double_click is None
    other.take(given)
    assert other.render_identity == identity and other.active is True and other._double_click is hears
    assert other.presentation == replace(record, dpr=2.0)
    with pytest.raises(RuntimeError):
        other.take(given)                                                # it has one already


def _given_to(other, **listeners):
    """A surface with a running Visualizer, and that Visualizer's identity; ``other``: where a test moves it."""
    from rendering.quick.visualizer.item import VisualizerRenderItem
    from tests._visualizer_surface_doubles import RecordingShell, surface_over
    from widgets.spotify_visualizer.render_bridge import VisualizerSnapshotBridge

    one = surface_over(RecordingShell(), VisualizerRenderItem(), **listeners)
    bridge = VisualizerSnapshotBridge()
    identity = bridge.begin_activation(runtime_generation=0, engine_generation=0, activation_id=0, mode_id="spectrum")
    one.bind_source(bridge, identity)
    one.apply_presentation(_record(300.0, 200.0))
    one.admit_input(double_click=other, middle_click=None, volume_wheel=None)
    return one, identity


@pytest.mark.parametrize("refuses", [False, True], ids=["taken", "refused"])
def test_a_visualizer_that_is_refused_is_where_it_was(qt_app, refuses):
    """``hand_to``: it is never in both places and never in none."""
    from rendering.quick.visualizer.item import VisualizerRenderItem
    from tests._visualizer_surface_doubles import RecordingShell, surface_over

    other = surface_over(RecordingShell(), VisualizerRenderItem())
    told: list[str] = []
    one, identity = _given_to(other, left=lambda: told.append("left"), placed=lambda _record: told.append("placed"))
    record = one.presentation
    told.clear()
    if refuses:
        other.quiesce()                                                  # its window is closing
        with pytest.raises(RuntimeError, match="closed"):
            one.hand_to(other)
        assert (one.render_identity, one.presentation, one.active, one._double_click) == (identity, record, True, other)
        assert other.render_identity is None
        assert told == ["left", "placed"]                                # the host forgot its record, and has it again
    else:
        assert one.hand_to(other) == identity
        assert (one.render_identity, one.active, one._double_click) == (None, False, None)
        assert (other.render_identity, other.active, other._double_click) == (identity, True, other)
        assert told == ["left"]


def test_a_target_that_refuses_when_it_has_it_already_keeps_nothing_of_it(qt_app):
    from rendering.quick.visualizer.item import VisualizerRenderItem
    from tests._visualizer_surface_doubles import RecordingShell, surface_over

    def refuses(_record):
        raise RuntimeError("its host cannot place it")

    other = surface_over(RecordingShell(), VisualizerRenderItem(), placed=refuses)
    one, identity = _given_to(other)
    record = one.presentation
    with pytest.raises(RuntimeError, match="cannot place"):
        one.hand_to(other)
    assert (one.render_identity, one.presentation, one.active, one._double_click) == (identity, record, True, other)
    assert (other.render_identity, other.active, other._double_click) == (None, False, None)


def test_one_that_nobody_owns_goes_once_and_its_host_hears_of_it(qt_app):
    told: list[str] = []
    one, identity = _given_to(None, left=lambda: told.append("left"))
    heard: list[object] = []
    one.bind_view(framed_view_sink=heard.append, motion_span_sink=heard.append)
    heard.clear()
    assert one.discard() == identity and told == ["left"]
    assert one.discard() is None and told == ["left"]                    # there was nothing left
    one.place(_record(200.0, 100.0), active=False)
    assert heard == [] and one._double_click is None                     # and nobody is told of what stands here


def test_a_closed_surface_says_that_it_takes_no_material(qt_app):
    from tests._visualizer_surface_doubles import RecordingShell, surface_over

    surface = surface_over(RecordingShell())
    assert surface.set_material("glass") is True and surface.set_material("glass") is True
    surface.quiesce()
    assert surface.set_material("normal") is False and surface.materials == {"glass"}


def test_a_display_passes_nothing_on_to_its_surface():
    """Who wants something of the surface asks it. A method of the scene's controller that only hands a call on would be
    a second name for one thing, and only a display would have it."""
    tree = ast.parse((ROOT / "rendering/quick/scene_controller.py").read_text(encoding="utf-8"))
    controller = next(node for node in tree.body
                      if isinstance(node, ast.ClassDef) and node.name == "QuickSceneController")

    def passes_on(method: ast.FunctionDef) -> bool:
        body = [step for step in method.body
                if not (isinstance(step, ast.Expr) and isinstance(step.value, ast.Constant))]
        if len(body) != 1 or not isinstance(body[0], (ast.Expr, ast.Return)) or body[0].value is None:
            return False
        said = body[0].value
        target = said.func if isinstance(said, ast.Call) else said
        return isinstance(target, ast.Attribute) and ast.unparse(target.value) == "self._visualizer_surface"

    assert [node.name for node in controller.body if isinstance(node, ast.FunctionDef) and passes_on(node)] == []


def test_a_frame_that_a_record_takes_away_or_brings_back_is_asked_for_its_backdrop(qt_app):
    """A frame's material wants a backdrop only while there is a frame: each record may change it."""
    from rendering.quick.visualizer.item import VisualizerRenderItem
    from tests._visualizer_surface_doubles import RecordingShell, surface_over

    wanted: list[frozenset[str]] = []
    surface = surface_over(RecordingShell(), VisualizerRenderItem(),
                           material_wanted=lambda: wanted.append(surface.materials))
    surface.set_material("normal", border_mode="glass")
    for width, materials in ((4.0, {"glass"}), (0.0, set()), (2.0, {"glass"})):
        surface.apply_presentation(_record(300.0, 200.0, border_width=width))
        assert wanted[-1] == materials


def test_the_line_about_preparing_goes_with_the_visualizer(qt_app):
    from rendering.quick.visualizer.item import VisualizerRenderItem
    from tests._visualizer_surface_doubles import RecordingShell, surface_over

    one, _identity = _given_to(None)
    one.show_preparation("Spectrum", 0.5)
    one.hand_to(surface_over(RecordingShell(), VisualizerRenderItem()))
    assert one.shell.values["preparing"] is False
