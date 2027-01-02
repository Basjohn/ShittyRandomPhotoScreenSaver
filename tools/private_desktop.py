"""A private Windows desktop for the harnesses: the saver on a desktop that is not the user's, with nothing on screen.

A secure screen saver does not run on the user's ``Default`` desktop, and neither does one started by Winlogon. What
that changes for the product is reproduced here without Winlogon: ``is_interactive_user_desktop()`` is False, no shell
window exists, the windows never take the user's focus, and a browser started here would be stranded here.

``CreateDesktopW`` makes the desktop in the session's own window station; a process started on it draws real windows
through the real GPU, and posted input and frame read-backs work. Nothing here ever calls ``SwitchDesktop``, so the
user's desktop stays the active one and no pixel reaches a display; ``violation`` is the proof the harness polls.

It is not Winlogon: no lock or unlock, no job object ending the saver at an unlock, no SYSTEM token, and no real
(hardware) input. Windows on an inactive desktop are not composited, so frame pacing here is never evidence of cadence.
Nor do they get ``WM_DISPLAYCHANGE``: a Qt process hears a monitor leave or return only while it has a window
(``d1_run.py`` holds a never-shown one; R-292).

Every test process runs on one too (operator, 23 Dec: "ones that render on screen"). ``tests/conftest.py`` and
``tests/run_chunked.py`` ask ``on_the_users_desktop()`` and, there, hand their own command to
``rerun_on_the_test_desktop()``. It is the process that moves, never single windows: a popup, a tooltip, a message box
or a preview's child process opens on its process's desktop, whatever opened it. All runs share ``TEST_DESKTOP`` by name
(each desktop takes its own desktop heap from the session's); Windows drops it when the last process on it ends.
"""
from __future__ import annotations

import ctypes
import msvcrt
import os
import subprocess
import sys
from ctypes import wintypes

from core.windows.desktop_context import OUR_DESKTOPS, is_our_hidden_desktop

USER_DESKTOP = "Default"
TEST_DESKTOP = f"{OUR_DESKTOPS}Tests"
_UOI_NAME = 2
_GENERIC_ALL = 0x10000000
_DESKTOP_READOBJECTS = 0x0001
_STARTF_USESTDHANDLES = 0x0100
_CREATE_SUSPENDED = 0x00000004
_CREATE_NO_WINDOW = 0x08000000
_STANDARD_HANDLES = {"hStdInput": -10, "hStdOutput": -11, "hStdError": -12}
_JOB_EXTENDED_LIMITS, _JOB_LIMITS_BYTES, _JOB_LIMIT_FLAGS_AT = 9, 144, 16       # JOBOBJECT_EXTENDED_LIMIT_INFORMATION
_JOB_KILL_ON_CLOSE, _JOB_SILENT_BREAKAWAY = 0x2000, 0x1000
_WAIT_OBJECT_0 = 0x0
_INFINITE = 0xFFFFFFFF


class _STARTUPINFOW(ctypes.Structure):
    _fields_ = [("cb", wintypes.DWORD), ("lpReserved", wintypes.LPWSTR), ("lpDesktop", wintypes.LPWSTR),
                ("lpTitle", wintypes.LPWSTR), ("dwX", wintypes.DWORD), ("dwY", wintypes.DWORD),
                ("dwXSize", wintypes.DWORD), ("dwYSize", wintypes.DWORD), ("dwXCountChars", wintypes.DWORD),
                ("dwYCountChars", wintypes.DWORD), ("dwFillAttribute", wintypes.DWORD), ("dwFlags", wintypes.DWORD),
                ("wShowWindow", wintypes.WORD), ("cbReserved2", wintypes.WORD), ("lpReserved2", ctypes.c_void_p),
                ("hStdInput", wintypes.HANDLE), ("hStdOutput", wintypes.HANDLE), ("hStdError", wintypes.HANDLE)]


class _PROCESS_INFORMATION(ctypes.Structure):
    _fields_ = [("hProcess", wintypes.HANDLE), ("hThread", wintypes.HANDLE), ("dwProcessId", wintypes.DWORD),
                ("dwThreadId", wintypes.DWORD)]


def _libraries():
    user32 = ctypes.WinDLL("user32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    user32.CreateDesktopW.restype = wintypes.HANDLE
    user32.CreateDesktopW.argtypes = [wintypes.LPCWSTR, wintypes.LPCWSTR, ctypes.c_void_p, wintypes.DWORD,
                                      wintypes.DWORD, ctypes.c_void_p]
    user32.OpenInputDesktop.restype = wintypes.HANDLE
    user32.OpenInputDesktop.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    user32.CloseDesktop.argtypes = [wintypes.HANDLE]
    user32.GetUserObjectInformationW.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD,
                                                 ctypes.c_void_p]
    kernel32.CreateProcessW.argtypes = [wintypes.LPCWSTR, wintypes.LPWSTR, ctypes.c_void_p, ctypes.c_void_p,
                                        wintypes.BOOL, wintypes.DWORD, ctypes.c_void_p, wintypes.LPCWSTR,
                                        ctypes.c_void_p, ctypes.c_void_p]
    kernel32.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
    kernel32.WaitForSingleObject.restype = wintypes.DWORD
    kernel32.GetExitCodeProcess.argtypes = [wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD)]
    kernel32.TerminateProcess.argtypes = [wintypes.HANDLE, wintypes.UINT]
    kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
    kernel32.GetStdHandle.argtypes = [wintypes.DWORD]
    kernel32.GetStdHandle.restype = wintypes.HANDLE
    kernel32.GetConsoleProcessList.argtypes = [ctypes.POINTER(wintypes.DWORD), wintypes.DWORD]
    kernel32.ResumeThread.argtypes = [wintypes.HANDLE]
    kernel32.CreateJobObjectW.argtypes = [ctypes.c_void_p, wintypes.LPCWSTR]
    kernel32.CreateJobObjectW.restype = wintypes.HANDLE
    kernel32.SetInformationJobObject.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD]
    kernel32.AssignProcessToJobObject.argtypes = [wintypes.HANDLE, wintypes.HANDLE]
    return user32, kernel32


def active_desktop_name() -> str | None:
    """The desktop that has the screen and the input now; None when Windows refuses to say (Winlogon's own does)."""
    user32, _kernel32 = _libraries()
    handle = user32.OpenInputDesktop(0, False, _DESKTOP_READOBJECTS)
    if not handle:
        return None
    try:
        name = ctypes.create_unicode_buffer(256)
        if not user32.GetUserObjectInformationW(handle, _UOI_NAME, name, ctypes.sizeof(name), None):
            return None
        return name.value
    finally:
        user32.CloseDesktop(handle)


def on_the_users_desktop() -> bool:
    """Whether a window this process opens would be on the user's screen. A desktop Windows will not name counts."""
    from core.windows.desktop_context import desktop_name

    return desktop_name().casefold() in {USER_DESKTOP.casefold(), "unknown"}


#: What a rerun is told on its command line (``-X``), for the case that Windows will not name its desktop.
AGAIN = "srpss_rerun"


def rerun_on_the_test_desktop() -> int:
    """This process's own command line on the test desktop, in this process's place: the same folder, environment,
    console and standard streams, ended with this process if that is killed. Its exit status, as ``sys.exit`` takes it
    (a crash code is above what a C long holds).

    Only ever once: whoever asks without looking where he is (``on_the_users_desktop``) would start himself again and
    again, and did, 3,000 processes deep (2 Jan 2027)."""
    if AGAIN in sys._xoptions or not on_the_users_desktop():
        raise RuntimeError("this process is not on the user's desktop any more: ask on_the_users_desktop() before the rerun")
    for stream in (sys.stdout, sys.stderr):
        if stream is not None:
            stream.flush()
    with PrivateDesktop(TEST_DESKTOP) as desktop:
        process = desktop.start_in_this_place([sys.executable, "-X", AGAIN, *sys.orig_argv[1:]])
        try:
            code = process.wait()
        except KeyboardInterrupt:                   # Ctrl+C reached the run as well: its own answer counts
            code = process.wait()
    return ctypes.c_int32(code).value


def start_on_the_users_desktop(command: list[str], *, cwd=None, stdout=None) -> DesktopProcess:
    """From a test process, which is elsewhere: ``command`` where the user would have started it. Only for a process that
    opens no window there."""
    return _start(USER_DESKTOP, command, cwd=cwd, stdout=stdout)


class DesktopProcess:
    """The parts of ``subprocess.Popen`` a supervisor uses (``Popen`` cannot name a desktop)."""

    def __init__(self, kernel32, handle, pid: int, job=None) -> None:
        self._kernel32, self._handle, self.pid, self._job = kernel32, handle, int(pid), job
        self.returncode: int | None = None

    def wait(self, timeout: float | None = None) -> int:
        if self.returncode is None:
            milliseconds = _INFINITE if timeout is None else max(0, int(timeout * 1000))
            if self._kernel32.WaitForSingleObject(self._handle, milliseconds) != _WAIT_OBJECT_0:
                raise subprocess.TimeoutExpired(f"pid {self.pid}", timeout)
            code = wintypes.DWORD()
            if not self._kernel32.GetExitCodeProcess(self._handle, ctypes.byref(code)):
                raise ctypes.WinError(ctypes.get_last_error())
            self.returncode = int(code.value)
            self._kernel32.CloseHandle(self._handle)
            self._handle = None
            if self._job is not None:
                self._kernel32.CloseHandle(self._job)
                self._job = None
        return self.returncode

    def poll(self) -> int | None:
        try:
            return self.wait(0)
        except subprocess.TimeoutExpired:
            return None

    def kill(self) -> None:
        if self.returncode is None:
            self._kernel32.TerminateProcess(self._handle, 1)


def _start(desktop: str, command: list[str], *, cwd=None, stdout=None) -> DesktopProcess:
    _user32, kernel32 = _libraries()
    if stdout is None:
        return _create(kernel32, desktop, command, {}, _CREATE_NO_WINDOW, cwd=cwd)
    output = msvcrt.get_osfhandle(stdout.fileno())
    os.set_handle_inheritable(output, True)
    try:
        return _create(kernel32, desktop, command, {"hStdOutput": output, "hStdError": output}, _CREATE_NO_WINDOW, cwd=cwd)
    finally:
        os.set_handle_inheritable(output, False)


def _create(kernel32, desktop: str, command, streams: dict, flags: int, *, cwd=None, job=None) -> DesktopProcess:
    startup, started = _STARTUPINFOW(), _PROCESS_INFORMATION()
    startup.cb, startup.lpDesktop = ctypes.sizeof(startup), desktop
    if streams:
        startup.dwFlags = _STARTF_USESTDHANDLES
        for field, handle in streams.items():
            setattr(startup, field, handle)
    line = ctypes.create_unicode_buffer(subprocess.list2cmdline([str(part) for part in command]))
    if not kernel32.CreateProcessW(None, line, None, None, bool(streams), flags | (_CREATE_SUSPENDED if job else 0),
                                   None, None if cwd is None else str(cwd), ctypes.byref(startup),
                                   ctypes.byref(started)):
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        if job is not None:                     # before its first instruction, so it can never outlive this process
            if not kernel32.AssignProcessToJobObject(job, started.hProcess):
                error = ctypes.get_last_error()
                kernel32.TerminateProcess(started.hProcess, 1)
                raise ctypes.WinError(error)
            kernel32.ResumeThread(started.hThread)
    finally:
        kernel32.CloseHandle(started.hThread)
    return DesktopProcess(kernel32, started.hProcess, started.dwProcessId, job)


class PrivateDesktop:
    """``with PrivateDesktop() as desktop``: the desktop lives while this handle or a window on it does."""

    def __init__(self, name: str | None = None) -> None:
        self.name = name or f"{OUR_DESKTOPS}Harness_{os.getpid()}"
        if not is_our_hidden_desktop(self.name):        # a product on it knows by the name that nobody hears it
            raise ValueError(f"the name {self.name!r} does not begin with {OUR_DESKTOPS}")
        self._handle = None

    def __enter__(self) -> PrivateDesktop:
        user32, _kernel32 = _libraries()
        self._handle = user32.CreateDesktopW(self.name, None, None, 0, _GENERIC_ALL, None)
        if not self._handle:
            raise ctypes.WinError(ctypes.get_last_error())
        return self

    def __exit__(self, *_exc) -> None:
        handle, self._handle = self._handle, None
        if handle:
            _libraries()[0].CloseDesktop(handle)

    def start(self, command: list[str], *, cwd=None, stdout=None) -> DesktopProcess:
        """``command`` on this desktop, without a console; ``stdout`` (a real file) takes its stdout and stderr."""
        self._require_open()
        return _start(self.name, command, cwd=cwd, stdout=stdout)

    def start_in_this_place(self, command: list[str]) -> DesktopProcess:
        """``command`` on this desktop as if it were this process: its standard streams, its console (a process without
        one gets none: a new console may open in the user's terminal), and never alive after it.

        The job is the one Python's own launcher keeps for its interpreter: what ``command`` starts is not in it, so a
        run's detached children live and die as they would without the detour."""
        self._require_open()
        _user32, kernel32 = _libraries()
        streams = {}
        for field, which in _STANDARD_HANDLES.items():
            handle = kernel32.GetStdHandle(which & 0xFFFFFFFF)
            if handle and handle != wintypes.HANDLE(-1).value:
                os.set_handle_inheritable(handle, True)
                streams[field] = handle
        console = kernel32.GetConsoleProcessList((wintypes.DWORD * 1)(), 1)
        job = kernel32.CreateJobObjectW(None, None)
        limits = (ctypes.c_byte * _JOB_LIMITS_BYTES)()
        wintypes.DWORD.from_buffer(limits, _JOB_LIMIT_FLAGS_AT).value = _JOB_KILL_ON_CLOSE | _JOB_SILENT_BREAKAWAY
        if not job or not kernel32.SetInformationJobObject(job, _JOB_EXTENDED_LIMITS, limits, ctypes.sizeof(limits)):
            raise ctypes.WinError(ctypes.get_last_error())
        return _create(kernel32, self.name, command, streams, 0 if console else _CREATE_NO_WINDOW, job=job)

    def _require_open(self) -> None:
        if not self._handle:
            raise RuntimeError("the private desktop is not open")

    def violation(self) -> list[str]:
        """Names the one way this desktop could be seen or take the user's input: being the active one."""
        active = active_desktop_name()
        return [f"the private desktop {self.name} became the active one"] if active == self.name else []
