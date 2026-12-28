"""The number keys' layout slots show themselves first (``engine/layout_slot_previews.py``, ``Spec.md``): the
first press only shows, the same one again loads or replaces, and the slots' pictures live beside the settings."""
from __future__ import annotations

from types import SimpleNamespace

import pytest
from PySide6.QtCore import QEvent, QObject, QRect, QSize, Qt, Signal
from PySide6.QtGui import QColor, QImage, QKeyEvent

from core.settings.layout_slots import (
    apply_layout_slot, capture_layout_slot, describe_layout_slots, layout_slot_fingerprint, layout_slots_like,
    save_layout_slot, stored_layout_slot,
)
from core.settings.stored_values import freeze
from core.settings.visualizer_mode_registry import get_visualizer_presentation_policy
from core.settings.widget_family_catalog import given_widget_names
from engine import layout_slot_previews as previews
from engine.layout_slot_previews import LayoutSlotPictures, LayoutSlotPreviews, same_as_text
from rendering.custom_layout_contract import CUSTOM_LAYOUT_VERSION
from rendering.quick.layout_slot_preview import GRACE_MS, LayoutSlotPreviewModel, sketch_layout
from rendering.runtime_input import RuntimeInputOwner

WIDGETS = {
    "clock": {"enabled": True, "monitor": "ALL", "position": "Top Right", "display_mode": "digital"},
    "weather": {"enabled": True, "monitor": "1", "position": "Custom", "location": "Oslo"},
    "gmail": {"enabled": False, "monitor": "ALL", "position": "Top Left"},
    "custom_layout": {"displays": {"serial:a": {
        "weather": {"default": {"rect": {"x": 0.1, "y": 0.7, "width": 0.2, "height": 0.2}}}}}},
    "custom_layout_restore": {}, "monitor_bindings": {},
}


class _Shots:
    """``ThreadManager.single_shot`` with a hand on the clock."""

    def __init__(self) -> None:
        self.armed: list[tuple[int, object, SimpleNamespace]] = []

    def __call__(self, delay_ms, work):
        handle = SimpleNamespace(active=True)
        handle.cancel = lambda: setattr(handle, "active", False)
        self.armed.append((delay_ms, work, handle))
        return handle

    def standing(self):
        return [entry for entry in self.armed if entry[2].active]

    def pass_the_grace(self) -> None:
        for _delay, work, handle in self.standing():
            handle.active = False
            work()


class _Window:
    def scene_pixels(self) -> QRect:
        return QRect(0, 0, 3840, 2160)

    def devicePixelRatio(self) -> float:
        return 1.5


class _Threads:
    """Work runs when the test says so, as a worker's does after the press returned."""

    def __init__(self) -> None:
        self.queued: list = []

    def submit_io_task(self, work, *args) -> None:
        self.queued.append((work, args))

    def run(self) -> None:
        queued, self.queued = self.queued, []
        for work, args in queued:
            work(*args)


class _Manager:
    """What ``LayoutSlotPreviews`` asks of its ``DisplayManager``."""

    def __init__(self, displays: int = 1) -> None:
        self.widgets = freeze(WIDGETS)
        self.settings_manager = SimpleNamespace(get=lambda key: self.widgets if key == "widgets" else None)
        self._thread_manager = _Threads()
        self._quick_custom_layout_owner = SimpleNamespace(is_fullscreen=False)
        self.plain = True
        self.loads: list[str] = []
        self.saves: list[str] = []
        self.shots = _Shots()
        self.units = [self._unit(index) for index in range(displays)]
        self.previews = LayoutSlotPreviews(self)
        self.previews._picture_unit = lambda _manager, pressed: pressed or self.units[0]
        self.previews._shows_plain_layout = lambda _manager, _unit: self.plain
        self.layout_slots = SimpleNamespace(load=self._load, save=self._save, previews=self.previews)
        for unit in self.units:
            self.previews.attach(unit)

    def _unit(self, index: int) -> SimpleNamespace:
        keys = RuntimeInputOwner(interaction_mode_provider=lambda: True)
        model = LayoutSlotPreviewModel(screen_index=index, runtime_generation=None, single_shot=self.shots)
        unit = SimpleNamespace(runtime=SimpleNamespace(
            layout_slot_preview=model, input_controller=keys, window=_Window(), exits=[]))
        keys.layout_slot_load_requested.connect(lambda slot: self.previews.load_pressed(unit, slot))
        keys.layout_slot_save_requested.connect(lambda slot: self.previews.save_pressed(unit, slot))
        keys.layout_slot_preview_dismiss_requested.connect(lambda: self.previews.dismiss())
        keys.exit_requested.connect(lambda *_args: unit.runtime.exits.append(True))
        return unit

    def _live_quick_units(self):
        return tuple(self.units)

    def _load(self, slot_id: str) -> bool:
        self.loads.append(slot_id)
        if self._quick_custom_layout_owner.is_fullscreen:
            return False
        self.widgets = freeze(apply_layout_slot(self.widgets, slot_id))
        self.previews.loaded(slot_id, self.widgets)
        return True

    def _save(self, slot_id: str) -> bool:
        self.saves.append(slot_id)
        if self._quick_custom_layout_owner.is_fullscreen:
            return False
        self.widgets = freeze(save_layout_slot(self.widgets, slot_id))
        return True

    def change(self, widget: str, **values) -> None:
        self.widgets = freeze({**self.widgets, widget: {**self.widgets[widget], **values}})

    def press(self, digit: str, *, shift: bool = False, display: int = 0, repeat: bool = False) -> None:
        self.key(Qt.Key(ord(digit)), display=display, repeat=repeat, vk=ord(digit),
                 modifiers=Qt.KeyboardModifier.ShiftModifier if shift else Qt.KeyboardModifier.NoModifier)

    def key(self, key, *, display: int = 0, repeat: bool = False, vk: int = 0,
            modifiers=Qt.KeyboardModifier.NoModifier) -> None:
        event = QKeyEvent(QEvent.Type.KeyPress, key, modifiers, 0, vk, 0, "", repeat)
        self.units[display].runtime.input_controller.handle_key_press(event)

    def card(self, display: int = 0):
        model = self.units[display].runtime.layout_slot_preview
        return model.card if model.showing else None


@pytest.fixture(autouse=True)
def scene_reads(qapp, monkeypatch):
    """The scene's read-backs, delivered by the test."""
    reads: list = []

    class Read(QObject):
        finished = Signal(object)

        def cancel(self) -> None:
            self.cancelled = True

    def read_scene_picture(_window, _region, width, on_frame):
        read = Read()
        reads.append(SimpleNamespace(width=width, deliver=on_frame))
        return read

    monkeypatch.setattr("rendering.quick.scene_picture.read_scene_picture", read_scene_picture)
    monkeypatch.setattr(previews, "_on_the_gui_thread", lambda work, *args: work(*args))
    return reads


@pytest.fixture(autouse=True)
def settling(monkeypatch):
    """The wait between a generation's reveal and the picture it owes."""
    from core.threading.manager import ThreadManager

    shots = _Shots()
    monkeypatch.setattr(ThreadManager, "single_shot", staticmethod(shots))
    return shots


@pytest.fixture
def manager(qapp):
    made = _Manager()
    made.widgets = freeze(save_layout_slot(made.widgets, "3"))
    return made


def _frame(colour: str = "red"):
    def picture() -> QImage:
        image = QImage(QSize(64, 36), QImage.Format.Format_RGB32)
        image.fill(QColor(colour))
        return image
    return SimpleNamespace(picture=picture)


# The keys ------------------------------------------------------------------------------------------------------------

def test_a_digit_shows_its_slot_and_the_same_digit_again_loads_it(manager):
    before = manager.widgets
    manager.press("3")
    assert manager.card().slot_id == "3" and "Press 3 again to load" in manager.card().action
    assert manager.loads == [] and manager.widgets is before, "the first press only shows"
    manager.press("3")
    assert manager.loads == ["3"] and manager.card() is None


def test_another_digit_changes_the_preview_and_is_its_first_press(manager):
    manager.widgets = freeze(save_layout_slot(manager.widgets, "5"))
    for digit in "353":
        manager.press(digit)
        assert manager.card().slot_id == digit
    assert manager.loads == []
    manager.press("3")
    assert manager.loads == ["3"]


def test_after_the_grace_period_the_digit_shows_the_slot_again(manager):
    manager.press("3")
    manager.shots.pass_the_grace()
    assert manager.card() is None
    manager.press("3")
    assert manager.card().slot_id == "3" and manager.loads == []


def test_every_preview_has_the_whole_grace_period(manager):
    manager.press("3")
    manager.press("4")
    assert [delay for delay, _work, _handle in manager.shots.standing()] == [GRACE_MS]
    manager.press("4")                      # an empty slot: shown again, and its time counts anew
    assert len(manager.shots.standing()) == 1 and manager.card().slot_id == "4"


def test_a_held_digit_is_one_press(manager):
    manager.press("3")
    for _repeat in range(5):
        manager.press("3", repeat=True)
    assert manager.loads == [] and manager.card().slot_id == "3"


def test_escape_only_closes_the_preview_and_the_next_one_is_escape_again(manager):
    exits = manager.units[0].runtime.exits
    manager.press("3")
    manager.key(Qt.Key.Key_Escape)
    manager.key(Qt.Key.Key_Escape, repeat=True)
    assert manager.card() is None and exits == [], "a held Escape is still the press that closed it"
    manager.press("3")
    assert manager.loads == [], "a closed preview is not completed"
    manager.key(Qt.Key.Key_Escape)
    manager.key(Qt.Key.Key_Escape)
    assert len(exits) == 1


def test_an_empty_slot_says_how_to_fill_it_and_never_loads(manager):
    for _press in range(3):
        manager.press("4")
        assert "Empty" in manager.card().heading and "Shift+4" in manager.card().action
    assert manager.loads == []


def test_an_empty_slot_saves_at_the_first_press_and_a_used_one_at_the_second(manager):
    manager.press("4", shift=True)
    assert manager.saves == ["4"] and "Saved" in manager.card().heading
    manager.change("weather", position="Top Left")
    kept = manager.widgets
    manager.press("3", shift=True)
    assert manager.saves == ["4"] and manager.widgets is kept, "asking first changes nothing"
    assert "Replace" in manager.card().heading and "Shift+3 again" in manager.card().action
    manager.press("3", shift=True)
    assert manager.saves == ["4", "3"]
    assert layout_slot_fingerprint(stored_layout_slot(manager.widgets, "3")) \
        == layout_slot_fingerprint(capture_layout_slot(manager.widgets))


def test_a_press_of_the_other_kind_never_completes_a_preview(manager):
    manager.press("3")
    manager.press("3", shift=True)
    assert manager.saves == [] and manager.loads == [] and "Replace" in manager.card().heading
    manager.press("3")
    assert manager.saves == [] and manager.loads == [] and "again to load" in manager.card().action


def test_a_digit_right_after_a_save_shows_the_slot_first(manager):
    manager.press("4", shift=True)
    manager.press("4")
    assert manager.loads == [] and "again to load" in manager.card().action


def test_fullscreen_edit_refuses_as_before_and_shows_nothing(manager):
    manager._quick_custom_layout_owner.is_fullscreen = True
    manager.press("3")
    manager.press("3", shift=True)
    assert manager.card() is None and (manager.loads, manager.saves) == (["3"], ["3"])


def test_each_display_has_its_own_preview_and_escape_closes_them_all(qapp):
    manager = _Manager(displays=2)
    manager.widgets = freeze(save_layout_slot(manager.widgets, "3"))
    manager.press("3", display=0)
    manager.press("3", display=1)
    assert manager.loads == [] and manager.card(0) and manager.card(1), "one display's press never completes the other's"
    manager.key(Qt.Key.Key_Escape, display=1)
    assert manager.card(0) is None and manager.card(1) is None
    assert not manager.units[1].runtime.exits


# Duplicates ----------------------------------------------------------------------------------------------------------

def test_a_duplicate_is_named_in_the_preview_and_after_the_save(manager):
    manager.press("5", shift=True)
    assert manager.card().same_as == same_as_text(("3",)) == "Same as slot 3"
    manager.press("3")
    assert manager.card().same_as == "Same as slot 5"
    manager.change("weather", position="Top Left")
    manager.press("6", shift=True)
    assert manager.card().same_as == ""


def test_a_replace_warns_only_when_it_destroys_the_only_copy(manager):
    manager.press("5", shift=True)
    manager.press("3", shift=True)
    card = manager.card()
    assert "slot 5" in card.aside and "lost" not in card.aside and not card.loses
    assert card.same_as == "", "said once"
    manager.press("6", shift=True)
    manager.press("3", shift=True)
    assert "slots 5 and 6" in manager.card().aside
    manager.change("weather", position="Top Left")
    manager.press("7", shift=True)
    manager.press("7", shift=True)
    assert "lost" in manager.card().aside and manager.card().loses


@pytest.mark.parametrize("card", ("#fdfeff", "#f6dde9", "#262e34", "#0c0c10"))
def test_what_a_replace_says_reads_on_light_and_dark_cards(qapp, card):
    """One colour for the large line and the small one: it reads as small text without either being corrected."""
    from rendering.quick.layout_slot_preview import _warning_on
    from ui.settings_theme_spec import Rgba
    from ui.theme_semantics import contrast_ratio

    warning = _warning_on(QColor(card))
    assert contrast_ratio(Rgba(*warning.getRgb()), Rgba(*QColor(card).getRgb())) >= 4.5
    assert warning.saturationF() > 0.2, "still a warning, not black or white"


def test_the_names_never_run_into_the_note_beside_them(manager):
    """The line of names ends with a whole name and the number of those left out, however long the line is."""
    from core.settings.widget_family_catalog import get_widget_member_label

    many = ("clock", "clock2", "clock3", "weather", "media", "gmail", "reddit", "reddit2", "system_stats", "steam")
    manager.widgets = freeze({**manager.widgets, **{name: {"enabled": True} for name in many}})
    known = {get_widget_member_label(name) for name in many} | set(given_widget_names(manager.widgets).values())
    lines = []
    for slot in ("6", "7"):
        manager.press(slot, shift=True)
        manager.press("6")
        assert bool(manager.card().same_as) is (slot == "7")
        lines.append(manager.card().names)
        counted, _colon, names = lines[-1].partition(": ")
        listed, _plus, more = names.rpartition(" +")
        assert counted.split()[0] == str(len(listed.split(", ")) + int(more)) and set(listed.split(", ")) <= known
    assert len(lines[1]) < len(lines[0]) <= previews.NAMES_LENGTH


def test_layouts_are_compared_by_what_a_load_would_apply(qapp):
    widgets = save_layout_slot(save_layout_slot(freeze(WIDGETS), "1"), "2")
    # A widget the older slot does not know loads switched off, so a slot that says so is the same layout.
    first = widgets["layout_slots"]["slots"]["1"]
    first["widgets"].pop("gmail")
    assert layout_slots_like(widgets, "1") == ("2",)
    first["widgets"]["clock"]["position"] = "Center"
    assert layout_slots_like(widgets, "1") == ()


# The pictures ----------------------------------------------------------------------------------------------------------

@pytest.fixture
def pictures(tmp_path, manager):
    owner = LayoutSlotPictures(tmp_path / "layout_slots")
    manager.previews.set_pictures(owner)
    manager.previews.revealed()
    manager._thread_manager.run()
    return owner


def _files(owner: LayoutSlotPictures) -> list[str]:
    return sorted(path.name for path in owner._folder.iterdir()) if owner._folder.exists() else []


def test_a_save_keeps_the_frame_from_before_its_note_and_only_that_writes(manager, pictures, scene_reads):
    manager.press("4", shift=True)
    assert len(scene_reads) == 1 and _files(pictures) == []
    scene_reads[0].deliver(_frame())
    assert _files(pictures) == [], "written by a worker, not by the key press"
    manager._thread_manager.run()
    fingerprint = layout_slot_fingerprint(stored_layout_slot(manager.widgets, "4"))
    assert _files(pictures) == [f"slot_4_{fingerprint}.jpg"]
    assert manager.units[0].runtime.layout_slot_preview.picture == pictures.url("4", fingerprint) != ""


def test_a_save_after_a_preview_takes_the_frame_from_before_it(manager, pictures, scene_reads):
    manager.press("4")
    scene_reads[0].deliver(_frame())
    manager.press("4", shift=True)
    manager._thread_manager.run()
    assert len(scene_reads) == 1 and len(_files(pictures)) == 1


def test_showing_slots_writes_nothing(manager, pictures, scene_reads):
    for digit in "3434":
        manager.press(digit)
        manager.key(Qt.Key.Key_Escape)
    for read in scene_reads:
        read.deliver(_frame())
    manager._thread_manager.run()
    assert _files(pictures) == []


def test_a_slot_saved_again_has_one_picture_and_a_changed_slot_none(manager, pictures, scene_reads):
    def save(digit: str) -> None:
        manager.press(digit, shift=True)
        if manager.card().action:
            manager.press(digit, shift=True)
        for read in scene_reads:
            read.deliver(_frame())
        scene_reads.clear()
        manager._thread_manager.run()
        manager.shots.pass_the_grace()
        manager.units[0].runtime.layout_slot_preview.slidOut()

    save("4")
    first = _files(pictures)
    manager.change("weather", position="Top Left")
    save("4")
    assert len(_files(pictures)) == 1 and _files(pictures) != first
    manager.press("4")
    assert manager.card().picture
    # The slot is given another layout somewhere else (Settings, an import): its picture shows a layout it no longer has.
    given = save_layout_slot(freeze({**manager.widgets, "weather": {"enabled": True, "position": "Center"}}), "4")
    manager.widgets = freeze({**manager.widgets, "layout_slots": given["layout_slots"]})
    manager.press("3")
    manager.press("4")
    assert manager.card().picture == ""
    # The slot is emptied somewhere else: the next generation's check removes its picture.
    manager.widgets = freeze({**manager.widgets, "layout_slots": {"version": 1, "slots": {}}})
    pictures.check(manager.widgets["layout_slots"], manager._thread_manager)
    manager._thread_manager.run()
    assert _files(pictures) == []


def test_a_slot_without_a_picture_gets_one_from_the_generation_that_shows_it(manager, pictures, scene_reads,
                                                                             settling):
    manager.press("3")
    assert manager.card().picture == "" and manager.card().sketch
    manager.press("3")
    scene_reads.clear()
    owed = pictures.owed
    assert owed is not None and owed[0] == "3"
    manager.previews.retire()

    after = _Manager()
    # The start binds a widget the slot was saved without: a load of it still shows this slot.
    after.widgets = freeze({**manager.widgets, "monitor_bindings": {"gmail": {"monitor": "1", "screen": "serial:a"}}})
    after.previews.set_pictures(pictures)
    after._thread_manager.run()
    after.previews.revealed()
    settling.pass_the_grace()
    scene_reads[-1].deliver(_frame())
    after._thread_manager.run()
    assert len(_files(pictures)) == 1 and pictures.owed is None
    after.press("3")
    assert after.card().picture


def test_a_second_load_before_the_first_ones_cards_settle_still_gets_its_picture(manager, pictures, scene_reads, settling):
    """A load keeps the displays, so the first load's wait is still running when the second one is made."""
    manager.press("3")
    manager.press("3")
    scene_reads.pop().deliver(None)
    manager.units[0].runtime.layout_slot_preview.slidOut()
    manager.previews.revealed()
    assert len(settling.standing()) == 1
    manager.change("weather", position="Center")
    manager.widgets = freeze(save_layout_slot(manager.widgets, "4"))
    manager.previews.loaded("4", manager.widgets)
    manager.previews.revealed()
    settling.pass_the_grace()
    assert scene_reads and pictures.owed is None, "the first load's wait took the second one's turn"


def test_a_displays_start_reads_no_pictures_folder(manager, tmp_path, monkeypatch):
    asked = []
    monkeypatch.setattr(manager._thread_manager, "submit_io_task", lambda task, *_args, **_kwargs: asked.append(task))
    owner = LayoutSlotPictures(tmp_path / "layout_slots")
    manager.previews.set_pictures(owner)
    assert asked == [], "read while the display still starts"
    manager.previews.revealed()
    assert asked == [owner._compare_folder]


def test_a_layout_changed_since_is_not_pictured(manager, pictures, scene_reads, settling):
    manager.press("3")
    manager.press("3")
    scene_reads.pop().deliver(None)
    manager.previews.revealed()
    assert pictures.owed is not None, "the frame that came after the load took its turn"
    manager.change("weather", position="Center")
    settling.pass_the_grace()
    assert scene_reads == [] and pictures.owed is None


def test_a_covered_scene_is_not_pictured(manager, pictures, scene_reads):
    manager.plain = False
    manager.press("4", shift=True)
    assert scene_reads == [] and pictures.owed is not None and manager.card().sketch


def test_a_picture_never_leaves_its_folder_with_the_settings(tmp_path, qapp):
    """It can show mail and feeds: an exported settings file and every backup the store makes go without it."""
    from core.settings.persistence import flush_and_close_settings_persistence
    from core.settings.settings_manager import SettingsManager

    def open_settings():
        return SettingsManager(organization="TestOrg", application="Pictures", storage_base_dir=tmp_path / "home")

    settings = open_settings()
    settings.set("widgets", save_layout_slot(freeze({**WIDGETS, "gmail": {"enabled": True}}), "3"))
    folder = settings.get_settings_dir() / previews.PICTURES_FOLDER
    folder.mkdir()
    fingerprint = layout_slot_fingerprint(stored_layout_slot(settings.get("widgets"), "3"))
    picture = folder / previews._picture_name("3", fingerprint)
    picture.write_bytes(b"a mail's subject")
    assert settings.export_to_sst(str(tmp_path / "exported.sst"))
    settings._write_migration_backup({"widgets": dict(settings.get("widgets"))})
    flush_and_close_settings_persistence(timeout=5.0)
    settings.get_storage_path().write_bytes(b"{ refused")
    open_settings().set("ui.last_tab_index", 1)
    flush_and_close_settings_persistence(timeout=5.0)

    left = [path for path in tmp_path.rglob("*") if path.is_file() and path != picture]
    assert any("backups" in path.parts for path in left) and any(path.name == "exported.sst" for path in left)
    for path in left:
        content = path.read_bytes()
        assert path.suffix not in {".jpg", ".png"} and b"a mail's subject" not in content, path
        assert picture.name.encode() not in content, path
    assert picture.exists()


# The sketch ------------------------------------------------------------------------------------------------------------

def _sketch(displays, **sections):
    """What slot 1 shows of these cards, by name."""
    widgets = freeze({**WIDGETS, **{name: {"enabled": True, "monitor": "ALL", "position": "Custom", **section}
                                    for name, section in sections.items()},
                      "custom_layout": {"version": CUSTOM_LAYOUT_VERSION, "displays": displays}})
    saved = save_layout_slot(widgets, "1")
    return {row["name"]: row for row in sketch_layout(stored_layout_slot(saved, "1"), saved)}


def _at(x, y, width=0.2, height=0.1, size=None):
    return {"rect": {"x": x, "y": y, "width": width, "height": height}, "size_payload": size or {}}


def test_the_sketch_shows_the_cards_where_the_slot_puts_them(qapp):
    rows = _sketch({"serial:a": {"clock": {"digital": _at(0.5, 0.25), "analog": _at(0.0, 0.0)}}},
                   clock={"display_mode": "digital"})
    assert set(rows) == {"Clock"}, "a card that is off, or was never moved, is not drawn: nothing says where it goes"
    assert (rows["Clock"]["x"], rows["Clock"]["y"], rows["Clock"]["width"]) == (0.5, 0.25, 0.2)
    assert rows["Clock"]["drawing"] == "digital"


def test_a_place_the_layout_does_not_use_is_not_drawn(qapp):
    rows = _sketch({"serial:a": {"clock": {"digital": _at(0.5, 0.25)}, "gmail": {"default": _at(0.1, 0.1)}}},
                   clock={"display_mode": "digital", "position": "Top Right"}, gmail={})
    assert set(rows) == {"Gmail"}, "the Clock was moved once, and stands at a named position now"


def test_a_second_clock_has_the_first_ones_face(qapp):
    places = {"digital": _at(0.5, 0.25), "analog": _at(0.1, 0.1)}
    (row,) = _sketch({"serial:a": {"clock2": places}}, clock={"display_mode": "analog", "enabled": False},
                     clock2={}).values()
    assert row["drawing"] == "analog" and row["x"] == 0.1


@pytest.mark.parametrize("mode", ("spectrum", "sphere"))
def test_the_visualizer_is_drawn_where_this_mode_has_it(qapp, mode):
    from core.settings.visualizer_mode_registry import get_visualizer_layout_profile

    rows = _sketch({"serial:a": {"spotify_visualizer": {
        profile: _at(0.1 if profile == get_visualizer_layout_profile(mode) else 0.6, 0.5)
        for profile in ("planar", "3d:sphere")}}}, spotify_visualizer={"mode": mode})
    row = rows["Visualizer"]
    assert row["x"] == 0.1 and row["drawing"] == "bars" and row["bare"] is (mode == "sphere")


def test_the_visualizer_has_the_shape_it_is_drawn_in(qapp):
    """A framed one is as wide as it was saved and as high as its world makes it; a free stage is what was saved."""
    from widgets.spotify_visualizer.presentation_geometry import resolve_visualizer_presentation

    def drawn(mode, profile, **size):
        place = _at(0.5, 0.1, 0.25, 0.5, {"width": 500, "height": 750, **size})        # of a 2000 x 1500 display
        row = _sketch({"serial:a": {"spotify_visualizer": {profile: place}}}, spotify_visualizer={"mode": mode})
        return row["Visualizer"]["width"] * 2000, row["Visualizer"]["height"] * 1500

    for size in ({}, {"viewport_extent": [600, 900]}, {"viewport_extent": [900, 300]}):
        world = size.get("viewport_extent", (420.0, 280.0))
        app = resolve_visualizer_presentation(
            policy=get_visualizer_presentation_policy("spectrum"), display_size=(2000, 1500), viewport_extent=world,
            uniform_visual_scale=500 / world[0], border_width=0, corner_radius=0, content_inset=0,
            background_color=(0, 0, 0, 0), border_color=(0, 0, 0, 0), shadow_enabled=False, shadow_color=(0, 0, 0, 0),
            shadow_blur=0, shadow_offset=(0, 0), shadow_spread=0, shadow_extensions=(0, 0, 0, 0))
        assert drawn("spectrum", "planar", **size) == pytest.approx(app.outer_rect[2:])
    assert drawn("sphere", "3d:sphere", viewport_extent=[900, 300]) == pytest.approx((500, 750))


def test_cards_are_called_what_their_headers_say_everywhere(qapp):
    rows = _sketch({"serial:a": {"reddit": {"default": _at(0.1, 0.1)}, "media": {"default": _at(0.4, 0.1)},
                                 "system_audio_osd": {"default": _at(0.7, 0.1)}}},
                   reddit={"subreddit": "https://www.reddit.com/r/all"}, media={"provider": "musicbee"},
                   system_audio_osd={})
    assert set(rows) == {"r/all", "MusicBee"}, "the volume display is no card of the layout"
    assert all(row["logo"] for row in rows.values())
    widgets = save_layout_slot(freeze({**WIDGETS, "reddit": {"enabled": True, "subreddit": "all"},
                                       "system_audio_osd": {"enabled": True}}), "1")
    slot = describe_layout_slots(widgets["layout_slots"], given_widget_names(widgets))[0]
    assert "r/all" in slot.widgets and len(slot.widgets) == 3


def test_a_layout_nobody_moved_is_named_and_not_drawn(manager):
    manager.widgets = save_layout_slot(freeze({**manager.widgets, "custom_layout": {"displays": {}}}), "6")
    manager.press("6")
    card = manager.card()
    assert card.names and card.action and not card.sketch and not card.pictured
