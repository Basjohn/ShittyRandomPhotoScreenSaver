"""Settings and the prepared Visualizers: what is open now is told to whoever compiles
(``rendering/quick/shaders_ahead.py``), and what comes of it is told to the user (``ui/widgets/shader_strip.py``).

One a dialog, attached by whoever opens Settings for a user (``attach``). It begins when
the dialog's own opening has ended, follows the choice as it is stored and the mode whose page shows, and lets go when the
dialog closes. It writes no setting.
"""
from __future__ import annotations

from collections.abc import Callable
from typing import Any, NamedTuple

from PySide6.QtCore import QObject

from core.logging.logger import get_logger
from core.settings.notice_keys import notice_touches
from core.settings.prepare_ahead import PREPARE_AHEAD_KEY, read_prepare_ahead
from core.shader_preparation.order import Order
from ui.widgets.shader_strip import ShaderStrip, StripState

logger = get_logger(__name__)

_SECTION = "widgets.spotify_visualizer"
_FAMILIES = ("media", "visualizers")
#: The stored leaves the order is made of, but for the mode's own preset slot.
_LEAVES = (f"{_SECTION}.mode", f"{_SECTION}.mode_activation", f"{_SECTION}.enabled", f"{_SECTION}.visualizers_enabled",
           f"{_SECTION}.preset_references", *(f"widgets.family_activation.{family}" for family in _FAMILIES))

_WHY = ("The first time a Visualizer is drawn, your graphics driver has to build its shaders, which can take a while. "
        "This does it ahead of time, in the background.")
_WORKING = "Preparing Visualizers so they start right away. No need to wait."
_PAUSED = "Paused. The first start of some Visualizers will be slow."
_BATTERY = "On battery. Visualizers are prepared once you plug in."
_WAITING = "Preparing waits while a Visualizer is playing."
_STUDIO = "Preparing waits while Theme Studio is open."
_ALL = (_WORKING, _PAUSED, _BATTERY, _WAITING, _STUDIO)
_PAUSE_IT, _GO_ON, _NOW = _BUTTONS = ("Pause", "Go On", "Prepare Now")


def attach(dialog: Any) -> None:
    """For whoever opens Settings for a user, before it shows (a stand-in for the dialog is left alone)."""
    attach_to = getattr(dialog, "attach_shader_preparation", None)
    if callable(attach_to):
        attach_to()


class _Open(NamedTuple):
    """What the order is made of. Compared, so that a change of anything else asks for nothing."""

    mode: str
    preset: Any
    references: Any
    activation: Any
    drawn: bool


def _order_of(now: _Open) -> Order:
    """On the pool: the first look at a mode's presets reads its folder."""
    from core.settings.visualizer_mode_registry import (
        VISUALIZER_MODE_IDS, get_default_visualizer_mode_id, resolve_effective_mode,
    )
    from core.settings.visualizer_preset_indices import resolve_preset_index_from_mapping
    from core.settings.visualizer_presets import get_preset_key, get_preset_names
    from rendering.quick.visualizer.double_click_admission import visualizer_mode_cycle_order

    if not now.drawn:
        return Order(off=tuple(VISUALIZER_MODE_IDS))
    mode, _substituted = resolve_effective_mode(now.mode or get_default_visualizer_mode_id(), now.activation)
    mode = str(mode or "")
    cycle = tuple(other for other in visualizer_mode_cycle_order(mode, now.activation) if other != mode)
    section = {get_preset_key(mode): now.preset, "preset_references": now.references}
    names = get_preset_names(mode)
    index = resolve_preset_index_from_mapping(mode, section)
    return Order(mode, names[index] if 0 <= index < len(names) else "", cycle,
                 tuple(other for other in VISUALIZER_MODE_IDS if other != mode and other not in cycle))


def words(held_back: frozenset[str]) -> tuple[str, str]:
    """(what the strip says, its button) while something is left."""
    from rendering.quick.shaders_ahead import A_THEME_PREVIEW_RUNS, A_VISUALIZER_RUNS, ON_BATTERY, PAUSE

    if PAUSE in held_back:
        return _PAUSED, _GO_ON
    if ON_BATTERY in held_back:
        return _BATTERY, _NOW                           # nobody paused anything
    if A_VISUALIZER_RUNS in held_back:
        return _WAITING, ""
    if A_THEME_PREVIEW_RUNS in held_back:
        return _STUDIO, ""
    return _WORKING, _PAUSE_IT


class SettingsPreparation(QObject):
    def __init__(self, dialog: Any, settings: Any, *, ahead: Any = None,
                 power: Callable[[QObject], Any] | None = None) -> None:
        super().__init__(dialog)
        if ahead is None:
            from rendering.quick.shaders_ahead import shaders_ahead

            ahead = shaders_ahead()
        self._settings = settings
        self._ahead = ahead
        self._make_power = power or _power_source
        self._power: Any = None
        self._open: _Open | None = None         # None: closed, or the user does not want it
        self._began = False
        self._shown_mode = ""
        self.strip = ShaderStrip(dialog.title_bar, _ALL, _BUTTONS)
        dialog.title_bar.add_status(self.strip)
        self.strip.button_clicked.connect(self._pause_or_go_on)
        ahead.changed.connect(self._show)
        settings.settings_changed.connect(self._setting_changed)
        dialog.finished.connect(self.end)

    def begin(self) -> None:
        """The dialog stands. Said again it does nothing."""
        if self._began:
            return
        self._began = True
        self._power = self._make_power(self)
        self._power.changed.connect(self._power_changed)
        self._power_changed(self._power.on_battery)
        self._say_what_is_open()

    def end(self, _result: int = 0) -> None:
        if not self._began:
            return
        self._began, self._open = False, None
        power, self._power = self._power, None
        power.close()
        self._ahead.rest()

    def show_mode(self, mode: str) -> None:
        """The page of this mode is open: a close chooses it."""
        self._shown_mode = str(mode)
        self._say_what_is_open()

    def _setting_changed(self, key: str, _value: object) -> None:
        if not self._began:
            return
        if notice_touches(key, f"{_SECTION}.mode"):
            self._shown_mode = ""                       # chosen elsewhere, or the page's own became the stored one
        if (notice_touches(key, PREPARE_AHEAD_KEY) or str(key).startswith(f"{_SECTION}.preset_")
                or any(notice_touches(key, leaf) for leaf in _LEAVES)):
            self._say_what_is_open()

    def _say_what_is_open(self) -> None:
        if not self._began:
            return
        now = self._now() if read_prepare_ahead(self._settings) else None
        if now == self._open:
            return
        self._open = now
        if now is None:
            self._ahead.rest()
            return
        from core.threading.manager import ThreadManager

        manager = ThreadManager.get_app_shared()
        if manager is None:
            logger.warning("[SHADERS] No pool runs: nothing is prepared")
            return
        manager.submit_io_task(self._read_order, now)

    def _now(self) -> _Open:
        from core.settings.visualizer_presets import get_preset_key
        from core.settings.capability_activation import is_widget_family_activated

        get = self._settings.get
        stored = {family: get(f"widgets.family_activation.{family}") for family in _FAMILIES}
        widgets = {"family_activation": {family: value for family, value in stored.items() if value is not None}}
        mode = self._shown_mode or str(get(f"{_SECTION}.mode") or "")
        return _Open(mode, get(f"{_SECTION}.{get_preset_key(mode)}"), get(f"{_SECTION}.preset_references"),
                     get(f"{_SECTION}.mode_activation"),
                     bool(get(f"{_SECTION}.enabled")) and bool(get(f"{_SECTION}.visualizers_enabled"))
                     and all(is_widget_family_activated(widgets, family) for family in _FAMILIES))

    def _read_order(self, now: _Open) -> None:
        from core.threading.manager import ThreadManager

        try:
            order = _order_of(now)
        except Exception:
            logger.warning("[SHADERS] What is open could not be told", exc_info=True)
            order = Order()                             # everything, in the lists' own order
        ThreadManager.run_on_ui_thread(self._prepare, now, order)

    def _prepare(self, now: _Open, order: Order) -> None:
        if now == self._open:                           # else another was asked for since, or Settings closed
            self._ahead.prepare(order)

    def _power_changed(self, on_battery: bool) -> None:
        from rendering.quick.shaders_ahead import ON_BATTERY

        (self._ahead.hold_back if on_battery else self._ahead.go_on)(ON_BATTERY)

    def _pause_or_go_on(self) -> None:
        from rendering.quick.shaders_ahead import ON_BATTERY, PAUSE

        held_back = self._ahead.held_back & {PAUSE, ON_BATTERY}
        if not held_back:
            self._ahead.hold_back(PAUSE)
        for reason in held_back:                        # on the battery it is what the user wants until the power changes
            self._ahead.go_on(reason)

    def _show(self) -> None:
        if not self._ahead.at_work:
            self.strip.show_state(None)
            return
        progress = self._ahead.progress
        text, button = words(self._ahead.held_back)
        self.strip.show_state(StripState(text, button, progress.done_ms, progress.left_ms, _WHY))


def _power_source(parent: QObject) -> Any:
    from core.power_source import PowerSource
    from core.threading.manager import ThreadManager

    return PowerSource(parent, thread_manager=ThreadManager.get_app_shared())
