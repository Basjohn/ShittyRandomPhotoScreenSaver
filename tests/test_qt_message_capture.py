"""Qt/QML message capture into a bounded rotating sidecar.

Qt/QML engine diagnostics emit through Qt's stderr channel, bypassing the Python
log pipeline. `install_qt_message_capture` routes them into a rotating
`screensaver_qml.log` so QML issues (e.g. the Clock retirement null-model storm)
are diagnosable from files. These bars pin the routing, level mapping, bounded
rotation config, idempotency, and that genuine errors also reach the main log.
"""
from __future__ import annotations

import logging

import pytest
from PySide6.QtCore import QtMsgType

from core.logging import qt_message_capture as cap


@pytest.fixture(autouse=True)
def _fresh_capture():
    cap.uninstall_qt_message_capture()
    yield
    cap.uninstall_qt_message_capture()


def _read(path) -> str:
    for handler in cap._QT_LOGGER.handlers:
        handler.flush()
    return path.read_text(encoding="utf-8") if path.exists() else ""


def test_install_creates_sidecar_and_captures_qml_warning(tmp_path) -> None:
    path = cap.install_qt_message_capture(tmp_path)
    assert path == tmp_path / "screensaver_qml.log"

    cap._log_qt_message(
        QtMsgType.QtWarningMsg,
        category="qml",
        file="file:///x/ClockAnalogueFace.qml",
        line=107,
        message="file:///x/ClockAnalogueFace.qml:107: TypeError: Cannot read property 'textColor' of null",
    )

    text = _read(path)
    assert "ClockAnalogueFace.qml:107" in text
    assert "Cannot read property 'textColor' of null" in text
    assert "WARNING" in text


def test_rotation_is_bounded(tmp_path) -> None:
    cap.install_qt_message_capture(tmp_path)
    handler = cap._handler
    assert handler is not None
    assert handler.maxBytes == cap._MAX_BYTES
    assert handler.backupCount == cap._BACKUP_COUNT
    # Bounded ceiling stays modest (<= ~8 MB) so a storm cannot fill the disk.
    assert cap._MAX_BYTES * (cap._BACKUP_COUNT + 1) <= 8 * 1024 * 1024


def test_level_mapping_covers_qt_message_types() -> None:
    assert cap._level_for(QtMsgType.QtDebugMsg) == logging.DEBUG
    assert cap._level_for(QtMsgType.QtInfoMsg) == logging.INFO
    assert cap._level_for(QtMsgType.QtWarningMsg) == logging.WARNING
    assert cap._level_for(QtMsgType.QtCriticalMsg) == logging.ERROR
    assert cap._level_for(QtMsgType.QtFatalMsg) == logging.CRITICAL


def test_install_is_idempotent(tmp_path) -> None:
    first = cap.install_qt_message_capture(tmp_path)
    handler_after_first = cap._handler
    second = cap.install_qt_message_capture(tmp_path)
    assert first == second
    assert cap._handler is handler_after_first
    assert len(cap._QT_LOGGER.handlers) == 1


def test_qt_error_is_forwarded_to_main_log(tmp_path, caplog) -> None:
    cap.install_qt_message_capture(tmp_path)
    with caplog.at_level(logging.ERROR, logger="qt"):
        cap._log_qt_message(
            QtMsgType.QtCriticalMsg,
            category="default",
            file=None,
            line=0,
            message="QQmlComponent: Component is not ready",
        )
    assert any("Component is not ready" in rec.message for rec in caplog.records)


def _refused(interval: str) -> None:
    cap._log_qt_message(QtMsgType.QtWarningMsg, category="default", file=None, line=0, echo=False, message=(
        "QEventDispatcherWin32Private::registerTimer: Failed to create a precise timer with interval "
        f"{interval}, downgrading to a coarse one..."))


def _other() -> None:
    cap._log_qt_message(QtMsgType.QtWarningMsg, category="qml", file=None, line=0, message="another matter", echo=False)


def test_refused_precise_timers_name_the_asker_once_and_are_counted(tmp_path, monkeypatch) -> None:
    """Eighty equal lines in 0.35 s said nothing about who had taken the 16 there are."""
    now = [100.0]
    monkeypatch.setattr(cap.time, "monotonic", lambda: now[0])
    path = cap.install_qt_message_capture(tmp_path)

    def a_page_of_combos() -> None:
        for interval in ("20 ms",) * 78 + ("16 ms", "5 ms"):
            now[0] += 0.004
            _refused(interval)

    a_page_of_combos()
    lines = [line for line in _read(path).splitlines() if "precise timer" in line]
    assert len(lines) == 1 and "test_qt_message_capture.py" in lines[0] and ":a_page_of_combos" in lines[0]
    assert "precise_timers_refused" not in _read(path)                   # the burst may go on

    _other()                                                              # it is over, and nothing else is changed
    text = _read(path)
    assert text.count("event=precise_timers_refused") == 1 and "more=79" in text and "'20 ms': 77" in text
    assert text.index("precise_timers_refused") < text.index("another matter") and "asked_by" not in text.splitlines()[-1]
    assert cap.get_qt_message_capture_metrics()["message_count"] == 81

    # A later one, and one after a pause, each start with their own asker; what is on is written at the end.
    _refused("20 ms")
    now[0] += 5.0
    _refused("16 ms")
    _refused("16 ms")
    cap.uninstall_qt_message_capture()
    text = path.read_text(encoding="utf-8")
    assert text.count("asked_by=") == 3 and text.count("event=precise_timers_refused") == 2
    assert text.index("more=1 ") < text.index("event=session_end")
