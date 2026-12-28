"""The canonical defaults projected in memory (no generated defaults files exist)."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Mapping

import pytest

from core.settings.defaults import DASHBOARD_PROFILE, NORMAL_PROFILE
from core.settings.default_profile_overrides import PROFILE_DEFAULT_OVERRIDES
from core.settings.defaults_snapshot_builder import (
    build_sst_defaults_document,
    build_sst_defaults_snapshot,
)
from tools.defaults_foundry_core import walk_private_paths


def _flatten_leaves(value: Mapping[str, Any], prefix: str = "") -> dict[str, Any]:
    leaves: dict[str, Any] = {}
    for key, child in value.items():
        path = f"{prefix}.{key}" if prefix else str(key)
        if isinstance(child, Mapping):
            leaves.update(_flatten_leaves(child, path))
        else:
            leaves[path] = child
    return leaves


_SPARSE_RUNTIME_BUCKET_KEYS = (
    "gmail_bucket_states",
    "widget_bucket_states",
    "visualizer_bucket_states",
)


def _normalize_runtime_representations(snapshot: Mapping[str, Any]) -> dict[str, Any]:
    normalized = json.loads(json.dumps(snapshot))
    ui = normalized.get("ui")
    if isinstance(ui, dict):
        for key in _SPARSE_RUNTIME_BUCKET_KEYS:
            bucket = ui.get(key)
            if isinstance(bucket, dict) and not any(bool(value) for value in bucket.values()):
                ui.pop(key, None)
    # Nonstructured empty mappings have no flat default-store leaves. SST
    # import explicitly materializes this map; preserve every nonempty binding.
    normalized.get("display", {}).setdefault("monitor_bindings", {})
    return normalized


_PROFILES = (NORMAL_PROFILE, DASHBOARD_PROFILE)


def _load_outputs() -> dict[str, dict[str, Any]]:
    """Every profile's SST defaults document, built from the canonical source."""
    return {profile: build_sst_defaults_document(profile) for profile in _PROFILES}


def test_sst_projection_is_deterministic_and_profile_canonical() -> None:
    first = _load_outputs()
    second = _load_outputs()
    for application in _PROFILES:
        assert json.dumps(first[application], sort_keys=True) == json.dumps(second[application], sort_keys=True)
        payload = first[application]
        assert payload["application"] == application
        assert payload["profile"] == application
        assert "migrated_at" not in payload["metadata"]
        assert "last_migration_completed" not in payload["metadata"]
        assert payload["snapshot"] == build_sst_defaults_snapshot(application)
        assert "latitude" not in payload["snapshot"]["widgets"]["weather"]
        assert "longitude" not in payload["snapshot"]["widgets"]["weather"]
        assert not walk_private_paths(payload["snapshot"])


def test_dashboard_sst_delta_is_exactly_the_canonical_profile_override() -> None:
    generated = _load_outputs()
    normal = _flatten_leaves(generated[NORMAL_PROFILE]["snapshot"])
    mc = _flatten_leaves(generated[DASHBOARD_PROFILE]["snapshot"])
    actual_delta = {
        key for key in normal.keys() | mc.keys() if normal.get(key) != mc.get(key)
    }
    override_delta = set(
        _flatten_leaves(PROFILE_DEFAULT_OVERRIDES[DASHBOARD_PROFILE])
    )

    assert actual_delta == override_delta


def test_sst_projection_never_opens_or_rewrites_installed_settings(
    tmp_path,
    monkeypatch,
) -> None:
    from core.settings.settings_manager import SettingsManager

    installed_settings = tmp_path / "installed" / "settings_v2.json"
    installed_settings.parent.mkdir(parents=True)
    sentinel = b'{"installed": "must remain untouched"}\n'
    installed_settings.write_bytes(sentinel)

    def _forbid_manager_construction(*_args, **_kwargs):
        raise AssertionError("canonical SST generation must not construct SettingsManager")

    monkeypatch.setattr(SettingsManager, "__init__", _forbid_manager_construction)
    _load_outputs()

    assert installed_settings.read_bytes() == sentinel


@pytest.mark.parametrize("application", [NORMAL_PROFILE, DASHBOARD_PROFILE])
@pytest.mark.parametrize("selection", [None, [2]], ids=["canonical", "numbered"])
def test_sst_projection_import_matches_fresh_profile_reset(
    application: str,
    selection,
    tmp_path,
    monkeypatch,
) -> None:
    from core.settings.settings_manager import SettingsManager
    from core.settings.display_selection import SELECTION_KEY, BINDINGS_KEY, selection_bindings, resolve_monitor_numbers
    from core.settings import monitor_routes

    screens = ("serial:TEST_A", "serial:TEST_B")
    monkeypatch.setattr(monitor_routes, "current_screen_identities", lambda: screens)

    monkeypatch.setattr(
        SettingsManager,
        "_run_initial_migration",
        lambda *_args, **_kwargs: None,
    )
    generated = _load_outputs()[application]
    if selection is not None:
        generated["snapshot"]["display"]["show_on_monitors"] = selection
    generated_path = tmp_path / f"{application}.sst"
    generated_path.write_text(
        json.dumps(generated, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )

    reference = SettingsManager(
        organization="SSTParityReference",
        application=application,
        storage_base_dir=tmp_path / "reference",
    )
    reference.reset_to_defaults()
    if selection is not None:
        reference.set(SELECTION_KEY, selection)
    reference_export = tmp_path / f"{application}-reference.sst"
    assert reference.export_to_sst(str(reference_export)) is True

    imported = SettingsManager(
        organization="SSTParityImported",
        application=application,
        storage_base_dir=tmp_path / "imported",
    )
    # Canonical default artifacts use the normal overlay import path. Replace
    # mode intentionally omits retired display keys guarded by sst_io.
    assert imported.import_from_sst(str(generated_path), merge=True) is True
    imported_export = tmp_path / f"{application}-imported.sst"
    assert imported.export_to_sst(str(imported_export)) is True

    reference_snapshot = json.loads(reference_export.read_text(encoding="utf-8"))["snapshot"]
    imported_snapshot = json.loads(imported_export.read_text(encoding="utf-8"))["snapshot"]
    expected_bindings = selection_bindings(generated["snapshot"]["display"]["show_on_monitors"], {}, screens)
    assert imported.get(BINDINGS_KEY, {}) == reference.get(BINDINGS_KEY, {}) == expected_bindings
    assert resolve_monitor_numbers(imported, screens) == resolve_monitor_numbers(reference, screens)
    if selection is not None:
        assert expected_bindings == {"2": screens[1]}

    # Generated SST/default artifacts intentionally keep a schema-complete set
    # of all-false bucket identities, while fresh/reset live persistence uses
    # the canonical sparse representation for "everything closed".  Compare
    # after normalizing sparse buckets and the proven empty-binding-map seam;
    # every other setting, including nonempty physical bindings, stays exact.
    generated_ui = generated["snapshot"]["ui"]
    for key in _SPARSE_RUNTIME_BUCKET_KEYS:
        assert key in generated_ui
        assert not any(bool(value) for value in generated_ui[key].values())
    assert _normalize_runtime_representations(imported_snapshot) == (
        _normalize_runtime_representations(reference_snapshot)
    )


def test_defaults_check_rejects_private_credential_fields(monkeypatch) -> None:
    """The build/editor check fails if a credential-shaped key enters the defaults."""
    from core.settings import defaults_snapshot_builder as builder
    from tools import check_defaults_authority

    original_builder = builder.build_sst_defaults_snapshot

    def _defaults_with_secret(application: str) -> dict[str, Any]:
        snapshot = original_builder(application)
        snapshot["widgets"]["steam"]["api_key"] = "must-not-export"
        return snapshot

    assert check_defaults_authority.private_field_issues() == []
    monkeypatch.setattr(builder, "build_sst_defaults_snapshot", _defaults_with_secret)
    issues = check_defaults_authority.private_field_issues()
    assert len(issues) == 2 and all("private/credential fields" in issue for issue in issues)


def test_retired_derived_defaults_copies_stay_retired() -> None:
    """Nothing regenerates checked-in copies; the audit rejects any that reappear."""
    from core.settings.defaults_authority_audit import _RETIRED_DERIVED_DEFAULT_ARTIFACTS, audit_defaults_authority
    root = Path(__file__).resolve().parents[1]
    for relative in _RETIRED_DERIVED_DEFAULT_ARTIFACTS:
        assert not (root / relative).exists(), relative
    assert not [issue for issue in audit_defaults_authority(root) if "retired derived" in issue.render()]
