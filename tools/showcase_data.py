"""The showcase's own data folder: allowed copies of the app's caches with their times moved to now, and invented mail.

A showcase run (``tools/showcase_core.py``) shows cards full of the operator's real feeds, Reddit posts and Steam data.
It never runs on their profile: ``build_profile`` makes a folder of the run's own and copies into it

- the settings files of both products (``tools/profile_copy.py``), and
- from the shared data folder only what ``ALLOWED`` names: feeds and their pictures, Reddit posts, weather, the Steam
  cards' cached records and pictures. Everything else stays where it is. A path with a word of ``NEVER`` (credentials,
  keys, tokens) is refused even if a rule would admit it, and so is a record whose text holds a key.

The source is only read. In the copies:

- every "fetched" time becomes a minute or two ago, so no card finds its data due (the run has no network anyway:
  ``tools/showcase_session.py``);
- each feed's and each subreddit's newest entry becomes a few minutes old and the others follow with their own spacing,
  pressed together where a feed is slow. A feed's stories that have a picture on disk take the newest places, because a
  card shows only its first few. "Last played" dates of Steam games stay as they are;
- the card about forgotten games draws only games whose cover is on disk and that are not marked adults only;
- a friend whom Steam calls away or asleep at the machine counts as what they are to it too: online;
- mail is made up (``tools/showcase_authored.json``): nobody's mail is opened, not even to be replaced.

Which of it stands on which slide is ``tools/showcase_text.py``'s part.
"""
from __future__ import annotations

import json
import math
import random
import re
import shutil
import sys
import time
from dataclasses import dataclass, field, replace
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable, Mapping, Sequence

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tools import profile_copy  # noqa: E402

AUTHORED = Path(__file__).with_name("showcase_authored.json")
SHARED = profile_copy.SHARED_DATA_FOLDER
#: What may be copied out of the shared data folder, as paths relative to it.
ALLOWED = tuple(re.compile(pattern) for pattern in (
    r"cache/feeds/[^/]+\.json",
    r"cache/feeds/artwork/(?:[^/]+/)*[^/]+\.(?:png|txt)",
    r"cache/reddit/[^/]+_posts\.json",
    r"cache/weather(?:_widget_last)?\.json",
    r"steam/cache/profile_[0-9a-f]+/[^/]+\.json",
    r"steam/cache/profile_[0-9a-f]+/(?:assets|friend_pulse_avatars)/(?:[^/]+/)*[^/]+\.(?:png|jpe?g|webp|json)",
))
NEVER = re.compile(r"cred|token|secret|passw|api_?key|backend|session|cookie|\.enc$|\.bin$|\.pem$|\.key$", re.IGNORECASE)
_KEY_IN_TEXT = re.compile(
    r'"(?:api_?key|password|passwd|access_token|refresh_token|client_secret|webapi_token)"\s*:\s*"[^"]'
    r"|[?&](?:key|access_token|api_key)=[^&\"\s]{8}", re.IGNORECASE)
_FETCH_KEYS = ("fetched_at", "last_checked_at", "last_success_at", "_cached_at")
#: A feed's oldest shown story is at most this old after the move; its own spacing is kept below it.
DAY_S = 86_400.0
FEED_SPAN_S = 9 * 3600.0
REDDIT_SPAN_S = 14 * 3600.0
#: Steam's content descriptors for adults-only and frequent nudity: not for a public picture.
ADULTS_ONLY = {3, 4}
#: The longest name of a game the achievement card shows whole beside its cover in the operator's narrowest title lane.
TITLE_LETTERS = 27
#: How old a box's mails are, and how many of the newest are unread.
MAIL_AGES_MIN = (6, 23, 48, 95, 160, 230, 340, 505, 720, 1010)
MAIL_UNREAD = 6
FOLLOWED_NEWS = "games_you_follow_news.json"
#: Steam's states for someone who is online and has not touched the machine for a while: away, snooze.
IDLE = (3, 4)
#: How many slides apart a line may stand again, and the share of a card's places that makes it look full.
APART, FULL = 2, 0.85


class ShowcaseDataError(RuntimeError):
    """Something that may not be copied, or a source that is not there."""


@dataclass
class DataReport:
    """What a run was given: shown to the operator, so an empty card is never a surprise."""

    copied: int = 0
    refused: list[str] = field(default_factory=list)
    unreadable: list[str] = field(default_factory=list)


def allowed(relative: str) -> bool:
    """Whether the file at ``relative`` (to the shared data folder) may be copied."""
    text = str(relative).replace("\\", "/").lstrip("/")
    if ".." in text.split("/") or NEVER.search(text):
        return False
    return any(rule.fullmatch(text) for rule in ALLOWED)


def holds_a_key(text: str) -> bool:
    return bool(_KEY_IN_TEXT.search(text))


def spaced_ages(ages: Iterable[float], newest: float, span: float) -> list[float]:
    """``ages`` (seconds, any order) sorted, moved so the first is ``newest`` old, and pressed into ``span``."""
    ordered = sorted(float(age) for age in ages)
    if not ordered:
        return []
    reach = ordered[-1] - ordered[0]
    scale = min(1.0, max(0.0, span - newest) / reach) if reach > 0 else 1.0
    return [newest + (age - ordered[0]) * scale for age in ordered]


def _touch_fetch_times(node: Any, stamp: float) -> None:
    if isinstance(node, dict):
        for key, value in node.items():
            if key in _FETCH_KEYS and isinstance(value, (int, float)):
                node[key] = stamp
            elif isinstance(value, (dict, list)):
                _touch_fetch_times(value, stamp)
    elif isinstance(node, list):
        for value in node:
            if isinstance(value, (dict, list)):
                _touch_fetch_times(value, stamp)


def _move_rows(rows: list[dict], key: str, now: float, newest: float, span: float, first=lambda _row: False) -> None:
    """Give ``rows`` new times under ``key``: those ``first`` picks take the newest places, else the own order stays."""
    dated = [row for row in rows if isinstance(row.get(key), (int, float))]
    order = sorted(dated, key=lambda row: (not first(row), -row[key]))
    for row, age in zip(order, spaced_ages((now - row[key] for row in dated), newest, span)):
        row[key] = type(row[key])(now - age)


def fresh_feed(record: dict, now: float, newest: float, pictures: set[str]) -> dict:
    """A feed's stored record as if it had just been fetched; stories with a picture on disk lead."""
    _touch_fetch_times(record, now - 60.0)
    health = record.get("health")
    if isinstance(health, dict):
        health.update(backoff_until=None, last_failure="")
    items = ((record.get("snapshot") or {}).get("document") or {}).get("items") or []
    bound = {str(pair[0]) if isinstance(pair, (list, tuple)) else str(pair.get("item_id")): pair
             for pair in _pairs(record.get("artwork_files_by_item"))}
    shown = {item for item, pair in bound.items() if _file_of(pair) in pictures}
    _move_rows(items, "published_at", now, newest, FEED_SPAN_S, first=lambda row: row.get("item_id") in shown)
    return record


def _pairs(value: Any) -> list:
    if isinstance(value, dict):
        return [[key, name] for key, name in value.items()]
    return list(value) if isinstance(value, (list, tuple)) else []


def _file_of(pair: Any) -> str:
    return str(pair[1]) if isinstance(pair, (list, tuple)) and len(pair) > 1 else str(getattr(pair, "get", {}.get)("file"))


def fresh_reddit(record: dict, now: float, newest: float) -> dict:
    _move_rows(record.get("posts") or [], "created_utc", now, newest, REDDIT_SPAN_S)
    return record


def fresh_steam(record: dict, now: float) -> dict:
    """A Steam record just fetched; the news of followed games ends today. When a game was last played is kept."""
    _touch_fetch_times(record, now - 90.0)
    payload = record.get("payload")
    for player in (payload.get("players") or ()) if isinstance(payload, dict) else ():
        if isinstance(player, dict) and player.get("persona_state") in IDLE:
            player["persona_state"] = 1
    stories = payload.get("per_game_stories") if isinstance(payload, dict) else None
    if isinstance(stories, dict):
        rows = [row for group in (*stories.values(), payload.get("stories") or []) for row in group or ()
                if isinstance(row, dict) and isinstance(row.get("published_at"), (int, float))]
        shift = now - 2 * 3600.0 - max((row["published_at"] for row in rows), default=now)
        for row in {id(row): row for row in rows}.values():
            row["published_at"] = type(row["published_at"])(row["published_at"] + max(0.0, shift))
        if isinstance(payload.get("membership_checked_at"), (int, float)):
            payload["membership_checked_at"] = now - 90.0
    return record


def invented_mail(now: float, part: int = 0) -> list[dict]:
    """A box of authored mail as the app's mail cache holds it; another ``part`` is another box."""
    authored = json.loads(AUTHORED.read_text(encoding="utf-8"))["mail"]
    rows = []
    for index, minutes in enumerate(MAIL_AGES_MIN):
        mail = authored[(part * len(MAIL_AGES_MIN) + index) % len(authored)]
        unread = index < MAIL_UNREAD
        stamp = datetime.fromtimestamp(now - 60.0 * minutes, tz=timezone.utc)
        rows.append({"id": f"showcase-{index}", "thread_id": f"showcase-{index}", "sender": mail["sender"],
                     "subject": mail["subject"], "date_iso": stamp.isoformat(),
                     "labels": ["INBOX"] + (["UNREAD"] if unread else []), "is_unread": unread, "provider": "imap",
                     "account_email": "showcase@example.invalid", "imap_uid": str(1000 - index),
                     "rfc822_message_id": f"<showcase-{index}@example.invalid>", "gmail_thread_id": "",
                     "gmail_message_id": "", "open_url": ""})
    return rows


class Turns:
    """Which rows stood on which slides of a show, and which a card may have next: those no slide has yet, then those that
    stood at least ``APART`` slides away, the least shown first; never one twice on a slide. A show goes round, so its last
    slide stands next to its first."""

    def __init__(self, slides: int) -> None:
        self.slides = slides
        self._stood: dict[Any, set[int]] = {}

    def times(self, row: Any) -> int:
        """On how many slides it stands already."""
        return len(self._stood.get(row, ()))

    def _apart(self, one: int, other: int) -> int:
        steps = abs(one - other)
        return min(steps, self.slides - steps) if self.slides > steps else steps

    def free(self, rows: Iterable[Any], slide: int) -> tuple[list, list]:
        """``rows`` (hashable) for ``slide``: those it may have, in the order they are used, and those a slide beside it has."""
        away, beside = [], []
        for row in rows:
            stood = self._stood.get(row, ())
            if slide not in stood:
                (away if all(self._apart(slide, other) >= APART for other in stood) else beside).append(row)
        return sorted(away, key=self.times), sorted(beside, key=self.times)

    def take(self, rows: Iterable[Any], slide: int) -> None:
        for row in rows:
            self._stood.setdefault(row, set()).add(slide)


def enough(fits: int) -> int:
    """How many rows make a card that holds ``fits`` look full."""
    return math.ceil(FULL * fits)


def followed_news(data_root: Path, fits: Sequence[int], now: float, fit=lambda _title: True) -> list[tuple[str, dict] | None]:
    """The news of followed games for every slide: (path under the shared folder, record), other games on each as far as
    there are any (``Turns``). ``fits``: how many the card of each slide holds; None where that is 0.

    Only games whose name and picture are in the copy, and only the newest ``fit`` story of each. Empty without any."""
    from core.steam.assets import find_cached_steam_app_artwork

    shared = Path(data_root) / SHARED
    for folder in sorted((shared / "steam/cache").glob("profile_*")):
        try:
            record = json.loads((folder / FOLLOWED_NEWS).read_text(encoding="utf-8"))
            games = json.loads((folder / "games_followed_app_metadata.json").read_text(encoding="utf-8"))["payload"]["apps"]
            groups = record["payload"]["per_game_stories"]
        except (OSError, ValueError, KeyError, TypeError):
            continue
        stories = {}
        for appid, rows in groups.items():
            fitting = [row for row in rows or () if fit(row.get("title"))]
            if fitting and (games.get(appid) or {}).get("name") and any(
                    find_cached_steam_app_artwork(cache_dir=folder / "assets", appid=int(appid), artwork_shape=shape)
                    for shape in ("wide", "portrait")):
                stories[appid] = max(fitting, key=lambda row: row["published_at"])
        if len(stories) < 2:
            continue
        newest, turns, dealt = sorted(stories, key=lambda appid: -stories[appid]["published_at"]), Turns(len(fits)), []
        for slide, holds in enumerate(fits):
            away, beside = turns.free(newest, slide)
            games_shown = away[:holds]
            games_shown += beside[:max(0, enough(holds) - len(games_shown))]
            turns.take(games_shown, slide)
            own = sorted((stories[appid] for appid in games_shown), key=lambda row: -row["published_at"])
            own = [{**row, "published_at": int(now - age)} for row, age in zip(
                own, spaced_ages((now - row["published_at"] for row in own), 2.5 * 3600, 9 * DAY_S))]
            dealt.append(((folder / FOLLOWED_NEWS).relative_to(shared).as_posix(),
                          {**record, "payload": {**record["payload"], "stories": own}}) if holds else None)
        return dealt
    return []


def _steam_folders(data_root: Path) -> list[Path]:
    return sorted((Path(data_root) / SHARED / "steam/cache").glob("profile_*"))


def _payload(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))["payload"]


def achievement_games(data_root: Path, parts: int) -> list[tuple[dict[str, dict], dict]]:
    """Another game of the operator's for the achievement card of each of ``parts`` slides: (its files, its settings).

    Only games with a cover in the copy that are not marked adults only and hold an unlocked achievement: first those
    whose name the card can show whole, of them the ones whose achievements' names are known, so that there is something
    to list, then those most is unlocked of. The game "previously" played is the one before it by date, as the card
    finds it; the oldest has none, so it comes after its equals. Where the names are not known (Steam gives them only while the card shows that game) the card's list of
    them stays away. Empty without any."""
    from core.steam.assets import find_cached_steam_app_artwork

    for folder in _steam_folders(data_root):
        try:
            owned = {int(game["appid"]): game for game in _payload(folder / "achievement_pulse_owned_games.json")["response"]["games"]}
            recent = json.loads((folder / "achievement_pulse_recent_games.json").read_text(encoding="utf-8"))
            history = json.loads((folder / "achievement_pulse_history.json").read_text(encoding="utf-8"))
        except (OSError, ValueError, KeyError, TypeError):
            continue
        found = []
        for path in folder.glob("achievement_pulse_achievements_*.json"):
            try:
                appid = int(path.stem.rsplit("_", 1)[1])
                held = _payload(path)
                rows = (held.get("playerstats") or held).get("achievements") or []
            except (OSError, ValueError, KeyError, TypeError, AttributeError):
                continue
            when = [int(row.get("unlocktime") or 0) for row in rows if row.get("achieved")]
            game = owned.get(appid) or {}
            if when and max(when) and game.get("name") and not ADULTS_ONLY & set(game.get("content_descriptorids") or ()) and any(
                    find_cached_steam_app_artwork(cache_dir=folder / "assets", appid=appid, artwork_shape=shape)
                    for shape in ("portrait", "wide")):
                named = (folder / f"achievement_pulse_schema_{appid}.json").is_file()
                found.append({"appid": appid, "name": game["name"], "named": named, "part": len(when) / len(rows),
                              "last": max(when), "playtime": int(game.get("playtime_forever") or 0)})
        if not found:
            continue
        first = min(game["last"] for game in found)
        order = sorted(found, key=lambda game: (len(game["name"]) > TITLE_LETTERS, not game["named"],
                                                game["last"] == first, -game["part"]))
        dealt = []
        for part in range(parts):
            game = order[part % len(order)]
            before = max((other for other in found if other["last"] < game["last"]), key=lambda other: other["last"], default=None)
            shown = [game, *([before] if before else [])]
            rows = [{"appid": row["appid"], "name": row["name"], "playtime_forever": row["playtime"]} for row in shown]
            at = folder.relative_to(Path(data_root) / SHARED).as_posix()
            files = {
                f"{at}/achievement_pulse_recent_games.json":
                    {**recent, "payload": {"response": {"total_count": len(rows), "games": rows}}},
                f"{at}/achievement_pulse_history.json": {**history, "payload": {**history["payload"], "games": [
                    {**row, "last_seen_at": int(history["fetched_at"]), "latest_unlock_time": other["last"]}
                    for row, other in zip(rows, shown)]}}}
            dealt.append((files, {"selection_mode": "most_recent",
                                  **({} if game["named"] else {"show_latest": False, "show_latest_achievement_artwork": False})}))
        return dealt
    return []


def forgotten_games(data_root: Path, widgets: Mapping[str, Any], taken: list[set[int]]) -> list[tuple[str, dict]]:
    """The forgotten-games card's own draw, once for each slide, so that every slide tells of another game: (path under
    the shared folder, the profile state after that draw). ``taken``: per slide the games its other card shows.
    ``widgets``: the settings the card draws with. The copy's own state is left as it was. Empty without any."""
    from core.steam.abandonment_cache import load_abandonment_cache_snapshot
    from rendering.quick.widgets.abandonment_issues import AbandonmentIssuesPresentationConfig

    selection = AbandonmentIssuesPresentationConfig.from_widgets_mapping(widgets).runtime_config.selection
    for folder in _steam_folders(data_root):
        state = folder / "profile_state.json"
        if not state.is_file():
            continue
        before, dealt = state.read_bytes(), []
        try:
            for games in taken:
                for _again in range(4):
                    drawn = load_abandonment_cache_snapshot(profile_key=folder.name, selection=selection, root=folder,
                                                            force_rotation=True).resolved
                    if not drawn.ok or drawn.appid not in games:
                        break
                if not drawn.ok:
                    return []
                dealt.append((state.relative_to(Path(data_root) / SHARED).as_posix(), json.loads(state.read_text(encoding="utf-8"))))
        finally:
            state.write_bytes(before)
        return dealt
    return []


FRIENDS = "friend_pulse_player_summaries.json"


def friends_on_slides(data_root: Path, places: Sequence[int]) -> list[tuple[str, dict]]:
    """The operator's friends dealt to the slides, others on each: (path under the shared folder, record). ``places``: how
    many each slide's card shows at once.

    The card itself puts those who play or are online first. Where three or more are there, each slide after the first
    leaves out another one of them; those who are not on Steam take turns. Empty without any."""
    for folder in _steam_folders(data_root):
        try:
            record = json.loads((folder / FRIENDS).read_text(encoding="utf-8"))
            players = record["payload"]["players"]
        except (OSError, ValueError, KeyError, TypeError):
            continue
        players = [row for row in players if row.get("display_name")]
        there = [row for row in players if row.get("persona_state") or row.get("game_appid")]
        there.sort(key=lambda row: (not row.get("game_appid"), str(row["display_name"]).casefold()))
        gone = [row for row in players if row not in there]
        if not players:
            continue
        dealt, turn = [], 0
        for part, room in enumerate(places):
            left_out = (part - 1) % len(there) if part and len(there) > 2 else None
            here = [row for number, row in enumerate(there) if number != left_out][:max(1, room)]
            free = min(len(gone), max(0, room - len(here)))
            others = [gone[(turn + number) % len(gone)] for number in range(free)]
            turn += free
            dealt.append(((folder / FRIENDS).relative_to(Path(data_root) / SHARED).as_posix(),
                          {**record, "payload": {**record["payload"], "players": [*here, *others]}}))
        return dealt
    return []


def songs() -> list[dict]:
    """The authored songs: title, artist, album, length in seconds, how far in."""
    return json.loads(AUTHORED.read_text(encoding="utf-8"))["songs"]


def build_profile(appdata: Path, destination: Path, *, now: float | None = None, seed: int = 0) -> DataReport:
    """Make ``destination`` a data root like ``appdata`` (``SRPSS`` and ``SRPSS_Dashboard`` in it) out of allowed copies.

    ``destination`` may not exist yet and may not lie inside ``appdata``. ``seed`` varies how old each source's newest
    entry is."""
    appdata, destination = Path(appdata).resolve(), Path(destination).resolve()
    if destination.exists():
        raise ShowcaseDataError(f"the run's data folder exists already: {destination}")
    if destination.is_relative_to(appdata):
        raise ShowcaseDataError("the run's data folder may not lie inside the profile it copies")
    if not (appdata / "SRPSS_Dashboard").is_dir():
        raise ShowcaseDataError(f"no SRPSS_Dashboard profile in {appdata}")
    now = time.time() if now is None else float(now)
    report = DataReport()
    for folder in profile_copy.PROFILE_FOLDERS.values():
        if (appdata / folder).is_dir():
            profile_copy.copy_profile_files(appdata / folder, destination / folder)
    source, target = appdata / SHARED, destination / SHARED
    target.mkdir(parents=True, exist_ok=True)
    for path in _files(source):
        relative = path.relative_to(source).as_posix()
        if not allowed(relative):
            continue
        if path.suffix.lower() == ".json":
            _copy_record(path, target / relative, relative, now, seed, source, report)
            continue
        (target / relative).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(path, target / relative)
        report.copied += 1
    for folder in sorted((target / "steam/cache").glob("profile_*")):
        _draw_only_presentable_games(folder, now)
    mail = target / "cache" / "gmail_cache.json"
    mail.parent.mkdir(parents=True, exist_ok=True)
    mail.write_text(json.dumps(invented_mail(now)), encoding="utf-8")
    return report


def _files(folder: Path) -> list[Path]:
    """Real files below the allowed folders (``cache`` and ``steam/cache``); a link is not followed."""
    return sorted(path for top in ("cache", "steam/cache") if (folder / top).is_dir()
                  for path in (folder / top).rglob("*") if path.is_file() and not path.is_symlink())


def _copy_record(path: Path, target: Path, relative: str, now: float, seed: int, source: Path,
                 report: DataReport) -> None:
    text = path.read_text(encoding="utf-8")
    if holds_a_key(text):
        report.refused.append(relative)
        return
    try:
        record = json.loads(text)
    except ValueError:                                    # the running app was writing it, or it is damaged
        report.unreadable.append(relative)
        return
    newest = random.Random(f"{seed}:{relative}").uniform(4.0, 38.0) * 60.0
    if isinstance(record, dict):
        if relative.startswith("cache/feeds/"):
            pictures = {picture.name for picture in (source / "cache/feeds/artwork").glob("*.png")}
            fresh_feed(record, now, newest, pictures)
        elif relative.startswith("cache/reddit/"):
            fresh_reddit(record, now, newest)
        elif relative.startswith("steam/"):
            fresh_steam(record, now)
        else:
            _fresh_weather(record, now)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(record, ensure_ascii=False), encoding="utf-8")
    report.copied += 1


def _draw_only_presentable_games(folder: Path, now: float) -> None:
    """Mark every other owned game of the copied profile as shown just now: the forgotten-games card passes it over.

    The run cannot fetch a cover, so a game without one would leave a hole in the card."""
    from core.steam.abandonment_cache import ABANDONMENT_COOLDOWN_PREFIX, ABANDONMENT_ROTATION_STATE_KEY
    from core.steam.assets import find_cached_steam_app_artwork
    from core.steam.profile_state import read_profile_state, write_profile_state

    def presentable(game: Mapping[str, Any]) -> bool:
        return not ADULTS_ONLY & set(game.get("content_descriptorids") or ()) and any(
            find_cached_steam_app_artwork(cache_dir=folder / "assets", appid=game["appid"], artwork_shape=shape)
            for shape in ("portrait", "wide"))

    try:
        owned = json.loads((folder / "achievement_pulse_owned_games.json").read_text(encoding="utf-8"))
        games = [game for game in owned["payload"]["response"]["games"] if game.get("appid")]
    except (OSError, ValueError, KeyError, TypeError):    # no Steam account in this profile
        return
    good = {int(game["appid"]) for game in games if presentable(game)}
    if not good:
        return
    state = read_profile_state(folder / "profile_state.json")
    rotations = dict(state.rotations)
    if (rotations.get(ABANDONMENT_ROTATION_STATE_KEY) or {}).get("appid") not in good:
        rotations.pop(ABANDONMENT_ROTATION_STATE_KEY, None)
    cooldowns = {f"{ABANDONMENT_COOLDOWN_PREFIX}{int(game['appid'])}": now for game in games
                 if int(game["appid"]) not in good}
    write_profile_state(folder / "profile_state.json", replace(state, rotations=rotations, cooldowns=cooldowns))


def _fresh_weather(record: dict, now: float) -> None:
    _touch_fetch_times(record, now - 60.0)
    if "timestamp" in record:
        record["timestamp"] = datetime.fromtimestamp(now - 60.0).isoformat()


def steam_identity(data_root: Path) -> str | None:
    """The Steam profile whose cached records the copy holds, read from them: no credential file is opened.

    The app names a profile's cache folder after a hash of its id; the id is in the cached records themselves."""
    from core.steam.credentials import derive_profile_cache_key

    found = re.compile(r'"steam_?id"\s*:\s*"(\d{17})"', re.IGNORECASE)
    for folder in sorted((Path(data_root) / SHARED / "steam/cache").glob("profile_*")):
        candidates: dict[str, None] = {}
        for path in sorted(folder.glob("*.json")):
            candidates.update(dict.fromkeys(found.findall(path.read_text(encoding="utf-8"))))
        for candidate in candidates:
            if derive_profile_cache_key(candidate) == folder.name:
                return candidate
    return None
