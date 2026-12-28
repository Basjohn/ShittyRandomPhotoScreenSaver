"""Media transport surface must never introduce a second product-default authority.

This catches the runtime fallback regression detected by the
repository-wide defaults-authority audit. The selected theme material remains
owned by widgets.global, while the legacy Media key is preserved for old profiles.
"""
from __future__ import annotations

from pathlib import Path

from core.settings.default_contract import require_canonical_default
from core.settings.defaults_authority_audit import audit_defaults_authority
from core.settings.settings_manager import SettingsManager
from ui.tabs.widgets_tab import WidgetsTab


ROOT = Path(__file__).resolve().parents[1]


def test_media_transport_material_has_canonical_default() -> None:
    value = require_canonical_default("widgets.media.controls_surface_material")
    assert isinstance(value, str)
    assert value.strip()


def test_media_transport_projection_uses_canonical_defaults() -> None:
    # The source check is intentionally global: a later settings refactor must
    # not relocate a second fallback into another presentation or save module.
    issues = audit_defaults_authority(ROOT)
    assert not issues, "\n".join(issue.render() for issue in issues)


def test_the_media_page_leaves_the_older_value_as_it_is_stored(qt_app, tmp_path) -> None:
    saver = (ROOT / "ui/tabs/widgets_tab_media.py").read_text(encoding="utf-8")
    projection = (ROOT / "rendering/quick/widgets/media.py").read_text(encoding="utf-8")
    assert "controls_surface_material" not in saver
    assert 'merged["controls_surface_material"]' in projection
    assert 'get("controls_surface_material", "inherit")' not in projection

    store = SettingsManager(application="media_older_value", storage_base_dir=tmp_path)
    store.set_many({"widgets.family_activation.media": True, "widgets.media.controls_surface_material": "of an older profile"})
    tab = WidgetsTab(store)
    try:
        tab.media_show_album.setChecked(not tab.media_show_album.isChecked())
        tab.flush_pending_changes(force=True)
        assert store.get("widgets.media.controls_surface_material") == "of an older profile"
        assert store.get("widgets.media.show_album") is tab.media_show_album.isChecked()
    finally:
        tab.deleteLater()
        assert store.flush(timeout=5.0)
