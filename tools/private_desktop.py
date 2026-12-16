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
"""
from __future__ import annotations

import ctypes
import msvcrt
import os
import subprocess
from ctypes import wintypes

USER_DESKTOP = "Default"
_UOI_NAME = 2
_GENERIC_ALL = 0x10000000
_DESKTOP_READOBJECTS = 0x0001
_STARTF_USESTDHANDLES = 0x0100
_CREATE_NO_WINDOW = 0x08000000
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


class DesktopProcess:
    """The parts of ``subprocess.Popen`` a supervisor uses (``Popen`` cannot name a desktop)."""

    def __init__(self, kernel32, handle, pid: int) -> None:
        self._kernel32, self._handle, self.pid = kernel32, handle, int(pid)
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
        return self.returncode

    def poll(self) -> int | None:
        try:
            return self.wait(0)
        except subprocess.TimeoutExpired:
            return None

    def kill(self) -> None:
        if self.returncode is None:
            self._kernel32.TerminateProcess(self._handle, 1)


class PrivateDesktop:
    """``with PrivateDesktop() as desktop``: the desktop lives while this handle or a window on it does."""

    def __init__(self, name: str | None = None) -> None:
        self.name = name or f"SRPSS_Harness_{os.getpid()}"
        if self.name.casefold() in {USER_DESKTOP.casefold(), "winlogon", "screen-saver"}:
            raise ValueError(f"{self.name} is one of Windows' own desktops")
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
        if not self._handle:
            raise RuntimeError("the private desktop is not open")
        _user32, kernel32 = _libraries()
        startup, started = _STARTUPINFOW(), _PROCESS_INFORMATION()
        startup.cb, startup.lpDesktop = ctypes.sizeof(startup), self.name
        output = None
        if stdout is not None:
            output = msvcrt.get_osfhandle(stdout.fileno())
            os.set_handle_inheritable(output, True)
            startup.dwFlags = _STARTF_USESTDHANDLES
            startup.hStdOutput = startup.hStdError = output
        try:
            line = ctypes.create_unicode_buffer(subprocess.list2cmdline([str(part) for part in command]))
            if not kernel32.CreateProcessW(None, line, None, None, output is not None, _CREATE_NO_WINDOW, None,
                                           None if cwd is None else str(cwd), ctypes.byref(startup),
                                           ctypes.byref(started)):
                raise ctypes.WinError(ctypes.get_last_error())
        finally:
            if output is not None:
                os.set_handle_inheritable(output, False)
        kernel32.CloseHandle(started.hThread)
        return DesktopProcess(kernel32, started.hProcess, started.dwProcessId)

    def violation(self) -> list[str]:
        """Names the one way this desktop could be seen or take the user's input: being the active one."""
        active = active_desktop_name()
        return [f"the private desktop {self.name} became the active one"] if active == self.name else []
