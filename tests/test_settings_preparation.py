"""Settings and the prepared Visualizers (``ui/settings_preparation.py``, ``ui/widgets/shader_strip.py``, the one setting):
what is told to whoever compiles, and what the title bar says. Nothing is compiled and nothing is shown: ``_Ahead`` is the
compiling side, the battery is a switch."""
from __future__ import annotations

import pytest
from PySide6.QtCore import QObject, QPoint, Signal
from PySide6.QtWidgets import QDialog, QVBoxLayout

from core.settings.default_contract import require_canonical_default
from core.settings.prepare_ahead import PREPARE_AHEAD_KEY, read_prepare_ahead
from core.settings.visualizer_mode_registry import VISUALIZER_MODE_IDS, get_preset_key
from core.settings.visualizer_presets import get_preset_names
from core.shader_preparation.order import Order
from core.shader_preparation.preparer import Progress
from rendering.quick.shaders_ahead import A_THEME_PREVIEW_RUNS, A_VISUALIZER_RUNS, ON_BATTERY, PAUSE
from ui.settings_dialog import CustomTitleBar
from ui.settings_preparation import SettingsPreparation

SECTION = "widgets.spotify_visualizer"


class _Ahead(QObject):
    changed = Signal()

    def __init__(self) -> None:
        super().__init__()
        self.orders: list[Order | None] = []            # None: rest
        self.reasons: set[str] = set()
        self.progress = Progress(0, 0, 0.0, 0.0)

    def prepare(self, order: Order) -> None:
        self.orders.append(order)

    def rest(self) -> None:
        self.orders.append(None)
        self.changed.emit()

    def hold_back(self, reason: str) -> None:
        self.reasons.add(reason)
        self.changed.emit()

    def go_on(self, reason: str) -> None:
        self.reasons.discard(reason)
        self.changed.emit()

    held_back = property(lambda self: frozenset(self.reasons))
    at_work = property(lambda self: bool(self.orders) and self.orders[-1] is not None and self.progress.left > 0)

    def say(self, done_ms: float, left_ms: float) -> None:
        self.progress = Progress(int(done_ms), int(left_ms), done_ms, left_ms)
        self.changed.emit()


class _Power(QObject):
    changed = Signal(bool)
    on_battery = False
    closed = False

    def switch(self, on_battery: bool) -> None:
        self.on_battery = on_battery
        self.changed.emit(on_battery)

    def close(self) -> None:
        self.closed = True


class _Dialog(QDialog):
    def __init__(self) -> None:
        super().__init__()
        self.title_bar = CustomTitleBar(self)
        QVBoxLayout(self).addWidget(self.title_bar)
        self.resize(1280, 80)


@pytest.fixture
def opened(qapp, app_shared_thread_manager, settings_manager, qtbot):
    """(preparation, ahead, power, dialog) of a Settings that has just opened."""
    settings_manager.set("widgets.family_activation.media", True)
    settings_manager.set("widgets.family_activation.visualizers", True)
    settings_manager.set(f"{SECTION}.enabled", True)
    dialog, ahead, power = _Dialog(), _Ahead(), _Power()
    preparation = SettingsPreparation(dialog, settings_manager, ahead=ahead, power=lambda _parent: power)
    preparation.begin()
    qtbot.waitUntil(lambda: bool(ahead.orders))
    yield preparation, ahead, power, dialog
    dialog.deleteLater()


def _words(preparation) -> str:
    return preparation.strip.state.text.lower()


# ------------------------------------------------------------------------------------------------- what is told to it

def test_the_chosen_mode_and_its_preset_go_first_then_the_cycle(opened, settings_manager):
    _preparation, ahead, _power, _dialog = opened
    order = ahead.orders[-1]
    assert order.mode == settings_manager.get(f"{SECTION}.mode")
    assert order.preset in get_preset_names(order.mode)
    assert order.mode not in order.cycle and order.mode not in order.off
    assert {order.mode, *order.cycle, *order.off} == set(VISUALIZER_MODE_IDS)


def test_the_order_follows_the_page_the_user_opens_and_the_preset_he_chooses(opened, settings_manager, qtbot):
    preparation, ahead, _power, _dialog = opened
    other = next(mode for mode in ahead.orders[-1].cycle if len(get_preset_names(mode)) > 2)
    preparation.show_mode(other)
    qtbot.waitUntil(lambda: ahead.orders[-1].mode == other)
    key = get_preset_key(other)
    now = settings_manager.get(f"{SECTION}.{key}")
    chosen = next(index for index in range(len(get_preset_names(other)) - 1) if index != now)
    settings_manager.set(f"{SECTION}.{key}", chosen)
    qtbot.waitUntil(lambda: ahead.orders[-1].preset == get_preset_names(other)[chosen])
    asked = len(ahead.orders)
    settings_manager.set(f"{SECTION}.mode", other)                    # the close chooses it: the same as before
    settings_manager.set("widgets.weather.margin", 31)                # and this is nobody's here
    qtbot.wait(100)
    assert len(ahead.orders) == asked


def test_a_mode_turned_off_is_left_out_and_without_visualizers_all_are(opened, settings_manager, qtbot):
    _preparation, ahead, _power, _dialog = opened
    gone = ahead.orders[-1].cycle[0]
    settings_manager.set(f"{SECTION}.mode_activation",
                         {**settings_manager.get(f"{SECTION}.mode_activation"), gone: False})
    qtbot.waitUntil(lambda: gone in ahead.orders[-1].off)
    everything = set(VISUALIZER_MODE_IDS)
    settings_manager.set(f"{SECTION}.enabled", False)
    qtbot.waitUntil(lambda: set(ahead.orders[-1].off) == everything)
    settings_manager.set(f"{SECTION}.enabled", True)
    qtbot.waitUntil(lambda: set(ahead.orders[-1].off) != everything)
    settings_manager.set("widgets.family_activation.visualizers", False)
    qtbot.waitUntil(lambda: set(ahead.orders[-1].off) == everything)


def test_the_close_lets_go_and_asks_no_power_any_more(opened, settings_manager, qtbot):
    _preparation, ahead, power, dialog = opened
    dialog.done(0)
    assert ahead.orders[-1] is None and power.closed
    settings_manager.set(f"{SECTION}.mode", next(m for m in VISUALIZER_MODE_IDS if m != ahead.orders[0].mode))
    qtbot.wait(50)
    assert ahead.orders[-1] is None


# ------------------------------------------------------------------------------------------------------ the one setting

def test_the_setting_is_a_yes_or_its_default_and_is_kept(settings_manager):
    default = require_canonical_default(PREPARE_AHEAD_KEY)
    assert read_prepare_ahead(settings_manager) == default
    settings_manager.set(PREPARE_AHEAD_KEY, "maybe")
    assert read_prepare_ahead(settings_manager) == default
    settings_manager.set(PREPARE_AHEAD_KEY, not default)
    assert read_prepare_ahead(settings_manager) == (not default)


def test_switched_off_nothing_is_asked_for_and_the_strip_goes(opened, settings_manager, qtbot):
    preparation, ahead, _power, _dialog = opened
    ahead.say(0.0, 1000.0)
    assert preparation.strip.state is not None
    settings_manager.set(PREPARE_AHEAD_KEY, False)
    assert ahead.orders[-1] is None and preparation.strip.state is None
    settings_manager.set(PREPARE_AHEAD_KEY, True)
    qtbot.waitUntil(lambda: ahead.orders[-1] is not None)


def test_the_page_shows_and_writes_the_setting(qtbot, settings_manager, app_shared_thread_manager):
    from ui.tabs.visualizers_tab import VisualizersTab

    settings_manager.set(PREPARE_AHEAD_KEY, False)
    tab = VisualizersTab(settings_manager)
    qtbot.addWidget(tab)
    assert not tab.prepare_ahead_checkbox.isChecked()
    tab.prepare_ahead_checkbox.setChecked(True)
    assert settings_manager.get(PREPARE_AHEAD_KEY) is True
    settings_manager.set(PREPARE_AHEAD_KEY, False)                    # Revert Changes, an import
    tab.load_from_settings()
    assert not tab.prepare_ahead_checkbox.isChecked() and settings_manager.get(PREPARE_AHEAD_KEY) is False


def test_it_counts_as_a_changed_setting():
    from engine.settings_session_revert import changed_setting_count

    default = require_canonical_default(PREPARE_AHEAD_KEY)
    assert changed_setting_count({PREPARE_AHEAD_KEY: default}, lambda _key: not default) == 1


# ---------------------------------------------------------------------------------------------------------- the strip

def test_with_nothing_left_there_is_no_strip(opened):
    preparation, ahead, _power, _dialog = opened
    ahead.say(0.0, 0.0)
    assert preparation.strip.state is None and preparation.strip.isHidden()


def test_the_bar_goes_from_empty_to_full_by_time(opened):
    """Also where some was done before the strip came."""
    preparation, ahead, _power, _dialog = opened
    ahead.say(4000.0, 1000.0)
    bar = preparation.strip.bar
    assert bar.share == 0.0
    ahead.say(4500.0, 500.0)
    assert bar.share == pytest.approx(0.5)
    ahead.say(5000.0, 0.0)
    assert bar.share == 1.0 and preparation.strip.state is None


def test_it_says_that_nobody_need_wait_and_pause_and_go_on(opened):
    preparation, ahead, _power, _dialog = opened
    ahead.say(0.0, 1000.0)
    assert "no need to wait" in _words(preparation) and preparation.strip.button.text() == "Pause"
    preparation.strip.button.click()
    assert ahead.reasons == {PAUSE} and "paused" in _words(preparation)
    assert preparation.strip.button.text() == "Go On"
    preparation.strip.button.click()
    assert not ahead.reasons and preparation.strip.button.text() == "Pause"


def test_on_a_battery_it_waits_and_says_so_until_the_user_or_the_mains_say_go_on(opened):
    preparation, ahead, power, _dialog = opened
    ahead.say(0.0, 1000.0)
    power.switch(True)
    assert ahead.reasons == {ON_BATTERY} and "battery" in _words(preparation)
    assert preparation.strip.button.text() == "Prepare Now"                             # nobody paused anything
    preparation.strip.button.click()
    assert not ahead.reasons and "battery" not in _words(preparation)
    power.switch(False)
    power.switch(True)
    assert ahead.reasons == {ON_BATTERY}
    power.switch(False)
    assert not ahead.reasons


def test_while_a_visualizer_plays_there_is_nothing_to_choose(opened):
    preparation, ahead, _power, _dialog = opened
    ahead.hold_back(A_VISUALIZER_RUNS)
    ahead.say(0.0, 1000.0)
    assert preparation.strip.button.isHidden() and "a visualizer" in _words(preparation)
    ahead.go_on(A_VISUALIZER_RUNS)
    ahead.hold_back(A_THEME_PREVIEW_RUNS)
    assert preparation.strip.button.isHidden() and "theme studio" in _words(preparation)


def test_nothing_in_the_strip_moves_or_grows_from_state_to_state(opened):
    """Else the same progress jumps. And no word is cut."""
    preparation, ahead, _power, _dialog = opened
    strip, seen = preparation.strip, set()
    ahead.say(0.0, 1000.0)
    for reason in (None, PAUSE, ON_BATTERY, A_VISUALIZER_RUNS, A_THEME_PREVIEW_RUNS):
        if reason:
            ahead.hold_back(reason)
        strip.layout().activate()
        seen.add((strip.width(), strip.bar.geometry().getRect(), strip.button.geometry().getRect()))
        for widget, room in ((strip.text, strip.text.width()), (strip.button, strip.button.width())):
            assert widget.fontMetrics().horizontalAdvance(widget.text()) <= room
        ahead.reasons.clear()
    assert len(seen) == 1


def test_the_strip_moves_and_covers_nothing_at_the_smallest_window(opened, qtbot):
    preparation, ahead, power, dialog = opened
    bar = dialog.title_bar
    bar.setFixedHeight(52)                                            # as Settings has it
    dialog.ensurePolished()

    def places():
        dialog.layout().activate()
        bar.layout().activate()
        return [(each.mapTo(bar, QPoint(0, 0)), each.size())
                for each in (bar.title_label, bar.minimize_btn, bar.maximize_btn, bar.close_btn)]

    before = places()
    ahead.say(0.0, 1000.0)
    for say in (lambda: None, lambda: ahead.hold_back(PAUSE), lambda: (ahead.go_on(PAUSE), power.switch(True))):
        say()
        assert places() == before
        strip = preparation.strip.geometry()
        assert strip.left() >= bar.title_label.geometry().right() and strip.right() <= bar.minimize_btn.geometry().left()
        assert preparation.strip.width() >= preparation.strip.sizeHint().width()        # every word fits
        plate = preparation.strip.plate.translated(strip.topLeft())
        assert abs(plate.center().y() - bar.close_btn.geometry().center().y()) <= 2     # level with the window's buttons
        assert bar.rect().contains(strip)                                               # its cast included


def test_it_fades_in_and_out(opened, qtbot):
    preparation, ahead, _power, _dialog = opened
    strip = preparation.strip
    ahead.say(0.0, 1000.0)
    assert not strip.isHidden() and strip.graphicsEffect().opacity() == 0.0
    qtbot.waitUntil(lambda: not strip.graphicsEffect().isEnabled(), timeout=5000)       # there, and drawn directly
    ahead.say(1000.0, 0.0)
    assert not strip.isHidden() and strip.graphicsEffect().isEnabled() and strip.graphicsEffect().opacity() == 1.0
    qtbot.waitUntil(strip.isHidden, timeout=5000)


# ---------------------------------------------------------------------------------------------------- the dialog itself

def test_the_dialog_prepares_once_it_stands_and_only_where_it_was_asked_to(qtbot, settings_manager, tmp_path,
                                                                            app_shared_thread_manager, monkeypatch):
    from ui import settings_preparation
    from ui.settings_dialog import SettingsDialog

    settings_manager.set("sources.folders", [str(tmp_path)])
    ahead = _Ahead()
    monkeypatch.setattr("rendering.quick.shaders_ahead.shaders_ahead", lambda: ahead)
    monkeypatch.setattr(settings_preparation, "_power_source", lambda _parent: _Power())
    dialog = SettingsDialog(settings_manager)
    qtbot.addWidget(dialog)
    assert dialog._preparation is None                                # a tool's or a test's
    dialog._after_the_open()
    settings_preparation.attach(dialog)
    assert not ahead.orders
    dialog._after_the_open()                                          # as at the end of the open's motion
    qtbot.waitUntil(lambda: bool(ahead.orders))
    other = next(mode for mode in ahead.orders[-1].cycle
                 if mode in dialog.visualizers_tab._mode_pills
                 and mode not in dialog.visualizers_tab._modes_without_renderer)
    dialog.visualizers_tab._select_mode_page(other)
    qtbot.waitUntil(lambda: ahead.orders[-1].mode == other)
    dialog.done(0)
    assert ahead.orders[-1] is None
