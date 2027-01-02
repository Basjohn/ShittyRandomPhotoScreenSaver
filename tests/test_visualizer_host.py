"""The Visualizer's owner holds a host, not a display (code audit A4).

``VisualizerHost`` is all the owner and its binding may ask of the place the Visualizer is shown in. The display's
runtime is one such place; here two places that are no displays carry the real owner from its beginning through its
frames and a move to its end. Who owns what and in which order: ``Docs/Audits/Code_Audit_Python_2026-12-24.md``.
"""
from __future__ import annotations

import ast
import gc
import inspect
import weakref
from pathlib import Path
from types import SimpleNamespace

import pytest
from PySide6.QtCore import QPointF, QRectF

from tests._display_manager_doubles import visualizer_host_double
from widgets.spotify_visualizer.visualizer_host import VisualizerHost

ROOT = Path(__file__).resolve().parents[1]
NAMES = {name for name in vars(VisualizerHost) if not name.startswith("_")}


# ---------------------------------------------------------------- the interface and who keeps to it

def test_the_displays_runtime_is_a_host():
    """A QObject cannot inherit a ``Protocol``, so nothing else would say that the two have grown apart."""
    from rendering.quick.runtime import QuickDisplayRuntime

    def shape(member):
        return [(p.name, p.kind, p.default is p.empty) for p in inspect.signature(member).parameters.values()]

    for name in sorted(NAMES):
        asked, given = (inspect.getattr_static(cls, name, None) for cls in (VisualizerHost, QuickDisplayRuntime))
        assert type(given) is type(asked), f"{name}: the display's runtime has {given!r}"
        if not isinstance(asked, property):
            assert shape(given) == shape(asked), name


#: Who asks a host for something, and what each calls one. The admission's ``runtime`` is a display's, with all it has;
#: the hosts it reaches are the owner's.
_HOLDS_A_HOST = {"_host", "host", "ordinary_host", "target_host", "previous", "prewarm_host", "capture_host", "runtime"}
_ASK_A_HOST = {
    "widgets/spotify_visualizer/quick_display_visualizer_owner.py": _HOLDS_A_HOST,
    "widgets/spotify_visualizer/visualizer_full_display.py": _HOLDS_A_HOST,
    "widgets/spotify_visualizer/visualizer_host_binding.py": _HOLDS_A_HOST,
    "widgets/spotify_visualizer/visualizer_place.py": _HOLDS_A_HOST,
    "widgets/spotify_visualizer/visualizer_mode_change.py": _HOLDS_A_HOST,
    "engine/visualizer_admission.py": {"host", "ordinary_host"},
}


def _asked_of_a_host(source: str, hosts: set[str]) -> set[str]:
    asked = set()
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Attribute):
            holder, name = node.value, node.attr
        elif (isinstance(node, ast.Call) and getattr(node.func, "id", "") in ("getattr", "hasattr")
                and isinstance(node.args[1], ast.Constant)):
            holder, name = node.args[0], node.args[1].value
        else:
            continue
        if getattr(holder, "id", getattr(holder, "attr", None)) in hosts:
            asked.add(name)
    return asked


def test_a_host_is_asked_for_the_interface_and_nothing_else():
    """And the interface holds nothing that nobody asks for."""
    sources = {name: (ROOT / name).read_text(encoding="utf-8") for name in _ASK_A_HOST}
    asked = {name: _asked_of_a_host(source, _ASK_A_HOST[name]) for name, source in sources.items()}
    assert {name: names - NAMES for name, names in asked.items()} == dict.fromkeys(asked, set())
    assert all(asked.values()), asked
    assert NAMES - set().union(*asked.values()) == set()
    owner, full_display, binding, place, change, _admission = sources.values()
    for source in (owner, full_display, binding, place, change):
        for inside in ("scene_controller", "display_identity"):
            assert inside not in source, f"{inside} is the display's own"


# ---------------------------------------------------------------- the real owner in two places that are no displays

class _Places:
    """The real owner (an in-process replay engine, a test clock) in the first of two places, which write down in one
    list what they are asked."""

    def __init__(self, **target_answers) -> None:
        from tests.test_qtquick_custom_layout_owner import _LiveCommitEngine, _configure_visualizer
        from tests.test_visualizer_display_move_retarget import SHADOW
        from widgets.spotify_visualizer.quick_display_visualizer_owner import QuickDisplayVisualizerOwner

        self.calls: list[tuple[str, str]] = []
        self.shown: dict[str, object] = {}
        self.clock = [0.0]
        self.first = self._place("first", screen_index=0, capture_visualizer_history=lambda: True)
        self.second = self._place("second", **{
            "screen_index": 1, "begin_visualizer_prewarm": lambda _identity, _record: True,
            "visualizer_prewarm_prepared": lambda _identity: self.count("second", "feed_visualizer_prewarm") >= 3,
            **target_answers})
        owner = self.owner = QuickDisplayVisualizerOwner(
            self.first, initial_mode="spectrum", bar_count=24, engine_factory=lambda _count: _LiveCommitEngine(),
            card_shadow_kwargs=SHADOW, transition_clock=lambda: self.clock[0])
        _configure_visualizer(owner, playing=True)
        owner.place.set_authored_outer_origin(100.0, 100.0)
        owner.bind(engine_generation=3, activation_id=5)
        owner.place.apply_presentation(owner.place.resolve_ordinary_presentation())
        owner.start(interval_s=10.0)
        state = owner.controller.logical_tick_state
        state._mode_teardown_block_until_ready = False
        state._mode_transition_ready = True
        state._waiting_for_fresh_engine_frame = False
        state._display_bars_source_generation = 3
        state._display_bars_source_activation = 5

    def _place(self, name: str, **answers):
        def show(record) -> None:
            place.visualizer_item.presentation = self.shown[name] = record

        place = visualizer_host_double(**{
            "apply_visualizer_presentation": show,
            "bind_visualizer_render_source":
                lambda controller, **identity: controller.begin_render_activation(**identity),
            **answers})
        for member, value in list(vars(place).items()):
            if callable(value):
                setattr(place, member, self._written_down(name, member, value))
        return place

    def _written_down(self, name, member, answer):
        def asked(*args, **kwargs):
            self.calls.append((name, member))
            return answer(*args, **kwargs)
        return asked

    def count(self, *call: str) -> int:
        return self.calls.count(call)

    def publish(self, seconds: float = 1.0 / 60.0) -> None:
        from widgets.spotify_visualizer import tick_pipeline

        self.clock[0] += seconds
        assert tick_pipeline.logical_tick(self.owner.controller.logical_tick_state) is not None
        assert self.owner.sync_present()

    def publish_until_moved(self) -> None:
        for _ in range(600):
            self.publish()
            if not self.owner.full_display.display_move_active and not self.owner.full_display.fading:
                return
        raise AssertionError("the move never completed")


@pytest.fixture
def places(qt_app, monkeypatch):
    from widgets.spotify_visualizer import tick_pipeline

    monkeypatch.setattr(tick_pipeline, "consume_engine_bars", lambda _owner, _now: (True, True))
    monkeypatch.setattr(tick_pipeline, "record_tick_perf", lambda _owner, _now: None)
    built = []

    def build(**target_answers) -> _Places:
        built.append(_Places(**target_answers))
        return built[-1]

    yield build
    for rig in built:
        rig.owner.retire()


def _in_order(calls, *expected) -> None:
    """``expected`` happened in this order (each one's first time after the one before)."""
    at = -1
    for call in expected:
        assert call in calls[at + 1:], f"{call} did not follow in {calls}"
        at = calls.index(call, at + 1)


def test_the_owner_begins_moves_and_ends_in_places_that_are_no_displays(places):
    rig = places()
    owner, calls = rig.owner, rig.calls
    _in_order(calls, ("first", "bind_visualizer_render_source"), ("first", "bind_visualizer_view"),
              ("first", "resolve_visualizer_framed_view"), ("first", "apply_visualizer_presentation"))
    del calls[:]
    rig.publish(2.0)                                          # past the first fade: fully shown
    _in_order(calls, ("first", "apply_visualizer_presentation"), ("first", "request_visualizer_present"))
    assert rig.shown["first"].scene_fade == 1.0
    identity, controller, engine = owner.render_identity, owner.controller, owner.controller.engine
    assert not [call for call in calls if call[0] == "second"]

    del calls[:]
    landed = []
    assert owner.full_display.move_display(rig.second, end_expanded=False, hop=lambda: owner.set_host(rig.second),
                                           on_complete=landed.append)
    rig.publish_until_moved()
    assert landed == [True] and owner.host is rig.second is owner.place.ordinary_host
    assert (owner.render_identity, owner.controller, owner.controller.engine) == (identity, controller, engine)
    assert rig.shown["second"].scene_fade == 1.0
    _in_order(calls, ("second", "begin_visualizer_prewarm"), ("second", "feed_visualizer_prewarm"),
              ("second", "visualizer_prewarm_prepared"), ("first", "capture_visualizer_history"),
              ("first", "visualizer_history_captured"), ("first", "release_visualizer_view"),
              ("second", "bind_visualizer_view"), ("second", "apply_visualizer_presentation"),
              ("second", "request_visualizer_present"))
    left = calls.index(("first", "release_visualizer_view"))
    assert not [call for call in calls[left + 1:] if call[0] == "first"]          # the place left behind is left alone
    assert not rig.count("second", "end_visualizer_prewarm")                      # what it prepared is drawn, not ended

    del calls[:]
    assert owner.retire() and owner.host is None
    _in_order(calls, ("second", "clear_visualizer_input"), ("second", "release_visualizer_view"))
    assert {place for place, _member in calls} == {"second"}


def test_a_move_whose_target_has_gone_brings_the_view_back(places):
    """The hop refuses and the target cannot even end what it prepared: the view returns where it was."""
    def gone() -> None:
        raise RuntimeError("a retiring display")

    rig = places(end_visualizer_prewarm=gone)
    rig.publish(2.0)
    landed = []
    assert rig.owner.full_display.move_display(rig.second, end_expanded=False, hop=lambda: False, on_complete=landed.append)
    rig.publish_until_moved()
    assert landed == [False] and rig.owner.host is rig.first
    assert rig.count("second", "end_visualizer_prewarm") == 1
    assert rig.shown["first"].scene_fade == 1.0 and "second" not in rig.shown
    assert not rig.count("first", "release_visualizer_view")


def test_a_target_that_cannot_prepare_is_moved_to_all_the_same(places):
    """Its error neither reaches who pointed at the arrow nor leaves a move that never ends."""
    def cannot(*_args) -> None:
        raise RuntimeError("nothing to prepare on")

    rig = places(begin_visualizer_prewarm=cannot)
    rig.publish(2.0)
    full, landed = rig.owner.full_display, []
    assert not full.prepare_display(rig.second) and full.prepared_display is None
    assert full.move_display(rig.second, end_expanded=False, hop=lambda: rig.owner.set_host(rig.second),
                             on_complete=landed.append)
    rig.publish_until_moved()
    assert landed == [True] and rig.owner.host is rig.second and rig.shown["second"].scene_fade == 1.0
    assert not rig.count("second", "feed_visualizer_prewarm")


def _begin(rig, landed=None, *, end_expanded=False) -> bool:
    return rig.owner.full_display.move_display(
        rig.second, end_expanded=end_expanded, hop=lambda owner=weakref.ref(rig.owner): owner().set_host(rig.second),
        on_complete=None if landed is None else landed.append)


@pytest.mark.parametrize("cut", ["retired", "sent elsewhere"])
def test_a_move_that_is_cut_short_leaves_nothing_prepared(places, cut):
    rig = places(visualizer_prewarm_prepared=lambda _identity: False)
    rig.publish(2.0)
    landed = []
    assert _begin(rig, landed)
    rig.publish()
    assert rig.count("second", "begin_visualizer_prewarm") == 1 and not rig.count("second", "end_visualizer_prewarm")
    if cut == "retired":
        rig.owner.retire()
    else:
        rig.owner.full_display.set_expanded_display(True, animate=True)
        assert not rig.owner.full_display.display_move_active
        rig.publish(2.0)
        assert rig.owner.full_display.drawn and rig.owner.host is rig.first
    assert rig.count("second", "end_visualizer_prewarm") == 1 and not landed


def test_a_move_waits_a_while_for_its_target_and_no_longer(places):
    rig = places(visualizer_prewarm_prepared=lambda _identity: False)
    rig.publish(2.0)
    landed = []
    assert _begin(rig, landed)
    rig.publish(1.0)
    assert rig.shown["first"].scene_fade == 1.0 and not rig.count("first", "capture_visualizer_history")
    rig.publish_until_moved()
    assert landed == [True] and rig.owner.host is rig.second


def test_a_move_cut_short_while_the_visualizer_wakes_tells_its_asker(places, monkeypatch):
    rig = places()
    rig.publish(2.0)
    waits, landed = [], []

    def when_awake(do, *, given_up=None, who=""):
        waits.append((who, do, given_up))
        return True
    monkeypatch.setattr(rig.owner, "when_awake", when_awake)
    assert _begin(rig, landed) and not rig.owner.full_display.display_move_active
    ((who, _do, given_up),) = waits
    given_up()
    assert who == "move" and landed == [False] and not rig.count("second", "begin_visualizer_prewarm")


@pytest.mark.parametrize("when", ["still", "mid move", "after a move", "display-wide"])
def test_a_retired_owner_is_freed_by_its_references_alone(places, when):
    """R-178: the parts that hold the full display with its moves, and the place, hold their owner weakly, or the saver
    ends late."""
    rig = places()
    rig.publish(2.0)
    full, place = rig.owner.full_display, rig.owner.place
    if when == "display-wide":
        full.set_expanded_display(True, animate=True)
        rig.publish(0.1)
    elif when != "still":
        assert _begin(rig, end_expanded=True)
        rig.publish() if when == "mid move" else rig.publish_until_moved()
    gc.collect()
    gc.disable()
    try:
        assert rig.owner.retire()
        kept, rig.owner = weakref.ref(rig.owner), SimpleNamespace(retire=lambda: None)
        assert full.prepared_display is None and not full.fading
        assert kept() is None and place._owner_ref() is None
    finally:
        gc.enable()


def test_a_place_that_refuses_the_view_leaves_it_where_it_was(places):
    def refused(*_args, **_kwargs) -> None:
        raise RuntimeError("no view here")

    rig = places(bind_visualizer_view=refused)
    del rig.calls[:]
    with pytest.raises(RuntimeError, match="no view here"):
        rig.owner.set_host(rig.second)
    assert rig.owner.host is rig.first
    _in_order(rig.calls, ("first", "release_visualizer_view"), ("second", "bind_visualizer_view"),
              ("second", "release_visualizer_view"), ("first", "bind_visualizer_view"))


# ---------------------------------------------------------------- a display as a host

@pytest.fixture
def display(qt_app):
    from rendering.quick.runtime import QuickDisplayRuntime
    from rendering.quick.scene_controller import QuickSceneFactory
    from rendering.quick.state import QuickWindowPolicy

    factory = QuickSceneFactory()
    runtime = QuickDisplayRuntime(
        screen_index=0, runtime_generation=1310, screen=qt_app.primaryScreen(), scene_factory=factory,
        window_policy=QuickWindowPolicy(always_on_top=False, blank_cursor=False))
    yield runtime
    runtime.close_runtime()
    factory.deleteLater()
    qt_app.processEvents()


def test_a_displays_exact_area_is_its_whole_one_until_the_window_says_it(display, monkeypatch):
    """The scene is laid out on the monitor to the device pixel (2560 px at 150 %: 1706.67), which Qt's screen size
    rounds; before the window has published that rectangle the whole one stands in."""
    assert display.visualizer_area == tuple(float(v) for v in display.display_identity.geometry[2:])
    assert display.visualizer_exact_area == display.visualizer_area
    monkeypatch.setattr(display.scene_controller, "_published_scene_rect", lambda: QRectF(0, 0, 2560 / 1.5, 960.0))
    assert display.visualizer_exact_area == (2560 / 1.5, 960.0)
    assert display.visualizer_area == tuple(float(v) for v in display.display_identity.geometry[2:])


@pytest.mark.parametrize("retired", [False, True], ids=["retiring", "retired"])
def test_a_display_that_has_gone_begins_nothing_answers_no_and_lets_every_end_pass(display, monkeypatch, retired):
    display.close_runtime()
    if retired:                                               # the window's destruction took the scene
        monkeypatch.setattr(display, "_scene", None)
    sinks = dict.fromkeys(("framed_view_sink", "motion_span_sink"), lambda _value: None)
    with pytest.raises(RuntimeError):
        display.bind_visualizer_view(lambda _extent, _turn: None, environment_listener=lambda: None,
                                     place_listener=lambda: None, **sinks)
    with pytest.raises(RuntimeError):
        display.bind_visualizer_render_source(SimpleNamespace(), engine_generation=1, activation_id=1)

    identity = SimpleNamespace(mode_id="spectrum", activation_id=1)
    assert display.begin_visualizer_prewarm(identity, None) is False
    assert display.visualizer_prewarm_prepared(identity) is False
    assert display.capture_visualizer_history() is False
    assert display.visualizer_history_captured() is True       # nothing is waited for
    assert display.visualizer_contains_scene_position(None) is False

    display.feed_visualizer_prewarm(None)
    display.end_visualizer_prewarm()
    display.release_visualizer_view()
    display.clear_visualizer_input()
    display.set_visualizer_expanded_overlays_drawn(False)
    display.discard_unowned_visualizer_admission()


@pytest.mark.parametrize("gone_by", ["dropped", "moved"])
def test_edit_lends_no_size_by_the_record_of_a_visualizer_that_went(display, qt_app, gone_by):
    """In Edit the display keeps the last record of its Visualizer, to lend the card another size by it. It goes with
    the Visualizer, whoever takes it: a card of the next one is not laid out by the last one's record."""
    from rendering.custom_layout_session import CustomLayoutSession
    from tests._visualizer_presentation import resolve_presentation
    from tests._visualizer_surface_doubles import RecordingShell, surface_over
    from core.settings.visualizer_mode_registry import get_visualizer_presentation_policy
    from rendering.quick.visualizer.item import VisualizerRenderItem
    from widgets.spotify_visualizer.render_bridge import VisualizerSnapshotBridge

    scene, surface = display.scene_controller, display.scene_controller.visualizer_surface
    bridge = VisualizerSnapshotBridge()
    identity = bridge.begin_activation(runtime_generation=1310, engine_generation=0, activation_id=0,
                                       mode_id="spectrum")
    surface.bind_source(bridge, identity)
    surface.apply_presentation(resolve_presentation(
        policy=get_visualizer_presentation_policy("spectrum"), display_size=(1280.0, 720.0),
        outer_origin=(40.0, 40.0), viewport_extent=(420.0, 280.0)))
    heard: list[object] = []
    display.bind_visualizer_view(lambda extent, _turn: heard.append(extent), framed_view_sink=heard.append,
                                 motion_span_sink=heard.append, environment_listener=lambda: heard.append("picture"),
                                 place_listener=lambda: heard.append("place"))
    scene.bind_custom_layout_session(CustomLayoutSession(), display_identity="here")
    assert scene._custom_layout_visualizer_baseline is not None
    heard.clear()
    if gone_by == "dropped":
        assert display.discard_unowned_visualizer_admission() == identity
        assert display.discard_unowned_visualizer_admission() is None
        # Nobody owned it, so nobody is told of this display any more.
        assert (scene._visualizer_viewport_config_sink, scene._presentation_image_listener,
                display._visualizer_place_listener) == (None, None, None)
    else:
        other = surface_over(RecordingShell(), VisualizerRenderItem())
        surface.hand_to(other)
        assert other.render_identity == identity
        # Its owner lives and says itself when it is done here (``set_host``): a refused move finds its view bound.
        assert scene._visualizer_viewport_config_sink is not None
    assert scene._custom_layout_visualizer_baseline is None
    assert surface.render_identity is None and heard == []
    scene.clear_custom_layout_session()


@pytest.mark.parametrize("missing", ["override_sink", "framed_view_sink", "motion_span_sink", "environment_listener",
                                     "place_listener"])
def test_a_view_begins_with_everybody_who_listens(display, missing):
    sinks = dict.fromkeys(("override_sink", "framed_view_sink", "motion_span_sink", "environment_listener", "place_listener"),
                          lambda *_values: None)
    display.bind_visualizer_view(**sinks)
    with pytest.raises(TypeError):
        display.bind_visualizer_view(**{**sinks, missing: None})


def test_a_beginning_that_fails_half_way_leaves_nobody_listening(display, monkeypatch):
    """Spectrum's first record is resolved after the view has begun. When that fails, the caller retires the owner and
    clears the display as ``VisualizerHostBinding`` does; a listener left there would keep the owner."""
    from tests.test_qtquick_custom_layout_owner import _LiveCommitEngine, _configure_visualizer
    from tests.test_visualizer_display_move_retarget import SHADOW
    from widgets.spotify_visualizer.quick_display_visualizer_owner import QuickDisplayVisualizerOwner

    scene = display.scene_controller
    listening = []

    def refused(_record) -> None:
        listening.append(scene._presentation_image_listener is not None)
        raise RuntimeError("no framed view")

    monkeypatch.setattr(display, "resolve_visualizer_framed_view", refused)
    owner = QuickDisplayVisualizerOwner(display, initial_mode="spectrum", bar_count=24,
                                        engine_factory=lambda _count: _LiveCommitEngine(), card_shadow_kwargs=SHADOW)
    _configure_visualizer(owner, playing=True)
    owner.place.set_authored_outer_origin(100.0, 100.0)
    with pytest.raises(RuntimeError, match="no framed view"):
        owner.bind(engine_generation=3, activation_id=5)
    assert listening == [True]                                # it had begun
    assert owner.retire()
    display.discard_unowned_visualizer_admission()

    kept = weakref.ref(owner)
    del owner
    gc.collect()
    assert (scene._presentation_image_listener, scene._visualizer_viewport_config_sink) == (None, None)
    assert kept() is None


def test_a_displays_three_gestures_reach_what_was_admitted_and_nobody_after(display):
    reached = []

    def heard(gesture: str):
        return lambda what: reached.append((gesture, what)) or True

    display.admit_visualizer_input(
        double_click=SimpleNamespace(handles_semantic_double_click_at=heard("double click")),
        middle_click=SimpleNamespace(handles_semantic_middle_click_at=heard("middle click")),
        volume_wheel=heard("wheel"))
    scene, at = display.scene_controller, QPointF(40.0, 30.0)

    def gestures() -> list[bool]:
        return [scene._semantic_double_click_hit_test(at), scene._semantic_middle_click_hit_test(at),
                scene.visualizer_surface._on_volume_step(-1)]

    assert gestures() == [True, True, True]
    assert reached == [("double click", at), ("middle click", at), ("wheel", -1)]
    display.clear_visualizer_input()
    assert gestures() == [False, False, False] and len(reached) == 3


def test_a_display_stands_on_its_windows_screen(display):
    assert display.visualizer_screen is display.window.bound_screen is not None
