"""A Settings round trip leaves no Python wrapper of a deleted QObject behind (6 Dec census, attributed offscreen).

The production dialog (never shown) replaces its initial tab's placeholder while it is constructed. Deferred
(``deleteLater``), the placeholder was still a child when the shadow pass walked the dialog with ``findChildren``
(``ui/widgets/control_shadow.py`` ``_style_scope``), and PySide then kept its wrapper after the widget was gone: one per
Settings exit, never freed. ``SettingsDialog._build_tab_by_key`` deletes it at once. The walks that must cover whole
trees (the destruction barriers, the round-trip census) use ``qobject_descendants``, proven in
``tests/test_runtime_destruction.py``.
"""
from __future__ import annotations

import gc

import pytest
import shiboken6
from PySide6.QtCore import QCoreApplication, QEvent, QObject

from tests.test_settings_session_l2_journal import _close
from tests.test_settings_session_l2d_revert import popups, rig  # noqa: F401  (fixtures)

pytestmark = pytest.mark.qt


def _invalid_wrappers() -> set[int]:
    gc.collect()
    return {id(o) for o in gc.get_objects() if isinstance(o, QObject) and not shiboken6.isValid(o)}


def _settle_earlier_deletes() -> None:
    """An earlier test's objects still awaiting ``deleteLater`` (a scene factory, whose artwork provider wrapper then
    turns invalid) are destroyed before the baseline, never inside these round trips."""
    for _ in range(3):
        QCoreApplication.processEvents()
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)


def _round_trips(rig, count: int) -> set[int]:  # noqa: F811
    _settle_earlier_deletes()
    before = _invalid_wrappers()
    for _ in range(count):
        rig.open()
        rig.drain()
        _close(rig)
        rig.dialog = None                                # the rig's own reference to the closed dialog
        for _ in range(3):
            QCoreApplication.processEvents()
            QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    return _invalid_wrappers() - before


def test_settings_round_trips_leave_no_wrapper_of_a_deleted_qobject(rig, popups):  # noqa: F811
    assert _round_trips(rig, 3) == set()


def test_negative_control_a_deferred_placeholder_delete_keeps_one_wrapper_per_exit(rig, popups, monkeypatch):  # noqa: F811
    monkeypatch.setattr(shiboken6, "delete", lambda widget: widget.deleteLater())
    assert len(_round_trips(rig, 3)) >= 3
