"""Unified SRPSS build runner for normal, repo-root-venv and GitHub Remote builds.

Usage:
    python tools/build_runner.py
    python tools/build_runner.py --mode venv
    python tools/build_runner.py --mode github
    python tools/build_runner.py --mode github --run [--select screensaver dashboard ...]
    python tools/build_runner.py --mode github --run --select native_module     (the product's native core)
    python tools/build_runner.py --smoke-test --mode normal

The GUI intentionally uses only the Python standard library. Build workers keep
their existing ownership: normal mode uses ``scripts/*.ps1`` and venv mode uses
``scripts/venv/*.ps1``. Both modes compile the canonical installers in
``scripts/``. GitHub Remote runs the venv workers of the Screensaver and Dashboard builds on GitHub-hosted Windows runners (``tools/github_remote_build.py``,
``.github/workflows/windows-build.yml``), downloads and validates their payloads,
and compiles the installers locally (Docs/Guides/GitHub_Remote_Build.md).
"""

from __future__ import annotations

import argparse
import ctypes
import hashlib
import json
import os
import queue
import re
import shutil
import signal
import subprocess
import sys
import threading
import time
import webbrowser
import zipfile
from dataclasses import dataclass, field, replace
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace
from typing import Any, Callable, Iterable, Literal, Sequence

import tkinter as tk
from tkinter import messagebox, ttk


ModeName = Literal["normal", "venv", "github"]

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from versioning import APP_VERSION  # noqa: E402
from core.settings.defaults_authority_audit import audit_defaults_authority  # noqa: E402
from core.build_qml_contract import audit_qml_source_contract  # noqa: E402
from core.visualizer_preset_tree import (  # noqa: E402
    snapshot_curated_visualizer_preset_tree,
)
from tools.build_evidence import (  # noqa: E402
    RUN_TOKEN, build_evidence_dir, sha256_file, write_build_evidence,
)
from tools.regen_qrc import (  # noqa: E402
    QrcRegenerationError,
    QrcStatus,
    ensure_qrc_targets_current,
    resource_targets,
)

# The build evidence folder: every batch receipt (runner logs, evidence ZIPs, retrieved reports) lives here, never in
# ``logs/`` (which each source launch of the product clears). ``LOG_DIR`` is where a local PowerShell worker writes.
EVIDENCE_DIR = build_evidence_dir(REPO_ROOT)
LOG_DIR = REPO_ROOT / "logs"
RELEASE_DIR = REPO_ROOT / "release"
CANONICAL_SCRIPTS_DIR = REPO_ROOT / "scripts"
VENV_SCRIPTS_DIR = CANONICAL_SCRIPTS_DIR / "venv"
QRC_RUNTIME_JOB_KEYS = frozenset({"screensaver", "dashboard"})


def _build_runner_data_dir() -> Path:
    local_app_data = os.environ.get("LOCALAPPDATA")
    base = Path(local_app_data) if local_app_data else Path.home() / "AppData" / "Local"
    return base / "SRPSS" / "BuildRunner"


def helper_state_path(repo_root: Path = REPO_ROOT) -> Path:
    repo_key = hashlib.sha256(str(repo_root.resolve()).casefold().encode("utf-8")).hexdigest()[:12]
    return _build_runner_data_dir() / f"reddit_helper_{repo_key}.json"


HELPER_ARTIFACT = RELEASE_DIR / "reddit_helper" / "SRPSS_RedditHelper.exe"
HELPER_STATE_PATH = helper_state_path()

ISCC_CANDIDATES = (
    Path(r"C:\Program Files\Inno Setup 7\ISCC.exe"),
    Path(r"C:\Program Files (x86)\Inno Setup 7\ISCC.exe"),
    Path(r"C:\Program Files\Inno Setup 6\ISCC.exe"),
    Path(r"C:\Program Files (x86)\Inno Setup 6\ISCC.exe"),
)
MIN_ISCC_VERSION = (6, 7, 2)


COLORS = {
    "root": "#0d181e",
    "shell_border": "#ffffff",
    "titlebar": "#0c0c0c",
    "panel": "#10191b",
    "panel_alt": "#1f2626",
    "panel_hover": "#263b3a",
    "border": "#8f7950",
    "text": "#f4f0e6",
    "muted": "#c8d4d1",
    "faint": "#7d918e",
    "amber": "#f4c66d",
    "amber_dark": "#d59b42",
    "amber_hover": "#efb65a",
    "amber_text": "#11191a",
    "green": "#9fc9bd",
    "red": "#ef7f7f",
    "close_hover": "#e81123",
}



FOUNDRY_THEME_DIRECTORY = Path(__file__).resolve().parent / "godzip_themes"
FOUNDRY_DEFAULT_THEME_ID = "file:Default Dark [Single] [Glass].srtheme"


def _theme_file_for_id(theme_id: str) -> Path | None:
    raw = str(theme_id or "").strip()
    if raw.startswith("file:"):
        name = raw[5:]
        candidate = FOUNDRY_THEME_DIRECTORY / name
        if candidate.is_file() and candidate.suffix.lower() == ".srtheme":
            return candidate
    preferred = FOUNDRY_THEME_DIRECTORY / FOUNDRY_DEFAULT_THEME_ID[5:]
    return preferred if preferred.is_file() else None


def build_foundry_theme_choices() -> tuple[tuple[str, str], ...]:
    choices: list[tuple[str, str]] = []
    if not FOUNDRY_THEME_DIRECTORY.is_dir():
        return ()
    for path in sorted(FOUNDRY_THEME_DIRECTORY.glob("*.srtheme"), key=lambda p: p.name.casefold()):
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError, TypeError, json.JSONDecodeError):
            continue
        if not isinstance(payload, dict) or payload.get("format") != "srpss.settings-theme":
            continue
        name = str(payload.get("name") or path.stem)
        choices.append((f"file:{path.name}", name))
    return tuple(choices)


def _load_build_foundry_theme(theme_id: str) -> tuple[str, dict] | None:
    path = _theme_file_for_id(theme_id)
    if path is None:
        return None
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError, json.JSONDecodeError):
        return None
    if not isinstance(payload, dict) or payload.get("format") != "srpss.settings-theme":
        return None
    return f"file:{path.name}", payload


def _rgba_to_hex(value: object, *, fallback: str, under: tuple[int, int, int] = (24, 24, 24)) -> str:
    if not isinstance(value, list) or len(value) != 4:
        return fallback
    try:
        r, g, b, a = (max(0, min(255, int(channel))) for channel in value)
    except (TypeError, ValueError):
        return fallback
    alpha = a / 255.0
    rr = int(round(r * alpha + under[0] * (1.0 - alpha)))
    gg = int(round(g * alpha + under[1] * (1.0 - alpha)))
    bb = int(round(b * alpha + under[2] * (1.0 - alpha)))
    return f"#{rr:02x}{gg:02x}{bb:02x}"


def _apply_build_foundry_theme(theme_id: str) -> tuple[str, str]:
    """Project ThemeSpec colours into Tk's opaque bootstrap-safe palette."""

    resolved = _load_build_foundry_theme(theme_id)
    if resolved is None:
        return FOUNDRY_DEFAULT_THEME_ID, "Built-in Build Foundry palette"
    resolved_id, payload = resolved
    colors = payload.get("colors") if isinstance(payload.get("colors"), dict) else {}
    def token(name: str, fallback_key: str) -> str:
        return _rgba_to_hex(colors.get(name), fallback=COLORS[fallback_key])

    COLORS.update({
        "root": token("window.dialog_glass", "root"),
        "shell_border": token("panel.border", "shell_border"),
        "titlebar": token("window.titlebar.surface", "titlebar"),
        "panel": token("panel.group.surface", "panel"),
        "panel_alt": token("control.input.surface", "panel_alt"),
        "panel_hover": token("navigation.subtab.hover_surface", "panel_hover"),
        "border": token("control.button.border", "border"),
        "text": token("text.primary", "text"),
        "muted": token("text.secondary", "muted"),
        "faint": token("text.tertiary", "faint"),
        "amber": token("window.titlebar.text", "amber"),
        "amber_dark": token("control.setup_action.surface", "amber_dark"),
        "amber_hover": token("control.setup_action.hover_surface", "amber_hover"),
        "amber_text": token("control.setup_action.text", "amber_text"),
        "green": token("popup.icon.success", "green"),
        "red": token("popup.icon.error", "red"),
        "close_hover": token("window.titlebar.close.hover", "close_hover"),
    })
    return resolved_id, str(payload.get("name") or Path(resolved_id[5:]).stem)


WINDOWS_APP_ID = "JaydeVerElst.SRPSS.BuildFoundry"
TASKBAR_TITLE = "Build Foundry"
BASE_WINDOW_SIZE = (820, 670)
BASE_MINIMUM_SIZE = (760, 520)
# Leave a small visual margin around a frameless window at the work-area edge.
WINDOW_WORKAREA_MARGIN_DIP = 8
OUTER_BORDER_DIP = 1.5
PROGRESS_TICK_MS = 24
WINDOW_STYLE_REFRESH_MS = 120


def enable_windows_dpi_awareness() -> str:
    """Enable the strongest DPI mode available before Tk creates any windows."""
    if sys.platform != "win32":
        return "non-windows"

    try:
        user32 = ctypes.windll.user32
        set_context = user32.SetProcessDpiAwarenessContext
        set_context.argtypes = [ctypes.c_void_p]
        set_context.restype = ctypes.c_bool
        # DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2 == (HANDLE)-4
        if set_context(ctypes.c_void_p(-4)):
            return "per-monitor-v2"
    except (AttributeError, OSError, ValueError):
        pass

    try:
        shcore = ctypes.windll.shcore
        set_awareness = shcore.SetProcessDpiAwareness
        set_awareness.argtypes = [ctypes.c_int]
        set_awareness.restype = ctypes.c_long
        # PROCESS_PER_MONITOR_DPI_AWARE == 2. S_OK and E_ACCESSDENIED both
        # mean the process already has an awareness mode and must not retry.
        if set_awareness(2) in (0, -2147024891):
            return "per-monitor-v1"
    except (AttributeError, OSError, ValueError):
        pass

    try:
        if ctypes.windll.user32.SetProcessDPIAware():
            return "system-aware"
    except (AttributeError, OSError, ValueError):
        pass
    return "unavailable"


def set_windows_app_user_model_id(app_id: str = WINDOWS_APP_ID) -> None:
    """Give the taskbar button a stable SRPSS identity and icon grouping."""
    if sys.platform != "win32":
        return
    try:
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(app_id)
    except (AttributeError, OSError, ValueError):
        pass


@dataclass(frozen=True)
class Job:
    key: str
    name: str
    kind: Literal["powershell", "inno", "github"]
    script: Path
    output_dir: Path
    expected_artifact: Path
    default_selected: bool = True
    # Further files the same job publishes (the Screensaver build's diagnostic copy).
    companion_artifacts: tuple[Path, ...] = ()

    @property
    def artifacts(self) -> tuple[Path, ...]:
        return (self.expected_artifact, *self.companion_artifacts)


def grouped_jobs(jobs: Sequence[Job]) -> tuple[tuple[str, tuple[Job, ...]], ...]:
    """Presentation groups; retain the same job objects, selections and workers."""
    groups: dict[str, list[Job]] = {}
    for job in jobs:
        if job.key.startswith("linux_") or job.key.endswith("_linux"):
            label = "Linux builds on GitHub"
        elif job.kind == "github":
            label = "Windows builds on GitHub"
        elif job.kind == "inno":
            label = "Local installers"
        else:
            label = "Local Windows builds"
        groups.setdefault(label, []).append(job)
    for label, members in groups.items():
        if label == "Linux builds on GitHub":
            members.sort(key=lambda job: not job.key.startswith("native_module"))
    return tuple((label, tuple(members)) for label, members in groups.items())


@dataclass
class PreflightResult:
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    unavailable_jobs: set[str] = field(default_factory=set)
    pwsh: Path | None = None
    iscc: Path | None = None
    iscc_version: tuple[int, int, int] | None = None
    # GitHub Remote: what GitHub will build (shown first, never a warning) and the commit fixed at pre-flight.
    notes: list[str] = field(default_factory=list)
    remote_commit: Any = None

    @property
    def ok(self) -> bool:
        return not self.errors and not self.warnings

    def summary(self) -> str:
        if self.errors:
            return f"{len(self.errors)} blocking issue(s), {len(self.warnings)} warning(s)"
        if self.warnings:
            return f"Ready with {len(self.warnings)} warning(s)"
        return "Pre-flight complete — all selected build tools are available"


@dataclass(frozen=True)
class HelperBuildStatus:
    needs_rebuild: bool
    reason: str
    fingerprint: str
    input_count: int


@dataclass(frozen=True)
class JobResult:
    returncode: int
    detail: str
    log_path: Path
    output_path: Path
    aborted: bool = False
    evidence_path: Path | None = None


def format_elapsed(seconds: float) -> str:
    """``mm:ss`` (``h:mm:ss`` from an hour) for a per-row build clock."""
    total = max(0, int(seconds))
    hours, rest = divmod(total, 3600)
    minutes, secs = divmod(rest, 60)
    return f"{hours}:{minutes:02d}:{secs:02d}" if hours else f"{minutes:02d}:{secs:02d}"


def elapsed_status_text(base: str, started: float | None, now: float) -> str:
    """The row status with its running clock appended; no clock before the job started."""
    return base if started is None else f"{base}  {format_elapsed(now - started)}"


def start_blocked_reason(result: PreflightResult | None) -> str:
    """Why Start must stay disabled: the first pre-flight error, or "" when only warnings (or nothing) remain."""
    if result is None or not result.errors:
        return ""
    return str(result.errors[0])


def job_failure_note(job_name: str, result: JobResult) -> str | None:
    """The readable reason for a failed job (the headless printer already shows it); None when it did not fail."""
    if result.returncode == 0 or result.aborted:
        return None
    detail = (result.detail or "").strip() or f"exit code {result.returncode}"
    return f"{job_name}: {detail}"


def footer_with_failures(message: str, notes: Sequence[str]) -> str:
    return f"{message}  {'  ·  '.join(notes)}" if notes else message


class Tooltip:
    """A hover tip for widgets whose text changes; shown on enter, hidden on leave (no timers)."""

    def __init__(self, *widgets: tk.Misc) -> None:
        self.text = ""
        self._tip: tk.Toplevel | None = None
        for widget in widgets:
            widget.bind("<Enter>", self._show, add="+")
            widget.bind("<Leave>", self._hide, add="+")

    def set_text(self, text: str) -> None:
        self.text = text

    def _show(self, event: tk.Event) -> None:
        if not self.text or self._tip is not None:
            return
        tip = tk.Toplevel(event.widget)
        tip.wm_overrideredirect(True)
        tip.wm_geometry(f"+{event.x_root + 12}+{event.y_root + 16}")
        tk.Label(
            tip, text=self.text, justify="left", wraplength=520, bg=COLORS["panel_alt"], fg=COLORS["text"],
            font=("Segoe UI", 9), padx=8, pady=4, highlightthickness=1, highlightbackground=COLORS["border"],
        ).pack()
        self._tip = tip

    def _hide(self, _event: tk.Event | None = None) -> None:
        if self._tip is not None:
            try:
                self._tip.destroy()
            except tk.TclError:
                pass
            self._tip = None


class _WindowsBuildJob:
    """One Windows Job Object whose close kills every contained build child."""

    _JOB_OBJECT_EXTENDED_LIMIT_INFORMATION = 9
    _JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE = 0x00002000

    def __init__(self) -> None:
        if os.name != "nt":
            raise OSError("Windows Job Objects are unavailable on this platform")
        from ctypes import wintypes

        class _BasicLimitInformation(ctypes.Structure):
            _fields_ = [
                ("per_process_user_time_limit", ctypes.c_int64),
                ("per_job_user_time_limit", ctypes.c_int64),
                ("limit_flags", wintypes.DWORD),
                ("minimum_working_set_size", ctypes.c_size_t),
                ("maximum_working_set_size", ctypes.c_size_t),
                ("active_process_limit", wintypes.DWORD),
                ("affinity", ctypes.c_size_t),
                ("priority_class", wintypes.DWORD),
                ("scheduling_class", wintypes.DWORD),
            ]

        class _IoCounters(ctypes.Structure):
            _fields_ = [(name, ctypes.c_uint64) for name in (
                "read_operation_count",
                "write_operation_count",
                "other_operation_count",
                "read_transfer_count",
                "write_transfer_count",
                "other_transfer_count",
            )]

        class _ExtendedLimitInformation(ctypes.Structure):
            _fields_ = [
                ("basic_limit_information", _BasicLimitInformation),
                ("io_info", _IoCounters),
                ("process_memory_limit", ctypes.c_size_t),
                ("job_memory_limit", ctypes.c_size_t),
                ("peak_process_memory_used", ctypes.c_size_t),
                ("peak_job_memory_used", ctypes.c_size_t),
            ]

        self._kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        self._kernel32.CreateJobObjectW.argtypes = (ctypes.c_void_p, wintypes.LPCWSTR)
        self._kernel32.CreateJobObjectW.restype = wintypes.HANDLE
        self._kernel32.SetInformationJobObject.argtypes = (
            wintypes.HANDLE,
            ctypes.c_int,
            ctypes.c_void_p,
            wintypes.DWORD,
        )
        self._kernel32.SetInformationJobObject.restype = wintypes.BOOL
        self._kernel32.AssignProcessToJobObject.argtypes = (wintypes.HANDLE, wintypes.HANDLE)
        self._kernel32.AssignProcessToJobObject.restype = wintypes.BOOL
        self._kernel32.TerminateJobObject.argtypes = (wintypes.HANDLE, wintypes.UINT)
        self._kernel32.TerminateJobObject.restype = wintypes.BOOL
        self._kernel32.CloseHandle.argtypes = (wintypes.HANDLE,)
        self._kernel32.CloseHandle.restype = wintypes.BOOL

        handle = self._kernel32.CreateJobObjectW(None, None)
        if not handle:
            raise ctypes.WinError(ctypes.get_last_error())
        self._handle: int | None = int(handle)
        limits = _ExtendedLimitInformation()
        limits.basic_limit_information.limit_flags = self._JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
        if not self._kernel32.SetInformationJobObject(
            self._handle,
            self._JOB_OBJECT_EXTENDED_LIMIT_INFORMATION,
            ctypes.byref(limits),
            ctypes.sizeof(limits),
        ):
            error = ctypes.get_last_error()
            self.close()
            raise ctypes.WinError(error)

    def assign(self, process: Any) -> None:
        if self._handle is None:
            raise RuntimeError("Build Job Object is already closed")
        process_handle = getattr(process, "_handle", None)
        if process_handle is None or not self._kernel32.AssignProcessToJobObject(
            self._handle,
            int(process_handle),
        ):
            raise ctypes.WinError(ctypes.get_last_error())

    def terminate(self) -> None:
        if self._handle is not None and not self._kernel32.TerminateJobObject(self._handle, 1):
            raise ctypes.WinError(ctypes.get_last_error())

    def close(self) -> None:
        if self._handle is None:
            return
        handle, self._handle = self._handle, None
        self._kernel32.CloseHandle(handle)


def _resume_windows_process(process_id: int) -> None:
    """Resume the suspended primary thread only after Job Object assignment."""
    if os.name != "nt":
        raise OSError("Windows thread resume is unavailable on this platform")
    from ctypes import wintypes

    class _ThreadEntry32(ctypes.Structure):
        _fields_ = [
            ("dwSize", wintypes.DWORD),
            ("cntUsage", wintypes.DWORD),
            ("th32ThreadID", wintypes.DWORD),
            ("th32OwnerProcessID", wintypes.DWORD),
            ("tpBasePri", ctypes.c_long),
            ("tpDeltaPri", ctypes.c_long),
            ("dwFlags", wintypes.DWORD),
        ]

    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.CreateToolhelp32Snapshot.argtypes = (wintypes.DWORD, wintypes.DWORD)
    kernel32.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
    kernel32.Thread32First.argtypes = (wintypes.HANDLE, ctypes.POINTER(_ThreadEntry32))
    kernel32.Thread32First.restype = wintypes.BOOL
    kernel32.Thread32Next.argtypes = (wintypes.HANDLE, ctypes.POINTER(_ThreadEntry32))
    kernel32.Thread32Next.restype = wintypes.BOOL
    kernel32.OpenThread.argtypes = (wintypes.DWORD, wintypes.BOOL, wintypes.DWORD)
    kernel32.OpenThread.restype = wintypes.HANDLE
    kernel32.ResumeThread.argtypes = (wintypes.HANDLE,)
    kernel32.ResumeThread.restype = wintypes.DWORD
    kernel32.CloseHandle.argtypes = (wintypes.HANDLE,)
    kernel32.CloseHandle.restype = wintypes.BOOL

    snapshot = kernel32.CreateToolhelp32Snapshot(0x00000004, 0)  # TH32CS_SNAPTHREAD
    if snapshot in (0, ctypes.c_void_p(-1).value):
        raise ctypes.WinError(ctypes.get_last_error())
    resumed = False
    entry = _ThreadEntry32()
    entry.dwSize = ctypes.sizeof(entry)
    try:
        has_entry = kernel32.Thread32First(snapshot, ctypes.byref(entry))
        while has_entry:
            if int(entry.th32OwnerProcessID) == int(process_id):
                thread = kernel32.OpenThread(0x0002, False, entry.th32ThreadID)  # THREAD_SUSPEND_RESUME
                if not thread:
                    raise ctypes.WinError(ctypes.get_last_error())
                try:
                    if kernel32.ResumeThread(thread) == 0xFFFFFFFF:
                        raise ctypes.WinError(ctypes.get_last_error())
                    resumed = True
                finally:
                    kernel32.CloseHandle(thread)
            entry.dwSize = ctypes.sizeof(entry)
            has_entry = kernel32.Thread32Next(snapshot, ctypes.byref(entry))
    finally:
        kernel32.CloseHandle(snapshot)
    if not resumed:
        raise OSError(f"Could not find suspended primary thread for build pid={process_id}")


@dataclass
class _ActiveBuildProcess:
    process: Any
    job: _WindowsBuildJob | None
    aborted: bool = False


class BuildPipelineCancelled(RuntimeError):
    """Expected terminal state after an operator abort or runner shutdown."""


class BuildProcessOwner:
    """The runner's sole active build-tree owner.

    Windows builds enter a kill-on-close Job Object immediately after launch, so
    compiler/linker/installer descendants share the root lifecycle.  POSIX is
    retained only for the bounded test seam, through an isolated process group.

    One active process per owner. A job that runs on its own thread beside the
    pipeline's (the GitHub Remote tab's Linux build) takes a ``dependent`` owner:
    its own process tree, cancelled with this one.
    """

    def __init__(
        self,
        *,
        popen_factory: Callable[..., Any] | None = None,
        windows: bool | None = None,
        job_factory: Callable[[], _WindowsBuildJob] | None = None,
        resume_windows_process: Callable[[int], None] | None = None,
    ) -> None:
        self._popen_factory = popen_factory or subprocess.Popen
        self._windows = os.name == "nt" if windows is None else windows
        self._job_factory = job_factory or _WindowsBuildJob
        self._resume_windows_process = resume_windows_process or _resume_windows_process
        self._lock = threading.Lock()
        self._active: _ActiveBuildProcess | None = None
        self._cancel_requested = False
        self._closed = False
        self._dependents: list[BuildProcessOwner] = []

    def dependent(self) -> "BuildProcessOwner":
        """A second owner with this one's launch seams, for a job on its own thread beside this owner's processes.
        Its cancel follows this owner's: a cancel or shutdown here cancels it (at once when this owner is already
        cancelled). Its own cancel or shutdown leaves this owner alone."""
        child = BuildProcessOwner(
            popen_factory=self._popen_factory,
            windows=self._windows,
            job_factory=self._job_factory,
            resume_windows_process=self._resume_windows_process,
        )
        with self._lock:
            if not self._cancel_requested:
                self._dependents.append(child)
                return child
        child.cancel()
        return child

    @property
    def cancellation_requested(self) -> bool:
        with self._lock:
            return self._cancel_requested

    def start(self, command: Sequence[str], **kwargs: Any) -> Any:
        with self._lock:
            if self._closed:
                raise BuildPipelineCancelled("Build process owner is shut down")
            if self._cancel_requested:
                raise BuildPipelineCancelled("Build pipeline was cancelled")
            if self._active is not None:
                raise RuntimeError("Build process owner already has an active process")

        job = self._job_factory() if self._windows else None
        launch_kwargs = dict(kwargs)
        if self._windows:
            launch_kwargs["creationflags"] = (
                int(launch_kwargs.get("creationflags", 0))
                | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
                | getattr(subprocess, "CREATE_SUSPENDED", 0x00000004)
            )
        else:
            launch_kwargs.setdefault("start_new_session", True)
        try:
            process = self._popen_factory(command, **launch_kwargs)
        except Exception:
            if job is not None:
                job.close()
            raise
        assigned = False
        try:
            if job is not None:
                job.assign(process)
                assigned = True
                self._resume_windows_process(int(process.pid))
        except Exception:
            try:
                if job is not None and assigned:
                    job.terminate()
                else:
                    process.kill()
                process.wait(timeout=10)
            finally:
                if job is not None:
                    job.close()
            raise
        with self._lock:
            if self._closed or self._cancel_requested:
                active = _ActiveBuildProcess(process, job, aborted=True)
            else:
                self._active = _ActiveBuildProcess(process, job)
                return process
        try:
            self._terminate(active)
            process.wait(timeout=10)
        finally:
            if job is not None:
                job.close()
        raise BuildPipelineCancelled("Build pipeline was cancelled during launch")

    def cancel(self) -> bool:
        with self._lock:
            self._cancel_requested = True
            dependents = tuple(self._dependents)
            active = self._active
            terminated = active is not None and not active.aborted
            if terminated:
                active.aborted = True
                # Job termination and Job close must share this lifecycle boundary:
                # a concurrent completion may otherwise close the native handle
                # while this cancellation is still using it.
                self._terminate(active)
        for dependent in dependents:       # outside this owner's lock: each takes its own
            dependent.cancel()
        return terminated

    def shutdown(self) -> bool:
        with self._lock:
            self._closed = True
        return self.cancel()

    def retire(self, process: Any) -> bool:
        with self._lock:
            active = self._active
            if active is None or active.process is not process:
                return False
            self._active = None
            if active.job is not None:
                active.job.close()
            return active.aborted

    def _terminate(self, active: _ActiveBuildProcess) -> None:
        if active.job is not None:
            active.job.terminate()
            return
        if self._windows:
            active.process.kill()
            return
        try:
            os.killpg(os.getpgid(active.process.pid), 9)
        except ProcessLookupError:
            pass


@dataclass(frozen=True)
class Preferences:
    auto_close: bool = True
    mode: ModeName = "venv"
    theme_id: str = FOUNDRY_DEFAULT_THEME_ID


def normalize_mode(value: str) -> ModeName:
    text = str(value).strip().lower()
    return text if text in ("venv", "github") else "normal"


def helper_mode(mode: ModeName) -> ModeName:
    """The local worker family that builds the Reddit Helper: GitHub Remote builds it with the venv worker."""
    return "venv" if mode == "github" else mode


def qrc_python_for_mode(mode: ModeName, repo_root: Path = REPO_ROOT) -> Path:
    """R148: both normal and venv workers compile using the repo-root 3.14 .venv.

    R147 redirected the normal build workers to that environment. The old
    global-python fallback for QRC was a toolchain mismatch, not a feature.
    """
    if mode not in ("normal", "venv", "github"):
        raise QrcRegenerationError(f"Unknown build mode: {mode}")
    return repo_root / ".venv" / "Scripts" / "python.exe"


def _run_qrc_with_process_owner(
    command: Sequence[str],
    *,
    cwd: str,
    check: bool,
    capture_output: bool,
    text: bool,
    process_owner: BuildProcessOwner,
) -> subprocess.CompletedProcess[str]:
    """Run the QRC sidecar inside the Foundry's one cancellable process tree."""
    del check, capture_output  # ``ensure_qrc_current`` always requests both.
    process = process_owner.start(
        command,
        cwd=cwd,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=text,
        **_windows_subprocess_kwargs(),
    )
    try:
        stdout, stderr = process.communicate()
        returncode = process.returncode
    finally:
        aborted = process_owner.retire(process)
    if aborted or process_owner.cancellation_requested:
        raise BuildPipelineCancelled("Build pipeline was cancelled during QRC regeneration")
    return subprocess.CompletedProcess(command, returncode, stdout, stderr)


def ensure_selected_qrc_current(
    mode: ModeName,
    process_owner: BuildProcessOwner,
    repo_root: Path = REPO_ROOT,
) -> tuple[QrcStatus, ...]:
    """Regenerate the ownership-scoped binary resource packs once per Foundry run."""
    prepare_qrc_environment(mode, process_owner, repo_root)
    python_executable = qrc_python_for_mode(mode, repo_root)
    return ensure_qrc_targets_current(
        python_executable=python_executable,
        targets=resource_targets(repo_root),
        run=lambda command, **kwargs: _run_qrc_with_process_owner(
            command,
            process_owner=process_owner,
            **kwargs,
        ),
    )


def prepare_qrc_environment(
    mode: ModeName, process_owner: BuildProcessOwner, repo_root: Path = REPO_ROOT,
) -> None:
    """Use the canonical venv bootstrap before either mode's resource prerequisite.

    Fresh checkouts and changed requirements must still get the worker's ordinary
    environment preparation. The explicit preparation-only switch returns before
    build-directory mutation or compilation; the same cancellation owner covers it.
    """
    if mode not in ("normal", "venv"):
        raise QrcRegenerationError(f"Unknown build mode: {mode}")
    pwsh = _find_pwsh()
    if pwsh is None:
        raise QrcRegenerationError("PowerShell 7 is required to prepare the selected venv")
    result = _run_qrc_with_process_owner(
        [str(pwsh), "-NoProfile", "-File",
         str(repo_root / "scripts" / "venv" / "build_nuitka.ps1"),
         "-PrepareEnvironmentOnly", "-Console"],
        cwd=str(repo_root), check=False, capture_output=True, text=True,
        process_owner=process_owner,
    )
    if result.returncode:
        raise QrcRegenerationError(
            f"Selected venv preparation failed ({result.returncode}): "
            f"{result.stdout}\n{result.stderr}"
        )


def jobs_for_mode(mode: ModeName, repo_root: Path = REPO_ROOT) -> tuple[Job, ...]:
    if mode == "github":
        return _github_jobs(repo_root)
    scripts_dir = repo_root / "scripts"
    worker_dir = scripts_dir / "venv" if mode == "venv" else scripts_dir
    release_dir = repo_root / "release"
    installers_dir = release_dir / "installers"
    return (
        Job(
            "screensaver",
            "Screensaver + Diagnostic",
            "powershell",
            worker_dir / "build_nuitka.ps1",
            release_dir / "screensaver",
            release_dir / "screensaver" / "SRPSS_Screensaver.scr",
            # One compile: the worker publishes the same binary as SRPSS_Screensaver_Diagnostic.scr, whose
            # name selects the diagnostic flavour (core/build_profile.py).
            companion_artifacts=(release_dir / "diagnostic" / "SRPSS_Screensaver_Diagnostic.scr",),
        ),
        Job(
            "dashboard",
            "Dashboard",
            "powershell",
            worker_dir / "build_nuitka_dashboard_onedir.ps1",
            release_dir / "dashboard",
            release_dir / "dashboard" / "SRPSS_Dashboard.exe",
        ),
        Job(
            "reddit_helper",
            "Reddit Helper",
            "powershell",
            worker_dir / "build_reddit_helper.ps1",
            release_dir / "reddit_helper",
            release_dir / "reddit_helper" / "SRPSS_RedditHelper.exe",
        ),
        Job(
            "screensaver_installer",
            "Screensaver Installer",
            "inno",
            scripts_dir / "SRPSS_Screensaver_Installer.iss",
            installers_dir,
            installers_dir / "Setup_SRPSS_Screensaver_Win-x64.exe",
        ),
        Job(
            "dashboard_installer",
            "Dashboard Installer",
            "inno",
            scripts_dir / "SRPSS_Dashboard_Installer.iss",
            installers_dir,
            installers_dir / "Setup_SRPSS_Dashboard_Win-x64.exe",
        ),
        # Optional: builds on a GitHub Ubuntu runner through the GitHub CLI (no WSL,
        # Hyper-V or Docker) and downloads the tarball (Docs/Guides/Linux_Guide.md §7).
        Job(
            "linux_screensaver",
            "Linux Screensaver (GitHub runner)",
            "powershell",
            scripts_dir / "linux" / "build_from_windows.ps1",
            release_dir / "linux",
            release_dir / "linux" / f"SRPSS-{APP_VERSION}-linux-screensaver-x86_64.tar.gz",
            default_selected=False,
        ),
    )


def _github_jobs(repo_root: Path) -> tuple[Job, ...]:
    """GitHub Remote: the two Nuitka products build on GitHub (the venv workers, same outputs); the Reddit Helper
    and the installers stay local and are the venv mode's own jobs, unchanged: an installer compiles whatever
    ``release/`` holds, exactly as on the venv tab (operator, 8 Nov: "It's supposed to be local, github has no say"),
    after this run's GitHub products are published when they are selected. The optional Linux screensaver and the
    GitHub-only Linux Dashboard (a default) each use the same ``scripts/linux/build_from_windows.ps1`` with a separate
    profile, artifact and GitHub run, on the pre-flight's pinned commit (``_job_arguments``).

    The native modules compile on GitHub through their one workflow (``native-module.yml``, Current_Plan.md item 8b)
    and are validated and published into ``release/<key>`` like a product: ``native_module`` is the product's native
    core (``native/core``). Both cores are defaults with the Linux Dashboard (the operator, 8 Dec 2026: "Build runners
    defaults needs to include both cores and the linux dashboard"); no standalone module installer is offered."""
    from tools import github_remote_build as remote

    by_key = {job.key: job for job in jobs_for_mode("venv", repo_root)}
    workflow = repo_root / ".github" / "workflows" / "windows-build.yml"
    names = {"native_module": "Native Core Module (GitHub)",
             "native_module_linux": "Linux Native Core Module (GitHub)"}
    native_jobs = tuple(
        Job(
            target.key,
            names[target.key],
            "github",
            repo_root / ".github" / "workflows" / target.workflow,
            repo_root / "release" / target.payload_dirs[0],
            repo_root / "release" / target.primary,
        )
        for target in remote.MODULE_TARGETS.values()
    )
    return (
        replace(by_key["screensaver"], name="Screensaver + Diagnostic (GitHub)", kind="github", script=workflow),
        replace(by_key["dashboard"], name="Dashboard (GitHub)", kind="github", script=workflow),
        replace(by_key["reddit_helper"], name="Reddit Helper (local)"),
        replace(by_key["screensaver_installer"], name="Screensaver Installer (local)"),
        replace(by_key["dashboard_installer"], name="Dashboard Installer (local)"),
        by_key["linux_screensaver"],
        Job(
            "linux_dashboard",
            "Linux Dashboard (GitHub runner)",
            "powershell",
            repo_root / "scripts" / "linux" / "build_from_windows.ps1",
            repo_root / "release" / "linux",
            repo_root / "release" / "linux" / f"SRPSS-{APP_VERSION}-linux-dashboard-x86_64.tar.gz",
        ),
        *native_jobs,
    )


def _linux_native_run_id(repo_root: Path) -> str:
    manifest_path = repo_root / "release" / "linux" / "native_module" / "remote_build_manifest.json"
    try:
        native_id = json.loads(manifest_path.read_text(encoding="utf-8"))["github_run_id"]
    except (OSError, ValueError, KeyError, TypeError) as exc:
        raise ValueError(f"Linux build requires an accepted native run manifest: {exc}") from exc
    if not isinstance(native_id, str) or not re.fullmatch(r"[1-9][0-9]*", native_id):
        raise ValueError("Linux build requires a valid explicit native run ID")
    return native_id


def _job_arguments(job: Job, preflight: PreflightResult) -> list[str]:
    """Worker arguments a job takes from the pre-flight: the Linux build on GitHub Remote builds the pinned commit."""
    commit = preflight.remote_commit
    if job.key in {"linux_screensaver", "linux_dashboard"}:
        arguments = ["-Profile", "dashboard"] if job.key == "linux_dashboard" else []
        native_id = _linux_native_run_id(REPO_ROOT)
        arguments += ["-NativeRunId", native_id]
        if commit is not None:
            arguments += ["-Branch", str(commit.branch), "-Commit", str(commit.sha)]
        return arguments
    return []


_LINUX_RUN_ID = re.compile(r"\[LINUX-BUILD\] Following run (\d+)")
_LINUX_TAG = re.compile(r"\[LINUX-BUILD\] Pushing temporary tag (linux-build/\S+)(?: at \S+ \(([0-9a-f]{7,40})\))?")
_LINUX_TOKEN = re.compile(r"\(run token (srpss-[0-9A-Za-z-]+)\)")
_LINUX_DISPATCH = re.compile(r"\[LINUX-BUILD\] Dispatching \S+ on \S+ at ([0-9a-f]{40})")
_LINUX_STARTED = re.compile(r"^Started: (\S+)$", re.MULTILINE)
_LINUX_WORKFLOW = "linux-build.yml"


class LinuxDispatchAdmission:
    """One subprocess's canonical dispatch identity and visibility acknowledgement."""

    def __init__(self, commit: str, profile: str) -> None:
        self.commit = commit
        self.profile = profile
        self.ready = threading.Event()
        self.dispatched = False
        self.run_id: str | None = None
        self.token = ""
        self.error = ""
        self.result: JobResult | None = None

    def observe(self, line: str) -> None:
        dispatch = _LINUX_DISPATCH.search(line)
        if "[LINUX-BUILD] Dispatching " in line:
            self.dispatched = True
            token = _LINUX_TOKEN.search(line)
            if (dispatch is None or dispatch.group(1) != self.commit or token is None or not re.fullmatch(
                    rf"srpss-\d{{8}}-\d{{6}}-\d{{3}}-{self.profile}", token.group(1))):
                self.error = "Linux dispatch receipt does not match the pinned commit/profile/token"
                self.ready.set()
            else:
                self.token = token.group(1)
        following = _LINUX_RUN_ID.search(line)
        if following:
            if not self.dispatched or not self.token or self.error or int(following.group(1)) <= 0:
                self.error = "Linux run acknowledgement has no matching dispatch identity"
            else:
                self.run_id = following.group(1)
            self.ready.set()

    def finish(self, result: JobResult | None) -> None:
        self.result = result
        self.ready.set()

    def permits_next(self) -> bool:
        # A failure before the script logged any dispatch cannot have accepted a run.
        return bool(not self.error and (self.run_id or (
            not self.dispatched and self.result is not None and self.result.returncode != 0)))


def _job_started_utc(text: str) -> datetime | None:
    """The job's local start (``run_job``'s header) in UTC, less the script's own 5 s margin."""
    from datetime import timedelta, timezone

    match = _LINUX_STARTED.search(text)
    try:
        started = datetime.fromisoformat(match.group(1)) if match else None
    except ValueError:
        return None
    if started is None:
        return None
    return started.astimezone(timezone.utc) - timedelta(seconds=5)


def _stop_linux_github_run(log_path: Path) -> str:
    """After an operator stop of the Linux job: its worker was killed before its own cleanup, so cancel the GitHub run
    it started and delete a temporary tag it pushed (named in its log). The run is the one it followed; before that
    line (a stop during the dispatch or the run lookup, A11-L4) it is found as the script itself finds it: a dispatch
    with a run token (the Remote tab) by the token in the run's display title, a plain dispatch (the other tabs) as
    the newest unfinished dispatch run of its commit created since the job started, and a tag's push run by the tag
    (GitHub names a tag push run's head branch after the tag). Plain bounded calls: the process owner is cancelled by
    now. Returns what was done, for the job's detail."""
    try:
        text = log_path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""
    from tools import github_remote_build as remote

    def call(args: list[str]) -> subprocess.CompletedProcess | None:
        try:
            return subprocess.run(args, cwd=str(REPO_ROOT), capture_output=True, text=True, timeout=60,
                                  env=remote.cli_environment(), **_windows_subprocess_kwargs())
        except (OSError, subprocess.TimeoutExpired):
            return None

    def listed_runs(args: list[str]) -> list[dict] | None:
        completed = call(["gh", "run", "list", "--workflow", _LINUX_WORKFLOW, *args])
        if completed is None or completed.returncode:
            return None
        try:
            runs = json.loads(completed.stdout or "[]")
        except ValueError:
            return None
        return runs if isinstance(runs, list) else None

    notes: list[str] = []
    run = _LINUX_RUN_ID.search(text)
    token = _LINUX_TOKEN.search(text)
    dispatch = _LINUX_DISPATCH.search(text)
    tag = _LINUX_TAG.search(text)
    run_ids: list[str] = []
    if run:
        run_ids.append(run.group(1))
    elif token:
        runs = listed_runs(["--event", "workflow_dispatch", "--limit", "30", "--json", "databaseId,displayTitle"])
        found = [str(item.get("databaseId")) for item in runs or () if token.group(1) in str(item.get("displayTitle"))]
        if found:
            run_ids.append(found[0])
        else:
            notes.append(f"its run (token {token.group(1)}) was not found to cancel; check the Actions tab")
    elif dispatch:
        since = _job_started_utc(text)
        runs = listed_runs(["--event", "workflow_dispatch", "--commit", dispatch.group(1), "--limit", "5",
                            "--json", "databaseId,createdAt,status"])
        found = []
        for item in runs or ():
            try:
                created = datetime.fromisoformat(str(item.get("createdAt", "")).replace("Z", "+00:00"))
            except ValueError:
                continue
            if since is not None and created >= since and item.get("status") != "completed":
                found.append((created, str(item.get("databaseId"))))
        if found:
            run_ids.append(max(found)[1])
        else:
            notes.append(f"its run (commit {dispatch.group(1)[:12]}) was not found to cancel; check the Actions tab")
    elif tag:
        commit = ["--commit", tag.group(2)] if tag.group(2) and len(tag.group(2)) == 40 else []
        runs = listed_runs(["--event", "push", *commit, "--limit", "20", "--json", "databaseId,headBranch"])
        found = [str(item.get("databaseId")) for item in runs or () if item.get("headBranch") == tag.group(1)]
        if found:
            run_ids.append(found[0])
        else:
            notes.append(f"the push run of {tag.group(1)} was not found to cancel; check the Actions tab")
    steps = [(f"GitHub run {run_id} cancelled", ["gh", "run", "cancel", run_id]) for run_id in run_ids]
    if tag:
        steps.append((f"temporary tag {tag.group(1)} deleted", ["git", "push", "origin", f":refs/tags/{tag.group(1)}"]))
    for done_note, args in steps:
        completed = call(args)
        done = completed is not None and completed.returncode == 0
        notes.append(done_note if done else f"cleanup failed, run: {' '.join(args)}")
    return "; ".join(notes)


def _github_preflight(result: PreflightResult, jobs: Sequence[Job], repo_root: Path) -> None:
    from tools import github_remote_build as remote

    # The Linux build is a GitHub run too (its worker follows it): the same CLI, sign-in, policy and commit apply.
    remote_jobs = {job.key for job in jobs if job.kind == "github" or job.key in {"linux_screensaver", "linux_dashboard"}}
    native_keys = {job.key for job in jobs if job.key in remote.MODULE_TARGETS}
    if shutil.which("gh") is None:
        result.errors.append("GitHub Remote: GitHub CLI (gh) not found; winget install GitHub.cli, then gh auth login")
        result.unavailable_jobs.update(remote_jobs)
    else:
        cli = remote.GitHubCli()
        if not cli.signed_in():
            result.errors.append("GitHub Remote: the GitHub CLI is not signed in; run gh auth login")
            result.unavailable_jobs.update(remote_jobs)
        elif not cli.workflow_registered():
            result.errors.append(
                f"GitHub Remote: GitHub does not list {remote.WORKFLOW_FILE} yet; it must be on the default branch"
            )
            result.unavailable_jobs.update(remote_jobs)
        elif problem := cli.actions_policy_problem():
            result.errors.append(f"GitHub Remote: GitHub would refuse to start the workflow: {problem}")
            result.unavailable_jobs.update(remote_jobs)
        else:
            for workflow in dict.fromkeys(remote.MODULE_TARGETS[key].workflow for key in native_keys):
                if not cli.workflow_registered(workflow):
                    result.warnings.append(f"Native Module: GitHub does not list {workflow} yet; it must "
                                           "be on the default branch")
                    result.unavailable_jobs.update(key for key in native_keys
                                                   if remote.MODULE_TARGETS[key].workflow == workflow)
    try:
        commit = remote.resolve_pushed_commit(repo_root)
    except remote.RemoteBuildError as exc:
        result.errors.append(f"GitHub Remote: {exc}")
        result.unavailable_jobs.update(remote_jobs)
        return
    result.remote_commit = commit
    result.notes.append(f"GitHub builds {commit.describe()}")
    if native_keys and not commit.matches_local_head:
        # A module is tested against the work it was built from: refused, never the pushed tip in its place.
        result.warnings.append(f"Native Module: local HEAD {commit.local_head[:8]} is not pushed (origin/"
                               f"{commit.branch} is {commit.short}); push it to build the module")
        result.unavailable_jobs.update(native_keys)
    if not commit.matches_local_head:
        result.warnings.append(
            f"Local HEAD {commit.local_head[:8]} is not origin/{commit.branch}: GitHub builds the pushed commit "
            f"{commit.short}; push first to build local commits"
        )
    if commit.uncommitted:
        result.warnings.append(
            f"{len(commit.uncommitted)} uncommitted change(s) are not in the GitHub build "
            f"(e.g. {commit.uncommitted[0]}); installers refuse mismatched inputs"
        )


def _owner_gh_runner(process_owner: BuildProcessOwner):
    """Run GitHub CLI calls inside the Foundry's cancellable process tree (Emergency Stop ends a hung call)."""
    from tools import github_remote_build as remote

    def run(args: Sequence[str], timeout: float | None = None) -> subprocess.CompletedProcess:
        try:
            process = process_owner.start(
                list(args), cwd=str(REPO_ROOT), stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                encoding="utf-8", errors="replace", env=remote.cli_environment(), **_windows_subprocess_kwargs(),
            )
        except BuildPipelineCancelled as exc:
            raise remote.RemoteCancelled(str(exc)) from exc
        timed_out = False
        try:
            try:
                stdout, stderr = process.communicate(timeout=timeout)
            except subprocess.TimeoutExpired:
                timed_out = True
                process.kill()
                stdout, stderr = process.communicate()
        finally:
            aborted = process_owner.retire(process)
        if aborted:
            raise remote.RemoteCancelled("Cancelled by operator")
        if timed_out:
            return subprocess.CompletedProcess(list(args), 124, stdout, f"{stderr or ''}\ntimed out after {timeout}s")
        return subprocess.CompletedProcess(list(args), process.returncode, stdout, stderr)

    return run


def _find_iscc(override: Path | None = None) -> Path | None:
    """Inno Setup's console compiler: ``override`` (the ``--iscc`` argument, the only override) when it names an
    existing ISCC.exe, else the Inno Setup 7 then 6 install folders, else PATH."""
    if override is not None:
        candidate = Path(override)
        if candidate.is_file() and candidate.name.lower() == "iscc.exe":
            return candidate

    candidate = next((path for path in ISCC_CANDIDATES if path.is_file()), None)
    if candidate is not None:
        return candidate

    resolved = shutil.which("ISCC.exe") or shutil.which("ISCC")
    return Path(resolved) if resolved else None


def _parse_iscc_version_output(output: str) -> tuple[int, int, int] | None:
    match = re.search(r"(?<!\d)(\d+)\.(\d+)(?:\.(\d+))?", str(output or ""))
    if match is None:
        return None
    return (
        int(match.group(1)),
        int(match.group(2)),
        int(match.group(3) or 0),
    )


def _query_iscc_version(iscc: Path) -> tuple[int, int, int] | None:
    """Read the compiler engine version without compiling any installer."""
    try:
        completed = subprocess.run(
            [str(iscc), "--version"],
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            check=False,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=5,
            **_windows_subprocess_kwargs(),
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    if completed.returncode != 0:
        return None
    return _parse_iscc_version_output(completed.stdout)


def _find_pwsh() -> Path | None:
    resolved = shutil.which("pwsh")
    return Path(resolved) if resolved else None


def run_preflight(mode: ModeName, repo_root: Path = REPO_ROOT, *, iscc_override: Path | None = None) -> PreflightResult:
    iscc = _find_iscc(iscc_override)
    result = PreflightResult(
        pwsh=_find_pwsh(),
        iscc=iscc,
        iscc_version=_query_iscc_version(iscc) if iscc is not None else None,
    )
    jobs = jobs_for_mode(mode, repo_root)

    for issue in audit_defaults_authority(repo_root):
        result.errors.append(f"Defaults authority: {issue.render()}")
    from tools.check_defaults_authority import private_field_issues
    for issue in private_field_issues():
        result.errors.append(f"Defaults privacy: {issue}")
    for issue in audit_qml_source_contract(repo_root):
        result.errors.append(f"QML source contract: {issue.render(repo_root)}")

    for job in jobs:
        if not job.script.is_file():
            result.unavailable_jobs.add(job.key)
            if job.default_selected:
                result.errors.append(f"{job.name}: missing {job.script}")

    if result.pwsh is None:
        result.errors.append("PowerShell 7 (pwsh.exe) is not available on PATH")
        result.unavailable_jobs.update(
            job.key for job in jobs if job.kind == "powershell"
        )
    if result.iscc is None:
        result.errors.append("Supported Inno Setup console compiler (ISCC.exe, 6.7.2+) was not found")
        result.unavailable_jobs.update(job.key for job in jobs if job.kind == "inno")
    elif result.iscc_version is None:
        result.errors.append(
            f"Could not determine Inno Setup compiler version: {result.iscc}"
        )
        result.unavailable_jobs.update(job.key for job in jobs if job.kind == "inno")
    elif result.iscc_version < MIN_ISCC_VERSION:
        found = ".".join(str(part) for part in result.iscc_version)
        result.errors.append(
            f"Inno Setup 6.7.2 or newer is required; found {found} at {result.iscc}"
        )
        result.unavailable_jobs.update(job.key for job in jobs if job.kind == "inno")

    if mode == "github":
        _github_preflight(result, jobs, repo_root)

    linux_jobs = {job.key for job in jobs if job.key in {"linux_screensaver", "linux_dashboard"}}
    if linux_jobs:
        try:
            _linux_native_run_id(repo_root)
        except ValueError as exc:
            result.unavailable_jobs.update(linux_jobs)
            result.warnings.append(str(exc))
    if linux_jobs and shutil.which("gh") is None:
        result.unavailable_jobs.update(linux_jobs)
        result.warnings.append("Linux GitHub builds: GitHub CLI (gh) not found; winget install GitHub.cli")

    if not (repo_root / ".venv").is_dir():
        result.warnings.append(
            "Repo-root Python 3.14 .venv is absent; both build modes prepare the same environment"
        )

    required_assets = (
        repo_root / "SRPSS.ico",
        repo_root / "ui" / "assets" / "installer" / "SRPSSWizard.png",
        repo_root / "ui" / "resources" / "assets.qrc",
        repo_root / "ui" / "resources" / "onboarding_assets.qrc",
        repo_root / "resources" / "tutuogg.ogg",
        repo_root / "resources" / "jedimodeyall.mp3",
        repo_root / "assets" / "textures" / "waveform_floor" / "concrete_albedo.png",
        repo_root / "assets" / "textures" / "waveform_floor" / "concrete_roughness.png",
        repo_root / "assets" / "textures" / "waveform_floor" / "wet_surface_height.png",
        repo_root / "assets" / "production" / "studio_clips" / "clips.json",
        repo_root / "assets" / "production" / "studio_clips" / "rag_doll.srclip",
        repo_root / "assets" / "production" / "studio_clips" / "human.srclip",
        repo_root / "assets" / "production" / "studio_clips" / "growing_pains.srclip",
        repo_root / "ui" / "studio" / "qml" / "StudioShell.qml",
        repo_root / "rendering" / "quick" / "qml" / "DisplayScene.qml",
        repo_root / "rendering" / "quick" / "qml" / "FriendPulsePresentation.qml",
        repo_root / "rendering" / "quick" / "qml" / "SystemStatsPresentation.qml",
        repo_root / "rendering" / "quick" / "qml" / "VisualizerPresentation.qml",
        repo_root / "rendering" / "quick" / "qml" / "WidgetInteractionGlow.qml",
        repo_root / "rendering" / "quick" / "qml" / "WidgetHoverEditGlyphs.qml",
        repo_root / "rendering" / "quick" / "qml" / "shaders" / "widget_glow.frag.qsb",
        repo_root / "rendering" / "quick" / "qml" / "MaterialSurface.qml",
        repo_root / "rendering" / "quick" / "qml" / "shaders" / "surface_material.vert.qsb",
        repo_root / "rendering" / "quick" / "qml" / "shaders" / "surface_material.frag.qsb",
        # The native core loads a Visualizer mode's fragment pack at run time (N2.5's standing port rule).
        repo_root / "widgets" / "spotify_visualizer" / "shaders" / "spectrum.frag.qsb",
        # PyInstaller toolchain pins for the (default-selected) Reddit Helper job.
        repo_root / "build_deps" / "requirements_helper.txt",
    )
    for asset in required_assets:
        if not asset.is_file():
            result.errors.append(f"Required build asset is missing: {asset}")

    required_asset_dirs = (
        repo_root / "themes",
        repo_root / "themes" / "widgets",
        repo_root / "presets" / "visualizer_modes",
        repo_root / "widgets" / "spotify_visualizer" / "shaders",
    )
    for directory in required_asset_dirs:
        if not directory.is_dir():
            result.errors.append(f"Required product asset directory is missing: {directory}")

    if (repo_root / "themes").is_dir() and not any((repo_root / "themes").glob("*.srtheme")):
        result.errors.append("No shipped Settings .srtheme files were found under themes")
    if (repo_root / "themes" / "widgets").is_dir() and not any(
        (repo_root / "themes" / "widgets").glob("*.srwtheme")
    ):
        result.errors.append("No shipped Widget .srwtheme files were found under themes/widgets")
    if (repo_root / "presets" / "visualizer_modes").is_dir() and not any(
        (repo_root / "presets" / "visualizer_modes").rglob("*.json")
    ):
        result.errors.append("No shipped visualizer preset JSON files were found")

    requirements_path = repo_root / "requirements.txt"
    if not requirements_path.is_file():
        result.errors.append(f"Pinned product requirements are missing: {requirements_path}")
    else:
        def _canonical_distribution(name: str) -> str:
            # PEP 503 name normalization so dotted/underscored frozen names
            # (e.g. ``winrt-Windows.Media.Control``, ``PySide6_Addons`` as emitted
            # verbatim by ``pip freeze``) compare equal to their canonical
            # distribution names.
            return re.sub(r"[-_.]+", "-", name).casefold()

        requirement_names: set[str] = set()
        for raw_line in requirements_path.read_text(encoding="utf-8").splitlines():
            line = raw_line.split("#", 1)[0].strip()
            if not line:
                continue
            name = re.split(r"[<>=!~\[]", line, maxsplit=1)[0].strip()
            if name:
                requirement_names.add(_canonical_distribution(name))
        required_distributions = {
            _canonical_distribution(dist)
            for dist in (
                "pyside6",
                "pyside6_addons",
                "pyside6_essentials",
                "shiboken6",
                "pyopengl",
                "pyaudiowpatch",
                "sounddevice",
                "winrt-windows-media-control",
                "winrt-windows-storage-streams",
            )
        }
        missing_distributions = sorted(required_distributions - requirement_names)
        if missing_distributions:
            result.errors.append(
                "requirements.txt is missing frozen-runtime dependencies: "
                + ", ".join(missing_distributions)
            )

    from tools import github_remote_build as remote

    for job in jobs:
        # An installer moved into release/gitpack by the last batch is collected, not missing.
        if (job.default_selected and not job.expected_artifact.exists()
                and not remote.gitpack_has(job.output_dir.parent, job.key)):
            result.warnings.append(f"{job.name}: output does not exist yet")

    return result


def preferences_path() -> Path:
    return _build_runner_data_dir() / "preferences.json"


def load_preferences(path: Path | None = None) -> Preferences:
    target = path or preferences_path()
    try:
        payload = json.loads(target.read_text(encoding="utf-8"))
        if not isinstance(payload, dict):
            raise ValueError("preferences root is not an object")
        return Preferences(
            auto_close=bool(payload.get("auto_close", True)),
            mode=normalize_mode(str(payload.get("mode", "venv"))),
            theme_id=str(payload.get("theme_id", FOUNDRY_DEFAULT_THEME_ID) or FOUNDRY_DEFAULT_THEME_ID),
        )
    except (OSError, ValueError, TypeError, json.JSONDecodeError):
        return Preferences()


def save_preferences(preferences: Preferences, path: Path | None = None) -> bool:
    target = path or preferences_path()
    tmp_path = target.with_name(f".{target.name}.{os.getpid()}.tmp")
    payload = {
        "schema_version": 2,
        "auto_close": bool(preferences.auto_close),
        "mode": preferences.mode,
        "theme_id": preferences.theme_id,
    }
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        tmp_path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
        tmp_path.replace(target)
        return True
    except OSError:
        return False
    finally:
        try:
            tmp_path.unlink(missing_ok=True)
        except OSError:
            pass


def helper_input_paths(
    mode: ModeName,
    repo_root: Path = REPO_ROOT,
) -> tuple[Path, ...]:
    paths: set[Path] = {
        repo_root / "helpers" / "reddit_helper_worker.py",
        repo_root / "core" / "constants" / "timing.py",
        repo_root / "core" / "logging" / "logger.py",
        repo_root / "core" / "dashboard.py",
        repo_root / "core" / "windows" / "browser_window_routing.py",
        # The magnet admission rule is shared with the saver side.
        repo_root / "core" / "feeds" / "__init__.py",
        repo_root / "core" / "feeds" / "magnet.py",
        repo_root / "build_deps" / "requirements_helper.txt",
        repo_root / "tools" / "build_layout.ps1",
        repo_root / "versioning.py",
        repo_root / "SRPSS.ico",
    }
    paths.update((repo_root / "core" / "windows").glob("reddit_helper*.py"))
    helper_job = next(job for job in jobs_for_mode(mode, repo_root) if job.key == "reddit_helper")
    paths.add(helper_job.script)
    return tuple(sorted((path for path in paths if path.is_file()), key=lambda item: str(item).lower()))


def helper_fingerprint(mode: ModeName, repo_root: Path = REPO_ROOT) -> tuple[str, int]:
    mode = helper_mode(mode)
    digest = hashlib.sha256()
    digest.update(f"schema=1\nmode={mode}\n".encode("utf-8"))
    paths = helper_input_paths(mode, repo_root)
    for path in paths:
        try:
            relative = path.relative_to(repo_root).as_posix()
        except ValueError:
            relative = str(path)
        digest.update(relative.encode("utf-8", errors="replace"))
        digest.update(b"\0")
        digest.update(path.read_bytes())
        digest.update(b"\0")
    return digest.hexdigest(), len(paths)


def helper_bundle_fingerprint(bundle_dir: Path) -> tuple[str, int, int] | None:
    if not bundle_dir.is_dir():
        return None
    files = sorted(
        (path for path in bundle_dir.rglob("*") if path.is_file()),
        key=lambda path: path.relative_to(bundle_dir).as_posix().casefold(),
    )
    if not files:
        return None

    digest = hashlib.sha256()
    digest.update(b"srpss-reddit-helper-bundle-v1\0")
    total_size = 0
    try:
        for path in files:
            relative = path.relative_to(bundle_dir).as_posix()
            digest.update(relative.encode("utf-8", errors="replace"))
            digest.update(b"\0")
            with path.open("rb") as handle:
                while chunk := handle.read(1024 * 1024):
                    digest.update(chunk)
                    total_size += len(chunk)
            digest.update(b"\0")
    except OSError:
        return None
    return digest.hexdigest(), len(files), total_size


def _load_helper_build_record(state_path: Path = HELPER_STATE_PATH) -> dict:
    try:
        payload = json.loads(state_path.read_text(encoding="utf-8"))
        return payload if isinstance(payload, dict) else {}
    except (OSError, ValueError, TypeError, json.JSONDecodeError):
        return {}


def helper_build_status(
    mode: ModeName,
    repo_root: Path = REPO_ROOT,
    *,
    state_path: Path | None = None,
) -> HelperBuildStatus:
    mode = helper_mode(mode)
    fingerprint, input_count = helper_fingerprint(mode, repo_root)
    artifact = repo_root / "release" / "reddit_helper" / "SRPSS_RedditHelper.exe"
    record_path = state_path or helper_state_path(repo_root)
    record = _load_helper_build_record(record_path)

    if not artifact.is_file():
        return HelperBuildStatus(True, "Output missing — rebuild required", fingerprint, input_count)
    if record.get("schema_version") != 2:
        return HelperBuildStatus(
            True,
            "No trusted build fingerprint — rebuild recommended",
            fingerprint,
            input_count,
        )
    if record.get("mode") != mode:
        return HelperBuildStatus(
            True,
            f"Last helper build used {record.get('mode', 'another')} mode",
            fingerprint,
            input_count,
        )
    if record.get("fingerprint") != fingerprint:
        return HelperBuildStatus(True, "Helper inputs changed — rebuild selected", fingerprint, input_count)
    bundle_record = helper_bundle_fingerprint(artifact.parent)
    if bundle_record is None:
        return HelperBuildStatus(
            True,
            "Helper output is unreadable — rebuild selected",
            fingerprint,
            input_count,
        )
    bundle_hash, file_count, bundle_size = bundle_record
    if (
        record.get("bundle_sha256") != bundle_hash
        or record.get("bundle_file_count") != file_count
        or record.get("bundle_size") != bundle_size
    ):
        return HelperBuildStatus(
            True,
            "Published helper payload changed — rebuild selected",
            fingerprint,
            input_count,
        )
    return HelperBuildStatus(False, "Helper inputs unchanged — rebuild optional", fingerprint, input_count)


def record_helper_build(
    mode: ModeName,
    fingerprint: str,
    artifact: Path = HELPER_ARTIFACT,
    state_path: Path = HELPER_STATE_PATH,
) -> bool:
    mode = helper_mode(mode)
    if not artifact.is_file():
        return False
    bundle_record = helper_bundle_fingerprint(artifact.parent)
    if bundle_record is None:
        return False
    bundle_hash, file_count, bundle_size = bundle_record
    payload = {
        "schema_version": 2,
        "mode": mode,
        "fingerprint": fingerprint,
        "artifact": str(artifact),
        "artifact_size": artifact.stat().st_size,
        "bundle_sha256": bundle_hash,
        "bundle_file_count": file_count,
        "bundle_size": bundle_size,
        "recorded_at": time.time(),
    }
    tmp_path = state_path.with_name(f".{state_path.name}.{os.getpid()}.tmp")
    try:
        state_path.parent.mkdir(parents=True, exist_ok=True)
        tmp_path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
        tmp_path.replace(state_path)
        return True
    except OSError:
        return False
    finally:
        try:
            tmp_path.unlink(missing_ok=True)
        except OSError:
            pass


def stamp_iss_version(path: Path, version: str = APP_VERSION) -> None:
    text = path.read_text(encoding="utf-8")
    updated = re.sub(
        r"^(AppVersion|VersionInfoVersion)=.*$",
        lambda match: f"{match.group(1)}={version}",
        text,
        flags=re.MULTILINE,
    )
    if updated != text:
        path.write_text(updated, encoding="utf-8")


def _windows_subprocess_kwargs() -> dict:
    if os.name != "nt":
        return {}
    startupinfo = subprocess.STARTUPINFO()
    startupinfo.dwFlags |= subprocess.STARTF_USESHOWWINDOW
    startupinfo.wShowWindow = 6
    return {
        "creationflags": getattr(subprocess, "CREATE_NO_WINDOW", 0),
        "startupinfo": startupinfo,
    }


def _safe_slug(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", value.lower()).strip("_") or "job"


def clear_batch_receipts(job_keys: Iterable[str], evidence_dir: Path | None = None) -> tuple[Path, ...]:
    """The start of a batch: clear the build evidence folder's receipts for the jobs about to be built (the Build
    Runner's one cleanup; a job outside the batch keeps its last receipts, which the installer guard reads)."""
    from tools import github_remote_build as remote
    return remote.clear_batch_receipts(EVIDENCE_DIR if evidence_dir is None else evidence_dir,
                                       tuple(_safe_slug(key) for key in job_keys))


def _clear_previous_product_output(
    job: Job,
    *,
    attempts: int = 4,
    delay_seconds: float = 0.2,
) -> None:
    """Clear a worker-owned published payload before expensive compilation.

    A locked old SCR/EXE must fail here, not after Nuitka has spent minutes
    compiling and then discovered it cannot replace the published artifact.
    The worker repeats the same ownership check for direct-script use; this
    runner-side guard also prevents a stale artifact from satisfying the footer.
    """

    if job.key in {"linux_screensaver", "linux_dashboard"}:
        # Linux products share this directory with accepted native inputs and peer outputs.
        # The remote worker publishes just this profile's archive; it does not own the parent.
        job.expected_artifact.unlink(missing_ok=True)
        return
    targets = dict.fromkeys((job.output_dir, *(artifact.parent for artifact in job.companion_artifacts)))
    for target in targets:
        _clear_output_directory(target, attempts=attempts, delay_seconds=delay_seconds)


def _clear_output_directory(target: Path, *, attempts: int, delay_seconds: float) -> None:
    if not target.exists():
        return

    last_error: OSError | None = None
    for attempt in range(max(1, int(attempts))):
        try:
            if target.is_dir() and not target.is_symlink():
                shutil.rmtree(target)
            else:
                target.unlink(missing_ok=True)
            return
        except OSError as exc:
            last_error = exc
            if attempt + 1 >= max(1, int(attempts)):
                break
            time.sleep(max(0.0, float(delay_seconds)))

    assert last_error is not None
    raise last_error


# The installer input the build evidence covers: installer job -> (the product job whose evidence ZIP records it, its
# path under ``release/``). The installers also package files the evidence does not hash (the Reddit Helper, the rest of
# the Dashboard folder); the product's own published artifact is the one input every evidence ZIP identifies.
INSTALLER_INPUTS: dict[str, tuple[str, str]] = {
    "screensaver_installer": ("screensaver", "screensaver/SRPSS_Screensaver.scr"),
    "dashboard_installer": ("dashboard", "dashboard/SRPSS_Dashboard.exe"),
}


def installer_input_problem(job: Job, log_dir: Path) -> str | None:
    """Why this installer must not compile (None: its inputs are the validated build's).

    Before ISCC, the installer's input is hashed and compared with ``published_artifact.sha256`` of the product's
    newest evidence ZIP (``build_evidence/build_evidence_<product>_<token>.zip``, written after that build was validated and
    published). A missing or failed evidence record, or an input whose bytes differ, refuses the compile."""
    spec = INSTALLER_INPUTS.get(job.key)
    if spec is None:
        return None
    product, relative = spec
    source = job.output_dir.parent / relative
    bundles = sorted(
        (path for path in log_dir.glob(f"build_evidence_{product}_*.zip")
         if RUN_TOKEN.fullmatch(path.stem.removeprefix(f"build_evidence_{product}_"))),
        key=lambda path: path.stem, reverse=True,
    )
    if not bundles:
        return f"no build evidence for {product} in {log_dir}; build it first"
    bundle = bundles[0]
    try:
        with zipfile.ZipFile(bundle) as archive:
            evidence = json.loads(archive.read("evidence.json").decode("utf-8"))
        published = evidence["published_artifact"]
        recorded, exit_code = published.get("sha256"), evidence.get("runner_exit_code")
    except (OSError, ValueError, KeyError, AttributeError, zipfile.BadZipFile) as exc:
        return f"unreadable build evidence {bundle.name}: {exc}"
    if exit_code != 0 or not isinstance(recorded, str):
        return f"the newest build evidence {bundle.name} records no successful published {product} build"
    if Path(str(published.get("path", ""))).name != source.name:
        return f"{bundle.name} identifies {published.get('path')!r}, not {source.name}"
    try:
        actual = sha256_file(source)
    except OSError as exc:
        return f"installer input {source} cannot be read: {exc}"
    if actual != recorded:
        return (f"installer input {source} (sha256 {actual[:12]}) is not the build {bundle.name} validated "
                f"(sha256 {recorded[:12]})")
    return None


def run_job(
    job: Job,
    preflight: PreflightResult,
    log_dir: Path = EVIDENCE_DIR,
    *,
    process_owner: BuildProcessOwner | None = None,
    on_output: Callable[[str], None] | None = None,
) -> JobResult:
    """``log_dir`` is the build evidence folder; a local worker's own reports are in ``logs/`` (``LOG_DIR``) when it is
    the default folder, and beside the evidence otherwise."""
    log_dir.mkdir(parents=True, exist_ok=True)
    worker_dir = LOG_DIR if log_dir == EVIDENCE_DIR else log_dir
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
    log_path = log_dir / f"build_runner_{_safe_slug(job.key)}_{timestamp}.log"

    if job.kind == "powershell":
        if preflight.pwsh is None:
            return JobResult(1, "PowerShell 7 unavailable", log_path, job.output_dir)
        try:
            job_arguments = _job_arguments(job, preflight)
        except ValueError as exc:
            return JobResult(1, str(exc), log_path, job.output_dir)
        try:
            _clear_previous_product_output(job)
        except OSError as exc:
            detail = f"Previous published payload is locked or cannot be cleared: {exc}"
            try:
                log_path.write_text(
                    f"SRPSS Build Runner {APP_VERSION}\n"
                    f"Job: {job.name}\n"
                    "Build not started: previous published payload could not be cleared.\n"
                    f"Target: {job.output_dir}\n"
                    f"Error: {exc}\n",
                    encoding="utf-8",
                )
            except OSError:
                pass
            return JobResult(1, detail, log_path, job.output_dir)
        command = [
            str(preflight.pwsh),
            "-NoProfile",
            "-ExecutionPolicy",
            "Bypass",
            "-File",
            str(job.script),
            *job_arguments,
        ]
    else:
        if preflight.iscc is None:
            return JobResult(1, "ISCC.exe unavailable", log_path, job.output_dir)
        problem = installer_input_problem(job, log_dir)
        if problem is not None:
            return JobResult(1, f"Installer input guard refused the compile: {problem}", log_path, job.output_dir)
        try:
            job.expected_artifact.unlink(missing_ok=True)
        except OSError as exc:
            return JobResult(
                1,
                f"Could not clear previous installer artifact: {exc}",
                log_path,
                job.output_dir,
            )
        try:
            stamp_iss_version(job.script)
        except OSError as exc:
            return JobResult(1, f"Version stamp failed: {exc}", log_path, job.output_dir)
        command = [str(preflight.iscc), "/Qp", str(job.script)]

    owner = process_owner or BuildProcessOwner()
    process: Any | None = None
    try:
        with log_path.open("wb") as log_handle:
            header = (
                f"SRPSS Build Runner {APP_VERSION}\n"
                f"Job: {job.name}\n"
                f"Command: {subprocess.list2cmdline(command)}\n"
                f"Started: {datetime.now().isoformat(timespec='seconds')}\n"
                f"{'=' * 72}\n"
            )
            log_handle.write(header.encode("utf-8", errors="replace"))
            log_handle.flush()
            process = owner.start(
                command,
                cwd=str(REPO_ROOT),
                stdout=subprocess.PIPE if on_output is not None else log_handle,
                stderr=subprocess.STDOUT,
                env={**os.environ, "SRPSS_BUILD_RUN_ID": timestamp},
                **_windows_subprocess_kwargs(),
            )
            if on_output is not None:
                try:
                    for line in iter(process.stdout.readline, b""):
                        log_handle.write(line)
                        log_handle.flush()
                        on_output(line.decode("utf-8", errors="replace"))
                except Exception:
                    owner.cancel()
                    raise
                finally:
                    process.stdout.close()
            completed_returncode = process.wait()
            aborted = owner.retire(process)
            process = None
            returncode = 130 if aborted else completed_returncode
            artifact_missing = not aborted and returncode == 0 and not all(
                artifact.is_file() for artifact in job.artifacts
            )
            if artifact_missing:
                returncode = 1
            footer = (
                f"\n{'=' * 72}\n"
                f"Process exit code: {completed_returncode}\n"
                f"Runner exit code: {returncode}\n"
                f"Operator abort: {aborted}\n"
                + "".join(
                    f"Expected artifact: {artifact}\nArtifact present: {artifact.is_file()}\n"
                    for artifact in job.artifacts
                )
                + f"Finished: {datetime.now().isoformat(timespec='seconds')}\n"
            )
            log_handle.write(footer.encode("utf-8", errors="replace"))
        if aborted:
            detail = "Aborted by operator"
            if job.key in {"linux_screensaver", "linux_dashboard"}:
                cleanup = _stop_linux_github_run(log_path)
                if cleanup:
                    detail += f"; {cleanup}"
        elif artifact_missing:
            detail = "Compiler exited 0, but the expected artifact is missing"
        else:
            detail = "Completed" if returncode == 0 else f"Failed (exit {returncode})"
        # Close/flush the wrapper log before creating the evidence bundle.
        # Report missing/partial files as missing; never borrow an older XML.
        evidence_path = None
        try:
            evidence_path = write_build_evidence(
                log_dir, _safe_slug(job.key), timestamp, log_path,
                job.expected_artifact, returncode, companions=job.companion_artifacts, worker_dir=worker_dir,
            )
        except (OSError, ValueError) as exc:
            detail += f"; evidence ZIP failed: {exc}"
        return JobResult(
            returncode, detail, log_path, job.output_dir,
            aborted=aborted, evidence_path=evidence_path,
        )
    except BuildPipelineCancelled:
        return JobResult(130, "Aborted by operator", log_path, job.output_dir, aborted=True)
    except OSError as exc:
        return JobResult(1, f"Launch failed: {exc}", log_path, job.output_dir)
    finally:
        if process is not None:
            owner.retire(process)
        if process_owner is None:
            owner.shutdown()


def open_local_path(path: Path) -> bool:
    target = path if path.exists() else path.parent
    try:
        if os.name == "nt":
            os.startfile(str(target))  # type: ignore[attr-defined]
        else:
            import webbrowser

            webbrowser.open(target.resolve().as_uri())
        return True
    except OSError:
        return False


class LinkLabel(tk.Label):
    def __init__(self, parent: tk.Misc, text: str, command) -> None:  # noqa: ANN001
        super().__init__(
            parent,
            text=text,
            bg=COLORS["panel"],
            fg=COLORS["amber"],
            activebackground=COLORS["panel"],
            activeforeground=COLORS["amber_hover"],
            cursor="hand2",
            font=("Segoe UI", 9, "underline"),
            padx=4,
        )
        self._command = command
        self.bind("<Button-1>", lambda _event: self._command())
        self.bind("<Enter>", lambda _event: self.configure(fg=COLORS["amber_hover"]))
        self.bind("<Leave>", lambda _event: self.configure(fg=COLORS["amber"]))


class FoundryCheckbutton(tk.Frame):
    """Large, DPI-aware checkbox with a deterministic vector check mark.

    ttk's theme indicator is intentionally not used here: under Windows DPI
    scaling the Clam indicator bitmap can be enlarged without scaling the mark
    cleanly, which is what produced the malformed checked glyph in Build Foundry.
    """

    def __init__(
        self,
        parent: tk.Misc,
        *,
        text: str,
        variable: tk.BooleanVar,
        command=None,  # noqa: ANN001
        background: str = COLORS["panel"],
        indicator_size: int = 24,
        gap: int = 6,
        font=("Segoe UI", 10, "bold"),
    ) -> None:
        super().__init__(
            parent,
            bg=background,
            bd=0,
            highlightthickness=0,
            takefocus=1,
            cursor="hand2",
        )
        self._variable = variable
        self._command = command
        self._background = background
        self._indicator_size = max(18, int(indicator_size))
        self._disabled = False
        self._trace_name: str | None = None

        self._indicator = tk.Canvas(
            self,
            width=self._indicator_size,
            height=self._indicator_size,
            bg=background,
            bd=0,
            highlightthickness=0,
            cursor="hand2",
        )
        self._indicator.pack(side="left", padx=(0, max(1, int(gap))))
        self._label = tk.Label(
            self,
            text=text,
            bg=background,
            fg=COLORS["text"],
            font=font,
            anchor="w",
            padx=0,
            pady=0,
            cursor="hand2",
        )
        self._label.pack(side="left")

        for widget in (self, self._indicator, self._label):
            widget.bind("<Button-1>", self._on_click)
        self.bind("<space>", self._on_keyboard_toggle)
        self.bind("<Return>", self._on_keyboard_toggle)
        self.bind("<Destroy>", self._on_destroy, add="+")

        self._trace_name = self._variable.trace_add("write", self._on_variable_changed)
        self._render()

    def _on_click(self, _event: tk.Event) -> str:
        if self._disabled:
            return "break"
        self.focus_set()
        self._toggle()
        return "break"

    def _on_keyboard_toggle(self, _event: tk.Event) -> str:
        if not self._disabled:
            self._toggle()
        return "break"

    def _toggle(self) -> None:
        self._variable.set(not bool(self._variable.get()))
        if self._command is not None:
            self._command()

    def _on_variable_changed(self, *_args) -> None:  # noqa: ANN002
        self._render()

    def _on_destroy(self, event: tk.Event) -> None:
        if event.widget is not self or self._trace_name is None:
            return
        try:
            self._variable.trace_remove("write", self._trace_name)
        except tk.TclError:
            pass
        self._trace_name = None

    def _render(self) -> None:
        size = self._indicator_size
        selected = bool(self._variable.get())
        disabled = self._disabled
        outline = COLORS["faint"] if disabled else COLORS["amber"]
        fill = COLORS["panel_alt"] if disabled and selected else (
            COLORS["amber_dark"] if selected else self._background
        )
        check_color = COLORS["muted"] if disabled else COLORS["text"]

        self._indicator.delete("all")
        border_width = max(2, int(round(size * 0.085)))
        inset = max(1, border_width // 2)
        self._indicator.create_rectangle(
            inset,
            inset,
            size - inset - 1,
            size - inset - 1,
            fill=fill,
            outline=outline,
            width=border_width,
        )
        if selected:
            self._indicator.create_line(
                round(size * 0.22),
                round(size * 0.52),
                round(size * 0.42),
                round(size * 0.72),
                round(size * 0.79),
                round(size * 0.29),
                fill=check_color,
                width=max(2, int(round(size * 0.11))),
                capstyle=tk.ROUND,
                joinstyle=tk.ROUND,
            )

        text_color = COLORS["faint"] if disabled else COLORS["text"]
        cursor = "arrow" if disabled else "hand2"
        self.configure(cursor=cursor)
        self._indicator.configure(cursor=cursor)
        self._label.configure(fg=text_color, cursor=cursor)

    def state(self, statespec: Sequence[str] | str | None = None) -> tuple[str, ...]:
        """Small ttk-compatible state surface used by BuildRunnerApp."""
        if statespec is None:
            states: list[str] = []
            if self._disabled:
                states.append("disabled")
            if bool(self._variable.get()):
                states.append("selected")
            return tuple(states)

        tokens = (statespec,) if isinstance(statespec, str) else tuple(statespec)
        for token in tokens:
            if token == "disabled":
                self._disabled = True
            elif token == "!disabled":
                self._disabled = False
            elif token == "selected":
                self._variable.set(True)
            elif token == "!selected":
                self._variable.set(False)
        self._render()
        return self.state()


class FoundryScrollTrack(tk.Canvas):
    """Theme-coloured, arrowless thumb; invisible unless the body overflows.

    A native Tk Scrollbar is painted by the OS on Windows even when its Tk
    colours are set, and it also occupies an ugly fixed-width strip when the
    whole body fits. This canvas contains only a tiny track and thumb and does
    not drive widget layout during mouse dragging or routine scroll updates.
    """

    def __init__(self, parent: tk.Widget, *, scrollee: tk.Canvas, scale: float) -> None:
        self._scrollee = scrollee
        self._scale = scale
        self._first = 0.0
        self._last = 1.0
        self._visible = False
        self._visibility_idle: str | None = None
        self._drag_offset: float | None = None
        self._hover = False
        self._bar_size = max(10, int(round(12 * scale)))
        super().__init__(
            parent,
            width=self._bar_size,
            bg=COLORS["root"],
            highlightthickness=0,
            bd=0,
            relief="flat",
            takefocus=0,
            cursor="arrow",
        )
        self.bind("<Configure>", self._redraw)
        self.bind("<ButtonPress-1>", self._press)
        self.bind("<B1-Motion>", self._drag)
        self.bind("<ButtonRelease-1>", self._release)
        self.bind("<Enter>", self._enter)
        self.bind("<Leave>", self._leave)

    def set(self, first: str | float, last: str | float) -> None:
        self._first = max(0.0, min(1.0, float(first)))
        self._last = max(self._first, min(1.0, float(last)))
        # Scrollbar/viewport geometry can change each other. Reconcile once
        # after Tk's current pack/layout batch instead of nesting reflows.
        if self._visibility_idle is None:
            self._visibility_idle = self.after_idle(self._reconcile_visibility)
        if self._visible:
            self._redraw()

    def _reconcile_visibility(self) -> None:
        self._visibility_idle = None
        should_show = self._last - self._first < 0.999
        if should_show == self._visible:
            return
        self._visible = should_show
        if should_show:
            self.pack(side="right", fill="y", padx=(0, max(3, int(round(5 * self._scale)))), pady=(4, 4))
        else:
            self.pack_forget()
        self._redraw()

    def _thumb_bounds(self) -> tuple[float, float, float, float]:
        width = float(max(1, self.winfo_width()))
        height = float(max(1, self.winfo_height()))
        margin = max(2.0, float(round(2 * self._scale)))
        travel_height = max(1.0, height - 2.0 * margin)
        visible_fraction = max(0.0, min(1.0, self._last - self._first))
        thumb_height = min(travel_height, max(float(round(32 * self._scale)), travel_height * visible_fraction))
        range_fraction = max(0.00001, 1.0 - visible_fraction)
        position = max(0.0, min(1.0, self._first / range_fraction))
        top = margin + position * (travel_height - thumb_height)
        return (width, top, thumb_height, travel_height)

    def _redraw(self, _event: tk.Event | None = None) -> None:
        if not self._visible:
            return
        width, top, thumb_height, _ = self._thumb_bounds()
        self.delete("all")
        thickness = max(5.0, float(round(6 * self._scale)))
        x0 = (width - thickness) / 2.0
        x1 = x0 + thickness
        bottom = top + thumb_height
        radius = thickness / 2.0
        color = COLORS["border"] if self._hover or self._drag_offset is not None else COLORS["faint"]
        self.create_rectangle(x0, top + radius, x1, bottom - radius, fill=color, outline="")
        self.create_oval(x0, top, x1, top + thickness, fill=color, outline="")
        self.create_oval(x0, bottom - thickness, x1, bottom, fill=color, outline="")

    def _move_to(self, y: float, *, offset: float) -> None:
        _, _, thumb_height, travel_height = self._thumb_bounds()
        margin = max(2.0, float(round(2 * self._scale)))
        remaining = max(1.0, travel_height - thumb_height)
        relative = max(0.0, min(1.0, (y - offset - margin) / remaining))
        self._scrollee.yview_moveto(relative * max(0.0, 1.0 - (self._last - self._first)))

    def _press(self, event: tk.Event) -> None:
        _, top, thumb_height, _ = self._thumb_bounds()
        self._drag_offset = (float(event.y) - top) if top <= event.y <= top + thumb_height else thumb_height / 2.0
        self._move_to(float(event.y), offset=self._drag_offset)
        self._redraw()

    def _drag(self, event: tk.Event) -> None:
        if self._drag_offset is not None:
            self._move_to(float(event.y), offset=self._drag_offset)

    def _release(self, _event: tk.Event) -> None:
        self._drag_offset = None
        self._redraw()

    def _enter(self, _event: tk.Event) -> None:
        self._hover = True
        self._redraw()

    def _leave(self, _event: tk.Event) -> None:
        self._hover = False
        self._redraw()


@dataclass
class JobWidgets:
    frame: tk.Frame
    variable: tk.BooleanVar
    checkbox: FoundryCheckbutton
    status: tk.Label
    log_link: LinkLabel
    output_link: LinkLabel
    evidence_link: LinkLabel
    run_link: LinkLabel
    tip: Tooltip | None = None
    selected_by_default: bool = False


class BuildRunnerApp:
    AUTO_CLOSE_MS = 3000

    def __init__(self, root: tk.Tk, *, initial_mode: ModeName | None = None,
                 iscc_override: Path | None = None) -> None:
        self._root = root
        self._iscc_override = iscc_override
        self._events: queue.Queue[tuple] = queue.Queue()
        self._running = False
        self._process_owner: BuildProcessOwner | None = None
        self._shutdown_requested = False
        self._destroyed = False
        self._auto_close_after_id: str | None = None
        self._drag_state: tuple[int, int, int, int] | None = None
        self._preflight = PreflightResult()
        self._jobs: tuple[Job, ...] = ()
        self._job_widgets: dict[str, JobWidgets] = {}
        self._unavailable_jobs: set[str] = set()          # greyed by the last pre-flight
        self._job_started: dict[str, float] = {}
        self._job_base_text: dict[str, str] = {}
        self._job_shown_text: dict[str, str] = {}
        self._failure_notes: list[str] = []
        self._progress_total = 0
        self._progress_completed = 0
        self._preferences = load_preferences()
        self._theme_id, self._theme_name = _apply_build_foundry_theme(self._preferences.theme_id)
        self._dpi_scale = self._initial_dpi_scale()
        self._shell: tk.Frame | None = None
        self._initial_show_complete = False
        self._body_canvas: tk.Canvas | None = None
        self._body_content: tk.Frame | None = None
        self._body_width_idle: str | None = None
        self._body_requested_width = 0
        self._body_applied_width = 0
        self._body_scroll_bbox: tuple[int, int, int, int] | None = None
        self._footer: tk.Frame | None = None
        self._titlebar: tk.Frame | None = None
        selected_mode = initial_mode or self._preferences.mode
        self._mode_var = tk.StringVar(value=selected_mode)
        self._auto_close_var = tk.BooleanVar(value=self._preferences.auto_close)

        self._configure_window()
        self._configure_styles()
        self._build_ui()
        self._apply_mode(selected_mode, persist=False)
        self._poll_events()
        self._root.after_idle(self._show_initial_window)

    def _initial_dpi_scale(self) -> float:
        try:
            return max(1.0, float(self._root.winfo_fpixels("1i")) / 96.0)
        except (tk.TclError, ValueError, TypeError):
            return 1.0

    def _dip(self, value: float) -> int:
        return max(1, int(round(value * self._dpi_scale)))

    def _configure_window(self) -> None:
        # Keep this as a normal unowned Windows top-level so Explorer owns a
        # stable taskbar button. Native frame styles are stripped after mapping
        # instead of using Tk's override-redirect mode, which can de-register
        # and recreate the taskbar entry.
        self._root.title(TASKBAR_TITLE)
        width = self._dip(BASE_WINDOW_SIZE[0])
        height = self._dip(BASE_WINDOW_SIZE[1])
        minimum_width = self._dip(BASE_MINIMUM_SIZE[0])
        minimum_height = self._dip(BASE_MINIMUM_SIZE[1])
        self._root.geometry(f"{width}x{height}")
        self._root.minsize(minimum_width, minimum_height)
        self._root.configure(bg=COLORS["shell_border"])
        self._root.overrideredirect(False)
        self._root.protocol("WM_DELETE_WINDOW", self._request_close)
        self._root.bind("<Map>", self._on_window_mapped)
        self._root.bind("<Alt-F4>", lambda _event: self._request_close())
        # Child widgets include the toplevel in their default bindtags, so this
        # single handler also covers blank space in dynamically created rows.
        self._root.bind("<ButtonPress-1>", self._on_drag_surface_press, add="+")
        self._root.bind("<B1-Motion>", self._drag_window_fallback, add="+")
        self._root.bind("<ButtonRelease-1>", self._end_drag_fallback, add="+")
        self._root.bind("<FocusOut>", self._cancel_drag, add="+")
        self._root.bind("<Unmap>", self._cancel_drag, add="+")

    def _native_toplevel_hwnd(self) -> int | None:
        if sys.platform != "win32":
            return None
        try:
            self._root.update_idletasks()
            child_hwnd = int(self._root.winfo_id())
            user32 = ctypes.windll.user32
            user32.GetAncestor.argtypes = [ctypes.c_void_p, ctypes.c_uint]
            user32.GetAncestor.restype = ctypes.c_void_p
            root_hwnd = int(user32.GetAncestor(child_hwnd, 2) or 0)  # GA_ROOT
            if root_hwnd:
                return root_hwnd
            parent_hwnd = int(user32.GetParent(child_hwnd) or 0)
            return parent_hwnd or child_hwnd
        except (AttributeError, OSError, tk.TclError, TypeError, ValueError):
            return None

    def _apply_windows_window_styles(self) -> None:
        """Keep a native taskbar window while removing only the Windows frame."""
        hwnd = self._native_toplevel_hwnd()
        if hwnd is None:
            return

        try:
            user32 = ctypes.windll.user32
            get_window_long = getattr(user32, "GetWindowLongPtrW", user32.GetWindowLongW)
            set_window_long = getattr(user32, "SetWindowLongPtrW", user32.SetWindowLongW)
            get_window_long.argtypes = [ctypes.c_void_p, ctypes.c_int]
            get_window_long.restype = ctypes.c_ssize_t
            set_window_long.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_ssize_t]
            set_window_long.restype = ctypes.c_ssize_t
            user32.SetWindowTextW.argtypes = [ctypes.c_void_p, ctypes.c_wchar_p]
            user32.SetWindowTextW.restype = ctypes.c_bool

            self._root.title(TASKBAR_TITLE)
            child_hwnd = int(self._root.winfo_id())
            user32.SetWindowTextW(hwnd, TASKBAR_TITLE)
            if child_hwnd and child_hwnd != hwnd:
                user32.SetWindowTextW(child_hwnd, TASKBAR_TITLE)

            gwl_style = -16
            gwl_exstyle = -20
            ws_caption = 0x00C00000
            ws_thickframe = 0x00040000
            ws_maximizebox = 0x00010000
            ws_ex_toolwindow = 0x00000080
            ws_ex_appwindow = 0x00040000

            style = int(get_window_long(hwnd, gwl_style))
            # A native sizing border gives Windows its normal edge drag and
            # snap semantics. Keep the rectangular Tk shell rectangular too.
            # Frame refresh on *every* Map event triggers full non-client
            # invalidation during window interaction, so mutate only on change.
            desired_style = (style & ~(ws_caption | ws_maximizebox)) | ws_thickframe
            exstyle = int(get_window_long(hwnd, gwl_exstyle))
            desired_exstyle = (exstyle & ~ws_ex_toolwindow) | ws_ex_appwindow
            changed = desired_style != style or desired_exstyle != exstyle
            if desired_style != style:
                set_window_long(hwnd, gwl_style, desired_style)
            if desired_exstyle != exstyle:
                set_window_long(hwnd, gwl_exstyle, desired_exstyle)

            # Windows 11 rounds the native WS_THICKFRAME corners by default,
            # clipping the Tk-drawn square outline and its contents. The rest
            # of this Foundry is rectangular, so request square DWM corners.
            try:
                dwm = ctypes.windll.dwmapi.DwmSetWindowAttribute
                dwm.argtypes = [ctypes.c_void_p, ctypes.c_uint, ctypes.c_void_p, ctypes.c_uint]
                dwm.restype = ctypes.c_long
                corner_policy = ctypes.c_int(1)  # DWMWCP_DONOTROUND
                dwm(ctypes.c_void_p(hwnd), 33, ctypes.byref(corner_policy), ctypes.sizeof(corner_policy))
            except (AttributeError, OSError, ValueError, TypeError):
                pass

            if changed:
                swp_nosize = 0x0001
                swp_nomove = 0x0002
                swp_nozorder = 0x0004
                swp_noactivate = 0x0010
                swp_framechanged = 0x0020
                user32.SetWindowPos(
                    hwnd, 0, 0, 0, 0, 0,
                    swp_nosize | swp_nomove | swp_nozorder
                    | swp_noactivate | swp_framechanged,
                )
        except (AttributeError, OSError, TypeError, ValueError, tk.TclError):
            return

    def _work_area(self) -> tuple[int, int, int, int]:
        """Return the current monitor's *work* rectangle in Tk screen pixels.

        A screen-height check is insufficient on Windows: the taskbar occupies
        part of the monitor, and this window can open on either display.
        """
        if sys.platform == "win32":
            try:
                class _RECT(ctypes.Structure):
                    _fields_ = [(name, ctypes.c_long) for name in
                                ("left", "top", "right", "bottom")]

                class _MONITORINFO(ctypes.Structure):
                    _fields_ = [("cbSize", ctypes.c_ulong),
                                ("rcMonitor", _RECT), ("rcWork", _RECT),
                                ("dwFlags", ctypes.c_ulong)]

                hwnd = self._native_toplevel_hwnd()
                if hwnd:
                    user32 = ctypes.windll.user32
                    user32.MonitorFromWindow.argtypes = [ctypes.c_void_p, ctypes.c_uint]
                    user32.MonitorFromWindow.restype = ctypes.c_void_p
                    user32.GetMonitorInfoW.argtypes = [ctypes.c_void_p, ctypes.POINTER(_MONITORINFO)]
                    user32.GetMonitorInfoW.restype = ctypes.c_bool
                    monitor = user32.MonitorFromWindow(ctypes.c_void_p(hwnd), 2)  # nearest
                    info = _MONITORINFO()
                    info.cbSize = ctypes.sizeof(info)
                    if monitor and user32.GetMonitorInfoW(monitor, ctypes.byref(info)):
                        work = info.rcWork
                        return work.left, work.top, work.right, work.bottom
            except (AttributeError, OSError, TypeError, ValueError, tk.TclError):
                pass
        return 0, 0, self._root.winfo_screenwidth(), self._root.winfo_screenheight()

    def _fit_initial_window(self, *, preserve_current_size: bool = False) -> None:
        """Fit mode-dependent contents into the available monitor work area.

        At 9 GitHub jobs the old constant 670-DIP geometry cut the action row
        off. A canvas handles any remaining overflow on smaller displays.
        Switching modes may grow the window, but never undoes a user enlargement.
        """
        if self._body_content is None or self._footer is None or self._titlebar is None:
            return
        self._root.update_idletasks()
        left, top, right, bottom = self._work_area()
        margin = self._dip(WINDOW_WORKAREA_MARGIN_DIP)
        frame_width, frame_height = self._native_frame_extent()
        work_width = max(1, right - left - 2 * margin - frame_width)
        work_height = max(1, bottom - top - 2 * margin - frame_height)
        content_height = (self._body_content.winfo_reqheight()
                          + self._footer.winfo_reqheight()
                          + self._titlebar.winfo_reqheight()
                          + self._dip(4))
        height = min(work_height, max(self._dip(BASE_WINDOW_SIZE[1]), content_height,
                                      self._root.winfo_height() if preserve_current_size else 0))
        width = min(work_width, max(self._dip(BASE_WINDOW_SIZE[0]),
                                    self._footer.winfo_reqwidth(),
                                    self._root.winfo_width() if preserve_current_size else 0))
        # Windows' resize border must not let the operator drag narrower than
        # the persistent action row. Otherwise its right-hand checkbox clips.
        self._root.minsize(min(work_width, max(self._dip(BASE_MINIMUM_SIZE[0]),
                                               self._footer.winfo_reqwidth())),
                           min(self._dip(BASE_MINIMUM_SIZE[1]), work_height))
        # Preserve Tk's selected screen position when it fits, otherwise clamp
        # it to the selected monitor. Do not center against the primary display.
        x = max(left + margin, min(self._root.winfo_x(), right - margin - width - frame_width))
        y = max(top + margin, min(self._root.winfo_y(), bottom - margin - height - frame_height))
        self._root.geometry(f"{width}x{height}+{x}+{y}")
        self._root.update_idletasks()
        self._sync_body_scrollregion()

    def _native_frame_extent(self) -> tuple[int, int]:
        """Measure the current native outer size beyond Tk's client geometry."""
        hwnd = self._native_toplevel_hwnd()
        if hwnd is None:
            return 0, 0
        try:
            from ctypes import wintypes
            rect = wintypes.RECT()
            if ctypes.windll.user32.GetWindowRect(wintypes.HWND(hwnd), ctypes.byref(rect)):
                return (max(0, rect.right - rect.left - self._root.winfo_width()),
                        max(0, rect.bottom - rect.top - self._root.winfo_height()))
        except (AttributeError, OSError, TypeError, ValueError, tk.TclError):
            pass
        return 0, 0

    def _sync_body_scrollregion(self, _event: tk.Event | None = None) -> None:
        canvas = self._body_canvas
        if canvas is None:
            return
        bbox = canvas.bbox("all")
        if bbox is not None and bbox != self._body_scroll_bbox:
            self._body_scroll_bbox = bbox
            canvas.configure(scrollregion=bbox)

    def _resize_body_canvas(self, event: tk.Event) -> None:
        # Thousands of widget redraws can result from immediately resizing the
        # canvas window on every Windows native sizing event. Queue one width
        # update per Tk layout batch, and skip no-op updates entirely.
        self._body_requested_width = max(1, int(event.width))
        if self._body_width_idle is None:
            self._body_width_idle = self._root.after_idle(self._apply_body_width)

    def _apply_body_width(self) -> None:
        self._body_width_idle = None
        canvas = self._body_canvas
        if canvas is None or self._body_requested_width == self._body_applied_width:
            return
        self._body_applied_width = self._body_requested_width
        canvas.itemconfigure("body", width=self._body_applied_width)
        self._sync_body_scrollregion()

    def _scroll_body(self, event: tk.Event) -> str | None:
        canvas = self._body_canvas
        if canvas is None:
            return None
        x, y = self._root.winfo_pointerx(), self._root.winfo_pointery()
        if not (canvas.winfo_rootx() <= x < canvas.winfo_rootx() + canvas.winfo_width()
                and canvas.winfo_rooty() <= y < canvas.winfo_rooty() + canvas.winfo_height()):
            return None
        if getattr(event, "num", None) == 4:
            steps = -1
        elif getattr(event, "num", None) == 5:
            steps = 1
        elif getattr(event, "delta", 0):
            steps = -int(event.delta / 120) or (-1 if event.delta > 0 else 1)
        else:
            return None
        canvas.yview_scroll(steps, "units")
        return "break"

    def _show_initial_window(self) -> None:
        """Size to content, map once, then apply the custom native frame."""
        if self._initial_show_complete:
            return
        self._fit_initial_window()

        if sys.platform != "win32":
            self._root.deiconify()
            self._initial_show_complete = True
            return

        try:
            # Alpha hides the brief native-frame setup without withdrawing the
            # window again. The single map is what gives Explorer a stable
            # taskbar button from startup onward.
            self._root.attributes("-alpha", 0.0)
            self._root.deiconify()
            self._root.update_idletasks()
            self._apply_windows_window_styles()
            self._root.attributes("-alpha", 1.0)
            self._root.lift()
            self._root.after(WINDOW_STYLE_REFRESH_MS, self._settle_initial_native_frame)
        except tk.TclError:
            self._root.deiconify()
        finally:
            self._initial_show_complete = True

    def _settle_initial_native_frame(self) -> None:
        """Reuse the startup frame refresh after Windows has applied the map geometry."""
        self._apply_windows_window_styles()
        self._fit_initial_window(preserve_current_size=True)

    def _on_window_mapped(self, _event: tk.Event | None = None) -> None:
        if sys.platform == "win32":
            self._root.after_idle(self._apply_windows_window_styles)

    def _configure_styles(self) -> None:
        style = ttk.Style(self._root)
        try:
            style.theme_use("clam")
        except tk.TclError:
            pass
        style.configure(
            "Foundry.TButton",
            background=COLORS["panel_alt"],
            foreground=COLORS["text"],
            bordercolor=COLORS["border"],
            padding=(12, 7),
            font=("Segoe UI", 9, "bold"),
        )
        style.map(
            "Foundry.TButton",
            background=[("active", COLORS["panel_hover"]), ("disabled", COLORS["panel"])],
            foreground=[("disabled", COLORS["faint"])],
        )
        style.configure(
            "Primary.TButton",
            background=COLORS["amber_dark"],
            foreground=COLORS["amber_text"],
            bordercolor=COLORS["amber"],
            padding=(18, 8),
            font=("Segoe UI", 10, "bold"),
        )
        style.map(
            "Primary.TButton",
            background=[("active", COLORS["amber_hover"]), ("disabled", COLORS["panel_alt"])],
            foreground=[("disabled", COLORS["faint"])],
        )
        style.configure(
            "Foundry.Horizontal.TProgressbar",
            troughcolor=COLORS["panel_alt"],
            background=COLORS["amber_dark"],
            bordercolor=COLORS["border"],
            lightcolor=COLORS["amber"],
            darkcolor=COLORS["amber_dark"],
            thickness=9,
        )

    def _build_ui(self) -> None:
        self._shell = tk.Frame(
            self._root,
            bg=COLORS["root"],
            bd=0,
            highlightbackground=COLORS["shell_border"],
            highlightcolor=COLORS["shell_border"],
            highlightthickness=self._dip(OUTER_BORDER_DIP),
        )
        self._shell.pack(fill="both", expand=True)
        self._build_titlebar()
        # Dock actions before packing the scroll viewport, so the operator can
        # always reach them even when screen height is less than content height.
        footer = tk.Frame(self._shell, bg=COLORS["root"], padx=24, pady=12)
        footer.pack(side="bottom", fill="x")
        self._footer = footer

        canvas = tk.Canvas(self._shell, bg=COLORS["root"],
                           bd=0, highlightthickness=0)
        scroll = FoundryScrollTrack(self._shell, scrollee=canvas, scale=self._dpi_scale)
        canvas.configure(yscrollcommand=scroll.set)
        canvas.pack(side="left", fill="both", expand=True)
        body = tk.Frame(canvas, bg=COLORS["root"], padx=24, pady=18)
        canvas.create_window((0, 0), window=body, anchor="nw", tags="body")
        self._body_canvas = canvas
        self._body_content = body
        canvas.bind("<Configure>", self._resize_body_canvas)
        body.bind("<Configure>", self._sync_body_scrollregion)
        self._root.bind("<MouseWheel>", self._scroll_body, add="+")
        self._root.bind("<Button-4>", self._scroll_body, add="+")
        self._root.bind("<Button-5>", self._scroll_body, add="+")

        tk.Label(
            body,
            text="BUILD FOUNDRY",
            bg=COLORS["root"],
            fg=COLORS["amber"],
            font=("Jost", 23, "bold"),
            anchor="w",
        ).pack(fill="x")
        tk.Label(
            body,
            text=(
                "Build Normal or repo-root-venv artifacts using one Python 3.14 toolchain, or build Screensaver and "
                "Dashboard on GitHub and download them (GitHub Remote). Local workers stay sequential so build "
                "products cannot collide. Installer-only selections package the existing canonical release payload."
            ),
            bg=COLORS["root"],
            fg=COLORS["muted"],
            font=("Segoe UI", 10),
            justify="left",
            anchor="w",
            wraplength=750,
        ).pack(fill="x", pady=(2, 14))

        controls = tk.Frame(body, bg=COLORS["root"])
        controls.pack(fill="x", pady=(0, 12))
        tk.Label(
            controls,
            text="BUILD ENVIRONMENT",
            bg=COLORS["root"],
            fg=COLORS["faint"],
            font=("Segoe UI", 8, "bold"),
        ).pack(side="left", padx=(0, 10))
        self._mode_buttons: list[tk.Radiobutton] = []
        for label, mode in (("Normal", "normal"), ("Repo Venv", "venv"), ("GitHub Remote", "github")):
            button = tk.Radiobutton(
                controls,
                text=label,
                value=mode,
                variable=self._mode_var,
                command=self._on_mode_changed,
                indicatoron=False,
                selectcolor=COLORS["amber_dark"],
                bg=COLORS["panel_alt"],
                fg=COLORS["text"],
                activebackground=COLORS["panel_hover"],
                activeforeground=COLORS["amber"],
                font=("Segoe UI", 9, "bold"),
                relief="flat",
                bd=0,
                padx=14,
                pady=6,
                cursor="hand2",
            )
            button.pack(side="left", padx=(0, 6))
            self._mode_buttons.append(button)

        LinkLabel(controls, "Build evidence", lambda: open_local_path(EVIDENCE_DIR)).pack(
            side="right", padx=(8, 0)
        )
        LinkLabel(controls, "Release folder", lambda: open_local_path(RELEASE_DIR)).pack(
            side="right"
        )

        self._preflight_panel = tk.Frame(
            body,
            bg=COLORS["panel_alt"],
            highlightbackground=COLORS["border"],
            highlightthickness=1,
            padx=12,
            pady=9,
        )
        self._preflight_panel.pack(fill="x", pady=(0, 10))
        self._preflight_button = ttk.Button(
            self._preflight_panel,
            text="Run Pre-flight",
            command=self._on_run_preflight,
            style="Foundry.TButton",
        )
        self._preflight_button.pack(side="right", padx=(12, 0))
        preflight_text = tk.Frame(self._preflight_panel, bg=COLORS["panel_alt"])
        preflight_text.pack(side="left", fill="x", expand=True)
        self._preflight_label = tk.Label(
            preflight_text,
            text="Running pre-flight checks…",
            bg=COLORS["panel_alt"],
            fg=COLORS["green"],
            font=("Segoe UI", 9, "bold"),
            anchor="w",
        )
        self._preflight_label.pack(fill="x")
        self._preflight_detail = tk.Label(
            preflight_text,
            text="",
            bg=COLORS["panel_alt"],
            fg=COLORS["muted"],
            font=("Segoe UI", 8),
            anchor="w",
            justify="left",
            wraplength=620,
        )
        self._preflight_detail.pack(fill="x", pady=(2, 0))
        preflight_text.bind("<Configure>", lambda event: self._preflight_detail.configure(wraplength=max(1, event.width)))

        self._jobs_panel = tk.Frame(
            body,
            bg=COLORS["panel"],
            highlightbackground=COLORS["border"],
            highlightthickness=1,
        )
        self._jobs_panel.pack(fill="x")

        self._helper_badge = tk.Label(
            body,
            text="Checking Reddit helper inputs…",
            bg=COLORS["root"],
            fg=COLORS["amber"],
            font=("Segoe UI", 9),
            anchor="w",
        )
        self._helper_badge.pack(fill="x", pady=(7, 0))

        progress_panel = tk.Frame(body, bg=COLORS["root"])
        progress_panel.pack(fill="x", pady=(10, 0))
        progress_header = tk.Frame(progress_panel, bg=COLORS["root"])
        progress_header.pack(fill="x", pady=(0, 4))
        tk.Label(
            progress_header,
            text="BUILD PROGRESS",
            bg=COLORS["root"],
            fg=COLORS["faint"],
            font=("Segoe UI", 8, "bold"),
        ).pack(side="left")
        self._progress_detail = tk.Label(
            progress_header,
            text="Ready",
            bg=COLORS["root"],
            fg=COLORS["muted"],
            font=("Segoe UI", 8),
        )
        self._progress_detail.pack(side="right")
        self._progress_bar = ttk.Progressbar(
            progress_panel,
            orient="horizontal",
            mode="determinate",
            maximum=1,
            value=0,
            style="Foundry.Horizontal.TProgressbar",
        )
        self._progress_bar.pack(fill="x")

        # Status gets its own line. Previously a long build message was packed
        # before the actions, consuming their width and clipping every button.
        self._footer_status = tk.Label(
            footer,
            text="Ready.",
            bg=COLORS["root"],
            fg=COLORS["green"],
            font=("Segoe UI", 9),
            anchor="w",
        )
        self._footer_status.pack(fill="x", anchor="w", pady=(0, 6))
        actions = tk.Frame(footer, bg=COLORS["root"])
        actions.pack(fill="x")

        self._auto_close_checkbox = FoundryCheckbutton(
            actions,
            text="Auto-close after full success",
            variable=self._auto_close_var,
            command=self._persist_preferences,
            background=COLORS["root"],
            indicator_size=self._dip(24),
            gap=self._dip(6),
        )
        self._auto_close_checkbox.pack(side="right", padx=(10, 0))
        self._start_button = ttk.Button(
            actions,
            text="Start Selected",
            command=self._on_start,
            style="Primary.TButton",
        )
        self._start_button.pack(side="right", padx=(10, 0))
        self._emergency_stop_button = ttk.Button(
            actions,
            text="Emergency Stop",
            command=self._on_emergency_stop,
            style="Foundry.TButton",
        )
        self._emergency_stop_button.state(["disabled"])
        self._emergency_stop_button.pack(side="right", padx=(6, 0))
        self._select_none_button = ttk.Button(
            actions,
            text="None",
            command=lambda: self._set_all(False),
            style="Foundry.TButton",
        )
        self._select_none_button.pack(side="right", padx=(6, 0))
        self._select_all_button = ttk.Button(
            actions,
            text="All",
            command=lambda: self._set_all(True),
            style="Foundry.TButton",
        )
        self._select_all_button.pack(side="right", padx=(6, 0))

    def _build_titlebar(self) -> None:
        if self._shell is None:
            raise RuntimeError("Build shell must exist before the titlebar")
        titlebar = tk.Frame(self._shell, bg=COLORS["titlebar"], height=40)
        self._titlebar = titlebar
        titlebar.pack(fill="x")
        titlebar.pack_propagate(False)
        icon_path = REPO_ROOT / "images" / "foundries" / "SRPSSBuild.ico"
        try:
            if icon_path.is_file():
                self._root.iconbitmap(default=str(icon_path))
        except tk.TclError:
            pass

        # With side="right", the first packed widget owns the outermost edge.
        # Pack Close first, then Minimize, so Windows-standard ordering is kept.
        close = tk.Button(
            titlebar,
            text="×",
            command=self._request_close,
            bg=COLORS["titlebar"],
            fg=COLORS["text"],
            activebackground=COLORS["close_hover"],
            activeforeground="#ffffff",
            relief="flat",
            bd=0,
            width=5,
            font=("Segoe UI", 12),
            cursor="hand2",
        )
        close.pack(side="right", fill="y")
        appearance = tk.Button(
            titlebar,
            text="⚙",
            command=self._open_appearance,
            bg=COLORS["titlebar"],
            fg=COLORS["text"],
            activebackground=COLORS["panel_hover"],
            activeforeground=COLORS["text"],
            relief="flat",
            bd=0,
            width=4,
            cursor="hand2",
        )
        appearance.pack(side="right", fill="y")

        minimize = tk.Button(
            titlebar,
            text="—",
            command=self._minimize,
            bg=COLORS["titlebar"],
            fg=COLORS["text"],
            activebackground="#3e3e3e",
            activeforeground=COLORS["text"],
            relief="flat",
            bd=0,
            width=5,
            cursor="hand2",
        )
        minimize.pack(side="right", fill="y")

        title = tk.Label(
            titlebar,
            text=f"  SRPSS BUILD FOUNDRY   ·   v{APP_VERSION}",
            bg=COLORS["titlebar"],
            fg=COLORS["text"],
            font=("Segoe UI", 9, "bold"),
            anchor="w",
        )
        title.pack(side="left", fill="both", expand=True)

    def _open_appearance(self) -> None:
        if self._running:
            self._footer_status.configure(
                text="Finish the active build before changing Build Foundry appearance.",
                fg=COLORS["amber"],
            )
            return
        dialog = tk.Toplevel(self._root)
        dialog.title("Build Foundry Appearance")
        dialog.configure(bg=COLORS["panel"])
        dialog.resizable(False, False)
        dialog.transient(self._root)
        try:
            dialog.attributes("-topmost", True)
        except tk.TclError:
            pass
        frame = tk.Frame(dialog, bg=COLORS["panel"], padx=18, pady=16)
        frame.pack(fill="both", expand=True)
        tk.Label(
            frame,
            text="FOUNDRY APPEARANCE",
            bg=COLORS["panel"],
            fg=COLORS["text"],
            font=("Jost", 13, "bold"),
            anchor="w",
        ).pack(fill="x")
        tk.Label(
            frame,
            text="Uses the same frozen .srtheme catalogue as the Qt Foundries. Build Foundry stays stdlib/Tk bootstrap-safe.",
            bg=COLORS["panel"],
            fg=COLORS["muted"],
            justify="left",
            wraplength=self._dip(520),
            anchor="w",
        ).pack(fill="x", pady=(3, 12))
        choices = build_foundry_theme_choices()
        names = [name for _theme_id, name in choices]
        id_by_name = {name: theme_id for theme_id, name in choices}
        selected_name = next((name for theme_id, name in choices if theme_id == self._theme_id), self._theme_name)
        theme_var = tk.StringVar(value=selected_name)
        combo = ttk.Combobox(frame, textvariable=theme_var, values=names, state="readonly", width=54)
        combo.pack(fill="x")
        hint = tk.Label(
            frame,
            text="Build Foundry applies theme changes by restarting so the live build/job widget tree is never half-restyled.",
            bg=COLORS["panel"],
            fg=COLORS["faint"],
            justify="left",
            wraplength=self._dip(520),
            anchor="w",
        )
        hint.pack(fill="x", pady=(8, 12))
        buttons = tk.Frame(frame, bg=COLORS["panel"])
        buttons.pack(fill="x")
        ttk.Button(buttons, text="Cancel", command=dialog.destroy, style="Foundry.TButton").pack(side="right")

        def apply_and_restart() -> None:
            selected = id_by_name.get(theme_var.get())
            if not selected:
                return
            prefs = Preferences(
                auto_close=bool(self._auto_close_var.get()),
                mode=normalize_mode(self._mode_var.get()),
                theme_id=selected,
            )
            if not save_preferences(prefs):
                hint.configure(text="Could not persist the selected Build Foundry theme.", fg=COLORS["red"])
                return
            argv = [sys.executable, str(Path(__file__).resolve()), "--mode", prefs.mode]
            try:
                subprocess.Popen(argv, cwd=str(REPO_ROOT))
            except OSError as exc:
                hint.configure(text=f"Could not restart Build Foundry: {exc}", fg=COLORS["red"])
                return
            self._root.destroy()

        ttk.Button(buttons, text="Apply & Restart", command=apply_and_restart, style="Primary.TButton").pack(side="right", padx=(0, 8))

    @staticmethod
    def _is_drag_surface(widget: tk.Misc) -> bool:
        if isinstance(widget, LinkLabel):
            return False
        interactive = (
            tk.Button,
            tk.Radiobutton,
            tk.Checkbutton,
            tk.Entry,
            tk.Text,
            tk.Listbox,
            tk.Scale,
            tk.Scrollbar,
            ttk.Button,
            ttk.Checkbutton,
            ttk.Radiobutton,
            ttk.Entry,
            ttk.Combobox,
            ttk.Scale,
            ttk.Scrollbar,
            ttk.Progressbar,
            FoundryCheckbutton,
        )
        if isinstance(widget, interactive):
            return False
        return isinstance(widget, (tk.Tk, tk.Frame, tk.Label, ttk.Frame, ttk.Label))

    def _on_drag_surface_press(self, event: tk.Event) -> str | None:
        if not self._is_drag_surface(event.widget):
            self._drag_state = None
            return None

        if sys.platform == "win32":
            hwnd = self._native_toplevel_hwnd()
            if hwnd is None:
                return None
            try:
                class _RECT(ctypes.Structure):
                    _fields_ = [
                        ("left", ctypes.c_long),
                        ("top", ctypes.c_long),
                        ("right", ctypes.c_long),
                        ("bottom", ctypes.c_long),
                    ]

                user32 = ctypes.windll.user32
                user32.GetWindowRect.argtypes = [ctypes.c_void_p, ctypes.POINTER(_RECT)]
                user32.GetWindowRect.restype = ctypes.c_bool
                rect = _RECT()
                if not user32.GetWindowRect(ctypes.c_void_p(hwnd), ctypes.byref(rect)):
                    return None
                self._drag_state = (
                    int(event.x_root),
                    int(event.y_root),
                    int(rect.left),
                    int(rect.top),
                )
                return "break"
            except (AttributeError, OSError, TypeError, ValueError):
                self._drag_state = None
                return None

        self._drag_state = (
            int(event.x_root),
            int(event.y_root),
            int(self._root.winfo_x()),
            int(self._root.winfo_y()),
        )
        return "break"

    def _drag_window_fallback(self, event: tk.Event) -> str | None:
        if self._drag_state is None:
            return None

        start_x, start_y, window_x, window_y = self._drag_state
        target_x = window_x + int(event.x_root) - start_x
        target_y = window_y + int(event.y_root) - start_y

        if sys.platform == "win32":
            hwnd = self._native_toplevel_hwnd()
            if hwnd is None:
                return None
            try:
                user32 = ctypes.windll.user32
                user32.SetWindowPos.argtypes = [
                    ctypes.c_void_p,
                    ctypes.c_void_p,
                    ctypes.c_int,
                    ctypes.c_int,
                    ctypes.c_int,
                    ctypes.c_int,
                    ctypes.c_uint,
                ]
                user32.SetWindowPos.restype = ctypes.c_bool
                swp_nosize = 0x0001
                swp_nozorder = 0x0004
                swp_noactivate = 0x0010
                user32.SetWindowPos(
                    ctypes.c_void_p(hwnd),
                    None,
                    target_x,
                    target_y,
                    0,
                    0,
                    swp_nosize | swp_nozorder | swp_noactivate,
                )
                return "break"
            except (AttributeError, OSError, TypeError, ValueError):
                return None

        self._root.geometry(f"+{target_x}+{target_y}")
        return "break"

    def _end_drag_fallback(self, _event: tk.Event) -> str | None:
        if self._drag_state is None:
            return None
        self._drag_state = None
        return "break"

    def _cancel_drag(self, _event: tk.Event | None = None) -> None:
        self._drag_state = None

    def _minimize(self) -> None:
        self._root.iconify()

    def _confirm_stop_and_close(self) -> bool:
        """Closing during a build stops it and cancels its GitHub runs: ask first, default No."""
        return bool(
            messagebox.askyesno(
                "Build Foundry",
                "A build is running. Stop it, cancel any GitHub runs, and close Build Foundry?",
                icon="warning",
                default="no",
                parent=self._root,
            )
        )

    def _request_close(self) -> None:
        if self._running:
            if self._shutdown_requested:
                return  # already stopping; a second close must not ask again
            if not self._confirm_stop_and_close():
                return
            self._shutdown_requested = True
            if self._process_owner is not None:
                self._process_owner.shutdown()
            self._footer_status.configure(
                text="Emergency stop requested before Build Foundry closes.",
                fg=COLORS["red"],
            )
            return
        self._cancel_auto_close()
        self._destroy_root()

    def _destroy_root(self) -> None:
        if self._destroyed:
            return
        self._destroyed = True
        self._cancel_auto_close()
        try:
            self._root.destroy()
        except tk.TclError:
            pass

    def _cancel_auto_close(self) -> None:
        if self._auto_close_after_id is None:
            return
        try:
            self._root.after_cancel(self._auto_close_after_id)
        except tk.TclError:
            pass
        self._auto_close_after_id = None

    def _auto_close_if_idle(self) -> None:
        self._auto_close_after_id = None
        if not self._running and self._auto_close_var.get():
            self._destroy_root()

    def _persist_preferences(self) -> None:
        if not self._auto_close_var.get():
            self._cancel_auto_close()
        preferences = Preferences(
            auto_close=bool(self._auto_close_var.get()),
            mode=normalize_mode(self._mode_var.get()),
            theme_id=self._theme_id,
        )
        self._preferences = preferences
        if not save_preferences(preferences):
            self._footer_status.configure(
                text="Could not persist Build Foundry preferences.",
                fg=COLORS["red"],
            )

    def _on_mode_changed(self) -> None:
        if self._running:
            return
        self._apply_mode(normalize_mode(self._mode_var.get()), persist=True)

    def _apply_mode(self, mode: ModeName, *, persist: bool) -> None:
        self._mode_var.set(mode)
        self._jobs = jobs_for_mode(mode)
        self._progress_bar.stop()
        self._progress_bar.configure(mode="determinate", maximum=1, value=0)
        self._progress_detail.configure(text="Ready")
        self._progress_total = 0
        self._progress_completed = 0
        for child in self._jobs_panel.winfo_children():
            child.destroy()
        self._job_widgets.clear()
        self._job_started.clear()
        self._job_base_text.clear()
        self._job_shown_text.clear()

        helper_status = helper_build_status(mode)
        index = 0
        for label, members in grouped_jobs(self._jobs):
            tk.Label(self._jobs_panel, text=label.upper(), bg=COLORS["panel_alt"], fg=COLORS["faint"],
                     font=("Segoe UI", 8, "bold"), anchor="w", padx=12, pady=4).pack(fill="x")
            for job in members:
                index += 1
                self._create_job_row(index, job, helper_status)

        self._helper_badge.configure(
            text=f"REDDIT HELPER · {helper_status.reason} · {helper_status.input_count} fingerprinted inputs",
            fg=COLORS["amber"] if helper_status.needs_rebuild else COLORS["green"],
        )
        if persist:
            self._persist_preferences()
        self._unavailable_jobs = set()
        if self._initial_show_complete:
            self._root.after_idle(lambda: self._fit_initial_window(preserve_current_size=True))
        self._begin_preflight(mode)

    def _on_run_preflight(self) -> None:
        """Check again what would be built (a push since the last check, a tool installed); the ticked rows stay."""
        if not self._running:
            self._begin_preflight(normalize_mode(self._mode_var.get()))

    def _begin_preflight(self, mode: ModeName) -> None:
        self._start_button.state(["disabled"])
        self._preflight_button.state(["disabled"])
        self._preflight_label.configure(text="Running pre-flight checks…", fg=COLORS["green"])
        threading.Thread(target=self._preflight_worker, args=(mode,), daemon=True).start()

    def _create_job_row(
        self,
        index: int,
        job: Job,
        helper_status: HelperBuildStatus,
    ) -> None:
        frame = tk.Frame(
            self._jobs_panel,
            bg=COLORS["panel"],
            padx=11,
            pady=7,
            highlightbackground="#28383a",
            highlightthickness=0 if index == 1 else 1,
        )
        frame.pack(fill="x")
        selected = bool(job.default_selected) and (
            job.key != "reddit_helper" or helper_status.needs_rebuild
        )
        variable = tk.BooleanVar(value=selected)
        checkbox = FoundryCheckbutton(
            frame,
            text=f"{index}.  {job.name}",
            variable=variable,
            background=COLORS["panel"],
            indicator_size=self._dip(24),
            gap=self._dip(6),
        )
        checkbox.pack(side="left")
        status = tk.Label(
            frame,
            text="Pending" if selected else "Unchanged",
            bg=COLORS["panel"],
            fg=COLORS["muted"] if selected else COLORS["green"],
            font=("Segoe UI", 9, "bold"),
            width=17,
            anchor="e",
        )
        status.pack(side="right")
        output_link = LinkLabel(frame, "Output", lambda path=job.output_dir: open_local_path(path))
        output_link.pack(side="right", padx=(4, 2))
        output_link.pack_forget()
        log_link = LinkLabel(frame, "Log", lambda: None)
        log_link.pack(side="right", padx=(4, 2))
        log_link.pack_forget()
        evidence_link = LinkLabel(frame, "Evidence ZIP", lambda: None)
        evidence_link.pack(side="right", padx=(4, 2))
        evidence_link.pack_forget()
        run_link = LinkLabel(frame, "GitHub run", lambda: None)
        run_link.pack(side="right", padx=(4, 2))
        run_link.pack_forget()
        self._job_widgets[job.key] = JobWidgets(
            frame,
            variable,
            checkbox,
            status,
            log_link,
            output_link,
            evidence_link,
            run_link,
            Tooltip(frame, status),
            selected,
        )

    def _preflight_worker(self, mode: ModeName) -> None:
        try:
            result = run_preflight(mode, iscc_override=self._iscc_override)
        except Exception as exc:                          # said on screen: without an answer Start would stay off mutely
            result = PreflightResult(errors=[f"Pre-flight failed: {exc}"])
        self._events.put(("preflight", mode, result))

    def _set_all(self, value: bool) -> None:
        if self._running:
            return
        for widgets in self._job_widgets.values():
            if "disabled" not in widgets.checkbox.state():
                widgets.variable.set(value)

    def _on_start(self) -> None:
        if self._running:
            return
        self._cancel_auto_close()
        selected = {
            job.key
            for job in self._jobs
            if self._job_widgets[job.key].variable.get()
        }
        if not selected:
            self._footer_status.configure(
                text="Select at least one build step.",
                fg=COLORS["amber"],
            )
            return

        self._running = True
        self._shutdown_requested = False
        self._job_started.clear()
        self._job_base_text.clear()
        self._job_shown_text.clear()
        self._failure_notes.clear()
        for widgets in self._job_widgets.values():
            if widgets.tip is not None:
                widgets.tip.set_text("")
        self._process_owner = BuildProcessOwner()
        self._progress_total = len(selected)
        self._progress_completed = 0
        self._progress_bar.stop()
        self._progress_bar.configure(mode="indeterminate", maximum=100, value=0)
        self._progress_bar.start(PROGRESS_TICK_MS)
        self._progress_detail.configure(
            text=f"Preparing · 0 / {self._progress_total} jobs"
        )
        self._set_controls_enabled(False)
        mode = normalize_mode(self._mode_var.get())
        self._footer_status.configure(
            text=(
                "Building on GitHub; local steps run here. Build Foundry will stay open."
                if mode == "github"
                else "Running selected jobs sequentially. Build Foundry will stay open."
            ),
            fg=COLORS["green"],
        )
        jobs = tuple(self._jobs)
        preflight = self._preflight
        if mode == "github":
            worker, args = self._github_pipeline_worker, (jobs, selected, preflight, self._process_owner)
        else:
            worker, args = self._pipeline_worker, (mode, jobs, selected, preflight, self._process_owner)
        threading.Thread(target=worker, args=args, daemon=True).start()

    def _on_emergency_stop(self) -> None:
        owner = self._process_owner
        if not self._running or owner is None:
            return
        owner.cancel()
        self._emergency_stop_button.state(["disabled"])
        self._footer_status.configure(
            text="Emergency stop requested. Terminating the active build tree…",
            fg=COLORS["red"],
        )

    def _set_controls_enabled(self, enabled: bool) -> None:
        state = ["!disabled"] if enabled else ["disabled"]
        for key, widgets in self._job_widgets.items():
            widgets.checkbox.state(["disabled"] if key in self._unavailable_jobs else state)
        self._preflight_button.state(state)
        # Re-enabling must not defeat the pre-flight gate: errors keep Start off.
        self._start_button.state(
            ["disabled"] if enabled and start_blocked_reason(self._preflight) else state
        )
        self._select_all_button.state(state)
        self._select_none_button.state(state)
        self._auto_close_checkbox.state(state)
        self._emergency_stop_button.state(["disabled"] if enabled else ["!disabled"])
        for button in self._mode_buttons:
            button.configure(state="normal" if enabled else "disabled")

    def _pipeline_worker(
        self,
        mode: ModeName,
        jobs: Sequence[Job],
        selected: set[str],
        preflight: PreflightResult,
        process_owner: BuildProcessOwner,
    ) -> None:
        try:
            clear_batch_receipts(selected)      # the batch's one cleanup: the selected jobs' earlier receipts
            preset_root = REPO_ROOT / "presets" / "visualizer_modes"
            entries = snapshot_curated_visualizer_preset_tree(preset_root)
            self._events.put(
                (
                    "footer",
                    f"Validated the authored preset directory with {len(entries)} artifacts.",
                    COLORS["green"],
                )
            )
            selected_runtime_jobs = selected & QRC_RUNTIME_JOB_KEYS
            if selected_runtime_jobs:
                self._events.put(
                    (
                        "footer",
                        "Checking the selected PySide6 binary QRC resource prerequisite…",
                        COLORS["amber"],
                    )
                )
                qrc_statuses = ensure_selected_qrc_current(mode, process_owner)
                qrc_assets = sum(len(status.input_paths) - 1 for status in qrc_statuses)
                self._events.put(
                    (
                        "footer",
                        f"QRC binary resource packs are current: {qrc_assets} QRC assets.",
                        COLORS["green"],
                    )
                )
            helper_status = helper_build_status(mode)
            all_ok = True
            aborted = False
            for index, job in enumerate(jobs):
                if job.key not in selected:
                    self._events.put(("job_skipped", job.key))
                    continue
                if process_owner.cancellation_requested:
                    aborted = True
                    for remaining in jobs[index:]:
                        if remaining.key in selected:
                            self._events.put(("job_cancelled", remaining.key))
                    break
                self._events.put(("job_running", job.key))
                result = run_job(job, preflight, process_owner=process_owner)
                if result.returncode == 0 and job.key == "reddit_helper":
                    if not record_helper_build(
                        mode,
                        helper_status.fingerprint,
                        artifact=job.expected_artifact,
                        state_path=HELPER_STATE_PATH,
                    ):
                        result = JobResult(
                            1,
                            "Build succeeded, but helper fingerprint could not be recorded",
                            result.log_path,
                            result.output_path,
                        )
                all_ok = all_ok and result.returncode == 0
                self._events.put(("job_done", job.key, result))
                if result.aborted or process_owner.cancellation_requested:
                    aborted = True
                    for remaining in jobs[index + 1:]:
                        if remaining.key in selected:
                            self._events.put(("job_cancelled", remaining.key))
                    break

            if aborted:
                message = "Pipeline aborted by operator. Remaining selected jobs did not start."
            else:
                message = (
                    "All selected jobs completed successfully."
                    if all_ok
                    else "Pipeline completed with one or more failures."
                )
            self._events.put(("pipeline_done", all_ok and not aborted, message, aborted))
        except BuildPipelineCancelled:
            for job in jobs:
                if job.key in selected:
                    self._events.put(("job_cancelled", job.key))
            self._events.put(
                (
                    "pipeline_done",
                    False,
                    "Pipeline aborted by operator. Selected jobs did not start.",
                    True,
                )
            )
        except Exception as exc:
            self._events.put(("pipeline_done", False, f"Pipeline failed: {exc}", False))
        finally:
            process_owner.shutdown()

    def _github_pipeline_worker(
        self,
        jobs: Sequence[Job],
        selected: set[str],
        preflight: PreflightResult,
        process_owner: BuildProcessOwner,
    ) -> None:
        """GitHub Remote: acknowledge each selected dispatch, build the Reddit Helper locally while GitHub
        works, retrieve and validate each download, then compile the opted-in installers for validated builds.

        Each selected Linux profile has its own GitHub run and dependent process owner; both may run alongside the
        Windows products without holding up their polling, retrieval, publishing or local installer steps. Cancelling
        the pipeline also cancels each Linux run. Completion waits for both Linux results.

        With the Linux native core in the same batch, the Linux products start only once it is published: they build
        against its run (``_job_arguments`` reads the published manifest), never the previous accepted one."""
        from tools import github_remote_build as remote

        by_key = {job.key: job for job in jobs}
        local_results: dict[str, JobResult] = {}
        linux_results: dict[str, JobResult] = {}
        remote_results: dict = {}
        linux_threads: list[threading.Thread] = []
        done: tuple | None = None
        try:
            clear_batch_receipts(selected)      # the batch's one cleanup: the selected jobs' earlier receipts
            commit = preflight.remote_commit
            if commit is None:
                raise RuntimeError("GitHub Remote pre-flight found no commit to build")
            for job in jobs:
                if job.key not in selected:
                    self._events.put(("job_skipped", job.key))
            remote_keys = [job.key for job in jobs if job.kind == "github" and job.key in selected]
            linux_after_native = "native_module_linux" in remote_keys
            helper_status = helper_build_status("github")

            def run_local(job: Job, owner: BuildProcessOwner = process_owner,
                          results: dict[str, JobResult] = local_results,
                          on_output: Callable[[str], None] | None = None) -> None:
                self._events.put(("job_running", job.key))
                result = run_job(job, preflight, process_owner=owner,
                                 **({"on_output": on_output} if on_output is not None else {}))
                if result.returncode == 0 and job.key == "reddit_helper":
                    if not record_helper_build(
                        "github", helper_status.fingerprint, artifact=job.expected_artifact, state_path=HELPER_STATE_PATH,
                    ):
                        result = JobResult(
                            1, "Build succeeded, but helper fingerprint could not be recorded",
                            result.log_path, result.output_path,
                        )
                results[job.key] = result
                self._events.put(("job_done", job.key, result))

            linux_started = False

            def start_linux_products() -> None:
                nonlocal linux_started
                if (linux_started or process_owner.cancellation_requested or not any(
                        key in selected and key in by_key for key in ("linux_screensaver", "linux_dashboard"))):
                    return
                linux_started = True

                def coordinate() -> None:
                    blocked = ""
                    for linux_key in ("linux_screensaver", "linux_dashboard"):
                        if linux_key not in selected or linux_key not in by_key:
                            continue
                        job = by_key[linux_key]
                        if blocked or process_owner.cancellation_requested:
                            aborted = process_owner.cancellation_requested
                            result = JobResult(130 if aborted else 1, "Aborted before dispatch" if aborted else blocked,
                                               EVIDENCE_DIR, job.output_dir, aborted=aborted)
                            linux_results[job.key] = result
                            self._events.put(("job_done", job.key, result))
                            continue
                        owner = process_owner.dependent()
                        admission = LinuxDispatchAdmission(commit.sha, "dashboard" if linux_key == "linux_dashboard" else "screensaver")

                        def run_linux(job: Job = job, owner: BuildProcessOwner = owner,
                                      admission: LinuxDispatchAdmission = admission) -> None:
                            try:
                                run_local(job, owner, linux_results, admission.observe)
                            except Exception as exc:
                                result = JobResult(1, f"Linux job failed: {exc}", EVIDENCE_DIR, job.output_dir)
                                linux_results[job.key] = result
                                self._events.put(("job_done", job.key, result))
                            finally:
                                admission.finish(linux_results.get(job.key))
                                owner.shutdown()

                        worker = threading.Thread(target=run_linux, name=f"foundry-{linux_key}-build", daemon=True)
                        linux_threads.append(worker)
                        worker.start()
                        # Only this coordinator waits for admission. Windows retrieval and local jobs continue.
                        # The script owns bounded lookup/failure; worker-finally also signals on cancellation.
                        # A second deadline from worker spawn would include prechecks/dispatch and expire early.
                        admission.ready.wait()
                        if not admission.permits_next():
                            blocked = (f"Not dispatched: preceding {linux_key} has no verified run acknowledgement; "
                                       f"inspect its log before retrying (commit {commit.sha}, token {admission.token or 'not observed'}). "
                                       + admission.error)

                coordinator = threading.Thread(target=coordinate, name="foundry-linux-admission", daemon=True)
                linux_threads.append(coordinator)
                coordinator.start()

            def local_helper() -> None:
                # While the Windows runs build on GitHub: the Reddit Helper locally.
                key = "reddit_helper"
                if key in selected and key in by_key and key not in local_results:
                    if not process_owner.cancellation_requested:
                        run_local(by_key[key])

            def emit(kind: str, key: str, payload: object) -> None:
                event = {"status": "job_status", "link": "job_link", "done": "job_done"}[kind]
                self._events.put((event, key, payload))
                if linux_after_native and kind == "done" and key == "native_module_linux" and payload.ok:
                    start_linux_products()          # its manifest is published: the products take this run's ID

            for key in remote_keys:
                self._events.put(("job_running", key))
            if remote_keys:
                remote_results = remote.run_remote_builds(
                    REPO_ROOT,
                    remote.GitHubCli(run=_owner_gh_runner(process_owner)),
                    remote_keys,
                    commit,
                    datetime.now().strftime("%Y%m%d_%H%M%S_%f"),
                    log_dir=EVIDENCE_DIR,
                    release_dir=RELEASE_DIR,
                    cancelled=lambda: process_owner.cancellation_requested,
                    emit=emit,
                    between=local_helper,
                    on_admitted=None if linux_after_native else start_linux_products,
                )
            else:
                start_linux_products()
            if not linux_started:
                # The shared owner withheld admission (or Stop arrived): finish every selected Linux row too.
                native = remote_results.get("native_module_linux")
                if linux_after_native and native is not None and not native.ok:
                    reason = f"this batch's Linux native core did not publish ({native.detail})"
                else:
                    reason = next((result.detail for result in remote_results.values() if not result.ok),
                                  "preceding GitHub request has no verified run acknowledgement")
                for key in ("linux_screensaver", "linux_dashboard"):
                    if key not in selected or key not in by_key:
                        continue
                    aborted = process_owner.cancellation_requested
                    result = JobResult(130 if aborted else 1,
                                       "Aborted before dispatch" if aborted else f"Not dispatched: {reason}",
                                       EVIDENCE_DIR, by_key[key].output_dir, aborted=aborted)
                    linux_results[key] = result
                    self._events.put(("job_done", key, result))
            local_helper()
            for key in ("screensaver_installer", "dashboard_installer"):
                if key not in selected:
                    continue
                job = by_key[key]
                if process_owner.cancellation_requested:
                    self._events.put(("job_cancelled", key))
                    continue
                run_local(job)                      # the venv tab's own installer job: local, GitHub has no say
            for thread in linux_threads:
                thread.join()                      # both Linux runs complete before pipeline_done
            aborted = process_owner.cancellation_requested
            every_result = {**remote_results, **local_results, **linux_results}
            all_ok = all(result.returncode == 0 for result in every_result.values())
            if aborted:
                message = "Pipeline aborted by operator. Active GitHub runs were cancelled."
            else:
                message = (
                    "All selected jobs completed successfully."
                    if all_ok
                    else "Pipeline completed with one or more failures."
                )
            if all_ok and not aborted:
                # The last stage, after every compile, validation, probe and installer: the items the operator
                # publishes move into release/gitpack. A failed or aborted batch moves nothing.
                try:
                    collected = remote.collect_gitpack(
                        by_key["dashboard"].output_dir.parent,
                        [key for key, result in every_result.items() if result.returncode == 0],
                        APP_VERSION, batch_ok=True)
                    if collected.held:
                        # Part of a succeeded job's set is missing: gitpack takes a set whole, so the batch fails.
                        all_ok = False
                        message = (f"All selected jobs completed, but a set for release/{remote.GITPACK_DIR} is "
                                   "incomplete. Not found to collect: " + ", ".join(collected.absent) + ". "
                                   "Left where their job put them: " + ", ".join(collected.held) + ".")
                    elif collected.absent:
                        message += " Not found to collect: " + ", ".join(collected.absent) + "."
                    if collected.moved:
                        message += f" Collected {len(collected.moved)} item(s) into release/{remote.GITPACK_DIR}."
                except (remote.RemoteBuildError, OSError) as exc:
                    all_ok = False
                    message = f"Pipeline completed, but collecting into release/{remote.GITPACK_DIR} failed: {exc}"
            done = ("pipeline_done", all_ok and not aborted, message, aborted)
        except BuildPipelineCancelled:
            done = ("pipeline_done", False, "Pipeline aborted by operator.", True)
        except Exception as exc:
            done = ("pipeline_done", False, f"Pipeline failed: {exc}", False)
        finally:
            # Also cancels a Linux job still running after a failure (its owner is a dependent), which then cancels
            # its GitHub run; the pipeline is done only once it has ended.
            process_owner.shutdown()
            for thread in linux_threads:
                thread.join()
            if done is not None:
                self._events.put(done)

    def _poll_events(self) -> None:
        if self._destroyed:
            return
        try:
            while True:
                self._dispatch_event(self._events.get_nowait())
                if self._destroyed:
                    return
        except queue.Empty:
            pass
        if self._destroyed:
            return
        self._tick_job_clocks()
        try:
            self._root.after(100, self._poll_events)
        except tk.TclError:
            self._destroyed = True

    def _set_job_status(self, key: str, base: str, fg: str | None = None, now: float | None = None) -> None:
        """Write a running row's status with its clock; the clock starts with the first status or running event."""
        now = time.monotonic() if now is None else now
        self._job_started.setdefault(key, now)
        self._job_base_text[key] = base
        text = elapsed_status_text(base, self._job_started[key], now)
        self._job_shown_text[key] = text
        options = {"text": text} if fg is None else {"text": text, "fg": fg}
        self._job_widgets[key].status.configure(**options)

    def _tick_job_clocks(self, now: float | None = None) -> None:
        """Advance every running row's clock from the existing 100 ms poll; a label is touched only when its text changes."""
        if not self._job_started:
            return
        now = time.monotonic() if now is None else now
        for key, started in self._job_started.items():
            text = elapsed_status_text(self._job_base_text.get(key, "Running…"), started, now)
            if self._job_shown_text.get(key) != text:
                self._job_shown_text[key] = text
                self._job_widgets[key].status.configure(text=text)

    def _end_job_clock(self, key: str) -> None:
        self._job_started.pop(key, None)
        self._job_base_text.pop(key, None)
        self._job_shown_text.pop(key, None)

    def _dispatch_event(self, event: tuple) -> None:
        kind = event[0]
        if kind == "preflight":
            _, mode, result = event
            if mode != normalize_mode(self._mode_var.get()) or self._running:
                return
            self._preflight = result
            self._preflight_label.configure(
                text=result.summary(),
                fg=COLORS["red"] if result.errors else COLORS["green"],
            )
            details = [*result.notes[:1], *result.errors[:2], *result.warnings[:2]]
            self._preflight_detail.configure(text="  ·  ".join(details))
            for job in self._jobs:
                widgets = self._job_widgets[job.key]
                if job.key in result.unavailable_jobs:
                    widgets.checkbox.state(["disabled"])
                    widgets.variable.set(False)
                    widgets.status.configure(text="Unavailable", fg=COLORS["red"])
                elif job.key in self._unavailable_jobs:
                    selected = widgets.selected_by_default                     # back since the last check: a fresh row
                    widgets.checkbox.state(["!disabled"])
                    widgets.variable.set(selected)
                    widgets.status.configure(text="Pending" if selected else "Unchanged",
                                             fg=COLORS["muted"] if selected else COLORS["green"])
            self._unavailable_jobs = set(result.unavailable_jobs)
            self._preflight_button.state(["!disabled"])
            blocker = start_blocked_reason(result)
            if blocker:
                # Errors keep Start off, with the reason on screen; warnings leave it live.
                self._start_button.state(["disabled"])
                self._footer_status.configure(text=f"Start is disabled: {blocker}", fg=COLORS["red"])
            else:
                self._start_button.state(["!disabled"])
                if str(self._footer_status.cget("text")).startswith("Start is disabled"):
                    self._footer_status.configure(text="Ready.", fg=COLORS["green"])
            return

        if kind == "footer":
            _, text, color = event
            self._footer_status.configure(text=text, fg=color)
            return

        if kind == "job_running":
            key = event[1]
            self._set_job_status(key, "Running…", COLORS["amber"])
            job_name = next(job.name for job in self._jobs if job.key == key)
            self._progress_bar.stop()
            self._progress_bar.configure(mode="indeterminate", maximum=100, value=0)
            self._progress_bar.start(PROGRESS_TICK_MS)
            self._progress_detail.configure(
                text=(
                    f"{job_name} · {self._progress_completed} / "
                    f"{self._progress_total} jobs complete"
                )
            )
            return

        if kind == "job_status":
            # GitHub Remote progress: the short state on the row, the running step in the progress line.
            _, key, text = event
            self._set_job_status(key, str(text).split(" · ")[0], COLORS["amber"])
            job_name = next(job.name for job in self._jobs if job.key == key)
            self._progress_detail.configure(text=f"{job_name} · {text}")
            return

        if kind == "job_link":
            _, key, url = event
            widgets = self._job_widgets[key]
            widgets.run_link._command = lambda target=str(url): webbrowser.open(target)
            widgets.run_link.pack(side="right", padx=(4, 2), before=widgets.status)
            return

        if kind == "job_skipped":
            widgets = self._job_widgets[event[1]]
            self._end_job_clock(event[1])
            widgets.status.configure(text="Skipped", fg=COLORS["faint"])
            return

        if kind == "job_cancelled":
            widgets = self._job_widgets[event[1]]
            self._end_job_clock(event[1])
            widgets.status.configure(text="Cancelled", fg=COLORS["red"])
            return

        if kind == "job_done":
            _, key, result = event
            widgets = self._job_widgets[key]
            success = result.returncode == 0
            self._end_job_clock(key)
            job_name = next(job.name for job in self._jobs if job.key == key)
            note = job_failure_note(job_name, result)
            if note is not None:
                # The readable reason (what the headless printer shows) reaches the row tooltip and the footer.
                self._failure_notes.append(note)
                if widgets.tip is not None:
                    widgets.tip.set_text(note.split(": ", 1)[-1])
                self._footer_status.configure(
                    text=footer_with_failures("Build failed.", self._failure_notes), fg=COLORS["red"]
                )
            self._progress_completed += 1
            self._progress_bar.stop()
            self._progress_bar.configure(
                mode="determinate",
                maximum=max(1, self._progress_total),
                value=self._progress_completed,
            )
            self._progress_detail.configure(
                text=f"{self._progress_completed} / {self._progress_total} jobs complete"
            )
            widgets.status.configure(
                text="Complete" if success else ("Aborted" if result.aborted else f"Failed {result.returncode}"),
                fg=COLORS["green"] if success else COLORS["red"],
            )
            widgets.log_link._command = lambda path=result.log_path: open_local_path(path)
            widgets.log_link.pack(side="right", padx=(4, 2), before=widgets.status)
            if result.evidence_path is not None and result.evidence_path.is_file():
                widgets.evidence_link._command = lambda path=result.evidence_path: open_local_path(path)
                widgets.evidence_link.pack(side="right", padx=(4, 2), before=widgets.log_link)
            if result.output_path.exists():
                widgets.output_link.pack(side="right", padx=(4, 2), before=widgets.log_link)
            return

        if kind == "pipeline_done":
            _, success, message, aborted = event
            self._running = False
            self._process_owner = None
            self._progress_bar.stop()
            self._progress_bar.configure(
                mode="determinate",
                maximum=max(1, self._progress_total),
                value=self._progress_completed,
            )
            self._progress_detail.configure(
                text=(
                    f"{self._progress_completed} / {self._progress_total} jobs · "
                    f"{'success' if success else 'finished with errors'}"
                )
            )
            self._set_controls_enabled(True)
            self._footer_status.configure(
                text=message if success else footer_with_failures(message, self._failure_notes),
                fg=COLORS["green"] if success else COLORS["red"],
            )
            if self._shutdown_requested:
                self._destroy_root()
                return
            if success and self._auto_close_var.get():
                self._footer_status.configure(
                    text=f"{message} Closing in {self.AUTO_CLOSE_MS // 1000} seconds…"
                )
                self._auto_close_after_id = self._root.after(
                    self.AUTO_CLOSE_MS,
                    self._auto_close_if_idle,
                )


def smoke_payload(mode: ModeName, *, iscc_override: Path | None = None) -> dict:
    status = helper_build_status(mode)
    preflight = run_preflight(mode, iscc_override=iscc_override)
    jobs = jobs_for_mode(mode)
    return {
        "success": not any(
            job.default_selected and not job.script.is_file()
            for job in jobs
        ),
        "mode": mode,
        "jobs": [
            {
                "key": job.key,
                "kind": job.kind,
                "script": str(job.script),
                "output_dir": str(job.output_dir),
                "default_selected": bool(job.default_selected),
            }
            for job in jobs
        ],
        "helper": {
            "needs_rebuild": status.needs_rebuild,
            "reason": status.reason,
            "input_count": status.input_count,
        },
        "preflight": {
            "errors": preflight.errors,
            "warnings": preflight.warnings,
        },
        "preferences_path": str(preferences_path()),
    }


def _print_headless(message: str) -> None:
    print(message, flush=True)


def run_headless(selected_keys: Sequence[str] | None = None, *, out: Callable[[str], None] = _print_headless,
                 iscc_override: Path | None = None) -> int:
    """GitHub Remote without the window: the tab's own pre-flight and pipeline, its events printed.

    ``selected_keys`` None selects what the tab pre-selects (both GitHub builds, both native cores, the Linux
    Dashboard, the installers, the Reddit Helper when stale), less any default the pre-flight marks unavailable.
    Ctrl+C is the Emergency Stop: it ends the local step and cancels the runs on GitHub.
    """
    mode: ModeName = "github"
    jobs = jobs_for_mode(mode)
    names = {job.key: job.name for job in jobs}
    preflight = run_preflight(mode, iscc_override=iscc_override)
    for line in (*preflight.notes, *(f"ERROR: {e}" for e in preflight.errors),
                 *(f"warning: {w}" for w in preflight.warnings)):
        out(f"[FOUNDRY] {line}")
    if preflight.errors:
        return 1
    if selected_keys is None:
        helper = helper_build_status(mode)
        selected = {
            job.key for job in jobs
            if job.default_selected and (job.key != "reddit_helper" or helper.needs_rebuild)
        }
        # As the tab unticks an unavailable row, a default the pre-flight cannot run drops out instead of blocking
        # the rest (the native cores while HEAD is unpushed; a Linux build without gh or its accepted native manifest).
        dropped = selected & preflight.unavailable_jobs
        if dropped:
            out("[FOUNDRY] Not selected (unavailable): " + ", ".join(names[job.key] for job in jobs if job.key in dropped))
            selected -= dropped
    else:
        selected = set(selected_keys)
    unknown = sorted(selected - set(names))
    blocked = sorted(selected & preflight.unavailable_jobs)
    if unknown or blocked or not selected:
        out(f"[FOUNDRY] Cannot run: unknown {unknown}, unavailable {blocked}" if unknown or blocked
            else "[FOUNDRY] Nothing selected")
        return 2
    out("[FOUNDRY] Selected: " + ", ".join(names[job.key] for job in jobs if job.key in selected))
    owner = BuildProcessOwner()
    host = SimpleNamespace(_events=queue.Queue())
    previous_handler = signal.signal(signal.SIGINT, lambda *_args: owner.cancel())
    worker = threading.Thread(
        target=BuildRunnerApp._github_pipeline_worker, args=(host, jobs, selected, preflight, owner), daemon=True,
    )
    worker.start()
    last_status: dict[str, str] = {}
    try:
        while True:
            try:
                event = host._events.get(timeout=0.5)
            except queue.Empty:
                continue
            kind = event[0]
            if kind == "pipeline_done":
                _, success, message, _aborted = event
                out(f"[FOUNDRY] {message}")
                return 0 if success else 1
            key = event[1]
            name = names.get(key, key)
            if kind == "job_status":
                if last_status.get(key) != event[2]:
                    last_status[key] = event[2]
                    out(f"[FOUNDRY] {name}: {event[2]}")
            elif kind == "job_link":
                out(f"[FOUNDRY] {name}: {event[2]}")
            elif kind == "job_done":
                result = event[2]
                state = "Complete" if result.returncode == 0 else ("Aborted" if result.aborted else "FAILED")
                out(f"[FOUNDRY] {name}: {state} - {result.detail} (log {result.log_path})")
            else:
                out(f"[FOUNDRY] {name}: {kind.removeprefix('job_')}")
    finally:
        signal.signal(signal.SIGINT, previous_handler)
        worker.join(timeout=30)


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Unified SRPSS Build Foundry")
    parser.add_argument("--mode", choices=("normal", "venv", "github"))
    parser.add_argument(
        "--smoke-test",
        action="store_true",
        help="Validate mode/job/fingerprint routing without opening the GUI or running builds",
    )
    parser.add_argument(
        "--run",
        action="store_true",
        help="run the GitHub Remote pipeline without the window; implies --mode github (Ctrl+C cancels the GitHub runs)",
    )
    parser.add_argument(
        "--select",
        nargs="+",
        metavar="JOB",
        help="with --run: job keys (screensaver dashboard reddit_helper screensaver_installer dashboard_installer "
             "linux_screensaver linux_dashboard native_module)",
    )
    parser.add_argument(
        "--iscc",
        type=Path,
        metavar="PATH",
        help="Inno Setup's ISCC.exe, when it is not in the Inno Setup 7/6 install folders or on PATH",
    )
    parser.add_argument(
        "--debug",
        action="store_true",
        help="Print the window's DPI awareness mode when the Build Foundry window opens",
    )
    args = parser.parse_args(argv)
    if args.run and args.mode is None:
        args.mode = "github"  # --run is the GitHub Remote pipeline; spelling the mode too stays valid
    return args


def main(argv: Sequence[str] | None = None) -> int:
    args = parse_args(argv)
    persisted = load_preferences()
    mode = normalize_mode(args.mode or persisted.mode)
    if args.smoke_test:
        payload = smoke_payload(mode, iscc_override=args.iscc)
        print(json.dumps(payload, indent=2))
        return 0 if payload["success"] else 1
    if args.run:
        if args.mode != "github":
            print(f"--run is the GitHub Remote pipeline; it cannot be combined with --mode {args.mode}")
            return 2
        return run_headless(args.select, iscc_override=args.iscc)

    if sys.platform != "win32":
        print("Warning: the SRPSS Build Foundry is intended for Windows")
    dpi_mode = enable_windows_dpi_awareness()
    set_windows_app_user_model_id()
    root = tk.Tk()
    root.withdraw()
    try:
        root.tk.call("tk", "appname", TASKBAR_TITLE)
    except tk.TclError:
        pass
    try:
        root.tk.call("tk", "scaling", max(1.0, root.winfo_fpixels("1i") / 72.0))
    except (tk.TclError, ValueError, TypeError):
        pass
    if args.debug:
        print(f"Build Foundry DPI mode: {dpi_mode}")
    BuildRunnerApp(root, initial_mode=mode, iscc_override=args.iscc)
    root.mainloop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
