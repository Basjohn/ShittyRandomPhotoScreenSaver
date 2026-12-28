"""The one selected Appearance Theme (``ui/appearance_selection.py``) and its catalogue and snapshots.

One choice is one drawing and one write, whatever made it; a choice that cannot be drawn is kept and told, never
replaced; and a theme of the user's own travels whole in an exported snapshot.
"""
from __future__ import annotations

from dataclasses import replace
import json

import pytest

from core.settings.settings_manager import SettingsManager
from tests._appearance_pack import Pack
import ui.appearance_catalog as catalogs
import ui.appearance_selection as selection
from ui.appearance_active import get_active_appearance
from ui.appearance_catalog import (
    AppearanceFolders, appearance_filename, appearance_folders, get_current_appearance_catalog, open_appearance_catalog,
    shipped_appearance_id,
)
from ui.appearance_user_files import save_user_document, user_document
from ui.appearance_projection import project_appearance
from ui.appearance_selection import (
    activate_persisted_appearance, custom_appearance, edit_widget_color, read_appearance_state,
    rederive_active_appearance, resolve_stored_appearance, select_appearance, toggle_favourite,
)
from ui.appearance_theme import load_appearance_file
from ui.appearance_transport import take_import_note
from ui.settings_theme_runtime import subscribe_settings_theme
from ui.settings_theme_spec import Rgba
from ui.widget_theme_active import subscribe_widget_theme

ALPHA, BETA = shipped_appearance_id("Alpha [Duo] [Glass]"), shipped_appearance_id("Beta [Mica]")


@pytest.fixture
def pack(tmp_path, monkeypatch):
    made = Pack(tmp_path / "pack" / "themes")
    monkeypatch.setattr("ui.settings_theme_paths._source_themes_directory", lambda: made.root)
    return made


def profile(tmp_path, name: str) -> SettingsManager:
    return SettingsManager(organization="Test", application=f"Appearance{name}", storage_base_dir=tmp_path / name)


@pytest.fixture
def settings(pack, tmp_path):
    made = profile(tmp_path, "one")
    activate_persisted_appearance(made)
    return made


@pytest.fixture
def heard():
    calls = []
    off = [subscribe_settings_theme(lambda theme: calls.append("window")),
           subscribe_widget_theme(lambda theme: calls.append("widgets"))]
    yield calls
    for unsubscribe in off:
        unsubscribe()


@pytest.fixture
def notices(settings):
    keys = []
    settings.settings_changed.connect(lambda key, _value: keys.append(key))
    return keys


def mine(settings, theme_id=ALPHA, name="Mine"):
    """A theme of the user's own, saved in the profile's folder."""
    theme = user_document(replace(get_current_appearance_catalog().entry_by_id(theme_id).theme, name=name))
    return theme, save_user_document(theme, appearance_folders(settings).user)


# Choosing -----------------------------------------------------------------------------------------------------------------

def test_a_choice_draws_once_and_writes_once(settings, heard, notices):
    select_appearance(settings, BETA)
    assert heard == ["window", "widgets"] and len(notices) == 1
    assert read_appearance_state(settings).selected_id == BETA == get_active_appearance().theme_id
    select_appearance(settings, BETA)
    assert heard == ["window", "widgets"] and len(notices) == 1


def test_a_theme_that_only_has_another_name_draws_nothing_again(settings, heard):
    select_appearance(settings, ALPHA)
    theme, _path = mine(settings)
    activate_persisted_appearance(settings)
    heard.clear()
    select_appearance(settings, theme.theme_id)
    assert heard == [] and get_active_appearance().name == "Mine"


@pytest.mark.parametrize("fails", ["the write", "a widget"])
def test_a_choice_that_fails_leaves_the_store_and_the_drawing_alone(settings, monkeypatch, fails):
    select_appearance(settings, ALPHA)
    before = get_active_appearance()
    if fails == "the write":
        real = settings.set

        def broken(key, value):
            real(key, value)
            if value == BETA:
                raise OSError("the store said no")
        monkeypatch.setattr(settings, "set", broken)
    else:
        def listener(theme):
            if theme.theme_id == BETA:
                raise OSError("a widget said no")
        monkeypatch.setattr("ui.widget_theme_active._listeners", [listener])
    with pytest.raises(OSError, match="said no"):
        select_appearance(settings, BETA)
    assert get_active_appearance() is before
    assert read_appearance_state(settings).selected_id == ALPHA


def test_a_theme_that_is_not_there_changes_nothing(settings, heard, notices):
    for wanted in ("srpss:nowhere", "custom", ""):
        with pytest.raises(ValueError):
            select_appearance(settings, wanted)
    assert heard == [] and notices == []


def test_a_chosen_file_that_goes_missing_stays_chosen_until_it_is_back(settings, pack):
    select_appearance(settings, ALPHA)
    path = pack.root / appearance_filename(ALPHA)
    content = path.read_bytes()
    path.unlink()
    activate_persisted_appearance(settings)
    assert get_active_appearance() is catalogs.BUILTIN_APPEARANCE
    assert ALPHA in resolve_stored_appearance(settings).error and read_appearance_state(settings).selected_id == ALPHA
    path.write_bytes(content)
    activate_persisted_appearance(settings)
    assert get_active_appearance().theme_id == ALPHA and not resolve_stored_appearance(settings).error


def test_a_favourite_draws_nothing(settings, heard):
    assert toggle_favourite(settings, BETA) == {BETA} == set(read_appearance_state(settings).favourites)
    assert toggle_favourite(settings, BETA) == set() and heard == []


# Editing one colour ----------------------------------------------------------------------------------------------------------

def test_a_colour_edit_makes_a_working_copy_in_one_write_and_leaves_the_window_alone(settings, heard, notices):
    select_appearance(settings, ALPHA)
    shipped = get_active_appearance()
    del heard[:], notices[:]
    edited = edit_widget_color(settings, "card.border", Rgba(1, 2, 3, 4))
    assert heard == ["widgets"] and len(notices) == 1
    assert get_active_appearance() is edited and edited.settings == shipped.settings
    changed = {role for role, color in shipped.widgets.colors.items() if edited.widgets.colors[role] != color}
    assert changed == {"card.border"}
    assert custom_appearance(read_appearance_state(settings)) == edited == resolve_stored_appearance(settings).theme
    again = edit_widget_color(settings, "card.background", Rgba(9, 9, 9, 9))
    assert again.name == edited.name and again.widgets.colors["card.border"] == Rgba(1, 2, 3, 4)
    assert get_current_appearance_catalog().entry_by_id(ALPHA).theme == shipped


def test_a_colour_edit_does_not_move_the_colours_that_followed_the_edited_one(settings):
    """The theme names only the accent; everything that takes the accent keeps it when the user edits the accent."""
    from ui.widget_theme_spec import WIDGET_THEME_CORE_COLOR_ROLES
    from ui.widget_visual_roles import resolve_widget_visual_color
    shipped = get_current_appearance_catalog().entry_by_id(ALPHA).theme
    accent = Rgba(200, 10, 10, 255)
    colors = {role: shipped.widgets.colors[role] for role in WIDGET_THEME_CORE_COLOR_ROLES}
    theme = user_document(replace(shipped, name="Sparse",
                                  widgets=replace(shipped.widgets, colors={**colors, "widget.accent": accent})))
    save_user_document(theme, appearance_folders(settings).user)
    activate_persisted_appearance(settings)
    select_appearance(settings, theme.theme_id)
    edited = edit_widget_color(settings, "widget.accent", Rgba(1, 2, 3, 4)).widgets.colors
    before = project_appearance(theme)[1]
    followers = set(edited) - set(theme.widgets.colors)
    assert any(edited[role] == accent for role in followers)
    for role in followers:
        assert edited[role] == resolve_widget_visual_color(before, role, fallback=Rgba(0, 0, 0, 0)).color, role
    assert edited["widget.accent"] == Rgba(1, 2, 3, 4)


@pytest.mark.parametrize("stored", ["{", "not a theme", '{"format": "srpss.appearance-theme"}', {"name": "a mapping"}, 7, None])
def test_an_edited_theme_nobody_can_read_draws_the_default_and_says_so(settings, stored):
    select_appearance(settings, ALPHA)
    kept = read_appearance_state(settings)
    settings.set("appearance", {**settings.get("appearance"), "selected_id": "custom", "custom": stored})
    resolution = resolve_stored_appearance(settings)
    assert resolution.theme is catalogs.BUILTIN_APPEARANCE and "edited theme cannot be read" in resolution.error
    assert custom_appearance(read_appearance_state(settings)) is None
    activate_persisted_appearance(settings)
    assert get_active_appearance() is catalogs.BUILTIN_APPEARANCE
    select_appearance(settings, ALPHA)
    assert read_appearance_state(settings).selected_id == kept.selected_id and get_active_appearance().theme_id == ALPHA


# Following the store ----------------------------------------------------------------------------------------------------------

def test_reset_and_a_rewritten_store_draw_once_and_write_nothing(settings, heard, notices):
    default = read_appearance_state(settings).selected_id
    edit_widget_color(settings, "card.border", Rgba(1, 2, 3, 4))
    select_appearance(settings, BETA)
    settings.reset_to_defaults()
    del heard[:], notices[:]
    rederive_active_appearance(settings)
    assert heard == ["window", "widgets"] and notices == []
    assert get_active_appearance().theme_id == default
    assert custom_appearance(read_appearance_state(settings)) is None
    rederive_active_appearance(settings)
    assert heard == ["window", "widgets"]


def test_a_session_revert_brings_the_theme_back_with_its_working_copy(settings):
    from core.settings.store_write_back import write_back_store_values
    select_appearance(settings, ALPHA)
    edited = edit_widget_color(settings, "card.border", Rgba(1, 2, 3, 4))
    before = {key: settings.peek_store_key(key) for key in ("appearance.selected_id", "appearance.custom")}
    settings.set("appearance", {**settings.get("appearance"), "selected_id": BETA, "custom": ""})
    rederive_active_appearance(settings)
    assert get_active_appearance().theme_id == BETA
    write_back_store_values(settings, before)
    rederive_active_appearance(settings)
    assert get_active_appearance() == edited
    assert read_appearance_state(settings).selected_id == "custom"


def test_only_what_draws_counts_as_a_changed_theme():
    from core.settings.session_changes import keys_needing_runtime_rebuild
    assert keys_needing_runtime_rebuild(["appearance.favourites", "appearance.conversion"]) == []
    for key in ("appearance.selected_id", "appearance.custom", "appearance"):
        assert keys_needing_runtime_rebuild([key]) == [key]


# The catalogue ----------------------------------------------------------------------------------------------------------------

def test_a_start_reads_the_selected_file_only_and_a_reader_gets_the_whole_list(pack, monkeypatch):
    read = []
    real = catalogs.load_appearance_file
    monkeypatch.setattr(catalogs, "load_appearance_file", lambda path: read.append(path.name) or real(path))
    folders = AppearanceFolders(pack.root)
    opened = open_appearance_catalog(folders, ALPHA)
    assert read == [appearance_filename(ALPHA)] and opened.entry_by_id(ALPHA)
    whole = get_current_appearance_catalog()
    assert sorted(read) == sorted(path.name for path in pack.root.glob("*.srappearance"))
    assert whole == catalogs.build_appearance_catalog(folders)
    read.clear()
    open_appearance_catalog(folders, "custom")
    assert read == []
    while catalogs.complete_appearance_catalog_step():
        pass
    assert get_current_appearance_catalog() == whole


def test_a_selected_document_under_another_file_name_is_found(pack):
    path = pack.root / appearance_filename(ALPHA)
    path.rename(pack.root / "renamed-by-hand.srappearance")
    assert open_appearance_catalog(AppearanceFolders(pack.root), ALPHA).entry_by_id(ALPHA)


@pytest.mark.parametrize("claimed", [catalogs.BUILTIN_APPEARANCE_ID, "custom", "user:../elsewhere"])
def test_a_file_that_claims_an_id_no_file_can_have_is_refused_and_named(pack, tmp_path, claimed):
    mine = tmp_path / "mine"
    mine.mkdir()
    copy = json.loads((pack.root / appearance_filename(ALPHA)).read_text(encoding="utf-8"))
    (mine / "claims.srappearance").write_text(json.dumps({**copy, "theme_id": claimed, "name": "Impostor"}), encoding="utf-8")
    catalog = catalogs.build_appearance_catalog(AppearanceFolders(pack.root, mine))
    assert "Impostor" not in [entry.name for entry in catalog.entries]
    assert catalog.entry_by_id(catalogs.BUILTIN_APPEARANCE_ID).theme is catalogs.BUILTIN_APPEARANCE
    assert [issue.source_path.name for issue in catalog.issues] == ["claims.srappearance"]
    assert claimed in catalog.issues[0].error


def test_a_catalogue_leaves_with_its_dialog_and_never_a_newer_one(settings):
    select_appearance(settings, ALPHA)
    first = activate_persisted_appearance(settings)
    second = activate_persisted_appearance(settings)
    assert not catalogs.release_appearance_catalog(first)
    get_current_appearance_catalog()                                     # a reader completed it meanwhile
    assert catalogs.release_appearance_catalog(second)
    assert [entry.theme_id for entry in get_current_appearance_catalog().entries] == [catalogs.BUILTIN_APPEARANCE_ID, ALPHA]


# Snapshots ----------------------------------------------------------------------------------------------------------------------

def test_a_users_theme_travels_with_the_snapshot(settings, pack, tmp_path):
    theme, _path = mine(settings)
    activate_persisted_appearance(settings)
    select_appearance(settings, theme.theme_id)
    file = tmp_path / "out.sst"
    assert settings.export_to_sst(str(file))

    other = profile(tmp_path, "other")
    activate_persisted_appearance(other)
    folder = appearance_folders(other).user
    assert not folder.exists() and read_appearance_state(other).selected_id != theme.theme_id
    assert other.import_from_sst(str(file))
    rederive_active_appearance(other)
    assert get_active_appearance() == theme == load_appearance_file(folder / appearance_filename(theme.theme_id))
    assert take_import_note(other) == ""
    assert "document" not in (other.get("appearance") or {})


@pytest.mark.parametrize("merge", (True, False))
def test_a_file_that_does_not_fit_leaves_no_theme_behind(settings, pack, tmp_path, merge):
    """The import says it failed, so nothing of the file may stay, its theme no more than its settings."""
    theme, _path = mine(settings)
    activate_persisted_appearance(settings)
    select_appearance(settings, theme.theme_id)
    file = tmp_path / "out.sst"
    assert settings.export_to_sst(str(file))
    document = json.loads(file.read_text(encoding="utf-8"))
    document["snapshot"]["widgets"] = "not a section"
    file.write_text(json.dumps(document), encoding="utf-8")

    other = profile(tmp_path, "other")
    activate_persisted_appearance(other)
    folder, before = appearance_folders(other).user, read_appearance_state(other)
    assert other.import_from_sst(str(file), merge=merge) is False
    assert not folder.exists() and read_appearance_state(other) == before


def test_an_imported_theme_never_replaces_a_file_its_user_edited(settings, tmp_path):
    theme, path = mine(settings)
    activate_persisted_appearance(settings)
    select_appearance(settings, theme.theme_id)
    toggle_favourite(settings, theme.theme_id)
    file = tmp_path / "out.sst"
    assert settings.export_to_sst(str(file))
    payload = json.loads(path.read_text(encoding="utf-8"))
    payload["widgets"]["colors"]["card.border"] = [9, 8, 7, 255]
    path.write_text(json.dumps(payload), encoding="utf-8")
    edited = path.read_bytes()
    assert settings.import_from_sst(str(file))
    rederive_active_appearance(settings)
    state = read_appearance_state(settings)
    assert path.read_bytes() == edited and state.selected_id != theme.theme_id
    assert state.favourites == (state.selected_id,)
    drawn, wanted = project_appearance(get_active_appearance()), project_appearance(theme)
    assert drawn[0].draws_like(wanted[0]) and drawn[1].draws_like(wanted[1])


def test_a_theme_file_edited_by_hand_travels_under_the_id_of_what_it_holds(settings, tmp_path):
    theme, path = mine(settings)
    payload = json.loads(path.read_text(encoding="utf-8"))
    payload["widgets"]["colors"]["card.border"] = [9, 8, 7, 255]
    path.write_text(json.dumps(payload), encoding="utf-8")
    edited = load_appearance_file(path)
    activate_persisted_appearance(settings)
    select_appearance(settings, theme.theme_id)
    toggle_favourite(settings, theme.theme_id)
    file = tmp_path / "out.sst"
    assert settings.export_to_sst(str(file))

    other = profile(tmp_path, "other")
    activate_persisted_appearance(other)
    assert other.import_from_sst(str(file))
    rederive_active_appearance(other)
    state = read_appearance_state(other)
    assert take_import_note(other) == "" and state.favourites == (state.selected_id,)
    assert state.selected_id == user_document(edited).theme_id != theme.theme_id
    drawn, wanted = project_appearance(get_active_appearance()), project_appearance(edited)
    assert drawn[0].draws_like(wanted[0]) and drawn[1].draws_like(wanted[1])

    assert settings.import_from_sst(str(file))                        # where it came from, it is the file itself
    assert read_appearance_state(settings).selected_id == theme.theme_id
    assert list(path.parent.glob("*.srappearance")) == [path]


def test_an_edited_theme_nobody_can_read_is_not_imported(settings, tmp_path):
    edit_widget_color(settings, "card.border", Rgba(1, 2, 3, 4))
    file = tmp_path / "out.sst"
    assert settings.export_to_sst(str(file))
    _altered(file, lambda snapshot: snapshot["appearance"].update(custom="{"))
    select_appearance(settings, BETA)
    assert settings.import_from_sst(str(file))
    assert read_appearance_state(settings).selected_id == BETA and "was kept" in take_import_note(settings)


def _altered(file, change):
    payload = json.loads(file.read_text(encoding="utf-8"))
    change(payload["snapshot"])
    file.write_text(json.dumps(payload), encoding="utf-8")


def _in_the_document(snapshot, change):
    document = json.loads(snapshot["appearance"]["document"])
    change(document)
    snapshot["appearance"]["document"] = json.dumps(document)


@pytest.mark.parametrize("change", [
    lambda snapshot: snapshot["appearance"].pop("document"),
    lambda snapshot: _in_the_document(snapshot, lambda document: document.update(theme_id="user:0000000000000000")),
    lambda snapshot: _in_the_document(snapshot, lambda document: document.pop("widgets")),
    lambda snapshot: snapshot["appearance"].update(selected_id="user:0000/../../elsewhere"),
], ids=["absent", "not what its ID names", "malformed", "a path"])
@pytest.mark.parametrize("merge", [True, False], ids=["merge", "replace"])
def test_a_snapshot_theme_that_cannot_be_brought_in_keeps_the_current_one_and_the_rest_arrives(
        settings, tmp_path, change, merge):
    theme, _path = mine(settings)
    activate_persisted_appearance(settings)
    select_appearance(settings, theme.theme_id)
    settings.set("timing.interval", 77)
    file = tmp_path / "out.sst"
    assert settings.export_to_sst(str(file))
    _altered(file, change)
    other = profile(tmp_path, "other")
    activate_persisted_appearance(other)
    toggle_favourite(other, BETA)
    edited = edit_widget_color(other, "card.border", Rgba(1, 2, 3, 4))
    select_appearance(other, BETA)
    before = read_appearance_state(other)
    assert other.import_from_sst(str(file), merge=merge)
    assert read_appearance_state(other) == before and before.selected_id == BETA and other.get("timing.interval") == 77
    assert custom_appearance(before) == edited
    assert "current theme was kept" in take_import_note(other)
    folder = appearance_folders(other).user
    assert not folder.exists() or not list(folder.iterdir())


def test_a_snapshot_of_an_older_version_brings_its_pair(settings, pack, tmp_path):
    file = tmp_path / "older.sst"
    assert settings.export_to_sst(str(file))
    older = pack.older_settings("Alpha [Duo] [Glass]", "Beta [Mica]")

    def back_in_time(snapshot):
        snapshot.pop("appearance")
        snapshot["ui"] = {**snapshot["ui"], **older["ui"]}
        snapshot["widget_theme"] = older["widget_theme"]
    _altered(file, back_in_time)
    assert not appearance_folders(settings).user.exists()
    assert settings.import_from_sst(str(file))
    rederive_active_appearance(settings)
    window, cards = project_appearance(get_active_appearance())
    assert window.draws_like(pack.pairs["Alpha [Duo] [Glass]"][0]) and cards.draws_like(pack.pairs["Beta [Mica]"][1])
    assert settings._settings.value("widget_theme") is None and "settings_theme_selection" not in settings.get("ui")


def test_every_route_ends_in_the_one_activation(settings, monkeypatch):
    """No route sets a projection by itself: with the activation replaced, nothing else draws."""
    asked = []
    monkeypatch.setattr(selection, "activate_appearance", lambda theme, **options: asked.append(theme.theme_id))
    before = get_active_appearance()
    select_appearance(settings, ALPHA)
    edit_widget_color(settings, "card.border", Rgba(1, 2, 3, 4))
    rederive_active_appearance(settings)
    activate_persisted_appearance(settings)
    assert asked == [ALPHA, "custom", "custom", "custom"] and get_active_appearance() is before
