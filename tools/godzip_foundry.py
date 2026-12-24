#!/usr/bin/env python3
"""SRPSS GODZIP Foundry — Git-aware manifest ZIP creation, apply and debris review.

Run from the repository:
    python tools/godzip_foundry.py
    python tools/godzip_foundry.py --open C:\\path\\to\\GODZIP_xxx.zip

The companion ``godzip_foundry_core.py`` owns all archive/Git mutation logic.
The UI deliberately never infers deletion from a missing ZIP member.
"""
from __future__ import annotations

import argparse
import contextlib
from contextlib import contextmanager
import ctypes
import json
import os
import re
import shutil
import subprocess
import threading
import time
import zipfile
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path, PurePosixPath
import sys
from typing import Any, Callable, Iterable


def _early_repo_root() -> Path:
    parser = argparse.ArgumentParser(add_help=False)
    parser.add_argument("--repo")
    ns, _unknown = parser.parse_known_args()
    if ns.repo:
        return Path(ns.repo).expanduser().resolve()
    script = Path(__file__).resolve()
    candidate = script.parents[1]
    if (candidate / ".git").exists() or (candidate / "core").is_dir():
        return candidate
    return Path.cwd().resolve()


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="SRPSS GODZIP Foundry")
    parser.add_argument(
        "--repo",
        type=Path,
        default=_early_repo_root(),
        help="repository root to work on (default: the checkout this script lives in)",
    )
    parser.add_argument(
        "--open",
        dest="initial_zip",
        type=Path,
        metavar="INITIAL_ZIP",
        help="open this GODZIP on the Apply tab at start",
    )
    return parser


if __name__ == "__main__" and any(arg in ("-h", "--help") for arg in sys.argv[1:]):
    # Help must print without the Qt stack: the imports below need the resource packs a fresh checkout lacks.
    _build_parser().print_help()
    raise SystemExit(0)


def enable_windows_dpi_awareness() -> str:
    """Mirror Build Foundry's strongest-available per-monitor DPI setup."""
    if sys.platform != "win32":
        return "non-windows"
    try:
        user32 = ctypes.windll.user32
        fn = user32.SetProcessDpiAwarenessContext
        fn.argtypes = [ctypes.c_void_p]
        fn.restype = ctypes.c_bool
        if fn(ctypes.c_void_p(-4)):  # PER_MONITOR_AWARE_V2
            return "per-monitor-v2"
    except (AttributeError, OSError, ValueError):
        pass
    try:
        shcore = ctypes.windll.shcore
        fn = shcore.SetProcessDpiAwareness
        fn.argtypes = [ctypes.c_int]
        fn.restype = ctypes.c_long
        if fn(2) in (0, -2147024891):
            return "per-monitor-v1"
    except (AttributeError, OSError, ValueError):
        pass
    try:
        if ctypes.windll.user32.SetProcessDPIAware():
            return "system-aware"
    except (AttributeError, OSError, ValueError):
        pass
    return "unavailable"


def set_windows_app_id() -> None:
    if sys.platform != "win32":
        return
    try:
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(
            "JaydeVerElst.SRPSS.GodzipFoundry"
        )
    except (AttributeError, OSError, ValueError):
        pass


def _shell_open_associated_document(path: Path) -> int:
    """Open one document through the Windows shell and return a waitable handle.

    ``cmd /c start`` is deliberately not used here. Besides being sensitive to
    command-line quoting, it can report success even when no associated editor is
    actually launched. ShellExecuteEx is the association authority and, when the
    editor starts a distinct process, SEE_MASK_NOCLOSEPROCESS gives us a real
    process handle without polling. Single-instance/DDE editors may legitimately
    return no handle; the caller then keeps the snapshot armed for manual CHECK.
    """

    if sys.platform != "win32":
        raise OSError("Windows document association launch requested off Windows")

    class SHELLEXECUTEINFOW(ctypes.Structure):
        _fields_ = [
            ("cbSize", ctypes.c_ulong),
            ("fMask", ctypes.c_ulong),
            ("hwnd", ctypes.c_void_p),
            ("lpVerb", ctypes.c_wchar_p),
            ("lpFile", ctypes.c_wchar_p),
            ("lpParameters", ctypes.c_wchar_p),
            ("lpDirectory", ctypes.c_wchar_p),
            ("nShow", ctypes.c_int),
            ("hInstApp", ctypes.c_void_p),
            ("lpIDList", ctypes.c_void_p),
            ("lpClass", ctypes.c_wchar_p),
            ("hkeyClass", ctypes.c_void_p),
            ("dwHotKey", ctypes.c_ulong),
            ("hIcon", ctypes.c_void_p),
            ("hProcess", ctypes.c_void_p),
        ]

    shell32 = ctypes.WinDLL("shell32", use_last_error=True)
    launch = shell32.ShellExecuteExW
    launch.argtypes = [ctypes.POINTER(SHELLEXECUTEINFOW)]
    launch.restype = ctypes.c_int

    info = SHELLEXECUTEINFOW()
    info.cbSize = ctypes.sizeof(SHELLEXECUTEINFOW)
    info.fMask = 0x00000040  # SEE_MASK_NOCLOSEPROCESS
    info.lpVerb = "open"
    info.lpFile = str(Path(path).resolve())
    info.lpDirectory = str(Path(path).resolve().parent)
    info.nShow = 1  # SW_SHOWNORMAL

    if not launch(ctypes.byref(info)):
        native_error = int(ctypes.get_last_error() or 0)
        # ``os.startfile`` is still a real ShellExecute-backed open and is a safer
        # fallback than claiming success. It cannot provide an editor lifetime.
        try:
            os.startfile(str(path))
        except OSError as exc:
            if native_error:
                raise OSError(native_error, os.strerror(native_error), str(path)) from exc
            raise
        return 0
    return int(info.hProcess or 0)


def _wait_and_close_windows_process_handle(handle: int) -> None:
    """Wait for a ShellExecuteEx process handle and always release it."""

    if not handle:
        return
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    wait = kernel32.WaitForSingleObject
    wait.argtypes = [ctypes.c_void_p, ctypes.c_ulong]
    wait.restype = ctypes.c_ulong
    close = kernel32.CloseHandle
    close.argtypes = [ctypes.c_void_p]
    close.restype = ctypes.c_int
    try:
        result = int(wait(ctypes.c_void_p(handle), 0xFFFFFFFF))
        if result == 0xFFFFFFFF:  # WAIT_FAILED
            error = int(ctypes.get_last_error() or 1)
            raise OSError(error, os.strerror(error))
    finally:
        close(ctypes.c_void_p(handle))


_DPI_MODE = enable_windows_dpi_awareness()
set_windows_app_id()

_SCRIPT_DIR = Path(__file__).resolve().parent
_REPO_IMPORT_ROOT = _SCRIPT_DIR.parent
for _import_root in (_SCRIPT_DIR, _REPO_IMPORT_ROOT):
    if str(_import_root) not in sys.path:
        sys.path.insert(0, str(_import_root))

try:
    from PySide6.QtCore import QEvent, QObject, QPoint, QProcess, Qt, QTimer, QUrl, Signal
    from PySide6.QtGui import QColor, QDesktopServices, QFont, QGuiApplication, QIcon, QKeySequence, QShortcut
    from PySide6.QtWidgets import (
        QAbstractItemView,
        QApplication,
        QButtonGroup,
        QCheckBox,
        QComboBox,
        QDialog,
        QDialogButtonBox,
        QFileDialog,
        QFrame,
        QGridLayout,
        QHBoxLayout,
        QHeaderView,
        QLabel,
        QLineEdit,
        QLayout,
        QMainWindow,
        QPlainTextEdit,
        QProgressBar,
        QSizePolicy,
        QPushButton,
        QSplitter,
        QTabWidget,
        QToolButton,
        QTreeWidget,
        QTreeWidgetItem,
        QVBoxLayout,
        QWidget,
    )
except ImportError as exc:  # pragma: no cover - user environment contract
    raise SystemExit(
        "GODZIP Foundry requires PySide6. Run it from the same SRPSS environment "
        "that runs the other PySide6 Foundries."
    ) from exc

from godzip_script_runner import (  # noqa: E402
    ScriptRunError, add_repo_venv_to_script, create_script_results_zip, normalize_script_paste, snapshot_loose_logs,
)

from godzip_foundry_core import (  # noqa: E402
    ArchiveInspection,
    DebrisItem,
    GodzipError,
    PullInspection,
    RepoFile,
    RUN_DEFAULT_FLAGS,
    RUN_DISPLAY_FLAGS,
    RUN_ENTRYPOINTS,
    apply_godzip,
    archive_source_relation,
    build_run_command,
    EVIDENCE_KEY_PREFIX,
    collect_build_evidence_files,
    collect_log_files,
    collect_repo_files,
    evidence_key,
    create_godzip,
    discover_repo_root,
    discover_run_flags,
    discover_zip_candidates,
    generate_godzip_diff,
    generate_text_edit_diff,
    git_branch,
    git_changes,
    git_commit_all,
    git_dirty,
    git_head,
    git_identity,
    git_pull_ff_only,
    pull_readme,
    git_push_current,
    inspect_godzip,
    is_generated_qrc_python,
    is_probable_srpss_zip,
    inspect_pull,
    is_transfer_note_markdown,
    launch_run_command,
    build_linux_run_command,
    LINUX_VENV_DIR,
    WSL_DISTRO,
    wsl_path,
    move_paths_to_deleteme,
    read_debris_manifest,
    repo_venv_python,
    run_flag_description,
    selective_sync_from_remote,
    suggested_godzip_name,
    suggested_logzip_path,
    validate_repo_relpath,
    write_debris_manifest,
)
import foundry_local_state  # noqa: E402
from godzip_foundry_widgets import ElidedLabel, FlagItem, LauncherCard, PathLink, WrapGrid, scrolling_page  # noqa: E402
from godzip_logzip_retention import create_chest_logzip, logzip_chest  # noqa: E402
from godzip_foundry_theme import (  # noqa: E402
    FOUNDRY_DEFAULT_THEME_ID,
    FoundryThemeResolution,
    render_foundry_stylesheet,
    resolve_foundry_theme,
    theme_choices,
)

APP_TITLE = "SRPSS GODZIP Foundry"
CHUNKED_SUITE_COMMAND = r".\.venv\Scripts\python.exe tests\run_chunked.py --chunks 32 --jobs 3 --log"
ISOLATED_SUITE_COMMAND = r".\.venv\Scripts\python.exe tests\run_chunked.py --isolated --jobs 2 --timeout-seconds 300"
SHADER_REGEN_COMMAND = (
    r"& .\.venv\Scripts\python.exe tools\regen_qrc.py --shaders; "
    r"if ($LASTEXITCODE -ne 0) { throw 'Shader regeneration failed' }; "
    r"& .\.venv\Scripts\python.exe tools\regen_qrc.py --shaders --check; "
    r"if ($LASTEXITCODE -ne 0) { throw 'Shader verification failed' }"
)
PERSONAL_GODZIP_DROP_DIR = Path(r"Z:\Torrents\Torrentfiles")
# How long a close waits for a read-only task's worker (a Git scan, an archive read) before leaving the daemon
# thread to the process exit; a read-only worker leaves nothing half-done.
_READ_ONLY_TASK_JOIN_SECONDS = 10.0

ROLE_PAYLOAD = int(Qt.ItemDataRole.UserRole)
ROLE_PATH = ROLE_PAYLOAD + 1
ROLE_KIND = ROLE_PAYLOAD + 2


def human_size(value: int) -> str:
    size = float(max(0, int(value)))
    units = ("B", "KB", "MB", "GB", "TB")
    for unit in units:
        if size < 1024.0 or unit == units[-1]:
            if unit == "B":
                return f"{int(size)} {unit}"
            return f"{size:.1f} {unit}"
        size /= 1024.0
    return f"{size:.1f} TB"


def modified_stamp(path: Path) -> str:
    try:
        return datetime.fromtimestamp(path.stat().st_mtime).strftime("%Y-%m-%d %H:%M")
    except OSError:
        return "date unknown"


_LOGZIP_NAME_RE = re.compile(r"^(?:Linux_)?logs(?P<head>[0-9a-f]{10})(?:\d+)?\.zip$", re.IGNORECASE)
_GODZIP_NAME_RE = re.compile(
    r"^GODZIP_(?P<head>[0-9a-f]{10})(?:_[0-9]{4}-[0-9]{2}-[0-9]{2}_[0-9]{4})?.*\.zip$",
    re.IGNORECASE,
)


def _archive_cleanup_record(
    repo_root: Path,
    path: Path,
    stamp: float,
    *,
    current_head: str | None = None,
    relation_cache: dict[str, tuple[str, int | None]] | None = None,
) -> dict[str, Any] | None:
    """Classify a direct ZIP as a genuine SRPSS GODZIP or LOGZIP cleanup candidate."""

    name = path.name
    source_head = ""
    kind = ""
    effective_stamp = float(stamp)
    log_match = _LOGZIP_NAME_RE.fullmatch(name)
    god_match = _GODZIP_NAME_RE.fullmatch(name)

    if log_match:
        kind = "LOGZIP"
        source_head = log_match.group("head")
    else:
        manifest: dict[str, Any] | None = None
        try:
            with zipfile.ZipFile(path, "r") as archive:
                names = set(archive.namelist())
                if ".godzip/manifest.json" in names:
                    raw = archive.read(".godzip/manifest.json")
                    payload = json.loads(raw.decode("utf-8"))
                    if isinstance(payload, dict) and payload.get("format") == "srpss-godzip":
                        manifest = payload
        except (OSError, zipfile.BadZipFile, KeyError, UnicodeDecodeError, json.JSONDecodeError):
            manifest = None

        if manifest is not None:
            kind = "GODZIP"
            source_head = str(manifest.get("source_head") or "")
            generated = str(manifest.get("generated_at_utc") or "").strip()
            if generated:
                try:
                    effective_stamp = datetime.fromisoformat(
                        generated.replace("Z", "+00:00")
                    ).timestamp()
                except ValueError:
                    pass
        elif god_match and is_probable_srpss_zip(path):
            kind = "GODZIP"
            source_head = god_match.group("head")
        else:
            return None

    cache_key = source_head.casefold()
    cached_relation = relation_cache.get(cache_key) if relation_cache is not None else None
    if cached_relation is None:
        cached_relation = archive_source_relation(
            repo_root, source_head, current_head=current_head,
        )
        if relation_cache is not None:
            relation_cache[cache_key] = cached_relation
    relation, commits_behind = cached_relation
    age_seconds = max(0.0, datetime.now().timestamp() - effective_stamp)
    age_days = age_seconds / 86400.0

    # "Likelihood" is intentionally conservative.  It is a cleanup aid, not a
    # deletion authority.  Age and known Git distance raise the hint; unknown
    # provenance never becomes HIGH merely because it could not be resolved.
    score = 0
    if age_days >= 2:
        score += 1
    if age_days >= 14:
        score += 1
    if age_days >= 60:
        score += 1
    if relation == "behind":
        score += 1
        if commits_behind is not None and commits_behind >= 10:
            score += 1
    elif relation in {"diverged", "future"}:
        score += 1

    if score >= 4:
        likelihood = "HIGH"
    elif score >= 2:
        likelihood = "MEDIUM"
    elif score == 1:
        likelihood = "LOW"
    else:
        likelihood = "FRESH"

    if age_days < 1:
        age_text = f"{max(0, int(age_seconds // 3600))}h old"
    elif age_days < 60:
        age_text = f"{int(age_days)}d old"
    else:
        age_text = f"{int(age_days // 30)}mo old"

    if relation == "current":
        git_text = "current HEAD"
    elif relation == "behind":
        git_text = (
            f"{commits_behind} commit{'s' if commits_behind != 1 else ''} behind"
            if commits_behind is not None
            else "older ancestor"
        )
    elif relation == "future":
        git_text = "newer than local HEAD"
    elif relation == "diverged":
        git_text = "diverged history"
    else:
        git_text = "commit unknown"

    return {
        "path": path.resolve(),
        "kind": kind,
        "stamp": float(stamp),
        "age_stamp": effective_stamp,
        "source_head": source_head,
        "likelihood": likelihood,
        "age_text": age_text,
        "git_text": git_text,
        "latest": False,
    }


def _send_to_recycle_bin(paths: Iterable[Path]) -> int:
    """Send existing files to the OS recycle bin/trash, with no permanent fallback."""

    resolved = [Path(path).resolve() for path in paths if Path(path).is_file()]
    if not resolved:
        return 0

    if os.name == "nt":
        class SHFILEOPSTRUCTW(ctypes.Structure):
            _fields_ = [
                ("hwnd", ctypes.c_void_p),
                ("wFunc", ctypes.c_uint),
                ("pFrom", ctypes.c_wchar_p),
                ("pTo", ctypes.c_wchar_p),
                ("fFlags", ctypes.c_ushort),
                ("fAnyOperationsAborted", ctypes.c_int),
                ("hNameMappings", ctypes.c_void_p),
                ("lpszProgressTitle", ctypes.c_wchar_p),
            ]

        source = "\0".join(str(path) for path in resolved) + "\0\0"
        operation = SHFILEOPSTRUCTW()
        operation.wFunc = 3  # FO_DELETE
        operation.pFrom = source
        operation.fFlags = 0x0040 | 0x0010 | 0x0004 | 0x0400  # ALLOWUNDO | NOCONFIRMATION | SILENT | NOERRORUI
        result = int(ctypes.windll.shell32.SHFileOperationW(ctypes.byref(operation)))
        if result != 0 or operation.fAnyOperationsAborted:
            raise GodzipError(
                "Windows Recycle Bin operation failed or was cancelled; no permanent-delete fallback was attempted."
            )
        return len(resolved)

    gio = shutil.which("gio")
    if gio:
        completed = subprocess.run([gio, "trash", *map(str, resolved)], check=False)
        if completed.returncode != 0:
            raise GodzipError("Desktop trash operation failed; no permanent-delete fallback was attempted.")
        return len(resolved)

    if sys.platform == "darwin":
        for path in resolved:
            escaped = str(path).replace("\\", "\\\\").replace('"', '\\"')
            completed = subprocess.run(
                ["osascript", "-e", f'tell application "Finder" to delete POSIX file "{escaped}"'],
                check=False,
            )
            if completed.returncode != 0:
                raise GodzipError("macOS Trash operation failed; no permanent-delete fallback was attempted.")
        return len(resolved)

    raise GodzipError(
        "No supported desktop trash command is available. Nothing was deleted because GODZIP CLEAN never falls back to permanent deletion."
    )


def _resolved_foundry_icon(repo_root: Path) -> Path | None:
    for path in (
        repo_root / "images" / "foundries" / "SRPSSGodZIP.ico",
        repo_root / "images" / "foundries" / "SRPSSBuild.ico",
        repo_root / "SRPSS.ico",
    ):
        if path.is_file():
            return path.resolve()
    return None


def _inside_repo(repo_root: Path, path: Path) -> str:
    try:
        return path.resolve().relative_to(repo_root.resolve()).as_posix()
    except ValueError as exc:
        raise GodzipError(f"Path is outside the repository: {path}") from exc


def _load_local_settings(repo_root: Path) -> dict[str, Any]:
    """What this window remembers, in the repository's own ignored folder (``foundry_local_state``)."""
    return foundry_local_state.load(repo_root, "settings")


def _save_local_setting(repo_root: Path, key: str, value: Any) -> None:
    foundry_local_state.save(repo_root, "settings", {key: value})


class CheckPathTree(QTreeWidget):
    """Hierarchical path tree where folder checks act only on listed children."""

    def __init__(self, headers: list[str], parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setColumnCount(len(headers))
        self.setHeaderLabels(headers)
        self.setAlternatingRowColors(True)
        self.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.setRootIsDecorated(True)
        self.setUniformRowHeights(True)
        self.setSortingEnabled(False)
        self.header().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        # Continuous ResizeToContents forces Qt to size-hint every row as large
        # trees are populated/changed. Foundry trees routinely exceed 1,000
        # leaves, so keep the path column elastic and use explicit secondary
        # widths chosen by each view instead of an always-live content scan.
        for column in range(1, len(headers)):
            self.header().setSectionResizeMode(column, QHeaderView.ResizeMode.Interactive)
            self.setColumnWidth(column, 110)
        self.itemChanged.connect(self._item_changed)
        self._changing = False
        self._folders: dict[tuple[str, ...], QTreeWidgetItem] = {}
        self._leaves: list[QTreeWidgetItem] = []

    def clear(self) -> None:  # type: ignore[override]
        self._folders.clear()
        self._leaves.clear()
        super().clear()

    @contextmanager
    def bulk_update(self):
        """Fence bulk row mutation so itemChanged work runs once, not per inserted leaf.

        Both Create and Apply routinely populate 1,000+ rows.  QTreeWidget emits
        ``itemChanged`` when check states are assigned, and the Foundry summary
        handlers walk every leaf.  Leaving those signals live turns population into
        quadratic GUI-thread work and makes unrelated popups appear frozen.
        """

        previous_blocked = self.signalsBlocked()
        previous_updates = self.updatesEnabled()
        self.blockSignals(True)
        self.setUpdatesEnabled(False)
        try:
            yield
        finally:
            self.blockSignals(previous_blocked)
            self.setUpdatesEnabled(previous_updates)
            self.viewport().update()

    def add_path(
        self,
        path: str,
        values: list[str],
        *,
        checked: bool,
        payload: Any,
        kind: str = "file",
    ) -> QTreeWidgetItem:
        parts = PurePosixPath(path).parts
        if not parts:
            raise ValueError("empty tree path")
        parent: QTreeWidgetItem | None = None
        for depth, part in enumerate(parts[:-1], start=1):
            key = tuple(parts[:depth])
            folder = self._folders.get(key)
            if folder is None:
                folder = QTreeWidgetItem([part] + [""] * (self.columnCount() - 1))
                folder.setData(0, ROLE_KIND, "folder")
                folder.setFlags(
                    folder.flags()
                    | Qt.ItemFlag.ItemIsUserCheckable
                    | Qt.ItemFlag.ItemIsAutoTristate
                )
                folder.setCheckState(0, Qt.CheckState.Unchecked)
                font = folder.font(0)
                font.setBold(True)
                folder.setFont(0, font)
                if parent is None:
                    self.addTopLevelItem(folder)
                else:
                    parent.addChild(folder)
                self._folders[key] = folder
            parent = folder
        row = [parts[-1]] + values[1:]
        item = QTreeWidgetItem(row)
        item.setData(0, ROLE_KIND, kind)
        item.setData(0, ROLE_PATH, path)
        item.setData(0, ROLE_PAYLOAD, payload)
        item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
        item.setCheckState(0, Qt.CheckState.Checked if checked else Qt.CheckState.Unchecked)
        item.setToolTip(0, path)
        if parent is None:
            self.addTopLevelItem(item)
        else:
            parent.addChild(item)
        self._leaves.append(item)
        return item

    def _set_descendants(self, item: QTreeWidgetItem, state: Qt.CheckState) -> None:
        for index in range(item.childCount()):
            child = item.child(index)
            child.setCheckState(0, state)
            if child.childCount():
                self._set_descendants(child, state)

    def _item_changed(self, item: QTreeWidgetItem, column: int) -> None:
        if self._changing or column != 0:
            return
        if item.data(0, ROLE_KIND) != "folder":
            return
        state = item.checkState(0)
        if state == Qt.CheckState.PartiallyChecked:
            return
        self._changing = True
        previous_blocked = self.signalsBlocked()
        self.blockSignals(True)
        try:
            self._set_descendants(item, state)
        finally:
            self.blockSignals(previous_blocked)
            self._changing = False
        self.viewport().update()

    def leaf_items(self) -> list[QTreeWidgetItem]:
        # add_path/clear own the tree's leaf lifecycle; avoid recursively walking
        # the hierarchy for every summary update and selection profile click.
        return list(self._leaves)

    def checked_paths(self) -> list[str]:
        return [
            str(item.data(0, ROLE_PATH))
            for item in self.leaf_items()
            if item.checkState(0) == Qt.CheckState.Checked
        ]

    def set_leaf_checks(self, predicate) -> None:
        previous_blocked = self.signalsBlocked()
        self.blockSignals(True)
        try:
            for item in self.leaf_items():
                item.setCheckState(
                    0,
                    Qt.CheckState.Checked if predicate(item.data(0, ROLE_PAYLOAD)) else Qt.CheckState.Unchecked,
                )
        finally:
            self.blockSignals(previous_blocked)
        self.viewport().update()

    def apply_filter(self, text: str) -> None:
        needle = text.strip().casefold()

        def visit(item: QTreeWidgetItem) -> bool:
            if item.data(0, ROLE_KIND) != "folder":
                visible = not needle or needle in str(item.data(0, ROLE_PATH)).casefold()
                item.setHidden(not visible)
                return visible
            any_visible = False
            for i in range(item.childCount()):
                any_visible = visit(item.child(i)) or any_visible
            item.setHidden(not any_visible)
            if needle and any_visible:
                item.setExpanded(True)
            elif not needle:
                item.setExpanded(False)
            return any_visible

        for i in range(self.topLevelItemCount()):
            visit(self.topLevelItem(i))


class Panel(QFrame):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("panel")


class CollapsiblePanel(Panel):
    """Small event-driven, repo-local section used by the CMD tab only."""

    def __init__(self, repo_root: Path, key: str, title: str, *, initially_open: bool = True) -> None:
        super().__init__()
        self._repo_root = repo_root
        self._setting_key = f"cmd_section_{key}_open"
        column = QVBoxLayout(self)
        column.setContentsMargins(12, 10, 12, 12)
        column.setSpacing(8)
        self.header = QToolButton(self)
        self.header.setObjectName("cmdSectionHeader")
        self.header.setText(title)
        self.header.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self.header.setCheckable(True)
        self.header.setChecked(initially_open)
        self.header.setArrowType(Qt.ArrowType.DownArrow if initially_open else Qt.ArrowType.RightArrow)
        column.addWidget(self.header)
        self.content = QWidget(self)
        self.body = QVBoxLayout(self.content)
        self.body.setContentsMargins(4, 4, 4, 0)
        self.body.setSpacing(9)
        self.content.setVisible(initially_open)
        column.addWidget(self.content)
        self.header.toggled.connect(self._toggle)

    def _toggle(self, opened: bool) -> None:
        self.content.setVisible(opened)
        self.header.setArrowType(Qt.ArrowType.DownArrow if opened else Qt.ArrowType.RightArrow)
        _save_local_setting(self._repo_root, self._setting_key, opened)


class FoundryHeaderFrame(QFrame):
    """Frameless-window drag surface for the Foundry header."""

    def __init__(self, parent: QWidget, *, allow_maximize: bool = True) -> None:
        super().__init__(parent)
        self._drag_offset = QPoint()
        self._allow_maximize = bool(allow_maximize)
        self.setObjectName("foundryHeader")

    def mousePressEvent(self, event) -> None:  # type: ignore[override]
        if event.button() == Qt.MouseButton.LeftButton:
            handle = self.window().windowHandle()
            if handle is not None:
                try:
                    if handle.startSystemMove():
                        event.accept()
                        return
                except (AttributeError, RuntimeError):
                    pass
            self._drag_offset = event.globalPosition().toPoint() - self.window().frameGeometry().topLeft()
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event) -> None:  # type: ignore[override]
        if event.buttons() & Qt.MouseButton.LeftButton and not self._drag_offset.isNull():
            self.window().move(event.globalPosition().toPoint() - self._drag_offset)
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseDoubleClickEvent(self, event) -> None:  # type: ignore[override]
        if self._allow_maximize and event.button() == Qt.MouseButton.LeftButton:
            owner = self.window()
            toggle = getattr(owner, "_toggle_maximized", None)
            if callable(toggle):
                toggle()
            else:
                owner.showNormal() if owner.isMaximized() else owner.showMaximized()
            event.accept()
            return
        super().mouseDoubleClickEvent(event)


class RelationBanner(QLabel):
    def set_relation(self, relation: str, text: str) -> None:
        relation = relation if relation in {"same", "compatible", "conflict", "future", "diverged", "unknown", "stale", "dirty"} else "unknown"
        self.setProperty("relation", relation)
        self.setText(text)
        self.style().unpolish(self)
        self.style().polish(self)


class _TaskBridge(QObject):
    """Qt signal bridge for one background Foundry operation."""

    succeeded = Signal(object)
    failed = Signal(object)


class _PlanEditBridge(QObject):
    """Cross-thread lifecycle bridge for one external Current Plan edit."""

    opened = Signal(object)
    finished = Signal(object)
    failed = Signal(object)


class FoundryPopupDialog(QDialog):
    """Frameless, themed, non-modal Foundry popup shell."""

    def __init__(self, title: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle(title)
        self.setObjectName("foundryPopup")
        self.setModal(False)
        self.setWindowModality(Qt.WindowModality.NonModal)
        self.setWindowFlags(
            Qt.WindowType.Tool
            | Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(2, 2, 2, 2)
        outer.setSpacing(0)

        shell = QFrame(self)
        shell.setObjectName("foundryPopupShell")
        shell_layout = QVBoxLayout(shell)
        # Keep child paints inside the rounded shell; QSS border-radius does not
        # clip descendants on translucent frameless windows.
        shell_layout.setContentsMargins(2, 2, 2, 2)
        shell_layout.setSpacing(0)

        header = FoundryHeaderFrame(self, allow_maximize=False)
        header.setFixedHeight(42)
        header_layout = QHBoxLayout(header)
        header_layout.setContentsMargins(12, 0, 6, 0)
        header_layout.setSpacing(6)
        title_label = QLabel(title)
        title_label.setObjectName("toolTitleLabel")
        title_label.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        header_layout.addWidget(title_label, 1)
        close_button = QPushButton("×")
        close_button.setObjectName("toolTitleCloseButton")
        close_button.setFixedSize(38, 30)
        close_button.clicked.connect(self.reject)
        header_layout.addWidget(close_button)
        shell_layout.addWidget(header)

        panel = QFrame(shell)
        panel.setObjectName("foundryPopupPanel")
        self.content_layout = QVBoxLayout(panel)
        self.content_layout.setContentsMargins(16, 14, 16, 14)
        self.content_layout.setSpacing(10)
        shell_layout.addWidget(panel, 1)
        outer.addWidget(shell)


class FoundryNoticeDialog(FoundryPopupDialog):
    """Non-modal always-on-top Foundry notification."""

    def __init__(
        self,
        title: str,
        message: str,
        parent: QWidget | None = None,
        *,
        danger: bool = False,
    ) -> None:
        super().__init__(title, parent)
        self.setMinimumWidth(440)
        self.setMaximumWidth(760)
        layout = self.content_layout

        if danger:
            warning = QLabel("ATTENTION")
            warning.setObjectName("popupTitle")
            warning.setProperty("danger", True)
            layout.addWidget(warning)
        body = QLabel(message)
        body.setObjectName("popupMessage")
        body.setWordWrap(True)
        body.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        layout.addWidget(body)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok)
        buttons.accepted.connect(self.accept)
        layout.addWidget(buttons)


class FoundryConfirmDialog(FoundryPopupDialog):
    """Non-modal always-on-top confirmation with callback-friendly signals."""

    def __init__(
        self,
        title: str,
        message: str,
        parent: QWidget | None = None,
        *,
        confirm_text: str = "Continue",
        danger: bool = False,
    ) -> None:
        super().__init__(title, parent)
        self.setMinimumWidth(500)
        self.setMaximumWidth(780)
        layout = self.content_layout

        if danger:
            warning = QLabel("ATTENTION")
            warning.setObjectName("popupTitle")
            warning.setProperty("danger", True)
            layout.addWidget(warning)
        body = QLabel(message)
        body.setObjectName("popupMessage")
        body.setWordWrap(True)
        body.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        layout.addWidget(body)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        ok = buttons.button(QDialogButtonBox.StandardButton.Ok)
        ok.setText(confirm_text)
        if danger:
            ok.setObjectName("dangerButton")
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)


class FoundrySettingsDialog(FoundryPopupDialog):
    """Tool-local Foundry settings. Product Settings are never mutated."""

    def __init__(self, window: "GodzipFoundryWindow") -> None:
        super().__init__("GODZIP FOUNDRY SETTINGS", window)
        self.window = window
        self.resize(560, 210)
        layout = self.content_layout
        layout.setContentsMargins(18, 16, 18, 16)
        layout.setSpacing(12)
        explainer = QLabel(
            "Foundry themes are a tool-local snapshot. Changing this does not alter SRPSS Settings."
        )
        explainer.setObjectName("popupMessage")
        explainer.setWordWrap(True)
        layout.addWidget(explainer)

        row = QHBoxLayout()
        layout.addLayout(row)
        row.addWidget(QLabel("Theme"))
        self.theme_combo = QComboBox()
        self.theme_combo.setMinimumWidth(320)
        for theme_id, name in theme_choices(window.theme_resolution.catalog):
            self.theme_combo.addItem(name, theme_id)
        index = self.theme_combo.findData(window.theme_resolution.theme_id)
        if index >= 0:
            self.theme_combo.setCurrentIndex(index)
        self.theme_combo.currentIndexChanged.connect(self._theme_changed)
        row.addWidget(self.theme_combo, 1)

        close_button = QPushButton("Close")
        close_button.clicked.connect(self.close)
        footer = QHBoxLayout()
        layout.addLayout(footer)
        footer.addStretch(1)
        footer.addWidget(close_button)

    def _theme_changed(self, index: int) -> None:
        theme_id = self.theme_combo.itemData(index)
        if theme_id:
            self.window.set_foundry_theme(str(theme_id))


class CreateTab(QWidget):
    def __init__(self, window: "GodzipFoundryWindow") -> None:
        super().__init__(window)
        self.window = window
        self.repo_root = window.repo_root
        self.repo_files: list[RepoFile] = []
        self._loaded = False
        self._stale = True
        self._auto_name = ""
        self._filter_timer = QTimer(self)
        self._filter_timer.setSingleShot(True)
        self._filter_timer.setInterval(120)
        self._filter_timer.timeout.connect(lambda: self._filter(self.filter_edit.text()))
        self._build_ui()

    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(10)

        controls = QHBoxLayout()
        layout.addLayout(controls)
        self.filter_edit = QLineEdit()
        self.filter_edit.setPlaceholderText("Filter repository paths…")
        self.filter_edit.textChanged.connect(lambda _text: self._filter_timer.start())
        controls.addWidget(self.filter_edit, 1)
        for label, handler in (
            ("Workflow Defaults", self.select_defaults),
            ("Changed Only", self.select_changed),
            ("All", self.select_all),
            ("None", self.select_none),
            ("Refresh", self.refresh),
        ):
            button = QPushButton(label)
            button.clicked.connect(handler)
            controls.addWidget(button)

        self.tree = CheckPathTree(["Repository path", "Git", "Size", "Default"])
        self.tree.setColumnWidth(1, 170)
        self.tree.setColumnWidth(2, 90)
        self.tree.setColumnWidth(3, 82)
        self.tree.itemChanged.connect(lambda *_: self._update_summary())
        layout.addWidget(self.tree, 1)

        footer = Panel()
        foot = QVBoxLayout(footer)
        foot.setContentsMargins(14, 12, 14, 12)
        places = QGridLayout()
        foot.addLayout(places)
        self.output_edit = QLineEdit()
        local_settings = _load_local_settings(self.repo_root)
        remembered = str(local_settings.get("output_dir", str(self.repo_root.parent)))
        self.output_edit.setText(remembered)
        browse = QPushButton("Output Folder…")
        browse.clicked.connect(self.choose_output)
        open_saved = QPushButton("Open Saved Folder")
        open_saved.setToolTip("Open the current GODZIP output folder in the system file manager.")
        open_saved.clicked.connect(self.open_saved_folder)
        places.addWidget(QLabel("Output"), 0, 0)
        places.addWidget(self.output_edit, 0, 1)
        places.addWidget(browse, 0, 2)
        places.addWidget(open_saved, 0, 3)
        places.setColumnStretch(1, 1)
        self._auto_name = suggested_godzip_name(self.repo_root)
        self.name_edit = QLineEdit(self._auto_name)
        self.include_debris = QCheckBox("Include the checked debris instructions")
        self.include_debris.setToolTip("Those of the DEBRIS page under Manual and Imported.")
        self.include_debris.setChecked(True)
        places.addWidget(QLabel("Name"), 1, 0)
        places.addWidget(self.name_edit, 1, 1)
        places.addWidget(self.include_debris, 1, 2, 1, 2)
        action = QHBoxLayout()
        foot.addLayout(action)
        self.summary = QLabel()
        self.summary.setObjectName("muted")
        self.create_button = QPushButton("Create God Zip")
        self.create_button.setObjectName("primaryButton")
        self.create_button.clicked.connect(self.create_archive)
        action.addWidget(self.summary, 1)
        action.addWidget(self.create_button)
        layout.addWidget(footer)

    def mark_stale(self) -> None:
        """Mark the Create view dirty without rebuilding a hidden 1,000-row tree."""
        self._stale = True

    def ensure_loaded(self) -> None:
        if not self._loaded or self._stale:
            self.refresh()

    def refresh(self) -> None:
        # Refresh is expected to update filesystem/Git facts, not throw away a
        # carefully curated transfer selection or a hand-authored ZIP name.
        previous_known = {entry.path for entry in self.repo_files} if self._loaded else set()
        previous_checked = set(self.tree.checked_paths()) if self._loaded else set()
        current_name = self.name_edit.text().strip()
        name_is_automatic = not current_name or current_name == self._auto_name

        def apply_result(result: list[RepoFile]) -> None:
            self.repo_files = result
            with self.tree.bulk_update():
                self.tree.clear()
                for entry in self.repo_files:
                    default_text = "workflow" if entry.default_selected else "off"
                    checked = (
                        entry.path in previous_checked
                        if entry.path in previous_known
                        else entry.default_selected
                    )
                    self.tree.add_path(
                        entry.path,
                        [entry.path, entry.status or "—", human_size(entry.size), default_text],
                        checked=checked,
                        payload=entry,
                    )
                # Closed folders are the baseline. A live filter immediately
                # reopens only matching branches.
                self.tree.collapseAll()
                if self.filter_edit.text().strip():
                    self.tree.apply_filter(self.filter_edit.text())
            suggested = suggested_godzip_name(self.repo_root)
            self._auto_name = suggested
            if name_is_automatic:
                self.name_edit.setText(suggested)
            self._loaded = True
            self._stale = False
            self._update_summary()
            self.window.refresh_repo_header()
            self.window.set_status(f"Repository scan complete — {len(self.repo_files):,} Git-visible files")

        self.window.run_task(
            "Scanning Git worktree…",
            lambda: collect_repo_files(self.repo_root),
            apply_result,
            error_title="Repository scan failed",
            read_only=True,
        )

    def _filter(self, text: str) -> None:
        self.tree.apply_filter(text)

    def select_defaults(self) -> None:
        self.tree.set_leaf_checks(lambda payload: bool(payload.default_selected))
        self._update_summary()

    def select_changed(self) -> None:
        # Generated QRC Python is deliberately opt-in even when Git marks it
        # changed. The heavyweight ui/assets source tree is not part of normal
        # GODZIP transfer at all and is filtered before entries reach this view.
        self.tree.set_leaf_checks(
            lambda payload: bool(payload.status) and not is_generated_qrc_python(payload.path)
        )
        self._update_summary()

    def select_all(self) -> None:
        self.tree.set_leaf_checks(lambda _payload: True)
        self._update_summary()

    def select_none(self) -> None:
        self.tree.set_leaf_checks(lambda _payload: False)
        self._update_summary()

    def _update_summary(self) -> None:
        paths = set(self.tree.checked_paths())
        selected = [entry for entry in self.repo_files if entry.path in paths]
        size = sum(entry.size for entry in selected)
        dirty = sum(1 for entry in selected if entry.status)
        debris_count = len(self.window.debris_tab.entries_for_create()) if hasattr(self.window, "debris_tab") else 0
        self.summary.setText(
            f"{len(selected):,} files · {human_size(size)} · {dirty} changed/new"
            + (f" · {debris_count} pending debris" if debris_count else "")
        )
        self.create_button.setEnabled(bool(selected or debris_count))

    def choose_output(self) -> None:
        path = QFileDialog.getExistingDirectory(self, "GODZIP output folder", self.output_edit.text())
        if path:
            self.output_edit.setText(path)
            _save_local_setting(self.repo_root, "output_dir", path)
            self.window.invalidate_zip_discovery_cache()

    def open_saved_folder(self) -> None:
        self.window.open_folder(
            Path(self.output_edit.text().strip() or str(self.repo_root.parent)).expanduser(),
            label="GODZIP output folder",
        )

    def create_archive(self) -> None:
        selected = self.tree.checked_paths()
        output_dir = Path(self.output_edit.text().strip() or str(self.repo_root.parent)).expanduser()
        name = self.name_edit.text().strip() or suggested_godzip_name(self.repo_root)
        if not name.lower().endswith(".zip"):
            name += ".zip"
        output = output_dir / name
        debris = self.window.debris_tab.entries_for_create() if self.include_debris.isChecked() else []

        def start() -> None:
            self._create_archive_now(selected, output, debris)

        if output.exists():
            self.window.confirm(
                "Replace existing archive?",
                f"{output.name} already exists. Replace it?",
                start,
                confirm_text="Replace",
                danger=True,
            )
            return
        start()

    def _create_archive_now(self, selected: list[str], output: Path, debris: list[dict[str, str]]) -> None:
        def completed(manifest: dict[str, Any]) -> None:
            _save_local_setting(self.repo_root, "output_dir", str(output.parent))
            self.window.invalidate_zip_discovery_cache()
            self.mark_stale()
            self.window.set_status(
                f"Created {output.name} — {len(manifest['files'])} files, {len(manifest['debris'])} debris instructions"
            )
            self.window.notify(
                "GODZIP created",
                f"Created:\n{output}\n\n"
                f"HEAD: {manifest['source_head'][:10]}\n"
                f"Dirty worktree: {'yes' if manifest['dirty_worktree'] else 'no'}\n"
                "Manifest: .godzip/manifest.json\n"
                "Workflow: .godzip/workflow.md\n\n"
                "The archive passed CRC validation before publication.",
            )
            self._auto_name = suggested_godzip_name(self.repo_root)
            self.name_edit.setText(self._auto_name)

        self.window.run_task(
            "Hashing selected files and creating GODZIP…",
            lambda: create_godzip(self.repo_root, selected, output, debris_entries=debris),
            completed,
            error_title="GODZIP creation failed",
        )


class ApplyTab(QWidget):
    zipDiscoveryFinished = Signal(object)

    def __init__(self, window: "GodzipFoundryWindow") -> None:
        super().__init__(window)
        self.window = window
        self.repo_root = window.repo_root
        self.inspection: ArchiveInspection | None = None
        self.current_zip: Path | None = None
        self._discovery_loaded = False
        self._discovered_zips: list[Path] = []
        self._zip_refresh_running = False
        self._zip_refresh_pending = False
        self.zipDiscoveryFinished.connect(self._zip_discovery_finished)
        self._browser_expanded = False
        self._main_items: dict[str, QTreeWidgetItem] = {}
        self._filter_timer = QTimer(self)
        self._filter_timer.setSingleShot(True)
        self._filter_timer.setInterval(120)
        self._filter_timer.timeout.connect(lambda: self.tree_filter(self.filter_edit.text()))
        self._build_ui()

    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(10)

        self.context_panel = Panel()
        context = QHBoxLayout(self.context_panel)
        context.setContentsMargins(12, 10, 12, 10)
        context.setSpacing(12)

        # The whole window accepts drops.  Keep the visual target compact so the
        # archive controls, not empty chrome, own the horizontal space.
        self.drop_panel = QFrame()
        self.drop_panel.setObjectName("dropPanel")
        self.drop_panel.setFixedSize(118, 102)
        drop_l = QVBoxLayout(self.drop_panel)
        drop_l.setContentsMargins(8, 8, 8, 8)
        drop_l.addStretch(1)
        drop_title = QLabel("DROP")
        drop_title.setObjectName("dropTitle")
        drop_title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        drop_l.addWidget(drop_title)
        drop_l.addStretch(1)
        context.addWidget(self.drop_panel, 0, Qt.AlignmentFlag.AlignTop)

        archive_box = QVBoxLayout()
        context.addLayout(archive_box, 1)
        archive_box.setSpacing(7)

        archive_header = QHBoxLayout()
        archive_box.addLayout(archive_header)
        archive_header.setSpacing(6)
        self.archive_label = QLabel("No GODZIP loaded")
        self.archive_label.setObjectName("archiveName")
        self.archive_label.setWordWrap(False)
        self.archive_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        archive_header.addWidget(self.archive_label, 1)

        self.kind_chip = QLabel("—")
        self.kind_chip.setObjectName("chip")
        self.head_chip = QLabel("source HEAD —")
        self.head_chip.setObjectName("chip")
        self.branch_chip = QLabel("branch —")
        self.branch_chip.setObjectName("chip")
        self.dirty_chip = QLabel("worktree —")
        self.dirty_chip.setObjectName("chip")
        for chip in (self.kind_chip, self.head_chip, self.branch_chip, self.dirty_chip):
            archive_header.addWidget(chip)

        # One selector row: combo + filter + refresh + browse.  These controls
        # used to consume three rows, including a full-width Browse button.
        chooser_row = QHBoxLayout()
        archive_box.addLayout(chooser_row)
        chooser_row.setSpacing(8)
        chooser_label = QLabel("GODZIP")
        chooser_label.setObjectName("faint")
        chooser_label.setMinimumWidth(54)
        chooser_row.addWidget(chooser_label)
        self.found_combo = QComboBox()
        self.found_combo.setMinimumWidth(240)
        self.found_combo.setToolTip(
            "Newest direct ZIPs from repo-adjacent/output locations and the optional personal drop folder."
        )
        self.found_combo.activated.connect(self._load_discovered_index)
        chooser_row.addWidget(self.found_combo, 1)
        self.show_all_zips = QCheckBox("All ZIPs")
        self.show_all_zips.setToolTip(
            "Off: recognized SRPSS/GODZIP archives only. On: every direct ZIP in quick locations."
        )
        self.show_all_zips.toggled.connect(lambda *_: self.refresh_discovered_zips(force=True))
        chooser_row.addWidget(self.show_all_zips)
        refresh_found = QPushButton("↻")
        refresh_found.setObjectName("iconButton")
        refresh_found.setFixedSize(34, 32)
        refresh_found.setToolTip("Refresh discovered ZIPs")
        refresh_found.clicked.connect(lambda: self.refresh_discovered_zips(force=True))
        chooser_row.addWidget(refresh_found)
        browse = QPushButton("Browse God Zip…")
        browse.setToolTip("Choose a GODZIP from another folder")
        browse.clicked.connect(self.browse)
        chooser_row.addWidget(browse)

        state_row = QHBoxLayout()
        archive_box.addLayout(state_row)
        state_row.setSpacing(8)
        self.relation = RelationBanner("Archive baseline applicability cannot be proven.")
        self.relation.setWordWrap(True)
        self.relation.hide()
        self.freshness = RelationBanner("Load a GODZIP to compare incoming file timestamps.")
        self.freshness.setWordWrap(True)
        self.freshness.hide()
        state_row.addWidget(self.relation, 1)
        state_row.addWidget(self.freshness, 1)

        self.warning_label = QLabel("")
        self.warning_label.setObjectName("warningText")
        self.warning_label.setWordWrap(True)
        self.warning_label.hide()
        archive_box.addWidget(self.warning_label)
        self.strip_wrapper = QCheckBox("Legacy archive: strip detected common top-level wrapper folder")
        self.strip_wrapper.hide()
        self.strip_wrapper.toggled.connect(self._wrapper_changed)
        archive_box.addWidget(self.strip_wrapper)

        # Historical name retained only as an internal visibility alias.
        self.info_panel = self.context_panel
        layout.addWidget(self.context_panel)

        self.browser_panel = Panel()
        browser_l = QVBoxLayout(self.browser_panel)
        browser_l.setContentsMargins(10, 10, 10, 10)
        browser_l.setSpacing(8)

        tools = QHBoxLayout()
        browser_l.addLayout(tools)
        self.filter_edit = QLineEdit()
        self.filter_edit.setPlaceholderText("Filter archive targets…")
        self.filter_edit.textChanged.connect(lambda _text: self._filter_timer.start())
        tools.addWidget(self.filter_edit, 1)
        for label, handler in (
            ("Changes", self.select_changes),
            ("All", self.select_all),
            ("None", self.select_none),
        ):
            b = QPushButton(label)
            b.clicked.connect(handler)
            tools.addWidget(b)
        self.expand_button = QPushButton("▲")
        self.expand_button.setObjectName("expandButton")
        self.expand_button.setFixedWidth(46)
        self.expand_button.setToolTip("Expand the Apply file browser to use the full tab height")
        self.expand_button.clicked.connect(self.toggle_browser_expanded)
        tools.addWidget(self.expand_button)

        legend_row = QHBoxLayout()
        browser_l.addLayout(legend_row)
        legend = QLabel("Orange = timestamp-old · Red = timestamp-old + Git-old · Violet = local dirty")
        legend.setObjectName("faint")
        legend_row.addWidget(legend, 1)
        self.compact_apply_button = QPushButton("Apply")
        self.compact_apply_button.setObjectName("primaryButton")
        self.compact_apply_button.setFixedHeight(30)
        self.compact_apply_button.setMinimumWidth(92)
        self.compact_apply_button.setToolTip("Apply the currently checked GODZIP targets")
        self.compact_apply_button.setEnabled(False)
        self.compact_apply_button.hide()
        self.compact_apply_button.clicked.connect(self.apply_selected)
        legend_row.addWidget(self.compact_apply_button)

        self.splitter = QSplitter(Qt.Orientation.Horizontal)
        self.splitter.setObjectName("applySplitter")
        self.tree = CheckPathTree(["Target path", "Local", "Size", "SHA-256"])
        self.tree.setColumnWidth(1, 285)
        self.tree.setColumnWidth(2, 90)
        self.tree.setColumnWidth(3, 112)
        self.tree.setMinimumHeight(260)
        self.tree.itemChanged.connect(lambda *_: self._update_apply_summary())
        self.splitter.addWidget(self.tree)

        self.changes_tree = QTreeWidget()
        self.changes_tree.setObjectName("changesTree")
        self.changes_tree.setHeaderLabels(["CHANGING FILES"])
        self.changes_tree.setRootIsDecorated(False)
        self.changes_tree.setUniformRowHeights(True)
        self.changes_tree.setAlternatingRowColors(True)
        self.changes_tree.setMinimumWidth(180)
        self.changes_tree.setMaximumWidth(360)
        self.changes_tree.header().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.changes_tree.itemClicked.connect(self._locate_changed_item)
        self.changes_tree.itemActivated.connect(self._locate_changed_item)
        self.splitter.addWidget(self.changes_tree)
        self.splitter.setStretchFactor(0, 4)
        self.splitter.setStretchFactor(1, 1)
        self.splitter.setSizes([820, 230])
        browser_l.addWidget(self.splitter, 1)
        layout.addWidget(self.browser_panel, 1)

        self.bottom_panel = Panel()
        btm = QVBoxLayout(self.bottom_panel)
        btm.setContentsMargins(12, 9, 12, 9)
        btm.setSpacing(7)
        row = QHBoxLayout()
        btm.addLayout(row)
        row.setSpacing(12)
        self.rollback = QCheckBox("Rollback overwritten files to /deleteme")
        self.rollback.setChecked(True)
        self.include_debris = QCheckBox("Apply checked debris moves")
        self.include_debris.setChecked(True)
        self.include_debris.hide()
        self.include_debris.toggled.connect(self._update_apply_summary)
        row.addWidget(self.rollback)
        row.addWidget(self.include_debris)
        self.summary = QLabel("")
        self.summary.setObjectName("muted")
        row.addWidget(self.summary, 1)
        self.apply_button = QPushButton("Apply Selected")
        self.apply_button.setObjectName("primaryButton")
        self.apply_button.setEnabled(False)
        self.apply_button.clicked.connect(self.apply_selected)
        row.addWidget(self.apply_button)
        self.history_ack = QCheckBox("I reviewed the selected timestamp + commit-history risk")
        self.history_ack.setObjectName("dangerCheck")
        self.history_ack.hide()
        self.history_ack.toggled.connect(self._update_apply_summary)
        btm.addWidget(self.history_ack)
        layout.addWidget(self.bottom_panel)

    def toggle_browser_expanded(self) -> None:
        self._browser_expanded = not self._browser_expanded
        for widget in (self.context_panel, self.bottom_panel):
            widget.setVisible(not self._browser_expanded)
        self.compact_apply_button.setVisible(self._browser_expanded)
        self.expand_button.setText("▼" if self._browser_expanded else "▲")
        self.expand_button.setToolTip(
            "Restore the normal Apply layout"
            if self._browser_expanded
            else "Expand the Apply file browser to use the full tab height"
        )

    def _locate_changed_item(self, item: QTreeWidgetItem, _column: int = 0) -> None:
        path = str(item.data(0, ROLE_PATH) or "")
        target = self._main_items.get(path)
        if target is None:
            return
        parent = target.parent()
        while parent is not None:
            parent.setExpanded(True)
            parent = parent.parent()
        self.tree.setCurrentItem(target)
        self.tree.scrollToItem(target, QAbstractItemView.ScrollHint.PositionAtCenter)

    def _zip_search_dirs(self) -> list[Path]:
        return self.window.zip_search_dirs()

    def ensure_discovery_loaded(self) -> None:
        # An entry into APPLY is an explicit, shallow refresh request, including
        # subsequent visits. Never inspect/apply/reload the selected archive here.
        self.refresh_discovered_zips(force=True)

    def refresh_discovered_zips(self, *, force: bool = False) -> None:
        if self._discovery_loaded and not force:
            return
        if self._zip_refresh_running:
            # Coalesce repeated tab entries / filter changes into one follow-up.
            self._zip_refresh_pending = True
            return

        project_only = not self.show_all_zips.isChecked()
        directories = tuple(self._zip_search_dirs())
        key = (
            project_only,
            tuple(os.path.normcase(os.path.abspath(str(path.expanduser()))) for path in directories),
        )
        if not force:
            cached = self.window._zip_discovery_cache.get(key)
            if cached is not None:
                self._show_discovered_zips(cached)
                return

        self._zip_refresh_running = True
        generation = self.window._zip_discovery_generation
        if not self._discovery_loaded and self.found_combo.count() == 0:
            self.found_combo.addItem("Refreshing ZIP locations…")

        def scan() -> None:
            # The directory walk and bounded archive sniffing can touch mapped
            # drives; keep both strictly off the GUI thread. No Qt or mutable
            # widget/window state is accessed by this worker.
            try:
                paths = discover_zip_candidates(directories, limit=40, project_only=project_only)
                # Even a per-row timestamp stat can stall on a mapped drive;
                # collect display metadata on the same background pass.
                stamps = {str(path): modified_stamp(path) for path in paths}
                error = None
            except Exception as exc:
                paths, stamps, error = [], {}, str(exc)
            try:
                self.zipDiscoveryFinished.emit((key, generation, project_only, paths, stamps, error))
            except RuntimeError:
                pass  # Foundry was closed while the daemon scan was finishing.

        threading.Thread(target=scan, name="godzip-zip-discovery", daemon=True).start()

    def _zip_discovery_finished(self, result: object) -> None:
        key, generation, project_only, paths, stamps, error = result
        self._zip_refresh_running = False
        # Creation and other cache invalidations can happen during a scan.
        # Never publish an obsolete result back into the shared cache or chooser.
        stale = (
            generation != self.window._zip_discovery_generation
            or project_only != (not self.show_all_zips.isChecked())
            or key[1] != tuple(
                os.path.normcase(os.path.abspath(str(path.expanduser())))
                for path in self._zip_search_dirs()
            )
        )
        rerun = self._zip_refresh_pending or stale
        self._zip_refresh_pending = False
        if not stale and error is None:
            self.window._zip_discovery_cache[key] = tuple(paths)
            self._show_discovered_zips(paths, stamps=stamps)
        elif error is not None:
            # Keep the existing dropdown and loaded archive intact on I/O errors.
            self.window.set_status(f"ZIP discovery refresh failed: {error}")
        if rerun and self.window.tabs.currentWidget() is self:
            self.refresh_discovered_zips(force=True)

    def _show_discovered_zips(
        self, paths: Iterable[Path], *, stamps: dict[str, str] | None = None,
    ) -> None:
        self._discovered_zips = list(paths)
        previous = self.found_combo.currentData()
        self.found_combo.blockSignals(True)
        try:
            self.found_combo.clear()
            self.found_combo.addItem("Choose a discovered ZIP…")
            for path in self._discovered_zips:
                try:
                    parent = path.parent
                    if os.name == "nt" and parent == PERSONAL_GODZIP_DROP_DIR:
                        where = "goblin drop"
                    elif parent == self.repo_root.parent:
                        where = "repo-adjacent"
                    else:
                        where = parent.name or str(parent)
                except Exception:
                    where = str(path.parent)
                self.found_combo.addItem(
                    f"{(stamps or {}).get(str(path), 'date unknown')}  —  {path.name}  —  {where}",
                    str(path),
                )
                self.found_combo.setItemData(
                    self.found_combo.count() - 1,
                    str(path),
                    Qt.ItemDataRole.ToolTipRole,
                )
            if not self._discovered_zips:
                self.found_combo.addItem("No ZIPs found in quick locations")
            if previous:
                index = self.found_combo.findData(previous)
                if index > 0:
                    self.found_combo.setCurrentIndex(index)
        finally:
            self.found_combo.blockSignals(False)
        self._discovery_loaded = True

    def _load_discovered_index(self, index: int) -> None:
        if index <= 0:
            return
        raw = self.found_combo.itemData(index)
        if raw:
            self.load_zip(Path(str(raw)))

    def browse(self) -> None:
        if self.current_zip is not None:
            start_path = self.current_zip.parent
        elif os.name == "nt" and PERSONAL_GODZIP_DROP_DIR.is_dir():
            start_path = PERSONAL_GODZIP_DROP_DIR
        else:
            candidates = self._zip_search_dirs()
            start_path = next((path for path in candidates if path.is_dir()), self.repo_root.parent)
        path, _ = QFileDialog.getOpenFileName(self, "Open GODZIP", str(start_path), "ZIP archives (*.zip);;All files (*)")
        if path:
            self.load_zip(Path(path))

    def load_zip(
        self,
        path: Path,
        *,
        preserve_wrapper_choice: bool = False,
        on_loaded: Callable[[], None] | None = None,
    ) -> None:
        path = path.expanduser().resolve()
        strip = self.strip_wrapper.isChecked() if preserve_wrapper_choice else False

        def completed(inspection: ArchiveInspection) -> None:
            self.inspection = inspection
            self.current_zip = path
            self._render_inspection()
            self.window.debris_tab.set_archive_entries(inspection, path)
            self.window.tabs.setCurrentWidget(self)
            self.window.set_status(
                f"Inspected {path.name} — {len(inspection.files)} file targets, {len(inspection.debris)} debris instructions"
            )
            if on_loaded is not None:
                on_loaded()

        self.window.run_task(
            f"Inspecting {path.name}…",
            lambda: inspect_godzip(self.repo_root, path, strip_legacy_prefix=strip),
            completed,
            error_title="GODZIP inspection failed",
            read_only=True,
        )

    def _wrapper_changed(self, _checked: bool) -> None:
        if self.current_zip is not None and self.inspection is not None and self.inspection.legacy:
            self.load_zip(self.current_zip, preserve_wrapper_choice=True)

    def _render_inspection(self) -> None:
        inspection = self.inspection
        assert inspection is not None
        self.archive_label.setText(inspection.zip_path.name)
        self.archive_label.setToolTip(str(inspection.zip_path))
        manifest_version = inspection.manifest.get("version") if inspection.manifest else None
        self.kind_chip.setText("LEGACY / UNMANIFESTED" if inspection.legacy else f"MANIFEST v{manifest_version}")
        self.head_chip.setText(f"baseline {inspection.source_head[:10] if inspection.source_head else 'unknown'}")
        self.branch_chip.setText(f"branch {inspection.source_branch or 'unknown'}")
        self.dirty_chip.setText("archive from DIRTY worktree" if inspection.dirty_worktree else "archive source clean")
        self.relation.set_relation(inspection.relation, inspection.relation_detail)
        self.relation.show()
        self.freshness.show()

        overlap = {path.casefold() for path in inspection.history_overlap_paths}
        changed_entries = [entry for entry in inspection.files if entry.local_state != "SAME"]
        stale_entries = [entry for entry in changed_entries if entry.timestamp_stale]
        dangerous_entries = [
            entry for entry in stale_entries if entry.target_path.casefold() in overlap
        ]
        dirty_entries = [entry for entry in changed_entries if entry.local_dirty]
        current_entries = [entry for entry in changed_entries if not entry.timestamp_stale]
        freshness_text = (
            f"{len(current_entries)} current/newer · {len(stale_entries)} timestamp-old · "
            f"{len(dangerous_entries)} timestamp-old + Git-old · {len(dirty_entries)} local dirty"
        )
        if dangerous_entries:
            self.freshness.set_relation("conflict", freshness_text)
        elif stale_entries:
            self.freshness.set_relation("stale", freshness_text)
        elif dirty_entries:
            self.freshness.set_relation("dirty", freshness_text)
        else:
            self.freshness.set_relation("compatible", freshness_text)

        warnings = list(inspection.warnings)
        dirty_count = len(dirty_entries)
        if dirty_count:
            warnings.insert(0, f"{dirty_count} selected-capable target(s) have local uncommitted changes. Rollback snapshots are strongly recommended.")
        self.warning_label.setText("\n".join(f"• {warning}" for warning in warnings))
        self.warning_label.setVisible(bool(warnings))
        self.strip_wrapper.blockSignals(True)
        self.strip_wrapper.setVisible(bool(inspection.legacy and inspection.legacy_common_prefix))
        if inspection.legacy and inspection.legacy_common_prefix:
            self.strip_wrapper.setText(
                f"Legacy archive: strip detected wrapper “{inspection.legacy_common_prefix}/”"
            )
        self.strip_wrapper.blockSignals(False)

        state_colors = {
            "conflict": self.window.theme_qcolor("popup.icon.error"),
            "stale": self.window.theme_qcolor("popup.icon.warning"),
            "dirty": self.window.theme_qcolor("popup.icon.info"),
            "new": self.window.theme_qcolor("popup.icon.success"),
            "same": self.window.theme_qcolor("text.tertiary"),
        }
        self.changes_tree.setUpdatesEnabled(False)
        try:
            with self.tree.bulk_update():
                self.tree.clear()
                self.changes_tree.clear()
                self._main_items.clear()
                for entry in inspection.files:
                    committed_overlap = entry.target_path.casefold() in overlap
                    tags = [entry.local_state]
                    if entry.timestamp_stale:
                        tags.append("TIMESTAMP OLD")
                    elif entry.local_state not in {"SAME", "NEW"} and entry.local_mtime_ns:
                        tags.append("TIMESTAMP CURRENT/NEWER")
                    if committed_overlap:
                        tags.append("GIT CHANGED")
                    state_text = " · ".join(tags)
                    item = self.tree.add_path(
                        entry.target_path,
                        [entry.target_path, state_text, human_size(entry.size), entry.sha256[:12]],
                        checked=entry.default_selected and not is_transfer_note_markdown(entry.target_path),
                        payload=entry,
                    )
                    self._main_items[entry.target_path] = item

                    row_color: QColor | None = None
                    if entry.timestamp_stale and committed_overlap:
                        row_color = state_colors["conflict"]
                    elif entry.timestamp_stale:
                        row_color = state_colors["stale"]
                    elif entry.local_dirty:
                        row_color = state_colors["dirty"]
                    elif entry.local_state == "NEW":
                        row_color = state_colors["new"]
                    elif entry.local_state == "SAME":
                        row_color = state_colors["same"]
                    if row_color is not None:
                        for col in range(self.tree.columnCount()):
                            item.setForeground(col, row_color)

                    if entry.local_state != "SAME":
                        changed_item = QTreeWidgetItem([entry.target_path])
                        changed_item.setData(0, ROLE_PATH, entry.target_path)
                        changed_item.setToolTip(0, state_text)
                        if row_color is not None:
                            changed_item.setForeground(0, row_color)
                        self.changes_tree.addTopLevelItem(changed_item)

                # Create/Apply share the same closed-folder default. A non-empty
                # filter may immediately reopen matching branches below.
                self.tree.collapseAll()
        finally:
            self.changes_tree.setUpdatesEnabled(True)
            self.changes_tree.viewport().update()

        self.changes_tree.setHeaderLabel(f"CHANGING FILES · {self.changes_tree.topLevelItemCount()}")
        self.history_ack.blockSignals(True)
        self.history_ack.setChecked(False)
        self.history_ack.hide()
        self.history_ack.blockSignals(False)
        self.include_debris.setVisible(bool(inspection.debris))
        self.include_debris.setText(
            f"Apply checked archive debris moves ({len(inspection.debris)}) — review in Debris tab"
        )
        self.tree_filter(self.filter_edit.text())
        self._update_apply_summary()

    def tree_filter(self, text: str) -> None:
        self.tree.apply_filter(text)
        needle = text.strip().casefold()
        for index in range(self.changes_tree.topLevelItemCount()):
            item = self.changes_tree.topLevelItem(index)
            path = str(item.data(0, ROLE_PATH) or "")
            item.setHidden(bool(needle and needle not in path.casefold()))

    def select_changes(self) -> None:
        self.tree.set_leaf_checks(lambda payload: payload.local_state != "SAME")
        self._update_apply_summary()

    def select_all(self) -> None:
        self.tree.set_leaf_checks(lambda _payload: True)
        self._update_apply_summary()

    def select_none(self) -> None:
        self.tree.set_leaf_checks(lambda _payload: False)
        self._update_apply_summary()

    def _update_apply_summary(self) -> None:
        inspection = self.inspection
        if inspection is None:
            self.apply_button.setEnabled(False)
            self.compact_apply_button.setEnabled(False)
            return
        checked = set(self.tree.checked_paths())
        chosen = [entry for entry in inspection.files if entry.target_path in checked]
        changed = [entry for entry in chosen if entry.local_state != "SAME"]
        dirty = sum(1 for entry in chosen if entry.local_state == "LOCAL DIRTY")
        debris = (
            self.window.debris_tab.checked_archive_paths(inspection.zip_path)
            if self.include_debris.isChecked()
            else []
        )
        stale = sum(1 for entry in changed if entry.timestamp_stale)
        overlap = {path.casefold() for path in inspection.history_overlap_paths}
        danger = sum(1 for entry in changed if entry.timestamp_stale and entry.target_path.casefold() in overlap)
        self.summary.setText(
            f"{len(chosen)} file target(s) · {len(changed)} actual change(s)"
            + (f" · {stale} timestamp-old" if stale else "")
            + (f" · {danger} timestamp+Git risk" if danger else "")
            + (f" · {dirty} LOCAL DIRTY" if dirty else "")
            + (f" · {len(debris)} debris move(s)" if debris else "")
        )
        history_ack_required = inspection.selection_requires_history_ack(checked, debris)
        self.history_ack.blockSignals(True)
        try:
            self.history_ack.setVisible(history_ack_required)
            if history_ack_required:
                if inspection.baseline_relation == "older":
                    overlap = {path.casefold() for path in inspection.history_overlap_paths}
                    stale = {path.casefold() for path in inspection.timestamp_stale_paths}
                    risky_files = {path.casefold() for path in checked} & overlap & stale
                    risky_debris = {path.casefold() for path in debris} & overlap
                    overlap_count = len(risky_files | risky_debris)
                    self.history_ack.setText(
                        f"I reviewed {overlap_count} selected timestamp-stale + Git-overlap/debris risk target(s)"
                    )
                elif inspection.baseline_relation == "newer":
                    self.history_ack.setText("I understand this archive was built on a newer baseline than my local HEAD")
                else:
                    self.history_ack.setText("I reviewed the selected targets against diverged commit history")
            elif self.history_ack.isChecked():
                self.history_ack.setChecked(False)
        finally:
            self.history_ack.blockSignals(False)
        history_ok = not history_ack_required or self.history_ack.isChecked()
        can_apply = bool(chosen or debris) and history_ok
        self.apply_button.setEnabled(can_apply)
        self.compact_apply_button.setEnabled(can_apply)
        self.compact_apply_button.setToolTip(
            "Apply the currently checked GODZIP targets"
            if history_ok
            else "Restore the normal Apply view to review and acknowledge commit-history risk"
        )

    def apply_selected(self) -> None:
        inspection = self.inspection
        if inspection is None:
            return
        selected = self.tree.checked_paths()
        debris = (
            self.window.debris_tab.checked_archive_paths(inspection.zip_path)
            if self.include_debris.isChecked()
            else []
        )
        dirty = [
            item.target_path
            for item in inspection.files
            if item.target_path in selected and item.local_state == "LOCAL DIRTY"
        ]
        lines = [
            f"Apply {len(selected)} manifest/legacy file target(s) from:\n{inspection.zip_path.name}"
        ]
        if debris:
            lines.append(f"Move {len(debris)} manifest debris path(s) into /deleteme.")
        if dirty:
            lines.append(f"WARNING: {len(dirty)} selected target(s) contain local uncommitted changes.")
        if inspection.selection_requires_history_ack(selected, debris):
            if inspection.baseline_relation == "older":
                overlap = {path.casefold() for path in inspection.history_overlap_paths}
                stale = {path.casefold() for path in inspection.timestamp_stale_paths}
                selected_overlap = (
                    ({path.casefold() for path in selected} & overlap & stale)
                    | ({path.casefold() for path in debris} & overlap)
                )
                lines.append(
                    f"WARNING: {len(selected_overlap)} selected target(s) are timestamp-stale + Git-overlapped, or overlapping debris."
                )
            elif inspection.baseline_relation == "newer":
                lines.append("WARNING: this archive was built on a newer baseline than local HEAD.")
            else:
                lines.append("WARNING: archive baseline and local HEAD have diverged.")
        lines.append("Missing archive files are NEVER interpreted as deletions.")

        self.window.confirm(
            "Apply GODZIP?",
            "\n\n".join(lines),
            lambda: self._apply_selected_now(inspection, selected, debris),
            confirm_text="Apply",
            danger=True,
        )

    def _apply_selected_now(
        self,
        inspection: ArchiveInspection,
        selected: list[str],
        debris: list[str],
    ) -> None:
        create_rollback = self.rollback.isChecked()
        allow_history_conflict = self.history_ack.isChecked()

        def completed(result: Any) -> None:
            detail = (
                f"Replaced: {result.replaced}\n"
                f"New files: {result.new_files}\n"
                f"Already identical: {result.unchanged_skipped}\n"
                f"Debris moved: {result.debris_moved}"
            )
            if result.backup_dir:
                detail += f"\n\nRollback snapshot:\n{result.backup_dir}"
            if result.debris_dir:
                detail += f"\n\nDebris:\n{result.debris_dir}"
            self.window.notify("GODZIP applied", detail)
            self.window.set_status(
                f"Applied {inspection.zip_path.name} — {result.replaced} replaced, {result.new_files} new, {result.debris_moved} debris"
            )
            self.window.refresh_repo_header()
            self.load_zip(
                inspection.zip_path,
                preserve_wrapper_choice=True,
                on_loaded=self.window.create_tab.mark_stale,
            )

        self.window.run_task(
            "Validating and transactionally applying GODZIP…",
            lambda: apply_godzip(
                self.repo_root,
                inspection,
                selected,
                selected_debris=debris,
                create_rollback_snapshot=create_rollback,
                allow_history_conflict=allow_history_conflict,
            ),
            completed,
            error_title="GODZIP apply failed",
        )



class DebrisTab(QWidget):
    SOURCE_MANUAL = "Manual"
    SOURCE_IMPORTED = "Imported"
    SOURCE_ARCHIVE = "Archive"

    def __init__(self, window: "GodzipFoundryWindow") -> None:
        super().__init__(window)
        self.window = window
        self.repo_root = window.repo_root
        self._clean_mode = False
        self._clean_records: list[dict[str, Any]] = []
        self._build_ui()

    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(10)

        self.intro = Panel()
        il = QVBoxLayout(self.intro)
        il.setContentsMargins(14, 12, 14, 12)
        self.title = QLabel("DEBRIS — NEVER DELETE BLINDLY")
        self.title.setObjectName("sectionTitle")
        il.addWidget(self.title)
        self.desc = QLabel(
            "Deletion intent is explicit. Checked paths are moved to /deleteme/<operation>/<original path>, "
            "never permanently deleted. Archive debris instructions appear here automatically."
        )
        self.desc.setObjectName("muted")
        self.desc.setWordWrap(True)
        il.addWidget(self.desc)
        layout.addWidget(self.intro)

        self.debris_body = QWidget(self)
        debris_layout = QVBoxLayout(self.debris_body)
        debris_layout.setContentsMargins(0, 0, 0, 0)
        debris_layout.setSpacing(10)

        row = QHBoxLayout()
        debris_layout.addLayout(row)
        for label, handler, about in (
            ("Add Files…", self.add_files, ""),
            ("Add Folder…", self.add_folder, ""),
            ("Load List…", self.load_manifest, "Take the debris list of a manifest or a GODZIP"),
            ("Save List…", self.export_manifest, "Write the checked rows as a manifest"),
            ("Remove Rows", self.remove_selected_rows, ""),
            ("Clear Added", self.clear_nonarchive, "Remove the manual and imported rows; an archive's stay"),
        ):
            b = QPushButton(label)
            b.setToolTip(about)
            b.clicked.connect(handler)
            row.addWidget(b)
        row.addStretch(1)
        self.clean_mode_button = QPushButton("Godzip Clean")
        self.clean_mode_button.setObjectName("cleanModeButton")
        self.clean_mode_button.clicked.connect(lambda: self.set_clean_mode(True))
        row.addWidget(self.clean_mode_button)

        self.tree = QTreeWidget()
        self.tree.setHeaderLabels(["Path", "Source", "Exists", "Reason"])
        self.tree.setAlternatingRowColors(True)
        self.tree.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.tree.setRootIsDecorated(False)
        self.tree.setUniformRowHeights(True)
        self.tree.header().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.tree.header().setSectionResizeMode(1, QHeaderView.ResizeMode.Interactive)
        self.tree.header().setSectionResizeMode(2, QHeaderView.ResizeMode.Interactive)
        self.tree.header().setSectionResizeMode(3, QHeaderView.ResizeMode.Stretch)
        self.tree.setColumnWidth(1, 100)
        self.tree.setColumnWidth(2, 72)
        self.tree.itemChanged.connect(lambda *_: self._changed())
        debris_layout.addWidget(self.tree, 1)

        bottom = Panel()
        bl = QHBoxLayout(bottom)
        bl.setContentsMargins(14, 12, 14, 12)
        self.summary = QLabel("No debris queued.")
        self.summary.setObjectName("muted")
        self.move_button = QPushButton("Move Checked To /deleteme")
        self.move_button.setObjectName("dangerButton")
        self.move_button.clicked.connect(self.move_checked)
        self.move_button.setEnabled(False)
        bl.addWidget(self.summary, 1)
        bl.addWidget(self.move_button)
        debris_layout.addWidget(bottom)
        layout.addWidget(self.debris_body, 1)

        self.clean_body = QWidget(self)
        clean_layout = QVBoxLayout(self.clean_body)
        clean_layout.setContentsMargins(0, 0, 0, 0)
        clean_layout.setSpacing(10)

        clean_controls = QHBoxLayout()
        clean_layout.addLayout(clean_controls)
        for label, handler in (
            ("Godzips", lambda: self._clean_select_kind("GODZIP")),
            ("Logzips", lambda: self._clean_select_kind("LOGZIP")),
            ("All", lambda: self._clean_select_all(True)),
            ("None", lambda: self._clean_select_all(False)),
            ("All But Latest", self._clean_select_all_but_latest),
            ("Refresh", self.refresh_clean_archives),
        ):
            button = QPushButton(label)
            if label == "All But Latest":
                button.setObjectName("primaryButton")
            button.clicked.connect(handler)
            clean_controls.addWidget(button)
        clean_controls.addStretch(1)
        back = QPushButton("Back To Debris")
        back.setObjectName("cleanModeButton")
        back.clicked.connect(lambda: self.set_clean_mode(False))
        clean_controls.addWidget(back)

        self.clean_tree = QTreeWidget()
        self.clean_tree.setHeaderLabels(["Archive", "Kind", "Stale likelihood", "Location"])
        self.clean_tree.setAlternatingRowColors(True)
        self.clean_tree.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.clean_tree.setRootIsDecorated(False)
        self.clean_tree.setUniformRowHeights(True)
        self.clean_tree.header().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.clean_tree.header().setSectionResizeMode(1, QHeaderView.ResizeMode.Interactive)
        self.clean_tree.header().setSectionResizeMode(2, QHeaderView.ResizeMode.Interactive)
        self.clean_tree.header().setSectionResizeMode(3, QHeaderView.ResizeMode.Stretch)
        self.clean_tree.setColumnWidth(1, 90)
        self.clean_tree.setColumnWidth(2, 285)
        self.clean_tree.itemChanged.connect(lambda *_: self._clean_changed())
        clean_layout.addWidget(self.clean_tree, 1)

        clean_bottom = Panel()
        cbl = QHBoxLayout(clean_bottom)
        cbl.setContentsMargins(14, 12, 14, 12)
        self.clean_summary = QLabel("Not scanned yet.")
        self.clean_summary.setObjectName("muted")
        self.clean_recycle_button = QPushButton("Recycle Checked Archives")
        self.clean_recycle_button.setObjectName("dangerButton")
        self.clean_recycle_button.setEnabled(False)
        self.clean_recycle_button.clicked.connect(self.recycle_clean_archives)
        cbl.addWidget(self.clean_summary, 1)
        cbl.addWidget(self.clean_recycle_button)
        clean_layout.addWidget(clean_bottom)
        self.clean_body.hide()
        layout.addWidget(self.clean_body, 1)

    def set_clean_mode(self, enabled: bool) -> None:
        enabled = bool(enabled)
        if enabled == self._clean_mode:
            return
        self._clean_mode = enabled
        self.debris_body.setVisible(not enabled)
        self.clean_body.setVisible(enabled)
        if enabled:
            self.title.setText("GODZIP CLEAN — ARCHIVE HOUSEKEEPING")
            self.desc.setText(
                "Recognized GODZIPs and LOGZIPs from the repo-adjacent, remembered output, Downloads and optional drop folders. "
                "Staleness is advisory. Recycling is direct to the OS Recycle Bin/Trash and never routes through /deleteme."
            )
            self.refresh_clean_archives()
        else:
            self.title.setText("DEBRIS — NEVER DELETE BLINDLY")
            self.desc.setText(
                "Deletion intent is explicit. Checked paths are moved to /deleteme/<operation>/<original path>, "
                "never permanently deleted. Archive debris instructions appear here automatically."
            )

    def _clean_search_dirs(self) -> list[Path]:
        candidates = [Path.home() / "Downloads", *self.window.zip_search_dirs()]
        result: list[Path] = []
        seen: set[str] = set()
        for raw in candidates:
            path = Path(raw).expanduser()
            key = os.path.normcase(os.path.abspath(str(path)))
            if key in seen:
                continue
            seen.add(key)
            result.append(path)
        return result

    def _scan_clean_archives(self) -> list[dict[str, Any]]:
        found: dict[str, tuple[float, Path]] = {}
        for directory in self._clean_search_dirs():
            try:
                if not directory.is_dir():
                    continue
                with os.scandir(directory) as entries:
                    for entry in entries:
                        try:
                            if not entry.name.lower().endswith(".zip") or not entry.is_file(follow_symlinks=False):
                                continue
                            stamp = float(entry.stat(follow_symlinks=False).st_mtime)
                            path = Path(os.path.abspath(entry.path))
                        except OSError:
                            continue
                        key = os.path.normcase(str(path))
                        current = found.get(key)
                        if current is None or stamp > current[0]:
                            found[key] = (stamp, path)
            except OSError:
                continue

        ordered = sorted(found.values(), key=lambda item: (-item[0], item[1].name.casefold()))
        records: list[dict[str, Any]] = []
        current_head = git_head(self.repo_root)
        relation_cache: dict[str, tuple[str, int | None]] = {}
        # Name-matched SRPSS archives are always checked.  Opaque ZIPs are
        # bounded so a huge Downloads directory cannot turn cleanup into an
        # unbounded archive-inspection job.
        opaque_budget = 120
        opaque_seen = 0
        for stamp, path in ordered:
            name_known = bool(_LOGZIP_NAME_RE.fullmatch(path.name) or _GODZIP_NAME_RE.fullmatch(path.name))
            if not name_known:
                if opaque_seen >= opaque_budget:
                    continue
                opaque_seen += 1
            record = _archive_cleanup_record(
                self.repo_root,
                path,
                stamp,
                current_head=current_head,
                relation_cache=relation_cache,
            )
            if record is not None:
                records.append(record)

        for kind in ("GODZIP", "LOGZIP"):
            kind_records = [record for record in records if record["kind"] == kind]
            if kind_records:
                max(kind_records, key=lambda record: record["stamp"])["latest"] = True
        records.sort(key=lambda record: (-record["stamp"], record["kind"], record["path"].name.casefold()))
        return records

    def refresh_clean_archives(self) -> None:
        if not self._clean_mode:
            return

        def completed(records: list[dict[str, Any]]) -> None:
            self._clean_records = records
            self.clean_tree.blockSignals(True)
            try:
                self.clean_tree.clear()
                for record in records:
                    path = record["path"]
                    latest = bool(record["latest"])
                    stale_text = (
                        f"KEEP · latest {record['kind']} · {record['likelihood']} · {record['age_text']} · {record['git_text']}"
                        if latest
                        else f"{record['likelihood']} · {record['age_text']} · {record['git_text']}"
                    )
                    item = QTreeWidgetItem([
                        path.name,
                        record["kind"],
                        stale_text,
                        str(path.parent),
                    ])
                    item.setData(0, ROLE_PATH, str(path))
                    item.setData(0, ROLE_KIND, record["kind"])
                    item.setData(0, ROLE_PAYLOAD, record)
                    item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
                    item.setCheckState(0, Qt.CheckState.Unchecked)
                    item.setToolTip(0, str(path))
                    if latest:
                        for column in range(self.clean_tree.columnCount()):
                            item.setForeground(column, self.window.theme_qcolor("popup.icon.success"))
                    self.clean_tree.addTopLevelItem(item)
            finally:
                self.clean_tree.blockSignals(False)
            self._clean_changed()
            god_count = sum(1 for record in records if record["kind"] == "GODZIP")
            log_count = sum(1 for record in records if record["kind"] == "LOGZIP")
            self.window.set_status(
                f"GODZIP CLEAN scan: {god_count} GODZIP(s), {log_count} LOGZIP(s)"
            )

        self.window.run_task(
            "Scanning recognized GODZIP/LOGZIP cleanup locations…",
            self._scan_clean_archives,
            completed,
            error_title="GODZIP CLEAN scan failed",
            read_only=True,
        )

    def _clean_select_all(self, checked: bool) -> None:
        self.clean_tree.blockSignals(True)
        try:
            for index in range(self.clean_tree.topLevelItemCount()):
                self.clean_tree.topLevelItem(index).setCheckState(
                    0, Qt.CheckState.Checked if checked else Qt.CheckState.Unchecked
                )
        finally:
            self.clean_tree.blockSignals(False)
        self._clean_changed()

    def _clean_select_kind(self, kind: str) -> None:
        wanted = str(kind).upper()
        self.clean_tree.blockSignals(True)
        try:
            for index in range(self.clean_tree.topLevelItemCount()):
                item = self.clean_tree.topLevelItem(index)
                item.setCheckState(
                    0,
                    Qt.CheckState.Checked
                    if str(item.data(0, ROLE_KIND)).upper() == wanted
                    else Qt.CheckState.Unchecked,
                )
        finally:
            self.clean_tree.blockSignals(False)
        self._clean_changed()

    def _clean_select_all_but_latest(self) -> None:
        self.clean_tree.blockSignals(True)
        try:
            for index in range(self.clean_tree.topLevelItemCount()):
                item = self.clean_tree.topLevelItem(index)
                record = item.data(0, ROLE_PAYLOAD)
                checked = isinstance(record, dict) and not bool(record.get("latest"))
                item.setCheckState(0, Qt.CheckState.Checked if checked else Qt.CheckState.Unchecked)
        finally:
            self.clean_tree.blockSignals(False)
        self._clean_changed()

    def _clean_selected_paths(self) -> list[Path]:
        result: list[Path] = []
        for index in range(self.clean_tree.topLevelItemCount()):
            item = self.clean_tree.topLevelItem(index)
            if item.checkState(0) == Qt.CheckState.Checked:
                raw = str(item.data(0, ROLE_PATH) or "")
                if raw:
                    result.append(Path(raw))
        return result

    def _clean_changed(self) -> None:
        paths = self._clean_selected_paths()
        total_size = 0
        for path in paths:
            try:
                total_size += path.stat().st_size
            except OSError:
                pass
        latest_checked = 0
        for index in range(self.clean_tree.topLevelItemCount()):
            item = self.clean_tree.topLevelItem(index)
            if item.checkState(0) != Qt.CheckState.Checked:
                continue
            record = item.data(0, ROLE_PAYLOAD)
            if isinstance(record, dict) and record.get("latest"):
                latest_checked += 1
        text = f"{len(self._clean_records)} recognized archive(s) · {len(paths)} checked · {human_size(total_size)}"
        if latest_checked:
            text += f" · WARNING: {latest_checked} latest-of-kind checked"
        self.clean_summary.setText(text)
        self.clean_recycle_button.setEnabled(bool(paths))

    def recycle_clean_archives(self) -> None:
        paths = [path for path in self._clean_selected_paths() if path.is_file()]
        if not paths:
            return
        lines = [str(path) for path in paths]
        self.window.confirm_file_list(
            "Recycle GODZIP / LOGZIP archives",
            "These checked archives will go directly to the OS Recycle Bin/Trash. "
            "They will NOT be moved into /deleteme, and GODZIP CLEAN has no permanent-delete fallback.",
            lines,
            lambda: self._recycle_clean_archives_now(paths),
        )

    def _recycle_clean_archives_now(self, paths: list[Path]) -> None:
        def completed(count: int) -> None:
            self.window.invalidate_zip_discovery_cache()
            self.window.set_status(f"Recycled {count} GODZIP/LOGZIP archive(s)")
            self.window.notify(
                "Archive cleanup complete",
                f"Sent {count} checked archive(s) to the OS Recycle Bin/Trash.\n\n/deleteme was not used.",
            )
            self.refresh_clean_archives()

        self.window.run_task(
            "Sending checked GODZIP/LOGZIP archives to the OS Recycle Bin/Trash…",
            lambda: _send_to_recycle_bin(paths),
            completed,
            error_title="Archive recycle failed",
        )

    def _add_entry(
        self,
        path: str,
        *,
        source: str,
        reason: str = "",
        archive_path: Path | None = None,
        checked: bool = True,
    ) -> None:
        rel = validate_repo_relpath(path)
        # Deduplicate same path+source+archive.
        for i in range(self.tree.topLevelItemCount()):
            item = self.tree.topLevelItem(i)
            if (
                item.data(0, ROLE_PATH) == rel
                and item.data(0, ROLE_KIND) == source
                and item.data(0, ROLE_PAYLOAD) == (str(archive_path) if archive_path else "")
            ):
                return
        exists = (self.repo_root / Path(*PurePosixPath(rel).parts)).exists()
        item = QTreeWidgetItem([rel, source, "yes" if exists else "missing", reason])
        item.setData(0, ROLE_PATH, rel)
        item.setData(0, ROLE_KIND, source)
        item.setData(0, ROLE_PAYLOAD, str(archive_path) if archive_path else "")
        item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
        item.setCheckState(0, Qt.CheckState.Checked if checked and exists else Qt.CheckState.Unchecked)
        if not exists:
            item.setForeground(2, self.window.theme_qcolor("text.tertiary"))
        self.tree.addTopLevelItem(item)
        self._changed()

    def set_archive_entries(self, inspection: ArchiveInspection, archive_path: Path) -> None:
        # Remove only archive-sourced rows; manual/imported intent survives inspection changes.
        for i in reversed(range(self.tree.topLevelItemCount())):
            if self.tree.topLevelItem(i).data(0, ROLE_KIND) == self.SOURCE_ARCHIVE:
                self.tree.takeTopLevelItem(i)
        for entry in inspection.debris:
            self._add_entry(
                entry.path,
                source=self.SOURCE_ARCHIVE,
                reason=entry.reason,
                archive_path=archive_path,
                checked=entry.exists,
            )
        self._changed()

    def checked_archive_paths(self, archive_path: Path) -> list[str]:
        key = str(archive_path.resolve())
        result = []
        for i in range(self.tree.topLevelItemCount()):
            item = self.tree.topLevelItem(i)
            if (
                item.data(0, ROLE_KIND) == self.SOURCE_ARCHIVE
                and item.data(0, ROLE_PAYLOAD) == key
                and item.checkState(0) == Qt.CheckState.Checked
            ):
                result.append(str(item.data(0, ROLE_PATH)))
        return result

    def entries_for_create(self) -> list[dict[str, str]]:
        result: list[dict[str, str]] = []
        for i in range(self.tree.topLevelItemCount()):
            item = self.tree.topLevelItem(i)
            if item.data(0, ROLE_KIND) == self.SOURCE_ARCHIVE:
                continue
            if item.checkState(0) != Qt.CheckState.Checked:
                continue
            result.append({"path": str(item.data(0, ROLE_PATH)), "reason": item.text(3)})
        return result

    def _chosen_paths(self) -> list[str]:
        return [
            str(self.tree.topLevelItem(i).data(0, ROLE_PATH))
            for i in range(self.tree.topLevelItemCount())
            if self.tree.topLevelItem(i).checkState(0) == Qt.CheckState.Checked
        ]

    def _changed(self) -> None:
        checked = self._chosen_paths()
        existing = sum(
            1 for path in checked if (self.repo_root / Path(*PurePosixPath(path).parts)).exists()
        )
        self.summary.setText(
            f"{self.tree.topLevelItemCount()} queued row(s) · {len(checked)} checked · {existing} currently exist"
        )
        self.move_button.setEnabled(existing > 0)
        if hasattr(self.window, "create_tab"):
            self.window.create_tab._update_summary()
        if hasattr(self.window, "apply_tab"):
            self.window.apply_tab._update_apply_summary()

    def add_files(self) -> None:
        paths, _ = QFileDialog.getOpenFileNames(self, "Add repository debris files", str(self.repo_root), "All files (*)")
        for raw in paths:
            try:
                rel = _inside_repo(self.repo_root, Path(raw))
                self._add_entry(rel, source=self.SOURCE_MANUAL)
            except Exception as exc:
                self.window.show_error("Cannot add debris path", exc)

    def add_folder(self) -> None:
        raw = QFileDialog.getExistingDirectory(self, "Add repository debris folder", str(self.repo_root))
        if not raw:
            return
        try:
            rel = _inside_repo(self.repo_root, Path(raw))
            if rel in (".", ""):
                raise GodzipError("The repository root cannot be moved to /deleteme")
            self._add_entry(rel, source=self.SOURCE_MANUAL)
        except Exception as exc:
            self.window.show_error("Cannot add debris folder", exc)

    def load_manifest(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self,
            "Load debris manifest or GODZIP",
            str(self.repo_root.parent),
            "GODZIP / JSON (*.zip *.json);;All files (*)",
        )
        if not path:
            return
        try:
            entries = read_debris_manifest(Path(path))
            for entry in entries:
                self._add_entry(
                    entry["path"],
                    source=self.SOURCE_IMPORTED,
                    reason=entry.get("reason", ""),
                )
            self.window.tabs.setCurrentWidget(self)
            self.window.set_status(f"Loaded {len(entries)} debris instruction(s) from {Path(path).name}")
        except Exception as exc:
            self.window.show_error("Debris manifest load failed", exc)

    def export_manifest(self) -> None:
        checked = self._chosen_paths()
        if not checked:
            self.window.notify("Nothing checked", "Check at least one debris path first.")
            return
        default = self.repo_root / "godzip_debris.json"
        path, _ = QFileDialog.getSaveFileName(self, "Export debris manifest", str(default), "JSON (*.json)")
        if not path:
            return
        try:
            reasons = {
                str(self.tree.topLevelItem(i).data(0, ROLE_PATH)): self.tree.topLevelItem(i).text(3)
                for i in range(self.tree.topLevelItemCount())
            }
            write_debris_manifest(Path(path), checked, reasons=reasons)
            self.window.set_status(f"Exported debris manifest: {path}")
        except Exception as exc:
            self.window.show_error("Debris manifest export failed", exc)

    def remove_selected_rows(self) -> None:
        for item in list(self.tree.selectedItems()):
            index = self.tree.indexOfTopLevelItem(item)
            if index >= 0:
                self.tree.takeTopLevelItem(index)
        self._changed()

    def clear_nonarchive(self) -> None:
        for i in reversed(range(self.tree.topLevelItemCount())):
            if self.tree.topLevelItem(i).data(0, ROLE_KIND) != self.SOURCE_ARCHIVE:
                self.tree.takeTopLevelItem(i)
        self._changed()

    def move_checked(self) -> None:
        paths = self._chosen_paths()
        existing = [path for path in paths if (self.repo_root / Path(*PurePosixPath(path).parts)).exists()]
        if not existing:
            return
        self.window.confirm(
            "Move debris?",
            f"Move {len(existing)} checked path(s) to /deleteme?\n\nNothing is permanently deleted.",
            lambda: self._move_checked_now(existing),
            confirm_text="Move",
            danger=True,
        )

    def _move_checked_now(self, existing: list[str]) -> None:
        def completed(result: tuple[Path, int]) -> None:
            root, count = result
            self.window.notify("Debris moved", f"Moved {count} path(s) to:\n{root}")
            self.window.set_status(f"Moved {count} debris path(s) to /deleteme")
            # Rebuild existence column without discarding intent rows.
            for i in range(self.tree.topLevelItemCount()):
                item = self.tree.topLevelItem(i)
                rel = str(item.data(0, ROLE_PATH))
                exists = (self.repo_root / Path(*PurePosixPath(rel).parts)).exists()
                item.setText(2, "yes" if exists else "missing")
                if not exists:
                    item.setCheckState(0, Qt.CheckState.Unchecked)
            self._changed()
            self.window.create_tab.mark_stale()

        self.window.run_task(
            "Moving checked debris into /deleteme…",
            lambda: move_paths_to_deleteme(self.repo_root, existing, label="DEBRIS"),
            completed,
            error_title="Debris move failed",
        )


class ConfirmFileListDialog(FoundryPopupDialog):
    """Prominent final confirmation that exposes every affected path."""

    def __init__(self, title: str, warning: str, lines: list[str], parent: QWidget | None = None) -> None:
        super().__init__(title, parent)
        self.resize(760, 620)
        layout = self.content_layout
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(10)
        banner = QLabel(warning)
        banner.setObjectName("warningText")
        banner.setWordWrap(True)
        layout.addWidget(banner)
        label = QLabel(f"Review all {len(lines)} affected path(s) before continuing:")
        label.setObjectName("muted")
        layout.addWidget(label)
        text = QPlainTextEdit()
        text.setReadOnly(True)
        text.setPlainText("\n".join(lines) if lines else "(none)")
        layout.addWidget(text, 1)
        self.ack = QCheckBox("I reviewed the complete file list above")
        self.ack.setObjectName("dangerCheck")
        layout.addWidget(self.ack)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        ok = buttons.button(QDialogButtonBox.StandardButton.Ok)
        ok.setText("Confirm")
        ok.setEnabled(False)
        self.ack.toggled.connect(ok.setEnabled)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)


class LogzipTab(QWidget):
    def __init__(self, window: "GodzipFoundryWindow") -> None:
        super().__init__(window)
        self.window = window
        self.repo_root = window.repo_root
        self._paths: list[Path] = []
        self._evidence_paths: list[Path] = []
        self._build_ui()

    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(10)
        intro = Panel()
        il = QVBoxLayout(intro)
        il.setContentsMargins(14, 12, 14, 12)
        title = QLabel("LOGZIP")
        title.setObjectName("sectionTitle")
        il.addWidget(title)
        desc = QLabel(
            "Bundles direct loose files inside /logs and the build evidence folder (build receipts, listed with "
            "a build_evidence/ prefix). Subfolders and existing ZIPs are ignored. "
            "Archives go to logs/evidence_chest, named from Git HEAD with 2/3/4… suffixes. "
            "Only the five newest archives per HEAD are kept. Source logs are untouched."
        )
        desc.setObjectName("muted")
        desc.setWordWrap(True)
        il.addWidget(desc)
        layout.addWidget(intro)
        controls = QHBoxLayout()
        layout.addLayout(controls)
        refresh = QPushButton("Refresh")
        refresh.clicked.connect(self.refresh)
        build_b = QPushButton("Build Logs")
        build_b.setToolTip("Select the build evidence folder's loose receipts (runner logs, reports)")
        build_b.clicked.connect(lambda: self._set_profile("build"))
        typical_b = QPushButton("Typical Logs")
        typical_b.setToolTip("Select ordinary runtime/diagnostic logs and exclude Build Foundry logs")
        typical_b.clicked.connect(lambda: self._set_profile("typical"))
        all_b = QPushButton("All")
        all_b.clicked.connect(lambda: self._set_all(True))
        none_b = QPushButton("None")
        none_b.clicked.connect(lambda: self._set_all(False))
        controls.addWidget(refresh)
        controls.addWidget(build_b)
        controls.addWidget(typical_b)
        controls.addWidget(all_b)
        controls.addWidget(none_b)
        controls.addStretch(1)
        self.tree = QTreeWidget()
        self.tree.setHeaderLabels(["Loose log file", "Size"])
        self.tree.setRootIsDecorated(False)
        self.tree.setAlternatingRowColors(True)
        self.tree.header().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.tree.header().setSectionResizeMode(1, QHeaderView.ResizeMode.Interactive)
        self.tree.setColumnWidth(1, 96)
        self.tree.itemChanged.connect(lambda *_: self._update())
        layout.addWidget(self.tree, 1)
        footer = Panel()
        fl = QHBoxLayout(footer)
        fl.setContentsMargins(14, 12, 14, 12)
        summary_box = QVBoxLayout()
        fl.addLayout(summary_box, 1)
        self.summary = QLabel("Not scanned yet.")
        self.summary.setObjectName("muted")
        self.destination = ElidedLabel(elide=Qt.TextElideMode.ElideMiddle)
        self.destination.setObjectName("faint")
        summary_box.addWidget(self.summary)
        summary_box.addWidget(self.destination)
        self.button = QPushButton("Create Logzip")
        self.button.setObjectName("primaryButton")
        self.button.clicked.connect(self.create)
        self.button.setEnabled(False)
        open_saved = QPushButton("Open Saved Folder")
        open_saved.setToolTip("Open repository logs/evidence_chest, the LOGZIP destination.")
        open_saved.clicked.connect(self.open_saved_folder)
        fl.addWidget(open_saved)
        fl.addWidget(self.button)
        layout.addWidget(footer)

    def _output_dir(self) -> Path:
        return logzip_chest(self.repo_root)

    def open_saved_folder(self) -> None:
        self.window.open_folder(self._output_dir(), label="LOGZIP output folder")

    def refresh(self) -> None:
        try:
            self._paths = collect_log_files(self.repo_root)
            self._evidence_paths = collect_build_evidence_files(self.repo_root)
            self.tree.blockSignals(True)
            self.tree.clear()
            entries = [(path.name, path) for path in self._paths]
            entries += [(evidence_key(path.name), path) for path in self._evidence_paths]
            for key, path in entries:
                item = QTreeWidgetItem([key, human_size(path.stat().st_size)])
                item.setData(0, ROLE_PATH, key)
                item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
                item.setCheckState(0, Qt.CheckState.Checked)
                self.tree.addTopLevelItem(item)
            self.tree.blockSignals(False)
            self._update()
            self.window.set_status(
                f"LOGZIP scan: {len(self._paths)} direct loose /logs file(s), "
                f"{len(self._evidence_paths)} build evidence file(s)"
            )
        except Exception as exc:
            self.window.show_error("LOGZIP scan failed", exc)

    def _set_all(self, checked: bool) -> None:
        self.tree.blockSignals(True)
        for i in range(self.tree.topLevelItemCount()):
            self.tree.topLevelItem(i).setCheckState(0, Qt.CheckState.Checked if checked else Qt.CheckState.Unchecked)
        self.tree.blockSignals(False)
        self._update()

    def _set_profile(self, profile: str) -> None:
        """Select the common LOGZIP workflow groups without changing source files."""

        build = str(profile).strip().casefold() == "build"
        self.tree.blockSignals(True)
        try:
            for i in range(self.tree.topLevelItemCount()):
                item = self.tree.topLevelItem(i)
                name = str(item.data(0, ROLE_PATH) or "")
                is_evidence = name.startswith(EVIDENCE_KEY_PREFIX)
                is_build_log = name.casefold().startswith("build_runner_") and name.casefold().endswith(".log")
                if build:
                    checked = is_evidence or is_build_log
                else:
                    checked = not is_evidence and not is_build_log
                item.setCheckState(0, Qt.CheckState.Checked if checked else Qt.CheckState.Unchecked)
        finally:
            self.tree.blockSignals(False)
        self._update()

    def _selected(self) -> list[str]:
        return [
            str(self.tree.topLevelItem(i).data(0, ROLE_PATH))
            for i in range(self.tree.topLevelItemCount())
            if self.tree.topLevelItem(i).checkState(0) == Qt.CheckState.Checked
        ]

    def _update(self) -> None:
        names = self._selected()
        by_name = {p.name: p for p in self._paths}
        by_name.update({evidence_key(p.name): p for p in self._evidence_paths})
        size = sum(by_name[name].stat().st_size for name in names if name in by_name)
        self.summary.setText(f"{len(names)} file(s) · {human_size(size)} · HEAD {git_head(self.repo_root)[:10]}")
        try:
            target = suggested_logzip_path(self.repo_root, self._output_dir())
            self.destination.show_text(f"Destination: {target}")
        except Exception as exc:
            self.destination.show_text(f"Destination unavailable: {exc}")
        self.button.setEnabled(bool(names))

    def create(self) -> None:
        names = self._selected()
        def completed(result: Any) -> None:
            self.window.set_status(f"Created {result.zip_path.name} from {len(result.files)} loose log file(s)")
            self.window.notify(
                "LOGZIP created",
                f"Created:\n{result.zip_path}\n\nFiles: {len(result.files)}\nSource logs were not removed.",
            )
            self.refresh()

        self.window.run_task(
            "Creating verified LOGZIP…",
            lambda: create_chest_logzip(self.repo_root, names),
            completed,
            error_title="LOGZIP creation failed",
        )


class DiffResultDialog(FoundryPopupDialog):
    def __init__(self, parent: QWidget, title: str, text: str, summary: str) -> None:
        super().__init__(title, parent)
        self.resize(1120, 820)
        layout = self.content_layout
        layout.setContentsMargins(14, 14, 14, 14)
        heading = QLabel(summary)
        heading.setObjectName("sectionTitle")
        heading.setWordWrap(True)
        layout.addWidget(heading)
        hint = QLabel(
            "Unified text diff. Paste this directly into ChatGPT/Claude; binary changes are summarized by hash/size."
        )
        hint.setObjectName("muted")
        hint.setWordWrap(True)
        layout.addWidget(hint)
        self.text = QPlainTextEdit()
        self.text.setReadOnly(True)
        self.text.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        self.text.setPlainText(text)
        layout.addWidget(self.text, 1)
        buttons = QHBoxLayout()
        layout.addLayout(buttons)
        copy = QPushButton("Copy To Clipboard")
        copy.setObjectName("primaryButton")
        copy.clicked.connect(self.copy_all)
        close = QPushButton("Close")
        close.clicked.connect(self.accept)
        buttons.addStretch(1)
        buttons.addWidget(copy)
        buttons.addWidget(close)

    def copy_all(self) -> None:
        QApplication.clipboard().setText(self.text.toPlainText())
        self.text.selectAll()


class DiffTab(QWidget):
    def __init__(self, window: "GodzipFoundryWindow") -> None:
        super().__init__(window)
        self.window = window
        self.repo_root = window.repo_root
        self.current_zip: Path | None = None
        self._loaded = False
        self._zips: list[Path] = []
        self._build_ui()

    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(10)
        intro = Panel()
        il = QVBoxLayout(intro)
        il.setContentsMargins(14, 12, 14, 12)
        title = QLabel("GODZIP DIFF")
        title.setObjectName("sectionTitle")
        il.addWidget(title)
        desc = QLabel(
            "Compare the current repo against a chosen GODZIP baseline. Archived bytes win for files carried by the ZIP; "
            "manifest source HEAD + current non-ignored Git changes extend the comparison so later committed/new files are visible "
            "without treating every intentional GODZIP omission as an addition."
        )
        desc.setObjectName("muted")
        desc.setWordWrap(True)
        il.addWidget(desc)
        layout.addWidget(intro)

        chooser = Panel()
        cl = QVBoxLayout(chooser)
        cl.setContentsMargins(14, 12, 14, 12)
        row = QHBoxLayout()
        cl.addLayout(row)
        self.combo = QComboBox()
        self.combo.setMinimumWidth(500)
        self.combo.activated.connect(self._choose_index)
        row.addWidget(self.combo, 1)
        self.show_all = QCheckBox("Show all ZIPs")
        self.show_all.setToolTip("Normally only recognized SRPSS/GODZIP archives are listed.")
        self.show_all.toggled.connect(lambda *_: self.refresh(force=True))
        row.addWidget(self.show_all)
        refresh = QPushButton("↻")
        refresh.clicked.connect(lambda: self.refresh(force=True))
        row.addWidget(refresh)
        browse = QPushButton("Browse…")
        browse.clicked.connect(self.browse)
        row.addWidget(browse)
        self.selected = QLabel("No baseline selected")
        self.selected.setObjectName("faint")
        self.selected.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        cl.addWidget(self.selected)
        layout.addWidget(chooser)

        scope = Panel()
        sl = QVBoxLayout(scope)
        sl.setContentsMargins(14, 12, 14, 12)
        scope_title = QLabel("WHAT THE DIFF MEANS")
        scope_title.setObjectName("sectionTitle")
        sl.addWidget(scope_title)
        scope_text = QLabel(
            "It is not a GitHub web diff and it does not mutate anything. The chosen GODZIP is the baseline; the current local repo is the target. "
            "Git-ignored untracked files stay out. For a manifested baseline, its dirty archived bytes are preserved exactly."
        )
        scope_text.setObjectName("muted")
        scope_text.setWordWrap(True)
        sl.addWidget(scope_text)
        layout.addWidget(scope)
        layout.addStretch(1)

        footer = Panel()
        fl = QHBoxLayout(footer)
        fl.setContentsMargins(14, 12, 14, 12)
        self.summary = QLabel("Choose a GODZIP baseline.")
        self.summary.setObjectName("muted")
        self.button = QPushButton("Generate Diff")
        self.button.setObjectName("primaryButton")
        self.button.setEnabled(False)
        self.button.clicked.connect(self.generate)
        fl.addWidget(self.summary, 1)
        fl.addWidget(self.button)
        layout.addWidget(footer)

    def ensure_loaded(self) -> None:
        if not self._loaded:
            self.refresh()

    def refresh(self, *, force: bool = False) -> None:
        if self._loaded and not force:
            return
        self._zips = self.window.discover_zips(
            project_only=not self.show_all.isChecked(),
            force=force,
        )
        self.combo.blockSignals(True)
        try:
            self.combo.clear()
            self.combo.addItem("Choose a GODZIP baseline…")
            for path in self._zips:
                self.combo.addItem(f"{modified_stamp(path)}  —  {path.name}", str(path))
                self.combo.setItemData(self.combo.count() - 1, str(path), Qt.ItemDataRole.ToolTipRole)
            if not self._zips:
                self.combo.addItem("No matching ZIPs found")
        finally:
            self.combo.blockSignals(False)
        self._loaded = True

    def _choose_index(self, index: int) -> None:
        if index <= 0:
            return
        raw = self.combo.itemData(index)
        if raw:
            self.set_zip(Path(str(raw)))

    def set_zip(self, path: Path) -> None:
        self.current_zip = path.expanduser().resolve()
        self.selected.setText(f"Baseline: {self.current_zip} · modified {modified_stamp(self.current_zip)}")
        self.summary.setText("Ready to compare against the current local repo.")
        self.button.setEnabled(True)

    def browse(self) -> None:
        start = PERSONAL_GODZIP_DROP_DIR if os.name == "nt" and PERSONAL_GODZIP_DROP_DIR.is_dir() else self.repo_root.parent
        path, _ = QFileDialog.getOpenFileName(self, "Choose GODZIP baseline", str(start), "ZIP archives (*.zip);;All files (*)")
        if path:
            self.set_zip(Path(path))

    def generate(self) -> None:
        current_zip = self.current_zip
        if current_zip is None:
            return

        def completed(result: Any) -> None:
            summary = (
                f"{result.changed_files} changed file(s) · {result.added} added · "
                f"{result.modified} modified · {result.deleted} deleted · {result.binary} binary"
            )
            self.summary.setText(summary)
            dialog = DiffResultDialog(self, f"GODZIP DIFF — {current_zip.name}", result.text, summary)
            self.window._track_dialog(dialog)
            self.window.set_status(f"Generated DIFF against {current_zip.name}: {summary}")

        self.window.run_task(
            f"Diffing current repo against {current_zip.name}…",
            lambda: generate_godzip_diff(self.repo_root, current_zip),
            completed,
            error_title="GODZIP DIFF failed",
            read_only=True,
        )


class PushTab(QWidget):
    def __init__(self, window: "GodzipFoundryWindow") -> None:
        super().__init__(window)
        self.window = window
        self.repo_root = window.repo_root
        self._build_ui()

    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(10)
        intro = Panel()
        il = QVBoxLayout(intro)
        il.setContentsMargins(14, 12, 14, 12)
        title = QLabel("COMMIT / PUSH")
        title.setObjectName("sectionTitle")
        il.addWidget(title)
        desc = QLabel(
            "Commit stages every Git-visible worktree change shown below (git add -A). COMMIT & PUSH pushes only after a successful commit. "
            "No force-push, merge or rebase path exists here."
        )
        desc.setObjectName("muted")
        desc.setWordWrap(True)
        il.addWidget(desc)
        layout.addWidget(intro)
        row = QHBoxLayout()
        layout.addLayout(row)
        refresh = QPushButton("Refresh")
        refresh.clicked.connect(self.refresh)
        row.addWidget(refresh)
        row.addStretch(1)
        self.tree = QTreeWidget()
        self.tree.setHeaderLabels(["Git path", "State", "Index", "Worktree"])
        self.tree.setRootIsDecorated(False)
        self.tree.setAlternatingRowColors(True)
        self.tree.header().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        for col in range(1, 4):
            self.tree.header().setSectionResizeMode(col, QHeaderView.ResizeMode.Interactive)
        self.tree.setColumnWidth(1, 110)
        self.tree.setColumnWidth(2, 82)
        self.tree.setColumnWidth(3, 92)
        layout.addWidget(self.tree, 1)
        box = Panel()
        bl = QVBoxLayout(box)
        bl.setContentsMargins(14, 12, 14, 12)
        self.summary = QLabel()
        self.summary.setObjectName("muted")
        bl.addWidget(self.summary)
        msgrow = QHBoxLayout()
        bl.addLayout(msgrow)
        settings = _load_local_settings(self.repo_root)
        self.message = QLineEdit(str(settings.get("git_commit_message", "")))
        self.message.setPlaceholderText("Commit message…")
        self.message.editingFinished.connect(self.persist_message)
        msgrow.addWidget(QLabel("Message"))
        msgrow.addWidget(self.message, 1)
        buttons = QHBoxLayout()
        bl.addLayout(buttons)
        self.commit_button = QPushButton("Commit")
        self.commit_push_button = QPushButton("Commit && Push")
        self.commit_push_button.setObjectName("primaryButton")
        self.push_button = QPushButton("Push Existing Commits")
        self.commit_button.clicked.connect(lambda: self.commit(push=False))
        self.commit_push_button.clicked.connect(lambda: self.commit(push=True))
        self.push_button.clicked.connect(self.push)
        buttons.addStretch(1)
        buttons.addWidget(self.commit_button)
        buttons.addWidget(self.push_button)
        buttons.addWidget(self.commit_push_button)
        layout.addWidget(box)

    def persist_message(self) -> None:
        _save_local_setting(self.repo_root, "git_commit_message", self.message.text())

    def refresh(self) -> None:
        try:
            changes = git_changes(self.repo_root)
            full_head, branch = git_identity(self.repo_root)
            self.tree.setUpdatesEnabled(False)
            try:
                self.tree.clear()
                for change in changes:
                    item = QTreeWidgetItem([
                        change.path,
                        change.status,
                        "staged" if change.staged else "—",
                        "new" if change.untracked else ("modified" if change.unstaged else "—"),
                    ])
                    self.tree.addTopLevelItem(item)
            finally:
                self.tree.setUpdatesEnabled(True)
            self.summary.setText(
                f"{len(changes)} current Git change(s) · branch {branch} · HEAD {full_head[:10]}"
            )
            self.commit_button.setEnabled(bool(changes))
            self.commit_push_button.setEnabled(bool(changes))
            self.window.refresh_repo_header(identity=(full_head, branch), dirty=bool(changes))
        except Exception as exc:
            self.window.show_error("Git change scan failed", exc)

    def commit(self, *, push: bool) -> None:
        message = self.message.text().strip()
        if not message:
            self.window.notify("Commit message required", "Enter a commit message first.", danger=True)
            return
        self.persist_message()
        lines = []
        for index in range(self.tree.topLevelItemCount()):
            item = self.tree.topLevelItem(index)
            lines.append(f"{item.text(1):8} {item.text(0)}")
        warning = (
            "This will stage and commit EVERY Git-visible change listed below"
            + (" and then push the resulting commit if commit succeeds." if push else ".")
        )
        self.window.confirm_file_list(
            "Confirm commit",
            warning,
            lines,
            lambda: self._commit_now(message, push),
        )

    def _commit_now(self, message: str, push: bool) -> None:
        def worker() -> tuple[str, str]:
            head = git_commit_all(self.repo_root, message)
            pushed = git_push_current(self.repo_root) if push else ""
            return head, pushed

        def completed(result: tuple[str, str]) -> None:
            head, pushed = result
            detail = f"Committed {head[:10]}."
            if push:
                detail += "\n\nPush complete."
                if pushed:
                    detail += f"\n{pushed}"
            self.window.notify("Git operation complete", detail)
            self.persist_message()
            self.refresh()
            self.window.create_tab.mark_stale()

        self.window.run_task(
            "Committing Git changes" + (" and pushing…" if push else "…"),
            worker,
            completed,
            error_title="Commit/push failed",
        )

    def push(self) -> None:
        branch = git_branch(self.repo_root)
        head = git_head(self.repo_root)[:10]
        self.window.confirm(
            "Push current branch?",
            f"Push branch {branch} at HEAD {head}?\n\nNo force-push is permitted.",
            self._push_now,
            confirm_text="Push",
            danger=True,
        )

    def _push_now(self) -> None:
        def completed(detail: str) -> None:
            self.window.notify("Push complete", detail or "Push completed successfully.")
            self.window.refresh_repo_header()

        self.window.run_task(
            "Pushing current branch…",
            lambda: git_push_current(self.repo_root),
            completed,
            error_title="Push failed",
        )



class PullTab(QWidget):
    """Fetch/inspect lazily. Full PULL is strict ff-only; partial is worktree sync."""

    def __init__(self, window: "GodzipFoundryWindow") -> None:
        super().__init__(window)
        self.window = window
        self.repo_root = window.repo_root
        self.inspection: PullInspection | None = None
        self.loaded_once = False
        self._build_ui()

    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(10)
        intro = Panel()
        il = QVBoxLayout(intro)
        il.setContentsMargins(14, 12, 14, 12)
        title = QLabel("PULL — REVIEW BEFORE MUTATION")
        title.setObjectName("sectionTitle")
        il.addWidget(title)
        desc = QLabel(
            "Nothing is fetched until this tab is opened/refreshed. Full PULL only fast-forwards a CLEAN worktree. "
            "SELECTIVE SYNC copies checked remote file states without advancing HEAD and backs overwritten local files into /deleteme."
        )
        desc.setObjectName("muted")
        desc.setWordWrap(True)
        il.addWidget(desc)
        layout.addWidget(intro)
        row = QHBoxLayout()
        layout.addLayout(row)
        refresh = QPushButton("Fetch / Refresh")
        refresh.setObjectName("primaryButton")
        refresh.clicked.connect(self.refresh)
        all_b = QPushButton("All")
        none_b = QPushButton("None")
        all_b.clicked.connect(lambda: self.tree.set_leaf_checks(lambda _p: True))
        none_b.clicked.connect(lambda: self.tree.set_leaf_checks(lambda _p: False))
        row.addWidget(refresh)
        row.addWidget(all_b)
        row.addWidget(none_b)
        row.addStretch(1)
        self.banner = RelationBanner()
        self.banner.set_relation("unknown", "Not fetched yet.")
        layout.addWidget(self.banner)
        self.tree = CheckPathTree(["Incoming path", "Remote", "Local"])
        self.tree.itemChanged.connect(lambda *_: self._update())
        layout.addWidget(self.tree, 1)
        footer = Panel()
        fl = QVBoxLayout(footer)
        fl.setContentsMargins(14, 12, 14, 12)
        self.warning = QLabel(
            "FULL PULL will not run on dirty/diverged worktrees. SELECTIVE SYNC intentionally leaves local HEAD unchanged."
        )
        self.warning.setObjectName("warningText")
        self.warning.setWordWrap(True)
        fl.addWidget(self.warning)
        line = QHBoxLayout()
        fl.addLayout(line)
        self.summary = QLabel("No remote inspection yet.")
        self.summary.setObjectName("muted")
        self.sync_button = QPushButton("Selective Sync Checked")
        self.sync_button.setObjectName("dangerButton")
        self.pull_button = QPushButton("Pull All (FF-Only)")
        self.pull_button.setObjectName("primaryButton")
        self.readme_button = QPushButton("Pull README")
        self.sync_button.clicked.connect(self.selective_sync)
        self.pull_button.clicked.connect(self.pull_all)
        self.readme_button.clicked.connect(self.pull_readme_now)
        line.addWidget(self.summary, 1)
        line.addWidget(self.readme_button)
        line.addWidget(self.sync_button)
        line.addWidget(self.pull_button)
        layout.addWidget(footer)
        self.sync_button.setEnabled(False)
        self.pull_button.setEnabled(False)

    def ensure_loaded(self) -> None:
        if not self.loaded_once:
            self.refresh()

    def refresh(self, *, on_loaded: Callable[[], None] | None = None) -> None:
        def completed(inspection: PullInspection) -> None:
            self.inspection = inspection
            self.loaded_once = True
            relation_ui = {
                "same": "same",
                "behind": "newer",
                "ahead": "same",
                "diverged": "older",
            }.get(inspection.relation, "unknown")
            self.banner.set_relation(relation_ui, inspection.relation_detail)
            with self.tree.bulk_update():
                self.tree.clear()
                for entry in inspection.files:
                    local = "LOCAL DIRTY" if entry.local_dirty else "clean"
                    self.tree.add_path(
                        entry.path,
                        [entry.path, entry.status, local],
                        checked=True,
                        payload=entry,
                    )
                self.tree.collapseAll()
            self._update()
            self.window.set_status(
                f"Remote inspection: {inspection.remote_ref} {inspection.remote_head[:10]} · {len(inspection.files)} incoming path(s)"
            )
            if on_loaded is not None:
                on_loaded()

        self.window.run_task(
            "Fetching remote and inspecting incoming changes…",
            lambda: inspect_pull(self.repo_root, fetch=True),
            completed,
            error_title="PULL inspection failed",
        )


    def _update(self) -> None:
        inspection = self.inspection
        if inspection is None:
            self.summary.setText("No valid remote inspection.")
            self.sync_button.setEnabled(False)
            self.pull_button.setEnabled(False)
            return
        selected = self.tree.checked_paths()
        conflicts = sum(1 for item in inspection.files if item.path in selected and item.local_dirty)
        self.summary.setText(
            f"{len(inspection.files)} incoming · {len(selected)} selected"
            + (f" · {conflicts} overlap local edits" if conflicts else "")
            + (" · WORKTREE DIRTY" if inspection.worktree_dirty else " · worktree clean")
        )
        self.sync_button.setEnabled(bool(selected) and inspection.relation in {"behind", "diverged"})
        self.pull_button.setEnabled(
            inspection.relation == "behind" and not inspection.worktree_dirty and bool(inspection.files)
        )

    def _confirmation_lines(self, entries: list) -> list[str]:
        lines: list[str] = []
        for item in entries:
            local = " [LOCAL DIRTY]" if item.local_dirty else ""
            lines.append(f"{item.status:6} {item.display_path}{local}")
        return lines

    def pull_all(self) -> None:
        inspection = self.inspection
        if inspection is None:
            return
        self.window.confirm_file_list(
            "Confirm full pull",
            "MAJOR WARNING: this will advance local HEAD and replace/delete tracked files exactly as listed. "
            "The operation is strict fast-forward only and requires a clean worktree.",
            self._confirmation_lines(inspection.files),
            lambda: self._pull_all_now(inspection),
        )

    def _pull_all_now(self, inspection: PullInspection) -> None:
        def completed(detail: str) -> None:
            self.window.notify("Pull complete", detail or "Fast-forward pull completed.")
            self.window.refresh_repo_header()
            self.refresh(on_loaded=self.window.create_tab.mark_stale)

        self.window.run_task(
            "Applying reviewed fast-forward pull…",
            lambda: git_pull_ff_only(self.repo_root, inspection),
            completed,
            error_title="Pull failed",
        )

    def pull_readme_now(self) -> None:
        """One press, no prompt: the core fast-forwards when it can, else copies only README.md from origin."""

        def completed(message: str) -> None:
            self.window.refresh_repo_header()
            self.refresh(
                on_loaded=lambda: (self.window.create_tab.mark_stale(), self.window.set_status(message))
            )
            self.window.set_status(message)

        self.window.run_task(
            "Pulling README…",
            lambda: pull_readme(self.repo_root),
            completed,
            error_title="Pull README failed",
        )

    def selective_sync(self) -> None:
        inspection = self.inspection
        if inspection is None:
            return
        selected = self.tree.checked_paths()
        chosen = [item for item in inspection.files if item.path in selected]
        self.window.confirm_file_list(
            "Confirm selective remote sync",
            "MAJOR WARNING: this does NOT advance HEAD. Checked remote states are copied into the working tree, "
            "remote deletions/rename sources are removed, and overwritten local files are backed up under /deleteme first.",
            self._confirmation_lines(chosen),
            lambda: self._selective_sync_now(inspection, selected),
        )

    def _selective_sync_now(self, inspection: PullInspection, selected: list[str]) -> None:
        def completed(result: Any) -> None:
            detail = (
                f"Written: {result.written}\n"
                f"Removed/renamed-away: {result.deleted}\n"
                f"HEAD unchanged: {git_head(self.repo_root)[:10]}"
            )
            if result.backup_dir:
                detail += f"\n\nRollback backup:\n{result.backup_dir}"
            self.window.notify("Selective sync complete", detail)
            self.window.refresh_repo_header()
            self.refresh(on_loaded=self.window.create_tab.mark_stale)

        self.window.run_task(
            "Synchronizing selected remote file states…",
            lambda: selective_sync_from_remote(self.repo_root, inspection, selected),
            completed,
            error_title="Selective sync failed",
        )



class RunTab(QWidget):
    """Repo-local SRPSS launcher with remembered diagnostic flag profiles."""

    runWaitFinished = Signal(object)

    def __init__(self, window: "GodzipFoundryWindow") -> None:
        super().__init__(window)
        self.window = window
        self.repo_root = window.repo_root
        self.flag_checks: dict[str, QCheckBox] = {}
        self._flags: tuple[str, ...] = ()
        self._building = False
        self._auto_logzip_process: subprocess.Popen | None = None
        self._auto_logzip_wait_thread: threading.Thread | None = None
        self._auto_logzip_generation = 0
        self._auto_logzip_open_folder_on_completion = False
        self._auto_logzip_linux = False
        self._loaded_once = False
        self.runWaitFinished.connect(self._run_wait_finished)
        self._build_ui()
        # CLI discovery imports/parses the repo entrypoint and is pointless until
        # RUN is actually opened.  Keep startup on the cheap UI-only path.
        self.launch_button.setEnabled(False)
        self.run_status.setText("Open RUN to discover the repo CLI flags.")

    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(10)

        flags_panel = Panel()
        fl = QVBoxLayout(flags_panel)
        fl.setContentsMargins(14, 12, 14, 12)
        row = QHBoxLayout()
        fl.addLayout(row)
        entry = QLabel("Start")
        entry.setToolTip("The repo's own entry points, through its .venv Python, in a console of their own.")
        row.addWidget(entry)
        self.entrypoint_combo = QComboBox()
        self.entrypoint_combo.addItems(list(RUN_ENTRYPOINTS))
        self.entrypoint_combo.currentTextChanged.connect(self._selection_changed)
        row.addWidget(self.entrypoint_combo)
        self.python_label = ElidedLabel(elide=Qt.TextElideMode.ElideMiddle)
        self.python_label.setObjectName("faint")
        row.addWidget(self.python_label, 1)
        self.linux_toggle = QPushButton("Linux")
        self.linux_toggle.setCheckable(True)
        self.linux_toggle.setToolTip(
            "On: RUN goes through WSL2 Debian (wsl.exe): the checkout at /mnt/<drive>/..., its .venv-linux, Mesa's "
            "d3d12 GPU route, logs in logs/linux; the automatic LOGZIP is named Linux_logs<HEAD>.zip. "
            "Each RUN first unlocks the Debian login keyring (created on first use) with a password sealed to "
            "your Windows login, so saved credentials work. "
            "Off: the Windows .venv."
        )
        self.linux_toggle.toggled.connect(self._linux_toggled)
        row.addWidget(self.linux_toggle)
        refresh = QPushButton("Refresh Flags")
        refresh.setToolTip("Read main.py's switches again, and the choices of the last run.")
        refresh.clicked.connect(self.refresh_flags)
        row.addWidget(refresh)
        heading = QHBoxLayout()
        fl.addLayout(heading)
        label = QLabel("RUNTIME / DIAGNOSTIC FLAGS")
        label.setObjectName("sectionTitle")
        heading.addWidget(label)
        heading.addStretch(1)
        for text, handler in (
            ("Diagnostic Default", self.select_default),
            ("All", self.select_all),
            ("None", self.select_none),
        ):
            button = QPushButton(text)
            button.clicked.connect(handler)
            heading.addWidget(button)
        # Every flag keeps its own height at every window size: what does not fit is scrolled to, and the command with
        # its RUN button stays in sight under it.
        self.flags_area, flags_column = scrolling_page(flags_panel)
        self.flags_host = WrapGrid(300, columns=4, spacing=(18, 9))
        flags_column.setContentsMargins(0, 4, 8, 4)
        flags_column.addWidget(self.flags_host)
        flags_column.addStretch(1)
        fl.addWidget(self.flags_area, 1)
        layout.addWidget(flags_panel, 1)

        command_panel = Panel()
        cp = QVBoxLayout(command_panel)
        cp.setContentsMargins(14, 12, 14, 12)
        preview_row = QHBoxLayout()
        cp.addLayout(preview_row)
        self.command_preview = QLineEdit()
        self.command_preview.setObjectName("commandLine")
        self.command_preview.setReadOnly(True)
        self.command_preview.setToolTip("Exactly what RUN starts")
        preview_row.addWidget(self.command_preview, 1)
        copy = QPushButton("Copy")
        copy.setToolTip("Copy this command")
        copy.clicked.connect(lambda: self.window.copy_text(self.command_preview.text(), "The run command"))
        preview_row.addWidget(copy)
        bottom = QHBoxLayout()
        bottom.setSpacing(18)
        cp.addLayout(bottom)
        self.keep_console = QCheckBox("Keep the console open")
        self.keep_console.setToolTip(
            "Off (default): the dedicated console closes naturally with Python. "
            "On: launch through cmd /k so the console remains for inspection."
        )
        self.keep_console.toggled.connect(self._keep_console_toggled)
        bottom.addWidget(self.keep_console)
        self.auto_logzip = QCheckBox("LogZIP after the run")
        self.auto_logzip.setToolTip(
            "After the launched SRPSS Python process has fully exited, bundle all direct loose /logs files "
            "to repo/logs/evidence_chest, keeping at most five archives per Git HEAD. "
            "Uses process.wait(); no polling or timer. "
            "Mutually exclusive with keeping the console open so session completion stays exact."
        )
        self.auto_logzip.toggled.connect(self._auto_logzip_toggled)
        bottom.addWidget(self.auto_logzip)
        self.open_logzip_folder = QCheckBox("Then open its folder")
        self.open_logzip_folder.setToolTip(
            "After an automatic LOGZIP has been created and verified, open its "
            "logs/evidence_chest destination in the system file manager. "
            "This only applies when automatic LOGZIP is enabled and succeeds."
        )
        bottom.addWidget(self.open_logzip_folder)
        bottom.addStretch(1)
        logs = QPushButton("Open Logs")
        logs.setToolTip("Open the repo's logs folder")
        logs.clicked.connect(self._open_logs)
        bottom.addWidget(logs)
        self.launch_button = QPushButton("RUN")
        self.launch_button.setMinimumWidth(150)
        self.launch_button.setObjectName("runButton")
        self.launch_button.clicked.connect(self.launch)
        bottom.addWidget(self.launch_button)
        self.run_status = QLabel()
        self.run_status.setObjectName("muted")
        self.run_status.setWordWrap(True)
        cp.addWidget(self.run_status)
        layout.addWidget(command_panel)

    def _open_logs(self) -> None:
        logs = self.repo_root.joinpath(*(("logs", "linux") if self.linux_toggle.isChecked() else ("logs",)))
        self.window.open_folder(logs, label="logs folder")

    def ensure_loaded(self) -> None:
        if not self._loaded_once:
            self.refresh_flags()

    def _clear_flag_widgets(self) -> None:
        self.flags_host.clear()
        self.flag_checks.clear()

    def refresh_flags(self) -> None:
        self._building = True
        try:
            self._flags = tuple(discover_run_flags(self.repo_root))
            settings = _load_local_settings(self.repo_root)
            remembered_entrypoint = str(settings.get("run_entrypoint", "main.py"))
            if remembered_entrypoint not in RUN_ENTRYPOINTS:
                remembered_entrypoint = "main.py"
            self.entrypoint_combo.setCurrentText(remembered_entrypoint)

            remembered = settings.get("run_flags")
            if isinstance(remembered, list):
                selected = {str(flag) for flag in remembered if str(flag) in self._flags}
            else:
                selected = {flag for flag in RUN_DEFAULT_FLAGS if flag in self._flags}

            self._clear_flag_widgets()
            for flag in self._flags:
                item = FlagItem(flag, run_flag_description(flag))
                item.check.setChecked(flag in selected)
                item.check.stateChanged.connect(self._selection_changed)
                self.flag_checks[flag] = item.check
                self.flags_host.add(item)

            self.linux_toggle.setChecked(bool(settings.get("run_linux", False)))
            auto_logzip = bool(settings.get("run_auto_logzip_after_exit", False))
            self.open_logzip_folder.setChecked(bool(settings.get("run_open_logzip_folder_after_zip", False)))
            self.auto_logzip.setChecked(auto_logzip)
            self.open_logzip_folder.setEnabled(auto_logzip and self._auto_logzip_process is None)
            self.keep_console.setChecked(
                bool(settings.get("run_keep_console_open", False)) and not auto_logzip
            )
            self._show_python()
        except Exception as exc:
            self._flags = ()
            self._clear_flag_widgets()
            self.run_status.setText(str(exc))
        finally:
            self._building = False
            self._loaded_once = True
        self._update_preview()

    def selected_flags(self) -> list[str]:
        return [flag for flag in self._flags if self.flag_checks.get(flag) and self.flag_checks[flag].isChecked()]

    def select_default(self) -> None:
        wanted = set(RUN_DEFAULT_FLAGS)
        for flag, check in self.flag_checks.items():
            check.setChecked(flag in wanted)
        self._update_preview()

    def select_all(self) -> None:
        for flag, check in self.flag_checks.items():
            if flag not in RUN_DISPLAY_FLAGS:
                check.setChecked(True)
        self._update_preview()

    def select_none(self) -> None:
        for check in self.flag_checks.values():
            check.setChecked(False)
        self._update_preview()

    def _selection_changed(self, *_args) -> None:
        if not self._building:
            self._update_preview()

    def _show_python(self) -> None:
        if self.linux_toggle.isChecked():
            self.python_label.show_text(f"WSL {WSL_DISTRO}: {wsl_path(self.repo_root)}/{LINUX_VENV_DIR}/bin/python")
        else:
            self.python_label.show_text(str(repo_venv_python(self.repo_root)))

    def _linux_toggled(self, _checked: bool) -> None:
        if not self._building:
            self._show_python()
        self._selection_changed()

    def _keep_console_toggled(self, checked: bool) -> None:
        if checked and self.auto_logzip.isChecked():
            self.auto_logzip.setChecked(False)
        self._selection_changed()

    def _auto_logzip_toggled(self, checked: bool) -> None:
        if checked and self.keep_console.isChecked():
            self.keep_console.setChecked(False)
        self.open_logzip_folder.setEnabled(checked and self._auto_logzip_process is None)
        self._selection_changed()

    def _display_command(self) -> str:
        entrypoint = self.entrypoint_combo.currentText() or "main.py"
        flags = self.selected_flags()
        if self.linux_toggle.isChecked():
            try:
                return subprocess.list2cmdline(list(build_linux_run_command(self.repo_root, entrypoint, flags)))
            except Exception:
                pass  # _update_preview shows why it cannot run; preview the Windows form meanwhile
        if os.name == "nt":
            parts = [r".\.venv\Scripts\python.exe", rf".\{entrypoint}", *flags]
        else:
            parts = ["./.venv/bin/python", f"./{entrypoint}", *flags]
        return subprocess.list2cmdline(parts) if os.name == "nt" else " ".join(parts)

    def _update_preview(self) -> None:
        self.command_preview.setText(self._display_command())
        self.command_preview.setCursorPosition(0)                 # a long command shows its beginning
        try:
            build_run_command(
                self.repo_root,
                self.entrypoint_combo.currentText() or "main.py",
                self.selected_flags(),
                linux=self.linux_toggle.isChecked(),
            )
            self.launch_button.setEnabled(True)
            self.run_status.setText(
                ("Ready (WSL2 Debian, GPU d3d12) — " if self.linux_toggle.isChecked() else "Ready — ")
                + "launches in a dedicated console" +
                (" that stays open after exit." if self.keep_console.isChecked() else " that closes when SRPSS exits.")
                + (" LOGZIP will be created after SRPSS exits." if self.auto_logzip.isChecked() else "")
                + (" Its folder will open when ready." if self.auto_logzip.isChecked()
                   and self.open_logzip_folder.isChecked() else "")
            )
        except Exception as exc:
            self.launch_button.setEnabled(False)
            self.run_status.setText(str(exc))

    def launch(self) -> None:
        entrypoint = self.entrypoint_combo.currentText() or "main.py"
        flags = self.selected_flags()
        keep_open = self.keep_console.isChecked()
        auto_logzip = self.auto_logzip.isChecked()
        open_folder_after_zip = auto_logzip and self.open_logzip_folder.isChecked()
        linux = self.linux_toggle.isChecked()
        try:
            process = launch_run_command(
                self.repo_root,
                entrypoint,
                flags,
                keep_console_open=keep_open,
                linux=linux,
            )
            _save_local_setting(self.repo_root, "run_linux", linux)
            _save_local_setting(self.repo_root, "run_entrypoint", entrypoint)
            _save_local_setting(self.repo_root, "run_flags", flags)
            _save_local_setting(self.repo_root, "run_keep_console_open", keep_open)
            _save_local_setting(self.repo_root, "run_auto_logzip_after_exit", auto_logzip)
            _save_local_setting(self.repo_root, "run_open_logzip_folder_after_zip", self.open_logzip_folder.isChecked())
            self.window.set_status(
                f"Launched {entrypoint} as PID {process.pid} with {len(flags)} flag(s)"
            )
            self.run_status.setText(
                f"Running as PID {process.pid}. "
                + ("Console will remain open after exit." if keep_open else "Console will close automatically when SRPSS exits.")
                + (" LOGZIP will be created only after the SRPSS process exits." if auto_logzip else "")
            )
            if auto_logzip:
                self._start_auto_logzip_wait(process, open_folder_after_zip=open_folder_after_zip, linux=linux)
        except Exception as exc:
            self.window.show_error("RUN launch failed", exc)

    def _start_auto_logzip_wait(
        self, process: subprocess.Popen, *, open_folder_after_zip: bool, linux: bool = False,
    ) -> None:
        """Wait off the UI thread for the actual SRPSS process, without polling.

        The watcher is deliberately daemon-owned by Foundry. Closing Foundry may
        abandon a pending automatic LOGZIP, but must never keep Python alive just
        to wait for an externally launched SRPSS process.
        """

        self._auto_logzip_generation += 1
        generation = self._auto_logzip_generation
        self._auto_logzip_process = process
        self._auto_logzip_open_folder_on_completion = open_folder_after_zip
        self._auto_logzip_linux = linux
        self.launch_button.setEnabled(False)
        self.linux_toggle.setEnabled(False)
        self.auto_logzip.setEnabled(False)
        self.open_logzip_folder.setEnabled(False)
        self.keep_console.setEnabled(False)

        def wait_for_exit() -> None:
            try:
                status, detail = "ok", int(process.wait())
            except Exception as exc:  # pragma: no cover - OS/process failure path
                status, detail = "error", str(exc)
            try:
                self.runWaitFinished.emit((generation, status, detail))
            except RuntimeError:
                # Foundry may have been destroyed while SRPSS was still running.
                pass

        self._auto_logzip_wait_thread = threading.Thread(
            target=wait_for_exit,
            name="GodzipFoundryRunWait",
            daemon=True,
        )
        self._auto_logzip_wait_thread.start()

    def has_pending_auto_logzip(self) -> bool:
        return self._auto_logzip_process is not None

    def abandon_auto_logzip_watch(self) -> None:
        """Detach the GUI from a pending auto-LOGZIP without touching SRPSS.

        Never join the waiter here: it is a daemon blocked only in process.wait().
        Advancing the generation makes any late completion signal inert while the
        Foundry window is closing or already gone.
        """

        if self._auto_logzip_process is None:
            return
        self._auto_logzip_generation += 1
        self._auto_logzip_process = None
        self._auto_logzip_wait_thread = None
        self._auto_logzip_open_folder_on_completion = False

    def _run_wait_finished(self, payload: object) -> None:
        if not isinstance(payload, tuple) or len(payload) != 3:
            generation, status, detail = -1, "error", "invalid wait result"
        else:
            generation, status, detail = payload
        if generation != self._auto_logzip_generation:
            return

        self._auto_logzip_process = None
        self._auto_logzip_wait_thread = None
        open_folder_after_zip = self._auto_logzip_open_folder_on_completion
        self._auto_logzip_open_folder_on_completion = False
        linux = self._auto_logzip_linux
        self._auto_logzip_linux = False
        self.linux_toggle.setEnabled(True)
        self.auto_logzip.setEnabled(True)
        self.open_logzip_folder.setEnabled(self.auto_logzip.isChecked())
        self.keep_console.setEnabled(True)

        if status != "ok":
            self._update_preview()
            self.window.show_error("RUN completion watch failed", detail)
            return

        logs = collect_log_files(self.repo_root, linux=linux)
        if not logs:
            message = (
                f"SRPSS exited with code {detail}; Auto-LOGZIP skipped because "
                + ("logs/linux" if linux else "/logs") + " has no direct loose files."
            )
            self.window.set_status(message)
            self.run_status.setText(message)
            self.window.logzip_tab.refresh()
            self._update_preview()
            return

        self._update_preview()

        def completed(result: Any) -> None:
            message = (
                f"SRPSS exited with code {detail}; created {result.zip_path.name} "
                f"from {len(result.files)} loose log file(s)."
            )
            self.window.set_status(message)
            self.run_status.setText(f"{message}\n{result.zip_path}")
            self.window.logzip_tab.refresh()
            if open_folder_after_zip:
                self.window.open_folder(result.zip_path.parent, label="automatic LOGZIP output folder")

        self.window.run_task(
            "SRPSS exited — creating automatic LOGZIP…",
            lambda: create_chest_logzip(self.repo_root, linux=linux),
            completed,
            error_title="Automatic LOGZIP creation failed",
        )


def _script_outcome_label(
    exit_code: int, detail: str, stopped: bool, transcript: Path | None,
) -> tuple[str, str]:
    """Give a conservative completion indicator from completed-run summaries."""
    if stopped:
        return "STOPPED", "stopped"
    if detail != "COMPLETED":
        return ("FAILED TO START" if detail == "FAILED TO START" else "CRASHED"), "failed"
    if exit_code == 0:
        return "PASSED", "passed"
    # Inspect only the bounded final transcript tail, once after process exit.
    # Distinguish a chunk/target failure count from the count of failed pytest
    # tests; a generic nonzero exit does not establish either number.
    if transcript is not None:
        try:
            with transcript.open("rb") as stream:
                stream.seek(0, 2)
                stream.seek(max(0, stream.tell() - 256 * 1024))
                tail = stream.read().decode("utf-8", errors="replace")
        except OSError:
            tail = ""
        tail = re.sub(r"\x1b\[[0-9;]*m", "", tail)
        # Whole-tree chunk runs conclude with a *chunk* summary, not an
        # aggregated pytest failure total. Never label the last chunk's
        # individual pytest count as the total failed tests.
        if re.search(r"(?m)^CHUNKED TEST SUMMARY\s*$", tail) and re.search(
            r"(?m)^\s*Result: SOME CHUNKS FAILED\s*$", tail
        ):
            summary = tail.rsplit("CHUNKED TEST SUMMARY", 1)[-1]
            failed_chunks = re.findall(r"(?m)^\s*Chunk\s+\d+:\s*(?:FAIL|TIMEOUT)\b", summary)
            if failed_chunks:
                count = len(failed_chunks)
                return f"{count} CHUNK{'S' if count != 1 else ''} FAILED", "failed"
        # Target-isolated profiles report failed targets, not failed tests.
        targets = re.findall(r"(?m)^\s*Targets failed:\s*(\d+)\s*$", tail)
        if targets and int(targets[-1]) > 0:
            count = int(targets[-1])
            return f"{count} TARGET{'S' if count != 1 else ''} FAILED", "failed"
        summaries = re.findall(
            r"(?im)^\s*(?:=+\s*)?(?:\d+\s+(?:passed|skipped|deselected|xfailed|xpassed|warnings?),?\s+)*"
            r"(\d+)\s+failed\b[^\r\n]*(?:\bin\s+\d|=+\s*$)",
            tail,
        )
        if summaries and int(summaries[-1]) > 0:
            return f"{int(summaries[-1])} FAILED", "failed"
    return f"FAILED (EXIT {exit_code})", "failed"


class CommandTab(QWidget):
    """Repo-root shell launcher; elevation is explicit because it triggers UAC."""

    stopWaitFinished = Signal(object)

    def __init__(self, window: "GodzipFoundryWindow") -> None:
        super().__init__(window)
        self.window = window
        self.repo_root = window.repo_root
        self._process: QProcess | None = None
        self._stop_process: subprocess.Popen | None = None
        self._stop_wait_thread: threading.Thread | None = None
        self._stop_generation = 0
        self._running = False
        self._run_dir: Path | None = None
        self._run_log = None
        self._run_output_bytes = 0
        self._run_truncated = False
        self._run_initial_logs: dict[str, tuple[int, int]] = {}
        self._finished_status = ""
        self._run_stopped = False
        self._run_final_logs: dict[str, tuple[int, int]] = {}
        self._cmd_section_settings = _load_local_settings(self.repo_root)
        self.stopWaitFinished.connect(self._tree_kill_finished)
        self._build_ui()

    def _section(self, layout: QVBoxLayout, key: str, title: str) -> QVBoxLayout:
        setting_key = f"cmd_section_{key}_open"
        opened = self._cmd_section_settings.get(setting_key, True)
        section = CollapsiblePanel(self.repo_root, key, title, initially_open=opened if isinstance(opened, bool) else True)
        layout.addWidget(section)
        return section.body

    def _build_ui(self) -> None:
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        scrolling, layout = scrolling_page(self)
        outer.addWidget(scrolling)

        self._page = scrolling
        panel_l = self._section(layout, "shells", "TERMINALS AT THE REPO")
        local = _load_local_settings(self.repo_root)
        shells = QHBoxLayout()
        panel_l.addLayout(shells)
        for label, kind in (("PowerShell", "powershell"), ("CMD", "cmd"), ("Bash", "bash")):
            button = QPushButton(label)
            button.setMinimumWidth(112)
            button.clicked.connect(lambda _checked=False, shell=kind: self._launch(shell))
            shells.addWidget(button)
        shells.addSpacing(8)
        self.admin = QCheckBox("As administrator")
        self.admin.setToolTip("Windows asks before it opens such a terminal.")
        self.admin.setChecked(bool(local.get("cmd_admin", False)))
        self.admin.toggled.connect(
            lambda checked: _save_local_setting(self.repo_root, "cmd_admin", bool(checked))
        )
        shells.addWidget(self.admin)
        shells.addStretch(1)
        explorer = QPushButton("Open Repo In Explorer")
        explorer.clicked.connect(lambda: self.window.open_folder(self.repo_root, label="repository"))
        shells.addWidget(explorer)
        copy_path = QPushButton("Copy Repo Path")
        copy_path.clicked.connect(self._copy_path)
        shells.addWidget(copy_path)

        self._build_script_runner(layout)
        layout.addStretch(1)

    def _build_script_runner(self, layout: QVBoxLayout) -> None:
        body = self._section(layout, "script", "RUN SCRIPT")
        note = QLabel(
            "Paste a PowerShell/CMD command, including a prompt or Markdown fence. "
            "RUN SCRIPT removes only unambiguous display formatting and shows the exact command in the editor. "
            "It runs only when clicked, with Foundry's current account privileges from this repository."
        )
        note.setWordWrap(True)
        note.setObjectName("muted")
        body.addWidget(note)
        self.script_input = QPlainTextEdit()
        self.script_input.setObjectName("cmdScriptInput")
        self.script_input.setPlaceholderText(
            "PS F:\\repo> python -m pytest tests\\test_custom_child_geometry.py -q; "
            "if ($LASTEXITCODE -eq 0) { python tests\\run_chunked.py --chunks 32 --jobs 3 --log }"
        )
        self.script_input.setFixedHeight(116)    # operator, 8 Dec: the CLI area slightly taller
        body.addWidget(self.script_input)
        options = QHBoxLayout()
        body.addLayout(options)
        options.addWidget(QLabel("SHELL"))
        self.script_shell = QComboBox()
        self.script_shell.addItem("Auto (PowerShell by default)", "auto")
        self.script_shell.addItem("PowerShell", "powershell")
        self.script_shell.addItem("CMD", "cmd")
        options.addWidget(self.script_shell)
        self.script_external = QCheckBox("External terminal (keep open)")
        self.script_external.setToolTip(
            "For interactive runs. Opens a persistent external window; captured copy/results ZIP "
            "are available only in the default captured mode."
        )
        self.script_external.toggled.connect(self._external_mode_changed)
        options.addWidget(self.script_external)
        options.addStretch(1)
        actions = QHBoxLayout()
        body.addLayout(actions)
        self.script_run_button = QPushButton("Run Script")
        self.script_run_button.setObjectName("primaryButton")
        self.script_run_button.clicked.connect(self._run_script)
        self.script_paste_button = QPushButton("Clear && Paste")
        self.script_paste_button.setToolTip("Replace the script editor with plain text from the clipboard; never executes it")
        self.script_paste_button.clicked.connect(self._clear_and_paste)
        self.script_suite_button = QPushButton("Run Chunked Suite")
        self.script_suite_button.setToolTip(
            CHUNKED_SUITE_COMMAND + "\nOne click: run the whole chunked suite in captured PowerShell. "
            "Replaces the editor contents with the exact command and uses the existing Stop Run/results flow."
        )
        self.script_suite_button.clicked.connect(self._run_chunked_suite)
        self.script_isolated_button = QPushButton("Run Isolated Suite")
        self.script_isolated_button.setToolTip(
            ISOLATED_SUITE_COMMAND + "\nDiagnostic only: one pytest process per test file. "
            "Much slower than normal balanced chunks; retries failures alone."
        )
        self.script_isolated_button.clicked.connect(self._run_isolated_suite)
        self.script_stop_button = QPushButton("Stop Run")
        self.script_stop_button.setEnabled(False)
        self.script_stop_button.clicked.connect(self._stop_run)
        self.script_result_badge = QLabel()
        self.script_result_badge.setObjectName("cmdRunOutcome")
        self.script_result_badge.hide()
        actions.addWidget(self.script_run_button)
        actions.addWidget(self.script_paste_button)
        actions.addWidget(self.script_suite_button)
        actions.addWidget(self.script_isolated_button)
        actions.addWidget(self.script_stop_button)
        actions.addWidget(self.script_result_badge)
        actions.addStretch(1)
        self.script_add_venv_button = QPushButton("Add Venv")
        self.script_add_venv_button.setToolTip(
            "Update bare Python and pytest commands in the editor to use this repository's .venv. "
            "Preserve existing venv paths, arguments and control flow; never execute automatically."
        )
        self.script_add_venv_button.clicked.connect(self._add_script_venv)
        self.script_regen_shaders_button = QPushButton("Shaders Regen")
        self.script_regen_shaders_button.setToolTip(
            "Replace the script editor with the repo-venv Qt shader regeneration and verification "
            "command, then run it through the usual captured script runner."
        )
        self.script_regen_shaders_button.clicked.connect(self._regenerate_shaders)
        actions.addWidget(self.script_add_venv_button)
        actions.addWidget(self.script_regen_shaders_button)
        self.script_status = QLabel("No script running")
        self.script_status.setObjectName("muted")
        self.script_status.setWordWrap(True)
        body.addWidget(self.script_status)

        results_body = self._section(layout, "results", "SCRIPT RESULTS")
        self.script_output = QPlainTextEdit()
        self.script_output.setObjectName("cmdScriptOutput")
        self.script_output.setReadOnly(True)
        self.script_output.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        self.script_output.document().setMaximumBlockCount(3000)
        self.script_output.setFixedHeight(176)
        self.script_output.setPlaceholderText("Captured terminal output appears here; the capped transcript is saved under .godzip_foundry/runs/.")
        results_body.addWidget(self.script_output)
        results = QHBoxLayout()
        results_body.addLayout(results)
        self.script_copy = QPushButton("Copy Results")
        self.script_copy.setEnabled(False)
        self.script_copy.clicked.connect(self._copy_results)
        self.script_show_results = QPushButton("Open Results")
        self.script_show_results.setEnabled(False)
        self.script_show_results.clicked.connect(self._show_results)
        self.script_zip = QPushButton("Zip Run + New Logs")
        self.script_zip.setToolTip(
            "ZIP this captured run's transcript, changed loose /logs files and "
            "new/changed isolated logs and per-batch logs from logs/pytest_chunked/. "
            "Native dumps are included while the 50 MB archive cap permits."
        )
        self.script_zip.setEnabled(False)
        self.script_zip.clicked.connect(self._zip_results)
        results.addWidget(self.script_copy)
        results.addWidget(self.script_show_results)
        results.addWidget(self.script_zip)
        hint = QLabel("Captured mode: exit code + scrollable output + Copy Results. ZIP includes transcript, changed loose logs, isolated test logs and run-scoped batch logs (50 MB cap). Review native dumps for secrets. Interactive commands: choose External terminal.")
        hint.setWordWrap(True)
        hint.setObjectName("faint")
        results_body.addWidget(hint)

    def _clear_and_paste(self) -> None:
        # A clipboard action never invokes the runner. Plain text only, no rich MIME.
        self.script_input.setPlainText(QApplication.clipboard().text())
        self.script_input.setFocus()

    def _add_script_venv(self) -> None:
        if self._running:
            return
        try:
            preview = normalize_script_paste(
                self.script_input.toPlainText(), shell=str(self.script_shell.currentData())
            )
            if preview.warnings:
                raise ScriptRunError("; ".join(preview.warnings))
            updated = add_repo_venv_to_script(preview.script, shell=preview.shell)
        except ScriptRunError as exc:
            self.script_status.setText(f"Add Venv: {exc}")
            return
        if updated == preview.script:
            self.script_status.setText("Add Venv: No bare Python commands needed updating")
        else:
            self.script_status.setText("Add Venv: Updated Python commands; review before running")
        self.script_input.setPlainText(updated)
        self.script_input.setFocus()

    def _regenerate_shaders(self) -> None:
        self.run_command(SHADER_REGEN_COMMAND)

    def _run_chunked_suite(self) -> None:
        self.run_command(CHUNKED_SUITE_COMMAND)

    def _run_isolated_suite(self) -> None:
        self.run_command(ISOLATED_SUITE_COMMAND)

    def run_command(self, command: str, *, start: bool = True) -> bool:
        """Put a ready command into the editor and run it there, captured (Stop Run and the outcome badge need that);
        ``start=False`` only fills it in, to be changed first. False while another script runs."""
        if self._running:
            return False
        self.script_input.setPlainText(command)
        self.script_shell.setCurrentIndex(self.script_shell.findData("powershell"))
        self.script_external.setChecked(False)
        if start:
            self._run_script()
        else:
            self.script_status.setText("Change what you need, then Run Script.")
            self.script_input.setFocus()
        return True

    def _set_run_outcome(self, text: str = "", outcome: str = "") -> None:
        self.script_result_badge.setText(text)
        self.script_result_badge.setProperty("outcome", outcome)
        self.script_result_badge.style().unpolish(self.script_result_badge)
        self.script_result_badge.style().polish(self.script_result_badge)
        self.script_result_badge.setVisible(bool(text))

    def _external_mode_changed(self, enabled: bool) -> None:
        if enabled:
            self.script_status.setText("External mode keeps a separate terminal open. Foundry cannot capture/copy its output or auto-ZIP its logs; use LOGZIP afterward.")
        elif not self._running:
            self.script_status.setText("Captured mode: results remain in this tab after the command exits")

    def _run_script(self) -> None:
        if self._running:
            return
        try:
            preview = normalize_script_paste(
                self.script_input.toPlainText(),
                shell=str(self.script_shell.currentData()),
            )
        except ScriptRunError as exc:
            self.script_status.setText(f"Cannot run script: {exc}")
            return
        if preview.warnings:
            self.script_status.setText("Check the selected shell before running: " + "; ".join(preview.warnings))
            return
        # Make the exact normalized command visible in the editor itself; no
        # review dialog or alternate command buffer is involved.
        if self.script_input.toPlainText() != preview.script:
            self.script_input.setPlainText(preview.script)
        self._set_run_outcome()
        try:
            self._start_script(preview.shell, preview.script, external=self.script_external.isChecked())
            self._page.ensureWidgetVisible(self.script_output)
        except Exception as exc:
            self.script_status.setText(f"Run Script failed: {exc}")
            self._set_run_outcome("FAILED TO START", "failed")

    def _start_script(self, shell: str, script: str, *, external: bool) -> None:
        import uuid
        run_root = self.repo_root / ".godzip_foundry" / "runs"
        run_dir = run_root / (datetime.now().strftime("%Y%m%d_%H%M%S") + "_" + uuid.uuid4().hex[:8])
        run_dir.mkdir(parents=True, exist_ok=False)
        extension = ".ps1" if shell == "powershell" else ".cmd"
        script_path = run_dir / ("script" + extension)
        if shell == "powershell":
            # Native external commands need an explicit exit-code propagation;
            # otherwise PowerShell -File can return zero after a false `if` gate.
            script_path.write_text(
                script + "\nif ($null -ne $LASTEXITCODE) { exit [int]$LASTEXITCODE }\n",
                encoding="utf-8-sig",
            )
        else:
            script_path.write_text(script + "\n", encoding="utf-8")
        (run_dir / "command.txt").write_text(
            f"SHELL: {shell}\nCWD: {self.repo_root}\n\n{script}\n",
            encoding="utf-8",
        )
        self._run_dir = run_dir
        self._run_initial_logs = snapshot_loose_logs(self.repo_root)
        self._run_final_logs = {}
        self._run_stopped = False
        self._finished_status = ""
        self.script_output.clear()
        self.script_copy.setEnabled(False)
        self.script_show_results.setEnabled(False)
        self.script_zip.setEnabled(False)
        if external:
            if os.name != "nt":
                raise ScriptRunError("Persistent external terminals currently require Windows")
            cmd = shutil.which("cmd.exe") or r"C:\Windows\System32\cmd.exe"
            if shell == "powershell":
                executable = shutil.which("pwsh.exe") or shutil.which("powershell.exe")
                if not executable:
                    raise ScriptRunError("PowerShell was not found on PATH")
                launch = subprocess.list2cmdline([
                    executable, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(script_path),
                ])
            else:
                launch = "call " + subprocess.list2cmdline([str(script_path)])
            launcher = run_dir / "keep_open.cmd"
            launcher.write_text(
                "@echo off\ncd /d " + subprocess.list2cmdline([str(self.repo_root)])
                + "\n" + launch + "\n"
                + "echo.\necho [GODZIP] Script finished. Terminal remains open.\n",
                encoding="utf-8",
            )
            subprocess.Popen([cmd, "/k", str(launcher)], cwd=str(self.repo_root), creationflags=subprocess.CREATE_NEW_CONSOLE)
            self.script_status.setText(f"External terminal launched from repo (completion not tracked). Run script: {script_path}")
            self._set_run_outcome("EXTERNAL", "external")
            self.window.set_status("External Run Script terminal launched; results stay in that window")
            return
        if shell == "powershell":
            executable = shutil.which("pwsh.exe") or shutil.which("powershell.exe") or shutil.which("pwsh")
            if not executable:
                raise ScriptRunError("PowerShell is not installed or not on PATH")
            args = ["-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(script_path)]
        else:
            executable = shutil.which("cmd.exe") or (r"C:\Windows\System32\cmd.exe" if os.name == "nt" else None)
            if not executable:
                raise ScriptRunError("CMD scripts can only run on Windows")
            args = ["/D", "/C", str(script_path)]
        self._run_log = (run_dir / "output.txt").open("wb")
        self._run_output_bytes = 0
        self._run_truncated = False
        process = QProcess(self)
        process.setWorkingDirectory(str(self.repo_root))
        process.setProcessChannelMode(QProcess.ProcessChannelMode.MergedChannels)
        process.readyReadStandardOutput.connect(self._read_script_output)
        process.finished.connect(self._script_finished)
        process.errorOccurred.connect(self._script_error)
        self._process = process
        self._running = True
        self.script_run_button.setEnabled(False)
        self.script_suite_button.setEnabled(False)
        self.script_isolated_button.setEnabled(False)
        self.script_add_venv_button.setEnabled(False)
        self.script_regen_shaders_button.setEnabled(False)
        self.script_stop_button.setEnabled(True)
        self.script_stop_button.setText("Stop Run")
        self.script_status.setText(f"Running {shell} in {self.repo_root}. Transcript: {run_dir / 'output.txt'}")
        process.start(str(executable), args)

    def _read_script_output(self) -> None:
        process = self._process
        if process is None:
            return
        data = bytes(process.readAllStandardOutput())
        if not data:
            return
        remaining = max(0, 32 * 1024 * 1024 - self._run_output_bytes)
        if self._run_log is not None and remaining:
            portion = data[:remaining]
            self._run_log.write(portion)
            self._run_output_bytes += len(portion)
        if len(data) > remaining and not self._run_truncated:
            self._run_truncated = True
            self.script_output.appendPlainText("[GODZIP] Full transcript reached 32 MB; later output is displayed but not saved.")
        # The widget retains only a bounded tail; high-volume terminal output
        # cannot accumulate unlimited QTextDocument blocks in Foundry.
        if len(data) > 64 * 1024:
            data = data[-64 * 1024:]
            self.script_output.appendPlainText("[GODZIP] High-volume output: showing the newest 64 KB of this update")
        self.script_output.appendPlainText(data.decode("utf-8", errors="replace").rstrip("\n"))

    def _script_error(self, error) -> None:
        process = self._process
        if process is not None and error == QProcess.ProcessError.FailedToStart and self._running:
            self._finish_script(-1, "FAILED TO START")

    def _script_finished(self, exit_code: int, status) -> None:
        if not self._running:
            return
        self._read_script_output()
        detail = "CRASHED" if status == QProcess.ExitStatus.CrashExit else "COMPLETED"
        self._finish_script(int(exit_code), detail)

    def _finish_script(self, exit_code: int, detail: str) -> None:
        if not self._running:
            return
        self._running = False
        if self._run_log is not None:
            self._run_log.close()
            self._run_log = None
        run_dir = self._run_dir
        if self._run_stopped:
            detail = "STOPPED BY USER"
        self._finished_status = f"{detail} · exit code {exit_code}"
        outcome, outcome_kind = _script_outcome_label(
            exit_code, detail, self._run_stopped, run_dir / "output.txt" if run_dir else None,
        )
        self._set_run_outcome(outcome, outcome_kind)
        self._run_final_logs = snapshot_loose_logs(self.repo_root)
        if run_dir is not None:
            (run_dir / "result.json").write_text(json.dumps({
                "status": detail, "exit_code": exit_code,
                "truncated": self._run_truncated,
                "captured_bytes": self._run_output_bytes,
            }, indent=2) + "\n", encoding="utf-8")
        self.script_status.setText(self._finished_status + (f" · {run_dir}" if run_dir else ""))
        self.window.set_status("Run Script: " + self._finished_status)
        self.script_run_button.setEnabled(True)
        self.script_suite_button.setEnabled(True)
        self.script_isolated_button.setEnabled(True)
        self.script_add_venv_button.setEnabled(True)
        self.script_regen_shaders_button.setEnabled(True)
        self.script_stop_button.setEnabled(False)
        self.script_copy.setEnabled(run_dir is not None)
        self.script_show_results.setEnabled(run_dir is not None)
        self.script_zip.setEnabled(run_dir is not None)
        if self._process is not None:
            self._process.deleteLater()
            self._process = None
        # A tree-kill helper should normally have exited before the captured host
        # reports finished. If not, retire it rather than leaving an unrelated
        # helper alive after the run has already ended.
        self._stop_generation += 1
        helper = self._stop_process
        self._stop_process = None
        self._stop_wait_thread = None
        if helper is not None and helper.poll() is None:
            try:
                helper.kill()
            except OSError:
                pass

    def _tree_kill_finished(self, payload: object) -> None:
        if not isinstance(payload, tuple) or len(payload) != 3:
            generation, returncode, error = -1, None, "invalid taskkill result"
        else:
            generation, returncode, error = payload
        if generation != self._stop_generation:
            return
        self._stop_process = None
        self._stop_wait_thread = None
        if not self._running or self._process is None:
            return
        if self._process.state() == QProcess.ProcessState.NotRunning:
            self.script_status.setText("Process tree stopped; finalizing captured run…")
            return

        # taskkill itself failed or returned before Qt observed the target exit.
        # Restore an explicit escape instead of disabling the only stop control.
        detail = error or f"taskkill exit code {returncode}"
        self.script_stop_button.setText("Kill Run")
        self.script_stop_button.setEnabled(True)
        self.script_status.setText(
            f"Process-tree stop did not finish the run ({detail}). Press KILL RUN to kill the captured host."
        )

    def _start_windows_tree_kill(self, pid: int) -> None:
        self._stop_generation += 1
        generation = self._stop_generation
        helper = subprocess.Popen(
            ["taskkill.exe", "/PID", str(pid), "/T", "/F"],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            creationflags=subprocess.CREATE_NO_WINDOW,
        )
        self._stop_process = helper

        def wait_for_tree_kill() -> None:
            error: str | None = None
            try:
                returncode = int(helper.wait(timeout=5.0))
            except subprocess.TimeoutExpired:
                error = "taskkill timed out after 5 seconds"
                try:
                    helper.kill()
                except OSError:
                    pass
                try:
                    returncode = int(helper.wait(timeout=1.0))
                except Exception:
                    returncode = -1
            except Exception as exc:  # pragma: no cover - OS/process failure path
                returncode = -1
                error = str(exc)
            try:
                self.stopWaitFinished.emit((generation, returncode, error))
            except RuntimeError:
                pass

        self._stop_wait_thread = threading.Thread(
            target=wait_for_tree_kill,
            name="GodzipFoundryTreeKillWait",
            daemon=True,
        )
        self._stop_wait_thread.start()

    def _stop_run(self) -> None:
        if self._process is None or not self._running:
            return
        if self._process.state() == QProcess.ProcessState.NotRunning:
            return
        self._run_stopped = True

        if self.script_stop_button.text() == "Kill Run":
            self._process.kill()
            self.script_stop_button.setEnabled(False)
            self.script_status.setText("Killing the captured run host…")
            return

        if os.name == "nt":
            # Terminating just the PowerShell host leaves pytest/chunk children
            # alive. Own taskkill /T /F and bound its wait so failure can never
            # leave Foundry with a permanently disabled STOP button.
            pid = int(self._process.processId())
            if pid > 0:
                try:
                    self._start_windows_tree_kill(pid)
                except OSError as exc:
                    self.script_stop_button.setText("Kill Run")
                    self.script_stop_button.setEnabled(True)
                    self.script_status.setText(
                        f"Could not start process-tree stop ({exc}). Press KILL RUN to kill the captured host."
                    )
                    return
                self.script_status.setText("Stopping the script and its subprocess tree…")
                self.script_stop_button.setEnabled(False)
                return

        self._process.terminate()
        self.script_stop_button.setText("Kill Run")
        self.script_status.setText("Stop requested. If the command does not exit, press Kill Run.")

    def has_active_capture(self) -> bool:
        return self._running

    def _result_text(self) -> str:
        if self._run_dir is None:
            return ""
        log = self._run_dir / "output.txt"
        if not log.is_file():
            return self._finished_status
        with log.open("rb") as stream:
            stream.seek(max(0, log.stat().st_size - 2 * 1024 * 1024))
            text = stream.read().decode("utf-8", errors="replace")
        return self._finished_status + "\nRUN: " + str(self._run_dir) + "\n" + text

    def _copy_results(self) -> None:
        if self._run_dir is None or self._running:
            return
        QApplication.clipboard().setText(self._result_text())
        self.window.set_status("Run results (up to last 2 MB) copied; full capped transcript remains saved")

    def _show_results(self) -> None:
        if self._run_dir is None or self._running:
            return
        dialog = QDialog(self)
        dialog.setWindowTitle("Run Script results")
        dialog.resize(900, 620)
        body = QVBoxLayout(dialog)
        body.addWidget(QLabel(self._finished_status + " · " + str(self._run_dir / "output.txt")))
        output = QPlainTextEdit(self._result_text())
        output.setReadOnly(True)
        output.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        body.addWidget(output, 1)
        buttons = QHBoxLayout()
        body.addLayout(buttons)
        copy = QPushButton("Copy Results")
        copy.clicked.connect(self._copy_results)
        close = QPushButton("Close")
        close.clicked.connect(dialog.accept)
        buttons.addWidget(copy)
        buttons.addStretch(1)
        buttons.addWidget(close)
        dialog.exec()

    def _zip_results(self) -> None:
        run_dir = self._run_dir
        if run_dir is None or self._running:
            return
        initial_logs = dict(self._run_initial_logs)
        final_logs = dict(self._run_final_logs)
        output_dir = self.window.logzip_tab._output_dir()
        def completed(result) -> None:
            path, included = result
            self.window.set_status(f"Run results ZIP: {path} ({len(included)} files)")
            self.script_status.setText(self._finished_status + f" · ZIP: {path}")
            self.window.logzip_tab.refresh()
        self.window.run_task(
            "Packaging transcript, isolated tests and run-scoped batch logs…",
            lambda: create_script_results_zip(
                self.repo_root, run_dir, initial_logs=initial_logs,
                final_logs=final_logs, output_dir=output_dir,
            ),
            completed,
            error_title="Run results ZIP failed",
        )

    def _copy_path(self) -> None:
        QApplication.clipboard().setText(str(self.repo_root))
        self.window.set_status("Repository path copied to clipboard")

    def _git_bash(self) -> str | None:
        if os.name != "nt":
            return shutil.which("bash")
        candidates: list[Path] = []
        for root_name in ("ProgramFiles", "ProgramFiles(x86)", "LocalAppData"):
            raw = os.environ.get(root_name)
            if not raw:
                continue
            base = Path(raw)
            if root_name == "LocalAppData":
                candidates.append(base / "Programs" / "Git" / "bin" / "bash.exe")
            else:
                candidates.append(base / "Git" / "bin" / "bash.exe")
        for candidate in candidates:
            if candidate.is_file():
                return str(candidate)
        resolved = shutil.which("bash.exe") or shutil.which("bash")
        return str(resolved) if resolved else None

    def _shell_spec(self, shell: str) -> tuple[str, list[str]]:
        root = str(self.repo_root)
        if shell == "powershell":
            executable = shutil.which("powershell.exe") or shutil.which("pwsh.exe") or shutil.which("pwsh")
            if not executable:
                raise GodzipError("PowerShell was not found on PATH")
            escaped = root.replace("'", "''")
            return str(executable), ["-NoExit", "-Command", f"Set-Location -LiteralPath '{escaped}'"]
        if shell == "cmd":
            executable = shutil.which("cmd.exe") or (r"C:\Windows\System32\cmd.exe" if os.name == "nt" else None)
            if not executable:
                raise GodzipError("cmd.exe is only available on Windows")
            return str(executable), ["/K", f'cd /d "{root}"']
        if shell == "bash":
            executable = self._git_bash()
            if not executable:
                raise GodzipError("Git Bash / bash was not found")
            return str(executable), ["-i"]
        raise GodzipError(f"Unknown shell request: {shell}")

    def _launch(self, shell: str) -> None:
        try:
            executable, args = self._shell_spec(shell)
            if self.admin.isChecked():
                if os.name != "nt":
                    raise GodzipError("Administrator launch is currently supported only on Windows")
                params = subprocess.list2cmdline(args)
                result = ctypes.windll.shell32.ShellExecuteW(
                    None,
                    "runas",
                    executable,
                    params,
                    str(self.repo_root),
                    1,
                )
                if int(result) <= 32:
                    raise GodzipError(f"Windows elevation launch failed with code {int(result)}")
            else:
                subprocess.Popen(args=[executable, *args], cwd=str(self.repo_root))
            self.window.set_status(
                f"Opened {shell.upper()} at repository root"
                + (" as Administrator" if self.admin.isChecked() else "")
            )
        except Exception as exc:
            self.window.show_error(f"Open {shell.upper()} failed", exc)


@dataclass(frozen=True)
class Launcher:
    """One card of the FOUNDRIES page: a tool of ``tools/`` started with the repo's own .venv Python.

    A tool with a window opens by itself. A ``check`` runs on the CMD page, where its answer can be read, copied and
    stopped. A ``form`` only fills that page's editor in: its command has something to choose first."""

    title: str
    about: str
    script: str
    arguments: tuple[str, ...] = ()
    needs_repo: bool = False
    kind: str = "window"
    then: str = ""

    def command(self) -> str:
        """The line as a person would type it in PowerShell, at the repo's root."""
        line = " ".join((r".\.venv\Scripts\python.exe", rf"tools\{self.script}", *self.arguments))
        return line + (" --repo ." if self.needs_repo else "") + self.then


#: The page, group by group. A tool belongs here when the operator starts it by hand.
LAUNCHERS: tuple[tuple[str, tuple[Launcher, ...]], ...] = (
    ("BUILD, DEFAULTS AND THEMES", (
        Launcher("Build Foundry", "Screensaver, Dashboard and installers", "build_runner.py"),
        Launcher("Defaults Foundry", "What a new profile starts with", "default_settings_editor.py"),
        Launcher("Theme Foundry", "Settings themes, colour by colour", "theme_foundry.py", needs_repo=True),
        Launcher("Widget Theme Foundry", "Card themes, colour by colour", "widget_theme_foundry.py", needs_repo=True),
        Launcher("Theme Sorter", "See, pair, rename and sort all themes", "theme_sorter_foundry.py", needs_repo=True),
    )),
    ("VISUALIZERS, PICTURES AND MUSIC", (
        Launcher("Visualizer Capture Studio", "A preset with recorded music as a WebP", "visualizer_capture_studio.py"),
        Launcher("Showcase Maker", "A release's slides, made by the saver", "srpss_border_studio.py", ("--page=showcase",)),
        Launcher("Preset Close-ups", "A WebP of each Visualizer preset", "srpss_border_studio.py", ("--page=closeups",)),
        Launcher("Border Studio", "Borders and slideshows of your pictures", "srpss_border_studio.py"),
        Launcher("Visualizer Preset Repair", "Repair, reindex, swap and undo presets", "visualizer_preset_repair.py"),
        Launcher("Music Clip Recorder", "Record a minute of what is playing", "music_recorder.py"),
        Launcher("Song Look", "How a mode hears a song, in curves", "song_look.py",
                 ("--mode concrete_rain", "--preset 1", "--clip thisisstan", "--from 0", "--to 60",
                  r"--out .artifacts\scratch\song_look.png"), kind="form",
                 then=r"; if ($LASTEXITCODE -eq 0) { Invoke-Item .artifacts\scratch\song_look.png }"),
        Launcher("Test Player", "Play files through the player's own audio core", "smp_player.py"),
    )),
    ("CHECKS, ON THE CMD PAGE", (
        Launcher("Theme Legibility", "Every theme's texts are readable", "theme_legibility.py", kind="check"),
        Launcher("Shipped Presets", "Source and release folder agree",
                 "regenerate_visualizer_shipped_presets.py", ("--check",), kind="check"),
        Launcher("Defaults", "Each default is declared only once", "check_defaults_authority.py",
                 kind="check"),
        Launcher("Tests For My Changes", "Test files your edits can affect", "impacted_tests.py",
                 kind="check"),
        Launcher("DLSS And FSR", "Whether this PC and this build can upscale", "upscaler_facts.py", kind="check"),
        Launcher("Agents' Work", "What each agent's folder holds and lacks", "agent_handover.py", kind="check"),
        Launcher("Who Is Measuring", "The heavy runs that wait or work now", "run_turn.py", ("--show",), kind="check"),
    )),
)


class FoundriesTab(QWidget):
    """The launchers of SRPSS's tools, in groups, as many beside each other as fit."""

    def __init__(self, window: "GodzipFoundryWindow") -> None:
        super().__init__(window)
        self.window = window
        self.repo_root = window.repo_root
        self.cards: dict[str, LauncherCard] = {}
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        scrolling, layout = scrolling_page(self)
        outer.addWidget(scrolling)
        for heading, launchers in LAUNCHERS:
            self._add_group(layout, heading, launchers)
        layout.addStretch(1)

    def _add_group(self, layout: QVBoxLayout, heading: str, launchers: tuple[Launcher, ...]) -> None:
        panel = Panel()
        column = QVBoxLayout(panel)
        column.setContentsMargins(14, 10, 14, 14)
        column.setSpacing(8)
        title = QLabel(heading)
        title.setObjectName("sectionTitle")
        column.addWidget(title)
        grid = WrapGrid(290, columns=5)
        column.addWidget(grid)
        for launcher in launchers:
            card = LauncherCard(launcher.title, launcher.about, launcher.command())
            card.clicked.connect(lambda _checked=False, chosen=launcher: self.start(chosen))
            card.copied.connect(lambda command, name=launcher.title: self.window.copy_text(command, name))
            self.cards[launcher.title] = card
            grid.add(card)
        layout.addWidget(panel)

    def start(self, launcher: Launcher) -> None:
        script = self.repo_root / "tools" / launcher.script
        python_exe = repo_venv_python(self.repo_root)
        for needed, what in ((script, "Tool"), (python_exe, "The repo's Python (.venv)")):
            if not needed.is_file():
                self.window.show_error(f"Cannot start {launcher.title}", GodzipError(f"{what} is missing: {needed}"))
                return
        if launcher.kind != "window":
            if self.window.command_tab.run_command("& " + launcher.command(), start=launcher.kind == "check"):
                self.window.tabs.setCurrentWidget(self.window.command_tab)
            else:
                self.window.set_status("Another script is still running on the CMD page.")
            return
        command = [str(python_exe), str(script), *launcher.arguments]
        if launcher.needs_repo:
            command += ["--repo", str(self.repo_root)]
        try:
            process = subprocess.Popen(
                command, cwd=str(self.repo_root),
                creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
            )
        except Exception as exc:
            self.window.show_error(f"Cannot start {launcher.title}", exc)
            return
        self.window.set_status(f"{launcher.title} is starting (PID {process.pid})")


class GodzipFoundryWindow(QMainWindow):
    def __init__(self, repo_root: Path, initial_zip: Path | None = None) -> None:
        super().__init__()
        self.repo_root = repo_root.expanduser().resolve()
        local_settings = _load_local_settings(self.repo_root)
        requested_theme = str(local_settings.get("theme_id", FOUNDRY_DEFAULT_THEME_ID))
        self.theme_resolution = resolve_foundry_theme(requested_theme)
        self._floating_dialogs: set[QDialog] = set()
        self._settings_dialog: FoundrySettingsDialog | None = None
        self._task_active = False
        self._status_tab: QWidget | None = None
        self._task_bridge: _TaskBridge | None = None
        self._task_thread: threading.Thread | None = None
        self._task_read_only = False
        self._auto_logzip_close_dialog: FoundryConfirmDialog | None = None
        self._allow_abandoned_auto_logzip_close = False
        self._header_bridge = _TaskBridge(self)
        self._header_bridge.succeeded.connect(self._header_was_read)
        self._header_reading = False
        self._native_backdrop_mode: str | None = None
        self._backdrop_applied = False
        self._zip_discovery_cache: dict[tuple[bool, tuple[str, ...]], tuple[Path, ...]] = {}
        self._zip_discovery_generation = 0
        self._plan_edit_snapshot: str | None = None
        self._plan_edit_bridge: _PlanEditBridge | None = None
        self._plan_edit_thread: threading.Thread | None = None
        self._plan_edit_waiting = False

        self.setWindowTitle(APP_TITLE)
        self.setWindowFlags(
            Qt.WindowType.Window
            | Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowSystemMenuHint
            | Qt.WindowType.WindowMinMaxButtonsHint
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setContentsMargins(4, 4, 4, 4)
        self.setAcceptDrops(True)
        self.setMinimumSize(900, 680)
        self._fit_to_screen()
        self._set_icon()
        self._build_ui()
        self._apply_style()
        self.refresh_repo_header()
        # Expensive repo/archive inspection now runs off the GUI thread. Avoid
        # scheduling two startup operations against the single mutation lane.
        self._initial_zip = initial_zip
        if initial_zip is not None:
            self.show_page("apply")
            # The window is the call's context: Qt drops it if the window is gone first (never a lambda over self).
            QTimer.singleShot(0, self, self._load_initial_zip)
        else:
            self.show_page(str(local_settings.get("open_page", "run")))

    def _load_initial_zip(self) -> None:
        self.apply_tab.load_zip(self._initial_zip)

    def showEvent(self, event) -> None:  # noqa: N802
        super().showEvent(event)
        # The native backdrop needs the window's native handle, which exists once it is shown.
        self._apply_native_backdrop_theme()

    def open_folder(self, path: Path, *, label: str = "folder") -> None:
        """Open one existing directory through the desktop shell; never spawn a console."""

        target = Path(path).expanduser().resolve()
        if not target.is_dir():
            self.show_error(f"Cannot open {label}", GodzipError(f"Directory does not exist: {target}"))
            return
        if not QDesktopServices.openUrl(QUrl.fromLocalFile(str(target))):
            self.show_error(f"Cannot open {label}", GodzipError(f"Desktop shell refused directory: {target}"))

    def open_current_plan_and_diff(self) -> None:
        """Open Current_Plan.md and diff only edits made during that session.

        Windows can wait on the file association through ``start /wait`` without
        polling the editor or filesystem. Other platforms still get the useful
        open-plan half of the action because desktop shells do not expose a
        portable document-editor lifetime handle.
        """

        plan_path = self.repo_root / "Current_Plan.md"
        if not plan_path.is_file():
            self.show_error(
                "Cannot open Current Plan",
                GodzipError(f"Current_Plan.md does not exist: {plan_path}"),
            )
            return

        # A fast-returning/single-instance file association may leave the exact
        # pre-open snapshot armed for a manual second click. Never overwrite it
        # with a newer snapshot, or the operator's edits would disappear from the
        # comparison they are trying to paste back into chat.
        if self._plan_edit_snapshot is not None and not self._plan_edit_waiting:
            self._finish_current_plan_diff(manual=True)
            return
        if self._plan_edit_waiting:
            self.set_status("Current_Plan.md editor is still open; close/save it to generate the diff.")
            return

        try:
            self._plan_edit_snapshot = plan_path.read_text(encoding="utf-8")
        except OSError as exc:
            self._plan_edit_snapshot = None
            self.show_error("Cannot read Current Plan", exc)
            return

        if sys.platform != "win32":
            if not QDesktopServices.openUrl(QUrl.fromLocalFile(str(plan_path))):
                self._plan_edit_snapshot = None
                self.show_error(
                    "Cannot open Current Plan",
                    GodzipError(f"Desktop shell refused file: {plan_path}"),
                )
                return
            self.current_plan_button.setText("Check CP Diff")
            self.set_status(
                "Opened Current_Plan.md. Automatic editor-close detection is unavailable here; "
                "click CHECK CP DIFF after saving."
            )
            return

        bridge = _PlanEditBridge(self)
        self._plan_edit_bridge = bridge
        self._plan_edit_waiting = True
        self.current_plan_button.setText("CP Open…")
        bridge.opened.connect(self._on_current_plan_editor_opened)
        bridge.finished.connect(self._on_current_plan_editor_finished)
        bridge.failed.connect(self._on_current_plan_editor_failed)

        def wait_for_editor() -> None:
            started_at = time.monotonic()
            try:
                process_handle = _shell_open_associated_document(plan_path)
                bridge.opened.emit({"waitable": bool(process_handle)})
                if process_handle:
                    _wait_and_close_windows_process_handle(process_handle)
                bridge.finished.emit({
                    "returncode": 0,
                    "stderr": "",
                    "elapsed": max(0.0, time.monotonic() - started_at),
                    "waitable": bool(process_handle),
                })
            except Exception as exc:
                bridge.failed.emit(exc)

        thread = threading.Thread(
            target=wait_for_editor,
            name="godzip-current-plan-editor",
            daemon=True,
        )
        self._plan_edit_thread = thread
        thread.start()
        self.set_status("Opening Current_Plan.md through the Windows file association…")

    def _on_current_plan_editor_opened(self, result: object) -> None:
        payload = result if isinstance(result, dict) else {}
        if bool(payload.get("waitable", False)):
            self.set_status(
                "Opened Current_Plan.md; close/save the editor to generate a diff if it changed."
            )
        else:
            self.current_plan_button.setText("Check CP Diff")
            self.set_status(
                "Opened Current_Plan.md in an existing/single-instance editor; "
                "save it, then click CHECK CP DIFF."
            )

    def _on_current_plan_editor_finished(self, result: object) -> None:
        self._plan_edit_waiting = False
        payload = result if isinstance(result, dict) else {}
        if int(payload.get("returncode", 0) or 0) != 0:
            detail = str(payload.get("stderr", "") or "").strip()
            self._on_current_plan_editor_failed(
                GodzipError(detail or "The Current Plan editor launcher returned an error.")
            )
            return
        self._finish_current_plan_diff(
            manual=False,
            keep_armed_if_unchanged=(
                not bool(payload.get("waitable", False))
                or float(payload.get("elapsed", 99.0) or 0.0) < 1.5
            ),
        )

    def _on_current_plan_editor_failed(self, error: object) -> None:
        self._plan_edit_waiting = False
        self._plan_edit_thread = None
        self._plan_edit_bridge = None
        # Keep the snapshot armed: the associated application may still have
        # opened even when the waitable launcher failed. The button becomes an
        # explicit CHECK action rather than silently discarding the comparison.
        self.current_plan_button.setText("Check CP Diff")
        self.set_status("Could not track editor lifetime; Current Plan snapshot remains armed for manual diff.")
        if isinstance(error, Exception):
            self.show_error("Current Plan editor tracking failed", error)

    def _finish_current_plan_diff(
        self,
        *,
        manual: bool,
        keep_armed_if_unchanged: bool = False,
    ) -> None:
        before = self._plan_edit_snapshot
        if before is None:
            self.current_plan_button.setText("Open CP && Diff")
            return
        plan_path = self.repo_root / "Current_Plan.md"
        try:
            after = plan_path.read_text(encoding="utf-8")
        except OSError as exc:
            self.show_error("Cannot read edited Current Plan", exc)
            return

        diff_text = generate_text_edit_diff("Current_Plan.md", before, after)
        self._plan_edit_thread = None
        self._plan_edit_bridge = None
        if not diff_text:
            if manual or keep_armed_if_unchanged:
                # A manual check may happen before the operator has saved; keep
                # the original snapshot alive so a later click still sees the
                # complete session delta.
                self.current_plan_button.setText("Check CP Diff")
                self.set_status(
                    "No saved Current_Plan.md changes yet; diff snapshot remains armed. "
                    "This also covers editors that hand the file to an existing process."
                )
                return
            self._plan_edit_snapshot = None
            self.current_plan_button.setText("Open CP && Diff")
            self.set_status("Current_Plan.md closed with no changes; no diff generated.")
            return

        self._plan_edit_snapshot = None
        self.current_plan_button.setText("Open CP && Diff")
        summary = "Current_Plan.md changed · exact pre-open snapshot → saved file"
        dialog = DiffResultDialog(self, "CURRENT PLAN DIFF", diff_text, summary)
        self._track_dialog(dialog)
        self.set_status("Current Plan diff ready to copy back into chat.")

    def _fit_to_screen(self) -> None:
        screen = QApplication.primaryScreen()
        if screen is None:
            self.resize(1180, 880)
            return
        avail = screen.availableGeometry()
        width = min(1420, max(980, avail.width() - 100))
        height = min(1000, max(720, avail.height() - 100))  # operator, 8 Dec: slightly taller
        self.resize(width, height)

    def _set_icon(self) -> None:
        self._icon_path = _resolved_foundry_icon(self.repo_root)
        self._native_icon_handles: list[int] = []
        if self._icon_path is None:
            return
        icon = QIcon(str(self._icon_path))
        self.setWindowIcon(icon)
        app = QApplication.instance()
        if app is not None:
            app.setWindowIcon(icon)

    def refresh_native_taskbar_icon(self) -> None:
        """Refresh HWND icons after first show so Windows taskbar does not keep python.exe's icon."""
        if sys.platform != "win32" or self._icon_path is None:
            return
        try:
            hwnd = int(self.winId())
            user32 = ctypes.windll.user32
            load_image = user32.LoadImageW
            load_image.argtypes = [ctypes.c_void_p, ctypes.c_wchar_p, ctypes.c_uint, ctypes.c_int, ctypes.c_int, ctypes.c_uint]
            load_image.restype = ctypes.c_void_p
            send_message = user32.SendMessageW
            send_message.argtypes = [ctypes.c_void_p, ctypes.c_uint, ctypes.c_size_t, ctypes.c_void_p]
            send_message.restype = ctypes.c_ssize_t
            image_icon = 1
            lr_loadfromfile = 0x0010
            wm_seticon = 0x0080
            sizes = (
                (1, int(user32.GetSystemMetrics(11)), int(user32.GetSystemMetrics(12))),  # ICON_BIG
                (0, int(user32.GetSystemMetrics(49)), int(user32.GetSystemMetrics(50))),  # ICON_SMALL
            )
            for kind, width, height in sizes:
                raw_handle = load_image(None, str(self._icon_path), image_icon, width, height, lr_loadfromfile)
                handle = int(raw_handle or 0)
                if not handle:
                    continue
                send_message(ctypes.c_void_p(hwnd), wm_seticon, kind, ctypes.c_void_p(handle))
                self._native_icon_handles.append(handle)
        except (AttributeError, OSError, ValueError):
            return

    def _confirm_abandon_auto_logzip_close(self) -> None:
        self.run_tab.abandon_auto_logzip_watch()
        self._allow_abandoned_auto_logzip_close = True
        # Finish the confirmation signal stack before closing the parent window.
        QTimer.singleShot(0, self.close)

    def _warn_auto_logzip_close(self) -> None:
        if self._auto_logzip_close_dialog is not None:
            self._auto_logzip_close_dialog.raise_()
            self._auto_logzip_close_dialog.activateWindow()
            return
        dialog = FoundryConfirmDialog(
            "ABANDON AUTO-LOGZIP?",
            "SRPSS is still running. Closing GODZIP Foundry will abandon the pending automatic LOGZIP.\n\n"
            "SRPSS will continue running normally, and Foundry will not remain open in the background.",
            self,
            confirm_text="Close Foundry",
            danger=True,
        )
        self._auto_logzip_close_dialog = dialog
        dialog.accepted.connect(self._confirm_abandon_auto_logzip_close)

        def clear_dialog(_code: int, expected: QDialog = dialog) -> None:
            if self._auto_logzip_close_dialog is expected:
                self._auto_logzip_close_dialog = None

        dialog.finished.connect(clear_dialog)
        self._track_dialog(dialog)

    def closeEvent(self, event) -> None:  # type: ignore[override]
        if self.command_tab.has_active_capture():
            event.ignore()
            self.set_status("A script is still running. Use STOP RUN (then KILL RUN if needed) before closing Foundry.")
            QApplication.beep()
            return
        if self._task_active and not self._task_read_only:
            # Core mutations run on a daemon worker. Letting the GUI process exit
            # mid-apply/pull/create could terminate that worker in the middle of
            # a transactional operation. Normal close is therefore fenced until
            # the current task reports completion. A read-only task is ended below.
            event.ignore()
            self.set_status("An operation is still running — wait for it to finish before closing Foundry.")
            QApplication.beep()
            return
        if self.run_tab.has_pending_auto_logzip() and not self._allow_abandoned_auto_logzip_close:
            event.ignore()
            self.set_status("SRPSS is still running; closing now will abandon the pending automatic LOGZIP.")
            self._warn_auto_logzip_close()
            return
        if self._task_active:
            self._end_read_only_task()
        try:
            self.push_tab.persist_message()
            _save_local_setting(self.repo_root, "open_page", self.open_page())
        except Exception:
            pass
        if sys.platform == "win32":
            try:
                destroy_icon = ctypes.windll.user32.DestroyIcon
                destroy_icon.argtypes = [ctypes.c_void_p]
                destroy_icon.restype = ctypes.c_bool
                for handle in getattr(self, "_native_icon_handles", []):
                    destroy_icon(ctypes.c_void_p(handle))
            except (AttributeError, OSError, ValueError):
                pass
            self._native_icon_handles = []
        super().closeEvent(event)

    def zip_search_dirs(self) -> list[Path]:
        settings = _load_local_settings(self.repo_root)
        dirs: list[Path] = [self.repo_root.parent, logzip_chest(self.repo_root)]
        remembered_output = str(settings.get("output_dir", "")).strip()
        if remembered_output:
            dirs.append(Path(remembered_output))
        if os.name == "nt":
            dirs.append(PERSONAL_GODZIP_DROP_DIR)
        return dirs

    def discover_zips(self, *, project_only: bool, force: bool = False) -> list[Path]:
        """Share one shallow ZIP discovery result between Apply and Diff.

        Both tabs search the same repo-adjacent/output/drop directories. Repeating
        that scan is wasted work, especially when the optional drop directory is
        on a network/mapped drive. Cache keys include the current directory list
        and filter mode, and explicit Refresh bypasses the cache.
        """
        dirs = self.zip_search_dirs()
        key = (
            bool(project_only),
            tuple(os.path.normcase(os.path.abspath(str(path.expanduser()))) for path in dirs),
        )
        if not force:
            cached = self._zip_discovery_cache.get(key)
            if cached is not None:
                return list(cached)
        found = discover_zip_candidates(dirs, limit=40, project_only=project_only)
        self._zip_discovery_cache[key] = tuple(found)
        return found

    def invalidate_zip_discovery_cache(self) -> None:
        self._zip_discovery_generation += 1
        self._zip_discovery_cache.clear()
        apply_tab = getattr(self, "apply_tab", None)
        if apply_tab is not None:
            apply_tab._discovery_loaded = False
        diff_tab = getattr(self, "diff_tab", None)
        if diff_tab is not None:
            diff_tab._loaded = False

    def _build_ui(self) -> None:
        root = QWidget(self)
        root.setObjectName("root")
        self.setCentralWidget(root)
        outer = QVBoxLayout(root)
        outer.setContentsMargins(14, 12, 14, 12)
        outer.setSpacing(10)

        shell = QFrame()
        shell.setObjectName("shell")
        shell_l = QVBoxLayout(shell)
        # Two-pixel inset prevents the title surface/body from painting across
        # the shell's rounded border at fractional DPI scales.
        shell_l.setContentsMargins(2, 2, 2, 2)
        shell_l.setSpacing(0)

        header = FoundryHeaderFrame(self)
        header.setMinimumHeight(86)
        hl = QHBoxLayout(header)
        hl.setContentsMargins(20, 16, 10, 15)
        titles = QVBoxLayout()
        hl.addLayout(titles, 1)
        title = QLabel("GODZIP FOUNDRY")
        title.setObjectName("appTitle")
        title.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        titles.addWidget(title)
        self.repo_link = PathLink(str(self.repo_root), "Open the repository's folder")
        self.repo_link.clicked.connect(lambda: self.open_folder(self.repo_root, label="repository"))
        titles.addWidget(self.repo_link, 0, Qt.AlignmentFlag.AlignLeft)
        self.current_plan_button = QPushButton("Open CP && Diff")
        self.current_plan_button.setObjectName("toolTitlePlanButton")
        self.current_plan_button.setFixedHeight(34)
        self.current_plan_button.setToolTip(
            "Open Current_Plan.md; if it changes, show a copy-ready diff after the editor closes."
        )
        self.current_plan_button.clicked.connect(self.open_current_plan_and_diff)
        self.current_plan_button.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        hl.addWidget(self.current_plan_button)
        self.branch_badge = QLabel()
        self.branch_badge.setObjectName("chip")
        self.branch_badge.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self.head_badge = QLabel()
        self.head_badge.setObjectName("chip")
        self.head_badge.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self.dirty_badge = QPushButton()
        self.dirty_badge.setObjectName("chip")
        self.dirty_badge.setToolTip("Uncommitted changes, or none. Opens PUSH, which lists them.")
        self.dirty_badge.setCursor(Qt.CursorShape.PointingHandCursor)
        self.dirty_badge.clicked.connect(lambda: self.show_page("push"))
        self.branch_badge.setFixedHeight(34)
        self.branch_badge.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        hl.addWidget(self.branch_badge)
        self.head_badge.setFixedHeight(34)
        self.head_badge.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        hl.addWidget(self.head_badge)
        self.dirty_badge.setFixedHeight(34)
        self.dirty_badge.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        hl.addWidget(self.dirty_badge)
        settings_button = QPushButton("⚙")
        settings_button.setObjectName("toolTitleSettingsButton")
        settings_button.setFixedSize(38, 34)
        settings_button.setToolTip("Foundry Settings")
        settings_button.clicked.connect(self.open_foundry_settings)
        hl.addWidget(settings_button)
        minimize_button = QPushButton("−")
        minimize_button.setObjectName("toolTitleButton")
        minimize_button.setFixedSize(40, 34)
        minimize_button.clicked.connect(self.showMinimized)
        hl.addWidget(minimize_button)
        self.maximize_button = QPushButton("□")
        self.maximize_button.setObjectName("toolTitleButton")
        self.maximize_button.setFixedSize(40, 34)
        self.maximize_button.clicked.connect(self._toggle_maximized)
        hl.addWidget(self.maximize_button)
        close_button = QPushButton("×")
        close_button.setObjectName("toolTitleCloseButton")
        close_button.setFixedSize(40, 34)
        close_button.clicked.connect(self.close)
        hl.addWidget(close_button)
        shell_l.addWidget(header)

        body = QWidget()
        body_l = QVBoxLayout(body)
        body_l.setContentsMargins(16, 12, 16, 14)
        body_l.setSpacing(8)
        self.tabs = QTabWidget()
        self.tabs.setObjectName("foundryPages")
        self.debris_tab = DebrisTab(self)
        self.create_tab = CreateTab(self)
        self.apply_tab = ApplyTab(self)
        self.diff_tab = DiffTab(self)
        self.logzip_tab = LogzipTab(self)
        self.push_tab = PushTab(self)
        self.pull_tab = PullTab(self)
        self.run_tab = RunTab(self)
        self.command_tab = CommandTab(self)
        self.foundries_tab = FoundriesTab(self)
        # The pages in the order of the row above them: what is used every day first, the zips and Git after it
        # (operator, 24 Dec). The QTabWidget holds which page is open; the row only shows it and asks for another.
        self.pages: dict[str, QWidget] = {}
        self.page_buttons: dict[str, QPushButton] = {}
        chosen = QButtonGroup(self)
        chosen.setExclusive(True)
        navigation = QHBoxLayout()
        navigation.setContentsMargins(0, 0, 0, 0)
        for name, title, page in (
            ("run", "RUN", self.run_tab), ("command", "CMD", self.command_tab),
            ("foundries", "FOUNDRIES", self.foundries_tab),
            ("create", "CREATE GOD ZIP", self.create_tab), ("apply", "APPLY GOD ZIP", self.apply_tab),
            ("diff", "DIFF", self.diff_tab), ("logzip", "LOGZIP", self.logzip_tab), ("push", "PUSH", self.push_tab),
            ("pull", "PULL", self.pull_tab), ("debris", "DEBRIS", self.debris_tab),
        ):
            everyday = name in ("run", "command", "foundries")
            if name == "create":
                navigation.addStretch(1)
            button = QPushButton(title)
            button.setObjectName("pageButton" if everyday else "quietPageButton")
            button.setCheckable(True)
            button.clicked.connect(lambda _checked=False, wanted=page: self.tabs.setCurrentWidget(wanted))
            chosen.addButton(button)
            navigation.setSpacing(6)
            navigation.addWidget(button)
            self.tabs.addTab(page, title)
            self.pages[name], self.page_buttons[name] = page, button
        body_l.addLayout(navigation)
        for number, name in enumerate(self.pages, start=1):          # Ctrl+1 to Ctrl+9, Ctrl+0 for the tenth
            keys = f"Ctrl+{number % 10}"
            QShortcut(QKeySequence(keys), self, lambda wanted=name: self.show_page(wanted))
            self.page_buttons[name].setToolTip(keys)
        QShortcut(QKeySequence("F5"), self, self.refresh_page)
        self.tabs.tabBar().hide()
        self.tabs.currentChanged.connect(self._tab_changed)
        body_l.addWidget(self.tabs, 1)
        shell_l.addWidget(body, 1)
        outer.addWidget(shell, 1)

        status_row = QHBoxLayout()
        outer.addLayout(status_row)
        self.status_label = QLabel("Ready")
        self.status_label.setObjectName("status")
        self.busy = QProgressBar()
        self.busy.setRange(0, 0)
        self.busy.setFixedWidth(150)
        self.busy.hide()
        dpi = QLabel(f"DPI: {_DPI_MODE}")
        dpi.setObjectName("faint")
        status_row.addWidget(self.status_label, 1)
        status_row.addWidget(self.busy)
        status_row.addWidget(dpi)

    def open_page(self) -> str:
        """The name of the open page."""
        current = self.tabs.currentWidget()
        return next(name for name, page in self.pages.items() if page is current)

    def show_page(self, name: str) -> None:
        """Open a page by its name; an unknown one is the first."""
        page = self.pages.get(name, self.run_tab)
        if page is self.tabs.currentWidget():
            self._tab_changed(self.tabs.currentIndex())
        else:
            self.tabs.setCurrentWidget(page)

    def refresh_page(self) -> None:
        """F5: read again what the open page shows, and the header."""
        self._read_header()
        for tab, again in ((self.run_tab, self.run_tab.refresh_flags), (self.create_tab, self.create_tab.refresh),
                           (self.apply_tab, lambda: self.apply_tab.refresh_discovered_zips(force=True)),
                           (self.diff_tab, lambda: self.diff_tab.refresh(force=True)),
                           (self.logzip_tab, self.logzip_tab.refresh), (self.push_tab, self.push_tab.refresh),
                           (self.pull_tab, self.pull_tab.refresh)):
            if self.tabs.currentWidget() is tab:
                again()

    def copy_text(self, text: str, what: str) -> None:
        QApplication.clipboard().setText(text)
        self.set_status(f"{what} is copied.")

    def _tab_changed(self, _index: int) -> None:
        current = self.tabs.currentWidget()
        for name, page in self.pages.items():
            self.page_buttons[name].setChecked(page is current)
        self._clear_tab_status(current)
        if current is self.create_tab:
            self.create_tab.ensure_loaded()
        elif current is self.run_tab:
            self.run_tab.ensure_loaded()
        elif current is self.pull_tab:
            self.pull_tab.ensure_loaded()
        elif current is self.apply_tab:
            self.apply_tab.ensure_discovery_loaded()
        elif current is self.diff_tab:
            self.diff_tab.ensure_loaded()
        elif current is self.push_tab:
            self.push_tab.refresh()
        elif current is self.logzip_tab:
            self.logzip_tab.refresh()

    def _toggle_maximized(self) -> None:
        if self.isMaximized():
            self.showNormal()
            self.maximize_button.setText("□")
        else:
            self.showMaximized()
            self.maximize_button.setText("❐")

    def changeEvent(self, event) -> None:  # noqa: N802
        super().changeEvent(event)
        if event.type() == QEvent.Type.ActivationChange and self.isActiveWindow():
            self._read_header()

    def _read_header(self) -> None:
        """Ask Git again when the window comes to the front: this window stays open for days while commits land from
        elsewhere, and its badges showed an old one. Off the GUI thread; one reading at a time."""
        if self._header_reading:
            return
        self._header_reading = True

        def read() -> None:
            try:
                found = git_identity(self.repo_root), git_dirty(self.repo_root)
            except Exception:
                found = None                                     # the badges keep what they last knew
            with contextlib.suppress(RuntimeError):              # the window is gone
                self._header_bridge.succeeded.emit(found)

        threading.Thread(target=read, name="godzip-header", daemon=True).start()

    def _header_was_read(self, found: object) -> None:
        self._header_reading = False
        if found is not None:
            identity, dirty = found
            self.refresh_repo_header(identity=identity, dirty=dirty)

    def refresh_repo_header(
        self,
        *,
        identity: tuple[str, str] | None = None,
        dirty: bool | None = None,
    ) -> None:
        try:
            full_head, branch = identity if identity is not None else git_identity(self.repo_root)
            if dirty is None:
                dirty = git_dirty(self.repo_root)
            head = full_head[:10]
            self.branch_badge.setText(branch)
            self.head_badge.setText(head)
            self.dirty_badge.setText("DIRTY" if dirty else "CLEAN")
            self.dirty_badge.setProperty("dirty", dirty)
            self.dirty_badge.style().unpolish(self.dirty_badge)
            self.dirty_badge.style().polish(self.dirty_badge)
        except Exception as exc:
            self.set_status(f"Git header refresh failed: {exc}", tab_bound=False)

    def theme_qcolor(self, token: str) -> QColor:
        value = self.theme_resolution.theme.color(token)
        return QColor(value.r, value.g, value.b, value.a)

    def set_status(self, text: str, *, tab_bound: bool = True) -> None:
        """Show ``text``; a tab-bound message (the default) is cleared when the tab changes."""
        self.status_label.setText(text)
        tabs = getattr(self, "tabs", None)
        self._status_tab = tabs.currentWidget() if tab_bound and tabs is not None else None

    def _clear_tab_status(self, current: QWidget | None) -> None:
        """Drop a status message that belongs to another tab; a running task keeps its progress line."""
        bound = getattr(self, "_status_tab", None)
        if bound is None or bound is current or self._task_active:
            return
        self.status_label.setText("Ready")
        self._status_tab = None

    def set_busy(self, busy: bool, text: str = "") -> None:
        """Expose progress without freezing the GUI or replacing the cursor."""

        if text:
            self.set_status(text)
        self.busy.setVisible(bool(busy))

    def _track_dialog(self, dialog: QDialog) -> None:
        self._floating_dialogs.add(dialog)
        dialog.finished.connect(lambda _code, d=dialog: self._floating_dialogs.discard(d))
        dialog.show()
        dialog.raise_()
        dialog.activateWindow()

    def notify(self, title: str, message: str, *, danger: bool = False) -> None:
        self._track_dialog(FoundryNoticeDialog(title, message, self, danger=danger))

    def confirm(
        self,
        title: str,
        message: str,
        on_confirm: Callable[[], None],
        *,
        confirm_text: str = "Continue",
        danger: bool = False,
    ) -> None:
        dialog = FoundryConfirmDialog(
            title,
            message,
            self,
            confirm_text=confirm_text,
            danger=danger,
        )
        dialog.accepted.connect(on_confirm)
        self._track_dialog(dialog)

    def confirm_file_list(
        self,
        title: str,
        warning: str,
        lines: list[str],
        on_confirm: Callable[[], None],
    ) -> None:
        dialog = ConfirmFileListDialog(title, warning, lines, self)
        dialog.accepted.connect(on_confirm)
        self._track_dialog(dialog)

    def show_error(self, title: str, exc: Exception) -> None:
        message = str(exc) if str(exc) else exc.__class__.__name__
        self.set_status(f"{title}: {message}")
        self.notify(title, message, danger=True)

    def run_task(
        self,
        status: str,
        worker: Callable[[], Any],
        on_success: Callable[[Any], None] | None = None,
        *,
        error_title: str = "Operation failed",
        read_only: bool = False,
    ) -> bool:
        """Run one core operation off the Qt thread; mutations never overlap.

        ``read_only``: the operation changes nothing (a scan, an inspection, a diff), so closing the window does
        not wait for it: its result is dropped and its worker joined (``_end_read_only_task``). A mutation fences
        the close until it reports.
        """

        if self._task_active:
            self.notify(
                "Operation already running",
                "Finish the current Foundry operation before starting another one.",
            )
            return False

        self._task_active = True
        self._task_read_only = read_only
        self.set_busy(True, status)
        bridge = _TaskBridge(self)
        self._task_bridge = bridge

        def finish_success(result: Any) -> None:
            self._task_active = False
            self.set_busy(False)
            self._task_bridge = None
            self._task_thread = None
            if on_success is not None:
                try:
                    on_success(result)
                except Exception as exc:
                    self.show_error(error_title, exc)

        def finish_error(exc: Exception) -> None:
            self._task_active = False
            self.set_busy(False)
            self._task_bridge = None
            self._task_thread = None
            self.show_error(error_title, exc)

        bridge.succeeded.connect(finish_success)
        bridge.failed.connect(finish_error)

        def run() -> None:
            try:
                result = worker()
            except Exception as exc:
                outcome, payload = bridge.failed, exc
            else:
                outcome, payload = bridge.succeeded, result
            # A read-only task outlives a closed window only past the join bound; its bridge may be gone.
            with contextlib.suppress(RuntimeError):
                outcome.emit(payload)

        thread = threading.Thread(target=run, name="godzip-foundry-worker", daemon=True)
        self._task_thread = thread
        thread.start()
        return True

    def _end_read_only_task(self) -> None:
        """At close: drop a running read-only task's result and join its worker, bounded."""

        thread, bridge = self._task_thread, self._task_bridge
        if bridge is not None:
            for signal in (bridge.succeeded, bridge.failed):
                with contextlib.suppress(RuntimeError, TypeError):
                    signal.disconnect()
        self._task_active = False
        self._task_bridge = None
        self._task_thread = None
        if thread is not None and thread is not threading.current_thread():
            thread.join(timeout=_READ_ONLY_TASK_JOIN_SECONDS)

    def open_foundry_settings(self) -> None:
        dialog = self._settings_dialog
        if dialog is None:
            dialog = FoundrySettingsDialog(self)
            self._settings_dialog = dialog
            dialog.finished.connect(lambda _code: setattr(self, "_settings_dialog", None))
        dialog.show()
        dialog.raise_()
        dialog.activateWindow()

    def set_foundry_theme(self, theme_id: str) -> None:
        resolution = resolve_foundry_theme(theme_id)
        self.theme_resolution = resolution
        _save_local_setting(self.repo_root, "theme_id", resolution.theme_id)
        self._apply_style()
        self._apply_native_backdrop_theme()
        self.set_status(f"Foundry theme: {resolution.theme.name}")
        if resolution.warning:
            self.notify("Theme fallback", resolution.warning)

    def _apply_native_backdrop_theme(self) -> bool:
        """Use the same DWM Acrylic/Glass mechanism as Settings when available."""

        if os.name != "nt":
            return False
        try:
            theme = self.theme_resolution.theme
            backdrop = theme.backdrop
            hwnd = int(self.winId())
            from core.windows.dwm_blur import apply_backdrop

            enabled = apply_backdrop(hwnd, *theme.native_backdrop_request())
            self._native_backdrop_mode = backdrop.mode
            self._backdrop_applied = backdrop.mode == "off" or bool(enabled)
            return bool(enabled)
        except Exception:
            self._backdrop_applied = False
            return False

    def _set_drop_active(self, active: bool) -> None:
        panel = getattr(getattr(self, "apply_tab", None), "drop_panel", None)
        if panel is None:
            return
        panel.setProperty("dragActive", bool(active))
        panel.style().unpolish(panel)
        panel.style().polish(panel)

    def dragEnterEvent(self, event) -> None:  # type: ignore[override]
        urls = event.mimeData().urls() if event.mimeData().hasUrls() else []
        if any(Path(url.toLocalFile()).suffix.lower() in {".zip", ".json"} for url in urls):
            self._set_drop_active(True)
            event.acceptProposedAction()
            return
        super().dragEnterEvent(event)

    def dragLeaveEvent(self, event) -> None:  # type: ignore[override]
        self._set_drop_active(False)
        super().dragLeaveEvent(event)

    def dropEvent(self, event) -> None:  # type: ignore[override]
        self._set_drop_active(False)
        paths = [Path(url.toLocalFile()) for url in event.mimeData().urls() if url.isLocalFile()]
        zip_paths = [path for path in paths if path.suffix.lower() == ".zip"]
        json_paths = [path for path in paths if path.suffix.lower() == ".json"]
        if zip_paths:
            self.tabs.setCurrentWidget(self.apply_tab)
            self.apply_tab.load_zip(zip_paths[0])
            if len(zip_paths) > 1:
                self.set_status(f"Loaded first of {len(zip_paths)} dropped ZIPs: {zip_paths[0].name}")
            event.acceptProposedAction()
            return
        if json_paths:
            try:
                entries = read_debris_manifest(json_paths[0])
                for entry in entries:
                    self.debris_tab._add_entry(
                        entry["path"],
                        source=self.debris_tab.SOURCE_IMPORTED,
                        reason=entry.get("reason", ""),
                    )
                self.tabs.setCurrentWidget(self.debris_tab)
                self.set_status(f"Loaded {len(entries)} debris instruction(s) from dropped JSON")
            except Exception as exc:
                self.show_error("Dropped debris manifest failed", exc)
            event.acceptProposedAction()
            return
        super().dropEvent(event)

    def _apply_style(self) -> None:
        self.setStyleSheet(render_foundry_stylesheet(self.theme_resolution.theme))


def parse_args() -> argparse.Namespace:
    return _build_parser().parse_args()


def main() -> int:
    args = parse_args()
    try:
        QGuiApplication.setHighDpiScaleFactorRoundingPolicy(
            Qt.HighDpiScaleFactorRoundingPolicy.PassThrough
        )
    except AttributeError:
        pass
    app = QApplication(sys.argv[:1])
    app.setApplicationName(APP_TITLE)
    app.setOrganizationName("SRPSS")
    repo_root = discover_repo_root(args.repo)
    icon_path = _resolved_foundry_icon(repo_root)
    if icon_path is not None:
        app.setWindowIcon(QIcon(str(icon_path)))
    window = GodzipFoundryWindow(repo_root, args.initial_zip)
    window.show()
    QTimer.singleShot(0, window.refresh_native_taskbar_icon)
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
