"""Collecting real songs for the showcase (``tools/showcase_songs.py``): what counts as a song, and what is kept."""
from __future__ import annotations

import io
from types import SimpleNamespace

import pytest
from PIL import Image

from tools import showcase_songs


def _cover(colour, size=300) -> bytes:
    held = io.BytesIO()
    Image.new("RGB", (size, size), colour).save(held, "JPEG")
    return held.getvalue()


def _track(title="One", cover=None, **own):
    return SimpleNamespace(**{"title": title, "artist": "Somebody", "album": "A Record", "duration_ms": 201_000,
                              "artwork": cover or _cover("red"), **own})


def test_a_song_is_kept_once_and_only_when_two_looks_agree(tmp_path):
    collector = showcase_songs.Collector(tmp_path)
    assert collector.look(_track()) is None                                  # its cover may still be the last song's
    assert collector.look(_track(cover=_cover("blue"))) is None
    assert collector.look(_track(cover=_cover("blue"))) == "One"
    assert collector.look(_track(cover=_cover("blue"))) is None              # kept already
    (song,) = showcase_songs.collected(tmp_path)
    assert (song["title"], song["artist"], song["album"], song["seconds"]) == ("One", "Somebody", "A Record", 201)
    red, _green, blue = Image.open(song["cover_file"]).getpixel((5, 5))
    assert blue > 200 > red


@pytest.mark.parametrize("nothing", [None, _track(album=""), _track(artwork=None), _track(duration_ms=None),
                                     _track(cover=_cover("red", 64))])
def test_what_is_no_song_or_has_no_real_cover_is_left_out(tmp_path, nothing):
    collector = showcase_songs.Collector(tmp_path)
    assert [collector.look(nothing) for _look in range(3)] == [None] * 3
    assert showcase_songs.collected(tmp_path) == []


def test_a_deleted_cover_takes_its_song_away_and_the_rest_stay(tmp_path):
    collector = showcase_songs.Collector(tmp_path)
    for title in ("One", "Two"):
        collector.look(_track(title))
        collector.look(_track(title))
    (tmp_path / "001.png").unlink()
    assert [song["title"] for song in showcase_songs.collected(tmp_path)] == ["Two"]
    for _look in range(2):
        collector.look(_track("Three"))
    assert [song["title"] for song in showcase_songs.collected(tmp_path)] == ["Two", "Three"]
