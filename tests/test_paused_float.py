"""PAUSED Float (``Docs/Future_Work/Pause_Controls_and_Hidden_Work.md`` decision 15; ``Soak_Followups.md`` section 2):
an opt-in drift of PAUSED and its border from the centre to the screen's edges and back on both axes, with an optional
fading trail. Its one tick is a native ``FrameAnimation`` gated to whole device-pixel moves; Float off adds nothing."""
from __future__ import annotations

import json
import math
import re
from pathlib import Path

import pytest

from core.settings.default_contract import require_canonical_default
from rendering.quick.paused_look import resolve_paused_look
from tests.test_settings_live_edit_l2c import real_rig  # noqa: F401  (fixture)
from tests.test_settings_live_family_presence_l3a import frig, two_displays  # noqa: F401  (fixtures)
from tests.test_settings_live_pixels_l2 import composed_scene  # noqa: F401  (fixture)
from tests.test_settings_session_l2_journal import rig  # noqa: F401  (fixture)

ROOT = Path(__file__).resolve().parents[1]
QML = ROOT / "rendering" / "quick" / "qml" / "DisplayScene.qml"
HEIGHT = 2160.0                           # a 4K display's device height
ROOM = (2940.0, 1860.0)                   # free room for PAUSED on it, device pixels
_ENGINE: list = []
_RUN = """
function runFloat(state, n, dt, speed, rx, ry, h, cap) {
    var moves = 0, idle = 0, minX = 1e9, maxX = -1e9, minY = 1e9, maxY = -1e9
    for (var i = 0; i < n; ++i) {
        var next = pausedFloatStep(state, dt, speed, rx, ry, h, cap)
        if (next.move) {
            moves += 1
            if (next.x === state.x && next.y === state.y) idle += 1
        }
        state = next
        minX = Math.min(minX, state.x); maxX = Math.max(maxX, state.x)
        minY = Math.min(minY, state.y); maxY = Math.max(maxY, state.y)
    }
    return { state: state, moves: moves, idleMoves: idle, minX: minX, maxX: maxX, minY: minY, maxY: maxY }
}
"""


def _js():
    """The scene's pure Float functions in a real JS engine (only JSON text crosses it)."""
    from PySide6.QtGui import QGuiApplication
    from PySide6.QtQml import QJSEngine

    QGuiApplication.instance() or QGuiApplication([])   # a GUI app: a plain QCoreApplication breaks later GL tests
    if not _ENGINE:
        qml = QML.read_text(encoding="utf-8")
        engine = QJSEngine()
        for name in ("pausedFloatOffset", "pausedFloatStart", "pausedFloatStep", "pausedFloatTrailOffset",
                     "pausedFloatEaseTrail", "pausedFloatTrailOpacity", "pausedFloatHomeStep", "pausedFloatGrid"):
            start = qml.index(f"    function {name}(")
            end = qml.index("\n    }\n", start) + len("\n    }\n")
            engine.evaluate(qml[start:end])
        engine.evaluate(_RUN)
        _ENGINE.append(engine)
    engine = _ENGINE[0]

    def call(name, *args):
        result = engine.evaluate(f"JSON.stringify({name}({', '.join(json.dumps(a) for a in args)}))")
        assert not result.isError(), result.toString()
        return json.loads(result.toString())

    return call


def _run(call, seconds, *, speed=3, dt=0.1, cap=60.0, state=None, room=ROOM):
    """The step over seconds in room's units; the height is scaled with the room (grid units when room is)."""
    state = state or call("pausedFloatStart", room[0], room[1])
    height = HEIGHT * room[0] / ROOM[0]
    return call("runFloat", state, int(round(seconds / dt)), dt, speed, room[0], room[1], height, cap)


# ---------------------------------------------------------------------------------------------------- the motion


def test_float_starts_at_the_centre_where_paused_faded_in():
    call = _js()
    start = call("pausedFloatStart", *ROOM)
    assert (start["x"], start["y"]) == (round(ROOM[0] / 2), round(ROOM[1] / 2))
    still = call("pausedFloatStep", start, 0.0, 3, ROOM[0], ROOM[1], HEIGHT, 60.0)
    assert not still["move"] and (still["x"], still["y"]) == (start["x"], start["y"])


@pytest.mark.parametrize("speed", [1, 10])
def test_float_reaches_every_edge_and_heads_back(speed):
    call = _js()
    period_s = 2 * max(ROOM) / (speed * 0.006 * HEIGHT)          # one full round trip on the wider axis
    run = _run(call, 1.05 * period_s, speed=speed)
    assert (run["minX"], run["maxX"]) == (0, ROOM[0])
    assert (run["minY"], run["maxY"]) == (0, ROOM[1])


@pytest.mark.parametrize("speed", [1, 5, 10])
def test_the_average_speed_on_each_axis_is_speed_times_0_6_percent_of_the_height(speed):
    call = _js()
    seconds = 40.0
    state = _run(call, seconds, speed=speed)["state"]
    for phase, room in ((state["px"], ROOM[0]), (state["py"], ROOM[1])):
        average = phase * room / (math.pi * seconds)                # phase rate pi * v / room
        assert average == pytest.approx(speed * 0.006 * HEIGHT, rel=1e-6)


def test_a_live_speed_change_alters_the_pace_never_the_position():
    call = _js()
    state = _run(call, 20.0, speed=3)["state"]
    same = call("pausedFloatStep", state, 0.0, 10, ROOM[0], ROOM[1], HEIGHT, 60.0)
    assert (same["x"], same["y"]) == (state["x"], state["y"])
    after = call("pausedFloatStep", same, 1 / 60, 10, ROOM[0], ROOM[1], HEIGHT, 60.0)
    assert abs(after["x"] - state["x"]) <= 4 and abs(after["y"] - state["y"]) <= 4


def test_the_gate_moves_only_to_a_new_pixel_and_never_faster_than_the_cap():
    call = _js()
    tick = 1 / 115                                                  # the native driver's idle tick
    slow = _run(call, 10.0, speed=1, dt=tick)
    assert slow["idleMoves"] == 0                                   # no frame without a pixel change
    assert 0 < slow["moves"] <= 10.0 * (2 * 0.006 * HEIGHT * math.pi / 2) + 2   # at most each axis's peak rate
    fast = _run(call, 10.0, speed=10, dt=tick, cap=60.0)
    assert fast["idleMoves"] == 0
    assert fast["moves"] <= 10.0 * 60 + 1                           # the cap holds under fast motion
    # Negative control: without the cap the same motion asks for more frames than the cap allows.
    uncapped = _run(call, 10.0, speed=10, dt=tick, cap=1e9)
    assert uncapped["moves"] > fast["moves"]


def test_float_moves_in_1080p_pixels_so_a_4k_display_draws_half_the_frames_of_device_pixel_moves():
    call = _js()
    assert [call("pausedFloatGrid", h) for h in (720, 1080, 1440, 2160, 4320)] == [1, 1, 1, 2, 4]
    tick = 1 / 115
    grid = call("pausedFloatGrid", HEIGHT)
    # The scene runs the step in grid units (room and height divided by the grid) and draws positions * grid.
    on_grid = _run(call, 20.0, speed=1, dt=tick, room=(ROOM[0] / grid, ROOM[1] / grid))
    # Negative control: the same motion in device pixels moves twice as often on a 2160-high display.
    device = call("runFloat", call("pausedFloatStart", *ROOM), int(round(20.0 / tick)), tick, 1, ROOM[0], ROOM[1],
                  HEIGHT, 60.0)
    assert on_grid["idleMoves"] == 0
    assert 0.4 * device["moves"] <= on_grid["moves"] <= 0.6 * device["moves"]


def test_the_path_on_the_grid_is_the_device_pixel_path_within_one_grid_step():
    call = _js()
    tick, grid = 0.05, 2
    on_grid = _run(call, 30.0, speed=4, dt=tick, room=(ROOM[0] / grid, ROOM[1] / grid))["state"]
    device = _run(call, 30.0, speed=4, dt=tick)["state"]
    assert on_grid["px"] == pytest.approx(device["px"], rel=1e-9)        # the same phase: the same motion and pace
    assert abs(on_grid["x"] * grid - device["x"]) <= grid
    assert abs(on_grid["y"] * grid - device["y"]) <= grid


def test_the_trail_follows_the_path_at_a_spacing_the_speed_does_not_change():
    call = _js()
    spacing = 60.0
    start = call("pausedFloatStart", *ROOM)
    for k in (1, 3):                                                # before the start, copies wait at the centre
        assert call("pausedFloatTrailOffset", start["px"], ROOM[0], k, spacing) == round(ROOM[0] / 2)
    slow = _run(call, 40.0, speed=2)["state"]                     # 400 ticks of 0.1 s
    lag = math.pi * spacing / ROOM[0]                               # spacing px of average-speed travel, as phase
    for k in (1, 2, 3):
        assert call("pausedFloatTrailOffset", slow["px"], ROOM[0], k, spacing) == round(
            ROOM[0] * (1 + math.sin(slow["px"] - k * lag)) / 2)
    # The same place reached at 4.5x the speed (400 ticks, each 4.5x shorter): the copies sit in the same places.
    fast = call("runFloat", call("pausedFloatStart", *ROOM), 400, 0.1 * 2 / 9, 9, ROOM[0], ROOM[1], HEIGHT, 60.0)
    assert fast["state"]["px"] == pytest.approx(slow["px"], rel=1e-9)
    for k in (1, 2, 3):
        assert call("pausedFloatTrailOffset", fast["state"]["px"], ROOM[0], k, spacing) == call(
            "pausedFloatTrailOffset", slow["px"], ROOM[0], k, spacing)


# ------------------------------------------------------------------------------------------------ fade, never vanish


def test_the_drawn_trail_count_eases_so_copies_fade_in_and_out():
    call = _js()
    tick, level, levels = 1 / 60, 0.0, []
    for _ in range(int(3.5 / tick)):                                # up to 6 copies
        level = call("pausedFloatEaseTrail", level, 6, tick)
        levels.append(level)
    for _ in range(int(3.0 / tick)):                                # down to 1
        level = call("pausedFloatEaseTrail", level, 1, tick)
        levels.append(level)
    steps = [abs(b - a) for a, b in zip([0.0, *levels], levels)]
    assert max(steps) <= 2 * tick + 1e-9                            # 2 copies a second: never a jump
    assert levels[int(3.0 / tick)] == 6 and levels[-1] == 1         # and it settles on the target
    # Negative control: a stalled frame counts at most 0.1 s, so even a 5 s gap is one small step.
    assert call("pausedFloatEaseTrail", 0.0, 6, 5.0) == pytest.approx(0.2)


def test_a_copy_is_invisible_until_it_follows_then_fades_in_and_deeper_copies_are_fainter():
    call = _js()
    spacing = 60.0

    def opacity(step, level, travel):
        phase_x, phase_y = math.pi * travel / ROOM[0], math.pi * travel / ROOM[1]
        return call("pausedFloatTrailOpacity", step, level, phase_x, ROOM[0], phase_y, ROOM[1], spacing)

    assert opacity(2, 3.0, 2 * spacing) == 0.0                      # still waiting at the start
    rising = [opacity(2, 3.0, 2 * spacing + f * spacing) for f in (0.25, 0.5, 0.75, 1.0, 2.0)]
    assert rising == sorted(rising) and rising[0] > 0.0 and rising[-2] == rising[-1]
    full = [opacity(k, 3.0, 50 * spacing) for k in (1, 2, 3)]
    assert full[0] > full[1] > full[2] > 0.0                        # fainter further back
    assert opacity(4, 3.0, 50 * spacing) == 0.0                     # beyond the count: not drawn
    assert 0.0 < opacity(3, 2.5, 50 * spacing) < opacity(3, 3.0, 50 * spacing)   # a fading third copy
    # Travel is the same on both axes: a display with no free width still fades its copies in by the height.
    assert call("pausedFloatTrailOpacity", 1, 3.0, 0.0, 0.0, math.pi * 3 * spacing / ROOM[1], ROOM[1],
                spacing) == pytest.approx(opacity(1, 3.0, 3 * spacing))


def test_switching_float_off_glides_paused_home_in_whole_pixels():
    call = _js()
    tick = 1 / 115
    state = dict(call("pausedFloatStart", *ROOM), x=0, y=int(ROOM[1]))   # in a corner
    home = (round(ROOM[0] / 2), round(ROOM[1] / 2))
    path, moves, seconds = [], 0, 0.0
    while not state.get("home"):
        state = call("pausedFloatHomeStep", state, tick, ROOM[0], ROOM[1], 60.0)
        seconds += tick
        moves += state["move"]
        path.append((state["x"], state["y"]))
        assert seconds < 2.0
    assert path[-1] == home and 1.5 - tick <= seconds <= 1.5 + 3 * tick
    xs = [x for x, _ in path]
    assert xs == sorted(xs) and all(isinstance(x, int) for x in xs)  # straight home, whole pixels
    assert path[0][0] - 0 <= 0.01 * home[0]                         # it starts gently: no snap
    assert moves <= 1.5 * 60 + 1                                    # on the same cap
    # The phases hold during the glide, so the copies stay where they were while they fade.
    assert (state["px"], state["py"]) == (0.0, 0.0)




def test_the_look_resolves_float_from_the_spec_defaults_and_clamps_it():
    look = resolve_paused_look(lambda _key: None)
    assert look.float_enabled is bool(require_canonical_default("accessibility.pause.float_enabled")) is False
    assert look.float_speed == require_canonical_default("accessibility.pause.float_speed")
    assert look.float_trail == require_canonical_default("accessibility.pause.float_trail")
    stored = {"accessibility.pause.float_enabled": True, "accessibility.pause.float_speed": 99,
              "accessibility.pause.float_trail": 0}
    look = resolve_paused_look(stored.get)
    assert (look.float_enabled, look.float_speed, look.float_trail) == (True, 10, 1)
    look = resolve_paused_look({"accessibility.pause.float_speed": "fast"}.get)
    assert look.float_speed == require_canonical_default("accessibility.pause.float_speed")


def test_the_float_settings_are_live_with_the_rest_of_the_look():
    from engine import settings_live_apply as live

    for leaf in ("float_enabled", "float_speed", "float_trail"):
        assert live.FLAT_APPEARANCE_KEYS[f"accessibility.pause.{leaf}"] == live.HUD_PAUSE_LOOK


# ---------------------------------------------------------------------------------------------------- the QML tick


def test_one_native_tick_runs_only_while_float_is_on_and_paused_shows():
    """R-110: no QML animation, Behavior or Timer moves PAUSED. The one FrameAnimation runs with Float on and PAUSED
    showing, and is paused (no ticks) while the window is hidden or the console displays are off."""
    qml = QML.read_text(encoding="utf-8")
    overlay = qml[qml.index("id: settingsPausedOverlay"):qml.index("id: perfHud")]
    block = qml[qml.index("id: pausedFloatAnimation"):]
    block = block[:block.index("\n    }\n")]
    running = re.search(r"running:(.*)", block).group(1)
    paused = re.search(r"paused:(.*)", block).group(1)
    assert "pausedFloatEnabled" in running and "settingsPausedOverlay.visible" in running
    assert "pausedFloatPowerOn" in paused and "pausedFloatWindowVisible" in paused
    assert qml.count("FrameAnimation {") == 2                       # the transition's and Float's
    assert "Timer {" not in qml
    for banned in ("NumberAnimation", "Behavior on", "Animator", "SequentialAnimation", "FrameAnimation"):
        assert banned not in overlay


def _apply_float(store, manager, *, enabled=True, speed=10, trail=3):
    store.set("accessibility.pause.float_enabled", enabled)
    store.set("accessibility.pause.float_speed", speed)
    store.set("accessibility.pause.float_trail", trail)
    manager.apply_live_hud_presentation(refresh_menus=False)


def test_the_settings_and_the_power_edge_reach_every_scene(frig):
    m = frig
    _apply_float(m.rig.manager, m.manager, speed=7, trail=4)
    roots = [unit.runtime.scene_controller._scene_root for unit in m.manager.displays]
    assert {(bool(r.property("pausedFloatEnabled")), int(r.property("pausedFloatSpeed")),
             int(r.property("pausedFloatTrail"))) for r in roots} == {(True, 7, 4)}
    runtime = m.manager.displays[0].runtime
    runtime.set_display_power(False)
    assert roots[0].property("pausedFloatPowerOn") is False
    runtime.set_display_power(True)
    assert roots[0].property("pausedFloatPowerOn") is True


def _indicator_x(display):
    """Where PAUSED is drawn (Float moves it by a transform, so its layout x stays put)."""
    from PySide6.QtQuick import QQuickItem

    item = display.root.findChild(QQuickItem, "pausedIndicator")
    return float(item.mapToItem(display.root, 0.0, 0.0).x())


def _trail_copies(display):
    """The drawn Motion Trail copies (a Repeater's delegates are visual children only, not QObject children)."""
    from PySide6.QtQuick import QQuickItem

    overlay = display.root.findChild(QQuickItem, "settingsPausedOverlay")
    return [item for item in overlay.childItems() if item.objectName() == "pausedFloatTrailCopy"]


def _advance(display, seconds, step=0.1):
    from PySide6.QtCore import Q_ARG, QMetaObject

    for _ in range(int(round(seconds / step))):
        QMetaObject.invokeMethod(display.root, "advancePausedFloat", Q_ARG("QVariant", step))


def _float_animation(display):
    from PySide6.QtCore import QObject

    return display.root.findChild(QObject, "pausedFloatAnimation")


def test_float_moves_paused_in_the_scene_and_recentres_when_the_pause_ends(composed_scene):
    sc = composed_scene
    controller = sc.display.unit.runtime.scene_controller
    _apply_float(sc.store, sc.manager, speed=10, trail=1)
    centre = _indicator_x(sc.display)
    controller.set_settings_paused_opacity(1.0)
    assert _float_animation(sc.display).property("running") is True
    _advance(sc.display, 3.0)
    assert _indicator_x(sc.display) != pytest.approx(centre, abs=0.5)
    controller.set_settings_paused_opacity(0.0)                     # the pause has faded out
    assert _float_animation(sc.display).property("running") is False
    assert _indicator_x(sc.display) == pytest.approx(centre, abs=0.5)


def test_negative_control_with_float_off_nothing_ticks_and_paused_stays_centred(composed_scene):
    sc = composed_scene
    controller = sc.display.unit.runtime.scene_controller
    _apply_float(sc.store, sc.manager, enabled=False)
    centre = _indicator_x(sc.display)
    controller.set_settings_paused_opacity(1.0)
    assert _float_animation(sc.display).property("running") is False
    _advance(sc.display, 3.0)                                       # a stray call while off moves nothing
    assert _indicator_x(sc.display) == pytest.approx(centre, abs=0.5)


def test_float_switched_off_mid_pause_glides_home_fades_the_copies_and_stops(composed_scene):
    sc = composed_scene
    controller = sc.display.unit.runtime.scene_controller
    _apply_float(sc.store, sc.manager, speed=10, trail=3)
    centre = _indicator_x(sc.display)
    controller.set_settings_paused_opacity(1.0)
    _advance(sc.display, 4.0)
    away = _indicator_x(sc.display) - centre
    assert abs(away) > 4.0
    _apply_float(sc.store, sc.manager, enabled=False)
    assert _float_animation(sc.display).property("running") is True    # it runs on to bring PAUSED home
    _advance(sc.display, 0.1)
    assert abs(_indicator_x(sc.display) - centre) > 0.9 * abs(away)     # a glide, not a snap
    copies = _trail_copies(sc.display)
    assert len(copies) == 3 and all(0.0 < c.opacity() < 0.55 for c in copies)   # the copies fade, still drawn
    _advance(sc.display, 1.5)
    assert _indicator_x(sc.display) == pytest.approx(centre, abs=1.0)
    _advance(sc.display, 1.0)                                           # 3 copies at 2 a second
    assert _float_animation(sc.display).property("running") is False
    assert _trail_copies(sc.display) == []


def test_float_switched_back_on_during_the_glide_reaches_home_first_then_floats_on(composed_scene):
    sc = composed_scene
    controller = sc.display.unit.runtime.scene_controller
    _apply_float(sc.store, sc.manager, speed=10, trail=1)
    centre = _indicator_x(sc.display)
    controller.set_settings_paused_opacity(1.0)
    _advance(sc.display, 4.0)
    _apply_float(sc.store, sc.manager, enabled=False)
    _advance(sc.display, 0.5)
    _apply_float(sc.store, sc.manager, speed=10, trail=1)
    distances = []
    for _ in range(40):
        _advance(sc.display, 0.1)
        distances.append(abs(_indicator_x(sc.display) - centre))
    home_at = next(i for i, d in enumerate(distances) if d <= 1.0)
    assert distances[:home_at + 1] == sorted(distances[:home_at + 1], reverse=True)   # straight on home
    assert max(distances[home_at:]) > 4.0                               # then it floats on from the centre


def test_pixels_the_trail_draws_fading_copies_behind_paused(composed_scene):
    import numpy as np

    sc = composed_scene
    controller = sc.display.unit.runtime.scene_controller
    frames = {}
    for trail in (1, 6):
        _apply_float(sc.store, sc.manager, speed=10, trail=trail)
        controller.set_settings_paused_opacity(0.0)                 # restart from the centre
        controller.set_settings_paused_opacity(1.0)
        _advance(sc.display, 5.0)                                   # the copies eased in and following
        frames[trail] = sc.display.grab()
    delta = np.abs(frames[6][..., :3].astype(int) - frames[1][..., :3].astype(int)).max(axis=2)
    assert int((delta >= 24).sum()) >= 500                          # more copies, more of the path drawn


# ---------------------------------------------------------------------------------------------------- Settings rows


@pytest.fixture
def tab(qapp, settings_manager):
    from PySide6.QtCore import Qt
    from ui.tabs.accessibility_tab import AccessibilityTab

    widget = AccessibilityTab(settings_manager)
    widget.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen, True)       # laid out, never on screen
    widget.resize(900, 900)
    widget.show()
    qapp.processEvents()
    yield widget
    widget.hide()
    widget.deleteLater()


def test_float_rows_are_spinboxes_shown_only_while_float_is_on(tab, settings_manager):
    from PySide6.QtWidgets import QSpinBox

    float_check = tab._pause_controls["float_enabled"]
    assert float_check.isChecked() is False
    for leaf in ("float_speed", "float_trail"):
        control = tab._pause_controls[leaf]
        assert isinstance(control, QSpinBox) and (control.minimum(), control.maximum()) == (1, 10)
        assert control.value() == require_canonical_default(f"accessibility.pause.{leaf}")
        assert tab._pause_rows[leaf].isHidden()                     # hidden, not merely disabled
    float_check.setChecked(True)
    assert not tab._pause_rows["float_speed"].isHidden() and not tab._pause_rows["float_trail"].isHidden()
    tab._pause_controls["float_speed"].setValue(8)
    assert settings_manager.get("accessibility.pause.float_speed") == 8
    assert settings_manager.get("accessibility.pause.float_enabled") is True
