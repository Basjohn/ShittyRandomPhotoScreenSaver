"""The 3D Quality Settings tab: how much detail every 3D transition and 3D Visualizer draws with.

Three pills over one ``scene3d`` settings section, each level storing only its own choice:
**General** (the tier for everything 3D; Auto picks by the GPU), **3D Transitions** and
**3D Visualizers** (a family tier, or Use General), and under 3D Visualizers one row per 3D mode
(its own tier, or Auto to follow the family) and one per 3D quality feature a mode admits (Auto, Off or On:
``core/settings/scene3d_quality_features.py``, Waveform Ribbon's VRS first). ``core/settings/scene3d_quality.py``
is the one tier resolver; every "Now:" label shows what it resolves to, so the inheritance is visible, and a tier
whose modes depart from what it gives (VRS Off where Auto is On) reads Custom.
A 3D transition's own Anti-aliasing, Bloom and Motion Blur stay on its Transitions page.
"""
from __future__ import annotations

from typing import Optional

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QButtonGroup,
    QGroupBox,
    QLabel,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from core.logging.logger import get_logger
from core.settings.defaults import get_default_setting
from core.settings.scene3d_quality import (
    SCENE3D_ENTRY_CHOICES,
    SCENE3D_FAMILY_CHOICES,
    SCENE3D_GENERAL_CHOICES,
    SCENE3D_SECTION,
    read_scene3d_section,
    resolve_scene3d_tier,
    scene3d_auto_tier,
    scene3d_entry_key,
)
from core.settings.scene3d_quality_features import (
    FEATURE_CHOICES,
    QUALITY_FEATURES,
    feature_departures,
    mode_quality_features,
    resolve_quality_feature,
    scene3d_feature_key,
)
from core.settings.settings_manager import SettingsManager
from ui.flow_layout import FlowContainer
from ui.tabs import shared_styles
from ui.tabs.shared_styles import add_aligned_row as shared_add_aligned_row, style_group_box
from ui.widgets import StyledComboBox
from ui.widgets.nav_pill import NavPill

logger = get_logger(__name__)

PAGES = (("general", "General"), ("transitions", "3D Transitions"), ("visualizers", "3D Visualizers"))
_FAMILY_LABELS = {"General": "Use General"}
_TIERS_TIP = (
    "High: smooth edges (multisampling), shadows, every effect and the densest geometry.\n"
    "Balanced: lighter multisampling and fewer particles; effects stay on.\n"
    "Performance: no multisampling, shadows or optional effects; lighter geometry.\n"
    "KAK: the bare minimum: no optional effect, every density at its lowest."
)


def scene3d_visualizer_entries() -> tuple[tuple[str, str], ...]:
    """(mode id, display name) of each 3D Visualizer mode with its own tier, from the canonical
    ``scene3d`` section (the defaults own which entries exist)."""
    from core.settings.visualizer_mode_registry import VISUALIZER_MODE_IDS, get_visualizer_mode_descriptor, is_mode_active

    canonical = get_default_setting(SCENE3D_SECTION, missing=None) or {}
    return tuple((mode, get_visualizer_mode_descriptor(mode).display_name) for mode in VISUALIZER_MODE_IDS
                 if scene3d_entry_key(mode) in canonical and is_mode_active(mode))


def scene3d_feature_entries() -> tuple[tuple[str, str, str, str, str], ...]:
    """(row key, mode id, display name, feature id, the mode's recipe) for each 3D quality feature an active mode
    admits (its descriptor's membership)."""
    from core.settings.visualizer_mode_registry import VISUALIZER_MODE_IDS, get_visualizer_mode_descriptor, is_mode_active

    return tuple((scene3d_feature_key(mode, feature), mode, get_visualizer_mode_descriptor(mode).display_name, feature,
                  recipe)
                 for mode in VISUALIZER_MODE_IDS if is_mode_active(mode)
                 for feature, recipe in mode_quality_features(mode) if QUALITY_FEATURES[feature].shown)


def scene3d_quality_rows() -> dict[str, tuple]:
    """One UI description for the existing scene3d keys on every Settings surface."""
    rows = {
        "detail": ("detail", "General 3D Detail:", SCENE3D_GENERAL_CHOICES,
                   "The detail for everything 3D. Auto picks by the graphics card in use.\n\n" + _TIERS_TIP),
        "transitions_detail": ("transitions_detail", "3D Transitions:", SCENE3D_FAMILY_CHOICES,
                               "Use General follows the General tier. Transition Auto effects follow this tier.\n\n" + _TIERS_TIP),
        "visualizers_detail": ("visualizers_detail", "3D Visualizers:", SCENE3D_FAMILY_CHOICES,
                               "Use General follows the General tier; each mode can set its own.\n\n" + _TIERS_TIP),
    }
    for mode, name in scene3d_visualizer_entries():
        key = scene3d_entry_key(mode)
        rows[key] = (key, name + ":", SCENE3D_ENTRY_CHOICES,
                     f"The detail {name} draws with. Auto follows 3D Visualizers.")
    for key, _mode, name, feature_id, recipe in scene3d_feature_entries():
        feature = QUALITY_FEATURES[feature_id]
        rows[key] = (key, f"{name} {feature.short}:", FEATURE_CHOICES,
                     f"{feature.label} for {name}: {recipe}.\n\n{feature.tip}")
    return rows


class Scene3DQualityControls(QWidget):
    """Views of the same stored keys, synchronized by Settings change edges."""
    scene3d_changed = Signal()
    _LABEL_WIDTH = 160

    def __init__(self, settings: SettingsManager, rows, parent=None):
        super().__init__(parent)
        self._settings = settings
        self._loading = True
        self._combos = {}
        self._now_labels = {}
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)
        for key, label, choices, tip in rows:
            row, _label = shared_add_aligned_row(layout, label, label_width=self._LABEL_WIDTH)
            combo = StyledComboBox(size_variant="compact")
            for choice in choices:
                combo.addItem(_FAMILY_LABELS.get(choice, choice), choice)
            combo.setToolTip(tip)
            combo.currentIndexChanged.connect(lambda _index, k=key: self._on_changed(k))
            row.addWidget(combo)
            now = QLabel("")
            now.setToolTip("What this resolves to right now.")
            row.addWidget(now)
            row.addStretch()
            self._combos[key] = combo
            self._now_labels[key] = now
        self._load_settings()
        self._loading = False
        settings.settings_changed.connect(self._on_store_changed)

    def load_from_settings(self):
        self._loading = True
        try:
            self._load_settings()
        finally:
            self._loading = False

    def _on_store_changed(self, key, _value):
        if key in {"*", SCENE3D_SECTION} or key.startswith(SCENE3D_SECTION + "."):
            self.load_from_settings()

    def _section(self) -> dict:
        return read_scene3d_section(self._settings.get)

    def _load_settings(self) -> None:
        section = self._section()
        for key, combo in self._combos.items():
            index = combo.findData(section.get(key))
            if index < 0:
                index = combo.findData(get_default_setting(f"{SCENE3D_SECTION}.{key}", missing=None))
            previous = combo.blockSignals(True)
            try:
                combo.setCurrentIndex(max(0, index))
            finally:
                combo.blockSignals(previous)
        self._refresh_now()

    def _on_changed(self, key: str) -> None:
        if self._loading:
            return
        value = self._combos[key].currentData()
        self._settings.set(f"{SCENE3D_SECTION}.{key}", value)
        logger.debug("[SCENE3D_TAB] %s = %s", key, value)
        self.scene3d_changed.emit()

    def _custom(self, section: dict, modes, tier: str, gpu) -> str:
        """``tier``, or Custom naming the features of ``modes`` that depart from what it gives."""
        from core.settings.visualizer_mode_registry import get_visualizer_mode_descriptor

        departed = [f"{get_visualizer_mode_descriptor(mode).display_name} {QUALITY_FEATURES[f].short} "
                    f"{'On' if resolve_quality_feature(section, mode, f, gpu=gpu) else 'Off'}"
                    for mode in modes for f in feature_departures(section, mode, gpu=gpu)]
        return f"Custom ({tier}; {', '.join(departed)})" if departed else tier

    def _refresh_now(self) -> None:
        from rendering.quick.bootstrap import last_validated_gpu, quick_backend_api

        gpu = last_validated_gpu()
        section = self._section()
        features = {key: (mode, feature) for key, mode, _name, feature, _recipe in scene3d_feature_entries()}
        canonical = get_default_setting(SCENE3D_SECTION, missing=None) or {}
        family_modes = [mode for mode, _feature in features.values() if scene3d_entry_key(mode) not in canonical]
        for key, label in self._now_labels.items():
            if key == "detail":
                tier = scene3d_auto_tier(gpu) if section.get(key) == "Auto" else section.get(key)
                note = "" if section.get(key) != "Auto" or gpu else " (until the graphics card is known)"
                label.setText(f"Now: {tier}{note}")
            elif key == "transitions_detail":
                label.setText(f"Now: {resolve_scene3d_tier(section, 'transitions', gpu=gpu)}")
            elif key == "visualizers_detail":
                tier = resolve_scene3d_tier(section, 'visualizers', gpu=gpu)
                label.setText(f"Now: {self._custom(section, family_modes, tier, gpu)}")
            elif key in features:
                mode, feature = features[key]
                on = resolve_quality_feature(section, mode, feature, gpu=gpu)
                full_rate = on and feature == "vrs" and quick_backend_api() != "vulkan"
                label.setText("Now: Off (OpenGL draws at full rate)" if full_rate else f"Now: {'On' if on else 'Off'}")
            else:
                entry = key[: -len("_detail")]
                tier = resolve_scene3d_tier(section, 'visualizers', entry, gpu=gpu)
                label.setText(f"Now: {self._custom(section, (entry,) if entry in dict(features.values()) else (), tier, gpu)}")


class Scene3DTab(QWidget):
    """General / 3D Transitions / 3D Visualizers detail tiers."""

    scene3d_changed = Signal()
    _LABEL_WIDTH = 160

    def __init__(self, settings: SettingsManager, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._settings = settings
        self._quality_editors: list[Scene3DQualityControls] = []
        self._combos: dict[str, StyledComboBox] = {}       # scene3d key -> combo
        self._now_labels: dict[str, QLabel] = {}            # scene3d key -> its "Now:" label
        self._pages: dict[str, QWidget] = {}
        self._setup_ui()

    # ---- construction -------------------------------------------------------------------

    def _setup_ui(self) -> None:
        scroll = QScrollArea(self)
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        shared_styles.apply_scroll_area_style(scroll)

        content = QWidget()
        layout = QVBoxLayout(content)
        layout.setContentsMargins(24, 24, 24, 24)
        layout.setSpacing(20)
        title = QLabel("3D Quality")
        shared_styles.apply_shared_label_style(title, "PAGE_TITLE_STYLE")
        layout.addWidget(title)
        intro = QLabel("How much detail 3D transitions and 3D Visualizers draw with, for this computer.")
        intro.setWordWrap(True)
        shared_styles.apply_shared_label_style(intro, "ACCESSIBILITY_DESC_STYLE")
        layout.addWidget(intro)

        nav = FlowContainer(h_spacing=8, v_spacing=8)
        self._nav_group = QButtonGroup(self)
        self._nav_group.setExclusive(True)
        self._nav_buttons: dict[str, QPushButton] = {}
        for key, label in PAGES:
            button = NavPill(label)
            shared_styles.bind_shared_styles(button, "TRANSITION_NAV_PILL_STYLE", base_style="")
            button.clicked.connect(lambda _checked=False, k=key: self.show_page(k))
            self._nav_group.addButton(button)
            self._nav_buttons[key] = button
            nav.addWidget(button)
        layout.addWidget(nav)

        rows = scene3d_quality_rows()
        self._pages["general"] = self._page(layout, "3D Detail", (rows["detail"],))
        self._pages["transitions"] = self._page(layout, "3D Transitions", (rows["transitions_detail"],))
        self._pages["visualizers"] = self._page(layout, "3D Visualizers", tuple(
            row for key, row in rows.items() if key not in {"detail", "transitions_detail"}
        ))

        layout.addStretch()
        scroll.setWidget(content)
        main = QVBoxLayout(self)
        main.setContentsMargins(0, 0, 0, 0)
        main.addWidget(scroll)
        shared_styles.bind_shared_styles(self, "COMBOBOX_STYLE")
        self.show_page("general")

    def _page(self, layout: QVBoxLayout, title: str, rows) -> QWidget:
        group = QGroupBox(title)
        style_group_box(group)
        group_layout = QVBoxLayout(group)
        group_layout.setContentsMargins(0, 12, 0, 0)
        group_layout.setSpacing(8)
        editor = Scene3DQualityControls(self._settings, rows)
        editor.scene3d_changed.connect(self.scene3d_changed.emit)
        group_layout.addWidget(editor)
        self._quality_editors.append(editor)
        self._combos.update(editor._combos)
        self._now_labels.update(editor._now_labels)
        layout.addWidget(group)
        return group

    # ---- navigation ---------------------------------------------------------------------

    def show_page(self, key: str) -> None:
        if key not in self._pages:
            raise KeyError(f"unknown 3D Quality page: {key!r}")
        for page_key, page in self._pages.items():
            page.setVisible(page_key == key)
        button = self._nav_buttons[key]
        if not button.isChecked():
            button.setChecked(True)

    def load_from_settings(self) -> None:
        for editor in self._quality_editors:
            editor.load_from_settings()


__all__ = ["PAGES", "Scene3DTab", "Scene3DQualityControls", "scene3d_feature_entries", "scene3d_quality_rows",
           "scene3d_visualizer_entries"]
