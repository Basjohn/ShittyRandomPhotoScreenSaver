"""Settings manager implementation for screensaver."""
from contextlib import contextmanager
from typing import Any, Callable, Dict, Iterator, List, Mapping, Optional
from copy import deepcopy
import math
import threading
import json
import weakref
from datetime import UTC, datetime
from pathlib import Path
from PySide6.QtCore import QSettings, QObject, Signal
from core.logging.logger import get_logger, is_verbose_logging
from core.settings.default_contract import (
    get_canonical_default,
    require_canonical_default,
)
from core.settings.json_store import (
    SettingsDurabilityError,
    determine_storage_path,
    get_json_settings_store,
)
from core.settings.legacy_setting_aliases import (
    LEGACY_DOTTED_SETTING_ALIASES,
    PAUSED_BORDER_OPACITY_KEY,
    PAUSED_TEXT_OPACITY_KEY,
    RETIRED_PAUSED_OPACITY_KEY,
    RETIRED_SETTING_KEYS,
    fold_paused_opacity,
    is_legacy_setting_alias,
)
from core.settings.scene3d_detail_input_compat import (
    LEGACY_TRANSITIONS_DETAIL_KEY,
    SCENE3D_TRANSITIONS_DETAIL_KEY,
    migrate_legacy_transitions_detail,
)
from core.settings.resample_filter_input_compat import (
    LEGACY_USE_LANCZOS_KEY,
    RESAMPLE_FILTER_KEY,
    migrate_legacy_use_lanczos,
    normalize_resample_filter,
)
from core.settings.change_set import MAIN_OWNER, VISUALIZER_OWNER
from core.settings.models import SpotifyVisualizerSettings
from core.settings.structured_roots import (
    STRUCTURED_SETTINGS_ROOTS,
    merge_missing_structured_defaults,
)
from core.settings.structured_input_compat import promote_legacy_structured_store_shape
from core.settings.widget_theme_input_compat import promote_legacy_widget_theme_state
from core.settings.visualizer_settings_snapshot import (
    normalize_visualizer_section_from_canonical,
    normalize_visualizer_section_mapping,
)
from core.settings.visualizer_preset_indices import catalogue_state
from core.settings.stored_values import same_stored_value, share_unchanged
from core.settings.visualizer_mode_activation import (
    ResolvedModeActivation,
    VisualizerModeActivationMemo,
    resolve_visualizer_mode_activation,
    same_inputs_token,
)
from core.settings.change_text import describe_change
from core.settings.visualizer_prepared_steps import PreparedPresetStep, PreparedPresetSteps
from core.settings.transition_retired import RETIRED_ROOT_SETTING_KEYS, strip_retired_transition_settings

logger = get_logger('SettingsManager')
_MANAGER_REGISTRY_LOCK = threading.RLock()
_MANAGERS_BY_STORE: "weakref.WeakKeyDictionary[object, weakref.WeakSet[SettingsManager]]" = (
    weakref.WeakKeyDictionary()
)
_NO_EXPLICIT_DEFAULT = object()
# Per store: (preset catalogue, ((input, canonical) Visualizer section, ...)) - see _normalize_visualizer_section_locked.
_VISUALIZER_NORMALIZATION_MEMOS: "weakref.WeakKeyDictionary[object, tuple[Any, tuple]]" = weakref.WeakKeyDictionary()
# Per store: each Visualizer mode's activation from the stored section - see resolve_visualizer_mode_activation.
_VISUALIZER_ACTIVATION_MEMOS: "weakref.WeakKeyDictionary[object, VisualizerModeActivationMemo]" = (
    weakref.WeakKeyDictionary()
)
# Per store: the preset steps prepared for the next click - see prepare_visualizer_preset_steps.
_VISUALIZER_PREPARED_STEPS: "weakref.WeakKeyDictionary[object, PreparedPresetSteps]" = weakref.WeakKeyDictionary()
_PLAIN_SCALARS = frozenset((str, int, float, bool, type(None)))   # immutable: a copy may share them


def _prepare_visualizer_section(section: Mapping[str, Any]) -> tuple[Dict[str, Any], tuple | None]:
    """One whole-section pass for a write: (the canonical section, the caller's own; (catalogue, a private copy of it)
    for the write to derive from, or None when the preset catalogue changed during the pass). Pure: no store state."""
    try:
        before = catalogue_state()
    except Exception:
        before = None
    canonical = normalize_visualizer_section_mapping(section, apply_preset_overlay=False)
    private = deepcopy(canonical)
    try:
        after = catalogue_state()
    except Exception:
        after = None
    # Never label a result with a catalogue that changed while it was prepared.
    return canonical, ((before, private) if before is not None and before == after else None)


class SettingsManager(QObject):
    """Centralized settings management backed by a JSON snapshot."""
    
    # Signal emitted when settings change
    settings_changed = Signal(str, object)  # key, new_value
    _STRUCTURED_ROOTS = STRUCTURED_SETTINGS_ROOTS
    _WIDGET_CAPABILITY_SCHEMA_METADATA_KEY = "widget_capability_schema_version"
    _WIDGET_CAPABILITY_SCHEMA_VERSION = 1
    _VISUALIZER_SCHEMA_METADATA_KEY = "visualizer_schema_version"
    # 14: Sine Waves retired; the schema pass re-normalizes the section and Custom cache once so the
    # retired-mode bridge (core.settings.visualizer_retired_modes) drops Sine state on disk.
    _VISUALIZER_SCHEMA_VERSION = 14
    _MISSING = object()
    _MANUAL_FLOOR_MIN = 0.0
    _MANUAL_FLOOR_MAX = 1.0
    
    def __init__(
        self,
        organization: str = "ShittyRandomPhotoScreenSaver",
        application: str = "Screensaver",
        *,
        storage_base_dir: Optional[Path] = None,
    ):
        """
        Initialize the settings manager.
        
        Args:
            organization: Organization name for QSettings
            application: Application name for QSettings
        """
        super().__init__()

        app_name = application
        try:
            if application == "Screensaver" and storage_base_dir is None:
                from core.settings.storage_paths import detect_current_profile
                app_name = detect_current_profile(default="Screensaver")
        except Exception as exc:
            logger.debug("[SETTINGS] Exception suppressed: %s", exc, exc_info=True)

        storage_path = determine_storage_path(app_name, base_dir=storage_base_dir)
        self._settings = get_json_settings_store(
            storage_path=storage_path,
            profile=app_name,
        )
        self._organization = organization
        self._application = app_name
        self._storage_path = storage_path
        self._storage_base_dir = storage_base_dir
        # Managers sharing one profile path also share the store operation
        # lock.  A cache miss therefore cannot read an old store value and
        # repopulate the shared cache after a peer mutation invalidates it.
        self._lock = self._settings.manager_operation_lock()
        self._change_handlers: Dict[str, List[Callable]] = {}
        # An open ``change_set()``: the thread that holds it and the notices it defers until the set commits.
        self._batch_owner: Optional[int] = None
        self._batch_depth = 0
        self._batch_notices: List[tuple[str, Any, Any]] = []

        # In-memory cache for frequently accessed settings (P2 optimization)
        self._cache = self._settings.manager_cache()
        self._cache_lock = self._settings.manager_cache_lock()
        self._cache_enabled = True
        with _MANAGER_REGISTRY_LOCK:
            managers = _MANAGERS_BY_STORE.get(self._settings)
            if managers is None:
                managers = weakref.WeakSet()
                _MANAGERS_BY_STORE[self._settings] = managers
            managers.add(self)

        if not self._settings.exists():
            self._run_initial_migration(organization, app_name, storage_path)
        elif self._settings.had_load_failure():
            failed_owners = self._settings.load_failure_owners()
            logger.warning(
                "Settings JSON load failure (owners=%s) at %s – regenerating defaults for those owners only",
                dict(failed_owners),
                storage_path,
            )
            if MAIN_OWNER in failed_owners:
                self._reset_main_owner_to_defaults(keep_visualizer=VISUALIZER_OWNER not in failed_owners)
            # A refused Visualizer file alone needs no reset: that owner is empty and the defaults below fill it.
            self._settings.clear_load_failure_flag()

        try:
            self._migrate_legacy_setting_aliases()
        except Exception:
            logger.exception("Legacy settings alias migration failed")

        try:
            self._migrate_legacy_resample_filter_before_defaults()
        except Exception:
            logger.exception("Legacy resample-filter migration failed; refusing to replace the selected quality")
            raise

        try:
            self._migrate_legacy_transitions_detail_before_defaults()
        except Exception:
            logger.exception("Legacy 3D Detail migration failed; refusing to replace the selected tier")
            raise

        try:
            self._migrate_widget_opacity_base_before_defaults()
        except Exception:
            logger.exception("Widget Opacity base migration failed; refusing to shift the stored look")
            raise

        # Every Visualizer migration runs here, at every load, *before* current defaults are merged: a default would
        # otherwise mask a stored value a migration carries forward (the old enabled-id list, renamed keys).
        try:
            self._migrate_visualizer_inputs_before_defaults()
        except Exception:
            logger.exception("Visualizer load migration failed; the stored section is left as it was")

        # Recognize exact retired curated URLs before Sources defaults
        # can mask whether the profile has already chosen the new pool policy.
        from sources.rss.pools import migrate_legacy_curated_sources
        with self._lock:
            already_chosen = any(self._settings.contains(f"sources.wallpaper_pools.{leaf}") for leaf in ("enabled", "selected", "discovery_order"))
            migrated_sources = None if already_chosen else migrate_legacy_curated_sources({"rss_feeds": self._settings.value("sources.rss_feeds")})
            if migrated_sources is not None:
                self._settings.setValue("sources.rss_feeds", migrated_sources["rss_feeds"])
                for leaf, value in migrated_sources["wallpaper_pools"].items():
                    self._settings.setValue(f"sources.wallpaper_pools.{leaf}", value)
                self._settings.sync()
                self._clear_cache_locked()
                logger.info("[WALLPAPER_POOLS] Migrated exact retired curated URLs; other custom URLs unchanged")

        # Initialize defaults
        self._set_defaults()

        # System Stats was initially shipped as a hidden, deactivated family.
        # Admit that formerly non-user-selectable family exactly once for
        # existing profiles before normal dependency repair. Its member widget
        # remains disabled, so this changes Settings visibility only and starts
        # no sampler/runtime work.
        try:
            self._run_persisted_widget_capability_schema_migrations()
        except Exception:
            logger.exception("Persisted widget capability schema migration failed")

        # Repair invalid persisted widget-family capability dependencies (e.g.
        # media=False must force visualizers=False) durably, after defaults are
        # merged so a missing dependent key is resolved before normalization.
        try:
            self._normalize_persisted_widget_capability_state()
        except Exception:
            logger.exception("Widget capability dependency normalization failed")

        try:
            self._run_persisted_visualizer_schema_migrations()
        except Exception:
            logger.exception("Persisted visualizer schema migration failed")

        try:
            self.validate_and_repair()
        except Exception:
            logger.exception("Settings validation failed")

        self.ensure_display_monitor_bindings()

        # Startup is the first explicit durability boundary.  Runtime changes
        # are admitted to the ordered writer without holding the GUI thread;
        # construction finishes only after migrations/default repair are on
        # disk so a second manager for the same profile cannot start stale.
        if not self._settings.flush(timeout=5.0):
            logger.warning(
                "[SETTINGS_PERSIST] Startup durability flush failed for %s",
                storage_path,
            )

        try:
            self._seed_visualizer_normalization_memo()
        except Exception:
            logger.debug("Visualizer normalization memo seed failed", exc_info=True)

        # Diagnostic snapshot so widget enable/monitor issues can be traced
        # without guessing what QSettings returned on this machine. The
        # full widgets map can be large, so we only dump it in verbose
        # mode; normal debug just logs the presence/absence of the key.
        try:
            widgets_snapshot = self._settings.value('widgets', None)
            if is_verbose_logging():
                logger.debug("Widgets snapshot on init: %r", widgets_snapshot)
            else:
                if widgets_snapshot is None:
                    logger.debug("Widgets snapshot on init: <missing>")
                elif isinstance(widgets_snapshot, dict):
                    logger.debug(
                        "Widgets snapshot on init: %d sections", len(widgets_snapshot)
                    )
                else:
                    logger.debug(
                        "Widgets snapshot on init: type=%s", type(widgets_snapshot).__name__
                    )
        except Exception:
            logger.debug("Failed to read widgets snapshot on init", exc_info=True)

        logger.info("SettingsManager initialized")

    # ------------------------------------------------------------------
    # Legacy QSettings migration
    # ------------------------------------------------------------------

    def _run_initial_migration(self, organization: str, app_name: str, storage_path: Path) -> None:
        """Perform first-run migration + logging."""

        try:
            migrated = self._migrate_from_qsettings(organization, app_name)
            if not migrated and app_name == "Dashboard" and self._storage_base_dir is None:
                migrated = self._migrate_from_qsettings(organization, "Screensaver_MC")
            if migrated:
                logger.info(
                    "Migrated legacy QSettings profile '%s/%s' into %s",
                    organization,
                    app_name,
                    storage_path,
                )
            else:
                logger.info(
                    "No legacy QSettings data detected for '%s/%s'; starting fresh JSON store",
                    organization,
                    app_name,
                )
            self._settings.update_metadata(last_migration_completed=datetime.now(UTC).isoformat().replace("+00:00", "Z"))
            self._settings.sync()
        except Exception:
            logger.exception("Failed to migrate legacy QSettings; falling back to defaults")
            self._settings.clear()
            self._settings.sync()

    def _migrate_from_qsettings(self, organization: str, app_name: str) -> bool:
        """Import legacy QSettings data into the JSON store.

        Returns True when data was migrated.
        """

        legacy = QSettings(organization, app_name)
        try:
            keys = list(legacy.allKeys())
            has_data = bool(keys)
            if not has_data:
                has_data = bool(getattr(legacy, "childGroups", lambda: [])())
            if not has_data:
                return False
        except Exception:
            logger.exception("Failed to probe legacy QSettings for migration")
            return False

        flat: Dict[str, Any] = {}
        for key in keys:
            try:
                flat[str(key)] = self._to_plain_value(legacy.value(key))
            except Exception:
                logger.debug("[MIGRATE] Failed to read legacy key %s", key, exc_info=True)

        from core.settings.legacy_setting_aliases import promote_dashboard_section
        flat, _dashboard_repaired = promote_dashboard_section(flat)
        flat, repaired_roots = promote_legacy_structured_store_shape(flat)
        if repaired_roots:
            logger.info(
                "Promoted flattened structured QSettings roots during migration: %s",
                list(repaired_roots),
            )
        raw_widget_theme = flat.get("widget_theme")
        if isinstance(raw_widget_theme, Mapping):
            promoted_widget_theme, widget_theme_repaired = (
                promote_legacy_widget_theme_state(raw_widget_theme)
            )
            if widget_theme_repaired:
                flat["widget_theme"] = promoted_widget_theme
                logger.info(
                    "Promoted retired Widget Theme material state during QSettings migration"
                )
        self._settings.replace_all(flat)
        self._settings.update_metadata(
            migrated_from="qsettings",
            migrated_at=datetime.now(UTC).isoformat().replace("+00:00", "Z"),
            legacy_profile=app_name,
        )
        self._settings.sync()
        self._write_migration_backup(flat)
        return True

    def _write_migration_backup(self, data: Mapping[str, Any]) -> None:
        try:
            backup_dir = (self._storage_path.parent / "backups").resolve()
            backup_dir.mkdir(parents=True, exist_ok=True)
            timestamp = datetime.now(UTC).strftime("%Y%m%d_%H%M%S")
            backup_path = backup_dir / f"qsettings_snapshot_{timestamp}.json"
            backup_payload = {
                "profile": self._application,
                "organization": self._organization,
                "created_at": datetime.now(UTC).isoformat().replace("+00:00", "Z"),
                "data": data,
            }
            # The shared atomic helper (temp file, fsync, atomic replace): a crash leaves no partial backup.
            from core.settings.persistence import _write_replace
            _write_replace(backup_path, json.dumps(backup_payload, indent=2, sort_keys=True).encode("utf-8"))
        except Exception:
            logger.debug("Failed to write migration backup", exc_info=True)

    def _get_default_image_folders(self) -> List[str]:
        """Get default image folders based on system.
        
        Returns user's Pictures folder if available, otherwise empty list.
        This replaces the previous hardcoded path.
        """
        # User-specific sources must remain empty by default so new installs
        # never inherit local paths. Detection of Pictures folders now happens
        # only when the user explicitly selects sources.
        return []

    @classmethod
    def _canonicalize_key(cls, key: str) -> str:
        """Require a current runtime key; retired aliases are input-only."""
        text = str(key)
        if is_legacy_setting_alias(text):
            canonical = LEGACY_DOTTED_SETTING_ALIASES[text]
            raise KeyError(
                f"Retired setting key {text!r}; use current key {canonical!r}"
            )
        if text in (LEGACY_USE_LANCZOS_KEY, LEGACY_TRANSITIONS_DETAIL_KEY, *RETIRED_ROOT_SETTING_KEYS):
            raise KeyError(f"Retired setting key {text!r}")
        return text

    def _migrate_legacy_setting_aliases(self) -> None:
        """Forward-migrate retired dotted keys to their canonical names."""
        migrated: list[tuple[str, str]] = []
        with self._lock:
            for legacy_key, canonical_key in LEGACY_DOTTED_SETTING_ALIASES.items():
                if not self._settings.contains(legacy_key):
                    continue
                legacy_value = self._settings.value(legacy_key)
                if not self._settings.contains(canonical_key):
                    self._settings.setValue(canonical_key, legacy_value)
                    migrated.append((legacy_key, canonical_key))
                self._settings.remove(legacy_key)

            if migrated:
                self._settings.sync()
                self._clear_cache_locked()

        if migrated:
            logger.info("Migrated legacy setting aliases: %s", migrated)

    def _migrate_legacy_resample_filter_before_defaults(self) -> None:
        """Promote the retired display bool before current defaults can mask it."""

        migrated = False
        with self._lock:
            if not self._settings.contains(LEGACY_USE_LANCZOS_KEY):
                return
            legacy_value = self._settings.value(LEGACY_USE_LANCZOS_KEY)
            if not self._settings.contains(RESAMPLE_FILTER_KEY):
                self._settings.setValue(
                    RESAMPLE_FILTER_KEY,
                    migrate_legacy_use_lanczos(legacy_value),
                )
            self._settings.remove(LEGACY_USE_LANCZOS_KEY)
            self._settings.sync()
            self._clear_cache_locked()
            migrated = True

        if migrated:
            logger.info(
                "Migrated retired %s to %s",
                LEGACY_USE_LANCZOS_KEY,
                RESAMPLE_FILTER_KEY,
            )

    def _migrate_legacy_transitions_detail_before_defaults(self) -> None:
        """Promote the retired Transitions 3D Detail before current defaults can mask it."""

        migrated = None
        with self._lock:
            if not self._settings.contains(LEGACY_TRANSITIONS_DETAIL_KEY):
                return
            legacy_value = self._settings.value(LEGACY_TRANSITIONS_DETAIL_KEY)
            tier = migrate_legacy_transitions_detail(legacy_value)
            if tier is not None and not self._settings.contains(SCENE3D_TRANSITIONS_DETAIL_KEY):
                self._settings.setValue(SCENE3D_TRANSITIONS_DETAIL_KEY, tier)
            self._settings.remove(LEGACY_TRANSITIONS_DETAIL_KEY)
            self._settings.sync()
            self._clear_cache_locked()
            migrated = (legacy_value, tier)

        if migrated is not None:
            logger.info(
                "Migrated retired %s=%r to %s=%r",
                LEGACY_TRANSITIONS_DETAIL_KEY,
                migrated[0],
                SCENE3D_TRANSITIONS_DETAIL_KEY,
                migrated[1] or "General",
            )

    def _migrate_widget_opacity_base_before_defaults(self) -> None:
        """Re-express a stored Widget Opacity from the new base before defaults can mask it."""

        from core.settings.widget_opacity_base_input_compat import bridge_widget_opacity_base
        with self._lock:
            raw_widgets = self._settings.value("widgets", None)
            if not isinstance(raw_widgets, Mapping):
                return
            raw_global = raw_widgets.get("global")
            if not isinstance(raw_global, Mapping):
                return
            bridged, changed = bridge_widget_opacity_base(raw_global)
            if not changed:
                return
            self._settings.setValue("widgets", {**raw_widgets, "global": bridged})
            self._settings.sync()
            self._clear_cache_locked()
        logger.info("Migrated stored Widget Opacity to the base-relative offset")

    def _migrate_visualizer_inputs_before_defaults(self) -> None:
        """Migrate the stored Visualizer section and Custom cache, at every load, before the defaults merge.

        The one profile seam of ``core.settings.visualizer_migrations`` (Settings_Architecture_For_Growth, proposal
        5): nothing after it migrates, and a hot path refuses what a migration would still read. It runs at every load,
        not only when the schema advances, so retiring a key needs no schema bump; on a current profile it changes
        nothing and writes nothing. The Custom cache's borrowed-profile bridge reads this raw section.

        A session never runs on unmigrated data. What a migration cannot consume moves out of the live data into the
        Visualizer quarantine, kept in the profile's metadata and never read by the live path: an old key no migration
        reads, the stored keys a skipped step owned (a step that refused its data, or failed twice: the owner retries a
        failure not of the data once), and Custom-cache entries too malformed to migrate. The rest of the profile loads
        migrated, nothing is lost, and the next Settings open says so once (``take_visualizer_quarantine_notice``).

        A skipped step that owns no stored key (the lender promotion, a schema-gated repair) leaves a valid section: the
        schema is not stamped, so it runs again at the next load, and the keys the defaults merge fills in its place are
        recorded (``visualizer_migration_pending``) so that rerun is not pre-empted: a recorded key still holding the
        value it was filled with is taken out before the rerun, a key the user changed since is kept.
        """
        from core.settings.defaults import get_default_settings
        from core.settings.visualizer_migrations import (
            migrate_visualizer_custom_cache,
            migrate_visualizer_section,
            quarantine_unmigrated_visualizer_input,
        )
        from core.settings.visualizer_presets import VISUALIZER_CUSTOM_STORAGE_KEY

        with self._lock:
            schema_version = self._visualizer_schema_version()
            raw_widgets = self._settings.peek("widgets", None)  # read only: the owner never changes its input
            raw_vis = raw_widgets.get("spotify_visualizer") if isinstance(raw_widgets, Mapping) else None
            raw_cache = self._settings.peek(VISUALIZER_CUSTOM_STORAGE_KEY, None)
            pending = self._settings.metadata().get(self._VISUALIZER_PENDING_METADATA_KEY)
            changed: list[str] = []
            held_section: dict[str, Any] = {}
            held_cache: dict[str, Any] = {}
            failures: list[tuple[str, str]] = []
            self._visualizer_schema_stamp_held = False
            pending = pending if isinstance(pending, Mapping) else {}
            next_pending: dict[str, Any] = {}
            with self._settings.change_set():
                if isinstance(raw_vis, Mapping):
                    source, dropped = _without_filled_keys(raw_vis, pending.get("filled"))
                    section_failures: list[tuple[str, str]] = []
                    migrated = migrate_visualizer_section(source, schema_version=schema_version,
                                                          failures=section_failures)
                    migrated, held_section = quarantine_unmigrated_visualizer_input(migrated)
                    failures += section_failures
                    if section_failures:
                        defaults = get_default_settings(self._application)["widgets"]["spotify_visualizer"]
                        next_pending["filled"] = _filled_by_defaults(migrated, defaults)
                        _restore_dropped(migrated, raw_vis, dropped)
                        next_pending["steps"] = [f"{step}: {error}" for step, error in section_failures]
                    if migrated != dict(raw_vis):
                        self._settings.setValue("widgets", {**raw_widgets, "spotify_visualizer": migrated})
                        changed.append("section")
                if isinstance(raw_cache, Mapping):
                    custom_filled = pending.get("custom_filled")
                    custom_filled = custom_filled if isinstance(custom_filled, Mapping) else {}
                    cache_source: dict[str, Any] = dict(raw_cache)
                    cache_dropped: dict[str, set[str]] = {}
                    for mode, entry in raw_cache.items():
                        if isinstance(entry, Mapping) and mode in custom_filled:
                            cache_source[mode], cache_dropped[mode] = _without_filled_keys(entry, custom_filled[mode])
                    invalid: dict[str, Any] = {}
                    cache_failures: list[tuple[str, str]] = []
                    migrated_cache: dict[str, Any] | None = None
                    for attempt in (1, 2):
                        invalid.clear()
                        cache_failures.clear()
                        try:
                            migrated_cache = migrate_visualizer_custom_cache(
                                cache_source,
                                raw_profile_source=raw_vis if isinstance(raw_vis, Mapping) else None,
                                schema_version=schema_version,
                                failures=cache_failures,
                                invalid_entries=invalid,
                            )
                            break
                        except Exception:
                            logger.exception("[VIS_MIGRATION] The stored Custom cache could not be migrated (attempt "
                                             "%d of 2)%s", attempt, "" if attempt == 2 else ": retrying once")
                    if migrated_cache is None:
                        # Failed twice: the cache is set aside whole (kept in the quarantine), the session runs without.
                        held_cache = {"*": dict(raw_cache)}
                        self._settings.remove(VISUALIZER_CUSTOM_STORAGE_KEY)
                        changed.append("Custom cache")
                    else:
                        live_cache: dict[str, Any] = {}
                        for mode, entry in migrated_cache.items():
                            if isinstance(entry, Mapping):
                                live_cache[mode], held = quarantine_unmigrated_visualizer_input(entry)
                                if held:
                                    held_cache[mode] = held
                            else:
                                live_cache[mode] = entry
                        held_cache.update(invalid)
                        failures += cache_failures
                        if cache_failures:
                            # A Custom write this session materialises each entry's missing keys from the defaults:
                            # recorded like the section's, so the next load's rerun is not pre-empted.
                            from core.settings.visualizer_presets import _filter_snapshot_payload_ownership
                            defaults = get_default_settings(self._application)["widgets"]["spotify_visualizer"]
                            next_pending["custom_filled"] = {
                                mode: _filled_by_defaults(entry, _filter_snapshot_payload_ownership(mode, defaults))
                                for mode, entry in live_cache.items() if isinstance(entry, Mapping)
                            }
                            for mode, keys in cache_dropped.items():
                                if isinstance(live_cache.get(mode), dict) and isinstance(raw_cache.get(mode), Mapping):
                                    _restore_dropped(live_cache[mode], raw_cache[mode], keys)
                            next_pending["steps"] = [*next_pending.get("steps", []),
                                                     *(f"Custom: {step}: {error}" for step, error in cache_failures)]
                        if live_cache != dict(raw_cache):
                            self._settings.setValue(VISUALIZER_CUSTOM_STORAGE_KEY, live_cache)
                            changed.append("Custom cache")
                if next_pending:
                    # A skipped step owning no stored key: the schema stays unstamped this session (every write), and
                    # what the defaults fill in its place is recorded for the next load's rerun.
                    self._visualizer_schema_stamp_held = True
                    self._settings.update_metadata(**{self._VISUALIZER_PENDING_METADATA_KEY: next_pending})
                    logger.error("[VIS_MIGRATION] Visualizer migration steps skipped for this session, run again at "
                                 "the next load: %s", next_pending["steps"])
                elif pending:
                    self._settings.update_metadata(**{self._VISUALIZER_PENDING_METADATA_KEY: None})
                if held_section or held_cache:
                    self._quarantine_visualizer_input_locked(held_section, held_cache, schema_version, failures)
            if changed or held_section or held_cache or failures:
                self._settings.sync()
                self._clear_cache_locked()
            if changed:
                logger.info("[VIS_MIGRATION] Migrated the stored Visualizer %s at load (schema %d)",
                            " and ".join(changed), schema_version)

    _VISUALIZER_PENDING_METADATA_KEY = "visualizer_migration_pending"
    # Set by the load seam when a migration step was skipped this session: the schema is not stamped (see the seam).
    _visualizer_schema_stamp_held = False

    _VISUALIZER_QUARANTINE_METADATA_KEY = "visualizer_quarantine"
    _VISUALIZER_QUARANTINE_NOTICE_METADATA_KEY = "visualizer_quarantine_notice_pending"
    # The newest records kept: a build beside this one that writes the old keys again sets them aside at each launch.
    VISUALIZER_QUARANTINE_LIMIT = 5

    def _quarantine_visualizer_input_locked(
        self, section: Mapping[str, Any], custom_cache: Mapping[str, Any], schema_version: int,
        failures: list[tuple[str, str]],
    ) -> None:
        """Keep old Visualizer input no migration consumed, apart from the live data, and ask the next Settings open to
        say so once. A record with the same content as one already kept is not added again (it moves to the newest
        place, and the user is not told twice about the same input); the newest ``VISUALIZER_QUARANTINE_LIMIT`` are
        kept."""
        meta = self._settings.metadata()
        content = {"section": dict(section), "custom_cache": dict(custom_cache)}
        kept = [record for record in list(meta.get(self._VISUALIZER_QUARANTINE_METADATA_KEY) or [])
                if isinstance(record, Mapping)]
        repeated = [record for record in kept
                    if {"section": record.get("section"), "custom_cache": record.get("custom_cache")} == content]
        kept = [record for record in kept if record not in repeated]
        kept.append({
            "at": datetime.now(UTC).isoformat().replace("+00:00", "Z"),
            "schema": schema_version,
            "failed_steps": [f"{step}: {error}" for step, error in failures],
            **content,
        })
        entries = {self._VISUALIZER_QUARANTINE_METADATA_KEY: kept[-self.VISUALIZER_QUARANTINE_LIMIT:]}
        if not repeated:
            entries[self._VISUALIZER_QUARANTINE_NOTICE_METADATA_KEY] = True
        self._settings.update_metadata(**entries)
        logger.warning("[VIS_MIGRATION] Quarantined old Visualizer input no migration could read%s: section %s, "
                       "Custom cache %s, failed steps %s", " (again)" if repeated else "", sorted(section),
                       sorted(custom_cache), failures)

    def visualizer_quarantine(self) -> list[dict[str, Any]]:
        """Every record of old Visualizer input set aside at load (oldest first; empty: none)."""
        with self._lock:
            return deepcopy(list(self._settings.metadata().get(self._VISUALIZER_QUARANTINE_METADATA_KEY) or []))

    def take_visualizer_quarantine_notice(self) -> str | None:
        """The once-only notice for input set aside at load since the last one, or None. Taking it clears it."""
        with self._lock:
            meta = self._settings.metadata()
            if not meta.get(self._VISUALIZER_QUARANTINE_NOTICE_METADATA_KEY):
                return None
            self._settings.update_metadata(**{self._VISUALIZER_QUARANTINE_NOTICE_METADATA_KEY: False})
            self._settings.sync()
        return ("Some old Visualizer settings could not be carried over to this version. They were set aside "
                "unchanged in your settings file, and the rest of your settings loaded normally.")

    def _set_defaults(self) -> None:
        """Merge every canonical product default without overwriting user state.

        The runtime store projection from :func:`get_flat_defaults` is the one
        serialization authority shared with Reset and tooling.  Do not maintain
        another top-level section allow-list or local flattening algorithm here.
        """
        from core.settings.defaults import get_flat_defaults

        canonical_store = get_flat_defaults(self._application)

        for key, value in canonical_store.items():
            if key == 'widgets' and isinstance(value, Mapping):
                # Widget merging has additional visualizer migration rules.
                self._ensure_widgets_defaults(dict(value))
                continue
            if key == 'transitions' and isinstance(value, Mapping):
                self._ensure_transitions_defaults(dict(value))
                continue
            if key in self._STRUCTURED_ROOTS and isinstance(value, Mapping):
                self._ensure_structured_root_defaults(key, value)
                continue

            if not self._settings.contains(key):
                self._settings.setValue(key, deepcopy(value))

    @staticmethod
    def _merge_missing_mapping_defaults(
        existing: Mapping[str, Any],
        defaults: Mapping[str, Any],
        *,
        path: tuple[str, ...] = (),
    ) -> tuple[Dict[str, Any], bool]:
        """Compatibility wrapper around the shared structured-default merge."""

        return merge_missing_structured_defaults(existing, defaults, path=path)


    def _ensure_structured_root_defaults(
        self,
        root: str,
        defaults: Mapping[str, Any],
    ) -> None:
        """Seed/merge one declared structured root without flattening it."""

        with self._lock:
            raw = self._settings.value(root, self._MISSING)
            if raw is self._MISSING or not isinstance(raw, Mapping):
                seeded, _changed = self._merge_missing_mapping_defaults(
                    {},
                    defaults,
                    path=(str(root),),
                )
                self._settings.setValue(root, seeded)
                return
            merged, changed = self._merge_missing_mapping_defaults(
                raw,
                defaults,
                path=(str(root),),
            )
            if changed:
                self._settings.setValue(root, merged)

    def _peek_locked(self, key: str, default: Any = None) -> Any:
        """Read a stored value without copying it (read-only use, under the lock)."""
        peek = getattr(self._settings, "peek", None)
        return peek(key, default) if peek is not None else self._settings.value(key, default)

    def prepare_visualizer_section_for_write(self, section: Mapping[str, Any]) -> Dict[str, Any]:
        """Normalize a UI merge and remember a private canonical value for its subsequent write.

        The caller owns the returned mapping, including its nested values. A later write still goes through
        normal admission: mutations or a changed preset catalogue invalidate canonical reuse.
        """
        # The pass is a pure function of ``section`` and the catalogue, so it runs outside the store's lock (a preset
        # click prepares on the GUI thread; other threads' settings reads must not wait the pass out); only the
        # memo is recorded under it.
        canonical, write_pair = _prepare_visualizer_section(section)
        with self._lock:
            self._record_visualizer_write_pair_locked(write_pair)
        return canonical

    def _record_visualizer_write_pair_locked(self, write_pair: tuple | None) -> None:
        """Remember a prepared (catalogue, private canonical) section for the next write to derive from; None (the
        catalogue changed while it was prepared) forgets the store's pair instead of labelling it wrongly."""
        if write_pair is not None:
            catalogue, private = write_pair
            _VISUALIZER_NORMALIZATION_MEMOS[self._settings] = (catalogue, ((private, private),))
        else:
            _VISUALIZER_NORMALIZATION_MEMOS.pop(self._settings, None)

    def prepare_visualizer_preset_steps(self, mode: str, directions: tuple[int, ...] = (1, -1)) -> int:
        """Resolve the preset steps ``mode``'s next click may make from the stored section now, for that click to take
        (``take_prepared_visualizer_preset_step``; ``core.settings.visualizer_prepared_steps``). For a worker thread:
        the resolution runs outside the store's lock on private copies; a step is kept only if the stored section,
        Custom cache, catalogue and abilities it was resolved from are still current. Steps already prepared from the
        current inputs are not resolved again. Returns how many steps were prepared."""
        from core.settings.visualizer_mode_activation import inputs_token
        from core.settings.visualizer_presets import VISUALIZER_CUSTOM_STORAGE_KEY
        from core.settings.visualizer_runtime_preset_cycle import resolve_next_visualizer_runtime_preset

        mode_key = str(mode)
        with self._lock:
            widgets = self._peek_locked('widgets')
            section = widgets.get('spotify_visualizer') if isinstance(widgets, Mapping) else None
            # Compared by identity, so an absent cache is None here (a default {} would be a new object every read).
            custom = self._peek_locked(VISUALIZER_CUSTOM_STORAGE_KEY)
            if not isinstance(section, Mapping) or not isinstance(custom, (Mapping, type(None))):
                return 0
            steps = _VISUALIZER_PREPARED_STEPS.get(self._settings)
            if steps is None:
                steps = _VISUALIZER_PREPARED_STEPS[self._settings] = PreparedPresetSteps()
            token = inputs_token()
            missing = steps.missing(section, custom, token, mode_key, tuple(directions))
            if not missing:
                return 0
        # Copied outside the lock (a stored value is never changed in place, so the peeked objects hold still); the
        # resolution never changes its inputs (``visualizer_runtime_preset_cycle``), so both directions read one copy.
        section_copy = self._plain_copy(section)
        custom_copy = {} if custom is None else self._plain_copy(custom)
        prepared = 0
        for direction in missing:
            pairs: list[tuple | None] = []

            def normalize(candidate: Mapping[str, Any]) -> Dict[str, Any]:
                canonical, write_pair = _prepare_visualizer_section(candidate)
                pairs.append(write_pair)
                return canonical

            try:
                target = resolve_next_visualizer_runtime_preset(
                    section_copy, custom_copy, mode=mode_key, direction=direction, normalize_section=normalize,
                )
                activation, model = resolve_visualizer_mode_activation(target.visualizer_config, target.mode)
            except (TypeError, ValueError, KeyError, RuntimeError):
                # No step to prepare (a mode with one drawable preset or none authored, a malformed section): the
                # click resolves it, and reports it, itself.
                continue
            step = PreparedPresetStep(target, activation, model, pairs[-1] if pairs else None)
            with self._lock:
                widgets = self._peek_locked('widgets')
                current = widgets.get('spotify_visualizer') if isinstance(widgets, Mapping) else None
                if (current is not section or self._peek_locked(VISUALIZER_CUSTOM_STORAGE_KEY) is not custom
                        or not same_inputs_token(inputs_token(), token)):
                    return prepared          # a write or a catalogue change came first: nothing prepared is current
                steps.offer(section, custom, token, mode_key, direction, step)
            prepared += 1
        return prepared

    def take_prepared_visualizer_preset_step(self, mode: str, direction: int) -> PreparedPresetStep | None:
        """The preset step ``prepare_visualizer_preset_steps`` resolved for ``mode`` and ``direction``, while the
        stored section, Custom cache, catalogue and abilities are the ones it was resolved from; None otherwise (the
        click resolves it then). Taken once; the click hands it to ``adopt_prepared_visualizer_preset_step`` once the
        owner accepts it."""
        from core.settings.visualizer_mode_activation import inputs_token
        from core.settings.visualizer_presets import VISUALIZER_CUSTOM_STORAGE_KEY

        with self._lock:
            steps = _VISUALIZER_PREPARED_STEPS.get(self._settings)
            if steps is None:
                return None
            widgets = self._peek_locked('widgets')
            section = widgets.get('spotify_visualizer') if isinstance(widgets, Mapping) else None
            custom = self._peek_locked(VISUALIZER_CUSTOM_STORAGE_KEY)
            return steps.take(section, custom, inputs_token(), str(mode), int(direction))

    def adopt_prepared_visualizer_preset_step(self, step: PreparedPresetStep) -> None:
        """An accepted click's step: its completion's write derives from the step's canonical section, as a click
        that prepared its own would (``prepare_visualizer_section_for_write``). Only once accepted: a click the owner
        refuses (an activation still in flight) leaves the pair that activation's completion derives from."""
        with self._lock:
            self._record_visualizer_write_pair_locked(step.write_pair)

    def _normalize_visualizer_section_locked(self, section: Mapping[str, Any]) -> Dict[str, Any]:
        """The canonical Visualizer section, re-normalising only what changed since a known canonical one.

        A whole-section normalisation costs 15-27 ms on a real profile; a display move's Save changes only the
        widget's route (1C.2). When the section differs from a remembered (input, canonical) pair of this store
        only in key-local settings, the canonical section is derived from that pair; otherwise it is normalised
        whole. The pairs hold only for the preset catalogue they were made under.
        """
        derived = self._derive_visualizer_section_locked(section)
        if derived is not None:
            return derived
        return normalize_visualizer_section_mapping(section, apply_preset_overlay=False)

    def _derive_visualizer_section_locked(self, section: Mapping[str, Any]) -> Dict[str, Any] | None:
        """The canonical section derived from a remembered (input, canonical) pair of this store under the current
        preset catalogue, or None when none covers ``section`` (the caller then normalises whole)."""
        memo = _VISUALIZER_NORMALIZATION_MEMOS.get(self._settings)
        if memo is None:
            return None
        try:
            catalogue = catalogue_state()
        except Exception:
            return None
        if catalogue != memo[0]:
            return None
        for base_in, base_out in memo[1]:
            derived = normalize_visualizer_section_from_canonical(base_in, base_out, section)
            if derived is not None:
                return derived
        return None

    def _remember_canonical_visualizer_section_locked(
        self, pairs: tuple[tuple[Mapping[str, Any], Mapping[str, Any]], ...],
    ) -> None:
        """Remember (input, canonical) Visualizer sections no one changes (stored objects or private copies).

        A canonical section is its own normalisation (the normaliser is idempotent), so the stored result of a
        widgets write is remembered as (stored, stored).
        """
        try:
            catalogue = catalogue_state()
        except Exception:
            _VISUALIZER_NORMALIZATION_MEMOS.pop(self._settings, None)
            return
        _VISUALIZER_NORMALIZATION_MEMOS[self._settings] = (catalogue, pairs)

    def _seed_visualizer_normalization_memo(self) -> None:
        """At load, remember the stored Visualizer section's normalisation once per store (a lifecycle cost), so
        the first widgets write of a session (a display move's Save) derives its section instead of paying for it."""
        with self._lock:
            if self._settings in _VISUALIZER_NORMALIZATION_MEMOS:
                return
            widgets = self._peek_locked('widgets')
            stored = widgets.get('spotify_visualizer') if isinstance(widgets, Mapping) else None
            if not isinstance(stored, Mapping):
                return
            # The canonical section shares every value it has in common with the stored one (the stored section
            # itself when it is already canonical), so a write derived from it shares them with the store too.
            canonical = share_unchanged(
                stored, normalize_visualizer_section_mapping(stored, apply_preset_overlay=False),
            )
            self._remember_canonical_visualizer_section_locked(((stored, canonical), (canonical, canonical)))

    def _store_widgets_root_locked(self, value: Any) -> Dict[str, Any]:
        """Persist the canonical widgets root under the current lock.

        The returned root is the caller's, but parts of it may be the store's own values (a derived Visualizer
        section shares the canonical one's; ``get_widgets_map_to_write`` shares everything below the sections):
        read it, or publish a copy of it (``_published_widgets``), never change a value inside its sections in place.
        """
        widgets_dict = dict(value) if isinstance(value, Mapping) else {}
        vis_section = widgets_dict.get("spotify_visualizer")
        if isinstance(vis_section, Mapping):
            widgets_dict["spotify_visualizer"] = self._normalize_visualizer_section_locked(vis_section)
        from core.settings.monitor_routes import (
            BINDINGS_KEY, current_screen_identities, reconcile_monitor_bindings,
        )
        previous = self._peek_locked('widgets', {})
        widgets_dict[BINDINGS_KEY] = reconcile_monitor_bindings(
            widgets_dict,
            previous if isinstance(previous, Mapping) else {},
            current_screen_identities(),
        )
        changed = self._settings.setValue('widgets', widgets_dict)
        if isinstance(vis_section, Mapping) and changed is True:
            # The store now holds its own copy of this canonical section (an unchanged write keeps the old one,
            # equal but not necessarily of the same types, so it is not remembered).
            stored = self._peek_locked('widgets', {})
            stored = stored.get('spotify_visualizer') if isinstance(stored, Mapping) else None
            if isinstance(stored, Mapping):
                self._remember_canonical_visualizer_section_locked(((stored, stored),))
        return widgets_dict

    @staticmethod
    def _published_widgets(widgets: Any) -> Any:
        """The widgets root handed to change listeners: their own copy (``_store_widgets_root_locked``'s result
        shares values with the store, which listeners may keep or change). A silent write publishes nothing and
        copies nothing."""
        return deepcopy(widgets)

    def _store_transitions_root_locked(self, value: Any) -> Dict[str, Any]:
        """Persist the canonical transitions root under the current lock."""
        transitions_dict = dict(value) if isinstance(value, Mapping) else {}
        self._settings.setValue('transitions', transitions_dict)
        return transitions_dict

    def _visualizer_schema_version(self) -> int:
        """Return the persisted visualizer schema version from metadata."""
        try:
            raw = self._settings.metadata().get(self._VISUALIZER_SCHEMA_METADATA_KEY, 0)
            return int(raw)
        except Exception:
            return 0

    def _mark_visualizer_schema_current_locked(self) -> None:
        """Record that persisted visualizer settings match the current schema: never while a load migration step was
        skipped this session (the stamp would stop it running again at the next load; any write stamps)."""
        if self._visualizer_schema_stamp_held or self._visualizer_schema_version() >= self._VISUALIZER_SCHEMA_VERSION:
            return
        self._settings.update_metadata(
            **{self._VISUALIZER_SCHEMA_METADATA_KEY: self._VISUALIZER_SCHEMA_VERSION}
        )

    def _widget_capability_schema_version(self) -> int:
        """Return the persisted widget-capability schema version."""

        try:
            raw = self._settings.metadata().get(
                self._WIDGET_CAPABILITY_SCHEMA_METADATA_KEY,
                0,
            )
            return int(raw)
        except Exception:
            return 0

    def _mark_widget_capability_schema_current_locked(self) -> None:
        """Record that persisted widget-family admission state is current."""

        if (
            self._widget_capability_schema_version()
            >= self._WIDGET_CAPABILITY_SCHEMA_VERSION
        ):
            return
        self._settings.update_metadata(
            **{
                self._WIDGET_CAPABILITY_SCHEMA_METADATA_KEY: (
                    self._WIDGET_CAPABILITY_SCHEMA_VERSION
                )
            }
        )

    def _run_persisted_widget_capability_schema_migrations(self) -> None:
        """Migrate formerly hidden family activation without overriding future choices.

        System Stats originally entered canonical defaults while its family and
        Settings page were still launch-gated. SettingsManager consequently
        persisted ``family_activation.system_stats=False`` even though no user
        could make that choice. Version 1 admits the now-public family once.
        Later deliberate deactivation is preserved because the metadata marker
        prevents this migration from running again.
        """

        with self._lock:
            schema_version = self._widget_capability_schema_version()
            if schema_version >= self._WIDGET_CAPABILITY_SCHEMA_VERSION:
                return

            widgets = self._settings.value("widgets", {})
            if isinstance(widgets, Mapping):
                widgets_dict = deepcopy(dict(widgets))
                activation = widgets_dict.get("family_activation", {})
                activation_dict = (
                    dict(activation) if isinstance(activation, Mapping) else {}
                )
                if activation_dict.get("system_stats") is not True:
                    activation_dict["system_stats"] = True
                    widgets_dict["family_activation"] = activation_dict
                    self._store_widgets_root_locked(widgets_dict)
                    logger.info(
                        "Activated the now-public System Stats family for an existing profile"
                    )

            self._mark_widget_capability_schema_current_locked()
            self._settings.sync()
            self._clear_cache_locked()

    def _normalize_persisted_widget_capability_state(self) -> None:
        """Durably repair invalid persisted widget-family capability deps at load.

        A persisted/migrated state that violates a family dependency — most
        importantly ``media=False`` with ``visualizers`` still activated (or its
        activation key missing, which resolves to activated) — must not remain
        latent, or a later Media reactivation would silently re-enable
        Visualizers. This runs the ONE canonical dependency authority
        (``capability_activation.normalize_widget_capability_state``) over the
        current widgets root after defaults have been merged, and persists any
        repair through the low-level store (no ``settings_changed`` emission, so
        no signal/save recursion even if a Settings dialog is later open). It
        never introduces a second dependency rule and never auto-activates a
        dependency (Media is never turned back on to satisfy Visualizers).
        """
        import copy as _copy
        from core.settings.capability_activation import (
            normalize_widget_capability_state,
        )

        with self._lock:
            widgets = self._settings.value('widgets', {})
            if not isinstance(widgets, Mapping):
                return
            widgets_copy = _copy.deepcopy(dict(widgets))
            if not normalize_widget_capability_state(widgets_copy):
                return
            self._store_widgets_root_locked(widgets_copy)
            self._settings.sync()
            self._clear_cache_locked()
            logger.info(
                "Repaired persisted widget capability dependency state "
                "(e.g. media=False forces visualizers=False)"
            )

    def _run_persisted_visualizer_schema_migrations(self) -> None:
        """Normalize persisted visualizer settings only when schema advances."""
        with self._lock:
            schema_version = self._visualizer_schema_version()
            if schema_version >= self._VISUALIZER_SCHEMA_VERSION or self._visualizer_schema_stamp_held:
                return

            # The normalised data and its stamp are one change set: one revision, one admitted snapshot. The data was
            # migrated at this load (``_migrate_visualizer_inputs_before_defaults``); this is its one whole
            # normalisation for the advanced schema.
            with self._settings.change_set():
                widgets = self._settings.value('widgets', {})
                if isinstance(widgets, Mapping):
                    widgets_dict = dict(widgets)
                    vis_section = widgets_dict.get('spotify_visualizer')
                    if isinstance(vis_section, Mapping):
                        normalized_vis = normalize_visualizer_section_mapping(
                            vis_section,
                            apply_preset_overlay=False,
                        )
                        if dict(vis_section) != normalized_vis:
                            widgets_dict['spotify_visualizer'] = normalized_vis
                            self._store_widgets_root_locked(widgets_dict)

                if schema_version < self._VISUALIZER_SCHEMA_VERSION:
                    from core.settings.visualizer_presets import (
                        normalize_visualizer_custom_snapshot_cache,
                    )

                    raw_cache = self._settings.value('visualizer_custom_presets', None)
                    if raw_cache is not None:
                        try:
                            normalized_cache = normalize_visualizer_custom_snapshot_cache(raw_cache)
                        except (TypeError, ValueError):
                            logger.warning(
                                "[VIS_PRESETS] Refusing malformed Custom-cache migration",
                                exc_info=True,
                            )
                            raise
                        if dict(raw_cache) != normalized_cache:
                            self._settings.setValue(
                                'visualizer_custom_presets',
                                normalized_cache,
                            )

                self._mark_visualizer_schema_current_locked()
            self._settings.sync()

    def _ensure_transitions_defaults(self, default_transitions: Dict[str, Any]) -> None:
        with self._lock:
            raw_transitions = self._settings.value('transitions', None)
            if isinstance(raw_transitions, Mapping):
                transitions: Dict[str, Any] = dict(raw_transitions)
            else:
                transitions = {}

            transitions, changed = strip_retired_transition_settings(transitions)

            def merge(existing: Dict[str, Any], defaults_map: Mapping[str, Any]) -> bool:
                changed = False
                for k, v in defaults_map.items():
                    if k not in existing:
                        existing[k] = deepcopy(v)
                        changed = True
                        continue
                    if isinstance(v, Mapping) and isinstance(existing.get(k), Mapping):
                        child = dict(existing[k])
                        if merge(child, v):
                            existing[k] = child
                            changed = True
                return changed

            changed = merge(transitions, default_transitions) or changed
            if changed or not isinstance(raw_transitions, Mapping):
                self._store_transitions_root_locked(transitions)
                self._settings.sync()

    def _ensure_widgets_defaults(self, default_widgets: Dict[str, Any]) -> None:
        """Ensure the canonical widgets map exists and is merged with defaults.

        This helper is similar in spirit to _ensure_media_defaults but operates
        on the entire widgets map in one place so that new widget sections and
        style keys are added without overwriting any existing user choices.
        """

        with self._lock:
            raw_widgets = self._settings.value('widgets', None)
            if isinstance(raw_widgets, Mapping):
                widgets: Dict[str, Any] = dict(raw_widgets)
            else:
                widgets = {}

            changed = False

            for section_name, section_defaults in default_widgets.items():
                existing_section = widgets.get(section_name)
                if isinstance(existing_section, Mapping):
                    # Fill in any missing keys for this section, preserving
                    # the user's existing values even when QSettings returns
                    # a mapping type that is not a plain dict.
                    section_dict = dict(existing_section)
                    # The Visualizer section was migrated before this merge
                    # (``_migrate_visualizer_inputs_before_defaults``): a default fills only what is missing.
                    for k, v in section_defaults.items():
                        if k not in section_dict:
                            section_dict[k] = v
                            changed = True
                    if section_name == 'spotify_visualizer':
                        # A stored preset reference the catalogue no longer resolves (removed, renamed or
                        # renumbered presets) falls back at the owner and is repaired here, once (1C.1).
                        from core.settings.visualizer_preset_indices import repair_preset_references
                        repaired = repair_preset_references(section_dict)
                        if repaired != section_dict:
                            section_dict = repaired
                            changed = True
                    widgets[section_name] = section_dict
                else:
                    # Entire section missing or invalid – adopt defaults.
                    section_dict = dict(section_defaults)
                    if section_name == 'spotify_visualizer':
                        section_dict = normalize_visualizer_section_mapping(
                            section_dict,
                            apply_preset_overlay=False,
                            resolve_preset_indices=False,
                        )
                    widgets[section_name] = section_dict
                    changed = True

            if not isinstance(raw_widgets, Mapping):
                self._store_widgets_root_locked(widgets)
                self._settings.sync()
            elif changed:
                self._settings.setValue('widgets', widgets)
                self._settings.sync()

    def get_widget_defaults(self, section: str) -> Dict[str, Any]:
        """Return the canonical default config for a widget section.

        This helper mirrors the structures used in ``_set_defaults()`` for the
        ``widgets`` map but does not read from or modify QSettings, so it is
        safe for UI code to call when it needs a fresh baseline.
        """

        # Import canonical defaults to ensure consistency
        from core.settings.defaults import get_default_settings
        defaults = get_default_settings(self._application)
        widgets_defaults = defaults['widgets']

        key = str(section) if section is not None else ''
        base = widgets_defaults.get(key, {})
        return dict(base) if isinstance(base, Mapping) else {}
                
    def get(self, key: str, default: Any = _NO_EXPLICIT_DEFAULT) -> Any:
        """Get a setting value through the canonical product-default authority.

        For a persisted product key present in the canonical defaults/profile
        overlay, that canonical value is *always* the missing-value default. Any
        historical call-site literal passed as ``default`` is deliberately ignored
        for canonical product keys so it cannot become a shadow authority.

        Explicit defaults remain meaningful only for intentionally non-product
        runtime/session keys that have no canonical default.
        """
        key = self._canonicalize_key(key)
        default_was_explicit = default is not _NO_EXPLICIT_DEFAULT
        canonical_default = get_canonical_default(
            key,
            self._application,
            missing=self._MISSING,
        )
        canonical_key = canonical_default is not self._MISSING
        if canonical_key:
            default = canonical_default
        elif not default_was_explicit:
            default = None

        with self._lock:
            # Canonical product keys have one stable cache identity regardless of
            # obsolete caller literals. Transient/session keys retain the caller's
            # explicit-default identity.
            cache_default_key = "canonical" if canonical_key else id(default)
            cache_key = f"{key}:{cache_default_key}"
            if self._cache_enabled:
                with self._cache_lock:
                    cached = self._cache.get(cache_key, self._MISSING)
                if cached is not self._MISSING:
                    return cached

            # A nested value is the stored object itself (never changed in place, ``JsonSettingsStore.peek``),
            # copied once here: a mapping as plain containers, anything else deep-copied. It used to be deep-copied
            # and then rebuilt as plain containers, two copies of every nested value (~8.5 ms a Visualizer section).
            stored = self._peek_structured_value_locked(key)
            if stored is not self._MISSING:
                if isinstance(stored, Mapping):
                    return self._plain_copy(stored)
                value = deepcopy(stored)
            else:
                value = self._settings.value(key, default)

            if isinstance(value, Mapping):
                return self._plain_copy(value)

            # Some QSettings backends (notably on Windows) round-trip
            # QVariantList items as strings. Normalize critical list-valued
            # settings before publishing them to the shared cache.
            dotted = str(key) if key is not None else ""
            if dotted == "display.show_on_monitors" and isinstance(value, list):
                coerced: list[Any] = []
                for item in value:
                    try:
                        coerced.append(int(item))
                    except Exception as exc:
                        logger.debug(
                            "[SETTINGS] Exception suppressed: %s",
                            exc,
                            exc_info=True,
                        )
                        coerced.append(item)
                if self._cache_enabled:
                    with self._cache_lock:
                        self._cache[cache_key] = coerced
                return coerced

            # Cache the result before releasing the shared store operation
            # lock so a peer mutation cannot invalidate and then be followed
            # by this older read repopulating the cache.
            if self._cache_enabled:
                with self._cache_lock:
                    self._cache[cache_key] = value
            return value
    
    @staticmethod
    def to_bool(value: Any, default: bool = False) -> bool:
        """Normalize a stored setting value to bool.
        
        Accepts common string forms ("true", "1", "yes", "on") as True and
        ("false", "0", "no", "off") as False. Falls back to bool(value) or
        the provided default when the value cannot be interpreted.
        """
        if isinstance(value, bool):
            return value
        if isinstance(value, str):
            v = value.strip().lower()
            if v in ("true", "1", "yes", "on"):
                return True
            if v in ("false", "0", "no", "off"):
                return False
            return default
        if value is None:
            return default
        if isinstance(value, (int, float)):
            return bool(value)
        return bool(value)

    def get_bool(self, key: str, default: bool = False) -> bool:
        """Return a bool using the canonical product default when one exists.

        The explicit *default* remains available for transient/session keys only;
        persisted product booleans cannot acquire a second fallback authority here.
        """
        canonical = get_canonical_default(
            self._canonicalize_key(key),
            self._application,
            missing=self._MISSING,
        )
        bool_default = canonical if isinstance(canonical, bool) else bool(default)
        # For persisted product booleans, the canonical value must also be the
        # storage-read default. Otherwise a missing canonical-True key first
        # becomes the method signature's False before coercion can repair it.
        read_default = bool_default if isinstance(canonical, bool) else bool(default)
        raw = self.get(key, read_default)
        return self.to_bool(raw, bool_default)

    def get_application_name(self) -> str:
        """Return the resolved application profile owned by this manager."""
        return self._application

    def get_storage_path(self) -> Path:
        """Return the active JSON settings file path."""
        return self._storage_path

    def get_settings_dir(self) -> Path:
        """Return the directory containing the active settings profile."""
        return self._storage_path.parent

    def get_storage_root(self) -> Optional["StorageRoot"]:
        """Return the explicit data root of an isolated manager, else ``None``.

        A manager built with ``storage_base_dir`` owns every credential, cache
        and state path beside its settings file. ``None`` means production
        resolution by the canonical storage resolver.
        """
        if self._storage_base_dir is None:
            return None
        from core.settings.storage_paths import StorageRoot

        return StorageRoot(self.get_settings_dir())

    def get_organization_name(self) -> str:
        """Return the organization identity owned by this manager."""
        return self._organization

    @staticmethod
    def _plain_copy(value: Any) -> Any:
        """One copy of a value for a caller to keep or change, in one pass: every mapping a new plain dict, every list
        a new list, plain scalars as they are (immutable), anything else deep-copied. The same result as
        ``_to_plain_value(deepcopy(value))``, which copied every nested value twice."""
        cls = type(value)
        copy = SettingsManager._plain_copy
        if cls is dict:
            return {key: item if type(item) in _PLAIN_SCALARS else copy(item) for key, item in value.items()}
        if cls is list:
            return [item if type(item) in _PLAIN_SCALARS else copy(item) for item in value]
        if cls in _PLAIN_SCALARS:
            return value
        if isinstance(value, Mapping):
            return {key: copy(item) for key, item in value.items()}
        if isinstance(value, list):
            return [copy(item) for item in value]
        return deepcopy(value)

    @staticmethod
    def _to_plain_value(value: Any) -> Any:
        if isinstance(value, Mapping):
            return {k: SettingsManager._to_plain_value(v) for k, v in value.items()}
        if isinstance(value, list):
            return [SettingsManager._to_plain_value(v) for v in value]
        return value

    def _coerce_import_value(self, key: str, value: Any) -> Any:
        """Coerce one imported leaf from its canonical schema value.

        Type policy comes from the canonical defaults/profile overlay rather than a
        hand-maintained key list. Unknown/session keys remain transport-transparent.
        Invalid canonical product values fall back to the canonical value.
        """

        dotted = self._canonicalize_key(str(key) if key is not None else "")
        canonical = get_canonical_default(
            dotted,
            self._application,
            missing=self._MISSING,
        )
        if canonical is self._MISSING:
            return self._to_plain_value(value)

        try:
            if dotted == "display.show_on_monitors":
                from core.settings.display_selection import normalize_selection
                selection = normalize_selection(value)
                if selection is None:
                    logger.warning("[DISPLAY_SELECTION] Invalid imported selection %r; repairing through profile default", value)
                    return deepcopy(canonical)
                return selection
            if dotted == RESAMPLE_FILTER_KEY:
                return normalize_resample_filter(value, fallback=canonical)
            if isinstance(canonical, bool):
                return self.to_bool(value, default=canonical)
            if isinstance(canonical, int) and not isinstance(canonical, bool):
                return int(value)
            if isinstance(canonical, float):
                return float(value)
            if isinstance(canonical, str):
                return canonical if value is None else str(value)
            if isinstance(canonical, list):
                if isinstance(value, (list, tuple)):
                    return [self._to_plain_value(item) for item in value]
                return deepcopy(canonical)
            if isinstance(canonical, Mapping):
                if isinstance(value, Mapping):
                    return self._to_plain_value(value)
                return deepcopy(canonical)
            # ``None`` deliberately means the canonical schema does not constrain
            # the payload type (for example Use Theme / optional values).
            if canonical is None:
                return self._to_plain_value(value)
        except (TypeError, ValueError, OverflowError):
            logger.debug(
                "Failed to coerce SST value for %s=%r; using canonical default",
                dotted,
                value,
                exc_info=True,
            )
            return deepcopy(canonical)

        return self._to_plain_value(value)

    def set(self, key: str, value: Any, *, emit_change: bool = True) -> None:
        """
        Set a setting value.
        
        Args:
            key: Setting key in dot notation
            value: Value to set
        """
        key = self._canonicalize_key(key)
        # Publication means change (AC-07): a write the store drops as unchanged
        # publishes nothing (every mutation path here: set, set_section, remove,
        # the typed Visualizer writes). Resets ('*') and imports always publish.
        if key == "display" and isinstance(value, Mapping):
            # A whole display section is one store transaction: publish only
            # after selection and its physical bindings are both coherent.
            from core.settings.display_selection import normalize_selection, selection_bindings, SELECTION_KEY, BINDINGS_KEY
            from core.settings.monitor_routes import current_screen_identities
            with self._lock:
                revision = self._store_state_revision()
                updates = {f"display.{leaf}": item for leaf, item in value.items()}
                previous = {leaf: self.get(leaf) for leaf in updates}
                if SELECTION_KEY in updates:
                    selection = normalize_selection(updates[SELECTION_KEY])
                    if selection is None:
                        logger.warning("[DISPLAY_SELECTION] Invalid section selection %r; repairing through profile default", updates[SELECTION_KEY])
                        selection = require_canonical_default(SELECTION_KEY, self._application)
                    updates[SELECTION_KEY] = selection
                    updates[BINDINGS_KEY] = selection_bindings(
                        selection, value.get("monitor_bindings", {}), current_screen_identities(),
                        explicit="monitor_bindings" not in value,
                    )
                elif BINDINGS_KEY in updates:
                    updates[BINDINGS_KEY] = selection_bindings(self.get(SELECTION_KEY), updates[BINDINGS_KEY], current_screen_identities())
                with self._settings.change_set():
                    for leaf, item in updates.items():
                        self._settings.setValue(leaf, item)
                self._invalidate_cache_for_key_locked("display")
                self._settings.sync()
                changed = self._store_changed_since(revision)
            if emit_change and changed:
                for leaf, item in updates.items():
                    self._publish_store_change(leaf, item, previous.get(leaf))
            return
        with self._lock:
            revision = self._store_state_revision()
            # One ``set`` is one committed change set (``show_on_monitors`` names its derived bindings too).
            with self._settings.change_set():
                if key == "display.monitor_bindings":
                    from core.settings.display_selection import selection_bindings
                    from core.settings.monitor_routes import current_screen_identities
                    value = selection_bindings(self.get("display.show_on_monitors"), value, current_screen_identities())
                if key == "display.show_on_monitors":
                    from core.settings.display_selection import normalize_selection, selection_bindings, BINDINGS_KEY
                    from core.settings.monitor_routes import current_screen_identities
                    normalized = normalize_selection(value)
                    if normalized is None:
                        logger.warning("[DISPLAY_SELECTION] Invalid selection %r; repairing through profile default", value)
                        normalized = require_canonical_default(key, self._application)
                    value = normalized
                    self._settings.setValue(BINDINGS_KEY, selection_bindings(value, {}, current_screen_identities(), explicit=True))
                handled, old_value = self._set_structured_value_locked(key, value)
                if not handled:
                    if key == "widgets" and isinstance(value, Mapping):
                        old_value = self._settings.value(key)
                        value = self._store_widgets_root_locked(dict(value))
                        self._mark_visualizer_schema_current_locked()
                    elif key == "transitions" and isinstance(value, Mapping):
                        old_value = self._settings.value(key)
                        value = self._store_transitions_root_locked(dict(value))
                    else:
                        old_value = self._settings.value(key)
                        self._settings.setValue(key, value)

            # Invalidate cache entries for this key/root (P2 optimization)
            self._invalidate_cache_for_key_locked(key)

            # Every semantic mutation enters the process-owned ordered writer.
            # Complete pending snapshots from this same store may coalesce;
            # in-memory visibility, cache invalidation, and notification do not.
            self._settings.sync()
            changed = self._store_changed_since(revision)

        if not changed:
            logger.debug("Setting unchanged, not published: %s", key)
            return
        if emit_change:
            self._publish_store_change(
                key, self._published_widgets(value) if key == "widgets" else value, old_value,
            )

        # Compact logging by default so large nested maps (e.g. 'widgets') do not flood the log. Verbose logging adds
        # the changed paths with their old and new values, never whole maps: the logger's record snapshot walked and
        # stringified every leaf on the calling (GUI) thread (``core.settings.change_text``).
        if is_verbose_logging():
            logger.debug("Setting changed: %s: %s", key, describe_change(old_value, value))
        else:
            logger.debug("Setting changed: %s", key)

    def replace_visualizer_runtime_preset_state(
        self,
        visualizer_section: Mapping[str, Any],
        custom_presets: Mapping[str, Any],
    ) -> None:
        """Atomically persist one runtime preset result and its Custom cache.

        H8 must replace only the ``spotify_visualizer`` child while preserving
        Media and every other widget sibling.  The dedicated Custom-cache root
        is the sole companion write.  Both mappings enter the ordered writer in
        one store revision so a restart cannot observe half of the preset move.
        """

        normalized_section, normalized_cache = self._normalized_runtime_preset_state(visualizer_section, custom_presets)

        with self._lock:
            revision = self._store_state_revision()
            # A stored value is never changed in place (``JsonSettingsStore.peek``) and the store keeps none of the
            # containers it is handed (``setValue``), so the write reads and hands over without copying: the old
            # values stay as they were read after the write replaces them. Only what listeners get is copied, and
            # only when the write changed something (it copied the whole widgets root, the section three times and
            # the Custom cache twice on every preset click).
            raw_widgets = self._peek_locked('widgets', {})
            widgets = dict(raw_widgets) if isinstance(raw_widgets, Mapping) else {}
            old_section = widgets.get('spotify_visualizer')
            old_cache = self._peek_locked('visualizer_custom_presets', {})
            widgets['spotify_visualizer'] = normalized_section
            with self._settings.change_set():
                self._store_widgets_root_locked(widgets)
                self._settings.setValue('visualizer_custom_presets', normalized_cache)
                self._mark_visualizer_schema_current_locked()
            self._invalidate_cache_for_key_locked('widgets.spotify_visualizer')
            self._invalidate_cache_for_key_locked('visualizer_custom_presets')
            self._settings.sync()
            changed = self._store_changed_since(revision)

        if not changed:
            return
        self._publish_store_change(
            'widgets.spotify_visualizer',
            deepcopy(normalized_section),
            deepcopy(old_section),
        )
        if old_cache != normalized_cache:
            self._publish_store_change(
                'visualizer_custom_presets',
                deepcopy(normalized_cache),
                deepcopy(old_cache),
            )
        logger.info(
            "[VIS_PRESETS] Persisted runtime visualizer child and Custom cache"
        )

    def _normalized_runtime_preset_state(
        self, visualizer_section: Mapping[str, Any], custom_presets: Mapping[str, Any],
    ) -> tuple[Dict[str, Any], Dict[str, Any]]:
        """The section and Custom cache a runtime preset write stores (any thread: reads take the lock)."""
        if not isinstance(visualizer_section, Mapping):
            raise TypeError("visualizer_section must be a mapping")
        if not isinstance(custom_presets, Mapping):
            raise TypeError("custom_presets must be a mapping")

        from core.settings.visualizer_presets import (
            normalize_visualizer_custom_snapshot_cache,
        )

        # A step resolved through the store's preparation (``prepare_visualizer_section_for_write``) is derived from
        # the canonical section the store remembered for it; anything else is normalised whole, as before.
        with self._lock:
            normalized_section = self._derive_visualizer_section_locked(visualizer_section)
        if normalized_section is None:
            normalized_section = normalize_visualizer_section_mapping(
                dict(visualizer_section),
                apply_preset_overlay=False,
                resolve_preset_indices=False,
            )
        with self._lock:
            stored_cache = self._peek_locked('visualizer_custom_presets', {})
        # Only snapshots that differ from the stored ones are normalized again.
        normalized_cache = normalize_visualizer_custom_snapshot_cache(
            custom_presets,
            unchanged_from=stored_cache if isinstance(stored_cache, Mapping) else None,
        )
        return normalized_section, normalized_cache

    def write_visualizer_view(self, mode: str, values: Mapping[str, Any]) -> Dict[str, Any]:
        """Store one camera view (an orbit save, a camera reset): a handful of the Visualizer section's own keys.

        ``values`` is the mode's whole pose and, optionally, its lens/eye-offset keys
        (``core.settings.visualizer_view_orbit.visualizer_view_keys``). Each is admitted by its own control
        (``canonical_visualizer_view``) and patched into the stored section in one store revision: nothing else in
        the section or the Custom cache is read, copied or normalised, and the widgets root keeps every other value
        it holds. The disk write is the ordered writer's (``sync`` only admits the snapshot).

        The notice names each changed leaf (``widgets.spotify_visualizer.<key>``) with its new and old value, so a
        whole-section listener is not told the section changed when only the view did. Returns the stored values of
        every key written (changed or not), for the caller's own copy of the section.
        """
        from core.settings.visualizer_view_orbit import canonical_visualizer_view

        stored = canonical_visualizer_view(mode, values)
        with self._lock:
            widgets = self._peek_locked('widgets', {})
            section = widgets.get('spotify_visualizer') if isinstance(widgets, Mapping) else None
            if not isinstance(section, Mapping):
                logger.warning("[VIS_ORBIT] View not saved: the store holds no Visualizer section")
                return {}
            changed = {key: value for key, value in stored.items()
                       if key not in section or not same_stored_value(section[key], value)}
            if not changed:
                return deepcopy(stored)
            old = {key: deepcopy(section.get(key)) for key in changed}
            patched = {**section, **changed}
            self._settings.setValue('widgets', {**widgets, 'spotify_visualizer': patched})
            self._remember_patched_visualizer_section_locked(section, changed)
            self._invalidate_cache_for_key_locked('widgets.spotify_visualizer')
            self._settings.sync()

        for key, value in changed.items():
            self._publish_store_change(f'widgets.spotify_visualizer.{key}', deepcopy(value), old[key])
        return deepcopy(stored)

    def _remember_patched_visualizer_section_locked(self, previous: Mapping[str, Any], changed: Mapping[str, Any]) -> None:
        """After a view write, the canonical form of the new stored section is the remembered canonical form of the
        previous one with the view's own (key-local) values, so the next widgets write still derives its section
        instead of normalising it whole. Nothing is remembered when the previous section had no known canonical form
        (the memo's older pairs stay true either way)."""
        memo = _VISUALIZER_NORMALIZATION_MEMOS.get(self._settings)
        if memo is None:
            return
        try:
            if catalogue_state() != memo[0]:
                return
        except Exception:
            return
        canonical = next((base_out for base_in, base_out in memo[1] if base_in is previous), None)
        widgets = self._peek_locked('widgets', {})
        stored = widgets.get('spotify_visualizer') if isinstance(widgets, Mapping) else None
        if canonical is None or not isinstance(stored, Mapping):
            return
        derived = share_unchanged(stored, {**canonical, **changed})
        self._remember_canonical_visualizer_section_locked(((stored, derived), (derived, derived)))

    def _invalidate_cache_for_key_locked(self, key: str) -> None:
        """Invalidate cached values tied to *key* (and descendants)."""
        if not self._cache_enabled:
            return
        key_text = str(key or "")
        with self._cache_lock:
            if not key_text or key_text == "*":
                self._cache.clear()
                return
            key_root = key_text.split(".", 1)[0]
            keys_to_remove: list[str] = []
            for cache_key in list(self._cache.keys()):
                cache_name = cache_key.split(":", 1)[0]
                if not cache_name:
                    keys_to_remove.append(cache_key)
                    continue
                if (
                    cache_name == key_text
                    or cache_name.startswith(f"{key_text}.")
                    or cache_name == key_root
                    or cache_name.startswith(f"{key_root}.")
                ):
                    keys_to_remove.append(cache_key)
            for cache_key in keys_to_remove:
                self._cache.pop(cache_key, None)

    def _clear_cache_locked(self) -> None:
        """Clear the in-memory settings cache after bulk store mutations."""
        if not self._cache_enabled:
            return
        with self._cache_lock:
            self._cache.clear()

    def _store_state_revision(self) -> tuple[int, int] | None:
        """The store's change marker (revision, writes recorded): it also moves inside an open change set."""
        marker = getattr(self._settings, "change_marker", None)
        return marker() if marker is not None else None

    def observe_store_changes(
        self, observer: Callable[[list[str], Mapping[str, Any]], None],
    ) -> Callable[[], None] | None:
        """Record the exact keys of every real store change and each key's value before the write
        (``JsonSettingsStore.observe_changes``: ``observer(keys, previous)``); the function that removes the observer,
        or None when the store keeps no such record (the caller then treats any write as a change)."""
        observe = getattr(self._settings, "observe_changes", None)
        return observe(observer) if callable(observe) else None

    def peek_store_key(self, key: str) -> Any:
        """The stored value a store change key names (``JsonSettingsStore.peek_state_key``), ``session_changes.ABSENT``
        when it does not exist, and ``session_changes.UNREADABLE`` from a store that cannot say. For comparing only."""
        peek = getattr(self._settings, "peek_state_key", None)
        if not callable(peek):
            from core.settings.session_changes import UNREADABLE
            return UNREADABLE
        return peek(key)

    def _store_changed_since(self, revision: tuple[int, int] | None) -> bool:
        """Whether the store's state moved since ``revision`` (a store without revisions always counts as changed)."""
        return revision is None or self._store_state_revision() != revision

    @contextmanager
    def change_set(self) -> Iterator[None]:
        """Make the writes inside one committed change set: one store revision, one sync, then the notices.

        The manager's lock and the store's are held for the body, so it must be manager writes only (``set``,
        ``set_many``, ``set_section``, ``remove``, ...). Each write inside still publishes its own notice (same
        key, same value, same order as when written alone), but the notices are delivered after the set committed
        and was admitted to the writer, so a listener sees the whole set in the store, never half of it. Nests; the
        outermost set commits. The exact keys and owners of the revision are ``JsonSettingsStore.last_change_set``.
        """
        notices: List[tuple[str, Any, Any]] = []
        try:
            with self._lock:
                outermost = self._batch_depth == 0
                self._batch_depth += 1
                if outermost:
                    self._batch_owner = threading.get_ident()
                try:
                    with self._settings.change_set():
                        yield
                finally:
                    self._batch_depth -= 1
                    if outermost:
                        self._batch_owner = None
                        notices, self._batch_notices = self._batch_notices, []
                        self._settings.sync()
        finally:
            # What was applied is in the store even when the body raised, so it is told.
            for key, value, old_value in notices:
                self._publish_store_change(key, value, old_value)

    def _publish_store_change(self, key: str, value: Any, old_value: Any) -> None:
        """Synchronously notify every live manager sharing this store (deferred while this thread's set is open)."""

        if self._batch_owner is not None and self._batch_owner == threading.get_ident():
            self._batch_notices.append((key, value, old_value))
            return
        with _MANAGER_REGISTRY_LOCK:
            registered = list(_MANAGERS_BY_STORE.get(self._settings, ()))
        managers = [self, *(manager for manager in registered if manager is not self)]
        for manager in managers:
            try:
                with manager._lock:
                    manager._invalidate_cache_for_key_locked(key)
                    handlers = list(manager._change_handlers.get(key, ()))
                manager.settings_changed.emit(key, value)
                for handler in handlers:
                    try:
                        handler(value, old_value)
                    except Exception:
                        logger.error(
                            "Error in change handler for %s",
                            key,
                            exc_info=True,
                        )
            except RuntimeError:
                # A weakly-held QObject wrapper may be in final destruction.
                continue

    def set_many(self, values: Mapping[str, Any]) -> None:
        """Set multiple settings in one call: one committed change set (one revision, one sync).

        Each key still publishes its own notice, in the order of ``values``, but after the whole set is in the
        store (``change_set``).
        """
        display_values = {key[len("display."):]: value for key, value in values.items()
                          if key.startswith("display.")}
        with self.change_set():
            if len(display_values) > 1:
                self.set("display", display_values)
            for k, v in values.items():
                if len(display_values) > 1 and k.startswith("display."):
                    continue
                self.set(k, v)

    # Typed helpers -----------------------------------------------------
    def get_spotify_visualizer_settings(self) -> SpotifyVisualizerSettings:
        """Return typed settings for the Spotify visualizer widget."""
        return SpotifyVisualizerSettings.from_settings(self)

    def resolve_visualizer_mode_activation(self, mode: str) -> ResolvedModeActivation | None:
        """The stored Visualizer section's canonical activation with ``mode`` active, and its settings model.

        What a mode request hands the runtime (``DisplayManager._request_quick_visualizer_mode``). Resolved once per
        set of inputs and kept per store (``core.settings.visualizer_mode_activation``): a mode switch writes only
        ``mode``, so cycling back to a mode reads its result again instead of paying ~45 ms of normalisation and
        model build on the GUI thread. The result is shared with later calls: read it, never change it. None when the
        store holds no Visualizer section.
        """
        from core.settings.visualizer_mode_activation import inputs_token

        target = str(mode)
        with self._lock:
            widgets = self._peek_locked('widgets')
            section = widgets.get('spotify_visualizer') if isinstance(widgets, Mapping) else None
            if not isinstance(section, Mapping):
                return None
            memo = _VISUALIZER_ACTIVATION_MEMOS.get(self._settings)
            if memo is None:
                memo = _VISUALIZER_ACTIVATION_MEMOS[self._settings] = VisualizerModeActivationMemo()
            hit = memo.lookup(section, target)
            if hit is not None:
                return hit
            token = inputs_token()
        # Copied and resolved outside the store lock (pure: it reads only its own copy and the preset catalogue; a
        # stored value is never changed in place). Remembered only while the section and the inputs it was resolved
        # from are still current: a write or a preset reload meanwhile would label it current, and clear the
        # entries of the newer section (a worker resolves here too, ``_prepare_quick_visualizer_next_steps``).
        resolved = resolve_visualizer_mode_activation(self._plain_copy(section), target)
        with self._lock:
            widgets = self._peek_locked('widgets')
            current = widgets.get('spotify_visualizer') if isinstance(widgets, Mapping) else None
            if current is section and same_inputs_token(inputs_token(), token):
                memo.remember(section, target, resolved, token=token)
        return resolved

    def set_spotify_visualizer_settings(self, model: SpotifyVisualizerSettings) -> None:
        """Persist one typed visualizer snapshot as an atomic widgets-root write.

        Build the complete section first, then normalize and persist it through
        one widgets-root transaction while preserving every sibling widget.
        """
        prefix = "widgets.spotify_visualizer."
        visualizer_section = {
            key[len(prefix):]: value
            for key, value in model.to_dict().items()
            if key.startswith(prefix)
        }

        with self._lock:
            revision = self._store_state_revision()
            stored_widgets = self._settings.value("widgets", {})
            widgets = dict(stored_widgets) if isinstance(stored_widgets, Mapping) else {}
            widgets["spotify_visualizer"] = visualizer_section
            with self._settings.change_set():
                widgets = self._store_widgets_root_locked(widgets)
            self._invalidate_cache_for_key_locked("widgets")
            self._settings.sync()
            changed = self._store_changed_since(revision)

        if not changed:
            return
        self._publish_store_change("widgets", self._published_widgets(widgets), stored_widgets)
        logger.debug("Spotify visualizer settings persisted as one normalized widgets root")

    def reset_visualizers_to_defaults(self) -> None:
        """Reset only the spotify visualizer settings to canonical defaults."""
        from core.settings.defaults import get_default_settings

        defaults = get_default_settings(self._application)
        widgets_defaults = defaults['widgets']
        vis_defaults = widgets_defaults.get('spotify_visualizer', {})
        if not isinstance(vis_defaults, Mapping):
            logger.debug("No spotify_visualizer defaults found during reset request")
            return

        normalized_defaults = normalize_visualizer_section_mapping(
            vis_defaults,
            apply_preset_overlay=False,
        )
        widgets = self.get('widgets')
        if isinstance(widgets, Mapping):
            widgets_dict = dict(widgets)
        else:
            widgets_dict = {}
        widgets_dict['spotify_visualizer'] = normalized_defaults
        self.set('widgets', widgets_dict)

    def save(self) -> None:
        """Request ordered persistence of the current in-memory revision."""
        with self._lock:
            self._settings.sync()
        logger.debug("Settings persistence requested")

    def flush(self, timeout: float = 5.0) -> bool:
        """Wait for the current revision to reach durable storage."""

        # JsonSettingsStore releases its operation lock before waiting for the
        # writer acknowledgement.  Do not hold the same shared lock here: the
        # writer callback needs it to publish the durable revision.
        success = self._settings.flush(timeout=timeout)
        if success:
            logger.debug("Settings persistence flush complete")
        else:
            logger.warning("[SETTINGS_PERSIST] Settings flush failed or timed out")
        return success

    def persistence_snapshot(self) -> Dict[str, Any]:
        """Return passive ordered-persistence state for diagnostics/tests."""

        return self._settings.persistence_snapshot()

    def load(self) -> None:
        """Load settings from persistent storage."""
        try:
            if not self._settings.flush(timeout=5.0):
                logger.error(
                    "[SETTINGS_PERSIST] Refusing reload after durability flush failure"
                )
                return
            # JsonSettingsStore owns the cross-manager revision barrier.  Do
            # not hold this manager's lock while it waits, or a peer mutation's
            # synchronous signal fanout could deadlock on this manager.
            self._settings.load()
            with self._lock:
                self._clear_cache_locked()
        except SettingsDurabilityError as exc:
            logger.error(
                "[SETTINGS_PERSIST] Refusing reload across failed boundary: %s",
                exc,
            )
            return
        except Exception as exc:
            logger.error("Failed to load settings: %s", exc, exc_info=True)
            # Non-durability load failures retain the historical repair path.
            try:
                self.reset_to_defaults()
            except Exception:
                logger.exception("Failed to reset settings after load failure")
            return
        logger.debug("Settings loaded")

    def validate_and_repair(self) -> Dict[str, str]:
        """Validate settings and repair corrupted values.
        
        Checks for:
        - Invalid types (e.g., string where list expected)
        - Out-of-range values
        - Missing required keys
        
        Returns:
            Dict of repaired keys and their issues
        """
        repairs = {}
        
        with self._lock:
            # The retired overall Paused Opacity is folded into the text and border opacities before it is dropped, so
            # the profile's PAUSED looks the same (legacy_setting_aliases.fold_paused_opacity).
            if self._settings.contains(RETIRED_PAUSED_OPACITY_KEY):
                def _stored(key: str) -> Any:
                    value = self._settings.value(key)
                    return require_canonical_default(key, self._application) if value is None else value

                folded = fold_paused_opacity(self._settings.value(RETIRED_PAUSED_OPACITY_KEY),
                                             _stored(PAUSED_TEXT_OPACITY_KEY), _stored(PAUSED_BORDER_OPACITY_KEY))
                if folded is not None:
                    self._settings.setValue(PAUSED_TEXT_OPACITY_KEY, folded[0])
                    self._settings.setValue(PAUSED_BORDER_OPACITY_KEY, folded[1])
                    repairs[PAUSED_TEXT_OPACITY_KEY] = "Folded the retired overall Paused Opacity"
            for retired_key in sorted(RETIRED_SETTING_KEYS):
                if self._settings.contains(retired_key):
                    self._settings.remove(retired_key)
                    repairs[retired_key] = "Removed retired setting"

            # Validate sources.folders - must be list
            folders = self._settings.value('sources.folders')
            if folders is not None and not isinstance(folders, list):
                logger.warning(f"Repairing sources.folders: was {type(folders).__name__}, expected list")
                if isinstance(folders, str):
                    self._settings.setValue('sources.folders', [folders] if folders else [])
                else:
                    self._settings.setValue('sources.folders', require_canonical_default('sources.folders', self._application))
                repairs['sources.folders'] = f"Invalid type: {type(folders).__name__}"
            
            # Validate sources.rss_feeds - must be list
            rss_feeds = self._settings.value('sources.rss_feeds')
            if rss_feeds is not None and not isinstance(rss_feeds, list):
                logger.warning(f"Repairing sources.rss_feeds: was {type(rss_feeds).__name__}, expected list")
                if isinstance(rss_feeds, str):
                    self._settings.setValue('sources.rss_feeds', [rss_feeds] if rss_feeds else [])
                else:
                    self._settings.setValue('sources.rss_feeds', require_canonical_default('sources.rss_feeds', self._application))
                repairs['sources.rss_feeds'] = f"Invalid type: {type(rss_feeds).__name__}"
            
            from core.settings.display_selection import normalize_selection, SELECTION_KEY, BINDINGS_KEY
            raw_selection = self._settings.value(SELECTION_KEY)
            if normalize_selection(raw_selection) is None:
                logger.warning("[DISPLAY_SELECTION] Invalid persisted selection %r; repairing through profile default", raw_selection)
                self._settings.setValue(SELECTION_KEY, require_canonical_default(SELECTION_KEY, self._application))
                self._settings.setValue(BINDINGS_KEY, {})
                repairs[SELECTION_KEY] = "Malformed selection"

            # Validate timing.interval - must be positive number
            interval = self._settings.value('timing.interval')
            if interval is not None:
                try:
                    interval_val = int(interval)
                    from core.settings.default_contract import IMAGE_INTERVAL_MAX_SECONDS, IMAGE_INTERVAL_MIN_SECONDS
                    if interval_val < IMAGE_INTERVAL_MIN_SECONDS:
                        logger.warning(f"Repairing timing.interval: {interval_val} < {IMAGE_INTERVAL_MIN_SECONDS}")
                        self._settings.setValue(
                            'timing.interval',
                            require_canonical_default('timing.interval', self._application),
                        )
                        repairs['timing.interval'] = f"Out of range: {interval_val}"
                    elif interval_val > IMAGE_INTERVAL_MAX_SECONDS:
                        logger.warning(f"Repairing timing.interval: {interval_val} > {IMAGE_INTERVAL_MAX_SECONDS}")
                        self._settings.setValue(
                            'timing.interval',
                            require_canonical_default('timing.interval', self._application),
                        )
                        repairs['timing.interval'] = f"Out of range: {interval_val}"
                except (ValueError, TypeError):
                    logger.warning(f"Repairing timing.interval: invalid value {interval!r}")
                    self._settings.setValue(
                        'timing.interval',
                        require_canonical_default('timing.interval', self._application),
                    )
                    repairs['timing.interval'] = f"Invalid value: {interval!r}"
            
            # Validate display.mode - must be valid enum
            display_mode = self._settings.value('display.mode')
            valid_modes = {'fill', 'fit', 'shrink', 'stretch', 'center'}
            if display_mode is not None and display_mode not in valid_modes:
                logger.warning(f"Repairing display.mode: {display_mode!r} not in {valid_modes}")
                self._settings.setValue(
                    'display.mode',
                    require_canonical_default('display.mode', self._application),
                )
                repairs['display.mode'] = f"Invalid value: {display_mode!r}"

            # Validate display.resample_filter - one canonical enum controls
            # foreground and speculative image processing.
            resample_filter = self._settings.value(RESAMPLE_FILTER_KEY)
            canonical_resample_filter = require_canonical_default(
                RESAMPLE_FILTER_KEY,
                self._application,
            )
            normalized_resample_filter = normalize_resample_filter(
                resample_filter,
                fallback=canonical_resample_filter,
            )
            if resample_filter != normalized_resample_filter:
                logger.warning(
                    "Repairing %s: %r -> %r",
                    RESAMPLE_FILTER_KEY,
                    resample_filter,
                    normalized_resample_filter,
                )
                self._settings.setValue(RESAMPLE_FILTER_KEY, normalized_resample_filter)
                repairs[RESAMPLE_FILTER_KEY] = (
                    f"Invalid value: {resample_filter!r}"
                )

            # The Graphics Backend setting (core.settings.render_backend): an
            # admitted value of a stamped profile stays; anything else, and the
            # value of a profile from before the setting was a choice, becomes
            # the canonical default once. Normalized here at the central
            # persistence boundary, never as a hidden DisplayTab side effect.
            from core.settings.render_backend import (
                RENDER_BACKEND_CHOICE_METADATA_KEY,
                RENDER_BACKEND_CHOICE_VERSION,
                RENDER_BACKEND_KEY,
                admit_render_backend,
                stored_value_is_a_choice,
            )

            backend_mode = self._settings.value(RENDER_BACKEND_KEY)
            metadata = self._settings.metadata()
            admitted_backend = admit_render_backend(backend_mode, metadata, self._application)
            if backend_mode != admitted_backend:
                logger.info(
                    "Repairing display backend setting %r -> %r",
                    backend_mode, admitted_backend,
                )
                self._settings.setValue(RENDER_BACKEND_KEY, admitted_backend)
                repairs[RENDER_BACKEND_KEY] = f"Unsupported value: {backend_mode!r}"
            if not stored_value_is_a_choice(metadata):
                self._settings.update_metadata(
                    **{RENDER_BACKEND_CHOICE_METADATA_KEY: RENDER_BACKEND_CHOICE_VERSION}
                )

            # Hardware acceleration cannot be disabled in the Qt Quick runtime.
            hw_accel = self._settings.value('display.hw_accel')
            expected_hw = True
            if hw_accel is not None:
                if isinstance(hw_accel, bool):
                    hw_val = hw_accel
                elif isinstance(hw_accel, str):
                    hw_val = hw_accel.lower().strip() in {'1', 'true', 'yes', 'on'}
                else:
                    hw_val = bool(hw_accel)
                if hw_val != expected_hw:
                    logger.info(
                        "Repairing display.hw_accel: %r -> %r (OpenGL-only)",
                        hw_accel,
                        expected_hw,
                    )
                    self._settings.setValue('display.hw_accel', expected_hw)
                    repairs['display.hw_accel'] = "Hardware acceleration required"
            else:
                # Missing key: populate to avoid ambiguous startup paths.
                self._settings.setValue('display.hw_accel', expected_hw)
                repairs['display.hw_accel'] = "Missing key"

            # Validate widgets - must be dict
            widgets = self._settings.value('widgets')
            if widgets is not None and not isinstance(widgets, Mapping):
                logger.warning(f"Repairing widgets: was {type(widgets).__name__}, expected mapping")
                from core.settings.defaults import get_default_settings
                canonical_widgets = get_default_settings(self._application).get('widgets')
                if not isinstance(canonical_widgets, Mapping):
                    raise RuntimeError("Canonical defaults are missing the widgets root")
                self._store_widgets_root_locked(dict(canonical_widgets))
                repairs['widgets'] = f"Invalid type: {type(widgets).__name__}"
            elif isinstance(widgets, Mapping):
                # Retired Visualizer keys left at load (``_migrate_visualizer_inputs_before_defaults``).
                clamp_repairs = self._clamp_visualizer_manual_floors(widgets)
                if clamp_repairs:
                    repairs.update(clamp_repairs)
                    widgets = self._settings.value('widgets')
                if isinstance(widgets, Mapping):
                    repairs.update(self._clamp_visualizer_card_content_scale(widgets))

            # Validate transitions - must be dict
            transitions = self._settings.value('transitions')
            if transitions is not None and not isinstance(transitions, Mapping):
                logger.warning(f"Repairing transitions: was {type(transitions).__name__}, expected mapping")
                from core.settings.defaults import get_default_settings
                canonical_transitions = get_default_settings(self._application).get('transitions')
                if not isinstance(canonical_transitions, Mapping):
                    raise RuntimeError("Canonical defaults are missing the transitions root")
                self._store_transitions_root_locked(dict(canonical_transitions))
                repairs['transitions'] = f"Invalid type: {type(transitions).__name__}"
            
            if repairs:
                self._clear_cache_locked()
                self._settings.sync()
                logger.info(f"Settings validation repaired {len(repairs)} issues: {list(repairs.keys())}")
            else:
                logger.debug("Settings validation passed - no repairs needed")
        
        return repairs

    def _clamp_visualizer_manual_floors(self, widgets_map: Mapping[str, Any]) -> Dict[str, str]:
        """Clamp spotify visualizer manual floor values within the supported range."""

        vis_section = widgets_map.get('spotify_visualizer')  # type: ignore[index]
        if not isinstance(vis_section, Mapping):
            return {}

        vis_config = dict(vis_section)
        widgets_copy = dict(widgets_map)
        repairs: Dict[str, str] = {}
        changed = False

        for key, value in list(vis_config.items()):
            if not key.endswith('manual_floor'):
                continue

            needs_cast = not isinstance(value, (int, float))
            try:
                numeric_value = float(value)
            except (TypeError, ValueError):
                canonical_floor = require_canonical_default(
                    f"widgets.spotify_visualizer.{key}",
                    self._application,
                )
                numeric_value = float(canonical_floor)
                needs_cast = True

            # The range is the floor's own spec control (one domain with the worker); a key no spec declares keeps
            # the shared 0-1 floor domain.
            from core.settings.visualizer_mode_settings import spec_control
            control = spec_control(key)
            low, high = (control.low, control.high) if control is not None else (self._MANUAL_FLOOR_MIN,
                                                                                 self._MANUAL_FLOOR_MAX)
            clamped = min(max(numeric_value, low), high)
            requires_update = needs_cast or not math.isclose(numeric_value, clamped, rel_tol=1e-9, abs_tol=1e-9)

            if requires_update:
                vis_config[key] = clamped
                changed = True
                repairs[f"widgets.spotify_visualizer.{key}"] = (
                    f"Manual floor normalized to {clamped:.2f} (range {low:.2f}-{high:.2f})"
                )

        if changed:
            widgets_copy['spotify_visualizer'] = vis_config
            self._store_widgets_root_locked(widgets_copy)

        return repairs

    def _clamp_visualizer_card_content_scale(self, widgets_map: Mapping[str, Any]) -> Dict[str, str]:
        """Bring every stored Visualizer card entry's content scale up to the absolute minimum (R-181).

        Before the fix, Edit's uniform-scale minimum restarted from each session's card, so stored cards could hold a
        content scale far below it (a framed lens widens with the world). Every place a card entry is stored is
        repaired: the live CUSTOM map and each layout slot's. The visible card is kept and only the world shrinks
        (``repair_visualizer_card_content_scale``); legal entries, freeform stages and unread retired profiles stay
        bit-identical.
        """

        from rendering.quick.custom_layout_size import (
            VISUALIZER_CARD_LAYOUT_VARIANTS,
            repair_visualizer_card_content_scale,
        )

        repairs: Dict[str, str] = {}

        def repair_map(layout: Any, path: str) -> Any:
            displays = layout.get('displays') if isinstance(layout, Mapping) else None
            if not isinstance(displays, Mapping):
                return layout
            new_displays = None
            for signature, entries in displays.items():
                variants = entries.get('spotify_visualizer') if isinstance(entries, Mapping) else None
                if not isinstance(variants, Mapping):
                    continue
                new_variants = None
                for variant, entry in variants.items():
                    if variant not in VISUALIZER_CARD_LAYOUT_VARIANTS or not isinstance(entry, Mapping):
                        continue
                    payload = entry.get('size_payload')
                    repaired = (repair_visualizer_card_content_scale(payload)
                                if isinstance(payload, Mapping) else None)
                    if repaired is None:
                        continue
                    new_variants = dict(variants) if new_variants is None else new_variants
                    new_variants[variant] = {**entry, 'size_payload': repaired}
                    key = f"{path}.displays.{signature}.spotify_visualizer.{variant}.viewport_extent"
                    repairs[key] = (
                        f"Card content scale raised to the minimum: world {payload.get('viewport_extent')!r} -> "
                        f"{repaired['viewport_extent']!r} (card {payload.get('width')}x{payload.get('height')} kept)"
                    )
                    logger.warning("[CUSTOM_LAYOUT] Repairing %s: %s", key, repairs[key])
                if new_variants is not None:
                    new_displays = dict(displays) if new_displays is None else new_displays
                    new_displays[signature] = {**entries, 'spotify_visualizer': new_variants}
            return layout if new_displays is None else {**layout, 'displays': new_displays}

        widgets_copy = dict(widgets_map)
        layout = widgets_map.get('custom_layout')
        repaired_layout = repair_map(layout, 'widgets.custom_layout')
        if repaired_layout is not layout:
            widgets_copy['custom_layout'] = repaired_layout
        slots_root = widgets_map.get('layout_slots')
        slots = slots_root.get('slots') if isinstance(slots_root, Mapping) else None
        if isinstance(slots, Mapping):
            new_slots = None
            for slot_id, slot in slots.items():
                slot_layout = slot.get('custom_layout') if isinstance(slot, Mapping) else None
                repaired_slot = repair_map(slot_layout, f'widgets.layout_slots.slots.{slot_id}.custom_layout')
                if repaired_slot is not slot_layout:
                    new_slots = dict(slots) if new_slots is None else new_slots
                    new_slots[slot_id] = {**slot, 'custom_layout': repaired_slot}
            if new_slots is not None:
                widgets_copy['layout_slots'] = {**slots_root, 'slots': new_slots}
        if repairs:
            self._store_widgets_root_locked(widgets_copy)
        return repairs

    def on_changed(self, key: str, handler: Callable[[Any, Any], None]) -> None:
        """
        Register a handler for when a specific setting changes.
        
        Args:
            key: Setting key to watch
            handler: Callback function(new_value, old_value)
        """
        with self._lock:
            if key not in self._change_handlers:
                self._change_handlers[key] = []
            self._change_handlers[key].append(handler)
        
        logger.debug(f"Registered change handler for {key}")
    
    def _reset_main_owner_to_defaults(self, *, keep_visualizer: bool) -> None:
        """Reset after the ``main`` owner file was refused, leaving the intact Visualizer owner's values as stored."""
        from core.settings.visualizer_presets import VISUALIZER_CUSTOM_STORAGE_KEY

        with self._lock:
            widgets = self._settings.peek("widgets")
            section = widgets.get("spotify_visualizer") if isinstance(widgets, Mapping) else None
            custom = self._settings.peek(VISUALIZER_CUSTOM_STORAGE_KEY)
            self.reset_to_defaults()
            if keep_visualizer and (section is not None or custom is not None):
                with self._settings.change_set():
                    if section is not None:
                        restored = self._settings.value("widgets", {})
                        restored = dict(restored) if isinstance(restored, Mapping) else {}
                        restored["spotify_visualizer"] = deepcopy(section)
                        self._settings.setValue("widgets", restored)
                    if custom is not None:
                        self._settings.setValue(VISUALIZER_CUSTOM_STORAGE_KEY, deepcopy(custom))
                self._settings.sync()
                self._clear_cache_locked()

    def reset_to_defaults(self) -> None:
        """Reset all settings to default values, preserving configured user data."""
        from core.settings.defaults import PRESERVE_ON_RESET
        
        with self._lock:
            # Preserve user-specific data before clearing
            preserved: dict[str, Any] = {}
            for key in sorted(PRESERVE_ON_RESET):
                structured_present = self._contains_structured_key_locked(key)
                if structured_present is None and not self._settings.contains(key):
                    continue
                if structured_present is False:
                    continue
                value = self.get(key, self._MISSING)
                if value is self._MISSING:
                    continue
                preserved[key] = deepcopy(value)
            
            # Replace the store from the same canonical runtime-shape projection
            # used by fresh-profile seeding. There is no Reset-only section list
            # or flattening algorithm.
            from core.settings.defaults import get_flat_defaults
            with self._settings.change_set():
                self._settings.replace_all(get_flat_defaults(self._application))
                self.ensure_display_monitor_bindings()

                # Restore preserved values using the same structured-key contract.
                for key, value in preserved.items():
                    handled, _old = self._set_structured_value_locked(key, deepcopy(value))
                    if not handled:
                        self._settings.setValue(key, deepcopy(value))

                # Keep normalized visualizer defaults after any weather/widget restore.
                widgets = self._settings.value('widgets', {})
                if isinstance(widgets, Mapping):
                    widgets_dict = dict(widgets)
                    vis_defaults = widgets_dict.get('spotify_visualizer')
                    if isinstance(vis_defaults, Mapping):
                        widgets_dict['spotify_visualizer'] = normalize_visualizer_section_mapping(
                            vis_defaults,
                            apply_preset_overlay=False,
                        )
                        self._store_widgets_root_locked(widgets_dict)
                # Fresh defaults: no skipped load step is owed to them any more.
                self._visualizer_schema_stamp_held = False
                if self._settings.metadata().get(self._VISUALIZER_PENDING_METADATA_KEY) is not None:
                    self._settings.update_metadata(**{self._VISUALIZER_PENDING_METADATA_KEY: None})
                self._mark_visualizer_schema_current_locked()
                self._mark_widget_capability_schema_current_locked()
            self._settings.sync()
            self._clear_cache_locked()

        logger.info("Settings reset to defaults (preserved: %s)", list(preserved.keys()))
        self._publish_store_change('*', None, self._MISSING)
    
    def get_all_keys(self) -> List[str]:
        """Get all setting keys."""
        with self._lock:
            base_keys = list(self._settings.allKeys())
            seen = set(base_keys)
            for root in self._STRUCTURED_ROOTS:
                root_value = self._get_structured_root_locked(root)
                if not root_value:
                    continue
                for dotted in self._iter_structured_keys(root, root_value):
                    if dotted not in seen:
                        base_keys.append(dotted)
                        seen.add(dotted)
            return base_keys
    
    def contains(self, key: str) -> bool:
        """Check if a setting key exists."""
        key = self._canonicalize_key(key)
        with self._lock:
            structured = self._contains_structured_key_locked(key)
            if structured is not None:
                return structured
            return self._settings.contains(key)
    
    def remove(self, key: str) -> None:
        """Remove a setting key."""
        key = self._canonicalize_key(key)
        with self._lock:
            revision = self._store_state_revision()
            with self._settings.change_set():
                removed = self._remove_structured_key_locked(key)
                if not removed:
                    self._settings.remove(key)
            self._invalidate_cache_for_key_locked(str(key))
            self._settings.sync()
            changed = self._store_changed_since(revision)

        if not changed:
            return
        self._publish_store_change(key, None, self._MISSING)

        logger.debug(f"Removed setting: {key}")
    
    def clear(self) -> None:
        """Clear all settings (use with caution)."""
        with self._lock:
            with self._settings.change_set():
                self._settings.clear()
            self._clear_cache_locked()
            self._settings.sync()
        self._publish_store_change('*', None, self._MISSING)
        logger.warning("All settings cleared")

    # ------------------------------------------------------------------
    # QoL helpers for structured access and SST-style snapshots
    # ------------------------------------------------------------------

    def _get_structured_root_locked(self, root: str) -> Mapping[str, Any] | None:
        if root not in self._STRUCTURED_ROOTS:
            return None
        value = self._settings.value(root)
        return value if isinstance(value, Mapping) else None

    def _split_structured_key(self, key: str) -> tuple[str, List[str]] | None:
        if not isinstance(key, str) or '.' not in key:
            return None
        root, tail = key.split('.', 1)
        if root not in self._STRUCTURED_ROOTS:
            return None
        parts = [segment for segment in tail.split('.') if segment]
        if not parts:
            return None
        return root, parts

    def _traverse_structured(self, mapping: Mapping[str, Any], parts: List[str]) -> Any:
        current: Any = mapping
        for part in parts:
            if not isinstance(current, Mapping):
                return self._MISSING
            current = current.get(part, self._MISSING)
            if current is self._MISSING:
                return self._MISSING
        return current

    def _peek_structured_value_locked(self, key: str) -> Any:
        """The stored value under ``key`` itself, for reading only (``get`` copies it): never a copy of its whole root
        (a copy of the widgets root cost every read of one of its keys 2 ms and of the Visualizer section 9 ms on a
        real profile, 29 Nov)."""
        split = self._split_structured_key(key)
        if split is None:
            return self._MISSING
        root, parts = split
        if root not in self._STRUCTURED_ROOTS:
            return self._MISSING
        mapping = self._peek_locked(root)
        if not isinstance(mapping, Mapping):
            return self._MISSING
        return self._traverse_structured(mapping, parts)

    def _set_structured_value_locked(self, key: str, value: Any) -> tuple[bool, Any]:
        split = self._split_structured_key(key)
        if split is None:
            return False, self._MISSING
        root, parts = split
        mapping = self._get_structured_root_locked(root)
        if mapping is None:
            mapping = {}
        else:
            mapping = dict(mapping)

        current = mapping
        for part in parts[:-1]:
            node = current.get(part)
            if not isinstance(node, Mapping):
                node = {}
                current[part] = node
            else:
                node = dict(node)
                current[part] = node
            current = node
        old_value = current.get(parts[-1]) if isinstance(current, Mapping) else self._MISSING
        if isinstance(current, Mapping):
            current[parts[-1]] = value
        else:
            return False, self._MISSING

        if root == "widgets":
            mapping = self._store_widgets_root_locked(mapping)
        elif root == "transitions":
            mapping = self._store_transitions_root_locked(mapping)
        else:
            self._settings.setValue(root, mapping)
        return True, old_value

    def _contains_structured_key_locked(self, key: str) -> Optional[bool]:
        split = self._split_structured_key(key)
        if split is None:
            return None
        root, parts = split
        mapping = self._get_structured_root_locked(root)
        if mapping is None:
            return False
        result = self._traverse_structured(mapping, parts)
        return result is not self._MISSING

    def _remove_structured_key_locked(self, key: str) -> bool:
        split = self._split_structured_key(key)
        if split is None:
            return False
        root, parts = split
        mapping = self._get_structured_root_locked(root)
        if mapping is None:
            return False
        mapping = dict(mapping)
        stack: List[tuple[Mapping[str, Any], str]] = []
        current: Any = mapping
        for part in parts[:-1]:
            if not isinstance(current, Mapping) or part not in current:
                return False
            next_node = current[part]
            if not isinstance(next_node, Mapping):
                return False
            stack.append((current, part))
            next_node = dict(next_node)
            current[part] = next_node
            current = next_node

        if not isinstance(current, Mapping) or parts[-1] not in current:
            return False
        del current[parts[-1]]

        # Clean up empty dictionaries
        while stack:
            parent, part = stack.pop()
            child = parent[part]
            if isinstance(child, Mapping) and child:
                break
            del parent[part]
        self._settings.setValue(root, mapping)
        return True

    def _iter_structured_keys(self, prefix: str, mapping: Mapping[str, Any]) -> List[str]:
        dotted_keys: List[str] = []
        for key, value in mapping.items():
            dotted = f"{prefix}.{key}" if prefix else key
            dotted_keys.append(dotted)
            if isinstance(value, Mapping):
                dotted_keys.extend(self._iter_structured_keys(dotted, value))
        return dotted_keys

    def get_section(self, section: str, default: Any = None) -> Any:
        """Return a whole section value (e.g. 'widgets', 'transitions').

        For mapping-backed sections, this normalises the result to a plain
        dict so callers can work with standard container types.
        """

        with self._lock:
            value = self._settings.value(section, default)

        if isinstance(value, Mapping):
            return dict(value)
        return value

    def set_section(self, section: str, value: Mapping[str, Any], *, emit_change: bool = True) -> None:
        """Set a whole section value in one shot.

        This is primarily intended for mapping-backed sections like
        'widgets' and 'transitions' and keeps change notifications and
        logging behaviour consistent with set().
        """

        mapping = dict(value) if isinstance(value, Mapping) else value
        if section == "display" and isinstance(mapping, Mapping):
            self.set("display", mapping, emit_change=emit_change)
            return
        with self._lock:
            revision = self._store_state_revision()
            # The old value is read (a whole-root copy) only for those who are told of the change.
            verbose = is_verbose_logging()
            old_value = self._settings.value(section) if emit_change or verbose else None
            with self._settings.change_set():
                if section == "widgets":
                    mapping = self._store_widgets_root_locked(mapping)
                elif section == "transitions":
                    mapping = self._store_transitions_root_locked(mapping)
                else:
                    self._settings.setValue(section, mapping)
            self._invalidate_cache_for_key_locked(section)

            self._settings.sync()
            changed = self._store_changed_since(revision)

        if not changed:
            return
        if emit_change:
            self._publish_store_change(
                section, self._published_widgets(mapping) if section == "widgets" else mapping, old_value,
            )
        if verbose:
            logger.debug("Section changed%s: %s: %s", "" if emit_change else " (silent)", section,
                         describe_change(old_value, mapping))
        else:
            logger.debug("Section changed%s: %s", "" if emit_change else " (silent)", section)

    def get_widgets_map(self) -> Dict[str, Any]:
        """Return the full widgets map as a plain dict.

        Callers should prefer this over reading the raw 'widgets' key so
        any future migration or normalisation can be centralised here.
        """

        value = self.get_section('widgets', {})
        return dict(value) if isinstance(value, Mapping) else {}

    def get_widgets_map_to_write(self) -> Dict[str, Any]:
        """The widgets root for a read-change-write that costs what it changes (a display move's Save, 1C.2).

        The root and each section's top-level container (dict or list) are the caller's own; every value inside a
        section is the stored value itself, which nothing changes in place: assign a section's entries, never change
        a value inside one in place, and hand the result to ``set_widgets_map`` or discard it. A write of it
        compares and stores only what changed (``JsonSettingsStore.setValue`` shares the unchanged parts), where
        ``get_widgets_map`` copies the whole root (300 KB on a real profile) for a caller that may change anything.
        """
        with self._lock:
            root = self._peek_locked('widgets', {})
            if not isinstance(root, Mapping):
                return {}
            return {
                key: dict(section) if isinstance(section, dict)
                else list(section) if isinstance(section, list)
                else section
                for key, section in root.items()
            }

    def ensure_display_monitor_bindings(self) -> None:
        """Bind legacy saver selection once using the existing Settings transaction."""
        from core.settings.display_selection import SELECTION_KEY, BINDINGS_KEY, selection_bindings
        from core.settings.monitor_routes import current_screen_identities
        screens = current_screen_identities()
        if not screens:
            from PySide6.QtCore import QThread
            from PySide6.QtGui import QGuiApplication
            app = QGuiApplication.instance()
            if not isinstance(app, QGuiApplication) or QThread.currentThread() != app.thread():
                return
        with self._lock:
            raw = self._settings.value(SELECTION_KEY)
            old = self._settings.value(BINDINGS_KEY, {})
            bindings = selection_bindings(raw, old, screens)
            if old == bindings:
                return
            self._settings.setValue(BINDINGS_KEY, bindings)
            self._invalidate_cache_for_key_locked(BINDINGS_KEY)
            self._settings.sync()
        logger.info("[DISPLAY_SELECTION] Captured physical selection bindings: %r", bindings)

    def ensure_widget_monitor_bindings(self) -> None:
        """Capture legacy numeric assignments before the first runtime can hotplug.

        Only changed metadata is written, through the normal ordered Settings
        store; subsequent topology rebuilds preserve the saved identities.
        """
        from core.settings.monitor_routes import (
            BINDINGS_KEY, current_screen_identities, reconcile_monitor_bindings,
        )
        screens = current_screen_identities()
        if not screens:
            return
        with self._lock:
            widgets = self.get_widgets_map()
            bindings = reconcile_monitor_bindings(widgets, widgets, screens)
            if widgets.get(BINDINGS_KEY, {}) == bindings:
                return
            widgets[BINDINGS_KEY] = bindings
            self._settings.setValue('widgets', widgets)
            self._invalidate_cache_for_key_locked('widgets')
            self._settings.sync()
        logger.info('[MONITOR_ROUTES] Bound %d numbered widget assignments to physical displays', len(bindings))

    def set_widgets_map(self, widgets: Mapping[str, Any], *, emit_change: bool = True) -> None:
        """Replace the widgets map with the given mapping.

        This is a thin wrapper around set_section('widgets', ...) to keep
        callers from hard-coding the 'widgets' key. Use emit_change=False only
        for owner-local repair/rebuild paths that also refresh their runtime
        state explicitly; silent writes still sync and invalidate dotted caches.
        """

        self.set_section('widgets', widgets, emit_change=emit_change)

    def export_to_sst(self, path: str) -> bool:
        """Delegates to core.settings.sst_io."""
        from core.settings.sst_io import export_to_sst
        return export_to_sst(self, path)

    def import_from_sst(self, path: str, merge: bool = True, categories=None) -> bool:
        """Delegates to core.settings.sst_io (``categories``: a partial, merged import)."""
        from core.settings.sst_io import import_from_sst
        return import_from_sst(self, path, merge, categories)

    def preview_import_from_sst(self, path: str, merge: bool = True) -> Dict[str, Any]:
        """Delegates to core.settings.sst_io."""
        from core.settings.sst_io import preview_import_from_sst
        return preview_import_from_sst(self, path, merge)

    def _normalize_sst_snapshot(self, snapshot: Mapping[str, Any]) -> Dict[str, Any]:
        """Delegates to core.settings.sst_io."""
        from core.settings.sst_io import normalize_sst_snapshot
        return normalize_sst_snapshot(snapshot)


def _without_filled_keys(data: Mapping[str, Any], filled: Any) -> tuple[dict[str, Any], set[str]]:
    """``data`` without the keys a skipped load step's session filled from the defaults and nobody changed since, and
    those keys: back to missing, the rerun produces them (a user value equal to the filled one is indistinguishable)."""
    if not isinstance(filled, Mapping):
        return dict(data), set()
    dropped = {key for key, value in data.items() if key in filled and same_stored_value(value, filled[key])}
    return {key: value for key, value in data.items() if key not in dropped}, dropped


def _filled_by_defaults(migrated: Mapping[str, Any], defaults: Mapping[str, Any]) -> dict[str, Any]:
    """What the defaults will fill in ``migrated`` this session, with the values they fill it with."""
    return {key: deepcopy(value) for key, value in defaults.items() if key not in migrated}


def _restore_dropped(migrated: dict[str, Any], stored: Mapping[str, Any], dropped: set[str]) -> None:
    """The step failed again: the dropped keys come back as stored (the defaults would refill the same values), so a
    load that changes nothing writes nothing."""
    for key in dropped:
        if key not in migrated:
            migrated[key] = stored[key]
