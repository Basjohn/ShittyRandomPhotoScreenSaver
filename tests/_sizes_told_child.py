"""The child of ``test_native_window_frame.py``: a framed window sized some five hundred times, now and then again by whoever
hears of it, and at last by one who does so every time. Prints what was asked for and what was told."""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


def main() -> int:
    from PySide6.QtCore import QCoreApplication, QEvent, QMetaObject, Qt
    from PySide6.QtQuick import QQuickWindow
    from PySide6.QtWidgets import QApplication

    from rendering.quick import bootstrap
    from smp.window import top_level
    from tests._window_frame_standin import frame_core
    from tools.tool_backend import start_tool_backend

    bootstrap.configure_quick_graphics(backend="vulkan", reason="sizes-told")
    app = QApplication(sys.argv[:1])
    start_tool_backend()
    window = QQuickWindow()
    window.setFlags(Qt.WindowType.Window | Qt.WindowType.FramelessWindowHint)
    bootstrap.host_quick_window(window)
    hwnd = int(window.winId())
    frame_core().window_frame(window, grip=5, corner=14)
    top_level.give_real_styles(hwnd)
    top_level.place(hwnd, (100, 100, 700, 500))
    window.setProperty("_q_showWithoutActivating", True)
    window.show()

    def turn(seconds: float = 0.0) -> None:
        end = time.perf_counter() + seconds
        QCoreApplication.processEvents()
        while time.perf_counter() < end:
            QCoreApplication.processEvents()

    turn(0.3)
    ratio = window.devicePixelRatio()
    asked: list[int] = []
    told: list[int] = []
    inside, deepest, again = [0], [0], [7]          # again: every so many-th that hears of a size asks for another

    def ask() -> None:
        asked.append(300 + (len(asked) * 7) % 500)
        top_level.place(hwnd, (100, 100, 100 + round(asked[-1] * ratio), 500))

    def hear(width: int) -> None:
        inside[0] += 1
        deepest[0] = max(deepest[0], inside[0])
        told.append(width)
        if len(told) % again[0] == 0 and len(asked) < limit[0]:
            ask()
        inside[0] -= 1

    limit = [10_000]
    window.widthChanged.connect(hear)
    for number in range(450):
        ask()
        if number % 5 == 0:
            turn()
    turn(0.1)
    said = {"asked": asked[:], "told": told[:]}
    asked.clear()
    told.clear()
    again[0], limit[0] = 1, 100
    ask()
    said["told_within_one_call"] = len(told)
    turn(0.3)
    said.update(asked_in_all_by_that_one=len(asked), told_in_all_to_that_one=len(told), deepest=deepest[0])
    QMetaObject.invokeMethod(window, "hide", Qt.ConnectionType.QueuedConnection)
    window.deleteLater()
    turn(0.1)
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    print(json.dumps(said), flush=True)
    del app
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
