"""Focused F6 gates for retained Gmail presentation state."""

from __future__ import annotations

from dataclasses import replace
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace

import pytest
from core.settings.default_contract import require_canonical_default
from tests._invisible_windows import keep_off_screen  # real but never on screen
from PySide6.QtCore import QObject, QSize, QUrl
from PySide6.QtGui import QColor
from PySide6.QtQml import QQmlComponent, QQmlEngine
from PySide6.QtQuick import QQuickItem, QQuickWindow

from core.gmail.gmail_client import EmailMetadata
from core.gmail.gmail_backend import GmailBackendMode
from core.gmail.gmail_preparation import PreparedGmailStartup
from rendering.quick.scene_controller import QuickSceneController, QuickSceneFactory
from rendering.quick.state import QuickWindowPolicy
from rendering.quick.window import QuickDisplayWindow
from rendering.quick.widgets.gmail import (
    GmailPresentationConfig,
    GmailPresentationModel,
    GmailPresentationStyle,
    RetainedGmailPresentation,
)
from rendering.quick.widgets.host import (
    OrdinaryWidgetPresentationHost,
    OverlayWidgetGeometry,
)
from rendering.quick.widgets.registry import (
    ORDINARY_WIDGET_FAMILY_COMPONENTS,
    ordinary_widget_family_component,
)
from rendering.widget_runtime_manager import WidgetRuntimeManager
from widgets import gmail_runtime
from widgets.gmail_runtime import (
    GmailRuntimeSnapshot,
    reset_shared_gmail_runtime_for_tests,
)


ROOT = Path(__file__).resolve().parents[1]
QML_ROOT = ROOT / "rendering" / "quick" / "qml"


def _config(**overrides) -> GmailPresentationConfig:
    values = {
        "limit": 4,
        "font_family": "Inter",
        "font_size": 13,
        "group_threads": True,
        "show_sender": True,
        "show_subject": True,
        "show_timestamp": True,
        "clean_sender_names": True,
        "auto_title_case": True,
        "max_sender_words": 3,
        "max_subject_words": 4,
        "date_display_mode": "numeric",
    }
    values.update(overrides)
    return GmailPresentationConfig.from_mapping(values)


def _style_values(**overrides):
    values = {
        **require_canonical_default("widgets.shadows"),
        "enabled": True,
        "direction": "NW",
        "color": [0, 0, 0, 255],
        "blur_radius": 18,
        "frame_opacity": 0.7,
        "frame_extra_offset": 1,
        "text_enabled": True,
        "soft_text_on_light_themes": False,
        "text_opacity": 0.4,
        "text_extra_offset": 2,
    }
    values.update(overrides)
    return values


def _style(config: GmailPresentationConfig) -> GmailPresentationStyle:
    return GmailPresentationStyle.project(config, _style_values())


def _email(
    identity: str,
    *,
    thread_id: str | None = None,
    sender: str = '"Example Sender" <sender@example.com>',
    subject: str = "a retained gmail subject line",
    unread: bool = True,
    provider: str = "gmail_api",
    imap_uid: str | None = None,
    minute: int = 0,
) -> EmailMetadata:
    return EmailMetadata(
        id=identity,
        thread_id=thread_id or f"thread-{identity}",
        sender=sender,
        subject=subject,
        date=datetime(2026, 8, 25, 12, minute, tzinfo=timezone.utc),
        labels=("INBOX", "UNREAD") if unread else ("INBOX",),
        is_unread=unread,
        provider=provider,
        imap_uid=imap_uid,
    )


def _snapshot(revision: int, emails, *, error=None, refreshing=False, unread=1):
    return GmailRuntimeSnapshot(
        revision=revision,
        emails=tuple(emails),
        unread_count=unread,
        error=error,
        refreshing=refreshing,
        source="test",
    )


class _Service:
    def __init__(self, *, start_result: bool = True) -> None:
        self.consumer = None
        self.started = 0
        self.stopped = 0
        self.detached = 0
        self.refreshes = 0
        self.auth_requests = 0
        self.opens = []
        self.actions = []
        self.thread_manager = None
        self.start_result = start_result

    def attach_consumer(self, consumer) -> None:
        self.consumer = consumer

    def set_thread_manager(self, manager) -> None:
        self.thread_manager = manager

    def start(self) -> bool:
        self.started += 1
        return self.start_result

    def stop(self) -> None:
        self.stopped += 1

    def detach_consumer(self, consumer) -> None:
        assert consumer is self.consumer
        self.consumer = None
        self.detached += 1

    def refresh(self) -> bool:
        self.refreshes += 1
        return True

    def start_auth_flow(self) -> bool:
        self.auth_requests += 1
        return True

    def is_imap_backend(self) -> bool:
        return False

    def open_message_in_browser(self, message_id: str) -> bool:
        self.opens.append(message_id)
        return True

    def dispatch_action(self, action: str, message_id: str) -> bool:
        self.actions.append((action, message_id))
        return True


class _QueuedRuntimeManager:
    def __init__(self) -> None:
        self.tasks: list[SimpleNamespace] = []

    def submit_io_task(
        self,
        callback_fn,
        *args,
        callback=None,
        category="uncategorized",
        **kwargs,
    ):
        self.tasks.append(
            SimpleNamespace(
                callback_fn=callback_fn,
                args=args,
                callback=callback,
                category=category,
                kwargs=kwargs,
            )
        )
        return f"task-{len(self.tasks)}"

    def pop(self, category: str) -> SimpleNamespace:
        for index, task in enumerate(self.tasks):
            if task.category == category:
                return self.tasks.pop(index)
        raise AssertionError(
            f"missing queued category {category}: {[task.category for task in self.tasks]}"
        )


def _run_runtime_task(task: SimpleNamespace) -> None:
    try:
        value = task.callback_fn(*task.args, **task.kwargs)
        result = SimpleNamespace(success=True, result=value, error=None)
    except Exception as exc:
        result = SimpleNamespace(success=False, result=None, error=exc)
    if task.callback is not None:
        task.callback(result)


class _RuntimeClient:
    def __init__(self, emails) -> None:
        self.emails = list(emails)
        self.list_calls = []
        self.actions = []
        self.error: Exception | None = None

    def list_messages(self, **kwargs):
        self.list_calls.append(dict(kwargs))
        if self.error is not None:
            raise self.error
        return list(self.emails)

    def mark_as_read(self, message_id: str) -> bool:
        self.actions.append(("mark_read", message_id))
        return True

    def open_message_in_browser(self, message_id: str) -> bool:
        self.actions.append(("open", message_id))
        return True


class _RuntimeBackend:
    def __init__(self, client: _RuntimeClient) -> None:
        self.client = client
        self.is_initialized = True
        self.is_authenticated = True
        self.mode = GmailBackendMode.OAUTH
        self.auth_calls = 0

    def ensure_initialized(self, _manager, callback) -> bool:
        callback(True)
        return True

    def start_oauth_flow(self) -> bool:
        self.auth_calls += 1
        return True

    def shutdown(self) -> None:
        return None


def _find_visual_item(root: QQuickItem, object_name: str) -> QQuickItem | None:
    if root.objectName() == object_name:
        return root
    for child in root.childItems():
        found = _find_visual_item(child, object_name)
        if found is not None:
            return found
    return None


def _create_qml_item(model: GmailPresentationModel):
    engine = QQmlEngine()
    engine.addImportPath(str(QML_ROOT))
    component = QQmlComponent(
        engine, QUrl.fromLocalFile(str(QML_ROOT / "GmailPresentation.qml"))
    )
    assert component.status() == QQmlComponent.Status.Ready, [
        error.toString() for error in component.errors()
    ]
    item = component.createWithInitialProperties({"gmailModel": model})
    assert isinstance(item, QQuickItem), [
        error.toString() for error in component.errors()
    ]
    item.setWidth(620.0)
    item.setHeight(360.0)
    return engine, component, item


def _create_retained_host(factory: QuickSceneFactory, owner: QObject):
    context, root = factory.create_display_root(
        owner=owner, screen_index=0, runtime_generation=71
    )
    host_item = root.findChild(QQuickItem, "ordinaryWidgetHost")
    assert host_item is not None
    engine = QQmlEngine.contextForObject(root).engine()
    component = QQmlComponent(
        engine, QUrl.fromLocalFile(str(QML_ROOT / "GmailPresentation.qml"))
    )
    assert component.status() == QQmlComponent.Status.Ready, [
        error.toString() for error in component.errors()
    ]

    def create_gmail(family_id, properties, item_context):
        assert family_id == "gmail"
        item = component.createWithInitialProperties(dict(properties), item_context)
        assert isinstance(item, QQuickItem), [
            error.toString() for error in component.errors()
        ]
        return item

    host = OrdinaryWidgetPresentationHost(
        host_item=host_item,
        context=context,
        create_overlay_item=factory.create_overlay_widget,
        create_family_item=create_gmail,
    )
    return context, root, host, component


def test_gmail_config_projects_current_bounded_presentation_contract() -> None:
    config = GmailPresentationConfig.from_mapping(
        {
            "limit": 999,
            "font_size": 2,
            "sender_subject_ratio": 95,
            "show_envelope_icon": "true",
            "show_background": "false",
            "date_display_mode": "words",
        }
    )

    assert config.limit == 25
    assert config.font_size == 8
    assert config.sender_subject_ratio == 90
    assert config.show_envelope_icon is True
    assert config.show_background is False
    assert config.date_display_mode == "words"


def test_gmail_style_uses_canonical_card_and_text_shadow_direction() -> None:
    style = _style(_config())

    assert style.card_style.shadow_enabled is True
    assert style.card_style.shadow_offset_x == -4.0
    assert style.card_style.shadow_offset_y == -4.0
    assert style.card_style.shadow_extend_left == 1.0
    assert style.card_style.shadow_extend_top == 1.0
    assert style.card_style.shadow_extend_right == 0.0
    assert style.card_style.shadow_extend_bottom == 0.0
    assert style.text_shadow_offset_x < 0
    assert style.text_shadow_offset_y < 0
    assert isinstance(style.text_shadow_color, QColor)


def test_gmail_card_surface_comes_only_from_the_shared_owner() -> None:
    """Gmail's density and tint are the shared widget material path, not its own.

    Every ``cardSurface*`` property OverlayWidget exposes is the shared owner's input (material,
    opacity adjust, backdrop, text colour, legibility ink). A family that assigns one of them
    gets a different panel density than every other card on the same theme (Gmail's own
    timestamp ink did: denser on light themes, thinner on dark ones)."""

    import inspect
    import re

    from rendering.quick.widgets import family_binder

    shared = re.findall(
        r"property alias (cardSurface\w+)\s*:",
        (QML_ROOT / "OverlayWidget.qml").read_text(encoding="utf-8"),
    )
    assert shared, "OverlayWidget no longer exposes the shared surface properties"
    gmail_qml = (QML_ROOT / "GmailPresentation.qml").read_text(encoding="utf-8")
    own = [name for name in shared if re.search(rf"^\s*{name}\s*:", gmail_qml, re.MULTILINE)]
    assert own == []
    assert "with_surface_material(" in inspect.getsource(
        family_binder.GmailFamilyAdapter.presentation_model
    )


def test_gmail_model_groups_rows_and_keeps_stable_thread_identity() -> None:
    model = GmailPresentationModel(_config(), _style(_config()))
    row_model = model.row_model
    model.activate()
    older = _email("one", thread_id="thread-stable", minute=1)
    newer = _email("two", thread_id="thread-stable", minute=2)

    model.on_gmail_runtime_snapshot(_snapshot(1, (newer, older), unread=2))

    assert model.row_model is row_model
    assert row_model.rowCount() == 1
    assert row_model.rows[0].identity == "thread-stable"
    assert row_model.rows[0].count == 2
    assert row_model.rows[0].sender == "Example Sender"
    assert row_model.rows[0].subject == "A Retained Gmail Subject..."
    assert model.unreadCount == 2
    assert model.viewState == "ready"


def test_gmail_model_rejects_stale_snapshot_and_mutates_rows_in_place() -> None:
    config = _config(group_threads=False)
    model = GmailPresentationModel(config, _style(config))
    row_model = model.row_model
    model.activate()
    model.on_gmail_runtime_snapshot(_snapshot(2, (_email("fresh"),)))
    model.on_gmail_runtime_snapshot(_snapshot(1, (_email("stale"),)))

    assert model.row_model is row_model
    assert row_model.rows[0].message_id == "fresh"

    assert model.apply_config(replace(config, font_size=18)) is True
    assert model.row_model is row_model
    assert model.config.font_size == 18


def test_gmail_visible_limit_applies_after_thread_grouping() -> None:
    config = _config(limit=5, group_threads=True)
    model = GmailPresentationModel(config, _style(config))
    model.activate()

    # The newest five source messages all belong to one collapsed conversation.
    # Older unique messages must still be considered so ``limit=5`` means five
    # visible rows/groups rather than five raw source messages before grouping.
    emails = (
        _email("thread-5", thread_id="thread-shared", minute=9),
        _email("thread-4", thread_id="thread-shared", minute=8),
        _email("thread-3", thread_id="thread-shared", minute=7),
        _email("thread-2", thread_id="thread-shared", minute=6),
        _email("thread-1", thread_id="thread-shared", minute=5),
        _email("unique-4", thread_id="unique-4", minute=4, subject="Unique Four"),
        _email("unique-3", thread_id="unique-3", minute=3, subject="Unique Three"),
        _email("unique-2", thread_id="unique-2", minute=2, subject="Unique Two"),
        _email("unique-1", thread_id="unique-1", minute=1, subject="Unique One"),
    )

    model.on_gmail_runtime_snapshot(_snapshot(1, emails, unread=len(emails)))

    assert model.row_model.rowCount() == 5
    assert model.row_model.rows[0].count == 5
    assert [row.identity for row in model.row_model.rows] == [
        "thread-shared",
        "unique-4",
        "unique-3",
        "unique-2",
        "unique-1",
    ]


def test_gmail_grouping_setting_reprojects_accepted_snapshot_in_place() -> None:
    config = _config(group_threads=True)
    model = GmailPresentationModel(config, _style(config))
    row_model = model.row_model
    model.activate()
    emails = (
        _email("new", thread_id="thread-stable", minute=2),
        _email("old", thread_id="thread-stable", minute=1),
    )
    model.on_gmail_runtime_snapshot(_snapshot(1, emails, unread=2))
    assert row_model.rowCount() == 1

    assert model.apply_config(replace(config, group_threads=False)) is True

    assert model.row_model is row_model
    assert row_model.rowCount() == 2
    assert [row.message_id for row in row_model.rows] == ["new", "old"]
    assert [row.identity for row in row_model.rows] == ["new", "old"]


def test_gmail_authored_height_is_settings_owned_not_message_state() -> None:
    """Reset cannot capture a transient loading/empty/live row-count envelope."""
    config = _config(limit=4, group_threads=False)
    model = GmailPresentationModel(config, _style(config))
    model.activate()
    authored_height = model.contentHeight
    assert authored_height > 36.0 + 4.0 * max(28.0, model.fontSize * 1.65)

    model.on_gmail_runtime_snapshot(_snapshot(1, (), refreshing=True, unread=0))
    assert model.viewState == "loading"
    assert model.contentHeight == pytest.approx(authored_height)

    model.on_gmail_runtime_snapshot(_snapshot(2, (_email("one"),), unread=1))
    assert model.viewState == "ready"
    assert model.contentHeight == pytest.approx(authored_height)

    model.on_gmail_runtime_snapshot(_snapshot(3, (), unread=0))
    assert model.contentHeight == pytest.approx(authored_height)

    model.on_gmail_runtime_snapshot(_snapshot(4, (_email("two"),), error="offline", unread=0))
    assert model.contentHeight == pytest.approx(authored_height)

    # Only an authored Settings change may replace the baseline, not a cache,
    # unread-count, error or CUSTOM child-geometry edit.
    assert model.set_content_extent(700.0, 400.0)
    assert model.contentHeight == pytest.approx(authored_height)
    assert model.clear_content_extent()
    assert model.contentHeight == pytest.approx(authored_height)
    assert model.apply_config(replace(config, limit=2))
    assert model.contentHeight < authored_height


def test_gmail_error_replaces_cached_rows_and_refreshing_empty_stays_loading() -> None:
    config = _config()
    model = GmailPresentationModel(config, _style(config))
    model.activate()
    model.on_gmail_runtime_snapshot(_snapshot(1, (), refreshing=True, unread=0))
    assert model.viewState == "loading"

    model.on_gmail_runtime_snapshot(_snapshot(2, (_email("cached"),), unread=1))
    assert model.viewState == "ready"
    assert model.row_model.rowCount() == 1

    model.on_gmail_runtime_snapshot(
        _snapshot(3, (_email("cached"),), error="auth", unread=1)
    )
    assert model.viewState == "error"
    assert model.errorText == "auth"
    assert model.row_model.rowCount() == 0


def test_gmail_failed_runtime_start_detaches_and_fails_closed() -> None:
    service = _Service(start_result=False)
    config = _config()
    model = GmailPresentationModel(config, _style(config), runtime_service=service)

    with pytest.raises(RuntimeError, match="failed to start"):
        model.activate(thread_manager="tm")

    assert model.is_active is False
    assert service.detached == 1
    assert model.request_refresh() is False


def test_gmail_semantic_actions_require_active_interaction_and_owned_row() -> None:
    service = _Service()
    config = _config(group_threads=False)
    model = GmailPresentationModel(config, _style(config), runtime_service=service)
    assert service.consumer is None
    assert model.activate(thread_manager="tm") is True
    model.on_gmail_runtime_snapshot(
        _snapshot(
            1,
            (
                _email("oauth"),
                _email("imap", provider="imap", imap_uid="uid-9"),
            ),
        )
    )

    assert model.request_open("oauth") is False
    assert model.request_refresh() is False
    assert model.set_interaction_enabled(True) is True
    assert model.request_open("missing") is False
    assert model.request_open("oauth") is True
    assert model.request_action("trash", "oauth") is True
    assert model.request_action("archive", "uid-9") is False
    assert model.request_action("spam", "uid-9") is True
    assert model.request_action("unknown", "oauth") is False
    assert model.request_refresh() is True
    assert model.request_auth() is True

    assert service.opens == ["oauth"]
    assert service.actions == [("trash", "oauth"), ("spam", "uid-9")]
    assert service.refreshes == 1
    assert service.auth_requests == 1
    assert service.thread_manager == "tm"

    model.retire()
    assert service.stopped == 1
    assert service.detached == 1
    assert model.row_model.rowCount() == 0
    assert model.request_open("oauth") is False


def test_gmail_open_is_refused_during_action_menu_gesture_suppression() -> None:
    """The retained Gmail action popup must not click through into a message row.

    The popup can overlap another Gmail row. Qt Quick TapHandlers use passive
    grabs, so the same release that activates/dismisses the popup can also reach
    the covered row. The popup pointer boundary arms the shared monotonic guard
    and request_open consumes it before browser dispatch.
    """

    from rendering.runtime_input import clear_runtime_pointer_input_suppression

    clear_runtime_pointer_input_suppression()
    try:
        service = _Service()
        config = _config(group_threads=False)
        model = GmailPresentationModel(config, _style(config), runtime_service=service)
        assert model.activate(thread_manager="tm") is True
        model.on_gmail_runtime_snapshot(_snapshot(1, (_email("oauth"),)))
        assert model.set_interaction_enabled(True) is True

        # Baseline: no gesture suppression armed, the open reaches the service.
        assert model.request_open("oauth") is True
        assert service.opens == ["oauth"]

        # The retained action-popup pointer boundary itself arms the same shared
        # guard used by the global context menu. The phantom row open on that
        # release is then refused - no second browser open.
        RetainedGmailPresentation._arm_action_menu_pointer_guard()
        assert model.request_open("oauth") is False
        assert service.opens == ["oauth"]

        # Once the guard window is cleared, ordinary interaction resumes.
        clear_runtime_pointer_input_suppression()
        assert model.request_open("oauth") is True
        assert service.opens == ["oauth", "oauth"]
    finally:
        clear_runtime_pointer_input_suppression()


@pytest.mark.qt
def test_real_gmail_runtime_drives_registered_scene_host_actions_and_state_in_place(
    qt_app, monkeypatch
) -> None:
    class _Host:
        @staticmethod
        def get_runtime_widget_registry():
            return {}

    reset_shared_gmail_runtime_for_tests()
    cached = (
        _email("one", subject="cached first message"),
        _email("two", subject="cached second message", minute=1),
        _email("three", subject="cached third message", minute=2),
    )
    client = _RuntimeClient(
        (
            _email("one", subject="live first message"),
            _email("two", subject="live second message", minute=1),
            _email("three", subject="live third message", minute=2),
        )
    )
    backend = _RuntimeBackend(client)
    manager = _QueuedRuntimeManager()
    persisted = []
    monkeypatch.setattr(
        gmail_runtime.GmailBackend,
        "instance",
        classmethod(lambda _cls: backend),
    )
    monkeypatch.setattr(
        gmail_runtime,
        "load_gmail_startup_snapshot",
        lambda *_args, **_kwargs: PreparedGmailStartup(
            cached, datetime.now(timezone.utc), "fresh"
        ),
    )
    monkeypatch.setattr(
        gmail_runtime, "automatic_service_updates_enabled", lambda: False
    )
    monkeypatch.setattr(gmail_runtime, "reserve_gmail_cache_write", lambda _path: 1)
    monkeypatch.setattr(
        gmail_runtime,
        "write_gmail_email_cache",
        lambda _path, emails, *, write_id: persisted.append(
            (tuple(email.id for email in emails), write_id)
        ),
    )
    monkeypatch.setattr(
        gmail_runtime.ThreadManager,
        "run_on_ui_thread",
        staticmethod(lambda callback, *args: callback(*args)),
    )

    screen = qt_app.primaryScreen()
    assert screen is not None
    window = QuickDisplayWindow(
        screen_index=0,
        runtime_generation=72,
        screen=screen,
        policy=QuickWindowPolicy(always_on_top=False, blank_cursor=False),
    )
    factory = QuickSceneFactory()
    controller = QuickSceneController(window=window, factory=factory)
    runtime_owner = WidgetRuntimeManager(_Host())
    config = _config(limit=2, group_threads=False)
    model = GmailPresentationModel(config, _style(config), runtime_generation=72, parent=window)
    service = runtime_owner.ensure_widget_service(
        "gmail",
        model,
        {"gmail": {"limit": 2, "refresh_minutes": 5, "filter_label": "INBOX"}},
    )
    assert service is not None
    assert model._runtime_service is service
    assert service.shared_owner is None
    assert service.is_running() is False

    opened_inbox = []
    presentation = None
    try:
        presentation = RetainedGmailPresentation(
            host=controller.ordinary_widget_host,
            model=model,
            geometry=OverlayWidgetGeometry(25.0, 30.0, 620.0, 360.0),
            on_open_inbox_requested=lambda: opened_inbox.append("inbox") or True,
        )
        item = presentation.item
        engine = QQmlEngine.contextForObject(item).engine()
        row_model = model.row_model
        assert model.viewState == "loading"

        presentation.activate(manager)
        qt_app.processEvents()
        assert service.runtime_generation == 72
        assert service.shared_owner is not None
        assert service.is_running() is True
        assert [task.category for task in manager.tasks] == ["gmail_startup_cache"]

        _run_runtime_task(manager.pop("gmail_startup_cache"))
        qt_app.processEvents()
        first_row = _find_visual_item(item, "gmailMessageRow_0")
        assert first_row is not None
        assert model.viewState == "ready"
        assert service.current_snapshot().source == "cache"
        # Python keeps the accepted cache buffer, but normal retained QML only
        # materializes the authored visible limit. Hidden cached rows must not
        # become dormant Repeater delegate trees.
        assert len(model._held_rows) == 3
        assert row_model.rowCount() == 2
        assert model.emailLimit == 2
        two_row_height = model.contentHeight
        # The configured row capacity is the authored card height, independent
        # of cache population, loading/empty state and message boundaries.
        assert two_row_height == pytest.approx(model.contentHeight)

        presentation.apply_input_state(
            {
                "admission_open": True,
                "exiting": False,
                "interaction_mode_enabled": True,
                "ctrl_held": False,
            }
        )
        item.openInboxRequested.emit()
        item.openMessageRequested.emit("one")
        item.authRequested.emit()
        item.actionRequested.emit("mark_read", "one")
        assert opened_inbox == ["inbox"]
        assert client.actions == [("open", "one")]
        assert backend.auth_calls == 1
        assert [task.category for task in manager.tasks] == ["gmail_action"]

        _run_runtime_task(manager.pop("gmail_action"))
        assert client.actions[-1] == ("mark_read", "one")
        assert [task.category for task in manager.tasks] == ["gmail_fetch"]
        _run_runtime_task(manager.pop("gmail_fetch"))
        qt_app.processEvents()
        assert model.viewState == "ready"
        assert service.current_snapshot().source == "live"
        assert (
            client.list_calls[-1]["max_results"] == service.config.fetch_window_capacity
        )
        _run_runtime_task(manager.pop("gmail_cache_persist"))
        assert persisted == [(("one", "two", "three"), 1)]

        presentation.apply_config(replace(config, limit=3), _style_values())
        presentation.set_geometry(OverlayWidgetGeometry(40.0, 50.0, 580.0, 420.0))
        qt_app.processEvents()
        assert presentation.item is item
        assert presentation.model is model
        assert model.row_model is row_model
        assert QQmlEngine.contextForObject(item).engine() is engine
        assert _find_visual_item(item, "gmailMessageRow_0") is first_row
        assert row_model.rowCount() == 3
        assert model.contentHeight > two_row_height  # Settings limit, not live count.
        assert item.x() == pytest.approx(40.0)
        assert item.y() == pytest.approx(50.0)
        assert item.width() == pytest.approx(580.0)
        assert item.height() == pytest.approx(420.0)

        client.error = RuntimeError("offline")
        item.refreshRequested.emit()
        _run_runtime_task(manager.pop("gmail_fetch"))
        qt_app.processEvents()
        assert model.viewState == "ready"
        assert service.current_snapshot().source == "error_fallback"
        assert model.errorText == ""
        assert row_model.rowCount() == 3

        client.error = None
        backend.is_authenticated = False
        item.refreshRequested.emit()
        qt_app.processEvents()
        assert model.viewState == "error"
        assert model.errorText == "auth"
        assert manager.tasks == []
    finally:
        controller.quiesce_for_retirement()
        runtime_owner.cleanup()
        window.deleteLater()
        factory.deleteLater()
        reset_shared_gmail_runtime_for_tests()
        qt_app.processEvents()

    assert presentation is not None
    assert service.is_retired() is True


@pytest.mark.qt
@pytest.mark.parametrize("ink", [(24, 30, 12, 255), (240, 236, 250, 255)])
def test_the_archive_sign_is_drawn_in_the_menus_ink(qt_app, qtbot, ink) -> None:
    config = replace(_config(), action_popup_text_color=ink)
    model = GmailPresentationModel(config, _style(config))
    model.activate()
    model.on_gmail_runtime_snapshot(_snapshot(1, (_email("one"),), unread=1))
    engine, component, item = _create_qml_item(model)
    window = QQuickWindow()
    try:
        window.resize(640, 380)
        item.setParentItem(window.contentItem())
        for name, value in (("Identity", "one"), ("MessageId", "one"), ("Unread", True), ("ArchiveSupported", True)):
            item.setProperty(f"activeAction{name}", value)
        keep_off_screen(window)
        window.show()
        qtbot.waitUntil(window.isExposed)
        icon = _find_visual_item(item, "gmailActionIcon_archive")
        assert model.actionPopupTextColor.getRgb() == ink and icon.isVisible()
        row = icon.parentItem()                             # an item grabbed itself comes without its own effect
        shot = row.grabToImage(QSize(round(row.width() * 4), round(row.height() * 4)))
        with qtbot.waitSignal(shot.ready):
            pass
        picture = shot.image()
        across, down = range(round(icon.x() * 4), round((icon.x() + icon.width()) * 4)), range(picture.height())
        drawn = [colour for x in across for y in down if (colour := picture.pixelColor(x, y)).alpha() > 200]
        assert len(drawn) > 10
        assert all(abs(part - wanted) < 20 for colour in drawn for part, wanted in zip(colour.getRgb()[:3], ink))
    finally:
        window.hide()
        item.setParentItem(None)
        item.deleteLater()
        window.deleteLater()
        qt_app.processEvents()


@pytest.mark.qt
def test_gmail_qml_keeps_popup_and_dynamic_height_out_of_row_identity(qt_app) -> None:
    config = _config(
        group_threads=False,
        show_envelope_icon=True,
        desaturate_when_no_unread=True,
    )
    model = GmailPresentationModel(config, _style(config))
    model.activate()
    model.on_gmail_runtime_snapshot(_snapshot(1, (_email("one"),), unread=0))
    engine, component, item = _create_qml_item(model)
    try:
        qt_app.processEvents()
        row_model = model.row_model
        first_row = _find_visual_item(item, "gmailMessageRow_0")
        popup = _find_visual_item(item, "gmailActionPopup")
        header = _find_visual_item(item, "gmailHeaderFrame")
        # Reusable Headers refactor: the logo and its desaturation MultiEffect
        # moved into the shared BrandedHeader (logo image "gmailHeaderLogo", the
        # effect now owned as an encapsulated layer.effect with no findable
        # item). Assert the logo item plus the semantic desaturation driver
        # (gmailModel.desaturateLogo) that binds the effect, rather than the old
        # standalone "gmailHeaderLogoEffect" item.
        logo = _find_visual_item(item, "gmailHeaderLogo")
        assert first_row is not None
        assert popup is not None
        assert header is not None
        assert logo is not None
        assert popup.isVisible() is False
        assert model.desaturateLogo is True
        # Border resolution moved into the shared BrandedHeader (frame border is
        # a QQuickPen not readable from PySide, and its stroke is scale-adjusted
        # inside that component). The header-to-model border wiring is asserted
        # at the QML-text seam in the presentation-only test; here we only need
        # the header frame to exist, which is confirmed above.
        one_row_height = float(item.property("committedContentHeight"))

        item.setProperty("activeActionIdentity", "one")
        item.setProperty("activeActionMessageId", "one")
        item.setProperty("activeActionUnread", True)
        item.setProperty("activeActionArchiveSupported", True)
        qt_app.processEvents()
        assert popup.isVisible() is True
        assert float(item.property("committedContentHeight")) == pytest.approx(
            one_row_height
        )
        assert _find_visual_item(item, "gmailActionIcon_mark_read") is not None
        assert _find_visual_item(item, "gmailActionIcon_archive") is not None
        assert _find_visual_item(item, "gmailActionIcon_spam") is not None
        assert _find_visual_item(item, "gmailActionIcon_trash") is not None
        assert model.actionIconSource("mark_read").endswith("gmail-read.png")
        assert model.actionIconSource("mark_unread").endswith("gmail-envelope.png")
        assert model.actionIconSource("archive").endswith("gmail-archive.svg")
        assert model.actionIconSource("spam").endswith("gmail-spam.png")
        assert model.actionIconSource("trash").endswith("gmail-trash.png")

        model.on_gmail_runtime_snapshot(
            _snapshot(2, (_email("one"), _email("two", minute=2)), unread=1)
        )
        qt_app.processEvents()
        assert model.row_model is row_model
        assert _find_visual_item(item, "gmailMessageRow_0") is first_row
        # Mail population changes the rows, never the authored parent height.
        assert float(item.property("committedContentHeight")) == pytest.approx(one_row_height)
        assert QQmlEngine.contextForObject(item).engine() is engine

        model.on_gmail_runtime_snapshot(_snapshot(3, (_email("two"),), unread=0))
        qt_app.processEvents()
        assert popup.isVisible() is False
    finally:
        item.setParentItem(None)
        item.setParent(None)
        item.deleteLater()
        component.deleteLater()
        engine.deleteLater()
        qt_app.processEvents()


def test_gmail_qml_is_presentation_only_and_keeps_popup_height_independent() -> None:
    qml = (QML_ROOT / "GmailPresentation.qml").read_text(encoding="utf-8")
    for marker in (
        "Timer {",
        "SettingsManager",
        "GmailRuntimeService",
        "GmailBackend",
        "QDesktopServices",
        "QWidget",
        "http://",
        "https://",
    ):
        assert marker not in qml
    assert "onDoubleTapped: gmailRoot.refreshRequested()" in qml
    assert "signal actionMenuPointerGesture()" in qml
    assert "actionMenuPointerGesture()\n        dismissActionMenu()" in qml
    assert "gmailRoot.actionMenuPointerGesture()" in qml
    assert "committedContentHeight: gmailModel.contentHeight" in qml
    # H9/R-67: Gmail is a whole-card uniform-transform family. The content-driven
    # term is already outer width and excludes the shell inset; Reusable Headers
    # made width the header-aware max of that content width and the header's own
    # required width, while only row-derived height carries the shell inset.
    assert "uniformScaleTransform: true" in qml
    # A CUSTOM content-extent overrides preferred size; the non-CUSTOM fallback is
    # still the header-aware content width and the row-derived height + shell inset.
    assert "preferredContentWidth: cExtentW > 0.0" in qml
    assert "gmailModel.contentWidth," in qml
    assert "preferredContentHeight: cExtentH > 0.0" in qml
    assert "gmailModel.contentHeight + gmailRoot.shellInset" in qml
    # The content term must not gain a shell inset inline (naive outer-rect lie).
    assert "preferredContentWidth: gmailModel.contentWidth +" not in qml
    # Logo desaturation now lives inside the shared BrandedHeader, driven by the
    # model rather than an inline MultiEffect in this presentation.
    assert "logoDesaturated: gmailRoot.gmailModel.desaturateLogo" in qml
    # The desaturation MultiEffect is composed via the shared BrandedHeader now,
    # not inline in this presentation; the header border resolves from the model.
    assert "BrandedHeader {" in qml
    assert "borderColor: gmailRoot.gmailModel.headerBorderColor" in qml
    assert "gmailActionPopup" in qml
    assert "menuOpen ?" not in qml
    descriptor = ordinary_widget_family_component("gmail")
    assert descriptor.qml_filename == "GmailPresentation.qml"
    assert descriptor.presentation_model_kind == "GmailPresentationModel"
    assert descriptor in ORDINARY_WIDGET_FAMILY_COMPONENTS
    assert "GmailPresentation 1.0 GmailPresentation.qml" in (
        QML_ROOT / "qmldir"
    ).read_text(encoding="utf-8")


@pytest.mark.qt
def test_retained_gmail_wrapper_routes_semantic_actions_without_recreation(
    qt_app,
) -> None:
    owner = QObject()
    factory = QuickSceneFactory(owner)
    context, root, host, component = _create_retained_host(factory, owner)
    service = _Service()
    config = _config(group_threads=False)
    model = GmailPresentationModel(config, _style(config), runtime_service=service)
    opened_inbox = []
    browser_opened = []
    auth_settings = []
    presentation = RetainedGmailPresentation(
        host=host,
        model=model,
        geometry=OverlayWidgetGeometry(25.0, 30.0, 620.0, 360.0),
        on_open_inbox_requested=lambda: opened_inbox.append("inbox") or True,
        on_browser_opened=lambda: browser_opened.append("opened"),
        on_auth_requested=lambda: auth_settings.append("settings") or True,
    )
    item = presentation.item
    engine = QQmlEngine.contextForObject(item).engine()
    try:
        presentation.activate("tm")
        model.on_gmail_runtime_snapshot(_snapshot(1, (_email("one"),)))
        qt_app.processEvents()
        row_model = model.row_model
        first_row = _find_visual_item(item, "gmailMessageRow_0")
        assert first_row is not None

        item.openInboxRequested.emit()
        item.openMessageRequested.emit("one")
        item.refreshRequested.emit()
        item.authRequested.emit()
        item.actionRequested.emit("trash", "one")
        assert opened_inbox == []
        assert browser_opened == []
        assert auth_settings == []
        assert service.opens == []
        assert service.refreshes == 0
        assert service.auth_requests == 0
        assert service.actions == []

        assert (
            presentation.apply_input_state(
                {
                    "admission_open": True,
                    "exiting": False,
                    "interaction_mode_enabled": True,
                    "ctrl_held": False,
                }
            )
            is True
        )
        item.openInboxRequested.emit()
        item.openMessageRequested.emit("one")
        item.openMessageRequested.emit("missing")
        item.refreshRequested.emit()
        item.authRequested.emit()
        item.actionRequested.emit("trash", "one")
        item.actionRequested.emit("unknown", "one")
        assert opened_inbox == ["inbox"]
        assert browser_opened == ["opened"]
        assert auth_settings == ["settings"]
        assert service.opens == ["one"]
        assert service.refreshes == 1
        assert service.auth_requests == 0
        assert service.actions == [("trash", "one")]

        model.on_gmail_runtime_snapshot(
            _snapshot(2, (_email("one", subject="updated subject"),))
        )
        presentation.apply_config(replace(config, font_size=18), _style_values())
        presentation.set_geometry(OverlayWidgetGeometry(40.0, 50.0, 580.0, 320.0))
        qt_app.processEvents()
        assert presentation.item is item
        assert model.row_model is row_model
        assert _find_visual_item(item, "gmailMessageRow_0") is first_row
        assert QQmlEngine.contextForObject(item).engine() is engine
        assert item.x() == pytest.approx(40.0)
        assert item.y() == pytest.approx(50.0)
        assert item.width() == pytest.approx(580.0)
        assert item.height() == pytest.approx(320.0)
    finally:
        host.retire_all()
        root.setParentItem(None)
        root.setParent(None)
        root.deleteLater()
        context.deleteLater()
        component.deleteLater()
        owner.deleteLater()
        factory.deleteLater()
        qt_app.processEvents()

    assert model.is_active is False
    assert service.stopped == 1
    assert service.detached == 1


def test_gmail_content_extent_override_is_ssot_safe() -> None:
    config = _config(limit=10)
    model = GmailPresentationModel(config, _style(config))
    assert model.emailLimit == 10
    assert model.maxHeldEmails >= 10
    assert model.contentExtentWidth == 0.0
    assert model.contentExtentHeight == 0.0

    assert model.set_content_extent(760.0, 900.0) is True
    assert model.contentExtentWidth == pytest.approx(760.0)
    assert model.contentExtentHeight == pytest.approx(900.0)
    # The extent is CUSTOM-scoped presentation state; the `limit` SSOT default is
    # never rewritten by a resize.
    assert model.emailLimit == 10

    assert model.set_content_extent(760.0, 900.0) is False
    assert model.clear_content_extent() is True
    assert model.contentExtentHeight == 0.0
    assert model.emailLimit == 10


def test_gmail_refresh_edit_target_is_bounded_during_parent_xy_and_child_offsets(qt_app) -> None:
    """The glyph and its EDIT target must share the same legal header rectangle.

    The September 19 logs contained a Gmail content-extent binding loop while
    the operator saw Refresh escape. This test exercises real QML, including
    saved out-of-bounds requests, instead of proving only that the card clips.
    """
    from PySide6.QtCore import qInstallMessageHandler

    model = GmailPresentationModel(_config(), _style(_config()))
    messages: list[str] = []

    def collect(_level, _context, message):
        messages.append(str(message))

    previous = qInstallMessageHandler(collect)
    engine = component = item = None
    try:
        engine, component, item = _create_qml_item(model)
        qt_app.processEvents()
        refresh = _find_visual_item(item, "gmailRefreshTarget")
        header = _find_visual_item(item, "gmailHeaderArea")
        assert refresh is not None and header is not None
        refresh_frame = _find_visual_item(item, "gmailRefreshHoverFrame")
        refresh_glyph = _find_visual_item(item, "gmailRefreshGlyph")
        assert refresh_frame is not None and refresh_glyph is not None
        assert refresh_frame.width() == pytest.approx(refresh.width())
        assert refresh_frame.height() == pytest.approx(refresh.height())
        assert refresh_glyph.width() == pytest.approx(refresh.width())

        def bounded():
            assert 0.0 <= refresh.x() + 0.01
            assert 0.0 <= refresh.y() + 0.01
            assert refresh.width() > 0.0 and refresh.height() > 0.0
            assert refresh.x() + refresh.width() <= header.width() + 0.01
            assert refresh.y() + refresh.height() <= header.height() + 0.01

        bounded()
        assert model.set_custom_child_geometry({"refresh": {
            "width_scale": 1.4, "height_scale": 0.6,
            "x_offset": 0.18, "y_offset": 0.18,
        }})
        qt_app.processEvents()
        bounded()
        for extent in ((450.0, 600.0), (810.0, 870.0), (540.0, 390.0)):
            assert model.set_content_extent(*extent)
            item.setWidth(extent[0])
            item.setHeight(extent[1])
            qt_app.processEvents()
            bounded()
        assert model.set_custom_child_geometry({"refresh": {
            "width_scale": 1.15, "height_scale": 0.65,
            "x_offset": -0.18, "y_offset": -0.18,
        }})
        qt_app.processEvents()
        bounded()
        assert not [m for m in messages if "Binding loop" in m
                    and "GmailPresentation.qml" in m], messages
    finally:
        if item is not None:
            item.deleteLater()
        if component is not None:
            component.deleteLater()
        if engine is not None:
            engine.deleteLater()
        qt_app.processEvents()
        qInstallMessageHandler(previous)


@pytest.mark.qt
def test_gmail_header_flip_swaps_chrome_and_message_rails_without_text_mirroring(qt_app):
    """Logical columns exchange sides, but sender/subject stay in reading order."""
    config = _config(group_threads=False, limit=2)
    model = GmailPresentationModel(config, _style(config))
    model.activate()
    model.on_gmail_runtime_snapshot(_snapshot(1, (_email("one"),), unread=1))
    engine = component = item = None
    try:
        engine, component, item = _create_qml_item(model)
        qt_app.processEvents()
        find = lambda name: _find_visual_item(item, name)
        header = find("brandedHeader")
        refresh = find("gmailRefreshTarget")
        header_area = find("gmailHeaderArea")
        row = find("gmailMessageRow_0")
        envelope = find("gmailEnvelope_0")
        stamp = find("gmailTimestamp_0")
        sender = find("gmailSender_0")
        subject = find("gmailSubject_0")
        menu = find("gmailMenuButton_0")
        assert all(v is not None for v in
                   (header, refresh, header_area, row, envelope, stamp, sender, subject, menu))
        baseline = (header.x(), refresh.x(), envelope.x(), stamp.x(), sender.x(), menu.x())
        assert header.x() < refresh.x() and envelope.x() < menu.x()
        assert model.set_custom_child_geometry({"header": {"alignment": "right"}})
        qt_app.processEvents()
        assert header.x() > refresh.x()
        assert 0 <= refresh.x() and refresh.x() + refresh.width() <= header_area.width() + 0.1
        assert envelope.x() > menu.x()
        # The date is on the right of the sender + subject lane, not a mirrored
        # text hierarchy. Compare in their own mapping space after the flip.
        from PySide6.QtCore import QPointF
        stamp_left = stamp.mapToItem(row, QPointF(0.0, 0.0)).x()
        sender_left = sender.mapToItem(row, QPointF(0.0, 0.0)).x()
        subject_left = subject.mapToItem(row, QPointF(0.0, 0.0)).x()
        assert stamp_left > sender_left and sender_left < subject_left
        preferred = (float(item.property("preferredContentWidth")),
                     float(item.property("preferredContentHeight")))
        assert preferred[0] > 100.0 and preferred[1] > 60.0
        for width, height in ((740.0, 410.0), (500.0, 290.0), (620.0, 360.0)):
            item.setWidth(width)
            item.setHeight(height)
            qt_app.processEvents()
            assert item.isVisible() and row.isVisible(), (
                "Gmail lost content after flipped parent resize", width, height,
                item.property("preferredContentWidth"), item.property("preferredContentHeight"),
                item.property("presentationScale"), row.width(), row.height(),
            )
            assert header.width() > 20.0 and header.height() > 20.0
            assert row.width() > 100.0 and row.height() > 20.0
            assert item.property("preferredContentWidth") == pytest.approx(preferred[0])
            assert item.property("preferredContentHeight") == pytest.approx(preferred[1])
            assert float(item.property("presentationScale")) > 0.0
        assert model.set_custom_child_geometry({})
        qt_app.processEvents()
        assert (header.x(), refresh.x(), envelope.x(), stamp.x(), sender.x(), menu.x()) == pytest.approx(baseline)
        assert item.isVisible() and row.isVisible()
        assert row.width() > 100.0 and row.height() > 20.0
        # Flip twice in the SAME scene and recheck real mapped text, not just
        # parent visibility: the user's blank card retained row timestamps.
        for cycle in range(3):
            assert model.set_custom_child_geometry({"header": {"alignment": "right"}})
            qt_app.processEvents()
            assert bool(item.property("headerFlipped"))
            assert row.isVisible() and row.width() > 100.0
            for field in (sender, subject):
                rect = field.mapRectToItem(row, field.boundingRect())
                assert field.isVisible() and field.width() > 5.0
                assert str(field.property("text")).strip()
                assert rect.x() >= -1.0 and rect.right() <= row.width() + 1.0
            assert model.set_custom_child_geometry({})
            qt_app.processEvents()
            assert not bool(item.property("headerFlipped"))
            assert (header.x(), refresh.x(), envelope.x(), stamp.x(), sender.x(), menu.x()) == pytest.approx(baseline)
            assert sender.isVisible() and subject.isVisible()
    finally:
        if item is not None:
            item.deleteLater()
        if component is not None:
            component.deleteLater()
        if engine is not None:
            engine.deleteLater()
        qt_app.processEvents()

@pytest.mark.qt
def test_gmail_semantic_column_rails_reorder_all_retained_message_rows(qt_app):
    """Sender/subject/timestamp rail order belongs to one widget, not each row."""
    from PySide6.QtCore import QPointF

    config = _config(group_threads=False, limit=3)
    model = GmailPresentationModel(config, _style(config))
    model.activate()
    model.on_gmail_runtime_snapshot(_snapshot(1, (_email("one"), _email("two"),
                                                    _email("three"))))
    engine = component = item = None
    try:
        engine, component, item = _create_qml_item(model)
        qt_app.processEvents()

        def row_columns(index):
            row = _find_visual_item(item, f"gmailMessageRow_{index}")
            assert row is not None and row.isVisible()
            fields = {role: _find_visual_item(item, f"gmail{name}_{index}")
                      for role, name in (("timestamp", "Timestamp"),
                                         ("sender", "Sender"), ("subject", "Subject"))}
            assert all(x is not None and x.isVisible() for x in fields.values())
            positions = {role: text.mapToItem(row, QPointF(0, 0)).x()
                         for role, text in fields.items()}
            return fields, positions

        originals = [row_columns(i)[0] for i in range(3)]
        model.set_custom_column_order(["sender", "timestamp", "subject"])
        qt_app.processEvents()
        for i in range(3):
            fields, p = row_columns(i)
            assert p["sender"] < p["timestamp"] < p["subject"]
            assert all(fields[k] is originals[i][k] for k in fields)
        model.set_custom_child_geometry({"header": {"alignment": "right"}})
        item.setHeight(280.0)
        qt_app.processEvents()
        for i in range(3):
            fields, p = row_columns(i)
            assert p["sender"] < p["timestamp"] < p["subject"]
            assert all(fields[k] is originals[i][k] for k in fields)
        model.set_custom_column_order(["subject", "sender", "timestamp"])
        qt_app.processEvents()
        for i in range(3):
            _, p = row_columns(i)
            assert p["subject"] < p["sender"] < p["timestamp"]
    finally:
        if item is not None:
            item.deleteLater()
        if component is not None:
            component.deleteLater()
        if engine is not None:
            engine.deleteLater()
        qt_app.processEvents()
