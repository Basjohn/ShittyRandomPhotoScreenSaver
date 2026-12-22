"""A Studio's questions over its own window: what they take, what they keep off, and the notices beside them.

The real shell in the native core's hidden host, driven by real clicks and keys; no window is shown.
"""
from __future__ import annotations

from PySide6.QtCore import QPointF, Qt, QTimer
from PySide6.QtTest import QTest
import pytest

from tests.test_theme_studio_editing import SURFACE, shell          # noqa: F401  (a fixture)

BUTTONS = (("Throw Away", "throw", "apart"), ("Go On", "on"), ("Keep It", "keep", "main"))


@pytest.fixture
def asked(shell):                                                   # noqa: F811
    """``asked(steps, **question)``: the answer to a question while which ``steps`` runs."""
    def ask(steps, **question):
        failed: list[BaseException] = []

        def run() -> None:
            try:
                shell.rest(0.4)
                steps()
                assert not (shell.bridge._answering and shell.bridge._answering.isRunning()), "nothing answered"
            except BaseException as error:                          # an assertion in a slot would be swallowed
                failed.append(error)
                shell.bridge.answer("", "")
            QTimer.singleShot(0, lambda: None)                      # ``settle`` ran events after the answer: wake its loop

        QTimer.singleShot(0, run)
        shell.bridge.set_waiting(True)
        try:
            return shell.bridge.ask("Title", "Words", buttons=BUTTONS, **question)
        finally:
            shell.bridge.set_waiting(False)
            if failed:
                raise failed[0]
    return ask


def key(shell, *keys, modifier=Qt.KeyboardModifier.NoModifier) -> None:                                         # noqa: F811
    for one in keys:
        QTest.keyClick(shell.surface.window, one, modifier)
        shell.settle()


def test_a_click_answers_and_what_loses_work_stands_apart(shell, asked):                                         # noqa: F811
    seen = {}

    def steps() -> None:
        seen.update({item.property("answers"): item for item in shell.items("questionButton")})
        lefts = {name: item.mapToScene(QPointF(0, 0)).x() for name, item in seen.items()}
        assert lefts["throw"] + seen["throw"].width() + 60 < lefts["on"] < lefts["keep"]
        assert [name for name, item in seen.items() if item.property("filled")] == ["keep"]
        shell.click(seen["throw"])

    assert asked(steps) == ("throw", "")
    shell.rest(0.4)
    assert shell.items("studioQuestion") == [] and shell.items("studioDimmed") == []


def test_return_takes_the_main_answer_with_what_was_typed_and_escape_none(shell, asked):                       # noqa: F811
    def typed() -> None:
        key(shell, *(getattr(Qt.Key, f"Key_{letter}") for letter in "LAKE"), Qt.Key.Key_Return)     # over what it offers

    assert asked(typed, entry="Offered") == ("keep", "lake")
    assert asked(lambda: key(shell, Qt.Key.Key_Return)) == ("keep", "")
    assert asked(lambda: key(shell, Qt.Key.Key_Escape), entry="Offered") == ("", "Offered")
    assert asked(lambda: key(shell, Qt.Key.Key_Tab, Qt.Key.Key_Tab, Qt.Key.Key_Return)) == ("on", "")
    assert shell.controller.state == "presented"


def test_nothing_behind_a_question_can_be_reached_and_no_tip_stays(shell, asked):                               # noqa: F811
    shell.session.set((SURFACE,), [1, 2, 3, 255], "an edit")
    shell.settle()
    save, = shell.items("saveButton")
    tip = shell.surface.host.root.findChild(object, "studioToolTip")
    QTest.mouseMove(shell.surface.window, shell.at(save))
    shell.rest(0.9)

    def steps() -> None:
        assert tip is None or not tip.property("visible")
        dimmed, = shell.items("studioDimmed")
        assert dimmed.opacity() > 0.4 and dimmed.width() == shell.surface.host.root.width()
        shell.click(save)
        key(shell, Qt.Key.Key_Z, modifier=Qt.KeyboardModifier.ControlModifier)
        QTest.mouseMove(shell.surface.window, shell.at(save, 0.4))
        shell.rest(0.8)
        assert tip is None or not tip.property("visible")
        assert shell.session.dirty and shell.bridge.property("waiting")
        shell.bridge.answer("on", "")

    assert asked(steps) == ("on", "")
    key(shell, Qt.Key.Key_Z, modifier=Qt.KeyboardModifier.ControlModifier)
    assert not shell.session.dirty, "the Studio has the keys again"


def test_a_question_that_was_answered_takes_no_click_while_it_fades(shell, asked):                              # noqa: F811
    shell.session.set((SURFACE,), [1, 2, 3, 255], "an edit")
    shell.settle()
    undo, = shell.items("undoButton")
    asked(lambda: shell.bridge.answer("on", ""))
    assert shell.items("studioDimmed"), "it still fades"
    shell.click(undo)
    assert not shell.session.dirty


def test_a_studio_that_ends_leaves_no_question_waiting(shell, asked):                                            # noqa: F811
    bridge = shell.bridge
    assert asked(lambda: shell.controller.close_from("application quit")) == ("", "")
    assert shell.controller.state == "closed" and bridge.ask("After", "") == ("", "")


def test_a_notice_about_the_edits_goes_with_the_next_one_and_others_stay(shell):                                 # noqa: F811
    bridge, session = shell.bridge, shell.session
    bridge.notify("Saved it.", until_edit=True)
    shell.rest(0.4)
    bar, = shell.items("noticeBar")
    session.set((SURFACE,), [1, 2, 3, 255], "an edit")
    assert bridge.property("message") == ""
    shell.rest(0.4)
    assert not bar.isVisible()
    bridge.notify("Saved it.", until_edit=True)
    bridge.undo()
    assert bridge.property("message") == ""
    bridge.notify("Something else.")
    session.set((SURFACE,), [3, 2, 1, 255], "an edit")
    assert bridge.property("message") == "Something else."


def test_save_is_the_button_while_there_is_something_to_save(shell, monkeypatch):                                # noqa: F811
    from ui.studio.appearance.controller import AppearanceController

    monkeypatch.setattr(AppearanceController, "can_save", property(lambda self: self.session.dirty))
    looks = lambda name: shell.items(name)[0].property("filled") or shell.items(name)[0].property("primary")     # noqa: E731
    shell.bridge.draftChanged.emit()
    assert not looks("saveButton") and not looks("closeButton")
    shell.session.set((SURFACE,), [1, 2, 3, 255], "an edit")
    shell.settle()
    assert looks("saveButton") and not looks("closeButton")
