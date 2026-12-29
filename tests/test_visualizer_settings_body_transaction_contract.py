from __future__ import annotations


import pytest


def test_lazy_visualizer_body_factory_cleans_failed_qt_body_before_reraise(monkeypatch) -> None:
    """A builder that created its container and then failed hydration has the body retired and the error re-raised."""
    from types import SimpleNamespace

    from ui.tabs import visualizers_page_settings as media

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


def test_a_mode_body_takes_the_place_of_one_that_was_left_behind(qt_app, monkeypatch) -> None:
    """A build that failed half way leaves its body in the page: the next one takes it out, and no other mode's."""
    from types import SimpleNamespace

    from PySide6.QtWidgets import QLabel, QVBoxLayout, QWidget

    from ui.tabs.media import preset_slider
    from ui.tabs.media.builder_scaffold import build_mode_body

    class Slider(QLabel):
        def __init__(self, _mode) -> None:
            super().__init__()
            self.preset_changed = SimpleNamespace(connect=lambda _slot: None)

    monkeypatch.setattr(preset_slider, "VisualizerPresetSlider", Slider)
    page = QWidget()
    layout = QVBoxLayout(page)
    tab = SimpleNamespace(_settings=None, _on_visualizer_preset_changed=None)

    def build(mode):
        return build_mode_body(tab, layout, mode_key=mode, settings_container_attr="body", preset_slider_attr="slider").container
    left_behind, other = build("spectrum"), build("devcurve")
    again = build("spectrum")
    assert [layout.itemAt(i).widget() for i in range(layout.count())] == [other, again]
    assert left_behind.isHidden() and not other.isHidden()
