"""Theme catalogue and persisted selection for the Settings GUI.

This layer deliberately does not choose where the packaged ``themes`` directory
lives. Callers inject that directory, allowing source, portable and frozen
builds to resolve installation layout in their own build/startup authority.

The compiled ``DEFAULT_DARK_SETTINGS_THEME`` is always catalogue entry zero and
is never loaded from disk. ``themes/Default Dark.srtheme`` is an optional
canonical mirror/template only; it cannot override the built-in fallback.

Startup ordering rule
---------------------
Resolve and activate the persisted selection before constructing Settings
widgets. ``activate_persisted_settings_theme`` performs one resolved runtime
activation only; it never resets to Default Dark before trying a custom theme.
This avoids a loader-created Default->custom visual flash while retaining an
unconditional built-in fallback when the selection cannot be resolved.

Reading the catalogue (plan 13.2t)
----------------------------------
Activation reads only what the selection needs: the selected file (a retagged
name's few same-stem candidates; nothing for the built-in), never the other
files, so a Settings dialog's constructor parses one theme, not every one
(0.4 s of its open in the saver's Settings session). It publishes that partial
catalogue with its completion pending. The rest is read once, by whichever
comes first: ``complete_settings_theme_catalog_step`` (the dialog's idle queue,
a few files per slice, ``CATALOG_SLICE_BUDGET_S``) or the first reader
(``get_current_settings_theme_catalog`` finishes it synchronously, so no reader
ever sees a partial catalogue). The completed catalogue is the one
``build_settings_theme_catalog`` gives for the files listed at activation, with
the selected theme's spec object reused, and the dialog's release (below)
applies to it as to the partial one it was handed.
"""

from __future__ import annotations

from dataclasses import dataclass
from os import PathLike
from pathlib import Path
from typing import Any, Mapping, Protocol

from ui.settings_theme_io import (
    SETTINGS_THEME_FILE_EXTENSION,
    SettingsThemeFileError,
    discover_settings_theme_files,
    load_settings_theme_file,
)
from ui.settings_theme_runtime import get_active_settings_theme, set_active_settings_theme
from ui.settings_theme_spec import (
    DEFAULT_DARK_SETTINGS_THEME,
    SettingsThemeSpec,
    strip_material_tag,
)


BUILTIN_DEFAULT_THEME_ID = "builtin:default-dark"
CANONICAL_DEFAULT_THEME_FILENAME = "Default Dark.srtheme"
SETTINGS_THEME_SELECTION_KEY = "ui.settings_theme_selection"


def _canonical_default_theme_id() -> str:
    """Return the Settings-theme default owned by canonical SRPSS defaults.

    Missing persisted selection is a defaults concern, not a catalogue fallback
    concern.  Keep the compiled Default Dark fallback for unavailable/invalid
    themes, but never let it become a second fresh-install defaults authority.
    """

    from core.settings.default_contract import require_canonical_default

    raw = require_canonical_default("ui.settings_theme_selection")
    if not isinstance(raw, str) or not raw.strip():
        raise RuntimeError(
            "Canonical defaults require non-empty ui.settings_theme_selection"
        )
    return raw.strip()


class SettingsThemeSelectionStore(Protocol):
    """Minimal SettingsManager-compatible persistence surface."""

    def get(self, key: str, default: Any = None) -> Any:
        ...

    def set(self, key: str, value: Any) -> None:
        ...


@dataclass(frozen=True, slots=True)
class SettingsThemeCatalogEntry:
    """One selectable, fully validated theme."""

    theme_id: str
    name: str
    theme: SettingsThemeSpec
    source_path: Path | None
    is_builtin: bool = False


@dataclass(frozen=True, slots=True)
class SettingsThemeCatalogIssue:
    """One discovered theme file intentionally excluded from selection."""

    source_path: Path
    error: str


@dataclass(frozen=True, slots=True)
class SettingsThemeCatalog:
    """Resolved selectable themes plus non-fatal discovery issues."""

    entries: tuple[SettingsThemeCatalogEntry, ...]
    issues: tuple[SettingsThemeCatalogIssue, ...]
    canonical_default_path: Path | None = None

    @property
    def builtin_default(self) -> SettingsThemeCatalogEntry:
        return self.entries[0]

    def entry_by_id(self, theme_id: str) -> SettingsThemeCatalogEntry | None:
        normalized = str(theme_id)
        for entry in self.entries:
            if entry.theme_id == normalized:
                return entry
        return None


def _builtin_default_entry() -> SettingsThemeCatalogEntry:
    return SettingsThemeCatalogEntry(
        theme_id=BUILTIN_DEFAULT_THEME_ID,
        name=DEFAULT_DARK_SETTINGS_THEME.name,
        theme=DEFAULT_DARK_SETTINGS_THEME,
        source_path=None,
        is_builtin=True,
    )


_current_settings_theme_catalog = SettingsThemeCatalog(
    entries=(_builtin_default_entry(),),
    issues=(),
)

#: The published partial catalogue and the reader that completes it; dropped once complete or no longer published.
_pending_completion: tuple[SettingsThemeCatalog, "_SettingsThemeCatalogReader"] | None = None
#: The partial catalogue an activation handed out and the complete one that replaced it (the release's lineage).
_completed_from: tuple[SettingsThemeCatalog, SettingsThemeCatalog] | None = None

#: How long one idle completion slice may read files for (at least one file a slice).
CATALOG_SLICE_BUDGET_S = 0.025


def _pending_reader() -> "_SettingsThemeCatalogReader | None":
    global _pending_completion
    if _pending_completion is None:
        return None
    partial, reader = _pending_completion
    if partial is not _current_settings_theme_catalog:
        _pending_completion = None          # a newer catalogue (or a test's) was published over it
        return None
    return reader


def _publish_completed(reader: "_SettingsThemeCatalogReader") -> None:
    global _current_settings_theme_catalog, _pending_completion, _completed_from
    partial = _current_settings_theme_catalog
    complete = reader.catalog()
    _current_settings_theme_catalog = complete
    _completed_from = (partial, complete)
    _pending_completion = None


def complete_settings_theme_catalog_step() -> bool:
    """Read the published catalogue's next files for up to ``CATALOG_SLICE_BUDGET_S``; whether files remain.

    The dialog's idle queue calls this until it returns False. Nothing pending (complete, released or replaced): False.
    """

    import time

    reader = _pending_reader()
    if reader is None:
        return False
    deadline = time.perf_counter() + CATALOG_SLICE_BUDGET_S
    reader.read_next()
    while not reader.done and time.perf_counter() < deadline:
        reader.read_next()
    if reader.done:
        _publish_completed(reader)
        return False
    return True


def get_current_settings_theme_catalog() -> SettingsThemeCatalog:
    """Return the last startup-resolved catalogue, or built-in-only fallback.

    Always complete: a catalogue still being read at idle is finished here first.
    """

    reader = _pending_reader()
    if reader is not None:
        reader.finish()
        _publish_completed(reader)
    return _current_settings_theme_catalog


@dataclass(frozen=True, slots=True)
class SettingsThemeSelectionResolution:
    """A persisted request resolved to one always-valid ThemeSpec."""

    requested_theme_id: str
    entry: SettingsThemeCatalogEntry
    used_fallback: bool
    error: str | None = None


@dataclass(frozen=True, slots=True)
class SettingsThemeStartupResult:
    """Catalogue + one resolved activation outcome."""

    catalog: SettingsThemeCatalog
    resolution: SettingsThemeSelectionResolution

    @property
    def theme(self) -> SettingsThemeSpec:
        return self.resolution.entry.theme


def _file_theme_id(filename: str) -> str:
    """Return a portable file-backed identity containing no install path."""

    name = str(filename)
    path = Path(name)
    if (
        not name
        or path.name != name
        or name in {".", ".."}
        or path.suffix.lower() != SETTINGS_THEME_FILE_EXTENSION
    ):
        raise ValueError("Theme filename must be one plain .srtheme basename")
    return f"file:{name}"


def _filename_from_theme_id(theme_id: str) -> str | None:
    prefix = "file:"
    if not isinstance(theme_id, str) or not theme_id.startswith(prefix):
        return None
    filename = theme_id[len(prefix):]
    try:
        if _file_theme_id(filename) != theme_id:
            return None
    except ValueError:
        return None
    return filename


def _read_catalog_file(
    path: Path,
) -> SettingsThemeCatalogEntry | SettingsThemeCatalogIssue | Path:
    """One discovered file's place in the catalogue: an entry, an issue, or (the canonical mirror) its path."""

    try:
        theme = load_settings_theme_file(path)
    except (OSError, SettingsThemeFileError, TypeError, ValueError) as exc:
        return SettingsThemeCatalogIssue(source_path=path, error=str(exc))

    # The canonical Default Dark file is a serialization mirror/template,
    # not a second authority. It may assist Foundry/export later but startup
    # does not depend on reading it to obtain the default appearance.
    if path.name.casefold() == CANONICAL_DEFAULT_THEME_FILENAME.casefold():
        if theme == DEFAULT_DARK_SETTINGS_THEME:
            return path
        return SettingsThemeCatalogIssue(
            source_path=path,
            error=(
                "Canonical Default Dark mirror does not equal the "
                "compiled fallback and was excluded."
            ),
        )

    try:
        theme_id = _file_theme_id(path.name)
    except ValueError as exc:
        return SettingsThemeCatalogIssue(source_path=path, error=str(exc))

    return SettingsThemeCatalogEntry(
        theme_id=theme_id,
        name=theme.name,
        theme=theme,
        source_path=path,
        is_builtin=False,
    )


class _SettingsThemeCatalogReader:
    """One themes directory's catalogue, read a file at a time (listed once, each file read at most once)."""

    def __init__(self, themes_directory: str | PathLike[str]) -> None:
        self.paths: tuple[Path, ...] = tuple(discover_settings_theme_files(Path(themes_directory)))
        self._read: dict[int, SettingsThemeCatalogEntry | SettingsThemeCatalogIssue | Path] = {}
        self._next = 0

    @property
    def done(self) -> bool:
        return len(self._read) == len(self.paths)

    def read(self, index: int) -> SettingsThemeCatalogEntry | SettingsThemeCatalogIssue | Path:
        if index not in self._read:
            self._read[index] = _read_catalog_file(self.paths[index])
        return self._read[index]

    def read_next(self) -> None:
        while self._next < len(self.paths) and self._next in self._read:
            self._next += 1
        if self._next < len(self.paths):
            self.read(self._next)

    def catalog(self) -> SettingsThemeCatalog:
        """The catalogue of the files read so far, in discovery (filename) order, the built-in entry first."""

        entries: list[SettingsThemeCatalogEntry] = [_builtin_default_entry()]
        issues: list[SettingsThemeCatalogIssue] = []
        canonical_default_path: Path | None = None
        for index in sorted(self._read):
            result = self._read[index]
            if isinstance(result, SettingsThemeCatalogEntry):
                entries.append(result)
            elif isinstance(result, SettingsThemeCatalogIssue):
                issues.append(result)
            else:
                canonical_default_path = result
        return SettingsThemeCatalog(
            entries=tuple(entries),
            issues=tuple(issues),
            canonical_default_path=canonical_default_path,
        )

    def finish(self) -> SettingsThemeCatalog:
        while not self.done:
            self.read_next()
        return self.catalog()


def build_settings_theme_catalog(
    themes_directory: str | PathLike[str],
) -> SettingsThemeCatalog:
    """Build a catalogue without changing the active runtime theme.

    The built-in Default Dark entry exists even when ``themes_directory`` does
    not exist. Invalid files are reported as issues and never become selectable.
    """

    # Discovery is already deterministic by filename; built-in remains first.
    return _SettingsThemeCatalogReader(themes_directory).finish()


def read_persisted_theme_id(
    settings: SettingsThemeSelectionStore,
) -> str:
    """Return the persisted portable theme identity or built-in default."""

    raw = settings.get(
        SETTINGS_THEME_SELECTION_KEY,
        _canonical_default_theme_id(),
    )
    if not isinstance(raw, str):
        return BUILTIN_DEFAULT_THEME_ID
    normalized = raw.strip()
    return normalized or BUILTIN_DEFAULT_THEME_ID


def _retagged_entry(catalog: SettingsThemeCatalog, filename: str | None) -> SettingsThemeCatalogEntry | None:
    """The one catalogue theme a missing ``file:`` identity names under a different material tag.

    A curated theme's file name ends with its material ("Pearl Blush [Three-Tone] [Glass].srtheme"); when the
    pack moves it to another material the file is renamed, and a stored selection of the old name still means it.
    Only a tagged name is bridged, only to exactly one theme with the same untagged stem.
    """

    if not filename:
        return None
    stem = Path(filename).stem
    base = strip_material_tag(stem)
    if not base or base == stem:
        return None
    matches = [
        entry for entry in catalog.entries
        if not entry.is_builtin and entry.source_path is not None
        and strip_material_tag(Path(entry.source_path).stem).casefold() == base.casefold()
    ]
    return matches[0] if len(matches) == 1 else None


def resolve_theme_selection(
    catalog: SettingsThemeCatalog,
    requested_theme_id: str | None,
) -> SettingsThemeSelectionResolution:
    """Resolve one identity without mutating persistence or runtime state."""

    requested = (
        str(requested_theme_id).strip()
        if requested_theme_id is not None
        else BUILTIN_DEFAULT_THEME_ID
    )
    if not requested:
        requested = BUILTIN_DEFAULT_THEME_ID

    entry = catalog.entry_by_id(requested)
    if entry is not None:
        return SettingsThemeSelectionResolution(
            requested_theme_id=requested,
            entry=entry,
            used_fallback=False,
            error=None,
        )

    filename = _filename_from_theme_id(requested)
    retagged = _retagged_entry(catalog, filename)
    if retagged is not None:
        # A curated theme whose material changed keeps its identity (Persisted_Input_Compatibility.md).
        return SettingsThemeSelectionResolution(
            requested_theme_id=requested,
            entry=retagged,
            used_fallback=False,
            error=None,
        )
    if filename is None and requested != BUILTIN_DEFAULT_THEME_ID:
        error = f"Invalid persisted Settings theme identity: {requested!r}"
    elif filename is not None:
        error = (
            f"Selected Settings theme {filename!r} is unavailable or invalid; "
            "using compiled Default Dark."
        )
    else:
        error = "Built-in Default Dark entry is unavailable."

    return SettingsThemeSelectionResolution(
        requested_theme_id=requested,
        entry=catalog.builtin_default,
        used_fallback=True,
        error=error,
    )


def resolve_persisted_settings_theme(
    settings: SettingsThemeSelectionStore,
    catalog: SettingsThemeCatalog,
) -> SettingsThemeSelectionResolution:
    """Resolve the stored selection without changing the active theme."""

    return resolve_theme_selection(
        catalog,
        read_persisted_theme_id(settings),
    )


def persist_settings_theme_selection(
    settings: SettingsThemeSelectionStore,
    catalog: SettingsThemeCatalog,
    theme_id: str,
) -> SettingsThemeCatalogEntry:
    """Persist only a currently selectable portable catalogue identity."""

    entry = catalog.entry_by_id(theme_id)
    if entry is None:
        raise ValueError(f"Unknown or invalid Settings theme id: {theme_id!r}")

    settings.set(SETTINGS_THEME_SELECTION_KEY, entry.theme_id)
    return entry


def activate_catalog_theme(
    entry: SettingsThemeCatalogEntry,
    *, force_refresh: bool = False,
) -> bool:
    """Activate one already-validated catalogue entry exactly once."""

    return set_active_settings_theme(entry.theme, force_refresh=force_refresh)


def activate_persisted_settings_theme(
    settings: SettingsThemeSelectionStore,
    themes_directory: str | PathLike[str],
) -> SettingsThemeStartupResult:
    """Resolve the persisted selection, then perform one runtime activation.

    Call this before constructing Settings widgets. Catalogue construction and
    persistence reads do not alter runtime state. There is intentionally no
    preliminary reset to Default Dark before resolving a custom selection.

    If the requested custom theme is absent/invalid, the single resolved
    activation is the compiled Default Dark ThemeSpec. The bad/missing persisted
    identity is deliberately retained so a temporarily unavailable file can
    recover on a later run instead of silently destroying the user's choice.
    """

    global _current_settings_theme_catalog, _pending_completion, _completed_from

    from core.settings.surface_opacity import project_settings_opacity_adjust, resolve_opacity_adjust

    from core.settings.surface_borders import project_settings_borderless, resolve_settings_borderless

    opacity_changed = project_settings_opacity_adjust(resolve_opacity_adjust(settings.get("widgets"), "settings"))
    opacity_changed = project_settings_borderless(resolve_settings_borderless(settings.get("ui"))) or opacity_changed
    requested = read_persisted_theme_id(settings)
    reader = _SettingsThemeCatalogReader(themes_directory)
    _read_selection_files(reader, requested)
    # The partial catalogue holds every file the selection can resolve to, so it resolves as the whole one would.
    catalog = reader.catalog()
    resolution = resolve_theme_selection(catalog, requested)
    activate_catalog_theme(resolution.entry, force_refresh=opacity_changed)
    _current_settings_theme_catalog = catalog
    _pending_completion = None if reader.done else (catalog, reader)
    _completed_from = None
    return SettingsThemeStartupResult(
        catalog=catalog,
        resolution=resolution,
    )


def _read_selection_files(reader: _SettingsThemeCatalogReader, requested: str) -> None:
    """Read the files ``requested`` resolves among: its own file, and when that is no entry, a retagged name's
    same-stem files (``_retagged_entry`` matches only among those). The built-in or an invalid identity reads none."""

    filename = _filename_from_theme_id(requested)
    if filename is None:
        return
    names = [path.name for path in reader.paths]
    if filename in names and isinstance(reader.read(names.index(filename)), SettingsThemeCatalogEntry):
        return
    stem = Path(filename).stem
    base = strip_material_tag(stem)
    if not base or base == stem:
        return
    for index, path in enumerate(reader.paths):
        if strip_material_tag(path.stem).casefold() == base.casefold():
            reader.read(index)


def release_settings_theme_catalog(catalog: SettingsThemeCatalog) -> bool:
    """Retire ``catalog`` with the Settings dialog that built it (its ``destroyed`` edge).

    Every theme file's spec is parsed into the catalogue (tens of thousands of objects); its readers are Settings
    surfaces only, and every dialog rebuilds it from disk before its first widget. Kept past the dialog, it sat in the
    heap frozen at the display reveal, and under a live Settings session in the heap every full collection rescans.
    The published catalogue shrinks to the built-in entry plus the active theme's entry (already held by the runtime),
    so the active theme still resolves. Only the catalogue that is still published is replaced: a newer dialog's
    catalogue is never released by an older dialog's teardown. The partial catalogue a dialog was handed stands for
    the complete one that replaced it (module docstring); a completion still pending is dropped unread. Returns
    whether it was released.
    """

    global _current_settings_theme_catalog, _pending_completion, _completed_from

    if catalog is not _current_settings_theme_catalog:
        lineage = _completed_from
        if lineage is None or lineage[0] is not catalog or lineage[1] is not _current_settings_theme_catalog:
            return False
        catalog = _current_settings_theme_catalog
    _pending_completion = None
    _completed_from = None
    active = get_active_settings_theme()
    builtin = catalog.builtin_default
    kept = tuple(entry for entry in catalog.entries[1:] if entry.theme is active)[:1]
    _current_settings_theme_catalog = SettingsThemeCatalog(
        entries=(builtin, *kept),
        issues=(),
        canonical_default_path=catalog.canonical_default_path,
    )
    return True


__all__ = [
    "BUILTIN_DEFAULT_THEME_ID",
    "CANONICAL_DEFAULT_THEME_FILENAME",
    "CATALOG_SLICE_BUDGET_S",
    "SETTINGS_THEME_SELECTION_KEY",
    "SettingsThemeCatalog",
    "SettingsThemeCatalogEntry",
    "SettingsThemeCatalogIssue",
    "SettingsThemeSelectionResolution",
    "SettingsThemeSelectionStore",
    "SettingsThemeStartupResult",
    "activate_catalog_theme",
    "activate_persisted_settings_theme",
    "build_settings_theme_catalog",
    "complete_settings_theme_catalog_step",
    "get_current_settings_theme_catalog",
    "persist_settings_theme_selection",
    "read_persisted_theme_id",
    "release_settings_theme_catalog",
    "resolve_persisted_settings_theme",
    "resolve_theme_selection",
]
