"""What the Theme Studio's shell (``qml/AppearanceShell.qml``) talks to: the draft's header, the stage's view and frames.

The mode-neutral half (history, notices, window chrome) is ``ui.studio.editor_bridge.EditorBridge``.
"""
from __future__ import annotations

import json
from typing import Any

from PySide6.QtCore import Property, QObject, Signal, Slot

from ui.studio.appearance.colour_sets import colour_sets
from ui.studio.appearance.draft import NAME
from ui.studio.appearance.inspector import ColoursPanel, PartsPanel, palette
from ui.studio.appearance.outline import Box
from ui.studio.appearance.part_fields import parse_hex
from ui.studio.appearance.parts import PARTS, state_of
from ui.studio.appearance.preview_views import BACKDROPS, STATE_TITLES, VIEWS, preview_view
from ui.studio.appearance.row_list import RowList
from ui.studio.editor_bridge import EditorBridge, attached

PARTS_PANEL, COLOURS_PANEL = "parts", "colours"
_SET_COLOUR = "set#rgb"
_PALETTE_MOST = 14
_NO_SPOT = {"source": "", "title": "", "passing": False}


class AppearanceBridge(EditorBridge):
    # The base's ``headerChanged`` and ``workspaceChanged``, relayed for this class's own properties (``editor_bridge``).
    draftChanged = Signal()
    viewChanged = Signal()
    frameChanged = Signal()
    stageChanged = Signal()
    panelChanged = Signal()             # which list, its filter, its search
    editorChanged = Signal()            # what is selected, and the shape of its controls
    originChanged = Signal()            # where the selected value comes from
    spotChanged = Signal()              # finding parts on the stage: whether, what is lit
    outlineChanged = Signal()           # where what is edited is on the stage, or which page has it
    revealed = Signal(str, int)         # NumberField's (no exact entry is opened from elsewhere here)

    def __init__(self, controller) -> None:
        super().__init__(controller)
        self._pages = {view.view_id: view.pages[0].page_id for view in VIEWS}
        self._states = {view.view_id: view.states[0] for view in VIEWS}
        self._backdrop = BACKDROPS[0]
        self._frame: dict[str, Any] = {"source": ""}
        self._busy = ""
        self._stopped = ""
        self._searching = ""
        self._spot: dict[str, Any] = dict(_NO_SPOT)
        self._outline: tuple[Box, ...] = ()
        self._offer = ("", "", ())                          # its words, its button's, the page that opens
        self._panel = PARTS_PANEL
        self.parts, self.colours = PartsPanel(controller.session, controller.styles), ColoursPanel(controller.session)
        self.parts.scope = preview_view(self._workspace).scope
        self._part_rows = RowList(self, self.parts.state)
        self._colour_rows = RowList(self, self.colours.state)
        self._editor: dict[str, Any] = {}
        self._origin: dict[str, Any] = {}
        self._refresh_panel()
        self.headerChanged.connect(self.draftChanged)
        self.workspaceChanged.connect(self.viewChanged)

    def studio_title(self) -> str:
        return "Theme Studio"

    themeName = Property(str, lambda self: self._c.theme_name, notify=draftChanged)
    themeOrigin = Property(str, lambda self: self._c.files.origin(self._c.theme_id), notify=draftChanged)
    canSave = Property(bool, lambda self: self._c.can_save, notify=draftChanged)
    saveText = Property(str, lambda self: self._save_text(), notify=draftChanged)

    def revert_text(self) -> str:
        return "Revert: everything as it was last saved (undoable)"

    def modified_text(self) -> str:
        return "Modified since it was last saved"

    def _save_text(self) -> str:
        """What Save does with this draft, for its tooltip."""
        if not self._c.can_save:
            return "Nothing to save"
        if self._c.files.is_own(self._c.theme_id):
            return "Save your theme and use it (Ctrl+S). Undo in Settings returns to the version before."
        return "Save as a theme of your own and use it (Ctrl+S). The one it was made from stays as it is."

    # what the user does with the whole theme ----------------------------------------------------------------------------------
    @Slot()
    @attached
    def save(self) -> None:
        if self._c.can_save:
            self._c.save()

    @Slot()
    @attached
    def saveAsNew(self) -> None:
        self._c.save(as_new=True)

    @Slot()
    @attached
    def exportTheme(self) -> None:
        self._c.export_theme()

    @Slot()
    @attached
    def importTheme(self) -> None:
        self._c.import_theme()

    @Slot(str)
    @attached
    def renameTheme(self, name: str) -> None:
        self._guard(lambda: self._c.session.set((NAME,), name, "Name"))

    def on_session_changed(self, reason: str) -> None:
        self.edited()
        if reason == "preview":
            self._refresh_values(self._c.session.preview_keys)
            return
        self.colours.end()
        self._refresh_panel()
        self.headerChanged.emit()

    # the view ----------------------------------------------------------------------------------------------------------------
    def workspace_tabs(self) -> list[dict]:
        return [{"id": view.view_id, "title": view.title, "icon": view.icon, "help": view.help} for view in VIEWS]

    def _on_workspace(self) -> None:
        self._c.show_view()
        self.parts.scope = preview_view(self._workspace).scope
        self._refresh_panel()

    @property
    def page_id(self) -> str:
        return self._pages[self._workspace]

    @property
    def state_id(self) -> str:
        return self._states[self._workspace]

    @property
    def backdrop_id(self) -> str:
        return self._backdrop

    pages = Property("QVariantList", lambda self: [{"id": page.page_id, "title": page.title}
                                                   for page in preview_view(self._workspace).pages], notify=viewChanged)
    page = Property(str, lambda self: self.page_id, notify=viewChanged)
    #: How the controls of the view can be shown (none where they have but one way), and how they are.
    states = Property("QVariantList", lambda self: self._state_choices(), notify=viewChanged)
    state = Property(str, lambda self: self.state_id, notify=viewChanged)
    backdrops = Property("QVariantList", lambda self: [{"id": name, "title": name.title()} for name in BACKDROPS],
                         constant=True)
    backdrop = Property(str, lambda self: self._backdrop, notify=viewChanged)

    def _state_choices(self) -> list[dict[str, str]]:
        states = preview_view(self._workspace).states
        return [{"id": state, "title": STATE_TITLES[state]} for state in states] if len(states) > 1 else []

    @Slot(str)
    @attached
    def setPage(self, page_id: str) -> None:
        if page_id in {page.page_id for page in preview_view(self._workspace).pages}:
            self.open_page(self._workspace, page_id, self.state_id)

    @Slot(str)
    @attached
    def setState(self, state: str) -> None:
        if state in preview_view(self._workspace).states:
            self.open_page(self._workspace, self.page_id, state)

    @Slot(str)
    @attached
    def setBackdrop(self, backdrop: str) -> None:
        if backdrop == self._backdrop or backdrop not in BACKDROPS:
            return
        self._backdrop = backdrop
        self._c.show_view()
        self.viewChanged.emit()

    # the side panel ----------------------------------------------------------------------------------------------------------
    @property
    def _listed(self) -> PartsPanel | ColoursPanel:
        return self.parts if self._panel == PARTS_PANEL else self.colours

    panel = Property(str, lambda self: self._panel, notify=panelChanged)
    partRows = Property(QObject, lambda self: self._part_rows, constant=True)
    colourRows = Property(QObject, lambda self: self._colour_rows, constant=True)
    filters = Property("QVariantList", lambda self: [{"id": name, "title": title} for name, title in self._listed.FILTERS],
                       notify=panelChanged)
    filter = Property(str, lambda self: self._listed.filter, notify=panelChanged)
    search = Property(str, lambda self: self._listed.search, notify=panelChanged)
    editor = Property("QVariantMap", lambda self: self._editor, notify=editorChanged)
    selectedRow = Property(int, lambda self: self._part_rows.row_of(self.parts.selected), notify=editorChanged)
    origin = Property("QVariantMap", lambda self: self._origin, notify=originChanged)
    palette = Property("QVariantList", lambda self: palette(self._c.session, _PALETTE_MOST), notify=draftChanged)

    def _refresh_panel(self) -> None:
        """What is listed, selected or committed changed: the shown list and its editor follow."""
        self.colours.refresh()
        rows = self._part_rows if self._panel == PARTS_PANEL else self._colour_rows
        rows.show(self._listed.rows())
        editor = self._listed.editor()
        if editor != self._editor:
            self._editor = editor
            self.editorChanged.emit()
        self._show_values()
        self._c.locator.choose(self._edited_parts())

    def _edited_parts(self) -> tuple[str, ...]:
        """What an edit in the editor changes: the selected part, or the places of the selected colour that are ticked."""
        if self._panel == PARTS_PANEL:
            return (self.parts.selected,) if self.parts.selected in PARTS else ()
        return tuple(dict.fromkeys(use.part.key for use in self.colours.changed_uses()))

    def _refresh_values(self, keys: frozenset[str]) -> None:
        """A drag changed ``keys``: the rows and controls that show them follow, nothing else."""
        if self._panel == PARTS_PANEL:
            self._part_rows.refresh(self.parts.touched(keys))
        else:
            self.colours.refresh()
            self._colour_rows.refresh()
        self._show_values()

    def _show_values(self) -> None:
        self._values.publish(self._listed.editor_values())
        origin = self.parts.origin() if self._panel == PARTS_PANEL else {}
        if origin != self._origin:
            self._origin = origin
            self.originChanged.emit()

    def _narrow(self, **said: str) -> None:
        for name, value in said.items():
            setattr(self._listed, name, value)
        self._refresh_panel()
        self.panelChanged.emit()

    @Slot(str)
    @attached
    def setPanel(self, panel: str) -> None:
        if panel == self._panel or panel not in (PARTS_PANEL, COLOURS_PANEL):
            return
        self.apply_pending_previews()
        self._c.session.end_gesture()
        self._panel = panel
        self._refresh_panel()
        self.panelChanged.emit()

    @Slot(str)
    @attached
    def setFilter(self, name: str) -> None:
        if name in dict(self._listed.FILTERS):
            self._narrow(filter=name)

    @Slot(str)
    @attached
    def setSearch(self, text: str) -> None:
        if text != self._listed.search:
            self._narrow(search=text)

    @Slot(str)
    @attached
    def pickRow(self, row_id: str) -> None:
        """A row was clicked: a bucket opens or closes, a part or a colour is selected, a use is taken in or left out."""
        kind, _slash, name = row_id.partition("/")
        if row_id in PARTS:
            self.selectPart(row_id)
        elif self._panel == PARTS_PANEL:
            self.parts.toggle(row_id)
            self._refresh_panel()
        elif kind == "set":
            self.colours.select(name)
            self._refresh_panel()
        elif kind == "use":
            self.colours.toggle_use(name)
            self._refresh_panel()

    @Slot(str)
    @attached
    def selectPart(self, key: str) -> None:
        """Select a part wherever it is listed; the stage shows the surfaces its half of the theme draws, with their controls
        in the state it is of."""
        if key not in PARTS:
            return
        self._edit_part(key)
        shown = preview_view(self._workspace)
        view = shown if shown.scope == PARTS[key].scope else next(view for view in VIEWS if view.scope == PARTS[key].scope)
        state = state_of(key)
        self.open_page(view.view_id, self._pages[view.view_id], state if state in view.states else view.states[0])

    def _edit_part(self, key: str) -> None:
        self.parts.reveal(key)
        self._panel = PARTS_PANEL
        self._refresh_panel()
        self.panelChanged.emit()

    @Slot()
    @attached
    def openColour(self) -> None:
        """The selected part's colour, everywhere it is used."""
        part = PARTS.get(self.parts.selected)
        if part is None or not self._editor.get("colour"):
            return
        colour = parse_hex(self._values.get(self._editor["colour"], ""))
        if colour in colour_sets(self._c.session.committed_values):
            self._panel = COLOURS_PANEL
            self.colours.select_colour(colour)
            self._refresh_panel()
            self.panelChanged.emit()

    # edits -------------------------------------------------------------------------------------------------------------------
    @Slot(str, str)
    @attached
    def beginEdit(self, field_id: str, _label: str) -> None:
        self._guard(lambda: self._begin(field_id))

    def _begin(self, field_id: str) -> None:
        self._c.session.end_gesture()
        self._c.session.begin_gesture(self.colours.begin() if field_id == _SET_COLOUR else self._part_of(field_id).full_title)

    @staticmethod
    def _part_of(field_id: str):
        return PARTS[field_id.rpartition("#")[0]]

    @Slot(str, int, float)
    @attached
    def previewValue(self, field_id: str, endpoint: int, value: float) -> None:
        self._queue_preview(field_id, endpoint, "value", float(value))

    @Slot(str, str)
    @attached
    def previewColour(self, field_id: str, colour: str) -> None:
        self._queue_preview(field_id, 0, "colour", str(colour))

    @Slot(str, str)
    @attached
    def previewGradient(self, field_id: str, stops: str) -> None:
        self._queue_preview(field_id, 0, "stops", json.loads(stops))

    def _apply_preview(self, field_id: str, _endpoint: int, _kind: str, new: Any) -> None:
        session = self._c.session
        if not session.gesture_active:
            self._begin(field_id)
        session.preview_many(self.colours.change(new) if field_id == _SET_COLOUR else self.parts.change(field_id, new))

    @Slot(str, str)
    @attached
    def commitGradient(self, field_id: str, stops: str) -> None:
        self.drop_pending_previews()
        self._commit(field_id, lambda: json.loads(stops))

    @Slot(str, str)
    @attached
    def commitColour(self, field_id: str, colour: str) -> None:
        """A colour chosen in one go: typed, or taken from the theme's own."""
        self.drop_pending_previews()
        self._commit(field_id, lambda: colour)

    @Slot(str, int, "QVariant")
    @attached
    def commitValue(self, field_id: str, _endpoint: int, value: Any) -> None:
        self.apply_pending_previews()
        self._commit(field_id, lambda: value)

    @Slot(str, int, str)
    @attached
    def commitText(self, field_id: str, _endpoint: int, text: str) -> None:
        """Exact entry; a number out of bounds is limited and the limit is said."""
        self.apply_pending_previews()
        self._commit(field_id, lambda: self._typed(field_id, text))

    def _typed(self, field_id: str, text: str) -> float:
        row = self.parts.limits(field_id)
        typed = float(str(text).strip().replace(row["units"].strip() or " ", "").replace(",", ".") or "nan")
        if typed != typed:
            raise ValueError("enter a number")
        value = min(row["max"], max(row["min"], typed / row["shownScale"]))
        if abs(value * row["shownScale"] - typed) > (0.5 * row["shownScale"] if row["integer"] else 0.0) + 1e-9:
            low, high = row["min"] * row["shownScale"], row["max"] * row["shownScale"]
            self.notify(f"{row['label']} goes from {low:g} to {high:g}{row['units']}.")
        return value

    def _commit(self, field_id: str, new: Any) -> None:
        def run() -> None:
            value = new()
            self._begin(field_id)
            self._apply_preview(field_id, 0, "", value)
            self._c.session.end_gesture()
        self._guard(run)

    @Slot(str)
    @attached
    def resetProperty(self, field_id: str) -> None:
        """Right click on a control's name: its part as the Studio opened with it."""
        if field_id != _SET_COLOUR:
            self.revertPart(field_id.rpartition("#")[0])

    @Slot(str)
    @attached
    def revertPart(self, key: str) -> None:
        part = PARTS[key]
        self._guard(lambda: self._c.session.reset_property((key,), f"{part.full_title}, Original"))

    @Slot(str)
    @attached
    def inheritPart(self, key: str) -> None:
        part = PARTS[key]
        self._guard(lambda: self._c.session.set((key,), None, f"{part.full_title}, Inherited"))

    # the stage ---------------------------------------------------------------------------------------------------------------
    #: The newest frame: its image source, the view it is of (a new one fades in, the same one is replaced) and its size in
    #: device and in logical pixels.
    frame = Property("QVariantMap", lambda self: self._frame, notify=frameChanged)
    previewBusy = Property(str, lambda self: self._busy, notify=stageChanged)
    #: Why there is no live preview any more; "" while there is one.
    previewStopped = Property(str, lambda self: self._stopped, notify=stageChanged)

    def show_frame(self, frame: dict[str, Any]) -> None:
        self._frame = frame
        self.frameChanged.emit()

    def set_stage(self, *, busy: str = "", stopped: str = "") -> None:
        if (busy, stopped) != (self._busy, self._stopped):
            self._busy, self._stopped = busy, stopped
            self.stageChanged.emit()

    # finding parts on it (``locator``) ---------------------------------------------------------------------------------------
    #: What is lit: its picture ("" for nothing), the part's name where the pointer chose it, and whether it goes by itself.
    spot = Property("QVariantMap", lambda self: self._spot, notify=spotChanged)
    picking = Property(bool, lambda self: self._c.locator.picking, notify=spotChanged)
    searching = Property(str, lambda self: self._searching, notify=stageChanged)

    def show_spot(self, spot: dict[str, Any] | None = None) -> None:
        self._spot = dict(spot or _NO_SPOT)
        self.spotChanged.emit()

    #: Boxes around what is edited, [x, y, width, height] each in logical pixels of the frame; none while it is not on it.
    outline = Property("QVariantList", lambda self: [list(box) for box in self._outline], notify=outlineChanged)
    offerText = Property(str, lambda self: self._offer[0], notify=outlineChanged)
    #: What the button beside it says; "" for no button.
    offerAction = Property(str, lambda self: self._offer[1], notify=outlineChanged)

    def show_outline(self, boxes: tuple[Box, ...]) -> None:
        if boxes != self._outline:
            self._outline = boxes
            self.outlineChanged.emit()

    def show_offer(self, text: str = "", action: str = "", page: tuple[str, ...] = ()) -> None:
        """What is edited is not on the stage: why, and the page (``open_page``) that has it."""
        if (text, action, page) != self._offer:
            self._offer = (text, action, page)
            self.outlineChanged.emit()

    @Slot()
    @attached
    def takeOffer(self) -> None:
        if self._offer[2]:
            self.open_page(*self._offer[2])

    @Slot()
    @attached
    def dismissOffer(self) -> None:
        self.show_offer()

    def set_searching(self, words: str) -> None:
        if words != self._searching:
            self._searching = words
            self.stageChanged.emit()

    def open_page(self, view_id: str, page_id: str, state: str) -> None:
        if (page_id, state) != (self._pages[view_id], self._states[view_id]):
            self._pages[view_id], self._states[view_id] = page_id, state
            if view_id == self._workspace:
                self._c.show_view()
            self.viewChanged.emit()
        if view_id != self._workspace:
            self.setWorkspace(view_id)

    @Slot(bool)
    @attached
    def setPicking(self, on: bool) -> None:
        self._c.locator.set_picking(on)

    @Slot(float, float)
    @attached
    def hoverStage(self, x: float, y: float) -> None:
        self._c.locator.hover(x, y)

    @Slot()
    @attached
    def leaveStage(self) -> None:
        self._c.locator.leave()

    @Slot(float, float)
    @attached
    def pickStage(self, x: float, y: float) -> None:
        """A click on the stage while picking: the part there is the one to edit, and the stage goes on showing it."""
        part = self._c.locator.pick(x, y)
        if part:
            self._edit_part(part)

    @Slot()
    @attached
    def showPlaces(self) -> None:
        """Light what the editor edits."""
        self._c.locator.show(self._edited_parts())

    @Slot()
    @attached
    def restartPreview(self) -> None:
        self._c.restart_preview()


__all__ = ["AppearanceBridge"]
