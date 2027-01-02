"""The queue of the player's process (``smp/host/queue.py``): which song comes next, by itself and by hand, and the way back.
Plain Python, no process and no sound. Songs are single letters here."""
from __future__ import annotations

import json
from collections import Counter

import pytest

from smp.host.queue import ALL, OFF, ONE, QueueController, Song


def _queue(songs: str, *, repeat: str = OFF, shuffled: bool = False) -> QueueController:
    queue = QueueController()
    queue.repeat = repeat
    queue.set_shuffled(shuffled)
    queue.open(Song(one) for one in songs)
    return queue


def _now(queue: QueueController) -> str:
    return queue.current.song.path


def _round(queue: QueueController) -> str:
    """What is heard from here until the queue stands at its beginning again."""
    heard = _now(queue)
    while queue.go_on():
        heard += _now(queue)
    return heard


def _again(queue: QueueController) -> QueueController:
    """The same queue after a restart."""
    other = QueueController()
    other.restore(json.loads(json.dumps(queue.record())), queue.current and queue.current.number)
    return other


def test_in_order_to_the_end_and_then_at_its_beginning():
    queue = _queue("abc")
    assert queue.following().song.path == "b" and _now(queue) == "a"            # looking moves nothing
    assert _round(queue) == "abc" and _now(queue) == "a"
    assert not _queue("").go_on() and _queue("").next() is None and _queue("").previous() is None


def test_a_hand_gets_no_song_behind_the_last_and_none_before_the_first():
    queue = _queue("ab")
    assert queue.previous() is None and _now(queue) == "a"
    assert queue.next().song.path == "b"
    assert queue.next() is None and _now(queue) == "b"                          # the music goes on
    queue.repeat = ALL
    assert queue.next().song.path == "a"
    assert _queue("ab", repeat=ALL).previous().song.path == "b"


def test_repeating_one_song_is_for_its_end_and_not_for_a_hand():
    queue = _queue("abc", repeat=ONE)
    assert queue.following() is queue.current and queue.go_on() and _now(queue) == "a"
    assert queue.next().song.path == "b" and queue.go_on() and _now(queue) == "b"
    assert queue.previous().song.path == "a"


@pytest.mark.parametrize("shuffled", (False, True))
def test_previous_goes_back_the_way_it_came_and_next_forward_again(shuffled):
    queue = _queue("abcdefgh", repeat=ALL, shuffled=shuffled)
    way = [queue.current]
    for step in range(20):                                                      # over the end of a round as well
        if step == 5:
            queue.choose(2)
        else:
            queue.go_on()
        way.append(queue.current)
    assert [queue.previous() for _ in way[1:]] == way[-2::-1]
    assert [queue.next() for _ in way[1:]] == way[1:]


def test_one_song_twice_is_two_entries_and_an_entry_is_one_of_its_own_queue_only():
    queue = _queue("aa")
    first, second = queue.page(0, 9)
    assert first.number != second.number and queue.id_of(first) != queue.id_of(second)
    assert queue.by_id(queue.id_of(second)) is second
    old = queue.id_of(first)
    queue.open([Song("a")])
    assert queue.by_id(old) is None and queue.by_id("") is None and queue.by_id(f"{queue.name}.x") is None


def test_shuffled_every_song_comes_once_and_every_time_in_another_order():
    songs = "abcdefghijklmnopqrstuvwxyz"
    queue = _queue(songs, repeat=ALL, shuffled=True)
    rounds = []
    for _ in range(3):
        heard = ""
        for _ in songs:
            heard += _now(queue)
            queue.go_on()
        rounds.append(heard)
    assert all(sorted(one) == list(songs) for one in rounds) and len({*rounds, songs}) == 4
    assert all(before[-1] != after[0] for before, after in zip(rounds, rounds[1:]))
    assert _round(_queue(songs, shuffled=True)) != _round(_queue(songs, shuffled=True))


def test_no_song_is_played_twice_in_a_row_where_two_rounds_meet():
    for _ in range(50):                                                         # of two songs one order in two would do it
        queue = _queue("ab", repeat=ALL, shuffled=True)
        heard = "".join(_now(queue) for _ in range(8) if queue.go_on())
        assert "aa" not in heard and "bb" not in heard


def test_a_song_that_is_there_twice_is_not_simply_played_twice_in_a_row():
    together = sum("aa" in _round(_queue("abcdefgha", shuffled=True)) for _ in range(200))
    assert together < 100                                                       # by chance about 44; by the path alone all


def test_a_song_that_is_added_moves_no_other_and_is_heard_in_this_round():
    for _ in range(40):
        queue = _queue("abcdefgh", shuffled=True)
        order, twin = _round(_again(queue)), _again(queue)
        for _ in range(4):
            queue.go_on()
        queue.add([Song("x"), Song("y")])
        rest = _round(queue)
        assert Counter(rest) == Counter(order[4:] + "xy")                       # those whose place was over come last
        assert rest.replace("x", "").replace("y", "") == order[4:]
        twin.add([Song("x"), Song("y")])
        assert _round(twin).replace("x", "").replace("y", "") == order


def test_more_songs_while_the_latecomers_play_are_heard_too():
    for _ in range(40):
        queue = _queue("ab", shuffled=True)
        queue.go_on()
        queue.add(Song(one) for one in "cdef")
        heard = _now(queue)
        while queue.go_on():
            heard += _now(queue)
            if len(heard) == 4:
                queue.add([Song("g"), Song("h")])
        assert sorted(heard[1:]) == list("cdefgh")


def test_shuffle_begins_with_the_song_that_plays_and_ends_where_it_is():
    queue = _queue("abcdef")
    queue.go_on()
    queue.set_shuffled(True)
    assert _now(queue) == "b" and sorted(_round(_again(queue))) == list("abcdef")
    queue.go_on()
    here = _now(queue)
    queue.set_shuffled(False)
    assert _round(queue) == "abcdef"["abcdef".index(here):]


def test_a_song_picked_by_hand_in_a_shuffled_queue_leaves_none_out():
    queue = _queue("abcdef", shuffled=True)
    queue.go_on()
    queue.choose(5)
    assert _now(queue) == "e" and sorted(_round(queue)) == list("abcdef")
    assert queue.choose(99) is None


def test_a_restart_goes_on_in_the_same_order():
    for queue in (_queue("abcdefgh", shuffled=True), _queue("abc", repeat=ONE), _queue("")):
        queue.go_on()
        again = _again(queue)
        assert again.record() == queue.record() and again.current == queue.current
        assert queue.repeat == ONE or _round(again) == _round(queue) if len(queue) else again.current is None
    queue = _queue("ab")
    queue.add([Song("c")])
    again = _again(queue)
    again.add([Song("d")])
    assert [entry.number for entry in again.page(0, 9)] == [1, 2, 3, 4]         # no number comes again


def test_the_librarys_number_is_the_songs_identity_where_there_is_one():
    """A file that was moved keeps its place in the order."""
    def order(folder: str) -> list[str]:
        queue = _queue("", shuffled=True)
        queue.open(Song(f"{folder}/{one}", library=one) for one in "abcdefgh")
        record = queue.record()
        queue.restore({**record, "round": [7, 0, 0, []]}, None)
        heard = [queue.current.song.library]
        while queue.go_on():
            heard.append(queue.current.song.library)
        return heard

    assert order("here") == order("there") != sorted(order("here"))


@pytest.mark.parametrize("fault", ({"entries": [[1, 2, None]]}, {"entries": [[9, "a", None]]}, {"round": [1, 2]}, {"repeat": "no"},
                                   {"name": ""}, {"entries": [[1, "a", None], [1, "b", None]]}, {"last": None}))
def test_what_is_no_queue_is_refused_and_changes_nothing(fault):
    queue = _queue("abc")
    before = queue.record()
    with pytest.raises((ValueError, TypeError)):
        queue.restore({**before, **fault}, 1)
    assert queue.record() == before and _now(queue) == "a"


def test_a_great_queue_is_no_work_to_walk_through():
    """The order is made once, and not for every step."""
    queue = _queue("", repeat=ALL, shuffled=True)
    queue.open(Song(str(number)) for number in range(20_000))
    made = []
    ranks = queue._ranks
    queue._ranks = lambda turn: made.append(turn) or ranks(turn)
    for _ in range(500):
        queue.following()
        queue.go_on()
    assert not made
