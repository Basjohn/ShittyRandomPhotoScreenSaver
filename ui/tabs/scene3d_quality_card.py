"""The 3D quality card: one widget for a level's quality choice and the features its mode admits.

The 3D Quality page draws one card for "All 3D" (the General tier), one for "All 3D Visualizers" and "All 3D
Transitions" (a family), and one per active 3D Visualizer mode; each mode's Visualizers section embeds the same card
(``ui/tabs/media/builder_scaffold.py``), a second view of the same ``scene3d`` keys, never a second copy of the rows.

A card holds its **Quality** (a segmented row: the first entry is the level it inherits, the stored ``Auto`` /
``General`` relabelled "Same as All" / "Same as General", then High, Balanced, Performance and KAK, the level this
graphics card is recommended marked) and, for a mode, **each feature its descriptor admits, drawn by the feature's
kind** from ``core/settings/scene3d_quality_features.py``: an on/off feature is a switch, a method a segmented row.
Adding a feature is a registry entry with its kind; the card needs no new code. A feature that stands within another's
choice (DLSS's model within Render Method's DLSS) has its row only while that choice draws.

A feature never changes the tier, a feature's control shows its own value (a stored ``Auto`` reads as the feature's
default) and a stored tier that is not a choice (the retired ``Custom``) reads as the inherited level: nothing is
migrated and no stored value is rewritten. The only readouts left are the ones a device decides: the recommended level
and its reason, and a feature the renderer cannot draw.
"""
from __future__ import annotations

from collections.abc import Sequence

from PySide6.QtCore import QRectF, Qt, Signal
from PySide6.QtGui import QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QVBoxLayout, QWidget

from core.logging.logger import get_logger
from core.settings.scene3d_quality import (
    SCENE3D_SECTION,
    has_own_tier,
    is_scene3d_key,
    read_scene3d_section,
    scene3d_auto_reason,
    scene3d_auto_tier,
    scene3d_entry_key,
)
from core.settings.scene3d_quality_features import (
    QUALITY_FEATURES,
    feature_applies,
    method_choice_unmet_reason,
    resolve_quality_feature,
    scene3d_feature_key,
    stored_feature_choice,
)
from core.settings.settings_manager import SettingsManager
from core.settings.surface_borders import settings_corner_radius
from rendering.gl_programs.scene3d import SCENE3D_DETAIL_NAMES
from ui.tabs import shared_styles
from ui.widgets.continuous_border import rounded_border_path, theme_color
from ui.widgets.segmented_choice import SegmentedChoice
from ui.widgets.toggle_switch import ToggleSwitch

logger = get_logger(__name__)

TIERS_TIP = (
    "High: smooth edges (multisampling), shadows, every effect and the densest geometry.\n"
    "Balanced: lighter multisampling and fewer particles; effects stay on.\n"
    "Performance: no multisampling, shadows or optional effects; lighter geometry.\n"
    "KAK: the bare minimum: no optional effect, every density at its lowest."
)
_CARD_BORDER = 1.75
_CARD_RADIUS = 14.0
_MARGINS = (16, 14, 16, 16)
_COLUMN = shared_styles.LABEL_WIDTH + 12          # where a row's control begins, as in every Settings row


class Scene3DQualityCard(QFrame):
    """A card over the ``scene3d`` keys of one level: ``tier_key`` (its Quality; None for a mode with no quality of
    its own, which follows its family) and the ``features`` it admits.

    ``inherit`` is (stored value, label) of the first Quality entry; ``features`` are (mode id, feature id, recipe);
    ``show_reason`` adds the line that names the recommended level and why (the "All" cards)."""

    scene3d_changed = Signal()

    def __init__(self, settings: SettingsManager, *, title: str, tier_key: str | None, inherit: tuple[str, str],
                 tier_tip: str, features: Sequence[tuple[str, str, str]] = (), show_reason: bool = False,
                 show_title: bool = True, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._settings = settings
        self._tier_key = tier_key
        self._inherit = inherit[0]
        self._show_reason = show_reason
        self._loading = True
        self._features = tuple(features)
        self._feature_controls: dict[str, QWidget] = {}       # scene3d key -> its switch / segmented row
        self._feature_notes: dict[str, QLabel] = {}
        self._feature_rows: dict[str, tuple[QWidget, ...]] = {}       # scene3d key -> its row's widgets
        self.setFrameShape(QFrame.Shape.NoFrame)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(*_MARGINS)
        layout.setSpacing(8)

        # Every label is the card's child from its construction: a widget made visible while it has no parent is a
        # window of its own, which flashed in the taskbar at each Settings open (R-18's family, R-310).
        self.title_label = QLabel(title, self)
        shared_styles.apply_shared_label_style(self.title_label, "ACCESSIBILITY_TITLE_STYLE")
        self.title_label.setVisible(bool(show_title))
        layout.addWidget(self.title_label)

        self.tier_choice: SegmentedChoice | None = None
        self.reason_label = QLabel("", self)
        if tier_key is not None:
            self.tier_choice = SegmentedChoice([inherit, *((name, name) for name in SCENE3D_DETAIL_NAMES)])
            self.tier_choice.setToolTip(tier_tip + "\n\n" + TIERS_TIP)
            self.tier_choice.value_changed.connect(self._on_tier_chosen)
            self._add_row(layout, "Quality", self.tier_choice)
            self.reason_label.setWordWrap(True)
            shared_styles.apply_shared_label_style(self.reason_label, "INFO_LABEL_STYLE")
            self.reason_label.setVisible(self._show_reason)
            self._add_note(layout, self.reason_label)

        for mode, feature_id, recipe in self._features:
            self._add_feature(layout, mode, feature_id, recipe)

        layout.addStretch(1)          # the content stacks at the top of a card a taller neighbour stretches
        self._load_settings()
        self._loading = False
        settings.settings_changed.connect(self._on_store_changed)

    # ---- construction ---------------------------------------------------------------------

    def _add_row(self, layout: QVBoxLayout, text: str, control: QWidget) -> QLabel:
        """``text`` in the label column, its control behind it: one line a choice. Returns the label."""
        row = QHBoxLayout()
        row.setSpacing(0)
        label = QLabel(f"{text}:", self)
        shared_styles.apply_shared_label_style(label, "FORM_ROW_LABEL_STYLE")
        label.setFixedWidth(_COLUMN)
        row.addWidget(label)
        row.addWidget(control, 1)
        layout.addLayout(row)
        return label

    @staticmethod
    def _add_note(layout: QVBoxLayout, note: QLabel) -> None:
        line = QHBoxLayout()
        line.setContentsMargins(_COLUMN, 0, 0, 0)
        line.addWidget(note)
        layout.addLayout(line)

    def _add_feature(self, layout: QVBoxLayout, mode: str, feature_id: str, recipe: str) -> None:
        feature = QUALITY_FEATURES[feature_id]
        key = scene3d_feature_key(mode, feature_id)
        from core.settings.visualizer_mode_registry import get_visualizer_mode_descriptor

        name = get_visualizer_mode_descriptor(mode).display_name
        tip = f"{feature.label} for {name}: {recipe}.\n\n{feature.tip}"
        if feature.kind == "method":
            control: QWidget = SegmentedChoice([(choice, choice) for choice in feature.choices])
            control.value_changed.connect(lambda value, k=key: self._write(k, value))
            row = (self._add_row(layout, feature.label, control), control)
        else:
            control = ToggleSwitch(f"{feature.label}:", label_width=_COLUMN)
            control.setAccessibleName(feature.label)
            control.changed.connect(lambda on, k=key: self._write(k, "On" if on else "Off"))
            layout.addWidget(control, 0, Qt.AlignmentFlag.AlignLeft)
            row = (control,)
        control.setToolTip(tip)
        control.setObjectName(f"scene3d_feature_{key}")
        self._feature_controls[key] = control
        self._feature_rows[key] = row
        note = QLabel("", self)
        note.setWordWrap(True)
        shared_styles.apply_shared_label_style(note, "INFO_LABEL_STYLE")
        note.setVisible(False)
        self._add_note(layout, note)
        self._feature_notes[key] = note

    # ---- reads and writes -----------------------------------------------------------------

    def load_from_settings(self) -> None:
        self._loading = True
        try:
            self._load_settings()
        finally:
            self._loading = False

    def _on_store_changed(self, key, _value) -> None:
        if is_scene3d_key(key):
            self.load_from_settings()

    def _section(self) -> dict:
        return read_scene3d_section(self._settings.get)

    def shown_tier_value(self, section: dict | None = None) -> str:
        """The Quality entry that reads as stored: the inherited entry for anything that is not a choice."""
        stored = (self._section() if section is None else section).get(self._tier_key)
        return stored if self.tier_choice is not None and stored in self.tier_choice.values() else self._inherit

    def _load_settings(self) -> None:
        from rendering.quick.bootstrap import last_validated_gpu, quick_backend_api

        section = self._section()
        gpu = last_validated_gpu()
        if self.tier_choice is not None:
            self.tier_choice.set_value(self.shown_tier_value(section))
            recommended = scene3d_auto_tier(gpu)
            reason = scene3d_auto_reason(gpu)
            self.tier_choice.set_marker(recommended, f"Recommended for this computer ({reason}).")
            self.reason_label.setText(f"\u25CF Recommended: {recommended} ({reason}).")
        for mode, feature_id, _recipe in self._features:
            key = scene3d_feature_key(mode, feature_id)
            feature = QUALITY_FEATURES[feature_id]
            control = self._feature_controls[key]
            note = self._feature_notes[key]
            for widget in self._feature_rows[key] if feature.within else ():
                widget.setVisible(feature_applies(section, mode, feature_id))
            if feature.kind == "method":
                stored = section.get(key)
                shown = stored if stored in feature.choices else feature.choices[0]
                control.set_value(shown)
                for choice, _ability in feature.choice_needs:     # a choice this run cannot draw: off, with its reason
                    reason = method_choice_unmet_reason(feature_id, choice)
                    control.set_item_enabled(choice, not reason, reason)
                lacking = method_choice_unmet_reason(feature_id, shown)
                note.setText(f"Draws {feature.choices[0]} here: {lacking}" if lacking else "")
                note.setVisible(bool(lacking))
                continue
            on = resolve_quality_feature(section, mode, feature_id)
            control.set_on(on)
            unavailable = bool(on and feature.backend and feature.note and quick_backend_api() != feature.backend)
            note.setText(feature.note if unavailable else "")
            note.setVisible(unavailable)

    def _write(self, key: str, value: str) -> None:
        if self._loading:
            return
        self._settings.set(f"{SCENE3D_SECTION}.{key}", value)
        logger.debug("[SCENE3D_CARD] %s = %s", key, value)
        self.scene3d_changed.emit()

    def _on_tier_chosen(self, value: str) -> None:
        self._write(self._tier_key, value)

    def stored_feature(self, mode: str, feature_id: str) -> str:
        """The stored choice of a feature (``Auto`` when missing or malformed)."""
        return stored_feature_choice(self._section(), mode, feature_id)

    # ---- painting -------------------------------------------------------------------------

    def paintEvent(self, event) -> None:  # type: ignore[override]
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        radius = settings_corner_radius(_CARD_RADIUS)
        body = QPainterPath()
        body.addRoundedRect(self.rect(), radius, radius)
        painter.fillPath(body, theme_color("panel.subsection.surface"))
        painter.setPen(QPen(theme_color("panel.border"), _CARD_BORDER))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawPath(rounded_border_path(QRectF(self.rect()), _CARD_BORDER, radius))
        painter.end()


# ---- the cards the pages and the Visualizers sections draw ---------------------------------


def general_card(settings: SettingsManager, parent: QWidget | None = None) -> Scene3DQualityCard:
    return Scene3DQualityCard(
        settings, title="All 3D", tier_key="detail", inherit=("Auto", "Auto"), show_reason=True, parent=parent,
        tier_tip="The quality for everything 3D. Auto picks the level recommended for the graphics card in use.")


def family_card(settings: SettingsManager, family: str, parent: QWidget | None = None) -> Scene3DQualityCard:
    names = {"transitions": "All 3D Transitions", "visualizers": "All 3D Visualizers"}
    follows = ("Transition Auto effects follow this quality." if family == "transitions"
               else "Each mode can set its own.")
    return Scene3DQualityCard(
        settings, title=names[family], tier_key=f"{family}_detail", inherit=("General", "Same as General"),
        show_reason=True, parent=parent,
        tier_tip=f"Same as General follows the General quality. {follows}")


def mode_card(settings: SettingsManager, mode: str, *, show_title: bool = True,
              parent: QWidget | None = None) -> Scene3DQualityCard | None:
    """The card of a 3D mode: its Quality when it has one of its own, and the features it admits (None for a mode
    with neither)."""
    from core.settings.scene3d_quality_features import mode_quality_features
    from core.settings.visualizer_mode_registry import get_visualizer_mode_descriptor

    tier_key = scene3d_entry_key(mode) if has_own_tier(mode) else None
    name = get_visualizer_mode_descriptor(mode).display_name
    features = tuple((mode, feature, recipe) for feature, recipe in mode_quality_features(mode)
                     if QUALITY_FEATURES[feature].shown)
    if tier_key is None and not features:       # without a quality of its own it follows All 3D Visualizers
        return None
    card = Scene3DQualityCard(
        settings, title=name, tier_key=tier_key, inherit=("Auto", "Same as All"), features=features,
        show_title=show_title, parent=parent,
        tier_tip=f"The quality {name} draws with. Same as All follows All 3D Visualizers.")
    card.setObjectName(f"scene3d_card_{mode}")
    return card


__all__ = ["Scene3DQualityCard", "TIERS_TIP", "family_card", "general_card", "mode_card"]
