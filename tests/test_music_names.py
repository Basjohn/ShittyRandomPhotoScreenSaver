"""Songs in every writing go the whole way of the music's process: the command line, the pipe, the core, the queue, the kept file
and back, and a line in the log. What no writing knows, a name that is no proper text, plays as well (operator, 2 January 2027:
"make sure all languages and unicode characters work")."""
from __future__ import annotations

import os
import shutil

import pytest

pytest.importorskip("core.music_link", reason="the music's process (stage A) is not in this checkout yet")
from core.music_link.words import readable  # noqa: E402
from tests._audio_core import skip_where_it_is_older  # noqa: E402
from tests._music_process import WINDOWS, ControlProgram, house, pytestmark, until  # noqa: E402, F401  (the fixture and the mark are for pytest)

#: The accent is a sign of its own in one of the two, so these are two files that look alike.
NAMES = {
    "Japanese": "さくらの歌 がぎぐ", "Korean": "봄날 노래", "Thai": "เพลงไทย น้ำ", "Hindi": "हिन्दी गीत क्षि", "Arabic": "أغنية عربية",
    "Hebrew": "שיר עברי", "Cyrillic": "Песня Ёжик", "outside the basic plane": "𠮷野家", "an emoji of several signs": "👩‍🚀 👨‍👩‍👧",
    "in one piece": "caf\u00e9", "with a sign of its own": "cafe\u0301", "quotes": "it's 100 % [a] & b;c",
}
#: Windows' names are pairs of bytes and Linux' are bytes, and neither has to be text.
NO_TEXT = "broken \ud83d name" if WINDOWS else os.fsdecode(b"broken \xff\xfe name")


@pytest.fixture
def songs(house):
    """One second of a tone under each of these names, and under one that lies deeper than 260 signs."""
    source = os.path.join(house.songs("one", seconds=1), "one.wav")
    folder = house.folder / "все песни 歌"
    deep = folder.joinpath(*["a folder with a long name, ещё длиннее"] * 8)
    paths = {name: str(folder / f"{text}.wav") for name, text in {**NAMES, "no proper text": NO_TEXT}.items()}
    paths["longer than 260"] = str(deep / "глубоко.wav")
    assert len(paths["longer than 260"]) > 300
    os.makedirs(deep)
    for path in paths.values():
        shutil.copyfile(source, path)
    assert len(os.listdir(folder)) == len(paths)                             # two that look alike are two
    return paths


def test_every_name_plays_is_kept_and_comes_back_as_it_was(house, songs):
    window = house.window()
    paths = list(songs.values())
    assert window.ask("open", paths=paths, play=True)["done"]
    assert until(lambda: window.state and window.state["queue"]["count"] == len(paths))
    window.ask("repeat", repeat="one")
    queue = window.ask("queue", first=0, most=99)["songs"]
    assert [song["path"] for song in queue] == paths and not window.told
    for (name, path), song in zip(songs.items(), queue):
        if name == "no proper text":                                         # the next test
            continue
        assert window.ask("song", song=song["id"])["done"]
        assert until(lambda: window.state["song"]["path"] == path and window.state["phase"] == "playing"
                     and window.state["song"]["length"] == 1.0), (name, window.state["trouble"])
        title = window.state["song"]["title"]
        assert title == readable(title) == readable(os.path.basename(path)[:-4]) and title.encode("utf-8"), name
    assert not [news for news in window.told if news["what"] == "failed"]
    window.ask("song", song=queue[-2]["id"])                                 # the one that is no proper text: kept as the current one
    window.ask("pause")
    last = queue[-2]["id"]
    assert until(lambda: house.kept("place.json").get("entry") == len(paths) - 1 and "queue" in house.kept("place.json"))
    house.close(window)
    assert house.all_gone() and [entry[1] for entry in house.kept("queue.json")["entries"]] == paths
    window = house.window()
    window.need()
    assert window.sees(phase="paused") and window.state["song"]["id"] == last
    assert [song["path"] for song in window.ask("queue", first=0, most=99)["songs"]] == paths


def test_a_name_that_is_no_proper_text_plays(house, songs):
    skip_where_it_is_older()                                                 # one before ABI 21 refuses half a pair
    window = house.window()
    window.ask("open", paths=[songs["no proper text"]], play=True)
    assert until(lambda: window.state["phase"] == "playing" or window.state["trouble"])
    assert window.state["phase"] == "playing" and window.state["song"]["title"] == readable(NO_TEXT)


def test_a_folder_gives_every_name_and_each_that_fails_has_its_line_in_the_log(house, songs):
    folder = os.path.dirname(songs["Japanese"])
    for path in songs.values():
        with open(path, "wb") as file:
            file.write(b"no song at all" * 99)
    window = house.window()
    assert window.ask("open", paths=[folder], play=True)["done"]
    assert until(lambda: len([news for news in window.told if news["what"] == "failed"]) == len(songs))
    assert window.ask("volume", volume=0.3)["done"] and len(house.running()) == 1
    house.close(window)
    assert house.all_gone()
    log = house.log()
    for name, path in songs.items():
        assert readable(os.path.basename(path)) in log or ascii(os.path.basename(path))[1:-1] in log, name


def test_the_control_program_takes_every_name_from_its_command_line(house, songs):
    tool = ControlProgram(house, *songs.values())
    try:
        assert tool.says("paused", "さくらの歌"), tool.heard
        tool.types("queue")
        for name, path in songs.items():
            assert tool.says(f". {readable(path)}\n"), (name, tool.heard)
        tool.types("quit")
        assert tool.process.wait(20) == 0 and house.all_gone()
    finally:
        tool.end()


def test_what_is_no_text_is_readable_all_the_same():
    assert readable("caf\u00e9 𠮷 👩‍🚀") == "caf\u00e9 𠮷 👩‍🚀" and readable("a\ud83db\udcffc") == "a\ufffdb\ufffdc"
