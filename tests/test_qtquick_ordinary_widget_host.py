"""E3 slice 1 gates: retained ordinary-widget host and shared shell primitives.

These cross the real Quick seam: the shared primitives are compiled through the
same package QML import/component path the production scene uses, and the
synthetic retained item is created under the production display host via the
exact ``QuickSceneController``/``QuickSceneFactory`` ownership the runtime uses.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from PySide6.QtGui import QColor
from PySide6.QtCore import QObject, QPointF
from PySide6.QtQml import QQmlComponent, QQmlEngine
from PySide6.QtQuick import QQuickItem
from PySide6.QtTest import QTest

from core.settings.shadow_direction import ShadowDirection, resolve_signed_offset
from rendering.quick.bootstrap import quick_qml_root
from rendering.quick.scene_controller import QuickSceneController, QuickSceneFactory
from rendering.quick.state import QuickInputState, QuickWindowPolicy
from rendering.quick.widgets.host import (
    OrdinaryWidgetPresentationHost,
    RefreshTransitionClock,
    OverlayCardStyle,
    OverlayWidgetGeometry,
    RetainedOverlayWidget,
)
from rendering.quick.window import QuickDisplayWindow


ROOT = Path(__file__).resolve().parents[1]
QML_ROOT = quick_qml_root()
PRIMITIVE_FILES = (
    "OverlayWidget.qml",
    "OverlayCard.qml",
    "OverlayCardShadow.qml",
    "ShadowedText.qml",
    "Separator.qml",
    "RefreshStateGlyph.qml",
)


def _load_primitive(engine: QQmlEngine, filename: str) -> QQmlComponent:
    from PySide6.QtCore import QUrl

    component = QQmlComponent(engine, QUrl.fromLocalFile(str(QML_ROOT / filename)))
    return component


def _qml_code_without_comments(path: Path) -> str:
    """Return QML source with ``//`` line comments removed (code-only scan)."""

    lines = []
    for line in path.read_text(encoding="utf-8").splitlines():
        marker = line.find("//")
        lines.append(line if marker < 0 else line[:marker])
    return "\n".join(lines)


@pytest.mark.qt
def test_all_shell_primitives_load_through_package_import_path(qt_app) -> None:
    engine = QQmlEngine()
    engine.addImportPath(str(QML_ROOT))
    try:
        for filename in PRIMITIVE_FILES:
            component = _load_primitive(engine, filename)
            assert component.status() == QQmlComponent.Status.Ready, [
                error.toString() for error in component.errors()
            ]
            instance = component.create()
            assert isinstance(instance, QQuickItem)
            instance.deleteLater()
    finally:
        engine.deleteLater()
        qt_app.processEvents()


@pytest.mark.qt
def test_refresh_transition_clock_coalesces_arbitrary_simultaneous_consumers(qt_app, qtbot) -> None:
    """One display epoch absorbs Gmail/Reddit/GYF and any number of Feed edges."""
    clock = RefreshTransitionClock()
    try:
        first = clock.begin()
        assert clock.active is True
        epoch = first["epoch"]
        # Model a refresh wave larger than today's family count: every edge joins
        # the same bounded clock rather than creating per-widget animation work.
        for _ in range(32):
            joined = clock.begin()
            assert joined["epoch"] == epoch
        assert clock.epoch == epoch
        assert 0.0 <= clock.phase < 1.0

        # Completion/coalescing is the contract here, not the test process's
        # ability to deliver Qt animation ticks within a scheduling margin: the
        # 240 ms clock missed a 1 s wait under a loaded machine (7 Dec).
        qtbot.waitUntil(lambda: not clock.active, timeout=10_000)
        assert clock.active is False
        assert clock.phase == pytest.approx(1.0, abs=1e-6)

        next_edge = clock.begin()
        assert next_edge["epoch"] == epoch + 1
    finally:
        clock.stop()
        clock.deleteLater()
        qt_app.processEvents()


@pytest.mark.qt
def test_host_creates_updates_and_retires_synthetic_item_without_new_engine_or_window(
    qt_app,
) -> None:
    owner = QObject()
    factory = QuickSceneFactory()
    context, root = factory.create_display_root(
        owner=owner,
        screen_index=0,
        runtime_generation=41,
    )
    windows_before = len(qt_app.topLevelWindows())
    host_item = root.findChild(QQuickItem, "ordinaryWidgetHost")
    shadow_host_item = root.findChild(QQuickItem, "ordinaryWidgetShadowHost")
    assert host_item is not None
    assert shadow_host_item is not None
    host = OrdinaryWidgetPresentationHost(
        host_item=host_item,
        shadow_host_item=shadow_host_item,
        context=context,
        create_overlay_item=factory.create_overlay_widget,
        create_shadow_item=factory.create_overlay_card_shadow,
    )

    widget = host.create_widget(
        object_name="synthetic-widget-0",
        geometry=OverlayWidgetGeometry(120.0, 80.0, 300.0, 200.0),
        fade_opacity=1.0,
        card_style=OverlayCardStyle(),
    )
    assert isinstance(widget, RetainedOverlayWidget)
    assert host.live_count == 1
    item = widget.item
    shadow_underlay = widget.shadow_item
    assert item.parentItem() is host_item
    assert shadow_underlay is not None
    assert shadow_underlay.parentItem() is shadow_host_item
    assert item.property("externalCardShadow") is True
    assert float(item.property("cardBorderWidth")) == pytest.approx(4.0)
    assert item.property("refreshTransitionClock") == host.refresh_transition_clock

    # Creating a retained item must reuse the display's engine/context, never a
    # second QQmlEngine or top-level runtime window.
    item_engine = QQmlEngine.contextForObject(item).engine()
    root_engine = QQmlEngine.contextForObject(root).engine()
    assert item_engine is root_engine
    assert len(qt_app.topLevelWindows()) == windows_before

    # Explicit geometry/style/fade updates land on the retained item.
    widget.set_geometry(OverlayWidgetGeometry(10.0, 20.0, 640.0, 360.0))
    widget.set_fade_opacity(0.4)
    widget.set_card_style(
        OverlayCardStyle(
            background_color=QColor(10, 20, 30, 120),
            border_color=QColor(200, 210, 220, 64),
            corner_radius=12.0,
        )
    )
    assert (item.x(), item.y(), item.width(), item.height()) == (
        10.0,
        20.0,
        640.0,
        360.0,
    )
    assert item.property("fadeOpacity") == pytest.approx(0.4)
    assert item.opacity() == pytest.approx(0.4)
    card = item.findChild(QQuickItem, "overlayWidgetCard")
    assert card is not None
    assert card.property("cornerRadius") == pytest.approx(12.0)
    background = item.findChild(QQuickItem, "overlayCardBackground")
    assert background.property("color").alpha() == 120
    assert background.property("color").alpha() != card.property("borderColor").alpha()

    projected_payloads: list[dict[str, object]] = []
    widget.set_custom_layout_size_payload_handler(
        lambda payload: projected_payloads.append(dict(payload))
    )
    widget.apply_custom_layout_size_payload({"font_size": 72})
    assert projected_payloads == [{"font_size": 72}]

    input_states: list[object] = []
    initial_input_state = {"ctrl_held": False}

    def _project_input_state(state: object) -> bool:
        input_states.append(state)
        return True

    assert host.apply_input_state(initial_input_state) is False
    host.set_widget_input_state_handler(
        widget,
        _project_input_state,
    )
    assert input_states == [initial_input_state]
    next_input_state = {"ctrl_held": True}
    assert host.apply_input_state(next_input_state) is True
    assert input_states == [initial_input_state, next_input_state]

    # Retire without retaining the display generation: the item detaches, the
    # host reports no live widgets, and the retained wrapper fails closed.
    assert host.retire_widget(widget) is True
    assert host.live_count == 0
    assert widget.is_retired is True
    with pytest.raises(RuntimeError):
        _ = widget.item
    assert host.apply_input_state({"ctrl_held": False}) is False

    factory.deleteLater()
    owner.deleteLater()
    qt_app.processEvents()


@pytest.mark.qt
def test_shell_never_clips_signed_negative_shadow_offsets(qt_app) -> None:
    owner = QObject()
    factory = QuickSceneFactory()
    context, root = factory.create_display_root(
        owner=owner,
        screen_index=0,
        runtime_generation=0,
    )
    host_item = root.findChild(QQuickItem, "ordinaryWidgetHost")
    host = OrdinaryWidgetPresentationHost(
        host_item=host_item,
        context=context,
        create_overlay_item=factory.create_overlay_widget,
    )
    widget = host.create_widget(
        geometry=OverlayWidgetGeometry(0.0, 0.0, 200.0, 120.0),
        card_style=OverlayCardStyle(
            shadow_enabled=True,
            shadow_blur=24.0,
            shadow_offset_x=-9.0,
            shadow_offset_y=-11.0,
        ),
    )
    item = widget.item
    card = item.findChild(QQuickItem, "overlayWidgetCard")
    content = item.findChild(QQuickItem, "overlayCardContent")
    shadow = item.findChild(QQuickItem, "overlayCardShadow")

    # No node in the card path may clip the shadow blur or its directional
    # extrusion. Card shadows never use Qt effect translation: negative signed
    # direction grows the surface left/up while the actual effect offset stays 0.
    assert item.clip() is False
    assert card.clip() is False
    assert content.clip() is False
    assert host_item.clip() is False
    assert shadow is not None
    assert shadow.isVisible() is True
    offset = shadow.property("offset")
    assert offset.x() == pytest.approx(0.0)
    assert offset.y() == pytest.approx(0.0)
    background = item.findChild(QQuickItem, "overlayCardBackground")
    assert background is not None
    assert shadow.x() == pytest.approx(background.x() - 9.0)
    assert shadow.y() == pytest.approx(background.y() - 11.0)
    assert shadow.width() == pytest.approx(background.width() + 9.0)
    assert shadow.height() == pytest.approx(background.height() + 11.0)

    host.retire_all()
    factory.deleteLater()
    owner.deleteLater()
    qt_app.processEvents()


@pytest.mark.qt
def test_shadowed_text_shadow_uses_signed_offset_and_stays_unclipped(qt_app) -> None:
    engine = QQmlEngine()
    engine.addImportPath(str(QML_ROOT))
    component = _load_primitive(engine, "ShadowedText.qml")
    assert component.status() == QQmlComponent.Status.Ready
    item = component.createWithInitialProperties(
        {
            "text": "Synthetic",
            "shadowEnabled": True,
            "shadowOffsetX": -4.0,
            "shadowOffsetY": -6.0,
        }
    )
    try:
        assert isinstance(item, QQuickItem)
        assert item.clip() is False
        shadow = item.findChild(QQuickItem, "shadowedTextShadow")
        main = item.findChild(QQuickItem, "shadowedTextMain")
        assert shadow is not None and main is not None
        assert shadow.x() == pytest.approx(-4.0)
        assert shadow.y() == pytest.approx(-6.0)
    finally:
        item.deleteLater()
        engine.deleteLater()
        qt_app.processEvents()


def test_shell_primitives_carry_no_per_frame_or_business_logic() -> None:
    # Static retained widgets must not schedule per-frame work, and the shared
    # primitives must remain presentation-only (no providers/settings/QWidget).
    forbidden = (
        "Timer",
        "FrameAnimation",
        "NumberAnimation",
        "SequentialAnimation",
        "Qt.callLater",
        "SettingsManager",
        "import QtQuick.Controls",
    )
    for filename in PRIMITIVE_FILES:
        source = (QML_ROOT / filename).read_text(encoding="utf-8")
        for token in forbidden:
            assert token not in source, f"{filename} must not contain {token!r}"
        for line in source.splitlines():
            stripped = line.strip()
            if stripped.startswith("import "):
                assert stripped in {
                    "import QtQuick",
                    "import QtQuick.Effects",
                }, f"{filename} unexpected import: {stripped!r}"

    # E4: ordinary text shadow is the surviving offset-pass semantic only — no
    # MultiEffect, no layer capture, no blur property, no Effects import. Scan
    # code only so explanatory comments naming what is avoided do not trip it.
    shadowed_text_code = _qml_code_without_comments(QML_ROOT / "ShadowedText.qml")
    for banned in ("MultiEffect", "shadowBlur", "QtQuick.Effects"):
        assert banned not in shadowed_text_code, banned
    # Since 09265956 (Contracts: Shadow authority) the explicit light-theme Soft
    # Text Shadows modifier filters ONLY the shadow glyph through the shared
    # SoftShadowEffect; the hard path keeps no layer. Every layer line is gated.
    assert "layer.enabled: shadowedText.shadowEnabled && shadowedText.shadowSoft" in shadowed_text_code
    assert "layer.effect: shadowedText.shadowSoft ? softShadowEffect : null" in shadowed_text_code
    assert shadowed_text_code.count("layer.enabled") == 1
    assert shadowed_text_code.count("layer.effect") == 1
    # It keeps the retained duplicate shadow glyph at a signed offset.
    assert "shadowedTextShadow" in shadowed_text_code
    assert "shadowOffsetX" in shadowed_text_code and "shadowOffsetY" in shadowed_text_code


def test_host_module_is_presentation_only() -> None:
    # Prove presentation-only by imports, not prose: the host may only depend on
    # stdlib and Qt binding/lifetime utilities, never model/data/settings/QWidget. E1
    # closed that ownership boundary and E3 must not route it back through here.
    import ast

    source = (ROOT / "rendering" / "quick" / "widgets" / "host.py").read_text(
        encoding="utf-8"
    )
    allowed_from = {
        "__future__", "collections.abc", "dataclasses", "rendering.quick.state", "shiboken6"
    }
    tree = ast.parse(source)
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                assert alias.name.startswith("PySide6"), alias.name
        elif isinstance(node, ast.ImportFrom):
            module = node.module or ""
            assert (
                module in allowed_from or module.startswith("PySide6")
            ), module


@pytest.mark.parametrize("identity", ["clock", "media", "system_audio_osd"])
def test_scene_factory_projects_registry_glyph_facts_before_host_attachment(qt_app, monkeypatch, identity):
    from rendering.widget_descriptors import get_widget_runtime_descriptor
    descriptor = get_widget_runtime_descriptor(identity)
    assert descriptor is not None
    expected = (descriptor.supports_layout_edit_mode, descriptor.requires_size_reset_affordance, False)
    names = ("hoverEditEligible", "hoverRestoreEligible", "hoverRotateEligible")
    window = QuickDisplayWindow(screen_index=0, runtime_generation=414, screen=qt_app.primaryScreen(),
                                policy=QuickWindowPolicy(always_on_top=False))
    factory = QuickSceneFactory()
    original = factory.create_overlay_widget
    attachments = []
    def create(initial, context):
        item = original(initial, context)
        item.parentChanged.connect(lambda *_: attachments.append(tuple(item.property(name) for name in names)))
        return item
    monkeypatch.setattr(factory, "create_overlay_widget", create)
    scene = QuickSceneController(window=window, factory=factory)
    try:
        widget = scene.ordinary_widget_host.create_widget(model_identity=identity)
        assert tuple(widget.item.property(name) for name in names) == expected
        assert attachments == [expected]  # No admitted frame can see default capabilities.
    finally:
        scene.quiesce_for_retirement()
        window.deleteLater()
        factory.deleteLater()
        qt_app.processEvents()


def test_scene_controller_owns_and_retires_ordinary_widget_host(qt_app) -> None:
    screen = qt_app.primaryScreen()
    assert screen is not None
    window = QuickDisplayWindow(
        screen_index=0,
        runtime_generation=0,
        screen=screen,
        policy=QuickWindowPolicy(always_on_top=False, blank_cursor=False),
    )
    factory = QuickSceneFactory()
    controller = QuickSceneController(window=window, factory=factory)
    try:
        host = controller.ordinary_widget_host
        widget = host.create_widget(
            geometry=OverlayWidgetGeometry(5.0, 5.0, 100.0, 60.0),
        )
        assert host.live_count == 1
        assert widget.is_retired is False

        controller.quiesce_for_retirement()
        assert controller.readiness.admission_open is False
        if window.isSceneGraphInitialized():
            assert controller.readiness.qml_objects_retired is False
            with pytest.raises(RuntimeError, match="before scene invalidation"):
                controller.finalize_retirement()
            assert controller.ordinary_widget_host is host
            assert widget.is_retired is False
        else:
            assert controller.readiness.qml_objects_retired is True
            assert widget.is_retired is True
            with pytest.raises(RuntimeError):
                _ = controller.ordinary_widget_host
    finally:
        window.deleteLater()
        factory.deleteLater()
        qt_app.processEvents()


# --------------------------------------------------------------------------- #
# E4 — global shadow direction + retained shadow normalization                #
# --------------------------------------------------------------------------- #


def _card_offsets(direction: ShadowDirection) -> tuple[float, float]:
    # Authored card magnitude (offset_x=4, offset_y=6) resolved to a signed
    # offset by the presentation-neutral resolver, before it reaches QML.
    return resolve_signed_offset(direction, 4.0, 6.0)


def test_production_ordinary_shadows_use_one_display_underlay_below_all_cards() -> None:
    display = (QML_ROOT / "DisplayScene.qml").read_text(encoding="utf-8")
    overlay = (QML_ROOT / "OverlayWidget.qml").read_text(encoding="utf-8")
    underlay = (QML_ROOT / "OverlayCardShadow.qml").read_text(encoding="utf-8")
    host = (ROOT / "rendering" / "quick" / "widgets" / "host.py").read_text(encoding="utf-8")
    scene = (ROOT / "rendering" / "quick" / "scene_controller.py").read_text(encoding="utf-8")

    assert 'objectName: "ordinaryWidgetShadowHost"' in display
    assert 'objectName: "ordinaryWidgetHost"' in display
    shadow_pos = display.index('objectName: "ordinaryWidgetShadowHost"')
    card_pos = display.index('objectName: "ordinaryWidgetHost"')
    assert shadow_pos < card_pos
    assert "z: 0" in display[shadow_pos:card_pos]
    assert "z: 10" in display[card_pos:]
    assert "property bool externalCardShadow: false" in overlay
    assert "shadowEnabled: overlayWidget.cardShadowEnabled && !overlayWidget.externalCardShadow" in overlay
    assert 'objectName: "overlayCardShadowUnderlay"' in underlay
    assert "sourceWidget.cardShadowVisualWidth" in underlay
    assert "sourceWidget.opacity" in underlay
    assert "offset: Qt.vector2d(0.0, 0.0)" in underlay
    assert 'item.setProperty("externalCardShadow", True)' in host
    assert "create_overlay_card_shadow" in scene


@pytest.mark.qt
def test_custom_layout_input_gate_blocks_semantics_and_is_inherited(qt_app) -> None:
    owner = QObject()
    factory = QuickSceneFactory()
    context, root = factory.create_display_root(
        owner=owner, screen_index=0, runtime_generation=77
    )
    host_item = root.findChild(QQuickItem, "ordinaryWidgetHost")
    assert host_item is not None
    host = OrdinaryWidgetPresentationHost(
        host_item=host_item,
        context=context,
        create_overlay_item=factory.create_overlay_widget,
    )

    widget = host.create_widget(
        model_identity="interactive-family",
        geometry=OverlayWidgetGeometry(0.0, 0.0, 200.0, 120.0),
    )
    widget.item.setProperty("semanticDoubleClickEnabled", True)
    seen: list[tuple[bool, bool]] = []
    host.set_widget_input_state_handler(
        widget,
        lambda state: seen.append(
            (
                bool(getattr(state, "interaction_mode_enabled", False)),
                bool(getattr(state, "ctrl_held", False)),
            )
        ) or True,
    )
    live_state = QuickInputState(
        screen_index=0,
        runtime_generation=77,
        interaction_mode_enabled=True,
        ctrl_held=True,
    )
    host.apply_input_state(live_state)
    assert seen[-1] == (True, True)
    assert widget.item.property("customLayoutInputBlocked") is False

    assert host.set_custom_layout_input_blocked(True) is True
    assert widget.item.property("customLayoutInputBlocked") is True
    assert seen[-1] == (False, False)
    assert host.handles_semantic_double_click_at(QPointF(10.0, 10.0)) is False

    # A family appearing while Edit is already active inherits the gate before
    # scene admission and receives the blocked form of the cached input state.
    late = host.create_widget(
        model_identity="late-interactive-family",
        geometry=OverlayWidgetGeometry(220.0, 0.0, 200.0, 120.0),
    )
    late_seen: list[tuple[bool, bool]] = []
    host.set_widget_input_state_handler(
        late,
        lambda state: late_seen.append(
            (
                bool(getattr(state, "interaction_mode_enabled", False)),
                bool(getattr(state, "ctrl_held", False)),
            )
        ) or True,
    )
    assert late.item.property("customLayoutInputBlocked") is True
    assert late_seen[-1] == (False, False)

    assert host.set_custom_layout_input_blocked(False) is True
    assert widget.item.property("customLayoutInputBlocked") is False
    assert late.item.property("customLayoutInputBlocked") is False
    assert seen[-1] == (True, True)
    assert late_seen[-1] == (True, True)

    qml = (QML_ROOT / "OverlayWidget.qml").read_text(encoding="utf-8")
    assert 'property bool customLayoutInputBlocked: false' in qml
    assert 'active: overlayWidget.customLayoutInputBlocked && overlayWidget.visible' in qml
    assert 'acceptedButtons: Qt.AllButtons' in qml
    assert 'onDoubleClicked: function(mouse) { mouse.accepted = true }' in qml

    host.retire_all()
    factory.deleteLater()
    owner.deleteLater()
    qt_app.processEvents()


@pytest.mark.qt
def test_overlay_card_shadow_is_cached_by_default(qt_app) -> None:
    # E4.3: the shared card shadow caches by default so static cards and fades
    # never rebuild the blur.
    source = (QML_ROOT / "OverlayCard.qml").read_text(encoding="utf-8")
    assert "cached: true" in source
    assert "cached: false" not in source

    owner = QObject()
    factory = QuickSceneFactory()
    context, root = factory.create_display_root(
        owner=owner, screen_index=0, runtime_generation=0
    )
    host_item = root.findChild(QQuickItem, "ordinaryWidgetHost")
    host = OrdinaryWidgetPresentationHost(
        host_item=host_item,
        context=context,
        create_overlay_item=factory.create_overlay_widget,
    )
    widget = host.create_widget(
        geometry=OverlayWidgetGeometry(0.0, 0.0, 200.0, 120.0),
        card_style=OverlayCardStyle(),
    )
    shadow = widget.item.findChild(QQuickItem, "overlayCardShadow")
    assert shadow is not None
    assert shadow.property("cached") is True

    host.retire_all()
    factory.deleteLater()
    owner.deleteLater()
    qt_app.processEvents()


@pytest.mark.qt
def test_direction_change_updates_retained_shadow_without_recreating_item(qt_app) -> None:
    # E4.6: a direction change resolves to new signed offsets and updates the
    # retained shadow properties in place — the same QQuickItem, no new engine
    # or window.
    owner = QObject()
    factory = QuickSceneFactory()
    context, root = factory.create_display_root(
        owner=owner, screen_index=0, runtime_generation=0
    )
    windows_before = len(qt_app.topLevelWindows())
    host_item = root.findChild(QQuickItem, "ordinaryWidgetHost")
    host = OrdinaryWidgetPresentationHost(
        host_item=host_item,
        context=context,
        create_overlay_item=factory.create_overlay_widget,
    )

    se_x, se_y = _card_offsets(ShadowDirection.SE)
    widget = host.create_widget(
        geometry=OverlayWidgetGeometry(0.0, 0.0, 200.0, 120.0),
        card_style=OverlayCardStyle(shadow_offset_x=se_x, shadow_offset_y=se_y),
    )
    item = widget.item
    card = item.findChild(QQuickItem, "overlayWidgetCard")
    assert (card.property("shadowOffsetX"), card.property("shadowOffsetY")) == (4.0, 6.0)
    engine_before = QQmlEngine.contextForObject(item).engine()

    nw_x, nw_y = _card_offsets(ShadowDirection.NW)
    widget.set_card_style(OverlayCardStyle(shadow_offset_x=nw_x, shadow_offset_y=nw_y))

    # Same retained item, updated retained properties, no new engine/window.
    assert widget.item is item
    assert (card.property("shadowOffsetX"), card.property("shadowOffsetY")) == (-4.0, -6.0)
    assert QQmlEngine.contextForObject(item).engine() is engine_before
    assert len(qt_app.topLevelWindows()) == windows_before
    assert host.live_count == 1

    host.retire_all()
    factory.deleteLater()
    owner.deleteLater()
    qt_app.processEvents()


@pytest.mark.qt
def test_startup_gate_is_independent_inherited_and_prevents_punch_through(qt_app) -> None:
    owner = QObject()
    factory = QuickSceneFactory()
    context, root = factory.create_display_root(
        owner=owner, screen_index=0, runtime_generation=0
    )
    host_item = root.findChild(QQuickItem, "ordinaryWidgetHost")
    host = OrdinaryWidgetPresentationHost(
        host_item=host_item,
        context=context,
        create_overlay_item=factory.create_overlay_widget,
    )

    # Prime the host before a family root exists. A late-created root must enter
    # the scene already closed; it may never spend a frame at QML's default 1.0.
    assert host.set_startup_reveal_opacity(0.0) == ()
    widget = host.create_widget(
        model_identity="late-family",
        geometry=OverlayWidgetGeometry(0.0, 0.0, 200.0, 120.0),
        fade_opacity=1.0,
    )
    assert widget.item.property("startupRevealOpacity") == pytest.approx(0.0)
    assert widget.item.opacity() == pytest.approx(0.0)

    # A family-local publication may freely drive its authored fade back to one;
    # it still cannot become visible before the generation startup gate opens.
    widget.set_fade_opacity(1.0)
    assert widget.item.property("fadeOpacity") == pytest.approx(1.0)
    assert widget.item.opacity() == pytest.approx(0.0)

    assert host.set_startup_reveal_opacity(0.5) == ("late-family",)
    assert widget.item.opacity() == pytest.approx(0.5)
    widget.set_fade_opacity(0.4)
    assert widget.item.opacity() == pytest.approx(0.2)

    # A second root created mid-reveal inherits the current scalar synchronously.
    second = host.create_widget(
        model_identity="mid-reveal-family",
        geometry=OverlayWidgetGeometry(220.0, 0.0, 200.0, 120.0),
        fade_opacity=1.0,
    )
    assert second.item.property("startupRevealOpacity") == pytest.approx(0.5)
    assert second.item.opacity() == pytest.approx(0.5)

    # Steam-style roots authored to begin hidden must enter the scene with BOTH
    # gates already closed/current; the host must not parent at QML's default
    # fadeOpacity=1 and correct it afterwards.
    hidden = host.create_widget(
        model_identity="initially-hidden-family",
        geometry=OverlayWidgetGeometry(440.0, 0.0, 200.0, 120.0),
        fade_opacity=0.0,
    )
    assert hidden.item.property("startupRevealOpacity") == pytest.approx(0.5)
    assert hidden.item.property("fadeOpacity") == pytest.approx(0.0)
    assert hidden.item.opacity() == pytest.approx(0.0)

    host_source = (ROOT / "rendering" / "quick" / "widgets" / "host.py").read_text(
        encoding="utf-8"
    )
    adopt_start = host_source.index("    def _adopt_item(")
    adopt_end = host_source.index("    def registered_image_provider", adopt_start)
    adopt = host_source[adopt_start:adopt_end]
    assert adopt.index('item.setProperty("fadeOpacity", initial_fade)') < adopt.index(
        "item.setParentItem(host_item)"
    )

    host.retire_all()
    factory.deleteLater()
    owner.deleteLater()
    qt_app.processEvents()


@pytest.mark.qt
def test_root_fade_does_not_rewrite_card_shadow_properties(qt_app) -> None:
    # E4.3/E4.5: whole-widget fade is root opacity only and must not touch the
    # card shadow's magnitude/blur/offset/color authorities.
    owner = QObject()
    factory = QuickSceneFactory()
    context, root = factory.create_display_root(
        owner=owner, screen_index=0, runtime_generation=0
    )
    host_item = root.findChild(QQuickItem, "ordinaryWidgetHost")
    host = OrdinaryWidgetPresentationHost(
        host_item=host_item,
        context=context,
        create_overlay_item=factory.create_overlay_widget,
    )
    widget = host.create_widget(
        geometry=OverlayWidgetGeometry(0.0, 0.0, 200.0, 120.0),
        fade_opacity=1.0,
        card_style=OverlayCardStyle(shadow_blur=18.0, shadow_offset_x=4.0, shadow_offset_y=6.0),
    )
    shadow = widget.item.findChild(QQuickItem, "overlayCardShadow")
    before = (
        shadow.property("blur"),
        shadow.property("offset").x(),
        shadow.property("offset").y(),
        shadow.property("color").name(QColor.NameFormat.HexArgb),
    )

    widget.set_fade_opacity(0.3)

    after = (
        shadow.property("blur"),
        shadow.property("offset").x(),
        shadow.property("offset").y(),
        shadow.property("color").name(QColor.NameFormat.HexArgb),
    )
    assert widget.item.property("fadeOpacity") == pytest.approx(0.3)
    assert widget.item.opacity() == pytest.approx(0.3)
    assert after == before

    host.retire_all()
    factory.deleteLater()
    owner.deleteLater()
    qt_app.processEvents()


@pytest.mark.qt
def test_overlay_card_frame_extra_offset_is_directional_growth_not_full_translation(qt_app) -> None:
    owner = QObject()
    factory = QuickSceneFactory()
    context, root = factory.create_display_root(
        owner=owner, screen_index=0, runtime_generation=0
    )
    host_item = root.findChild(QQuickItem, "ordinaryWidgetHost")
    shadow_host_item = root.findChild(QQuickItem, "ordinaryWidgetShadowHost")
    assert host_item is not None
    assert shadow_host_item is not None
    host = OrdinaryWidgetPresentationHost(
        host_item=host_item,
        shadow_host_item=shadow_host_item,
        context=context,
        create_overlay_item=factory.create_overlay_widget,
        create_shadow_item=factory.create_overlay_card_shadow,
    )

    widget = host.create_widget(
        geometry=OverlayWidgetGeometry(0.0, 0.0, 200.0, 120.0),
        card_style=OverlayCardStyle(
            shadow_offset_x=4.0,
            shadow_offset_y=4.0,
            shadow_extend_right=20.0,
            shadow_extend_bottom=20.0,
        ),
    )
    qt_app.processEvents()

    card = widget.item.findChild(QQuickItem, "overlayWidgetCard")
    shadow_underlay = widget.shadow_item
    shadow = None if shadow_underlay is None else shadow_underlay.findChild(
        QQuickItem, "overlayCardShadow"
    )
    background = widget.item.findChild(QQuickItem, "overlayCardBackground")
    assert card is not None
    assert shadow_underlay is not None
    assert shadow_underlay.parentItem() is shadow_host_item
    assert widget.item.property("externalCardShadow") is True
    assert shadow is not None
    assert background is not None

    # The host writes the extension values on OverlayWidget and the card binds
    # them locally while the display-level shadow underlay consumes the same
    # root properties. No inert dynamic QObject properties are permitted.
    assert card.property("shadowExtendLeft") == pytest.approx(0.0)
    assert card.property("shadowExtendTop") == pytest.approx(0.0)
    assert card.property("shadowExtendRight") == pytest.approx(20.0)
    assert card.property("shadowExtendBottom") == pytest.approx(20.0)

    # Both the authored 4px base direction and Extra Offset are asymmetric
    # geometry. The Qt shadow effect itself must remain untranslated, so SE +20
    # grows right/bottom by 24px while top/left coordinates remain invariant.
    assert shadow.property("offset").x() == pytest.approx(0.0)
    assert shadow.property("offset").y() == pytest.approx(0.0)
    assert shadow.x() == pytest.approx(background.x())
    assert shadow.y() == pytest.approx(background.y())
    assert shadow.width() == pytest.approx(background.width() + 24.0)
    assert shadow.height() == pytest.approx(background.height() + 24.0)

    # Reorienting to NW mirrors only the extrusion edge. The opposite right/
    # bottom boundary remains exactly at the background boundary.
    widget.set_card_style(
        OverlayCardStyle(
            shadow_offset_x=-4.0,
            shadow_offset_y=-4.0,
            shadow_extend_left=20.0,
            shadow_extend_top=20.0,
        )
    )
    qt_app.processEvents()
    assert card.property("shadowExtendLeft") == pytest.approx(20.0)
    assert card.property("shadowExtendTop") == pytest.approx(20.0)
    assert card.property("shadowExtendRight") == pytest.approx(0.0)
    assert card.property("shadowExtendBottom") == pytest.approx(0.0)
    assert shadow.property("offset").x() == pytest.approx(0.0)
    assert shadow.property("offset").y() == pytest.approx(0.0)
    assert shadow.x() == pytest.approx(background.x() - 24.0)
    assert shadow.y() == pytest.approx(background.y() - 24.0)
    assert shadow.width() == pytest.approx(background.width() + 24.0)
    assert shadow.height() == pytest.approx(background.height() + 24.0)
    assert shadow.x() + shadow.width() == pytest.approx(
        background.x() + background.width()
    )
    assert shadow.y() + shadow.height() == pytest.approx(
        background.y() + background.height()
    )

    host.retire_all()
    factory.deleteLater()
    owner.deleteLater()
    qt_app.processEvents()


@pytest.mark.qt
def test_ordinary_card_and_external_accessory_always_clip_children_independently(qt_app) -> None:
    """Edit/authoring state can never toggle the two paint boundaries.

    This is a real QML Item.clip gate, not a claim that every family child has
    correct geometry. The accessory represents Media's optional external lane.
    """
    owner = QObject()
    factory = QuickSceneFactory()
    context, root = factory.create_display_root(
        owner=owner, screen_index=0, runtime_generation=94
    )
    host_item = root.findChild(QQuickItem, "ordinaryWidgetHost")
    assert host_item is not None
    host = OrdinaryWidgetPresentationHost(
        host_item=host_item,
        context=context,
        create_overlay_item=factory.create_overlay_widget,
    )
    try:
        widget = host.create_widget(
            geometry=OverlayWidgetGeometry(15.0, 25.0, 300.0, 200.0),
            card_style=OverlayCardStyle(),
        )
        item = widget.item
        assert item.setProperty("accessoryExtent", 48.0)
        qt_app.processEvents()
        boundary = item.findChild(QQuickItem, "overlayCardChildPaintBoundary")
        accessory = item.findChild(QQuickItem, "overlayAccessoryLayer")
        shadow = item.findChild(QQuickItem, "overlayCardShadow")
        card = item.findChild(QQuickItem, "overlayWidgetCard")
        assert boundary is not None and accessory is not None and card is not None
        assert boundary.clip() is True
        assert accessory.clip() is True
        assert item.clip() is False
        assert card.clip() is False
        assert accessory.width() == pytest.approx(48.0)
        assert card.width() == pytest.approx(252.0)
        assert boundary.width() == pytest.approx(card.width())

        # In both ordinary runtime and CUSTOM Edit, clipping is unconditional;
        # moving/shrinking the parent must not place volume inside the card.
        for editing in (True, False):
            assert item.setProperty("customLayoutInputBlocked", editing)
            widget.set_geometry(OverlayWidgetGeometry(15.0, 25.0, 250.0, 140.0))
            qt_app.processEvents()
            assert boundary.clip() is True and accessory.clip() is True
            assert item.clip() is False and card.clip() is False
            assert accessory.width() == pytest.approx(48.0)
            assert card.width() == pytest.approx(202.0)
            assert boundary.width() == pytest.approx(card.width())
    finally:
        host.retire_all()
        context.deleteLater()
        root.deleteLater()
        factory.deleteLater()
        owner.deleteLater()
        qt_app.processEvents()
