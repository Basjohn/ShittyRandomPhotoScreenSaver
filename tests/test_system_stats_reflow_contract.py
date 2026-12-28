from __future__ import annotations

from core.settings.widget_settings import SYSTEM_STATS
from core.settings.defaults_snapshot_builder import build_defaults_snapshot

import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def _text(path: str) -> str:
    return (ROOT / path).read_text(encoding="utf-8")


def test_system_stats_defaults_and_settings_expose_metric_selection() -> None:
    defaults = build_defaults_snapshot()["widgets"]["system_stats"]
    assert {
        "show_cpu": True,
        "show_memory": True,
        "show_uptime": True,
        "show_network": True,
        "show_gpu": True,
    }.items() <= defaults.items()
    metrics = {"show_cpu", "show_memory", "show_uptime", "show_network", "show_gpu"}
    assert metrics <= {control.key for control in SYSTEM_STATS.page_controls}


def test_system_stats_uses_shared_content_extent_reflow_contract() -> None:
    descriptors = _text("rendering/widget_descriptors.py")
    start = descriptors.index('widget_id="system_stats"')
    block = descriptors[start:descriptors.index('WidgetRuntimeDescriptor(', start + 20)]
    assert 'content_extent_axes=("horizontal", "vertical")' in block
    assert 'content_extent_minimum_size=(440, 190)' in block

    model = _text("rendering/quick/widgets/system_stats.py")
    assert "LEAST_ROWS_HEIGHT = 190" in model
    assert "least = LEAST_ROWS_HEIGHT if self.enabled_metric_count or self.gpuPlaceKept else 1" in model
    assert "resolved_height = max(least, min(3000, resolved_height))" in model
    assert "def set_content_extent(" in model
    assert "class RetainedSystemStatsPresentation(RetainedCard[SystemStatsPresentationModel])" in model

    qml = _text("rendering/quick/qml/SystemStatsPresentation.qml")
    assert "visibleMetricCount" in qml
    assert "metricPanelHeight" in qml
    assert "Math.max(statsRoot.rowsHeight, statsRoot.cardHeight)" in qml
    assert "rowsHeight: lowered(systemStatsModel.baseAuthoredHeight + systemStatsModel.extraRowHeight" in qml
    # Reuse the canonical shared content-root transform, never guess gesture
    # type from asynchronous outer/logical width and height snapshots.
    assert "uniformScaleTransform: true" in qml
    assert "Math.abs(width - systemStatsModel.authoredWidth) > 0.5" not in qml
    assert "contentExtentChanged = Signal()" in model
    assert "@Property(float, notify=contentExtentChanged)" in model
    row = _text("rendering/quick/qml/SystemStatsRow.qml")
    assert "component MetricPanel: SystemStatsRow" in qml and "valueLaneWidth" in row
    assert "systemStatsModel.rowOrder" in qml
    assert "border.color: systemStatsModel.headerBorderColor" in row


def test_widgets_nav_pills_reserve_full_label_width() -> None:
    widgets_tab = _text("ui/tabs/widgets_tab.py")
    assert "horizontalAdvance(descriptor.button_label)" in widgets_tab
    assert "button.setMinimumWidth(max(70, label_width + 40))" in widgets_tab


@pytest.mark.parametrize("metric", ("cpu", "memory", "uptime", "network", "gpu"))
def test_a_metric_that_is_off_is_not_read(metric) -> None:
    """Each switch steers its own reading: with one on, that one is read and no other."""
    from rendering.widget_runtime_services import get_runtime_service_spec

    metrics = ("cpu", "memory", "uptime", "network", "gpu")
    service = get_runtime_service_spec("system_stats").build("system_stats", {"system_stats": {
        **{f"show_{name}": name == metric for name in metrics}, "sample_interval_seconds": 25}})
    assert service._sample_interval_ms == 25_000
    source = service._source_factory()
    try:
        assert [name for name in metrics if getattr(source, f"_sample_{name}")] == [metric]
        sample = source.sample()
        read = {"cpu": sample.cpu_status, "memory": sample.ram_status, "uptime": sample.uptime_status,
                "network": sample.network_status, "gpu": sample.gpu_status}
        assert {name for name, status in read.items() if status != "disabled"} == {metric}
    finally:
        source.close()


def test_system_stats_metrics_are_one_editable_stack_with_authored_flipped_children() -> None:
    """No ghost targets, per-metric handles, timer or alternate geometry authority."""
    qml = _text("rendering/quick/qml/SystemStatsPresentation.qml")
    descriptor = _text("rendering/widget_descriptors.py")
    stats = descriptor.split('widget_id="system_stats"', 1)[1].split(
        'WidgetRuntimeDescriptor(', 1
    )[0]
    assert stats.count('freeform_layout_block_child_role(') == 2
    for id_ in ("header", "header_separator", "metric_panels"):
        assert f'"roleId": "{id_}"' in qml
    for id_ in ("metric_accents", "metric_labels", "metric_details",
                "metric_values", "metric_tracks"):
        assert f'"roleId": "{id_}"' not in qml
        assert f'"{id_}",' not in stats
        for helper in ("childOffsetX", "childOffsetY", "childWidthScale",
                       "childHeightScale", "childAlignment"):
            assert f'{helper}("{id_}")' not in qml
    assert qml.count('objectName: "systemStatsCustomMetricPanelRoleTarget"') == 1
    assert 'metricGap: canonicalMetricGap * childHeightScale("metric_panels")' in qml
    assert "visibleMetricCount * metricPanelHeight" in qml
    assert "visibleMetricCount - 1) * metricGap" in qml
    assert "paintedMetricCount" in qml
    assert "metricPaintBottom" in qml
    # The shared OverlayCard puts family children inside its padded content.
    # Root-space paint bounds must be translated into content-local bounds
    # before panel admission and the single group Edit target are evaluated.
    assert "metricContentPaintBottom" in qml
    assert "metricPaintBottom - statsRoot.cardPadding" in qml
    assert "bottom > metricContentPaintBottom + 0.01" in qml
    assert "authoredMetricStackHeight, metricContentPaintBottom - representativePanelY" in qml
    assert "height: statsRoot.visibleMetricStackHeight" in qml
    # The row is one file.
    row = _text("rendering/quick/qml/SystemStatsRow.qml")
    assert row.count("function metricRoleX(roleId, panelWidth, roleWidth)") == 1 and "metricRoleX" not in qml
    # Every real metric still shares the same QML flip rails, with no extra
    # delegate for its label, value, accent, detail or track.
    for id_ in ("metric_labels", "metric_details", "metric_values", "metric_tracks"):
        assert row.count(f'panel.metricRoleX("{id_}", panel.width, width)') == 1
    # The tile has no accent bar at its left edge: the accent colours the label and the track only.
    assert "metric_accents" not in qml + row
    assert 'objectPrefix + "Accent"' not in qml + row
    for forbidden in ("Timer {", "Connections {", "Qt.callLater", "SettingsManager"):
        assert forbidden not in qml + row, forbidden
