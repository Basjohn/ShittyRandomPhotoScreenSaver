"""What a showcase's cards may say on a public page, and which slide says what.

The cards show the operator's real feeds, but not every feed belongs in a release picture. By default only gaming, tech and
anime news and a few subreddits (``FIT_NEWS``, ``FIT_SUBREDDITS``) are used; other news, the operator's own feed addresses
and other subreddits are left out until their key is named in ``also`` (a tick on the Showcase page). Of what is used,
``unfit`` drops single headlines: politics, violence, sex, offers, spam, other languages, and lines that are only an
address or a site's name. Give-aways, deals, polls and adverts (``lesser``) are used only while there is too little else.

``Stock`` reads the headlines there are: the run's copy of the app's caches and, where newer, what the tool's own "Fetch
fresh headlines" brought (``tools/showcase_headlines.py``). ``Dealer`` gives every card of every slide rows of its own, so
no headline stands on two slides of one show. A place whose card has nothing fit shows one publisher's headlines instead
(a custom feed card with that publisher's address and name). ``Share`` is one slide's part: the cache files as the app
reads them and the settings of its cards. Nothing here opens a network connection or writes to a source.
"""
from __future__ import annotations

import copy
import json
import random
import re
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Collection, Iterable, Mapping, Sequence
from urllib.parse import urlsplit

from tools import showcase_data

FIT_NEWS = ("gaming", "tech", "anime")
FIT_SUBREDDITS = frozenset({
    "games", "gaming", "pcgaming", "truegaming", "patientgamers", "indiegaming", "retrogaming", "nintendo", "nintendoswitch",
    "ps5", "playstation", "xbox", "steam", "steamdeck", "anime", "manga", "technology", "tech", "gadgets", "hardware",
    "buildapc", "space", "science", "music", "movies", "books", "wallpapers"})
#: Fewer rows than this make a card look broken: the place goes to another source.
FEWEST = 3
CUSTOM_CARDS = tuple(f"feeds_custom_{number}" for number in range(1, 5))
REDDIT_CARDS = ("reddit", "reddit2")
#: The display in the units a card's size is laid out in (3840 x 2160 at 150 %).
LOGICAL = (2560, 1440)

_ADDRESS = re.compile(r"^\W*(?:https?://|www\.)\S+\W*$"
                      r"|^\W*[\w-]+(?:\.[\w-]+)*\.(?:com|net|org|io|gg|tv|co|app|dev|xyz|me|info|site|online)(?:/\S*)?\W*$",
                      re.IGNORECASE)
_PARTS = re.compile(r"\s+[|–—·-]\s+|\s*[|:]\s+")
#: Names that hold a word the rules below would take for bad news.
_NAMES = re.compile(r"red dead(?: redemption)?|dead (?:space|cells|island|rising|or alive|by daylight)|left 4 dead|evil dead"
                    r"|walking dead|death (?:stranding|note|parade|howl)|killer (?:instinct|7)|killing floor|kill la kill"
                    r"|assassin'?s creed|suicide squad|war thunder|god of war|war(?:craft|hammer|frame)|gears of war",
                    re.IGNORECASE)
_UNFIT = tuple((why, re.compile(rf"(?<!\w)(?:{words})(?!\w)", re.IGNORECASE)) for why, words in (
    ("politics", r"trump\w*|biden|president|congress|senat\w+|parliament|election\w*|republicans?|democrats?|maga|gaza"
                 r"|israel\w*|palestin\w+|ukrain\w+|russia\w*|putin|iran\w*|immigra\w+|abortion|nazis?|hitler|transgender|anti-trans"
                 r"|woke|racis\w+|politic\w*|protest\w*|tariffs?|governments?|supreme court|ceasefire|military|far[ -]right"
                 r"|prime minister|war"),
    ("violence", r"dead|deaths?|deadly|die[sd]?|kill\w*|murder\w*|suicid\w+|rap(?:e[sd]?|ist)|assault\w*|abus\w+"
                 r"|terror(?:is\w+)?|massacre|overdose|victims?|funeral|cancer|harass\w*|predators?|child safety|shootings?|stabb\w+|tortur\w+"
                 r"|threats?|arrest\w*|prison"),
    ("sex", r"sex\w*|porn\w*|nud(?:es?|ity)|nsfw|onlyfans|hentai|erotic\w*|lewd|naked"),
    ("an offer", r"\d+\s?% off|(?:up to |over )?\$\d[\d,.]* off|half off|off now|discount\w*|sweepstakes|coupons?|promo codes?"
                 r"|giveaways?|(?:drops?|falls?|down) to \$?\d+|deals? (?:of|on)|(?:best|daily|weekly) deals?|lowest price"
                 r"|save (?:up to|over|\$?\d+)|black friday|cyber monday|boxing day|prime day|swag|donate|for \$\d+"),
    ("spam", r"mod (?:method|apk|menu)|(?:easiest )?method (?:that works|for)|free (?:zems|gems|coins|robux|v-?bucks|diamonds)"
             r"|hack(?:ed)? apk|unlimited (?:money|coins|gems)"),
    ("language", r"f+u+c+k\w*|shit\w*|bitch\w*|asshole\w*|cunt\w*"),
))
#: Not wrong on a public page, but it would look like an advert there: used only while there is too little else.
_LESSER = re.compile(
    r"\bwin (?:an?|one|free|this|your|hardware|prizes?|\$)\b|\b(?:chance|enter) to win\b|\benter (?:for|our|the) |\bcharity (?:drive|stream|bundle)"
    r"|\bpolls?\b|\bvote (?:for|now|in|on)\b|\bcast your vote|\btell us\b|\bwhat(?:'s| is| are) your\b|\breaders?'? choice"
    r"|\bsign up\b|\bpre-?orders?\b|\bfree(?:bies?\b| to (?:keep|claim)| (?:this|with|on|for|right) )|\bon sale\b"
    r"|\b(?:steam|winter|summer|autumn|spring|holiday|christmas|flash|big|publisher) sales?\b|\bbundles?\b|\bdeals\b|\bdeal of the\b|\bbest deal\b|\bbargains?\b"
    r"|\bcheap(?:er|est)?\b|\bin stock\b|\bwhere to buy\b|\b(?:to buy|you can buy|worth buying)\b|\bbuy(?:ing|er'?s) guide|\bgift (?:guide|ideas?|cards?)"
    r"|\bsponsored\b|\bsubscribe\b|\bmerch(?:andise)?\b|\bredeem\b|\bcodes? for\b|\bnewsletter\b", re.IGNORECASE)
_FOREIGN = re.compile(r"\b(?:que|un|una|el|los|las|del|por|para|se|mi|me|con|pero|der|das|und|ist|nicht|ein|eine|le|les|des|est"
                      r"|je|une|pour|avec|il|che|di|per|uma|n[aã]o|em)\b", re.IGNORECASE)


def unfit(title: str, address: str = "", names: Iterable[str] = ()) -> str:
    """Why this headline may not stand on a public page; "" when it may."""
    title = str(title or "").strip()
    if _ADDRESS.match(title):
        return "only an address"
    words = re.findall(r"[^\W_][\w'’]*", title)
    parts = [part for part in _PARTS.split(title) if part.strip()]
    label = _letters((urlsplit(address).hostname or "").removeprefix("www.").rsplit(".", 1)[0])
    known = {_letters(name) for name in names} | ({label} if label else set())
    if _letters(title) in known or (len(parts) > 1 and len(words) <= 4 and "|" in title) or (
            len(words) <= 5 and any(_letters(part) in known for part in parts)):
        return "a site's name"
    if len(words) < 3:
        return "no headline"
    foreign = [mark for mark in title if mark.isalpha() and ord(mark) > 0x24F]
    if len(foreign) > 3 or len(_FOREIGN.findall(title)) >= 3:
        return "another language"
    plain = _NAMES.sub(" ", title.replace("’", "'"))
    return next((why for why, rule in _UNFIT if rule.search(plain)), "")


def lesser(title: str) -> bool:
    """Whether a headline that may stand there reads like an advert, a give-away or a poll."""
    return bool(_LESSER.search(str(title or "").replace("’", "'")))


def _letters(text: str) -> str:
    folded = unicodedata.normalize("NFKD", str(text)).casefold()
    return "".join(mark for mark in folded if mark.isalnum())


def fitting_rows(card: str, rect: Sequence[float], view: str = "list") -> int:
    """About how many rows ``card`` shows in ``rect`` (0..1 of the display)."""
    width, height = rect[2] * LOGICAL[0], rect[3] * LOGICAL[1]
    if card in REDDIT_CARDS:
        return max(FEWEST, round((height - 50) / 26))
    if view == "grid":
        return max(FEWEST, max(1, int(width // 250)) * max(1, round((height - 60) / 230)))
    return max(FEWEST, round((height - 70) / 50))


def friends_shown(rect: Sequence[float]) -> int:
    """How many friends Friend Pulse shows at once in ``rect``."""
    width, height = rect[2] * LOGICAL[0], rect[3] * LOGICAL[1]
    return int(width // 100) * max(1, int((height - 60) // 110))


def view_for(rect: Sequence[float], view: str) -> str:
    """The view a feed card is given: a grid only where two of its pictures fit; else it would tell a single story."""
    width, height = rect[2] * LOGICAL[0], rect[3] * LOGICAL[1]
    return "list" if view == "grid" and int(width // 250) * int((height - 60) // 200) < 2 else view


# -- what there is -----------------------------------------------------------------------------------------------------

@dataclass
class Pool:
    """One source's fit headlines that no slide has yet."""

    key: str                                  # a news provider's id, ``custom:<address>`` or ``reddit:<name>``
    name: str
    category: str                             # a news category, ``custom`` or ``reddit``
    url: str
    record: dict
    rows: list[dict]
    pictures: dict[str, Path] = field(default_factory=dict)          # item id: its picture's file
    lesser: list[dict] = field(default_factory=list)                 # what is used only while there is too little else

    def __post_init__(self) -> None:
        self.lesser += [row for row in self.rows if lesser(row.get("title"))]
        self.rows = [row for row in self.rows if not lesser(row.get("title"))]


@dataclass
class Share:
    """One slide's texts."""

    files: dict[str, Any] = field(default_factory=dict)              # path under the shared data folder: its JSON
    cards: dict[str, dict] = field(default_factory=dict)             # card: settings it needs for them
    pictures: list[Path] = field(default_factory=list)
    titles: list[str] = field(default_factory=list)


class Stock:
    """The fit headlines in ``caches`` (folders like the app's ``SRPSS/cache``); of one source the newest record counts."""

    def __init__(self, caches: Sequence[Path], widgets: Mapping[str, Any], also: Collection[str] = ()) -> None:
        self.caches = [Path(folder) for folder in caches if folder is not None]
        self.also = set(also)
        #: Everything that is there but not used by default: (key, how the page calls it).
        self.left_out: dict[str, str] = {}
        self.dropped: dict[str, int] = {}
        self._seen: set[str] = set()
        self.pools: list[Pool] = []
        self._read_news()
        self._read_custom(widgets)
        self._read_reddit()

    def _record(self, relative: str) -> tuple[dict, Path] | None:
        found = []
        for cache in self.caches:
            path = cache / relative
            if not showcase_data.allowed(f"cache/{relative}"):
                continue
            try:
                text = path.read_text(encoding="utf-8")
                record = json.loads(text)
            except (OSError, ValueError):
                continue
            if not showcase_data.holds_a_key(text):
                fetched = float((record.get("snapshot") or {}).get("fetched_at") or path.stat().st_mtime)
                found.append((fetched, record, cache))
        if not found:
            return None
        _fetched, record, cache = max(found, key=lambda entry: entry[0])
        return record, cache

    def _wanted(self, key: str, label: str, fit: bool) -> bool:
        if not fit:
            self.left_out[key] = label
        return fit or key in self.also

    def _read_news(self) -> None:
        from core.feeds.cache import feed_cache_path
        from core.feeds.news import NEWS_CATEGORIES, news_providers_for

        for category in NEWS_CATEGORIES:
            for provider in news_providers_for(category.widget_id):
                file = feed_cache_path(Path("feeds"), provider.source_spec().cache_key).as_posix()
                held = self._record(file)
                if held is None or not self._wanted(category.widget_id, category.label, category.category in FIT_NEWS):
                    continue
                self._add_feed(provider.provider_id, provider.display_name, category.category, provider.url, *held)

    def _read_custom(self, widgets: Mapping[str, Any]) -> None:
        from core.feeds.cache import feed_cache_path
        from core.feeds.config import CustomFeedConfig

        for card in CUSTOM_CARDS:
            config = CustomFeedConfig.from_mapping(card, widgets.get(card))
            if not config.configured:
                continue
            spec = config.source_spec()
            held = self._record(feed_cache_path(Path("feeds"), spec.cache_key).as_posix())
            key = f"custom:{config.feed_url}"
            if held is not None and not any(pool.key == key for pool in self.pools) and self._wanted(
                    key, f"{config.name} (own feed)", False):
                self._add_feed(key, config.name, "custom", config.feed_url, *held)

    def _add_feed(self, key: str, name: str, category: str, url: str, record: dict, cache: Path) -> None:
        items = ((record.get("snapshot") or {}).get("document") or {}).get("items") or []
        bound = {str(item): cache / "feeds" / "artwork" / str(file)
                 for item, file in (record.get("artwork_files_by_item") or []) if isinstance(file, str)}
        pictures = {item: file for item, file in bound.items() if file.is_file()}
        rows = [row for row in items if self._admit(row.get("title"), row.get("action_url"), (name,))]
        rows.sort(key=lambda row: row.get("item_id") not in pictures)
        self.pools.append(Pool(key, name, category, url, record, rows, pictures))

    def _read_reddit(self) -> None:
        found: dict[str, tuple[dict, float]] = {}
        for cache in self.caches:
            for path in sorted((cache / "reddit").glob("*__*_posts.json")):
                name = path.stem.split("__", 1)[1].removesuffix("_posts")
                held = self._record(f"reddit/{path.name}")
                if held is not None and (name not in found or path.stat().st_mtime > found[name][1]):
                    found[name] = held[0], path.stat().st_mtime
        for name, (record, _time) in found.items():
            if not self._wanted(f"reddit:{name}", f"r/{name}", name.casefold() in FIT_SUBREDDITS):
                continue
            posts = sorted(record.get("posts") or [], key=lambda row: float(row.get("score") or 0) < 2)
            rows = [row for row in posts if self._admit(row.get("title"), "", ())]
            self.pools.append(Pool(f"reddit:{name}", name, "reddit", "", record, rows))

    def _admit(self, title: Any, address: Any, names: Iterable[str]) -> bool:
        why = unfit(str(title or ""), str(address or ""), names)
        same = {_letters(title)} | ({str(address).split("?", 1)[0]} if address else set())
        if not why and same & self._seen:
            why = "twice"
        if why:
            self.dropped[why] = self.dropped.get(why, 0) + 1
            return False
        self._seen |= same
        return True

    def cards(self) -> set[str]:
        """The cards that can be filled with what is left. As many custom cards as publishers can be spared for."""
        from core.feeds.news import NEWS_CATEGORIES

        feeds = [pool for pool in self.pools if pool.category != "reddit" and len(pool.rows) >= FEWEST]
        shown = {pool.category for pool in feeds} - {"custom"}
        found = {"gmail", *(category.widget_id for category in NEWS_CATEGORIES if category.category in shown)}
        found.update(CUSTOM_CARDS[:max(0, len(feeds) - len(shown))])
        found.update(REDDIT_CARDS[:sum(pool.category == "reddit" and len(pool.rows) >= FEWEST for pool in self.pools)])
        return found


# -- who says what -----------------------------------------------------------------------------------------------------

class Dealer:
    """Gives each slide its share. ``demand`` is the feed rows the whole show would like: when the stock holds fewer,
    every feed card gets fewer, so the last slides are not the empty ones."""

    def __init__(self, stock: Stock, *, demand: int = 0, now: float, seed: int = 0) -> None:
        self.stock, self.now, self.rng = stock, float(now), random.Random(seed)
        supply = sum(len(pool.rows) for pool in stock.pools if pool.category != "reddit")
        self.part = min(1.0, supply / demand) if demand else 1.0

    def deal(self, cards: Mapping[str, tuple[Sequence[float], str]]) -> Share:
        """``cards``: the slide's feed and Reddit cards with their place and view. What cannot be filled is missing in
        the result's ``cards``."""
        from core.feeds.news import NEWS_CATEGORIES

        share, used = Share(), set()
        cards = {card: (rect, view_for(rect, view)) for card, (rect, view) in cards.items()}
        for card in (card for card in cards if card in REDDIT_CARDS):
            self._reddit(share, card, fitting_rows(card, cards[card][0]) + 1, used)
        feeds = {card: max(FEWEST, round((fitting_rows(card, rect, view) + 1) * self.part))
                 for card, (rect, view) in cards.items() if card.startswith("feeds_")}
        news = {category.widget_id: category.category for category in NEWS_CATEGORIES}
        there = {news[card] for card in feeds if card in news}
        for card in (card for card in feeds if card not in news):
            self._publisher(share, card, feeds[card], view_for(cards[card][0], "grid"), used, there)
        for card in (card for card in feeds if card in news):
            self._news(share, card, news[card], feeds[card], cards[card][1], used)
        return share

    def _free(self, used: set[str], *categories: str) -> list[Pool]:
        found = [pool for pool in self.stock.pools if pool.category != "reddit" and pool.key not in used and pool.rows
                 and (not categories or pool.category in categories)]
        return sorted(found, key=lambda pool: -len(pool.rows))

    def _promote(self) -> bool:
        """A card would stay empty: what reads like an advert may stand there after all. False when there is none."""
        waiting = [pool for pool in self.stock.pools if pool.lesser]
        for pool in waiting:
            pool.rows, pool.lesser = pool.rows + pool.lesser, []
        return bool(waiting)

    def _take(self, pool: Pool, count: int) -> list[dict]:
        rows, pool.rows = pool.rows[:count], pool.rows[count:]
        return rows

    def _publisher(self, share: Share, card: str, count: int, widest: str, used: set[str], there: set[str]) -> None:
        """One publisher's headlines: of a subject the slide does not show yet, if there is one."""
        from core.feeds.config import CustomFeedConfig

        free = [pool for pool in self._free(used) if len(pool.rows) >= FEWEST and (
            pool.category not in there or len(self._free(used, pool.category)) > 1)]
        if not free:
            if self._promote():
                self._publisher(share, card, count, widest, used, there)
            return
        pool = min(free, key=lambda pool: (pool.category != "custom", pool.category in there, -min(count, len(pool.rows))))
        used.add(pool.key)
        there.add(pool.category)
        rows = self._take(pool, count)
        pictured = sum(row.get("item_id") in pool.pictures for row in rows)
        settings = {"name": pool.name, "feed_url": pool.url, "show_images": True,
                    "view_mode": widest if pictured == len(rows) else "list"}
        spec = CustomFeedConfig.from_mapping(card, settings).source_spec()
        share.cards[card] = settings
        self._write_feed(share, pool, rows, spec)

    def _news(self, share: Share, card: str, category: str, count: int, view: str, used: set[str]) -> None:
        from core.feeds.news import NEWS_PROVIDERS

        dealt: dict[str, list[dict]] = {}
        pools = self._free(used, category)
        while pools and sum(map(len, dealt.values())) < count:         # round and round the publishers
            for pool in pools:
                if sum(map(len, dealt.values())) < count:
                    dealt.setdefault(pool.key, []).extend(self._take(pool, 1))
            pools = [pool for pool in pools if pool.rows]
        if sum(map(len, dealt.values())) < FEWEST:
            for pool in self.stock.pools:                              # nothing is lost to the other cards
                pool.rows = dealt.get(pool.key, []) + pool.rows
            if self._promote():
                self._news(share, card, category, count, view, used)
            return
        used.update(dealt)
        share.cards[card] = {"providers": list(dealt), "view_mode": view}
        specs = {provider.provider_id: provider.source_spec() for provider in NEWS_PROVIDERS if provider.provider_id in dealt}
        by_key = {pool.key: pool for pool in self.stock.pools}
        for key, rows in dealt.items():
            self._write_feed(share, by_key[key], rows, specs[key])

    def _write_feed(self, share: Share, pool: Pool, rows: list[dict], spec) -> None:
        from core.feeds.cache import feed_cache_path
        from core.feeds.normalization import endpoint_fingerprint

        record = {**copy.deepcopy({key: value for key, value in pool.record.items() if key != "snapshot"}),
                  "snapshot": copy.deepcopy(pool.record["snapshot"])}
        record["snapshot"]["document"]["items"] = copy.deepcopy(rows)
        if record.get("source_id") != spec.source_id:
            record.update(source_id=spec.source_id, resolved_url="")
        record["endpoint_fingerprint"] = endpoint_fingerprint(spec.url)
        ids = {row["item_id"] for row in rows}
        record["artwork_files_by_item"] = [[item, file.name] for item, file in pool.pictures.items() if item in ids]
        files = [file for item, file in pool.pictures.items() if item in ids]
        showcase_data.fresh_feed(record, self.now, self.rng.uniform(4.0, 38.0) * 60.0, {file.name for file in files})
        share.files[feed_cache_path(Path("cache/feeds"), spec.cache_key).as_posix()] = record
        share.pictures += files
        share.titles += [row["title"] for row in rows]

    def _reddit(self, share: Share, card: str, count: int, used: set[str]) -> None:
        pools = [pool for pool in self.stock.pools
                 if pool.category == "reddit" and pool.key not in used and len(pool.rows) >= FEWEST]
        if not pools:
            if self._promote():
                self._reddit(share, card, count, used)
            return
        pool = max(pools, key=lambda pool: len(pool.rows))
        used.add(pool.key)
        rows = copy.deepcopy(self._take(pool, count))
        record = {**{key: value for key, value in pool.record.items() if key != "posts"}, "posts": rows}
        showcase_data.fresh_reddit(record, self.now, self.rng.uniform(4.0, 38.0) * 60.0)
        share.cards[card] = {"subreddit": pool.name}
        share.files[f"cache/reddit/{card}__{pool.name}_posts.json"] = record
        share.titles += [row["title"] for row in rows]
