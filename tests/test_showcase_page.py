"""Border Studio's Showcase page (``tools/showcase_page.py``): what is kept, swapped, ordered, remembered and made.

The core is a stand-in: nothing is read from a profile and no saver starts."""
from __future__ import annotations

import json
import threading
from dataclasses import replace

import pytest
from PySide6.QtCore import QTimer
from PySide6.QtGui import QImage

from tests._invisible_windows import keep_off_screen
from tools import showcase_page
from tools.showcase_core import Slide


class Core:
    def __init__(self, _notify=None):
        self.proposed: list[tuple] = []

    def propose(self, count, taken, refused):
        self.proposed.append((count, list(taken), list(refused)))
        first = len(taken)
        return [Slide(f"wall{number}.png", f"theme{number}", "bubble", f"p{number}", "2")
                for number in range(first, first + count)]

    def alternatives(self, slide, part, taken):
        return [replace(slide, **{part: f"other{number}"}) for number in range(3)]

    def picture(self, _slide):
        return QImage(64, 36, QImage.Format.Format_RGB888)

    def caption(self, slide):
        return f"{slide.preset}\n{slide.theme}"

    def usable(self, slide):
        return slide.wallpaper != "wall1.png"


@pytest.fixture
def opened(qtbot, tmp_path):
    cores = []

    def make(notify):
        cores.append(Core(notify))
        return cores[-1]

    def open_page():
        page = showcase_page.ShowcasePage(make=make, memory=tmp_path / "shows" / "page.json")
        keep_off_screen(page)
        qtbot.addWidget(page)
        page.show()
        settled(page)
        return page

    def settled(page):
        qtbot.waitUntil(lambda: page.slides.count() > 0 and not page._busy(), timeout=10_000)

    open_page.settled = settled
    open_page.cores = cores
    return open_page


def _names(slides):
    return [slide.wallpaper for slide in slides]


def test_more_is_proposed_than_the_show_needs_and_the_surplus_is_left_out(opened):
    page = opened()
    assert page.slides.count() > page.count.value() == len(page.slides.slides(kept_only=True))


def test_the_choice_comes_back_as_it_was_left_and_what_is_gone_stays_away(opened):
    page = opened()
    page.slides.toggle(page.slides.item(0))
    page.slides.move(3, 0)
    left, kept = page.slides.slides(), page.slides.slides(kept_only=True)

    again = opened()

    assert _names(again.slides.slides()) == [name for name in _names(left) if name != "wall1.png"]
    assert _names(again.slides.slides(kept_only=True)) == [name for name in _names(kept) if name != "wall1.png"]
    assert not opened.cores[-1].proposed


def test_a_page_closed_before_everything_is_back_forgets_nothing(opened, qtbot, tmp_path, monkeypatch):
    page = opened()
    left = page.slides.slides()
    gate = threading.Event()
    draw = Core.picture
    monkeypatch.setattr(Core, "picture", lambda self, slide: (slide == left[2] and gate.wait(5), draw(self, slide))[1])
    again = showcase_page.ShowcasePage(make=Core, memory=tmp_path / "shows" / "page.json")
    keep_off_screen(again)
    qtbot.addWidget(again)
    again.show()
    qtbot.waitUntil(lambda: again.slides.count() == 1, timeout=10_000)
    QTimer.singleShot(100, gate.set)
    again.slides.toggle(again.slides.item(0))
    stored = json.loads(again._memory.read_text(encoding="utf-8"))["slides"]
    assert [Slide.from_json(row) for row in stored] == left
    assert again.close_down()


def test_a_page_that_was_never_opened_forgets_nothing(opened, qtbot, tmp_path):
    memory = tmp_path / "shows" / "page.json"
    opened()
    before = memory.read_bytes()
    page = showcase_page.ShowcasePage(make=lambda _notify: pytest.fail("not opened"), memory=memory)
    qtbot.addWidget(page)
    assert page.close_down()
    assert memory.read_bytes() == before


def test_a_swapped_part_changes_that_slide_only_and_can_be_taken_back(opened, qtbot):
    page = opened()
    before = page.slides.slides()
    page.slides.setCurrentRow(2)
    page.show_alternatives("theme")
    qtbot.waitUntil(lambda: page.others.count() == 3 and not page._busy(), timeout=10_000)

    page._take(page.others.item(1))
    after = page.slides.slides()
    assert after[2] == replace(before[2], theme="other1")
    assert after[:2] + after[3:] == before[:2] + before[3:]

    page._take(page.others.item(1))
    assert page.slides.slides() == before


def test_a_refused_wallpaper_leaves_and_is_not_asked_for_again(opened):
    page = opened()
    page.slides.setCurrentRow(0)
    page.never_again()
    assert "wall0.png" not in _names(page.slides.slides())

    page.propose()
    opened.settled(page)
    assert opened.cores[0].proposed[-1][2] == ["wall0.png"]
    assert json.loads(page._memory.read_text(encoding="utf-8"))["refused"] == ["wall0.png"]


def test_the_show_is_made_of_the_kept_slides_in_their_order(opened, qtbot, tmp_path, monkeypatch):
    page = opened()
    page.slides.toggle(page.slides.item(1))
    page.slides.move(4, 0)
    kept = page.slides.slides(kept_only=True)
    finished = tmp_path / "show.webp"
    finished.write_bytes(b"picture")
    started = []

    class Process:
        pid = 0
        stdout = ["slide 1 done\n", f"{finished} (7 bytes)\n", '<img width="80%" alt="x" src="show.webp" />\n']

        @staticmethod
        def wait():
            return 0

    monkeypatch.setattr(showcase_page, "_start", lambda command: started.append(command) or Process())
    page.make_show()
    qtbot.waitUntil(lambda: bool(page.maker.finished) and not page._busy(), timeout=10_000)

    (command,) = started
    shots = json.loads(open(command[command.index("--shots") + 1], encoding="utf-8").read())
    assert [Slide.from_json(row) for row in shots] == kept
    assert page.maker.finished == [finished] and len(page.maker.image_lines) == 1


class New:
    def __init__(self, _notify=None):
        pass

    def presets(self):
        return ["bubble/one", "bubble/two", "sphere/three"]

    picture, caption = Core.picture, lambda _self, name: name


def test_every_new_preset_is_made_but_those_that_are_unticked(qtbot, monkeypatch):
    page = showcase_page.CloseUpsPage(find=New)
    keep_off_screen(page)
    qtbot.addWidget(page)
    page.show()
    qtbot.waitUntil(lambda: page.presets.count() == 3 and not page._busy(), timeout=10_000)
    page.presets.toggle(page.presets.item(1))
    command = page.command()
    assert command[command.index("--only") + 1:] == ["bubble/one", "sphere/three"]
