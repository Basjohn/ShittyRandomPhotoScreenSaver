"""The frame of a window with a title bar of our own (``native/core/src/window_frame.cpp``): what Windows is told of its
client area and of what lies under the pointer, what the maximise button hears, and that Qt's scene knows a new size
before the next frame. On real windows of the tests' own desktop; nothing here needs a hand."""
from __future__ import annotations

import itertools
import json
import subprocess
import sys
import time
from pathlib import Path

import pytest

pytestmark = pytest.mark.skipif(sys.platform != "win32", reason="Windows' own frame")

GRIP, CORNER = 5.0, 14.0
LEFT, TOP, RIGHT, BOTTOM = 1, 2, 4, 8
#: The button as the title bar's own is: it says what it was told.
SCENE = """
import QtQuick
Rectangle {
    anchors.fill: parent; color: "#204060"
    Item { objectName: "maximise"; x: 300; y: 10; width: 46; height: 30
           property bool over: false; property bool held: false; property int clicks: 0
           property int overs: 0; onOverChanged: if (over) overs += 1
           property int helds: 0; onHeldChanged: if (held) helds += 1
           signal clicked(); onClicked: clicks += 1 }
}"""


@pytest.fixture(scope="module")
def core(qapp):
    from rendering.quick import bootstrap

    found = bootstrap.native_core()
    if found is None:
        pytest.skip("no native core in this checkout")
    return found


# ------------------------------------------------------------------------------------------- the arithmetic

def _desktops():
    """(monitor, desktop) for a monitor beside, above, below and amid others, and alone."""
    for width, height in ((1920, 1080), (2560, 1440), (3840, 2160), (1366, 768)):
        for around in itertools.product((0, 1), repeat=4):
            left, top, right, bottom = (side * 1000 for side in around)
            yield (0, 0, width, height), (-left, -top, width + right, height + bottom)


def test_a_maximised_window_never_covers_its_monitor_exactly_and_never_enters_a_neighbour(core):
    """R-63: exact cover is what Windows promotes. Control: the same search finds the plain rule, the work area alone."""
    def faults(client_of) -> list:
        found = []
        for (monitor, desktop), ratio in itertools.product(_desktops(), (1.0, 1.25, 1.5, 1.75, 2.0)):
            hung = round(8 * ratio)
            window = (monitor[0] - hung, monitor[1] - hung, monitor[2] + hung, monitor[3] + hung)
            client = client_of(window, monitor, monitor, desktop, 0, ratio)
            over = [monitor[0] - client[0], monitor[1] - client[1], client[2] - monitor[2], client[3] - monitor[3]]
            shared = [desktop[0] < monitor[0], desktop[1] < monitor[1], desktop[2] > monitor[2], desktop[3] > monitor[3]]
            crosses = any(past > 0 and neighbour for past, neighbour in zip(over, shared)) and not all(shared)
            if client == monitor or min(over) < 0 or crosses or max(over) > hung:
                found.append((monitor, desktop, ratio, client))
        return found

    assert faults(core.module.window_frame_client) == []
    assert faults(lambda _window, work, *_rest: work)


def test_the_overhang_is_the_displays_own(core):
    """One rule for a whole number of logical pixels in C++ and in Python (``compat_native_rect``)."""
    from rendering.quick.device_geometry import overscan_amount

    for height, ratio in itertools.product((1080, 1200, 1440, 2160, 768), (1.0, 1.25, 1.5, 2.0)):
        monitor, hung = (0, 0, 2000, height), 200
        window = (-hung, -hung, 2000 + hung, height + hung)
        client = core.module.window_frame_client(window, monitor, monitor, monitor, 0, ratio)
        assert client == (0, -overscan_amount(height, ratio), 2000, height)


@pytest.mark.parametrize("bar", (LEFT, TOP, RIGHT, BOTTOM))
def test_a_taskbar_that_hides_itself_can_still_be_reached(core, bar):
    monitor = (0, 0, 2560, 1440)
    client = core.module.window_frame_client((-12, -12, 2572, 1452), monitor, monitor, monitor, bar, 1.5)
    free = [client[0] - monitor[0], client[1] - monitor[1], monitor[2] - client[2], monitor[3] - client[3]]
    at = (LEFT, TOP, RIGHT, BOTTOM).index(bar)
    assert free[at] > 0 and [value for place, value in enumerate(free) if place != at] == [0, 0, 0]
    assert core.module.window_frame_client((-12, -12, 2572, 1452), monitor, monitor, monitor, 0, 1.5)[at] != client[at]


def test_over_a_taskbar_that_stands_the_client_area_is_the_work_area(core):
    monitor, work = (2560, 0, 6400, 2160), (2560, 0, 6400, 2088)
    client = core.module.window_frame_client((2548, -12, 6412, 2100), work, monitor, (0, 0, 6400, 2160), 0, 1.5)
    assert client == work


def test_what_lies_under_the_pointer(core):
    client, button = (100, 100, 900, 700), (700, 100, 760, 140)

    def said(x: int, y: int, *, sizable: bool = True) -> int:
        return core.module.window_frame_hit(client, button, 5, 14, sizable, x, y)

    assert [said(*at) for at in ((100, 100), (110, 100), (100, 110), (899, 100), (100, 699), (899, 699))] == [
        13, 13, 13, 14, 16, 17]
    assert [said(*at) for at in ((100, 400), (899, 400), (400, 100), (400, 699))] == [10, 11, 12, 15]
    assert said(110, 110) == 1                          # a corner takes nothing of what lies inside the window
    assert said(730, 120) == 9 and said(730, 102) == 12 and said(400, 120) == said(400, 400) == 1
    # Maximised or in full screen nothing sizes it, and the button reaches the very edge.
    assert [said(*at, sizable=False) for at in ((100, 100), (899, 400), (730, 102))] == [1, 1, 9]


# --------------------------------------------------------------------------------------------- a real window

@pytest.fixture
def framed(qtbot, core):
    """(a shown window of ours with Windows' real styles, its frame or None, its hwnd); ended by the event loop."""
    from PySide6.QtCore import QCoreApplication, QEvent, QMetaObject, Qt, QUrl
    from PySide6.QtQml import QQmlComponent, QQmlEngine
    from PySide6.QtQuick import QQuickWindow

    from smp.window import top_level
    from rendering.quick import bootstrap

    import shiboken6

    made = []

    def build(*, framed: bool = True):
        window = QQuickWindow()
        window.setFlags(Qt.WindowType.Window | Qt.WindowType.FramelessWindowHint)
        bootstrap.host_quick_window(window)
        engine = QQmlEngine()
        component = QQmlComponent(engine)
        component.setData(SCENE.encode(), QUrl())
        item = component.create()
        item.setParent(window.contentItem())
        item.setParentItem(window.contentItem())
        hwnd = int(window.winId())
        frame = core.window_frame(window, grip=GRIP, corner=CORNER) if framed else None
        top_level.give_real_styles(hwnd)
        top_level.place(hwnd, (150, 150, 1050, 750))
        window.setProperty("_q_showWithoutActivating", True)
        window.show()
        qtbot.waitUntil(window.isExposed, timeout=15000)
        made.append((window, engine, item))
        return window, frame, hwnd

    yield build
    for window, engine, _item in made:
        if shiboken6.isValid(window):
            QMetaObject.invokeMethod(window, "hide", Qt.ConnectionType.QueuedConnection)
            window.deleteLater()
        engine.deleteLater()
    made.clear()
    QCoreApplication.processEvents()
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)


def _send(hwnd: int, message: int, wparam: int = 0, lparam: int = 0) -> int:
    from tools.player_window_probe import USER32

    return USER32.SendMessageW(hwnd, message, wparam, lparam)


def _at(x: int, y: int) -> int:
    return ((y & 0xFFFF) << 16) | (x & 0xFFFF)


def test_the_client_area_is_the_whole_window_and_maximised_the_work_area(framed, qtbot):
    from tools import player_window_probe as probe

    _window, _frame, hwnd = framed()
    assert probe.client_rect(hwnd) == probe.window_rect(hwnd) == (150, 150, 1050, 750)
    _send(hwnd, probe.WM_SYSCOMMAND, probe.SC_MAXIMIZE)
    monitor, work = probe.monitor_rects(hwnd)
    assert probe.USER32.IsZoomed(hwnd)
    client = probe.client_rect(hwnd)
    assert client == work if work != monitor else client != monitor
    _send(hwnd, probe.WM_SYSCOMMAND, probe.SC_RESTORE)
    assert probe.client_rect(hwnd) == (150, 150, 1050, 750)
    _other, _none, plain = framed(framed=False)                 # the control: maximised without us it hangs over
    _send(plain, probe.WM_SYSCOMMAND, probe.SC_MAXIMIZE)
    assert probe.USER32.IsZoomed(plain) and probe.client_rect(plain) not in (work, client)


def test_the_maximise_button_is_told_what_windows_keeps_from_it(framed, qtbot):
    from PySide6.QtQuick import QQuickItem

    from tools import player_window_probe as probe

    window, frame, hwnd = framed()
    button = window.contentItem().findChild(QQuickItem, "maximise")
    ratio = window.devicePixelRatio()
    there = _at(150 + round(323 * ratio), 150 + round(25 * ratio))
    assert _send(hwnd, probe.WM_NCHITTEST, 0, there) == 1                     # nobody said yet which item it is
    assert frame.set_maximise_button(button)
    assert _send(hwnd, probe.WM_NCHITTEST, 0, there) == 9
    # No pointer is on the tests' desktop, so Windows says that it left right behind each message that puts it on the
    # button: what the item was told is counted, and a click is a press and a release with no turn of the loop between.
    _send(hwnd, 0x00A0, 9, there)
    qtbot.waitUntil(lambda: button.property("overs") == 1, timeout=2000)
    _send(hwnd, 0x00A1, 9, there)
    qtbot.waitUntil(lambda: button.property("helds") == 1 and not button.property("held"), timeout=2000)
    assert button.property("clicks") == 0
    _send(hwnd, 0x00A1, 9, there)
    _send(hwnd, 0x00A2, 9, there)
    qtbot.waitUntil(lambda: button.property("clicks") == 1, timeout=2000)
    assert not button.property("held") and not probe.USER32.IsZoomed(hwnd)    # the item decides what a click does
    _send(hwnd, 0x00A1, 9, there)
    _send(hwnd, 0x02A2)                                                       # the pointer left with the button down
    _send(hwnd, 0x00A2, 9, there)
    qtbot.waitUntil(lambda: not button.property("held"), timeout=2000)
    assert button.property("clicks") == 1
    button.setVisible(False)                                                  # the control: no button, no such answer
    assert _send(hwnd, probe.WM_NCHITTEST, 0, there) == 1
    frame.set_sizable(False)
    assert _send(hwnd, probe.WM_NCHITTEST, 0, _at(151, 151)) == 1


def test_the_scene_knows_a_new_size_before_the_next_frame(framed):
    """A frame that was asked for before the change came first, laid out for the old size: 99 of 200 (the control)."""
    from PySide6.QtCore import QCoreApplication

    from smp.window import top_level

    def late(with_frame: bool) -> tuple[int, int, int]:
        window, _frame, hwnd = framed(framed=with_frame)
        frames, resized = [], []
        window.afterAnimating.connect(lambda: frames.append(window.size() != window.contentItem().size().toSize()))
        window.widthChanged.connect(resized.append)
        for number in range(1, 41):
            window.requestUpdate()
            top_level.place(hwnd, (150, 150, 1050 + 6 * number, 750 + 3 * number))
            end = time.perf_counter() + 0.011
            while time.perf_counter() < end:
                QCoreApplication.processEvents()
        return sum(frames), len(frames), len(resized)

    behind, drawn, told = late(True)
    assert behind == 0 and drawn >= 40 and told == 40                         # and each size is told once
    assert late(False)[0] > 0


def test_a_window_sized_again_by_who_hears_of_it_is_told_each_size_once_and_in_order():
    """Hundreds of sizes in a process of its own, which then ends in order. Qt deletes an event it takes out of its queue:
    telling it afterwards read freed memory (2 January 2027). Seen to fail: that order, with the second delete the C++ had,
    ends the process with 0xC0000374 every time; only read, it told a width of -6619239 or lost a size in two runs of
    three."""
    done = subprocess.run([sys.executable, str(Path(__file__).with_name("_sizes_told_child.py"))], capture_output=True,
                          text=True, timeout=120, creationflags=subprocess.CREATE_NO_WINDOW)
    assert done.returncode == 0, (done.returncode, done.stderr[-2000:])
    said = json.loads(done.stdout.strip().splitlines()[-1])
    assert said["told"] == said["asked"] and len(said["asked"]) >= 500
    assert said["deepest"] <= 2                     # one size inside another only where Qt's own turn told the outer one
    # One who sizes it every time is not waited for: the call comes back and the rest waits for Qt's own turn.
    assert 0 < said["told_within_one_call"] < said["asked_in_all_by_that_one"] == said["told_in_all_to_that_one"]


@pytest.mark.parametrize("first", ("window", "frame"))
def test_whichever_ends_first_leaves_nothing_behind(framed, core, qtbot, first):
    from PySide6.QtCore import QCoreApplication, QEvent, QMetaObject, Qt

    from tools import player_window_probe as probe

    before = core.module.window_frames_live()
    window, frame, hwnd = framed()
    assert core.module.window_frames_live() == before + 1
    if first == "frame":
        assert frame.detach() and not frame.detach()
        assert _send(hwnd, probe.WM_NCHITTEST, 0, _at(600, 152)) != 12 and window.isVisible()
    QMetaObject.invokeMethod(window, "hide", Qt.ConnectionType.QueuedConnection)
    window.deleteLater()
    QCoreApplication.processEvents()
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    assert not probe.USER32.IsWindow(hwnd)
    assert core.module.window_frames_live() == before
    assert not frame.set_sizable(True) and not frame.set_maximise_button(None) and not frame.detach()


def test_a_window_without_a_native_one_or_with_a_frame_is_refused(framed, core):
    from PySide6.QtGui import QWindow

    with pytest.raises(RuntimeError):
        core.window_frame(QWindow(), grip=GRIP, corner=CORNER)
    window, _frame, _hwnd = framed()
    with pytest.raises(RuntimeError):
        core.window_frame(window, grip=GRIP, corner=CORNER)


def test_the_windows_pixels_go_with_its_ratio(framed, core, qtbot):
    """Taken to a monitor of another scale a window can keep its logical size: the pixels read at the old ratio are not its
    own any more, until the item has met the new ones."""
    import ctypes

    import PySide6
    import shiboken6
    from PySide6.QtCore import QCoreApplication
    from PySide6.QtGui import QGuiApplication

    from smp.window import top_level
    from rendering.quick import bootstrap

    gui = ctypes.WinDLL(str(Path(PySide6.__file__).parent / "Qt6Gui.dll"))
    factor = gui["?setScreenFactor@QHighDpiScaling@@SAXPEAVQScreen@@N@Z"]
    tell = gui["??$handleWindowDevicePixelRatioChanged@USynchronousDelivery@QWindowSystemInterface@@@"
               "QWindowSystemInterface@@SAXPEAVQWindow@@@Z"]
    factor.restype, factor.argtypes = None, [ctypes.c_void_p, ctypes.c_double]
    tell.restype, tell.argtypes = None, [ctypes.c_void_p]
    screen = QGuiApplication.primaryScreen()
    pointer, scale = shiboken6.getCppPointer(screen)[0], screen.devicePixelRatio()
    window, _frame, hwnd = framed()

    def rescale(ratio: float) -> None:
        factor(pointer, ratio)
        tell(shiboken6.getCppPointer(window)[0])

    composite = bootstrap.native_core().composite(window.contentItem())
    composite.update()
    qtbot.waitUntil(lambda: composite.window_pixels() is not None, timeout=5000)
    logical = window.size()
    other = 2.0 if scale != 2.0 else 1.0
    try:
        rescale(other)
        size = round(logical.width() * other), round(logical.height() * other)
        top_level.place(hwnd, (150, 150, 150 + size[0], 150 + size[1]))
        assert window.size() == logical and window.devicePixelRatio() == pytest.approx(other)
        assert composite.window_pixels() is None
        composite.update()
        qtbot.waitUntil(lambda: composite.window_pixels() == size, timeout=5000)
    finally:
        rescale(scale)
        composite.destroy()
        QCoreApplication.processEvents()
