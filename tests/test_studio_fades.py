"""The Studio's fades (Docs/Reference/Visualizer_Studio.md section 4, "Studio fades"; plan step 7 rung 3).

Two halves. The controller's half runs on the real controller, presence and Settings link with recording stand-in
surfaces (``tests/test_studio_content_ready_reveal.py``'s): Settings is concealed, the old window retired and
``presented`` emitted only when the fade-in ends; the user's closes fade out, the other exits cut. The window's half
(native core) runs the production ``StudioWindowSurface`` on the real SettingsDialog with
``test_studio_exit_single_transition.py``'s recorder: its ``show()`` runs for real with the window's own show, raise
and activation recorded instead of made (nothing is ever on screen), and the DWM calls are recorded.
"""
from __future__ import annotations

import logging
import sys
import time

import pytest
from PySide6.QtCore import QCoreApplication, QEvent, Signal

from tests.test_studio_content_ready_reveal import (  # noqa: F401 (fixtures)
    FIRST, SECOND, StandInSurface, _live_lines, _turn, settings_side,
)
from tests.test_studio_exit_every_mode import light_adapter
from tests.test_studio_exit_single_transition import FORWARD
from tests.test_studio_exit_single_transition import (  # noqa: F401 (fixtures)
    MODE, ExitRecord, _record_settings, no_gl_checks, popups, recorded, settings_dialog, single_transition_problems,
)


def _wait_until(condition, seconds: float = 5.0) -> None:
    deadline = time.monotonic() + seconds
    while not condition() and time.monotonic() < deadline:
        QCoreApplication.processEvents()
        time.sleep(0.005)


# ---------------------------------------------------------------------------------------- the controller's half

class FadingStandIn(StandInSurface):
    """A surface with Fade on: its reveal starts a fade-in that ends when the test says (``end_fade``)."""

    faded = Signal()

    def __init__(self, *args, **kwargs) -> None:
        super().__init__(*args, **kwargs)
        self.fades = True
        self.fading_in = False

    def reveal(self, *, force: bool = False) -> None:
        if self.retired:
            return
        self.fading_in = not force
        super().reveal(force=force)

    def end_fade(self) -> None:
        self.fading_in = False
        self._note("faded in")
        self.faded.emit()

    def fade_out_and_retire(self) -> None:
        self._note("fading out")
        self.retire()


def _open_fading(tab):
    from ui.studio.settings_link import open_mode_studio
    log: list = []
    made: list = []

    def factory(_controller):
        made.append(FadingStandIn(len(made) + 1, log, awaits=True))
        return made[-1]

    controller = open_mode_studio(tab, FIRST, adapter=light_adapter(FIRST), surface_factory=factory)
    return controller, made, log


def _live(made, index: int) -> None:
    made[index].presented.emit()
    made[index].viewport.rendered.emit(1)
    _turn()


def test_settings_is_concealed_only_when_the_fade_in_ends(settings_side, caplog):
    tab, native = settings_side
    caplog.set_level(logging.INFO)
    controller, made, _log = _open_fading(tab)
    seen: list = []
    controller.presented.connect(lambda: seen.append("presented"))
    _live(made, 0)
    assert controller.revealed and not controller.presence.concealed and seen == [] and native == []
    made[0].end_fade()
    assert controller.presence.concealed and seen == ["presented"] and native == [("show", 0)]
    shown = [r.getMessage() for r in caplog.records if r.getMessage().startswith("[STUDIO] shown in full")]
    assert len(shown) == 1 and shown[0].endswith("(fade)")


def test_a_swap_keeps_the_old_window_until_the_next_one_faded_in(settings_side):
    tab, native = settings_side
    controller, made, log = _open_fading(tab)
    _live(made, 0)
    made[0].end_fade()
    native.clear()
    controller.request_mode_switch(SECOND)
    _live(made, 1)
    assert controller.revealed and not made[0].retired                 # the crossfade: the old one beneath
    made[1].end_fade()
    assert made[0].retired and not made[1].retired and native == []
    assert log[-3:] == [(2, "revealed"), (2, "faded in"), (1, "retired")]


@pytest.mark.parametrize("source, fades", [("close button", True), ("escape", True),
                                           ("window close (X / Alt+F4)", True), ("application quit", False),
                                           ("Settings destroyed", False)])
def test_the_users_closes_fade_out_and_the_other_exits_cut(settings_side, source, fades):
    tab, _native = settings_side
    controller, made, log = _open_fading(tab)
    _live(made, 0)
    made[0].end_fade()
    controller.close_from(source)
    _turn()
    assert controller.state == "closed" and made[0].retired and not controller.presence.concealed
    assert ((1, "fading out") in log) is fades


def test_a_close_during_the_fade_in_never_conceals_settings(settings_side):
    tab, native = settings_side
    controller, made, log = _open_fading(tab)
    _live(made, 0)
    assert made[0].fading_in
    controller.close_from("close button")
    _turn()
    made[0].end_fade()                                               # a late end changes nothing
    assert controller.state == "closed" and made[0].retired and not controller.presence.concealed
    assert native == [] and (1, "fading out") in log


def test_a_forced_reveal_cuts_in_without_a_fade(settings_side, caplog):
    tab, _native = settings_side
    caplog.set_level(logging.INFO)
    controller, made, _log = _open_fading(tab)
    made[0].stall = True
    _live(made, 0)
    _wait_until(lambda: controller.presence.concealed)
    assert made[0].forced and controller.presence.concealed            # forced: shown in full at once
    assert _live_lines(caplog)[-1].endswith("(drawn, forced at the bound)")


# ---------------------------------------------------------------------------------------- the window's half

pytest_native = pytest.mark.usefixtures("native_core_loaded")


def _factory(record: ExitRecord, state: dict, made: list):
    """The production window surface, its real ``show()`` included; the window's own show / raise / activation are
    recorded, never made (nothing reaches the screen)."""
    from ui.studio.surface import StudioWindowSurface

    def factory(controller):
        surface = StudioWindowSurface(controller)
        window = surface.window
        visible = {"shown": False}

        def show():
            visible["shown"] = True
            record.add("studio window show")
        window.show = show
        window.raise_ = lambda: record.add("studio window raised")
        window.requestActivate = lambda: record.add("studio window activated")
        window.isVisible = lambda: visible["shown"] and not surface._retired
        window.destroyed.connect(lambda *_a: record.add("studio window gone"))
        # Every change of the shell root's opacity and of the window colour, however made (an animation included).
        surface.host.root.opacityChanged.connect(
            lambda: record.add("studio opacity", round(float(surface.host.root.opacity()), 3)))
        window.colorChanged.connect(lambda colour: record.add("studio colour", colour.name(colour.NameFormat.HexArgb)))
        host_retire = surface.host.retire

        def counted_retire():
            record.add("studio host retired")
            return host_retire()
        surface.host.retire = counted_retire
        state["studio"] = window
        made.append(surface)
        return surface
    return factory


@pytest.fixture
def dwm(monkeypatch, recorded):
    from core import platform_paths
    from core.windows import dwm_cloak
    record, _state = recorded
    monkeypatch.setattr(platform_paths, "IS_WINDOWS", True)
    monkeypatch.setattr(dwm_cloak, "set_cloaked",
                        lambda hwnd, cloaked: record.add("cloak" if cloaked else "uncloak") or True)
    monkeypatch.setattr(dwm_cloak, "disable_transitions", lambda hwnd: record.add("transitions off") or True,
                        raising=False)
    from ui.studio.surface import StudioWindowSurface
    monkeypatch.setattr(StudioWindowSurface, "FADE_IN_MS", 60, raising=False)
    monkeypatch.setattr(StudioWindowSurface, "FADE_OUT_MS", 30, raising=False)
    return record


def _open_shown(tab, record, state) -> tuple:
    """Open (first frame, the preview's draw, two swaps) and wait until it is shown in full."""
    from ui.studio.settings_link import open_mode_studio
    made: list = []
    record.recording = True
    controller = open_mode_studio(tab, MODE, adapter=light_adapter(MODE), surface_factory=_factory(record, state, made))
    surface = made[0]
    surface._on_swapped()                                   # the first frame (cloaked)
    surface.viewport.rendered.emit(1)                        # the preview drew
    _turn()
    surface._on_swapped()
    surface._on_swapped()                                    # the uncloak
    _wait_until(lambda: controller.presence.concealed)
    assert controller.presence.concealed, record.events
    return controller, surface


def _run(tab, record, state, *, path: str = "close button") -> tuple:
    """Open (first frame, the preview's draw, two swaps), wait for full visibility, close by ``path``; returns
    (controller, surface, the root's opacity when shown in full)."""
    controller, surface = _open_shown(tab, record, state)
    opacity = float(surface.host.root.opacity())
    record.add("exit")
    if path == "close button":
        controller.bridge.requestCloseFrom("close button")
    elif path == "native close":
        from PySide6.QtCore import QObject
        from PySide6.QtGui import QCloseEvent, QPlatformSurfaceEvent

        class _SurfaceWatch(QObject):                         # Qt announces a platform window's end on every OS
            destroyed_surface = False

            def eventFilter(self, _obj, ev):
                if (ev.type() == QEvent.Type.PlatformSurface
                        and ev.surfaceEventType() == QPlatformSurfaceEvent.SurfaceEventType.SurfaceAboutToBeDestroyed):
                    self.destroyed_surface = True
                return False

        watch = _SurfaceWatch()
        surface.window.installEventFilter(watch)
        event = QCloseEvent()                                 # as Alt+F4 / the taskbar's Close deliver it
        QCoreApplication.sendEvent(surface.window, event)
        surface.window.removeEventFilter(watch)
        kept = not watch.destroyed_surface
        record.add("native close", "accepted" if event.isAccepted() else "ignored",
                   "platform window kept" if kept else "platform window gone")
    else:
        controller.close_for_quit()
    _wait_until(lambda: surface._retired)
    surface.exit_opacity = float(surface.host.root.opacity())     # at its retirement, before the destruction
    for _ in range(3):
        QCoreApplication.processEvents()                     # the queued hide
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    QCoreApplication.processEvents()
    record.recording = False
    if controller.presence.watch is not None:
        controller.presence.watch.disarm()
    assert controller.state == "closed" and not controller.presence.concealed
    return controller, surface, opacity


def _exit_events(events) -> list:
    return events[events.index(("exit",)) + 1:]


def _set_motion(tab, *, fade: bool, slide: bool) -> None:
    tab._settings.set("ui.window_motion.fade", fade)
    tab._settings.set("ui.window_motion.slide", slide)


# Today's sequences, as this recorder records them on the code before rung 3 (72dfe3f19, the Studio harness commit):
# the open (cloak, show, material, the uncloak at the second swap, Settings concealed) and the exit by the Close button
# and by a native close event. No root-opacity, colour or DWM transition call anywhere.
_TODAY_OPEN = [("cloak",), ("studio window show",), ("material applied",), ("uncloak",), ("studio window raised",),
               ("studio window activated",), ("settings hidden",), ("exit",),
               ("settings shown", "beneath the Studio window"), ("settings re-exposed",), ("settings painted",),
               ("studio host retired",)]
_TODAY_FORWARD = [("studio window gone",), *([("settings brought forward",)] if sys.platform == "win32" else []),
                  ("settings raised",), ("settings activated",), ("settings painted",)]   # the native front: Windows
TODAY = {"close button": _TODAY_OPEN + _TODAY_FORWARD,
         "native close": _TODAY_OPEN + [("native close", "accepted", "platform window gone")] + _TODAY_FORWARD}


@pytest_native
@pytest.mark.parametrize("path", ["close button", "native close"])
def test_with_fade_and_slide_off_the_sequence_is_todays_and_no_transition_attribute(
        settings_dialog, recorded, dwm, no_gl_checks, popups, path):
    dialog, tab = settings_dialog
    record, state = recorded
    _record_settings(dialog, record)
    _set_motion(tab, fade=False, slide=False)
    _run(tab, record, state, path=path)
    assert record.events == TODAY[path]


@pytest_native
def test_a_native_close_with_fade_on_fades_then_destroys(settings_dialog, recorded, dwm, no_gl_checks, popups):
    dialog, tab = settings_dialog
    record, state = recorded
    _record_settings(dialog, record)
    _set_motion(tab, fade=True, slide=False)
    _controller, surface, _opacity = _run(tab, record, state, path="native close")
    exit_events = _exit_events(record.events)
    names = [event[0] for event in exit_events]
    assert ("native close", "ignored", "platform window kept") in exit_events      # Qt did not destroy it
    assert surface.exit_opacity == pytest.approx(0.0)        # it faded out, then its retirement destroyed it
    assert names.index("native close") < names.index("studio host retired") < names.index("studio window gone")
    assert names.count("studio host retired") == 1
    assert single_transition_problems(exit_events) == [], record.events


@pytest_native
@pytest.mark.parametrize("second", ["close again", "quit", "window lost"])
def test_the_fade_out_ends_once_whatever_comes_during_it(settings_dialog, recorded, dwm, no_gl_checks, popups,
                                                         monkeypatch, second):
    from ui.studio import surface as surface_module
    from ui.studio.surface import StudioWindowSurface
    monkeypatch.setattr(StudioWindowSurface, "FADE_OUT_MS", 400)     # long enough to act inside it
    dialog, tab = settings_dialog
    record, state = recorded
    _record_settings(dialog, record)
    _set_motion(tab, fade=True, slide=False)
    controller, surface = _open_shown(tab, record, state)
    lost: list = []
    surface.lost.connect(lambda: lost.append(1))
    controller.bridge.requestCloseFrom("close button")
    assert surface in surface_module._FADING_OUT and not surface._retired          # fading out
    if second == "close again":
        surface.window.closeRequested.emit()                 # a second close while it fades
        surface.fade_out_and_retire()
        assert surface in surface_module._FADING_OUT and not surface._retired
        _wait_until(lambda: surface._retired)
    elif second == "quit":
        QCoreApplication.instance().aboutToQuit.emit()       # the application quits mid-fade: cut at once
        assert surface._retired
    else:
        surface._on_destroyed()                              # the window is lost mid-fade
        assert surface._retired and lost == [1] and surface._fade is None
    assert surface not in surface_module._FADING_OUT
    names = [event[0] for event in record.events]
    assert names.count("studio host retired") == 1           # a lost window's shell lets its native route go too (R-318)
    record.recording = False
    if controller.presence.watch is not None:
        controller.presence.watch.disarm()
    if second == "window lost":
        surface.window.deleteLater()                         # the test's own cleanup of the still-living window
    QCoreApplication.processEvents()
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)


@pytest_native
def test_with_fade_on_the_attribute_comes_before_the_show_and_the_fade_ends_opaque(
        settings_dialog, recorded, dwm, no_gl_checks, popups):
    dialog, tab = settings_dialog
    record, state = recorded
    _record_settings(dialog, record)
    _set_motion(tab, fade=True, slide=False)
    _controller, surface, opacity = _run(tab, record, state)
    names = [event[0] for event in record.events]
    assert names.index("transitions off") < names.index("studio window show") < names.index("uncloak")
    assert opacity == pytest.approx(1.0)                     # the fade-in ended at full opacity
    assert names.index("uncloak") < names.index("settings hidden")    # Settings concealed after the fade
    # The exit: Settings back beneath, the window faded out and gone, then Settings brought forward (once).
    assert single_transition_problems(_exit_events(record.events)) == [], record.events
    gone = names.index("studio window gone")
    assert FORWARD in names[gone:]
    assert surface.exit_opacity == pytest.approx(0.0)       # it faded out before its retirement


@pytest_native
def test_slide_alone_turns_windows_transition_off_without_a_fade(settings_dialog, recorded, dwm, no_gl_checks,
                                                                 popups):
    dialog, tab = settings_dialog
    record, state = recorded
    _record_settings(dialog, record)
    _set_motion(tab, fade=False, slide=True)
    _controller, surface, opacity = _run(tab, record, state)
    names = [event[0] for event in record.events]
    assert names.index("transitions off") < names.index("studio window show")
    assert opacity == pytest.approx(1.0) and not surface.fades


@pytest_native
def test_an_application_quit_cuts_even_with_fade_on(settings_dialog, recorded, dwm, no_gl_checks, popups):
    dialog, tab = settings_dialog
    record, state = recorded
    _record_settings(dialog, record)
    _set_motion(tab, fade=True, slide=False)
    _controller, surface, _opacity = _run(tab, record, state, path="application quit")
    assert surface.exit_opacity == pytest.approx(1.0)       # retired at once, never faded out
    assert single_transition_problems(_exit_events(record.events)) == [], record.events
