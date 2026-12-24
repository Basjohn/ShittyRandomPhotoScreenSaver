"""GODZIP Foundry's window as it is used: its page buttons, the flags of RUN and the launcher cards of FOUNDRIES.

A real window over a throwaway repository, never on screen. What is held here is what went wrong once (24 Dec): flags
squeezed into each other in a low window, a page button that looked chosen and did nothing, a launcher naming a tool
that is gone.
"""
from __future__ import annotations

import subprocess
import time

import pytest

from tests._invisible_windows import keep_off_screen
from tests.test_foundry_widget_ownership import REPO_ROOT, _git_repo


@pytest.fixture
def foundry(qt_app, monkeypatch, tmp_path):
    from tools import godzip_foundry

    monkeypatch.setattr(godzip_foundry, "collect_repo_files", lambda _root: [])
    windows = []

    def start(repo=None):
        window = godzip_foundry.GodzipFoundryWindow(repo or _git_repo(tmp_path))
        keep_off_screen(window)
        windows.append(window)
        return window

    yield start, godzip_foundry
    for window in windows:
        if window._task_thread is not None:
            window._task_thread.join(timeout=60)
        qt_app.processEvents()
        window.close()
        window.deleteLater()
        qt_app.processEvents()


def _lit(window) -> list[str]:
    return [name for name, button in window.page_buttons.items() if button.isChecked()]


def test_every_page_button_opens_its_page_from_every_other_and_only_it_is_lit(foundry, qt_app, monkeypatch):
    start, module = foundry
    monkeypatch.setattr(module.PullTab, "ensure_loaded", lambda _tab: None)      # it fetches
    window = start()
    assert _lit(window) == ["run"]
    for name in (*window.pages, *reversed(window.pages), "run", "create"):
        window.page_buttons[name].click()
        assert window.tabs.currentWidget() is window.pages[name]
        assert _lit(window) == [name]


def test_the_page_buttons_fit_and_stand_apart_in_the_smallest_window(foundry, qt_app):
    window = foundry[0]()
    window.resize(window.minimumSize())
    window.show()
    qt_app.processEvents()
    buttons = sorted(window.page_buttons.values(), key=lambda button: button.x())
    assert [button.text() for button in buttons[:3]] == ["RUN", "CMD", "FOUNDRIES"]
    for left, right in zip(buttons, buttons[1:]):
        assert left.geometry().right() < right.x()
    for button in buttons:
        assert button.height() >= button.fontMetrics().height() + 8, button.text()
        assert button.width() >= button.fontMetrics().horizontalAdvance(button.text()), button.text()
        assert button.geometry().right() <= button.parentWidget().width()


def test_no_flag_is_ever_squeezed_or_cut(foundry, qt_app, monkeypatch):
    start, module = foundry
    from tools.godzip_foundry_core import RUN_FLAG_DESCRIPTIONS

    flags = tuple(RUN_FLAG_DESCRIPTIONS)
    monkeypatch.setattr(module, "discover_run_flags", lambda _root: flags)
    window = start()
    (window.repo_root / "main.py").write_text("", encoding="utf-8")
    window.run_tab.refresh_flags()
    window.show()
    for size in ((window.minimumWidth(), window.minimumHeight()), (1420, 700), (1900, 1000)):
        window.resize(*size)
        for _ in range(4):
            qt_app.processEvents()
        tab = window.run_tab
        checks = tab.flag_checks
        assert tuple(checks) == flags
        rows = [check.parentWidget() for check in checks.values()]
        for flag, check, row in zip(flags, checks.values(), rows):
            assert check.height() >= check.sizeHint().height(), (size, flag)
            assert check.width() >= check.sizeHint().width(), (size, flag)
            assert row.height() >= row.minimumSizeHint().height(), (size, flag)
        for index, one in enumerate(rows):
            assert not any(one.geometry().intersects(other.geometry()) for other in rows[index + 1:]), size
        area = tab.flags_area
        assert area.widget().height() - area.viewport().height() <= area.verticalScrollBar().maximum(), \
            "a flag that does not fit can be scrolled to"
        assert tab.launch_button.isVisible(), "RUN stays in sight however many flags there are"


def test_the_keyboard_opens_every_page_and_reads_the_open_one_again(foundry, qt_app, monkeypatch):
    from PySide6.QtGui import QShortcut

    start, module = foundry
    monkeypatch.setattr(module.PullTab, "ensure_loaded", lambda _tab: None)      # it fetches
    window = start()
    keys = {shortcut.key().toString(): shortcut for shortcut in window.findChildren(QShortcut)}
    for number, name in enumerate(window.pages, start=1):
        keys[f"Ctrl+{number % 10}"].activated.emit()
        assert _lit(window) == [name] and f"Ctrl+{number % 10}" in window.page_buttons[name].toolTip()
    window.show_page("run")
    again = []
    monkeypatch.setattr(window.run_tab, "refresh_flags", lambda: again.append("run"))
    keys["F5"].activated.emit()
    assert again == ["run"]
    window.dirty_badge.click()
    assert _lit(window) == ["push"]


def test_the_repo_path_opens_the_folder(foundry, monkeypatch):
    start, module = foundry
    window = start()
    opened = []
    monkeypatch.setattr(module.QDesktopServices, "openUrl", lambda url: opened.append(url.toLocalFile()) or True)
    window.repo_link.click()
    assert [module.Path(path) for path in opened] == [window.repo_root]


def test_the_window_opens_on_the_page_it_was_closed_on(foundry, qt_app):
    start, _module = foundry
    window = start()
    window.show_page("foundries")
    assert window.close()
    again = start(window.repo_root)
    assert _lit(again) == ["foundries"]


def test_the_header_follows_git_when_the_window_comes_to_the_front(foundry, qt_app):
    """The window stays open for days; its badges showed the commit it was started on."""
    window = foundry[0]()
    before = window.head_badge.text()
    subprocess.run(["git", "-C", str(window.repo_root), "commit", "--allow-empty", "-m", "elsewhere"], check=True,
                   capture_output=True)
    window._read_header()
    for _ in range(600):
        qt_app.processEvents()
        if not window._header_reading:
            break
        time.sleep(0.01)
    assert window.head_badge.text() != before


def test_every_launcher_names_a_tool_that_exists():
    from tools.godzip_foundry import LAUNCHERS

    launchers = [launcher for _title, group in LAUNCHERS for launcher in group]
    assert len({launcher.title for launcher in launchers}) == len(launchers)
    for launcher in launchers:
        assert (REPO_ROOT / "tools" / launcher.script).is_file(), launcher.title
        assert launcher.kind in {"window", "check", "form"}
        assert launcher.command().startswith(rf".\.venv\Scripts\python.exe tools\{launcher.script}")


def test_border_studio_opens_on_the_page_its_card_names(qt_app):
    from tools.godzip_foundry import LAUNCHERS
    from tools.srpss_border_studio import MainWindow, read_arguments

    cards = {launcher.title: launcher for _title, group in LAUNCHERS for launcher in group
             if launcher.script == "srpss_border_studio.py"}
    window = MainWindow()
    pages = {}
    for title, card in cards.items():
        window.pages.setCurrentWidget(window.page_named[read_arguments(list(card.arguments)).page])
        pages[title] = window.pages.tabText(window.pages.currentIndex())
    window.deleteLater()
    assert pages == {"Showcase Maker": "Showcase", "Preset Close-ups": "Close-ups", "Border Studio": "Borders"}
    assert read_arguments(["one.png", "two.zip"]).files == ["one.png", "two.zip"]


def test_a_card_starts_its_tool_with_the_repos_python_and_its_small_button_only_copies(foundry, qt_app, monkeypatch):
    start, module = foundry
    window = start()
    python = module.repo_venv_python(window.repo_root)
    python.parent.mkdir(parents=True)
    python.write_text("", encoding="utf-8")
    (window.repo_root / "tools").mkdir()
    launchers = {launcher.kind: launcher for _title, group in module.LAUNCHERS for launcher in group}
    for launcher in launchers.values():
        (window.repo_root / "tools" / launcher.script).write_text("", encoding="utf-8")
    cards = window.foundries_tab.cards
    started, scripts, copied = [], [], []

    class Process:
        pid = 1

    monkeypatch.setattr(module.subprocess, "Popen", lambda command, **_options: started.append(command) or Process())
    window.command_tab._start_script = lambda shell, script, *, external: scripts.append((shell, script, external))
    monkeypatch.setattr(window, "copy_text", lambda text, _what: copied.append(text))

    cards[launchers["window"].title].copy_button.click()
    assert copied == [launchers["window"].command()] and not started
    cards[launchers["window"].title].click()
    assert started[0][:2] == [str(python), str(window.repo_root / "tools" / launchers["window"].script)]

    window.show_page("foundries")
    cards[launchers["form"].title].click()
    assert not scripts and launchers["form"].command() in window.command_tab.script_input.toPlainText()
    assert _lit(window) == ["command"]
    window.show_page("foundries")
    cards[launchers["check"].title].click()
    assert len(scripts) == 1 and launchers["check"].command() in scripts[0][1] and scripts[0][2] is False
    assert _lit(window) == ["command"] and len(started) == 1
