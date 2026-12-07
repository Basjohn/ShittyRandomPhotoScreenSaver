"""The Studio's content-ready reveal (Docs/Reference/Visualizer_Studio.md section 4; plan step 7 rung 2).

The real controller, presence and Settings link drive recording stand-in surfaces: nothing is shown and no native core
is needed. A stand-in "awaiting content" surface is the production window's contract (shown cloaked, revealed on
request); the production window's own reveal mechanics and the hidden host run in the native-core tests at the end
(skipped where the core is not built). Settings' native window calls are recorded, never made.
"""
from __future__ import annotations

import logging

import pytest
from PySide6.QtCore import QCoreApplication, QEvent, QObject, Signal

from tests.test_studio_exit_every_mode import light_adapter

FIRST, SECOND = "spectrum", "sphere"


def _turn(times: int = 3) -> None:
    for _ in range(times):
        QCoreApplication.processEvents()


class StandInViewport(QObject):
    rendered = Signal(int)
    renderError = Signal(str)
    preparing = Signal()
    snapshotReady = Signal(str, int, int, bytes)
    snapshotFailed = Signal(str, str)
    snapshotPending = Signal()
    widthChanged = Signal()
    heightChanged = Signal()
    framebufferChanged = Signal()
    extent = None
    snapshot_queue = ()

    def width(self) -> float:
        return 960.0

    def height(self) -> float:
        return 600.0

    def window(self):
        return None

    def setVisible(self, _visible) -> None:  # noqa: N802 - Qt name
        pass

    def set_frame(self, _frame) -> int:
        return 1

    def set_extent(self, *_args, **_kwargs) -> None:
        pass

    def set_content_rotation(self, _quarters) -> None:
        pass

    def request_snapshot(self, *_args, **_kwargs) -> None:
        pass

    def display_motion_span_px(self) -> float:
        return 0.0


class StandInSurface(QObject):
    """The production window's contract, recorded: ``show`` cloaks when it awaits content, ``reveal`` puts it on
    screen and reports ``revealed``; ``hold`` / ``retire`` / ``inherit_placement`` are recorded."""

    frameStarted = Signal()
    presented = Signal()
    revealed = Signal()
    closeRequested = Signal()
    lost = Signal()
    failed = Signal(str)

    def __init__(self, number: int, log: list, *, awaits: bool) -> None:
        super().__init__()
        self.number = number
        self.log = log
        self.awaits_content = awaits
        self.viewport = StandInViewport()
        self.window = QObject()                      # its ``destroyed`` is the window going
        self.on_screen = False
        self.cloaked = False
        self.retired = False
        self.held = False
        self.placed_like = None

    def _note(self, what: str) -> None:
        self.log.append((self.number, what))

    def show(self) -> None:
        self.cloaked = self.awaits_content
        self.on_screen = True
        self._note("shown cloaked" if self.cloaked else "shown")

    def reveal(self) -> None:
        if self.retired:
            return
        self.cloaked = False
        self._note("revealed")
        self.revealed.emit()

    def inherit_placement(self, previous) -> None:
        self.placed_like = previous

    def hold(self) -> None:
        self.held = True
        self._note("held")

    def covering_window(self):
        return self.window if self.on_screen and not self.cloaked and not self.retired else None

    def raise_(self) -> None:
        pass

    def request_frame(self) -> None:
        pass

    def apply_settings_theme(self, _theme) -> None:
        pass

    def retire(self) -> None:
        if self.retired:
            return
        self.retired = True
        self._note("retired")
        self.window.deleteLater()


@pytest.fixture
def settings_side(qt_app, tmp_path, monkeypatch):
    """A Visualizers page in a dialog the presence treats as shown; Settings' native calls recorded."""
    from PySide6.QtWidgets import QDialog, QVBoxLayout
    from core.settings.settings_manager import SettingsManager
    from core.settings.visualizer_mode_registry import build_visualizer_mode_activation
    from core.windows import dwm_blur
    from ui.studio import presence, settings_link
    from ui.studio.controller import StudioController
    from ui.tabs.visualizers_tab import VisualizersTab

    native: list = []
    monkeypatch.setattr(presence, "_native_show", lambda _w, command: native.append(("show", command)) or True)
    monkeypatch.setattr(presence, "_native_restore", lambda _w: native.append(("restore",)) or (True, True))
    monkeypatch.setattr(presence, "_native_show_beneath", lambda _w, _a: native.append(("beneath",)) or (True, True))
    monkeypatch.setattr(presence, "_native_reexpose", lambda _w: None)
    monkeypatch.setattr(presence, "_native_front", lambda _w: native.append(("front",)))
    monkeypatch.setattr(dwm_blur, "apply_backdrop", lambda *_a, **_k: True)
    monkeypatch.setattr(settings_link, "studio_adapter", light_adapter)
    from ui.styled_popup import StyledPopup
    monkeypatch.setattr(StyledPopup, "exec", lambda popup: 0)        # the failure's "Studio Unavailable", never shown
    monkeypatch.setattr(StudioController, "REVEAL_BOUND_MS", 40)
    manager = SettingsManager(organization="SRPSSFocusedTests", application="StudioContentReadyReveal",
                              storage_base_dir=tmp_path / "profile")
    manager.set("widgets", {"spotify_visualizer": {
        "enabled": True, "visualizers_enabled": True, "mode": FIRST,
        "mode_activation": build_visualizer_mode_activation([FIRST, SECOND])}})
    dialog = QDialog()
    QVBoxLayout(dialog).addWidget(tab := VisualizersTab(manager))
    tab._select_mode_page(FIRST)
    dialog.isVisible = lambda: True
    for name in ("raise_", "activateWindow", "repaint"):
        setattr(dialog, name, lambda *_a: None)
    yield tab, native
    active = StudioController.active()
    if active is not None:
        active.close_from("test teardown")
    _turn()
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    dialog.deleteLater()
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    assert manager.flush(timeout=5.0)


def _open(tab, *, awaits: bool = True, adapter=None):
    from ui.studio.settings_link import open_mode_studio
    log: list = []
    made: list = []

    def factory(_controller):
        made.append(StandInSurface(len(made) + 1, log, awaits=awaits))
        return made[-1]

    controller = open_mode_studio(tab, FIRST, adapter=adapter or light_adapter(FIRST), surface_factory=factory)
    assert controller.state == "opening" and len(made) == 1
    return controller, made, log


def _live_lines(caplog) -> list[str]:
    return [r.getMessage() for r in caplog.records if r.getMessage().startswith("[STUDIO] live mode=")]


def test_a_window_awaiting_content_is_revealed_only_after_its_preview_drew(settings_side, caplog):
    tab, native = settings_side
    caplog.set_level(logging.INFO)
    controller, made, log = _open(tab)
    presence = controller.presence
    made[0].presented.emit()                               # the first frame: chrome around an empty viewport
    assert controller.state == "presented" and not controller.revealed
    assert not presence.concealed and made[0].cloaked and native == []
    made[0].viewport.rendered.emit(1)                      # the preview drew
    _turn()
    assert controller.revealed and presence.concealed and not made[0].cloaked
    assert log == [(1, "shown cloaked"), (1, "revealed")]
    assert native == [("show", 0)]                          # Settings concealed once, after the reveal
    lines = _live_lines(caplog)
    assert len(lines) == 1 and f"mode={FIRST}" in lines[0] and lines[0].endswith("(drawn)")


def test_a_draw_before_the_first_frame_reveals_at_the_first_frame(settings_side):
    tab, _native = settings_side
    controller, made, _log = _open(tab)
    made[0].viewport.rendered.emit(1)
    _turn()
    assert not controller.revealed and not controller.presence.concealed      # not presented yet
    made[0].presented.emit()
    assert controller.revealed and controller.presence.concealed


def test_the_bound_reveals_a_window_whose_preview_never_drew(settings_side, caplog):
    tab, _native = settings_side
    caplog.set_level(logging.INFO)
    controller, made, _log = _open(tab)
    made[0].presented.emit()
    _turn()
    assert not controller.revealed
    import time
    deadline = time.monotonic() + 5.0
    while not controller.revealed and time.monotonic() < deadline:
        QCoreApplication.processEvents()
        time.sleep(0.005)
    assert controller.revealed and controller.presence.concealed
    assert _live_lines(caplog)[-1].endswith("(bound)")


def test_the_bound_never_reveals_before_the_first_frame(settings_side):
    tab, _native = settings_side
    controller, made, _log = _open(tab)
    import time
    end = time.monotonic() + 0.2                               # five bounds without a first frame
    while time.monotonic() < end:
        QCoreApplication.processEvents()
        time.sleep(0.005)
    assert not controller.revealed and made[0].cloaked and not controller.presence.concealed


def test_an_inspector_only_mode_is_revealed_at_its_first_frame(settings_side, caplog):
    from dataclasses import replace
    tab, _native = settings_side
    caplog.set_level(logging.INFO)
    adapter = light_adapter(FIRST)
    caps = adapter.capabilities()
    adapter.capabilities = lambda: replace(caps, viewport=False)
    controller, made, _log = _open(tab, adapter=adapter)
    made[0].presented.emit()
    assert controller.revealed and controller.presence.concealed
    assert _live_lines(caplog)[-1].endswith("(inspector)")


def test_a_surface_that_does_not_await_content_is_revealed_at_its_first_frame(settings_side, caplog):
    tab, _native = settings_side
    caplog.set_level(logging.INFO)
    controller, made, log = _open(tab, awaits=False)
    made[0].presented.emit()
    assert controller.revealed and controller.presence.concealed
    assert log == [(1, "shown"), (1, "revealed")]
    assert _live_lines(caplog)[-1].endswith("(first frame)")


def _revealed_first(tab):
    controller, made, log = _open(tab)
    made[0].presented.emit()
    made[0].viewport.rendered.emit(1)
    _turn()
    assert controller.revealed
    return controller, made, log


def test_a_mode_switch_keeps_the_old_window_until_the_next_is_revealed(settings_side):
    tab, native = settings_side
    controller, made, log = _revealed_first(tab)
    native.clear()
    controller.request_mode_switch(SECOND)
    assert controller.adapter.mode_id == SECOND and len(made) == 2
    assert made[0].held and not made[0].retired and made[0].on_screen        # the old one stays on screen
    assert made[1].placed_like is made[0] and made[1].cloaked                # the next opens at its place, cloaked
    assert controller.presence.concealed and not controller.revealed
    made[0].viewport.rendered.emit(2)                       # the old preview no longer speaks for the session
    made[1].presented.emit()
    _turn()
    assert not controller.revealed and not made[0].retired
    made[1].viewport.rendered.emit(1)
    _turn()
    assert controller.revealed and made[0].retired and not made[1].retired
    assert log[-4:] == [(1, "held"), (2, "shown cloaked"), (2, "revealed"), (1, "retired")]
    assert native == []                                      # Settings never shown during the switch
    assert controller.presence.concealed


@pytest.mark.parametrize("how", ["close", "failure", "old window closed"])
def test_a_close_or_failure_during_the_switch_retires_both_and_reveals_settings(settings_side, how):
    tab, native = settings_side
    controller, made, _log = _revealed_first(tab)
    controller.request_mode_switch(SECOND)
    made[1].presented.emit()
    native.clear()
    if how == "close":
        controller.close_from("close button")
    elif how == "failure":
        made[1].failed.emit("scene graph error")
    else:
        made[0].closeRequested.emit()                     # the held window's own close still closes the Studio
    _turn()
    assert controller.state == "closed" and made[0].retired and made[1].retired
    assert not controller.presence.concealed and native and native[0][0] in ("beneath", "restore")


def test_a_close_before_the_reveal_finds_settings_never_concealed(settings_side):
    tab, native = settings_side
    controller, made, _log = _open(tab)
    made[0].presented.emit()
    reveals = controller.presence.reveal_count
    controller.close_from("close button")
    _turn()
    assert controller.state == "closed" and made[0].retired
    assert not controller.presence.concealed and controller.presence.reveal_count == reveals
    assert native == []                                      # never hidden, so never shown again


def test_reveal_is_a_no_op_while_settings_is_not_concealed(settings_side):
    tab, native = settings_side
    controller, made, _log = _open(tab)
    presence = controller.presence
    presence.reveal()
    assert native == [] and presence.reveal_count == 0 and not presence.concealed
    controller.close_from("close button")


# ------------------------------------------------------------------------------------- with the native core

def _surface_owner():
    """What a window surface reads of its controller: the adapter (title, mode) and the bridge (the shell's studio)."""
    from types import SimpleNamespace
    from ui.studio.registry import create_adapter
    return SimpleNamespace(adapter=create_adapter(FIRST), bridge=QObject())


def test_the_production_window_uncloaks_at_the_second_swap_after_the_request(qt_app, native_core_loaded,
                                                                             monkeypatch):
    """Never shown: the window is marked cloaked as ``show`` would leave it, and the swaps are driven by hand."""
    from core.windows import dwm_cloak
    from ui.studio.surface import StudioWindowSurface
    calls: list = []
    monkeypatch.setattr(dwm_cloak, "set_cloaked", lambda hwnd, cloaked: calls.append(cloaked) or True)

    surface = StudioWindowSurface(_surface_owner())
    try:
        surface._cloaked = True
        surface.awaits_content = True
        surface.window.setProperty("_q_showWithoutActivating", True)
        seen: list = []
        surface.revealed.connect(lambda: seen.append("revealed"))
        assert surface.covering_window() is None             # a cloaked window covers nothing
        surface.reveal()
        surface._on_swapped()                                # may be a frame queued before the request
        assert seen == [] and calls == []
        surface._on_swapped()
        assert seen == ["revealed"] and calls == [False]
        assert surface.window.property("_q_showWithoutActivating") is False
        surface._on_swapped()
        assert seen == ["revealed"]                          # once
    finally:
        surface.retire()
        _turn()


def test_the_held_window_swallows_input_but_not_a_close(qt_app, native_core_loaded):
    from PySide6.QtCore import QPointF, Qt
    from PySide6.QtGui import QKeyEvent, QMouseEvent
    from ui.studio.surface import StudioWindowSurface

    surface = StudioWindowSurface(_surface_owner())
    try:
        closes: list = []
        surface.closeRequested.connect(lambda: closes.append(1))
        surface.hold()
        swallower = surface._input_swallower
        press = QMouseEvent(QEvent.Type.MouseButtonPress, QPointF(5, 5), QPointF(5, 5), Qt.MouseButton.LeftButton,
                            Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier)
        key = QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_Escape, Qt.KeyboardModifier.NoModifier)
        assert swallower.eventFilter(surface.window, press) is True
        assert swallower.eventFilter(surface.window, key) is True
        assert swallower.eventFilter(surface.window, QEvent(QEvent.Type.Close)) is False
    finally:
        surface.retire()
        _turn()


def test_the_hidden_host_awaiting_content_conceals_settings_after_the_native_draw(settings_side, native_core_loaded):
    from ui.studio.settings_link import open_mode_studio
    from ui.studio.surface import HiddenStudioSurface
    tab, _native = settings_side
    surfaces: list = []

    def factory(controller):
        surfaces.append(HiddenStudioSurface(controller, size=(960, 600), present_on_show=False, await_content=True))
        return surfaces[-1]

    controller = open_mode_studio(tab, FIRST, adapter=light_adapter(FIRST), surface_factory=factory)
    controller._reveal_bound.setInterval(60_000)            # this test is about the draw, never the bound
    surfaces[0].pump(1)
    assert controller.state == "presented"
    drawn_first = controller._content_drawn
    assert controller.presence.concealed is drawn_first     # concealed only once the preview drew
    for _ in range(200):
        if controller.revealed:
            break
        surfaces[0].pump(1)
    assert controller.revealed and controller.presence.concealed and controller._content_drawn
    controller.close_from("close button")
    _turn()
