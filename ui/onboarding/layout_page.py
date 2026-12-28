"""The Layout Settings tab, in two pills: Widget Layout (Arrange, saved slots and layout reset; Arrange is built only
on demand) and Context Menu (what the saver's right-click menu shows)."""
from copy import deepcopy

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QHBoxLayout, QVBoxLayout, QWidget

from core.settings.layout_slots import (
    VALID_LAYOUT_SLOT_IDS,
    describe_layout_slots,
    get_layout_slot_payload,
    save_layout_slot,
)
from core.settings.widget_family_catalog import given_widget_names
from ui.onboarding.common import SLOT_KEYS_HELP, Page, action, text_label
from ui.onboarding.context_menu_section import ContextMenuSection
from ui.styled_popup import StyledPopup
from ui.tabs.section_pills import SectionPills
from ui.tabs.shared_styles import build_bucket_toggle
from ui.widgets.styled_combo_box import StyledComboBox


class LayoutPage(SectionPills, Page):
    # This page wrote widget positions or routes (Arrange Apply, Reset Widget Layouts); Settings reloads the
    # Widgets pages that show them, so a page built earlier never shows or saves back a stale position (1D.12 A).
    widgetsWritten = Signal()

    def __init__(self, settings, parent=None):
        super().__init__(settings, parent, scrollable=True)
        self.arrange = None
        self.body.addWidget(text_label("Layout", heading=True))
        self.body.addWidget(text_label("Arrange your widgets on each display, keep layouts in slots, and choose what the right-click menu shows."))
        self._build_section_pills(self.body, self.scroll_area, (
            ("widgets", "Widget Layout", self._create_widget_layout),
            ("context_menu", "Context Menu", self._create_context_menu),
        ))
        self.body.addStretch()
        self.refresh()

    def _create_widget_layout(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 8)               # the last heading's shadow
        layout.setSpacing(self.body.spacing())
        self.arrange_toggle, _, self.arrange_layout = build_bucket_toggle(layout, "Arrange Widgets", on_toggle=self._open_arrange)
        self.arrange_toggle.setToolTip("Move and scale widgets on a map of your displays. Nothing is saved until Apply.")
        self.slots_toggle, _, slots = build_bucket_toggle(layout, "Layout Slots")
        self.slots_toggle.setToolTip("Save whole widget layouts to numbered slots and load them back.")
        slots.addWidget(text_label("Slots include fonts, positions, monitors, Clock modes and widget visibility. Load into the editor to review before applying."))
        self.slots = StyledComboBox(); slots.addWidget(self.slots)
        self.slots.setAccessibleName("Layout Slot")
        row = QHBoxLayout()
        row.addWidget(action("Load into editor", self.load_slot))
        self.save_slot_button = action("Save to slot", self.save_slot)
        row.addWidget(self.save_slot_button); row.addStretch(); slots.addLayout(row)
        self.slot_status = text_label(""); slots.addWidget(self.slot_status)
        slots.addWidget(text_label(SLOT_KEYS_HELP))
        self.reset_toggle, _, reset = build_bucket_toggle(layout, "Reset Widget Layouts")
        self.reset_toggle.setToolTip("Restore authored positions and monitor routes; content settings and slots are kept.")
        reset.addWidget(text_label("Restore authored parent positions and monitor routes and clear CUSTOM placements. Widget content settings, accounts and saved layout slots are kept."))
        row = QHBoxLayout()
        row.addWidget(action("Reset Widget Layouts", self.reset_layouts)); row.addStretch(); reset.addLayout(row)
        return page

    def _create_context_menu(self) -> QWidget:
        self.context_menu = ContextMenuSection(self.settings)
        return self.context_menu

    def _open_arrange(self, checked):
        if checked and self.arrange is None:
            from ui.onboarding.arrange import ArrangePage
            self.arrange = ArrangePage(self.settings, self, show_slots=False)
            self.arrange.pendingChanged.connect(self._pending_changed)
            self.arrange.applied.connect(self.widgetsWritten.emit)
            self.arrange_layout.addWidget(self.arrange)
        if checked:
            self.arrange.refresh()

    def resolve_pending_arrange(self) -> bool:
        """Leaving Layout (tab, Guided Setup, closing Settings): settle an Arrange draft.

        False means the operator chose to stay in Arrange.
        """

        return self.arrange is None or self.arrange.resolve_pending()

    def _pending_changed(self, pending):
        self.save_slot_button.setEnabled(not pending)
        self.slot_status.setText("Apply or discard your Arrange draft before saving a slot." if pending else "")

    def refresh(self):
        selected = self.slots.currentData()
        self.slots.clear()
        saved = {slot.slot_id: slot for slot in describe_layout_slots(
            self.settings.get("widgets.layout_slots"), given_widget_names(self.settings.get("widgets")))}
        for slot_id in VALID_LAYOUT_SLOT_IDS:
            slot = saved.get(slot_id)
            description = "empty" if slot is None else slot.summary()
            if slot is not None and slot.displays:
                description += " · displays " + ", ".join(slot.displays)
            self.slots.addItem(f"{slot_id} — {description}", slot_id)
        if selected is not None:
            self.slots.setCurrentIndex(self.slots.findData(selected))
        self.context_menu.refresh()
        if self.arrange is not None:
            self.arrange.refresh()

    def showEvent(self, event):
        super().showEvent(event)
        self.refresh()

    def load_slot(self):
        slot_id = self.slots.currentData()
        if get_layout_slot_payload(self.settings.get("widgets"), slot_id) is None:
            self.slot_status.setText("This slot is empty. Arrange a layout and save it here first."); return
        self.arrange_toggle.setChecked(True)
        self._open_arrange(True)
        self.arrange.load_slot(slot_id)

    def save_slot(self):
        if self.arrange is not None and self.arrange.model.pending:
            self._pending_changed(True); return
        slot_id = self.slots.currentData()
        widgets = self.settings.get("widgets")
        if get_layout_slot_payload(widgets, slot_id) is not None and not StyledPopup.question(self, "Replace layout slot", f"Replace saved slot {slot_id}?", yes_text="Replace", no_text="Cancel", default_to_yes=False):
            return
        saved = save_layout_slot(widgets, slot_id)
        if saved is not None:
            self.settings.set("widgets", saved)
            self.refresh()
            self.slot_status.setText(f"Saved slot {slot_id}.")

    def reset_layouts(self):
        if not StyledPopup.question(self, "Reset Widget Layouts", "Restore authored parent positions and monitor routes and clear CUSTOM placements? Content settings, accounts and saved layout slots are kept.", yes_text="Reset", no_text="Cancel", default_to_yes=False):
            return
        from rendering.widget_descriptors import restore_all_custom_layouts_to_authored_layout
        widgets = deepcopy(self.settings.get("widgets"))
        restored = restore_all_custom_layouts_to_authored_layout(widgets)
        if restored:
            self.settings.set("widgets", widgets)
        if self.arrange is not None:
            self.arrange.discard()
        self.refresh()
        if restored:
            self.widgetsWritten.emit()
