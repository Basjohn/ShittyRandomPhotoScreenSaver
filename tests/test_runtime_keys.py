"""The table of keys that Settings' About page shows is what the input code does: every key Qt names is pressed in every
state the saver can be in, and what it asks for is listed, or the test fails. A key that is taken out or added in
``rendering/runtime_input.py`` or ``rendering/quick/input_controller.py`` therefore has to be so in the table."""
from __future__ import annotations

from itertools import product

import pytest
from PySide6.QtCore import QEvent, QMetaMethod, Qt
from PySide6.QtGui import QKeyEvent

import rendering.quick.diagnostic_capture as diagnostic_capture
from core.settings.runtime_keys import RUNTIME_KEY_GROUPS, runtime_key
from rendering.quick.input_controller import QuickInputController

_MODIFIERS = {"": Qt.KeyboardModifier.NoModifier, "Shift": Qt.KeyboardModifier.ShiftModifier,
              "Ctrl": Qt.KeyboardModifier.ControlModifier}
#: Another key cap, or the same one as a keyboard reports it with Shift: the row of the first stands for both.
_SAME_KEY = {"Enter": "Return", "Exclam": "1", "At": "2", "NumberSign": "3", "Dollar": "4", "Percent": "5",
             "AsciiCircum": "6", "Ampersand": "7", "Asterisk": "8", "ParenLeft": "9", "ParenRight": "0"}
#: No answer to a key, but what the controller says about its own state.
_NOT_ASKED = {"destroyed", "objectNameChanged", "input_state_changed", "pointer_moved"}
#: Which modes take the camera's keys (none, a free-standing 3D one, a framed one), and whether the layout is edited.
_STATES = tuple(product(("flat", "orbit", "flight"), (False, True)))


@pytest.fixture(autouse=True)
def _as_released(monkeypatch):
    monkeypatch.setattr(diagnostic_capture, "capture_allowed", lambda: False)       # ``\\`` is a developer's key


def _answers(camera: str, editing: bool) -> dict[str, tuple]:
    """What each chord asks for in this state, by its name; a chord that asks for nothing, or only exits, is left out."""
    controller = QuickInputController(screen_index=0, runtime_generation=1, custom_layout_active_provider=lambda: editing)
    asked: list[tuple] = []
    meta = controller.metaObject()
    for index in range(meta.methodCount()):
        method = meta.method(index)
        name = bytes(method.name().data()).decode()
        if method.methodType() == QMetaMethod.MethodType.Signal and name not in _NOT_ASKED:
            getattr(controller, name).connect(lambda *values, name=name: asked.append((name, *values)))
    answers = {}
    try:
        for key, (held, modifiers) in product(Qt.Key, _MODIFIERS.items()):
            controller.set_ctrl_held(False)
            controller.set_view_orbit_enabled(False)
            controller.set_view_orbit_enabled(camera != "flat")
            controller.set_framed_flight_enabled(camera == "flight")
            asked.clear()
            controller.handle_key_press(QKeyEvent(QEvent.Type.KeyPress, key, modifiers, ""))
            answer = tuple(asked) + ((("clicks reach the widgets",),) if controller.clicks_reach_scene() else ())
            if answer and answer != (("exit_requested",),):
                answers["+".join(filter(None, (held, key.name.removeprefix("Key_"))))] = answer
    finally:
        controller.deleteLater()
    return answers


def _plain(chord: str) -> str:
    held, _, key = chord.rpartition("+")
    return "+".join(filter(None, (held, _SAME_KEY.get(key, key))))


def _rows():
    return [row for group in RUNTIME_KEY_GROUPS for row in group.rows]


def test_every_key_that_does_something_is_listed(qt_app):
    listed = {(chord, row.editing) for row in _rows() for chord in row.chords}
    seen = 0
    for camera, editing in _STATES:
        answers = _answers(camera, editing)
        for chord, answer in answers.items():
            name = _plain(chord)
            bare = name.rpartition("+")[2]
            # With Shift or Ctrl held most keys do what they do alone: only another answer is another entry.
            if "+" in name and answers.get(bare) == answer:
                name = bare
            assert (name, editing) in listed or (name, False) in listed, (chord, camera, editing, answer)
            seen += 1
    assert seen > 100


def test_every_listed_key_does_something_in_its_state_and_each_row_its_own_thing(qt_app):
    answers = {state: _answers(*state) for state in _STATES}
    said: dict[tuple, str] = {}
    for row in _rows():
        for chord in row.chords:
            if chord == "Escape" and not row.editing:
                continue                                    # it exits, as any other key does
            there = [found[chord] for (_camera, editing), found in answers.items()
                     if editing == row.editing and chord in found]
            assert there, (row.key_id, chord)
            for answer in there:
                assert said.setdefault((answer, row.editing), row.key_id) == row.key_id or row.key_id.startswith("camera")
    assert len({row.key_id for row in _rows()}) == len(_rows())


def test_a_key_the_table_does_not_know_is_found(qt_app, monkeypatch):
    """The negative control: the input code learns a key and nobody lists it."""
    real = QuickInputController.handle_key_press

    def with_one_more(self, event):
        if event.key() == Qt.Key.Key_J:
            self.next_image_requested.emit()
            return True
        return real(self, event)

    monkeypatch.setattr(QuickInputController, "handle_key_press", with_one_more)
    with pytest.raises(AssertionError, match="'J'"):
        test_every_key_that_does_something_is_listed(qt_app)


def test_the_about_page_and_the_menus_rows_read_the_table(qt_app):
    from core.settings.context_menu_rows import CONTEXT_MENU_SECTIONS
    from ui.settings_about_tab import runtime_keys_html

    sets = runtime_keys_html()
    for group in RUNTIME_KEY_GROUPS:
        [shown] = [one for one in sets if f">{group.title}<" in one]            # each group whole, in one set
        for row in group.rows:
            assert row.shown in shown and row.does in shown, row.key_id
    tips = {row.row_id: row.tip for section in CONTEXT_MENU_SECTIONS for row in section}
    for row_id, key_id in (("layout_slot", "slot_load"), ("pause", "pause"), ("exit", "exit")):
        assert runtime_key(key_id).said in tips[row_id], row_id


def test_the_keys_fit_the_smallest_settings_window(qt_app, settings_manager):
    """No row is cut off and the page needs no more height than the window has, in the wider face of light themes too."""
    from PySide6.QtCore import QEvent
    from tests._invisible_windows import keep_off_screen
    from tools.shipped_themes import shipped_themes
    from ui.settings_dialog import SettingsDialog
    from ui.settings_theme_runtime import get_active_settings_theme, set_active_settings_theme
    from ui.theme_semantics import settings_theme_is_light
    from pathlib import Path

    before = get_active_settings_theme()
    themes = [entry.theme for entry in shipped_themes(Path(__file__).resolve().parents[1] / "themes")]
    settings_manager.set("sources.folders", ["C:/Wallpapers"])          # without a source closing asks
    dialog = keep_off_screen(SettingsDialog(settings_manager))
    try:
        dialog.resize(dialog.minimumSize())
        dialog.show()
        dialog._switch_tab(dialog._tab_index_for_key("about"))
        for theme in (next(t for t in themes if settings_theme_is_light(t) is light) for light in (False, True)):
            set_active_settings_theme(theme)
            for _ in range(5):
                qt_app.processEvents()
            box = dialog._about_keys_box
            for words in (dialog._about_hotkeys_label, *box.sets):
                assert words.sizeHint().width() <= words.width(), theme.name
                assert words.sizeHint().height() <= words.height(), theme.name
            lines, sets = box.dividers(), [words.geometry() for words in box.sets]
            assert len(lines) == len(sets) - 1 == 3
            for line, left, right in zip(lines, sets, sets[1:]):                # a line between each two, clear of both
                assert line - left.right() > 8 and right.left() - line > 8, theme.name
            assert sets[0].left() > 8 and box.width() - sets[-1].right() > 8, theme.name
            picture = box.grab().toImage()
            at, half = round(lines[0] * picture.devicePixelRatio()), picture.height() // 2
            assert picture.pixelColor(at, half) != picture.pixelColor(at - 3, half), theme.name     # and it is drawn
        for wide in (dialog.minimumWidth(), 2200):       # the logo keeps to the left, Shoogle to the right, above the keys' box
            dialog.resize(wide, dialog.minimumHeight())
            for _ in range(5):
                qt_app.processEvents()
            logo, shoogle, below = (part.geometry() for part in (dialog._about_logo_label, dialog._about_shoogle_label, box))
            assert (logo.left(), shoogle.right()) == (below.left(), below.right()), wide
            assert shoogle.left() - logo.right() >= 24, wide
        from ui.settings_theme_runtime import apply_settings_border_choice
        from core.settings.surface_borders import BORDERLESS, stored_settings_border_choice
        chosen = stored_settings_border_choice()
        try:                                            # without borders the lines between the sets stay
            apply_settings_border_choice(BORDERLESS)
            for theme in themes:
                set_active_settings_theme(theme, force_refresh=True)
                qt_app.processEvents()
                picture = box.grab().toImage()
                at, half = round(box.dividers()[0] * picture.devicePixelRatio()), picture.height() // 2
                beside = picture.pixelColor(at - 4, half).getRgb()
                stands = [max(abs(one - two) for one, two in zip(picture.pixelColor(x, half).getRgb(), beside))
                          for x in (at - 1, at, at + 1)]
                assert max(stands) >= 40, (theme.name, stands)
        finally:
            apply_settings_border_choice(chosen)
    finally:
        set_active_settings_theme(before)
        dialog.close()
        dialog.deleteLater()
        qt_app.sendPostedEvents(None, QEvent.Type.DeferredDelete)


def test_abouts_pictures_are_scaled_again_only_past_a_step(qt_app, settings_manager):
    """Dragging the window's edge a pixel at a time makes them anew at most every dozen pixels, and they stay where they
    were: the logo at the left, Shoogle at the right, clear of one another."""
    from PySide6.QtCore import QEvent
    from tests._invisible_windows import keep_off_screen
    from ui.settings_dialog import SettingsDialog

    settings_manager.set("sources.folders", ["C:/Wallpapers"])          # without a source closing asks
    dialog = keep_off_screen(SettingsDialog(settings_manager))
    try:
        dialog.resize(dialog.minimumWidth(), 1200)                      # high enough for the width to bound them
        dialog.show()
        dialog._switch_tab(dialog._tab_index_for_key("about"))
        for _ in range(5):
            qt_app.processEvents()
        logo, shoogle, box = dialog._about_logo_label, dialog._about_shoogle_label, dialog._about_keys_box
        made, steps = [logo.pixmap().cacheKey()], 48
        for wide in range(dialog.minimumWidth() + 1, dialog.minimumWidth() + 1 + steps):
            dialog.resize(wide, 1200)
            qt_app.processEvents()
            assert (logo.geometry().left(), shoogle.geometry().right()) == (box.geometry().left(), box.geometry().right())
            assert shoogle.geometry().left() - logo.geometry().right() >= 24, wide
            if logo.pixmap().cacheKey() != made[-1]:
                made.append(logo.pixmap().cacheKey())
        assert 2 <= len(made) <= 1 + steps // 12 + 1, len(made)          # they grow, and not at every step
        small = (dialog.minimumWidth(), dialog.minimumHeight())
        for size in (small, (2200, 1300), small):      # and grown, they do not hold the window up
            dialog.resize(*size)
            for _ in range(5):
                qt_app.processEvents()
            assert dialog.size().toTuple() == size
            assert logo.size() == logo.sizeHint() and shoogle.size() == shoogle.sizeHint(), size     # nothing of them cut
    finally:
        dialog.close()
        dialog.deleteLater()
        qt_app.sendPostedEvents(None, QEvent.Type.DeferredDelete)
