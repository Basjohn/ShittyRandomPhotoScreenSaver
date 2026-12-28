"""What a showcase's cards may say and which slide says what (``tools/showcase_text.py``, ``tools/showcase_headlines.py``).

Feeds and posts are the test's own; nothing reaches the network (the fetch runs on a stand-in transport)."""
from __future__ import annotations

import io
import json
import time
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace

import pytest

from core.feeds.cache import FeedCacheStore, feed_cache_path
from core.feeds.news import NEWS_CATEGORIES, NEWS_PROVIDERS
from core.feeds.normalization import endpoint_fingerprint
from core.feeds.transport import FeedHttpResponse
from tools import showcase_core, showcase_data, showcase_headlines, showcase_session, showcase_text

NOW = 1_800_000_000.0
FULL = (0.0, 0.6, 0.3, 0.4)


@pytest.mark.parametrize("title", [
    "Https://leakfactory.com/hinxy/", "www.example.com", "leakfactory.com", "Hinxy | Leak Factory", "Leak Factory",
    "President meets senators over the tariffs", "Actor dead at 96", "Save $100 off the new gaming headset",
    "Zepeto free zems - easiest method for new players", "Me ayudan a encontrar un juego que se me perdió?", "Megathread"])
def test_a_line_that_does_not_belong_on_a_public_page_is_dropped(title):
    assert showcase_text.unfit(title, "https://leakfactory.com/hinxy/")


@pytest.mark.parametrize("title", [
    "Red Dead Redemption 3 has been in the works for a while", "The Witcher 4 shows its new city",
    "Pokémon gets a new trailer for its anniversary", "How the God of War team builds its worlds", "Fields of Mistria review",
    "Skilled players finish the hardest level | Example Games"])
def test_a_headline_about_games_stays_even_when_its_name_sounds_grim(title):
    assert not showcase_text.unfit(title, "https://example.games/story/1", ("Example Games",))


@pytest.mark.parametrize("title", [
    "Win hardware, collectibles, and more in the charity drive", "All the keyboard deals worth a look", "Poll: who is your hero?",
    "Get two games free with this bundle", "Holiday gift guide for tinkerers", "Vote for the game of the year",
    "The autumn sale is now live with hundreds of games", "The big winter sale has begun", "Free weekend: play the whole game",
    "Hinxy is free to play this weekend", "Try the shooter for free all weekend"])
def test_an_advert_is_a_lesser_headline_though_it_may_stand_there(title):
    assert showcase_text.lesser(title) and not showcase_text.unfit(title, "https://example.games/story/1", ("Example Games",))


@pytest.mark.parametrize("title", [
    "Hinxy could win the championship this year", "Studio strikes a deal with its writers over credits",
    "A free-to-play shooter gets its first raid", "Inside the winter update", "How a small team rebuilt its engine",
    "Sales of the new handheld are now ahead of the old one", "A weekend with the open test", "The roguelike is now live on PC"])
def test_a_story_that_only_sounds_like_one_is_no_lesser_headline(title):
    assert not showcase_text.lesser(title)


# -- a stock of the test's own -----------------------------------------------------------------------------------------

def _provider(kind: str, number: int = 0):
    return [provider for provider in NEWS_PROVIDERS if provider.category == kind][number]


def _card(kind: str) -> str:
    return next(category.widget_id for category in NEWS_CATEGORIES if category.category == kind)


def _feed(cache: Path, spec, word: str, count: int = 20, pictured: int = 2, fetched: float = NOW - 9000) -> None:
    items = [{"item_id": f"{word}{n}", "title": f"{word} story number {n} is here", "action_url": f"https://{word}.example/{n}",
              "summary": "", "author": "", "published_at": int(NOW - 86_400 - n * 600), "images": [], "enclosures": []}
             for n in range(count)]
    names = [[f"{word}{n}", f"{abs(hash((word, n))):064x}"[:64] + ".png"] for n in range(pictured)]
    path = feed_cache_path(cache / "feeds", spec.cache_key)
    (path.parent / "artwork").mkdir(parents=True, exist_ok=True)
    for _item, name in names:
        (path.parent / "artwork" / name).write_bytes(b"picture")
    path.write_text(json.dumps({
        "schema_version": 1, "source_id": spec.source_id, "endpoint_fingerprint": endpoint_fingerprint(spec.url),
        "etag": "", "last_modified": "", "resolved_url": "", "artwork_files_by_item": names,
        "health": {"last_checked_at": fetched, "last_success_at": fetched, "consecutive_failures": 0},
        "snapshot": {"fetched_at": fetched, "document": {"title": word, "home_url": "", "format": "rss", "items": items}}}),
        encoding="utf-8")


def _posts(cache: Path, name: str, count: int = 24, card: str = "reddit") -> None:
    path = cache / "reddit" / f"{card}__{name}_posts.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"schema": 2, "subreddit": name, "posts": [
        {"title": f"{name} post number {n} is up", "url": f"https://reddit.example/{n}", "score": n, "created_utc": NOW - n * 900}
        for n in range(count)]}), encoding="utf-8")


@pytest.fixture
def cache(tmp_path) -> Path:
    folder = tmp_path / "cache"
    for number, word in enumerate(("alpha", "beta", "gamma")):
        _feed(folder, _provider("gaming", number).source_spec(), word)
    _feed(folder, _provider("tech").source_spec(), "delta")
    _feed(folder, _provider("world").source_spec(), "omega")
    _posts(folder, "games")
    _posts(folder, "subredditdrama", card="reddit2")
    return folder


def _titles(share: showcase_text.Share) -> list[str]:
    titles = [item["title"] for path, record in share.files.items() if "feeds" in path
              for item in record["snapshot"]["document"]["items"]]
    return titles + [post["title"] for path, record in share.files.items() if "reddit" in path for post in record["posts"]]


def test_world_news_and_quarrels_are_left_out_until_they_are_ticked(cache):
    stock = showcase_text.Stock([cache], {})
    assert {pool.category for pool in stock.pools} == {"gaming", "tech", "reddit"}
    assert set(stock.left_out) == {_card("world"), "reddit:subredditdrama"}
    assert _card("world") not in stock.cards() and "reddit2" not in stock.cards()

    ticked = showcase_text.Stock([cache], {}, also=stock.left_out)
    assert {"omega", "subredditdrama"} <= {pool.record.get("subreddit") or pool.rows[0]["item_id"][:5] for pool in ticked.pools}
    assert {_card("world"), "reddit2"} <= ticked.cards()


def test_every_card_is_full_and_a_headline_comes_again_two_slides_on_at_the_earliest(cache):
    stock = showcase_text.Stock([cache], {})
    for pool in stock.pools:
        pool.rows = pool.rows[:24 if pool.category == "reddit" else 14]
    slides, news = 5, _card("gaming")
    places = {news: (FULL, "list"), "reddit": (FULL, "list")}
    dealer = showcase_text.Dealer(stock, slides=slides, now=NOW)
    shown = {slide: _titles(dealer.deal(slide, places)) for slide in range(slides)}
    headlines, posts = ({slide: [title for title in titles if (" post " in title) == post] for slide, titles in shown.items()}
                        for post in (False, True))
    for card, rows in ((news, headlines), ("reddit", posts)):                                         # posts are far too few
        fits = showcase_text.fitting_rows(card, FULL)
        assert all(showcase_data.FULL * fits <= len(titles) == len(set(titles)) for titles in rows.values()), card
    assert sum(map(len, headlines.values())) > 42 == len(set().union(*headlines.values()))            # each at least once
    # The least shown are the first slide's, which stands beside the last one when the show begins again.
    assert not any(set(headlines[slide]) & set(headlines[(slide + 1) % slides]) for slide in range(slides))


def test_a_headline_no_slide_has_yet_is_taken_before_one_that_was_shown(cache):
    dealer = showcase_text.Dealer(showcase_text.Stock([cache], {}), slides=9, now=NOW)
    small = {_card("gaming"): ((0.6, 0.8, 0.15, 0.2), "list")}
    shown = [title for slide in range(0, 9, 2) for title in _titles(dealer.deal(slide, small))]
    assert len(shown) == len(set(shown)) >= 5 * showcase_text.FEWEST


def test_only_so_many_repeats_and_adverts_as_make_a_card_look_full(cache):
    stock = showcase_text.Stock([cache], {})
    stock.pools = [pool for pool in stock.pools if pool.category == "reddit"]
    (pool,) = stock.pools
    fits = showcase_text.fitting_rows("reddit", FULL)
    pool.rows, pool.lesser = pool.rows[:4], [{**row, "title": f"Win prize {n}"} for n, row in enumerate(pool.rows[4:])]
    dealer = showcase_text.Dealer(stock, slides=2, now=NOW)
    titles = _titles(dealer.deal(0, {"reddit": (FULL, "list")}))
    assert len(titles) == round(showcase_text.LOOKS_EMPTY * fits) < showcase_data.FULL * fits       # an advert is worse than a gap
    assert titles[:4] == [row["title"] for row in pool.rows]

    pool.rows, pool.lesser = [{**row, "title": f"Post {n}"} for n, row in enumerate([*pool.rows, *pool.lesser])], []
    dealer = showcase_text.Dealer(stock, slides=2, now=NOW)
    first, beside = (_titles(dealer.deal(slide, {"reddit": (FULL, "list")})) for slide in (0, 1))
    assert len(first) == fits + 1 and showcase_data.FULL * fits <= len(beside) <= showcase_data.FULL * fits + 1
    assert set(first) & set(beside)


def test_a_card_of_one_publisher_goes_to_one_without_adverts(cache):
    stock = showcase_text.Stock([cache], {})
    stock.pools = [pool for pool in stock.pools if pool.category == "gaming"]
    clean = stock.pools[-1]
    for pool in stock.pools:
        if pool is not clean:                                # two lines of its own, an advert for the third
            pool.rows, pool.lesser = pool.rows[:2], [{**row, "title": f"Win prize {n}"} for n, row in enumerate(pool.rows[2:])]
    small = (0.0, 0.5, 0.3, 0.16)
    for place in (small, (0.0, 0.5, 0.3, 0.25)):
        titles = _titles(showcase_text.Dealer(stock, now=NOW).deal(0, {"feeds_custom_1": (place, "list")}))
        assert len(titles) >= 3 and not any("Win" in title for title in titles)


def test_a_card_reads_its_share_as_the_app_would(cache, tmp_path):
    """The dealt files and settings, through the app's own configs, cache and restored pictures."""
    from core.feeds.config import CustomFeedConfig
    from core.feeds.config import NewsFeedConfig

    share = showcase_text.Dealer(showcase_text.Stock([cache], {}), now=NOW).deal(
        0, {_card("gaming"): (FULL, "grid"), "feeds_custom_1": (FULL, "list"), "reddit": (FULL, "list")})
    shared = tmp_path / "shared"
    for relative, record in share.files.items():
        assert showcase_data.allowed(relative)
        (shared / relative).parent.mkdir(parents=True, exist_ok=True)
        (shared / relative).write_text(json.dumps(record), encoding="utf-8")
    store = FeedCacheStore(shared / "cache/feeds")
    news = NewsFeedConfig.from_mapping(_card("gaming"), share.cards[_card("gaming")])
    specs = [provider.source_spec() for provider in news.providers]
    specs.append(CustomFeedConfig.from_mapping("feeds_custom_1", share.cards["feeds_custom_1"]).source_spec())
    assert len({spec.cache_key for spec in specs}) == len(specs) == len(list((shared / "cache/feeds").glob("*.json")))
    for spec in specs:
        record = store.read(spec.cache_key)
        assert record is not None and record.source_id == spec.source_id
        assert record.endpoint_fingerprint == endpoint_fingerprint(spec.url)
        ages = [NOW - item.published_at for item in record.snapshot.document.items]
        assert ages and 60 < min(ages) < 3600 and max(ages) < 86_400
    assert {picture.name for picture in share.pictures} >= {name for spec in specs
                                                            for _item, name in store.read(spec.cache_key).artwork_files_by_item}
    assert (shared / f"cache/reddit/reddit__{share.cards['reddit']['subreddit']}_posts.json").is_file()


def test_an_advert_stands_on_a_slide_only_where_the_card_would_be_empty(cache):
    stock = showcase_text.Stock([cache], {})
    for pool in stock.pools:
        pool.rows, pool.lesser = pool.rows[4:], [{**row, "title": f"Win a prize of {pool.name} {n}"}
                                                 for n, row in enumerate(pool.rows[:4])]
    advert, story = {"title": "Win a prize"}, {"title": "A story"}
    fresh = replace(stock.pools[0], rows=[advert, story], lesser=[])
    assert (fresh.rows, fresh.lesser) == ([story], [advert])
    place = {_card("gaming"): (FULL, "list")}
    dealer = showcase_text.Dealer(stock, slides=2, now=NOW)
    assert not any("Win a prize" in title for title in _titles(dealer.deal(0, place)))
    for pool in stock.pools:
        pool.rows = []
    titles = _titles(dealer.deal(1, place))
    assert titles and all("Win a prize" in title for title in titles)


def test_a_place_for_a_left_out_feed_shows_a_publisher_of_another_subject(cache):
    share = showcase_text.Dealer(showcase_text.Stock([cache], {}), now=NOW).deal(
        0, {_card("gaming"): (FULL, "grid"), "feeds_custom_1": (FULL, "list")})
    assert share.cards["feeds_custom_1"]["feed_url"] == _provider("tech").url
    assert "nyaa" not in json.dumps(share.cards).casefold()


def test_a_small_place_shows_several_headlines_instead_of_one_large_picture(cache):
    dealer = showcase_text.Dealer(showcase_text.Stock([cache], {}), slides=2, now=NOW)
    small, wide = (0.6, 0.8, 0.15, 0.14), (0.4, 0.7, 0.35, 0.25)
    views = [dealer.deal(slide, {_card("gaming"): (place, "grid")}).cards[_card("gaming")]["view_mode"]
             for slide, place in enumerate((small, wide))]
    assert views == ["list", "grid"]


def _slot(**cards) -> dict:
    """A saved layout with a Visualizer and these cards: name = (left, top, width, height)."""
    def place(rect, **more):
        return {"default": {"rect": dict(zip(("x", "y", "width", "height"), rect)), **more}}

    by_hand = {"size_payload": {"child_geometry": {"artwork": {"width_scale": 0.3}, "header": {"width_scale": 1.1}}}}
    return {"widgets": {"spotify_visualizer": {"enabled": True, "mode": "bubble"}, **{card: {"enabled": True} for card in cards}},
            "custom_layout": {"displays": {"screen": {
                "spotify_visualizer": place((0.0, 0.0, 0.3, 0.3)), **{card: place(rect, **by_hand) for card, rect in cards.items()}}}}}


@pytest.fixture
def two_slides(cache, tmp_path, monkeypatch):
    """A slide with a low feed card and one with a card as tall as the display, dealt from the test's own feeds: the
    ``big``-th publisher has many headlines, the others few."""
    from core.settings import capability_activation, visualizer_mode_registry

    monkeypatch.setattr(visualizer_mode_registry, "get_visualizer_layout_profile", lambda _mode: "default")
    monkeypatch.setattr(capability_activation, "is_widget_family_effective", lambda _widgets, _family: True)
    library = SimpleNamespace(slots={"1": _slot(feeds_custom_1=(0.4, 0.7, 0.3, 0.2)), "2": _slot(feeds_custom_1=(0.7, 0.0, 0.3, 1.0))},
                              widgets={}, display_key=lambda _slot: "screen", notify=lambda _text: None)
    slides = [showcase_core.Slide("w.png", "t", "bubble", "p", layout) for layout in ("1", "2")]

    def deal(big: int):
        stock = showcase_text.Stock([cache], {})
        stock.pools = [pool for pool in stock.pools if pool.category != "reddit"]
        for number, pool in enumerate(stock.pools):
            first = pool.rows[0]
            pool.rows[:] = [{**first, "item_id": f"{pool.key}{row}", "title": f"{pool.name} has news number {row}"}
                            for row in range(10 if number == big else 6)]
        return showcase_core.deal_texts(library, slides, tmp_path / f"texts{big}", stock, tmp_path / "data")
    return deal


def test_the_tallest_card_gets_the_publisher_with_most_headlines_wherever_its_slide_stands(two_slides):
    for big in range(3):
        rows = []
        for _arrangement, _cards, folder in two_slides(big):
            (feed,) = (folder / "cache/feeds").glob("*.json")
            rows.append(len(json.loads(feed.read_text(encoding="utf-8"))["snapshot"]["document"]["items"]))
        assert 0 < rows[0] <= 6 and rows[1] == 10, big


def test_another_publishers_pictures_do_not_keep_the_size_made_for_the_first(two_slides):
    for arrangement, _cards, _folder in two_slides(0):
        place = arrangement.payload["custom_layout"]["displays"]["screen"]["feeds_custom_1"]["default"]
        assert place["size_payload"]["child_geometry"] == {"header": {"width_scale": 1.1}}


def test_a_source_with_next_to_nothing_leaves_its_place_instead_of_a_torn_card(cache):
    stock = showcase_text.Stock([cache], {})
    (pool,) = [pool for pool in stock.pools if pool.category == "reddit"]
    for left, there in ((showcase_text.FEWEST, True), (showcase_text.FEWEST - 1, False)):
        pool.rows, pool.lesser = pool.rows[:left], []
        assert ("reddit" in showcase_text.Dealer(stock, now=NOW).deal(0, {"reddit": (FULL, "list")}).cards) == there


def test_the_newest_record_of_a_source_counts_whoever_fetched_it(cache, tmp_path):
    fetched = tmp_path / "headlines"
    _feed(fetched, _provider("gaming").source_spec(), "fresh", fetched=NOW - 60)
    _feed(fetched, _provider("tech").source_spec(), "stale", fetched=NOW - 90_000)
    stock = showcase_text.Stock([cache, fetched], {})
    words = {row["title"].split()[0] for pool in stock.pools for row in pool.rows if pool.category != "reddit"}
    assert "fresh" in words and "alpha" not in words
    assert "delta" in words and "stale" not in words


def test_a_slides_texts_take_the_place_of_the_last_ones(tmp_path):
    shared, texts = tmp_path / "SRPSS", tmp_path / "texts"
    for path in (shared / "cache/feeds/old.json", shared / "cache/feeds/artwork/a.png", shared / "cache/reddit/x__y_posts.json",
                 shared / "cache/weather.json", texts / "cache/feeds/new.json"):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("{}")
    showcase_session.lay_out_texts(texts, shared)
    left = {path.relative_to(shared).as_posix() for path in shared.rglob("*") if path.is_file()}
    assert left == {"cache/feeds/new.json", "cache/feeds/artwork/a.png", "cache/weather.json"}


# -- the fetch ---------------------------------------------------------------------------------------------------------

def _rss(word: str) -> bytes:
    rows = "".join(f"<item><title>{word} story number {n} is here</title><link>https://news.example/{word}/{n}</link>"
                   f"<guid>{word}{n}</guid><pubDate>Mon, 14 Dec 2026 10:{n:02d}:00 GMT</pubDate>"
                   f"<enclosure url='https://news.example/{word}/{n}.png' type='image/png' length='10'/></item>" for n in range(8))
    return f"<?xml version='1.0'?><rss version='2.0'><channel><title>{word}</title>{rows}</channel></rss>".encode()


class Wire:
    """Answers every address with a feed of its own and notes what was asked."""

    def __init__(self) -> None:
        self.asked: list[str] = []

    def fetch(self, url, **_headers):
        self.asked.append(url)
        word = f"feed{len(self.asked)}"
        return FeedHttpResponse("ok", _rss(word), url, content_type="application/rss+xml")


def test_the_fetch_asks_each_chosen_feed_once_and_writes_to_its_own_folder_only(cache, tmp_path):
    from PIL import Image

    for number, provider in enumerate((_provider("gaming"), _provider("gaming", 1), _provider("tech"))):
        _feed(cache, provider.source_spec(), f"old{number}", fetched=time.time() - 9000)
    before = {path: path.read_bytes() for path in cache.rglob("*") if path.is_file()}
    chosen = [_provider("gaming", number).provider_id for number in (0, 1)]
    widgets = {_card("gaming"): {"providers": chosen}, _card("tech"): {"providers": [_provider("tech").provider_id]},
               _card("anime"): {"providers": []}, _card("world"): {"providers": [_provider("world").provider_id]}}
    wire, root, count = Wire(), tmp_path / "headlines", []

    def picture(url):
        count.append(url)
        held = io.BytesIO()
        Image.new("RGB", (64, 36), (len(count) * 7 % 256, len(count) * 31 % 256, 90)).save(held, "PNG")
        return held.getvalue()

    answered = showcase_headlines.fetch(root, widgets, transport=wire, fetch_image=picture, notify=lambda _line: None)

    assert answered == 3
    assert wire.asked == [_provider("gaming", 0).url, _provider("gaming", 1).url, _provider("tech").url]
    assert {path: path.read_bytes() for path in cache.rglob("*") if path.is_file()} == before
    stock = showcase_text.Stock([cache, root], widgets)
    fresh = [pool for pool in stock.pools if pool.rows and pool.rows[0]["title"].startswith("feed")]
    assert len(fresh) == 3 and all(pool.pictures for pool in fresh)


def test_a_feed_that_does_not_answer_costs_only_itself(tmp_path):
    from core.feeds.transport import FeedTransportError

    class Broken(Wire):
        def fetch(self, url, **headers):
            answer = super().fetch(url, **headers)
            if len(self.asked) == 1:
                raise FeedTransportError("ConnectionError")
            return answer

    told: list[str] = []
    widgets = {_card("gaming"): {"providers": [_provider("gaming", number).provider_id for number in (0, 1)]},
               _card("tech"): {"providers": []}, _card("anime"): {"providers": []}}
    assert showcase_headlines.fetch(tmp_path / "headlines", widgets, transport=Broken(), fetch_image=lambda _url: b"",
                                    notify=told.append) == 1
    assert any("no answer" in line for line in told)


# -- the example computer ----------------------------------------------------------------------------------------------

def test_system_stats_show_a_computer_with_little_to_do():
    rows = [showcase_session.calm_machine(0, slide) for slide in range(12)]
    for row in rows:
        assert 6 <= row["cpu_pct"] <= 20
        assert 35 <= 100 * row["ram_used_bytes"] / row["ram_total_bytes"] <= 50
        assert 3600 <= row["uptime_seconds"] <= 6 * 3600
    assert len({row["cpu_pct"] for row in rows}) == len(rows)
