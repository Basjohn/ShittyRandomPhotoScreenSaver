"""Showcase pictures that make themselves: a shot list becomes the stills of a release's top picture. No GUI.

A slide is a wallpaper, a theme, a Visualizer preset at one moment of a recording, and one of the operator's saved
arrangements (or the display-wide Visualizer). ``propose`` picks slides whose colours belong together and whose cards
leave the wallpaper's subject free (``tools/showcase_match.py``, and the boxes of ``tools/showcase_subjects.py``);
``make_stills`` shows them one after the other in ONE run of the real saver on a private desktop (``tools/d1_run.py
--showcase-session``, ``tools/showcase_session.py``): nothing appears on a display, nothing sounds, and the pictures are
the window's own frames.

The moment is the operator's: ``Slide.recording`` and ``Slide.seconds``. Each slide's music starts well before it
(``showcase_previews.music_start``), so water, bubbles and ribbons have their run-in, and the frame is read at it.

The run works on copies (``tools/showcase_data.py``): the operator's profile, caches and wallpapers are only read. Its
data folder is deleted when the run ends, whatever came of it. What the cards may say in public, and which slide says
what, is ``tools/showcase_text.py``'s.

A show is a folder ``.artifacts/evidence/media/showcase/<date>_<label>/`` with ``show.json`` (its slides and what became
of them) and ``slides/NN.png``, each the display's full size. Those folders are also the memory: a new proposal avoids
what the last shows used.

``PY tools/showcase_core.py propose [--layouts 2 4 6 wide] [--count 12] [--seed N]`` prints a shot list (JSON; edit any
part of it by hand);
``PY tools/showcase_core.py make [--shots FILE | --layouts ...] [--label NAME]`` makes its stills;
``--webp`` or ``PY tools/showcase_core.py webp --show FOLDER`` makes the finished picture of them. Nothing is uploaded.
"""
from __future__ import annotations

import argparse
import copy
import dataclasses
import io
import json
import random
import re
import shutil
import subprocess
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Collection, Iterable, Mapping, Sequence

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tools import (artifact_paths, showcase_data, showcase_match, showcase_previews, showcase_subjects,  # noqa: E402
                   showcase_text)

PICTURES = {".jpg", ".jpeg", ".png", ".webp", ".bmp"}
WIDE = "wide"
SHOW_NAME = "show.json"
#: One slide takes 20 to 40 s; a run is bounded by ``d1_run.MAX_SECONDS``.
SECONDS_PER_SLIDE = 42.0
RUN_OVERHEAD_S = 45.0
#: A slide's music goes on for this long after its moment, then comes round again.
TAIL_S = 6.0
#: Cards that can stand in for one without data, in this order.
STAND_INS = ("feeds_news_gaming", "feeds_news_tech", "feeds_news_anime", *showcase_text.CUSTOM_CARDS, "feeds_news_world",
             "feeds_news_us", "feeds_news_politics")
ACHIEVEMENTS, OSD = "achievement_pulse", "system_audio_osd"
CLOCKS = ("clock", "clock2", "clock3")
#: Cards one sees the wallpaper through, and how much each still disturbs what lies under it.
SEE_THROUGH = dict.fromkeys(CLOCKS, 0.7)
#: Display-wide, a preset that draws a whole scene is worth this much more than one that draws a card.
SCENE_BONUS = 0.45
#: What a mode costs in a proposal: plain bars only where no other mode matches the colours.
MODE_COST = {"spectrum": 0.35}
#: How far apart two wallpapers may score and still take turns between one proposal and the next.
CHANCE = 0.4
#: An arrangement the subject's boxes refuse, and one over a wallpaper nobody has drawn boxes for (its room is a guess).
REFUSED, UNSEEN = 9.0, 0.45
#: An arrangement of more cards than this is hard to read when the finished picture is as wide as a release page.
READABLE_CARDS = 10
#: How much a song's cover prefers a picture without one strong subject.
COVER_CALM = 180.0
#: GitHub's limit for a picture in a release text or a README.
WEBP_LIMIT = 10_000_000
DISPLAY = 1


class ShowcaseError(RuntimeError):
    """A shot list that cannot be made, told in words the operator can act on."""


@dataclass(frozen=True)
class Slide:
    wallpaper: str
    theme: str
    mode: str
    preset: str                       # the preset's file name as a slug: it keeps its meaning when presets are added
    layout: str                       # a saved layout slot, or ``wide``
    mirror: bool = False
    song: int = 0
    recording: str = ""               # a recording's name; "" is the showcase's own
    seconds: float = showcase_previews.SECONDS      # how far into it the picture is taken

    @property
    def wide(self) -> bool:
        return self.layout == WIDE

    @classmethod
    def from_json(cls, row: Mapping[str, Any]) -> "Slide":
        return cls(**{item.name: row[item.name] for item in dataclasses.fields(cls) if item.name in row})


@dataclass(frozen=True)
class Theme:
    theme_id: str
    name: str
    colours: showcase_match.Colours
    card: tuple[int, int, int, int]
    border: tuple[int, int, int, int]
    accent: tuple[int, int, int, int]

    @property
    def card_light(self) -> float:
        import numpy as np

        return float(showcase_match.oklab(np.array(self.card[:3]))[0])


@dataclass(frozen=True)
class Preset:
    mode: str
    variant: str
    label: str
    index: int
    picture: Path | None
    colours: showcase_match.Colours | None
    scene: bool = False                # its picture fills 16:9: a whole scene, not bars or a figure in a card
    case: Any = None                   # ``release_media``'s, to draw it at another moment


@dataclass
class Arrangement:
    """One saved layout as a slide can use it: every card that shows has content, for one mode, mirrored or not."""

    payload: dict
    rects: list[tuple[str, tuple[float, float, float, float]]]
    notes: list[str] = field(default_factory=list)

    def mask(self):
        return showcase_match.card_mask((rect, SEE_THROUGH.get(card, 1.0)) for card, rect in self.rects)


class Library:
    """What slides can be made of: the operator's wallpapers, themes and layouts, and the product's presets."""

    def __init__(self, *, appdata: Path | None = None, notify: Callable[[str], None] = print) -> None:
        from core.platform_paths import user_roaming_root

        self.appdata = Path(appdata) if appdata is not None else user_roaming_root()
        self.notify = notify
        self._read_settings()
        self.presets = self._read_presets()
        self.wallpapers: dict[str, showcase_match.WallpaperFacts] = {}

    def _read_settings(self) -> None:
        """Through a real ``SettingsManager`` on a scratch copy: the stored profile is never opened for writing."""
        from core.settings.settings_manager import SettingsManager
        from tools import profile_copy

        with artifact_paths.scratch("showcase_settings") as base:
            folder = profile_copy.PROFILE_FOLDERS["Dashboard"]
            if not (self.appdata / folder).is_dir():
                raise ShowcaseError(f"no {folder} profile in {self.appdata}")
            profile_copy.copy_profile_files(self.appdata / folder, base / folder)
            manager = SettingsManager(application="Dashboard", storage_base_dir=base)
            try:
                self.widgets = manager.get_widgets_map()
                self.folders = [Path(entry) for entry in manager.get("sources.folders") or ()]
                starred = {*(manager.get("appearance.favourites") or ()), manager.get("appearance.selected_id")}
            finally:
                manager.flush(timeout=10.0)
            self.themes = _read_themes([ROOT / "themes", base / folder / "themes"])
        self.starred = [self.themes[name].card_light for name in starred if name in self.themes]
        self.slots = {slot: payload for slot, payload in
                      ((self.widgets.get("layout_slots") or {}).get("slots") or {}).items() if payload.get("widgets")}

    @staticmethod
    def _read_presets() -> dict[tuple[str, str], Preset]:
        presets = {}
        for case in showcase_previews.visualizer_cases():
            picture = showcase_previews.picture_path(case)
            known = picture.is_file()
            presets[case.identity, case.variant] = Preset(
                case.identity, case.variant, case.label, case.preset, picture if known else None,
                showcase_match.picture_colours(str(picture), picture.stat().st_mtime_ns) if known else None,
                known and _fills_the_display(picture), case)
        return presets

    def read_wallpapers(self) -> None:
        if not self.folders:
            raise ShowcaseError("the profile names no wallpaper folder (Settings, Sources)")
        paths = [path for folder in self.folders if folder.is_dir() for path in sorted(folder.rglob("*"))
                 if path.suffix.lower() in PICTURES and path.is_file()]
        if not paths:
            raise ShowcaseError(f"no pictures in {', '.join(map(str, self.folders))}")
        store = showcase_match.FactsStore(artifact_paths.scratch_root("showcase_cache") / "wallpapers.json")
        facts, unreadable = showcase_match.wallpaper_facts(paths, store, notify=self.notify)
        for name in unreadable:
            self.notify(f"cannot be read, left out: {name}")
        self.wallpapers = {row.path: row for row in facts}

    def display_key(self, slot: str) -> str:
        """The display whose places a slot's cards use: the one it holds most cards for."""
        displays = (self.slots[slot].get("custom_layout") or {}).get("displays") or {}
        if not displays:
            raise ShowcaseError(f"layout {slot} holds no card places")
        return max(displays, key=lambda key: len(displays[key]))


def _fills_the_display(picture: Path) -> bool:
    from PIL import Image

    with Image.open(picture) as image:
        return abs(image.width / image.height - 16 / 9) < 0.15


def _read_themes(folders: Iterable[Path]) -> dict[str, Theme]:
    themes = {}
    for folder in folders:
        for path in sorted(folder.glob("*.srappearance")) if folder.is_dir() else ():
            try:
                document = json.loads(path.read_text(encoding="utf-8"))
                colours = document["widgets"]["colors"]
                theme = Theme(document["theme_id"], document["name"], showcase_match.theme_colours(document),
                              *(tuple(colours[key]) for key in ("card.background", "card.border", "widget.accent")))
            except (OSError, ValueError, KeyError, TypeError):
                continue
            themes.setdefault(theme.theme_id, theme)
    return themes


# -- arrangements ------------------------------------------------------------------------------------------------------

def _shows(library: Library, sections: Mapping[str, Any], card: str) -> bool:
    """Whether a layout's ``card`` is on: its own switch and its family's."""
    from core.settings.capability_activation import is_widget_family_effective
    from core.settings.widget_family_catalog import get_family_id_for_widget

    section, family = sections.get(card), get_family_id_for_widget(card)
    return (isinstance(section, Mapping) and bool(section.get("enabled"))
            and family is not None and is_widget_family_effective(library.widgets, family))


def arrange(library: Library, slot: str, mode: str, *, mirror: bool, have: set[str]) -> Arrangement:
    """Layout ``slot`` for ``mode``: cards that have nothing to show give their place to one that has, or leave it.

    ``have`` is ``showcase_text.Stock.cards``: which cards can be filled."""
    from core.settings.visualizer_mode_registry import get_visualizer_layout_profile
    from rendering.quick.custom_layout_hydration import clock_geometry_variant

    if slot not in library.slots:
        raise ShowcaseError(f"layout {slot} is empty; saved ones: {', '.join(sorted(library.slots))}")
    payload = copy.deepcopy(_plain(library.slots[slot]))
    cards, notes = payload["widgets"], []
    places = payload["custom_layout"]["displays"][library.display_key(slot)]

    def shows(card: str) -> bool:
        return _shows(library, cards, card)

    if OSD in cards:                                         # it would only flash up when a volume changes
        cards[OSD]["enabled"] = False
    for clock in CLOCKS:                                     # where the operator lives is nobody's business
        cards.setdefault(clock, {})["show_timezone"] = False
    subreddits = [card for card in showcase_text.REDDIT_CARDS if card in have]      # as many Reddit cards as there are subjects
    needs_data = [card for card in list(cards) if shows(card) and card.startswith("feeds_") and card not in have]
    needs_data += [card for card in showcase_text.REDDIT_CARDS if shows(card)][len(subreddits):]
    for card in needs_data:
        spare = next((name for name in STAND_INS if name in have and not shows(name)), None)
        if spare is not None and card in places:
            look = _plain(library.widgets.get(spare) or {}) if card in showcase_text.REDDIT_CARDS else {}
            keep = {key: value for key, value in cards[card].items() if not look or key in ("monitor", "position")}
            cards[spare] = {**look, **copy.deepcopy(keep), "enabled": True}
            places[spare] = copy.deepcopy(places[card])
            for root in ("monitor_bindings",):
                if card in payload.get(root, {}):
                    payload[root][spare] = copy.deepcopy(payload[root][card])
            notes.append(f"{card} has no entries: {spare} takes its place")
        else:
            notes.append(f"{card} has no entries: left out")
        cards[card]["enabled"] = False
    visualizer = places.setdefault("spotify_visualizer", {})
    profile = get_visualizer_layout_profile(mode)
    saved = get_visualizer_layout_profile(cards["spotify_visualizer"].get("mode", mode))
    if saved in visualizer:                                  # the hero's place, whichever kind of mode stands in it
        visualizer[profile] = copy.deepcopy(visualizer[saved])
    if profile not in visualizer:
        raise ShowcaseError(f"layout {slot} has no place for the Visualizer")
    cards["spotify_visualizer"].update(mode=mode, enabled=True)
    for card in set(places) & {*showcase_text.CUSTOM_CARDS, *STAND_INS}:     # sized by hand for another feed's pictures
        for place in places[card].values():
            (place.get("size_payload", {}).get("child_geometry") or {}).pop("artwork", None)
    if mirror:
        for variants in places.values():
            for place in variants.values():
                rect = place["rect"]
                rect["x"] = max(0.0, 1.0 - rect["x"] - rect["width"])
    rects = [("spotify_visualizer", _rect(visualizer[profile]))]
    for card in sorted(cards):
        if card == "spotify_visualizer" or not shows(card) or card not in places:
            continue
        variants = places[card]
        place = variants.get(clock_geometry_variant(cards, card, library.display_key(slot))) if card.startswith("clock") else None
        rects.append((card, _rect(place or next(iter(variants.values())))))
    return Arrangement(payload, rects, notes)


def _rect(place: Mapping) -> tuple[float, float, float, float]:
    rect = place["rect"]
    return rect["x"], rect["y"], rect["width"], rect["height"]


def _plain(value: Any) -> Any:
    """A stored value (frozen mappings and tuples) as plain dicts and lists."""
    if isinstance(value, Mapping):
        return {str(key): _plain(entry) for key, entry in value.items()}
    return [_plain(entry) for entry in value] if isinstance(value, (list, tuple)) else value


# -- proposals ---------------------------------------------------------------------------------------------------------

def past_shows() -> list[dict]:
    """Every show made in this checkout, newest first."""
    shows = []
    for path in (artifact_paths.EVIDENCE_ROOT / "media" / "showcase").glob(f"*/{SHOW_NAME}"):
        try:
            shows.append(json.loads(path.read_text(encoding="utf-8")))
        except (OSError, ValueError):
            continue
    return sorted(shows, key=lambda show: show.get("made_at", 0), reverse=True)


def wide_slot(library: Library) -> str:
    """The layout a display-wide slide is taken from: the display-wide Visualizer keeps that card's scale."""
    return min(library.slots)


class Judge:
    """What every slide of a library would be worth, by ``showcase_match``; the page and ``propose`` ask the same one."""

    def __init__(self, library: Library, have: set[str], subjects: showcase_subjects.Subjects | None = None) -> None:
        import numpy as np

        if not library.wallpapers:
            library.read_wallpapers()
        self.library, self.have = library, set(have)
        self.subjects = showcase_subjects.Subjects() if subjects is None else subjects
        self.walls = [row for row in library.wallpapers.values() if row.shape_ok]
        self.presets = [preset for preset in library.presets.values() if preset.colours is not None]
        self.themes = list(library.themes.values())
        lacking = [name for name, rows in (("wallpapers", self.walls), ("preset pictures", self.presets),
                                           ("themes", self.themes)) if not rows]
        if lacking:
            raise ShowcaseError(f"nothing to choose from: {', '.join(lacking)}")
        agreement, pair = showcase_match.agreement, showcase_match.WEIGHTS
        self._by_preset = pair["wallpaper_preset"] * np.array(
            [[agreement(wall.colours, preset.colours) for preset in self.presets] for wall in self.walls])
        self._by_theme = pair["wallpaper_theme"] * np.array(
            [[agreement(wall.colours, theme.colours) for theme in self.themes] for wall in self.walls])
        self._together = pair["theme_preset"] * np.array(
            [[agreement(theme.colours, preset.colours) for preset in self.presets] for theme in self.themes])
        self._by_theme -= pair["taste"] * np.array(
            [showcase_match.taste_cost(theme.card_light, library.starred) for theme in self.themes])
        # Display-wide, all one sees of the theme is the toast, and its edge is the brightest line of it.
        edges = [showcase_match.colours_of(np.full((1, 1, 3), theme.border[:3], dtype=np.uint8)) for theme in self.themes]
        self._edges = pair["wide_edge"] * np.array([[agreement(edge, preset.colours) for preset in self.presets] for edge in edges])
        self._rooms: dict[tuple[str, bool], Any] = {}

    def redraw(self) -> None:
        """The boxes have changed: judge every arrangement again."""
        self._rooms.clear()

    def room(self, layout: str, mirror: bool):
        """Per wallpaper: what this arrangement leaves free of it; far below 0 where its boxes refuse it."""
        import numpy as np

        if layout == WIDE:                                   # the wallpaper only lends its colours
            return np.zeros(len(self.walls))
        if (layout, mirror) not in self._rooms:
            arrangement = arrange(self.library, layout, self.saved_mode(layout) or self.presets[0].mode, mirror=mirror,
                                  have=self.have)
            mask, weight = arrangement.mask(), showcase_match.WEIGHTS["room"]

            def left(wall) -> float:
                boxes = self.subjects.of(wall.path)
                if boxes is None:
                    return weight * showcase_match.room(wall.subject, mask) - UNSEEN
                shown, wrong = showcase_subjects.verdict(boxes, arrangement.rects, SEE_THROUGH)
                return -REFUSED if wrong else weight * shown

            self._rooms[layout, mirror] = np.array([left(wall) for wall in self.walls])
        return self._rooms[layout, mirror]

    def refused(self, slide: Slide) -> bool:
        """Whether a card or the clock would lie on the wallpaper's subject."""
        wall = self.place(slide)[0]
        return wall is not None and bool(self.room(slide.layout, slide.mirror)[wall] <= -REFUSED)

    def saved_mode(self, layout: str) -> str | None:
        section = self.library.slots.get(layout, {}).get("widgets", {}).get("spotify_visualizer", {})
        return None if layout == WIDE else section.get("mode")

    def worth(self, layout: str, mirror: bool):
        """An array over (wallpaper, theme, preset)."""
        import numpy as np

        saved = self.saved_mode(layout)
        liked = np.array([(SCENE_BONUS * preset.scene if layout == WIDE else 0.10 * (preset.mode == saved))
                          - MODE_COST.get(preset.mode, 0.0) for preset in self.presets])
        return ((self._by_preset + liked)[:, None, :] + self._by_theme[:, :, None] + self._together[None, :, :]
                + self.room(layout, mirror)[:, None, None] + (self._edges[None, :, :] if layout == WIDE else 0.0))

    def place(self, slide: Slide) -> tuple[int | None, int | None, int | None]:
        def at(rows, same) -> int | None:
            return next((number for number, row in enumerate(rows) if same(row)), None)

        return (at(self.walls, lambda row: row.path == slide.wallpaper),
                at(self.themes, lambda row: row.theme_id == slide.theme),
                at(self.presets, lambda row: (row.mode, row.variant) == (slide.mode, slide.preset)))


def propose(library: Library, layouts: Sequence[str], *, have: set[str], seed: int = 0,
            history: Sequence[Mapping] | None = None, taken: Sequence[Slide] = (), judge: Judge | None = None) -> list[Slide]:
    """One slide per entry of ``layouts``, in that order; no wallpaper, theme or preset twice, none the last shows had
    if there is another, and the modes spread. ``taken`` are slides already chosen for this show."""
    import numpy as np

    judge = judge or Judge(library, have)
    walls, themes, presets = judge.walls, judge.themes, judge.presets
    rng = random.Random(seed)
    used = [Slide.from_json(row["slide"]) for show in (past_shows() if history is None else history)[:3]
            for row in show.get("slides", ())]
    old_wallpapers = {slide.wallpaper for slide in used}
    # Chance decides between near-equals: the best dozen wallpapers of an arrangement lie within ``CHANCE`` of each other.
    chance = np.random.default_rng(seed)
    noise = (chance.uniform(-0.05, 0.05, size=(len(walls), len(presets)))
             + chance.uniform(0.0, CHANCE, size=(len(walls), 1)) + chance.uniform(0.0, 0.6 * CHANCE, size=(1, len(presets))))
    chosen: list[Slide] = []
    songs = list(range(len(showcase_data.songs())))
    rng.shuffle(songs)
    for layout in layouts:
        earlier = [*taken, *chosen]
        modes = [slide.mode for slide in earlier]
        spread = np.array([-0.30 * modes.count(preset.mode)
                           - 1.0 * any((preset.mode, preset.variant) == (slide.mode, slide.preset) for slide in earlier)
                           - 0.12 * any((preset.mode, preset.variant) == (slide.mode, slide.preset) for slide in used)
                           for preset in presets])
        theme_cost = np.array([-1.0 * any(theme.theme_id == slide.theme for slide in earlier)
                               - 0.12 * any(theme.theme_id == slide.theme for slide in used) for theme in themes])
        wall_cost = np.array([-9.0 * any(wall.path == slide.wallpaper for slide in earlier)
                              - 4.0 * (wall.path in old_wallpapers)
                              - 0.55 * max((_same_colours(wall.colours, library.wallpapers[slide.wallpaper].colours)
                                            for slide in earlier if slide.wallpaper in library.wallpapers), default=0.0)
                              for wall in walls])
        cost = (noise + spread)[:, None, :] + theme_cost[None, :, None] + wall_cost[:, None, None]
        best = None
        for mirror in (False,) if layout == WIDE else (False, True):
            total = judge.worth(layout, mirror) + cost
            at = np.unravel_index(int(np.argmax(total)), total.shape)
            if best is None or total[at] > best[0] + (0.02 if mirror else 0.0):
                best = (float(total[at]), at, mirror)
        _score, (wall, theme, preset), mirror = best
        chosen.append(Slide(walls[wall].path, themes[theme].theme_id, presets[preset].mode, presets[preset].variant, layout,
                            mirror, songs[len(earlier) % len(songs)]))
    return chosen


PARTS = ("wallpaper", "theme", "preset", "layout")


def alternatives(judge: Judge, slide: Slide, part: str, *, taken: Sequence[Slide] = (), count: int = 12) -> list[Slide]:
    """``slide`` with another ``part`` (of ``PARTS``) and the rest as it is, the best first; none that ``taken`` uses."""
    import numpy as np

    if part not in PARTS:
        raise ValueError(part)
    others = [other for other in taken if other != slide]
    if part == "layout":
        layouts = [layout for layout in (*sorted(judge.library.slots), WIDE) if layout != slide.layout]
        found = [dataclasses.replace(slide, layout=layout, mirror=_better_mirrored(judge, slide, layout))
                 for layout in layouts]
        return [other for other in found if not judge.refused(other)][:count]
    wall, theme, preset = judge.place(slide)
    worth = judge.worth(slide.layout, slide.mirror)
    # A part of the slide that is not in the library any more (a deleted wallpaper) counts as an average one.
    worth = worth[slice(None) if wall is None or part == "wallpaper" else [wall]]
    worth = worth[:, slice(None) if theme is None or part == "theme" else [theme]]
    worth = worth[:, :, slice(None) if preset is None or part == "preset" else [preset]]
    axis = ("wallpaper", "theme", "preset").index(part)
    ranked = np.argsort(-worth.mean(axis=tuple(other for other in range(3) if other != axis)))
    made = {"wallpaper": lambda at: {"wallpaper": judge.walls[at].path},
            "theme": lambda at: {"theme": judge.themes[at].theme_id},
            "preset": lambda at: {"mode": judge.presets[at].mode, "preset": judge.presets[at].variant}}[part]
    result = []
    for at in ranked:
        change = made(int(at))
        if any(all(getattr(other, name) == value for name, value in change.items()) for other in (slide, *others)):
            continue
        if part == "wallpaper" and judge.refused(dataclasses.replace(slide, **change)):
            continue
        result.append(dataclasses.replace(slide, **change))
        if len(result) == count:
            break
    return result


def _better_mirrored(judge: Judge, slide: Slide, layout: str) -> bool:
    wall = judge.place(slide)[0]
    if layout == WIDE or wall is None:
        return False
    return bool(judge.room(layout, True)[wall] > judge.room(layout, False)[wall] + 0.02)


def _same_colours(first: showcase_match.Colours, second: showcase_match.Colours) -> float:
    shared = sum(min(a, b) for a, b in zip(first.hues, second.hues))
    return shared * min(1.0, min(first.chroma, second.chroma) / showcase_match.FULL_CHROMA)


# -- how a slide will look ----------------------------------------------------------------------------------------------

def thumbnail(library: Library, slide: Slide, have: set[str], size: tuple[int, int] = (640, 360)):
    """The slide drawn from its parts in a moment, without the saver: wallpaper, the cards' places in the theme's colours
    and the preset's picture. Good for choosing, not a substitute for the still."""
    from PIL import Image, ImageDraw, ImageOps

    width, height = size[0] * 2, size[1] * 2                 # drawn twice as large: smooth corners
    shown = moment_picture(library, slide)
    theme = library.themes[slide.theme]

    def filled(path, box, rim=0.0):
        with Image.open(path) as image:
            image.draft("RGB", (box[0], box[1]))
            return ImageOps.fit(image.convert("RGB"), box, Image.Resampling.LANCZOS, bleed=rim)

    def pixels(rect):
        x, y, across, down = rect
        return round(x * width), round(y * height), round((x + across) * width), round((y + down) * height)

    if slide.wide:
        picture = filled(shown, (width, height), 0.025) if shown else Image.new("RGB", (width, height))
        rects = [("now playing", (0.033, 0.79, 0.236, 0.17))]
    else:
        picture = filled(slide.wallpaper, (width, height)).point(lambda value: round(value * 0.75))
        rects = arrange(library, slide.layout, slide.mode, mirror=slide.mirror, have=have).rects
        left, top, right, bottom = pixels(rects[0][1])
        if shown:
            hero = filled(shown, (max(1, right - left), max(1, bottom - top)), 0.025)
            picture.paste(hero, (left, top))
        rects = rects[1:]
    layer = Image.new("RGBA", picture.size)
    draw = ImageDraw.Draw(layer)
    for card, rect in rects:
        left, top, right, bottom = pixels(rect)
        if card in SEE_THROUGH:
            if right - left > bottom - top:                              # a digital clock: the time, the day below it
                across, down = right - left, bottom - top
                draw.rounded_rectangle((left + across // 8, top + down // 6, right - across // 8, top + down // 2), 8,
                                       (255, 255, 255, 210))
                draw.rounded_rectangle((left + across // 3, top + down * 2 // 3, right - across // 3, top + down * 5 // 6),
                                       5, (255, 255, 255, 150))
            else:
                draw.ellipse(_square(left, top, right, bottom), outline=(255, 255, 255, 210), width=4)
            continue
        draw.rounded_rectangle((left, top, right, bottom), 12, (*theme.card[:3], max(150, theme.card[3])),
                               (*theme.border[:3], 200), 2)
        draw.rounded_rectangle((left + 14, top + 12, left + 14 + (right - left) * 2 // 5, top + 32), 6,
                               (*theme.accent[:3], 190))
        for line in range(top + 50, bottom - 14, 26):
            draw.rounded_rectangle((left + 14, line, right - 14 - (line * 7) % 60, line + 7), 3, (235, 235, 240, 90))
    return Image.alpha_composite(picture.convert("RGBA"), layer).convert("RGB").resize(size, Image.Resampling.LANCZOS)


def hero_world(library: Library, slide: Slide) -> showcase_previews.World:
    """What the slide's Visualizer shows of its mode: the saved card's extent and turn, widened to the display when it
    stands there alone (``resolve_expanded_visualizer_presentation``'s rule)."""
    from core.settings.visualizer_mode_registry import get_visualizer_layout_profile

    slot = wide_slot(library) if slide.wide else slide.layout
    payload = arrange(library, slot, slide.mode, mirror=False, have=set()).payload
    places = payload["custom_layout"]["displays"][library.display_key(slot)]["spotify_visualizer"]
    place = places[get_visualizer_layout_profile(slide.mode)]
    rect, size, display = place["rect"], place.get("size_payload") or {}, 16 / 9
    drawn = float(size.get("width") or 2560.0 * rect["width"])
    width, height = size.get("viewport_extent") or (280.0 * rect["width"] / rect["height"] * display, 280.0)
    if slide.wide:
        drawn /= rect["width"]
        width, height = (height * display, height) if display >= width / height else (width, width / display)
    turns = (size.get("content_rotation_quarters_by_mode") or {}).get(slide.mode, 0)
    return showcase_previews.World(width, height, int(turns), round(drawn))


def moment_picture(library: Library, slide: Slide) -> Path | None:
    """The slide's Visualizer at its moment and in its card, or, while that is not drawn yet, the preset's usual picture."""
    preset = library.presets[slide.mode, slide.preset]
    if preset.case is not None:
        own = showcase_previews.picture_path(preset.case, slide.recording, slide.seconds, hero_world(library, slide))
        if own.is_file():
            return own
    return preset.picture


def _square(left: int, top: int, right: int, bottom: int) -> tuple[int, int, int, int]:
    side = min(right - left, bottom - top)
    middle = (left + right) // 2
    return middle - side // 2, top, middle + side // 2, top + side


# -- the run -----------------------------------------------------------------------------------------------------------

def check_slides(library: Library, slides: Sequence[Slide]) -> None:
    """Say what a shot list lacks before a run is spent on it."""
    if not slides:
        raise ShowcaseError("the shot list is empty")
    for number, slide in enumerate(slides, 1):
        if not Path(slide.wallpaper).is_file():
            raise ShowcaseError(f"slide {number}: the wallpaper is not there any more: {slide.wallpaper}")
        if slide.theme not in library.themes:
            raise ShowcaseError(f"slide {number}: no theme {slide.theme}")
        if (slide.mode, slide.preset) not in library.presets:
            raise ShowcaseError(f"slide {number}: no preset {slide.mode}/{slide.preset}")
        if not slide.wide and slide.layout not in library.slots:
            raise ShowcaseError(f"slide {number}: layout {slide.layout} is empty")
        try:
            length = showcase_previews.recording_seconds(showcase_previews.recording_path(slide.recording))
        except ValueError as exc:
            raise ShowcaseError(f"slide {number}: {exc}") from exc
        if not 0.0 <= slide.seconds <= length - 1.0:
            raise ShowcaseError(f"slide {number}: the recording has no second {slide.seconds:g}; it is {length:.0f} s long")


def _cover_middle(boxes: Sequence[showcase_subjects.Box] | None) -> float | None:
    """Where across a wallpaper the square of a cover has to stand to hold every face whole; None when it cannot."""
    from tools.showcase_subjects import CUT

    heads = [box for box in boxes or () if box.kind == "face"] or list(boxes or ())
    if not heads:
        return 0.5
    left, right = min(box.left for box in heads), max(box.right for box in heads)
    half = 0.5 * 9 / 16
    if right - left > 2 * half - 2 * CUT or min(box.top for box in heads) < CUT or left < CUT or right > 1.0 - CUT:
        return None
    return min(max((left + right) / 2, half), 1.0 - half)


def cover_picture(facts: showcase_match.WallpaperFacts, boxes: Sequence[showcase_subjects.Box] | None = None) -> bytes:
    """A song's cover: the square of a wallpaper, its whole height, round its faces or what the eye goes to, as PNG."""
    import numpy as np
    from PIL import Image

    rows, columns = facts.subject.shape
    peak = np.where(facts.subject >= np.percentile(facts.subject, 80), facts.subject, 0.0)
    middle = float((peak.sum(axis=0) * (np.arange(columns) + .5)).sum() / peak.sum() / columns)
    if boxes:
        middle = _cover_middle(boxes) or middle
    down = float((peak.sum(axis=1) * (np.arange(rows) + .5)).sum() / peak.sum() / rows)
    with Image.open(facts.path) as image:
        image.draft("RGB", (1920, 1080))
        image = image.convert("RGB")
        side = min(image.size)
        left = min(max(0, round(middle * image.width - side / 2)), image.width - side)
        top = min(max(0, round(down * image.height - side / 2)), image.height - side)
        square = image.crop((left, top, left + side, top + side)).resize((640, 640), Image.Resampling.LANCZOS)
    held = io.BytesIO()
    square.save(held, "PNG")
    return held.getvalue()


def choose_covers(library: Library, slides: Sequence[Slide], subjects: showcase_subjects.Subjects | None = None
                  ) -> list[showcase_match.WallpaperFacts]:
    """Another picture for every song: one whose colours belong to its slide's Visualizer, none that is a slide.

    A picture with boxes whose faces a square holds whole comes first. Of the others, calm ones without one strong
    subject: a square cut out of a figure or of lettering looks like an accident."""
    subjects = showcase_subjects.Subjects() if subjects is None else subjects

    def fit(facts: showcase_match.WallpaperFacts) -> float:
        boxes = subjects.of(facts.path)
        if boxes is None:
            return -0.4 - COVER_CALM * float(facts.subject.max()) - 0.6 * showcase_match.cut_off(facts.subject)
        return -REFUSED if _cover_middle(boxes) is None else 0.0

    taken = {slide.wallpaper for slide in slides}
    chosen = []
    for slide in slides:
        preset = library.presets[slide.mode, slide.preset]
        near = preset.colours or library.themes[slide.theme].colours
        free = [facts for facts in library.wallpapers.values() if facts.path not in taken and min(facts.size) >= 640]
        if not free:
            free = [library.wallpapers.get(slide.wallpaper) or showcase_match.read_wallpaper(slide.wallpaper)]
        best = max(free, key=lambda facts: showcase_match.agreement(facts.colours, near) + fit(facts))
        taken.add(best.path)
        chosen.append(best)
    return chosen


def slide_music(recording: Path, seconds: float):
    """The passage of ``recording`` a slide plays: (samples, rate, how far into them its moment is, in seconds).

    It begins at ``showcase_previews.music_start``; where the recording gives no full run-in, with silence."""
    import numpy as np

    from tools.visualizer_replay.live_audio import recorded_pcm

    start = showcase_previews.music_start(seconds)
    samples, rate = recorded_pcm(recording, start=start, seconds=seconds - start + TAIL_S)
    # The first block of a recording holds what was heard before its own time stamp.
    until, _rate = recorded_pcm(recording, start=start, seconds=max(0.05, seconds - start))
    silence = max(0, round(showcase_previews.RUN_IN_S * rate) - len(until))
    return np.concatenate((np.zeros(silence, dtype=np.float32), samples)), rate, (silence + len(until)) / rate


def deal_texts(library: Library, slides: Sequence[Slide], folder: Path, stock: showcase_text.Stock, data: Path,
               seed: int = 0) -> list[tuple[Arrangement, dict, Path | None]]:
    """Per slide its arrangement, its cards' settings and the folder of its cache files (None display-wide)."""
    now = time.time()

    def views(arrangement: Arrangement) -> dict:
        return {card: (rect, str((library.widgets.get(card) or {}).get("view_mode", "list")))
                for card, rect in arrangement.rects if card.startswith("feeds_") or card in showcase_text.REDDIT_CARDS}

    def laid(slide: Slide, have: set[str]) -> Arrangement:
        layout = wide_slot(library) if slide.wide else slide.layout
        return arrange(library, layout, slide.mode, mirror=slide.mirror, have=have)

    cards = [slide for slide in slides if not slide.wide]
    wish = sum(showcase_text.fitting_rows(card, rect, view) + 1 for slide in cards
               for card, (rect, view) in views(laid(slide, stock.cards())).items() if card.startswith("feeds_"))
    dealer = showcase_text.Dealer(stock, demand=wish, now=now, seed=seed)
    followed = showcase_data.followed_news(data, len(cards), now, lambda title: not showcase_text.unfit(title)
                                           and not showcase_text.lesser(title))
    friends = showcase_data.friends_on_slides(data, [showcase_text.friends_shown(dict(laid(slide, stock.cards()).rects).get(
        "friend_pulse", (0, 0, 0, 0))) for slide in cards])
    games = showcase_data.achievement_games(data, len(cards))
    # Only slides that show the achievement card use up a game.
    showing = [slide for slide in cards if any(card == ACHIEVEMENTS for card, _rect in laid(slide, stock.cards()).rects)]
    forgotten = showcase_data.forgotten_games(data, library.widgets, [
        {int(row["appid"]) for path, record in games[showing.index(slide)][0].items() if path.endswith("recent_games.json")
         for row in record["payload"]["response"]["games"]} if games and slide in showing else set() for slide in cards])
    artwork = data / showcase_data.SHARED / "cache/feeds/artwork"
    result: list[Any] = [None] * len(slides)

    def tallest(slide: Slide) -> int:
        return max((showcase_text.fitting_rows(card, rect, view) for card, (rect, view) in views(laid(slide, stock.cards())).items()
                    if card in showcase_text.CUSTOM_CARDS), default=0)

    # One publisher has to fill a card alone: the tallest card chooses first, while the publishers still have enough.
    for number, slide in sorted(enumerate(slides), key=lambda row: 0 if row[1].wide else -tallest(row[1])):
        have = stock.cards()
        arrangement = laid(slide, have)
        if slide.wide:
            result[number] = (arrangement, {}, None)
            continue
        share = dealer.deal(views(arrangement))
        dry = set(views(arrangement)) - set(share.cards)
        if dry:
            arrangement = arrange(library, slide.layout, slide.mode, mirror=slide.mirror, have=set(share.cards) | {"gmail"})
        for note in arrangement.notes:
            library.notify(f"slide {number + 1}: {note}")
        part = cards.index(slide)
        share.files["cache/gmail_cache.json"] = showcase_data.invented_mail(now, part)
        for path, record in (dealt[part] for dealt in (followed, friends, forgotten) if dealt):
            share.files[path] = record
        if games and slide in showing:
            files, own_settings = games[showing.index(slide)]
            share.files.update(files)
            share.cards[ACHIEVEMENTS] = own_settings
            arrangement.payload["widgets"][ACHIEVEMENTS].update(own_settings)
        own = folder / f"{number:02d}"
        for relative, record in share.files.items():
            (own / relative).parent.mkdir(parents=True, exist_ok=True)
            (own / relative).write_text(json.dumps(record, ensure_ascii=False), encoding="utf-8")
        for picture in share.pictures:
            if not (artwork / picture.name).is_file():
                artwork.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(picture, artwork / picture.name)
        result[number] = (arrangement, share.cards, own)
    if dealer.part < 0.75:
        library.notify(f"the headlines at hand fill {dealer.part:.0%} of this show's feed cards: \"Fetch fresh headlines\" "
                       "brings more")
    return result


def session_plan(library: Library, slides: Sequence[Slide], folder: Path, stock: showcase_text.Stock, data: Path,
                 seed: int = 0) -> dict:
    """What the saver process is told, with every file it needs copied into ``folder``. ``data``: the run's profile."""
    import numpy as np

    songs = showcase_data.songs()
    wallpapers, covers, music = (folder / name for name in ("wallpapers", "covers", "music"))
    for made in (wallpapers, covers, music):
        made.mkdir(parents=True)
    rows = []
    texts = deal_texts(library, slides, folder / "texts", stock, data, seed)
    subjects = showcase_subjects.Subjects()
    for number, (slide, cover, (arrangement, cards, own)) in enumerate(zip(slides, choose_covers(library, slides, subjects), texts)):
        source = Path(slide.wallpaper)
        picture = wallpapers / f"{number:02d}{source.suffix.lower()}"
        shutil.copyfile(source, picture)
        cover_file = covers / f"{number:02d}.png"
        cover_file.write_bytes(cover_picture(cover, subjects.of(cover.path)))
        samples, rate, lead = slide_music(showcase_previews.recording_path(slide.recording), slide.seconds)
        np.save(music / f"{number:02d}.npy", samples)
        rows.append({"wallpaper": str(picture), "theme": slide.theme, "mode": slide.mode,
                     "preset": library.presets[slide.mode, slide.preset].index, "wide": slide.wide,
                     "layout": arrangement.payload, "cards": cards, "texts": str(own) if own else None,
                     "song": {**songs[slide.song % len(songs)], "cover": str(cover_file)},
                     "music": {"file": str(music / f"{number:02d}.npy"), "rate": rate, "lead_s": lead}})
    return {"slides": rows, "seed": seed}


def new_folder(topic: str, label: str) -> Path:
    """Its own folder for every go, also for a second one of that name on the same day."""
    folder = artifact_paths.evidence_dir("media", topic, label)
    for number in range(2, 1000):
        if not folder.exists():
            break
        folder = artifact_paths.evidence_dir("media", topic, f"{label}_{number}")
    return folder


def headlines_folder() -> Path:
    """Where "Fetch fresh headlines" keeps what it brought (``tools/showcase_headlines.py``)."""
    return artifact_paths.scratch_root("showcase_cache") / "headlines"


def make_stills(library: Library, slides: Sequence[Slide], label: str, *, also: Collection[str] = (), seed: int = 0) -> Path:
    """One saver run for ``slides``; returns the show's folder. What could not be made is told and leaves no slide."""
    from tools import d1_run, evidence_media, showcase_session

    if not library.wallpapers:
        library.read_wallpapers()
    check_slides(library, slides)
    seconds = RUN_OVERHEAD_S + SECONDS_PER_SLIDE * len(slides)
    if seconds > d1_run.MAX_SECONDS:
        raise ShowcaseError(f"{len(slides)} slides do not fit one run; at most "
                            f"{int((d1_run.MAX_SECONDS - RUN_OVERHEAD_S) / SECONDS_PER_SLIDE)}")
    judge = Judge(library, available_cards(library, also))
    for number, slide in enumerate(slides, 1):
        if judge.refused(slide):
            library.notify(f"slide {number}: a card or the clock lies on the wallpaper's subject")
    show = new_folder("showcase", artifact_paths.slug(label))
    began = time.monotonic()
    with artifact_paths.scratch("showcase") as work:
        data = work / "appdata"
        try:
            report = showcase_data.build_profile(library.appdata, data, seed=seed)
            for name in report.refused:
                library.notify(f"not copied, it holds a key: {name}")
            for name in report.unreadable:
                library.notify(f"not copied, it could not be read just now: {name}")
            stock = showcase_text.Stock([data / showcase_data.SHARED / "cache", headlines_folder()], library.widgets, also)
            plan = session_plan(library, slides, work / "pictures", stock, data, seed)
            plan_file = work / "session.json"
            plan_file.write_text(json.dumps(plan), encoding="utf-8")
            run = work / "run"
            code = d1_run.main(_run_arguments(plan_file, data, run, seconds, work / "pictures" / "wallpapers"))
            evidence_media.finish(0)
        finally:
            shutil.rmtree(data, ignore_errors=True)
        result = _collect(library, slides, run, show, code)
        result.update(label=label, made_at=time.time(), minutes=round((time.monotonic() - began) / 60.0, 1))
        (show / SHOW_NAME).write_text(json.dumps(result, indent=1), encoding="utf-8")
        if not any(row["file"] for row in result["slides"]):
            raise ShowcaseError(f"no slide came out of the run (exit {code}): {result['failure']}")
    library.notify(f"{sum(bool(row['file']) for row in result['slides'])} of {len(slides)} slides in "
                   f"{result['minutes']} minutes: {show}")
    return show


def _run_arguments(plan_file: Path, data: Path, run: Path, seconds: float, wallpapers: Path) -> list[str]:
    settings = {"sources.folders": [str(wallpapers)], "sources.rss_feeds": [], "sources.wallpaper_pools.enabled": False,
                "accessibility.pause.auto_enabled": False, "accessibility.pause.auto_idle_enabled": False,
                "accessibility.pause.auto_display_enabled": False}
    return ["--private-desktop", "--display", str(DISPLAY), "--entry", "dashboard", "--seconds", f"{seconds:g}",
            # Recorded music from the first moment on, so no sound device is ever opened; each slide then brings its own.
            "--clip", str(showcase_previews.recording_path()), "--profile", str(data), "--out", str(run),
            f"--showcase-session={plan_file}",
            *(f"--setting={key}={json.dumps(value)}" for key, value in settings.items())]


def _collect(library: Library, slides: Sequence[Slide], run: Path, show: Path, code: int) -> dict:
    from tools import showcase_session

    report_path = run / showcase_session.REPORT_NAME
    report = json.loads(report_path.read_text(encoding="utf-8")) if report_path.is_file() else {
        "slides": [], "failure": "the session never ran", "network_refused": {}}
    done = {row["slide"]: row for row in report["slides"] if row.get("ok")}
    folder = show / "slides"
    folder.mkdir(parents=True, exist_ok=True)
    rows = []
    for number, slide in enumerate(slides):
        row = done.get(number)
        kept = None
        if row is not None:
            kept = folder / f"{number + 1:02d}.png"
            shutil.copyfile(run / "frames" / row["file"], kept)
            for text in row["empty"]:
                library.notify(f"slide {number + 1}: a card says {text!r}")
        rows.append({"slide": dataclasses.asdict(slide), "file": str(kept.relative_to(show)) if kept else None,
                     "empty": row["empty"] if row else [], "seconds": row["seconds"] if row else None,
                     "off_by_s": row["off_by_s"] if row else None})
    return {"slides": rows, "failure": report.get("failure"), "exit": code,
            "network_refused": sum(report["network_refused"].values())}


# -- the finished picture ----------------------------------------------------------------------------------------------

# As the published pictures have it: every picture of a fade costs nearly as much as a slide, and ten full slides with
# smooth fades would leave 10 MB no room for text that can be read.
FADE_MS, FADE_PICTURES_PER_SECOND = 200, 10


def make_webp(show: Path, stills: Sequence[Path], *, hold_ms: int = 3000, fade_ms: int = FADE_MS,
              limit: int = WEBP_LIMIT, notify: Callable[[str], None] = print,
              cancelled: Callable[[], bool] | None = None) -> Path:
    """The slides in this order as one bordered, cross-faded WebP under ``limit`` bytes, in the show's folder."""
    from tools import srpss_border_core as border

    missing = [str(path) for path in stills if not Path(path).is_file()]
    if missing:
        raise ShowcaseError(f"stills that are not there any more: {', '.join(missing)}")
    settings = border.Settings(min_scale_percent=25, max_bytes=limit, make_zip=False)
    timing = border.SlideshowSettings(enabled=True, hold_ms=hold_ms, fade_ms=fade_ms, fps=FADE_PICTURES_PER_SECOND)
    try:
        report = border.process_slideshow(list(stills), show, settings, timing, notify=notify, cancelled=cancelled)
    except border.AssetError as exc:
        raise ShowcaseError(str(exc)) from exc
    made = Path(report["output_path"])
    finished = show / f"SRPSS_showcase_{show.name}.webp"
    for number in range(2, 1000):
        if not finished.exists():
            break
        finished = show / f"SRPSS_showcase_{show.name}_{number}.webp"
    made.rename(finished)
    return finished


def image_line(picture: Path, alt: str = "SRPSS showcase") -> str:
    """Ready for a release text; GitHub gives the address for ``src`` when the file is dropped there."""
    return f'<img width="80%" alt="{alt}" src="{picture.name}" />'


# -- close-ups of new presets ------------------------------------------------------------------------------------------

RELEASE_TAG = re.compile(r"v?\d+(?:\.\d+)+")
_PRESET_NUMBER = re.compile(r"^preset_\d+_", re.IGNORECASE)


def _git(*arguments: str) -> list[str]:
    run = subprocess.run(["git", *arguments], cwd=ROOT, capture_output=True, text=True, encoding="utf-8",
                         creationflags=subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0)
    if run.returncode:
        raise ShowcaseError(f"git {arguments[0]}: {run.stderr.strip()}")
    return run.stdout.splitlines()


def last_release_tag() -> str:
    """The newest tag that is a version number (milestones carry names)."""
    tag = next((line for line in _git("tag", "--sort=-creatordate") if RELEASE_TAG.fullmatch(line)), None)
    if tag is None:
        raise ShowcaseError("this repository has no release tag")
    return tag


def new_since(presets: Iterable[tuple[str, str]], released: Iterable[tuple[str, str]]) -> list[tuple[str, str]]:
    """The (mode, variant) pairs of ``presets`` that ``released`` lacks. A preset that only got another number is not new."""
    known = {(mode, _PRESET_NUMBER.sub("", variant).casefold()) for mode, variant in released}
    return [(mode, variant) for mode, variant in presets
            if (mode, _PRESET_NUMBER.sub("", variant).casefold()) not in known]


def new_presets(library: Library, tag: str | None = None) -> list[Preset]:
    """Every curated preset that is new since the last release."""
    folder = "presets/visualizer_modes/"
    paths = _git("ls-tree", "-r", "--name-only", tag or last_release_tag(), folder)
    released = [(mode, Path(name).stem) for mode, _slash, name in
                (path.removeprefix(folder).partition("/") for path in paths) if name.endswith(".json")]
    return [library.presets[key] for key in new_since(library.presets, released)]


# -- command line ------------------------------------------------------------------------------------------------------

def fullness(library: Library, slot: str) -> int:
    """How many cards a saved layout shows."""
    sections = library.slots[slot]["widgets"]
    return sum(card != OSD and _shows(library, sections, card)
               for card in library.slots[slot]["custom_layout"]["displays"][library.display_key(slot)])


def default_layouts(library: Library, count: int, rng: random.Random) -> list[str]:
    """``count`` places in a show: every fourth is display-wide, the rest go round the saved layouts. Those that still
    read when the picture is a page's width come first, and of two that are alike one; none opens with the fullest."""
    slots = sorted(library.slots)
    rng.shuffle(slots)

    def places(slot: str) -> dict:
        return {card: _rect(next(iter(variants.values()))) for card, variants in _plain(
            library.slots[slot]["custom_layout"]["displays"][library.display_key(slot)]).items() if variants}

    def alike(first: dict, second: dict) -> bool:
        return first.keys() == second.keys() and all(
            abs(a - b) < 0.02 for card in first for a, b in zip(first[card], second[card]))

    held = {slot: places(slot) for slot in slots}
    twins = {slot for number, slot in enumerate(slots) if any(alike(held[slot], held[other]) for other in slots[:number])}
    cards = {slot: fullness(library, slot) for slot in slots}
    slots.sort(key=lambda slot: (cards[slot] > READABLE_CARDS) + (slot in twins))
    first = next((slot for slot in slots if cards[slot] < max(cards.values())), None)
    if first is not None:
        slots.insert(0, slots.pop(slots.index(first)))
    return [WIDE if number % 4 == 3 else slots[(number - number // 4) % len(slots)] for number in range(count)]


def _layouts(library: Library, args) -> list[str]:
    return list(args.layouts) if args.layouts else default_layouts(library, args.count, random.Random(args.seed))


def available_stock(library: Library, also: Collection[str] = ()) -> showcase_text.Stock:
    """The headlines there are, looked up in place (nothing is copied or opened for writing)."""
    return showcase_text.Stock([library.appdata / showcase_data.SHARED / "cache", headlines_folder()], library.widgets, also)


def available_cards(library: Library, also: Collection[str] = ()) -> set[str]:
    return available_stock(library, also).cards()


def _finish(show: Path, hold_ms: int) -> int:
    picture = make_webp(show, sorted((show / "slides").glob("*.png")), hold_ms=hold_ms)
    print(f"{picture} ({picture.stat().st_size:,} bytes)\n{image_line(picture)}")
    return 0


def speak_plainly() -> None:
    """Every character can be printed, also into a file or a pipe: Windows gives those a code page that lacks arrows."""
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")


def main(argv=None) -> int:
    speak_plainly()
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("action", choices=("propose", "make", "webp"))
    parser.add_argument("--layouts", nargs="*", metavar="SLOT", help="saved layout slots, or 'wide' (display-wide)")
    parser.add_argument("--count", type=int, default=12)
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--shots", type=Path, help="a shot list printed by 'propose' (edited or not)")
    parser.add_argument("--label", default="show")
    parser.add_argument("--show", type=Path, help="webp: the folder of a show whose stills are made")
    parser.add_argument("--hold-ms", type=int, default=3000)
    parser.add_argument("--webp", action="store_true", help="make: the finished picture too")
    parser.add_argument("--also", nargs="*", default=(), metavar="KEY",
                        help="sources left out by default that may be shown, e.g. feeds_news_world reddit:subredditdrama")
    args = parser.parse_args(argv)
    try:
        if args.action == "webp":
            if args.show is None:
                parser.error("webp needs --show")
            return _finish(args.show, args.hold_ms)
        library = Library(notify=lambda text: print(text, file=sys.stderr))
        if args.shots:
            slides = [Slide.from_json(row) for row in json.loads(args.shots.read_text(encoding="utf-8"))]
        else:
            slides = propose(library, _layouts(library, args), have=available_cards(library, args.also),
                             seed=args.seed)
        if args.action == "propose":
            print(json.dumps([dataclasses.asdict(slide) for slide in slides], indent=1))
            return 0
        show = make_stills(library, slides, args.label, also=args.also, seed=args.seed)
        print(show)
        if args.webp:
            return _finish(show, args.hold_ms)
    except (ShowcaseError, showcase_data.ShowcaseDataError) as exc:
        print(f"REFUSED: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
