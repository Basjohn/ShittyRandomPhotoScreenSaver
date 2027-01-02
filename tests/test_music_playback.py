"""``PlaybackService`` with the real engine, in this process and into memory, whose time goes on only when a test says so: no wait,
no process, no device. What its windows make of it stands in ``test_music_process.py``."""
from __future__ import annotations

import sys
from collections import deque

import pytest

from core.audio.news import wait
from core.smp import SMP_FLAG
from smp.audio import loader
from smp.host import playback
from smp.host.queue import ALL, HAND, Song
from tests._music_process import ROOT, write_songs

pytestmark = pytest.mark.skipif(not (ROOT / loader.FOLDERS[loader.MODULE_NAME]).is_dir(), reason="this checkout has no audio core")
RATE = 48000
ME, ANOTHER = object(), object()


class Player:
    def __init__(self, folder, songs: str, seconds: float) -> None:
        core = loader.load().module
        self.engine, self.news, self._calls = core.Engine(rate=RATE), [], deque()
        self.service = playback.PlaybackService(self.engine, core, silent=True, changed=lambda: None, moved=lambda: None,
                                                news=lambda what, **more: self.news.append((what, more["title"])),
                                                later=lambda *call: self._calls.append(call))
        write_songs(folder, *songs, seconds=seconds)
        self.service.open([Song(str(folder / f"{name}.wav")) for name in songs], (HAND, ""), play=True, hand=ME)
        assert self.until(lambda: self.state["phase"] == "playing")

    @property
    def state(self) -> dict:
        return self.service.state()

    @property
    def title(self) -> str:
        return self.state["song"]["title"] if self.state["song"] else ""

    @property
    def place(self) -> float:
        return self.service.place()[0]

    def until(self, condition, tries: int = 200) -> bool:
        """What the engine and the helpers tell is heard until this is so."""
        while not condition() and tries:
            while self._calls:
                call, *values = self._calls.popleft()
                call(*values)
            tries -= 1
            if wait(self.engine.event(), 0.05):
                self.service.hear()
        return condition()

    def quiet(self) -> None:
        """Until the engine has nothing more to say."""
        while wait(self.engine.event(), 0.2):
            self.service.hear()

    def plays(self, seconds: float) -> None:
        self.engine.advance(round(seconds * RATE))
        self.service.hear()
        self.quiet()

    def press(self, do: str, *, hand: object = ME, seen: str | None = None) -> str | None:
        return self.service.step(do, self.state["song"]["id"] if seen is None else seen, hand)

    def ids(self) -> dict[str, str]:
        queue = self.service.queue
        return {entry.song.path[-5]: queue.id_of(entry) for entry in queue.page(0, 99)}


@pytest.fixture
def player(tmp_path, monkeypatch):
    monkeypatch.setattr(sys, "argv", ["a test", SMP_FLAG])
    made = []

    def make(songs: str = "abcd", seconds: float = 30.0) -> Player:
        made.append(Player(tmp_path, songs, seconds))
        return made[-1]

    yield make
    for one in made:
        one.service.close()


# the answers of the core ----------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("without_limit", (False, True), ids=("as it is", "control: all of them at once"))
def test_no_answer_is_lost_however_much_is_wished_while_this_thread_is_held_up(player, monkeypatch, without_limit):
    """The core keeps its last 64. A lost one left the place standing for good, or the queue at a song that was over."""
    if without_limit:
        monkeypatch.setattr(playback, "ON_THE_WAY_MOST", 10 ** 9)
        monkeypatch.setattr(playback, "_LAST_COUNTS", ())
    player = player(seconds=20)
    sent: list[int] = []
    command = player.service._engine
    player.service._engine = _Counting(command, sent)
    player.engine.advance(21 * RATE)                                         # the song is over, and nobody here has heard it yet
    for step in range(150):
        player.service.set_volume(step / 200)
    _all_answered(player.engine, sent)
    player.service.hear()
    player.quiet()
    assert (player.title == "b") is not without_limit and (("ended", "a") in player.news) is not without_limit
    if without_limit:
        return
    assert player.engine.state()["volume"] == pytest.approx(playback.level_of(149 / 200))
    player.service.seek(10.0, player.state["song"]["id"])
    for step in range(150):
        player.service.set_repeat("all" if step % 2 else "one")
        player.service.mute(bool(step % 2))
    player.quiet()
    player.plays(1.0)
    assert player.state["place"]["speed"] == 1.0 and 10.9 < player.place < 11.5 and player.state["muted"]
    assert max(sent) - len(sent) >= 0 and len(sent) < 20 + 2 * playback.ON_THE_WAY_MOST + 150


class _Counting:
    def __init__(self, engine, sent: list[int]) -> None:
        self._engine, self._sent = engine, sent

    def __getattr__(self, name: str):
        return getattr(self._engine, name)

    def command(self, number: int, kind: str, **wish) -> None:
        self._sent.append(number)
        self._engine.command(number, kind, **wish)


def _all_answered(engine, sent: list[int]) -> None:
    while not any(result["of"] == sent[-1] and result["kind"] in ("done", "refused") for result in engine.state()["results"]):
        assert wait(engine.event(), 5)


def test_a_slider_sends_no_place_it_has_left_already(player):
    player, sent = player(), []
    player.service._engine = _Counting(player.service._engine, sent)
    for step in range(1000):
        player.service.set_volume(step / 1000)
    player.quiet()
    assert len(sent) <= playback.ON_THE_WAY_MOST + 1 and player.state["volume"] == 0.999
    assert player.engine.state()["volume"] == pytest.approx(playback.level_of(0.999))


# Previous -------------------------------------------------------------------------------------------------------------------
def test_previous_is_the_beginning_first_when_more_than_three_seconds_were_heard(player):
    player = player()
    player.press("next")
    player.press("next")
    player.quiet()
    player.plays(8.0)
    assert player.title == "c" and player.place > 7.5
    assert player.press("previous") is None and player.title == "c" and player.place < 0.1
    player.quiet()
    player.plays(2.5)
    assert player.press("previous") is None and player.title == "b"          # not three seconds: the one before
    player.quiet()
    player.plays(4.0)
    assert [player.press("previous") for _ in range(3)] == [None] * 3        # three quick presses from the middle
    player.quiet()
    assert player.title == "a" and player.place < 1.0 and player.state["playing"]


def test_three_quick_presses_are_the_beginning_and_two_songs_back(player):
    player = player()
    for _ in range(3):
        player.press("next")
    player.quiet()
    player.plays(10.0)
    assert player.title == "d"
    seen = player.state["song"]["id"]
    assert [player.press("previous", seen=seen) for _ in range(3)] == [None] * 3
    player.quiet()
    assert player.title == "b"


def test_previous_of_a_paused_song_and_of_one_at_its_kept_place(player):
    player = player()
    player.press("next")
    player.quiet()
    player.plays(9.0)
    player.service.pause()
    player.plays(1.0)
    assert player.press("previous") is None and player.title == "b"
    player.quiet()
    assert player.place == 0.0 and not player.state["playing"]
    player.service.begin(12.0, 8000)                                         # as after a start, before the song is open
    assert player.place == 12.0 and player.press("previous") is None
    player.quiet()
    assert player.title == "b" and player.place == 0.0


def test_a_step_of_another_hand_still_counts_as_one(player):
    player = player()
    seen = player.state["song"]["id"]
    assert player.press("next", seen=seen) is None and player.press("next", seen=seen, hand=ANOTHER)
    assert player.press("previous", hand=ANOTHER) is None and player.title == "a"


# entries taken out and moved ------------------------------------------------------------------------------------------------
def test_the_song_that_plays_is_taken_out_and_the_one_behind_it_plays(player):
    player = player()
    ids = player.ids()
    player.plays(5.0)
    assert player.service.remove([ids["a"], ids["b"]], ME) is None
    assert player.until(lambda: player.title == "c" and player.state["phase"] == "playing") and player.place < 1.0
    assert player.service.remove([ids["a"]], ME)                             # it is gone already, and that is told
    assert player.press("next", seen=ids["a"], hand=ANOTHER)                 # somebody who still sees it does not step


def test_the_next_song_is_taken_out_and_another_one_moved_there_without_a_word_of_the_one_that_plays(player):
    player = player(seconds=10)
    ids = player.ids()
    player.quiet()
    place = player.state["place"]
    assert player.service.remove([ids["b"]], ME) is None and player.service.move([ids["d"]], ids["c"]) is None
    player.quiet()
    assert player.state["place"] == place and player.title == "a" and player.state["queue"]["count"] == 3
    player.plays(10.5)
    assert player.title == "d" and player.state["phase"] == "playing"
    player.plays(10.0)
    assert player.title == "c"
    assert player.service.move([ids["d"]], "x") and player.service.move([ids["b"]], "")


def test_the_last_song_is_taken_out_and_then_all_of_them(player):
    player = player("ab")
    ids = player.ids()
    player.press("next")
    player.quiet()
    assert player.service.remove([ids["b"]], ME) is None
    player.quiet()
    assert player.title == "a" and not player.state["playing"] and player.state["phase"] == "paused"
    assert player.service.play() is None and player.until(lambda: player.state["phase"] == "playing")
    assert player.service.remove([ids["a"]], ME) is None
    player.quiet()
    assert player.state["phase"] == "empty" and player.state["song"] is None and not player.state["playing"] and player.service.rests
    assert player.service.play() and player.press("next", seen="")
    player.service.add([Song(str(ROOT / "nothing.wav"))], ME)                # and it takes new ones
    assert player.state["song"] is not None


def test_taken_out_at_the_end_of_a_queue_that_repeats_the_first_one_plays(player):
    player = player("ab")
    player.service.set_repeat(ALL)
    player.press("next")
    player.quiet()
    assert player.service.remove([player.ids()["b"]], ME) is None
    assert player.until(lambda: player.title == "a" and player.state["phase"] == "playing")
