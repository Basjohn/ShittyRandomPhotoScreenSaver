"""Turning a profile's older theme pair into one Appearance Theme (``ui/appearance_conversion.py``).

Every profile, theme and folder here is made for the test. What is judged: the look never changes, nothing is switched
before everything it needs is safe, a stop at any step is repaired by the next launch, and a finished conversion never
runs again.
"""
from __future__ import annotations

from dataclasses import replace
import errno
import hashlib
import json
from pathlib import Path
import shutil

import pytest

from core.settings.json_store import determine_storage_path
from core.settings.settings_manager import SettingsManager
from core.settings.stored_values import thaw
from tests._appearance_pack import DEFAULT_STEM, Pack, settings_theme
import ui.appearance_conversion as conversion
from ui.appearance_active import get_active_appearance
from ui.appearance_catalog import AppearanceFolders, appearance_filename, build_appearance_catalog
from ui.appearance_older_themes import shipped_appearance_id
from ui.appearance_projection import project_appearance
from ui.appearance_selection import (
    activate_persisted_appearance, read_appearance_state, resolve_stored_appearance, select_appearance,
)
from ui.appearance_theme import load_appearance_file
from ui.settings_theme_io import save_settings_theme_file

ALPHA, BETA = "Alpha [Duo] [Glass]", "Beta [Mica]"


@pytest.fixture
def pack(tmp_path, monkeypatch):
    made = Pack(tmp_path / "pack" / "themes")
    monkeypatch.setattr("ui.settings_theme_paths._source_themes_directory", lambda: made.root)
    return made


def write_profile(base: Path, older: dict, application: str = "Screensaver") -> Path:
    """The profile file an older SRPSS left behind."""
    folder = determine_storage_path(application, base_dir=base).parent
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "settings_v2.json").write_text(json.dumps(
        {"version": 2, "profile": application, "snapshot": older, "metadata": {}}), encoding="utf-8")
    return folder


class Launches:
    """One profile started again and again. Each start reads a copy of what the last one left on the disk, because a
    process keeps one live store per path."""

    def __init__(self, tmp_path: Path) -> None:
        self.tmp_path, self.count, self.base, self.settings = tmp_path, 0, tmp_path / "launch0", None

    def first(self, older: dict) -> SettingsManager:
        write_profile(self.base, older)
        return self.again()

    def again(self) -> SettingsManager:
        if self.settings is not None:
            assert self.settings.flush(timeout=5.0)
        self.count += 1
        following = self.tmp_path / f"launch{self.count}"
        shutil.copytree(self.base, following)
        self.base = following
        self.settings = SettingsManager(organization="Test", storage_base_dir=following)
        return self.settings

    def files(self) -> dict[str, bytes]:
        """Every file the profile holds beside its settings, by relative path."""
        folder = self.settings.get_storage_path().parent
        return {path.relative_to(folder).as_posix(): path.read_bytes() for path in folder.rglob("*")
                if path.is_file() and path.relative_to(folder).parts[0] in ("backups", "themes")}


@pytest.fixture
def launches(tmp_path):
    return Launches(tmp_path)


def chosen(settings):
    """What the stored choice resolves to, after the start a product makes with it."""
    activate_persisted_appearance(settings)
    return resolve_stored_appearance(settings)


def drawn(settings):
    """The two projections the stored choice draws."""
    return project_appearance(chosen(settings).theme)


def assert_draws(settings, pair) -> None:
    window, cards = drawn(settings)
    assert window.draws_like(pair[0]) and cards.draws_like(pair[1])


def assert_older_choice_is_untouched(settings, older) -> None:
    for root, values in older.items():
        stored = thaw(settings._settings.value(root))
        assert {key: stored[key] for key in values} == values


# What each selection becomes ----------------------------------------------------------------------------------------------

def test_a_linked_shipped_pair_becomes_the_shipped_document(pack, launches):
    older = pack.older_settings(ALPHA)
    settings = launches.first(older)
    assert read_appearance_state(settings).selected_id == shipped_appearance_id(ALPHA)
    assert_draws(settings, pack.pairs[ALPHA])
    assert not [name for name in launches.files() if name.startswith("themes/")]
    assert_older_choice_is_untouched(settings, older)


def test_two_themes_chosen_apart_become_a_document_named_after_both(pack, launches):
    settings = launches.first(pack.older_settings(ALPHA, BETA))
    theme = chosen(settings).theme
    assert theme.name == "Alpha + Beta" and theme.theme_id.startswith("user:")
    assert_draws(settings, (pack.pairs[ALPHA][0], pack.pairs[BETA][1]))
    catalog = build_appearance_catalog(conversion.appearance_folders(settings))
    assert catalog.entry_by_id(theme.theme_id).user_owned and not catalog.issues


def test_a_selected_custom_becomes_the_edited_theme(pack, launches):
    custom = pack.custom_payload(ALPHA, 77)
    settings = launches.first(pack.older_settings(ALPHA, "custom", custom=custom))
    window, cards = drawn(settings)
    assert window.draws_like(pack.pairs[ALPHA][0])
    assert list(cards.colors["card.border"].as_tuple()) == custom["colors"]["card.border"]
    assert chosen(settings).theme.name == "Alpha (edited)"


def test_a_custom_nobody_uses_is_still_in_the_list(pack, launches):
    settings = launches.first(pack.older_settings(BETA, custom=pack.custom_payload(ALPHA, 77)))
    assert read_appearance_state(settings).selected_id == shipped_appearance_id(BETA)
    catalog = build_appearance_catalog(conversion.appearance_folders(settings))
    assert [entry.name for entry in catalog.entries if entry.user_owned] == ["Beta + Alpha (edited)"]


def test_a_shipped_theme_that_looks_different_now_keeps_its_earlier_look(pack, launches):
    earlier = pack.add_pair(ALPHA, 200, shipped=False)              # the older files, not what ships today
    settings = launches.first(pack.older_settings(ALPHA))
    assert chosen(settings).theme.name == "Alpha (earlier look)"
    assert_draws(settings, earlier)


def test_the_users_own_theme_files_become_documents(pack, launches):
    mine = pack.add_pair("My Own [Smoked]", 123, shipped=False)
    settings = launches.first(pack.older_settings(ALPHA, favourites={"settings": [pack.settings_id("My Own [Smoked]")]}))
    entries = [entry for entry in build_appearance_catalog(conversion.appearance_folders(settings)).entries
               if entry.user_owned]
    assert [entry.name for entry in entries] == ["My Own [Smoked]"]
    window, cards = project_appearance(entries[0].theme)
    assert window.draws_like(mine[0]) and cards.draws_like(mine[1])
    assert read_appearance_state(settings).favourites == (entries[0].theme_id,)
    assert read_appearance_state(settings).selected_id == shipped_appearance_id(ALPHA)


def test_favourites_of_both_lists_and_of_an_older_material_become_one_list(pack, launches):
    settings = launches.first(pack.older_settings(ALPHA, favourites={
        "settings": [pack.settings_id("Beta [Glass]"), pack.settings_id(ALPHA), pack.settings_id("Never There")],
        "widgets": [pack.widget_id(BETA)]}))
    assert read_appearance_state(settings).favourites == (shipped_appearance_id(BETA), shipped_appearance_id(ALPHA))


def test_a_new_profile_has_nothing_to_convert(pack, tmp_path):
    settings = SettingsManager(organization="Test", application="ConversionNew", storage_base_dir=tmp_path / "new")
    state = read_appearance_state(settings)
    assert state.conversion == "new" and not chosen(settings).error
    assert not (settings.get_storage_path().parent / "backups").exists()


# The backup -------------------------------------------------------------------------------------------------------------

def test_the_backup_holds_the_files_and_the_older_settings_byte_for_byte(pack, launches):
    pack.add_pair("My Own [Smoked]", 123, shipped=False)
    older = pack.older_settings(ALPHA, "custom", custom=pack.custom_payload(ALPHA, 77), favourites={"settings": []})
    settings = launches.first(older)
    folder = f"backups/{read_appearance_state(settings).conversion}/"
    kept = {name.removeprefix(folder): data for name, data in launches.files().items() if name.startswith(folder)}
    assert json.loads(kept["settings.json"]) == older
    for name in (f"{ALPHA}.srtheme", "My Own [Smoked].srtheme", "widgets/My Own [Smoked].srwtheme"):
        assert kept[name] == (pack.root / name).read_bytes()
    recorded = json.loads(kept.pop("manifest.json"))["sha256"]
    assert recorded == {name: hashlib.sha256(data).hexdigest() for name, data in kept.items()}


# A stop at any step -------------------------------------------------------------------------------------------------------

class Stop(BaseException):
    """The process ends here: nothing in the product may catch it."""


def _writes_of(monkeypatch, act, fault) -> int:
    """Run ``act`` with the write numbered ``fault[0]`` failing as ``fault[1]``; how many writes were asked for."""
    from core.utils import atomic_files
    asked = []
    real = atomic_files.atomic_write_bytes

    def write(path, payload, **options):
        asked.append(Path(path))
        if len(asked) == fault[0]:
            raise fault[1]
        real(path, payload, **options)

    with monkeypatch.context() as patch:
        patch.setattr(conversion, "atomic_write_bytes", write)
        patch.setattr("ui.appearance_theme.atomic_write_bytes", write)
        act()
    return len(asked)


def _busy_older(pack):
    """Older settings whose conversion writes every kind of file: a pair of its own, a Custom, a user's own theme."""
    pack.add_pair("My Own [Smoked]", 123, shipped=False)
    return pack.older_settings(ALPHA, BETA, custom=pack.custom_payload(ALPHA, 77), favourites={"settings": [pack.settings_id(BETA)]})


def _convert(pack, folder: Path, older: dict):
    return conversion.convert_older_themes(
        ui=older["ui"], widget_theme=older["widget_theme"], waiting=None, profile_dir=folder,
        folders=AppearanceFolders(pack.root, folder / "themes"))


def test_the_process_can_end_at_any_write_and_the_next_launch_finishes(pack, tmp_path, monkeypatch):
    older = _busy_older(pack)
    whole = tmp_path / "whole"
    total = _writes_of(monkeypatch, lambda: _convert(pack, whole, older), (0, Stop()))
    expected = {path.relative_to(whole): path.read_bytes() for path in whole.rglob("*") if path.is_file()}
    finished = _convert(pack, whole, older).root
    assert total == len(expected) >= 8
    for stop in range(1, total + 1):
        folder = tmp_path / f"stop{stop}"

        def interrupted():
            with pytest.raises(Stop):
                _convert(pack, folder, older)

        _writes_of(monkeypatch, interrupted, (stop, Stop()))
        left = {path.relative_to(folder) for path in folder.rglob("*") if path.is_file()}
        assert left < set(expected)                                  # some files, no half file and no stray one
        backed_up = any(path.name == "manifest.json" for path in left)
        assert backed_up or not any(path.parts[0] == "themes" for path in left)       # the backup is whole first
        assert _convert(pack, folder, older).root == finished
        assert {path.relative_to(folder): path.read_bytes() for path in folder.rglob("*") if path.is_file()} == expected


def test_a_full_disk_leaves_the_older_choice_drawn_and_told_and_the_next_launch_converts(pack, launches, monkeypatch):
    older = _busy_older(pack)
    held = []
    write_profile(launches.base, older)
    _writes_of(monkeypatch, lambda: held.append(launches.again()), (3, OSError(errno.ENOSPC, "No space left on device")))
    settings = held[0]
    assert read_appearance_state(settings).selected_id == "" == read_appearance_state(settings).conversion
    assert_draws(settings, (pack.pairs[ALPHA][0], pack.pairs[BETA][1]))
    assert get_active_appearance() is chosen(settings).theme
    assert "No space left" in chosen(settings).error
    assert_older_choice_is_untouched(settings, older)

    settings = launches.again()
    assert not chosen(settings).error
    assert chosen(settings).theme.name == "Alpha + Beta"
    assert_draws(settings, (pack.pairs[ALPHA][0], pack.pairs[BETA][1]))
    assert conversion.conversion_outcome(settings).saved


def test_a_write_that_did_not_reach_the_disk_whole_is_noticed(pack, tmp_path, monkeypatch):
    from core.utils import atomic_files
    older = _busy_older(pack)
    real = atomic_files.atomic_write_bytes
    for module, step in (("ui.appearance_conversion", "backups"), ("ui.appearance_theme", "themes")):
        with monkeypatch.context() as patch:
            patch.setattr(f"{module}.atomic_write_bytes",
                          lambda path, payload, **options: real(path, payload[:-9] + b" " * 9, **options))
            with pytest.raises(conversion.ConversionHeld, match="does not hold what was written"):
                _convert(pack, tmp_path / step, older)


def test_a_document_that_would_draw_something_else_is_never_switched_to(pack, tmp_path, monkeypatch):
    """The last check before the switch: the document is judged by what the disk gives back, against the older pair."""
    older = pack.older_settings(ALPHA, BETA)
    real = conversion.appearance_from_projections

    def lossy(settings, widgets, **options):
        made = real(settings, widgets, **options)
        return replace(made, widgets=replace(made.widgets, roles={})) if options.get("theme_id") is None else made

    monkeypatch.setattr(conversion, "appearance_from_projections", lossy)
    with pytest.raises(conversion.ConversionHeld, match="does not draw what the older pair drew") as held:
        _convert(pack, tmp_path / "lossy", older)
    window, cards = project_appearance(held.value.document)
    assert window.draws_like(pack.pairs[ALPHA][0]) and cards.draws_like(pack.pairs[BETA][1])


def _unopenable(monkeypatch, file):
    """The system refuses to open ``file``, however often it is asked."""
    import ui.appearance_older_themes as older_files
    from ui.widget_theme_io import load_widget_theme_file
    real, real_bytes = older_files.load_settings_theme_file, Path.read_bytes

    def refuse(path):
        if Path(path) == file:
            raise PermissionError(errno.EACCES, "Permission denied", str(file))

    monkeypatch.setattr(older_files, "load_settings_theme_file", lambda path: refuse(path) or real(path))
    monkeypatch.setattr(older_files, "load_widget_theme_file", lambda path: refuse(path) or load_widget_theme_file(path))
    monkeypatch.setattr(Path, "read_bytes", lambda path: refuse(path) or real_bytes(path))


def test_a_selected_file_that_cannot_be_opened_waits_for_it(pack, launches, monkeypatch):
    with monkeypatch.context() as patch:
        _unopenable(patch, pack.root / f"{ALPHA}.srtheme")
        settings = launches.first(pack.older_settings(ALPHA, BETA))
        resolution = chosen(settings)
        assert resolution.selected_id == "" and pack.settings_id(ALPHA) in resolution.error
        assert not launches.files()                                   # nothing was written for a guess
        assert_draws(settings, (pack.pairs[ALPHA][0], pack.pairs[BETA][1]))       # from the shipped document meanwhile
    settings = launches.again()
    assert_draws(settings, (pack.pairs[ALPHA][0], pack.pairs[BETA][1]))
    assert not chosen(settings).error


@pytest.mark.parametrize("folder", ["", "widgets"])
def test_a_file_nobody_selected_that_cannot_be_opened_holds_nothing_up(pack, launches, monkeypatch, folder):
    pack.add_pair("My Own [Smoked]", 123, shipped=False)
    file = pack.root / folder / f"My Own [Smoked].{'srwtheme' if folder else 'srtheme'}"
    _unopenable(monkeypatch, file)
    settings = launches.first(pack.older_settings(ALPHA))
    assert read_appearance_state(settings).selected_id == shipped_appearance_id(ALPHA)
    assert any(file.name in note and "could not be opened" in note for note in conversion.conversion_outcome(settings).notes)


@pytest.mark.parametrize("damage", [lambda path: path.unlink(), lambda path: path.write_text("{", encoding="utf-8")],
                         ids=["missing", "malformed"])
def test_a_selected_file_that_is_gone_or_broken_never_waits_and_is_told(pack, launches, damage):
    """The shipped document of that name still knows the look the user had."""
    damage(pack.root / f"{ALPHA}.srtheme")
    settings = launches.first(pack.older_settings(ALPHA, BETA))
    assert not chosen(settings).error and read_appearance_state(settings).conversion.startswith("themes-")
    assert_draws(settings, (pack.pairs[ALPHA][0], pack.pairs[BETA][1]))
    assert pack.settings_id(ALPHA) in conversion.conversion_outcome(settings).lost


def test_a_selection_nothing_here_knows_is_kept_as_it_was_last_drawn(pack, launches):
    from ui.settings_theme_spec import DEFAULT_DARK_SETTINGS_THEME
    settings = launches.first(pack.older_settings("Never There [Smoked]", BETA))
    assert_draws(settings, (DEFAULT_DARK_SETTINGS_THEME, pack.pairs[BETA][1]))
    assert not chosen(settings).error and chosen(settings).theme.theme_id.startswith("user:")
    assert "Never There" in conversion.conversion_outcome(settings).lost


def test_an_upgrade_that_renamed_the_theme_finds_its_widgets_again(pack, launches):
    """An older SRPSS left "Gamma [Glass].srtheme"; the install since put its successor, and the successor's Widget
    file over the older one, beside it."""
    earlier = settings_theme("Gamma [Glass]", 211)
    save_settings_theme_file(earlier, pack.root / "Gamma [Glass].srtheme")
    now = pack.add_pair("Gamma [Mica]", 95)
    for older in (pack.older_settings("Gamma [Glass]"), pack.older_settings(ALPHA, "Gamma [Glass]"),
                  pack.older_settings("Gamma [Glass]", "custom", custom=pack.custom_payload(ALPHA, 7))):
        older["widget_theme"]["keep_synced"] = older["ui"]["settings_theme_selection"] != pack.settings_id(ALPHA)
        fresh = Launches(launches.tmp_path / older["widget_theme"]["selected_id"].replace(":", "_").replace("[", "")
                         / str(older["widget_theme"]["keep_synced"]))
        settings = fresh.first(older)
        window = earlier if older["widget_theme"]["keep_synced"] else pack.pairs[ALPHA][0]
        assert not chosen(settings).error and not conversion.conversion_outcome(settings).lost
        assert_draws(settings, (window, now[1]))


def test_a_malformed_file_nobody_selected_is_kept_and_named(pack, launches):
    broken = [pack.root / "Broken One.srtheme", pack.root / f"{BETA}.srtheme"]      # a user's own, and a shipped name
    for path in broken:
        path.write_text('{"format": ', encoding="utf-8")
    settings = launches.first(pack.older_settings(ALPHA))
    report = conversion.conversion_outcome(settings)
    assert any("Broken One" in note for note in report.notes)
    assert {path.name for path in broken} <= {name.rsplit("/", 1)[-1] for name in launches.files()}
    assert read_appearance_state(settings).selected_id == shipped_appearance_id(ALPHA)


def test_the_themes_page_says_why_the_older_themes_wait_and_later_that_they_came_over(pack, launches, qt_app):
    from PySide6.QtCore import QCoreApplication, QEvent
    from core.animation import AnimationManager
    from ui.settings_dialog import SettingsDialog

    def page_of(settings):
        dialog = SettingsDialog(settings, AnimationManager())
        dialog._switch_tab(dialog._tab_index_for_key("themes"), animate=False)
        page = dialog._get_tab_instance("themes")
        said = page.theme_status.text(), page.theme_list.currentItem()
        said = said[0], None if said[1] is None else said[1].text()
        dialog.close()
        dialog.deleteLater()
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        return said

    settings, let_it_finish = _waiting(pack, launches, pack.older_settings(ALPHA, BETA))
    told, row = page_of(settings)
    assert "could not be converted yet" in told and str(pack.root) in told and row is None
    let_it_finish()
    told, row = page_of(launches.again())
    assert "carried over" in told and "Kept as your own: Alpha + Beta." in told and row == "Alpha + Beta"
    told, _row = page_of(Launches(launches.tmp_path / "gone").first(pack.older_settings("Never There [Mica]", BETA)))
    assert "carried over" in told and "could be found" in told and "Never There [Mica]" in told


def test_without_the_shipped_documents_nothing_is_converted(pack, launches):
    for path in pack.root.glob("*.srappearance"):
        path.unlink()
    settings = launches.first(pack.older_settings(ALPHA))
    assert chosen(settings).error and not launches.files()
    assert_draws(settings, pack.pairs[ALPHA])


def test_a_theme_picked_while_the_conversion_waits_stays_picked(pack, launches):
    settings, let_it_finish = _waiting(pack, launches, pack.older_settings(ALPHA, custom=pack.custom_payload(BETA, 5)))
    let_it_finish()                                                   # the documents are back while it still runs
    activate_persisted_appearance(settings)
    select_appearance(settings, shipped_appearance_id(BETA))
    settings = launches.again()
    state = read_appearance_state(settings)
    assert state.selected_id == shipped_appearance_id(BETA) and state.conversion.startswith("themes-")
    assert [entry.name for entry in build_appearance_catalog(conversion.appearance_folders(settings)).entries
            if entry.user_owned] == ["Alpha + Beta (edited)"]


# The other build's theme folder ------------------------------------------------------------------------------------------

@pytest.fixture(params=["the checkout", "the installed product"])
def two_builds(request, pack, tmp_path, monkeypatch):
    """(the running build's themes, the other build's). An installed SRPSS and a checkout share one profile."""
    other = Pack(tmp_path / "machine" / "SRPSS" / "themes")
    if request.param == "the checkout":
        monkeypatch.setattr("ui.settings_theme_paths._installed_themes_directory", lambda: other.root)
        return pack, other
    monkeypatch.setattr("ui.settings_theme_paths._is_frozen_runtime", lambda: True)
    monkeypatch.setattr("ui.settings_theme_paths._installed_themes_directory", lambda: pack.root)
    monkeypatch.setattr("ui.settings_theme_paths._source_themes_directory", lambda: other.root)
    return pack, other


def test_the_users_files_in_the_other_builds_folder_are_carried_over_too(two_builds, launches):
    here, there = two_builds
    mine = there.add_pair("My Own [Smoked]", 123, shipped=False)
    settings = launches.first(here.older_settings(ALPHA, favourites={"settings": [here.settings_id("My Own [Smoked]")]}))
    entries = [entry for entry in build_appearance_catalog(conversion.appearance_folders(settings)).entries
               if entry.user_owned]
    assert [entry.name for entry in entries] == ["My Own [Smoked]"]
    window, cards = project_appearance(entries[0].theme)
    assert window.draws_like(mine[0]) and cards.draws_like(mine[1])
    state = read_appearance_state(settings)
    assert state.favourites == (entries[0].theme_id,) and state.selected_id == shipped_appearance_id(ALPHA)
    kept = {name: data for name, data in launches.files().items() if name.startswith("backups/")}
    for name in ("My Own [Smoked].srtheme", "widgets/My Own [Smoked].srwtheme"):
        assert [data for path, data in kept.items() if path.endswith("/" + name)] == [(there.root / name).read_bytes()]
    assert len([path for path in kept if path.endswith(f"/{ALPHA}.srtheme")]) == 1       # the same bytes are kept once


def test_a_selected_theme_only_the_other_build_has_is_the_theme(two_builds, launches):
    here, there = two_builds
    mine = there.add_pair("My Own [Smoked]", 123, shipped=False)
    settings = launches.first(here.older_settings("My Own [Smoked]"))
    assert_draws(settings, mine)
    assert not chosen(settings).error and chosen(settings).theme.name == "My Own [Smoked]"
    # ... and one theme from each folder.
    only_here = here.add_pair("Only Here [Mica]", 77, shipped=False)
    apart = Launches(launches.tmp_path / "apart").first(here.older_settings("My Own [Smoked]", "Only Here [Mica]"))
    assert_draws(apart, (mine[0], only_here[1]))
    assert not chosen(apart).error


def test_a_file_both_folders_hold_becomes_one_theme_and_is_kept_once(two_builds, launches):
    here, there = two_builds
    for build in (here, there):
        build.add_pair("My Own [Smoked]", 123, shipped=False)
    settings = launches.first(here.older_settings(ALPHA))
    entries = build_appearance_catalog(conversion.appearance_folders(settings)).entries
    assert [entry.name for entry in entries if entry.user_owned] == ["My Own [Smoked]"]
    assert len([name for name in launches.files() if name.endswith("/My Own [Smoked].srtheme")]) == 1


def test_where_both_folders_have_the_selected_theme_the_running_builds_one_is_drawn(two_builds, launches):
    here, there = two_builds
    there.add_pair(ALPHA, 230, shipped=False)
    settings = launches.first(here.older_settings(ALPHA))
    assert read_appearance_state(settings).selected_id == shipped_appearance_id(ALPHA)
    assert any(name.endswith(f"other-root-1/{ALPHA}.srtheme") for name in launches.files())


# Nobody's file is written over --------------------------------------------------------------------------------------------

def _edit_by_hand(path: Path) -> bytes:
    payload = json.loads(path.read_text(encoding="utf-8"))
    payload["widgets"]["colors"]["card.border"] = [9, 8, 7, 255]
    path.write_text(json.dumps(payload), encoding="utf-8")
    return path.read_bytes()


def test_a_theme_file_edited_by_hand_survives_the_other_products_conversion(pack, tmp_path):
    """The Dashboard converts later than the saver and makes the same document again."""
    older = pack.older_settings(ALPHA, BETA)
    shared = tmp_path / "shared"
    folders = AppearanceFolders(pack.root, shared)
    first = conversion.convert_older_themes(ui=older["ui"], widget_theme=older["widget_theme"], waiting=None,
                                            profile_dir=tmp_path / "saver", folders=folders)
    file = shared / appearance_filename(first.root["selected_id"])
    edited = _edit_by_hand(file)
    for _start in range(2):                                           # and a repeat finds what the first try placed
        second = conversion.convert_older_themes(ui=older["ui"], widget_theme=older["widget_theme"], waiting=None,
                                                 profile_dir=tmp_path / "dashboard", folders=folders)
        assert file.read_bytes() == edited
        made = load_appearance_file(shared / appearance_filename(second.root["selected_id"]))
        assert made.theme_id != first.root["selected_id"] and made.name == "Alpha + Beta (2)"
        window, cards = project_appearance(made)
        assert window.draws_like(pack.pairs[ALPHA][0]) and cards.draws_like(pack.pairs[BETA][1])
        assert len(list(shared.iterdir())) == 2
    with pytest.raises(OSError, match="another theme"):
        conversion.save_user_document(replace(made, theme_id=first.root["selected_id"]), shared)
    assert file.read_bytes() == edited


# Two starts at once -------------------------------------------------------------------------------------------------------

def test_a_write_windows_refuses_because_the_other_start_did_it_is_done(pack, tmp_path, monkeypatch):
    from core.utils import atomic_files
    real = atomic_files.atomic_write_bytes

    def lost_the_race(path, payload, **options):
        real(path, payload, **options)
        raise PermissionError(errno.EACCES, "Access is denied", str(path))

    monkeypatch.setattr(conversion, "atomic_write_bytes", lost_the_race)
    monkeypatch.setattr("ui.appearance_theme.atomic_write_bytes", lost_the_race)
    older = _busy_older(pack)
    assert _convert(pack, tmp_path / "loser", older).root["conversion"].startswith("themes-")


def test_a_start_whose_conversion_waits_never_replaces_the_one_that_finished(pack, launches, tmp_path, monkeypatch):
    older = pack.older_settings(ALPHA, BETA)
    winner = Launches(tmp_path / "winner")
    winner.first(older)
    assert winner.settings.flush(timeout=5.0)
    finished = read_appearance_state(winner.settings)

    def loses(**_inputs):
        folder = determine_storage_path("Screensaver", base_dir=following).parent
        for file in winner.settings.get_storage_path().parent.glob("settings_v3*.json"):
            shutil.copy2(file, folder / file.name)
        raise conversion.ConversionHeld("the disk said no", None)

    following = tmp_path / "launch1"
    monkeypatch.setattr(conversion, "convert_older_themes", loses)
    settings = launches.first(older)
    assert read_appearance_state(settings) == finished and finished.conversion.startswith("themes-")
    monkeypatch.undo()
    assert conversion.conversion_outcome(settings) is None


# What replaces the settings while the conversion waits --------------------------------------------------------------------

def _waiting(pack, launches, older):
    """A profile whose conversion waits, and the act that lets the next launch finish it."""
    documents = {path: path.read_bytes() for path in pack.root.glob("*.srappearance")}
    for path in documents:
        path.unlink()
    settings = launches.first(older)
    assert read_appearance_state(settings).conversion == ""
    return settings, lambda: [path.write_bytes(data) for path, data in documents.items()]


@pytest.mark.parametrize("act", ["reset", "replace import"])
def test_settings_replaced_while_the_conversion_waits_lose_no_theme(pack, launches, tmp_path, act):
    pack.add_pair("My Own [Smoked]", 123, shipped=False)
    older = pack.older_settings(ALPHA, "custom", custom=pack.custom_payload(BETA, 77))
    settings, let_it_finish = _waiting(pack, launches, older)
    if act == "reset":
        settings.reset_to_defaults()
    else:
        other = SettingsManager(organization="Test", application="Other", storage_base_dir=tmp_path / "other")
        assert other.export_to_sst(str(tmp_path / "other.sst"))
        assert settings.import_from_sst(str(tmp_path / "other.sst"), merge=False)
    default = shipped_appearance_id(DEFAULT_STEM)
    assert read_appearance_state(settings).selected_id == default
    let_it_finish()
    settings = launches.again()
    state = read_appearance_state(settings)
    assert state.selected_id == default and not chosen(settings).error
    names = [entry.name for entry in build_appearance_catalog(conversion.appearance_folders(settings)).entries
             if entry.user_owned]
    assert sorted(names) == ["Alpha + Beta (edited)", "My Own [Smoked]"]
    assert json.loads(launches.files()[f"backups/{state.conversion}/settings.json"]) == older


def test_a_reset_of_a_converted_profile_starts_no_second_conversion(pack, launches):
    settings = launches.first(pack.older_settings(ALPHA))
    settings.reset_to_defaults()
    assert settings._settings.value("widget_theme") is None
    files = launches.files()
    assert read_appearance_state(launches.again()).conversion == "new" and launches.files() == files


def test_a_refused_settings_file_still_brings_the_users_theme_files(pack, launches):
    pack.add_pair("My Own [Smoked]", 123, shipped=False)
    write_profile(launches.base, pack.older_settings(ALPHA))
    (determine_storage_path("Screensaver", base_dir=launches.base).parent / "settings_v2.json").write_text(
        '{"snapshot": ', encoding="utf-8")
    settings = launches.again()
    state = read_appearance_state(settings)
    assert state.selected_id == shipped_appearance_id(DEFAULT_STEM) and not chosen(settings).error
    assert [entry.name for entry in build_appearance_catalog(conversion.appearance_folders(settings)).entries
            if entry.user_owned] == ["My Own [Smoked]"]
    assert not conversion.conversion_outcome(settings).carried


# An older SRPSS run once in between ---------------------------------------------------------------------------------------

def test_an_older_version_that_writes_the_profile_destroys_no_edited_theme(pack, launches):
    """The older store does not know the ``appearance`` root: it splits every mapping in it at its dotted names."""
    from core.settings.json_store import get_json_settings_store
    from ui.appearance_selection import custom_appearance, edit_widget_color, toggle_favourite
    from ui.settings_theme_spec import Rgba
    settings = launches.first(pack.older_settings(ALPHA))
    activate_persisted_appearance(settings)
    edited = edit_widget_color(settings, "card.border", Rgba(1, 2, 3, 4))
    toggle_favourite(settings, shipped_appearance_id(BETA))
    before = read_appearance_state(settings)
    assert settings.flush(timeout=5.0)

    following = launches.tmp_path / "older version"
    shutil.copytree(launches.base, following)
    with pytest.MonkeyPatch.context() as patch:
        from core.settings.structured_roots import STRUCTURED_SETTINGS_ROOTS
        known = STRUCTURED_SETTINGS_ROOTS - {"appearance"}
        patch.setattr("core.settings.json_store._STRUCTURED_KEYS", known)
        for module in ("json_store", "owner_files", "persistence", "structured_input_compat", "change_set"):
            patch.setattr(f"core.settings.{module}.STRUCTURED_SETTINGS_ROOTS", known)
        path = determine_storage_path("Screensaver", base_dir=following)
        store = get_json_settings_store(storage_path=path, profile="Screensaver")
        assert store.value("appearance") is None and store.value("appearance.selected_id") == "custom"
        store.setValue("timing.interval", 77)
        store.sync()
        assert store.flush(timeout=5.0)
    launches.base, launches.settings = following, None
    settings = launches.again()
    assert settings.get("timing.interval") == 77
    assert read_appearance_state(settings) == before
    assert custom_appearance(before) == edited == chosen(settings).theme


# Once ---------------------------------------------------------------------------------------------------------------------

def test_a_second_launch_does_nothing(pack, launches, monkeypatch):
    launches.first(_busy_older(pack))
    files, state = launches.files(), read_appearance_state(launches.settings)
    assert files
    monkeypatch.setattr(conversion, "convert_profile", lambda *_args, **_kwargs: pytest.fail("converted twice"))
    for path in [*pack.root.glob("*.srtheme"), *(pack.root / "widgets").iterdir()]:
        path.unlink()                                                 # the older files can go: nothing reads them now
    settings = launches.again()
    assert read_appearance_state(settings) == state and launches.files() == files
    assert not chosen(settings).error


def test_the_choice_made_after_the_conversion_is_what_the_next_launch_has(pack, launches):
    settings = launches.first(pack.older_settings(ALPHA))
    activate_persisted_appearance(settings)
    select_appearance(settings, shipped_appearance_id(BETA))
    assert read_appearance_state(launches.again()).selected_id == shipped_appearance_id(BETA)


# Two documents, one ID ------------------------------------------------------------------------------------------------------

def test_two_files_with_one_id_keep_the_shipped_one_and_name_the_other(pack, tmp_path):
    mine = tmp_path / "mine"
    mine.mkdir()
    shipped = pack.root / "alpha.srappearance"
    copy = json.loads(shipped.read_text(encoding="utf-8"))
    (mine / "alpha.srappearance").write_text(json.dumps({**copy, "name": "An Impostor"}), encoding="utf-8")
    (mine / "another.srappearance").write_text(json.dumps({**copy, "name": "Another"}), encoding="utf-8")
    catalog = build_appearance_catalog(AppearanceFolders(pack.root, mine))
    assert catalog.entry_by_id(load_appearance_file(shipped).theme_id).source_path == shipped
    assert sorted(issue.source_path.name for issue in catalog.issues) == ["alpha.srappearance", "another.srappearance"]
    assert all("duplicate" in issue.error for issue in catalog.issues)


# The saver and the Dashboard ------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("order", [("Screensaver", "Dashboard"), ("Dashboard", "Screensaver")])
def test_both_products_convert_in_either_order_and_share_the_users_themes(pack, tmp_path, monkeypatch, order):
    from core.settings import storage_paths
    monkeypatch.setenv("APPDATA", str(tmp_path / "appdata"))
    monkeypatch.setattr(storage_paths, "_resolved_base", None)
    monkeypatch.setattr("core.settings.storage_paths.detect_current_profile", lambda default="Screensaver": default)
    older = {"Screensaver": pack.older_settings(ALPHA, BETA), "Dashboard": pack.older_settings(ALPHA, BETA, custom=pack.custom_payload(BETA, 8))}
    managers = {}
    for application in order:
        folder = determine_storage_path(application).parent
        assert folder.is_relative_to(tmp_path)
        write_profile(folder.parent, older[application], application)
        managers[application] = SettingsManager(organization="Test", application=application)
    for application, settings in managers.items():
        assert_draws(settings, (pack.pairs[ALPHA][0], pack.pairs[BETA][1]))
        assert (settings.get_storage_path().parent / "backups").is_dir()
        folders = conversion.appearance_folders(settings)
        assert folders.user == tmp_path / "appdata" / "SRPSS" / "themes"
    assert len({read_appearance_state(settings).selected_id for settings in managers.values()}) == 1
    names = [entry.name for entry in build_appearance_catalog(folders).entries if entry.user_owned]
    assert sorted(names) == ["Alpha + Beta", "Alpha + Beta (edited)"]


def test_the_default_of_a_missing_older_key_is_the_older_default(pack, launches):
    settings = launches.first({"ui": {"theme_favourites": {}}, "widget_theme": {}})
    assert read_appearance_state(settings).selected_id == shipped_appearance_id(DEFAULT_STEM)
