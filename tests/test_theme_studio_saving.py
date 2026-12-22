"""The Theme Studio's Save, Close, Export and Import, from the real Themes page over a private profile.

The real dialog, page, controller, bridge and theme files; a recording window and preview; the questions and the file
dialogs are answered by the test. Themes are made here, never the shipped ones.
"""
from __future__ import annotations

from dataclasses import replace
import errno
import json
from pathlib import Path

import pytest
from PySide6.QtWidgets import QFileDialog, QLineEdit

from core.settings.settings_manager import SettingsManager
from tests.test_settings_session_l2d_revert import _click, popups, rig                                                       # noqa: F401
from tests.test_theme_studio_lifecycle import _active_theme, _opened, _turn, themes                                      # noqa: F401
from ui.appearance_catalog import (
    BUILTIN_APPEARANCE, BUILTIN_APPEARANCE_ID, SET_ASIDE_FOLDER, appearance_folders, get_current_appearance_catalog,
)
from ui.appearance_selection import (
    activate_persisted_appearance, edit_widget_color, read_appearance_state, select_appearance, toggle_favourite,
)
from ui.appearance_theme import appearance_to_payload, load_appearance_file, save_appearance_file
from ui.appearance_user_files import keep_and_choose, keep_unchosen, user_document
from ui.settings_theme_spec import Rgba
from ui.settings_undo import settings_undo_for

pytestmark = pytest.mark.qt

FILL = "widgets.colors.card.background"
GREEN, BLUE = [10, 90, 40, 200], [20, 40, 120, 200]


@pytest.fixture
def answers(monkeypatch):
    """Answers for the questions to come, first to last: a button's value, ``(value, typed name)``, or something to call.
    ``answers.asked``: (title, text, the name it offered) of each question."""
    from ui.styled_popup import StyledPopup

    class Answers(list):
        asked: list = []

    given = Answers()
    given.asked = []

    def answer(popup) -> int:
        field = popup.findChild(QLineEdit)
        given.asked.append((popup._title, popup._message, field.text() if field is not None else None))
        said = given.pop(0) if given else "ok"
        if callable(said):
            said = said()
        if isinstance(said, tuple):
            said, name = said
            field.setText(name)
        popup._result_value = said
        return 0

    monkeypatch.setattr(StyledPopup, "exec", answer)
    return given


@pytest.fixture
def studio(themes, answers, tmp_path):                                                                                             # noqa: F811
    themes.answers = answers
    themes.settings = themes._settings
    themes.folder = appearance_folders(themes._settings).user
    themes.profile = tmp_path / "profile"
    select_appearance(themes.settings, BUILTIN_APPEARANCE_ID)
    return themes


def accepted(answers):
    """``StyledPopup.exec`` for a question that also looks at what ``exec`` returned."""
    def answer(popup) -> int:
        popup._result_value = answers.pop(0)
        return 1
    return answer


def paint(controller, colour=GREEN, key=FILL) -> None:
    controller.session.set((key,), colour, "Colour")


def own(studio, name: str = "Meadow", colour=GREEN):
    """A theme of the user's own, chosen on the page before the Studio opens."""
    base = BUILTIN_APPEARANCE
    theme = keep_unchosen(studio.settings, replace(base, name=name, widgets=replace(
        base.widgets, colors={**base.widgets.colors, "card.background": Rgba(*colour)})))
    select_appearance(studio.settings, theme.theme_id)
    studio.load_from_settings()
    return theme


def files(studio) -> set[str]:
    return {load_appearance_file(path).name for path in studio.folder.glob("*.srappearance")} if studio.folder.is_dir() else set()


def listed(studio) -> list[str]:
    return [studio.theme_list.item(row).text() for row in range(studio.theme_list.count())]


def chosen(studio) -> str:
    return read_appearance_state(studio.settings).selected_id


def fill_of(theme) -> list[int]:
    return theme.widgets.colors["card.background"].as_list()


def after_a_restart(studio):
    """The active theme a new process on this profile starts with, and its catalogue."""
    assert studio.settings.flush(timeout=5.0)
    fresh = SettingsManager(application=studio.settings.get_application_name(), storage_base_dir=studio.profile)
    activate_persisted_appearance(fresh)
    return _active_theme(), get_current_appearance_catalog()


# saving ---------------------------------------------------------------------------------------------------------------------

def test_a_saved_edit_of_a_built_in_theme_is_the_users_own_and_is_the_choice(studio):
    controller = _opened(studio)
    bridge = controller.bridge
    assert not bridge.property("canSave") and bridge.property("themeOrigin") == "Built Into SRPSS"
    paint(controller)
    assert bridge.property("canSave") and bridge.property("dirty")
    studio.answers.append(("save", "  Meadow "))
    bridge.save()
    saved = _active_theme()
    assert saved.name == "Meadow" and fill_of(saved) == GREEN and chosen(studio) == saved.theme_id
    assert files(studio) == {"Meadow"} and "Meadow" in bridge.property("message")
    assert controller.state == "presented" and not bridge.property("dirty") and not bridge.property("canSave")
    assert (bridge.property("themeName"), bridge.property("themeOrigin")) == ("Meadow", "Your Own Theme")
    controller.close_from("close button")
    _turn()
    assert controller.state == "closed" and len(studio.answers.asked) == 1                # nothing left to ask
    assert "Meadow" in listed(studio) and studio.theme_list.currentItem().text() == "Meadow"
    theme, catalog = after_a_restart(studio)
    assert theme == saved and catalog.entry_by_id(BUILTIN_APPEARANCE_ID).theme is BUILTIN_APPEARANCE


def test_the_name_offered_is_free_and_a_taken_or_empty_one_is_asked_for_again(studio):
    controller = _opened(studio)
    paint(controller)
    studio.answers += [("save", BUILTIN_APPEARANCE.name.upper()), ("save", "   "), "cancel"]
    assert not controller.save()
    offered = [name for _title, _text, name in studio.answers.asked]
    assert len(offered) == 3 and offered[0] != BUILTIN_APPEARANCE.name and offered[2]
    assert "already" in studio.answers.asked[1][1]
    assert files(studio) == set() and controller.session.dirty and chosen(studio) == BUILTIN_APPEARANCE_ID


def test_saving_an_own_theme_replaces_it_in_the_list_and_sets_the_old_version_aside(studio):
    before = own(studio)
    toggle_favourite(studio.settings, before.theme_id)
    controller = _opened(studio)
    paint(controller, BLUE)
    controller.bridge.renameTheme("Lake")
    controller.bridge.save()
    assert studio.answers.asked == []                                                    # its own: nothing to ask
    state = read_appearance_state(studio.settings)
    assert fill_of(_active_theme()) == BLUE and state.selected_id == _active_theme().theme_id != before.theme_id
    assert state.favourites == (state.selected_id,)
    assert files(studio) == {"Lake"} and len(list((studio.folder / SET_ASIDE_FOLDER).iterdir())) == 1
    controller.close_from("close button")
    _turn()
    assert "Lake" in listed(studio) and "Meadow" not in listed(studio)


def test_save_as_new_leaves_the_theme_it_was_made_from(studio):
    before = own(studio)
    controller = _opened(studio)
    paint(controller, BLUE)
    studio.answers.append(("save", "Lake"))
    controller.bridge.saveAsNew()
    assert files(studio) == {"Meadow", "Lake"} and _active_theme().name == "Lake"
    assert get_current_appearance_catalog().entry_by_id(before.theme_id).theme == before
    paint(controller, GREEN)
    controller.bridge.save()                                                             # goes on with the new one
    assert files(studio) == {"Meadow", "Lake"} and fill_of(_active_theme()) == GREEN


def test_a_saved_working_copy_is_a_theme_and_no_longer_a_working_copy(studio):
    edit_widget_color(studio.settings, "card.background", Rgba(*GREEN))
    controller = _opened(studio)
    assert controller.bridge.property("canSave") and not controller.session.dirty
    studio.answers.append(("save", "Meadow"))
    controller.bridge.save()
    state = read_appearance_state(studio.settings)
    assert state.custom == "" and state.selected_id == _active_theme().theme_id and fill_of(_active_theme()) == GREEN
    controller.close_from("close button")
    _turn()
    assert settings_undo_for(studio).undo()
    assert chosen(studio) == "custom" and read_appearance_state(studio.settings).custom


def test_the_history_survives_a_save_and_modified_is_measured_from_it(studio):
    own(studio)
    controller = _opened(studio)
    paint(controller, BLUE)
    controller.save()
    controller.bridge.undo()
    assert controller.session.dirty and controller.session.get((FILL,)) == GREEN
    controller.bridge.redo()
    assert not controller.session.dirty
    paint(controller, [1, 2, 3, 4])
    controller.bridge.revertAll()
    assert controller.session.get((FILL,)) == BLUE and not controller.session.dirty


# the outer Settings session -----------------------------------------------------------------------------------------------------

def test_one_undo_in_settings_takes_back_a_save_and_redo_brings_it_again(studio):
    before = own(studio)
    controller = _opened(studio)
    paint(controller, BLUE)
    controller.save()
    saved = _active_theme()
    controller.close_from("close button")
    _turn()
    history = settings_undo_for(studio)
    assert history.undo()
    assert chosen(studio) == before.theme_id and _active_theme() == before
    assert studio.theme_list.currentItem().text() == before.name
    assert files(studio) == {before.name} and len(list(studio.folder.glob("*.srappearance"))) == 2       # both are the user's
    assert after_a_restart(studio)[0] == before
    assert history.redo() and _active_theme() == saved


def test_revert_changes_takes_back_a_save_and_every_choice_since_the_session_began(rig, popups):                    # noqa: F811
    """The saver's own Settings session: its revert knows the stored choice, the files stay the user's."""
    settings = rig.manager
    folder = appearance_folders(settings).user
    before = keep_unchosen(settings, replace(BUILTIN_APPEARANCE, name="Meadow"))
    select_appearance(settings, before.theme_id)
    rig.open()
    page = rig.dialog._get_tab_instance("themes")
    saved = keep_and_choose(settings, user_document(replace(before, name="Second Meadow")), replaces=before.theme_id)
    page.follow_catalogue()
    assert _active_theme() == saved and before.name not in listed(page)
    _turn()
    rig.dialog.revert_changes_btn.click()
    _click(popups[0], "revert")
    assert read_appearance_state(settings).selected_id == before.theme_id and _active_theme() == before
    assert page.theme_list.currentItem().text() == before.name
    kept = [load_appearance_file(path).name for path in folder.rglob("*.srappearance")]
    assert sorted(kept) == [before.name, saved.name] and len(popups) == 1                    # and no outcome popup: all of it


def test_a_version_replaced_elsewhere_is_still_drawn_and_has_a_row_while_it_is_the_choice(studio):
    """The other product: it shares the folder and still has the version before chosen."""
    before = own(studio)
    controller = _opened(studio)
    paint(controller, BLUE)
    controller.save()
    controller.close_from("close button")
    _turn()
    studio.settings.set("appearance.selected_id", before.theme_id)
    theme, catalog = after_a_restart(studio)
    assert theme == before and before.theme_id not in [entry.theme_id for entry in catalog.entries]
    studio.follow_catalogue()
    assert studio.theme_list.currentItem().text() == before.name
    exported = studio.folder.parent / "out.sst"
    assert studio.settings.export_to_sst(str(exported))
    assert json.loads(json.loads(exported.read_text(encoding="utf-8"))["snapshot"]["appearance"]["document"]) == appearance_to_payload(before)


@pytest.mark.parametrize("fails", ["the file", "the store"])
def test_a_save_that_fails_changes_nothing_and_keeps_the_draft(studio, monkeypatch, fails):
    before = own(studio)
    controller = _opened(studio)
    paint(controller, BLUE)
    with monkeypatch.context() as patch:
        if fails == "the file":
            def denied(*_a, **_k):
                raise PermissionError(errno.EACCES, "Permission denied")
            patch.setattr("ui.appearance_theme.atomic_write_bytes", denied)
        else:
            real = studio.settings.set

            def broken(key, value):
                if key == "appearance" and value["selected_id"] != before.theme_id:
                    raise OSError("the store said no")
                real(key, value)
            patch.setattr(studio.settings, "set", broken)
        assert not controller.save()
        controller.close_from("close button")                                            # asks, and stays: nothing is kept
    title, text, _name = studio.answers.asked[0]
    assert title == "Theme Not Saved" and ("Permission denied" in text or "the store said no" in text)
    assert chosen(studio) == before.theme_id and _active_theme() == before and files(studio) == {before.name}
    assert len(list(studio.folder.glob("*.srappearance"))) == 1 and not (studio.folder / SET_ASIDE_FOLDER).exists()
    assert controller.state == "presented" and controller.session.dirty
    assert controller.save() and fill_of(_active_theme()) == BLUE                       # it works once the reason is gone


# closing ------------------------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("answer, stays, saved", [("discard", False, False), ("keep", True, False), (None, True, False),
                                                  ("save", False, True)])
def test_closing_with_unsaved_edits_asks(studio, answer, stays, saved):
    before = own(studio)
    studio.settings.set("ui.unrelated_edit", 7)
    controller = _opened(studio)
    paint(controller, BLUE)
    studio.answers.append(answer)
    controller.close_from("escape")
    _turn()
    assert len(studio.answers.asked) == 1 and (controller.state == "presented") == stays
    assert (fill_of(_active_theme()) == BLUE) == saved and (chosen(studio) == before.theme_id) == (not saved)
    assert studio.settings.get("ui.unrelated_edit") == 7 and len(list(studio.folder.glob("*.srappearance"))) == 1
    if stays:
        assert controller.session.get((FILL,)) == BLUE


def test_a_save_asked_for_at_the_close_that_is_thought_better_of_keeps_the_studio(studio):
    controller = _opened(studio)
    paint(controller)
    studio.answers += ["save", "cancel"]
    controller.close_from("close button")
    assert controller.state == "presented" and controller.session.dirty and files(studio) == set()


def test_closing_again_while_the_question_is_up_asks_once(studio):
    controller = _opened(studio)
    paint(controller)
    studio.answers.append(lambda: controller.close_from("window close (X / Alt+F4)") or controller.bridge.save() or "keep")
    controller.close_from("close button")
    assert len(studio.answers.asked) == 1 and controller.state == "presented"


@pytest.mark.parametrize("asked_first", [False, True])
def test_a_quit_nobody_can_answer_keeps_the_edits_as_a_theme_of_their_own(studio, asked_first):
    before = own(studio)
    controller = _opened(studio)
    paint(controller, BLUE)
    if asked_first:
        studio.answers.append(lambda: controller.close_for_quit() or "save")
        controller.close_from("close button")
    else:
        controller.close_for_quit()
    assert controller.state == "closed" and len(studio.answers.asked) == int(asked_first)
    assert chosen(studio) == before.theme_id and _active_theme() == before
    kept = [theme for path in studio.folder.glob("*.srappearance") if (theme := load_appearance_file(path)).theme_id != before.theme_id]
    assert [fill_of(theme) for theme in kept] == [BLUE] and "unsaved" in kept[0].name
    assert kept[0].name in listed(studio)


def test_edits_can_be_saved_after_the_preview_is_gone(studio):
    own(studio)
    controller = _opened(studio)
    paint(controller, BLUE)
    controller.links[0].lost.emit("it crashed")
    assert controller.save() and fill_of(_active_theme()) == BLUE


# the list ----------------------------------------------------------------------------------------------------------------------

def test_a_right_click_chooses_nothing_and_removes_an_own_theme_that_is_not_in_use(studio, monkeypatch):
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest

    used, other = own(studio, "Meadow"), own(studio, "Lake", BLUE)
    select_appearance(studio.settings, used.theme_id)
    studio.load_from_settings()
    row = next(row for row in range(studio.theme_list.count()) if studio.theme_list.item(row).text() == "Lake")
    studio.theme_list.scrollToItem(studio.theme_list.item(row))
    QTest.mouseClick(studio.theme_list.viewport(), Qt.MouseButton.RightButton,
                     pos=studio.theme_list.visualItemRect(studio.theme_list.item(row)).center())
    assert chosen(studio) == used.theme_id                                              # asking for a menu is no choice
    assert studio.make_row_menu(BUILTIN_APPEARANCE_ID) is None
    assert not studio.make_row_menu(used.theme_id).actions()[0].isEnabled()
    assert studio.make_row_menu(other.theme_id).actions()[0].isEnabled()
    studio.answers += ["no", "yes"]
    monkeypatch.setattr("ui.styled_popup.StyledPopup.exec", accepted(studio.answers))
    studio._remove_theme(other.theme_id)
    assert "Lake" in listed(studio)
    studio._remove_theme(other.theme_id)
    assert "Lake" not in listed(studio) and files(studio) == {"Meadow"} and chosen(studio) == used.theme_id
    assert get_current_appearance_catalog().entry_by_id(other.theme_id).theme == other   # another product may still use it


# to and from a file ----------------------------------------------------------------------------------------------------------------

@pytest.fixture
def dialogs(monkeypatch):
    """What the file dialogs answer (``path``; "" is Cancel), and where they opened."""
    class Dialogs:
        path = ""
        opened: list = []

    def said(_parent, _title, start, _filter):
        Dialogs.opened.append(start)
        return str(Dialogs.path), ""

    Dialogs.opened = []
    monkeypatch.setattr(QFileDialog, "getSaveFileName", staticmethod(said))
    monkeypatch.setattr(QFileDialog, "getOpenFileName", staticmethod(said))
    return Dialogs


def test_an_exported_draft_comes_back_whole_as_an_unsaved_draft(studio, dialogs, tmp_path):
    before = own(studio, "Meadow: East/West?")
    controller = _opened(studio)
    paint(controller, BLUE)
    controller.bridge.exportTheme()                                                      # cancelled
    assert not list(tmp_path.glob("*.srappearance"))
    dialogs.path = tmp_path / "given"
    controller.bridge.exportTheme()
    exported = load_appearance_file(tmp_path / "given.srappearance")
    assert fill_of(exported) == BLUE and Path(dialogs.opened[0]).name.count(":") == 0
    assert controller.session.dirty and chosen(studio) == before.theme_id                # an export saves nothing
    controller.bridge.revertAll()
    dialogs.path = tmp_path / "given.srappearance"
    controller.bridge.importTheme()
    assert controller.session.get((FILL,)) == BLUE and controller.bridge.property("themeOrigin") == "From a File"
    assert controller.session.dirty and chosen(studio) == before.theme_id and len(list(studio.folder.iterdir())) == 1
    controller.bridge.undo()
    assert controller.session.get((FILL,)) == GREEN and controller.bridge.property("themeOrigin") == "Your Own Theme"
    controller.bridge.redo()
    studio.answers.append(("save", "Given"))
    controller.bridge.save()                                                             # never over the theme it was opened on
    assert files(studio) == {before.name, "Given"} and _active_theme().name == "Given"


@pytest.mark.parametrize("wrong, says", [
    ("text", "not a text file"), ("json", "line 1"), ("future", "schema_version"), ("other", "format"),
    ("part", "colors"), ("gone", "could not be opened"), ("huge", "too large")])
def test_a_file_that_is_no_theme_is_refused_with_its_reason_and_the_draft_stays(studio, dialogs, tmp_path, wrong, says):
    controller = _opened(studio)
    paint(controller)
    payload = appearance_to_payload(user_document(replace(BUILTIN_APPEARANCE, name="Given")))
    if wrong == "future":
        payload["schema_version"] += 1
        payload["something_new"] = {}
    elif wrong == "other":
        payload["format"] = "somebody.else"
    elif wrong == "part":
        payload["settings"]["colors"].popitem()
    content = {"text": b"\xff\xfe\x00\x81", "json": b"{", "huge": b" " * (5 * 1024 * 1024)}.get(wrong, json.dumps(payload).encode())
    dialogs.path = tmp_path / "given.srappearance"
    if wrong != "gone":
        dialogs.path.write_bytes(content)
    values = dict(controller.session.values)
    controller.bridge.importTheme()
    (title, text, _name), = studio.answers.asked
    assert title == "Theme Not Imported" and "given.srappearance" in text and says in text
    assert controller.session.values == values and controller.session.undo_label == "Colour"


def test_an_imported_theme_whose_id_or_name_is_taken_replaces_nothing(studio, dialogs, tmp_path):
    before = own(studio)
    controller = _opened(studio)
    base = before.widgets
    dialogs.path = tmp_path / "same.srappearance"                                        # its ID and name, other colours
    save_appearance_file(replace(before, widgets=replace(base, colors={**base.colors, "card.background": Rgba(*BLUE)})), dialogs.path)
    controller.bridge.importTheme()
    studio.answers.append(lambda: ("save", studio.answers.asked[-1][2]))
    controller.bridge.save()
    assert studio.answers.asked[0][2] != before.name and len(files(studio)) == 2
    assert get_current_appearance_catalog().entry_by_id(before.theme_id).theme == before
    assert fill_of(_active_theme()) == BLUE


@pytest.mark.parametrize("where", ["shipped", "user", "denied", "not the name that was confirmed"])
def test_an_export_that_must_not_or_cannot_be_written_says_so(studio, dialogs, tmp_path, monkeypatch, where):
    before = own(studio)
    controller = _opened(studio)
    folders = appearance_folders(studio.settings)
    there = tmp_path / "taken.srappearance"
    there.write_text("somebody's", encoding="utf-8")
    if where == "denied":
        def denied(*_a, **_k):
            raise PermissionError(errno.EACCES, "Permission denied")
        monkeypatch.setattr("ui.appearance_theme.atomic_write_bytes", denied)
    dialogs.path = {"shipped": folders.shipped / "new.srappearance", "denied": tmp_path / "new.srappearance",
                    "user": next(folders.user.glob("*.srappearance"))}.get(where, tmp_path / "taken")
    controller.bridge.exportTheme()
    (title, _text, _name), = studio.answers.asked
    assert title == "Theme Not Exported" and there.read_text(encoding="utf-8") == "somebody's"
    assert not (folders.shipped / "new.srappearance").exists() and not (tmp_path / "new.srappearance").exists()
    assert get_current_appearance_catalog().entry_by_id(before.theme_id).theme == load_appearance_file(
        next(folders.user.glob("*.srappearance")))
