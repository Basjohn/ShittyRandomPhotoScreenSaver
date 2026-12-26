"""Ship a theme: take a document that the Theme Studio exported into ``themes/``, as one of SRPSS's own.

The Studio's Export writes a ``.srappearance`` with a user's ID and a file name of its author's choosing, and refuses
SRPSS's own folders. This gives it what a shipped theme has: its style and material tags, the ID and the file name made
from its plain name. ``themes/*.srappearance`` are the source of the shipped themes; nothing generates them.

    python tools/ship_theme.py FILE [--name "Pearl Blush [Three-Tone]"] [--replace] [--themes DIR]

Refused, with nothing written: a file that does not read, a name without a style tag, a theme that is there already
(unless ``--replace``), and a theme that breaks a rule every shipped theme holds (``pack_faults``). Text on a dark
Glass, Acrylic or Off window is only noted: it depends on the desktop behind it.

To take a theme out of the pack, delete its file. To rename one, ship it under the new name and delete the old file; a
profile that had chosen it then starts with the default theme.
"""
from __future__ import annotations

import argparse
from dataclasses import replace
from pathlib import Path
import re
import sys

_ROOT = Path(__file__).resolve().parents[1]
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

from tools.theme_legibility import settings_material_base, theme_legibility  # noqa: E402
from ui.appearance_catalog import SHIPPED_ID_PREFIX, appearance_filename, plain_name, shipped_appearance_id  # noqa: E402
from ui.appearance_projection import project_appearance  # noqa: E402
from ui.appearance_theme import AppearanceTheme, ThemeFileError, load_appearance_file, save_appearance_file  # noqa: E402
from ui.settings_surface_composition import SETTINGS_SHADOW_STACKS  # noqa: E402
from ui.settings_theme_spec import Rgba, SettingsThemeSpec, material_tag, strip_material_tag  # noqa: E402
from ui.theme_semantics import composite_over, contrast_ratio, relative_luminance, settings_theme_is_light  # noqa: E402

STYLE_TAG = re.compile(r"\S \[(Single|Two-Tone|Three-Tone|Complex)\]$")
#: Windows whose material decides what their text is read against, whatever the desktop shows.
_OWN_SURFACE = ("frosted", "mica", "smoked")
#: A control's shadow is judged over a desktop of middle grey: over a black one no shadow shows on a clear window.
_MIDDLE_DESKTOP = Rgba(128, 128, 128, 255)
#: The most of its panel's light a shadow's own colour may have. The sound themes of 26 Dec 2026, light and dark, stay under
#: a quarter; the pale shadows mended then began at 46 %. It holds however dark the panel is, which a contrast does not.
SHADOW_LIGHT = 1 / 3
#: The least contrast of the shadow as it is drawn, at its strength, with the panel beside it: just under what the darkest
#: panels of the pack allow with a near-black shadow.
SHADOW_CONTRAST = 1.05


class ShipRefusal(ValueError):
    """The theme is not shipped, with the reason to show."""


def legibility_faults(theme: AppearanceTheme) -> tuple[list[str], list[str]]:
    """(the text that is too weak for a shipped theme, the text that is too weak only over some desktops)."""
    window, _cards = project_appearance(theme)
    settings, cards = theme_legibility(theme)

    def weak(where, results):
        return [f"{where} {role} reads {result.worst}:1 of {result.bar}:1 over {result.where}"
                for role, result in results.items() if not result.passes]

    faults, notes = weak("card text", cards), weak("window text", settings)
    if settings_theme_is_light(window) or window.backdrop.mode in _OWN_SURFACE:
        return faults + notes, []
    return faults, notes


def drawn_shadow(window: SettingsThemeSpec, token: str, stack: tuple[str, ...]) -> tuple[Rgba, Rgba]:
    """(the panel a control stands on, the same panel under that control's shadow)."""
    panel = settings_material_base(window, _MIDDLE_DESKTOP)
    for layer in stack:
        panel = composite_over(window.color(layer), panel)
    return panel, composite_over(window.shadow(token).color, panel)


def shadow_faults(window: SettingsThemeSpec) -> list[str]:
    """The controls whose shadow is not clearly darker than the panel it falls on."""
    faults = []
    for token, stack in SETTINGS_SHADOW_STACKS:
        panel, shaded = drawn_shadow(window, token, stack)
        light = relative_luminance(window.shadow(token).color) / max(relative_luminance(panel), 1e-6)
        contrast = contrast_ratio(shaded, panel)
        if light > SHADOW_LIGHT or contrast < SHADOW_CONTRAST:
            faults.append(f"the shadow {token} does not darken {stack[-1]}: its colour has {light:.0%} of the panel's light "
                          f"({SHADOW_LIGHT:.0%} at most) and it shows at {contrast:.2f}:1 ({SHADOW_CONTRAST}:1 at least)")
    return faults


def pack_faults(theme: AppearanceTheme) -> list[str]:
    """What every shipped theme holds and this one does not."""
    window, cards = project_appearance(theme)
    mode = window.backdrop.mode
    faults = legibility_faults(theme)[0] + shadow_faults(window)
    if (cards.surface_material or "off") != mode:
        faults.append(f"the window is {mode} and the cards are {cards.surface_material or 'normal'}: a shipped theme has "
                      "one material")
    if settings_theme_is_light(window) and window.backdrop.native_tint() is None:
        faults.append(f"a light theme needs a tinted material, not {mode}: a dark desktop shows through")
    return faults


def as_shipped(theme: AppearanceTheme, name: str = "") -> AppearanceTheme:
    """``theme`` with the name and the ID a shipped theme has."""
    styled = strip_material_tag(name.strip() or theme.name)
    if not STYLE_TAG.search(styled):
        raise ShipRefusal(f"{styled!r} does not say its style: give --name \"{plain_name(styled)} [Single]\", [Two-Tone], "
                          "[Three-Tone] or [Complex]")
    theme_id = shipped_appearance_id(styled)
    if theme_id == SHIPPED_ID_PREFIX:
        raise ShipRefusal(f"{styled!r} has no letter or digit to make a file name from")
    tag = material_tag(theme.settings.backdrop.mode)
    return replace(theme, theme_id=theme_id, name=f"{styled} {tag}".strip())


def ship(source: Path, themes: Path, *, name: str = "", replacing: bool = False) -> tuple[Path, list[str]]:
    """(the file written into ``themes``, the notes on it), or ``ShipRefusal``."""
    try:
        theme = as_shipped(load_appearance_file(source), name)
    except (OSError, ThemeFileError) as exc:
        raise ShipRefusal(f"{source} does not read: {exc}") from exc
    if faults := pack_faults(theme):
        raise ShipRefusal(f"{theme.name} is not fit to ship:\n  " + "\n  ".join(faults))
    target = themes / appearance_filename(theme.theme_id)
    if target.exists() and not replacing:
        raise ShipRefusal(f"{target.name} is shipped already: --replace writes over it, --name gives this one another name")
    save_appearance_file(theme, target)
    if load_appearance_file(target) != theme:
        raise ShipRefusal(f"{target} does not read back as it was written")
    return target, legibility_faults(theme)[1]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    parser.add_argument("file", type=Path, help="the .srappearance file the Theme Studio exported")
    parser.add_argument("--name", default="", help="the shipped name with its style tag (default: the theme's own)")
    parser.add_argument("--replace", action="store_true", help="write over the shipped theme of this name")
    parser.add_argument("--themes", type=Path, default=_ROOT / "themes")
    args = parser.parse_args(argv)
    try:
        target, notes = ship(args.file, args.themes, name=args.name, replacing=args.replace)
    except ShipRefusal as exc:
        print(exc, file=sys.stderr)
        return 1
    print(f"Shipped {target}")
    if notes:
        print("Weak over some desktops (its window shows the desktop behind it):\n  " + "\n  ".join(notes))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
