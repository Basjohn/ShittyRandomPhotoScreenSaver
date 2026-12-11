"""A retained presentation torn down prints no QML binding errors (13.2).

Reddit, Friend Pulse and Abandonment Issues delegates read their presentation root (or their view) by id. When the
display root is released with the presentations still attached (the fail-closed exit), the delegates are destroyed
after those ids went null and Qt printed ``Cannot read property ... of null``. Each family is built through the
production host the way its own presentation tests build it, then torn down the orderly way (retire first) and the
abrupt way (root released while attached); any Qt warning fails the test."""
from __future__ import annotations

import pytest
from PySide6.QtCore import QCoreApplication, QEvent, QObject, qInstallMessageHandler

from rendering.quick.scene_controller import QuickSceneFactory
from rendering.quick.widgets.host import OverlayWidgetGeometry
from tests.test_qtquick_reddit_presentation import _create_host

GEOMETRY = OverlayWidgetGeometry(25.0, 30.0, 620.0, 300.0)


def _reddit(host, tmp_path):
    from rendering.quick.widgets.reddit import RetainedRedditPresentation
    from tests.test_qtquick_reddit_presentation import _model, _post
    model = _model()
    model.publish_posts((_post(1), _post(2), _post(3)), now_ts=20_000.0)
    return RetainedRedditPresentation(host=host, model=model, geometry=GEOMETRY,
                                      on_open_requested=lambda url: True, on_refresh_requested=lambda: True)


def _friend_pulse(host, tmp_path):
    from rendering.quick.widgets.friend_pulse import RetainedFriendPulsePresentation
    from tests.test_qtquick_friend_pulse_presentation import (
        FriendPulseEntry, FriendPulseProjection, FriendPulseRow, FriendPulseSnapshot, SteamResultStatus,
        _RuntimeService, _model)
    model = _model(_RuntimeService(), view_mode="grid")
    model.activate(object())
    snapshot = FriendPulseSnapshot(status=SteamResultStatus.SUCCESS, authoritative=True, playing_count=1,
                                   online_count=1, entries=(FriendPulseEntry("opaque", "Ada", 10, "Half-Life"),))
    model.on_friend_pulse_runtime_snapshot(snapshot, FriendPulseProjection(
        "ready", "1 friend playing",
        (FriendPulseRow(primary="Ada", secondary="Half-Life", presence_text="Online", online=True,
                        changed=True, identity_fingerprint="opaque"),)))
    return RetainedFriendPulsePresentation(host=host, model=model, geometry=GEOMETRY)


def _abandonment_issues(host, tmp_path):
    from rendering.quick.widgets.abandonment_issues import RetainedAbandonmentIssuesPresentation
    from tests.test_qtquick_abandonment_issues_presentation import _model, _presentation
    model = _model()
    model.activate()
    model.on_abandonment_presentation(_presentation(tmp_path / "archive.png"), animate=False)
    return RetainedAbandonmentIssuesPresentation(host=host, model=model, geometry=GEOMETRY, fade_opacity=1.0)


@pytest.mark.parametrize("build", [_reddit, _friend_pulse, _abandonment_issues])
@pytest.mark.parametrize("retire_first", [True, False], ids=["retired_first", "root_released_attached"])
def test_teardown_prints_no_binding_errors(qt_app, tmp_path, build, retire_first):
    owner = QObject()
    factory = QuickSceneFactory(owner)
    context, root, host = _create_host(factory, owner)
    presentation = build(host, tmp_path)
    if hasattr(presentation, "activate"):
        presentation.activate()
    for _ in range(5):
        qt_app.processEvents()
    messages: list[str] = []
    previous = qInstallMessageHandler(lambda level, context_, text: messages.append(text))
    try:
        if retire_first:
            host.retire_all()
        root.setParentItem(None)
        root.setParent(None)
        root.deleteLater()
        context.deleteLater()
        owner.deleteLater()
        factory.deleteLater()
        for _ in range(4):
            QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
            qt_app.processEvents()
    finally:
        qInstallMessageHandler(previous)
    assert messages == []
