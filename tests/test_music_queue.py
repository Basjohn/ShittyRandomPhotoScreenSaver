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


@pytest.mark.parametrize("fault", ({"entries": [[1, 2, None, 1]]}, {"entries": [[9, "a", None, 1]]}, {"entries": [[1, "a", None, 0]]}, {"round": [1, 2]}, {"repeat": "no"},
                                   {"name": ""}, {"entries": [[1, "a", None, 1], [1, "b", None, 1]]}, {"last": None}))
def test_what_is_no_queue_is_refused_and_changes_nothing(fault):
    queue = _queue("abc")
    before = queue.record()
    with pytest.raises((ValueError, TypeError)):
        queue.restore({**before, **fault}, 1)
    assert queue.record() == before and _now(queue) == "a"


def _page(queue: QueueController) -> str:
    return "".join(entry.song.path for entry in queue.page(0, 99))


def _numbers(queue: QueueController, songs: str) -> list[int]:
    return [entry.number for song in songs for entry in queue.page(0, 99) if entry.song.path == song]


def test_what_is_taken_out_is_gone_and_every_other_entry_keeps_its_number():
    queue = _queue("abcde")
    numbers = {entry.song.path: entry.number for entry in queue.page(0, 9)}
    queue.next()
    before = queue.mark
    assert queue.remove(_numbers(queue, "ad")) and _now(queue) == "b" and _page(queue) == "bce" and queue.mark != before
    assert {entry.song.path: entry.number for entry in queue.page(0, 9)} == {song: numbers[song] for song in "bce"}
    assert queue.previous() is None                                             # the way back is without it, too
    queue.add([Song("f")])
    assert _numbers(queue, "f") == [6] and _round(queue) == "bcef"
    before = queue.mark
    assert queue.remove([1, 77]) and queue.mark == before and _again(queue).record() == queue.record()


def test_the_current_song_is_taken_out_and_what_was_behind_it_is_the_current_one():
    queue = _queue("abcdef")
    queue.next()
    assert queue.remove(_numbers(queue, "bc")) and _now(queue) == "d"
    assert queue.previous().song.path == "a" and queue.next().song.path == "d"
    queue.previous()
    assert queue.remove(_numbers(queue, "a")) and _now(queue) == "d"            # the way led on to it
    queue.choose(_numbers(queue, "f")[0])
    assert not queue.remove(_numbers(queue, "f")) and _now(queue) == "d"        # there was none behind it: at the beginning
    queue.repeat = ALL
    queue.choose(_numbers(queue, "e")[0])
    assert queue.remove(_numbers(queue, "e")) and _now(queue) == "d"
    assert not queue.remove(_numbers(queue, "d")) and queue.current is None and len(queue) == 0
    queue.add([Song("x")])
    assert _now(queue) == "x"


def test_taken_out_of_a_shuffled_queue_the_others_stay_where_they_are():
    for _ in range(40):
        queue = _queue("abcdefgha", shuffled=True)                              # one song twice, and the first of the two goes
        order = [entry.number for entry in (queue._entries[number] for number in queue._in_order())]
        for _ in range(3):
            queue.go_on()
        queue.add([Song("x")])
        gone, here = {1, order[4], order[3]}, order[3]
        assert queue.current.number == here
        heard = [queue.current.number] if queue.remove(gone) else []
        while queue.go_on():
            heard.append(queue.current.number)
        assert [number for number in heard if number != 10] == [number for number in order[4:] if number not in gone]
        assert heard.count(10) == 1


def test_a_latecomer_that_is_taken_out_leaves_nothing_behind():
    for _ in range(20):
        queue = _queue("abcd", shuffled=True)
        for _ in range(3):
            queue.go_on()
        queue.add(Song(one) for one in "xyz")
        late = queue.record()["round"][3]
        if late:
            break
    assert late and queue.remove(late) and queue.record()["round"][3] == []


def test_taken_out_as_the_last_of_a_shuffled_round_another_round_begins():
    queue = _queue("abcd", shuffled=True, repeat=ALL)
    for _ in range(3):
        queue.go_on()
    last = queue.current.number
    assert queue.remove([last]) and queue.current.number != last
    heard = {_now(queue)}
    for _ in range(2):
        queue.go_on()
        heard.add(_now(queue))
    assert len(heard) == 3


def test_moved_entries_stand_where_they_were_put_and_are_heard_there():
    queue = _queue("abcdef")
    queue.next()
    before = queue.mark
    queue.move(_numbers(queue, "fd"), _numbers(queue, "c")[0])
    assert _page(queue) == "abfdce" and _now(queue) == "b" and queue.mark != before and _round(_again(queue)) == "bfdce"
    assert queue.previous().song.path == "a"
    queue.move(_numbers(queue, "a"), None)                                      # the current one goes to the end
    assert _page(queue) == "bfdcea" and _now(queue) == "a" and queue.following() is None
    queue.move(_numbers(queue, "fd"), _numbers(queue, "d")[0])                  # before one that is moved itself: it stays
    assert _page(queue) == "bfdcea" and _again(queue).record() == queue.record()
    before = queue.mark
    queue.move([77], None)
    queue.move(_numbers(queue, "a"), None)
    assert queue.mark == before


def test_a_song_moved_behind_the_current_one_is_the_next_also_after_going_back():
    queue = _queue("abcd")
    queue.next()
    queue.previous()
    assert queue.following().song.path == "b"
    queue.move(_numbers(queue, "d"), _numbers(queue, "b")[0])
    assert queue.following().song.path == "d" and _round(queue) == "adbc"


def test_moved_in_a_shuffled_queue_nothing_changes_of_what_is_heard():
    queue = _queue("abcdea", shuffled=True)
    queue.go_on()
    order = [entry.number for entry in queue.page(0, 9)]
    plain = _again(queue)
    queue.move([6, order[2]], order[0])                                         # one song twice, and the two change places
    heard = [[], []]
    for which, one in enumerate((queue, plain)):
        for _ in range(4):
            one.go_on()
            heard[which].append(one.current.number)
    assert heard[0] == heard[1]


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
    queue.choose(1)
    queue._way.append(queue._in_order()[-1])                                     # on the last song, where the next round is made
    queue._here += 1
    made.clear()
    for _ in range(20):
        ahead = queue.following()
    assert queue.go_on() and queue.current is ahead and queue.following()
    assert len(made) <= 2                                                        # once, or twice if the same song would come again
