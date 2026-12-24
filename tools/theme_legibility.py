"""Theme legibility: every text role of an Appearance Theme against what it is composed over, on its material.

The Settings window composes its semantic surfaces over a native material, and the material over the desktop. The
model here is analytic and conservative: compositing is affine in the desktop colour and luminance is monotone in
every channel, so over any desktop (busy or flat) the composed surface's luminance lies between its value over a
black and over a white desktop. The worst contrast of a text role over every wallpaper is therefore the worse of
those two (or 1:1 when the text's own luminance lies between them). A heavy blur only narrows that range.

* Settings: ``settings_theme_legibility`` -- each text role over the stack of surfaces it sits on
  (``SETTINGS_TEXT_STACKS``), over ``window.dialog_glass``, over the theme's material
  (``SettingsThemeSpec.native_tint``: Glass and Off show the desktop itself; the tinted materials lay their
  derived tint over it), over a black and a white desktop.
* Widget cards: ``widget_theme_legibility`` -- each card text role over the card's own surfaces.
* Widget cards on their material (``--card-materials``): ``widget_material_legibility`` -- each card text role
  over the card's composed legibility panel over a black and a white wallpaper, as the production solver
  (``rendering/quick/qml/MaterialSurface.qml`` / ``SurfaceContrast.js``, evaluated in a QML engine, no window)
  composes it (dark ink on the bounded panel, light ink on the floor-holding panel), each role with its own
  corrected ink as a text run on that card gets it (Docs/Architecture/Card_Surface_Materials.md 3.3). Pixels:
  ``tools/surface_material_capture.py --legibility``.

Bars: 4.5:1 for small text, 3:1 for large text (WCAG AA). Disabled roles are exempt from those (inactive
controls); the disabled action text (``DISABLED_ACTION_TEXT_ROLE``) holds its own 3:1 floor
(``DISABLED_TEXT_FLOOR``) and is reported against it.
The contrast function is the canonical ``ui.theme_semantics.contrast_ratio``.

Usage:
  python tools/theme_legibility.py [--themes NAME ...] [--light] [--card-materials] [--json OUT]
"""
from __future__ import annotations

import argparse
import json
import sys
import types
from dataclasses import dataclass
from pathlib import Path

_PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))
if "ui" not in sys.modules:
    # The production ``ui`` package registers compiled Qt resources on import; the theme modules need none.
    _ui = types.ModuleType("ui")
    _ui.__path__ = [str(_PROJECT_ROOT / "ui")]
    sys.modules["ui"] = _ui

from ui.settings_theme_spec import Rgba  # noqa: E402
from ui.theme_semantics import composite_over, contrast_ratio  # noqa: E402
from tools import artifact_paths  # noqa: E402

SMALL_TEXT = 4.5
LARGE_TEXT = 3.0
DESKTOPS = {"black": Rgba(0, 0, 0, 255), "white": Rgba(255, 255, 255, 255)}

from ui.settings_surface_composition import (  # noqa: E402
    CONTROL_STATE_TEXT_STACKS, DISABLED_ACTION_TEXT_ROLE, DISABLED_ACTION_TEXT_STACKS, DISABLED_TEXT_FLOOR,
    SETTINGS_TEXT_STACKS)

# Widget card text roles and the opaque card surfaces they sit on.
WIDGET_TEXT_SURFACES: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("card.text", ("card.background", "widget.panel")),
    ("widget.muted", ("card.background", "widget.panel")),
    ("widget.accent", ("card.background", "widget.panel")),
    ("gmail.sender", ("card.background", "widget.panel")),
    ("header.text", ("card.background", "widget.panel")),
)


@dataclass(frozen=True)
class RoleResult:
    role: str
    worst: float
    bar: float
    where: str

    @property
    def passes(self) -> bool:
        return self.worst >= self.bar


def _opaque(color: Rgba) -> Rgba:
    return Rgba(color.r, color.g, color.b, 255)


def settings_material_base(theme, desktop: Rgba) -> Rgba:
    """What the Settings window's semantic surfaces are composed over on ``desktop``."""
    tint = theme.material_tint()
    return desktop if tint is None else composite_over(tint, desktop)



def settings_theme_legibility(theme) -> dict[str, RoleResult]:
    """Worst contrast per Settings text role over every desktop, on the theme's own material."""
    results: dict[str, RoleResult] = {}
    stacks = [(role, stack, LARGE_TEXT if large else SMALL_TEXT, theme.color(role))
              for role, stack, large in SETTINGS_TEXT_STACKS]
    stacks.extend((f"control.mode.{state}_text", stack, SMALL_TEXT, theme.mode_state_ink(state))
                  for state, stack in CONTROL_STATE_TEXT_STACKS)
    stacks.extend((DISABLED_ACTION_TEXT_ROLE, stack, DISABLED_TEXT_FLOOR, theme.color(DISABLED_ACTION_TEXT_ROLE))
                  for stack in DISABLED_ACTION_TEXT_STACKS)
    for role, stack, bar, ink in stacks:
        for desktop_name, desktop in DESKTOPS.items():
            surface = settings_material_base(theme, desktop)
            for layer in stack:
                surface = composite_over(theme.color(layer), surface)
            text = composite_over(ink, surface)
            ratio = contrast_ratio(text, surface)
            previous = results.get(role)
            if previous is None or ratio < previous.worst:
                results[role] = RoleResult(role, round(ratio, 2), bar, f"{stack[-1]} / {desktop_name} desktop")
    return results


def _card_colours(theme) -> dict[str, Rgba]:
    """The card colours the theme decides. A role it leaves out takes its parent's; one with no parent in the theme
    takes the card's own ink or surface, which the other roles stand for."""
    from ui.widget_visual_roles import materialize_theme_owned_optional_colors

    return {**materialize_theme_owned_optional_colors(theme), **theme.colors}


def widget_theme_legibility(theme) -> dict[str, RoleResult]:
    """Worst contrast per card text role over the card's own surfaces (and the header label on its fill)."""
    colours = _card_colours(theme)
    results: dict[str, RoleResult] = {}

    def record(role: str, ratio: float, where: str) -> None:
        previous = results.get(role)
        if previous is None or ratio < previous.worst:
            results[role] = RoleResult(role, round(ratio, 2), SMALL_TEXT, where)

    for role, surfaces in WIDGET_TEXT_SURFACES:
        for surface_role in surfaces:
            if role in colours and surface_role in colours:
                surface = _opaque(colours[surface_role])
                record(role, contrast_ratio(composite_over(colours[role], surface), surface), surface_role)
    if "header.fill" in colours and "header.text" in colours:
        header = composite_over(colours["header.fill"], _opaque(colours.get("widget.panel", colours["card.background"])))
        record("header.text", contrast_ratio(composite_over(colours["header.text"], header), header), "header.fill")
    return results


class _CardMaterialModel:
    """The production card material solver in a QML engine (never shown, nothing rendered)."""

    def __init__(self) -> None:
        from PySide6.QtGui import QGuiApplication
        from PySide6.QtQml import QJSEngine, QQmlEngine

        self._app = QGuiApplication.instance() or QGuiApplication(["theme-legibility"])
        self._qml_dir = _PROJECT_ROOT / "rendering" / "quick" / "qml"
        self._engine = QQmlEngine()
        self._js = QJSEngine()
        source = (self._qml_dir / "SurfaceContrast.js").read_text(encoding="utf-8").replace(".pragma library", "")
        assert not self._js.evaluate(source).isError()

    def poles_and_inks(self, material: str, tint: Rgba, text: Rgba, inks: dict[str, Rgba]):
        """(poles as 0-255 Rgba over black/white wallpapers, light_ink, corrected ink per role)."""
        from PySide6.QtCore import QUrl
        from PySide6.QtQml import QQmlComponent

        def qml(color: Rgba) -> str:
            return f'Qt.rgba({color.r / 255}, {color.g / 255}, {color.b / 255}, {color.a / 255})'

        component = QQmlComponent(self._engine)
        component.setData((f'import QtQuick\nMaterialSurface {{ material: "{material}"; '
                           f'tintColor: {qml(tint)}; normalColor: {qml(tint)}; textColor: {qml(text)} }}').encode(),
                          QUrl.fromLocalFile(str(self._qml_dir / "_theme_legibility_probe.qml")))
        item = component.create()
        if item is None:
            raise RuntimeError(component.errorString())
        try:
            raw = item.property("inkPoles")
            raw = raw.toVariant() if hasattr(raw, "toVariant") else raw
            poles = [[float(channel) for channel in pole] for pole in raw]
            limits = item.property("panelLimits")
            light_ink = limits.y() > 0.5
        finally:
            item.deleteLater()
        corrected = {}
        for role, ink in inks.items():
            value = self._js.evaluate(
                f"legibleInk({{r: {ink.r / 255}, g: {ink.g / 255}, b: {ink.b / 255}, a: {ink.a / 255}}}, 1.0, "
                f"{json.dumps(poles)}, true, {'true' if light_ink else 'false'})").toVariant()
            corrected[role] = Rgba(*(round(255 * channel) for channel in value[:4]))
        return [Rgba(*(round(255 * c) for c in pole)) for pole in poles], light_ink, corrected


_card_model: _CardMaterialModel | None = None


def widget_material_legibility(theme, material: str) -> dict[str, RoleResult]:
    """Worst contrast per card text role over the card's composed panel on ``material``."""
    global _card_model
    if _card_model is None:
        _card_model = _CardMaterialModel()
    colours = _card_colours(theme)
    roles = {role: colours[role] for role, _surfaces in WIDGET_TEXT_SURFACES if role in colours}
    poles, light_ink, inks = _card_model.poles_and_inks(material, theme.color("card.background"),
                                                         theme.color("card.text"), roles)
    results: dict[str, RoleResult] = {}
    for role, ink in inks.items():
        for name, pole in zip(DESKTOPS, poles):
            ratio = contrast_ratio(composite_over(ink, pole), pole)
            previous = results.get(role)
            if previous is None or ratio < previous.worst:
                results[role] = RoleResult(role, round(ratio, 2), SMALL_TEXT,
                                           f"{material} panel / {name} wallpaper"
                                           + ("" if ink == roles[role] else " (corrected ink)"))
    return results


def worst(results: dict[str, RoleResult]) -> RoleResult:
    return min(results.values(), key=lambda result: result.worst / result.bar)


def theme_legibility(document, *, card_materials=False) -> tuple[dict[str, RoleResult], dict[str, RoleResult]]:
    """(the Settings roles, the card roles) of one document; with ``card_materials`` the cards on their material too."""
    from ui.appearance_projection import project_appearance

    settings, cards = project_appearance(document)
    on_cards = widget_theme_legibility(cards)
    if card_materials and cards.surface_material not in (None, "normal"):
        for role, result in widget_material_legibility(cards, cards.surface_material).items():
            on_cards[f"{role} @material"] = result
    return settings_theme_legibility(settings), on_cards


def report(themes_root: Path, *, names=None, light_only=False, card_materials=False) -> list[dict]:
    from tools.shipped_themes import shipped_themes
    from ui.appearance_projection import project_appearance
    from ui.theme_semantics import settings_theme_is_light

    rows = []
    for shipped in shipped_themes(themes_root, builtin=True):
        settings, cards = project_appearance(shipped.document)
        if names and shipped.name not in names and (shipped.source_path is None or shipped.source_path.stem not in names):
            continue
        if light_only and not settings_theme_is_light(settings):
            continue
        s, w = theme_legibility(shipped.document, card_materials=card_materials)
        rows.append({
            "theme": shipped.name,
            "light": settings_theme_is_light(settings),
            "settings_material": settings.backdrop.mode,
            "card_material": cards.surface_material,
            "settings": {role: [r.worst, r.bar, r.where] for role, r in s.items()},
            "cards": {role: [r.worst, r.bar, r.where] for role, r in w.items()},
            "settings_failures": sorted(role for role, r in s.items() if not r.passes),
            "card_failures": sorted(role for role, r in w.items() if not r.passes),
        })
    return rows


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--themes-root", type=Path, default=_PROJECT_ROOT / "themes")
    parser.add_argument("--themes", nargs="+", metavar="NAME")
    parser.add_argument("--light", action="store_true", help="only light Settings themes (settings_theme_is_light)")
    parser.add_argument("--card-materials", action="store_true",
                        help="also each theme's card text over its composed material panel (QML solver, no window)")
    parser.add_argument("--json", type=artifact_paths.evidence_arg,
                        help="write the full per-role report here (inside the evidence layout, tools/artifact_paths.py)")
    args = parser.parse_args(argv)
    rows = report(args.themes_root, names=args.themes, light_only=args.light, card_materials=args.card_materials)
    for row in rows:
        s_worst = min(row["settings"].items(), key=lambda item: item[1][0] / item[1][1])
        c_worst = min(row["cards"].items(), key=lambda item: item[1][0] / item[1][1])
        print(f"{row['theme']:48s} {row['settings_material']:8s}/{str(row['card_material']):8s} "
              f"settings worst {s_worst[0]} {s_worst[1][0]} ({s_worst[1][2]}) "
              f"cards worst {c_worst[0]} {c_worst[1][0]} "
              f"fails S{len(row['settings_failures'])} C{len(row['card_failures'])}")
    if args.json:
        args.json.parent.mkdir(parents=True, exist_ok=True)
        args.json.write_text(json.dumps(rows, indent=2), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
