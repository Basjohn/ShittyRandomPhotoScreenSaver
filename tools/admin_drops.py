"""Files dropped from Explorer on a tool that runs as administrator. A library for the tools' own Qt windows.

Windows lets nothing from an ordinary program into one with an administrator's rights, and a drag is no exception: a tool
started from an administrator's terminal shows no-entry over its whole window and hears nothing of the drop. Windows' older
way, a message with the file names, can be let in, and only while no modern drop target stands in front of it. So the window
gives up its modern one, and what arrives is handed to the widget under it as the drop it would have been. Dragging inside
the window itself (a list's rows) needs the modern way and is gone then; that is why an ordinary run is left as it is.
"""
from __future__ import annotations

import ctypes
import sys
from ctypes import wintypes
from typing import Any

WM_DROPFILES, WM_COPYGLOBALDATA, MSGFLT_ALLOW = 0x0233, 0x0049, 1


def is_admin() -> bool:
    return sys.platform == "win32" and bool(ctypes.WinDLL("shell32").IsUserAnAdmin())


def let_files_in(window: Any) -> bool:
    """For a window that is shown already; True: it was needed, and drops arrive from now on."""
    if not is_admin():
        return False
    from PySide6.QtCore import QAbstractNativeEventFilter, QMimeData, QPoint, Qt, QUrl
    from PySide6.QtGui import QDragEnterEvent, QDropEvent
    from PySide6.QtWidgets import QApplication

    shell, user = ctypes.WinDLL("shell32"), ctypes.WinDLL("user32")
    shell.DragQueryFileW.argtypes = [ctypes.c_void_p, wintypes.UINT, wintypes.LPWSTR, wintypes.UINT]
    shell.DragQueryPoint.argtypes = [ctypes.c_void_p, ctypes.POINTER(wintypes.POINT)]
    shell.DragFinish.argtypes = [ctypes.c_void_p]
    shell.DragAcceptFiles.argtypes = [wintypes.HWND, wintypes.BOOL]
    user.ChangeWindowMessageFilterEx.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.DWORD, ctypes.c_void_p]
    revoke = ctypes.WinDLL("ole32").RevokeDragDrop
    revoke.argtypes = [wintypes.HWND]
    handle = int(window.winId())

    def names_and_place(drop: int) -> tuple[list[str], QPoint]:
        names, point = [], wintypes.POINT()
        for number in range(shell.DragQueryFileW(drop, 0xFFFFFFFF, None, 0)):
            text = ctypes.create_unicode_buffer(shell.DragQueryFileW(drop, number, None, 0) + 1)
            shell.DragQueryFileW(drop, number, text, len(text))
            names.append(text.value)
        shell.DragQueryPoint(drop, ctypes.byref(point))
        shell.DragFinish(drop)
        scale = window.devicePixelRatioF()
        return names, QPoint(round(point.x / scale), round(point.y / scale))

    class Drops(QAbstractNativeEventFilter):
        def nativeEventFilter(self, _kind, message):  # noqa: N802 - Qt's name
            told = wintypes.MSG.from_address(int(message))
            if told.message != WM_DROPFILES or told.hWnd != handle:
                return False, 0
            names, place = names_and_place(told.wParam)
            data = QMimeData()
            data.setUrls([QUrl.fromLocalFile(name) for name in names])
            target = window.childAt(place) or window
            while target is not window and not target.acceptDrops():
                target = target.parentWidget()
            place = target.mapFrom(window, place)
            how = (Qt.DropAction.CopyAction, data, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier)
            enter = QDragEnterEvent(place.toPointF(), *how)
            QApplication.sendEvent(target, enter)
            if enter.isAccepted():
                QApplication.sendEvent(target, QDropEvent(place.toPointF(), *how))
            return True, 0

    revoke(handle)
    for message in (WM_DROPFILES, WM_COPYGLOBALDATA):
        user.ChangeWindowMessageFilterEx(handle, message, MSGFLT_ALLOW, None)
    shell.DragAcceptFiles(handle, True)
    window._admin_drops = Drops()                  # Qt does not keep it
    QApplication.instance().installNativeEventFilter(window._admin_drops)
    return True
