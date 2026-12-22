"""Write the shipped Appearance Themes (``themes/*.srappearance``) from the authored pairs, or check them.

Until Theme Studio the Theme Foundry, the Widget Theme Foundry and the Theme Sorter still author ``.srtheme`` and
``.srwtheme`` pairs. This turns each Settings theme and the Widget theme linked to it into one document that draws
exactly the same. A Settings theme or a Widget theme without its partner is refused: no theme ships with another one's
half. The product and the packaging read only the documents, so run ``--write`` after changing a pair; ``--check`` says
which are out of date.

Both also keep ``themes/shipped-older-themes.txt``, the marks of every older theme file SRPSS ever shipped
(``ui/appearance_older_files.py``): the conversion tells a user's own file from an old copy of a shipped one by it. A mark
is only ever added.

    python tools/generate_appearance_themes.py --check | --write [--themes DIR]
"""
from __future__ import annotations

import argparse
from collections.abc import Mapping
from pathlib import Path
import sys

_ROOT = Path(__file__).resolve().parents[1]
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

from ui.appearance_catalog import appearance_filename
from ui.appearance_older_files import SHIPPED_OLDER_THEMES, file_mark, list_older_files, read_shipped_marks
from ui.appearance_older_themes import OlderTheme, OlderThemes
from ui.appearance_projection import appearance_from_projections
from ui.appearance_theme import APPEARANCE_FILE_EXTENSION, AppearanceTheme, appearance_to_json


class PackFault(RuntimeError):
    """The authored pairs do not make a whole pack."""


def document_of_pair(settings: OlderTheme, widgets: OlderTheme) -> AppearanceTheme:
    return appearance_from_projections(settings.theme, widgets.theme, theme_id=settings.shipped_id)


def pack_sources(themes: OlderThemes) -> list[tuple[OlderTheme, OlderTheme, AppearanceTheme]]:
    """(Settings theme, Widget theme, document) for every authored theme, or ``PackFault``."""
    settings = [theme for path in themes.settings_paths if (theme := themes.settings_theme(path)) is not None]
    if themes.widgets and themes.faults or not settings:
        raise PackFault("; ".join(themes.faults.values()) or "there is no Settings theme")
    pack, linked = [], set()
    for theme in settings:
        partner = themes.linked_widget(theme.theme_id)
        if partner is None:
            raise PackFault(f"{theme.path.name} has no linked Widget theme")
        linked.add(partner.theme_id)
        pack.append((theme, partner, document_of_pair(theme, partner)))
    alone = [theme.path.name for theme_id, theme in themes.widgets.items() if theme_id not in linked]
    if alone:
        raise PackFault(f"no Settings theme belongs to {', '.join(alone)}")
    seen: dict[str, str] = {}
    for *_pair, document in pack:
        if seen.setdefault(document.theme_id, document.name) != document.name:
            raise PackFault(f"{document.name!r} and {seen[document.theme_id]!r} have one ID, {document.theme_id!r}")
    return pack


def pack_files(themes_root: Path) -> Mapping[str, str]:
    """File name to text for the whole shipped pack."""
    return {appearance_filename(document.theme_id): appearance_to_json(document)
            for *_pair, document in pack_sources(OlderThemes(themes_root))}


def pack_marks(themes_root: Path) -> set[str]:
    """The marks of the authored files as they are now."""
    return {file_mark(name, (themes_root / name).read_bytes()) for name in list_older_files(themes_root)}


def add_marks(themes_root: Path, marks: set[str]) -> None:
    text = "\n".join(sorted(read_shipped_marks(themes_root) | marks)) + "\n"
    (themes_root / SHIPPED_OLDER_THEMES).write_text(text, encoding="utf-8", newline="\n")


def out_of_date(themes_root: Path) -> list[str]:
    """What ``--write`` would change, one line a file."""
    expected = pack_files(themes_root)
    present = {path.name: path.read_bytes().replace(b"\r\n", b"\n").decode("utf-8")
               for path in themes_root.glob(f"*{APPEARANCE_FILE_EXTENSION}")}
    return ([f"missing: {name}" for name in sorted(expected.keys() - present.keys())]
            + [f"differs: {name}" for name in sorted(expected.keys() & present.keys())
               if expected[name] != present[name]]
            + [f"no source: {name}" for name in sorted(present.keys() - expected.keys())]
            + ([f"lacks marks: {SHIPPED_OLDER_THEMES}"] if pack_marks(themes_root) - read_shipped_marks(themes_root)
               else []))


def write_pack(themes_root: Path) -> int:
    expected = pack_files(themes_root)
    for path in themes_root.glob(f"*{APPEARANCE_FILE_EXTENSION}"):
        if path.name not in expected:
            path.unlink()
    for name, text in expected.items():
        (themes_root / name).write_text(text, encoding="utf-8", newline="\n")
    add_marks(themes_root, pack_marks(themes_root))
    return len(expected)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--check", action="store_true")
    mode.add_argument("--write", action="store_true")
    parser.add_argument("--themes", type=Path, default=_ROOT / "themes")
    args = parser.parse_args(argv)
    try:
        if args.write:
            print(f"Wrote {write_pack(args.themes)} Appearance Themes")
            return 0
        faults = out_of_date(args.themes)
    except PackFault as exc:
        print(exc, file=sys.stderr)
        return 1
    print("\n".join(faults) or "The shipped Appearance Themes match their pairs")
    return 1 if faults else 0


if __name__ == "__main__":
    raise SystemExit(main())
