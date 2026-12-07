"""Settings material underlay: the non-Windows stand-in for every native material (Glass, Acrylic, Frosted, Mica,
Smoked), in the Settings dialog and the Studio window that wears the same material.

Themes here are test-owned derivations of the code default, never curated files.
"""
from __future__ import annotations

from dataclasses import replace

import pytest

from ui.settings_material_underlay import DARK_MATERIAL_NEUTRAL, LIGHT_MATERIAL_NEUTRAL, material_underlay
from ui.settings_theme_spec import DEFAULT_DARK_SETTINGS_THEME, NativeBackdropStyle, Rgba


def _theme(mode: str, tint: Rgba = Rgba(0, 0, 0, 0), *, light: bool = False):
    colors = dict(DEFAULT_DARK_SETTINGS_THEME.colors)
    if light:
        colors["text.primary"] = Rgba(20, 20, 24, 255)
        colors["panel.group.surface"] = Rgba(236, 238, 240, 220)
    return replace(DEFAULT_DARK_SETTINGS_THEME, backdrop=NativeBackdropStyle(mode=mode, tint=tint), colors=colors)


def test_glass_is_an_untinted_neutral_matching_palette_polarity() -> None:
    assert material_underlay(_theme("glass", Rgba(250, 0, 0, 0))) == DARK_MATERIAL_NEUTRAL
    assert material_underlay(_theme("glass", light=True)) == LIGHT_MATERIAL_NEUTRAL


def test_acrylic_qt_window_fill_applies_tint_once_above_neutral_underlay() -> None:
    from ui.theme_semantics import composite_over
    theme = _theme("acrylic", Rgba(200, 40, 120, 128))
    neutral = material_underlay(theme)
    assert neutral == DARK_MATERIAL_NEUTRAL
    expected = composite_over(theme.color("window.dialog_glass"), composite_over(theme.material_tint(), neutral))
    actual = composite_over(theme.window_surface(), neutral)
    assert max(abs(a-b) for a,b in zip(actual.as_tuple(), expected.as_tuple())) <= 1


class _DialogStub:
    """Just the state the backdrop owner touches; methods are the production ones."""

    from ui.settings_dialog import SettingsDialog as _Dialog

    _apply_native_backdrop_theme = _Dialog._apply_native_backdrop_theme
    _apply_material_underlay = _Dialog._apply_material_underlay
    _opaque_body_underlay = staticmethod(_Dialog._opaque_body_underlay)

    def __init__(self) -> None:
        self._backdrop_applied = False
        self._native_backdrop_mode = None
        self._material_underlay = None
        self.updates = 0

    def winId(self) -> int:
        return 4242

    def update(self) -> None:
        self.updates += 1


def _forbid_native(monkeypatch) -> None:
    def forbidden(*_args, **_kwargs):
        raise AssertionError("native DWM backdrop must not be called off Windows")

    for name in ("enable_acrylic_blur", "enable_glass_blur", "disable_blur"):
        monkeypatch.setattr(f"core.windows.dwm_blur.{name}", forbidden)


@pytest.mark.parametrize("mode", ["frosted", "mica", "smoked"])
def test_the_newer_materials_apply_derived_tint_in_shared_qt_window_fill(mode) -> None:
    from ui.theme_semantics import composite_over
    theme = _theme(mode, Rgba(90, 30, 110, 120))
    tint = theme.material_tint()
    assert tint is not None and tint != theme.backdrop.tint
    neutral = material_underlay(theme)
    assert neutral == DARK_MATERIAL_NEUTRAL
    expected = composite_over(theme.color("window.dialog_glass"), composite_over(tint, neutral))
    actual = composite_over(theme.window_surface(), neutral)
    assert max(abs(a-b) for a,b in zip(actual.as_tuple(), expected.as_tuple())) <= 1


@pytest.mark.parametrize("mode", ["glass", "acrylic", "frosted", "mica", "smoked"])
def test_non_windows_paints_the_underlay_and_never_touches_dwm(monkeypatch, mode) -> None:
    monkeypatch.setattr("core.platform_paths.IS_WINDOWS", False)
    _forbid_native(monkeypatch)
    dialog = _DialogStub()
    theme = _theme(mode, Rgba(90, 30, 110, 120))

    assert dialog._apply_native_backdrop_theme(theme) is False
    expected = material_underlay(theme)
    assert dialog._material_underlay.getRgb() == (expected.r, expected.g, expected.b, 255)
    assert dialog._backdrop_applied is True and dialog._native_backdrop_mode == mode
    assert dialog.updates == 1

    # Off replaces the material substitute with the opaque body (the shell surface at full alpha, as on Windows);
    # no native call either.
    off = _theme("off")
    dialog._apply_native_backdrop_theme(off)
    surface = off.window_surface()
    assert dialog._material_underlay.getRgb() == (surface.r, surface.g, surface.b, 255)


# ----------------------------------------------------------------- the Studio window (same material, same underlay)
ALL_MATERIALS = ("glass", "acrylic", "frosted", "mica", "smoked")


def _rgba(text: str) -> tuple[int, int, int, int]:
    """A Studio token (``#rrggbb`` or ``#aarrggbb``) as RGBA."""
    digits = text.lstrip("#")
    if len(digits) == 6:
        return int(digits[0:2], 16), int(digits[2:4], 16), int(digits[4:6], 16), 255
    return int(digits[2:4], 16), int(digits[4:6], 16), int(digits[6:8], 16), int(digits[0:2], 16)


def _window_role(theme) -> Rgba:
    try:
        return theme.window_surface()
    except KeyError:
        return Rgba(60, 60, 60, 20)                 # the Studio theme owner's own fallback


@pytest.mark.parametrize("light", [False, True])
@pytest.mark.parametrize("mode", ALL_MATERIALS)
def test_non_windows_studio_window_surface_is_composed_over_the_underlay(monkeypatch, mode, light) -> None:
    from ui.studio.theme import studio_theme

    theme = _theme(mode, Rgba(90, 30, 110, 120), light=light)
    # Control: on Windows the material shows through the window surface.
    monkeypatch.setattr("core.platform_paths.IS_WINDOWS", True)
    assert _rgba(studio_theme(theme)["windowSurface"])[3] < 255

    monkeypatch.setattr("core.platform_paths.IS_WINDOWS", False)
    tokens = studio_theme(theme)
    assert tokens["backdrop"] == mode
    red, green, blue, alpha = _rgba(tokens["windowSurface"])
    assert alpha == 255                              # nothing beneath the window shows through
    underlay, role = material_underlay(theme), _window_role(theme)
    weight = role.a / 255
    expected = [channel * weight + base * (1 - weight)
                for channel, base in zip((role.r, role.g, role.b), (underlay.r, underlay.g, underlay.b))]
    assert all(abs(got - want) <= 1 for got, want in zip((red, green, blue), expected))


def test_non_windows_studio_off_stays_its_opaque_normal_window(monkeypatch) -> None:
    from ui.studio.theme import studio_theme

    theme = _theme("off")
    monkeypatch.setattr("core.platform_paths.IS_WINDOWS", True)
    windows = studio_theme(theme)["windowSurface"]
    monkeypatch.setattr("core.platform_paths.IS_WINDOWS", False)
    assert studio_theme(theme)["windowSurface"] == windows and _rgba(windows)[3] == 255


def test_non_windows_studio_window_never_calls_the_native_backdrop(monkeypatch) -> None:
    from types import SimpleNamespace

    from ui.studio.surface import StudioWindowSurface

    calls: list[str] = []
    monkeypatch.setattr("core.windows.dwm_blur.apply_backdrop",
                        lambda _hwnd, mode, _tint=None: calls.append(mode) or True)

    def surface(mode: str) -> SimpleNamespace:
        return SimpleNamespace(material=mode, backdrop_applied=False, theme=_theme(mode, Rgba(90, 30, 110, 120)),
                               window=SimpleNamespace(winId=lambda: 4242), _applied_backdrop_request=None)

    monkeypatch.setattr("core.platform_paths.IS_WINDOWS", False)
    for mode in ALL_MATERIALS:
        assert StudioWindowSurface.apply_backdrop(surface(mode)) is False
    assert calls == []
    # Control: the same surfaces on Windows reach the shared mapping with each material.
    monkeypatch.setattr("core.platform_paths.IS_WINDOWS", True)
    for mode in ALL_MATERIALS:
        assert StudioWindowSurface.apply_backdrop(surface(mode)) is True
    assert calls == ["glass"] * len(ALL_MATERIALS)
