"""The Theme Studio's preview process itself: real surfaces, real process, real pixels; nothing left when it ends.

Test-owned themes only. The process draws in its own hidden host and in a private profile (``preview_link``).
"""
from __future__ import annotations

from pathlib import Path
import subprocess
import sys
import time
from types import SimpleNamespace

import numpy as np
from PySide6.QtCore import QCoreApplication, QEventLoop, QProcess
from PySide6.QtWidgets import QApplication
import pytest

from ui.appearance_theme import AppearanceTheme, SettingsScope, WidgetScope, appearance_to_payload
from ui.settings_theme_spec import DEFAULT_DARK_SETTINGS_THEME, Rgba
from ui.studio.appearance import preview_link as pl
from ui.studio.appearance.parts import COLOUR, PARTS, state_of
from ui.studio.appearance.preview_views import DISABLED, HOVER, PRESSED, REST, VIEWS, preview_view
from ui.widget_theme_spec import DEFAULT_DARK_WIDGET_THEME, WIDGET_THEME_CORE_COLOR_ROLES

ROOT = Path(__file__).resolve().parents[1]
PINK, GREEN = (201, 34, 121), (24, 150, 92)
STAGE = (1100, 620)


def a_theme(group: tuple, card: tuple) -> dict:
    """Default Dark with one plain colour under every group of Settings and one under every card."""
    spec, cards = DEFAULT_DARK_SETTINGS_THEME, DEFAULT_DARK_WIDGET_THEME
    colours = {role: cards.colors[role] for role in WIDGET_THEME_CORE_COLOR_ROLES}
    return appearance_to_payload(AppearanceTheme(
        "preview-test", "Preview Test",
        SettingsScope(spec.backdrop, {**spec.colors, "panel.subsection.surface": Rgba(*group, 255)}, spec.shadows,
                      spec.gradients, {}),
        WidgetScope({**colours, "card.background": Rgba(*card, 255)}, {})))


def share(frame, colour: tuple) -> float:
    """How much of the picture has ``colour``'s hue: its own channels in proportion, however see-through or shaded a
    material leaves it."""
    image = frame.image
    pixels = np.frombuffer(image.constBits(), np.uint8).reshape(image.height(), image.width(), 4)[:, :, :3].astype(float)
    lengths = np.linalg.norm(pixels, axis=2)
    alike = pixels @ np.asarray(colour, float) / np.linalg.norm(colour)
    return float(((lengths > 40.0) & (alike > 0.985 * lengths)).mean())


def apart(one, other) -> float:
    """The share of the pixels that differ. A few levels do not count: where a letter lies in the scene graph's glyph
    texture depends on what was written before it, and its edges are rounded there."""
    first, second = (np.frombuffer(image.constBits(), np.uint8).reshape(image.height(), image.width(), 4).astype(np.int16)
                     for image in (one, other))
    return float((np.abs(first - second).max(axis=2) > 4).mean())


class Preview:
    """A link and what it said, driven by the test's own loop."""

    def __init__(self, cache: Path) -> None:
        self.link = pl.PreviewLink(pipeline_cache=cache, themes=ROOT / "themes", backend="vulkan")
        self.drawn, self.newest = 0, None                       # never all of them: a picture is megabytes
        self.words: list[str] = []
        self.link.frame.connect(self._arrived)
        self.link.refused.connect(lambda reason: self.words.append(f"refused: {reason}"))
        self.link.lost.connect(lambda reason: self.words.append(f"lost: {reason}"))
        self.link.start()
        self.folder = Path(self.link._folder.name)

    def _arrived(self, frame) -> None:
        self.drawn, self.newest = self.drawn + 1, frame

    def until(self, done, seconds: float = 60.0) -> None:
        end = time.monotonic() + seconds
        while not done():
            assert time.monotonic() < end, f"nothing after {seconds} s; it said {self.words}, {self.drawn} frames"
            QCoreApplication.processEvents(QEventLoop.ProcessEventsFlag.AllEvents, 20)
            time.sleep(0.002)

    def stage(self, view: str, page: str, size: tuple = STAGE, dpr: float = 1.0, backdrop: str = "dark", state: str = REST):
        """The settled picture of a view."""
        self.link.open_view(view=view, page=page, width=size[0], height=size[1], dpr=dpr, backdrop=backdrop, state=state)
        asked = self.link._serial
        return self.settled(lambda frame: frame.request.serial == asked)

    def settled(self, wanted=lambda frame: True):
        def there() -> bool:
            assert not self.words, self.words
            return self.newest is not None and self.newest.settled and wanted(self.newest)

        self.until(there)
        return self.newest

    def search_for(self, *parts: str):
        found: list = []
        self.link.found.connect(found.append)
        self.link.search(parts)
        self.until(lambda: found)
        self.link.found.disconnect(found.append)
        return found[-1]

    def search(self) -> tuple:
        """The stage's map: labels and what they stand for."""
        finding = self.search_for()
        return finding.labels, finding.parts

    def restyle(self, payload: dict):
        revision = self.link._sent_revision
        self.link.set_theme(lambda: payload)
        return self.settled(lambda frame: frame.revision > revision)

    def end(self) -> None:
        self.link.close()
        self.until(lambda: not self.link.running, 8.0)


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([sys.argv[0]])


@pytest.fixture(scope="module")
def cache(tmp_path_factory):
    return tmp_path_factory.mktemp("theme_preview_shaders")


@pytest.fixture
def start(app, cache):
    """A preview process of the test's own, gone after the test whatever came of it. The tests that take one stand
    before those that share ``preview``: a preview needs gigabytes, so there is one at a time."""
    made: list[Preview] = []

    def one() -> Preview:
        made.append(Preview(cache))
        return made[-1]

    yield one
    for each in made:
        each.end()


SEEN_FIRST = (("cards", "news"), ("settings", "widgets"))


@pytest.fixture(scope="module")
def seen_first(app, cache):
    """Those pages as a process draws them that has shown nothing before; it is gone when the shared one starts."""
    pictures = {}
    for view, page in SEEN_FIRST:
        fresh = Preview(cache)
        try:
            fresh.link.set_theme(lambda: a_theme(PINK, PINK))
            pictures[view, page] = fresh.stage(view, page)
        finally:
            fresh.end()
    return pictures


@pytest.fixture(scope="module")
def preview(app, cache, seen_first):
    made = Preview(cache)
    made.link.set_theme(lambda: a_theme(PINK, PINK))
    made.stage("settings", "accessibility")
    yield made
    made.end()


def test_nothing_is_left_of_a_closed_preview_and_nothing_of_it_was_written_elsewhere(start, cache):
    preview = start()
    preview.link.set_theme(lambda: a_theme(PINK, PINK))
    preview.stage("settings", "themes")
    folder, process = preview.folder, preview.link.pid
    assert process > 0 and any((folder / "profile").rglob("*.json"))      # its settings are in its own folder
    preview.end()
    preview.until(lambda: not folder.exists(), 5.0)
    assert preview.words == [] and preview.link._memory is None
    QCoreApplication.processEvents()
    preview.until(lambda: preview.link not in pl._ENDING, 2.0)
    assert any(cache.iterdir())                                 # its compiled shaders are what the next one starts with


def test_a_preview_that_dies_says_so_once(start):
    preview = start()
    preview.until(lambda: preview.link._is_ready)
    preview.link._tree.terminate()
    preview.until(lambda: bool(preview.words))
    assert len(preview.words) == 1 and preview.words[0].startswith("lost: ")
    preview.until(lambda: not preview.folder.exists(), 5.0)


def test_a_preview_whose_studio_no_longer_answers_closes_itself(start):
    """Nobody says quit: with the cards on its stage it closes the core's hidden host itself and leaves properly. (A
    process that ends with that host alive never does: it waits for it in the core's own teardown.)"""
    preview = start()
    preview.link.set_theme(lambda: a_theme(PINK, PINK))
    preview.stage("cards", "everyday")
    preview.link._socket.abort()
    preview.until(lambda: not preview.link.running, 10.0)
    assert preview.link._process.exitStatus() == QProcess.ExitStatus.NormalExit
    assert preview.link._process.exitCode() == 0
    preview.until(lambda: not preview.folder.exists(), 5.0)


def test_a_killed_studio_takes_its_preview_with_it_and_the_next_one_clears_its_folder(start, cache, tmp_path):
    import psutil

    script = tmp_path / "studio.py"
    script.write_text(f"""
import sys
from pathlib import Path
sys.path.insert(0, {str(ROOT)!r})
from PySide6.QtWidgets import QApplication
app = QApplication([])
from tests.test_theme_studio_preview import PINK, Preview, a_theme
preview = Preview(Path({str(cache)!r}))
preview.link.set_theme(lambda: a_theme(PINK, PINK))
preview.stage("cards", "everyday")
print(preview.link.pid, preview.folder, flush=True)
app.exec()
""", encoding="utf-8")
    studio = subprocess.Popen([sys.executable, str(script)], stdout=subprocess.PIPE, text=True, cwd=ROOT,
                              creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    try:
        said = studio.stdout.readline().split(maxsplit=1)
        child, folder = psutil.Process(int(said[0])), Path(said[1].strip())
        # A virtual environment's ``python`` only starts the interpreter: the Studio is the preview's own parent.
        its_all = [child.parent(), child, *child.children(recursive=True)]
        child.parent().kill()
        assert not psutil.wait_procs(its_all, timeout=10.0)[1]
    finally:
        studio.kill()
        studio.wait(10.0)
        studio.stdout.close()
    assert folder.exists(), "nobody was left to remove it"
    preview = start()
    assert not folder.exists() and preview.folder.exists()


def test_at_quit_a_preview_still_starting_is_gone_at_once(start):
    preview = start()
    folder = preview.folder
    preview.link.close()                                        # it never connected: no one to ask
    pl.end_all()
    assert not preview.link.running and not folder.exists() and preview.words == []


def test_a_process_that_cannot_start_raises_and_leaves_nothing(app, cache, monkeypatch, tmp_path):
    monkeypatch.setattr(pl, "host_command", lambda start: (str(tmp_path / "no such program.exe"), []))
    link = pl.PreviewLink(pipeline_cache=cache, themes=ROOT / "themes", backend="vulkan")
    said = []
    link.lost.connect(said.append)
    with pytest.raises(RuntimeError):
        link.start()
    assert said == [] and link._folder is None and not link.running


def test_the_preview_takes_no_programs_name(monkeypatch, tmp_path):
    """Its lists' folder is not known yet where its instance is made, and it judges and prepares nothing. Told by what it
    starts its backend with, in this process: a real one that took it would do so in the user's own cache."""
    import json

    from rendering.quick import bootstrap
    from ui.studio.appearance import preview_host

    class FarEnough(Exception):
        pass

    started: list = []

    def start_quick_backend(**how):
        started.append(how.get("before_instance"))
        raise FarEnough

    start_file = tmp_path / "start.json"
    start_file.write_text(json.dumps({"backend": "vulkan"}), encoding="utf-8")
    with monkeypatch.context() as here, pytest.raises(FarEnough):
        here.setattr("core.process.worker_lifetime.die_with_parent", lambda: None)
        here.setattr("PySide6.QtWidgets.QApplication", lambda _arguments: SimpleNamespace(
            setQuitOnLastWindowClosed=lambda _on: None, setEffectEnabled=lambda *_effect: None))
        here.setattr(bootstrap, "configure_quick_graphics", lambda **_how: None)
        here.setattr(bootstrap, "start_quick_backend", start_quick_backend)
        here.setattr(preview_host.logging, "basicConfig", lambda **_how: None)
        preview_host.main([str(start_file)])
    assert started == [None]


@pytest.mark.parametrize("end", ("asked to go", "gone by itself", "never there"))
def test_as_long_as_the_preview_lives_the_process_knows_it(app, cache, monkeypatch, tmp_path, end):
    """Nothing is compiled ahead meanwhile (``shaders_ahead``): it draws under this program's name."""
    from core.shader_preparation import running

    script = tmp_path / "preview.py"
    script.write_text("import time\ntime.sleep(60)" if end == "asked to go" else "", encoding="utf-8")
    monkeypatch.setattr(pl, "host_command", lambda start: (
        str(tmp_path / "no such program.exe") if end == "never there" else sys.executable, [str(script)]))
    heard: list = []
    hear_no_more = running.on_change(lambda what, runs: heard.append((what, runs)))
    link = pl.PreviewLink(pipeline_cache=cache, themes=ROOT / "themes", backend="vulkan")
    try:
        if end == "never there":
            with pytest.raises(RuntimeError):
                link.start()
        else:
            link.start()
            assert running.any_runs(running.A_THEME_PREVIEW)
            if end == "asked to go":
                link.close()
        until = time.monotonic() + 20.0
        while running.any_runs(running.A_THEME_PREVIEW):
            assert time.monotonic() < until
            QCoreApplication.processEvents(QEventLoop.ProcessEventsFlag.AllEvents, 20)
        assert not link.running
        assert heard == [(running.A_THEME_PREVIEW, True), (running.A_THEME_PREVIEW, False)]
    finally:
        hear_no_more()


def test_the_executable_is_its_own_preview_process(start, monkeypatch):
    """A frozen build has no ``python -m``: ``main.py`` answers the flag, and nothing else in it runs."""
    import re

    text = (ROOT / "main.py").read_text(encoding="utf-8")
    assert re.search(r'THEME_PREVIEW_HOST_FLAG = "(.+?)"', text).group(1) == pl.PREVIEW_HOST_FLAG
    monkeypatch.setattr(pl, "host_command", lambda start: (sys.executable, [str(ROOT / "main.py"), pl.PREVIEW_HOST_FLAG,
                                                                            str(start)]))
    preview = start()
    preview.link.set_theme(lambda: a_theme(PINK, PINK))
    assert share(preview.stage("settings", "accessibility"), PINK) > 0.05


def test_the_other_view_is_ready_before_it_is_asked_for(start):
    """Once the first view stands still the process builds the other one; opening it is then a page change. What the
    user asks meanwhile comes first."""
    preview = start()
    preview.link.set_theme(lambda: a_theme(PINK, PINK))
    preview.stage("settings", "accessibility")
    end = time.monotonic() + 6.0
    preview.until(lambda: time.monotonic() > end, 8.0)
    preview.restyle(a_theme(GREEN, GREEN))                      # after it was made ready: it must not come up pink
    drawn = preview.drawn
    asked = time.monotonic()
    preview.link.open_view(view="cards", page="everyday", width=STAGE[0], height=STAGE[1], dpr=1.0, backdrop="dark")
    preview.until(lambda: preview.drawn > drawn)
    ready = time.monotonic() - asked
    frame = preview.settled(lambda frame: frame.request.view == "cards")
    assert share(frame, GREEN) > 0.05 and share(frame, PINK) < 0.005
    assert ready < 1.0, ready                                   # building it takes longer than that by itself


@pytest.mark.parametrize("view", VIEWS, ids=lambda view: view.view_id)
def test_every_page_fills_the_stage_it_was_asked_for_and_then_rests(preview, view):
    seen = []
    for page in view.pages:
        for size in (STAGE, (900, 700)):
            frame = preview.stage(view.view_id, page.page_id, size)
            assert (frame.image.width(), frame.image.height()) == size
        seen.append(bytes(frame.image.constBits()))
        assert np.frombuffer(seen[-1], np.uint8).std() > 5.0, page
    assert len(set(seen)) == len(seen)                          # no page is another's picture
    drawn = preview.drawn
    end = time.monotonic() + 0.6
    while time.monotonic() < end:
        QCoreApplication.processEvents()
        time.sleep(0.01)
    assert preview.drawn == drawn


@pytest.mark.parametrize("view, page", [("settings", "accessibility"), ("cards", "everyday")])
def test_a_theme_change_reaches_the_drawn_pixels(preview, view, page):
    preview.restyle(a_theme(PINK, PINK))
    before = preview.stage(view, page)
    same = preview.restyle(a_theme(PINK, PINK))                 # the control: another revision, the same document
    after = preview.restyle(a_theme(GREEN, GREEN))
    assert share(before, PINK) > 0.05 and share(before, GREEN) < 0.005
    assert share(same, PINK) == pytest.approx(share(before, PINK), abs=0.01) and share(same, GREEN) < 0.005
    assert share(after, GREEN) == pytest.approx(share(before, PINK), abs=0.03) and share(after, PINK) < 0.005


STATE_COLOURS = {HOVER: (240, 150, 20), PRESSED: (20, 160, 240), DISABLED: (160, 60, 230)}


#: A share of the picture that is a few pixels which happen to change to the colour.
NONE = 0.0002


def test_each_state_draws_its_own_colours_and_leaves_every_page_as_it_was(preview):
    theme = a_theme(PINK, PINK)
    for key, part in PARTS.items():
        if key.startswith("settings.colors.") and part.kind == COLOUR and state_of(key) in STATE_COLOURS:
            theme["settings"]["colors"][key.removeprefix("settings.colors.")] = [*STATE_COLOURS[state_of(key)], 255]
    preview.restyle(theme)
    seen = dict.fromkeys(STATE_COLOURS, 0)
    beside = {PRESSED: {HOVER}}                      # what cannot be pressed is only under the pointer
    for page in preview_view("settings").pages:
        rest = preview.stage("settings", page.page_id)
        for state in STATE_COLOURS:
            used = preview.stage("settings", page.page_id, state=state)
            shares = {other: share(used, colour) - share(rest, colour) for other, colour in STATE_COLOURS.items()}
            seen[state] += shares[state] > NONE
            others = STATE_COLOURS.keys() - {state} - beside.get(state, set())
            assert all(shares[other] < NONE for other in others), (page, state, shares)
            again = preview.stage("settings", page.page_id)
            assert again.image == rest.image, (page, state)
    assert min(seen.values()) > len(preview_view("settings").pages) / 2, seen


def test_a_page_that_was_away_during_a_theme_change_comes_back_in_the_new_theme(preview):
    """The pages not shown are out of the window, so that a colour being dragged costs one page."""
    preview.restyle(a_theme(PINK, PINK))
    preview.stage("settings", "accessibility")
    preview.stage("settings", "about")
    preview.restyle(a_theme(GREEN, GREEN))
    back = preview.stage("settings", "accessibility")
    assert share(back, GREEN) > 0.05 and share(back, PINK) < 0.005
    preview.stage("settings", "general")
    again = preview.stage("settings", "accessibility")
    assert bytes(again.image.constBits()) == bytes(back.image.constBits())


def test_widgets_wear_the_theme_after_settings_was_opened_too(preview):
    """One process has one active theme of each kind, and the Settings window puts its own profile's on when it is built."""
    preview.restyle(a_theme(GREEN, GREEN))
    preview.stage("cards", "everyday")
    preview.stage("settings", "themes")
    assert share(preview.stage("cards", "news"), GREEN) > 0.05


def test_settings_stands_on_the_photograph_which_is_blurred_only_behind_the_window(preview):
    """As on a desktop: sharp beside the window, soft where its material lets it through."""
    from ui.studio.appearance.preview_scene import backdrop_image

    theme = a_theme(PINK, PINK)
    theme["settings"]["backdrop"]["mode"] = "glass"
    preview.restyle(theme)

    def drawn(backdrop: str) -> np.ndarray:
        image = preview.stage("settings", "about", backdrop=backdrop).image
        return np.frombuffer(image.constBits(), np.uint8).reshape(image.height(), image.width(), 4).astype(int)

    dark, glass = drawn("dark"), drawn("bright")
    height, width, _ = glass.shape
    picture = backdrop_image("bright", width, height)
    photograph = np.frombuffer(picture.constBits(), np.uint8).reshape(glass.shape).astype(int)
    beside = np.abs(glass - photograph)[:, :, :3].max(axis=2) == 0
    columns = np.flatnonzero(~beside.all(axis=0))
    left, right = columns[0], columns[-1] + 1
    assert (glass[:, :, 3] == 255).all()
    assert 0 < left < right < width and beside[:, :left].all() and beside[:, right:].all()

    def in_window(picture: np.ndarray) -> np.ndarray:
        return picture[height // 4:height * 3 // 4, left:right, :3]

    def grain(picture: np.ndarray) -> float:
        """The share of pixels that differ from their neighbour."""
        return float(np.mean(np.abs(np.diff(in_window(picture), axis=1)).max(axis=2) > 2))

    assert in_window(glass).mean() > in_window(dark).mean() + 10        # it lets the photograph through
    assert grain(glass) < 0.5 * grain(photograph)


@pytest.mark.parametrize("view, page, part, colour", [
    ("settings", "accessibility", "settings.colors.panel.subsection.surface", PINK),
    ("cards", "everyday", "widgets.colors.card.background", PINK)])
def test_a_map_names_the_part_that_paints_a_pixel_and_the_theme_is_drawn_again_after_it(preview, view, page, part, colour):
    preview.restyle(a_theme(PINK, PINK))
    before = preview.stage(view, page)
    labels, parts = preview.search()
    assert labels.shape == (before.image.height(), before.image.width()) and part in parts
    pixels = np.frombuffer(before.image.constBits(), np.uint8).reshape(*labels.shape, 4)[:, :, :3].astype(float)
    alike = pixels @ np.asarray(colour, float) / np.linalg.norm(colour) > 0.985 * np.linalg.norm(pixels, axis=2)
    plain = alike & (np.linalg.norm(pixels, axis=2) > 40.0)
    assert plain.sum() > 1000
    assert (labels[plain] == parts.index(part) + 1).mean() > 0.9
    drawn = preview.drawn
    after = preview.restyle(a_theme(PINK, PINK))
    assert preview.drawn > drawn and apart(after.image, before.image) == 0.0


def test_a_part_is_found_where_it_is_and_on_the_page_that_shows_it(preview):
    preview.restyle(a_theme(PINK, PINK))
    preview.stage("settings", "accessibility")
    group = "settings.colors.panel.subsection.surface"
    finding = preview.search_for(group)
    assert (finding.view, finding.page) == ("settings", "accessibility") and finding.labels.mean() > 0.05
    finding = preview.search_for("settings.colors.about.link.border")
    assert (finding.view, finding.page) == ("settings", "about") and 0 < finding.labels.mean() < 0.1
    finding = preview.search_for("widgets.colors.card.background")
    assert finding.view == "cards" and finding.labels.any()


def test_a_request_in_the_middle_of_a_search_comes_first_and_the_answer_is_about_what_is_then_shown(preview):
    preview.restyle(a_theme(PINK, PINK))
    preview.stage("settings", "accessibility")
    preview.link.search(("settings.colors.popup.title.text",))          # looks through every page
    began = time.monotonic()
    frame = preview.stage("settings", "accessibility", (900, 700))
    assert time.monotonic() - began < 8.0
    assert frame.image == preview.stage("settings", "accessibility", (900, 700)).image
    preview.link.stop_searching()
    labels, _parts = preview.search()
    assert labels.shape == (700, 900)


def test_a_surface_not_on_the_stage_takes_the_newest_theme_when_it_is_shown_again(preview):
    preview.restyle(a_theme(PINK, PINK))
    preview.stage("settings", "accessibility")
    preview.stage("cards", "everyday")
    preview.restyle(a_theme(GREEN, GREEN))
    frame = preview.stage("settings", "accessibility")
    assert share(frame, GREEN) > 0.05 and share(frame, PINK) < 0.005


def test_a_drag_ends_on_its_newest_value_and_builds_only_what_is_drawn(preview):
    preview.stage("settings", "accessibility")
    built = []

    def document(step: int):
        def build() -> dict:
            built.append(step)
            return a_theme(GREEN if step == 199 else (step, 60, 200 - step), PINK)
        return build

    for step in range(200):
        preview.link.set_theme(document(step))
        if step % 10 == 0:
            QCoreApplication.processEvents()
    preview.until(lambda: built and built[-1] == 199)
    last = preview.link._sent_revision
    frame = preview.settled(lambda frame: frame.revision == last)
    assert share(frame, GREEN) > 0.05
    assert built == sorted(built) and len(built) < 60


def test_a_screens_ratio_makes_a_sharper_picture_not_a_larger_window(preview):
    preview.restyle(a_theme(GREEN, GREEN))
    small, large = (preview.stage("settings", "accessibility", (2000, 1300), dpr) for dpr in (1.0, 1.25))
    assert 1.3 < share(large, GREEN) / share(small, GREEN) < 1.8          # the same window, 1.25 times as many pixels a side


@pytest.mark.parametrize("view, page", SEEN_FIRST)
def test_a_view_looks_the_same_whichever_was_opened_first(preview, seen_first, view, page):
    """Fonts, resources and the first fades belong to the process, not to the view that happened to come first."""
    preview.restyle(a_theme(PINK, PINK))
    later = preview.stage(view, page)
    one, other = (np.frombuffer(frame.image.constBits(), np.uint8).astype(int) for frame in (seen_first[view, page], later))
    assert float((np.abs(one - other) > 8).mean()) < 0.001
