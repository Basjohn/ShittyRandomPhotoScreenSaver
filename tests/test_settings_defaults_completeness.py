"""Every key the runtime can resolve has a canonical default. A missing one is found here, and not when a page of Settings
is built or a mode is chosen."""
from __future__ import annotations

from core.settings.default_contract import require_canonical_default
from core.settings.models._visualizer_helpers import PER_MODE_TECHNICAL_MODES
from core.settings.visualizer_mode_registry import get_owned_mode_setting_keys
from rendering.widget_descriptors import get_widget_default_init_descriptors


def _resolvable_keys():
    """(section, key, who asks for it). Only what a mode owns: an output it never consumes needs no stored key."""
    for descriptor in get_widget_default_init_descriptors():
        yield descriptor.section, descriptor.key, descriptor.attr_name
    for mode in PER_MODE_TECHNICAL_MODES:
        for kind in ("technical", "shared_bar"):
            for key in get_owned_mode_setting_keys(mode, kind):
                yield "spotify_visualizer", f"{mode}_{key}", kind


def test_every_runtime_resolvable_key_has_a_canonical_default() -> None:
    keys = list(_resolvable_keys())
    defaults = {section: require_canonical_default(f"widgets.{section}") for section in {key[0] for key in keys}}
    assert keys
    assert [key for key in keys if key[1] not in defaults[key[0]]] == []
