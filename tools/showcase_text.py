"""What a showcase's cards may say on a public page, and which slide says what.

The cards show the operator's real feeds, but not every feed belongs in a release picture. By default only gaming, tech and
anime news and a few subreddits (``FIT_NEWS``, ``FIT_SUBREDDITS``) are used; other news, the operator's own feed addresses
and other subreddits are left out until their key is named in ``also`` (a tick on the Showcase page). Of what is used,
``unfit`` drops single headlines: politics, violence, sex, offers, spam, other languages, and lines that are only an
address or a site's name. Give-aways, deals, polls and adverts (``lesser``) are used only where a card would stay empty.

``Stock`` reads the headlines there are: the run's copy of the app's caches and, where newer, what the tool's own "Fetch
fresh headlines" brought (``tools/showcase_headlines.py``). ``Dealer`` fills the cards of every slide: a card is full first,
at least ``showcase_data.FULL`` of the rows that fit. It takes the headlines no slide has yet, then those that stood at least
two slides away (``showcase_data.Turns``), and never one twice on a slide: nobody reads a line again at three seconds a
slide, everybody sees an empty card. A place whose card has nothing fit shows one publisher's headlines instead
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
#: Below this share of the rows that fit a card looks empty: only up to it do adverts help out.
LOOKS_EMPTY = 2 / 3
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
    r"|\bsale (?:is|has|goes|begins|starts|ends)\b[^.!?]{0,24}\b(?:now|live|here|started|begun|soon|today|tomorrow|tonight|week(?:end)?)\b"
    r"|\bfree\b(?!-to-play)[^.!?]{0,40}\bweekend\b|\bfree (?:play days|trials?)\b|\bweekend\b[^.!?]{0,20}\bfor free\b"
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


def _tiles(rect: Sequence[float]) -> tuple[int, int]:
    """The columns and rows of a feed card's grid in ``rect`` (``FeedPresentation.qml``)."""
    width, height = rect[2] * LOGICAL[0], rect[3] * LOGICAL[1]
    return min(4, max(1, int((width - 10) // 246))), max(1, int((height - 72) // 158))


def fitting_rows(card: str, rect: Sequence[float], view: str = "list") -> int:
    """How many rows ``card`` shows in ``rect``: 0..1 of the display, a card made smaller by hand as large as it was (its
    rows shrink with it). The rules are ``RedditPresentation.qml``'s and ``FeedPresentation.qml``'s."""
    height = rect[3] * LOGICAL[1]
    if card in REDDIT_CARDS:
        return max(1, int((height - 56) // 32))
    if view == "grid":
        columns, rows = _tiles(rect)
        return columns * rows
    return max(1, int((height - (96 if card in CUSTOM_CARDS else 75)) // 53))


def games_shown(rect: Sequence[float]) -> int:
    """How many followed games their card shows in ``rect``: the card's own rule."""
    from widgets.steam_followed_layout import followed_news_layout

    return followed_news_layout(rect[2] * LOGICAL[0], rect[3] * LOGICAL[1], 8).visible_count


def friends_shown(rect: Sequence[float]) -> int:
    """How many friends Friend Pulse shows at once in ``rect``."""
    width, height = rect[2] * LOGICAL[0], rect[3] * LOGICAL[1]
    return int(width // 100) * max(1, int((height - 60) // 110))


def view_for(rect: Sequence[float], view: str) -> str:
    """The view a feed card is given: a grid only where two of its pictures fit; else it would tell a single story."""
    columns, rows = _tiles(rect)
    return "list" if view == "grid" and columns * rows < 2 else view


# -- what there is -----------------------------------------------------------------------------------------------------

@dataclass
class Pool:
    """One source's fit headlines."""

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

def _name(pool: Pool, row: Mapping[str, Any]) -> tuple[str, str]:
    return pool.key, str(row.get("item_id") or row.get("title"))


class Dealer:
    """Gives each of a show's ``slides`` its share, in any order."""

    def __init__(self, stock: Stock, *, slides: int = 1, now: float, seed: int = 0) -> None:
        self.stock, self.now, self.rng = stock, float(now), random.Random(seed)
        self.turns = showcase_data.Turns(slides)

    def deal(self, slide: int, cards: Mapping[str, tuple[Sequence[float], str]]) -> Share:
        """``cards``: the feed and Reddit cards of slide number ``slide`` with their place and view. What cannot be filled is
        missing in the result's ``cards``."""
        from core.feeds.news import NEWS_CATEGORIES

        share, used, self._slide = Share(), set(), slide
        cards = {card: (rect, view_for(rect, view)) for card, (rect, view) in cards.items()}
        fits = {card: fitting_rows(card, rect, view) for card, (rect, view) in cards.items()}
        for card in (card for card in cards if card in REDDIT_CARDS):
            self._reddit(share, card, fits[card], used)
        news = {category.widget_id: category.category for category in NEWS_CATEGORIES}
        wanted = {news[card]: fits[card] for card in cards if card in news}
        # One publisher has to fill a card alone: the tallest card chooses first.
        for card in sorted((card for card in cards if card in CUSTOM_CARDS), key=lambda card: -fits[card]):
            self._publisher(share, card, fits[card], view_for(cards[card][0], "grid"), used, wanted)
        for card in (card for card in cards if card in news):
            self._news(share, card, news[card], fits[card], cards[card][1], used)
        return share

    def _rows(self, pools: Sequence[Pool], fits: int, *, pictured: bool = False) -> list[tuple[Pool, dict]]:
        """The rows of ``pools`` that go on a card with ``fits`` places, and one to spare; round and round the pools.

        Rows a slide beside this one has only as many as make it look full, the lesser ones only as many as keep it from
        looking empty. ``pictured``: a tile without a picture looks empty, so rows with one come first."""
        found: list[tuple[Pool, dict]] = []

        def add(rows: list[tuple[Pool, dict]], until: int) -> None:
            left = list(rows)
            while left and len(found) < until:
                dealt = [pool.key for pool, _row in found]
                best = min(left, key=lambda entry: (pictured and entry[1].get("item_id") not in entry[0].pictures,
                                                    self.turns.times(_name(*entry)), dealt.count(entry[0].key)))
                left.remove(best)
                found.append(best)

        def split(rows: str) -> tuple[list, list]:
            named = {_name(pool, row): (pool, row) for pool in pools for row in getattr(pool, rows)}
            away, beside = self.turns.free(named, self._slide)
            return [named[name] for name in away], [named[name] for name in beside]

        away, beside = split("rows")
        add(away, fits + 1)
        add(beside, max(FEWEST, showcase_data.enough(fits)))
        for rows in split("lesser"):
            add(rows, max(FEWEST, round(LOOKS_EMPTY * fits)))
        return found

    def _take(self, rows: Iterable[tuple[Pool, dict]]) -> None:
        self.turns.take([_name(pool, row) for pool, row in rows], self._slide)

    def _free(self, used: set[str], category: str = "") -> list[Pool]:
        return [pool for pool in self.stock.pools if pool.category != "reddit" and pool.key not in used
                and category in ("", pool.category)]

    def _publisher(self, share: Share, card: str, fits: int, widest: str, used: set[str], wanted: dict[str, int]) -> None:
        """One publisher's headlines: one that fills the card, of a subject the slide does not show yet, if there is one.
        ``wanted``: the rows a card of news about a subject still needs; its publishers are left enough for it."""
        from core.feeds.config import CustomFeedConfig

        full = showcase_data.enough(fits)
        found = [(pool, rows) for pool in self._free(used) if len(rows := self._rows([pool], fits)) >= min(FEWEST, fits)]

        def spared(pool: Pool) -> bool:
            others = [other for other in self._free(used, pool.category) if other is not pool]
            return pool.category not in wanted or len(self._rows(others, wanted[pool.category])) >= min(
                FEWEST, wanted[pool.category])

        def cost(entry: tuple[Pool, list]) -> tuple:
            pool, rows = entry
            others = [other for other in self._free(used, pool.category) if other is not pool]
            leaves = pool.category not in wanted or len(self._rows(others, wanted[pool.category])) >= showcase_data.enough(
                wanted[pool.category])
            return (pool.category != "custom", -min(full, len(rows)), not leaves, sum(row[1] in pool.lesser for row in rows),
                    pool.category in wanted,
                    sum(self.turns.times(_name(*row)) for row in rows), len(pool.rows))

        found = [entry for entry in found if spared(entry[0])]
        if not found:
            return
        pool, taken = min(found, key=cost)
        used.add(pool.key)
        wanted.setdefault(pool.category, 0)
        self._take(taken)
        rows = [row for _pool, row in taken]
        pictured = sum(row.get("item_id") in pool.pictures for row in rows)
        settings = {"name": pool.name, "feed_url": pool.url, "show_images": True,
                    "view_mode": widest if pictured == len(rows) else "list"}
        spec = CustomFeedConfig.from_mapping(card, settings).source_spec()
        share.cards[card] = settings
        self._write_feed(share, pool, rows, spec)

    def _news(self, share: Share, card: str, category: str, fits: int, view: str, used: set[str]) -> None:
        from core.feeds.news import NEWS_PROVIDERS

        taken = self._rows(self._free(used, category), fits, pictured=view == "grid")
        if len(taken) < min(FEWEST, fits):
            return
        self._take(taken)
        dealt: dict[str, list[dict]] = {}
        for pool, row in taken:
            dealt.setdefault(pool.key, []).append(row)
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

    def _reddit(self, share: Share, card: str, fits: int, used: set[str]) -> None:
        found = [taken for pool in self.stock.pools if pool.category == "reddit" and pool.key not in used
                 and len(taken := self._rows([pool], fits)) >= min(FEWEST, fits)]
        if not found:
            return
        taken = max(found, key=len)
        self._take(taken)
        pool = taken[0][0]
        used.add(pool.key)
        rows = [copy.deepcopy(row) for _pool, row in taken]
        record = {**{key: value for key, value in pool.record.items() if key != "posts"}, "posts": rows}
        showcase_data.fresh_reddit(record, self.now, self.rng.uniform(4.0, 38.0) * 60.0)
        share.cards[card] = {"subreddit": pool.name}
        share.files[f"cache/reddit/{card}__{pool.name}_posts.json"] = record
        share.titles += [row["title"] for row in rows]
