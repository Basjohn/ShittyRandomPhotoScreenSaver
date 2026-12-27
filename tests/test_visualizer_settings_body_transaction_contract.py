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
