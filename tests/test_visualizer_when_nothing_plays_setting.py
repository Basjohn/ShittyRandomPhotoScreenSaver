"""The setting "When Nothing Plays: Idle / Pause" (Pause_Controls_and_Hidden_Work.md, decision 22).

One key for every mode, ``widgets.spotify_visualizer.when_nothing_plays``, asked on Visualizers > Setup and once in Guided
Setup. What the Visualizer does with it is ``tests/test_visualizer_nothing_plays.py``; here: where it is stored, that both
pages write and show the one value, that neither page scrolls for it, and that the owner a Settings close renews is told
before it hears whether music plays. No default is pinned: a test chooses the value the store does not hold.
"""
from __future__ import annotations

from dataclasses import replace

import pytest
from PySide6.QtCore import QCoreApplication, Qt

from core.settings.models import WHEN_NOTHING_PLAYS_IDLE, WHEN_NOTHING_PLAYS_PAUSE
from tests.test_settings_exit_renewal import _visit
from tests.test_settings_live_edit_l2c import real_rig  # noqa: F401  (fixture)
from tests.test_settings_live_apply_l2b_manager import two_displays  # noqa: F401  (fixture)
from tests.test_settings_live_visualizer_presence_l3b import _admit_at_start, _running, vrig  # noqa: F401  (fixture)
from tests.test_settings_session_l2_journal import rig  # noqa: F401  (fixture)
from tests.test_visualizers_fullscreen_mode_pill import _destroy, _dialog, _flush, manager  # noqa: F401  (fixture)

_KEY = "widgets.spotify_visualizer.when_nothing_plays"
_CHOICES = (WHEN_NOTHING_PLAYS_IDLE, WHEN_NOTHING_PLAYS_PAUSE)

pytestmark = pytest.mark.qt


def _other(store) -> str:
    return next(value for value in _CHOICES if value != store.get(_KEY))


def _choose(control, value: str) -> None:
    control._choose(control.values().index(value))


def test_anything_else_in_the_store_is_read_as_the_default(manager):  # noqa: F811
    from core.settings.default_contract import require_canonical_default

    default = require_canonical_default(_KEY)
    assert default in _CHOICES
    manager.set(_KEY, "whatever an edited file holds")
    assert manager.get(_KEY) == default


def test_no_mode_and_no_preset_owns_it():
    from core.settings.visualizer_mode_registry import visualizer_setting_slice

    assert visualizer_setting_slice(_KEY.rsplit(".", 1)[1]) is None


def test_the_setup_page_shows_and_writes_the_one_value_and_nothing_else(manager):  # noqa: F811
    dialog, tab = _dialog(manager)
    control = tab._nothing_plays
    tab._save_settings()                                                     # what a save of this tab writes anyway
    _flush(tab)
    before = dict(manager.get("widgets.spotify_visualizer"))
    assert control.value() == before["when_nothing_plays"] and set(control.values()) == set(_CHOICES)
    assert all(control.item_tip(value) for value in _CHOICES)
    chosen = _other(manager)
    _choose(control, chosen)
    _flush(tab)
    after = dict(manager.get("widgets.spotify_visualizer"))
    assert {key for key in after if after[key] != before.get(key)} == {"when_nothing_plays"}
    assert after["when_nothing_plays"] == chosen
    manager.set(_KEY, before["when_nothing_plays"])                          # written elsewhere: a reload shows it
    tab.load_from_settings()
    assert control.value() == before["when_nothing_plays"]
    _choose(control, chosen)
    _flush(tab)
    manager.reset_to_defaults()
    tab.load_from_settings()
    assert control.value() == manager.get(_KEY)
    _destroy(dialog)


def test_an_import_of_the_widgets_carries_it(manager, tmp_path):  # noqa: F811
    path, start, chosen = tmp_path / "other_pc.sst", manager.get(_KEY), _other(manager)
    manager.set(_KEY, chosen)
    assert manager.export_to_sst(str(path))
    manager.set(_KEY, start)
    assert manager.import_from_sst(str(path), merge=True, categories=("display",)) and manager.get(_KEY) == start
    assert manager.import_from_sst(str(path), merge=True, categories=("widgets",)) and manager.get(_KEY) == chosen


def test_guided_setup_asks_it_once_and_its_last_page_says_a_pause(manager):  # noqa: F811
    from ui.onboarding.draft import SettingsDraft
    from ui.onboarding.selection_pages import ReadyPage, VisualizerPage

    manager.set(_KEY, WHEN_NOTHING_PLAYS_IDLE)
    draft = SettingsDraft(manager)
    page, ready = VisualizerPage(draft), ReadyPage(draft)
    try:
        page.refresh()
        assert page.nothing_plays.value() == WHEN_NOTHING_PLAYS_IDLE and not draft.pending     # showing writes nothing
        ready.refresh()
        idle = ready.summary.text()
        _choose(page.nothing_plays, WHEN_NOTHING_PLAYS_PAUSE)
        assert manager.get(_KEY) == WHEN_NOTHING_PLAYS_IDLE                  # Finish saves, not the page
        page.refresh()
        assert page.nothing_plays.value() == WHEN_NOTHING_PLAYS_PAUSE
        ready.refresh()
        assert ready.summary.text() != idle
        assert len(ready.summary.text().splitlines()) == len(idle.splitlines())
        draft.commit()
        assert manager.get(_KEY) == WHEN_NOTHING_PLAYS_PAUSE
    finally:
        page.deleteLater()
        ready.deleteLater()


def _left(page, widget) -> int:
    from PySide6.QtCore import QPoint

    return widget.mapTo(page, QPoint(0, 0)).x()


def _first_letter(dialog, widget, start: int) -> int:
    """The device row where the first letter of ``widget``'s words stands (its lowest lit row), ``start`` in."""
    import numpy as np
    from PySide6.QtCore import QPoint
    from PySide6.QtGui import QImage

    image = dialog.grab().toImage().convertToFormat(QImage.Format.Format_ARGB32)
    ratio, at = image.devicePixelRatio(), widget.mapTo(dialog, QPoint(start, 0))
    pixels = np.frombuffer(image.constBits(), np.uint8).reshape(image.height(), image.width(), 4)[..., :3].max(axis=2)
    top, bottom = int(at.y() * ratio), int((at.y() + widget.height()) * ratio)
    lit = pixels[top:bottom, int(at.x() * ratio):int((at.x() + 9) * ratio)].max(axis=1) > 150
    assert lit.any()
    return top + int(np.flatnonzero(lit)[-1])


def test_neither_page_scrolls_for_it_and_it_stands_in_line_with_its_neighbours(manager):  # noqa: F811
    from ui.settings_dialog import SettingsDialog

    from core.settings.default_contract import require_canonical_default

    # The modes a new profile has: with every mode on their pills take a second row, and that scrolls without this row.
    activation = "widgets.spotify_visualizer.mode_activation"
    manager.set(activation, require_canonical_default(activation))
    dialog = SettingsDialog(manager)
    dialog.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen, True)
    dialog.resize(dialog.minimumSize())

    def settle():
        for _ in range(20):
            QCoreApplication.processEvents()

    try:
        dialog.show()
        dialog._switch_tab(dialog._tab_index_for_key("visualizers"))
        settle()
        tab = dialog.visualizers_tab
        tab.restore_view_state({"page": "setup"})
        settle()
        assert tab._nothing_plays.isVisible() and tab._scroll_area.verticalScrollBar().maximum() == 0
        tick = _first_letter(dialog, tab.vis_enabled_checkbox, 44)
        label = _first_letter(dialog, tab._nothing_plays_label, 0)
        assert abs(tick - label) <= 1                                        # both words stand on one line
        dialog.run_guided_setup()
        panel = dialog._guided_setup_panel
        panel.show_page("visualizer")
        settle()
        page, scroll = panel.pages["visualizer"]
        for row in range(page.rows.count()):
            page.rows.setCurrentRow(row)
            settle()
            assert page.nothing_plays.isVisible() and page.nothing_plays.width() >= page.nothing_plays.sizeHint().width()
            assert scroll.verticalScrollBar().maximum() == 0, page.rows.item(row).text()
            assert scroll.horizontalScrollBar().maximum() == 0
            assert _left(page, page.nothing_plays_label) == _left(page, page.preview_title)
            assert page.nothing_plays_note.text() and page.nothing_plays_note.isVisible()
        dialog.resize(dialog.width() + 500, dialog.height())                 # at every width of the window
        settle()
        assert _left(page, page.nothing_plays_label) == _left(page, page.preview_title)
        dialog.resize(dialog.minimumSize())
        panel.show_page("ready")
        settle()
        assert panel.pages["ready"][1].verticalScrollBar().maximum() == 0
    finally:
        _destroy(dialog)


def test_the_owner_a_settings_close_renews_is_told_before_it_follows_playback(vrig):  # noqa: F811
    from engine import display_manager as dm
    import widgets.spotify_visualizer.quick_display_visualizer_owner as owner_module

    m, told = vrig, []
    stand_in = owner_module.QuickDisplayVisualizerOwner
    real_binding = dm._visualizer_host_binding

    def with_media(manager_):
        binding = real_binding(manager_)
        binding._services = replace(binding._services, playback_lease=lambda: object())
        return binding

    m.monkeypatch.setattr(dm, "_visualizer_host_binding", with_media)
    m.monkeypatch.setattr(stand_in, "pause_when_nothing_plays",
                          lambda self, on: told.append((self, "pause" if on else "idle")), raising=False)
    m.monkeypatch.setattr(stand_in, "follow_playback", lambda self, lease: told.append((self, "follows")), raising=False)
    store = m.rig.manager
    for value in (WHEN_NOTHING_PLAYS_IDLE, WHEN_NOTHING_PLAYS_PAUSE):
        if m.manager._quick_visualizer_owner is None:
            store.set(_KEY, value)
            _admit_at_start(m)
        else:
            _visit(m, _KEY, value)
        assert m.rig.stops == []                                             # renewed, never rebuilt
        assert [word for owner, word in told if owner is _running(m)] == [
            "pause" if value == WHEN_NOTHING_PLAYS_PAUSE else "idle", "follows"]
