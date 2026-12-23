"""A showcase run's data (``tools/showcase_data.py``): what may be copied, how its times move, and that the source stays."""
from __future__ import annotations

import hashlib
import json
import socket
from pathlib import Path

import pytest

from tools import showcase_data, showcase_session

NOW = 1_800_000_000.0
DAY = 86_400.0
STEAM_ID = "76561190000000001"


def _write(path: Path, content) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(content if isinstance(content, bytes) else json.dumps(content).encode())
    return path


def _feed(count: int = 6, pictured: tuple[int, ...] = ()) -> dict:
    return {"schema_version": 1, "artwork_files_by_item": {f"i{n}": f"p{n}.png" for n in pictured},
            "health": {"last_checked_at": NOW - 4 * DAY, "last_success_at": NOW - 4 * DAY, "backoff_until": NOW + DAY},
            "snapshot": {"fetched_at": NOW - 4 * DAY, "document": {"items": [
                {"item_id": f"i{n}", "title": f"Story {n}", "published_at": NOW - 4 * DAY - n * 3600} for n in range(count)]}}}


@pytest.fixture
def appdata(tmp_path) -> Path:
    from core.steam.credentials import derive_profile_cache_key

    root = tmp_path / "Roaming"
    shared = root / "SRPSS"
    steam = shared / "steam/cache" / derive_profile_cache_key(STEAM_ID)
    _write(root / "SRPSS_Dashboard/settings_v3.json", {"snapshot": {}})
    _write(shared / "settings_v3.json", {"snapshot": {}})
    _write(shared / "cache/feeds/news_one.json", _feed(pictured=(3, 5)))
    _write(shared / "cache/feeds/artwork/p3.png", b"picture")
    _write(shared / "cache/feeds/artwork/p5.png", b"picture")
    _write(shared / "cache/reddit/reddit__pics_posts.json",
           {"posts": [{"title": "a", "created_utc": NOW - 6 * DAY - n * 7200} for n in range(4)]})
    _write(shared / "cache/gmail_cache.json", [{"sender": "Somebody Real", "subject": "Private"}])
    _write(steam / "friend_list.json", {"fetched_at": NOW - 3 * DAY, "payload": {"steamID": STEAM_ID}})
    _write(steam / "assets/a.jpg", b"picture")
    # What may never leave the profile.
    _write(shared / "gmail_imap_creds.enc", b"secret")
    _write(shared / "gmail_backend.json", {"account": "somebody"})
    _write(shared / "steam/credentials.bin", b"secret")
    _write(shared / "steam/credential_meta.json", {"profile": "x"})
    _write(steam / "api_key.json", {"value": "secret"})
    _write(steam / "session_token.json", {"value": "secret"})
    _write(shared / "cache/feeds/private.json", {"url": "https://example.invalid/rss?key=0123456789ABCDEF"})
    return root


def _state(folder: Path) -> dict:
    return {str(path.relative_to(folder)): (path.stat().st_mtime_ns, path.read_bytes())
            for path in sorted(folder.rglob("*")) if path.is_file()}


def _built(appdata: Path, tmp_path: Path):
    target = tmp_path / "run"
    return target, showcase_data.build_profile(appdata, target, now=NOW)


def test_credentials_keys_and_real_mail_stay_in_the_profile(appdata, tmp_path):
    target, report = _built(appdata, tmp_path)

    copied = {path.relative_to(target).as_posix(): path.read_bytes() for path in target.rglob("*") if path.is_file()}

    assert any(name.endswith("cache/feeds/news_one.json") for name in copied)
    assert any(name.endswith("assets/a.jpg") for name in copied)
    for word in ("cred", "backend", "api_key", "token", "private"):
        assert not [name for name in copied if word in name]
    everything = b"\n".join(copied.values())
    assert b"secret" not in everything and b"Somebody Real" not in everything and b"0123456789ABCDEF" not in everything
    assert report.refused == ["cache/feeds/private.json"]


def test_every_source_is_minutes_old_and_no_card_finds_its_data_due(appdata, tmp_path):
    target, _report = _built(appdata, tmp_path)

    feed = json.loads((target / "SRPSS/cache/feeds/news_one.json").read_text())
    posts = json.loads((target / "SRPSS/cache/reddit/reddit__pics_posts.json").read_text())["posts"]
    for times in ([item["published_at"] for item in feed["snapshot"]["document"]["items"]],
                  [post["created_utc"] for post in posts]):
        assert 60 < NOW - max(times) < 3600
        assert max(NOW - when for when in times) < DAY
    assert NOW - feed["snapshot"]["fetched_at"] < 300
    assert feed["health"]["backoff_until"] is None


def test_stories_with_a_picture_take_the_newest_places_and_the_rest_keep_their_order(appdata, tmp_path):
    target, _report = _built(appdata, tmp_path)

    items = json.loads((target / "SRPSS/cache/feeds/news_one.json").read_text())["snapshot"]["document"]["items"]
    newest_first = [item["item_id"] for item in sorted(items, key=lambda item: -item["published_at"])]
    assert newest_first == ["i3", "i5", "i0", "i1", "i2", "i4"]


def test_the_profile_is_only_read(appdata, tmp_path):
    before = _state(appdata)
    _built(appdata, tmp_path)
    assert _state(appdata) == before


def test_the_run_folder_may_not_lie_in_the_profile(appdata):
    with pytest.raises(showcase_data.ShowcaseDataError):
        showcase_data.build_profile(appdata, appdata / "SRPSS" / "run", now=NOW)


def test_the_steam_profile_is_found_without_a_credential_file(appdata, tmp_path):
    target, _report = _built(appdata, tmp_path)
    assert showcase_data.steam_identity(target) == STEAM_ID


def test_the_forgotten_games_card_draws_games_with_a_cover_that_anyone_may_see(appdata, tmp_path):
    from core.steam.abandonment_cache import ABANDONMENT_COOLDOWN_PREFIX, ABANDONMENT_ROTATION_STATE_KEY
    from core.steam.assets import steam_app_artwork_url
    from core.steam.profile_state import read_profile_state

    steam = next((appdata / "SRPSS/steam/cache").glob("profile_*"))
    with_cover, bare, adult = 10, 20, 30
    games = [{"appid": with_cover}, {"appid": bare}, {"appid": adult, "content_descriptorids": [1, 3]}]
    _write(steam / "achievement_pulse_owned_games.json",
           {"fetched_at": NOW - DAY, "payload": {"response": {"games": games}}})
    _write(steam / "profile_state.json", {"schema_version": 1, "cooldowns": {f"{ABANDONMENT_COOLDOWN_PREFIX}10": NOW},
                                          "rotations": {ABANDONMENT_ROTATION_STATE_KEY: {"appid": bare}}})
    for appid in (with_cover, adult):
        name = hashlib.sha256(steam_app_artwork_url(appid, "portrait").encode()).hexdigest()[:24]
        _write(steam / f"assets/{name}.jpg", b"picture")

    target, _report = _built(appdata, tmp_path)

    state = read_profile_state(next((target / "SRPSS/steam/cache").glob("profile_*")) / "profile_state.json")
    assert set(state.cooldowns) == {f"{ABANDONMENT_COOLDOWN_PREFIX}{appid}" for appid in (bare, adult)}
    assert not state.rotations


def _cover(steam: Path, appid: int) -> None:
    from core.steam.assets import steam_app_artwork_url

    name = hashlib.sha256(steam_app_artwork_url(appid, "portrait").encode()).hexdigest()[:24]
    _write(steam / f"assets/{name}.jpg", b"picture")


def _steam(root: Path) -> Path:
    return next((root / "SRPSS/steam/cache").glob("profile_*"))


def test_every_slide_tells_of_another_game_one_may_show(appdata, tmp_path):
    steam = _steam(appdata)
    games = {10: "Known", 11: "Little", 12: "Half", 20: "Bare", 30: "Adult", 40: "Locked"}
    _write(steam / "achievement_pulse_owned_games.json", {"fetched_at": NOW - DAY, "payload": {"response": {"games": [
        {"appid": app, "name": name, "playtime_forever": 90, **({"content_descriptorids": [3]} if name == "Adult" else {})}
        for app, name in games.items()]}}})
    for name in ("recent_games", "history"):
        _write(steam / f"achievement_pulse_{name}.json", {"fetched_at": NOW - DAY, "payload": {}})
    for number, (app, unlocked) in enumerate({10: 1, 11: 2, 12: 5, 20: 9, 30: 9, 40: 0}.items()):
        _write(steam / f"achievement_pulse_achievements_{app}.json", {"fetched_at": NOW - DAY, "payload": {"playerstats": {
            "achievements": [{"apiname": f"a{row}", "achieved": int(row < unlocked), "unlocktime": int(NOW - (50 - number) * DAY)}
                             for row in range(10)]}}})
        if app != 20:
            _cover(steam, app)
    _write(steam / "achievement_pulse_schema_10.json", {"fetched_at": NOW, "payload": {}})
    target, _report = _built(appdata, tmp_path)

    dealt = showcase_data.achievement_games(target, 3)

    shown = [next(record["payload"]["response"]["games"] for path, record in files.items() if path.endswith("recent_games.json"))
             for files, _own in dealt]
    assert [rows[0]["name"] for rows in shown] == ["Known", "Half", "Little"]                 # names known first, then the fullest
    assert [[row["name"] for row in rows[1:]] for rows in shown] == [[], ["Little"], ["Known"]]    # the one played before it
    assert all(own["selection_mode"] == "most_recent" for _files, own in dealt)
    assert [own.get("show_latest", True) for _files, own in dealt] == [True, False, False]
    assert all((target / "SRPSS" / path).is_file() for files, _own in dealt for path in files)


def test_the_forgotten_games_card_draws_another_game_for_every_slide(appdata, tmp_path):
    steam = _steam(appdata)
    apps = range(100, 112)
    for source, games in (("owned_games", apps), ("recent_games", ())):
        _write(steam / f"achievement_pulse_{source}.json", {
            "schema_version": 1, "source_id": "owned_games", "fetched_at": NOW - DAY, "payload": {"response": {"games": [
                {"appid": app, "name": f"Game {app}", "playtime_forever": 120, "rtime_last_played": int(NOW - 900 * DAY)}
                for app in games]}}})
    _write(steam / "profile_state.json", {"schema_version": 1, "cooldowns": {}, "rotations": {}})
    for app in apps:
        _cover(steam, app)
    target, _report = _built(appdata, tmp_path)
    before = (_steam(target) / "profile_state.json").read_bytes()

    dealt = showcase_data.forgotten_games(target, {}, [set(), {100, 101}, set(), set()])

    drawn = [record["rotations"]["abandonment_issues"]["appid"] for _path, record in dealt]
    assert len(set(drawn)) == 4 and drawn[1] not in (100, 101)
    assert (_steam(target) / "profile_state.json").read_bytes() == before


def test_every_slide_shows_other_friends_and_those_who_are_there_first(appdata, tmp_path):
    steam = _steam(appdata)
    people = {"Ada": 0, "Bo": 4, "Cy": 0, "Di": 3, "Ed": 0, "Flo": 1, "Gus": 0, "Hal": 0}
    _write(steam / showcase_data.FRIENDS, {"fetched_at": NOW - DAY, "payload": {"players": [
        {"display_name": name, "persona_state": state} for name, state in people.items()]}})
    target, _report = _built(appdata, tmp_path)

    dealt = showcase_data.friends_on_slides(target, [4, 4, 6])

    slides = [[(row["display_name"], row["persona_state"]) for row in record["payload"]["players"]] for _path, record in dealt]
    assert [len(rows) for rows in slides] == [4, 4, 6]
    for rows in slides:
        states = [state for _name, state in rows]
        assert states[0] and set(states) == {0, 1} and states == sorted(states, reverse=True)
    here, gone = ([{name for name, state in rows if state == want} for rows in slides] for want in (1, 0))
    assert here[0] == {"Bo", "Di", "Flo"} and [len(row) for row in here[1:]] == [2, 2] and here[1] != here[2]
    assert not gone[0] & gone[1] and gone[1] != gone[2]
    assert all((target / "SRPSS" / path).is_file() for path, _record in dealt)


def test_every_slide_has_a_box_of_mail_and_followed_games_of_its_own(appdata, tmp_path):
    from core.steam.assets import steam_app_artwork_url

    steam = next((appdata / "SRPSS/steam/cache").glob("profile_*"))
    story = {"title": "A patch is out", "published_at": NOW - 40 * DAY, "preview": '[img src=" "] Hello [miners], [B]dig[/B]!'}
    named, bare, unnamed = range(10, 17), 30, 40
    games = {str(app): {"name": f"Game {app}"} for app in (*named, bare)}
    for app in (*named, unnamed):
        name = hashlib.sha256(steam_app_artwork_url(app, "wide").encode()).hexdigest()[:24]
        _write(steam / f"assets/{name}.jpg", b"picture")
    _write(steam / "games_followed_app_metadata.json", {"fetched_at": NOW, "payload": {"apps": games}})
    _write(steam / showcase_data.FOLLOWED_NEWS, {"fetched_at": NOW, "payload": {"stories": [], "per_game_stories": {
        str(app): [{**story, "appid": app, "published_at": NOW - (40 if app in named else 2) * DAY},      # these would come first
                   {**story, "appid": app, "title": "OFFER", "published_at": NOW}]
        for app in (*named, bare, unnamed)}}})
    target, _report = _built(appdata, tmp_path)

    dealt = showcase_data.followed_news(target, [4, 0, 2, 4, 2, 4], NOW, fit=lambda title: title != "OFFER")

    assert dealt[1] is None                                  # that slide has no such card
    slides = [[row["appid"] for row in record["payload"]["stories"]] if record else [] for _path, record in (
        row or ("", None) for row in dealt)]
    assert [len(slide) for slide in slides] == [4, 0, 2, 4, 2, 4]               # full, though there are only seven games
    assert all(len(slide) == len(set(slide)) and set(slide) <= set(named) for slide in slides)
    assert len(set(slides[0]) | set(slides[2])) == 6 and not set(slides[2]) & set(slides[3])
    rows = [row for row in dealt if row for row in row[1]["payload"]["stories"]]
    assert all(row["title"] != "OFFER" and 3600 < NOW - row["published_at"] < 10 * DAY for row in rows)
    assert (target / "SRPSS" / dealt[0][0]).is_file()

    boxes = [{mail["subject"] for mail in showcase_data.invented_mail(NOW, part)} for part in range(4)]
    assert not any(one & other for number, one in enumerate(boxes) for other in boxes[number + 1:])


def test_a_row_comes_again_two_slides_on_and_the_last_slide_stands_beside_the_first():
    turns = showcase_data.Turns(6)
    turns.take("ab", 0)
    assert [turns.free("abc", slide) for slide in (0, 1, 2, 5)] == [
        (["c"], []), (["c"], ["a", "b"]), (["c", "a", "b"], []), (["c"], ["a", "b"])]
    turns.take("a", 3)
    assert turns.free("ab", 2) == (["b"], ["a"]) and [turns.times(row) for row in "abc"] == [2, 1, 0]


@pytest.fixture(params=["list", "grid"])
def cards(qt_app, request):
    """The app's real feed, Reddit and followed-games cards in one scene without a window: 9 headlines, 24 posts, 8 games."""
    from PySide6.QtCore import QUrl
    from PySide6.QtQml import QQmlComponent, QQmlEngine
    from PySide6.QtQuick import QQuickItem

    from core.feeds.models import FeedDocument, FeedItem
    from rendering.quick.widgets.games_you_follow import GamesYouFollowPresentationModel
    from tests import test_qtquick_feed_component_load as feeds
    from tests import test_qtquick_games_you_follow_staging as games
    from tests import test_qtquick_reddit_presentation as posts

    scene, kept = QQuickItem(), []
    held, feed, feed_item, _publish = feeds._headless_feed({"name": "Example News", "view_mode": request.param}, FeedDocument(
        "Example News", "https://example.test", "rss20",
        tuple(FeedItem(str(n), f"Story {n}", f"https://example.test/{n}") for n in range(9))))
    kept.append(held)
    reddit, followed = posts._model(limit=4), GamesYouFollowPresentationModel()
    reddit.publish_posts(tuple(posts._post(n) for n in range(1, 25)), now_ts=20_000.0)
    assert followed.accept_snapshot(games._snapshot())
    shown = {"feed": (feed, feed_item)}
    for name, model, needs in (("Reddit", reddit, "redditModel"), ("GamesYouFollow", followed, "followedModel")):
        engine = QQmlEngine()
        engine.addImportPath(str(feeds.QML_ROOT))
        component = QQmlComponent(engine, QUrl.fromLocalFile(str(feeds.QML_ROOT / f"{name}Presentation.qml")))
        item = component.createWithInitialProperties({needs: model})
        assert item is not None, component.errorString()
        QQmlEngine.setObjectOwnership(item, QQmlEngine.ObjectOwnership.CppOwnership)
        kept.append((engine, component))
        shown[name] = (model, item)
    for name, (_model, item) in shown.items():
        item.setObjectName(f"overlay.{name}")                # as the app's host names its cards
        item.setParentItem(scene)

    def sized(name: str, width: float, height: float) -> None:
        model, item = shown[name]
        model.set_content_extent(width, height)
        item.setWidth(width)
        item.setHeight(height)
        qt_app.processEvents()

    yield type("Cards", (), {"view": request.param, "window": type("Window", (), {"contentItem": lambda _self: scene})(), "sized": staticmethod(sized),
                             "items": {name: item for name, (_model, item) in shown.items()}})
    for _model, item in shown.values():
        item.setParentItem(None)
        item.deleteLater()
    qt_app.processEvents()


def test_a_run_tells_how_full_each_card_is(cards):
    for name in ("feed", "Reddit", "GamesYouFollow"):
        cards.sized(name, 700.0, 420.0)
    small = showcase_session.filled_cards(cards.window)
    assert {name: shown == fits for name, (shown, fits) in small.items()} == {
        "Example News": True, "Reddit": True, "Games You Follow": True}           # each holds more than it can show
    assert 0 < small["Reddit"][0] < 24 and 0 < small["Example News"][0] < 9 and 0 < small["Games You Follow"][0] < 8

    for name in ("feed", "Reddit"):
        cards.sized(name, 700.0, 1400.0)
    tall = showcase_session.filled_cards(cards.window)
    assert tall["Example News"][0] == 9 < tall["Example News"][1] and tall["Reddit"][0] == 24 < tall["Reddit"][1]
    cards.items["Reddit"].setVisible(False)
    assert "Reddit" not in showcase_session.filled_cards(cards.window)


def test_a_card_is_dealt_no_fewer_rows_than_it_shows(cards):
    """The tool's own estimate beside what the real cards show; it deals one row more than that."""
    from tools import showcase_text

    def place(width: float, height: float) -> tuple[float, float, float, float]:
        return (0.0, 0.0, width / showcase_text.LOGICAL[0], height / showcase_text.LOGICAL[1])

    for height in (300.0, 420.0, 520.0):
        for name in ("feed", "Reddit", "GamesYouFollow"):
            cards.sized(name, 700.0, height)
        real = showcase_session.filled_cards(cards.window)
        for name, dealt in (("Example News", showcase_text.fitting_rows("feeds_custom_1", place(700.0, height), cards.view)),
                            ("Reddit", showcase_text.fitting_rows("reddit", place(700.0, height))),
                            ("Games You Follow", showcase_text.games_shown(place(700.0, height)))):
            assert abs(real[name][1] - dealt) <= 1, (name, height)


@pytest.mark.parametrize("text, empty", [
    ("Loading Reddit...", True), ("Warming network baseline", True), ("Gmail not connected. Tap to authenticate.", True),
    ("Loading Bay 7 reopens", True),              # one frame more than needed costs nothing; a hole in a card does
    ("The Game Awards hit a record", False), ("How to stop loading screens", False)])
def test_a_card_that_waits_for_its_content_is_noticed(text, empty):
    class Item:
        def __init__(self, text="", children=(), visible=True):
            self._text, self._children, self._visible = text, children, visible

        def opacity(self):
            return 1.0

        def isVisible(self):
            return self._visible

        def property(self, _name):
            return self._text

        def childItems(self):
            return self._children

    hidden = Item("Loading...", visible=False)
    window = type("Window", (), {"contentItem": lambda _self: Item(children=[hidden, Item(children=[Item(text)])])})()
    assert showcase_session.empty_cards(window) == ([text] if empty else [])


def test_a_run_reaches_this_machine_only():
    class Sockets:
        """A stand-in for the ``socket`` module: what reaches ``socket`` here would have left the guard."""

        reached: list = []

        class socket:                                            # noqa: N801 (the module's own name)
            family = socket.AF_INET

            def connect(self, address):
                Sockets.reached.append(address)

            connect_ex = connect

            def sendto(self, _data, address):
                Sockets.reached.append(address)

        getaddrinfo = gethostbyname = gethostbyname_ex = gethostbyaddr = staticmethod(
            lambda host, *_args: Sockets.reached.append(host))

    guard = showcase_session.NoNetwork()
    guard.install(Sockets)
    Sockets.socket().connect(("127.0.0.1", 9))
    Sockets.getaddrinfo("localhost", 9)
    for attempt in (lambda: Sockets.socket().connect(("93.184.216.34", 80)),
                    lambda: Sockets.socket().sendto(b"x", ("8.8.8.8", 53)),
                    lambda: Sockets.getaddrinfo("example.invalid", 443),
                    lambda: Sockets.gethostbyname("example.invalid")):
        with pytest.raises(OSError):
            attempt()
    assert Sockets.reached == [("127.0.0.1", 9), "localhost"]
    assert guard.attempts == {"93.184.216.34": 1, "8.8.8.8": 1, "example.invalid": 2}


@pytest.mark.parametrize("last, days, named, why", (
    ("A Tale of Seven Lighthouses: Complete Edition", (9, 30), True, "its name is cut off in the card's title"),
    ("Tide Clerk", (30, 9), False, "no game was played before it, so the card would say that there is none")))
def test_a_game_the_achievement_card_cannot_show_whole_comes_last(appdata, tmp_path, last, days, named, why):
    """Whatever is known or unlocked of it."""
    steam = _steam(appdata)
    better = "Moth Season"
    _write(steam / "achievement_pulse_owned_games.json", {"fetched_at": NOW - DAY, "payload": {"response": {"games": [
        {"appid": app, "name": name, "playtime_forever": 90} for app, name in ((10, last), (11, better))]}}})
    for name in ("recent_games", "history"):
        _write(steam / f"achievement_pulse_{name}.json", {"fetched_at": NOW - DAY, "payload": {}})
    for app, unlocked, ago in ((10, 9, days[0]), (11, 2, days[1])):
        _write(steam / f"achievement_pulse_achievements_{app}.json", {"fetched_at": NOW - DAY, "payload": {"playerstats": {
            "achievements": [{"apiname": f"a{row}", "achieved": int(row < unlocked), "unlocktime": int(NOW - ago * DAY)}
                             for row in range(10)]}}})
        _cover(steam, app)
    if named:
        _write(steam / "achievement_pulse_schema_10.json", {"fetched_at": NOW, "payload": {}})
    target, _report = _built(appdata, tmp_path)

    names = [next(record["payload"]["response"]["games"][0]["name"] for path, record in files.items()
                  if path.endswith("recent_games.json")) for files, _own in showcase_data.achievement_games(target, 2)]
    assert names == [better, last], why


def test_the_invented_mail_is_shown_whole_at_the_cards_own_word_limits():
    """The mail card shortens names and subjects by words (a setting); mail we make up need not end in dots."""
    from core.settings.default_contract import require_canonical_default
    from widgets.gmail_components import clean_sender_name, shorten_subject

    mails = json.loads(showcase_data.AUTHORED.read_text(encoding="utf-8"))["mail"]
    assert len({mail["subject"] for mail in mails}) == len(mails) >= 3 * len(showcase_data.MAIL_AGES_MIN)
    for mail in mails:
        name = mail["sender"].split(" <")[0]
        assert len(name) <= 16 and len(mail["subject"]) <= 32, "longer than its column in the operator's narrowest card"
        assert clean_sender_name(mail["sender"], enabled=True,
                                 max_words=require_canonical_default("widgets.gmail.max_sender_words")) == name
        assert shorten_subject(mail["subject"], max_words=require_canonical_default("widgets.gmail.max_subject_words")
                               ) == mail["subject"]
