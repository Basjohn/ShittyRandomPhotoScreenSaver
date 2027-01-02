"""The music's process steered by words, until the player has a face (``Music_Process.md``, 8 D). Text only, through the same
client as every window of ours, and as one of them: the music ends when this does, if nobody else is there.

    python tools/music_control.py FILE_OR_FOLDER ...     opens them; then type a word: play, pause, next, previous,
                                                         seek 90, volume 0.5, add PATH, queue, song 3, move 3 1, remove 2,
                                                         repeat all, shuffle on, quit

Somebody has to sit in front of it: where its input is no terminal, or its desktop is none of the user's, the process it starts
plays into memory, and it says Play to no process that can be heard.
"""
from __future__ import annotations

import argparse
import sys
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from PySide6.QtCore import QCoreApplication, QObject, Qt, Signal

from core.music_link.client import MusicClient
from core.music_link.words import PAGE_MOST, place_now, readable
from core.product import PLAYER
from core.running_apps import RunningApps

SILENT = "--app-sounds=off"


class Control(QObject):
    typed = Signal(str)

    def __init__(self, paths: list[str], *, heard: bool) -> None:
        super().__init__()
        self._heard, self._said, self._queue = heard, "", []
        self._link = RunningApps("Tool")                     # no product: nobody pauses for it
        self._link.start()
        self.client = MusicClient(PLAYER, self._link)
        self.client.changed.connect(self._show)
        self.client.answered.connect(self._answer)
        self.client.news.connect(lambda news: print(f"  {news['what']}: {news.get('title', '')} {news.get('reason', '')}".rstrip(), flush=True))
        self.typed.connect(self.do, Qt.ConnectionType.QueuedConnection)
        self.client.send("open", paths=paths, play=False) if paths else self.client.need()
        threading.Thread(target=self._listen, daemon=True).start()

    def _listen(self) -> None:
        for line in sys.stdin:
            self.typed.emit(line.strip())
        self.typed.emit("quit")

    def do(self, line: str) -> None:
        word, _, rest = line.partition(" ")
        send = self.client.send
        try:
            if word == "quit":
                QCoreApplication.quit()
            elif word == "play" and not self._may_play():
                pass
            elif word in ("play", "pause", "next", "previous"):
                send(word)
            elif word == "seek":
                send("seek", place=float(rest))
            elif word == "volume":
                send("volume", volume=float(rest))
            elif word == "add":
                send("add", paths=[rest.strip('"')])
            elif word == "repeat":
                send("repeat", repeat=rest)
            elif word == "shuffle":
                send("shuffle", on=rest == "on")
            elif word == "queue":
                send("queue", first=0, most=PAGE_MOST)
            elif word == "song":
                if self._may_play():
                    send("song", song=self._id(rest))
            elif word == "remove":
                send("remove", songs=[self._id(rest)])
            elif word == "move":
                which, _, before = rest.partition(" ")
                send("move", songs=[self._id(which)], before=self._id(before) if before else "")
            elif word:
                print("  play, pause, next, previous, seek SECONDS, volume 0..1, add PATH, queue, song NUMBER, move NUMBER [BEFORE], "
                      "remove NUMBER, repeat off|all|one, shuffle on|off, quit")
        except ValueError:
            print(f"  {rest!r} is no number")
        except IndexError:
            print("  say queue first: the numbers are those of the last list")

    def _may_play(self) -> bool:
        if self._heard or self.client.state and self.client.state["silent"]:
            return True
        print("  nobody sits in front of this: it plays only where nobody hears it")
        return False

    def _id(self, number: str) -> str:
        return self._queue[max(0, int(number) - 1)]

    def _answer(self, _n: int, answer: dict) -> None:
        if not answer["done"]:
            print(f"  refused: {answer['reason']}")
        if "songs" in answer:
            self._queue = [song["id"] for song in answer["songs"]]
            for number, song in enumerate(answer["songs"], 1):
                print(f"  {number}. {readable(song['path'])}", flush=True)

    def _show(self) -> None:
        state, client = self.client.state, self.client
        said = client.presence + (f": {client.reason}" if client.reason else "")
        if state and state["song"]:
            at = round(place_now(state, time.perf_counter_ns()))
            said += f", {state['phase']} {state['song']['title']} {at // 60}:{at % 60:02d}, volume {state['volume']:.2f}"
            said += f", {state['trouble']}" if state["trouble"] else ""
            said += ", silent" if state["silent"] else ""
        if said != self._said:
            self._said = said
            print(said, flush=True)

    def close(self) -> None:
        self.client.retire(failed=False)
        self._link.close()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--memory", action="store_true", help="the process it starts plays into memory: no device, no sound")
    parser.add_argument("--log-dir", help="where the process it starts writes its log, in place of the usual folder")
    parser.add_argument("paths", nargs="*", help="files and folders, opened but not played before you type play")
    args = parser.parse_args()
    # Also where the answers are read by another program, and a name may be in any writing, or be no text at all.
    sys.stdout.reconfigure(encoding="utf-8", errors="replace", line_buffering=True)
    heard = not args.memory and sys.stdin is not None and sys.stdin.isatty()
    if heard and sys.platform == "win32":
        from tools.private_desktop import on_the_users_desktop

        heard = on_the_users_desktop()
    if not heard and SILENT not in sys.argv:
        sys.argv.append(SILENT)                              # handed on to the process
    app = QCoreApplication(sys.argv[:1])
    control = Control(args.paths, heard=heard)
    try:
        return app.exec()
    finally:
        control.close()


if __name__ == "__main__":
    raise SystemExit(main())
