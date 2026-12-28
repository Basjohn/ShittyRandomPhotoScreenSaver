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

from tools.showcase_match import oklab  # noqa: E402
from tools.theme_legibility import settings_material_base, theme_legibility  # noqa: E402
from ui.appearance_catalog import SHIPPED_ID_PREFIX, appearance_filename, plain_name, shipped_appearance_id  # noqa: E402
from ui.appearance_projection import project_appearance  # noqa: E402
from ui.appearance_theme import AppearanceTheme, ThemeFileError, load_appearance_file, save_appearance_file  # noqa: E402
from ui.settings_surface_composition import FIELD_STACKS, SETTINGS_SHADOW_STACKS  # noqa: E402
from ui.settings_theme_spec import Rgba, SettingsThemeSpec, material_tag, strip_material_tag  # noqa: E402
from ui.theme_semantics import (  # noqa: E402
    composite_over, contrast_ratio, relative_luminance, settings_theme_is_light)

STYLE_TAG = re.compile(r"\S \[(Single|Two-Tone|Three-Tone|Complex)\]$")
#: Windows whose material decides what their text is read against, whatever the desktop shows.
_OWN_SURFACE = ("frosted", "mica", "smoked")
#: A shadow is judged over a middle grey desktop and a dark one (L* 15), and the weaker counts.
_DESKTOPS = (Rgba(128, 128, 128, 255), Rgba(38, 38, 38, 255))
#: How much darker than its panel a shadow has to be, in steps of L* (a contrast ratio hardly moves between dark colours):
#: just under the faintest of the light themes, whose shadows are the yardstick. A closed bucket and the window's own
#: panels cast less, and words much less, or they blur. A panel too dark for these steps is lifted, never excused.
SHADOW_STEP = 6.0
_FAINTER_STEPS = {"bucket.closed": 5.0, "shell.panel": 4.4, "text.title": 1.5, "text.page": 1.5, "text.section": 1.5}
#: On clear glass the desktop is the panel, and it can be too dark for that. Then the shadow makes this much of the strongest
#: one allowed there.
_DARK_DESKTOP_SHARE = 0.75
_STRONGEST = Rgba(0, 0, 0, 235)
#: Through clear glass a bright desktop is the panel, and a shadow made for a dark one is a black slab there, like a second
#: border. This many steps are the most, over a grey as light as a sunlit photograph is behind the window (L* 62).
BRIGHT_SHADOW_STEP = 18.0
_BRIGHT = Rgba(150, 150, 150, 255)
#: The hard shadows, of controls and panels; words and the blurred one of a popup are thinner than their strength says.
_HARD_SHADOWS = ("button.pill", "input.spin_combo", "navigation.tab", "bucket.closed", "bucket.open", "panel.group", "shell.panel")
_PAGE = ("window.dialog_glass", "content.surface")
#: What is chosen among its neighbours: its fill, theirs, and where they stand. The pills also stand in the window that picks
#: the wallpaper pools, whose body is solid.
_CHOICES = (("navigation.tab.selected_surface", "navigation.tab.surface", ("window.dialog_glass", "navigation.sidebar.surface")),
            ("navigation.subtab.selected_surface", "navigation.subtab.surface", _PAGE),
            ("navigation.subtab.selected_surface", "navigation.subtab.surface", None))
#: How far the chosen fill is from the others in Oklab, over a white, a black and a coloured desktop. A tenth is the aim; a
#: chosen page must also carry its words at 4.5:1 over all three, which leaves the hardest themes a little over this.
CHOICE_STEP = 0.08
_CHOICE_DESKTOPS = {"white": Rgba(255, 255, 255, 255), "black": Rgba(0, 0, 0, 255), "blue": Rgba(40, 110, 200, 255)}
#: The dots of a field that is pointed at, has the focus or is pressed, on every fill it has then: WCAG's least for things
#: that are not text, which the resting dot has by ``_readable_steppers``.
DOT_CONTRAST = 3.0
_FIELD_FILLS = ("control.input.surface", "control.input.hover_surface", "control.input.focus_surface")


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


def _lightness(color: Rgba) -> float:
    """CIE L* of an opaque colour."""
    light = relative_luminance(color)
    return 116.0 * light ** (1 / 3) - 16.0 if light > 0.008856 else 903.3 * light


def _surface(window: SettingsThemeSpec, stack: tuple[str, ...], desktop: Rgba) -> Rgba:
    surface = settings_material_base(window, desktop)
    for layer in stack:
        surface = composite_over(window.color(layer), surface)
    return surface


def shadow_step(window: SettingsThemeSpec, stack: tuple[str, ...], cast: Rgba, desktop: Rgba) -> float:
    """How many steps of L* ``cast`` darkens the surface it falls on over ``desktop``."""
    surface = _surface(window, stack, desktop)
    return _lightness(surface) - _lightness(composite_over(cast, surface))


def falls_on_clear_glass(window: SettingsThemeSpec, token: str) -> bool:
    """Whether the page, or what this shadow falls on, lets more than half of the desktop through."""
    stacks = [_PAGE, *(stack for name, stack in SETTINGS_SHADOW_STACKS if name == token)]
    return any(_surface(window, stack, Rgba(255, 255, 255, 255)).g - _surface(window, stack, Rgba(0, 0, 0, 255)).g > 255 / 2
               for stack in stacks)


def strongest_shadow(window: SettingsThemeSpec, token: str) -> Rgba:
    """The strongest black this shadow may be: on clear glass a bright desktop sets the limit."""
    if token not in _HARD_SHADOWS or not falls_on_clear_glass(window, token):
        return _STRONGEST
    stacks = [stack for name, stack in SETTINGS_SHADOW_STACKS if name == token]
    return next(cast for cast in (Rgba(0, 0, 0, alpha) for alpha in range(_STRONGEST.a, -1, -1))
                if all(shadow_step(window, stack, cast, _BRIGHT) <= BRIGHT_SHADOW_STEP for stack in stacks))


def shadow_faults(window: SettingsThemeSpec) -> list[str]:
    """The shadows that are not clearly darker than what they fall on, and those too heavy on clear glass."""
    faults = []
    for token, stack in SETTINGS_SHADOW_STACKS:
        cast, strongest = window.shadow(token).color, strongest_shadow(window, token)
        step, most = (min(shadow_step(window, stack, color, desktop) for desktop in _DESKTOPS) for color in (cast, strongest))
        least = _FAINTER_STEPS.get(token, SHADOW_STEP)
        if falls_on_clear_glass(window, token):
            least = min(least, _DARK_DESKTOP_SHARE * most)
        if step < least:
            faults.append(f"the shadow {token} is {step:.1f} steps of L* darker than {stack[-1]}, and {least:.1f} is the least")
        bright = shadow_step(window, stack, cast, _BRIGHT)
        if token in _HARD_SHADOWS and bright > BRIGHT_SHADOW_STEP and falls_on_clear_glass(window, token):
            faults.append(f"the shadow {token} is {bright:.1f} steps of L* darker than {stack[-1]} over a bright desktop, and "
                          f"{BRIGHT_SHADOW_STEP:.0f} is the most on clear glass")
    return faults


def choice_step(window: SettingsThemeSpec, chosen: str, other: str, stack: tuple[str, ...] | None, desktop: Rgba) -> float:
    """How far apart the fills ``chosen`` and ``other`` look on ``stack`` (None: a popup's solid body) over ``desktop``."""
    ground = replace(window.color("popup.container.surface"), a=255) if stack is None else _surface(window, stack, desktop)
    first, second = (oklab([fill.r, fill.g, fill.b])
                     for fill in (composite_over(window.color(role), ground) for role in (chosen, other)))
    return float(((first - second) ** 2).sum() ** .5)


def choice_faults(window: SettingsThemeSpec) -> list[str]:
    """What is chosen, pointed at or has the focus, and can hardly be told from what is not."""
    faults = []
    for chosen, other, stack in _CHOICES:
        for name, desktop in _CHOICE_DESKTOPS.items():
            step = choice_step(window, chosen, other, stack, desktop)
            if step < CHOICE_STEP:
                faults.append(f"{chosen} is {step:.3f} from {other} over a {name} desktop, and {CHOICE_STEP} is the least")
    for state in ("hover_surface", "pressed_surface"):
        dot = window.color(f"control.stepper.{state}")
        fields = [_surface(window, (*stack[:-1], fill), desktop) for stack in FIELD_STACKS for fill in _FIELD_FILLS
                  for desktop in _CHOICE_DESKTOPS.values()]
        seen = min(contrast_ratio(composite_over(dot, field), field) for field in fields)
        if seen < DOT_CONTRAST:
            faults.append(f"control.stepper.{state} is {seen:.2f}:1 on its field, and {DOT_CONTRAST:.0f}:1 is the least")
    return faults


def pack_faults(theme: AppearanceTheme) -> list[str]:
    """What every shipped theme holds and this one does not."""
    window, cards = project_appearance(theme)
    mode = window.backdrop.mode
    faults = legibility_faults(theme)[0] + shadow_faults(window) + choice_faults(window)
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
