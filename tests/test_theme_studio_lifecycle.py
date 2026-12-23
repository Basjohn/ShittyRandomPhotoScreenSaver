"""The Theme Studio opened from the real Settings dialog's Themes page: when it appears, how it fails, and the way back.

The real dialog, page, controller and presence drive a recording window and a recording preview: nothing is shown and no
process starts (``test_theme_studio_preview.py`` runs the real one). Settings' native window calls are recorded.
"""
from __future__ import annotations

import pytest
from PySide6.QtCore import QCoreApplication, QEvent, QObject, Qt, Signal
from PySide6.QtGui import QImage

from core.settings.settings_manager import SettingsManager
from tests.test_studio_content_ready_reveal import StandInSurface

pytestmark = pytest.mark.qt


def _turn(times: int = 3) -> None:
    for _ in range(times):
        QCoreApplication.processEvents()


class StageSurface(StandInSurface):
    stageResized = Signal(int, int, float)
    stage = (640, 400, 1.5)


class StandInLink(QObject):
    """``PreviewLink``'s contract, recorded: what was asked, what theme was sent, and whether it was let go."""

    ready = Signal()
    frame = Signal(object)
    found = Signal(object)
    refused = Signal(str)
    lost = Signal(str)

    def __init__(self) -> None:
        super().__init__()
        self.asked: list[dict] = []
        self.payloads: list = []
        self.searches: list[tuple] = []
        self.stopped = 0
        self.started = self.closed = False

    def start(self) -> None:
        self.started = True

    def open_view(self, **view) -> None:
        self.asked.append(view)

    def set_theme(self, payload) -> None:
        self.payloads.append(payload)

    def search(self, parts=()) -> None:
        self.searches.append(tuple(parts))

    def stop_searching(self) -> None:
        self.stopped += 1

    def close(self) -> None:
        self.closed = True

    def draw(self, asked: dict | None = None) -> None:
        """Answer ``asked`` (the newest request) with a picture."""
        from ui.studio.appearance.preview_link import PreviewFrame
        from ui.studio.appearance.preview_protocol import ViewRequest

        view = asked or self.asked[-1]
        image = QImage(view["width"], view["height"], QImage.Format.Format_RGBA8888_Premultiplied)
        image.fill(Qt.GlobalColor.darkCyan)
        self.frame.emit(PreviewFrame(image, ViewRequest(serial=len(self.asked), **view), 1, True))


@pytest.fixture
def themes(qt_app, tmp_path, monkeypatch):
    """The Themes page of a real, never shown Settings dialog; the native calls of its window; every stored key."""
    from core.animation import AnimationManager
    from core.windows import dwm_blur
    from ui.settings_dialog import SettingsDialog
    from ui.studio import presence
    from ui.studio.editor_controller import EditorController
    from ui.styled_popup import StyledPopup
    from ui.tabs.themes_tab import ThemesTab

    native: list = []
    monkeypatch.setattr(presence, "_native_show", lambda _w, command: native.append(("show", command)) or True)
    monkeypatch.setattr(presence, "_native_restore", lambda _w: native.append(("restore",)) or (True, True))
    monkeypatch.setattr(presence, "_native_show_beneath", lambda _w, _a: native.append(("beneath",)) or (True, True))
    monkeypatch.setattr(presence, "_native_reexpose", lambda _w: None)
    monkeypatch.setattr(presence, "_native_front", lambda _w: native.append(("front",)))
    monkeypatch.setattr(dwm_blur, "apply_backdrop", lambda *_a, **_k: True)
    monkeypatch.setattr(EditorController, "REVEAL_BOUND_MS", 60)
    popups: list = []
    monkeypatch.setattr(StyledPopup, "exec", lambda popup: popups.append(popup) or 0)
    manager = SettingsManager(application=f"theme_studio_{tmp_path.name}", storage_base_dir=tmp_path / "profile")
    manager.set_many({"sources.folders": [str(tmp_path)]})
    dialog = SettingsDialog(manager, AnimationManager())
    dialog.isVisible = lambda: True
    for name in ("raise_", "activateWindow", "repaint"):
        setattr(dialog, name, lambda *_a: None)
    dialog._switch_tab(dialog._tab_index_for_key("themes"), animate=False)
    _turn()
    page = dialog.content_stack.currentWidget()
    page = page if isinstance(page, ThemesTab) else page.findChild(ThemesTab)
    written: list[str] = []
    remove = manager.observe_store_changes(lambda keys, _previous: written.extend(keys))
    page.native, page.popups, page.written, page.dialog = native, popups, written, dialog
    yield page
    active = EditorController.active()
    if active is not None:
        active.close_from("test teardown")
    _turn()
    remove()
    del dialog.isVisible
    dialog._closing = True
    dialog.close()
    _turn()
    dialog.deleteLater()
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    assert manager.flush(timeout=5.0)


def _open(page, *, link=None):
    from ui.studio.appearance.settings_link import open_theme_studio

    log, links = [], []

    def make_link():
        links.append(link or StandInLink())
        return links[-1]

    controller = open_theme_studio(page, make_link=make_link,
                                   surface_factory=lambda _c: StageSurface(1, log, awaits=True))
    controller.links, controller.log = links, log
    return controller


def _opened(page):
    controller = _open(page)
    controller.surface.presented.emit()
    controller.links[0].draw()
    _turn()
    assert controller.revealed and controller.presence.concealed
    return controller


def _active_theme():
    from ui.appearance_active import get_active_appearance

    return get_active_appearance()


# appearing ------------------------------------------------------------------------------------------------------------------

def test_the_pages_button_opens_the_studio_on_the_selected_theme(themes, monkeypatch):
    from ui.studio.appearance import settings_link

    opened = []
    monkeypatch.setattr(settings_link, "open_theme_studio", opened.append)
    themes.studio_btn.click()
    assert opened == [themes]


def test_settings_stays_until_the_stage_has_its_picture_and_nothing_is_written(themes):
    before = _active_theme()
    controller = _open(themes)
    link = controller.links[0]
    assert link.started and controller.log == [(1, "shown cloaked")]
    assert (link.asked[-1]["width"], link.asked[-1]["height"], link.asked[-1]["dpr"]) == StageSurface.stage
    assert link.payloads[-1]()["theme_id"] == before.theme_id           # the authored document the store draws
    controller.surface.presented.emit()
    _turn()
    assert controller.state == "presented" and not controller.revealed and not controller.presence.concealed
    link.draw()
    _turn()
    assert controller.revealed and controller.presence.concealed and themes.native == [("show", 0)]
    controller.close_from("close button")
    _turn()
    assert controller.state == "closed" and link.closed and not controller.presence.concealed
    assert [key for key in themes.written if not key.startswith("ui.")] == [] and _active_theme() is before


def test_a_picture_of_a_view_the_user_has_left_does_not_count(themes):
    controller = _open(themes)
    link = controller.links[0]
    left = link.asked[-1]
    controller.bridge.setBackdrop("bright")
    controller.surface.presented.emit()
    link.draw(left)
    assert not controller.revealed and controller.bridge.property("previewBusy")
    link.draw()
    assert controller.revealed and not controller.bridge.property("previewBusy")


def test_a_second_opening_raises_the_first(themes):
    controller = _opened(themes)
    from ui.studio.appearance.settings_link import open_theme_studio

    assert open_theme_studio(themes) is controller


def test_views_pages_and_backdrops_ask_for_what_they_show(themes):
    controller = _opened(themes)
    link, bridge = controller.links[0], controller.bridge
    from ui.studio.appearance.preview_views import VIEWS

    for view in VIEWS:
        bridge.setWorkspace(view.view_id)
        for page in view.pages:
            bridge.setPage(page.page_id)
            assert (link.asked[-1]["view"], link.asked[-1]["page"]) == (view.view_id, page.page_id)
        for state in view.states:
            bridge.setState(state)
            assert (link.asked[-1]["page"], link.asked[-1]["state"]) == (page.page_id, state)
    first = VIEWS[0]
    bridge.setWorkspace(first.view_id)
    assert link.asked[-1]["page"] == first.pages[-1].page_id              # each view keeps its page and its state
    assert link.asked[-1]["state"] == first.states[-1]
    asked = len(link.asked)
    bridge.setPage("no such page")
    bridge.setState("no such state")
    bridge.setPage(first.pages[-1].page_id)
    assert len(link.asked) == asked


def test_the_stage_is_drawn_again_only_for_the_half_of_the_theme_it_shows(themes):
    """The other half goes to the preview when a view of it is opened, once."""
    controller = _opened(themes)
    link, session = controller.links[0], controller.session
    window, cards = "settings.colors.control.button.surface", "widgets.colors.card.background"
    given = len(link.payloads)
    session.begin_gesture("Drag")
    for red in range(3):
        session.preview((cards,), [red, 2, 3, 4])
    session.end_gesture()
    session.undo()
    session.redo()
    assert len(link.payloads) == given
    session.set((window,), [9, 8, 7, 255], "Button")
    assert len(link.payloads) == given + 1
    session.set((cards,), [1, 1, 1, 1], "Cards")
    controller.bridge.setWorkspace("cards")
    assert len(link.payloads) == given + 2 and link.payloads[-1]()["widgets"]["colors"]["card.background"] == [1, 1, 1, 1]
    controller.bridge.setWorkspace("settings")
    controller.bridge.setWorkspace("cards")
    assert len(link.payloads) == given + 2, "a view opened on what it was last drawn with asks for no theme"


# failing --------------------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("presented", [False, True])
def test_a_preview_lost_before_the_window_is_on_screen_never_opens_the_studio(themes, presented):
    controller = _open(themes)
    surface = controller.surface
    if presented:
        surface.presented.emit()
    controller.links[0].lost.emit("the preview process ended (code 3)")
    _turn()
    assert controller.state == "closed" and surface.retired and not controller.presence.concealed
    assert themes.native == [] and len(themes.popups) == 1 and themes._studio_controller is None


def test_a_preview_that_cannot_start_never_opens_the_studio(themes):
    class Broken(StandInLink):
        def start(self) -> None:
            raise RuntimeError("no socket")

    controller = _open(themes, link=Broken())
    _turn()
    assert controller.state == "closed" and themes.native == [] and len(themes.popups) == 1
    assert _open(themes).state == "opening"                              # and it can be tried again


def test_a_preview_lost_later_keeps_the_draft_and_starts_again_on_request(themes):
    controller = _opened(themes)
    controller.session.set(("name",), "Renamed", "Name")
    controller.links[0].lost.emit("the preview process ended (code 3)")
    bridge = controller.bridge
    assert controller.state == "presented" and controller.presence.concealed and bridge.property("previewStopped")
    controller.session.set(("name",), "Renamed Again", "Name")           # editing goes on without it
    bridge.restartPreview()
    link = controller.links[1]
    assert link.started and link.payloads[-1]()["name"] == "Renamed Again" and link.asked
    link.draw()
    assert not bridge.property("previewStopped") and not bridge.property("previewBusy")
    bridge.restartPreview()
    assert len(controller.links) == 2


def test_a_view_that_cannot_be_drawn_says_so_and_does_not_hold_the_window_back(themes):
    controller = _open(themes)
    controller.surface.presented.emit()
    controller.links[0].refused.emit("ValueError: no")
    _turn()
    assert controller.revealed and controller.bridge.property("message") and controller.state == "presented"


# leaving --------------------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("way", ["close button", "window", "window lost", "quit", "programmatic"])
def test_every_way_out_ends_the_preview_and_gives_back_the_same_page(themes, way):
    from PySide6.QtWidgets import QApplication

    dialog, bar = themes.dialog, themes._scroll_area.verticalScrollBar()
    bar.setRange(0, 400)
    bar.setValue(123)
    controller = _opened(themes)
    link, surface = controller.links[0], controller.surface
    bar.setValue(0)
    if way == "window":
        surface.closeRequested.emit()
    elif way == "window lost":
        surface.lost.emit()
    elif way == "quit":
        QApplication.instance().aboutToQuit.emit()
    elif way == "close button":
        controller.bridge.requestCloseFrom("close button")
    else:
        controller.close()
    controller.close()                                                    # and again: nothing more happens
    surface.closeRequested.emit()
    _turn()
    assert controller.state == "closed" and link.closed and not controller.presence.concealed
    assert controller.presence.reveal_count == 1 and bar.value() == 123
    assert dialog.content_stack.currentIndex() == dialog._tab_index_for_key("themes")
    assert themes._studio_controller is None and themes.popups == []


def test_a_closed_studio_takes_nothing_more_from_its_preview(themes):
    controller = _opened(themes)
    link, bridge = controller.links[0], controller.bridge
    shown = bridge.property("frame")["source"]
    controller.close()
    link.draw()
    link.lost.emit("later")
    assert bridge.property("frame")["source"] == shown and themes.popups == []
    bridge.setBackdrop("bright")
    assert bridge.property("backdrop") == "dark"


def test_the_studios_own_controls_keep_their_colours_whatever_theme_settings_wears(themes):
    """A theme with a bad colour, saved and in use, can hide no control of the Studio it is mended in."""
    from dataclasses import replace

    from ui.appearance_active import activate_appearance

    before = _active_theme()
    controller = _opened(themes)
    worn, told = dict(controller.bridge.property("theme")), []
    controller.bridge.themeChanged.connect(lambda: told.append(True))
    colours = before.settings.colors                     # every one of them the same
    unreadable = replace(before, name="Unreadable", settings=replace(before.settings, colors={
        role: next(iter(colours.values())) for role in colours}))
    try:
        activate_appearance(unreadable)
        _turn()
        assert _active_theme().name == "Unreadable"
        assert controller.bridge.property("theme") == worn and not told
        controller.close()
        assert _opened(themes).bridge.property("theme") == worn, "nor does the next one take them from it"
    finally:
        activate_appearance(before)


def test_settings_going_away_ends_the_studio(themes):
    controller = _opened(themes)
    themes.dialog.destroyed.emit()
    assert controller.state == "closed" and controller.links[0].closed


def test_twelve_openings_leave_no_studio_behind(themes):
    import gc
    import weakref

    seen = []
    for _ in range(12):
        controller = _opened(themes)
        controller.close()
        seen.append(weakref.ref(controller))
        del controller
        _turn()
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    gc.collect()
    assert sum(ref() is not None for ref in seen) == 0
