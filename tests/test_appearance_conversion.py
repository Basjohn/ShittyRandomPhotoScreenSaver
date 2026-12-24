"""Turning a profile's older theme pair into one Appearance Theme (``ui/appearance_conversion.py``).

Every profile, theme and folder here is made for the test. What is judged: the look never changes, nothing is switched
before everything it needs is safe, a stop at any step is repaired by the next launch, a file or a choice is converted
when it can be and once, and a start with nothing new opens no theme file.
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
from tests._older_theme_files import save_settings_theme_file
import ui.appearance_conversion as conversion
import ui.appearance_user_files as user_files
from ui.appearance_active import get_active_appearance
from ui.appearance_catalog import (
    AppearanceFolders, appearance_filename, build_appearance_catalog, shipped_appearance_id,
)
from ui.appearance_projection import project_appearance
from ui.appearance_selection import (
    activate_persisted_appearance, read_appearance_state, resolve_stored_appearance, select_appearance,
)
from ui.appearance_theme import load_appearance_file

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


def _files_of_an_earlier_version(pack, *stems):
    """Older files SRPSS shipped before it changed these themes; the pairs that ship today."""
    today = [pack.pairs[stem] for stem in stems]
    for stem in stems:
        pack.add_pair(stem, 200, shipped=False, once=True)
    return today


def test_a_shipped_theme_of_an_earlier_version_becomes_the_one_that_ships_today(pack, launches):
    [today] = _files_of_an_earlier_version(pack, ALPHA)
    settings = launches.first(pack.older_settings(ALPHA, favourites={"widgets": [pack.widget_id(ALPHA)]}))
    state = read_appearance_state(settings)
    assert state.selected_id == shipped_appearance_id(ALPHA) and state.favourites == (shipped_appearance_id(ALPHA),)
    assert_draws(settings, today)
    assert not owned(settings) and not conversion.conversion_outcome(settings).lost


def test_two_shipped_themes_of_an_earlier_version_are_mixed_as_they_ship_today(pack, launches):
    alpha, beta = _files_of_an_earlier_version(pack, ALPHA, BETA)
    settings = launches.first(pack.older_settings(ALPHA, BETA))
    assert chosen(settings).theme.name == "Alpha + Beta"
    assert_draws(settings, (alpha[0], beta[1]))


@pytest.mark.parametrize("own", ["window", "cards"])
def test_the_half_a_user_made_keeps_its_look_beside_a_shipped_one_of_today(pack, launches, own):
    [today] = _files_of_an_earlier_version(pack, ALPHA)
    mine = pack.add_pair("My Own [Smoked]", 123, shipped=False)
    pair = ("My Own [Smoked]", ALPHA) if own == "window" else (ALPHA, "My Own [Smoked]")
    settings = launches.first(pack.older_settings(*pair))
    assert_draws(settings, (mine[0], today[1]) if own == "window" else (today[0], mine[1]))


def test_a_shipped_file_its_user_edited_stays_theirs(pack, launches):
    [today] = _files_of_an_earlier_version(pack, ALPHA)
    edited = settings_theme(ALPHA, 77)
    save_settings_theme_file(edited, pack.root / f"{ALPHA}.srtheme")
    settings = launches.first(pack.older_settings(ALPHA))
    assert chosen(settings).theme.name == "Alpha (edited)"
    assert_draws(settings, (edited, today[1]))


def test_a_theme_that_ships_no_more_keeps_the_look_of_its_file(pack, launches):
    gone = pack.add_pair("Gone [Mica]", 200, shipped=False, once=True)
    assert_draws(launches.first(pack.older_settings("Gone [Mica]")), gone)


def test_an_older_snapshot_brings_a_shipped_theme_as_it_ships_today(pack, launches, tmp_path):
    [today] = _files_of_an_earlier_version(pack, ALPHA)
    settings = launches.first(pack.older_settings(BETA))
    snapshot = tmp_path / "old.sst"
    snapshot.write_text(json.dumps({"settings_version": 2, "application": "Screensaver",
                                    "snapshot": pack.older_settings(ALPHA)}), encoding="utf-8")
    assert settings.import_from_sst(str(snapshot))
    assert read_appearance_state(settings).selected_id == shipped_appearance_id(ALPHA)
    assert_draws(settings, today)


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
    # One nothing here has keeps its older name: its file may still come.
    assert read_appearance_state(settings).favourites == (
        shipped_appearance_id(BETA), shipped_appearance_id(ALPHA), pack.settings_id("Never There"))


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
        patch.setattr("ui.appearance_older_files.atomic_write_bytes", write)
        act()
    return len(asked)


def _busy_older(pack):
    """Older settings whose conversion writes every kind of file: a pair of its own, a Custom, a user's own theme."""
    pack.add_pair("My Own [Smoked]", 123, shipped=False)
    return pack.older_settings(ALPHA, BETA, custom=pack.custom_payload(ALPHA, 77), favourites={"settings": [pack.settings_id(BETA)]})


def _convert(pack, folder: Path, older: dict):
    return conversion.convert_older_themes(
        ui=older["ui"], widget_theme=older["widget_theme"], stored=None, profile_dir=folder,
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
def test_a_selected_file_that_is_gone_or_broken_never_waits_and_its_document_stands_for_it(pack, launches, damage):
    """Nothing is lost that has to be told: the theme of that name is here."""
    damage(pack.root / f"{ALPHA}.srtheme")
    settings = launches.first(pack.older_settings(ALPHA, BETA))
    assert not chosen(settings).error and read_appearance_state(settings).conversion.startswith("themes-")
    assert_draws(settings, (pack.pairs[ALPHA][0], pack.pairs[BETA][1]))
    assert not conversion.conversion_outcome(settings).lost


def test_a_selection_nothing_here_knows_is_kept_as_it_was_last_drawn(pack, launches):
    from ui.settings_theme_spec import DEFAULT_DARK_SETTINGS_THEME
    settings = launches.first(pack.older_settings("Never There [Smoked]", BETA))
    for _start in range(2):
        assert_draws(settings, (DEFAULT_DARK_SETTINGS_THEME, pack.pairs[BETA][1]))
        assert "Never There" in chosen(settings).error
        assert read_appearance_state(settings).selected_id == pack.settings_id("Never There [Smoked]")
        assert not [name for name in launches.files() if name.startswith("themes/")]      # no theme out of a gap
        settings = launches.again()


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
    from ui.settings_dialog import SettingsDialog

    def page_of(settings):
        dialog = SettingsDialog(settings)
        dialog._switch_tab(dialog._tab_index_for_key("themes"))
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
    told, row = page_of(Launches(launches.tmp_path / "gone").first(pack.older_settings("Never There [Mica]", BETA)))
    assert "could not be found" in told and "Never There [Mica]" in told and "carried over" not in told and row is None
    (pack.root / f"{ALPHA}.srtheme").write_text("{", encoding="utf-8")
    told, _row = page_of(Launches(launches.tmp_path / "broken").first(pack.older_settings(ALPHA, BETA)))
    assert "carried over" in told and "could be found" not in told          # its shipped document stands for it
    unreadable = pack.older_settings(ALPHA, "custom", custom={"format": "nobody's"})
    told, _row = page_of(Launches(launches.tmp_path / "custom").first(unreadable))
    assert "carried over" in told and "could be found" in told and "Custom" in told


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
    monkeypatch.setattr("ui.settings_theme_paths.is_installed_runtime", lambda: True)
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
    first = conversion.convert_older_themes(ui=older["ui"], widget_theme=older["widget_theme"], stored=None,
                                            profile_dir=tmp_path / "saver", folders=folders)
    file = shared / appearance_filename(first.root["selected_id"])
    edited = _edit_by_hand(file)
    for _start in range(2):                                           # and a repeat finds what the first try placed
        second = conversion.convert_older_themes(ui=older["ui"], widget_theme=older["widget_theme"], stored=None,
                                                 profile_dir=tmp_path / "dashboard", folders=folders)
        assert file.read_bytes() == edited
        made = load_appearance_file(shared / appearance_filename(second.root["selected_id"]))
        assert made.theme_id != first.root["selected_id"] and made.name == "Alpha + Beta (2)"
        window, cards = project_appearance(made)
        assert window.draws_like(pack.pairs[ALPHA][0]) and cards.draws_like(pack.pairs[BETA][1])
        assert len(list(shared.iterdir())) == 2
    with pytest.raises(OSError, match="another theme"):
        user_files.save_user_document(replace(made, theme_id=first.root["selected_id"]), shared)
    assert file.read_bytes() == edited


# What appears later -------------------------------------------------------------------------------------------------------

def owned(settings) -> dict[str, tuple]:
    """Name -> what it draws, for every theme of the user's own in the list."""
    catalog = build_appearance_catalog(conversion.appearance_folders(settings))
    assert not catalog.issues
    entries = [entry for entry in catalog.entries if entry.user_owned]
    named = {entry.name: project_appearance(entry.theme) for entry in entries}
    assert len(named) == len(entries)
    return named


def draws(found, pair) -> bool:
    return found[0].draws_like(pair[0]) and found[1].draws_like(pair[1])


@pytest.fixture
def checkout(pack, tmp_path, monkeypatch):
    """The installed build runs; the checkout's folder, with a theme of its user's, is not seen before ``appear()``."""
    other = Pack(tmp_path / "checkout" / "themes")
    other.mine = other.add_pair("My Own [Smoked]", 123, shipped=False)
    monkeypatch.setattr("ui.settings_theme_paths.is_installed_runtime", lambda: True)
    monkeypatch.setattr("ui.settings_theme_paths._installed_themes_directory", lambda: pack.root)
    monkeypatch.setattr("ui.settings_theme_paths._source_themes_directory", lambda: tmp_path / "nowhere")

    def appear():
        monkeypatch.setattr("ui.settings_theme_paths.is_installed_runtime", lambda: False)
        monkeypatch.setattr("ui.settings_theme_paths._source_themes_directory", lambda: other.root)

    other.appear = appear
    return other


@pytest.mark.parametrize("cards", [None, BETA, "custom"])
def test_a_theme_only_the_checkout_has_is_taken_up_when_the_checkout_starts(pack, launches, checkout, cards):
    from ui.settings_theme_spec import DEFAULT_DARK_SETTINGS_THEME
    from ui.widget_theme_spec import DEFAULT_DARK_WIDGET_THEME
    custom = pack.custom_payload(BETA, 77)
    favourites = {"settings": [pack.settings_id("My Own [Smoked]")], "widgets": [pack.widget_id(BETA)]}
    older = pack.older_settings("My Own [Smoked]", cards, custom=custom if cards == "custom" else None, favourites=favourites)
    settings = launches.first(older)
    shown = {None: DEFAULT_DARK_WIDGET_THEME, BETA: pack.pairs[BETA][1]}
    if cards != "custom":
        assert_draws(settings, (DEFAULT_DARK_SETTINGS_THEME, shown[cards]))
    look = drawn(settings)
    assert "My Own" in chosen(settings).error and not owned(settings)
    assert_draws(launches.again(), look)                              # and stays like that while the installed one runs
    checkout.appear()
    settings = launches.again()
    assert not chosen(settings).error
    assert drawn(settings)[0].draws_like(checkout.mine[0]) and drawn(settings)[1].draws_like(
        checkout.mine[1] if cards is None else look[1])
    state = read_appearance_state(settings)
    [mine] = [entry.theme_id for entry in build_appearance_catalog(conversion.appearance_folders(settings)).entries
              if entry.name == "My Own [Smoked]"]
    assert state.favourites == (mine, shipped_appearance_id(BETA)) and not state.custom
    assert draws(owned(settings)["My Own [Smoked]"], checkout.mine)


def test_a_theme_chosen_since_stays_when_the_older_one_appears(pack, launches, checkout):
    settings = launches.first(pack.older_settings("My Own [Smoked]"))
    activate_persisted_appearance(settings)
    select_appearance(settings, shipped_appearance_id(BETA))
    checkout.appear()
    settings = launches.again()
    assert read_appearance_state(settings).selected_id == shipped_appearance_id(BETA)
    assert draws(owned(settings)["My Own [Smoked]"], checkout.mine)


def test_a_theme_only_the_checkout_ships_is_taken_up_when_the_checkout_starts(pack, launches, checkout):
    """The installed build is the older one: its pack has never heard of this theme."""
    newer = checkout.add_pair("Gamma [Glass]", 66)
    settings = launches.first(pack.older_settings("Gamma [Glass]", favourites={"widgets": [pack.widget_id("Gamma [Glass]")]}))
    assert "Gamma" in chosen(settings).error
    # The other product starts from the checkout first, so to this profile no file there is new.
    conversion.convert_older_themes(ui=None, widget_theme=None, stored=None, profile_dir=launches.tmp_path / "dashboard",
                                    folders=AppearanceFolders(checkout.root, conversion.appearance_folders(settings).user))
    checkout.appear()
    settings = launches.again()
    state = read_appearance_state(settings)
    assert_draws(settings, newer)
    assert state.selected_id == shipped_appearance_id("Gamma") and state.favourites == (state.selected_id,)


def test_what_the_other_product_converted_is_taken_up_where_its_file_is_never_seen(pack, launches, checkout, opened):
    """The Dashboard runs from the checkout, the saver is installed; they share the user's themes."""
    # The Widget theme that stays selected belongs to another theme: a synced pair is drawn with its own partner.
    settings = launches.first({**pack.older_settings("My Own [Smoked]", favourites={
        "settings": [pack.settings_id("My Own [Smoked]")]}), "widget_theme": {
            "selected_id": pack.widget_id(BETA), "keep_synced": True, "custom": None}})
    names, _listings = opened
    names.clear()
    settings = launches.again()
    assert names == [] and chosen(settings).error                     # nothing yet, and it costs nothing
    user = conversion.appearance_folders(settings).user
    conversion.convert_older_themes(ui=None, widget_theme=None, stored=None, profile_dir=launches.tmp_path / "dashboard",
                                    folders=AppearanceFolders(checkout.root, user))
    [document] = user.iterdir()
    whole = document.read_bytes()
    document.write_text("{", encoding="utf-8")                        # one nobody can read breaks nothing
    settings = launches.again()
    assert "My Own" in chosen(settings).error
    user = conversion.appearance_folders(settings).user               # every start here has the profile in a new folder
    (user / document.name).write_bytes(whole)
    settings = launches.again()
    assert_draws(settings, checkout.mine)
    state = read_appearance_state(settings)
    assert state.favourites == (state.selected_id,) and [
        path.name for path in conversion.appearance_folders(settings).user.iterdir()] == [document.name]


@pytest.mark.parametrize("act", ["reset", "export"])
def test_a_choice_that_waits_for_its_file_outlives_what_happens_to_the_settings(pack, launches, checkout, tmp_path, act):
    """After a Reset the older choice is a theme in the list; a snapshot brings the choice itself to where its file is."""
    if act == "reset":
        from ui.widget_theme_io import widget_theme_from_payload
        custom = pack.custom_payload(BETA, 77)                        # only the older settings hold these cards
        settings = launches.first(pack.older_settings("My Own [Smoked]", "custom", custom=custom))
        settings.reset_to_defaults()
        checkout.appear()
        settings = launches.again()
        assert read_appearance_state(settings).selected_id == shipped_appearance_id(DEFAULT_STEM)
        listed = owned(settings).values()
        assert any(draws(found, checkout.mine) for found in listed)
        assert any(draws(found, (checkout.mine[0], widget_theme_from_payload(custom))) for found in listed)
    else:
        settings = launches.first(pack.older_settings("My Own [Smoked]", BETA))
        assert settings.export_to_sst(str(tmp_path / "out.sst"))
        checkout.appear()
        other = SettingsManager(organization="Test", application="Other", storage_base_dir=tmp_path / "other")
        assert other.import_from_sst(str(tmp_path / "out.sst"))
        assert_draws(other, (checkout.mine[0], pack.pairs[BETA][1]))


@pytest.mark.parametrize("folder", ["", "widgets"])
@pytest.mark.parametrize("stored", ["older", "new"])
def test_a_file_that_was_locked_is_converted_when_it_opens_and_never_with_a_wrong_half(
        pack, launches, monkeypatch, folder, stored):
    mine = pack.add_pair("My Own [Smoked]", 123, shipped=False)
    other = pack.add_pair("Fine [Mica]", 99, shipped=False)
    file = pack.root / folder / f"My Own [Smoked].{'srwtheme' if folder else 'srtheme'}"
    favourites = {"settings": [pack.settings_id("My Own [Smoked]")], "widgets": [pack.widget_id("My Own [Smoked]")]}
    with monkeypatch.context() as patch:
        _unopenable(patch, file)
        settings = launches.first(pack.older_settings(ALPHA, favourites=favourites) if stored == "older" else {})
        for _start in range(2):
            assert set(owned(settings)) == {"Fine [Mica]"} and draws(owned(settings)["Fine [Mica]"], other)
            settings = launches.again()
        assert not chosen(settings).error
    settings = launches.again()
    assert set(owned(settings)) == {"Fine [Mica]", "My Own [Smoked]"} and draws(owned(settings)["My Own [Smoked]"], mine)
    if stored == "older":
        [favourite] = read_appearance_state(settings).favourites      # both older names meant this one theme
        assert load_appearance_file(conversion.appearance_folders(settings).user / appearance_filename(favourite)
                                    ).name == "My Own [Smoked]"


@pytest.mark.parametrize("folder", ["", "widgets"])
def test_a_locked_file_with_no_partner_is_converted_when_it_opens(pack, launches, monkeypatch, folder):
    pack.add_pair("My Own [Smoked]", 123, shipped=False)
    names = ["My Own [Smoked].srtheme", "widgets/My Own [Smoked].srwtheme"]
    (pack.root / names[0 if folder else 1]).unlink()
    with monkeypatch.context() as patch:
        _unopenable(patch, pack.root / names[1 if folder else 0])
        assert not owned(launches.first(pack.older_settings(ALPHA)))
        assert not owned(launches.again())
    assert len(owned(launches.again())) == 1


def test_the_partner_a_selected_theme_lost_to_a_lock_is_not_replaced_by_another(pack, launches, monkeypatch):
    """With the partner locked the older stored Widget theme would stand in: the look would change for good."""
    mine = pack.add_pair("My Own [Smoked]", 123, shipped=False)
    older = pack.older_settings("My Own [Smoked]")
    older["widget_theme"]["selected_id"] = pack.widget_id(BETA)
    with monkeypatch.context() as patch:
        _unopenable(patch, pack.root / "widgets" / "My Own [Smoked].srwtheme")
        assert read_appearance_state(launches.first(older)).conversion == ""
    assert_draws(launches.again(), mine)


def test_a_locked_shipped_file_that_is_a_favourite_is_the_shipped_theme_whichever_product_reads_it(
        pack, tmp_path, monkeypatch):
    """The Dashboard's start opens the file the saver's could not, so the saver's own next start finds nothing new."""
    shared = tmp_path / "data" / "themes"
    folders = AppearanceFolders(pack.root, shared)
    older = pack.older_settings(ALPHA, favourites={"widgets": [pack.widget_id(BETA)]})

    def start(ui, widget_theme, stored):
        return conversion.convert_older_themes(ui=ui, widget_theme=widget_theme, stored=stored,
                                               profile_dir=tmp_path / "saver", folders=folders)
    with monkeypatch.context() as patch:
        _unopenable(patch, pack.root / "widgets" / f"{BETA}.srwtheme")
        first = start(older["ui"], older["widget_theme"], None).root
    assert first["favourites"] == [pack.widget_id(BETA)]
    assert start(None, None, None) is None                            # the other product: nothing of its user's here
    second = start(older["ui"], older["widget_theme"], first).root
    assert second == {**first, "favourites": [shipped_appearance_id(BETA)]}


def test_a_new_profile_lists_the_users_own_files(pack, launches):
    mine = pack.add_pair("My Own [Smoked]", 123, shipped=False)
    settings = launches.first({})                                     # "Revert Settings To Defaults" leaves none
    assert set(owned(settings)) == {"My Own [Smoked]"} and draws(owned(settings)["My Own [Smoked]"], mine)
    state = read_appearance_state(settings)
    assert state.conversion == "new" and state.selected_id == shipped_appearance_id(DEFAULT_STEM)


def test_a_theme_the_user_deleted_does_not_come_back(pack, launches):
    pack.add_pair("My Own [Smoked]", 123, shipped=False)
    settings = launches.first(pack.older_settings(ALPHA))
    [file] = conversion.appearance_folders(settings).user.iterdir()
    file.unlink()
    for path in pack.root.glob("My Own*"):                            # an installer wrote the same bytes again
        path.write_bytes(path.read_bytes())
    pack.add_pair("Another [Mica]", 5, shipped=False)
    assert set(owned(launches.again())) == {"Another [Mica]"}


# Whose file it is ---------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("stem", ["Alpha \u2605", "\u591c Alpha", "Alpha [Mine]", "Alpha", ALPHA])
def test_a_users_file_with_a_shipped_themes_name_is_a_theme_of_its_own(pack, launches, stem):
    shipped = pack.pairs[ALPHA]
    if stem == ALPHA:                                                 # the shipped file itself, changed in place
        mine = pack.add_pair(stem, 201, shipped=False)
    else:
        mine = pack.add_pair(stem, 201, shipped=False)
        assert (pack.root / f"{ALPHA}.srtheme").is_file()
    settings = launches.first(pack.older_settings(BETA, favourites={
        "settings": [pack.settings_id(stem)], "widgets": [pack.widget_id(ALPHA)]}))
    [(name, found)] = owned(settings).items()
    assert draws(found, mine) and name == ("Alpha (edited)" if stem in (ALPHA, "Alpha") else stem)
    [entry] = [entry for entry in build_appearance_catalog(conversion.appearance_folders(settings)).entries if entry.user_owned]
    shipped_id = shipped_appearance_id(ALPHA)
    assert read_appearance_state(settings).favourites == (
        (entry.theme_id,) if stem == ALPHA else (entry.theme_id, shipped_id))
    assert draws(project_appearance(load_appearance_file(pack.root / appearance_filename(shipped_id))), shipped)


def test_one_changed_half_of_a_shipped_theme_is_a_theme_of_its_own(pack, launches):
    from tests._older_theme_files import save_widget_theme_file
    from tests._appearance_pack import widget_theme
    cards = widget_theme(ALPHA, 201, theme_id=pack.widget_id(ALPHA), link=pack.settings_id(ALPHA))
    save_widget_theme_file(cards, pack.root / "widgets" / f"{ALPHA}.srwtheme")
    copied = replace(cards, name="Night Cards", colors={**cards.colors, "card.border": cards.colors["card.background"]})
    save_widget_theme_file(copied, pack.root / "widgets" / "Night Cards.srwtheme")       # a copy keeps the ID it had
    settings = launches.first(pack.older_settings(BETA))
    window = pack.pairs[ALPHA][0]
    assert {name: draws(found, (window, copied if "Night" in name else cards)) for name, found in owned(settings).items()
            } == {"Alpha (edited)": True, "Alpha + Night Cards": True}


def test_a_name_that_only_looks_like_a_shipped_theme_waits_for_its_own_file(pack, launches):
    settings = launches.first(pack.older_settings("Alpha \u2605", favourites={"settings": [pack.settings_id("Alpha [Mine]")]}))
    state = read_appearance_state(settings)
    assert state.selected_id == pack.settings_id("Alpha \u2605") and state.favourites == (pack.settings_id("Alpha [Mine]"),)
    mine = pack.add_pair("Alpha \u2605", 201, shipped=False)
    pack.add_pair("Alpha [Mine]", 202, shipped=False)
    settings = launches.again()
    assert_draws(settings, mine)
    assert set(owned(settings)) == {"Alpha \u2605", "Alpha [Mine]"}


def test_old_copies_of_shipped_themes_do_not_flood_the_list(pack, launches):
    for stem in (ALPHA, BETA):
        pack.add_pair(stem, 222, shipped=False, once=True)
    assert not owned(launches.first(pack.older_settings(DEFAULT_STEM)))


def test_another_builds_newer_pack_is_not_the_users(two_builds, launches):
    """A checkout from before a theme was changed starts beside an installed product that ships the new one."""
    here, there = two_builds
    there.add_pair(ALPHA, 230)
    assert not owned(launches.first(here.older_settings(ALPHA)))


# Odd files ----------------------------------------------------------------------------------------------------------------

def _with_number(pack, stem: str, text: str) -> Path:
    """``stem``'s Settings file with ``text`` as the blur of one shadow."""
    path = pack.root / f"{stem}.srtheme"
    payload = json.loads(path.read_text(encoding="utf-8"))
    next(iter(payload["shadows"].values()))["blur_radius"] = "HERE"
    path.write_text(json.dumps(payload).replace('"HERE"', text), encoding="utf-8")
    return path


@pytest.mark.parametrize("number", ["1e999", "Infinity", "NaN"])
@pytest.mark.parametrize("selected", [True, False])
def test_a_number_out_of_range_is_read_as_the_older_version_read_it(pack, launches, number, selected):
    from ui.settings_theme_io import load_settings_theme_file
    _window, cards = pack.add_pair("My Own [Smoked]", 123, shipped=False)
    odd = load_settings_theme_file(_with_number(pack, "My Own [Smoked]", number))
    settings = launches.first(pack.older_settings("My Own [Smoked]" if selected else ALPHA))
    assert not chosen(settings).error and draws(owned(settings)["My Own [Smoked]"], (odd, cards))
    if selected:
        assert_draws(settings, (odd, cards))
    files = launches.files()
    settings = launches.again()
    assert launches.files() == files and set(owned(settings)) == {"My Own [Smoked]"}
    # The Dashboard's first start finds the same document, not one more beside it.
    folders = conversion.appearance_folders(settings)
    older = pack.older_settings("My Own [Smoked]")
    again = conversion.convert_older_themes(ui=older["ui"], widget_theme=older["widget_theme"], stored=None,
                                            profile_dir=launches.tmp_path / "dashboard", folders=folders)
    assert set(owned(settings)) == {"My Own [Smoked]"} and again.selected_name == "My Own [Smoked]"


ODD_FILES = {"a 400 digit number": lambda pack, stem: _with_number(pack, stem, "9" * 400),
             "a number Python will not read": lambda pack, stem: _with_number(pack, stem, "9" * 5000),
             "deep nesting": lambda pack, stem: _with_number(pack, stem, "[" * 200_000 + "]" * 200_000)}


@pytest.mark.parametrize("odd", ODD_FILES)
@pytest.mark.parametrize("when", ["first start", "later"])
def test_an_odd_file_is_told_once_skipped_and_holds_nothing(pack, launches, caplog, odd, when):
    pack.add_pair("Fine [Mica]", 99, shipped=False)

    def make_odd():
        pack.add_pair("My Own [Smoked]", 123, shipped=False)
        (pack.root / "widgets" / "My Own [Smoked].srwtheme").unlink()
        ODD_FILES[odd](pack, "My Own [Smoked]")

    if when == "first start":
        make_odd()
    settings = launches.first(pack.older_settings(ALPHA, BETA))
    if when == "later":
        make_odd()
        settings = launches.again()
    files, told = launches.files(), []
    for _start in range(3):
        assert_draws(settings, (pack.pairs[ALPHA][0], pack.pairs[BETA][1]))
        assert not chosen(settings).error and set(owned(settings)) == {"Fine [Mica]", "Alpha + Beta"}
        told.append(len([record for record in caplog.records if "My Own" in record.getMessage()]))
        settings = launches.again()
    assert told[0] and told == [told[0]] * 3 and launches.files() == files


@pytest.mark.parametrize("odd", ODD_FILES)
def test_a_selected_odd_file_leaves_a_look_and_the_choice(pack, launches, odd):
    pack.add_pair("My Own [Smoked]", 123, shipped=False)
    ODD_FILES[odd](pack, "My Own [Smoked]")
    settings = launches.first(pack.older_settings("My Own [Smoked]", BETA))
    files = launches.files()
    for _start in range(2):
        assert drawn(settings)[1].draws_like(pack.pairs[BETA][1]) and "My Own" in chosen(settings).error
        assert launches.files() == files
        settings = launches.again()
    mine = pack.add_pair("My Own [Smoked]", 140, shipped=False)       # its user mended it
    assert_draws(launches.again(), (mine[0], pack.pairs[BETA][1]))


# A file somebody else has open for a moment ---------------------------------------------------------------------------------

def test_a_document_that_is_busy_for_a_moment_is_asked_for_again(pack, tmp_path, monkeypatch):
    older = pack.older_settings(ALPHA, BETA)
    folder = tmp_path / "busy"
    real, refused = user_files.load_appearance_file, []

    def busy(path):
        if Path(path).parent == folder / "themes" and len(refused) < 2:
            refused.append(path)
            raise PermissionError(errno.EACCES, "Permission denied", str(path))
        return real(path)

    monkeypatch.setattr(user_files, "load_appearance_file", busy)
    assert _convert(pack, folder, older).selected_name == "Alpha + Beta" and len(refused) == 2
    monkeypatch.setattr(user_files, "load_appearance_file", lambda path: refused.append(path) or (_ for _ in ()).throw(
        PermissionError(errno.EACCES, "Permission denied", str(path))) if Path(path).parent == folder / "themes" else real(path))
    refused.clear()
    with pytest.raises(conversion.ConversionHeld, match="Permission denied"):
        _convert(pack, folder, older)
    assert 1 < len(refused) < 20                                      # for a moment, not for ever


@pytest.mark.parametrize("busy", ["the backup", "a theme file"])
def test_any_file_that_is_busy_for_a_moment_is_asked_for_again(pack, tmp_path, monkeypatch, busy):
    older, folder = pack.older_settings(ALPHA, BETA), tmp_path / "busy"
    where = folder / "backups" if busy == "the backup" else pack.root
    real, refused = Path.read_bytes, {}

    def read(path):
        if path.is_relative_to(where) and path.suffix == ".srtheme" and refused.setdefault(path, 0) < 2:
            refused[path] += 1
            raise PermissionError(errno.EACCES, "Permission denied", str(path))
        return real(path)

    monkeypatch.setattr(Path, "read_bytes", read)
    done = _convert(pack, folder, older)
    assert done.selected_name == "Alpha + Beta" and not done.notes and refused


def test_a_record_that_cannot_be_written_holds_nothing_up(pack, tmp_path, monkeypatch):
    """Every start then does the work again and finds its own documents."""
    mine = pack.add_pair("My Own [Smoked]", 123, shipped=False)
    older, tried = pack.older_settings(ALPHA, BETA), []

    def write(path, _payload, **_options):
        tried.append(path)
        raise PermissionError(errno.EACCES, "Permission denied", str(path))

    monkeypatch.setattr("ui.appearance_older_files.atomic_write_bytes", write)
    folders = AppearanceFolders(pack.root, tmp_path / "themes")
    first = _convert(pack, tmp_path, older)
    assert first.selected_name == "Alpha + Beta" and tried
    second = conversion.convert_older_themes(**{key: older[key] for key in ("ui", "widget_theme")}, stored=first.root,
                                             profile_dir=tmp_path, folders=folders)
    assert second.root is None
    named = {entry.name: project_appearance(entry.theme) for entry in build_appearance_catalog(folders).entries
             if entry.user_owned}
    assert set(named) == {"Alpha + Beta", "My Own [Smoked]"} and draws(named["My Own [Smoked]"], mine)


# Two starts at once -------------------------------------------------------------------------------------------------------

def test_a_write_windows_refuses_because_the_other_start_did_it_is_done(pack, tmp_path, monkeypatch):
    from core.utils import atomic_files
    real = atomic_files.atomic_write_bytes
    older = _busy_older(pack)

    def lost_the_race(path, payload, **options):
        real(path, payload, **options)
        raise PermissionError(errno.EACCES, "Access is denied", str(path))

    monkeypatch.setattr(conversion, "atomic_write_bytes", lost_the_race)
    monkeypatch.setattr("ui.appearance_theme.atomic_write_bytes", lost_the_race)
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
    # The other profile's theme is not here either, so the import keeps the one that waits.
    default = shipped_appearance_id(DEFAULT_STEM) if act == "reset" else ""
    assert read_appearance_state(settings).selected_id == default
    let_it_finish()
    settings = launches.again()
    state = read_appearance_state(settings)
    assert not chosen(settings).error
    assert state.selected_id == default if default else chosen(settings).theme.name == "Alpha + Beta (edited)"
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

@pytest.fixture
def opened(monkeypatch):
    """The names of the theme files somebody opens, and how often a folder is listed."""
    import io
    import os
    names, listings = [], []
    real, real_scan = io.open, os.scandir

    def watch(file, *args, **kwargs):
        if str(file).endswith((".srtheme", ".srwtheme", ".srappearance")):
            names.append(Path(str(file)).name)
        return real(file, *args, **kwargs)

    monkeypatch.setattr(io, "open", watch)
    monkeypatch.setattr(os, "scandir", lambda path: listings.append(str(path)) or real_scan(path))
    return names, listings


@pytest.mark.parametrize("kind", ["converted", "new", "choice remembered", "unreadable file"])
def test_a_start_with_nothing_new_opens_no_theme_file(pack, launches, opened, kind):
    pack.add_pair("My Own [Smoked]", 123, shipped=False)
    if kind == "unreadable file":
        (pack.root / "Broken One.srtheme").write_text("{", encoding="utf-8")
    favourites = {"settings": [pack.settings_id("Gone Too")]}
    launches.first({"converted": _busy_older(pack), "new": {}, "unreadable file": pack.older_settings(ALPHA),
                    "choice remembered": pack.older_settings("Never There", BETA, favourites=favourites)}[kind])
    names, listings = opened
    assert names                                                      # the first start had to
    files, state = launches.files(), read_appearance_state(launches.settings)
    assert launches.settings.flush(timeout=5.0)
    names.clear(), listings.clear()
    settings = launches.again()
    assert names == []
    assert len([path for path in listings if Path(path).is_relative_to(pack.root)]) == 2    # one listing a folder
    assert read_appearance_state(settings) == state and launches.files() == files


def test_a_second_launch_does_nothing(pack, launches):
    launches.first(_busy_older(pack))
    files, state = launches.files(), read_appearance_state(launches.settings)
    assert files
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
