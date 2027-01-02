"""Where the player's window stands, for Small and for Full each: kept with the app's own settings, since where a window
stands belongs to the program that shows it (``Docs/Future_Work/ShittyMusicPlayer/Player_Settings_Store.md``).

A place is a monitor, named as every saved layout names one, and a rectangle from the corner of its work area in logical
pixels: so it holds when the monitor stands elsewhere on the desktop, has another scale or a taskbar at another edge.
What a window is put at is counted in its system's own pixels (``Ground``), and nothing is lost on the way there and back.
"""
from __future__ import annotations

from typing import Any, Iterable, NamedTuple

from ui.settings_window_placement import settle_settings_rect

Rect = tuple[int, int, int, int]                     # left, top, right, bottom

NORMAL, MAXIMISED, FULL_SCREEN, MINIMISED = "normal", "maximised", "full screen", "minimised"
#: What is remembered: a window comes up as it was left, but never minimised.
KEPT_STATES = (NORMAL, MAXIMISED, FULL_SCREEN)
KEY = "ui.player_window"


class Ground(NamedTuple):
    """A monitor to stand on, in the pixels the system places windows by; ``scale`` of them are a logical one."""
    name: str
    whole: Rect
    work: Rect
    scale: float


class Place(NamedTuple):
    monitor: str
    x: float
    y: float
    width: float
    height: float
    state: str

    @classmethod
    def read(cls, stored: Any) -> "Place | None":
        """None for what is no place: the window then comes up as at its first time."""
        try:
            numbers = [float(stored[name]) for name in ("x", "y", "width", "height")]
            monitor, state = str(stored["monitor"]), stored["state"]
        except (KeyError, TypeError, ValueError):
            return None
        if state not in KEPT_STATES or min(numbers[2:]) <= 0 or not all(abs(number) < 1e6 for number in numbers):
            return None
        return cls(monitor, *numbers, state)


def ground_under(rect: Rect, grounds: Iterable[Ground]) -> Ground | None:
    """The monitor with the largest part of ``rect``, or the nearest one."""
    def near(ground: Ground) -> tuple[int, int]:
        left, top, right, bottom = ground.whole
        across, down = min(rect[2], right) - max(rect[0], left), min(rect[3], bottom) - max(rect[1], top)
        return (across * down, 0) if across > 0 and down > 0 else (0, min(across, 0) + min(down, 0))

    return max(grounds, key=near, default=None)


def place_on(ground: Ground, rect: Rect, state: str, *, monitor: str | None = None) -> Place:
    """``rect``, which stands on ``ground``. ``monitor``: the one the window is seen on, if that is another."""
    left, top, right, bottom = rect
    return Place(monitor or ground.name, *(round(value / ground.scale, 3) for value in (
        left - ground.work[0], top - ground.work[1], right - left, bottom - top)), state)


def rect_on(ground: Ground, place: Place, minimum: tuple[int, int]) -> Rect:
    """Where ``place`` is on ``ground``: whole in its work area, whichever monitor it was kept on, and where there is not
    even room for the least size, as large as there is room."""
    x, y, width, height = (round(value * ground.scale) for value in place[1:5])
    left, top, right, bottom = ground.work
    x, y, width, height = settle_settings_rect(
        (left + x, top + y, width, height), (left, top, right - left, bottom - top),
        (min(round(minimum[0] * ground.scale), right - left), min(round(minimum[1] * ground.scale), bottom - top)),
        snap_distance=0)
    return x, y, x + width, y + height


def centred_on(ground: Ground, size: tuple[int, int], minimum: tuple[int, int]) -> Rect:
    """The first time: in the middle, as large as asked for or as there is room."""
    left, top, right, bottom = ground.work
    width, height = (min(round(side * ground.scale), round(room * 0.9)) for side, room in
                     zip(size, (right - left, bottom - top)))
    return rect_on(ground, place_on(ground, (x := left + (right - left - width) // 2, y := top + (bottom - top - height) // 2,
                                             x + width, y + height), NORMAL), minimum)


class Places:
    """What is kept of them in ``settings`` (the app's ``SettingsManager``), one record for each view."""

    def __init__(self, settings: Any) -> None:
        self._settings = settings

    def _stored(self) -> dict:
        stored = self._settings.get(KEY, {})
        return dict(stored) if isinstance(stored, dict) else {}

    def of(self, view: str) -> Place | None:
        return Place.read(self._stored().get(view))

    def keep(self, view: str, place: Place) -> None:
        stored = self._stored()
        if Place.read(stored.get(view)) == place:
            return
        self._settings.set(KEY, {**stored, view: place._asdict()})
        self._settings.save()


__all__ = ["FULL_SCREEN", "Ground", "KEPT_STATES", "KEY", "MAXIMISED", "MINIMISED", "NORMAL", "Place", "Places", "Rect",
           "centred_on", "ground_under", "place_on", "rect_on"]
