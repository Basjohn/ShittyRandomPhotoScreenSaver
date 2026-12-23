"""Canonical data-root resolver for SRPSS.

Single source of truth for credential, cache and state directories. All
modules that need persistent non-settings storage import from here instead
of computing paths with ``tempfile.gettempdir()`` or ``%APPDATA%``.

Storage rule (2026-10-24): settings are per profile; everything else is
shared. ``core.settings.json_store.determine_storage_path`` owns the
per-profile settings directory (``SRPSS`` or ``SRPSS_Dashboard``: ``settings_v3.json`` and its owner
files, ``backups/``, ``banned_images/``, ``layout_slots/``: the slots' pictures). Both canonical profiles
resolve their data root here to the one shared ``SRPSS`` folder::

    %APPDATA%/SRPSS/            (data root for Screensaver and Dashboard)
    ├── cache/
    │   ├── feeds/
    │   ├── reddit/
    │   ├── rss/
    │   └── weather.json
    ├── preset_recovery/        (before-images of a failed preset-replacement rollback)
    ├── themes/                 (the user's own Appearance Themes)
    ├── state/
    │   ├── feed_health.json
    │   └── older_themes.json   (which older theme files are converted)
    └── steam/
        ├── credentials.bin
        ├── credential_meta.json
        └── cache/

A ``StorageRoot`` (an isolated SettingsManager) and any non-canonical profile
name (tests/probes, ``SRPSS_profiles/<name>``) keep their own data root.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Optional, Union


@dataclass(frozen=True)
class StorageRoot:
    """An explicit application data directory owned by one SettingsManager.

    Passed wherever a ``profile`` is accepted, it overrides profile-name
    resolution entirely, so an isolated ``SettingsManager(storage_base_dir=...)``
    keeps credentials, caches and state inside its own directory.
    """

    app_data_dir: Path


ProfileRef = Union[str, StorageRoot, None]


# ---------------------------------------------------------------------------
# Profile → data-root folder. Both canonical profiles share one data root;
# their *settings* folders differ (json_store.determine_storage_path).
# ---------------------------------------------------------------------------
_SHARED_DATA_FOLDER = "SRPSS"
_CANONICAL_PROFILES = frozenset({"Screensaver", "Dashboard"})
_DEFAULT_PROFILE = "Screensaver"

# Module-level cache so repeated calls don't re-resolve
_resolved_base: Optional[Path] = None
_resolved_profile: Optional[str] = None


def detect_current_profile(default: str = "Screensaver") -> str:
    """Return the current SRPSS profile name.

    Returns:
        "Screensaver" for the normal build.
        "Dashboard" for Dashboard builds.

    This must be side-effect free. Do not instantiate SettingsManager here.
    """
    import sys

    try:
        argv0 = str(getattr(sys, "argv", [""])[0] or "").lower()
        main_mod = sys.modules.get("__main__")
        main_file = str(getattr(main_mod, "__file__", "") or "").lower() if main_mod is not None else ""

        probe = f"{argv0} {main_file}"

        if (
            "srpss_dashboard" in probe
            or "main_dashboard.py" in probe
            or Path(argv0).name in {"srpss-dashboard", "srpss-dashboard.exe"}
        ):
            return "Dashboard"
    except Exception:
        pass

    return default


def _appdata_root() -> Path:
    """Return the per-user roaming root (``%APPDATA%`` on Windows; see core.platform_paths)."""
    from core.platform_paths import user_roaming_root

    return user_roaming_root()


def resolve_app_data_dir(profile: ProfileRef = None) -> Path:
    """Resolve the data root (credentials, caches, state) without touching disk."""

    global _resolved_base, _resolved_profile
    if isinstance(profile, StorageRoot):
        return Path(profile.app_data_dir).resolve()
    profile = profile or _DEFAULT_PROFILE
    if _resolved_base is not None and _resolved_profile == profile:
        return _resolved_base

    if profile in _CANONICAL_PROFILES:
        folder = _SHARED_DATA_FOLDER
    else:
        folder = f"SRPSS_profiles/{profile}"
    return (_appdata_root() / folder).resolve()


def get_app_data_dir(profile: ProfileRef = None) -> Path:
    """Return and create the data root (credentials, caches, state)."""

    global _resolved_base, _resolved_profile
    if isinstance(profile, StorageRoot):
        result = resolve_app_data_dir(profile)
        result.mkdir(parents=True, exist_ok=True)
        return result
    profile = profile or _DEFAULT_PROFILE
    result = resolve_app_data_dir(profile)
    result.mkdir(parents=True, exist_ok=True)
    _resolved_base = result
    _resolved_profile = profile
    return result


def get_cache_dir(profile: ProfileRef = None) -> Path:
    """Return ``<app_data>/cache/`` — parent for all cache subdirectories."""
    d = get_app_data_dir(profile) / "cache"
    d.mkdir(parents=True, exist_ok=True)
    return d


def get_rss_cache_dir(profile: ProfileRef = None) -> Path:
    """Return ``<app_data>/cache/rss/`` for RSS image caching."""
    d = get_cache_dir(profile) / "rss"
    d.mkdir(parents=True, exist_ok=True)
    return d


def get_feed_cache_dir(profile: ProfileRef = None) -> Path:
    """Return ``<app_data>/cache/feeds/`` for durable widget-feed snapshots."""
    d = get_cache_dir(profile) / "feeds"
    d.mkdir(parents=True, exist_ok=True)
    return d


def get_weather_cache_file(profile: ProfileRef = None) -> Path:
    """Return ``<app_data>/cache/weather.json``."""
    return get_cache_dir(profile) / "weather.json"


def get_weather_widget_cache_file(profile: ProfileRef = None) -> Path:
    """Return ``<app_data>/cache/weather_widget_last.json``."""
    return get_cache_dir(profile) / "weather_widget_last.json"


def get_state_dir(profile: ProfileRef = None) -> Path:
    """Return ``<app_data>/state/`` for persistent runtime state files."""
    d = get_app_data_dir(profile) / "state"
    d.mkdir(parents=True, exist_ok=True)
    return d


def get_feed_health_file(profile: ProfileRef = None) -> Path:
    """Return ``<app_data>/state/feed_health.json``."""
    return get_state_dir(profile) / "feed_health.json"


def get_preset_recovery_dir(profile: ProfileRef = None) -> Path:
    """Return ``<app_data>/preset_recovery/`` without touching disk: the before-images of a failed curated-preset
    rollback (``core.visualizer_preset_tree``) live here, durable where ``%TEMP%`` may be emptied."""
    return resolve_app_data_dir(profile) / "preset_recovery"


def get_user_themes_dir(profile: ProfileRef = None) -> Path:
    """Return ``<app_data>/themes/`` without touching disk: the user's own Appearance Themes, shared by the saver and
    the Dashboard. No installer writes or empties it."""
    return resolve_app_data_dir(profile) / "themes"


def get_steam_dir(profile: ProfileRef = None) -> Path:
    """Return ``<app_data>/steam/`` for Steam credential/cache state."""
    d = get_app_data_dir(profile) / "steam"
    d.mkdir(parents=True, exist_ok=True)
    return d


def get_steam_credentials_file(profile: ProfileRef = None) -> Path:
    """Return the encrypted Steam credential payload path."""
    return get_steam_dir(profile) / "credentials.bin"


def get_steam_credential_meta_file(profile: ProfileRef = None) -> Path:
    """Return the non-secret Steam credential metadata path."""
    return get_steam_dir(profile) / "credential_meta.json"


def get_steam_cache_dir(profile: ProfileRef = None, profile_key: str | None = None) -> Path:
    """Return the Steam cache root or a hashed account-specific cache folder."""
    d = get_steam_dir(profile) / "cache"
    if profile_key:
        d = d / profile_key
    d.mkdir(parents=True, exist_ok=True)
    return d



def reset_module_cache() -> None:
    """Clear the module-level resolved path cache (for testing)."""
    global _resolved_base, _resolved_profile
    _resolved_base = None
    _resolved_profile = None
