"""Collects real songs with their covers for the release showcase, while the operator plays them.

    PY tools/showcase_songs.py                 # until Ctrl+C, or 40 songs
    PY tools/showcase_songs.py --list

It only reads what Windows says is playing, through the app's own reader: it plays nothing, presses no key and opens no
sound device. Each new song costs one small picture on D:. A song counts once title, artist, album and cover have been
the same for two looks, for a cover arrives after its title. Advertisements have no album and are left out.

What it collects stays on this machine (``.artifacts/evidence/media/showcase_songs``, never in Git): covers belong to
their makers. Delete a picture there and its song is not used any more."""
from __future__ import annotations

import argparse
import io
import json
import sys
import time
from pathlib import Path
from typing import Callable

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tools import artifact_paths  # noqa: E402

LIST_NAME = "songs.json"
SMALLEST_COVER = 200


def folder() -> Path:
    return artifact_paths.EVIDENCE_ROOT / "media" / "showcase_songs"


def collected(where: Path | None = None) -> list[dict]:
    """The songs whose cover is still there, as ``showcase_data.songs`` tells them, each with its ``cover_file``."""
    where = where or folder()
    try:
        rows = json.loads((where / LIST_NAME).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    return [{**row, "cover_file": str(where / row["cover_file"])} for row in rows if (where / row["cover_file"]).is_file()]


class Collector:
    def __init__(self, where: Path) -> None:
        self.where = where
        self._last: tuple | None = None

    def look(self, track) -> str | None:
        """One look at what plays; the song's title when it was new and is kept now."""
        from PIL import Image

        if track is None or not (track.title and track.artist and track.album and track.artwork and track.duration_ms):
            self._last = None
            return None
        seen, self._last = self._last, (track.title, track.artist, track.album, track.artwork)
        if seen != self._last:
            return None
        rows = [{**row, "cover_file": Path(row["cover_file"]).name} for row in collected(self.where)]
        if any((row["title"], row["artist"]) == (track.title, track.artist) for row in rows):
            return None
        picture = Image.open(io.BytesIO(track.artwork)).convert("RGB")
        if min(picture.size) < SMALLEST_COVER:
            return None
        self.where.mkdir(parents=True, exist_ok=True)
        number = 1
        while (self.where / f"{number:03d}.png").exists():
            number += 1
        picture.save(self.where / f"{number:03d}.png")
        rows.append({"title": track.title, "artist": track.artist, "album": track.album,
                     "seconds": round(track.duration_ms / 1000), "at": round(0.30 + 0.07 * (number % 7), 2),
                     "cover_file": f"{number:03d}.png"})
        (self.where / LIST_NAME).write_text(json.dumps(rows, indent=1, ensure_ascii=False), encoding="utf-8")
        return track.title


def collect(read: Callable[[], object], *, where: Path, wanted: int, seconds: float, every: float = 1.0,
            notify: Callable[[str], None] = print) -> int:
    collector, until = Collector(where), time.monotonic() + seconds
    while len(collected(where)) < wanted and time.monotonic() < until:
        title = collector.look(read())
        if title:
            notify(f"{len(collected(where)):3d}  {title}")
        time.sleep(every)
    return len(collected(where))


def main(argv=None) -> int:
    from tools.showcase_core import speak_plainly

    speak_plainly()
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--provider", default="spotify")
    parser.add_argument("--songs", type=int, default=40, help="stop once so many are kept")
    parser.add_argument("--seconds", type=float, default=3600.0, help="stop after this long")
    parser.add_argument("--list", action="store_true")
    args = parser.parse_args(argv)
    if args.list:
        for row in collected():
            print(f"{Path(row['cover_file']).name}  {row['artist']} - {row['title']}")
        return 0
    from core.media.media_controller import create_media_controller
    from core.threading.manager import ThreadManager

    threads = ThreadManager()
    controller = create_media_controller(threads, app_filter=args.provider)
    print(f"Play songs and skip on after about three seconds each. Kept in {folder()}. Ctrl+C ends it.", flush=True)
    try:
        collect(controller.get_current_track, where=folder(), wanted=args.songs, seconds=args.seconds,
                notify=lambda text: print(text, flush=True))
    except KeyboardInterrupt:
        pass
    finally:
        controller.retire()
        threads.shutdown()
    print(f"{len(collected())} songs are ready for the showcase")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
