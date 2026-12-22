"""The user's own Appearance Themes as files: one saved, the version it replaces, one sent out and one read in.

**A saved file is never written over.** A user document's ID is the hash of its content and its file is named after it, so
another version is another file and another choice. A name that is taken by something else (a document its user edited by
hand) keeps its place and the new one is numbered (:func:`placed_document`).

**The version a save replaces is set aside**, in ``set_aside/`` beside the user's themes, never deleted: Undo and Revert
Changes in Settings, the other product (the saver and the Dashboard share the folder, each with its own choice) and an
older snapshot can still name it. The catalogue resolves it by its ID and lists it only while it is the choice
(``ui/appearance_catalog.py``); an undo or a revert back to it lists it again (:func:`list_chosen_again`). A theme the
user takes off the list goes the same way (:func:`take_off_the_list`).

File work runs on the settings disk owner (``run_file_action``): call these from something the user asked for, never from
a timer.
"""
from __future__ import annotations

from collections.abc import Callable
from contextlib import AbstractContextManager, nullcontext
from dataclasses import replace
import hashlib
import json
import os
from pathlib import Path

from core.logging.logger import get_logger
from core.settings.disk_owner import run_file_action
from core.utils.atomic_files import patiently, write_and_check
from ui.appearance_catalog import (
    SET_ASIDE_FOLDER, USER_ID_PREFIX, AppearanceFolders, admit_user_appearance, appearance_filename, appearance_folders,
    forget_user_appearance, get_current_appearance_catalog,
)
from ui.appearance_theme import (
    APPEARANCE_FILE_EXTENSION, AppearanceTheme, ThemeFileError, appearance_to_payload, load_appearance_file,
    save_appearance_file,
)

logger = get_logger(__name__)

#: A theme file is some twenty kilobytes; a file this large is something else and is not read.
LARGEST_THEME_FILE = 4 * 1024 * 1024


# One document in one folder -------------------------------------------------------------------------------------------

def user_document(theme: AppearanceTheme) -> AppearanceTheme:
    """``theme`` as a document the user owns: its ID is the hash of everything else it holds, in no order (a snapshot
    sorts its keys)."""
    held = json.dumps({**appearance_to_payload(theme), "theme_id": ""}, sort_keys=True, separators=(",", ":"))
    return replace(theme, theme_id=USER_ID_PREFIX + hashlib.sha256(held.encode("utf-8")).hexdigest()[:16])


def placed_document(theme: AppearanceTheme, folder: Path) -> AppearanceTheme:
    """``theme`` as this folder can take it: under its own ID, or numbered beside a file of that name which holds
    something else (a document its user edited by hand). Writes nothing."""
    placed, number = theme, 1
    while _file_holds(Path(folder) / appearance_filename(placed.theme_id), placed) is False:
        number += 1
        placed = user_document(replace(theme, name=f"{theme.name} ({number})"))
    return placed


def save_user_document(theme: AppearanceTheme, folder: Path) -> Path:
    """Write a placed user document unless it is there already, and read it back whole. A file that holds anything
    else is refused, never written over."""
    path = Path(folder) / appearance_filename(theme.theme_id)
    held = _file_holds(path, theme)
    if held is None:
        _write_whole(theme, path)
    elif not held:
        raise OSError(f"{path} already holds another theme")
    return path


def document_is_here(theme: AppearanceTheme, folder: Path) -> bool:
    """Whether the file of ``theme``'s ID in this folder holds exactly ``theme``."""
    name = appearance_filename(theme.theme_id)
    return name is not None and _file_holds(Path(folder) / name, theme) is True


def _file_holds(path: Path, theme: AppearanceTheme) -> bool | None:
    """Whether the file holds exactly ``theme``; None when there is no such file. One that stays shut raises."""
    try:
        return patiently(lambda: load_appearance_file(path)) == theme
    except FileNotFoundError:
        return None
    except ValueError:
        return False


def _write_whole(theme: AppearanceTheme, path: Path) -> None:
    write_and_check(path, lambda: save_appearance_file(theme, path), lambda: _file_holds(path, theme) is True)


# The user's themes of a profile ---------------------------------------------------------------------------------------

def user_folder(settings) -> Path:
    folder = appearance_folders(settings).user
    if folder is None:
        raise OSError("this profile has no folder for the user's own themes")
    return folder


def _place(theme: AppearanceTheme, folder: Path) -> tuple[AppearanceTheme, Path, bool]:
    """(the document as saved, its file, whether this wrote it)."""
    placed = placed_document(user_document(theme), folder)
    already = document_is_here(placed, folder)
    return placed, save_user_document(placed, folder), not already


def keep_unchosen(settings, theme: AppearanceTheme) -> AppearanceTheme:
    """Save ``theme`` as one of the user's own and list it; the choice stays what it is."""
    folder = user_folder(settings)
    saved, path, _new = run_file_action(lambda: _place(theme, folder))
    admit_user_appearance(path, saved)
    return saved


def keep_and_choose(settings, theme: AppearanceTheme, *, replaces: str = "",
                    step: Callable[[], AbstractContextManager] = nullcontext) -> AppearanceTheme:
    """Save ``theme`` as one of the user's own and make it the choice. ``replaces``: the ID of the document it is the new
    version of (the working copy's too), or "" for one of its own. ``step``: what the one settings write runs in.

    A failure leaves the file, the choice and the active theme as they were."""
    from ui.appearance_selection import choose_kept_appearance

    folder = user_folder(settings)
    replaced = next((entry for entry in get_current_appearance_catalog().entries
                     if entry.user_owned and entry.theme_id == replaces), None)
    saved, path, is_new = run_file_action(lambda: _place(theme, folder))
    admit_user_appearance(path, saved)
    try:
        with step():
            choose_kept_appearance(settings, saved, replaces=replaces)
    except Exception:
        if is_new:
            forget_user_appearance(saved.theme_id)
            run_file_action(lambda: path.unlink(missing_ok=True))
        raise
    if replaced is not None and replaced.theme_id != saved.theme_id:
        _move(replaced, folder / SET_ASIDE_FOLDER, set_aside=True)
    return saved


def list_chosen_again(settings) -> None:
    """The stored choice went back to a version a save had set aside: that is the user's theme again."""
    from ui.appearance_selection import read_appearance_state

    wanted = read_appearance_state(settings).selected_id
    entry = next((entry for entry in get_current_appearance_catalog().set_aside if entry.theme_id == wanted), None)
    if entry is not None:
        _move(entry, user_folder(settings), set_aside=False)


def take_off_the_list(settings, theme_id: str) -> bool:
    """The user wants this theme of theirs out of the list: it is set aside as a replaced version is. Whether it is off."""
    entry = next((entry for entry in get_current_appearance_catalog().entries
                  if entry.user_owned and entry.theme_id == theme_id), None)
    return entry is not None and _move(entry, user_folder(settings) / SET_ASIDE_FOLDER, set_aside=True)


def _move(entry, folder: Path, *, set_aside: bool) -> bool:
    """Move a user document's file between the listed ones and those set aside. One that cannot be moved stays where it
    is: it is one row more or less in a list, never a reason to undo what was saved."""
    target = folder / appearance_filename(entry.theme_id)

    def move() -> None:
        folder.mkdir(parents=True, exist_ok=True)
        if _file_holds(target, entry.theme) is False:
            raise OSError(f"{target} holds another theme")
        patiently(lambda: os.replace(entry.source_path, target))

    try:
        run_file_action(move)
    except OSError as exc:
        logger.warning("[APPEARANCE] %s was not moved to %s: %s", entry.name, folder, exc)
        return False
    admit_user_appearance(target, entry.theme, set_aside=set_aside)
    return True


# To and from anywhere else ----------------------------------------------------------------------------------------------

def _is_inside(path: Path, folder: Path | None) -> bool:
    return folder is not None and path.resolve().is_relative_to(Path(folder).resolve())


def export_appearance(theme: AppearanceTheme, path: Path, folders: AppearanceFolders) -> Path:
    """Write ``theme`` to a file the user named, whose overwriting they confirmed. SRPSS's own theme folders are refused:
    an update replaces the one, and a file there would take the place of a theme in the other."""
    path = Path(path)

    def write() -> Path:
        target = path
        if target.suffix.lower() != APPEARANCE_FILE_EXTENSION:
            target = target.with_name(target.name + APPEARANCE_FILE_EXTENSION)
            if target.exists():                            # not the name whose overwriting was confirmed
                raise FileExistsError(f"{target.name} is there already")
        if any(_is_inside(target, folder) for folder in (folders.shipped, folders.user)):
            raise ValueError("that is the folder SRPSS keeps its own themes in; choose another")
        _write_whole(user_document(theme), target)
        return target

    return run_file_action(write)


def read_appearance(path: Path) -> AppearanceTheme:
    """The theme in a file from anywhere, through the production loader, or an error that says what is wrong with it."""
    path = Path(path)

    def read() -> AppearanceTheme:
        if path.stat().st_size > LARGEST_THEME_FILE:
            raise ThemeFileError("it is far too large to be a theme")
        return load_appearance_file(path)

    return run_file_action(read)


__all__ = [
    "document_is_here", "export_appearance", "keep_and_choose", "keep_unchosen", "list_chosen_again", "placed_document",
    "read_appearance", "save_user_document", "take_off_the_list", "user_document", "user_folder",
]
