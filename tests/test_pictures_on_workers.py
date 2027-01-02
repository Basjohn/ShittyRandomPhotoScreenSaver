"""A worker that reads a picture never stops the GUI thread that builds a card (2 Jan 2027: the saver stood still at its
start, a wallpaper's header being read at that moment; 30 Aug 2026 twice, with a cover).

Qt holds one lock for all its image formats while it looks at a device to tell its format. A device made in Python is asked
through Python, which the GUI thread holds while it builds a QML card and waits for that same lock."""
from __future__ import annotations

import io
import os
from pathlib import Path
import re
import subprocess
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]
SECONDS = 4.0


def _cards_beside(work, pictures: list[bytes], folder: Path) -> None:
    """In a process of its own: build cards for a while, beside three threads that read pictures."""
    import faulthandler
    import threading
    import time

    from PySide6.QtWidgets import QApplication
    app = QApplication([])
    from rendering.quick.scene_controller import QuickSceneFactory
    from rendering.quick.widgets.family_binder import MediaFamilyAdapter
    shadow = dict(enabled=True, text_enabled=True, soft_text_on_light_themes=True, header_enabled=True, color=[0, 0, 0, 200],
                  blur_radius=12.0, text_opacity=0.5, frame_opacity=0.5, direction="SE", frame_extra_offset=2.0,
                  text_extra_offset=1.0)
    factory, adapter, over, read = QuickSceneFactory(), MediaFamilyAdapter(), threading.Event(), [0]

    def reads() -> None:
        while not over.is_set():
            for number, data in enumerate(pictures):
                assert work(data, folder / f"{number}") is not None
                read[0] += 1

    readers = [threading.Thread(target=reads, daemon=True) for _ in range(3)]
    for reader in readers:
        reader.start()
    built, end = 0, time.monotonic() + SECONDS
    while time.monotonic() < end:
        faulthandler.dump_traceback_later(10.0, exit=True)          # a standstill names both its threads
        model = adapter.presentation_model(widget_id="media", widgets_config={"media": {}}, shadow_values=shadow,
                                           runtime_generation=0)
        factory.create_ordinary_widget_family("media", {"mediaModel": model}, factory._engine.rootContext()).deleteLater()
        app.processEvents()
        built += 1
    faulthandler.cancel_dump_traceback_later()
    over.set()
    for reader in readers:                                          # each takes its last cover's file away
        reader.join()
    print(f"built={built} read={read[0]}", flush=True)
    os._exit(0 if built > 10 and read[0] > 10 else 3)


def _pictures(folder: Path) -> list[bytes]:
    from PIL import Image
    pictures = []
    for number, kind in enumerate(("JPEG", "PNG", "WEBP")):
        out = io.BytesIO()
        Image.effect_noise((320, 200), 40).convert("RGB").save(out, kind)
        pictures.append(out.getvalue())
        (folder / f"{number}").write_bytes(pictures[-1])
    return pictures


@pytest.mark.parametrize("what", ("cover", "wallpaper"))
def test_a_picture_read_on_a_worker_never_stops_the_cards(what, tmp_path):
    try:
        done = subprocess.run([sys.executable, "-m", "tests.test_pictures_on_workers", what, str(tmp_path)], cwd=ROOT,
                              timeout=30, capture_output=True, text=True)
    except subprocess.TimeoutExpired as stood:          # it has named its threads, but cannot end by itself
        pytest.fail("the cards stood still:\n" + (stood.stderr or b"").decode(errors="replace")[-3000:])
    assert done.returncode == 0, done.stdout[-500:] + done.stderr[-3000:]


def test_no_product_module_gives_qts_reader_a_device_made_in_python():
    told = []
    for top in ("core", "engine", "rendering", "sources", "ui", "utils", "widgets"):
        for path in (ROOT / top).rglob("*.py"):
            text = path.read_text(encoding="utf-8")
            if "QImageReader(" in text and re.search(r"\bQ(Buffer|File|TemporaryFile|SaveFile)\(", text):
                told.append(str(path.relative_to(ROOT)))
    assert not told


if __name__ == "__main__":
    from sources.rss.image_fetch import image_size_of_file
    from widgets.media_runtime import decode_media_artwork
    where = Path(sys.argv[2])
    _cards_beside((lambda data, _path: decode_media_artwork(data)) if sys.argv[1] == "cover"
                  else (lambda _data, path: image_size_of_file(path)), _pictures(where), where)
