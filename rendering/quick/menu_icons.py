"""The Context Menu's icons: one set of drawings for the saver's menu (``ContextMenu.qml``'s ``MenuGlyph``) and its
picture in Settings (``ui/widgets/context_menu_preview.py``).

They were characters of the menu's font, each from another fallback font: the frame, the half circle and the ban sign
were specks beside the gear, the circular arrows hairlines, and the play triangle half as high as the pause bars. These
are drawn: every one about the middle of the same 24 unit square, in one line weight, as large as the others to the eye,
in the ink of the row's label.
"""
from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from types import MappingProxyType

#: The side of the square the paths are written in, and the line weight, in its units.
ICON_GRID = 24
ICON_WEIGHT = 2.3
#: The side of the box an icon is drawn in, in the menu's logical pixels.
ICON_BOX = 18.0


@dataclass(frozen=True, slots=True)
class MenuIcon:
    """SVG path data: ``line`` is stroked (round ends and corners), ``fill`` filled."""

    line: str
    fill: str = ""


_PLAY = "M6.6 5.1 L17.6 12 L6.6 18.9 Z"
_BARS = "M7.2 5.1 H8.8 V18.9 H7.2 Z M15.2 5.1 H16.8 V18.9 H15.2 Z"

MENU_ICONS: Mapping[str, MenuIcon] = MappingProxyType({
    "images": MenuIcon("M4 5 H20 V19 H4 Z M4.6 16.6 L9.6 11.4 L13.4 15.4 L15.4 13.6 L19.4 17.2 M15.6 9 H15.7"),
    "change": MenuIcon("M19.4 13.1 A7.4 7.4 0 1 1 17.2 7.8 M18.2 3.6 V8.6 H13.2"),
    "revert": MenuIcon("M4.6 13.1 A7.4 7.4 0 1 0 6.8 7.8 M5.8 3.6 V8.6 H10.8"),
    "settings": MenuIcon(
        "M9.9 6.4 L10.4 3.6 H13.6 L14.1 6.4 L15.8 7.4 L18.5 6.4 L20.1 9.2 L17.9 11 V13 L20.1 14.8 L18.5 17.6 L15.8 16.6 "
        "L14.1 17.6 L13.6 20.4 H10.4 L9.9 17.6 L8.2 16.6 L5.5 17.6 L3.9 14.8 L6.1 13 V11 L3.9 9.2 L5.5 6.4 L8.2 7.4 Z "
        "M12 9.6 A2.4 2.4 0 1 0 12.01 9.6"),
    "move": MenuIcon(
        "M12 3.6 V20.4 M3.6 12 H20.4 M9.4 6.2 L12 3.6 L14.6 6.2 M9.4 17.8 L12 20.4 L14.6 17.8 "
        "M6.2 9.4 L3.6 12 L6.2 14.6 M17.8 9.4 L20.4 12 L17.8 14.6"),
    "pause": MenuIcon(_BARS, _BARS),
    "resume": MenuIcon(_PLAY, _PLAY),
    "dimming": MenuIcon("M12 4.4 A7.6 7.6 0 1 0 12.01 4.4", "M12 4.4 A7.6 7.6 0 0 0 12 19.6 Z"),
    "pointer": MenuIcon("M6.6 4.3 V17.5 L10.2 14.3 L12.6 19.7 L15 18.6 L12.6 13.4 L17.4 13 Z"),
    "close": MenuIcon("M5.6 5.6 L18.4 18.4 M18.4 5.6 L5.6 18.4"),
    "check": MenuIcon("M4.4 12.3 L9.6 17.5 L19.6 6.5"),
    "undo": MenuIcon("M9 4.8 L4.4 9.4 L9 14 M4.4 9.4 H14.8 A4.9 4.9 0 0 1 14.8 19.2 H10"),
    "previous": MenuIcon("M19.6 12 H4.4 M10.6 5.8 L4.4 12 L10.6 18.2"),
    "next": MenuIcon("M4.4 12 H19.6 M13.4 5.8 L19.6 12 L13.4 18.2"),
    "save": MenuIcon("M12 4 V14.8 M6.8 10 L12 15.2 L17.2 10 M4.8 20 H19.2"),
    "ban": MenuIcon("M12 4.2 A7.8 7.8 0 1 0 12.01 4.2 M6.5 6.5 L17.5 17.5"),
    "submenu": MenuIcon("M9.4 7 L14.4 12 L9.4 17"),
})


def menu_icon_payload(name: str) -> dict[str, object] | None:
    """``name``'s drawing for QML, or None for a row without an icon."""
    if not name:
        return None
    icon = MENU_ICONS[name]
    return {"line": icon.line, "fill": icon.fill, "weight": ICON_WEIGHT, "grid": ICON_GRID}


def menu_icon_svg(name: str, ink: str, pixels: int) -> bytes:
    """``name``'s drawing as an SVG picture ``pixels`` wide in ``ink`` (an SVG colour), for a painter."""
    icon = MENU_ICONS[name]
    fill = f'<path d="{icon.fill}" fill="{ink}"/>' if icon.fill else ""
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{pixels}" height="{pixels}" viewBox="0 0 {ICON_GRID} '
            f'{ICON_GRID}">{fill}<path d="{icon.line}" fill="none" stroke="{ink}" stroke-width="{ICON_WEIGHT}" '
            f'stroke-linecap="round" stroke-linejoin="round"/></svg>').encode()


__all__ = ["ICON_BOX", "ICON_GRID", "ICON_WEIGHT", "MENU_ICONS", "MenuIcon", "menu_icon_payload", "menu_icon_svg"]
