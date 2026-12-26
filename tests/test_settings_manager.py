"""Integration tests for the JSON-backed SettingsManager."""

from __future__ import annotations

from copy import deepcopy
import threading
import time
import uuid
import json
from pathlib import Path

import pytest

from core.settings.settings_manager import SettingsManager
from core.settings.default_contract import DASHBOARD_PROFILE, require_canonical_default
from core.settings.visualizer_migrations import migrate_visualizer_custom_cache
from core.settings.stored_values import thaw
from core.settings.visualizer_presets import (
    normalize_visualizer_custom_snapshot_cache,
)


def _make_manager(tmp_path: Path, *, base_dir: Path | None = None) -> SettingsManager:
    """Create a SettingsManager that stores JSON under a temp directory."""
    storage_base = base_dir or (tmp_path / uuid.uuid4().hex)
    return SettingsManager(
        organization="TestOrg",
        application=f"TestApp_{uuid.uuid4().hex}",
        storage_base_dir=storage_base,
    )


class TestSettingsManagerBasics:
    def test_init_creates_instance(self, tmp_path: Path) -> None:
        manager = _make_manager(tmp_path)
        assert manager is not None

    def test_get_returns_default_for_missing_key(self, tmp_path: Path) -> None:
        manager = _make_manager(tmp_path)
        assert manager.get("nonexistent.key", "default_value") == "default_value"

    def test_set_and_get_string(self, tmp_path: Path) -> None:
        manager = _make_manager(tmp_path)
        manager.set("test.key", "test_value")
        assert manager.get("test.key") == "test_value"

    def test_set_and_get_integer(self, tmp_path: Path) -> None:
        manager = _make_manager(tmp_path)
        manager.set("test.number", 42)
        assert manager.get("test.number") == 42

    def test_set_and_get_boolean(self, tmp_path: Path) -> None:
        manager = _make_manager(tmp_path)
        manager.set("test.flag", True)
        assert manager.get("test.flag") is True

    def test_set_and_get_dict(self, tmp_path: Path) -> None:
        manager = _make_manager(tmp_path)
        payload = {"nested": {"key": "value"}, "list": [1, 2, 3]}
        manager.set("test.config", payload)
        assert manager.get("test.config") == payload

    def test_save_and_reload_from_disk(self, tmp_path: Path) -> None:
        storage_root = tmp_path / "settings"
        app_name = f"TestApp_{uuid.uuid4().hex}"
        manager = SettingsManager(
            organization="TestOrg",
            application=app_name,
            storage_base_dir=storage_root,
        )
        manager.set("persist.key", "value123")
        manager.save()

        # New manager pointing at same storage with same app name should see persisted value
        reloaded = SettingsManager(
            organization="TestOrg",
            application=app_name,
            storage_base_dir=storage_root,
        )
        assert reloaded.get("persist.key") == "value123"

    def test_system_stats_family_admission_migrates_once_and_then_respects_user_choice(
        self,
        tmp_path: Path,
    ) -> None:
        storage_root = tmp_path / "settings"
        app_name = f"TestApp_{uuid.uuid4().hex}"
        manager = SettingsManager(
            organization="TestOrg",
            application=app_name,
            storage_base_dir=storage_root,
        )

        # Recreate a profile written by the hidden-preview release: the family
        # activation was persisted false even though no UI could expose it.
        widgets = manager.get_widgets_map()
        widgets["family_activation"]["system_stats"] = False
        widgets["system_stats"]["enabled"] = False
        manager.set_widgets_map(widgets)
        manager._settings.update_metadata(widget_capability_schema_version=0)
        manager.save()

        admitted = SettingsManager(
            organization="TestOrg",
            application=app_name,
            storage_base_dir=storage_root,
        )
        admitted_widgets = admitted.get_widgets_map()
        assert admitted_widgets["family_activation"]["system_stats"] is True
        assert admitted_widgets["system_stats"]["enabled"] is False
        assert (
            admitted._settings.metadata().get("widget_capability_schema_version")
            == SettingsManager._WIDGET_CAPABILITY_SCHEMA_VERSION
        )

        # Once public, a deliberate Setup deactivation is ordinary user state
        # and must survive future construction.
        admitted_widgets["family_activation"]["system_stats"] = False
        admitted.set_widgets_map(admitted_widgets)
        admitted.save()
        reloaded = SettingsManager(
            organization="TestOrg",
            application=app_name,
            storage_base_dir=storage_root,
        )
        assert (
            reloaded.get_widgets_map()["family_activation"]["system_stats"]
            is False
        )

    def test_widgets_map_persists_visualizer_custom_position_and_monitor(self, tmp_path: Path) -> None:
        storage_root = tmp_path / "settings"
        app_name = f"TestApp_{uuid.uuid4().hex}"
        manager = SettingsManager(
            organization="TestOrg",
            application=app_name,
            storage_base_dir=storage_root,
        )
        widgets = manager.get_widgets_map()
        widgets["media"] = {"enabled": True, "position": "Custom", "monitor": "2"}
        widgets["spotify_visualizer"] = {
            "enabled": True,
            "position": "Custom",
            "monitor": "1",
            "mode": "bubble",
        }
        manager.set_widgets_map(widgets)
        manager.save()

        reloaded = SettingsManager(
            organization="TestOrg",
            application=app_name,
            storage_base_dir=storage_root,
        )
        persisted = reloaded.get_widgets_map()["spotify_visualizer"]
        assert persisted["position"] == "Custom"
        assert persisted["monitor"] == "1"


class TestSettingsManagerTypeConversion:
    def test_to_bool_true_values(self) -> None:
        assert SettingsManager.to_bool(True, False) is True
        assert SettingsManager.to_bool("true", False) is True
        assert SettingsManager.to_bool("1", False) is True
        assert SettingsManager.to_bool("yes", False) is True
        assert SettingsManager.to_bool(1, False) is True

    def test_to_bool_false_values(self) -> None:
        assert SettingsManager.to_bool(False, True) is False
        assert SettingsManager.to_bool("false", True) is False
        assert SettingsManager.to_bool("0", True) is False
        assert SettingsManager.to_bool("no", True) is False
        assert SettingsManager.to_bool(0, True) is False

    def test_to_bool_default_on_none(self) -> None:
        assert SettingsManager.to_bool(None, True) is True
        assert SettingsManager.to_bool(None, False) is False

    def test_to_bool_default_on_invalid(self) -> None:
        assert SettingsManager.to_bool("invalid", True) is True
        assert SettingsManager.to_bool("invalid", False) is False

    def test_to_bool_with_float_values(self) -> None:
        assert SettingsManager.to_bool(1.0, False) is True
        assert SettingsManager.to_bool(0.0, True) is False


class TestSettingsManagerNestedKeys:
    def test_get_nested_key(self, tmp_path: Path) -> None:
        manager = _make_manager(tmp_path)
        manager.set("widgets", {"clock": {"enabled": True}})
        widgets = manager.get("widgets")
        assert widgets["clock"]["enabled"] is True

    def test_set_nested_key(self, tmp_path: Path) -> None:
        manager = _make_manager(tmp_path)
        config = {
            "clock": {"enabled": True},
            "weather": {"enabled": False},
        }
        manager.set("widgets", config)
        result = manager.get("widgets")
        assert result["clock"]["enabled"] is True
        assert result["weather"]["enabled"] is False


class TestSettingsManagerCacheInvalidation:
    def test_set_widgets_root_normalizes_visualizer_section_and_marks_schema_current(
        self,
        tmp_path: Path,
    ) -> None:
        manager = _make_manager(tmp_path)
        manager._settings.update_metadata(visualizer_schema_version=0)

        manager.set(
            "widgets",
            {
                "spotify_visualizer": {
                    "enabled": True,
                    "mode": "bubble",
                    "monitor": "ALL",
                }
            },
        )

        visualizer = manager.get("widgets")["spotify_visualizer"]
        assert visualizer["position"] == require_canonical_default(
            "widgets.spotify_visualizer.position"
        )
        assert "bubble_input_gain" in visualizer
        assert (
            manager._settings.metadata().get("visualizer_schema_version")
            == SettingsManager._VISUALIZER_SCHEMA_VERSION
        )

    def test_set_widgets_root_invalidates_dotted_cache(self, tmp_path: Path) -> None:
        manager = _make_manager(tmp_path)
        manager.set("widgets", {"clock": {"enabled": True}})
        assert manager.get("widgets.clock.enabled") is True

        widgets = thaw(manager.get("widgets"))
        widgets["clock"]["enabled"] = False
        manager.set("widgets", widgets)

        assert manager.get("widgets.clock.enabled") is False

    def test_silent_set_widgets_map_invalidates_cache_without_emitting(self, tmp_path: Path) -> None:
        manager = _make_manager(tmp_path)
        manager.set_widgets_map({"clock": {"enabled": True}})
        assert manager.get("widgets.clock.enabled") is True

        received: list[tuple[str, object]] = []
        manager.settings_changed.connect(lambda k, v: received.append((k, v)))

        manager.set_widgets_map({"clock": {"enabled": False}}, emit_change=False)

        assert manager.get("widgets.clock.enabled") is False
        assert received == []

    def test_set_section_invalidates_descendant_cache(self, tmp_path: Path) -> None:
        manager = _make_manager(tmp_path)
        manager.set("transitions.type", "Fade")
        assert manager.get("transitions.type") == "Fade"

        manager.set_section("transitions", {"type": "Slide"})

        assert manager.get("transitions.type") == "Slide"

    def test_clear_purges_cached_values(self, tmp_path: Path) -> None:
        manager = _make_manager(tmp_path)
        manager.set("test.key", "value")
        assert manager.get("test.key") == "value"

        manager.clear()

        assert manager.get("test.key", "fallback") == "fallback"

    def test_remove_emits_change_and_invalidates_cache(self, tmp_path: Path) -> None:
        manager = _make_manager(tmp_path)
        manager.set("widgets.clock.enabled", True)
        assert manager.get("widgets.clock.enabled") is True

        received: list[tuple[str, object]] = []
        manager.settings_changed.connect(lambda k, v: received.append((k, v)))

        manager.remove("widgets.clock.enabled")

        # widgets.clock.enabled is a canonical product key, so get() always
        # resolves the canonical default (caller literals are deliberately not a
        # shadow authority). Removal is proven by the store no longer containing
        # the key plus the change signal firing.
        assert manager.contains("widgets.clock.enabled") is False
        assert received == [("widgets.clock.enabled", None)]

    def test_clear_emits_global_change(self, tmp_path: Path) -> None:
        manager = _make_manager(tmp_path)
        manager.set("test.key", "value")

        received: list[tuple[str, object]] = []
        manager.settings_changed.connect(lambda k, v: received.append((k, v)))

        manager.clear()

        assert received == [("*", None)]

    def test_import_from_sst_replace_mode_clears_stale_settings(self, tmp_path: Path) -> None:
        from core.settings.defaults import get_default_settings

        manager = _make_manager(tmp_path)
        canonical_width = get_default_settings()["widgets"]["gmail"]["width"]

        manager.set("display.mode", "fill")
        # Stale gmail width differs from canonical so its clearing is observable.
        manager.set(
            "widgets",
            {"clock": {"enabled": True}, "gmail": {"enabled": True, "width": canonical_width + 123}},
        )
        assert manager.get("widgets.gmail.width") == canonical_width + 123

        snapshot_path = tmp_path / "replace_import.sst"
        snapshot_payload = {
            "snapshot": {
                "display": {"mode": "fit"},
                "widgets": {"clock": {"enabled": False}},
            }
        }
        snapshot_path.write_text(json.dumps(snapshot_payload), encoding="utf-8")

        assert manager.import_from_sst(str(snapshot_path), merge=False) is True

        assert manager.get("display.mode") == "fit"
        assert manager.get("widgets.clock.enabled") is False
        # Replace-mode drops the stale user gmail override: the raw store no longer
        # holds it and get() resolves the canonical default instead.
        assert manager._settings.contains("widgets.gmail.width") is False
        assert manager.get("widgets.gmail.width") == canonical_width

    def test_retired_worker_settings_leave_saved_profiles_and_imports(self, tmp_path: Path) -> None:
        def _open() -> SettingsManager:
            return SettingsManager(
                organization="TestOrg",
                application="RetiredWorkerProfile",
                storage_base_dir=tmp_path / "profile",
            )

        manager = _open()
        # A profile saved by an older build carries the retired worker switches.
        manager._settings.setValue("workers.rss.enabled", True)
        manager._settings.setValue("workers.fft.enabled", False)
        assert manager._settings.flush(timeout=5.0)
        del manager

        reloaded = _open()
        assert reloaded._settings.contains("workers.rss.enabled") is False
        assert reloaded._settings.contains("workers.fft.enabled") is False
        assert reloaded.get("workers.image.enabled") is True

        # An older SST export cannot bring them back.
        snapshot_path = tmp_path / "old_export.sst"
        snapshot_path.write_text(json.dumps({"snapshot": {"workers": {
            "rss.enabled": True, "fft.enabled": True, "image.enabled": True,
        }}}), encoding="utf-8")
        assert reloaded.import_from_sst(str(snapshot_path), merge=True) is True
        assert reloaded._settings.contains("workers.rss.enabled") is False
        assert reloaded._settings.contains("workers.fft.enabled") is False

    def test_a_hidden_guided_setup_leaves_saved_profiles_and_imports(self, tmp_path: Path) -> None:
        """Nothing can turn it back on, so an older profile's or export's choice is dropped where it is loaded."""
        key = "sources.guided_setup_silenced"

        def _open() -> SettingsManager:
            return SettingsManager(organization="TestOrg", application="HiddenGuidedSetup",
                                   storage_base_dir=tmp_path / "profile")

        manager = _open()
        manager.set("sources.folders", ["C:/Pictures"])
        manager._settings.setValue(key, True)
        assert manager._settings.flush(timeout=5.0)
        del manager

        reloaded = _open()
        assert reloaded._settings.contains(key) is False
        assert reloaded.get("sources.folders") == ["C:/Pictures"]
        snapshot_path = tmp_path / "old_export.sst"
        snapshot_path.write_text(json.dumps({"snapshot": {"sources": {
            "guided_setup_silenced": True, "folders": ["C:/Other"]}}}), encoding="utf-8")
        assert reloaded.import_from_sst(str(snapshot_path), merge=True) is True
        assert reloaded._settings.contains(key) is False
        assert reloaded.get("sources.folders") == ["C:/Other"]

    def test_import_from_sst_marks_visualizer_schema_current_after_widget_normalization(
        self,
        tmp_path: Path,
    ) -> None:
        manager = _make_manager(tmp_path)
        manager._settings.update_metadata(visualizer_schema_version=0)

        snapshot_path = tmp_path / "visualizer_schema_import.sst"
        snapshot_payload = {
            "snapshot": {
                "widgets": {
                    "spotify_visualizer": {
                        "enabled": True,
                        "mode": "bubble",
                        "monitor": "ALL",
                    }
                }
            }
        }
        snapshot_path.write_text(json.dumps(snapshot_payload), encoding="utf-8")

        assert manager.import_from_sst(str(snapshot_path), merge=True) is True

        visualizer = manager.get("widgets")["spotify_visualizer"]
        assert visualizer["position"] == require_canonical_default(
            "widgets.spotify_visualizer.position"
        )
        assert "bubble_input_gain" in visualizer
        assert (
            manager._settings.metadata().get("visualizer_schema_version")
            == SettingsManager._VISUALIZER_SCHEMA_VERSION
        )

    def test_export_to_sst_does_not_include_external_gmail_secret_files(self, tmp_path: Path) -> None:
        manager = _make_manager(tmp_path)
        settings_dir = manager.get_settings_dir()
        settings_dir.mkdir(parents=True, exist_ok=True)
        (settings_dir / "client_secrets.json").write_text(
            json.dumps({"installed": {"client_secret": "fake_client_secret_do_not_export"}}),
            encoding="utf-8",
        )
        (settings_dir / "gmail_imap_creds.enc").write_bytes(b"fake_imap_password_do_not_export")
        (settings_dir / "gmail_token.enc").write_bytes(b"fake_oauth_token_do_not_export")
        manager.set(
            "widgets",
            {
                "gmail": {
                    "enabled": True,
                    "filter_label": "INBOX",
                    "sound_file_path": "resources/tutuogg.ogg",
                }
            },
        )

        export_path = tmp_path / "settings_export.sst"

        assert manager.export_to_sst(str(export_path)) is True

        exported = export_path.read_text(encoding="utf-8")
        assert "fake_client_secret_do_not_export" not in exported
        assert "fake_imap_password_do_not_export" not in exported
        assert "fake_oauth_token_do_not_export" not in exported
        assert "client_secrets.json" not in exported
        assert "gmail_imap_creds.enc" not in exported
        assert "gmail_token.enc" not in exported

    def test_preview_import_from_sst_replace_mode_reports_removed_sections(
        self,
        tmp_path: Path,
    ) -> None:
        manager = _make_manager(tmp_path)
        manager.set("widgets", {"clock": {"enabled": True}, "gmail": {"enabled": True}})

        snapshot_path = tmp_path / "replace_preview.sst"
        snapshot_payload = {
            "snapshot": {
                "widgets": {"clock": {"enabled": False}},
            }
        }
        snapshot_path.write_text(json.dumps(snapshot_payload), encoding="utf-8")

        diffs = manager.preview_import_from_sst(str(snapshot_path), merge=False)

        assert "widgets" in diffs
        old_widgets, new_widgets = diffs["widgets"]
        assert old_widgets["gmail"]["enabled"] is True
        assert "gmail" not in new_widgets


class TestSettingsManagerChangeNotifications:
    def test_settings_changed_signal_emitted(self, tmp_path: Path) -> None:
        manager = _make_manager(tmp_path)
        received: list[tuple[str, object]] = []
        manager.settings_changed.connect(lambda k, v: received.append((k, v)))
        manager.set("test.key", "new_value")
        assert received == [("test.key", "new_value")]

    def test_multiple_signal_receivers(self, tmp_path: Path) -> None:
        manager = _make_manager(tmp_path)
        received1: list[tuple[str, object]] = []
        received2: list[tuple[str, object]] = []
        manager.settings_changed.connect(lambda k, v: received1.append((k, v)))
        manager.settings_changed.connect(lambda k, v: received2.append((k, v)))
        manager.set("test.key", "value1")
        assert len(received1) == len(received2) == 1


class TestSettingsManagerThreadSafety:
    def test_concurrent_reads(self, tmp_path: Path) -> None:
        manager = _make_manager(tmp_path)
        manager.set("test.key", "value")

        results: list[str] = []
        errors: list[Exception] = []

        def reader() -> None:
            try:
                for _ in range(10):
                    results.append(manager.get("test.key", "default"))
                    time.sleep(0.001)
            except Exception as exc:  # pragma: no cover - defensive
                errors.append(exc)

        threads = [threading.Thread(target=reader) for _ in range(5)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()

        assert not errors
        assert len(results) == 50

    def test_concurrent_writes(self, tmp_path: Path) -> None:
        manager = _make_manager(tmp_path)
        errors: list[Exception] = []

        def writer(thread_id: int) -> None:
            try:
                for i in range(10):
                    manager.set(f"key.{thread_id}", i)
            except Exception as exc:  # pragma: no cover - defensive
                errors.append(exc)

        threads = [threading.Thread(target=writer, args=(i,)) for i in range(5)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()

        assert not errors


class TestSettingsManagerDefaults:
    def test_default_parameter_used_when_missing(self, tmp_path: Path) -> None:
        manager = _make_manager(tmp_path)
        interval = manager.get("display.image_interval", 30)
        assert interval == 30

    def test_get_with_explicit_default(self, tmp_path: Path) -> None:
        manager = _make_manager(tmp_path)
        manager.set("existing.key", 42)
        result = manager.get("existing.key", 0)
        assert result == 42

    def test_reset_to_defaults_reapplies_dashboard_profile_overrides(self, tmp_path: Path) -> None:
        manager = SettingsManager(
            organization="TestOrg",
            application="Dashboard",
            storage_base_dir=tmp_path / "mc_profile",
        )
        manager.set("input.interaction_mode", False)
        manager.set("display.show_on_monitors", [0, 1, 2])

        manager.reset_to_defaults()

        assert manager.get("input.interaction_mode") == require_canonical_default(
            "input.interaction_mode", DASHBOARD_PROFILE
        )
        assert manager.get("display.show_on_monitors") == require_canonical_default(
            "display.show_on_monitors", DASHBOARD_PROFILE
        )

    def test_fresh_dashboard_profile_uses_same_resolved_defaults_as_reset(self, tmp_path: Path) -> None:
        manager = SettingsManager(
            organization="TestOrg",
            application="Dashboard",
            storage_base_dir=tmp_path / "fresh_mc_profile",
        )

        for key in (
            "input.interaction_mode",
            "display.show_on_monitors",
            "widgets.gmail.monitor",
            "widgets.media.monitor",
        ):
            assert manager.get(key) == require_canonical_default(key, DASHBOARD_PROFILE)

    def test_legacy_hard_exit_persisted_alias_migrates_to_interaction_mode(self, tmp_path: Path) -> None:
        manager = _make_manager(tmp_path)
        fixture = json.loads(
            (Path(__file__).parent / "fixtures" / "settings_legacy_hard_exit_profile.json").read_text(
                encoding="utf-8"
            )
        )
        manager._settings.remove("input.interaction_mode")
        for key, value in fixture.items():
            manager._settings.setValue(key, value)
        manager._settings.sync()

        reloaded = SettingsManager(
            organization=manager.get_organization_name(),
            application=manager.get_application_name(),
            storage_base_dir=manager._storage_base_dir,
        )

        assert reloaded.get("input.interaction_mode") is True
        assert reloaded.contains("input.interaction_mode") is True
        assert reloaded.get("display.image_interval") == 47
        assert reloaded._settings.contains("input.hard_exit") is False
        with pytest.raises(KeyError, match="Retired setting key"):
            reloaded.get("input.hard_exit")
        with pytest.raises(KeyError, match="Retired setting key"):
            reloaded.set("input.hard_exit", False)

    def test_reset_visualizers_to_defaults_replaces_stale_visualizer_section(self, tmp_path: Path) -> None:
        from core.settings.defaults import get_default_settings
        from core.settings.visualizer_settings_snapshot import normalize_visualizer_section_mapping

        manager = _make_manager(tmp_path)
        # A stale stored section (raw store: a retired key never passes a write, which refuses it).
        manager._settings.setValue(
            "widgets",
            {
                "spotify_visualizer": {
                    "mode": "bubble",
                    "bubble_growth": 9.9,
                    "obsolete_custom_key": "remove-me",
                }
            },
        )

        manager.reset_visualizers_to_defaults()

        widgets = manager.get("widgets")
        vis = widgets["spotify_visualizer"]
        expected = normalize_visualizer_section_mapping(
            get_default_settings()["widgets"]["spotify_visualizer"],
            apply_preset_overlay=False,
        )
        assert vis == expected
        assert "obsolete_custom_key" not in vis

    def test_reset_visualizers_restores_all_current_3d_defaults_without_erasing_custom_cache(self, tmp_path: Path) -> None:
        from core.settings.defaults import get_default_settings

        manager = _make_manager(tmp_path)
        defaults = get_default_settings()["widgets"]["spotify_visualizer"]
        widgets = manager.get("widgets")
        visualizer = dict(widgets["spotify_visualizer"])
        visualizer.update(
            mode="sphere",
            extruded_spectrum_depth=2.73,
            extruded_spectrum_bar_count=61,
            shockwave_grid_wave_height=0.91,
            shockwave_grid_bar_count=59,
            sphere_gloss=0.11,
            sphere_bar_count=57,
            sphere_analysis_notch_positions=[
                [0.0, "Bass"], [0.18, "Mid"], [0.81, "Treble"], [1.0, "End"]
            ],
        )
        widgets = dict(widgets)
        widgets["spotify_visualizer"] = visualizer
        manager.set("widgets", widgets)

        custom_cache = {
            "extruded_spectrum": {"mode": "extruded_spectrum", "extruded_spectrum_depth": 1.73},
            "shockwave_grid": {"mode": "shockwave_grid", "shockwave_grid_wave_height": 0.63},
            "sphere": {"mode": "sphere", "sphere_gloss": 0.47},
        }
        manager.set("visualizer_custom_presets", custom_cache)
        # This generic Settings root stores the caller's nested mapping as-is.
        # Runtime preset transactions canonicalize snapshots through their own
        # dedicated owner; Reset's contract here is simply not to mutate this
        # separate user-authored root at all.
        preserved_cache = deepcopy(manager.get("visualizer_custom_presets"))
        assert preserved_cache == custom_cache

        manager.reset_visualizers_to_defaults()

        reset = thaw(manager.get("widgets.spotify_visualizer"))
        for key in (
            "extruded_spectrum_depth",
            "extruded_spectrum_bar_count",
            "shockwave_grid_wave_height",
            "shockwave_grid_bar_count",
            "sphere_gloss",
            "sphere_bar_count",
            "sphere_analysis_notch_positions",
        ):
            assert reset[key] == defaults[key], key
        assert reset["mode"] == defaults["mode"]
        # Custom snapshots are a separate preset authority and intentionally
        # survive a Visualizer-default reset; reset must not destroy user-authored
        # Custom state merely because the visible live section returns to defaults.
        assert manager.get("visualizer_custom_presets") == preserved_cache

    def test_fresh_defaults_keep_visualizer_enabled_without_repair(self, tmp_path: Path) -> None:
        from core.settings.defaults import get_default_settings

        manager = _make_manager(tmp_path)

        widgets = manager.get("widgets")
        vis = widgets["spotify_visualizer"]
        canonical = get_default_settings()["widgets"]["spotify_visualizer"]

        assert vis["enabled"] is canonical["enabled"]
        assert vis["mode"] == canonical["mode"]
        assert vis["preset_spectrum"] == canonical["preset_spectrum"]

        repairs = manager.validate_and_repair()
        assert "widgets.spotify_visualizer" not in repairs

    def test_startup_strips_retired_transitions_from_a_stored_profile(
        self,
        tmp_path: Path,
    ) -> None:
        storage_root = tmp_path / "retired_transitions"
        app_name = f"TestApp_{uuid.uuid4().hex}"
        manager = SettingsManager(
            organization="TestOrg",
            application=app_name,
            storage_base_dir=storage_root,
        )
        transitions = thaw(manager.get("transitions", {}))
        transitions["type"] = "Accordion Fold"
        transitions["block_flip"] = {"rows": 7, "cols": 9, "direction": "Random"}
        transitions["ink_bloom"] = {"detail": 1.0}
        for section in ("activation", "pool", "durations"):
            transitions[section] = {**transitions.get(section, {}), "Diffuse": True, "Relief Rise": True}
        manager.set("transitions", transitions)
        manager.save()

        reloaded = SettingsManager(
            organization="TestOrg",
            application=app_name,
            storage_base_dir=storage_root,
        )

        stored = thaw(reloaded.get("transitions", {}))
        assert "block_flip" not in stored and "ink_bloom" not in stored
        assert stored["type"] == "Crossfade"
        for section in ("activation", "pool", "durations"):
            assert not {"Diffuse", "Relief Rise"} & set(stored[section])
            assert "Crossfade" in stored[section]

    def test_visualizer_schema_migration_runs_once_for_legacy_persisted_payload(self, tmp_path: Path) -> None:
        storage_root = tmp_path / "legacy_visualizer_schema"
        app_name = f"TestApp_{uuid.uuid4().hex}"
        manager = SettingsManager(
            organization="TestOrg",
            application=app_name,
            storage_base_dir=storage_root,
        )
        manager._settings.setValue(
            "widgets",
            {
                "spotify_visualizer": {
                    "mode": "bubble",
                    "audio_block_size": 384,
                    "input_gain": 0.75,
                }
            },
        )
        manager._settings.update_metadata(visualizer_schema_version=0)
        manager._settings.sync()

        reloaded = SettingsManager(
            organization="TestOrg",
            application=app_name,
            storage_base_dir=storage_root,
        )

        vis = reloaded.get("widgets")["spotify_visualizer"]
        assert "audio_block_size" not in vis
        assert "input_gain" not in vis
        assert "bubble_input_gain" in vis
        assert (
            reloaded._settings.metadata().get("visualizer_schema_version")
            == SettingsManager._VISUALIZER_SCHEMA_VERSION
        )

    @pytest.mark.parametrize("retune_defaults", [False, True])
    def test_visualizer_schema_v11_repairs_only_generated_extruded_profile(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, retune_defaults: bool,
    ) -> None:
        """Schema 10's generated 33/512 Extruded bundle must not masquerade as user state."""
        storage_root = tmp_path / "extruded_schema10_profile"
        app_name = f"TestApp_{uuid.uuid4().hex}"
        manager = SettingsManager(
            organization="TestOrg", application=app_name, storage_base_dir=storage_root,
        )
        stale = {
            "mode": "extruded_spectrum",
            "preset_extruded_spectrum": 4,
            "extruded_spectrum_audio_block_size": 512,
            "extruded_spectrum_bar_count": 33,
            "extruded_spectrum_agc_strength": 0.5,
            "extruded_spectrum_input_gain": 1.0,
            "extruded_spectrum_sensitivity": 0.4,
            "extruded_spectrum_wave_amplitude": 0.5,
            "extruded_spectrum_profile_floor": 0.12,
            "extruded_spectrum_drop_speed": 1.0,
            # A real user edit outside the signature survives the repair.
            "extruded_spectrum_ghost_alpha": 0.17,
        }
        manager._settings.setValue("widgets", {"spotify_visualizer": deepcopy(stale)})
        manager._settings.setValue("visualizer_custom_presets", {
            "extruded_spectrum": deepcopy(stale),
        })
        manager._settings.update_metadata(visualizer_schema_version=10)
        manager._settings.sync()
        assert manager.flush(timeout=5.0) is True
        manager._settings.load()

        # The schema-10 repair must not borrow whatever Organs happens to be
        # authored as *today*. Simulate the operator retuning Organs after the
        # old generated Extruded bundle already existed. Default merge runs
        # before the formal schema pass, so this specifically protects that
        # ordering edge.
        import core.settings.visualizer_presets as visualizer_presets
        original_apply = visualizer_presets.apply_preset_to_config

        def retuned_organs(mode, index, config, *args, **kwargs):
            resolved = original_apply(mode, index, config, *args, **kwargs)
            if str(mode) == "spectrum" and int(index) == 0:
                resolved = dict(resolved)
                resolved["spectrum_lane_transient_mix"] = 0.94
                resolved["spectrum_visual_smoothing"] = 0.7
            return resolved

        monkeypatch.setattr(visualizer_presets, "apply_preset_to_config", retuned_organs)

        import core.settings.visualizer_settings_contract as contract
        from core.settings.default_contract import require_canonical_default
        replacement = {
            "extruded_spectrum_bar_count": 40,
            "extruded_spectrum_audio_block_size": 256,
            "extruded_spectrum_agc_strength": .61,
            "extruded_spectrum_input_gain": 1.2,
            "extruded_spectrum_sensitivity": .72,
            "extruded_spectrum_lane_transient_mix": .43,
        } if retune_defaults else {}
        def canonical_for_repair(path):
            key = path.removeprefix("widgets.spotify_visualizer.")
            return replacement[key] if key in replacement else require_canonical_default(path)
        monkeypatch.setattr(contract, "require_canonical_default", canonical_for_repair)

        reloaded = SettingsManager(
            organization="TestOrg", application=app_name, storage_base_dir=storage_root,
        )
        live = reloaded.get("widgets.spotify_visualizer")
        custom = reloaded.get("visualizer_custom_presets")["extruded_spectrum"]
        # Repair targets belong to the current canonical Extruded profile; the
        # generated schema-10 signature above is the historical fixture.
        repaired_keys = (
            "extruded_spectrum_bar_count", "extruded_spectrum_audio_block_size",
            "extruded_spectrum_agc_strength", "extruded_spectrum_input_gain",
            "extruded_spectrum_sensitivity", "extruded_spectrum_lane_transient_mix",
        )
        for payload in (live, custom):
            for key in repaired_keys:
                assert payload[key] == canonical_for_repair(f"widgets.spotify_visualizer.{key}")
            assert payload["extruded_spectrum_ghost_alpha"] == pytest.approx(0.17)
        assert reloaded._settings.metadata().get("visualizer_schema_version") == SettingsManager._VISUALIZER_SCHEMA_VERSION

    def test_visualizer_schema_migration_nests_flat_custom_cache(self, tmp_path: Path) -> None:
        storage_root = tmp_path / "flat_visualizer_custom_cache"
        app_name = f"TestApp_{uuid.uuid4().hex}"
        manager = SettingsManager(
            organization="TestOrg",
            application=app_name,
            storage_base_dir=storage_root,
        )
        flat_cache = {
            "bubble.mode": "bubble",
            "bubble.bubble_bar_count": 44,
            "bubble.bubble_manual_floor": 0.23,
        }
        manager._settings.setValue("visualizer_custom_presets", flat_cache)
        manager._settings.update_metadata(visualizer_schema_version=3)
        manager._settings.sync()
        assert manager.flush(timeout=5.0) is True
        manager._settings.load()

        reloaded = SettingsManager(
            organization="TestOrg",
            application=app_name,
            storage_base_dir=storage_root,
        )

        # The load migration nests the flat cache and the schema's normalisation canonically materializes it
        # (full mode-scoped config), matching the one cache-normalization authority.
        assert reloaded.get("visualizer_custom_presets") == (
            normalize_visualizer_custom_snapshot_cache(migrate_visualizer_custom_cache(flat_cache))
        )
        assert (
            reloaded._settings.metadata().get("visualizer_schema_version")
            == SettingsManager._VISUALIZER_SCHEMA_VERSION
        )

    def test_visualizer_schema_v5_strips_custom_cache_route_leak(self, tmp_path: Path) -> None:
        storage_root = tmp_path / "visualizer_custom_cache_route_leak"
        app_name = f"TestApp_{uuid.uuid4().hex}"
        manager = SettingsManager(
            organization="TestOrg",
            application=app_name,
            storage_base_dir=storage_root,
        )
        leaked_cache = {
            "bubble": {
                "mode": "bubble",
                "bubble_bar_count": 44,
                "monitor": "ALL",
                "position": "Top Left",
                "enabled": False,
            }
        }
        manager._settings.setValue("visualizer_custom_presets", leaked_cache)
        manager._settings.update_metadata(visualizer_schema_version=4)
        manager._settings.sync()
        assert manager.flush(timeout=5.0) is True
        manager._settings.load()

        reloaded = SettingsManager(
            organization="TestOrg",
            application=app_name,
            storage_base_dir=storage_root,
        )

        # The route/geometry leak is stripped and the snapshot is canonically
        # materialized on migration.
        reloaded_cache = reloaded.get("visualizer_custom_presets")
        assert reloaded_cache == normalize_visualizer_custom_snapshot_cache(migrate_visualizer_custom_cache(leaked_cache))
        assert not {"monitor", "position", "enabled"}.intersection(
            reloaded_cache["bubble"]
        )
        assert (
            reloaded._settings.metadata().get("visualizer_schema_version")
            == SettingsManager._VISUALIZER_SCHEMA_VERSION
        )

    def test_runtime_preset_state_write_preserves_media_and_reloads_custom_cache(
        self,
        tmp_path: Path,
    ) -> None:
        manager = _make_manager(tmp_path)
        widgets_before = manager.get("widgets", {})
        media_before = json.loads(json.dumps(widgets_before["media"]))
        visualizer = dict(widgets_before["spotify_visualizer"])
        visualizer["mode"] = "bubble"
        visualizer["preset_bubble"] = 1
        custom_cache = {
            "bubble": {
                "mode": "bubble",
                "bubble_bar_count": 44,
                "bubble_manual_floor": 0.27,
            }
        }
        # The runtime-preset write canonically materializes the custom cache
        # through the one normalization authority before storing it.
        expected_cache = normalize_visualizer_custom_snapshot_cache(custom_cache)
        changed: list[str] = []
        manager.settings_changed.connect(lambda key, _value: changed.append(key))

        manager.replace_visualizer_runtime_preset_state(
            visualizer,
            custom_cache,
        )

        assert manager.get("widgets", {})["media"] == media_before
        assert manager.get("widgets.spotify_visualizer.preset_bubble") == 1
        assert manager.get("visualizer_custom_presets") == expected_cache
        assert "widgets" not in changed
        assert changed == [
            "widgets.spotify_visualizer",
            "visualizer_custom_presets",
        ]
        assert manager.flush(timeout=5.0) is True

        from core.settings.owner_files import join_snapshot, owner_paths

        # The Custom cache lives in the Visualizer owner file; the profile is the join of its owner files.
        snapshot = join_snapshot({
            owner: json.loads(path.read_text(encoding="utf-8"))["snapshot"]
            for owner, path in owner_paths(Path(manager.get_storage_path())).items()
        })
        assert snapshot["visualizer_custom_presets"] == expected_cache
        manager._settings.load()
        assert manager.get("visualizer_custom_presets") == expected_cache
        assert manager.get("widgets", {})["media"] == media_before

    def test_visualizer_schema_migration_skips_when_metadata_current(self, tmp_path: Path, monkeypatch) -> None:
        manager = _make_manager(tmp_path)
        manager._settings.setValue(
            "widgets",
            {
                "spotify_visualizer": {
                    "mode": "bubble",
                    "bubble_manual_floor": 0.22,
                    "bubble_input_gain": 0.75,
                }
            },
        )
        manager._settings.update_metadata(
            visualizer_schema_version=SettingsManager._VISUALIZER_SCHEMA_VERSION
        )
        manager._settings.sync()

        writes: list[tuple[str, object]] = []
        metadata_updates: list[dict[str, object]] = []

        original_set_value = manager._settings.setValue
        original_update_metadata = manager._settings.update_metadata

        def recording_set_value(key: str, value: object) -> None:
            writes.append((key, value))
            original_set_value(key, value)

        def recording_update_metadata(**entries: object) -> None:
            metadata_updates.append(dict(entries))
            original_update_metadata(**entries)

        monkeypatch.setattr(manager._settings, "setValue", recording_set_value)
        monkeypatch.setattr(manager._settings, "update_metadata", recording_update_metadata)

        manager._run_persisted_visualizer_schema_migrations()

        assert writes == []
        assert metadata_updates == []

    def test_visualizer_section_normalization_is_idempotent_for_canonical_payload(
        self,
        tmp_path: Path,
    ) -> None:
        from core.settings.defaults import get_default_settings
        from core.settings.visualizer_settings_snapshot import normalize_visualizer_section_mapping

        manager = _make_manager(tmp_path)
        canonical_source = get_default_settings()["widgets"]["spotify_visualizer"]

        first_pass = normalize_visualizer_section_mapping(
            canonical_source,
            apply_preset_overlay=False,
        )
        manager.set("widgets.spotify_visualizer", first_pass)

        second_pass = normalize_visualizer_section_mapping(
            manager.get("widgets.spotify_visualizer"),
            apply_preset_overlay=False,
        )

        assert second_pass == first_pass

    def test_an_unversioned_bubble_label_is_migrated_before_the_default_merge_and_stamped(
        self,
        tmp_path: Path,
    ) -> None:
        """The default merge cannot hide a legacy Bubble label: the load migration runs first and stamps it."""
        from core.settings.bubble_gradient_semantics import (
            CURRENT_BUBBLE_GRADIENT_SEMANTICS_VERSION,
            migrate_legacy_bubble_gradient_direction,
        )
        from core.settings.defaults import get_default_settings

        manager = _make_manager(tmp_path)
        legacy_widgets = {
            "spotify_visualizer": {
                "mode": "bubble",
                "bubble_gradient_direction": "left",
            }
        }
        manager._settings.setValue("widgets", legacy_widgets)

        manager._migrate_visualizer_inputs_before_defaults()
        manager._ensure_widgets_defaults(get_default_settings()["widgets"])

        vis = manager.get("widgets")["spotify_visualizer"]
        assert vis["bubble_gradient_direction"] == migrate_legacy_bubble_gradient_direction("left")
        assert vis["bubble_gradient_semantics_version"] == CURRENT_BUBBLE_GRADIENT_SEMANTICS_VERSION


class TestSettingsManagerValidation:
    def test_validate_and_repair_handles_missing_keys(self, tmp_path: Path) -> None:
        manager = _make_manager(tmp_path)
        # Hardware acceleration cannot be disabled on either Qt Quick backend: the repair restores it on.
        expected_hw = True

        manager._settings.remove("display.hw_accel")
        assert manager._settings.value("display.hw_accel") is None

        repairs = manager.validate_and_repair()

        assert repairs.get("display.hw_accel") == "Missing key"
        assert manager._settings.value("display.hw_accel") is expected_hw

    @pytest.mark.parametrize("retired_backend", ["software", "SOFTWARE", "", None])
    def test_unadmitted_backend_is_repaired_without_opening_display_tab(
        self, tmp_path: Path, retired_backend,
    ) -> None:
        """Persistent backend repair belongs to SettingsManager, not a QWidget."""
        manager = _make_manager(tmp_path)
        manager._settings.setValue("display.render_backend_mode", retired_backend)
        manager._settings.setValue("display.hw_accel", False)
        repairs = manager.validate_and_repair()

        assert manager.get("display.render_backend_mode") == require_canonical_default(
            "display.render_backend_mode", manager.get_application_name()
        )
        assert manager.get("display.hw_accel") is True
        assert "display.render_backend_mode" in repairs
        assert "display.hw_accel" in repairs
        assert "display" not in repairs  # no whole-section reset of authored state
        assert "widgets" not in repairs
        assert manager.validate_and_repair().get("display.render_backend_mode") is None

    def test_validate_and_repair_fixes_invalid_types(self, tmp_path: Path) -> None:
        manager = _make_manager(tmp_path)
        manager.set("timing.interval", "invalid")
        manager.validate_and_repair()
        assert isinstance(manager.get("timing.interval"), int)


class TestSettingsManagerManualFloorClamp:
    def test_validate_and_repair_clamps_global_manual_floor(self, tmp_path: Path) -> None:
        manager = _make_manager(tmp_path)
        manager._settings.setValue(
            "widgets",
            {
                "spotify_visualizer": {
                    "mode": "spectrum",
                    "manual_floor": 2.1,
                    "spectrum_manual_floor": 0.5,
                }
            },
        )

        # The retired shared floor leaves at load, before validation (which then has nothing of it to repair).
        manager._migrate_visualizer_inputs_before_defaults()
        repairs = manager.validate_and_repair()

        widgets = thaw(manager.get("widgets"))
        assert "manual_floor" not in widgets["spotify_visualizer"]
        assert widgets["spotify_visualizer"]["spectrum_manual_floor"] == pytest.approx(0.5)
        assert "widgets.spotify_visualizer.manual_floor" not in repairs

    def test_validate_and_repair_clamps_per_mode_manual_floors(self, tmp_path: Path) -> None:
        manager = _make_manager(tmp_path)
        manager._settings.setValue(
            "widgets",
            {
                "spotify_visualizer": {
                    "bubble_manual_floor": 3.5,
                    "spectrum_manual_floor": 0.05,
                    "oscilloscope_manual_floor": "not_a_number",
                }
            },
        )

        repairs = manager.validate_and_repair()

        vis = manager.get("widgets")["spotify_visualizer"]
        assert vis["bubble_manual_floor"] == pytest.approx(1.0)
        assert vis["spectrum_manual_floor"] == pytest.approx(0.05)
        assert vis["oscilloscope_manual_floor"] == pytest.approx(
            require_canonical_default(
                "widgets.spotify_visualizer.oscilloscope_manual_floor"
            )
        )
        assert {
            "widgets.spotify_visualizer.bubble_manual_floor",
            "widgets.spotify_visualizer.oscilloscope_manual_floor",
        }.issubset(repairs.keys())
        assert "widgets.spotify_visualizer.spectrum_manual_floor" not in repairs

    def test_validate_and_repair_preserves_authored_low_manual_floor_values(self, tmp_path: Path) -> None:
        manager = _make_manager(tmp_path)
        manager._settings.setValue(
            "widgets",
            {
                "spotify_visualizer": {
                    "bubble_manual_floor": 0.07,
                    "spectrum_manual_floor": 0.11,
                }
            },
        )

        repairs = manager.validate_and_repair()

        vis = manager.get("widgets")["spotify_visualizer"]
        assert vis["bubble_manual_floor"] == pytest.approx(0.07)
        assert vis["spectrum_manual_floor"] == pytest.approx(0.11)
        assert "widgets.spotify_visualizer.bubble_manual_floor" not in repairs
        assert "widgets.spotify_visualizer.spectrum_manual_floor" not in repairs

    def test_validate_and_repair_preserves_visualizer_runtime_contract_while_stripping_legacy_globals(
        self,
        tmp_path: Path,
    ) -> None:
        from core.settings.models import VisualizerSettings
        from core.settings.visualizer_presets import get_custom_preset_index

        manager = _make_manager(tmp_path)
        custom_index = get_custom_preset_index("bubble")
        manager._settings.setValue(
            "widgets",
            {
                "spotify_visualizer": {
                    "mode": "bubble",
                    "preset_bubble": custom_index,
                    "preset_spectrum": 1,
                    "bubble_manual_floor": 0.07,
                    "bubble_audio_block_size": 0,
                    "bubble_input_gain": 0.33,
                    "bubble_dynamic_floor": True,
                    "bubble_adaptive_sensitivity": True,
                    "bubble_sensitivity": 0.42,
                    "manual_floor": 0.44,
                    "audio_block_size": 256,
                }
            },
        )

        # The retired shared keys leave at load; validation keeps the runtime contract.
        manager._migrate_visualizer_inputs_before_defaults()
        repairs = manager.validate_and_repair()

        vis = manager.get("widgets")["spotify_visualizer"]
        assert vis["preset_bubble"] == custom_index
        assert vis["preset_spectrum"] == 1
        assert vis["bubble_manual_floor"] == pytest.approx(0.07)
        assert vis["bubble_audio_block_size"] == 0
        assert vis["bubble_input_gain"] == pytest.approx(0.33)
        assert "manual_floor" not in vis
        assert "audio_block_size" not in vis
        assert "widgets.spotify_visualizer" not in repairs

        model = VisualizerSettings.from_mapping(
            vis,
            apply_preset_overlay=False,
            resolve_preset_indices=False,
        )
        assert model.resolve_manual_floor("bubble") == pytest.approx(0.07)
        assert model.resolve_audio_block_size("bubble") == 0
        assert model.resolve_input_gain("bubble") == pytest.approx(0.33)

    def test_validate_and_repair_preserves_authored_widget_font_family(self, tmp_path: Path) -> None:
        manager = _make_manager(tmp_path)
        manager._settings.setValue(
            "widgets",
            {
                "media": {
                    "font_family": "Segoe UI",
                }
            },
        )

        repairs = manager.validate_and_repair()

        widgets = thaw(manager.get("widgets"))
        assert widgets["media"]["font_family"] == "Segoe UI"
        assert "widgets.media.font_family" not in repairs


def test_settings_reads_leave_no_reference_cycles(tmp_path) -> None:
    import gc

    manager = SettingsManager(storage_base_dir=tmp_path)
    gc.collect()
    gc.set_debug(gc.DEBUG_SAVEALL)
    try:
        for _ in range(50):
            manager.get("widgets")
            manager.get("display.show_on_monitors")
            manager.get("timing.interval")
        gc.collect()
        leaked = [
            obj for obj in gc.garbage
            if type(obj).__name__ == "function" and "SettingsManager.get" in obj.__qualname__
        ]
    finally:
        gc.set_debug(0)
        gc.garbage.clear()
    assert leaked == []
