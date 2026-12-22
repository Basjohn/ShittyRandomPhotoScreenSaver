"""The Theme Studio's real window over the real Settings window, on a private Windows desktop where nobody sees it.

What a hidden capture cannot show is checked here, with the product's own windows, clicks and preview process
(``theme_studio_capture.py`` draws the pictures): Settings stays up until the Studio is on screen and is then out of the
way; closing brings back the same page, scroll position and focus; a second and a third opening behave as the first; a
preview process that dies leaves the Studio open and starts again on request; a save asks for its name over the Studio
and the Themes page then shows the new theme; closing with edits asks; quitting with edits keeps them as a theme and
leaves no process and no folder.

The run is made twice, with empty caches and with the first run's (``first``, ``later``). Each ``live.json`` holds each step's findings and times, ``failures`` what went wrong; the exit code says whether anything
did. Each picture is the window's own swap chain. The run has a private profile and private per-user folders.

    .venv\\Scripts\\python.exe tools\\theme_studio_live.py --output .artifacts/evidence/settings/theme_studio/20261222_live
"""
from __future__ import annotations

import argparse
import json
import logging
import os
from pathlib import Path
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from tools import artifact_paths, evidence_media  # noqa: E402

DEADLINE_S = 180.0
STEP_S = 30.0


class Session:
    """The steps, as one generator that yields what it waits for."""

    def __init__(self, app, profile: Path, output: Path, openings: int) -> None:
        from core.animation.animator import AnimationManager
        from core.settings.settings_manager import SettingsManager
        from ui.settings_dialog import SettingsDialog

        self.app, self.output, self.openings = app, output, openings
        self.report: dict = {"failures": [], "steps": []}
        self.settings = SettingsManager(application="theme-studio-live", storage_base_dir=profile)
        self.settings.set_many({"sources.folders": [str(profile)], "sources.rss_feeds": []})
        self._animations = AnimationManager()
        self.dialog = SettingsDialog(self.settings, self._animations)
        self.pids: list[int] = []
        self.folders: list[Path] = []

    def expect(self, true: bool, words: str) -> None:
        if not true:
            self.report["failures"].append(words)

    # what the user would see ---------------------------------------------------------------------------------------------
    def place(self) -> dict:
        dialog, page = self.dialog, self.dialog.themes_tab
        focus = dialog.focusWidget()
        return {"visible": dialog.isVisible() and dialog.windowOpacity() > 0.99, "page": dialog.content_stack.currentIndex(),
                "scroll": page._scroll_area.verticalScrollBar().value(), "list": page.theme_list.verticalScrollBar().value(),
                "focus": focus.objectName() or type(focus).__name__ if focus is not None else ""}

    def grab(self, name: str):
        from tools.d1_run import _FrameGrab, frame_image

        done: list = []
        grab = _FrameGrab(self.controller.surface.window, done.append)
        yield lambda: bool(done)
        del grab
        if isinstance(done[0], Exception):
            self.expect(False, f"{name}: no picture ({done[0]})")
            return
        path = self.output / f"{name}.png"
        frame_image(done[0]).save(str(path))
        self.report.setdefault("images", []).append(path.name)

    # the steps -------------------------------------------------------------------------------------------------------------
    def steps(self):
        dialog = self.dialog
        dialog.show()
        yield lambda: dialog.isVisible() and dialog.windowOpacity() > 0.99
        dialog._switch_tab(dialog._tab_index_for_key("themes"), animate=False)
        page = dialog.themes_tab
        page.theme_list.verticalScrollBar().setValue(page.theme_list.verticalScrollBar().maximum() // 3)
        bar = page._scroll_area.verticalScrollBar()
        bar.setValue(bar.maximum())
        dialog.activateWindow()
        page.theme_filter.setFocus()
        yield 0.4
        self.report["settings before"] = self.place()
        for number in range(1, self.openings + 1):
            yield from self.opening(number)
        yield from self.a_preview_dies()
        yield from self.saving()
        yield from self.quit_with_it_open()

    def open_it(self, name: str):
        """Click OPEN STUDIO; the found times go into a new step."""
        from PySide6.QtCore import QPoint, Qt
        from PySide6.QtTest import QTest

        page, dialog = self.dialog.themes_tab, self.dialog
        step: dict = {"step": name}
        self.report["steps"].append(step)
        clicked = time.perf_counter()
        since = lambda: round((time.perf_counter() - clicked) * 1000.0)                                  # noqa: E731
        button = page.studio_btn
        QTest.mouseClick(button, Qt.MouseButton.LeftButton, pos=QPoint(button.width() // 2, button.height() // 2))
        step["click returned ms"] = since()
        self.home = self.place()                    # the click itself gave the button the focus
        self.controller = controller = getattr(page, "_studio_controller", None)
        self.expect(controller is not None, f"{name}: the button opened nothing")
        if controller is None:
            return step
        self.pids.append(controller.link.pid)
        self.folders.append(Path(controller.link._folder.name))
        controller.link.frame.connect(lambda _frame: step.setdefault("first picture ms", since()))
        hidden_early: list = []

        def revealed() -> bool:
            if not controller.revealed and not dialog.isVisible():
                hidden_early.append(since())
            return controller.revealed or controller.state == "closed"

        yield revealed
        step["revealed ms"], step["reveal reason"] = since(), controller._reveal_reason
        self.expect(controller.state == "presented", f"{name}: the Studio is {controller.state}")
        self.expect(not hidden_early, f"{name}: Settings went before the Studio was there ({hidden_early[:3]})")
        yield lambda: controller.presence.concealed
        step["settings away ms"] = since()
        step["window"] = {"visible": controller.surface.window.isVisible(),
                          "pixels": list(controller.surface.stage)}
        self.expect(controller.link.pid > 0, f"{name}: no preview process")
        return step

    def shown(self, view: str, page: str):
        """The stage shows this view and nothing in it moves."""
        controller, seen = self.controller, []
        link = controller.link
        take = lambda frame: seen.append((frame.request.view, frame.request.page, frame.settled))        # noqa: E731
        link.frame.connect(take)
        controller.bridge.setWorkspace(view)
        controller.bridge.setPage(page)
        asked = time.perf_counter()
        yield lambda: (view, page, True) in seen or controller.link is not link
        link.frame.disconnect(take)
        yield 0.35                                  # the stage's own fade
        return round((time.perf_counter() - asked - 0.35) * 1000.0)

    def close_it(self, name: str, step: dict):
        controller, dialog = self.controller, self.dialog
        began = time.perf_counter()
        controller.bridge.requestCloseFrom("close button")
        yield lambda: controller.state == "closed" and self.place()["visible"]
        step["settings back ms"] = round((time.perf_counter() - began) * 1000.0)
        yield 0.3
        after = self.place()
        self.expect(after == self.home, f"{name}: Settings came back as {after}, was {self.home}")
        self.expect(dialog.themes_tab._studio_controller is None, f"{name}: the page still holds the closed Studio")
        yield from self.gone(name)

    def gone(self, name: str):
        import psutil

        pid, folder = self.pids[-1], self.folders[-1]
        yield lambda: not psutil.pid_exists(pid) and not folder.exists()
        self.expect(not psutil.pid_exists(pid), f"{name}: preview process {pid} is still there")

    def opening(self, number: int):
        name = f"opening {number}"
        step = yield from self.open_it(name)
        step["settings view settled ms"] = yield from self.shown("settings", "themes")
        if number == 1:
            yield from self.grab("live_settings")
        step["cards view settled ms"] = yield from self.shown("cards", "everyday")
        if number == 1:
            yield from self.grab("live_cards")
        yield from self.close_it(name, step)
        from PySide6.QtGui import QGuiApplication

        step["windows"] = len([window for window in QGuiApplication.allWindows() if window.isVisible()])
        self.expect(step["windows"] == self.report["steps"][0]["windows"], f"{name}: {step['windows']} windows are open")

    def a_preview_dies(self):
        name = "the preview dies"
        step = yield from self.open_it(name)
        controller = self.controller
        yield from self.shown("settings", "accessibility")
        controller.link._tree.terminate()
        yield lambda: controller.link is None
        step["words"] = controller.bridge.property("previewStopped")
        self.expect(bool(step["words"]) and controller.state == "presented", f"{name}: the Studio is {controller.state}")
        yield from self.gone(name)
        yield 0.3
        yield from self.grab("live_preview_stopped")
        controller.bridge.restartPreview()
        self.pids.append(controller.link.pid)
        self.folders.append(Path(controller.link._folder.name))
        began = time.perf_counter()
        yield lambda: not controller.bridge.property("previewStopped") and not controller.bridge.property("previewBusy")
        step["shown again ms"] = round((time.perf_counter() - began) * 1000.0)
        yield from self.close_it(name, step)

    # saving ----------------------------------------------------------------------------------------------------------------
    @staticmethod
    def soon(act) -> None:
        """Input to a Quick window runs the event loop, and a question it opens does not return: never inside a step."""
        from PySide6.QtCore import QTimer

        QTimer.singleShot(0, act)

    def click(self, name: str) -> None:
        """A real click on the shell's item of that name."""
        from PySide6.QtCore import QPointF, Qt
        from PySide6.QtTest import QTest

        waiting = [self.controller.surface.host.root]
        while waiting:
            item = waiting.pop()
            if item.objectName() == name and item.isVisible():
                at = item.mapToScene(QPointF(item.width() / 2, item.height() / 2)).toPoint()
                self.soon(lambda: QTest.mouseClick(self.controller.surface.window, Qt.MouseButton.LeftButton, pos=at))
                return
            waiting.extend(item.childItems())
        self.expect(False, f"there is no {name} to click")

    def edit(self, shade: int) -> None:
        from ui.studio.appearance.draft import draft_values

        key = "settings.colors.control.button.surface"
        self.expect(key in draft_values(self.controller.draft()), f"no {key}")
        self.controller.session.set((key,), [40, shade, 110, 255], "Button Surface")

    def question(self, picture: str = ""):
        """The question that comes up, once it is there: over the Studio, and its picture with the Studio's behind it."""
        from PySide6.QtCore import QPoint
        from PySide6.QtGui import QImage, QPainter
        from PySide6.QtWidgets import QApplication

        yield lambda: QApplication.activeModalWidget() is not None and QApplication.activeModalWidget().isVisible()
        popup, window = QApplication.activeModalWidget(), self.controller.surface.window
        yield 0.5
        self.expect(self.over(int(popup.winId()), int(window.winId())), f"{popup._title}: the question is behind the Studio")
        if picture:
            yield from self.grab(picture)
            path = str(self.output / f"{picture}.png")
            image, asked = QImage(path), popup.grab().toImage()
            asked.setDevicePixelRatio(1.0)                  # pixel for pixel over the Studio's own
            scale = image.width() / window.width()
            corner = popup.mapToGlobal(QPoint(0, 0)) - window.mapToGlobal(QPoint(0, 0))
            painter = QPainter(image)
            painter.drawImage(QPoint(round(corner.x() * scale), round(corner.y() * scale)), asked)
            painter.end()
            image.save(path)
        return popup

    def settings_picture(self, name: str) -> None:
        """The Settings window, over the plain stand-in for what Windows shows behind its material."""
        from PySide6.QtGui import QColor, QImage, QPainter

        from ui.settings_material_underlay import material_underlay
        from ui.settings_theme_runtime import get_active_settings_theme

        window, behind = self.dialog.grab().toImage(), material_underlay(get_active_settings_theme())
        window.setDevicePixelRatio(1.0)
        image = QImage(window.size(), QImage.Format.Format_RGB32)
        image.fill(QColor(behind.r, behind.g, behind.b))
        painter = QPainter(image)
        painter.drawImage(0, 0, window)
        painter.end()
        image.save(str(self.output / f"{name}.png"))
        self.report["images"].append(f"{name}.png")

    @staticmethod
    def over(upper: int, lower: int) -> bool:
        import ctypes

        user32 = ctypes.WinDLL("user32")
        user32.GetWindow.argtypes, user32.GetWindow.restype = (ctypes.c_void_p, ctypes.c_uint), ctypes.c_void_p
        above = user32.GetWindow(lower, 3)                  # GW_HWNDPREV: the next one nearer the user
        while above:
            if above == upper:
                return True
            above = user32.GetWindow(above, 3)
        return False

    def saving(self):
        from PySide6.QtCore import Qt
        from PySide6.QtTest import QTest
        from PySide6.QtWidgets import QLineEdit, QPushButton

        name, chosen = "saving", lambda: self.settings.get("appearance.selected_id")                     # noqa: E731
        step = yield from self.open_it(name)
        controller, page, before = self.controller, self.dialog.themes_tab, chosen()
        yield from self.shown("settings", "themes")
        self.click("themePill")
        yield 0.5
        yield from self.grab("live_theme_menu")
        self.soon(lambda: QTest.keyClick(controller.surface.window, Qt.Key.Key_Escape))
        yield 0.3
        self.expect(controller.state == "presented", f"{name}: Escape in the menu closed the Studio")
        self.edit(140)
        keys = Qt.KeyboardModifier.ControlModifier
        if controller.files.is_own(controller.theme_id):    # the later run starts on what the first one saved: Save As New
            keys |= Qt.KeyboardModifier.ShiftModifier
        self.soon(lambda: QTest.keyClick(controller.surface.window, Qt.Key.Key_S, keys))
        popup = yield from self.question("live_save_name")
        field = popup.findChild(QLineEdit)
        step["name offered"], step["the name has the focus"] = field.text(), field.hasFocus()
        field.selectAll()
        called = "Meadow" if not page.theme_list.findItems("Meadow", Qt.MatchFlag.MatchExactly) else "Second Meadow"
        QTest.keyClicks(field, called)
        asked = time.perf_counter()
        QTest.keyClick(field, Qt.Key.Key_Return)
        yield lambda: called in controller.bridge.property("message")
        step["saved ms"] = round((time.perf_counter() - asked) * 1000.0)
        first = chosen()
        self.expect(first != before and not controller.session.dirty, f"{name}: {first} is chosen, was {before}")
        yield 0.5
        yield from self.grab("live_saved")
        self.edit(90)
        self.click("closeButton")
        popup = yield from self.question("live_unsaved_question")
        QTest.keyClick(popup, Qt.Key.Key_Escape)
        yield 0.4
        self.expect(controller.state == "presented" and controller.session.dirty, f"{name}: Escape did not keep the edits")
        self.click("closeButton")
        popup = yield from self.question()
        began = time.perf_counter()
        next(button for button in popup.findChildren(QPushButton) if button.text() == "Save").click()
        yield lambda: controller.state == "closed" and self.place()["visible"]
        step["saved and settings back ms"] = round((time.perf_counter() - began) * 1000.0)
        yield 0.3
        after, row = self.place(), page.theme_list.currentItem()
        self.expect([after[key] for key in ("page", "scroll", "focus")] == [self.home[key] for key in ("page", "scroll", "focus")],
                    f"{name}: Settings came back as {after}, was {self.home}")
        self.expect(chosen() not in (before, first) and row is not None and row.text() == called,
                    f"{name}: the page shows {row.text() if row is not None else None}")
        self.settings_picture("live_themes_page_after")
        yield from self.gone(name)

    def quit_with_it_open(self):
        yield from self.open_it("quit with it open")
        yield from self.shown("settings", "themes")
        self.edit(200)
        self.app.quit()                             # ``inside`` looks at what is left

    # the driver --------------------------------------------------------------------------------------------------------------
    def run(self) -> None:
        from PySide6.QtCore import QTimer

        steps, waiting = self.steps(), {"for": None, "since": time.perf_counter()}

        def turn() -> None:
            wanted, waited = waiting["for"], time.perf_counter() - waiting["since"]
            try:
                if isinstance(wanted, float):
                    if waited < wanted:
                        return
                elif wanted is not None and not wanted():
                    if waited < STEP_S:
                        return
                    line = steps.gi_yieldfrom.gi_frame.f_lineno if steps.gi_yieldfrom is not None else 0
                    self.expect(False, f"nothing came of a wait near line {line}")
                    self.app.exit(1)
                    return
                waiting["for"], waiting["since"] = next(steps), time.perf_counter()
            except StopIteration:
                timer.stop()
            except Exception as error:
                import traceback

                traceback.print_exc()
                self.expect(False, f"{type(error).__name__}: {error}")
                timer.stop()
                self.app.exit(1)

        timer = QTimer()
        timer.timeout.connect(turn)
        timer.start(5)
        self.app.exec()
        timer.stop()


def inside(profile: Path, output: Path, openings: int) -> int:
    from rendering.quick.bootstrap import configure_quick_graphics
    from tools.tool_backend import start_tool_backend

    logging.basicConfig(level=logging.WARNING, format="%(relativeCreated)7.0f %(message)s")
    for name in ("ui.studio.editor_controller", "ui.studio.surface", "ui.studio.appearance"):
        logging.getLogger(name).setLevel(logging.INFO)
    configure_quick_graphics(reason="theme-studio-live")
    import psutil
    from PySide6.QtWidgets import QApplication

    app = QApplication([sys.argv[0]])
    app.setQuitOnLastWindowClosed(False)
    start_tool_backend()
    from ui.font_registration import ensure_custom_fonts

    ensure_custom_fonts()
    session = Session(app, profile, output, openings)
    session.run()
    left = {"processes": [pid for pid in session.pids if psutil.pid_exists(pid)],
            "folders": [str(folder) for folder in session.folders if folder.exists()]}
    session.report["left at quit"] = left
    session.expect(not any(left.values()), f"left at quit: {left}")
    from ui.appearance_catalog import get_current_appearance_catalog

    own = session.report["the user's themes"] = [entry.name for entry in get_current_appearance_catalog().entries if entry.user_owned]
    session.expect(any("unsaved" in name for name in own), f"the edits at quit are gone: {own}")
    (output / "live.json").write_text(json.dumps(session.report, indent=1), encoding="utf-8")
    sys.stdout.flush()
    os._exit(1 if session.report["failures"] else 0)        # what is measured is over; the dialog was never closed


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--output", type=artifact_paths.evidence_arg,
                        default=artifact_paths.default_evidence("settings", "theme_studio", "live"))
    parser.add_argument("--openings", type=int, default=3)
    parser.add_argument("--inside", nargs=2, metavar=("PROFILE", "OUTPUT"), help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.inside:
        return inside(Path(args.inside[0]), Path(args.inside[1]), args.openings)
    from tools.d1_run import supervise
    from tools.private_desktop import PrivateDesktop

    with evidence_media.evidence_workspace("theme_studio_live", args.output) as work, \
            tempfile.TemporaryDirectory(prefix="theme_studio_live_", ignore_cleanup_errors=True) as folder, \
            PrivateDesktop() as desktop:
        work.mkdir()
        for name in ("user", "profile"):
            (Path(folder) / name).mkdir()
        for variable in ("APPDATA", "LOCALAPPDATA"):
            os.environ[variable] = str(Path(folder) / "user")
        # Twice: the first process compiles its QML and shaders into the private folders, as after an update; the
        # second finds them, as every later one does.
        good = True
        for run in ("first", "later"):
            (work / run).mkdir()
            outcome = supervise(
                [sys.executable, str(Path(__file__).resolve()), "--openings", str(args.openings),
                 "--inside", str(Path(folder) / "profile"), str(work / run)],
                log_path=work / run / "log.txt", deadline_s=DEADLINE_S, guard=lambda _pids: desktop.violation(),
                start=desktop.start)
            report = work / run / "live.json"
            print(run, json.dumps(outcome))
            print((report if report.exists() else work / run / "log.txt").read_text(encoding="utf-8")[-6000:])
            good = good and outcome["ended"] == "exited" and outcome["returncode"] == 0
    print(args.output)
    return 0 if good else 1


if __name__ == "__main__":
    raise SystemExit(main())
