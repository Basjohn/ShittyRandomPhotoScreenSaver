from __future__ import annotations

from PySide6.QtCore import QRect

from rendering.custom_layout_session import (
    CustomLayoutKey,
    CustomLayoutSession,
    CustomLayoutSessionItem,
)


def _item(
    key: CustomLayoutKey,
    rect: QRect,
    *,
    enabled: bool = True,
    duplicate: bool = False,
) -> CustomLayoutSessionItem:
    return CustomLayoutSessionItem(
        source_key=key,
        model_identity=f"model:{key.widget_id}:{key.geometry_variant}",
        baseline_global_rect=rect,
        current_global_rect=rect,
        baseline_size_payload={"font_size": 48},
        current_size_payload={"font_size": 48},
        baseline_enabled=enabled,
        current_enabled=enabled,
        is_duplicate=duplicate,
    )


def test_clock_geometry_variants_keep_independent_exact_rects_without_drift():
    session = CustomLayoutSession()
    digital_key = CustomLayoutKey("clock", "display:a", "digital")
    analog_key = CustomLayoutKey("clock", "display:a", "analogue")
    digital_rect = QRect(80, 60, 360, 150)
    analog_rect = QRect(145, 85, 280, 280)
    session.add_item(_item(digital_key, digital_rect))
    session.add_item(_item(analog_key, analog_rect))

    for _ in range(20):
        assert session.item(digital_key).current_global_rect == digital_rect
        assert session.item(analog_key).current_global_rect == analog_rect

    assert analog_key.geometry_variant == "analog"
    assert session.item(digital_key).source_key != session.item(analog_key).source_key


def test_same_variant_is_independent_per_display_and_transfer_updates_current_key_only():
    session = CustomLayoutSession()
    source_key = CustomLayoutKey("clock", "display:a", "digital")
    other_key = CustomLayoutKey("clock", "display:b", "digital")
    source_rect = QRect(40, 50, 320, 140)
    other_rect = QRect(900, 70, 300, 130)
    source = _item(source_key, source_rect)
    other = _item(other_key, other_rect)
    session.add_item(source)
    session.add_item(other)

    transferred_rect = QRect(880, 120, 320, 140)
    source.set_current_display("display:b")
    source.current_global_rect = QRect(transferred_rect)

    assert source.source_key == source_key
    assert source.current_key == CustomLayoutKey("clock", "display:b", "digital")
    assert source.current_global_rect == transferred_rect
    assert other.current_global_rect == other_rect


def test_remove_action_marks_duplicate_removed_but_disables_ordinary_singleton():
    duplicate = _item(
        CustomLayoutKey("clock", "display:b", "digital"),
        QRect(900, 70, 300, 130),
        duplicate=True,
    )
    singleton = _item(
        CustomLayoutKey("weather", "display:a"),
        QRect(60, 80, 420, 220),
    )

    duplicate.apply_remove_action()
    singleton.apply_remove_action()

    assert duplicate.removed is True
    assert duplicate.current_enabled is True
    assert singleton.removed is False
    assert singleton.current_enabled is False


def test_duplicate_state_recomputes_so_final_survivor_x_is_ordinary_off():
    session = CustomLayoutSession()
    first = _item(
        CustomLayoutKey("clock", "display:a", "digital"),
        QRect(40, 50, 320, 140),
    )
    second = _item(
        CustomLayoutKey("clock", "display:b", "digital"),
        QRect(900, 70, 300, 130),
    )
    session.add_item(first)
    session.add_item(second)
    session.refresh_duplicate_state()

    assert first.is_duplicate is True
    assert second.is_duplicate is True
    first.apply_remove_action()
    session.refresh_duplicate_state()

    assert first.removed is True
    assert first.is_duplicate is False
    assert second.removed is False
    assert second.is_duplicate is False

    second.apply_remove_action()
    session.refresh_duplicate_state()
    assert second.removed is False
    assert second.current_enabled is False


def test_a_copy_held_outside_the_session_keeps_the_session_copy_a_duplicate():
    """Plan 1B.1: the expanded display's copy (outside an Edit beside it) still counts, so the X removes only the
    session copy, never the widget."""
    session = CustomLayoutSession()
    copy = _item(CustomLayoutKey("clock", "display:a", "digital"), QRect(40, 50, 320, 140))
    session.add_item(copy)
    session.refresh_duplicate_state()
    assert copy.is_duplicate is False
    session.hold_copies({copy.model_identity: 1})
    session.refresh_duplicate_state()
    assert copy.is_duplicate is True
    copy.apply_remove_action()
    assert copy.removed is True and copy.current_enabled is True


def test_has_changes_reports_every_value_cancel_would_restore():
    session = CustomLayoutSession()
    item = _item(CustomLayoutKey("weather", "display:a"), QRect(60, 80, 420, 220))
    session.add_item(item)
    assert not session.has_changes()
    for change in (
        lambda: item.set_geometry(QRect(90, 80, 420, 220)),
        lambda: setattr(item, "current_enabled", False),
        lambda: setattr(item, "removed", True),
        lambda: item.set_current_display("display:b", monitor_route="2"),
        lambda: setattr(item, "current_size_payload", {"font_size": 99}),
    ):
        change()
        assert session.has_changes()
        session.restore_baseline()
        assert not session.has_changes()


def test_cancel_restores_geometry_payload_display_enabled_and_removed_working_state():
    session = CustomLayoutSession()
    key = CustomLayoutKey("weather", "display:a")
    baseline_rect = QRect(60, 80, 420, 220)
    item = _item(key, baseline_rect)
    session.add_item(item)

    item.set_geometry(
        QRect(980, 120, 510, 280),
        size_payload={"font_size": 24, "icon_size": 42},
        resize_scale=1.25,
    )
    item.set_current_display("display:b")
    item.current_monitor_route = "2"
    item.current_enabled = False
    item.removed = True

    session.restore_baseline()

    assert item.current_key == key
    assert item.current_monitor_route == "ALL"
    assert item.current_global_rect == baseline_rect
    assert item.current_size_payload == {"font_size": 48}
    assert item.current_enabled is True
    assert item.resize_scale == 1.0
    assert item.removed is False


def test_viewport_extent_defaults_to_baseline_and_is_independent_of_scale():
    item = CustomLayoutSessionItem(
        source_key=CustomLayoutKey("spotify_visualizer", "display:a"),
        model_identity="spotify_visualizer",
        baseline_global_rect=QRect(200, 150, 630, 420),
        current_global_rect=QRect(200, 150, 630, 420),
        baseline_size_payload={"width": 630, "height": 420},
        current_size_payload={"width": 630, "height": 420},
        baseline_enabled=True,
        current_enabled=True,
        viewport_resize_capable=True,
        baseline_viewport_extent=(420.0, 280.0),
    )

    # Admission seeds current extent from baseline when not given explicitly.
    assert item.viewport_resize_capable is True
    assert item.baseline_viewport_extent == (420.0, 280.0)
    assert item.current_viewport_extent == (420.0, 280.0)

    # A uniform (wheel/corner) change touches scale only, never the extent.
    item.set_geometry(QRect(200, 150, 945, 630), resize_scale=1.5)
    assert item.resize_scale == 1.5
    assert item.current_viewport_extent == (420.0, 280.0)

    # An edge change touches the extent only, never the uniform scale.
    item.set_viewport_extent(630.0, 280.0)
    assert item.current_viewport_extent == (630.0, 280.0)
    assert item.resize_scale == 1.5


def test_cancel_restores_viewport_extent_and_scale_exactly():
    session = CustomLayoutSession()
    key = CustomLayoutKey("spotify_visualizer", "display:a")
    baseline_rect = QRect(200, 150, 630, 420)
    item = CustomLayoutSessionItem(
        source_key=key,
        model_identity="spotify_visualizer",
        baseline_global_rect=baseline_rect,
        current_global_rect=baseline_rect,
        baseline_size_payload={"width": 630, "height": 420},
        current_size_payload={"width": 630, "height": 420},
        baseline_enabled=True,
        current_enabled=True,
        viewport_resize_capable=True,
        baseline_viewport_extent=(420.0, 280.0),
    )
    session.add_item(item)

    item.set_geometry(
        QRect(200, 150, 1200, 630),
        size_payload={"width": 1200, "height": 630},
        resize_scale=1.5,
        viewport_extent=(560.0, 280.0),
    )
    assert item.current_viewport_extent == (560.0, 280.0)

    session.restore_baseline()

    assert item.current_viewport_extent == (420.0, 280.0)
    assert item.resize_scale == 1.0
    assert item.current_global_rect == baseline_rect


def test_normalize_viewport_extent_rejects_non_positive():
    import pytest

    from rendering.custom_layout_session import normalize_viewport_extent

    assert normalize_viewport_extent(None) is None
    assert normalize_viewport_extent((420, 280)) == (420.0, 280.0)
    with pytest.raises(ValueError):
        normalize_viewport_extent((0, 280))
    with pytest.raises(ValueError):
        normalize_viewport_extent((420, -1))


def test_session_copies_mutable_geometry_and_payload_inputs():
    rect = QRect(10, 20, 300, 120)
    payload = {"font_size": 48}
    item = CustomLayoutSessionItem(
        source_key=CustomLayoutKey("clock", "display:a", "digital"),
        model_identity="clock-model",
        baseline_global_rect=rect,
        current_global_rect=rect,
        baseline_size_payload=payload,
        current_size_payload=payload,
        baseline_enabled=True,
        current_enabled=True,
    )

    rect.moveTo(999, 999)
    payload["font_size"] = 12

    assert item.baseline_global_rect == QRect(10, 20, 300, 120)
    assert item.current_global_rect == QRect(10, 20, 300, 120)
    assert item.baseline_size_payload == {"font_size": 48}
    assert item.current_size_payload == {"font_size": 48}


def test_restore_authored_size_changes_only_shape_payload_and_resize_state() -> None:
    key = CustomLayoutKey("friend_pulse", "display:a")
    baseline = QRect(60, 80, 420, 220)
    item = CustomLayoutSessionItem(
        source_key=key,
        model_identity="friend_pulse",
        baseline_global_rect=baseline,
        current_global_rect=QRect(900, 120, 700, 420),
        baseline_size_payload={"font_size": 18},
        current_size_payload={"font_size": 31, "content_extent": [700, 420]},
        baseline_enabled=True,
        current_enabled=False,
        current_display_identity="display:b",
        source_monitor_route="ALL",
        current_monitor_route="2",
        resize_scale=1.7,
        removed=True,
        size_reset_capable=True,
        authored_reference_size=(420.0, 220.0),
        authored_size_payload={"font_size": 18},
        baseline_content_extent=(420.0, 220.0),
        current_content_extent=(700.0, 420.0),
    )
    original_baseline = QRect(item.baseline_global_rect)

    item.restore_authored_size(
        QRect(900, 120, 420, 220),
        size_payload={"font_size": 18},
        resize_scale=1.0,
    )

    assert item.current_global_rect == QRect(900, 120, 420, 220)
    assert item.current_size_payload == {"font_size": 18}
    assert item.resize_scale == 1.0
    assert item.current_content_extent is None
    assert item.current_display_identity == "display:b"
    assert item.current_monitor_route == "2"
    assert item.current_enabled is False
    assert item.removed is True
    assert item.baseline_global_rect == original_baseline


def test_parent_selection_is_transient_session_state_and_clears_with_item_retirement():
    session = CustomLayoutSession()
    first = _item(
        CustomLayoutKey("media", "display:a"),
        QRect(40, 50, 520, 210),
    )
    second = _item(
        CustomLayoutKey("friend_pulse", "display:b"),
        QRect(900, 80, 610, 334),
    )
    session.add_item(first)
    session.add_item(second)
    seen: list[str | None] = []
    session.subscribe_selection(
        lambda selected: seen.append(
            None if selected is None else selected.source_key.widget_id
        )
    )

    assert session.selected_item() is None
    assert session.select_item(first) is True
    assert session.selected_item() is first
    assert session.select_item(first) is False
    assert session.select_item(second) is True
    assert session.selected_item() is second

    # Selection is edit-session chrome state, not persistence. If the selected
    # parent leaves the working scene, selection retires immediately.
    second.current_enabled = False
    session.notify_item_changed(second)
    assert session.selected_item() is None
    assert seen == ["media", "friend_pulse", None]

    session.select_item(first)
    session.restore_baseline()
    assert session.selected_item() is None
