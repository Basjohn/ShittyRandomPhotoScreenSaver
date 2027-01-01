"""The Studio's scene never follows the Settings theme; only its chrome does (every registered Studio).

Each registered Studio is opened twice through the hidden ``HiddenStudioSurface``, under contrasting test-owned
dark and light Settings themes (active theme and Studio tokens both), at the same fixture and time. With the chrome
drawn over the scene hidden (toolbars, handles, the frame's border), the viewport slot's pixels must be the same, up to
the documented multisample noise (``tests/_msaa_render_noise.py``).

The leak this guards (6 Nov): production modes draw over their card (transparent backgrounds, translucent bubble
rims), so the themed viewport surface under the scene composited into it (Bubble 7-9 levels on its rims;
Spectrum, Sphere, DevCurve, Oscilloscope, Extruded Spectrum: their whole background). The viewport now lays one fixed
backing under the scene's region (``ui.studio.native_viewport.SCENE_BACKING``), the one snapshots use. The negative
control renders with that backing transparent and finds the theme in the scene.

Nothing shows a window.
"""
from __future__ import annotations

from dataclasses import replace

import numpy as np
import pytest
from PySide6.QtCore import QPointF

from tests._msaa_render_noise import MSAA_NOISE_LEVELS, MSAA_NOISE_SHARE, msaa_render_difference
from ui.studio.registry import studio_modes

pytestmark = pytest.mark.usefixtures("native_core")


class _Store:
    def __init__(self, mode):
        from core.settings.visualizer_settings_snapshot import activation_visualizer_section
        from tests._visualizer_frozen_settings import frozen_visualizer_settings
        self.values = activation_visualizer_section(
            {**frozen_visualizer_settings(mode), "mode": mode}, mode, resolve_preset_indices=False)

    def snapshot(self):
        return dict(self.values)

    def commit(self, values, changed):
        self.values.update(values)
        return dict(self.values)

    def preset_label(self):
        return "Preset"


class _Presence:
    concealed = False

    def conceal(self):
        pass

    def reveal(self):
        pass


def _viewport_luminance(theme) -> float:
    from ui.studio.theme import studio_theme
    text = studio_theme(theme)["viewportBg"].lstrip("#")[-6:]
    return sum(int(text[i:i + 2], 16) for i in (0, 2, 4))


def _require_theme_contrast(dark, light):
    from ui.theme_semantics import settings_theme_is_light
    assert not settings_theme_is_light(dark) and settings_theme_is_light(light)
    assert _viewport_luminance(light) - _viewport_luminance(dark) > 128


@pytest.fixture(scope="module")
def dark_and_light():
    """Opposing test-owned colours, independent of the operator's theme catalogue."""
    from ui.settings_theme_spec import DEFAULT_DARK_SETTINGS_THEME, NativeBackdropStyle, Rgba
    themes = []
    for tone, background, ink in (("dark", 0, 255), ("light", 255, 0)):
        surface, text = Rgba(background, background, background), Rgba(ink, ink, ink)
        themes.append(replace(
            DEFAULT_DARK_SETTINGS_THEME, name=f"Scene fixture {tone}",
            backdrop=NativeBackdropStyle("off", surface),
            colors={**DEFAULT_DARK_SETTINGS_THEME.colors, "text.primary": text, "panel.group.surface": surface},
            values={**DEFAULT_DARK_SETTINGS_THEME.values, "text.tone": tone}))
    dark, light = themes
    _require_theme_contrast(dark, light)
    return dark, light


def _named(root, name):
    found, stack = [], [root]
    while stack:
        item = stack.pop()
        if item.objectName() == name:
            found.append(item)
        stack.extend(item.childItems())
    return found


def _settle(controller, surface, *, analysis: bool) -> None:
    """Pump until the evaluator shows the exact frame: no background analysis (when ``analysis``) and no budgeted
    replay still converging. An engine-answer mode reuses the process's analysed answers (``analysed_cache``), so a
    session after another one starts straight on an exact replay that a frame budget spreads over frames, the frame
    shown before staying meanwhile: a capture taken a few frames after a seek showed the pre-seek (silent) frame."""
    import time
    evaluator, began = controller.evaluator, time.monotonic()
    while time.monotonic() - began < 90.0:              # shaders new to the driver take a while
        surface.pump()
        waits = {"preparing": controller.bridge.viewportStatus == "preparing",
                 "analysing": analysis and getattr(evaluator, "analysing", False),
                 "converging": getattr(evaluator, "converging", False),
                 "records short": not analysis and surface.viewport.route.records_short}    # a picture kept over many
        if not any(waits.values()):
            return
        time.sleep(0.005)
    raise AssertionError(f"the scene did not come to rest: {waits}")


def _scene_pixels(qt_app, mode, theme, *, settle: bool = True):
    """The viewport slot's pixels with every chrome item drawn over the scene hidden. ``settle=False`` is the former
    capture (waiting only for the viewport to stop preparing)."""
    from tools.gl_error_policy import disable_per_call_gl_error_checking
    from ui.settings_theme_runtime import get_active_settings_theme, set_active_settings_theme
    from ui.studio.controller import StudioController
    from ui.studio.registry import create_adapter
    from ui.studio.surface import HiddenStudioSurface
    from ui.studio.theme import studio_theme
    disable_per_call_gl_error_checking()
    original = get_active_settings_theme()
    set_active_settings_theme(theme)
    adapter = create_adapter(mode)
    adapter.recorded_clips = lambda: ()
    surfaces = []

    def factory(controller):
        surfaces.append(HiddenStudioSurface(controller, size=(1600, 900), present_on_show=False))
        return surfaces[0]
    controller = StudioController(adapter, _Store(mode), _Presence(), factory,
                                  theme_provider=lambda: studio_theme(theme))
    try:
        assert controller.open()
        surface = surfaces[0]
        if settle:
            _settle(controller, surface, analysis=True)
        else:
            for _ in range(400):
                surface.pump()
                if controller.bridge.viewportStatus != "preparing":
                    break
        assert controller.bridge.viewportStatus == "live", controller.bridge.viewportError
        controller.seek(2.0)
        surface.pump(2)
        if settle:
            _settle(controller, surface, analysis=False)
        (frame,) = _named(surface.host.root, "viewportFrame")
        slot, viewport = surface.host.slot, surface.viewport
        for child in frame.childItems():                 # toolbars and the border drawn over the scene
            if child is not slot and child.objectName() != "viewportFrameSurface":
                child.setVisible(False)
        for child in slot.childItems():                  # handles, status overlays, letterbox outline
            if child is not viewport:
                child.setVisible(False)
        surface.pump(3)
        image = surface.grab()
        origin = slot.mapToScene(QPointF(0, 0))
        x0, y0 = int(round(origin.x())) + 4, int(round(origin.y())) + 4
        pixels = image[y0:y0 + int(slot.height()) - 8, x0:x0 + int(slot.width()) - 8].copy()
        assert pixels[..., :3].std() > 2.0, "the scene drew nothing"
        return pixels
    finally:
        controller.close()
        set_active_settings_theme(original)


@pytest.mark.parametrize("mode", [entry.mode_id for entry in studio_modes()])
def test_the_scene_is_the_same_under_a_dark_and_a_light_theme(qt_app, dark_and_light, mode, tmp_path):
    from time import monotonic

    from PIL import Image
    pictures, took = [], []
    for theme in dark_and_light:
        began = monotonic()
        pictures.append(_scene_pixels(qt_app, mode, theme))
        took.append(round(monotonic() - began, 1))
    largest, share = msaa_render_difference(*pictures)
    if largest > MSAA_NOISE_LEVELS or share > MSAA_NOISE_SHARE:
        for name, pixels in zip(("dark", "light"), pictures, strict=True):          # a picture not made whole looks the same
            Image.fromarray(pixels[..., :3]).save(tmp_path / f"{name}.png")         # to the numbers as a theme that leaks
        raise AssertionError(f"{mode}: the scene follows the Settings theme, or one picture is not whole ({largest} levels on "
                             f"{share:.2%} of its pixels; made in {took} s; both are in {tmp_path})")


def test_without_the_scene_backing_the_theme_leaks_into_the_scene_negative_control(qt_app, dark_and_light,
                                                                                 monkeypatch):
    from ui.studio import native_viewport
    monkeypatch.setattr(native_viewport, "SCENE_BACKING", (0.0, 0.0, 0.0, 0.0))    # the slot's chrome shows through
    dark, light = dark_and_light
    for mode in ("bubble", "spectrum"):
        largest, share = msaa_render_difference(_scene_pixels(qt_app, mode, dark), _scene_pixels(qt_app, mode, light))
        assert not (largest <= MSAA_NOISE_LEVELS and share <= MSAA_NOISE_SHARE), (mode, largest, share)


# ----------------------------- the capture is the same whatever an earlier session left in the analysed-answer cache
def _warm_engine_answers(qt_app, mode, theme):
    """A session that waited for its analysis leaves the answers in the process cache (as any earlier test may)."""
    from ui.studio.engine_answers import analysed_cache
    _scene_pixels(qt_app, mode, theme)
    assert analysed_cache(mode), "the warming session left no analysed answers"


def test_a_warm_analysed_answer_cache_still_captures_the_scene(qt_app, dark_and_light):
    """The 6 Nov combined-run failure: any earlier Spectrum session that waited for its analysis made this capture
    black. The capture now waits for the exact frame."""
    dark, _light = dark_and_light
    _warm_engine_answers(qt_app, "spectrum", dark)
    assert _scene_pixels(qt_app, "spectrum", dark)[..., :3].std() > 2.0


def test_the_former_capture_on_a_warm_cache_shows_the_pre_seek_frame_negative_control(qt_app, dark_and_light):
    dark, _light = dark_and_light
    _warm_engine_answers(qt_app, "spectrum", dark)
    with pytest.raises(AssertionError, match="the scene drew nothing"):
        _scene_pixels(qt_app, "spectrum", dark, settle=False)


def test_scene_fixture_inputs_do_not_read_authored_content(monkeypatch):
    def forbidden(*args, **kwargs):
        raise AssertionError("scene fixtures must not read authored presets or themes")

    monkeypatch.setattr("core.settings.visualizer_presets.resolve_visualizer_activation_payload", forbidden)
    monkeypatch.setattr("core.settings.visualizer_presets.get_presets", forbidden)
    monkeypatch.setattr("tools.shipped_themes.load_window_theme", forbidden)
    monkeypatch.setattr("ui.appearance_theme.load_appearance_file", forbidden)
    for entry in studio_modes():
        values = _Store(entry.mode_id).snapshot()
        assert values["mode"] == entry.mode_id and values["enabled"]
    dark, light = dark_and_light.__wrapped__()
    assert dark is not light
    with pytest.raises(AssertionError):
        _require_theme_contrast(dark, dark)
