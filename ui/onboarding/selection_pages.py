"""Lazy Settings selection surfaces, backed by canonical admission and theme owners."""
from __future__ import annotations

import json
from copy import deepcopy
from functools import lru_cache

from PySide6.QtCore import QRectF, QSignalBlocker, QSize, QSizeF, Signal, Qt
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPixmap
from PySide6.QtWidgets import QCheckBox, QGridLayout, QHBoxLayout, QLabel, QListWidget, QListWidgetItem, QSizePolicy, QVBoxLayout, QWidget

from ui.widgets.continuous_border import OutlinedListWidget
from core.settings.capability_activation import (
    is_transition_activated, is_widget_family_effective, is_widget_switched_on,
    normalize_transition_capability_state, normalize_widget_capability_state,
    set_transition_activated, set_widget_family_activated, set_widget_switched_on,
)
from core.settings.context_menu_rows import CONTEXT_MENU_SECTIONS
from core.settings.models import normalize_when_nothing_plays
from core.settings.scene3d_quality import (
    SCENE3D_GENERAL_CHOICES, SCENE3D_SECTION, follows_general_tier, has_own_tier, read_scene3d_section, resolve_visualizer_tier,
)
from core.settings.visualizer_mode_registry import (iter_visualizer_mode_descriptors,
    iter_all_visualizer_mode_descriptors, is_mode_active, mode_unmet_reason, resolve_admissible_enabled_modes,
    resolve_effective_mode)
from core.settings.widget_family_catalog import get_widget_family_descriptors, get_widget_member_label
from rendering.transition_registry import iter_transition_descriptors, transition_unavailability_reason
from ui.onboarding.common import Page, ImagePanel, action, asset_bytes, asset_path, checkbox, CheckList, text_label, font_with_point_delta
from ui.tabs import shared_styles
from ui.tabs.display_tab import PICTURE_FITS
from ui.onboarding.state import current_setup_summary, saved_account_states
from ui.appearance_catalog import get_current_appearance_catalog
from ui.appearance_selection import read_appearance_state, select_appearance
from ui.widgets.dpr_pixmap import scale_pixmap_for_dpr
from ui.widgets.load_pill import LoadPill, load_words
from ui.widgets.nothing_plays_choice import (
    LABEL as NOTHING_PLAYS_LABEL, PAUSE_NOTE, PAUSE_SUMMARY, nothing_plays_choice)
from ui.widgets.segmented_choice import SegmentedChoice


def _check(text, checked, callback):
    check = checkbox(text)
    check.setChecked(checked)
    check.toggled.connect(callback)
    return check


def _family_labels(family_ids) -> str:
    """What people read for families: their catalog labels, never their ids."""
    labels = {family.family_id: family.label for family in get_widget_family_descriptors()}
    return ", ".join(labels.get(family_id, family_id) for family_id in family_ids)


def _member_label(member, family):
    if len(family.member_widget_ids) == 1:
        return family.label
    return get_widget_member_label(member)


class ThemePage(Page):
    def __init__(self, settings, parent=None):
        super().__init__(settings, parent)
        self.body.addWidget(text_label("Make yourself at home", heading=True))
        self.body.addWidget(text_label("Choose a theme for Settings and your widgets. It applies at once."))
        self.list = OutlinedListWidget(); self.list.setMinimumHeight(250)
        self.body.addWidget(self.list, 1)
        self.status = text_label(""); self.body.addWidget(self.status)
        self.list.currentItemChanged.connect(self._select)

    def refresh(self):
        selected = read_appearance_state(self.settings).selected_id
        with QSignalBlocker(self.list):
            self.list.clear()
            for entry in get_current_appearance_catalog().entries:
                item = QListWidgetItem(entry.name)
                item.setData(Qt.ItemDataRole.UserRole, entry.theme_id)
                self.list.addItem(item)
                if entry.theme_id == selected:
                    self.list.setCurrentItem(item)
        self.status.setText("")

    def _select(self, item, previous):
        if item is None: return
        try:
            theme = select_appearance(self.settings, item.data(Qt.ItemDataRole.UserRole)).theme
        except Exception:
            with QSignalBlocker(self.list): self.list.setCurrentItem(previous)
            self.status.setText("This theme could not be applied. Your previous theme is still selected.")
            return
        self.status.setText(f"Using {theme.name}.")


#: The words beside a list start here, and so does the picture among them; its soft shadow reaches into the gap.
PREVIEW_GAP = 28


def _preview_grid(owner: QWidget) -> QGridLayout:
    grid = QGridLayout(owner)
    grid.setContentsMargins(0, 0, 0, 0)
    grid.setHorizontalSpacing(0)
    grid.setColumnMinimumWidth(0, PREVIEW_GAP)
    grid.setColumnStretch(1, 1)
    return grid


def _fill_preview_grid(grid: QGridLayout, above, picture: ImagePanel | None, below) -> None:
    for row in range(grid.rowCount()):
        grid.setRowStretch(row, 0)
    for row, widget in enumerate((*above, None, *below)):
        if widget is not None:
            grid.addWidget(widget, row, 1)
    if picture is not None:
        grid.addWidget(picture, len(above), 0, 1, 2)
    grid.setRowStretch(len(above) + 1 + len(below), 1)


class WidgetsPage(Page):
    def __init__(self, settings, parent=None):
        super().__init__(settings, parent)
        self.body.addWidget(text_label("Widgets are what make the experience special, and messy.\nPick the ones you might actually give a shit about.", heading=True))
        row = QHBoxLayout(); row.setSpacing(0)
        self.rows = CheckList(); self.rows.setMinimumWidth(180); self.rows.setMaximumWidth(260)
        row.addWidget(self.rows, 1)
        self.panel = QWidget(); self.panel_layout = _preview_grid(self.panel)
        row.addWidget(self.panel, 3); self.body.addLayout(row, 1)
        self.rows.currentItemChanged.connect(self._show)
        self.rows.itemChanged.connect(self._toggle)

    def refresh(self):
        selected = self.rows.currentItem().data(Qt.ItemDataRole.UserRole) if self.rows.currentItem() else None
        widgets = self.settings.get("widgets")
        with QSignalBlocker(self.rows):
            self.rows.clear()
            for family in get_widget_family_descriptors():
                item = QListWidgetItem(family.label)
                item.setData(Qt.ItemDataRole.UserRole, family.family_id)
                item.setData(Qt.ItemDataRole.UserRole+1, family)
                item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
                item.setCheckState(Qt.CheckState.Checked if is_widget_family_effective(widgets, family.family_id) else Qt.CheckState.Unchecked)
                self.rows.addItem(item)
                dependencies_ready = all(is_widget_family_effective(widgets, required) for required in family.required_family_ids)
                self.rows.itemWidget(item).setEnabled(dependencies_ready)
                if not dependencies_ready:
                    self.rows.itemWidget(item).setToolTip(f"Turn on {_family_labels(family.required_family_ids)} first.")
                if selected == family.family_id: self.rows.setCurrentItem(item)
            if self.rows.currentRow() < 0: self.rows.setCurrentRow(0)
        self._show(self.rows.currentItem(), None)

    def _show(self, item, previous):
        if item is None: return
        while self.panel_layout.count():
            child = self.panel_layout.takeAt(0).widget()
            if child is not None:
                child.hide(); child.deleteLater()
        family = item.data(Qt.ItemDataRole.UserRole+1)
        preview = ImagePanel(asset_path(f"onboarding/widget_{family.family_id}.png"), upscale=False, frame_at=PREVIEW_GAP)
        preview.setMinimumHeight(170); preview.setMaximumHeight(260)
        widgets = self.settings.get("widgets")
        requirement = "READY"
        if family.required_family_ids and not is_widget_family_effective(widgets, family.family_id):
            requirement = "REQUIRES " + _family_labels(family.required_family_ids).upper()
        elif family.family_id in {"steam", "gmail"}:
            if not saved_account_states(self.settings)[family.family_id]: requirement = f"NEEDS {family.family_id.upper()}"
            elif family.family_id == "steam":
                from core.platform_paths import IS_LINUX
                if IS_LINUX:
                    requirement = "SAVED · STORAGE UNCHECKED"
        elif family.family_id == "weather" and not widgets["weather"]["location"]:
            requirement = "NEEDS LOCATION"
        elif family.family_id == "feeds" and not any(widgets.get(member, {}).get("enabled") for member in family.member_widget_ids):
            requirement = "NEEDS NEWS CATEGORY OR CUSTOM FEED SETUP"
        below = [text_label(requirement)]
        for member in family.member_widget_ids:
            control = _check(_member_label(member, family), is_widget_switched_on(widgets, member), lambda value, wid=member: self._member(wid, value))
            below.append(control)
        if family.family_id == "feeds":
            below.append(text_label("Choose News or Custom cards here, then select publishers, enter custom addresses and choose a layout in Widget Setup."))
        _fill_preview_grid(self.panel_layout, (text_label(family.label, heading=True), text_label(family.description)),
                           preview, below)

    def _toggle(self, item):
        family_id = item.data(Qt.ItemDataRole.UserRole)
        widgets = set_widget_family_activated(self.settings.get("widgets"), family_id,
                                              item.checkState() == Qt.CheckState.Checked)
        widgets = normalize_widget_capability_state(widgets) or widgets
        self.settings.set("widgets", widgets)
        self.refresh()

    def _member(self, widget_id, enabled):
        widgets = set_widget_switched_on(self.settings.get("widgets"), widget_id, enabled)
        family = next(f for f in get_widget_family_descriptors() if widget_id in f.member_widget_ids)
        if enabled:
            widgets = set_widget_family_activated(widgets, family.family_id, True)
        widgets = normalize_widget_capability_state(widgets) or widgets
        self.settings.set("widgets", widgets)
        self.refresh()


VISUALIZER_STATUS_CHOOSE_MODE = "Choose at least one mode."
QUALITY_NOTE = "For everything 3D. Auto suits your graphics card; lower is lighter."
QUALITY_NOTE_ELSEWHERE = "Chosen for this Visualizer alone in Settings, 3D Quality."
VISUALIZER_STATUS_FAMILY_OFF = "Enable Media and Visualizers in the Widgets step to use the Visualizer."


class VisualizerPage(Page):
    """A narrow mode list with the selected mode's real preview beside it."""

    def __init__(self, settings, parent=None):
        super().__init__(settings, parent)
        self.body.setSpacing(12)                # the 3D Quality row fits the window's smallest size
        self.body.addWidget(text_label("Bring your music to life", heading=True))
        self.body.addWidget(text_label("Choose which Visualizer modes are available. Select a mode to see it. Detailed tuning and presets remain in full Settings."))
        self.enabled = _check("Enable Visualizer", False, self._enable)
        self.nothing_plays = nothing_plays_choice()
        self.nothing_plays.value_changed.connect(self._set_nothing_plays)
        # Both are about every mode, so they share the line above the modes (a line of its own would make the page scroll
        # at the window's smallest size), each at the start of its column: the tick over the list, the choice over the
        # previewed mode's name.
        columns = QGridLayout(); columns.setHorizontalSpacing(0); columns.setVerticalSpacing(self.body.spacing())
        columns.setColumnStretch(1, 1); columns.setRowStretch(1, 1)
        columns.addWidget(self.enabled, 0, 0)
        columns.addWidget(self._nothing_plays_row(), 0, 1)
        self.rows = CheckList(); self.rows.setMinimumHeight(290)
        # As tall as the window lets it be, up to its last row.
        list_column = QVBoxLayout()
        list_column.addWidget(self.rows, 1); list_column.addStretch()
        columns.addLayout(list_column, 1, 0)
        panel = QWidget()
        self._preview_holder = _preview_grid(panel)
        self.preview_title = text_label("", heading=True); self.preview_title.setWordWrap(False)
        self.preview_load = None
        self._title_line = QWidget()
        title_line = QHBoxLayout(self._title_line); title_line.setContentsMargins(0, 0, 0, 0); title_line.setSpacing(12)
        self.preview_words = text_label(""); self.preview_words.setWordWrap(False)     # what its pill says
        title_line.addWidget(self.preview_title); title_line.addWidget(self.preview_words); title_line.addStretch(1)
        # The previewed mode's claim on the starting mode; the preview image is put above it.
        self.make_default = _check("Make Default", False, self._make_default)
        self.preview = None
        self.quality_row = self._quality_row()
        _fill_preview_grid(self._preview_holder, (self._title_line,), None, (self.make_default, self.quality_row))
        columns.addWidget(panel, 1, 1)
        self.body.addLayout(columns, 1)
        self.status = text_label(""); self.body.addWidget(self.status)
        self.rows.itemChanged.connect(self._toggle)
        self.rows.currentItemChanged.connect(self._show)
        self._offered_modes = None
        self._default_tags = {}

    def _nothing_plays_row(self):
        """When Nothing Plays, and in a few quiet words what Pause does."""
        row = QWidget()
        line = QHBoxLayout(row); line.setContentsMargins(PREVIEW_GAP, 0, 0, 0); line.setSpacing(14)
        self.nothing_plays_label = text_label(NOTHING_PLAYS_LABEL); self.nothing_plays_label.setWordWrap(False)
        self.nothing_plays_note = text_label(PAUSE_NOTE)
        line.addWidget(self.nothing_plays_label); line.addWidget(self.nothing_plays)
        line.addWidget(self.nothing_plays_note, 1)
        return row

    def _quality_row(self):
        """The General 3D quality (the 3D Quality page's "All 3D"), shown with a mode that has one."""
        row = QWidget()
        line = QHBoxLayout(row); line.setContentsMargins(0, 0, 0, 0); line.setSpacing(14)
        label = text_label("3D Quality"); label.setWordWrap(False)
        self.quality = SegmentedChoice([(name, name) for name in SCENE3D_GENERAL_CHOICES])
        self.quality.setAccessibleName("3D Quality")
        self.quality.set_item_tip("KAK", "The bare minimum, for a graphics card that struggles.")
        self.quality.value_changed.connect(self._set_quality)
        self.quality_note = text_label("")
        line.addWidget(label); line.addWidget(self.quality, 3); line.addWidget(self.quality_note, 2)
        return row

    def _set_quality(self, tier):
        self.settings.set(f"{SCENE3D_SECTION}.detail", tier)

    def _show_quality(self, mode_id):
        self.quality_row.setVisible(has_own_tier(mode_id))
        section = read_scene3d_section(self.settings.get)
        general = follows_general_tier(section, mode_id)
        stored = section["detail"] if general else resolve_visualizer_tier(section, mode_id)
        self.quality.set_value(stored if stored in SCENE3D_GENERAL_CHOICES else SCENE3D_GENERAL_CHOICES[0])
        self.quality.setEnabled(general)
        self.quality_note.setText(QUALITY_NOTE if general else QUALITY_NOTE_ELSEWHERE)

    def refresh(self):
        widgets = self.settings.get("widgets"); section = widgets["spotify_visualizer"]
        active = set(resolve_admissible_enabled_modes(section["mode_activation"]))
        if self._offered_modes is None:
            # Experimental modes can be retained/disabled here only if already admitted.
            offered = [d for d in iter_all_visualizer_mode_descriptors()
                       if is_mode_active(d.mode_id) and (d.guided_setup_offered or d.mode_id in active)]
            priority = {"bubble": 0, "extruded_bubble": 1}
            self._offered_modes = sorted(
                offered, key=lambda descriptor: priority.get(descriptor.mode_id, 2)
            )
        with QSignalBlocker(self.enabled): self.enabled.setChecked(bool(section["enabled"]))
        effective = is_widget_family_effective(widgets, "visualizers")
        self.enabled.setEnabled(effective)
        self.nothing_plays.set_value(normalize_when_nothing_plays(section.get("when_nothing_plays")))
        self.nothing_plays.setEnabled(effective)
        self._update_status(effective, active)
        selected = self.rows.currentRow()
        self._default_tags = {}
        scene3d = read_scene3d_section(self.settings.get)
        with QSignalBlocker(self.rows):
            self.rows.clear()
            for mode in self._offered_modes:
                item = QListWidgetItem(mode.display_name)
                item.setData(Qt.ItemDataRole.UserRole, mode.mode_id)
                item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
                item.setCheckState(Qt.CheckState.Checked if mode.mode_id in active
                                   else Qt.CheckState.Unchecked)
                self.rows.addItem(item)
                check = self.rows.itemWidget(item)
                # Previews stay browsable even while the Visualizer family is off, or the run cannot draw the mode.
                reason = mode_unmet_reason(mode.mode_id)
                check.setEnabled(effective and not reason)
                check.setToolTip(reason)
                check.setAccessibleDescription(load_words(mode.mode_id, scene3d))
                self._default_tags[mode.mode_id] = self._add_row_marks(check, mode.mode_id, scene3d)
            self.rows.setCurrentRow(max(0, min(selected, self.rows.count() - 1)))
        self.rows.setMaximumHeight(max(self.rows.minimumHeight(), self.rows.height_of_all_rows()))
        # Narrow, but never truncating a mode name or its Default tag: fit the longest row.
        widest = max((self.rows.itemWidget(self.rows.item(i)).sizeHint().width() for i in range(self.rows.count())), default=200)
        tag = max((label.sizeHint().width() for label in self._default_tags.values()), default=0)
        pill = LoadPill.WIDTH if self._offered_modes else 0
        self.rows.setFixedWidth(min(360, max(220, widest + 2 * self._TAG_GAP + tag + pill + self._PILL_MARGIN + 2 * self.rows.frameWidth() + 36)))
        self._show(self.rows.currentItem(), None)

    _TAG_GAP, _PILL_MARGIN = 8, 4

    def _add_row_marks(self, check, mode_id, scene3d):
        """After the row's mode name a small "Default" (returned; shown only on the default mode's row), and at its end
        how heavy the mode is, so that the modes compare at a glance."""
        check.ensurePolished()
        tag = text_label("Default")
        tag.setWordWrap(False)
        tag.ensurePolished()
        tag.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        name_width = check.sizeHint().width() + self._TAG_GAP
        layout = QHBoxLayout(check); layout.setContentsMargins(name_width, 0, self._PILL_MARGIN, 0)
        pill = LoadPill(mode_id, scene3d)
        layout.addWidget(tag); layout.addStretch(); layout.addWidget(pill)
        # Every row keeps room for the tag (the list sizes a row's control from its hint), so moving it shifts nothing.
        check.setMinimumWidth(name_width + tag.sizeHint().width() + self._TAG_GAP + pill.sizeHint().width() + self._PILL_MARGIN)
        tag.setVisible(False)
        return tag

    def default_mode(self):
        """The mode the saver starts with: the stored mode as the runtime resolves it against the enabled modes."""
        section = self.settings.get("widgets.spotify_visualizer")
        return resolve_effective_mode(section.get("mode"), section["mode_activation"])[0]

    def _mark_default(self):
        default = self.default_mode()
        for mode_id, tag in self._default_tags.items():
            tag.setVisible(mode_id == default)
        item = self.rows.currentItem()
        mode_id = item.data(Qt.ItemDataRole.UserRole) if item is not None else None
        section = self.settings.get("widgets.spotify_visualizer")
        with QSignalBlocker(self.make_default):
            self.make_default.setChecked(mode_id == default)
        # Only an enabled mode can be the default.
        self.make_default.setEnabled(
            mode_id in resolve_admissible_enabled_modes(section["mode_activation"])
            and not mode_unmet_reason(mode_id)
            and is_widget_family_effective(self.settings.get("widgets"), "visualizers"))

    def _make_default(self, checked):
        item = self.rows.currentItem()
        if item is None:
            return
        if checked:
            self.settings.set("widgets.spotify_visualizer.mode", item.data(Qt.ItemDataRole.UserRole))
        # Unticking the default itself is refused: exactly one mode holds it.
        self._mark_default()

    def _update_status(self, effective, active):
        """The status line asks for a mode only while none is chosen; with one or more it is empty."""
        if not effective:
            self.status.setText(VISUALIZER_STATUS_FAMILY_OFF)
        else:
            self.status.setText("" if active else VISUALIZER_STATUS_CHOOSE_MODE)

    def _show(self, item, _previous):
        if item is None:
            return
        mode_id = item.data(Qt.ItemDataRole.UserRole)
        self.preview_title.setText(item.text())
        scene3d = read_scene3d_section(self.settings.get)
        if self.preview_load is None:
            self.preview_load = LoadPill(mode_id, scene3d)
            self._title_line.layout().insertWidget(1, self.preview_load, 0, Qt.AlignmentFlag.AlignVCenter)
        else:
            self.preview_load.set_mode(mode_id, scene3d)
        self.preview_words.setText(load_words(mode_id, scene3d))
        self._show_quality(mode_id)
        path = asset_path(f"onboarding/visualizer_{mode_id}.png")
        if self.preview is None:
            self.preview = ImagePanel(path, upscale=False, frame_at=PREVIEW_GAP)
            self.preview.setMinimumHeight(220); self.preview.setMaximumHeight(300)
            self._preview_holder.addWidget(self.preview, 1, 0, 1, 2)
        else:
            self.preview.set_source(path)
        self._mark_default()

    def _enable(self, enabled):
        self.settings.set("widgets.spotify_visualizer.enabled", enabled)

    def _set_nothing_plays(self, value):
        self.settings.set("widgets.spotify_visualizer.when_nothing_plays", value)

    def _toggle(self, item):
        if item is None or not is_mode_active(item.data(Qt.ItemDataRole.UserRole)):
            return
        section = self.settings.get("widgets.spotify_visualizer")
        activation = dict(section["mode_activation"])
        activation[item.data(Qt.ItemDataRole.UserRole)] = item.checkState() == Qt.CheckState.Checked
        if not any(activation.values()):
            with QSignalBlocker(self.rows): item.setCheckState(Qt.CheckState.Checked)
            self.status.setText("Keep at least one Visualizer mode selected."); return
        default = self.default_mode()
        self.settings.set("widgets.spotify_visualizer.mode_activation", activation)
        # Unticking the default mode moves the default by the runtime's own substitution rule
        # (resolve_effective_mode: the next enabled mode in registry order, wrapping), written to the draft.
        moved, substituted = resolve_effective_mode(default, activation)
        if substituted:
            self.settings.set("widgets.spotify_visualizer.mode", moved)
        self._mark_default()
        self._update_status(is_widget_family_effective(self.settings.get("widgets"), "visualizers"),
                            resolve_admissible_enabled_modes(activation))


TRANSITION_COPY = {
    "crossfade": "One image gently fades into the next.", "slide": "The next image slides into view.",
    "wipe": "A moving edge reveals the next image.", "warp_dissolve": "A swirling distortion blends the images.",
    "blinds": "Strips open to reveal the next image.",
    "block_spins": "The whole picture turns over in 3D.", "burn": "A burning edge consumes the old image.",
    "crumble": "The old image breaks apart and falls away.",
    "exploding_tiles": "Tiles burst outward to uncover the next image.", "glass_shatter": "The picture fractures into glass shards.",
    "melt_drip": "The image melts into falling drips.",
    "particle": "Particles carry the image into the next scene.", "pixel_accretion": "Small pieces assemble the new picture.",
    "ripple": "Water-like ripples blend the two pictures.",
    "page_curl": "The picture peels away like a page.",
    "disintegrate": "The picture crumbles into dust that blows away.",
    "cube_turn": "The picture turns like a cube to show the next one.",
    "beam": "A beam of light sweeps across, leaving the next picture behind.",
    "jigsaw": "The picture becomes a jigsaw whose pieces flip over one by one to the next.",
    "volumetric_dissolve": "The picture bursts into glowing particles and mist as the next one appears.",
    "vhs": "The tape loses tracking and the picture rolls over to the next one.",
    "edge_bloom": "The next picture grows out of its own glowing edges.",
    "capillary_bloom": "The next picture spreads through the old like dye through wet paper, racing along its fibres.",
    "depth_cascade": "The picture splits into large cards that lift off one by one and slide past you, revealing the next one.",
    "chromatic_shear": "The picture shears into slices that split into rainbow layers, then slide back together as the next one.",
    "surface_tension": "Pools of the next picture swell, reach for each other and merge until they cover the old one.",
    "membrane": "The picture, a glossy membrane, twists over like a ribbon and melts away to the next one.",
    "liquid_lens": "A lens of water hops across the picture, growing at each stop, then floods it with the next one.",
}


@lru_cache(maxsize=1)
def _transition_manifest() -> dict[str, dict]:
    rows = json.loads(asset_bytes("onboarding/manifest.json").decode("utf-8"))["transitions"]
    return {row["transition_id"]: row for row in rows}


class TransitionStrip(QWidget):
    """Three moments of one transition, with painted gaps and live-text labels.

    The strip image carries only pixels; progress labels are drawn here so
    they stay crisp at any DPR.  It uses 90% of the available width, centred,
    and never distorts the 16:9 frames.
    """

    GAP = 10
    WIDTH_SHARE = 0.9

    def __init__(self, parent=None):
        super().__init__(parent)
        policy = QSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        policy.setHeightForWidth(True)
        self.setSizePolicy(policy)
        self.transition_id = None
        self._source = QPixmap()
        self._progress = ()
        self._frames = []
        self._frames_key = None

    def set_transition(self, transition_id):
        row = _transition_manifest()[transition_id]
        source = QPixmap(str(asset_path("onboarding/" + row["path"])))
        if source.isNull():
            raise FileNotFoundError(f"Guided Setup transition preview missing or unreadable: {row['path']}")
        self.transition_id = transition_id
        self._source = source
        self._progress = tuple(row["progress"])
        self._frames_key = None
        self.updateGeometry()
        self.update()

    def _layout(self, width):
        count = max(1, len(self._progress) or 3)
        strip = width * self.WIDTH_SHARE
        frame_width = max(1.0, (strip - self.GAP * (count - 1)) / count)
        return count, frame_width, frame_width * 9 / 16

    def hasHeightForWidth(self):
        return True

    def heightForWidth(self, width):
        return round(self._layout(width)[2])

    def sizeHint(self):
        return QSize(640, self.heightForWidth(640))

    def minimumSizeHint(self):
        return QSize(240, self.heightForWidth(240))

    def _scaled_frames(self, frame_width, frame_height):
        key = (round(frame_width), round(frame_height), self.devicePixelRatioF(), self._source.cacheKey())
        if key != self._frames_key:
            count = max(1, len(self._progress))
            source_width = self._source.width() // count
            self._frames = [
                scale_pixmap_for_dpr(self._source.copy(index * source_width, 0, source_width, self._source.height()),
                                     frame_width, frame_height, key[2])
                for index in range(count)
            ]
            self._frames_key = key
        return self._frames

    def paintEvent(self, _event):
        if self._source.isNull():
            return
        count, frame_width, frame_height = self._layout(self.width())
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        left = (self.width() - (frame_width * count + self.GAP * (count - 1))) / 2
        top = max(0.0, (self.height() - frame_height) / 2)
        font = font_with_point_delta(self, 0.5)
        font.setBold(True)
        painter.setFont(font)
        metrics = painter.fontMetrics()
        for index, frame in enumerate(self._scaled_frames(frame_width, frame_height)):
            target = QRectF(left + index * (frame_width + self.GAP), top, frame_width, frame_height)
            clip = QPainterPath()
            clip.addRoundedRect(target, 8.0, 8.0)
            painter.save()
            painter.setClipPath(clip)
            logical = QSizeF(frame.width(), frame.height()) / frame.devicePixelRatio()
            painter.drawPixmap(QRectF(target.center().x() - logical.width() / 2,
                                      target.center().y() - logical.height() / 2,
                                      logical.width(), logical.height()), frame, QRectF(frame.rect()))
            painter.restore()
            if index < len(self._progress):
                text = f"{round(self._progress[index] * 100)}%"
                badge = QRectF(target.left() + 8, target.top() + 8,
                               metrics.horizontalAdvance(text) + 16, metrics.height() + 6)
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(QColor(0, 0, 0, 165))
                painter.drawRoundedRect(badge, badge.height() / 2, badge.height() / 2)
                painter.setPen(QColor(245, 247, 250))
                painter.drawText(badge, Qt.AlignmentFlag.AlignCenter, text)


def _prominent_scrollbar_style() -> str:
    """A scrollbar people notice: always shown, wider, accent-coloured handle."""
    from ui.settings_theme_runtime import get_active_settings_theme
    theme = get_active_settings_theme()

    def rgba(token, alpha):
        red, green, blue = theme.color(token).as_tuple()[:3]
        return f"rgba({red}, {green}, {blue}, {alpha})"

    return (
        "QScrollBar:vertical { width: 18px; margin: 2px 2px 2px 4px; border-radius: 8px;"
        f" border: 1.5px solid {rgba('control.button.border', 200)};"
        f" background: {rgba('control.button.surface', 190)}; }}"
        " QScrollBar::handle:vertical { min-height: 40px; margin: 1px; border-radius: 6px;"
        f" background: {rgba('control.list.selected_accent', 235)}; }}"
        f" QScrollBar::handle:vertical:hover {{ background: {rgba('control.list.selected_accent', 255)}; }}"
        " QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0px; }"
        " QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical { background: transparent; }"
    )


def bind_prominent_scrollbar(bar: QWidget) -> None:
    """Give ``bar`` the prominent style, kept live: a theme chosen on the Theme page restyles it at once."""
    shared_styles.bind_shared_styles(bar, base_style="", trailing_style=_prominent_scrollbar_style)


class TransitionsPage(Page):
    def __init__(self, settings, parent=None):
        super().__init__(settings, parent)
        # Everything stays in view with the pictures whole: a line of its own costs a row of the list.
        from ui.widgets.image_interval_spin import make_image_interval_spin
        self.body.setSpacing(8)
        interval_row = QHBoxLayout(); interval_row.setSpacing(12)
        interval_row.addWidget(text_label("How should your wallpapers change?", heading=True), 1)
        # Image time: Settings' own "Change Image Every" control (range, step and unit from its owner).
        interval_label = text_label("Change Every"); interval_label.setWordWrap(False)
        interval_row.addWidget(interval_label)
        self.interval = make_image_interval_spin()
        self.interval.valueChanged.connect(self._set_interval)
        interval_row.addWidget(self.interval)
        self.body.addLayout(interval_row)
        self.more = text_label("")
        self._add_line(text_label("Select transitions to include in the available effects and random pool. Each preview shows three moments of the change."), self.more)
        self.rows = CheckList(columns=3, row_height=self.ROW_HEIGHT)
        self.rows.setMinimumHeight(4 * self.ROW_HEIGHT + 2 * self.rows.frameWidth() + 4)
        self.rows.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOn)
        bind_prominent_scrollbar(self.rows.verticalScrollBar())
        self.body.addWidget(self.rows, 1)
        self.preview = TransitionStrip()
        self.body.addWidget(self.preview)
        self.description, self.status = text_label(""), text_label("")
        self._add_line(self.description, self.status)
        self.rows.itemChanged.connect(self._toggle)
        self.rows.currentItemChanged.connect(self._show)

    ROW_HEIGHT = 42

    def _add_line(self, words, aside):
        aside.setWordWrap(False)
        line = QHBoxLayout(); line.setSpacing(24)
        line.addWidget(words, 1); line.addWidget(aside, 0, Qt.AlignmentFlag.AlignTop)
        self.body.addLayout(line)

    def _set_interval(self, value):
        # A bound method, never a lambda over the page: the connection must not keep the page alive.
        self.settings.set("timing.interval", int(value))

    def refresh(self):
        with QSignalBlocker(self.interval):  # entry shows the draft's value and writes nothing
            self.interval.setValue(int(self.settings.get("timing.interval")))
        selected = self.rows.currentRow()
        cfg = self.settings.get("transitions")
        with QSignalBlocker(self.rows):
            self.rows.clear()
            for descriptor in iter_transition_descriptors():
                if not descriptor.available: continue
                item = QListWidgetItem(descriptor.setting_name)
                item.setData(Qt.ItemDataRole.UserRole, descriptor.setting_name)
                item.setData(Qt.ItemDataRole.UserRole+1, descriptor.stable_id)
                item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
                item.setCheckState(Qt.CheckState.Checked if is_transition_activated(cfg, descriptor.setting_name) else Qt.CheckState.Unchecked)
                self.rows.addItem(item)
                reason = transition_unavailability_reason(descriptor.setting_name)
                check = self.rows.itemWidget(item)
                check.setEnabled(not reason)
                check.setToolTip(reason)
            self.rows.setCurrentRow(max(0, min(selected, self.rows.count()-1)))
        self.more.setText(f"{self.rows.count()} transitions: scroll the list to see them all.")
        self._show(self.rows.currentItem(), None)
        self.status.setText("Random selection is on." if cfg["random_always"] else "Your current manual transition choice is kept when available.")

    def _show(self, item, previous):
        if item is None: return
        key = item.data(Qt.ItemDataRole.UserRole+1)
        self.preview.set_transition(key)
        copy = TRANSITION_COPY.get(key)
        self.description.setText(item.text() + (" — " + copy if copy else ""))

    def _toggle(self, item):
        enabled = item.checkState() == Qt.CheckState.Checked
        name = item.data(Qt.ItemDataRole.UserRole)
        cfg = set_transition_activated(self.settings.get("transitions"), name, enabled)
        cfg["pool"] = {**cfg.get("pool", {}), name: enabled}
        cfg = normalize_transition_capability_state(cfg) or cfg
        self.settings.set("transitions", cfg)
        self.refresh()


# The saver's right-click menu (rendering/quick/context_menu.py) and its keys
# (rendering/runtime_input.py), in the order people reach for them.
#: The menu's own rows, each with what it does: a list of its own here had lost Pause.
CONTEXT_MENU_SUMMARY = tuple((row.label, row.does) for section in CONTEXT_MENU_SECTIONS for row in section)
KEY_SUMMARY = (
    ("Z / X", "Previous / next image"),
    ("C", "Cycle transition"),
    ("V", "Fullscreen Visualizer on / off"),
    ("P", "Pause / resume the screensaver"),
    ("Space  ·  ← / →", "Play/pause  ·  previous/next track"),
    ("↑ / ↓  ·  PgUp / PgDn", "Media volume  ·  system volume"),
    ("1–9, 0", "Show a layout slot; again loads it"),
    ("Shift + number", "Save to a slot; again replaces a used one"),
    ("Esc", "Exit"),
)


class _ThemeLine(QWidget):
    """A rule in the page's border colour, read at each paint: the theme can change on an earlier step."""

    def __init__(self) -> None:
        super().__init__()
        self.setFixedHeight(2)

    def paintEvent(self, _event) -> None:
        from ui.settings_theme_runtime import get_active_settings_theme

        QPainter(self).fillRect(self.rect(), QColor(*get_active_settings_theme().color("panel.border").as_tuple()))


def _controls_summary() -> QWidget:
    from PySide6.QtWidgets import QGridLayout
    box = QWidget()
    layout = QVBoxLayout(box); layout.setContentsMargins(0, 2, 0, 0); layout.setSpacing(6)
    line = _ThemeLine()
    layout.addWidget(line)
    layout.addWidget(text_label("Controls", heading=True))
    layout.addWidget(text_label("Right-click the screensaver for its menu (hold Ctrl first when Interaction is off). It is the quickest way to change anything while it runs."))
    columns = QHBoxLayout(); columns.setSpacing(28)
    for title, rows in (("RIGHT-CLICK MENU", CONTEXT_MENU_SUMMARY), ("KEYS", KEY_SUMMARY)):
        column = QVBoxLayout(); column.setSpacing(6)
        heading = QLabel(title)
        shared_styles.apply_shared_label_style(heading, "LIST_HEADING_STYLE")
        column.addWidget(heading)
        grid = QGridLayout(); grid.setHorizontalSpacing(14); grid.setVerticalSpacing(0)
        for row, (name, detail) in enumerate(rows):
            name_label = text_label(name)
            name_label.setWordWrap(False)  # shortcut names stay on one line
            grid.addWidget(name_label, row, 0, Qt.AlignmentFlag.AlignTop)
            grid.addWidget(text_label(detail), row, 1, Qt.AlignmentFlag.AlignTop)
        grid.setColumnStretch(1, 1)
        column.addLayout(grid); column.addStretch()
        columns.addLayout(column, 1)
    layout.addLayout(columns)
    return box


def _edit_layout_hint() -> QWidget:
    """The right-click menu's own rows about the layout, in the theme in use, with Edit Widget Layout lit."""
    from rendering.quick.context_menu import build_quick_context_menu_entries
    from ui.widgets.context_menu_preview import ContextMenuPreview

    box = QWidget()
    layout = QVBoxLayout(box); layout.setContentsMargins(0, 0, 0, 0); layout.setSpacing(4)
    menu = ContextMenuPreview(lit="edit_layout")
    menu.set_entries(build_quick_context_menu_entries(
        transition_names=(), current_transition="", random_enabled=False, random_selectable=False, visualizer_modes=(),
        current_visualizer="", visualizer_available=False, dimming_enabled=False, interaction_mode_enabled=False,
        interaction_mode_locked=False, edit_mode_active=False,
        hidden_rows=[row.row_id for section in CONTEXT_MENU_SECTIONS for row in section
                     if row.row_id not in ("settings", "layout")]))
    menu.setFixedSize(menu.sizeHint())
    menu.setToolTip("Right-click the screensaver, then Edit Widget Layout.")
    layout.addWidget(menu)
    caption = text_label("Move and resize widgets right on the screensaver.")
    caption.setFixedWidth(menu.width())
    caption.setAlignment(Qt.AlignmentFlag.AlignHCenter)
    layout.addWidget(caption)
    return box


class ReadyPage(Page):
    def __init__(self, settings, parent=None):
        super().__init__(settings, parent)
        self.body.setSpacing(8)                 # the menu's every row and the keys fit the window's first size
        self.body.addWidget(text_label("You're almost done", heading=True))
        self.body.addWidget(text_label("Nothing is saved yet. Finish saves your settings; Finish & Run also starts the screensaver with them. Optional accounts can be connected later in Settings."))
        self.summary = text_label("")
        summary_row = QHBoxLayout(); summary_row.setSpacing(24)
        summary_row.addWidget(self.summary, 1, Qt.AlignmentFlag.AlignTop)
        summary_row.addWidget(_edit_layout_hint(), 0, Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignRight)
        self.body.addLayout(summary_row)
        self.controls = _controls_summary()
        self.body.addWidget(self.controls)
        self.body.addStretch()

    def refresh(self):
        state = current_setup_summary(self.settings)
        selection = state["displays"]
        displays = ("All displays" if selection == "ALL" else "No displays" if selection == "NONE"
                    else ", ".join(map(str, selection)) or "Selected displays unavailable")
        missing = state["unavailable_displays"]
        if missing and selection:
            displays += f" · {missing} selected display" + ("s" if missing != 1 else "") + " unavailable"
        pictures = [dict(row[:2] for row in PICTURE_FITS).get(state["picture_fit"], state["picture_fit"]),
                    *(["The same on every display"] if state["same_picture"] else []),
                    *(["OLED protection"] if state["oled"] else [])]
        accounts = state["accounts"]
        def count(value, noun):
            return f"{value} {noun}" + ("" if value == 1 else "s")
        from core.settings.visualizer_mode_registry import get_visualizer_mode_descriptor
        modes = ", ".join(get_visualizer_mode_descriptor(mode).display_name for mode in state["visualizer_modes"])
        pauses, resumes = state["auto_pause"]
        lines = [f"Displays: {displays}", "Pictures: " + " · ".join(pictures), f"Sources: {count(state['folders'], 'folder')} · {count(state['feeds'], 'wallpaper feed')}",
                 "Interaction: " + ("Always on" if state["interaction"] else "Hold Ctrl when needed"),
                 "Widget borders: " + {"bordered": "Shown", "borderless": "Hidden"}.get(state["borders"], "The theme decides"),
                 "Auto-Pause: " + (" · ".join(pauses) or "Off"),
                 *(["Auto-Resume: " + (" · ".join(resumes) or "Off")] if pauses else []),
                 f"Widget families: {state['families']} · Transitions: {state['transitions']} · 3D quality: {state['quality_3d']}",
                 "Steam: " + ("Saved connection" if accounts['steam'] else "Needs setup"),
                 "Gmail: " + ("Saved connection" if accounts['gmail'] else "Needs setup"),
                 "Visualizer: " + (modes or "Off") + (f" · {PAUSE_SUMMARY}" if modes and state["visualizer_pauses"] else "")]
        self.summary.setText("\n".join(lines))
