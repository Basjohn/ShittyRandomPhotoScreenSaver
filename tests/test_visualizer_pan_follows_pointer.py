"""The picture follows the pointer (operator, 29 Dec 2026): what lies under it when the button goes down stays under it,
whichever of the three ways one pans, and an end lets go at once.

Places are followed through the drawn camera (``framed_camera`` on the card's own lens), never through the pan's rule."""
import math
from types import SimpleNamespace

import pytest
from PySide6.QtCore import QEvent, QPoint, QPointF, Qt

from core.settings import framed_camera as fc
from core.settings.default_contract import require_canonical_default
from core.settings.visualizer_mode_registry import get_visualizer_mode_descriptor
from core.settings.visualizer_mode_settings import require_mode_settings
from tests.test_framed_scene_input import MODE as LAKE, card, mouse, point, release_alt  # noqa: F401  (card: fixture)
from ui.studio.framed import presentation
from widgets.spotify_visualizer import view_orbit
from widgets.spotify_visualizer.presentation_geometry import framed_aperture_scale
from widgets.spotify_visualizer.scene_pan import take_hold

SEA = "extruded_bubble"
STREET = "concrete_rain"
RIGHT = Qt.MouseButton.RightButton


def view_of(mode, **own):
    spec = fc.spec_for_mode(mode)
    keys = {control.key for control in require_mode_settings(mode).presentation_controls()} | set(spec.input_keys)
    values = {key: require_canonical_default("widgets.spotify_visualizer." + key) for key in keys}
    values.update({spec.key(name): value for name, value in own.items()})
    values[spec.key("camera_position")] = list(fc.admit_camera_parameters(spec, values))
    return values


def host_of(mode, values):
    from widgets.spotify_visualizer.config_applier import apply_presentation_vis_mode_kwargs
    host = SimpleNamespace(runtime_controller=SimpleNamespace(mode_id=mode),
                           **{"_" + key: value for key, value in values.items()})
    apply_presentation_vis_mode_kwargs(host, values)
    return host


class Drawn:
    """The camera a card shows a view with."""

    def __init__(self, mode, values, shown, *, content):
        spec = fc.spec_for_mode(mode)
        self.axes, self.eye, _ = fc.resolve_camera_frame(spec, values)
        left, top, *_size = shown.outer_rect
        x, y, self.width, self.height = shown.content_rect if content else shown.outer_rect
        self.left, self.top = x - left, y - top
        self.tan = fc.viewport_tangents(values[spec.key("camera_fov")], self.width / self.height,
                                        framed_aperture_scale(shown, content=content), spec.fov_range)

    def ray(self, x, y):
        across = (2.0 * (x - self.left) / self.width - 1.0) * self.tan[0]
        upward = (1.0 - 2.0 * (y - self.top) / self.height) * self.tan[1]
        return tuple(across * self.axes[i] + upward * self.axes[3 + i] - self.axes[6 + i] for i in range(3))

    def place(self, thing):
        way = [a - b for a, b in zip(thing, self.eye)]
        x, y, z = (sum(way[i] * self.axes[3 * a + i] for i in range(3)) for a in range(3))
        return (self.left + 0.5 * self.width * (1.0 - x / z / self.tan[0]),
                self.top + 0.5 * self.height * (1.0 + y / z / self.tan[1]))


def met_land(values, drawn, x, y):
    """The land or water of the lake drawn at a place, by the brush's exact ray."""
    from rendering.gl_programs.neon_terrain_pick import ray_to_ground, terrain_of
    way = drawn.ray(x, y)
    far = ray_to_ground(terrain_of(values["shockwave_grid_terrain"], values["shockwave_grid_terrain_height"]), drawn.eye, way)
    assert far is not None, "the test looks at the sky"
    return tuple(e + far * w for e, w in zip(drawn.eye, way))


def live(card):
    return view_orbit.live_scene_values(card.visualizer.controller.presentation_state, LAKE, 0.0)


def lake(card):
    return Drawn(LAKE, live(card), card.scene.visualizer_item.presentation, content=True)


def level(card):
    """A view with room to every side, over the middle of the water."""
    from widgets.spotify_visualizer.config_applier import apply_presentation_vis_mode_kwargs
    own = {"turn": 0.1, "tilt": 0.25, "scene_scale": 1.0, "scene_pan_x": 0.0, "scene_pan_y": 0.0, "camera_position": [0.0, 0.0, 0.0]}
    apply_presentation_vis_mode_kwargs(card.visualizer.controller.presentation_state,
                                       {"shockwave_grid_" + key: value for key, value in own.items()})


def studio(mode, values, size, quarters=0):
    """The Studio's own two calls on the least they ask of it."""
    from ui.studio.controller import StudioController
    own = SimpleNamespace(
        adapter=SimpleNamespace(mode_id=mode), viewport=SimpleNamespace(width=lambda: size[0], height=lambda: size[1]),
        framings=(), bridge=SimpleNamespace(framingId=""), content_rotation_quarters=quarters, session=object(),
        navigation=lambda: SimpleNamespace(pan_x=object()), presented_extent=lambda: (size[0] / 4, size[1] / 4),
        evaluation_values=lambda: values, _advance_navigation=lambda _now: None, _navigation_flight=None, _pan_hold=None,
        set_pose=values.__setitem__)
    return (lambda x, y: StudioController.start_pan(own, x, y)), (lambda dx, dy: StudioController.pan_by(own, dx, dy))


STEPS = (QPointF(9, 5), QPointF(26, 11), QPointF(40, -14), QPointF(-30, 18))


@pytest.mark.parametrize("way", ("alt and right", "held right", "studio"))
def test_what_lies_under_the_pointer_stays_under_it_for_the_whole_drag(card, way):  # noqa: F811
    level(card)
    shown = card.scene.visualizer_item.presentation
    left, top, width, height = shown.outer_rect
    grabbed = QPointF(width * 0.3, height * 0.72)
    if way == "studio":
        size = (1280.0, 720.0)
        grabbed = QPointF(size[0] * 0.3, size[1] * 0.72)
        values = live(card)
        picture = presentation(LAKE, size, (size[0] / 4, size[1] / 4), {})
        begin, carry = studio(LAKE, values, size)
        drawn = lambda: Drawn(LAKE, values, picture, content=True)  # noqa: E731
        thing = met_land(values, drawn(), grabbed.x(), grabbed.y())
        begin(grabbed.x(), grabbed.y())
        last = [QPointF(0, 0)]

        def go(to):
            carry(to.x() - last[0].x(), to.y() - last[0].y())
            last[0] = to
    else:
        drawn = lambda: lake(card)  # noqa: E731
        thing = met_land(live(card), drawn(), grabbed.x(), grabbed.y())
        at = grabbed + QPointF(left, top)
        if way == "held right":
            card.manager.visualizer_view.start_pan(card.window.mapToGlobal(at.toPoint()))

            def go(to):
                card.manager.visualizer_view.pan(to.toPoint())
        else:
            mouse(card, QEvent.Type.MouseButtonPress, at, RIGHT)

            def go(to):
                mouse(card, QEvent.Type.MouseMove, at + to, RIGHT)
    for to in STEPS:
        go(to)
        assert drawn().place(thing) == pytest.approx((grabbed.x() + to.x(), grabbed.y() + to.y()), abs=1.6), (way, to)


@pytest.mark.parametrize("quarters", range(4))
@pytest.mark.parametrize("view", ({}, {"turn": 0.4, "tilt": 0.1}, {"camera_position": [0.2, -0.2, -0.5], "scene_pan_x": 0.1}))
def test_in_open_water_the_surface_follows_however_one_stands_and_the_card_is_turned(view, quarters):
    """Above the pointer is the water's surface, and the eye itself is carried: the stored pan stays as it was."""
    from core.constants.extruded_bubble_world import WATER_SURFACE_Y
    values = view_of(SEA, light_type="Sunlit Surface", camera_fov=45.0, **{"tilt": 0.05, "scene_scale": 1.0, **view})
    host, pan = host_of(SEA, values), values["extruded_bubble_scene_pan_x"]
    size = (900.0, 600.0)
    shown = presentation(SEA, size, (300.0, 200.0), {}, content_rotation_quarters=quarters)
    upright = presentation(SEA, size if quarters % 2 == 0 else size[::-1],
                           (300.0, 200.0) if quarters % 2 == 0 else (200.0, 300.0), {})
    wide, high = upright.outer_rect[2:]
    turned = (lambda x, y: (x, y), lambda x, y: (size[0] - y, x),
              lambda x, y: (size[0] - x, size[1] - y), lambda x, y: (y, size[1] - x))[quarters]
    place = (wide * 0.6, high * 0.2)
    before = Drawn(SEA, values, upright, content=False)
    way = before.ray(*place)
    far = (WATER_SURFACE_Y - before.eye[1]) / way[1]
    assert 0.0 < far < 30.0, "the surface is near enough to be held"
    thing = tuple(e + far * w for e, w in zip(before.eye, way))
    hold = take_hold(SEA, view_orbit.live_scene_values(host, SEA, 0.0), shown, turned(*place))
    begun = turned(*place)
    to = (place[0] + 36.0, place[1] + 21.0)
    ended = turned(*to)
    for _ in range(6):
        view_orbit.pan_visualizer_scene(host, hold, (ended[0] - begun[0]) / 6, (ended[1] - begun[1]) / 6)
    after = view_orbit.live_scene_values(host, SEA, 0.0)
    assert Drawn(SEA, after, upright, content=False).place(thing) == pytest.approx(to, abs=0.1)
    assert after["extruded_bubble_scene_pan_x"] == pan and after["extruded_bubble_camera_position"] != values["extruded_bubble_camera_position"]


@pytest.mark.parametrize("mode", (SEA, LAKE, STREET))
@pytest.mark.parametrize("side", ((1, 0), (-1, 0), (0, 1), (0, -1)))
def test_an_end_answers_at_once_on_the_way_back(mode, side):
    values = view_of(mode)
    host = host_of(mode, values)
    spec, size = fc.spec_for_mode(mode), (900.0, 600.0)
    shown = presentation(mode, size, (300.0, 200.0), {})
    hold = take_hold(mode, view_orbit.live_scene_values(host, mode, 0.0), shown, (450.0, 330.0))

    def eye():
        return fc.resolve_camera_frame(spec, view_orbit.live_scene_values(host, mode, 0.0))[1]
    for _ in range(80):
        view_orbit.pan_visualizer_scene(host, hold, 150.0 * side[0], 150.0 * side[1])
    end = eye()
    view_orbit.pan_visualizer_scene(host, hold, 150.0 * side[0], 150.0 * side[1])
    assert math.dist(eye(), end) < 1e-4, "there is an end"
    view_orbit.pan_visualizer_scene(host, hold, -6.0 * side[0], -6.0 * side[1])
    axis = 0 if side[0] else 3
    came = sum((a - b) * v for a, b, v in zip(eye(), end, fc.resolve_camera_frame(
        spec, view_orbit.live_scene_values(host, mode, 0.0))[0][axis:axis + 3]))
    whole = 6.0 * hold.per_pixel * hold.distance
    assert abs(came) > 0.5 * whole, "the way past the end had to be made up first"


def test_a_press_moves_nothing_and_a_view_stored_past_an_end_is_not_pulled_back(card):  # noqa: F811
    level(card)
    before = live(card)
    at = point(card)
    mouse(card, QEvent.Type.MouseButtonPress, at, RIGHT)
    mouse(card, QEvent.Type.MouseMove, at, RIGHT)
    assert {key: value for key, value in live(card).items() if value != before[key]} == {}
    mouse(card, QEvent.Type.MouseButtonRelease, at, RIGHT)
    release_alt(card)
    # The Studio shows a stored pan as it stands, also one the saver's ends would not let one reach.
    from widgets.spotify_visualizer.scene_pan import carried
    values = {**before, "shockwave_grid_scene_pan_x": 1.6, "shockwave_grid_scene_scale": 1.0}
    hold = take_hold(LAKE, values, presentation(LAKE, (900.0, 600.0), (300.0, 200.0), {}), (450.0, 400.0))
    assert carried(hold, values, 40.0, 0.0)["shockwave_grid_scene_pan_x"] == 1.6
    assert 1.4 < carried(hold, values, -20.0, 0.0)["shockwave_grid_scene_pan_x"] < 1.6


def test_a_pan_under_a_held_key_is_kept_by_the_flight(monkeypatch):
    from core import authored_clock
    clock = [50.0]
    monkeypatch.setattr(authored_clock, "authored_clock_source", lambda: clock[0])
    values = view_of(SEA, tilt=0.0, turn=0.0)
    host = host_of(SEA, values)
    shown = presentation(SEA, (900.0, 600.0), (300.0, 200.0), {})
    view_orbit.set_framed_flight_rates(host, SEA, 0.0, 0.0, 0.0, 1.0, clock[0])
    clock[0] = 50.2
    hold = take_hold(SEA, view_orbit.live_scene_values(host, SEA, clock[0]), shown, (450.0, 300.0))

    def across():
        return view_orbit.live_scene_values(host, SEA, clock[0])["extruded_bubble_camera_position"]
    before = across()
    view_orbit.pan_visualizer_scene(host, hold, 30.0, 0.0)
    after = across()
    assert after[0] < before[0] - 0.005
    clock[0] = 50.4
    later = across()
    assert later[0] == pytest.approx(after[0], abs=1e-6) and later[2] < after[2]


def test_the_ribbons_go_with_the_pointer():
    """The grounded camera keeps looking at the middle: a drag is a share of the card, the picture's own way."""
    from core.waveform_ribbon_view import physical_view
    mode = "waveform_ribbon"
    values = view_of(mode)
    host = host_of(mode, values)
    shown = presentation(mode, (900.0, 600.0), (300.0, 200.0), {})
    hold = take_hold(mode, view_orbit.live_scene_values(host, mode, 0.0), shown, (300.0, 300.0))
    pan_x, pan_y = get_visualizer_mode_descriptor(mode).scene_transform_settings[1:]
    middle = fc.spec_for_mode(mode).pivot

    def height():
        view, projection, _eye, _lens = physical_view(view_orbit.live_scene_values(host, mode, 0.0), 1.5)
        x, y, _z, w = projection @ view @ (*middle, 1.0)
        return y / w
    before, stood = height(), view_orbit.live_scene_values(host, mode, 0.0)
    right = fc.resolve_camera_frame(fc.spec_for_mode(mode), stood)
    view_orbit.pan_visualizer_scene(host, hold, 45.0, 60.0)
    after = view_orbit.live_scene_values(host, mode, 0.0)
    gone = [a - b for a, b in zip(fc.resolve_camera_frame(fc.spec_for_mode(mode), after)[1], right[1])]
    assert sum(g * a for g, a in zip(gone, right[0][:3])) < 0.0, "the eye goes left, so what is near goes right"
    assert (after[pan_x] - stood[pan_x], after[pan_y] - stood[pan_y]) == pytest.approx((0.05, 0.1))
    assert height() == pytest.approx(before - 0.2, abs=0.01)


def test_water_too_far_away_to_be_seen_is_not_what_one_takes_hold_of():
    """Just above the level the surface lies far behind what the water shows: what drifts there is nearer."""
    from core.settings.extruded_bubble_camera import SEEN_THROUGH, SPEC, sight
    values = view_of(SEA, light_type="Sunlit Surface", tilt=0.0, turn=0.0)
    axes, eye, _offset = fc.resolve_camera_frame(SPEC, values)
    def ahead(rises):                               # a way so steep, straight ahead
        upward = (rises + axes[7]) / axes[4]
        return sight({**values, "extruded_bubble_shelf_enabled": False}, axes, eye, 0.0, upward)
    steep, level = ahead(0.8), ahead(0.01)
    assert steep is not None and 0.0 < steep <= SEEN_THROUGH and level is None


def test_after_the_ground_stopped_the_eye_the_way_back_ends_where_it_began():
    values = view_of(LAKE)
    host = host_of(LAKE, values)
    spec = fc.spec_for_mode(LAKE)
    hold = take_hold(LAKE, view_orbit.live_scene_values(host, LAKE, 0.0), presentation(LAKE, (900.0, 600.0), (300.0, 200.0), {}),
                     (450.0, 400.0))

    def eye():
        return fc.resolve_camera_frame(spec, view_orbit.live_scene_values(host, LAKE, 0.0))[1]
    before, gone = eye(), 0
    while gone < 200:
        stood = eye()
        view_orbit.pan_visualizer_scene(host, hold, 0.0, -10.0)
        if math.dist(eye(), stood) < 1e-9:
            break
        gone += 1
    assert 0 < gone < 200, "the ground is reached"
    for _ in range(20):
        view_orbit.pan_visualizer_scene(host, hold, 0.0, -10.0)
    for _ in range(gone):
        view_orbit.pan_visualizer_scene(host, hold, 0.0, 10.0)
    assert math.dist(eye(), before) < 10.0 * hold.per_pixel * hold.distance     # the last step down was a part of one
    assert view_orbit.live_scene_values(host, LAKE, 0.0)["shockwave_grid_camera_position"] == pytest.approx(
        values["shockwave_grid_camera_position"], abs=1e-6)


def test_the_wheel_in_a_drag_takes_hold_anew(card):  # noqa: F811
    level(card)
    view = card.manager.visualizer_view
    at = point(card)
    view.start_move(card.window.mapToGlobal(at.toPoint()))
    view.move(QPoint(12, 6), QPoint())
    view.scale(360)
    left, top, *_size = card.scene.visualizer_item.presentation.outer_rect
    here = (at.x() - left + 12, at.y() - top + 6)
    thing = met_land(live(card), lake(card), *here)
    view.move(QPoint(32, 1), QPoint())
    assert lake(card).place(thing) == pytest.approx((here[0] + 20, here[1] - 5), abs=1.6)
    view.finish()


def test_a_mode_that_came_under_a_held_button_is_not_panned(card):  # noqa: F811
    level(card)
    view = card.manager.visualizer_view
    view.start_pan(card.window.mapToGlobal(point(card).toPoint()))
    view._press = view._press._replace(mode_id=SEA)
    before = live(card)
    view.pan(QPoint(40, 10))
    assert live(card) == before


def test_the_far_road_counts_no_farther_than_twice_what_one_turns_about():
    values = view_of(STREET)
    spec = fc.spec_for_mode(STREET)
    shown = presentation(STREET, (900.0, 600.0), (300.0, 200.0), {})
    far = [take_hold(STREET, values, shown, (450.0, y)).distance for y in range(150, 590, 10)]
    axes, eye, _offset = fc.resolve_camera_frame(spec, values)
    middle = abs(sum((e - p) * b for e, p, b in zip(eye, spec.pivot, axes[6:9])))
    assert max(far) == pytest.approx(2.0 * max(middle, spec.orbit_distance)) and min(far) < 0.9 * max(far)


def test_a_pan_takes_the_view_that_turns_by_itself_as_it_stands(monkeypatch):
    from core import authored_clock
    clock = [50.0]
    monkeypatch.setattr(authored_clock, "authored_clock_source", lambda: clock[0])
    values = view_of(SEA, tilt=0.0, turn=0.0)
    host = host_of(SEA, values)
    descriptor = get_visualizer_mode_descriptor(SEA)
    view_orbit._start_auto_rotate(host, descriptor, SEA, 10.0, clock[0])
    clock[0] = 53.0
    turned = view_orbit.live_scene_values(host, SEA, clock[0])["extruded_bubble_turn"]
    assert turned != 0.0
    hold = take_hold(SEA, view_orbit.live_scene_values(host, SEA, clock[0]), presentation(SEA, (900.0, 600.0), (300.0, 200.0), {}),
                     (450.0, 300.0))
    view_orbit.pan_visualizer_scene(host, hold, 20.0, 0.0)
    clock[0] = 60.0
    assert view_orbit.live_scene_values(host, SEA, clock[0])["extruded_bubble_turn"] == pytest.approx(turned)


@pytest.mark.parametrize("mode", (SEA, LAKE))
def test_in_the_studio_an_end_answers_at_once_too(mode):
    values = view_of(mode)
    spec = fc.spec_for_mode(mode)
    begin, carry = studio(mode, values, (900.0, 600.0))
    begin(450.0, 400.0)
    for _ in range(60):
        carry(0.0, -60.0)
    end = fc.resolve_camera_frame(spec, values)[1]
    carry(0.0, 6.0)
    assert fc.resolve_camera_frame(spec, values)[1][1] > end[1] + 1e-3
