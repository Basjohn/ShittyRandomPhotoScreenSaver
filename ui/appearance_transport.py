"""The Appearance Theme in a settings snapshot (``.sst``): what an export carries, what an import brings in.

A snapshot names a theme by ID. One of the user's own is only a file on their computer, so the export carries the
selected one whole (``appearance.document``, as text like the working copy and never stored in settings) and the import
saves it here when it is missing.
An older snapshot holds a theme pair instead; it is converted on the way in (``ui/appearance_conversion.py``). A theme
that cannot be brought in leaves the current one selected, and the rest of the snapshot is imported all the same.

File work goes through ``run_file_action``, before the import takes the store's lock.
"""
from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from core.logging.logger import get_logger
from core.settings.disk_owner import run_file_action
from core.settings.older_theme_input_compat import is_older_theme_id
from core.settings.stored_values import thaw
from core.settings.widget_theme_input_compat import promote_legacy_widget_theme_state
from ui.appearance_catalog import (
    BUILTIN_APPEARANCE_ID, CUSTOM_APPEARANCE_ID, USER_ID_PREFIX, AppearanceFolders, admit_user_appearance,
    appearance_filename, appearance_folders,
)
from ui.appearance_conversion import (
    ConversionHeld, convert_snapshot, document_is_here, placed_document, save_user_document, user_document,
)
from ui.appearance_older_themes import OLDER_SETTINGS_KEYS, OLDER_WIDGET_ROOT
from ui.appearance_theme import appearance_from_json, appearance_to_text, load_appearance_file

logger = get_logger(__name__)

_CARRIED = ("selected_id", "custom", "favourites")       # ``conversion`` is this profile's own history
_notes: dict[Any, str] = {}


def take_import_note(settings) -> str:
    """What the last import of this profile could not bring in ("" when nothing), told once."""
    return _notes.pop(settings.get_storage_path(), "")


def outgoing_snapshot(settings, snapshot: Mapping[str, Any]) -> dict[str, Any]:
    """The snapshot to write: the older theme keys left out once converted, the user's selected theme put in."""
    result = dict(snapshot)
    root = result.get("appearance")
    if not isinstance(root, Mapping) or not root.get("conversion"):
        return result                                      # still waiting: the older pair is the only theme there is
    if is_older_theme_id(root.get("selected_id")):         # ... and here it is the one the user chose
        result["appearance"] = {**root, "selected_id": ""}
        return result
    result.pop(OLDER_WIDGET_ROOT, None)
    if isinstance(result.get("ui"), Mapping):
        result["ui"] = {key: value for key, value in result["ui"].items() if key not in OLDER_SETTINGS_KEYS}
    result["appearance"] = root = {key: root.get(key) for key in _CARRIED}
    selected = str(root["selected_id"] or "")
    if selected.startswith(USER_ID_PREFIX):
        try:
            root["document"] = appearance_to_text(run_file_action(lambda: _user_document(settings, selected)))
        except (OSError, TypeError, ValueError) as exc:
            logger.warning("[APPEARANCE] The snapshot names the theme %s without its file: %s", selected, exc)
    return result


def _user_document(settings, theme_id: str):
    folder = appearance_folders(settings).user
    if folder is None:
        raise OSError("this profile has no folder for the user's own themes")
    return load_appearance_file(folder / appearance_filename(theme_id))


def _is_here(folders: AppearanceFolders, theme_id: str) -> bool:
    if theme_id in (BUILTIN_APPEARANCE_ID, CUSTOM_APPEARANCE_ID):
        return True
    name = appearance_filename(theme_id)
    return name is not None and any((folder / name).is_file() for folder in (folders.shipped, folders.user)
                                    if folder is not None)


def _saved_document(text: str, selected: str, folders: AppearanceFolders, *, write: bool):
    """The snapshot's own copy of its selected theme, saved here under the ID its content gives: the one it came with,
    unless its user edited the file by hand. A file of that name which holds something else keeps its place, and the
    theme gets a name and an ID of its own."""
    theme = appearance_from_json(text)
    if selected != theme.theme_id or not selected.startswith(USER_ID_PREFIX):
        raise ValueError(f"the theme in the snapshot is not the one its ID {selected!r} names")
    if folders.user is None:
        raise OSError("this profile has no folder for the user's own themes")
    if document_is_here(theme, folders.user):              # the edited file itself, imported where it came from
        return theme
    theme = placed_document(user_document(theme), folders.user)
    if write:
        save_user_document(theme, folders.user)
    return theme


def _bring_in(root: Mapping[str, Any], folders: AppearanceFolders, *, write: bool) -> tuple[dict[str, Any], list]:
    """(the ``appearance`` values to import, the user documents now saved here), or an error that says why not."""
    stored = root.get("appearance")
    if isinstance(stored, Mapping) and stored.get("selected_id"):
        values = {key: stored[key] for key in _CARRIED if key in stored}
        selected, document = str(values["selected_id"]), stored.get("document")
        saved = [_saved_document(document, selected, folders, write=write)] if isinstance(document, str) else []
        if selected == CUSTOM_APPEARANCE_ID:
            appearance_from_json(values.get("custom"))     # a working copy nobody can read never replaces a theme
        if not saved and not _is_here(folders, selected):
            raise ValueError(f"the theme {selected!r} is not on this computer")
        if saved and saved[0].theme_id != selected:
            values["selected_id"] = saved[0].theme_id
            if isinstance(values.get("favourites"), (list, tuple)):
                values["favourites"] = [saved[0].theme_id if value == selected else value for value in values["favourites"]]
        return values, saved
    ui, widgets = root.get("ui"), root.get(OLDER_WIDGET_ROOT)
    if not isinstance(widgets, Mapping) and not (isinstance(ui, Mapping) and OLDER_SETTINGS_KEYS[0] in ui):
        return {}, []
    if isinstance(widgets, Mapping):
        widgets, _changed = promote_legacy_widget_theme_state(widgets)
    report = convert_snapshot(ui=ui, widget_theme=widgets, folders=folders, write=write)
    return {key: report.root[key] for key in _CARRIED}, list(report.saved)


def incoming_snapshot(settings, root: Mapping[str, Any], *, write: bool) -> dict[str, Any]:
    """The normalised snapshot with its theme as this profile stores it. ``write=False`` is the preview: it touches no
    file. Call it before taking the store's lock."""
    result = {key: value for key, value in root.items() if key not in ("appearance", OLDER_WIDGET_ROOT)}
    if isinstance(result.get("ui"), Mapping):
        result["ui"] = {key: value for key, value in result["ui"].items() if key not in OLDER_SETTINGS_KEYS}
        if not result["ui"]:
            del result["ui"]

    def bring_in():
        folders = appearance_folders(settings)             # finding them touches the disk too
        return folders, *_bring_in(root, folders, write=write)

    try:
        folders, values, saved = run_file_action(bring_in)
    except (ConversionHeld, OSError, TypeError, ValueError) as exc:
        logger.warning("[APPEARANCE] The snapshot's theme was not imported: %s", exc)
        if write:
            _notes[settings.get_storage_path()] = f"Your current theme was kept: {exc}."
        # Said out loud, or an import that replaces everything would put the default theme in its place.
        current = settings.get("appearance")
        if isinstance(current, Mapping):
            result["appearance"] = {key: thaw(current[key]) for key in _CARRIED if key in current}
        return result
    if values:
        result["appearance"] = values
    if write:
        for theme in saved:
            admit_user_appearance(folders.user / appearance_filename(theme.theme_id), theme)
    return result


__all__ = ["incoming_snapshot", "outgoing_snapshot", "take_import_note"]
