"""The number keys' layout slots: a slot shows itself before it loads or is replaced (``Spec.md``, layout slots).

``LayoutSlotPreviews`` belongs to one display generation. It turns a slot key into the display's preview, or, on the
second press, into the existing load and save owners (``engine.layout_slots``, with their
refusals). A first press reads the settings and writes nothing.

``LayoutSlotPictures`` belongs to the session, across generations (a load replaces the generation and only the next one
shows the new layout). It owns the picture files: one small JPEG a slot in ``layout_slots/`` beside the settings, never
a setting and never exported, made and written on a worker. A file's name carries the fingerprint of the stored layout
it shows (``core.settings.layout_slots.layout_slot_fingerprint``), so a picture that no longer belongs to its slot is
never shown, whoever changed the slot.
"""
from __future__ import annotations

import os
import re
import threading
import weakref
from collections.abc import Mapping
from pathlib import Path
from typing import Any, NamedTuple

from PySide6.QtCore import QObject, QUrl, Signal

from core.logging.logger import get_logger
from core.settings.layout_slots import (
    LAYOUT_SLOTS_SETTINGS_KEY, VALID_LAYOUT_SLOT_IDS, capture_layout_slot, describe_layout_slots,
    layout_slot_fingerprint, layout_slots_like, stored_layout_slot,
)
from core.settings.widget_family_catalog import given_widget_names
from engine.edit_state import fullscreen_edit_open, takeover_blocks_layout
from rendering.quick.layout_slot_preview import LOAD, NOTE, REPLACE, LayoutSlotCard, picture_width_px, sketch_layout

logger = get_logger(__name__)

PICTURES_FOLDER = "layout_slots"
_PICTURE_NAME = re.compile(r"slot_([0-9])_([0-9a-f]{12})\.jpg")
_JPEG_QUALITY = 90
NAMES_LENGTH = 74           # characters of the line of names, less what "Same as slot 5" beside it takes
# After a load's reveal: the cards have their content (art, feeds and weather from their caches) before the picture.
SETTLE_MS = 2500


def _picture_name(slot_id: str, fingerprint: str) -> str:
    return f"slot_{slot_id}_{fingerprint}.jpg"


class OwedPicture(NamedTuple):
    """A slot still without its picture. ``layout`` is the fingerprint of the layout that shows it, None until the
    slot's load is on screen: a start fills in what the slot never had (monitor bindings), so the two may differ."""

    slot_id: str
    fingerprint: str
    layout: str | None


class LayoutSlotPictures(QObject):
    """The session's slot pictures: which there are, and the one still to be taken."""

    written = Signal(str, str)              # slot, its picture's URL

    def __init__(self, folder: Path) -> None:
        super().__init__()
        self._folder = Path(folder)
        self._names: dict[str, str] = {}    # slot -> its picture's file name
        self._wanted: dict[str, str] = {}   # slot -> the newest name asked for (read under the lock on the worker)
        self._files = threading.Lock()      # one worker at a time in the folder
        self._checked: object = None        # the stored slots the folder was last compared with
        # A slot whose picture is still to be taken: a load without one owes it to the next generation.
        self.owed: OwedPicture | None = None

    def url(self, slot_id: str, fingerprint: str) -> str:
        """The picture of this stored layout, or ""."""
        name = _picture_name(slot_id, fingerprint)
        return QUrl.fromLocalFile(str(self._folder / name)).toString() if self._names.get(slot_id) == name else ""

    def check(self, stored_slots: Any, threads: Any) -> None:
        """Compare the folder with the stored slots on a worker: learn which pictures there are and delete those whose
        slot is gone or holds another layout now. Once per change of the slots."""
        if self._checked is stored_slots and stored_slots is not None:
            return
        self._checked = stored_slots
        threads.submit_io_task(self._compare_folder, stored_slots, dict(self._wanted))

    def _saved_since(self, slot_id: str, name: str, known: Mapping[str, str]) -> bool:
        """A picture asked for after the folder's check began: its slot is newer than the slots the check reads."""
        return self._wanted.get(slot_id) == name != known.get(slot_id)

    def _compare_folder(self, stored_slots: Any, known: Mapping[str, str]) -> None:     # worker (all frozen)
        slots = stored_slots.get("slots") if isinstance(stored_slots, Mapping) else None
        slots = slots if isinstance(slots, Mapping) else {}
        with self._files:
            try:
                found = [entry.name for entry in os.scandir(self._folder)]
            except FileNotFoundError:
                return
            kept: dict[str, str] = {}
            for name in found:
                match = _PICTURE_NAME.fullmatch(name)
                payload = slots.get(match.group(1)) if match else None
                if match and (self._saved_since(match.group(1), name, known) or isinstance(payload, Mapping)
                              and layout_slot_fingerprint(payload) == match.group(2)):
                    kept[match.group(1)] = name
                elif match or name.endswith(".tmp"):
                    (self._folder / name).unlink(missing_ok=True)
        _on_the_gui_thread(self._found, kept, known)

    def _found(self, names: dict[str, str], known: Mapping[str, str]) -> None:
        self._names = {**names, **{slot: name for slot, name in self._names.items()
                                   if self._saved_since(slot, name, known)}}

    def keep(self, slot_id: str, fingerprint: str, frame: Any, threads: Any) -> None:
        """Make ``frame`` (a ``SceneFrame``) this slot's picture, in place of any it had."""
        name = _picture_name(slot_id, fingerprint)
        self._wanted[slot_id] = name
        threads.submit_io_task(self._write, slot_id, name, frame)

    def _write(self, slot_id: str, name: str, frame: Any) -> None:      # worker
        try:
            picture = frame.picture()
            with self._files:
                if self._wanted.get(slot_id) != name:
                    return                                              # saved again meanwhile
                self._folder.mkdir(parents=True, exist_ok=True)
                partly = self._folder / f"{name}.tmp"
                if not picture.save(str(partly), "JPG", _JPEG_QUALITY):
                    raise OSError(f"Qt could not write {partly.name}")
                os.replace(partly, self._folder / name)
                for entry in list(os.scandir(self._folder)):
                    match = _PICTURE_NAME.fullmatch(entry.name)
                    if match and match.group(1) == slot_id and entry.name != name:
                        (self._folder / entry.name).unlink(missing_ok=True)
        except Exception as exc:
            logger.warning("[LAYOUT_SLOT] Slot %s's picture was not written: %s", slot_id, exc)
            return
        logger.info("[LAYOUT_SLOT] Slot %s's picture written", slot_id)
        _on_the_gui_thread(self._is_written, slot_id, name)

    def _is_written(self, slot_id: str, name: str) -> None:
        if self._wanted.get(slot_id) == name:
            self._names[slot_id] = name
            self.written.emit(slot_id, QUrl.fromLocalFile(str(self._folder / name)).toString())


def _on_the_gui_thread(work: Any, *args: Any) -> None:
    from core.threading.manager import ThreadManager

    ThreadManager.run_on_ui_thread(work, *args)


def _slots_text(slots: tuple[str, ...]) -> str:
    """"slot 5", or "slots 5 and 7"."""
    return f"slot {slots[0]}" if len(slots) == 1 else f"slots {', '.join(slots[:-1])} and {slots[-1]}"


def same_as_text(slots: tuple[str, ...]) -> str:
    """"Same as slot 5", or "Same as slots 5 and 7"."""
    return f"Same as {_slots_text(slots)}" if slots else ""


def replaced_text(copies: tuple[str, ...]) -> str:
    """What becomes of the layout a save replaces. ``copies`` are the other slots that hold it."""
    if not copies:
        return "The saved layout will be lost"
    return f"{'A copy stays' if len(copies) == 1 else 'Copies stay'} in {_slots_text(copies)}"


class LayoutSlotPreviews:
    """One display generation's slot keys. ``manager`` (held weakly) is its ``DisplayManager``."""

    def __init__(self, manager: Any) -> None:
        self._manager = weakref.ref(manager)
        self._pictures: LayoutSlotPictures | None = None
        self._runtime_generation = getattr(manager, "_runtime_generation", None)   # its deadlines end with it
        self._read: Any | None = None       # the scene's frame being read
        self._frame: Any | None = None      # the frame read as the first preview slid in, while any preview is up
        self._frame_of: Any | None = None   # the stored widgets it shows: changed since, the frame shows another
        self._wanted: OwedPicture | None = None         # the slot that waits for the frame being read
        self._settle: Any | None = None

    # The generation's parts --------------------------------------------------------------------------------------------
    def set_pictures(self, pictures: LayoutSlotPictures) -> None:
        """The session's pictures (handed from generation to generation). Nothing is read here: a display's start neither
        waits for the pictures' folder nor fails with it."""
        self._pictures = pictures
        pictures.written.connect(self._on_written)

    def attach(self, unit: Any) -> None:
        model = unit.runtime.layout_slot_preview
        model.shownChanged.connect(self._on_shown_changed)
        model.hidden.connect(self._on_hidden)

    def retire(self) -> None:
        pictures, self._pictures = self._pictures, None
        if pictures is not None:
            pictures.written.disconnect(self._on_written)
        if self._settle is not None:
            self._settle.cancel()
        read, self._read = self._read, None
        if read is not None:
            read.cancel()
        self._frame = self._frame_of = self._wanted = None

    def revealed(self) -> None:
        """This generation's cards are on screen: the pictures' folder is compared with the slots, and a slot loaded
        without a picture takes it once the cards have settled."""
        pictures = self._pictures
        manager = self._manager()
        if manager is None or pictures is None:
            return
        if manager.settings_manager is not None:
            pictures.check(self._widgets(manager).get(LAYOUT_SLOTS_SETTINGS_KEY), self._threads(manager))
        if pictures.owed is not None and self._settle is None:
            from core.threading.manager import ThreadManager

            if pictures.owed.layout is None:
                pictures.owed = pictures.owed._replace(layout=self._layout_now(manager))
            self._settle = ThreadManager.single_shot(SETTLE_MS, self._take_owed)

    def loaded(self, slot_id: str, widgets: Mapping[str, Any]) -> None:
        """The next generation shows this slot of ``widgets`` (a key's load or the menu's)."""
        pictures = self._pictures
        settle, self._settle = self._settle, None
        if settle is not None:                          # the load before this one: its cards go before they settle
            settle.cancel()
        payload = stored_layout_slot(widgets, slot_id)
        if pictures is not None and payload is not None:
            fingerprint = layout_slot_fingerprint(payload)
            pictures.owed = None if pictures.url(slot_id, fingerprint) else OwedPicture(slot_id, fingerprint, None)

    def _layout_now(self, manager: Any) -> str:
        return layout_slot_fingerprint(capture_layout_slot(self._widgets(manager)))

    # The keys ----------------------------------------------------------------------------------------------------------
    def load_pressed(self, unit: Any, slot_id: str) -> None:
        manager = self._manager()
        if manager is None or manager.settings_manager is None:
            return
        if fullscreen_edit_open(manager):
            manager.layout_slots.load(slot_id)          # refuses, and says so
            return
        model = unit.runtime.layout_slot_preview
        widgets = self._widgets(manager)
        payload = stored_layout_slot(widgets, slot_id)
        if payload is None:
            self._show(unit, LayoutSlotCard(NOTE, slot_id, "Empty slot", names="Nothing is saved here yet",
                                            keys=("Shift", slot_id), then="to save this layout here"))
            return
        if not model.completes(LOAD, slot_id):
            self._show(unit, self._slot_card(LOAD, widgets, slot_id, payload, keys=(slot_id,), then="again to load"))
            return
        model.dismiss()
        if not manager.layout_slots.load(slot_id):
            logger.warning("[LAYOUT_SLOT] Slot %s was shown but did not load", slot_id)

    def save_pressed(self, unit: Any, slot_id: str) -> None:
        manager = self._manager()
        if manager is None or manager.settings_manager is None:
            return
        if fullscreen_edit_open(manager):
            manager.layout_slots.save(slot_id)          # refuses, and says so
            return
        model = unit.runtime.layout_slot_preview
        widgets = self._widgets(manager)
        payload = stored_layout_slot(widgets, slot_id)
        if payload is not None and not model.completes(REPLACE, slot_id):
            self._show(unit, self._slot_card(REPLACE, widgets, slot_id, payload, heading="Replace the saved layout?",
                                             keys=("Shift", slot_id), then="again to replace"))
            return
        self._read_scene(unit, widgets)                 # an empty slot saves at once: its picture is this frame
        shown = self._frame_of is widgets
        if not manager.layout_slots.save(slot_id):
            self._show(unit, LayoutSlotCard(NOTE, slot_id, "Not saved", names="The layout could not be saved here"))
            return
        widgets = self._widgets(manager)
        payload = stored_layout_slot(widgets, slot_id)
        if payload is None:
            return
        coming = self._want_picture(manager, slot_id, layout_slot_fingerprint(payload), shown=shown)
        self._show(unit, self._slot_card(NOTE, widgets, slot_id, payload, heading="Saved here", awaited=coming))

    def dismiss(self) -> None:
        """Esc: every preview slides out."""
        manager = self._manager()
        for unit in manager._live_quick_units() if manager is not None else ():
            unit.runtime.layout_slot_preview.dismiss()

    # What a preview says -------------------------------------------------------------------------------------------------
    @staticmethod
    def _widgets(manager: Any) -> Mapping[str, Any]:
        widgets = manager.settings_manager.get("widgets")       # the stored value itself: read, never changed
        return widgets if isinstance(widgets, Mapping) else {}

    def _slot_card(self, kind: str, widgets: Mapping[str, Any], slot_id: str, payload: Mapping[str, Any], *,
                   heading: str = "", keys: tuple[str, ...] = (), then: str = "",
                   awaited: bool = False) -> LayoutSlotCard:
        contents = next(slot for slot in describe_layout_slots(widgets.get(LAYOUT_SLOTS_SETTINGS_KEY),
                                                               given_widget_names(widgets)) if slot.slot_id == slot_id)
        copies = layout_slots_like(widgets, slot_id)
        same_as = same_as_text(copies) if kind != REPLACE else ""       # a replace says it as what is left
        size = contents.size()
        named, room = len(contents.widgets), NAMES_LENGTH - (4 + 0.9 * len(same_as) if same_as else 0)
        while named > 1 and len(f"{size}: {contents.summary(widgets=named)}") > room:
            named -= 1
        pictures = self._pictures
        picture = pictures.url(slot_id, layout_slot_fingerprint(payload)) if pictures is not None and not awaited else ""
        sketch = () if picture or awaited else sketch_layout(payload, widgets)
        aside = ""
        if kind == REPLACE:
            aside = replaced_text(copies)
        elif keys and not picture:
            aside = "No picture yet, positions only" if sketch else "No picture yet"
        return LayoutSlotCard(kind, slot_id, heading or f"Slot {slot_id}",
                              names=f"{size}: {contents.summary(widgets=named)}" if contents.widgets else size,
                              keys=keys, then=then, aside=aside, loses=kind == REPLACE and not copies, same_as=same_as,
                              picture=picture, awaited=awaited, sketch=sketch)

    def _show(self, unit: Any, card: LayoutSlotCard) -> None:
        manager = self._manager()
        self._read_scene(unit, self._widgets(manager))
        model, window = unit.runtime.layout_slot_preview, unit.runtime.window
        pixels = window.scene_pixels()
        model.set_display(pixels.width(), pixels.height(), float(window.devicePixelRatio()))
        model.show(card)

    def _on_shown_changed(self, _shown: bool) -> None:
        """Esc closes a preview on whichever display has the keyboard."""
        manager = self._manager()
        units = manager._live_quick_units() if manager is not None else ()
        any_shown = any(unit.runtime.layout_slot_preview.showing for unit in units)
        for unit in units:
            unit.runtime.input_controller.set_layout_slot_preview_shown(any_shown)

    def _on_hidden(self) -> None:
        manager = self._manager()
        if manager is None or self._any_on_screen(manager):
            return
        self._frame = self._frame_of = None
        self._take_owed()

    def _on_written(self, slot_id: str, url: str) -> None:
        manager = self._manager()
        for unit in manager._live_quick_units() if manager is not None else ():
            unit.runtime.layout_slot_preview.set_picture(slot_id, url)

    # The scene's frame ---------------------------------------------------------------------------------------------------
    @staticmethod
    def _threads(manager: Any) -> Any:
        from core.threading.manager import ThreadManager

        return manager._thread_manager or ThreadManager.require_app_shared()

    @staticmethod
    def _any_on_screen(manager: Any) -> bool:
        return any(unit.runtime.layout_slot_preview.on_screen for unit in manager._live_quick_units())

    def _read_scene(self, unit: Any, widgets: Mapping[str, Any]) -> None:
        """Read the scene as the first preview arrives over it, once while any preview is up."""
        manager = self._manager()
        if manager is None or self._read is not None or self._frame is not None or self._any_on_screen(manager):
            return
        if self._start_read(manager, unit):
            self._frame_of = widgets

    @staticmethod
    def _picture_unit(manager: Any, pressed: Any | None) -> Any | None:
        """The display a slot's picture shows: the one with the most cards of the layout (the Visualizer is one), and
        where two have as many, the one whose key was pressed."""
        return max(manager._live_quick_units(), default=None, key=lambda unit: (
            unit.runtime.scene_controller.ordinary_widget_host.live_count + (unit is manager.visualizer_admission.display),
            unit is pressed))

    @staticmethod
    def _shows_plain_layout(manager: Any, unit: Any) -> bool:
        """Whether its scene shows the layout as a load gives it: revealed and not fading, with no Edit, menu or PAUSED
        over it, and not covered by the display-wide Visualizer."""
        fades, scene = manager.renewal_fades, unit.runtime.scene_controller
        return bool(manager.startup_reveal.is_complete and not fades.is_fading_out and not fades.is_revealing
                    and not manager.pause.work_held and manager.paused_overlay.opacity <= 0.0
                    and not manager._quick_custom_layout_owner.is_active and not takeover_blocks_layout(manager)
                    and not scene.ordinary_widgets_covered and not unit.runtime.context_menu_model.menuVisible)

    def _start_read(self, manager: Any, pressed: Any | None) -> bool:
        unit = self._picture_unit(manager, pressed)
        if unit is None or not self._shows_plain_layout(manager, unit):
            return False
        window = unit.runtime.window
        region = window.scene_pixels()
        if region.isEmpty():
            return False
        from rendering.quick.scene_picture import read_scene_picture

        self._read = read_scene_picture(window, region, picture_width_px(region.width()), self._on_frame)
        return True

    def _on_frame(self, frame: Any | None) -> None:
        read, self._read = self._read, None
        if read is not None:
            read.deleteLater()
        manager = self._manager()
        wanted, self._wanted = self._wanted, None
        if manager is None or self._pictures is None:
            return
        if wanted is not None:
            if frame is None:
                self._pictures.owed = wanted
            else:
                self._pictures.keep(wanted.slot_id, wanted.fingerprint, frame, self._threads(manager))
        self._frame = frame if self._any_on_screen(manager) else None
        if wanted is None and self._frame is None:
            self._take_owed()       # it came while this was being read

    def _want_picture(self, manager: Any, slot_id: str, fingerprint: str, *, shown: bool) -> bool:
        """The layout on screen was saved: its picture is the frame read as the preview arrived (``shown``: of this
        layout; True, it comes in a moment), or a later one."""
        pictures = self._pictures
        if pictures is None:
            return False
        owed = OwedPicture(slot_id, fingerprint, layout=fingerprint)
        if shown and self._frame is not None:
            pictures.keep(slot_id, fingerprint, self._frame, self._threads(manager))
        elif shown and self._read is not None:
            self._wanted = owed
        else:
            pictures.owed = owed
            return False
        return True

    def _take_owed(self) -> None:
        """Take the picture still owed to a slot, if the screen shows that slot's layout plainly now."""
        self._settle = None
        manager, pictures = self._manager(), self._pictures
        if manager is None or pictures is None or pictures.owed is None or self._read is not None:
            return
        owed = pictures.owed
        if owed.layout is None:                         # just loaded: its cards are not in yet, ``revealed`` waits for them
            return
        payload = stored_layout_slot(self._widgets(manager), owed.slot_id)
        if payload is None or layout_slot_fingerprint(payload) != owed.fingerprint \
                or self._layout_now(manager) != owed.layout:
            pictures.owed = None                        # the slot or the layout on screen changed since
            logger.debug("[LAYOUT_SLOT] Slot %s's picture is no longer owed", owed.slot_id)
            return
        if not self._any_on_screen(manager) and self._start_read(manager, None):
            pictures.owed, self._wanted = None, owed


__all__ = ["LayoutSlotPictures", "LayoutSlotPreviews", "PICTURES_FOLDER", "SETTLE_MS", "VALID_LAYOUT_SLOT_IDS",
           "replaced_text", "same_as_text"]
