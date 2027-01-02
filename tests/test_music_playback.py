"""``PlaybackService`` with the real engine, in this process and into memory, whose time goes on only when a test says so: no wait,
no process, no device. What its windows make of it stands in ``test_music_process.py``."""
from __future__ import annotations

import sys
import array
import json
import os
import threading
import time
from collections import deque
from types import SimpleNamespace

import pytest

from core.audio.news import wait
from core.smp import SMP_FLAG
from core.utils import atomic_files
from smp.audio import loader
from smp.host import kept, playback
from smp.host.helper import Helper
from smp.host.queue import ALL, HAND, Song
from tests._music_process import ROOT, write_songs

pytestmark = pytest.mark.skipif(not (ROOT / loader.FOLDERS[loader.MODULE_NAME]).is_dir(), reason="this checkout has no audio core")
RATE = 48000
ME, ANOTHER = object(), object()


class Player:
    def __init__(self, folder, songs: str, seconds: float, **more) -> None:
        core = loader.load().module
        self.engine, self.news, self._calls = core.Engine(rate=RATE), [], deque()
        self.service = playback.PlaybackService(self.engine, core, silent=True, changed=lambda: None, moved=lambda: None,
                                                news=lambda what, **more: self.news.append((what, more["title"])),
                                                later=lambda *call: self._calls.append(call), **more)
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

    def quiet_soon(self) -> None:
        while self.service._on_the_way:
            assert wait(self.engine.event(), 5)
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

    def make(songs: str = "abcd", seconds: float = 30.0, **more) -> Player:
        made.append(Player(tmp_path, songs, seconds, **more))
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
    """The engine, and what it was told."""

    def __init__(self, engine, sent: list[int]) -> None:
        self._engine, self._sent, self.wishes = engine, sent, []

    def __getattr__(self, name: str):
        return getattr(self._engine, name)

    def command(self, number: int, kind: str, **wish) -> None:
        self._sent.append(number)
        self.wishes.append({"kind": kind, **wish})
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
    assert player.place == 12.0
    while player.service._format() is None or player.service._on_the_way:    # and never at 0 meanwhile, which a face would show
        assert wait(player.engine.event(), 5)
        player.service.hear()
        assert player.place == 12.0
    player.quiet()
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


# one song behind the other --------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("given", (True, False), ids=("as it is", "control: the next one comes only when this one is over"))
def test_no_gap_is_heard_between_two_songs(player, monkeypatch, given):
    """Every frame of the sound is looked at, from the middle of one song to the middle of the next."""
    if not given:
        monkeypatch.setattr(playback.PlaybackService, "_give_next", lambda self: None)
    player = player("ab", seconds=4)
    player.quiet()
    player.engine.advance(2 * RATE)
    player.service.hear()
    player.quiet()
    sound = player.engine.advance(3 * RATE)
    player.service.hear()
    player.quiet()
    sound += player.engine.advance(1 * RATE)
    assert player.title == "b"
    values = array.array("f", sound) if len(sound) == 4 * RATE * 8 else None
    assert values is not None, len(sound)
    silent, most = 0, 0
    for at in range(0, len(values), 2):                                      # a tone is 0 for one frame, and never for long
        silent = silent + 1 if abs(values[at]) < 1e-6 else 0
        most = max(most, silent)
    assert (most < 10) is given, most


def test_a_song_that_was_measured_is_given_with_its_loudness_and_one_that_was_not_gets_it_later(player):
    player, sent = player("ab"), []
    spy = player.service._engine = _Counting(player.service._engine, sent)
    assert player.until(lambda: len(player.service._files) == 2 and not player.service._asked)
    later = [wish for wish in spy.wishes if wish["kind"] == "measured"]
    assert later and all(wish["measured"]["loudness"] < 0 for wish in later)
    player.press("next")
    player.quiet()
    assert player.title == "b"
    player.press("previous")
    player.quiet()
    again = [wish for wish in spy.wishes if wish["kind"] in ("track", "next") and "path" in wish][-1]
    assert again["measured"]["loudness"] < 0 and player.engine.state()["gain"]


def test_a_library_whose_drive_is_gone_is_not_run_through(player, tmp_path, monkeypatch):
    monkeypatch.setattr(playback, "FAILS_MOST", 5)
    player = player("a")
    player.service.open([Song(str(tmp_path / f"gone {number}.wav")) for number in range(30)], (HAND, ""), play=True, hand=ME)
    assert player.until(lambda: not player.state["playing"])
    assert [what for what, _ in player.news] == ["failed"] * 5 and player.title == "gone 4" and "last 5 songs" in player.state["trouble"]


# the device -----------------------------------------------------------------------------------------------------------------
def test_play_is_never_taken_back_while_the_device_is_still_being_opened(player):
    """The core says "done" before it says "playing". Whoever looks between the two sees a player that stands."""
    player, seen = player("a"), 0
    player.service.pause()
    player.quiet()
    real = player.service._engine
    player.service._engine = _Between(real)
    assert player.service.play() is None
    for _ in range(5):
        player.service.hear()
        assert player.state["playing"] and not player.state["trouble"]
    player.service._engine = real
    for _ in range(100):                                                     # and whatever the real one shows
        player.service.pause()
        player.quiet_soon()
        assert player.service.play() is None
        number = player.service._number
        while True:
            player.service.hear()
            assert player.state["playing"] and not player.state["trouble"]
            state = player.service._state
            done = any(result["of"] == number for result in state["results"])
            if state["phase"] == "playing":
                break
            seen += done
    print(f"seen between the two: {seen} times")


class _Between:
    """The engine in the middle of that step."""

    def __init__(self, engine) -> None:
        self._engine = engine

    def __getattr__(self, name: str):
        return getattr(self._engine, name)

    def state(self) -> dict:
        return {**self._engine.state(), "phase": "paused"}


def test_a_device_that_fails_is_told_and_the_face_shows_play(player):
    """What the core reports of a device that is gone, refuses or goes over to another one. There is none here, so it is said for it."""
    player = player("a")
    real = player.service._engine

    class Gone:
        def __getattr__(self, name):
            return getattr(real, name)

        def state(self):
            state = real.state()
            last = state["results"][-1]["serial"] + 1
            return {**state, "phase": "paused", "results": [*state["results"], {"serial": last, "kind": "output_failed", "of": 1, "reason": "It is gone.",
                                                                                "fault": "device"}]}

    player.service._engine = Gone()
    player.service.hear()
    assert not player.state["playing"] and player.state["trouble"] == "It is gone." and player.state["phase"] == "paused"
    player.service._engine = real
    assert player.service.play() is None and player.state["trouble"] == "" and player.state["playing"]


# songs that end the process -------------------------------------------------------------------------------------------------
def test_what_is_opened_or_measured_is_said_before_and_taken_back_behind_it(player):
    said: list[list[str]] = []
    player = player("ab", doubts=lambda opening, _shunned: said.append(opening))
    ids = player.ids()
    assert said[0] == [ids["a"]] and player.until(lambda: said[-1] == []) and [ids["b"]] in [one[-1:] for one in said]


def _restarted(player, sent: list[int], *killed: str, at: str, place: float = 1.0) -> _Counting:
    """As the next process begins: with what was kept, and the songs over which the one before has died."""
    service, ids = player.service, player.ids()
    service.pause()
    player.quiet()
    service.queue.choose(service.queue.by_id(ids[at]).number)
    assert player.until(lambda: not service._asked)
    service._now = service._next = None
    service._doubted = []
    spy = service._engine = _Counting(player.engine, sent)
    service.begin(place, 8000, [ids[one] for one in killed])
    player.quiet()
    return spy


def _opened(spy: _Counting) -> set[str]:
    return {wish["path"][-5] for wish in spy.wishes if wish.get("path")}


def test_behind_a_death_over_a_song_nothing_is_opened_until_a_hand_acts(player):
    """Two songs that end the process: every start ended over the one or the other, and nobody could open anything else."""
    noted: list[tuple] = []
    player = player("abcd", seconds=3, doubts=lambda *said: noted.append(said))
    service, ids, sent = player.service, player.ids(), []
    spy = _restarted(player, sent, "b", at="b")
    assert player.title == "b" and player.place == 1.0 and not player.state["playing"] and player.state["phase"] == "paused"
    assert player.state["trouble"] == "The player stopped while it was opening b. Play tries it once more."
    assert noted[-1] == ([], [ids["b"]])                                     # and the process behind this one knows it as well
    assert service.seek(2.0, ids["b"]) is None and player.place == 2.0
    service.end_with_this(True)
    service.end_with_this(False)
    assert not _opened(spy)
    assert service.play() is None and player.until(lambda: player.state["phase"] == "playing")
    assert player.title == "b" and player.place >= 2.0 and player.state["trouble"] == "" and noted[-1][1] == []


def test_a_song_that_has_ended_the_process_is_passed_over_until_somebody_wants_it(player):
    player = player("abcd", seconds=3)
    service, ids, sent = player.service, player.ids(), []
    spy = _restarted(player, sent, "b", at="a")
    assert player.title == "a" and player.state["trouble"].endswith("opening b. It is passed over until you pick it.")
    assert not _opened(spy)
    assert service.play() is None and player.state["trouble"] == ""
    player.plays(4.0)
    assert player.title == "c" and "b" not in _opened(spy)                   # by itself from a to c
    assert player.press("previous") is None and player.title == "a"          # and by hand over it, both ways
    assert player.press("next") is None and player.title == "c" and "b" not in _opened(spy)
    assert service.choose_song(ids["b"], ME) is None and player.until(lambda: player.state["phase"] == "playing")
    assert player.title == "b" and "b" in _opened(spy)
    spy = _restarted(player, sent, "a", "b", at="a")
    assert player.state["trouble"].endswith("opening a or b. Play tries a once more.")
    assert player.press("next") is None and player.title == "c" and player.state["trouble"] == ""
    assert player.until(lambda: "c" in _opened(spy)) and not _opened(spy) & {"a", "b"}
    spy = _restarted(player, sent, "a", "b", "c", "d", at="d")
    assert player.title == "d" and not _opened(spy)
    assert service.play() is None and player.until(lambda: player.state["phase"] == "playing")


@pytest.mark.parametrize(("do", "at", "killed"), (("next", "a", "b"), ("previous", "b", "a")))
def test_a_step_to_nothing_but_a_song_that_is_passed_over_leaves_everything_where_it_is(player, do, at, killed):
    """The face showed the song that was passed over, and the other one played on."""
    player = player("ab", seconds=30)
    _restarted(player, [], killed, at=at)
    assert player.service.play() is None and player.until(lambda: player.state["phase"] == "playing")
    assert player.press(do) == ("This is the last song." if do == "next" else None) and player.title == at


# the helpers ----------------------------------------------------------------------------------------------------------------
def test_what_nobody_wants_any_more_keeps_nobody_waiting():
    helper, gate, did = Helper("a test"), threading.Event(), []
    begun = threading.Event()
    try:
        helper.submit("dead", lambda: (begun.set(), gate.wait(20), did.append("dead")))
        helper.submit("dropped", lambda: did.append("dropped"))
        helper.submit("good", lambda: did.append("good"))
        assert begun.wait(5)
        helper.leave("dropped")
        assert did == []                                                     # one behind the other
        helper.leave("dead")
        _soon(lambda: did == ["good"])
        gate.set()
        _soon(lambda: did == ["good", "dead"])
        helper.submit("more", lambda: did.append("more"))
        _soon(lambda: did[-1] == "more")
    finally:
        gate.set()
        helper.close()
    _soon(lambda: not [thread for thread in threading.enumerate() if thread.name == "a test"])


def _soon(condition) -> None:
    end = time.monotonic() + 5
    while not condition():
        assert time.monotonic() < end
        time.sleep(0.005)


# what is kept ---------------------------------------------------------------------------------------------------------------
def test_a_queue_that_could_not_be_written_is_written_with_the_next_try_and_nobody_is_told_before_that_all_is_well(tmp_path, monkeypatch):
    told: list[str] = []
    store, write, refuses = kept.Kept(tmp_path, told.append), kept.atomic_write_bytes, ["queue.json"]

    def writes(file, data, **how) -> None:
        if file.name in refuses:
            raise OSError("somebody has it open")
        write(file, data, **how)

    monkeypatch.setattr(kept, "atomic_write_bytes", writes)
    for step in range(3):                                                    # the first with the queue, the others with its place only
        store.write({"name": "new"} if step == 0 else None, {"place": step}).result(5)
        assert told == [kept.NO_FOLDER] and store.owes and not list(tmp_path.iterdir())
    refuses.clear()
    store.write(None, {"place": 3}).result(5)
    assert told == [kept.NO_FOLDER, ""] and not store.owes
    assert json.loads((tmp_path / "queue.json").read_text())["name"] == "new" and json.loads((tmp_path / "place.json").read_text())["place"] == 3
    store.close(None, {"place": 3})


def test_the_queue_is_flushed_to_the_disk_and_its_place_is_not(tmp_path, monkeypatch):
    flushed: list[int] = []
    monkeypatch.setattr(atomic_files, "os", SimpleNamespace(**{**vars(os), "fsync": flushed.append}))
    store = kept.Kept(tmp_path, lambda _said: None)
    store.write(None, {"place": 1}).result(5)
    assert not flushed
    store.write({"name": "new"}, {"place": 1}).result(5)
    assert len(flushed) == (1 if os.name == "nt" else 2)                     # Linux: the folder's own list as well
    store.close(None, {"place": 1})
