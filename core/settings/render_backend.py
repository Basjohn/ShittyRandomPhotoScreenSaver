"""The Graphics Backend setting (Settings -> Display): ``display.render_backend_mode``.

The one owner of what the key admits and of the read the backend owner (``rendering.quick.bootstrap``) makes once, at
the product start, before Qt exists. A change applies at the next start, never in a running process.

Compatibility bridge (``Docs/Architecture/Persisted_Input_Compatibility.md``): before the setting had a row in
Settings (D10's flip), the key was repaired to ``opengl`` at every start, so a stored ``opengl`` then was never a
choice. A profile without the ``render_backend_choice_version`` metadata stamp is such a profile: its value reads as
the canonical default, and ``SettingsManager.validate_and_repair`` rewrites it once and stamps the profile. From then
on the stored value is the operator's choice.
"""

from __future__ import annotations

from collections.abc import Mapping
from pathlib import Path
from typing import Any

RENDER_BACKEND_KEY = "display.render_backend_mode"
#: The values the key admits (``rendering.quick.bootstrap.QUICK_BACKENDS`` is the same pair).
RENDER_BACKENDS = ("vulkan", "opengl")
#: Profile metadata stamp: present once the stored value is a choice made with the Graphics Backend row.
RENDER_BACKEND_CHOICE_METADATA_KEY = "render_backend_choice_version"
RENDER_BACKEND_CHOICE_VERSION = 1


def render_backend_default(application: str | None = None) -> str:
    from core.settings.default_contract import require_canonical_default

    return str(require_canonical_default(RENDER_BACKEND_KEY, application))


def stored_value_is_a_choice(metadata: Mapping[str, Any]) -> bool:
    """Whether the profile's stored backend was chosen with the Graphics Backend row (the bridge above)."""
    try:
        return int(metadata.get(RENDER_BACKEND_CHOICE_METADATA_KEY, 0) or 0) >= RENDER_BACKEND_CHOICE_VERSION
    except (TypeError, ValueError):
        return False


def admit_render_backend(value: Any, metadata: Mapping[str, Any], application: str | None = None) -> str:
    """The backend a stored value names: an admitted value of a stamped profile as is, anything else the default."""
    if stored_value_is_a_choice(metadata):
        text = str(value or "").strip().lower()
        if text in RENDER_BACKENDS:
            return text
    return render_backend_default(application)


def read_render_backend_setting(*, storage_base_dir: Path | None = None) -> str:
    """The Graphics Backend setting of this process's profile, read once from its settings file (no Qt, no
    ``SettingsManager``: the backend is chosen before the application exists). A missing or unreadable file, or an
    unadmitted value, reads as the canonical default."""
    from core.settings.json_store import determine_storage_path, get_json_settings_store
    from core.settings.storage_paths import detect_current_profile

    profile = detect_current_profile(default="Screensaver") if storage_base_dir is None else "Screensaver"
    store = get_json_settings_store(storage_path=determine_storage_path(profile, base_dir=storage_base_dir),
                                    profile=profile)
    return admit_render_backend(store.value(RENDER_BACKEND_KEY), store.metadata(), profile)
