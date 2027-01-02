"""Injected Win32 and Python window seams only: no QApplication, HWND or application launch."""
import ctypes
import sys
from types import ModuleType, SimpleNamespace

import pytest

from tests._invisible_windows import keep_off_screen
from tools import hidden_window_region as regions


class Function:
    def __init__(self, answer, calls, name):
        self.answer, self.calls, self.name = answer, calls, name

    def __call__(self, *args):
        self.calls.append((self.name, args))
        if isinstance(self.answer, BaseException):
            raise self.answer
        return self.answer


def fake_apis(monkeypatch, *, create=0x123456789AB, assign=1, delete=1):
    calls = []
    user = SimpleNamespace(SetWindowRgn=Function(assign, calls, "assign"))
    gdi = SimpleNamespace(CreateRectRgn=Function(create, calls, "create"),
                          DeleteObject=Function(delete, calls, "delete"))
    monkeypatch.setattr(regions, "_apis", lambda: (user, gdi))
    monkeypatch.setattr(ctypes, "get_last_error", lambda: 5, raising=False)
    return calls


def test_assignment_transfers_full_width_region_to_windows_without_deleting(monkeypatch):
    calls = fake_apis(monkeypatch)
    hwnd = 0xABCDEF12345
    regions.set_empty_region(hwnd)
    assert calls == [("create", (0, 0, 0, 0)), ("assign", (hwnd, 0x123456789AB, False))]


@pytest.mark.parametrize("create,assign,delete,message,operations", [
    (0, 1, 1, "CreateRectRgn failed", ["create"]),
    (42, 0, 1, "SetWindowRgn failed", ["create", "assign", "delete"]),
    (42, 0, 0, "DeleteObject failed", ["create", "assign", "delete"]),
    (42, RuntimeError("injected assignment exception"), 1, "injected assignment exception",
     ["create", "assign"]),
])
def test_creation_assignment_and_cleanup_failures_raise_with_owned_region_released(
        monkeypatch, create, assign, delete, message, operations):
    calls = fake_apis(monkeypatch, create=create, assign=assign, delete=delete)
    with pytest.raises((OSError, RuntimeError), match=message):
        regions.set_empty_region(123)
    assert [name for name, _args in calls] == operations
    if "delete" in operations:
        assert calls[-1] == ("delete", (42,))


def test_interrupted_assignment_preserves_exception_and_ambiguous_ownership(monkeypatch):
    interrupted = KeyboardInterrupt("native call may already have transferred ownership")
    calls = fake_apis(monkeypatch, assign=interrupted)
    with pytest.raises(KeyboardInterrupt) as caught:
        regions.set_empty_region(123)
    assert caught.value is interrupted
    assert [name for name, _ in calls] == ["create", "assign"]


def test_null_hwnd_refuses_before_creating_a_region(monkeypatch):
    calls = fake_apis(monkeypatch)
    with pytest.raises(RuntimeError, match="without a native handle"):
        regions.set_empty_region(0)
    assert calls == []


def test_win32_functions_declare_pointer_width_handles(monkeypatch):
    calls = []
    user = SimpleNamespace(SetWindowRgn=Function(1, calls, "assign"), GetWindowRgn=Function(1, calls, "ask"))
    gdi = SimpleNamespace(CreateRectRgn=Function(42, calls, "create"),
                          DeleteObject=Function(1, calls, "delete"))
    regions._apis.cache_clear()
    monkeypatch.setattr(regions.sys, "platform", "win32")
    monkeypatch.setattr(ctypes, "WinDLL", lambda name, **kw: user if name == "user32" else gdi, raising=False)
    try:
        assert regions._apis() == (user, gdi)
        assert ctypes.sizeof(gdi.CreateRectRgn.restype) == ctypes.sizeof(ctypes.c_void_p)
        assert all(ctypes.sizeof(t) == ctypes.sizeof(ctypes.c_void_p) for t in user.SetWindowRgn.argtypes[:2])
        assert ctypes.sizeof(gdi.DeleteObject.argtypes[0]) == ctypes.sizeof(ctypes.c_void_p)
    finally:
        regions._apis.cache_clear()


@pytest.mark.parametrize("answers, said, asked", [((1,), 1, 1), ((0, 1), 1, 2), ((0, 0, 1), 0, 2), ((2,), 2, 1)],
                         ids=("empty", "a question that failed once", "no region", "some of it shows"))
def test_a_region_counts_as_gone_only_when_windows_says_so_twice(monkeypatch, answers, said, asked):
    calls, left = fake_apis(monkeypatch), iter(answers)
    user, _gdi = regions._apis()
    user.GetWindowRgn = lambda _hwnd, region: calls.append(("ask", region)) or next(left)
    assert regions.region_of(123)[0] == said
    assert [name for name, _ in calls] == ["create", "ask", "delete"] * asked


def module(monkeypatch, name, **attributes):
    value = ModuleType(name)
    value.__dict__.update(attributes)
    monkeypatch.setitem(sys.modules, name, value)
    return value


def fake_windows(monkeypatch):
    calls = []
    qt = SimpleNamespace(WindowType=SimpleNamespace(WindowStaysOnTopHint=1, Tool=2, WindowDoesNotAcceptFocus=4))
    module(monkeypatch, "PySide6.QtCore", Qt=qt, QObject=type("QObject", (), {}), QEvent=SimpleNamespace())
    module(monkeypatch, "PySide6.QtWidgets", QApplication=SimpleNamespace())

    class Window:
        def __init__(self, index=1):
            self.screen_index = index

        def setFlags(self, flags):
            calls.append(("flags", flags))

        def flags(self):
            return 0

        def winId(self):
            return 123

        def setWindowOpacity(self, _opacity):                    # keep_off_screen's route: a fake has no pixels
            pass

        def setWindowFlag(self, *_args):
            pass

        def _queue_meta_call(self, method):
            calls.append(("queued", method))

        def show_on_screen(self):
            calls.append(("placed", self.screen_index))
            self._queue_meta_call("show")

        def set_settings_session_lowered(self, value):
            return value

    quick_window = module(monkeypatch, "rendering.quick.window", QuickDisplayWindow=Window)
    state = module(monkeypatch, "rendering.quick.state", QuickWindowPolicy=type("Policy", (), {"flags": lambda self: 0}))
    module(monkeypatch, "rendering.quick", window=quick_window, state=state)
    return Window, calls


@pytest.mark.parametrize("failure", ["create", "assign", "null"])
def test_display_region_failure_prevents_queued_show_after_placement(monkeypatch, failure):
    # Import before injecting the fake Qt modules: no QApplication is constructed by either tool import.
    from tools import visualizer_live_check as live

    Window, calls = fake_windows(monkeypatch)
    api_calls = fake_apis(monkeypatch, create=0 if failure == "create" else 42,
                         assign=0 if failure == "assign" else 1)
    live.install_invisible_windows({1})
    window = Window()
    keep_off_screen(window)
    if failure == "null":
        window.winId = lambda: 0
    with pytest.raises((OSError, RuntimeError)):
        window.show_on_screen()
    assert ("placed", 1) in calls and not any(name == "queued" for name, _ in calls)
    assert [name for name, _ in api_calls] == ([] if failure == "null" else
                                           ["create"] if failure == "create" else ["create", "assign", "delete"])


def test_display_success_guards_queue_and_leaves_unselected_displays_and_hide_untouched(monkeypatch):
    from tools import visualizer_live_check as live

    Window, calls = fake_windows(monkeypatch)
    api_calls = fake_apis(monkeypatch)
    live.install_invisible_windows({1})
    window = Window()
    keep_off_screen(window)
    window.show_on_screen()
    assert calls[-2:] == [("placed", 1), ("queued", "show")]
    assert [name for name, _ in api_calls] == ["create", "assign"]
    api_calls.clear()
    keep_off_screen(Window(0)).show_on_screen()
    window._queue_meta_call("hide")
    assert api_calls == [] and calls[-1] == ("queued", "hide")


def test_no_window_of_a_hidden_run_can_take_the_focus(monkeypatch):
    """While Display 1 is off these runs go on the operator's own display (their word, 28 Dec): the product's windows,
    which do take the focus, refuse it there, and stay below what the operator works in."""
    from PySide6.QtCore import Qt

    from rendering.quick import state, window
    from tools import visualizer_live_check as live

    monkeypatch.setattr(state.QuickWindowPolicy, "flags", state.QuickWindowPolicy.flags)
    monkeypatch.setattr(window.QuickDisplayWindow, "_queue_meta_call", window.QuickDisplayWindow._queue_meta_call)
    policy = state.QuickWindowPolicy()
    refuses, above = Qt.WindowType.WindowDoesNotAcceptFocus, Qt.WindowType.WindowStaysOnTopHint
    assert policy.accepts_focus and not policy.flags() & refuses and policy.flags() & above
    live.install_invisible_windows()
    assert policy.flags() & refuses and not policy.flags() & above


def fake_dialogs(monkeypatch):
    Window, calls = fake_windows(monkeypatch)

    class Dialog:
        def isVisible(self):
            return False

        def setWindowFlag(self, flag, enabled):
            calls.append(("dialog_flag", enabled))

        def winId(self):
            return 123

        def setVisible(self, visible):
            calls.append(("dialog_show", visible))

        def showEvent(self, event):
            pass

        def closeEvent(self, event):
            pass

    class Surface:
        def __init__(self):
            self.window = SimpleNamespace(setFlag=lambda *args: calls.append(("surface_flag", True)),
                                          winId=lambda: 456)

        def show(self):
            calls.append(("surface_show", True))

    handlers = SimpleNamespace(_settings_dialog_class=lambda: Dialog)
    module(monkeypatch, "engine", engine_handlers=handlers)
    module(monkeypatch, "ui.styled_popup", StyledPopup=type("Popup", (), {"exec": lambda self: 0}))
    module(monkeypatch, "ui.studio.surface", StudioWindowSurface=Surface)
    return Dialog, Surface, calls


@pytest.mark.parametrize("target", ["settings", "studio", "settings_session"])
@pytest.mark.parametrize("failure", ["create", "assign", "null", None])
def test_settings_and_studio_admit_only_after_region_assignment(monkeypatch, target, failure):
    from tools import studio_harness
    from tools.live_check_settings_session import SettingsSessionDriver

    Dialog, Surface, calls = fake_dialogs(monkeypatch)
    api_calls = fake_apis(monkeypatch, create=0 if failure == "create" else 42,
                         assign=0 if failure == "assign" else 1)
    if target == "settings_session":
        driver = SettingsSessionDriver.__new__(SettingsSessionDriver)
        driver._installed = False
        driver._place_before_show = lambda *args: calls.append(("placed", target))
        driver.install_dialog_patches(Dialog, Surface)
    else:
        driver = studio_harness.StudioSessionDriver.__new__(studio_harness.StudioSessionDriver)
        driver.hidden = True
        driver._place = lambda *args: calls.append(("placed", target))
        driver.event = lambda *args, **kwargs: None
        driver._patch_windows()
    if target == "studio":
        subject = Surface()
        if failure == "null":
            subject.window.winId = lambda: 0
        show = subject.show
    else:
        subject = Dialog()
        if failure == "null":
            subject.winId = lambda: 0
        show = lambda: subject.setVisible(True)
    if failure:
        with pytest.raises((OSError, RuntimeError)):
            show()
        assert not any(name in ("dialog_show", "surface_show") for name, _ in calls)
    else:
        show()
        assert calls[-1] == ("surface_show" if target == "studio" else "dialog_show", True)
    expected = ([] if failure == "null" else ["create"] if failure == "create" else
                ["create", "assign", "delete"] if failure == "assign" else ["create", "assign"])
    assert [name for name, _ in api_calls] == expected
