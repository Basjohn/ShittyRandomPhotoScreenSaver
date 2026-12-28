from __future__ import annotations
from tests._invisible_windows import keep_off_screen  # real but never on screen

from pathlib import Path
from types import SimpleNamespace

import pytest
from PySide6.QtCore import QObject, QUrl
from PySide6.QtQml import QQmlComponent, QQmlEngine
from PySide6.QtQuick import QQuickItem

from core.settings.default_contract import require_canonical_default
from core.settings.widget_family_catalog import get_widget_family_descriptor
from core.system_stats.source import CpuRamSample
from rendering.quick.widgets.registry import ordinary_widget_family_component
from rendering.quick.widgets.system_stats import (
    AUTHORED_HEIGHT,
    SystemStatsPresentationConfig,
    SystemStatsPresentationModel,
    SystemStatsPresentationStyle,
)
from rendering.widget_descriptors import (
    get_widget_runtime_descriptor,
    get_widget_settings_section_descriptor,
)
from rendering.widget_runtime_services import get_runtime_service_spec


pytestmark = pytest.mark.usefixtures("qt_app")
ROOT = Path(__file__).resolve().parents[1]
QML_ROOT = ROOT / "rendering" / "quick" / "qml"


class _RuntimeService:
    def __init__(self) -> None:
        self.consumer = None
        self.started = 0
        self.stopped = 0
        self.detached = 0

    def set_thread_manager(self, manager) -> None:
        self.manager = manager

    def attach_consumer(self, consumer) -> None:
        self.consumer = consumer

    def detach_consumer(self, consumer) -> None:
        assert consumer is self.consumer
        self.detached += 1

    def start(self) -> bool:
        self.started += 1
        return True

    def stop(self) -> None:
        self.stopped += 1


def _model(service: _RuntimeService | None = None) -> SystemStatsPresentationModel:
    config = SystemStatsPresentationConfig.from_widgets_mapping({})
    style = SystemStatsPresentationStyle.project(
        config, dict(require_canonical_default("widgets.shadows"))
    )
    model = SystemStatsPresentationModel(config, style, runtime_generation=81)
    if service is not None:
        model.set_runtime_service(service)
    return model


def test_the_card_has_one_height_of_its_own_whatever_its_values() -> None:
    config = SystemStatsPresentationConfig.from_widgets_mapping(
        {"system_stats": {"preferred_width": 600}}
    )
    assert config.authored_width == 600

    service = _RuntimeService()
    model = _model(service)
    model.activate(object())
    before = (model.authoredWidth, model.authoredHeight)
    model.on_system_stats_runtime_snapshot(
        SimpleNamespace(
            revision=1,
            sample=CpuRamSample(
                "ok", 47.6, "ok", 8 * 1024**3, 16 * 1024**3,
                "ok", 3 * 86400 + 14 * 3600, "ok", 6.2 * 1024**2, 340 * 1024,
            ),
        )
    )
    assert model.cpuValue == "48%"
    assert model.ramValue == "50%"
    assert "8.0 GB of 16.0 GB" in model.ramDetail
    assert model.uptimeValue == "3d 14h"
    assert model.uptimeDetail == "Since system boot"
    assert model.networkValue.startswith("↓ 6.20 MB/s")
    assert model.networkDetail.startswith("↑ 340 KB/s")
    assert (model.authoredWidth, model.authoredHeight) == before
    model.retire()
    assert service.stopped == service.detached == 1


def test_system_stats_sample_edge_invalidates_only_dynamic_metric_properties() -> None:
    service = _RuntimeService()
    model = _model(service)
    model.activate(object())
    sample_edges: list[None] = []
    state_edges: list[None] = []
    extent_edges: list[None] = []
    model.sampleChanged.connect(lambda: sample_edges.append(None))
    model.stateChanged.connect(lambda: state_edges.append(None))
    model.contentExtentChanged.connect(lambda: extent_edges.append(None))

    model.on_system_stats_runtime_snapshot(
        SimpleNamespace(
            revision=1,
            sample=CpuRamSample(
                "ok", 48.0, "ok", 8 * 1024**3, 16 * 1024**3,
                "ok", 3600.0, "ok", 1024.0, 2048.0,
            ),
        )
    )

    assert sample_edges == [None]
    assert state_edges == []
    # Pointer-rate logical extent changes invalidate only geometry, never the
    # static panel colours, labels or the dynamic 10-second sample properties.
    assert model.set_content_extent(760, 640) is True
    assert state_edges == []
    assert extent_edges == [None]
    assert sample_edges == [None]
    for height in range(639, 589, -1):
        assert model.set_content_extent(760, height)
    assert len(extent_edges) == 51
    assert state_edges == []
    assert sample_edges == [None]  # The initial 10-second sample is not erased by geometry.
    assert not model.set_content_extent(760, 590)
    assert len(extent_edges) == 51
    assert model.clear_content_extent()
    assert len(extent_edges) == 52
    assert state_edges == []
    assert sample_edges == [None]
    model.retire()


def test_system_stats_custom_child_geometry_is_constant_semantic_state() -> None:
    model = _model()
    custom_edges: list[None] = []
    state_edges: list[None] = []
    sample_edges: list[None] = []
    model.customGeometryChanged.connect(lambda: custom_edges.append(None))
    model.stateChanged.connect(lambda: state_edges.append(None))
    model.sampleChanged.connect(lambda: sample_edges.append(None))

    assert model.set_custom_child_geometry(
        {
            "metric_panels": {
                "width_scale": 1.2,
                "height_scale": 0.8,
                "x_offset": 0.05,
                "y_offset": 0.04,
            },
            "header_separator": {
                "width_scale": 0.9,
                "height_scale": 1.15,
            },
        }
    ) is True
    assert custom_edges == [None]
    assert state_edges == []
    assert sample_edges == []
    assert set(model.customChildGeometry) == {"metric_panels", "header_separator"}
    assert model.customChildGeometry["metric_panels"]["width_scale"] == pytest.approx(1.2)
    assert model.customChildGeometry["header_separator"]["height_scale"] == pytest.approx(1.15)

    # Resetting to authored state clears the sparse projection without touching
    # Settings, sample state or the enabled-metric identities.
    assert model.set_custom_child_geometry({}) is True
    assert model.customChildGeometry == {}
    assert custom_edges == [None, None]
    assert state_edges == []
    assert sample_edges == []


def test_system_stats_metric_selection_and_custom_extent_are_presentation_only() -> None:
    config = SystemStatsPresentationConfig.from_widgets_mapping(
        {
            "system_stats": {
                "show_cpu": True,
                "show_memory": False,
                "show_uptime": True,
                "show_network": False,
            }
        }
    )
    model = SystemStatsPresentationModel(
        config,
        SystemStatsPresentationStyle.project(
            config, dict(require_canonical_default("widgets.shadows"))
        ),
    )
    assert model.enabledMetricCount == 2
    assert set(model.rowOrder) >= {"cpu", "uptime"} and not {"memory", "network"} & set(model.rowOrder)
    before = (model.authoredWidth, model.authoredHeight)
    assert model.set_content_extent(760, 640) is True
    assert (model.authoredWidth, model.authoredHeight) == (760.0, 640.0)
    assert model.clear_content_extent() is True
    assert (model.authoredWidth, model.authoredHeight) == before


def test_system_stats_family_is_public_and_default_leaves_are_explicit() -> None:
    family = get_widget_family_descriptor("system_stats")
    descriptor = get_widget_runtime_descriptor("system_stats")
    section = get_widget_settings_section_descriptor("system_stats")
    assert family is not None and family.member_widget_ids == ("system_stats",)
    assert descriptor is not None
    assert descriptor.custom_layout_resize_mode == "ordinary_uniform"
    assert descriptor.content_extent_axes == ("horizontal", "vertical")
    assert descriptor.content_extent_minimum_size == (440, 190)
    assert tuple(role.role_id for role in descriptor.custom_child_roles) == (
        "header",
        "header_separator",
        "metric_panels",
    )
    assert not any(
        metric in role.role_id
        for role in descriptor.custom_child_roles
        for metric in ("cpu", "ram", "uptime", "network")
    )
    assert section is not None and section.persisted_widget_keys == (
        "system_stats",
    )
    assert get_runtime_service_spec("system_stats") is not None
    # Product defaults are mutable policy. This presentation/registry test only
    # requires that both activation leaves exist and are typed booleans.
    assert type(require_canonical_default("widgets.family_activation.system_stats")) is bool
    assert type(require_canonical_default("widgets.system_stats.enabled")) is bool


def test_system_stats_registry_icon_and_qml_are_presentation_only() -> None:
    descriptor = ordinary_widget_family_component("system_stats")
    assert descriptor.qml_filename == "SystemStatsPresentation.qml"
    from PySide6.QtCore import QFile
    from ui.resources.assets import resource_path

    assert QFile.exists(resource_path("widgets/system/system_stats_tools.svg"))
    # The card and its row (one file, the fullscreen overlay's too).
    qml = "".join((QML_ROOT / name).read_text(encoding="utf-8")
                  for name in (descriptor.qml_filename, "SystemStatsRow.qml"))
    for forbidden in (
        "Timer {",
        "psutil",
        "usage_sampler",
        "Process",
        "SystemStatsRuntimeService",
        "SettingsManager",
        "QWidget",
        "QPainter",
        "http://",
        "https://",
    ):
        assert forbidden not in qml
    # The family uses the existing OverlayWidget logical extent + uniform
    # root scale. Inferring gesture type from two independent size snapshots
    # was retired because it triggered scale oscillation during live Y edit.
    assert "uniformScaleTransform: true" in qml
    assert "Math.abs(width - systemStatsModel.authoredWidth) > 0.5" not in qml
    assert "Math.abs(height - systemStatsModel.authoredHeight) > 0.5" not in qml
    assert "Behavior on width" in qml
    assert "customEditableChildRoles" in qml
    assert '"roleId": "metric_panels"' in qml
    assert '"roleId": "metric_values"' not in qml
    assert "systemStatsCustomMetricPanelRoleTarget" in qml


@pytest.mark.qt
def test_system_stats_shared_metric_geometry_projects_to_every_panel(qt_app) -> None:
    service = _RuntimeService()
    model = _model(service)
    model.activate(object())
    assert model.set_custom_child_geometry(
        {
            "metric_panels": {
                "width_scale": 0.82,
                "height_scale": 0.76,
                "x_offset": 0.03,
                "y_offset": 0.02,
            },
        }
    ) is True
    engine = QQmlEngine()
    engine.addImportPath(str(QML_ROOT))
    component = QQmlComponent(
        engine, QUrl.fromLocalFile(str(QML_ROOT / "SystemStatsPresentation.qml"))
    )
    assert component.status() == QQmlComponent.Status.Ready, [
        error.toString() for error in component.errors()
    ]
    item = component.createWithInitialProperties({"systemStatsModel": model})
    assert isinstance(item, QQuickItem), [
        error.toString() for error in component.errors()
    ]
    item.setWidth(model.authoredWidth)
    item.setHeight(model.authoredHeight)
    try:
        qt_app.processEvents()
        panels = [
            item.findChild(QObject, name)
            for name in (
                "systemStatsCpuPanel",
                "systemStatsRamPanel",
                "systemStatsUptimePanel",
                "systemStatsNetworkPanel",
            )
        ]
        assert all(panel is not None for panel in panels)
        widths = {round(float(panel.property("width")), 3) for panel in panels}
        heights = {round(float(panel.property("height")), 3) for panel in panels}
        xs = {round(float(panel.property("x")), 3) for panel in panels}
        assert len(widths) == len(heights) == len(xs) == 1

        cpu_value = item.findChild(QObject, "systemStatsCpuValue")
        ram_value = item.findChild(QObject, "systemStatsRamValue")
        assert cpu_value is not None and ram_value is not None
        assert float(cpu_value.property("width")) == pytest.approx(
            float(ram_value.property("width"))
        )
        assert int(cpu_value.property("horizontalAlignment")) == int(
            ram_value.property("horizontalAlignment")
        )
    finally:
        item.setParentItem(None)
        item.setParent(None)
        item.deleteLater()
        component.deleteLater()
        engine.deleteLater()
        model.retire()
        qt_app.processEvents()


@pytest.mark.qt
def test_system_stats_qml_reflows_four_enabled_metric_panels(qt_app) -> None:
    service = _RuntimeService()
    model = _model(service)
    model.activate(object())
    model.on_system_stats_runtime_snapshot(
        SimpleNamespace(
            revision=1,
            sample=CpuRamSample(
                "ok", 36.0, "ok", 5 * 1024**3, 16 * 1024**3,
                "ok", 3600.0, "ok", 1024.0, 2048.0,
            ),
        )
    )
    engine = QQmlEngine()
    engine.addImportPath(str(QML_ROOT))
    component = QQmlComponent(
        engine, QUrl.fromLocalFile(str(QML_ROOT / "SystemStatsPresentation.qml"))
    )
    assert component.status() == QQmlComponent.Status.Ready, [
        error.toString() for error in component.errors()
    ]
    item = component.createWithInitialProperties({"systemStatsModel": model})
    assert isinstance(item, QQuickItem), [
        error.toString() for error in component.errors()
    ]
    item.setWidth(model.authoredWidth)
    item.setHeight(model.authoredHeight)
    try:
        qt_app.processEvents()
        cpu = item.findChild(QObject, "systemStatsCpuPanel")
        ram = item.findChild(QObject, "systemStatsRamPanel")
        uptime = item.findChild(QObject, "systemStatsUptimePanel")
        network = item.findChild(QObject, "systemStatsNetworkPanel")
        assert cpu is not None and ram is not None and uptime is not None and network is not None
        heights = {round(float(panel.property("height")), 2) for panel in (cpu, ram, uptime, network)}
        assert len(heights) == 1
        assert next(iter(heights)) > 72.0
    finally:
        item.setParentItem(None)
        item.setParent(None)
        item.deleteLater()
        component.deleteLater()
        engine.deleteLater()
        model.retire()
        qt_app.processEvents()


@pytest.mark.qt
def test_system_stats_minimum_width_keeps_detail_clear_of_value(qt_app) -> None:
    config = SystemStatsPresentationConfig.from_widgets_mapping(
        {"system_stats": {"preferred_width": 440}}
    )
    model = SystemStatsPresentationModel(
        config,
        SystemStatsPresentationStyle.project(
            config,
            dict(require_canonical_default("widgets.shadows")),
        ),
    )
    service = _RuntimeService()
    model.set_runtime_service(service)
    model.activate(object())
    engine = QQmlEngine()
    engine.addImportPath(str(QML_ROOT))
    component = QQmlComponent(
        engine, QUrl.fromLocalFile(str(QML_ROOT / "SystemStatsPresentation.qml"))
    )
    item = component.createWithInitialProperties({"systemStatsModel": model})
    assert isinstance(item, QQuickItem), [
        error.toString() for error in component.errors()
    ]
    item.setWidth(model.authoredWidth)
    item.setHeight(model.authoredHeight)
    try:
        qt_app.processEvents()
        detail = item.findChild(QObject, "systemStatsCpuDetail")
        value = item.findChild(QObject, "systemStatsCpuValue")
        assert detail is not None and value is not None
        assert detail.x() + detail.width() <= value.x()
    finally:
        item.setParentItem(None)
        item.setParent(None)
        item.deleteLater()
        component.deleteLater()
        engine.deleteLater()
        model.retire()
        qt_app.processEvents()


@pytest.mark.qt
def test_system_stats_header_flip_swaps_metric_rails_and_restores_authored_spacing(qt_app) -> None:
    """Header flip is semantic orientation, not blanket mirroring of all text."""
    model = _model()
    engine = QQmlEngine()
    engine.addImportPath(str(QML_ROOT))
    component = QQmlComponent(
        engine, QUrl.fromLocalFile(str(QML_ROOT / "SystemStatsPresentation.qml"))
    )
    assert component.status() == QQmlComponent.Status.Ready, [
        error.toString() for error in component.errors()
    ]
    item = component.createWithInitialProperties({"systemStatsModel": model})
    assert isinstance(item, QQuickItem), [
        error.toString() for error in component.errors()
    ]
    item.setWidth(model.authoredWidth)
    item.setHeight(model.authoredHeight)
    try:
        qt_app.processEvents()
        header = item.findChild(QObject, "systemStatsHeaderFrame")
        label = item.findChild(QObject, "systemStatsCpuLabel")
        value = item.findChild(QObject, "systemStatsCpuValue")
        assert all(obj is not None for obj in (header, label, value))
        # No accent bar at the tile's left edge (the accent colours the label and the track).
        assert item.findChild(QObject, "systemStatsCpuAccent") is None
        baseline = (header.x(), label.x(), value.x())
        assert label.x() < value.x()
        assert model.set_custom_child_geometry({"header": {"alignment": "right"}})
        qt_app.processEvents()
        assert bool(item.property("headerFlipped"))
        assert header.parentItem().x() > baseline[0]
        assert label.x() > value.x() + value.width() + 1.0
        # The flip now owns all repeated metric internals as one semantic layout;
        # no independently movable label/value/track edit roles remain.
        assert int(label.property("horizontalAlignment")) != int(
            item.findChild(QObject, "systemStatsCpuValue").property("horizontalAlignment")
        )
        assert model.set_custom_child_geometry({})
        qt_app.processEvents()
        assert not bool(item.property("headerFlipped"))
        assert (header.x(), label.x(), value.x()) == pytest.approx(baseline)
    finally:
        item.setParentItem(None)
        item.setParent(None)
        item.deleteLater()
        component.deleteLater()
        engine.deleteLater()
        qt_app.processEvents()


@pytest.mark.qt
@pytest.mark.parametrize("enabled", (
    ("cpu", "memory", "uptime", "network"),
    ("memory", "uptime"),
    ("network",),
    (),
))
def test_metric_edit_stack_encloses_every_enabled_panel_without_ghost_targets(
    qt_app, enabled: tuple[str, ...],
) -> None:
    """One real editable block, including gaps; no per-card or per-label proxies."""
    config = SystemStatsPresentationConfig.from_widgets_mapping({
        "system_stats": {
            "show_cpu": "cpu" in enabled,
            "show_memory": "memory" in enabled,
            "show_uptime": "uptime" in enabled,
            "show_network": "network" in enabled,
        },
    })
    model = SystemStatsPresentationModel(
        config,
        SystemStatsPresentationStyle.project(
            config, dict(require_canonical_default("widgets.shadows")),
        ),
    )
    engine = QQmlEngine()
    engine.addImportPath(str(QML_ROOT))
    component = QQmlComponent(
        engine, QUrl.fromLocalFile(str(QML_ROOT / "SystemStatsPresentation.qml")),
    )
    item = component.createWithInitialProperties({"systemStatsModel": model})
    assert isinstance(item, QQuickItem), [e.toString() for e in component.errors()]
    item.setWidth(model.authoredWidth)
    item.setHeight(model.authoredHeight)
    target = item.findChild(QQuickItem, "systemStatsCustomMetricPanelRoleTarget")
    assert target is not None
    panel_names = {"cpu": "Cpu", "memory": "Ram", "uptime": "Uptime", "network": "Network"}
    all_panels = {
        key: item.findChild(QQuickItem, "systemStats" + suffix + "Panel")
        for key, suffix in panel_names.items()
    }
    assert all(panel is not None for panel in all_panels.values())
    try:
        for extent in ((model.authoredWidth, model.authoredHeight), (710.0, 525.0)):
            model.set_content_extent(*extent)
            item.setWidth(extent[0]); item.setHeight(extent[1])
            for flipped in (False, True, False):
                model.set_custom_child_geometry({
                    "metric_panels": {
                        "width_scale": 0.94, "height_scale": 1.08,
                        "x_offset": 0.015 if flipped else -0.012,
                        "y_offset": 0.012 if flipped else -0.008,
                    },
                    "header": {"alignment": "right" if flipped else "left"},
                })
                qt_app.processEvents()
                count = int(item.property("paintedMetricCount"))
                assert 0 <= count <= len(enabled)
                painted = enabled[:count]
                assert target.isVisible() == bool(painted)
                active = [all_panels[key] for key in painted]
                for key, panel in all_panels.items():
                    assert panel.isVisible() == (key in painted)
                if not active:
                    continue
                def box(child):
                    corners = [child.mapToItem(item, x, y) for x, y in (
                        (0., 0.), (child.width(), 0.), (0., child.height()),
                        (child.width(), child.height()),
                    )]
                    return (min(p.x() for p in corners), min(p.y() for p in corners),
                            max(p.x() for p in corners), max(p.y() for p in corners))
                boxes = [box(panel) for panel in active]
                expected = (min(b[0] for b in boxes), min(b[1] for b in boxes),
                            max(b[2] for b in boxes), max(b[3] for b in boxes))
                edit_box = box(target)
                assert edit_box[:3] == pytest.approx(expected[:3], abs=0.02)
                # The handle continuously tracks the requested stack until the
                # card bottom, even if a whole trailing panel has to hide.
                assert edit_box[3] >= expected[3] - 0.02
                # The actual root-space bottom, not the content-local bottom,
                # must respect the card boundary including its shared inset.
                assert edit_box[3] <= float(item.property("metricPaintBottom")) + 0.02
                assert float(item.property("metricContentPaintBottom")) == pytest.approx(
                    float(item.property("metricPaintBottom")) - float(item.property("cardPadding")),
                    abs=0.02,
                )
                if count == len(enabled):
                    assert edit_box == pytest.approx(expected, abs=0.02)
                # The one group edit moves every real card by the same delta,
                # without separately displacing the label/value/accent/track.
                assert all(panel.x() == pytest.approx(active[0].x()) for panel in active)
                for panel in active:
                    label = panel.findChild(QQuickItem, panel.objectName().replace("Panel", "Label"))
                    value = panel.findChild(QQuickItem, panel.objectName().replace("Panel", "Value"))
                    assert label is not None and value is not None
                    assert (label.x() > value.x()) == flipped
        assert model.set_custom_child_geometry({})
        qt_app.processEvents()
    finally:
        item.setParentItem(None)
        item.setParent(None)
        item.deleteLater(); component.deleteLater(); engine.deleteLater()
        model.retire(); qt_app.processEvents()


@pytest.mark.qt
def test_system_stats_y_compaction_hides_complete_panels_without_republishing_geometry(qt_app) -> None:
    """Only painted full panels are admitted; the retained Edit target never leaves the card."""
    model = _model()
    engine = QQmlEngine()
    engine.addImportPath(str(QML_ROOT))
    component = QQmlComponent(engine, QUrl.fromLocalFile(
        str(QML_ROOT / "SystemStatsPresentation.qml")
    ))
    assert component.status() == QQmlComponent.Status.Ready, [
        error.toString() for error in component.errors()
    ]
    item = component.createWithInitialProperties({"systemStatsModel": model})
    assert isinstance(item, QQuickItem)
    item.setWidth(model.authoredWidth)
    item.setHeight(model.authoredHeight)
    panels = [item.findChild(QQuickItem, "systemStats" + suffix + "Panel")
              for suffix in ("Cpu", "Ram", "Uptime", "Network")]
    target = item.findChild(QQuickItem, "systemStatsCustomMetricPanelRoleTarget")
    assert all(panel is not None for panel in panels) and target is not None
    try:
        qt_app.processEvents()
        assert int(item.property("paintedMetricCount")) == 4
        assert all(panel.isVisible() for panel in panels)
        # At the authored extent, the fourth panel and the retained Edit
        # target land on the SAME root-space bottom rail, not 8px below it.
        root_bottom = float(item.property("metricPaintBottom"))
        assert panels[-1].mapToItem(item, 0.0, panels[-1].height()).y() == pytest.approx(
            root_bottom, abs=0.02,
        )
        assert target.mapToItem(item, 0.0, target.height()).y() == pytest.approx(
            root_bottom, abs=0.02,
        )
        before = dict(model.customChildGeometry)
        observed_counts = []
        for height in (350., 280., 240., 190., 240., 280., 350., 430.):
            assert model.set_content_extent(float(model.authoredWidth), height)
            item.setHeight(height)
            qt_app.processEvents()
            count = int(item.property("paintedMetricCount"))
            observed_counts.append(count)
            assert 0 <= count <= 4
            assert target.isVisible() == (count > 0)
            assert [panel.isVisible() for panel in panels] == [i < count for i in range(4)]
            if count:
                bottom = float(item.property("metricPaintBottom"))
                assert target.mapToItem(item, 0.0, target.height()).y() <= bottom + 0.02
                for panel in panels[:count]:
                    assert panel.mapToItem(item, 0.0, panel.height()).y() <= bottom + 0.02
            assert dict(model.customChildGeometry) == before
            assert item.findChild(QQuickItem, "systemStatsCustomMetricPanelRoleTarget") is target
        assert int(item.property("paintedMetricCount")) == 4
        # The authored 430px four-panel stack admits whole cards through two
        # distinct thresholds. Reversing only Y must reconstruct every row,
        # with identical roles and no reflow of the remaining panel heights.
        assert observed_counts == [3, 2, 1, 1, 1, 2, 3, 4]
    finally:
        item.setParentItem(None)
        item.setParent(None)
        item.deleteLater()
        component.deleteLater()
        engine.deleteLater()
        model.retire()
        qt_app.processEvents()


@pytest.mark.qt
def test_system_stats_selected_edit_exposes_one_live_metric_stack_and_no_ghost_roles(qt_app) -> None:
    """Real selected CUSTOM scene, not only stand-in QML representative equality.

    All four painted panels must move with the SAME retained group Edit proxy,
    while the header and separator remain separately editable. Flipping or
    changing group geometry must not recreate the three Edit delegates.
    """
    from PySide6.QtCore import QPoint, QRect, qInstallMessageHandler
    from PySide6.QtQuick import QQuickWindow
    from rendering.custom_layout_session import (
        CustomLayoutKey, CustomLayoutSession, CustomLayoutSessionItem,
    )
    from rendering.quick.custom_layout_overlay import RetainedCustomLayoutOverlay
    from rendering.quick.scene_controller import QuickSceneFactory
    from rendering.quick.widgets.host import (
        OrdinaryWidgetPresentationHost, OverlayWidgetGeometry,
    )
    from rendering.quick.widgets.system_stats import RetainedSystemStatsPresentation

    def visual(root: QQuickItem, name: str) -> QQuickItem | None:
        if root.objectName() == name:
            return root
        for child in root.childItems():
            found = visual(child, name)
            if found is not None:
                return found
        return None

    window = QQuickWindow()
    window.setGeometry(0, 0, 1000, 800)
    factory = QuickSceneFactory()
    context, root = factory.create_display_root(
        owner=window, screen_index=0, runtime_generation=41,
    )
    root.setParent(window.contentItem())
    root.setParentItem(window.contentItem())
    root.setWidth(1000.0); root.setHeight(800.0)
    host_item = visual(root, "ordinaryWidgetHost")
    assert host_item is not None
    host = OrdinaryWidgetPresentationHost(
        host_item=host_item, context=context,
        create_overlay_item=factory.create_overlay_widget,
        create_family_item=factory.create_ordinary_widget_family,
    )
    model = _model()
    geometry = OverlayWidgetGeometry(90.0, 65.0, 600.0, 500.0)
    presentation = RetainedSystemStatsPresentation(host=host, model=model, geometry=geometry)
    edit_root = visual(root, "customLayoutOverlay")
    assert edit_root is not None
    overlay = RetainedCustomLayoutOverlay(edit_root)
    bounds = QRect(90, 65, 600, 500)
    session = CustomLayoutSession()
    descriptor = get_widget_runtime_descriptor("system_stats")
    assert descriptor is not None
    session.add_item(CustomLayoutSessionItem(
        source_key=CustomLayoutKey("system_stats", "display:stats-three-roles"),
        model_identity="system_stats", baseline_global_rect=bounds,
        current_global_rect=bounds, baseline_size_payload={},
        current_size_payload={}, baseline_enabled=True, current_enabled=True,
        custom_child_roles=descriptor.custom_child_roles,
    ))
    messages: list[str] = []
    prior_handler = qInstallMessageHandler(
        lambda _level, _context, message: messages.append(str(message))
    )
    try:
        overlay.bind_session(
            session, display_identity="display:stats-three-roles",
            display_origin=QPoint(0, 0),
            presentation_item_resolver=lambda _item: presentation.item,
        )
        keep_off_screen(window)
        window.show()
        assert overlay.model.selectItem(0)
        qt_app.processEvents()
        frame = visual(edit_root, "customLayoutEditFrame-system_stats")
        assert frame is not None
        assert frame.setProperty("childEditingLocked", False)
        qt_app.processEvents()
        retained = {
            role: visual(edit_root, "customLayoutChildRole-system_stats-" + role)
            for role in ("header", "header_separator", "metric_panels")
        }
        assert all(role is not None for role in retained.values())
        # No old overlap handles can shadow the one useful group edit.
        for retired in ("metric_accents", "metric_labels", "metric_details",
                        "metric_values", "metric_tracks"):
            assert visual(edit_root, "customLayoutChildRole-system_stats-" + retired) is None
        group = retained["metric_panels"]
        target = visual(presentation.item, "systemStatsCustomMetricPanelRoleTarget")
        assert target is not None and group.property("targetItem") == target
        panels = [visual(presentation.item, "systemStats" + suffix + "Panel")
                  for suffix in ("Cpu", "Ram", "Uptime", "Network")]
        assert all(panel is not None for panel in panels)
        first_rects = [(panel.x(), panel.y()) for panel in panels]
        for index in range(16):
            flipped = index % 2 == 1
            assert model.set_custom_child_geometry({
                "header": {"alignment": "right" if flipped else "left"},
                "metric_panels": {
                    "width_scale": 0.95, "height_scale": 0.96,
                    "x_offset": 0.008 + index * 0.0003,
                    "y_offset": 0.006 + index * 0.0002,
                },
            })
            qt_app.processEvents()
            for role_id, role in retained.items():
                assert visual(edit_root, "customLayoutChildRole-system_stats-" + role_id) is role, role_id
            assert group.property("targetItem") == target
            assert group.property("targetReady") is True
            points = [target.mapToItem(frame, x, y) for x, y in (
                (0., 0.), (target.width(), 0.), (0., target.height()),
                (target.width(), target.height()),
            )]
            rect = (min(p.x() for p in points), min(p.y() for p in points),
                    max(p.x() for p in points), max(p.y() for p in points))
            assert (group.x(), group.y(), group.width(), group.height()) == pytest.approx(
                (rect[0], rect[1], rect[2] - rect[0], rect[3] - rect[1]), abs=0.02
            )
            assert [panel.x() for panel in panels] == pytest.approx([target.x()] * 4)
            assert panels[0].y() == pytest.approx(target.y())
            assert panels[-1].y() + panels[-1].height() == pytest.approx(
                target.y() + target.height()
            )
        assert panels[0].x() != pytest.approx(first_rects[0][0])
        assert panels[0].y() != pytest.approx(first_rects[0][1])
        overlay.clear_session()
        qt_app.processEvents()
        assert visual(edit_root, "customLayoutChildRole-system_stats-metric_panels") is None
        assert not [msg for msg in messages if "CustomLayoutOverlay.qml" in msg and (
            "Binding loop" in msg or "non-bindable" in msg
        )], messages[:8]
    finally:
        qInstallMessageHandler(prior_handler)
        overlay.clear_session()
        host.retire_all()
        window.hide()
        root.setParentItem(None); root.setParent(None); root.deleteLater()
        context.deleteLater(); factory.deleteLater(); window.deleteLater()
        qt_app.processEvents()

@pytest.mark.qt
def test_system_stats_y_only_reflow_preserves_panel_size_and_corner_uniform_scale(qt_app) -> None:
    """An outer Y-side handle must not become a uniform resize or reflow feedback loop."""
    model = _model()
    engine = QQmlEngine()
    engine.addImportPath(str(QML_ROOT))
    component = QQmlComponent(
        engine, QUrl.fromLocalFile(str(QML_ROOT / "SystemStatsPresentation.qml"))
    )
    assert component.status() == QQmlComponent.Status.Ready, [
        error.toString() for error in component.errors()
    ]
    item = component.createWithInitialProperties({"systemStatsModel": model})
    assert isinstance(item, QQuickItem)
    width, height = float(model.authoredWidth), float(model.authoredHeight)
    item.setWidth(width)
    item.setHeight(height)
    cpu = item.findChild(QQuickItem, "systemStatsCpuPanel")
    assert cpu is not None
    try:
        qt_app.processEvents()
        baseline = (cpu.width(), cpu.height())
        assert bool(item.property("uniformScaleTransform"))
        for logical_height in (350., 280., 240., 190., 280., height):
            if logical_height != height:
                assert model.set_content_extent(width, logical_height)
            else:
                assert model.clear_content_extent()
            item.setHeight(logical_height)
            qt_app.processEvents()
            assert bool(item.property("uniformScaleTransform"))
            assert float(item.property("presentationScale")) == pytest.approx(1.0)
            assert (cpu.width(), cpu.height()) == pytest.approx(baseline, abs=0.02)
            assert item.width() == pytest.approx(width)
            assert float(model.authoredHeight) == pytest.approx(logical_height)
        # Corner/wheel scale retains the existing single authored-scene scale.
        model.set_content_extent(width, 280.)
        item.setHeight(280.)
        item.setWidth(width * 1.25)
        item.setHeight(350.)
        qt_app.processEvents()
        assert bool(item.property("uniformScaleTransform"))
        assert float(item.property("presentationScale")) == pytest.approx(1.25, abs=0.002)
        assert (cpu.width(), cpu.height()) == pytest.approx(baseline, abs=0.02)
        # A subsequent Y-only content reflow at the established corner scale
        # must keep that scale constant instead of switching it on/off at each
        # logical height change (a prior cause of shrinking and handle jumps).
        assert model.set_content_extent(width, 240.)
        item.setHeight(300.)
        qt_app.processEvents()
        assert float(item.property("presentationScale")) == pytest.approx(1.25, abs=0.002)
        assert int(item.property("paintedMetricCount")) == 1
        assert (cpu.width(), cpu.height()) == pytest.approx(baseline, abs=0.02)
        group = item.findChild(QQuickItem, "systemStatsCustomMetricPanelRoleTarget")
        assert group is not None
        bottom = group.mapToItem(item, 0.0, group.height()).y()
        assert bottom <= item.height() - 18.0 * 1.25 + 0.02
    finally:
        item.setParentItem(None)
        item.setParent(None)
        item.deleteLater()
        component.deleteLater()
        engine.deleteLater()
        model.retire()
        qt_app.processEvents()


@pytest.mark.parametrize("borderless", (False, True))
def test_system_stats_tiles_are_the_feed_tile_not_an_opaque_accent_slab(qt_app, borderless) -> None:
    """Each stat tile is a faint wash of the body ink with the header's hairline (the Feed
    tile treatment); under Borderless no stroke is drawn on it at all."""
    from PySide6.QtQml import QQmlProperty
    from rendering.quick.widgets.theme_projection import hide_borders

    config = SystemStatsPresentationConfig.from_widgets_mapping({})
    if borderless:
        config = hide_borders(config)
    style = SystemStatsPresentationStyle.project(config, dict(require_canonical_default("widgets.shadows")))
    model = SystemStatsPresentationModel(config, style, runtime_generation=81)
    engine = QQmlEngine()
    engine.addImportPath(str(QML_ROOT))
    component = QQmlComponent(engine, QUrl.fromLocalFile(str(QML_ROOT / "SystemStatsPresentation.qml")))
    item = component.createWithInitialProperties({"systemStatsModel": model})
    assert isinstance(item, QQuickItem), [error.toString() for error in component.errors()]
    item.setWidth(model.authoredWidth)
    item.setHeight(model.authoredHeight)
    try:
        qt_app.processEvents()
        names = ("systemStatsCpuPanel", "systemStatsRamPanel", "systemStatsUptimePanel", "systemStatsNetworkPanel")
        ink = model.textColor
        for name in names:
            panel = item.findChild(QQuickItem, name)
            assert panel is not None, name
            fill = panel.property("color")
            assert (fill.red(), fill.green(), fill.blue()) == (ink.red(), ink.green(), ink.blue()), name
            assert fill.alphaF() < 0.15, name  # a wash: the card surface reads through
            border = QQmlProperty(panel, "border.color").read()
            assert border == model.headerBorderColor, name
            if borderless:
                assert border.alpha() == 0, name
    finally:
        item.deleteLater()
        component.deleteLater()
        engine.deleteLater()
        model.retire()
        qt_app.processEvents()


# -- the GPU's row ------------------------------------------------------------------------------------------------------

def _gpu_sample(status="ok", load=22.0, clock=1935, power=118.0) -> CpuRamSample:
    return CpuRamSample("ok", 36.0, "ok", 5 * 1024**3, 16 * 1024**3, "ok", 3600.0, "ok", 1024.0, 2048.0,
                        status, load, clock, power)


@pytest.fixture(autouse=True)
def driver(monkeypatch):
    """Whether this machine has a graphics driver to read is the test's to say; none unless it says so."""
    def installed(there: bool) -> None:
        monkeypatch.setattr("core.gpu_load.driver_present", lambda: there)

    installed(False)
    return installed


class _Card:
    """The real QML card over a model that is fed by hand, in a window that is never shown."""

    def __init__(self, qt_app, **settings) -> None:
        from PySide6.QtQuick import QQuickWindow

        self.app, self.revision = qt_app, 0
        config = SystemStatsPresentationConfig.from_widgets_mapping({"system_stats": settings})
        self.model = SystemStatsPresentationModel(config, SystemStatsPresentationStyle.project(
            config, dict(require_canonical_default("widgets.shadows"))))
        self.model.set_runtime_service(_RuntimeService())
        self.model.activate(object())
        self.engine = QQmlEngine()
        self.engine.addImportPath(str(QML_ROOT))
        self.component = QQmlComponent(self.engine, QUrl.fromLocalFile(str(QML_ROOT / "SystemStatsPresentation.qml")))
        self.item = self.component.createWithInitialProperties({"systemStatsModel": self.model})
        assert isinstance(self.item, QQuickItem), [error.toString() for error in self.component.errors()]
        self.item.setProperty("cardPadding", self.model.style.card_style.padding)     # the host's part
        self.window = QQuickWindow()
        self.item.setParentItem(self.window.contentItem())
        self.fit()

    def fit(self) -> None:
        self.app.processEvents()
        self.item.setWidth(float(self.item.property("preferredContentWidth")))
        self.item.setHeight(float(self.item.property("preferredContentHeight")))
        self.app.processEvents()

    def feed(self, sample: CpuRamSample) -> None:
        self.revision += 1
        self.model.on_system_stats_runtime_snapshot(SimpleNamespace(revision=self.revision, sample=sample))

    def until(self, reached) -> None:
        import time

        deadline = time.monotonic() + 20.0
        while not reached():
            assert time.monotonic() < deadline
            self.app.processEvents()

    @property
    def height(self) -> float:
        return float(self.item.property("preferredContentHeight"))

    def panel(self, name: str) -> QQuickItem:
        return self.item.findChild(QQuickItem, f"systemStats{name}Panel")

    def boxes(self) -> dict[str, tuple[float, float]]:
        return {name: (self.panel(name).y(), self.panel(name).height()) for name in ("Cpu", "Ram", "Uptime", "Network")}

    def close(self) -> None:
        self.item.setParentItem(None)
        self.item.setParent(None)
        self.item.deleteLater()
        self.component.deleteLater()
        self.engine.deleteLater()
        self.window.deleteLater()
        self.model.retire()
        self.app.processEvents()


@pytest.fixture
def card(qt_app):
    made = []

    def make(**settings) -> _Card:
        made.append(_Card(qt_app, **settings))
        return made[-1]

    yield make
    for each in made:
        each.close()


@pytest.mark.qt
def test_the_gpu_row_comes_second_and_the_rows_after_it_make_room(card) -> None:
    stats = card()
    before, height = stats.boxes(), stats.height
    assert not stats.panel("Gpu").isVisible()

    stats.feed(_gpu_sample())
    stats.until(lambda: stats.panel("Gpu").opacity() == 1.0 and stats.item.property("gpuPlace") == 1.0)
    stats.fit()
    after, gpu = stats.boxes(), stats.panel("Gpu")
    assert gpu.isVisible() and stats.height > height
    assert after["Cpu"] == pytest.approx(before["Cpu"], abs=0.25)
    assert gpu.y() == pytest.approx(before["Ram"][0], abs=0.25)                       # the second place
    step = before["Ram"][0] - before["Cpu"][0]
    for name in ("Ram", "Uptime", "Network"):
        assert after[name] == pytest.approx((before[name][0] + step, before[name][1]), abs=0.5), name
    last = stats.panel("Network")
    assert last.mapToItem(stats.item, 0.0, last.height()).y() <= float(stats.item.property("metricPaintBottom")) + 0.02


@pytest.mark.qt
def test_a_row_without_a_bar_has_its_text_in_its_middle(card) -> None:
    stats = card()
    stats.feed(_gpu_sample())
    stats.until(lambda: stats.item.property("gpuPlace") == 1.0)
    for name in ("Uptime", "Network"):
        panel = stats.panel(name)
        found = {item.objectName(): item for item in panel.childItems()}
        prefix = panel.property("objectPrefix")
        label, detail, value = (found[prefix + part] for part in ("Label", "Detail", "Value"))
        assert (label.y() + detail.y() + detail.height()) / 2.0 == pytest.approx(panel.height() / 2.0, abs=0.5)
        assert value.y() + value.height() / 2.0 == pytest.approx(panel.height() / 2.0, abs=0.5)


def test_each_of_the_cards_colours_is_its_own_and_an_older_size_is_kept() -> None:
    """What a profile holds reaches the card's own value, and no other's."""
    keys = {"cpu_accent_color": "cpu_accent_color", "ram_accent_color": "ram_accent_color", "color": "text_color",
            "header_fill_color": "header_fill_color", "header_border_color": "header_border_color",
            "header_text_color": "header_text_color", "bg_color": "background_color", "border_color": "border_color"}

    def read(**settings):
        return SystemStatsPresentationConfig.from_widgets_mapping({"system_stats": settings})

    before = read()
    for number, (key, field) in enumerate(keys.items()):
        colour = (11 + number, 22, 33, 255)
        now = read(**{key: list(colour)})
        assert getattr(now, field)[:3] == colour[:3], key
        assert all(getattr(now, other) == getattr(before, other) for other in keys.values() if other != field), key
    assert [read(font_size=size).font_size for size in (7, 8, 24, 96, 97)] == [8, 8, 24, 96, 96]


def test_one_order_for_the_card_and_the_rows_over_the_visualizer() -> None:
    """The model says it, and neither QML file places a row by a count of its own."""
    def order(**settings):
        config = SystemStatsPresentationConfig.from_widgets_mapping({"system_stats": settings})
        model = SystemStatsPresentationModel(config, SystemStatsPresentationStyle.project(
            config, dict(require_canonical_default("widgets.shadows"))))
        return list(model.rowOrder)

    assert order()[:2] == ["cpu", "gpu"] and len(order()) == 5
    assert order(show_cpu=False)[0] == "gpu" and "gpu" not in order(show_gpu=False)
    for name in ("SystemStatsPresentation.qml", "SystemStatsRows.qml"):
        source = (QML_ROOT / name).read_text(encoding="utf-8")
        assert "RowOrder.before(" in source and "showMemory" not in source and "showUptime" not in source


@pytest.mark.qt
def test_where_a_driver_is_installed_the_card_has_its_height_before_the_first_reading(card, driver) -> None:
    driver(True)
    stats = card()
    height, others = stats.height, stats.boxes()
    assert stats.panel("Gpu").opacity() == 0.0
    stats.feed(_gpu_sample("warming", None, None, None))
    stats.feed(_gpu_sample())
    stats.until(lambda: stats.panel("Gpu").opacity() == 1.0)
    stats.fit()
    assert stats.height == height and stats.boxes() == others
    assert card(show_gpu=False).height < height


@pytest.mark.qt
def test_a_driver_that_cannot_be_read_gives_the_place_back(card, driver) -> None:
    driver(True)
    stats = card()
    height = stats.height
    stats.feed(_gpu_sample("unavailable", None, None, None))
    stats.until(lambda: stats.height < height)
    assert not stats.panel("Gpu").isVisible()


@pytest.mark.qt
@pytest.mark.parametrize("extra", (0, 30, 60))
def test_a_card_too_low_for_every_row_drops_the_last_and_keeps_the_gpus(card, driver, extra) -> None:
    """A box saved with four rows keeps its size and the rows their height: CPU and GPU stay, the last one goes."""
    driver(False)
    without = card()
    driver(True)
    stats = card()
    for each in (without, stats):
        each.model.set_content_extent(each.model.authoredWidth, each.model.baseAuthoredHeight + extra)
        each.fit()
    stats.feed(_gpu_sample())
    stats.until(lambda: stats.panel("Gpu").opacity() == 1.0 and stats.item.property("gpuPlace") == 1.0)
    assert stats.height == without.height
    assert [stats.panel(name).isVisible() for name in ("Cpu", "Gpu", "Ram", "Uptime", "Network")] == [True] * 4 + [False]
    assert stats.panel("Cpu").height() >= 58.0

    # Its driver stops answering: the last row comes back, in a glide and not at a jump.
    seen = []

    def back() -> bool:
        network = stats.panel("Network")
        seen.append(network.opacity() if network.isVisible() else 0.0)
        assert not network.isVisible() or network.y() + network.height() <= float(
            stats.item.property("metricContentPaintBottom")) + 0.02
        return stats.item.property("gpuPlace") == 0.0

    stats.feed(_gpu_sample("unavailable", None, None, None))
    stats.until(back)
    assert stats.boxes() == without.boxes() and stats.panel("Network").opacity() == 1.0
    assert seen == sorted(seen) and any(0.02 < share < 0.98 for share in seen)


@pytest.mark.qt
@pytest.mark.parametrize("settings, held", (({"show_uptime": False}, 0), ({"show_uptime": False, "show_network": False}, 0),
                                            ({}, 83), ({}, 170)))
def test_the_others_take_the_place_of_a_gpu_row_as_it_fades_and_never_at_a_jump(card, settings, held) -> None:
    stats = card(**settings)
    if held:
        stats.model.set_content_extent(stats.model.authoredWidth, stats.model.baseAuthoredHeight + held)
    stats.fit()
    alone, height = stats.panel("Ram").y(), stats.height
    stats.feed(_gpu_sample())
    stats.until(lambda: stats.panel("Gpu").opacity() == 1.0 and stats.item.property("gpuPlace") == 1.0)
    five = stats.panel("Ram").y()
    assert five != alone and stats.height == height

    passed = []

    def gone() -> bool:
        gpu, ram = stats.panel("Gpu"), stats.panel("Ram")
        if gpu.isVisible():
            # Where it stands and how much of it there is go together: nothing overlaps, nothing is left empty.
            assert gpu.y() + float(stats.item.property("gpuPlace")) * float(stats.item.property("metricStep")) == \
                pytest.approx(ram.y())
            assert gpu.height() == pytest.approx(stats.panel("Cpu").height() * float(stats.item.property("gpuPlace")))
            passed.append((ram.y() - five) / (alone - five))
        return not gpu.isVisible()

    stats.feed(_gpu_sample("unavailable", None, None, None))
    assert stats.panel("Ram").y() == pytest.approx(five, abs=0.5)               # at that moment nothing has moved
    stats.until(gone)
    assert stats.panel("Ram").y() == pytest.approx(alone)
    assert passed == sorted(passed) and any(0.02 < share < 0.98 for share in passed)


def test_a_box_saved_before_the_gpu_row_draws_the_card_it_was_saved_as(qt_app) -> None:
    """The saver's, Edit's and Arrange's one way to a saved layout: from the shape of the saved rectangle."""
    from PySide6.QtCore import QRect, QSize
    from rendering.custom_layout_contract import CONTENT_SIZED_PAYLOAD_KEY, CustomLayoutEntry, normalize_local_rect
    from rendering.quick.custom_layout_hydration import entry_with_its_box

    screen = QSize(2560, 1440)

    def logical(width, height, payload):
        entry = CustomLayoutEntry(widget_id="system_stats", geometry_variant="default", size_payload=payload,
                                  rect=normalize_local_rect(QRect(40, 60, width, height), screen))
        return entry_with_its_box(entry, {}, screen).size_payload.get("content_extent")

    config = SystemStatsPresentationConfig.from_widgets_mapping({})
    tall, wide = AUTHORED_HEIGHT, config.authored_width
    for scale in (0.61, 0.837, 1.0, 1.373):
        for rows in (tall, tall + 83):
            assert logical(round(wide * scale), round(rows * scale), {}) == [wide, rows], (scale, rows)
    assert logical(wide, 600, {}) == [wide, pytest.approx(600, abs=1)]
    assert logical(wide, tall, {CONTENT_SIZED_PAYLOAD_KEY: True}) is None                  # such a card follows its rows
    assert logical(wide, tall, {"content_extent": [700, 500]}) == [700, 500]


NO_ROW = {f"show_{row}": False for row in ("cpu", "gpu", "memory", "uptime", "network")}


def _line(stats) -> QQuickItem:
    return stats.item.findChild(QQuickItem, "systemStatsEmptyLine")


def _bottom(stats, item) -> float:
    return item.mapToItem(stats.item, 0.0, item.height()).y()


@pytest.mark.qt
def test_a_card_with_no_row_chosen_says_so_and_is_as_low_as_that(card) -> None:
    stats = card(**NO_ROW)
    line = _line(stats)
    assert line.isVisible() and line.opacity() == 1.0 and line.property("text")
    assert _bottom(stats, line) < stats.height < _bottom(stats, line) + 40.0
    with_rows = card()
    assert not _line(with_rows).isVisible() and with_rows.height > 2 * stats.height


@pytest.mark.qt
def test_the_line_waits_for_the_gpus_first_reading_and_comes_only_when_there_is_none(card, driver) -> None:
    driver(True)
    stats = card(**{**NO_ROW, "show_gpu": True})
    height = stats.height
    stats.feed(_gpu_sample("warming", None, None, None))
    stats.fit()
    assert not _line(stats).isVisible() and stats.height == height
    seen = []

    def low() -> bool:
        seen.append((stats.height, _line(stats).opacity()))
        # The row is gone before the line comes: the two never stand over each other.
        assert not (_line(stats).isVisible() and stats.panel("Gpu").isVisible() and stats.panel("Gpu").opacity() > 0.0)
        return stats.item.property("gpuPlace") == 0.0

    stats.feed(_gpu_sample("unavailable", None, None, None))
    stats.until(low)
    heights = [entry[0] for entry in seen]
    assert heights == sorted(heights, reverse=True) and any(stats.height + 20 < h < height - 20 for h in heights)
    assert _line(stats).opacity() == 1.0
    stats.item.setVisible(False)                                    # so that nothing glides: a moment shortly before the end
    stats.item.setProperty("gpuPresence", 0.18)
    stats.item.setProperty("gpuPlace", 0.18)
    assert stats.panel("Gpu").opacity() == 0.0 < _line(stats).opacity()
    assert _line(stats).property("text") != _line(card(**NO_ROW)).property("text")


@pytest.mark.qt
def test_the_line_is_never_seen_where_the_gpu_answers(card, driver) -> None:
    driver(True)
    stats = card(**{**NO_ROW, "show_gpu": True})
    height = stats.height
    stats.feed(_gpu_sample())

    def shown() -> bool:
        assert not _line(stats).isVisible() and stats.height == height
        return stats.panel("Gpu").opacity() == 1.0

    stats.until(shown)


@pytest.mark.qt
def test_a_box_the_user_made_is_kept_while_the_card_is_low_and_fills_in_edit(card) -> None:
    stats = card(**NO_ROW)
    assert stats.model.set_content_extent(700, 600)
    stats.item.setWidth(1050.0)
    stats.item.setHeight(900.0)
    stats.app.processEvents()
    low = stats.height
    root = stats.item.findChild(QQuickItem, "overlayAuthoredRoot")
    assert low < 190.0 and float(stats.item.property("presentationScale")) == pytest.approx(1.5)
    assert root.mapToItem(stats.item, 0.0, 0.0).y() == pytest.approx(0.0, abs=0.01)          # at the top of its place
    assert float(stats.item.property("cardShadowVisualY")) == 0.0                            # and its shadow with it
    stats.item.setProperty("customLayoutInputBlocked", True)
    stats.until(lambda: stats.height == 600.0)
    stats.item.setProperty("customLayoutInputBlocked", False)
    stats.until(lambda: stats.height == low)

    again = card(**{**NO_ROW, "show_cpu": True})
    assert again.model.set_content_extent(700, 600)
    again.fit()
    assert again.height == 600.0


@pytest.mark.qt
@pytest.mark.parametrize("header", ({"y_offset": 0.3}, {"anchor": "bottom_left"}, {"width_scale": 1.6, "height_scale": 1.6}))
def test_a_header_the_user_moved_stays_whole_on_the_low_card_and_off_the_line(card, header) -> None:
    stats = card(**NO_ROW)
    stats.model.set_custom_child_geometry({"header": header})
    stats.fit()
    frame, line = stats.item.findChild(QQuickItem, "systemStatsHeaderFrame"), _line(stats)
    top = frame.mapToItem(stats.item, 0.0, 0.0).y()
    assert _bottom(stats, frame) <= stats.height and _bottom(stats, line) <= stats.height
    assert _bottom(stats, line) <= top or _bottom(stats, frame) <= line.mapToItem(stats.item, 0.0, 0.0).y()


@pytest.mark.qt
@pytest.mark.parametrize("held", (190, 300, 400))
def test_a_box_too_low_for_the_one_row_chosen_still_shows_it(card, held) -> None:
    stats = card(**{**NO_ROW, "show_memory": True})
    assert stats.model.set_content_extent(stats.model.authoredWidth, held)
    stats.fit()
    row = stats.panel("Ram")
    assert row.isVisible() and row.height() >= 58.0 and _bottom(stats, row) <= held


@pytest.mark.qt
def test_a_card_with_rows_cannot_be_squeezed_until_no_row_is_left(card) -> None:
    stats = card()
    assert stats.model.set_content_extent(1, 1)
    stats.fit()
    row = stats.panel("Cpu")
    assert row.isVisible() and row.height() >= 58.0 and _bottom(stats, row) <= stats.height


@pytest.mark.qt
def test_a_box_sized_while_nothing_was_chosen_has_its_rows_height_again(card) -> None:
    """From the low card's own size: a corner drag stores the rectangle alone, a side drag the logical box as well."""
    from PySide6.QtCore import QRect, QSize
    from rendering.custom_layout_contract import (CustomLayoutEntry, denormalize_local_rect, normalize_local_rect)
    from rendering.quick.custom_layout_hydration import entry_with_its_box

    screen, low = QSize(2560, 1440), card(**NO_ROW)
    scale, wide = 1.4, low.model.authoredWidth
    place = QRect(40, 60, round(wide * scale), round(low.height * scale))

    def read(settings, payload):
        entry = CustomLayoutEntry(widget_id="system_stats", geometry_variant="default", size_payload=payload,
                                  rect=normalize_local_rect(place, screen))
        found = entry_with_its_box(entry, {"system_stats": settings}, screen)
        return denormalize_local_rect(found.rect, screen), found.size_payload["content_extent"]

    for payload in ({}, {"content_extent": [wide, low.height]}):
        rect, box = read(NO_ROW, payload)
        assert rect == place and box[1] == pytest.approx(low.height, abs=1.0)
        rect, box = read({}, payload)
        assert (rect.topLeft(), rect.width()) == (place.topLeft(), place.width())
        assert box[1] == low.model.baseAuthoredHeight
        assert rect.height() / box[1] == pytest.approx(scale, abs=0.02)


@pytest.mark.qt
def test_the_tooltip_leaves_the_number_free_and_wears_the_tooltips_colours(card) -> None:
    for settings in ({}, {"show_cpu": False, "show_memory": False, "show_uptime": False, "show_network": False}):
        stats = card(**settings)
        stats.feed(_gpu_sample())
        stats.until(lambda: stats.panel("Gpu").opacity() == 1.0)
        stats.fit()
        tip, gpu = stats.item.findChild(QQuickItem, "systemStatsGpuTip"), stats.panel("Gpu")
        value = gpu.findChild(QQuickItem, "systemStatsGpuValue")
        top, bottom = gpu.y() + value.y(), gpu.y() + value.y() + value.height()
        assert tip.y() >= bottom or tip.y() + tip.height() <= top
        assert tip.y() >= 0 and tip.y() + tip.height() <= stats.height
        assert tip.property("color").rgb() == stats.model.tipSurfaceColor.rgb()
        assert gpu.findChild(QQuickItem, "systemStatsGpuDetail") is not None


@pytest.mark.qt
def test_the_gpu_row_fades_and_then_the_card_closes_up(card) -> None:
    stats = card()
    height = stats.height
    stats.feed(_gpu_sample())
    stats.until(lambda: stats.panel("Gpu").opacity() == 1.0)
    grown = stats.height
    shown = stats.panel("Gpu").property("metricValue")

    stats.feed(_gpu_sample("unavailable", None, None, None))
    assert stats.panel("Gpu").isVisible() and stats.height == grown         # it does not vanish
    assert stats.panel("Gpu").property("metricValue") == shown              # nor say zero on its way out
    stats.until(lambda: not stats.panel("Gpu").isVisible())
    assert stats.height == height


@pytest.mark.qt
def test_a_restart_keeps_the_row_while_its_reading_is_awaited(card) -> None:
    stats = card()
    stats.feed(_gpu_sample())
    stats.feed(_gpu_sample("warming", None, None, None))
    assert stats.model.gpuShown is True


@pytest.mark.qt
def test_a_height_the_user_chose_stays_and_a_taller_one_shows_every_row(card) -> None:
    stats = card()
    stats.model.set_content_extent(stats.model.authoredWidth, stats.model.baseAuthoredHeight)
    stats.fit()
    height = stats.height
    stats.feed(_gpu_sample())
    stats.until(lambda: stats.panel("Gpu").opacity() == 1.0 and stats.item.property("gpuPlace") == 1.0)
    assert stats.height == height and not stats.panel("Network").isVisible()
    stats.model.set_content_extent(stats.model.authoredWidth, height + 2 * stats.model.extraRowHeight)
    stats.fit()
    assert all(stats.panel(name).isVisible() for name in ("Cpu", "Gpu", "Ram", "Uptime", "Network"))


@pytest.mark.qt
def test_a_gpu_row_in_the_place_of_another_leaves_the_card_as_tall_as_it_was(card) -> None:
    stats = card(show_uptime=False)
    height = stats.height
    stats.feed(_gpu_sample())
    stats.until(lambda: stats.panel("Gpu").opacity() == 1.0)
    assert stats.panel("Gpu").isVisible() and stats.height == height


@pytest.mark.qt
def test_the_row_says_the_load_and_its_tooltip_the_rest(card) -> None:
    stats = card()
    stats.feed(_gpu_sample(load=22.4, clock=1935, power=118.0))
    gpu = stats.panel("Gpu")
    assert gpu.property("metricLabel") == "GPU LOAD" and gpu.property("metricValue") == "22%"
    for name in ("Cpu", "Ram", "Uptime", "Network", "Gpu"):                  # no row is empty under its name
        assert stats.panel(name).property("metricDetail"), name
    assert "MHz" not in gpu.property("metricDetail")
    tip = stats.item.findChild(QQuickItem, "systemStatsGpuTip")
    assert not tip.isVisible()
    assert "1935 MHz" in stats.model.gpuTip and "118 W" in stats.model.gpuTip
    stats.feed(_gpu_sample(power=None))
    assert "1935 MHz" in stats.model.gpuTip and " W" not in stats.model.gpuTip.split("\n")[0]


def test_a_card_told_not_to_show_the_gpu_never_does(qt_app) -> None:
    config = SystemStatsPresentationConfig.from_widgets_mapping({"system_stats": {"show_gpu": False}})
    model = SystemStatsPresentationModel(config, SystemStatsPresentationStyle.project(
        config, dict(require_canonical_default("widgets.shadows"))))
    model.set_runtime_service(_RuntimeService())
    model.activate(object())
    model.on_system_stats_runtime_snapshot(SimpleNamespace(revision=1, sample=_gpu_sample()))
    assert model.gpuShown is False
    model.retire()


def test_the_runtime_hears_of_the_card_once_whichever_comes_first(qt_app) -> None:
    for shown_first in (True, False):
        service, told = _RuntimeService(), []
        service.card_shown = lambda: told.append(1)
        model = _model(service)
        steps = [model.card_shown, lambda: model.activate(object())]
        for step in steps if shown_first else reversed(steps):
            step()
        model.card_shown()
        assert told == [1]
        model.retire()


@pytest.mark.qt
def test_a_card_is_shown_when_its_displays_reveal_begins(qt_app) -> None:
    """Primed at nothing behind the first picture, then faded in with its display: the real card on the real host."""
    from PySide6.QtQuick import QQuickWindow
    from rendering.quick.scene_controller import QuickSceneFactory
    from rendering.quick.widgets.host import OrdinaryWidgetPresentationHost, OverlayWidgetGeometry
    from rendering.quick.widgets.system_stats import RetainedSystemStatsPresentation

    window = QQuickWindow()
    factory = QuickSceneFactory()
    context, root = factory.create_display_root(owner=window, screen_index=0, runtime_generation=43)
    root.setParent(window.contentItem())
    root.setParentItem(window.contentItem())
    host = OrdinaryWidgetPresentationHost(
        host_item=root.findChild(QQuickItem, "ordinaryWidgetHost"), context=context,
        create_overlay_item=factory.create_overlay_widget, create_family_item=factory.create_ordinary_widget_family)
    host.set_startup_reveal_opacity(0.0)
    service, told = _RuntimeService(), []
    service.card_shown = lambda: told.append(1)
    model = _model(service)
    stats = RetainedSystemStatsPresentation(host=host, model=model, geometry=OverlayWidgetGeometry(0, 0, 520, 430))
    try:
        stats.activate(object())
        qt_app.processEvents()
        assert told == []
        host.set_startup_reveal_opacity(0.02)
        host.set_startup_reveal_opacity(1.0)
        assert told == [1]
    finally:
        stats.retire()
        host.retire_all() if hasattr(host, "retire_all") else None
        root.setParentItem(None)
        root.deleteLater()
        window.deleteLater()
        qt_app.processEvents()
