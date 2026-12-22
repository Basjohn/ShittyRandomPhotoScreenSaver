"""A tool's view of the operator's settings profile: a scratch copy, never the real files.

A tool that wants the operator's saved settings (a card extent, a source folder list, the Visualizer section) takes
them from a copy of the profile's settings files under ``.artifacts/scratch`` and reads them through a real
``SettingsManager`` built on that copy (``storage_base_dir``). The real profile is only read, by copying: the manager
the tool builds (it may fill defaults or migrate the layout) writes into the scratch folder, which is deleted when the
block succeeds and kept when it fails (``tools/artifact_paths.scratch``).
"""
from __future__ import annotations

import contextlib
import shutil
import sys
from pathlib import Path
from typing import Iterator

if str(Path(__file__).resolve().parents[1]) not in sys.path:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

#: The profile files a tool copies: the v3 owner files, or the older one-file profile (never the redo record).
PROFILE_FILES = ("settings_v3.json", "settings_v3.visualizer.json", "settings_v3.terrain.json", "settings_v2.json")
#: The data root both products share. The user's own Appearance Themes are in its ``themes/``, or in the profile's own
#: when that is its data root (``core.settings.storage_paths.get_user_themes_dir``).
SHARED_DATA_FOLDER = "SRPSS"
#: Application name -> the AppData folder of its profile.
PROFILE_FOLDERS = {"Screensaver": "SRPSS", "Dashboard": "SRPSS_Dashboard"}


def copy_profile_files(source_folder: Path, destination_folder: Path, only: Path | None = None) -> list[Path]:
    """Copy the profile's settings files from ``source_folder`` into ``destination_folder`` (created), and the user's
    own themes, which its settings may name; with ``only``, just that main file and its owner sibling. The source is
    only read."""
    destination_folder.mkdir(parents=True, exist_ok=True)
    names = PROFILE_FILES
    if only is not None:
        from core.settings.owner_files import owner_paths
        names = tuple(dict.fromkeys((only.name, *(p.name for p in owner_paths(only).values()))))
        source_folder = only.parent
    copied = []
    for name in names:
        source = source_folder / name
        if source.is_file():
            shutil.copy2(source, destination_folder / name)
            copied.append(destination_folder / name)
    return copied + _copy_user_themes(source_folder, destination_folder)


def _copy_user_themes(source_folder: Path, destination_folder: Path) -> list[Path]:
    """The user's own themes, to both places the copy may be read from: a manager built on it (its own data root), and
    a product started with the copy's parent as its AppData (the shared one)."""
    def homes(folder: Path) -> list[Path]:
        shared = folder.parent / SHARED_DATA_FOLDER
        return list(dict.fromkeys((folder / "themes", shared / "themes") if folder.name in PROFILE_FOLDERS.values()
                                  else (folder / "themes",)))

    themes = {path.name: path for home in reversed(homes(source_folder)) for path in home.glob("*.srappearance")}
    copied = []
    for home in homes(destination_folder) if themes else ():
        home.mkdir(parents=True, exist_ok=True)
        for name, source in themes.items():
            shutil.copy2(source, home / name)
            copied.append(home / name)
    return copied


@contextlib.contextmanager
def copied_settings_manager(owner: str, application: str = "Screensaver") -> Iterator["object"]:
    """A ``SettingsManager`` on a scratch copy of ``application``'s real profile (``owner`` names the scratch folder)."""
    from core.platform_paths import user_roaming_root
    from core.settings.settings_manager import SettingsManager
    from tools import artifact_paths

    with artifact_paths.scratch(owner) as base:
        copy_profile_files(user_roaming_root() / PROFILE_FOLDERS[application],
                           base / PROFILE_FOLDERS[application])
        manager = SettingsManager(application=application, storage_base_dir=base)
        try:
            yield manager
        finally:
            manager.flush(timeout=10.0)
