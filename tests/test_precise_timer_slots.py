"""No page takes the process's precise timers.

Windows gives a process 16 (the 17th is refused, and Qt falls back to a coarse one). A page of combo boxes took them all
while it was built, so the ones that needed one, SRPSS's animations and Qt's window update, ran on coarse timers
(R-311). Here all 16 are taken first: whatever a page asks for is then refused, and Qt says so."""
from __future__ import annotations

import sys

import pytest
from PySide6.QtCore import QCoreApplication, QEvent, Qt, QTimer, qInstallMessageHandler
from PySide6.QtWidgets import QComboBox, QToolButton

from tests.test_control_alignment import _build_every_page, _pump

pytestmark = pytest.mark.skipif(sys.platform != "win32", reason="Windows' multimedia timers")


class Refusals:
    """Every precise timer of the process is taken; what is asked for meanwhile is in ``asked``."""

    def __enter__(self) -> list[str]:
        self.asked: list[str] = []
        self._was = qInstallMessageHandler(lambda _kind, _context, text: "precise timer" in text and self.asked.append(text))
        self._taken: list[QTimer] = []
        while not self.asked and len(self._taken) < 64:
            timer = QTimer()
            timer.setTimerType(Qt.TimerType.PreciseTimer)
            timer.start(900_000)
            self._taken.append(timer)
        assert self.asked, "none was refused: the limit is not where it was"
        self.asked.clear()
        return self.asked

    def __exit__(self, *_failure) -> None:
        for timer in self._taken:
            timer.stop()
        qInstallMessageHandler(self._was)


@pytest.fixture
def dialog(qt_app, tmp_path):
    from core.animation import AnimationManager
    from core.settings.settings_manager import SettingsManager
    from ui.settings_dialog import SettingsDialog

    manager = SettingsManager(application="precise_timers", storage_base_dir=tmp_path)
    manager.set_many({f"widgets.{name}.enabled": True for name in ("clock", "weather", "media", "reddit", "gmail", "feeds")})
    made = SettingsDialog(manager, AnimationManager())
    yield made
    made.close()
    QCoreApplication.processEvents()
    made.deleteLater()
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    QCoreApplication.processEvents()
    assert manager.flush(timeout=5.0)


def test_no_page_of_settings_or_guided_setup_asks_for_a_precise_timer(qt_app, dialog) -> None:
    with Refusals() as asked:
        _build_every_page(dialog, qt_app)
        assert len(dialog.findChildren(QComboBox)) > 16 and asked == [], "Settings"
        dialog.run_guided_setup()
        panel = dialog._guided_setup_panel
        for key in panel.step_keys():
            panel.show_page(key)
            for section in panel.pages[key][0].findChildren(QToolButton):
                if section.isCheckable() and not section.isChecked():
                    section.setChecked(True)                    # its body is built when it opens
            _pump(qt_app)
            assert asked == [], key


def test_qts_own_width_following_is_refused_here(qt_app, dialog, monkeypatch) -> None:
    """Negative control: the combos as they were, on a page that has some."""
    from ui.widgets.styled_combo_box import FollowsEntries

    follow = FollowsEntries._follow_entries

    def as_it_was(combo) -> None:
        follow(combo)
        combo.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToContents)

    monkeypatch.setattr(FollowsEntries, "_follow_entries", as_it_was)
    with Refusals() as asked:
        dialog._switch_tab(dialog._tab_index_for_key("display"), animate=False)
        assert dialog.findChildren(QComboBox) and any("20 ms" in text for text in asked)
