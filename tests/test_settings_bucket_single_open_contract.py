from __future__ import annotations

import ast
import json
from pathlib import Path

from PySide6.QtCore import QRectF, Qt
from PySide6.QtWidgets import QVBoxLayout, QWidget

from core.settings.default_settings import DEFAULT_SETTINGS
from core.settings.defaults import get_flat_defaults
from core.settings.structured_roots import (
    SPARSE_STRUCTURED_MAPPING_PATHS,
    merge_missing_structured_defaults,
)
from core.settings.ui_bucket_state import (
    flat_bucket_scope,
    normalize_single_open_bucket_states,
    normalize_widget_bucket_states,
    normalize_active_widget_bucket_path,
    normalize_active_visualizer_leaf_path,
    set_active_widget_bucket_path,
    set_single_open_bucket_state,
    sparse_open_bucket_states,
    visualizer_bucket_scope,
    widget_bucket_scope,
)

from ui.tabs.shared_styles import build_bucket_toggle, set_bucket_toggle_checked
from ui.widgets.control_shadow import apply_shadows_to_inputs

ROOT = Path(__file__).resolve().parents[1]


def _function_source(path: Path, function_name: str) -> str:
    source = path.read_text(encoding="utf-8")
    tree = ast.parse(source, filename=str(path))
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == function_name:
            return "\n".join(source.splitlines()[node.lineno - 1 : node.end_lineno])
    raise AssertionError(f"{function_name} not found in {path}")



def test_visualizer_ui_state_defaults_cover_all_registered_settings_surfaces() -> None:
    """Every lazily constructible Visualizer Settings surface has canonical UI state.

    The Settings body host is intentionally fail-loud when a bucket/state identity
    is absent. Keep the canonical maps in lock-step with descriptor capabilities
    and static builder bucket declarations so adding a technical-capable mode or
    bucket cannot turn a lazy page selection into a runtime KeyError.
    """
    ui = DEFAULT_SETTINGS["ui"]
    # The outer Advanced / Technical disclosures and the Technical leaves are retired (AC-23): no mode builds them.
    for retired in ("visualizer_adv_states", "visualizer_tech_states", "visualizer_tech_bucket_states"):
        assert retired not in ui

    # Builder bucket identities are static authored schema. Extract them from
    # the lazy builder source without importing QWidget/PySide code.
    builder_buckets: set[str] = set()
    for path in (ROOT / "ui" / "tabs" / "media").glob("*_builder.py"):
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            if not isinstance(node.func, ast.Name) or node.func.id != "build_collapsible_bucket":
                continue
            kwargs = {kw.arg: kw.value for kw in node.keywords if kw.arg}
            mode_node = kwargs.get("mode_key")
            bucket_node = kwargs.get("bucket_key")
            if (
                isinstance(mode_node, ast.Constant)
                and isinstance(mode_node.value, str)
                and isinstance(bucket_node, ast.Constant)
                and isinstance(bucket_node.value, str)
            ):
                builder_buckets.add(f"{mode_node.value}:{bucket_node.value}")

    assert builder_buckets <= set(ui["visualizer_bucket_states"])


def test_fresh_settings_collapsible_state_is_all_closed() -> None:
    ui = DEFAULT_SETTINGS["ui"]
    for state_map_name in (
        "gmail_bucket_states",
        "widget_bucket_states",
        "visualizer_bucket_states",
    ):
        states = ui[state_map_name]
        assert states
        assert not any(states.values()), f"ui.{state_map_name} must start fully collapsed"


def test_runtime_store_default_projection_omits_sparse_bucket_maps() -> None:
    # Canonical defaults keep the full all-false maps as schema identity, while
    # fresh/reset/SST-replace runtime persistence must encode all-closed as
    # absence. This prevents current writers from depending on legacy full-map
    # acceptance just after Reset or replace-import.
    canonical_ui = DEFAULT_SETTINGS["ui"]
    sparse_maps = (
        "gmail_bucket_states",
        "widget_bucket_states",
        "visualizer_bucket_states",
    )
    for state_map_name in sparse_maps:
        assert state_map_name in canonical_ui
    for profile in ("Screensaver", "Dashboard"):
        runtime_ui = get_flat_defaults(profile)["ui"]
        for state_map_name in sparse_maps:
            assert state_map_name not in runtime_ui


def test_full_map_bucket_profile_projects_to_current_sparse_state_idempotently() -> None:
    fixture = json.loads(
        (ROOT / "tests" / "fixtures" / "settings_bucket_state_full_map_profile.json").read_text(
            encoding="utf-8"
        )
    )
    ui = fixture["ui"]

    gmail_keys = tuple(DEFAULT_SETTINGS["ui"]["gmail_bucket_states"])
    gmail = normalize_single_open_bucket_states(
        gmail_keys,
        ui["gmail_bucket_states"],
        scope_for_key=flat_bucket_scope,
    )
    assert sparse_open_bucket_states(gmail) == {"layout": True}

    widget_keys = tuple(DEFAULT_SETTINGS["ui"]["widget_bucket_states"])
    widgets = normalize_active_widget_bucket_path(widget_keys, ui["widget_bucket_states"], "steam")
    widget_sparse = sparse_open_bucket_states(widgets)
    # Only the currently selected Steam editing path survives legacy migration.
    # A saved Reddit/Media bucket is an INACTIVE pill, not another valid open.
    assert widget_sparse == {
        "steam:achievement_pulse": True,
        "steam:achievement_pulse_appearance": True,
    }
    assert "reddit:shared_layout" not in widget_sparse
    assert "media:controls" not in widget_sparse
    assert "retired:ghost" not in widget_sparse

    # Current sparse output is a fixed point. A second load cannot resurrect
    # false members, stale keys, or a second open bucket in one scope.
    widgets_second = normalize_active_widget_bucket_path(widget_keys, widget_sparse, "steam")
    assert sparse_open_bucket_states(widgets_second) == widget_sparse

    # The fixture's retired Technical leaf map is accepted at input and contributes nothing: only canonical Custom
    # leaves survive, and the result is a fixed point.
    custom_keys = tuple(DEFAULT_SETTINGS["ui"]["visualizer_bucket_states"])
    combined_raw = dict(ui["visualizer_bucket_states"])
    combined_raw.update(ui["visualizer_tech_bucket_states"])
    combined = normalize_single_open_bucket_states(
        custom_keys,
        combined_raw,
        scope_for_key=visualizer_bucket_scope,
    )
    assert not any(key.endswith((":agc", ":transient")) for key in sparse_open_bucket_states(combined))
    again = normalize_single_open_bucket_states(
        custom_keys, sparse_open_bucket_states(combined), scope_for_key=visualizer_bucket_scope)
    assert sparse_open_bucket_states(again) == sparse_open_bucket_states(combined)


def test_legacy_full_widget_map_normalizes_to_one_open_per_local_scope() -> None:
    canonical = (
        "reddit:reddit1",
        "reddit:secondary",
        "steam:achievement_pulse",
        "steam:abandonment_issues",
        "steam:achievement_pulse_layout",
        "steam:achievement_pulse_appearance",
    )
    raw = {
        "reddit:reddit1": True,
        "reddit:secondary": True,
        "steam:achievement_pulse": True,
        "steam:abandonment_issues": True,
        "steam:achievement_pulse_layout": True,
        "steam:achievement_pulse_appearance": True,
    }
    states = normalize_active_widget_bucket_path(canonical, raw, "steam")

    assert not states["reddit:reddit1"]
    assert not states["reddit:secondary"]
    assert states["steam:achievement_pulse"] is True
    assert states["steam:abandonment_issues"] is False
    # The remembered nested child keeps its actual root, never an orphan.
    assert states["steam:achievement_pulse_layout"] is False
    assert states["steam:achievement_pulse_appearance"] is True


def test_widget_state_persists_only_one_active_editing_path() -> None:
    canonical = (
        "media:appearance", "media:controls", "steam:achievement_pulse",
        "steam:achievement_pulse_layout", "steam:achievement_pulse_appearance",
    )
    states = {key: False for key in canonical}
    states = set_active_widget_bucket_path(states, "media:appearance", True)
    states = set_active_widget_bucket_path(states, "media:controls", True)
    states = set_active_widget_bucket_path(states, "steam:achievement_pulse", True)
    states = set_active_widget_bucket_path(states, "steam:achievement_pulse_layout", True)
    assert sparse_open_bucket_states(states) == {
        "steam:achievement_pulse": True, "steam:achievement_pulse_layout": True,
    }
    # Closing an ancestor synchronously retires its previously hidden child.
    states = set_active_widget_bucket_path(states, "steam:achievement_pulse", False)
    assert sparse_open_bucket_states(states) == {}


def test_flat_and_visualizer_scopes_replace_previous_open_bucket() -> None:
    gmail = {"backend": False, "layout": False, "appearance": False}
    gmail = set_single_open_bucket_state(gmail, "backend", True, scope_for_key=flat_bucket_scope)
    gmail = set_single_open_bucket_state(gmail, "layout", True, scope_for_key=flat_bucket_scope)
    assert sparse_open_bucket_states(gmail) == {"layout": True}

    visualizer = {
        "spectrum:appearance": False,
        "spectrum:shape": False,
        "bubble:appearance": False,
    }
    visualizer = set_single_open_bucket_state(
        visualizer,
        "spectrum:appearance",
        True,
        scope_for_key=visualizer_bucket_scope,
    )
    visualizer = set_single_open_bucket_state(
        visualizer,
        "spectrum:shape",
        True,
        scope_for_key=visualizer_bucket_scope,
    )
    visualizer = set_single_open_bucket_state(
        visualizer,
        "bubble:appearance",
        True,
        scope_for_key=visualizer_bucket_scope,
    )
    assert sparse_open_bucket_states(visualizer) == {
        "spectrum:shape": True,
        "bubble:appearance": True,
    }
    # The real persisted projection additionally excludes inactive modes.
    custom = normalize_active_visualizer_leaf_path(visualizer, visualizer, "bubble")
    assert sparse_open_bucket_states(custom) == {"bubble:appearance": True}


def test_shared_rainbow_and_bar_appearance_have_no_disclosure_schema() -> None:
    """The page-level families are spec entries held in a value cache (AC-21): no bucket is built for them."""
    keys = set(DEFAULT_SETTINGS["ui"]["visualizer_bucket_states"])
    assert not any(key.endswith((":rainbow", ":bar_appearance")) for key in keys)


def test_structured_default_merge_does_not_materialize_sparse_bucket_maps() -> None:
    defaults = {
        "last_tab_key": "themes",
        "widget_bucket_states": {"media:appearance": False, "media:controls": False},
        "gmail_bucket_states": {"layout": False, "appearance": False},
        "visualizer_bucket_states": {"spectrum:shape": False},
        "other_nested": {"enabled": True},
    }

    fresh, changed = merge_missing_structured_defaults({}, defaults, path=("ui",))
    assert changed is True
    assert fresh == {
        "last_tab_key": "themes",
        "other_nested": {"enabled": True},
    }

    existing = {
        "widget_bucket_states": {"media:controls": True},
        "other_nested": {},
    }
    merged, changed = merge_missing_structured_defaults(existing, defaults, path=("ui",))
    assert changed is True
    assert merged["widget_bucket_states"] == {"media:controls": True}
    assert merged["other_nested"] == {"enabled": True}
    assert "gmail_bucket_states" not in merged
    assert "visualizer_bucket_states" not in merged

    assert SPARSE_STRUCTURED_MAPPING_PATHS == frozenset(
        {
            ("ui", "gmail_bucket_states"),
            ("ui", "visualizer_bucket_states"),
            ("ui", "widget_bucket_states"),
        }
    )

def _cast(toggle):
    """How far down and right its shadow reaches: an open bucket's is deeper than a closed one's."""
    effect = toggle.graphicsEffect()
    return effect.boundingRectFor(QRectF(0, 0, 100, 30)).getCoords(), effect._color.alpha()


def test_a_bucket_opened_or_closed_by_another_is_shown_so_at_once(qt_app) -> None:
    """No event loop in between, no ``toggled`` for what it stores, and the shadow of the state it is in."""
    host = QWidget()
    layout = QVBoxLayout(host)
    told = []
    first, first_body, _ = build_bucket_toggle(layout, "First", on_toggle=lambda on: told.append(("first", on)))
    second, second_body, _ = build_bucket_toggle(layout, "Second", on_toggle=lambda on: told.append(("second", on)))
    apply_shadows_to_inputs(host)
    closed = _cast(first)
    first.click()
    opened = _cast(first)
    assert opened != closed and _cast(second) == closed

    second.click()                                              # closes its peer
    assert (first.isChecked(), first_body.isHidden(), first.arrowType()) == (False, True, Qt.ArrowType.RightArrow)
    assert _cast(first) == closed and _cast(second) == opened
    assert told == [("first", True), ("second", True)]

    set_bucket_toggle_checked(first, True)                      # as a restored page opens one
    assert not first_body.isHidden() and second_body.isHidden()
    assert _cast(first) == opened and _cast(second) == closed
    assert told == [("first", True), ("second", True)]


def test_widget_bucket_finalization_has_one_shared_owner() -> None:
    shared = (ROOT / "ui" / "tabs" / "shared_styles.py").read_text(encoding="utf-8")
    assert "def finalize_bucket_body(" in shared

    widget_modules = (
        "widgets_tab_defaults.py",
        "widgets_tab_clock.py",
        "widgets_tab_media.py",
        "widgets_tab_weather.py",
        "widgets_tab_reddit.py",
        "widgets_tab_gmail.py",
        "widgets_tab_steam.py",
    )
    for name in widget_modules:
        source = (ROOT / "ui" / "tabs" / name).read_text(encoding="utf-8")
        assert "def _finalize_bucket_body(" not in source
        assert "finalize_bucket_body as _finalize_bucket_body" in source


def test_bucket_policy_has_no_retired_explicit_lazy_visualizer_mode_list() -> None:
    media = (ROOT / "ui" / "tabs" / "widgets_tab_media.py").read_text(encoding="utf-8")
    # SOURCE-ORACLE INVARIANT: lazy mode membership is registry/capability owned,
    # never a second hand-maintained list in the Settings host.
    assert "_LAZY_VISUALIZER_MODES" not in media

def test_deferred_bucket_builders_have_explicit_finalization_paths() -> None:
    # Deferred bodies prevent startup flashes while their controls are populated.
    # Every builder using that mode must explicitly finalize visibility afterwards.
    widget_modules = (
        "widgets_tab_defaults.py",
        "widgets_tab_clock.py",
        "widgets_tab_media.py",
        "widgets_tab_weather.py",
        "widgets_tab_reddit.py",
        "widgets_tab_gmail.py",
        "widgets_tab_steam.py",
    )
    for name in widget_modules:
        source = (ROOT / "ui" / "tabs" / name).read_text(encoding="utf-8")
        assert "defer_initial_visibility=True" in source
        assert "_finalize_bucket_body(" in source


def test_explicit_non_bucket_surfaces_stay_outside_collapsible_contract() -> None:
    about = (ROOT / "ui" / "settings_about_tab.py").read_text(encoding="utf-8")
    visualizers = (ROOT / "ui" / "tabs" / "visualizers_tab.py").read_text(
        encoding="utf-8"
    )

    assert "build_bucket_toggle(" not in about
    assert "build_collapsible_bucket(" not in about

    setup_start = visualizers.index('QGroupBox("Setup")')
    setup_end = visualizers.index("def _build_mode_page", setup_start)
    setup_source = visualizers[setup_start:setup_end]
    assert "build_bucket_toggle(" not in setup_source
    assert "build_collapsible_bucket(" not in setup_source



def test_shared_bucket_builder_does_not_expose_unparented_widgets() -> None:
    """Qt-free guard for the Settings startup transient-window regression."""
    source = _function_source(ROOT / "ui" / "tabs" / "shared_styles.py", "build_bucket_toggle")
    assert "body.hide()" in source
    assert source.index("host_layout.addWidget(body)") < source.index("body.show()")
    assert "body.parentWidget() is not None" in source
