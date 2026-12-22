"""Qt-free source contracts for the theme folder and static asset ownership (what the installers put in the folder
is ``tests/test_media_controls_surface_and_installer_choices.py``)."""
from __future__ import annotations

from pathlib import Path
import importlib.util
import pytest


ROOT = Path(__file__).resolve().parents[1]


def _text(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def test_immutable_widget_assets_use_the_canonical_qrc_lane() -> None:
    qrc = _text(ROOT / "ui" / "resources" / "assets.qrc")
    font_registration = _text(ROOT / "ui" / "font_registration.py")
    ui_init = _text(ROOT / "ui" / "__init__.py")
    styles = _text(ROOT / "ui" / "tabs" / "shared_styles.py")

    # Immutable assets use one canonical runtime QRC namespace.
    assert '<qresource prefix="/srpss">' in qrc
    assert "fonts/Jost-Regular.ttf" in qrc
    assert "combobox_closed.svg" in qrc
    assert "branding/logos/Steam_Logo_Cropped.png" in qrc
    assert "weather/presented/clear-day.png" in qrc
    assert ":/srpss/fonts/Jost-Regular.ttf" in font_registration
    # Circle indicators come from the QRC lane (recoloured copies only for dark-text themes).
    assert 'f":/srpss/ui/icons/circle_checkbox_{name}.svg"' in styles
    assert "ensure_core_resources" in ui_init
    assert "assets_rc" not in ui_init

    # Runtime presenters use QRC URLs and never reintroduce image-root probing.
    achievement = _text(ROOT / "rendering" / "quick" / "widgets" / "achievement_pulse.py")
    abandonment = _text(ROOT / "rendering" / "quick" / "widgets" / "abandonment_issues.py")
    assert 'resource_url("branding/logos/Steam_Logo_Cropped.png")' in achievement
    assert 'resource_url("branding/logos/Steam_Logo_Cropped.png")' in abandonment
    assert ".resolve().as_uri()" not in achievement


def test_generated_widget_themes_only_serialize_admitted_semantic_roles() -> None:
    roles_source = _text(ROOT / "ui" / "widget_visual_roles.py")
    # The generated pack is intentionally sparse: it may define shared roles that
    # some consumers have not adopted yet, but it must never serialize local.*
    # presentation terminals or invent per-family persistence vocabulary.
    assert '"header.fill": "local.header.fill"' in roles_source

    for theme_path in (ROOT / "themes" / "widgets").glob("*.srwtheme"):
        payload = theme_path.read_text(encoding="utf-8")
        assert '"local.' not in payload, theme_path.name


def test_lazy_theme_pages_refresh_without_polling_or_cross_tab_theme_owner() -> None:
    widgets = _text(ROOT / "ui" / "tabs" / "widgets_tab_defaults.py")
    themes = _text(ROOT / "ui" / "tabs" / "themes_tab.py")

    # Already-built General swatches follow the process-local publication event.
    assert "subscribe_widget_theme" in widgets
    assert "_widget_theme_controls_unsubscribe" in widgets
    assert "tab.destroyed.connect(_unsubscribe)" in widgets

    # The Themes page follows the store's own change signal, never a recurring watcher.
    assert "settings.settings_changed.connect(self._on_store_changed)" in themes
    assert "QTimer" not in themes


@pytest.mark.parametrize("diagnostic", [False, True])
def test_frozen_theme_root_uses_same_programdata_srpss_asset_root_as_presets(monkeypatch, tmp_path, diagnostic, windows_platform) -> None:
    from core import build_profile

    monkeypatch.setattr(build_profile, "is_diagnostic_build", lambda: diagnostic)
    path = ROOT / "ui" / "settings_theme_paths.py"
    spec = importlib.util.spec_from_file_location("_srpss_settings_theme_paths_test", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)

    program_data = tmp_path / "ProgramData"
    monkeypatch.setenv("PROGRAMDATA", str(program_data))
    monkeypatch.setattr(module, "_is_frozen_runtime", lambda: True)
    assert module.resolve_settings_themes_directory() == program_data / "SRPSS" / "themes"

    explicit = tmp_path / "explicit-themes"
    assert module.resolve_settings_themes_directory(explicit) == explicit

    monkeypatch.setattr(module, "_is_frozen_runtime", lambda: False)
    assert module.resolve_settings_themes_directory() == ROOT / "themes"
