"""Visualizers → Fullscreen Mode: the full-display overlays' options (plan 01 §G, M3b) and the display style (1D.2).

One page, placed first after Setup, for the overlays the Expanded Visualizer shows on the full display: the preset's
name, Now Playing (Artist, Song and Artwork) and System Stats (the rows of that widget; whether they are shown is the
widget's own switch, on its page), and how the expanded card meets the display's edges (Display Style,
built from its one spec declaration ``DISPLAY_STYLE_CONTROL``). Every value is ``widgets.spotify_visualizer.fullscreen_overlays``
(``core.settings.fullscreen_overlays``: one canonical owner, persisted with the Visualizer section, reset and imported
with it); this page holds no other state. Placement offsets and scales (Fullscreen Edit, M3c) have no control here:
they are kept as loaded and written back unchanged, except for the position the Corner choice sets. That choice is
about position only (1D.12 A2, 1D.14): an overlay Fullscreen Edit has moved (a non-zero offset,
``overlay_placement_moved``) reads CUSTOM; a corner returns only its position to the corner and keeps the moved one as
its custom position (``place_overlay_at_corner``), and CUSTOM restores it (``restore_custom_position``).

Layout follows the Settings bucket pattern: one bucket per overlay plus Text, closed by default, one open at a time
(the Visualizer pages' remembered leaf), a one-sentence intro, details in tooltips.
"""
from __future__ import annotations

from copy import deepcopy
from typing import TYPE_CHECKING, Any, Callable

from PySide6.QtCore import QSignalBlocker, Qt
from PySide6.QtGui import QFont
from PySide6.QtWidgets import QCheckBox, QGroupBox, QLabel, QLayout, QSlider, QSpinBox, QVBoxLayout, QWidget

from core.settings.fullscreen_overlays import (
    CORNERS,
    DISPLAY_STYLE_CONTROL,
    DISPLAY_STYLE_KEY,
    FONT_SIZE_MAX,
    FONT_SIZE_MIN,
    has_custom_position,
    normalize_fullscreen_overlays,
    overlay_placement_moved,
    place_overlay_at_corner,
    restore_custom_position,
)
from rendering.widget_descriptors import CUSTOM_POSITION_OPTION_LABEL
from ui.settings_reading_order import goes_by
from ui.tabs import shared_styles
from ui.tabs.media.builder_scaffold import build_collapsible_bucket
from ui.tabs.shared_styles import (
    add_aligned_row,
    add_check_columns,
    add_font_row,
    add_pair_row,
    add_switch_row,
    style_group_box,
)
from ui.widgets import StyledComboBox, StyledFontComboBox

if TYPE_CHECKING:
    from ui.tabs.visualizers_tab import VisualizersTab

#: The bucket scope of this page in ``ui.visualizer_bucket_states`` (``fullscreen:<bucket>``).
FULLSCREEN_BUCKET_SCOPE = "fullscreen"
#: The buckets this page builds, in order (their open state is ``fullscreen:<bucket>``).
FULLSCREEN_BUCKETS = ("display", "preset", "now_playing", "system_stats", "text")
_CORNER_LABELS = {
    "top_left": "Top Left",
    "top_right": "Top Right",
    "bottom_left": "Bottom Left",
    "bottom_right": "Bottom Right",
}
#: The Corner choice's CUSTOM entry (never stored: the stored corner stays the overlay's anchor).
_CUSTOM = "custom"


class FullscreenModePage(QWidget):
    """The Fullscreen Mode pill's page; ``changed`` is the tab's (coalesced) save."""

    def __init__(self, tab: "VisualizersTab", *, changed: Callable[[], None]) -> None:
        super().__init__()
        self.setObjectName("visualizers_fullscreen_page")
        self._changed = changed
        self._loading = False
        self._values: dict[str, Any] = normalize_fullscreen_overlays(None, tab._settings.get_application_name())

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(14)
        group = QGroupBox("Fullscreen Mode")
        style_group_box(group)
        group_layout = shared_styles.fit_group_layout(QVBoxLayout(group))
        intro = QLabel("What the Visualizer shows over itself while it fills the display.")
        intro.setWordWrap(True)
        shared_styles.apply_shared_label_style(intro, "INFO_LABEL_STYLE")
        group_layout.addWidget(intro)

        # The expanded card's display style (1D.2): built from its one spec declaration (DISPLAY_STYLE_CONTROL).
        display_layout = build_collapsible_bucket(
            tab, group_layout, mode_key=FULLSCREEN_BUCKET_SCOPE, bucket_key=FULLSCREEN_BUCKETS[0], title="Display",
            helper_text="How the Visualizer meets the edges of the display.")
        style_row = add_aligned_row(display_layout, f"{DISPLAY_STYLE_CONTROL.label}:")[0]
        self.display_style = StyledComboBox()
        self.display_style.setObjectName("fullscreen_display_style")
        for value, label in zip(DISPLAY_STYLE_CONTROL.choices, DISPLAY_STYLE_CONTROL.labels, strict=True):
            self.display_style.addItem(label, value)
        self.display_style.setToolTip(DISPLAY_STYLE_CONTROL.tooltip)
        self.display_style.currentIndexChanged.connect(
            lambda _index: self._set_value((DISPLAY_STYLE_KEY,), str(self.display_style.currentData())))
        style_row.addWidget(self.display_style)
        style_row.addStretch()

        preset_layout = build_collapsible_bucket(
            tab, group_layout, mode_key=FULLSCREEN_BUCKET_SCOPE, bucket_key=FULLSCREEN_BUCKETS[1], title="Preset Name",
            helper_text="The preset's name, shown for a moment when the preset changes.")
        self.preset_corner = self._corner_row(preset_layout, "preset")
        shown = add_check_columns(preset_layout)
        self.preset_always_show = self._check(
            shown, "Always Show", "preset", "always_show",
            "Keep the preset's name on screen; a new preset fades in its place.")
        self.preset_card = self._check(
            shown, "Card", "preset", "card",
            "Show the name on a card with the theme's border and surface, like the widgets.")

        now_playing_layout = build_collapsible_bucket(
            tab, group_layout, mode_key=FULLSCREEN_BUCKET_SCOPE, bucket_key=FULLSCREEN_BUCKETS[2], title="Now Playing",
            helper_text="Artist, song and artwork, shown for a moment when the track changes.")
        self.now_playing_corner = self._corner_row(now_playing_layout, "now_playing")
        when = add_check_columns(now_playing_layout)
        self.now_playing_always_show = self._check(
            when, "Always Show", "now_playing", "always_show",
            "Keep the track on screen; a new track fades in its place.")
        self.now_playing_hover_reveal = self._check(
            when, "Show On Hover", "now_playing", "hover_reveal",
            "Once the track has faded, pointing at where it sits fades it back in; it fades again after the pointer "
            "leaves.")
        controls_half, style_half = add_pair_row(now_playing_layout)
        self.now_playing_media_controls = self._check(
            controls_half, "Media Controls", "now_playing", "media_controls",
            "Previous, play/pause and next beside the track. They control the Media widget's player and need "
            "Interaction Mode (or Ctrl held), like every widget control.")
        controls_row = add_aligned_row(style_half, "Controls Style:")[0]
        self.now_playing_controls_style = StyledComboBox()
        self.now_playing_controls_style.addItem("Media Bar", "bar")
        self.now_playing_controls_style.addItem("Floating Glyphs", "floating")
        self.now_playing_controls_style.setToolTip("Use the Media card's bar or its transport glyphs without a surface.")
        self.now_playing_controls_style.setEnabled(self.now_playing_media_controls.isChecked())
        self.now_playing_media_controls.toggled.connect(self.now_playing_controls_style.setEnabled)
        goes_by(self.now_playing_controls_style, self.now_playing_media_controls)
        self.now_playing_controls_style.currentIndexChanged.connect(
            lambda _index: self._set_value(("now_playing", "media_controls_style"),
                                          str(self.now_playing_controls_style.currentData())))
        controls_row.addWidget(self.now_playing_controls_style)
        controls_row.addStretch()
        self.now_playing_bar_fill_opacity = self._opacity_slider(
            now_playing_layout, "Media Bar Fill Opacity:", "now_playing", "bar_fill_opacity_adjust",
            "Adjust only the fullscreen transport bar's Normal surface fill. "
            "Zero uses the theme's current Normal-card opacity; text, separators and borders are unaffected.")
        self.now_playing_seek_bar = self._check(
            now_playing_layout, "Seek Bar", "now_playing", "seek_bar",
            "The Media widget's seek bar under the track, in its colours. Click it to seek; like Media Controls it "
            "needs Interaction Mode (or Ctrl held).")
        self.now_playing_card = self._check(
            None, "Card", "now_playing", "card",
            "Show Now Playing on a Normal, theme-coloured translucent card. The artwork retains its "
            "Media widget border; the card's fill opacity is independently adjustable.")
        self.now_playing_card_fill_opacity = self._opacity_slider(
            now_playing_layout, self.now_playing_card, "now_playing", "card_fill_opacity_adjust",
            "Adjust only the fullscreen Now Playing card's Normal surface fill. "
            "Zero uses the theme's current Normal-card opacity; text, artwork, border and shadow are unaffected.")

        stats_layout = build_collapsible_bucket(
            tab, group_layout, mode_key=FULLSCREEN_BUCKET_SCOPE, bucket_key=FULLSCREEN_BUCKETS[3],
            title="System Stats",
            helper_text="The rows of your System Stats widget. Show Over Fullscreen Visualizer, on the widget's own "
                        "page, turns them on.")
        self.system_stats_corner = self._corner_row(stats_layout, "system_stats")
        stats_shown = add_check_columns(stats_layout)
        self.system_stats_always_show = self._check(
            stats_shown, "Always Show", "system_stats", "always_show",
            "Keep the rows on screen. Off, they show for a moment when the Visualizer fills the display, a preset or "
            "track changes, or playback resumes.")
        self.system_stats_hover_reveal = self._check(
            stats_shown, "Show On Hover", "system_stats", "hover_reveal",
            "Once the rows have faded, pointing at where they sit fades them back in; they fade again after the pointer "
            "leaves.")
        self.system_stats_card = self._check(
            stats_shown, "Card", "system_stats", "card",
            "Show the rows together on one card. Off, each stands on a small card of its own.")
        self.system_stats_border = self._check(
            stats_shown, "Border", "system_stats", "border",
            "Draw the theme's border. Off, there is none and the corners stay round.")
        self.system_stats_fill_opacity = self._opacity_slider(
            stats_layout, "Fill Opacity:", "system_stats", "card_fill_opacity_adjust",
            "How solid the fill behind the rows is over the Visualizer. "
            "Zero uses the theme's current Normal-card opacity; text, bars and border are unaffected.")

        text_layout = build_collapsible_bucket(
            tab, group_layout, mode_key=FULLSCREEN_BUCKET_SCOPE, bucket_key=FULLSCREEN_BUCKETS[4], title="Text",
            helper_text="The font of the preset's name and Now Playing, and the size of everything shown here.")
        self.font_combo = StyledFontComboBox()
        self.font_combo.setToolTip("The overlays' font. Text is white, with a soft shadow over bright visuals.")
        self.font_combo.currentFontChanged.connect(self._on_font_changed)
        self.font_size = QSpinBox()
        self.font_size.setRange(FONT_SIZE_MIN, FONT_SIZE_MAX)
        self.font_size.setAccelerated(True)
        self.font_size.setSuffix(" px")
        self.font_size.setToolTip("The song and preset size; the artist line, the artwork and System Stats follow it.")
        self.font_size.valueChanged.connect(lambda value: self._set_value(("font_size",), int(value)))
        add_font_row(text_layout, self.font_combo, self.font_size)

        layout.addWidget(group)
        layout.addStretch()
        self.load(self._values)

    # ------------------------------------------------------------------------------------------- controls

    def _corner_row(self, parent: QVBoxLayout, overlay: str) -> StyledComboBox:
        row = add_aligned_row(parent, "Corner:")[0]
        combo = StyledComboBox()
        combo.setObjectName(f"fullscreen_{overlay}_corner")
        for corner in CORNERS:
            combo.addItem(_CORNER_LABELS[corner], corner)
        # Fullscreen Edit moved it off its bare corner (plan 1D.12 A2): shown then, and enabled while a custom position
        # is kept (1D.14), as ordinary widgets show their CUSTOM slot.
        combo.addItem(CUSTOM_POSITION_OPTION_LABEL, _CUSTOM)
        combo.setToolTip("Which corner of the display it sits in. Overlays in one corner stack, the newer "
                         "one nearer the edge. Custom: where Fullscreen Edit moved it; a corner moves it back and "
                         "keeps its size, and Custom returns it to where it was moved.")
        combo.currentIndexChanged.connect(
            lambda _index, box=combo, name=overlay: self._set_corner(name, str(box.currentData())))
        row.addWidget(combo)
        row.addStretch()
        return combo

    def _sync_corner(self, combo: StyledComboBox, overlay: str) -> None:
        """Show the overlay's corner, or CUSTOM while Fullscreen Edit has moved it; CUSTOM is enabled while there is a
        custom position to show (moved now, or kept by a corner choice), as ordinary widgets keep their CUSTOM slot."""

        moved = overlay_placement_moved(self._values[overlay])
        custom_index = combo.findData(_CUSTOM)
        model = combo.model()
        item = model.item(custom_index) if hasattr(model, "item") else None
        if item is not None:
            item.setEnabled(has_custom_position(self._values[overlay]))
        with QSignalBlocker(combo):
            combo.setCurrentIndex(custom_index if moved else max(0, combo.findData(self._values[overlay]["corner"])))

    def _check(self, parent: QLayout | None, label: str, overlay: str, key: str, tooltip: str) -> QCheckBox:
        """A switch in ``parent``; None: the row that says how much of it there is places it."""
        check = QCheckBox(label)
        check.setObjectName(f"fullscreen_{overlay}_{key}")
        check.setProperty("circleIndicator", True)
        check.setToolTip(tooltip)
        check.toggled.connect(lambda checked, name=overlay, field=key: self._set_value((name, field), bool(checked)))
        if parent is not None:
            parent.addWidget(check)
        return check

    def _opacity_slider(self, parent: QVBoxLayout, label: str | QCheckBox, overlay: str, key: str,
                        tooltip: str) -> QSlider:
        """A fill's strength behind its label, or behind the switch that turns it on."""
        row = add_switch_row(parent, label) if isinstance(label, QCheckBox) else add_aligned_row(parent, label)[0]
        slider = QSlider(Qt.Orientation.Horizontal)
        slider.setObjectName(f"fullscreen_{overlay}_{key}")
        slider.setRange(-100, 100)
        slider.setSingleStep(5)
        slider.setPageStep(10)
        slider.setToolTip(tooltip)
        slider.setAccessibleName("Card Fill Opacity" if isinstance(label, QCheckBox) else label.rstrip(":"))
        label_value = QLabel("+0.00")
        label_value.setObjectName(f"fullscreen_{overlay}_{key}_value")
        label_value.setMinimumWidth(48)
        slider.valueChanged.connect(lambda n, display=label_value: display.setText(f"{n / 100:+.2f}"))
        slider.valueChanged.connect(lambda n, field=(overlay, key): self._set_value(field, n / 100))
        row.addWidget(slider, 1)
        row.addWidget(label_value)
        return slider

    def _on_font_changed(self, font: QFont) -> None:
        family = font.family().strip()
        if family:
            self._set_value(("font_family",), family)

    def _set_corner(self, overlay: str, corner: str) -> None:
        """The Corner choice is about position only (plan 1D.14, the one owner's rules): a corner returns the position
        to it and keeps a moved position as the overlay's custom position (``place_overlay_at_corner``); CUSTOM
        restores that position (``restore_custom_position``). The size and layout are never changed here."""

        if self._loading:
            return
        combo = getattr(self, f"{overlay}_corner")
        before = self._values[overlay]
        if corner == _CUSTOM:
            after = restore_custom_position(before)
        else:
            after = place_overlay_at_corner(before, corner)
        changed = after != before
        self._values[overlay] = after
        self._sync_corner(combo, overlay)
        if changed:
            self._changed()

    def _set_value(self, path: tuple[str, ...], value: Any) -> None:
        if self._loading:
            return
        target = self._values
        for key in path[:-1]:
            target = target[key]
        if target.get(path[-1]) == value:
            return
        target[path[-1]] = value
        self._changed()

    # ----------------------------------------------------------------------------------------- load / save

    def load(self, stored: Any) -> None:
        """Show ``stored`` (normalised through the one owner); signals stay silent."""

        self._values = normalize_fullscreen_overlays(stored)
        values = self._values
        self._loading = True
        try:
            for combo, overlay in ((self.preset_corner, "preset"), (self.now_playing_corner, "now_playing"),
                                   (self.system_stats_corner, "system_stats")):
                self._sync_corner(combo, overlay)
            for check, overlay, key in (
                (self.preset_always_show, "preset", "always_show"),
                (self.preset_card, "preset", "card"),
                (self.now_playing_always_show, "now_playing", "always_show"),
                (self.now_playing_hover_reveal, "now_playing", "hover_reveal"),
                (self.now_playing_media_controls, "now_playing", "media_controls"),
                (self.now_playing_seek_bar, "now_playing", "seek_bar"),
                (self.now_playing_card, "now_playing", "card"),
                (self.system_stats_always_show, "system_stats", "always_show"),
                (self.system_stats_hover_reveal, "system_stats", "hover_reveal"),
                (self.system_stats_card, "system_stats", "card"),
                (self.system_stats_border, "system_stats", "border"),
            ):
                with QSignalBlocker(check):
                    check.setChecked(bool(values[overlay][key]))
            with QSignalBlocker(self.display_style):
                self.display_style.setCurrentIndex(max(0, self.display_style.findData(values[DISPLAY_STYLE_KEY])))
            with QSignalBlocker(self.font_combo):
                self.font_combo.setCurrentFont(QFont(str(values["font_family"])))
            with QSignalBlocker(self.now_playing_controls_style):
                self.now_playing_controls_style.setCurrentIndex(
                    self.now_playing_controls_style.findData(values["now_playing"]["media_controls_style"]))
            self.now_playing_controls_style.setEnabled(bool(values["now_playing"]["media_controls"]))
            for slider, overlay, field in (
                (self.now_playing_bar_fill_opacity, "now_playing", "bar_fill_opacity_adjust"),
                (self.now_playing_card_fill_opacity, "now_playing", "card_fill_opacity_adjust"),
                (self.system_stats_fill_opacity, "system_stats", "card_fill_opacity_adjust"),
            ):
                amount = round(float(values[overlay][field]) * 100)
                with QSignalBlocker(slider):
                    slider.setValue(amount)
                # QSignalBlocker does not update the companion value label.
                display = self.findChild(QLabel, f"fullscreen_{overlay}_{field}_value")
                if display is not None:
                    display.setText(f"{amount / 100:+.2f}")
            with QSignalBlocker(self.font_size):
                self.font_size.setValue(int(values["font_size"]))
        finally:
            self._loading = False

    def values(self) -> dict[str, Any]:
        """The value to persist: the loaded one with this page's edits (placement kept as loaded)."""

        return deepcopy(self._values)


__all__ = ["FULLSCREEN_BUCKET_SCOPE", "FullscreenModePage"]
