"""Files and folders that are to be played: which songs are in them, and what was left out. It reads folders, which may lie on a
drive that sleeps, so it runs on the helper that reads and never on the thread that decides."""
from __future__ import annotations

import os
import re
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field

from smp.host.queue import Song

#: What the audio core plays, by the ends of their names.
MUSIC = frozenset("aac aif aifc aiff ape flac m4a m4b mp3 mp4 oga ogg opus wav wv".split())
#: Music as well, but not for us yet. Covers, logs and texts beside the songs are nothing a listener misses.
OTHER_MUSIC = frozenset("ac3 aa aax amr au dff dsf dts mid midi mka mpc ra shn spx tak tta wma".split())
#: So many of those that were left out are named.
NAMED = 5


@dataclass
class Found:
    songs: list[Song] = field(default_factory=list)
    #: How many were left out, the first of them, and for how many of these files we know the kind and cannot play it.
    left: int = 0
    names: list[str] = field(default_factory=list)

    def leave(self, path: str) -> None:
        self.left += 1
        if len(self.names) < NAMED:
            self.names.append(path)


def find(paths: Iterable[str], over: Callable[[], bool] = lambda: False) -> Found:
    """The songs, as they were named. A folder gives its own in the order of their names, then those of its folders. A file
    that somebody names is taken whatever it is called, as long as it is there. ``over``: nobody wants it any more."""
    found, seen = Found(), set()
    for path in paths:
        if over():
            break
        if os.path.isdir(path):
            _walk(path, found, seen, over)
        elif os.path.isfile(path) and _kind(path) not in OTHER_MUSIC:
            found.songs.append(Song(path))
        else:
            found.leave(path)
    return found


def _walk(top: str, found: Found, seen: set[str], over: Callable[[], bool]) -> None:
    folders = [top]
    while folders and not over():
        folder = folders.pop()
        real = os.path.normcase(os.path.realpath(folder))
        if real in seen:                                     # a link that leads back to where it stands
            continue
        seen.add(real)
        try:
            with os.scandir(folder) as entries:
                inside = sorted(entries, key=lambda entry: _in_order(entry.name))
        except OSError:
            found.leave(folder)
            continue
        below = []
        for entry in inside:
            try:
                is_folder = entry.is_dir()
            except OSError:
                is_folder = False
            if is_folder:
                below.append(entry.path)
            elif (kind := _kind(entry.name)) in MUSIC:
                found.songs.append(Song(entry.path))
            elif kind in OTHER_MUSIC:
                found.leave(entry.path)
        folders += reversed(below)


def _kind(name: str) -> str:
    return os.path.splitext(name)[1][1:].lower()


def _in_order(name: str) -> list[tuple[int, int, str]]:
    """As a person sorts them: 2 comes before 10, and capital letters change nothing."""
    return [(0, int(part), "") if part.isdecimal() else (1, 0, part) for part in re.split(r"(\d+)", name.casefold()) if part]
