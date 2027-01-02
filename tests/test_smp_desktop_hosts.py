"""The player's window (``smp/window``): a plain window to Windows, that comes up once and whole where it was left, goes
through its states by our bar as by Windows' own ways, and ends from the event loop. On real windows of the tests' own
desktop, which has no hand, no taskbar and the monitors of this machine: a second monitor is made up where one is needed."""
from __future__ import annotations

import subprocess
import sys
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
windows_only = pytest.mark.skipif(sys.platform != "win32", reason="Windows' own states")

CAPTION_TO_MAXIMISE = 0x00C00000 | 0x00080000 | 0x00040000 | 0x00020000 | 0x00010000
TOOL_WINDOW, APP_STYLE, OWNER = 0x80, -20, 4


class Store:
    """The app's settings as the window uses them."""

    def __init__(self, **values) -> None:
        self.values, self.saves = {"ui.player_window": values}, 0

    def get(self, key, default=None):
        return self.values.get(key, default)

    def set(self, key, value) -> None:
        self.values[key] = value

    def save(self) -> None:
        self.saves += 1

    def view(self, name: str) -> dict:
        return self.values["ui.player_window"].get(name)


@pytest.fixture
def opened(qt_app, native_core, qtbot):
    """``open(store, view=...)``: the window, on the tests' desktop, revealed unless ``reveal=False``."""
    from PySide6.QtCore import QCoreApplication, QEvent

    from smp.window.player_window import PlayerWindow

    made = []

    def build(store=None, *, view="full", reveal=True, near=None, before=lambda window: None):
        window = PlayerWindow(store or Store(), view=view)
        made.append(window)
        before(window)
        seen = []
        window.revealed.connect(lambda: seen.append(1))
        window.open(near)
        if reveal:
            qtbot.waitUntil(lambda: bool(seen), timeout=15000)
        return window

    yield build
    for window in made:
        try:
            window.end()
        except RuntimeError:
            pass                                                # the test ended it
    made.clear()
    _turn()
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)


def _turn(seconds: float = 0.05) -> None:
    from PySide6.QtCore import QCoreApplication

    end = time.perf_counter() + seconds
    while True:
        QCoreApplication.processEvents()
        if time.perf_counter() >= end:
            return


def _hwnd(window) -> int:
    return int(window.window.winId())


def _monitor(window):
    from smp.window import top_level

    return top_level.monitor_at(top_level.window_rect(_hwnd(window)))


def _small(state="normal", *, monitor=None, x=100, y=80, width=700, height=420) -> dict:
    from PySide6.QtGui import QGuiApplication
    from rendering.custom_layout_contract import get_screen_signature

    return {"monitor": monitor or get_screen_signature(QGuiApplication.primaryScreen()), "x": x, "y": y, "width": width,
            "height": height, "state": state}


# --------------------------------------------------------------------------------------------- what it is to Windows

@windows_only
@pytest.mark.parametrize("view", ("small", "full"))
def test_windows_lists_it_like_any_application(opened, view):
    """Its styles and its owner decide the taskbar, Alt+Tab and snapping. Control: a tool window fails the same questions."""
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QWindow

    from smp.window import top_level

    user32 = top_level.user32()

    def plain(hwnd: int) -> bool:
        return (top_level.styles(hwnd) & CAPTION_TO_MAXIMISE == CAPTION_TO_MAXIMISE
                and not user32.GetWindowLongPtrW(hwnd, APP_STYLE) & TOOL_WINDOW and not user32.GetWindow(hwnd, OWNER))

    window = opened(view=view)
    assert plain(_hwnd(window))
    assert window.window.title() and not window.window.icon().isNull()
    tool = QWindow()
    tool.setFlags(Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint)
    assert not plain(int(tool.winId()))


# ------------------------------------------------------------------------------------------------------ it comes up

def _watch_the_cloak(monkeypatch) -> list:
    """What Windows is asked to hide and to show, in order, with the state the window was in at that moment."""
    from core.windows import dwm_cloak
    from smp.window import top_level

    told, real = [], dwm_cloak.set_cloaked

    def set_cloaked(hwnd, cloaked):
        told.append((cloaked, top_level.is_maximised(hwnd)))
        return real(hwnd, cloaked)

    monkeypatch.setattr(dwm_cloak, "set_cloaked", set_cloaked)
    return told


@windows_only
@pytest.mark.parametrize("state", ("maximised", "full screen", "normal"))
def test_it_comes_up_once_and_in_the_state_it_was_left_in(opened, monkeypatch, state):
    """Hidden it is put in its state; uncloaked it changes nothing of its place any more."""
    from smp.window import top_level

    told = _watch_the_cloak(monkeypatch)
    window = opened(Store(full=_small(state, width=1000, height=640)))
    assert [cloaked for cloaked, _zoomed in told] == [True, False]
    assert told[-1][1] is (state == "maximised")
    assert window.state() == state
    where = top_level.window_rect(_hwnd(window))
    _turn(0.3)
    assert top_level.window_rect(_hwnd(window)) == where and len(told) == 2


@windows_only
def test_the_first_time_full_is_maximised_and_small_is_not(opened):
    assert opened(view="full").state() == "maximised" and opened(view="small").state() == "normal"


@windows_only
@pytest.mark.parametrize("closed", (True, False), ids=("closed before it was seen", "control: not closed"))
def test_a_window_closed_while_it_comes_up_is_never_seen(opened, monkeypatch, closed):
    from smp.window import top_level

    told = _watch_the_cloak(monkeypatch)
    store = Store()
    window = opened(store, reveal=False, before=lambda one: one.presented.connect(one.end) if closed else None)
    hwnd, seen = _hwnd(window), []
    window.revealed.connect(lambda: seen.append(1))
    _turn(1.0)
    assert bool(seen) is not closed and ((False, True) in told) is not closed
    assert bool(top_level.user32().IsWindow(hwnd)) is not closed
    assert not closed or store.view("full") is None             # where it stood unseen is no place it was left at


@windows_only
def test_a_window_whose_frames_do_not_come_is_shown_late_and_not_never(opened, monkeypatch, qtbot):
    from smp.window.player_window import PlayerWindow

    monkeypatch.setattr(PlayerWindow, "REVEAL_CEILING_MS", 200)
    monkeypatch.setattr(PlayerWindow, "_on_swapped", lambda self: None)
    assert opened(reveal=True).state() == "maximised"


# --------------------------------------------------------------------------------------------------- full screen, R-63

@windows_only
@pytest.mark.parametrize("before", ("normal", "maximised"))
def test_full_screen_covers_the_monitor_never_exactly_and_goes_back(opened, before):
    from smp.window import top_level

    window = opened(Store(full=_small(before, width=1000, height=640)))
    hwnd, monitor = _hwnd(window), _monitor(window)
    _turn()
    was, rect = top_level.placement(hwnd), top_level.window_rect(hwnd)
    window.toggle_full_screen()
    _turn(0.2)
    here = top_level.window_rect(hwnd)
    assert window.state() == "full screen" and here != monitor.whole
    assert here[0] <= monitor.whole[0] and here[1] <= monitor.whole[1]
    assert here[2] >= monitor.whole[2] and here[3] >= monitor.whole[3]
    assert top_level.styles(hwnd) & CAPTION_TO_MAXIMISE == CAPTION_TO_MAXIMISE
    size = window.window.size()
    assert (window.host.root.width(), window.host.root.height()) == (size.width(), size.height())
    window.toggle_full_screen()
    _turn(0.3)
    assert window.state() == before
    assert top_level.placement(hwnd) == was and top_level.window_rect(hwnd) == rect


@windows_only
def test_maximised_never_has_the_monitor_exactly_either(opened):
    from tools import player_window_probe as probe

    window = opened()
    assert window.state() == "maximised" and probe.client_rect(_hwnd(window)) != _monitor(window).whole


@windows_only
def test_windows_own_ways_out_of_full_screen(opened):
    """Win+Down puts it in the taskbar and it comes back as it was; Win+Up makes it maximised, and the way back from there
    is its old place and not the cover; Win+Left makes half a screen of it, which is sized by its edges again."""
    from smp.window import top_level

    window = opened(Store(full=_small(width=1000, height=640)))
    hwnd = _hwnd(window)
    rect = top_level.window_rect(hwnd)
    window.toggle_full_screen()
    _turn(0.1)
    cover = top_level.window_rect(hwnd)
    top_level.command(hwnd, top_level.MINIMISE)
    _turn(0.1)
    assert window.state() == "minimised"
    top_level.command(hwnd, top_level.RESTORE)
    _turn(0.1)
    assert window.state() == "full screen" and top_level.window_rect(hwnd) == cover
    top_level.command(hwnd, top_level.MAXIMISE)
    _turn(0.1)
    assert window.state() == "maximised"
    top_level.command(hwnd, top_level.RESTORE)
    _turn(0.1)
    assert window.state() == "normal" and top_level.window_rect(hwnd) == rect
    window.toggle_full_screen()
    _turn(0.1)
    left, top, right, bottom = _monitor(window).work
    half = (left, top, (left + right) // 2, bottom)
    top_level.place(hwnd, half)
    _turn(0.1)
    assert window.state() == "normal" and top_level.window_rect(hwnd) == half
    edge = ((top + 300) << 16) | (left + 1)
    assert top_level.user32().SendMessageW(hwnd, 0x0084, 0, edge) == 10


def _another_monitor(monkeypatch, whole, *, scale=None) -> None:
    from smp.window import top_level

    monitor = top_level.Monitor(whole, (whole[0], whole[1], whole[2], whole[3] - 40))
    monkeypatch.setattr(top_level, "monitor_at", lambda _rect: monitor)
    if scale is not None:
        monkeypatch.setattr(top_level, "scale", lambda _hwnd: scale)


@windows_only
@pytest.mark.parametrize("what", ("another resolution", "another scale", "control: none"))
def test_in_full_screen_it_covers_what_its_monitor_has_become(opened, monkeypatch, what):
    from rendering.quick.device_geometry import compat_native_rect
    from smp.window import top_level

    window = opened(Store(full=_small("full screen", width=1000, height=640)))
    hwnd = _hwnd(window)
    before, whole = top_level.window_rect(hwnd), _monitor(window).whole
    if what == "another resolution":
        whole = (0, 0, 1280, 720)
        _another_monitor(monkeypatch, whole)
    elif what == "another scale":
        _another_monitor(monkeypatch, whole, scale=1.75 if top_level.scale(hwnd) != 1.75 else 1.25)
    window._on_screens()                                        # as Qt says it at every change of a monitor
    _turn(0.1)
    here = top_level.window_rect(hwnd)
    assert window.state() == "full screen"
    assert here == compat_native_rect(whole, top_level.desktop(), top_level.scale(hwnd)) and here != whole
    if what != "another scale":                                 # a scale may ask for the same overhang
        assert (here == before) is what.startswith("control")


@windows_only
def test_a_scale_that_changes_while_it_lives_leaves_its_picture_as_large_as_the_window(opened):
    """As Windows says it (WM_DPICHANGED), with the rectangle it proposes."""
    import ctypes
    from ctypes import wintypes

    from smp.window import top_level

    window = opened(Store(full=_small(width=1000, height=640)))
    hwnd, root = _hwnd(window), window.host.root
    left, top, right, bottom = top_level.window_rect(hwnd)
    proposed = wintypes.RECT(left, top, left + (right - left) * 5 // 4, top + (bottom - top) * 5 // 4)
    before = root.width()
    dpi = round(top_level.scale(hwnd) * 96 * 5 / 4)
    top_level.user32().SendMessageW(hwnd, 0x02E0, dpi << 16 | dpi, ctypes.addressof(proposed))
    _turn(0.2)
    size = window.window.size()
    assert (root.width(), root.height()) == (size.width(), size.height()) and window.state() == "normal"
    assert _client(hwnd) == top_level.window_rect(hwnd) == (left, top, proposed.right, proposed.bottom)
    assert root.width() != before                               # the control: the message did something


# ------------------------------------------------------------------------------------------------------- minimised

@windows_only
def test_minimised_is_what_windows_says_and_what_stands_in_it_keeps_its_size(opened):
    """Qt goes on calling such a window exposed (the control), though Windows has 237 x 39 pixels left of it. Its size Qt
    leaves alone, so what is laid out in it stays as it is."""
    window = opened()
    root, said = window.host.root, []
    size = root.width(), root.height()
    window.stateChanged.connect(said.append)
    window.minimise()
    _turn(0.2)
    assert window.state() == "minimised" and said == ["minimised"]
    assert window.window.isExposed()
    assert (root.width(), root.height()) == size
    window.come_forward()
    _turn(0.2)
    assert window.state() == "maximised" and said == ["minimised", "maximised"]
    assert (root.width(), root.height()) == size


@windows_only
@pytest.mark.parametrize("state", ("normal", "maximised", "full screen"))
def test_it_comes_forward_out_of_the_taskbar_as_it_was(opened, state):
    window = opened(Store(full=_small(state, width=1000, height=640)))
    window.minimise()
    _turn(0.1)
    assert window.state() == "minimised"                        # the control: it was away
    window.come_forward()
    _turn(0.1)
    assert window.state() == state


# --------------------------------------------------------------------------------------------- the bar and its buttons

def _buttons(window) -> dict:
    from smp.window.player_window import _items

    return {item.property("action"): item for item in _items(window.host.root) if item.objectName() == "titleBarButton"}


@windows_only
def test_the_buttons_do_what_they_say_and_the_maximise_button_outlives_what_it_does(opened):
    """The native frame holds the item of that button: a bar that made its buttons anew at each change lost it."""
    from smp.window import top_level

    window = opened(Store(full=_small(width=1000, height=640)))
    hwnd, buttons, asked = _hwnd(window), _buttons(window), []
    window.closeRequested.connect(lambda: asked.append("close"))

    def over_maximise() -> int:
        item = buttons["maximize"]
        middle = item.mapToScene(item.boundingRect().center())
        ratio, client = window.window.devicePixelRatio(), _client(hwnd)
        where = (round(client[1] + middle.y() * ratio) << 16) | (round(client[0] + middle.x() * ratio) & 0xFFFF)
        return top_level.user32().SendMessageW(hwnd, 0x0084, 0, where)

    assert over_maximise() == 9
    for _ in range(2):
        buttons["maximize"].clicked.emit()
        _turn(0.1)
        assert window.state() == "maximised" and buttons["maximize"].property("restores") and over_maximise() == 9
        buttons["maximize"].clicked.emit()
        _turn(0.1)
        assert window.state() == "normal" and not buttons["maximize"].property("restores") and over_maximise() == 9
    buttons["fullscreen"].clicked.emit()
    _turn(0.1)
    assert window.state() == "full screen" and buttons["fullscreen"].property("restores")
    buttons["maximize"].clicked.emit()
    _turn(0.1)
    assert window.state() == "maximised"
    buttons["minimize"].clicked.emit()
    _turn(0.1)
    assert window.state() == "minimised" and asked == []
    buttons["close"].clicked.emit()
    _turn()
    assert asked == ["close"]


def _client(hwnd: int):
    from tools import player_window_probe as probe

    return probe.client_rect(hwnd)


@windows_only
def test_a_press_on_the_bar_does_not_stay_down_after_the_move(opened, monkeypatch):
    """Windows takes the release for itself while it moves a window. Control: before the move the bar holds the press."""
    from PySide6.QtCore import QPoint, Qt
    from PySide6.QtTest import QTest

    from smp.window import top_level
    from smp.window.player_window import _items

    window = opened(Store(full=_small(width=1000, height=640)))
    hand, left, none = window.window, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier
    bar = next(item for item in _items(window.host.root) if item.metaObject().className().startswith("QQuickMouseArea"))
    moves, real = [], window.window.startSystemMove
    monkeypatch.setattr(window.window, "startSystemMove", lambda: moves.append(bar.property("pressed")) or real(),
                        raising=False)
    at = QPoint(300, 20)
    QTest.mouseClick(hand, left, none, at)
    assert moves == []                                          # a click alone moves nothing
    QTest.mousePress(hand, left, none, at)
    QTest.mouseMove(hand, at + QPoint(40, 0))
    assert moves == [True]
    top_level.user32().PostMessageW(_hwnd(window), 0x0202, 0, 0)        # the hand lets go inside Windows' loop
    _turn(1.2)
    assert not bar.property("pressed")
    _buttons(window)["maximize"].clicked.emit()
    _turn(0.1)
    assert window.state() == "maximised"


# ------------------------------------------------------------------------------------------------------- its place

def _ground(name="A", whole=(0, 0, 3840, 2160), bar=60, scale=1.5):
    from smp.window.place import Ground

    return Ground(name, whole, (whole[0], whole[1], whole[2], whole[3] - bar), scale)


@pytest.mark.parametrize("scale", (1.0, 1.25, 1.5, 1.75))
def test_a_place_is_the_same_rectangle_again_on_its_monitor_wherever_that_stands(scale):
    from smp.window.place import Place, place_on, rect_on

    ground = _ground(scale=scale)
    for rect in ((101, 57, 1433, 901), (0, 0, 1201, 801), (1999, 1101, 3840, 2100)):
        stored = place_on(ground, rect, "normal")._asdict()
        assert rect_on(ground, Place.read(stored), (320, 160)) == rect
        moved = _ground(whole=(-3840, 200, 0, 2360), scale=scale)
        assert rect_on(moved, Place.read(stored), (320, 160)) == (rect[0] - 3840, rect[1] + 200, rect[2] - 3840, rect[3] + 200)


def test_a_place_on_a_smaller_monitor_of_another_scale_is_whole_and_reachable():
    from smp.window.place import place_on, rect_on

    place = place_on(_ground(), (1800, 1200, 3800, 2090), "normal")
    small = _ground("B", (3840, 0, 5206, 768), 40, 1.0)
    left, top, right, bottom = rect_on(small, place, (320, 160))
    assert small.work[0] <= left < right <= small.work[2] and small.work[1] <= top < bottom <= small.work[3]
    assert (right - left, bottom - top) == (1333, 593)          # the size it had to the eye


def test_a_monitor_with_no_room_for_the_least_size_still_shows_all_of_it():
    from smp.window.place import place_on, rect_on

    tiny = _ground("B", (0, 0, 1366, 768), 40, 1.5)
    assert rect_on(tiny, place_on(_ground(), (1800, 1200, 3800, 2090), "normal"), (960, 600)) == tiny.work


@windows_only
def test_the_least_size_gives_way_to_a_monitor_that_is_smaller(opened, monkeypatch):
    """Maximised there it would hang over the edge with its buttons. Control: with room it holds."""
    window = opened(Store(full=_small(width=1000, height=640)))
    assert (window.window.minimumWidth(), window.window.minimumHeight()) == (960, 600)
    _another_monitor(monkeypatch, (0, 0, 1000, 700), scale=1.25)
    window._on_screens()
    _turn()
    assert (window.window.minimumWidth(), window.window.minimumHeight()) == (800, 528)


@pytest.mark.parametrize("stored", (None, 3, {}, {"monitor": "A", "x": 1, "y": 1, "width": 0, "height": 5, "state": "normal"},
                                    {"monitor": "A", "x": "a", "y": 1, "width": 5, "height": 5, "state": "normal"},
                                    {"monitor": "A", "x": 1, "y": float("nan"), "width": 5, "height": 5, "state": "normal"},
                                    {"monitor": "A", "x": 1, "y": 1, "width": 5, "height": 5, "state": "minimised"}))
def test_what_is_no_place_is_none(stored):
    from smp.window.place import Place

    assert Place.read(stored) is None
    assert Place.read({"monitor": "A", "x": 1, "y": 1, "width": 5, "height": 5, "state": "normal"})       # the control


@windows_only
def test_a_place_on_a_monitor_that_is_gone_comes_up_on_one_that_is_there(opened):
    from smp.window import top_level

    window = opened(Store(full=_small(monitor="serial:gone", x=90000, y=-7000, width=1000, height=640)))
    here, monitor = top_level.window_rect(_hwnd(window)), _monitor(window)
    assert monitor.work[0] <= here[0] < here[2] <= monitor.work[2]
    assert monitor.work[1] <= here[1] < here[3] <= monitor.work[3]


@windows_only
def test_a_maximised_window_taken_to_another_monitor_is_kept_there(opened, monkeypatch):
    """Windows maximises it there and leaves the rectangle beneath where it likes. Made up: a second monitor to the right."""
    from smp.window.windows_states import WindowsStates

    grounds = [_ground("A", (0, 0, 1920, 1080), 40, 1.0), _ground("B", (1920, 0, 3840, 1080), 40, 1.0)]
    store = Store(full=_small("maximised", width=1000, height=640))
    window = opened(store)
    monkeypatch.setattr(WindowsStates, "grounds", lambda self: grounds)
    for seen, name in (((1912, -8, 3848, 1048), "B"), ((-8, -8, 1928, 1048), "A")):         # the second is the control
        monkeypatch.setattr(WindowsStates, "standing", lambda self, seen=seen: ((300, 200, 1300, 840), "maximised", seen))
        window._remember()
        kept = store.view("full")
        assert (kept["monitor"], kept["state"], kept["x"], kept["width"]) == (name, "maximised", 300, 1000)


@windows_only
def test_it_is_kept_as_it_was_left_and_comes_up_so(opened):
    from smp.window import top_level

    store = Store()
    window = opened(store, view="small")
    hwnd, work = _hwnd(window), _monitor(window).work
    rect = (work[0] + 211, work[1] + 133, work[0] + 1411, work[1] + 833)
    top_level.place(hwnd, rect)
    _turn()
    window.end()
    _turn()
    again = opened(store, view="small")
    assert top_level.window_rect(_hwnd(again)) == rect and again.state() == "normal"
    again.toggle_full_screen()
    _turn(0.1)
    again.minimise()                                            # left in the taskbar: it comes up, as it was before that
    _turn(0.1)
    again.end()
    _turn()
    third = opened(store, view="small")
    assert third.state() == "full screen"
    third.toggle_full_screen()
    _turn(0.1)
    assert top_level.window_rect(_hwnd(third)) == rect


@windows_only
def test_small_and_full_each_have_their_own_place(opened):
    from smp.window import top_level

    store = Store(small=_small(), full=_small("maximised", width=1100, height=700))
    window = opened(store, view="small")
    small = top_level.window_rect(_hwnd(window))
    window.change_view("full")
    _turn(0.1)
    assert window.state() == "maximised" and window.window.minimumSize().width() == 960
    window.change_view("small")
    _turn(0.1)
    assert window.state() == "normal" and top_level.window_rect(_hwnd(window)) == small
    assert store.view("small")["state"] == "normal" and store.view("full")["state"] == "maximised"


@windows_only
def test_it_writes_its_place_once_when_it_has_come_to_rest_or_is_left_and_not_while_it_moves(opened, monkeypatch, qtbot):
    from smp.window import top_level
    from smp.window.player_window import PlayerWindow

    monkeypatch.setattr(PlayerWindow, "AT_REST_MS", 400)

    store = Store(small=_small())
    window = opened(store, view="small")
    hwnd, work = _hwnd(window), _monitor(window).work
    _turn()
    before = store.saves
    for step in range(1, 30):
        top_level.place(hwnd, (work[0] + 10 * step, work[1] + 50, work[0] + 1000 + 10 * step, work[1] + 650))
        _turn(0)
    _turn()
    assert store.saves == before
    qtbot.waitUntil(lambda: store.saves > before, timeout=5000)
    _turn(0.6)
    assert store.saves == before + 1 and not window._at_rest.isActive()
    kept = store.view("small")
    top_level.place(hwnd, (work[0] + 20, work[1] + 50, work[0] + 1020, work[1] + 650))
    _turn()
    window.window.isActive = lambda: False
    window._on_active()
    assert store.saves == before + 2 and store.view("small") != kept and not window._at_rest.isActive()


# ------------------------------------------------------------------------------------------------------- its end

@windows_only
def test_it_ends_from_the_event_loop_and_leaves_nothing(opened, native_core):
    import gc
    import weakref

    from PySide6.QtCore import QCoreApplication, QEvent
    from smp.window import top_level

    frames = native_core.module.window_frames_live()
    window = opened()
    hwnd, closed = _hwnd(window), []
    assert native_core.module.window_frames_live() == frames + 1
    window.closeRequested.connect(lambda: closed.append(1))
    top_level.user32().SendMessageW(hwnd, 0x0010, 0, 0)         # Alt+F4, the taskbar
    _turn()
    assert closed == [1] and top_level.user32().IsWindow(hwnd)  # the control: a close alone ends nothing
    shell = weakref.ref(window.host)
    window.end()
    window.end()
    assert top_level.user32().IsWindow(hwnd)                    # not in the call itself
    window.host = None
    _turn()
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    _turn()
    gc.collect()
    assert not top_level.user32().IsWindow(hwnd) and native_core.module.window_frames_live() == frames
    assert shell() is None


@windows_only
def test_a_window_that_cannot_be_built_leaves_nothing_either(qt_app, native_core, monkeypatch):
    from PySide6.QtCore import QCoreApplication, QEvent
    from PySide6.QtGui import QGuiApplication

    from smp.window import player_window

    made, real = [], player_window.PlayerShell.build
    monkeypatch.setattr(player_window.PlayerShell, "build",
                        lambda *args: made.append(real(*args)) or made[-1])
    monkeypatch.setattr(player_window.PlayerWindow, "_make_states", lambda self, core: 1 / 0)
    windows, ended = len(QGuiApplication.topLevelWindows()), []
    with pytest.raises(ZeroDivisionError):
        player_window.PlayerWindow(Store())
    made[0].engine.destroyed.connect(lambda: ended.append(1))
    assert len(QGuiApplication.topLevelWindows()) == windows + 1                                # the control: it was there
    _turn()
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    assert len(QGuiApplication.topLevelWindows()) == windows and ended == [1]


@pytest.mark.parametrize("loads", (True, False), ids=("control: the player's window", "the Studio's"))
def test_what_the_studio_shares_with_it_loads_nothing_of_the_player(loads):
    code = ("import sys\nimport ui.window_life, ui.quick_shell, ui.studio.surface, ui.studio.appearance.surface\n"
            + ("import smp.window.player_window\n" if loads else "")
            + "print([name for name in sys.modules if name == 'smp' or name.startswith('smp.')])")
    done = subprocess.run([sys.executable, "-c", code], cwd=ROOT, capture_output=True, text=True,
                          creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    assert done.returncode == 0, done.stderr
    assert (done.stdout.strip() != "[]") is loads


# ------------------------------------------------------------------------------------------------- where Qt keeps them

def test_the_states_that_qt_keeps_are_the_same_ones(qt_app, native_core):
    """Linux's half (``qt_states.py``), on this system's Qt: the same orders, and the way back from each."""
    from PySide6.QtCore import QMetaObject, Qt
    from PySide6.QtQuick import QQuickWindow

    from smp.window.qt_states import QtStates
    from tests._invisible_windows import keep_off_screen

    window = QQuickWindow()
    window.setFlags(Qt.WindowType.Window | Qt.WindowType.FramelessWindowHint)
    keep_off_screen(window)
    states = QtStates(window)
    try:
        states.before_the_show((200, 150, 900, 600), "normal")
        window.show()
        states.shown((200, 150, 900, 600), "normal")
        _turn(0.1)
        assert states.state() == "normal" and states.standing()[:2] == ((200, 150, 900, 600), "normal")
        for order, state in ((states.toggle_maximised, "maximised"), (states.toggle_full_screen, "full screen"),
                             (states.minimise, "minimised")):
            order()
            _turn(0.1)
            states.settle()
            assert states.state() == state
        assert states.standing()[:2] == ((200, 150, 900, 600), "full screen")
        states.come_forward()
        _turn(0.1)
        states.settle()
        assert states.state() == "full screen"
        states.toggle_full_screen()
        _turn(0.1)
        assert states.state() == "maximised"
        states.toggle_maximised()
        _turn(0.1)
        assert states.state() == "normal" and states.standing()[0] == (200, 150, 900, 600)
    finally:
        QMetaObject.invokeMethod(window, "hide", Qt.ConnectionType.QueuedConnection)
        window.deleteLater()
        _turn()
