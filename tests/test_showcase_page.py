"""Border Studio's Showcase page (``tools/showcase_page.py``): what is kept, swapped, ordered, remembered and made.

The core is a stand-in: nothing is read from a profile and no saver starts."""
from __future__ import annotations

import json
import threading
from dataclasses import replace

import pytest
from PySide6.QtCore import QPoint, Qt, QTimer
from PySide6.QtGui import QColor, QImage

from tests._invisible_windows import keep_off_screen
from tools import showcase_page
from tools.showcase_core import Slide
from tools.showcase_subjects import Box


class Core:
    def __init__(self, _notify=None, _halt=None):
        self.proposed: list[tuple] = []
        self.used: list[list[str]] = []
        self.fetched = 0
        self.marked: list[tuple] = []

    def propose(self, count, taken, refused, show):
        self.proposed.append((count, list(taken), list(refused)))
        self.ordered = show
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

    def wallpapers(self, paths):
        return [showcase_page.Drawn(path, QImage(), path) for path in paths]

    def modes(self):
        return [("bubble", "Bubble"), ("sphere", "Sphere")]

    def recordings(self):
        return ["usual", "other"]

    def presets(self, slide, mode):
        return [showcase_page.Drawn(replace(slide, mode=mode, preset=name), QImage(), name) for name in ("one", "two")]

    def moments(self, slide):
        return [showcase_page.Drawn(replace(slide, seconds=slide.seconds + step), QImage(), "") for step in (-1.0, 0.0, 1.0)]

    def use(self, also):
        self.used.append(list(also))

    def left_out(self):
        return {"feeds_news_world": "World News", "reddit:drama": "r/drama"}

    def fetch(self):
        self.fetched += 1

    def subject(self, _slide):
        picture = QImage(160, 90, QImage.Format.Format_RGB888)
        picture.fill(QColor("#335577"))
        return picture, [Box("figure", 0.1, 0.1, 0.3, 0.9)], []

    def mark(self, slide, boxes):
        self.marked.append((slide, list(boxes)))


@pytest.fixture
def opened(qtbot, tmp_path):
    cores = []

    def make(notify, halt):
        cores.append(Core(notify, halt))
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
    assert opened.cores[0].ordered == page.count.value()     # those that are kept come in the order of a show
    page.propose(more=4)
    opened.settled(page)
    assert opened.cores[0].ordered == 0


def test_a_slides_caption_says_what_the_tool_did_on_its_own(tmp_path):
    from types import SimpleNamespace

    from tools.showcase_core import Theme
    from tools.showcase_subjects import Subjects

    subjects = Subjects(tmp_path / "subjects.json")
    (tmp_path / "signed.png").write_bytes(b"picture")
    subjects.put(tmp_path / "signed.png", [Box("writing", 0.0, 0.9, 0.2, 1.0)])
    preset, arranged = SimpleNamespace(label="Loud", wanders=False), SimpleNamespace(in_the_way=())
    core = SimpleNamespace(library=SimpleNamespace(themes={"t": Theme("t", "Calm", None, (), (), ())}, presets={("bubble", "p"): preset}),
                           judge=SimpleNamespace(refused=lambda _slide: False, subjects=subjects, arrangement=lambda _slide: arranged),
                           _own_moment=showcase_page.Showcase._own_moment)
    (tmp_path / "clean.png").write_bytes(b"clean")
    subjects.put(tmp_path / "clean.png", [])
    slide = Slide(str(tmp_path / "clean.png"), "t", "bubble", "p", "2")

    def said(slide):
        first, second, *third = showcase_page.Showcase.caption(core, slide).split("\n")
        assert "Loud" in first and second == "Calm · layout 2"          # what was done stands on a line of its own
        return "".join(third)

    assert said(slide) == ""
    assert said(replace(slide, seconds=23.0)) == "23 s in"
    assert "nobody marked" in said(replace(slide, wallpaper="new.png"))
    assert "moved to 23 s: blown out at 20 s" in said(replace(slide, seconds=23.0, moved="blown out"))
    assert "without Gmail, Games You Follow" in said(replace(slide, without=("gmail", "steam_progress")))
    assert "writing on the wallpaper" in said(replace(slide, wallpaper=str(tmp_path / "signed.png")))
    arranged.in_the_way = ("weather",)
    assert "Weather left out" in said(slide)
    arranged.in_the_way = ()
    preset.wanders = True
    assert "its colours wander" in said(slide)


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
    page = showcase_page.ShowcasePage(make=lambda _notify, _halt: pytest.fail("not opened"), memory=memory)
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


def test_a_preset_is_picked_from_its_visualizers_pictures(opened, qtbot):
    page = opened()
    before = page.slides.slides()
    page.slides.setCurrentRow(1)
    page.mode.setCurrentIndex(page.mode.findData("sphere"))
    page.show_presets()
    qtbot.waitUntil(lambda: page.others.count() == 2 and not page._busy(), timeout=10_000)

    page._take(page.others.item(1))
    qtbot.waitUntil(lambda: not page._busy(), timeout=10_000)
    after = page.slides.slides()
    assert after[1] == replace(before[1], mode="sphere", preset="two")
    assert after[:1] + after[2:] == before[:1] + before[2:]


def test_the_moment_belongs_to_its_slide_and_comes_back_with_it(opened, qtbot):
    page = opened()
    before = page.slides.slides()
    page.slides.setCurrentRow(2)
    page.recording.setCurrentIndex(1)
    page.recording.activated.emit(1)
    opened.settled(page)
    page._redraw(page.slides.item(2), replace(page._slide(), moved="blown out"))         # as a proposal would have it
    opened.settled(page)
    page.seconds.setValue(31.5)
    opened.settled(page)
    assert page._slide().moved == ""                         # now it is the operator's own
    page.show_moments()
    qtbot.waitUntil(lambda: page.others.count() == 3 and not page._busy(), timeout=10_000)
    page._take(page.others.item(2))
    opened.settled(page)

    wanted = replace(before[2], recording="other", seconds=32.5)
    assert page.slides.slides()[2] == wanted and page.seconds.value() == 32.5
    assert [slide for slide in page.slides.slides() if slide != wanted] == before[:2] + before[3:]
    again = opened()
    assert wanted in again.slides.slides()
    again.slides.setCurrentRow(again.slides.slides().index(wanted))
    assert (again.recording.currentText(), again.seconds.value()) == ("other", 32.5)
    again.slides.setCurrentRow(0)
    assert (again.recording.currentText(), again.seconds.value()) == ("usual", before[0].seconds)


def test_a_left_out_source_is_used_once_it_is_ticked_and_stays_ticked(opened, tmp_path):
    page = opened()
    assert "--also" not in page.command(tmp_path / "shots.json")
    page._extras["feeds_news_world"].setChecked(True)
    opened.settled(page)
    assert opened.cores[0].used[-1] == ["feeds_news_world"]
    assert page.command(tmp_path / "shots.json")[-2:] == ["--also", "feeds_news_world"]

    again = opened()
    assert again._extras["feeds_news_world"].isChecked() and not again._extras["reddit:drama"].isChecked()
    assert opened.cores[1].used == [["feeds_news_world"]]


def test_headlines_are_fetched_only_when_the_button_is_pressed(opened):
    page = opened()
    page.propose()
    opened.settled(page)
    assert opened.cores[0].fetched == 0
    page.fetch_btn.click()
    opened.settled(page)
    assert opened.cores[0].fetched == 1


def test_a_box_drawn_with_the_mouse_is_kept_for_that_wallpaper(opened, qtbot):
    page = opened()
    page.slides.setCurrentRow(1)
    page.mark_subject()
    qtbot.waitUntil(lambda: page.stage.currentIndex() == 1, timeout=10_000)
    canvas, area = page.editor.canvas, page.editor.canvas.area()

    def spot(x, y):
        return QPoint(round(area.x() + x * area.width()), round(area.y() + y * area.height()))

    qtbot.mouseClick(canvas, Qt.MouseButton.LeftButton, pos=spot(0.2, 0.5))      # the box that was there: picked, taken away
    page.editor.remove_btn.click()
    qtbot.mousePress(canvas, Qt.MouseButton.LeftButton, pos=spot(0.6, 0.2))
    qtbot.mouseMove(canvas, pos=spot(0.7, 0.3))
    qtbot.mouseRelease(canvas, Qt.MouseButton.LeftButton, pos=spot(0.8, 0.5))
    page.editor.done_btn.click()
    opened.settled(page)

    ((slide, (box,)),) = opened.cores[0].marked
    assert slide == page.slides.slides()[1] and page.stage.currentIndex() == 0
    assert box.kind == "face"
    assert (box.left, box.top, box.right, box.bottom) == pytest.approx((0.6, 0.2, 0.8, 0.5), abs=0.01)


def test_a_refused_wallpaper_leaves_and_is_not_asked_for_again(opened):
    page = opened()
    page.slides.setCurrentRow(0)
    page.never_again()
    assert "wall0.png" not in _names(page.slides.slides())

    page.propose()
    opened.settled(page)
    assert opened.cores[0].proposed[-1][2] == ["wall0.png"]
    assert json.loads(page._memory.read_text(encoding="utf-8"))["refused"] == ["wall0.png"]


def test_a_refused_wallpaper_is_allowed_again_by_its_picture(opened, qtbot):
    page = opened()
    assert not page.allow_btn.isEnabled()
    for _twice in range(2):
        page.slides.setCurrentRow(0)
        page.never_again()
    assert page.refused == ["wall0.png", "wall1.png"] and page.allow_btn.isEnabled()
    page.show_refused()
    qtbot.waitUntil(lambda: page.others.count() == 2 and not page._busy(), timeout=10_000)
    left = page.slides.slides()
    page.others.itemClicked.emit(page.others.item(0))          # the last refused comes first
    assert page.refused == ["wall0.png"] and page.others.count() == 1 and page.slides.slides() == left
    assert json.loads(page._memory.read_text(encoding="utf-8"))["refused"] == ["wall0.png"]


def test_the_pictures_fill_their_row_and_the_log_is_there_only_when_it_says_something(opened, qtbot):
    page = opened()
    page.maker.log.clear()
    assert page.maker.log.isHidden()
    page.maker.say("one line")
    low = page.maker.log.height()
    for number in range(30):
        page.maker.say(f"line {number}")
    assert not page.maker.log.isHidden() and low < page.maker.log.height() < 12 * low
    for width in (1500, 1720, 2100):
        page.resize(width, 1000)
        qtbot.wait(20)
        tiles = page.slides
        first = tiles.visualItemRect(tiles.item(0))
        beside = sum(tiles.visualItemRect(tiles.item(row)).top() == first.top() for row in range(tiles.count()))
        assert beside >= 2 and tiles.viewport().width() - beside * first.width() < 0.02 * tiles.viewport().width() + beside


def test_the_line_about_borders_stands_on_the_borders_page_only(qtbot, monkeypatch):
    monkeypatch.syspath_prepend(str(showcase_page.ROOT / "tools"))
    from tools import srpss_border_studio

    window = srpss_border_studio.MainWindow()
    keep_off_screen(window)
    qtbot.addWidget(window)
    shown = []
    for number in range(window.pages.count()):
        window.pages.setCurrentIndex(number)
        shown.append(not window.statusBar().isHidden())
    assert shown == [True, False, False]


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
    page = showcase_page.CloseUpsPage(find=New, recordings=lambda: ["b", "a"])
    keep_off_screen(page)
    qtbot.addWidget(page)
    page.show()
    qtbot.waitUntil(lambda: page.presets.count() == 3 and not page._busy(), timeout=10_000)
    page.presets.toggle(page.presets.item(1))
    page.recording.setCurrentIndex(1)
    assert "--seconds" not in page.command() and not page.seconds.isEnabled()      # each at its strongest
    page.strongest.setChecked(False)
    page.seconds.setValue(33.0)
    command = page.command()
    assert command[command.index("--only") + 1:] == ["bubble/one", "sphere/three"]
    assert command[command.index("--recording") + 1] == page.recording.currentText()
    assert command[command.index("--seconds") + 1] == "33"


@pytest.fixture
def slowly(monkeypatch):
    """A core whose row of themes shows one picture and then takes its time over the second."""
    gate = threading.Event()

    def alternatives(self, slide, part, taken):
        yield replace(slide, theme="first")
        gate.wait(10)
        yield replace(slide, theme="second")

    monkeypatch.setattr(Core, "alternatives", alternatives)
    monkeypatch.setattr(showcase_page.Halt, "ask", lambda self: (setattr(self, "_asked", True), gate.set())[0])
    return gate


def _first_of_a_row(page, qtbot) -> None:
    page.slides.setCurrentRow(2)
    page.show_alternatives("theme")
    qtbot.waitUntil(lambda: page.others.count() == 1, timeout=10_000)
    assert page._busy() and page.enough_btn.isVisible() and not page.stop_btn.isVisible()


def test_a_picture_is_taken_while_the_rest_of_its_row_is_still_drawn(opened, qtbot, slowly):
    page = opened()
    before = page.slides.slides()
    _first_of_a_row(page, qtbot)
    page.others.itemClicked.emit(page.others.item(0))
    qtbot.waitUntil(lambda: page.slides.slides()[2].theme == "first" and not page._busy(), timeout=5_000)
    assert page.others.count() == 1 and page.slides.slides()[3:] == before[3:]
    assert not page.enough_btn.isVisible()


def test_a_row_is_stopped_or_makes_way_for_what_is_pressed_next(opened, qtbot, slowly):
    page = opened()
    _first_of_a_row(page, qtbot)
    page.enough_btn.click()
    qtbot.waitUntil(lambda: not page._busy(), timeout=5_000)
    assert page.others.count() == 1                           # what was drawn stays to be taken

    slowly.clear()
    _first_of_a_row(page, qtbot)
    assert page.presets_btn.isEnabled()
    page.presets_btn.click()                                  # the presets follow by themselves
    qtbot.waitUntil(lambda: page.others.count() == 2 and not page._busy(), timeout=5_000)
    assert [page.others.item(row).data(showcase_page.SLIDE).preset for row in range(2)] == ["one", "two"]

    slowly.clear()
    _first_of_a_row(page, qtbot)
    page.slides.setCurrentRow(1)                              # another slide: the row was not for this one
    qtbot.waitUntil(lambda: not page._busy(), timeout=5_000)
    assert page.others.count() == 0


def test_a_stopped_proposal_keeps_the_slides_it_has_found(opened, qtbot, monkeypatch):
    page = opened()
    asked = threading.Event()

    def propose(self, count, taken, refused, show):
        asked.wait(10)
        return [Slide("found.png", "t", "bubble", "p", "2")]

    monkeypatch.setattr(Core, "propose", propose)
    monkeypatch.setattr(showcase_page.Halt, "ask", lambda _self: asked.set())
    page.propose()
    assert page.stop_btn.isVisible() and not page.propose_btn.isEnabled()
    page.stop_btn.click()
    opened.settled(page)
    assert _names(page.slides.slides()) == ["found.png"] and not page.stop_btn.isVisible()


def test_a_stop_ends_the_process_that_draws_and_none_is_begun_after_it():
    import sys
    import time

    halt, said = showcase_page.Halt(), []
    command = [sys.executable, "-c", "import time; print('begun'); time.sleep(60)"]

    def note(line):
        said.append(line)
        halt.ask()

    began = time.monotonic()
    assert halt.run(command, note) not in (0, None) and said == ["begun"] and time.monotonic() - began < 20
    assert halt.run(command, note) is None and said == ["begun"]
    halt.begin()
    assert halt.run([sys.executable, "-c", "print('again')"], said.append) == 0 and said[-1] == "again"
