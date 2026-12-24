from __future__ import annotations

from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def test_lazy_visualizer_body_factory_cleans_failed_qt_body_before_reraise(monkeypatch) -> None:
    """A builder that created its container and then failed hydration has the body retired and the error re-raised."""
    from types import SimpleNamespace

    from ui.tabs import widgets_tab_media as media

    mode_id = "spectrum"
    attr = media._VIS_MODE_CONTAINER_ATTR[mode_id]
    container = SimpleNamespace()
    tab = SimpleNamespace()

    def builder(built_tab, _layout, _mode) -> None:
        setattr(built_tab, attr, container)       # the container joins the live layout before hydration

    class _Boom(RuntimeError):
        pass

    def hydrate(*_args, **_kwargs) -> None:
        raise _Boom("hydration failed")

    monkeypatch.setattr(media, "build_studio_owned_mode_ui", builder)
    monkeypatch.setattr(media, "_hydrate_visualizer_mode_body", hydrate)
    retired: list = []
    media._install_visualizer_body_host(tab, SimpleNamespace(), retire_body=lambda m, body: retired.append((m, body)))

    with pytest.raises(_Boom):
        tab._vis_body_host.select(mode_id)
    assert retired == [(mode_id, container)]
    assert not tab._vis_body_host.is_constructed(mode_id)


def test_mode_body_marks_bodies_and_builds_no_custom_only_regions() -> None:
    """A mode body is marked for stale-body cleanup and builds no Custom-only region (nothing can flash, A-12)."""
    source = (ROOT / "ui/tabs/media/builder_scaffold.py").read_text(encoding="utf-8")
    assert 'body_object_name = f"visualizer_mode_body_{mode_key}"' in source
    assert "candidate.objectName() == body_object_name" in source
    assert "parent_layout.removeWidget(stale)" in source
    for region in ("set_advanced_container", "set_technical_container", "build_per_mode_technical_group"):
        assert region not in source, region


def test_collapsible_builder_bucket_keys_are_registered_in_canonical_ui_defaults() -> None:
    """Every persisted bucket used by a lazy builder must exist canonically.

    This stays Qt-free on purpose so a Settings bucket rename/addition cannot
    escape CI merely because PySide6 is unavailable in the test environment.
    """
    from core.settings.default_settings import DEFAULT_SETTINGS
    from core.settings.visualizer_mode_settings import iter_mode_settings

    expected = set(DEFAULT_SETTINGS["ui"]["visualizer_bucket_states"])
    discovered = {f"{spec.mode_id}:{bucket.key}" for spec in iter_mode_settings() for bucket in spec.buckets}
    assert discovered
    missing = discovered - expected
    assert not missing, f"Visualizer builder bucket(s) missing canonical UI defaults: {sorted(missing)}"


def test_dynamic_accessory_bootstrap_does_not_consult_incompatible_active_mode() -> None:
    """Parked shared accessories acquire persisted state only after compatible placement."""
    source = (ROOT / "ui/tabs/media/builder_scaffold.py").read_text(encoding="utf-8")
    start = source.index("def build_dynamic_collapsible_bucket(")
    end = source.index("\ndef build_mode_body(", start)
    dynamic = source[start:end]
    assert "initial_expanded=False" in dynamic


def test_3d_builder_bucket_identities_are_declared_by_their_current_owners() -> None:
    """Builder/spec bucket identities must resolve to the canonical UI schema.

    The inventory is an extensible code-owned schema, not an immutable list of
    yesterday's bucket names or the operator's currently expanded state.
    """
    from core.settings.default_settings import DEFAULT_SETTINGS
    from core.settings.visualizer_mode_settings import require_mode_settings

    canonical = set(DEFAULT_SETTINGS["ui"]["visualizer_bucket_states"])
    for mode in ("extruded_spectrum", "shockwave_grid", "sphere"):
        declared = {f"{mode}:{bucket.key}" for bucket in require_mode_settings(mode).buckets}
        assert declared, f"No real UI buckets registered for {mode}"
        assert declared <= canonical, f"Unregistered {mode} bucket identities: {sorted(declared-canonical)}"
