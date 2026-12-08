"""
Display configuration tab for settings dialog.

Allows users to configure display settings:
- Monitor selection (primary, all, specific)
- Display mode (Fill, Fit, Shrink)
- Same image on all monitors
- Image rotation interval
- Shuffle mode
"""
import weakref
from typing import Optional, List

import shiboken6
from PySide6.QtWidgets import (
    QApplication, QWidget, QVBoxLayout, QLabel,
    QSpinBox, QGroupBox, QCheckBox, QScrollArea,
    QButtonGroup, QPushButton,
)
from PySide6.QtCore import Signal, Qt
from PySide6.QtGui import QColor

from core.dashboard import effective_interaction_mode, interaction_mode_forced
from core.settings.default_contract import require_canonical_default
from core.settings.settings_manager import SettingsManager
from core.settings.models import InputSettings
from core.logging.logger import get_logger
from ui.tabs import shared_styles
from ui.tabs.shared_styles import (
    create_inline_label,
    add_aligned_row,
    add_aligned_row_widget,
    style_group_box,
)
from ui.flow_layout import FlowContainer
from ui.widgets import StyledComboBox
from ui.styled_popup import ColorSwatchButton
from ui.widget_glow_style import resolve_widget_glow_color
from ui.widget_theme_active import get_active_widget_theme, subscribe_widget_theme
from utils.monitors import get_screen_count

logger = get_logger(__name__)


class DisplayTab(QWidget):
    """Display configuration tab."""
    
    # Signals
    display_changed = Signal()
    _LABEL_WIDTH = 160
    
    def __init__(self, settings: SettingsManager, parent: Optional[QWidget] = None):
        """
        Initialize display tab.
        
        Args:
            settings: Settings manager
            parent: Parent widget
        """
        super().__init__(parent)
        
        self._settings = settings
        self.settings_manager = settings  # Also expose as property for tests
        self._is_dashboard_profile = interaction_mode_forced()
        self._loading: bool = False
        self._widget_glow_color_override: Optional[List[int]] = None
        self._setup_ui()
        self._load_settings()
        self._bind_widget_glow_theme()
        app = QApplication.instance()
        if app is not None:
            app.screenAdded.connect(self._refresh_monitor_choices)
            app.screenRemoved.connect(self._refresh_monitor_choices)

        logger.debug("DisplayTab created")

    def load_from_settings(self) -> None:
        """Reload all UI controls from settings manager (called after preset change)."""
        self._loading = True
        try:
            self._load_settings()
        finally:
            self._loading = False
        logger.debug("[DISPLAY_TAB] Reloaded from settings")
    
    def _canonical_default(self, key: str):
        """Return this profile's sole persisted product default for *key*."""

        return require_canonical_default(key, self._settings.get_application_name())

    def _setup_ui(self) -> None:
        """Build the Display tab and its pill-section navigation.

        ``SettingsDialog`` already owns DisplayTab construction at the
        top-level tab lifecycle (selected immediately when needed, otherwise
        eligible for the existing background hydration queue). The five Display
        sections below are deliberately built together once DisplayTab itself
        is constructed: they are all cheap QWidget controls, have no independent
        workers/timers, and the existing load/save contract is intentionally
        whole-tab atomic. Making these individual pages lazy would add
        partial-hydration/save hazards for no meaningful benefit.
        """
        scroll = QScrollArea(self)
        self._scroll_area = scroll
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        scroll.setFrameShape(QScrollArea.NoFrame)
        # The themed slider look, as every other tab binds it (the Interaction glow sliders drew Qt's native
        # slider without it, operator 7 Nov).
        shared_styles.apply_scroll_area_style(scroll, "SLIDER_STYLE")

        content = QWidget()
        layout = QVBoxLayout(content)
        layout.setContentsMargins(24, 24, 24, 24)
        layout.setSpacing(16)

        title = QLabel("Display Settings")
        shared_styles.apply_shared_label_style(title, "PAGE_TITLE_STYLE")
        layout.addWidget(title)

        # Reuse the existing semantic Settings sub-navigation tokens rather
        # than creating Display-specific theme roles. Current .srtheme files
        # therefore style these pills without a schema migration.
        nav = FlowContainer(h_spacing=8, v_spacing=8)
        self._section_group = QButtonGroup(self)
        self._section_group.setExclusive(True)
        self._section_buttons: list[QPushButton] = []

        section_specs = (
            ("monitors", "Monitors", self._build_monitor_section),
            ("display_mode", "Display Mode", self._build_display_mode_section),
            ("timing", "Timing", self._build_timing_section),
            ("quality", "Quality", self._build_quality_section),
            ("interaction", "Interaction", self._build_interaction_section),
        )
        self._section_keys = tuple(key for key, _label, _builder in section_specs)

        self._section_pages: list[QWidget] = []
        for index, (_key, label, builder) in enumerate(section_specs):
            button = QPushButton(label)
            button.setCheckable(True)
            shared_styles.bind_shared_styles(
                button,
                "WIDGET_NAV_PILL_STYLE",
                base_style="",
            )
            self._section_group.addButton(button, index)
            self._section_buttons.append(button)
            nav.addWidget(button)

            page = builder()
            self._section_pages.append(page)

        layout.addWidget(nav)
        for page in self._section_pages:
            layout.addWidget(page)
        layout.addStretch()

        self._section_group.idClicked.connect(self._on_section_changed)
        self._section_buttons[0].setChecked(True)
        self._on_section_changed(0, reset_scroll=False)

        scroll.setWidget(content)

        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.addWidget(scroll)

        shared_styles.bind_shared_styles(
            self,
            "SPINBOX_STYLE",
            "CIRCLE_CHECKBOX_STYLE",
            "COMBOBOX_STYLE",
        )

    def _on_section_changed(self, index: int, *, reset_scroll: bool = True) -> None:
        """Show exactly one Display section without rebuilding its controls."""

        if not 0 <= index < len(self._section_pages):
            return
        for page_index, page in enumerate(self._section_pages):
            page.setVisible(page_index == index)
        self._active_section_index = index
        if reset_scroll and hasattr(self, "_scroll_area"):
            self._scroll_area.verticalScrollBar().setValue(0)

    def get_view_state(self) -> dict[str, str]:
        """Return the selected Display subsection for dialog-level state caching."""

        index = getattr(self, "_active_section_index", 0)
        if 0 <= index < len(getattr(self, "_section_keys", ())):
            return {"section": self._section_keys[index]}
        return {"section": "monitors"}

    def restore_view_state(self, state: dict) -> None:
        """Restore a previously selected Display subsection when available."""

        if not isinstance(state, dict):
            return
        key = state.get("section")
        if not isinstance(key, str):
            return
        try:
            index = self._section_keys.index(key)
        except (AttributeError, ValueError):
            return
        button = self._section_group.button(index)
        if button is not None:
            button.setChecked(True)
        self._on_section_changed(index, reset_scroll=False)

    @staticmethod
    def _new_section_group(title: str) -> tuple[QGroupBox, QVBoxLayout]:
        """Create one existing-style Display section group."""

        group = QGroupBox(title)
        style_group_box(group)
        layout = QVBoxLayout(group)
        layout.setContentsMargins(0, 12, 0, 0)
        layout.setSpacing(12)
        return group, layout

    def _build_monitor_section(self) -> QWidget:
        group, layout = self._new_section_group("Monitor Configuration")

        show_row, monitor_label = add_aligned_row(
            layout,
            "Show Screensaver On:",
            label_width=self._LABEL_WIDTH,
        )
        monitor_label.parentWidget().layout().setAlignment(monitor_label, Qt.AlignmentFlag.AlignTop)
        self.show_all_check = QCheckBox("All")
        self.show_all_check.setProperty("circleIndicator", True)
        self.monitor_checks: List[QCheckBox] = []
        self.show_all_check.stateChanged.connect(self._on_show_on_changed)
        choices = QWidget()
        self._monitor_choices_layout = QVBoxLayout(choices)
        self._monitor_choices_layout.setContentsMargins(0, 0, 0, 0)
        self._monitor_choices_layout.setSpacing(8)
        self._monitor_choices_layout.addWidget(self.show_all_check)
        show_row.addWidget(choices)
        show_row.addStretch()

        same_image_row, _ = add_aligned_row(
            layout,
            "",
            label_width=self._LABEL_WIDTH,
            wrap=False,
        )
        self.same_image_check = QCheckBox("Show Same Image on All Monitors")
        self.same_image_check.setProperty("circleIndicator", True)
        self.same_image_check.setChecked(bool(self._canonical_default("display.same_image_all_monitors")))
        self.same_image_check.stateChanged.connect(self._save_settings)
        same_image_row.addWidget(self.same_image_check)
        same_image_row.addStretch()

        return group

    def _build_display_mode_section(self) -> QWidget:
        group, layout = self._new_section_group("Display Mode")

        mode_row, _ = add_aligned_row(
            layout,
            "Mode:",
            label_width=self._LABEL_WIDTH,
        )
        self.mode_combo = StyledComboBox(size_variant="hero")
        self.mode_combo.addItems([
            "Fill — Crop to fill",
            "Fit — Show all (may letterbox)",
            "Shrink — Never enlarge",
        ])
        self.mode_combo.currentIndexChanged.connect(self._save_settings)
        mode_row.addWidget(self.mode_combo)
        mode_row.addStretch()

        return group

    def _build_timing_section(self) -> QWidget:
        group, layout = self._new_section_group("Image Timing")

        interval_row, _ = add_aligned_row(
            layout,
            "Change Image Every:",
            label_width=self._LABEL_WIDTH,
        )
        from ui.widgets.image_interval_spin import IMAGE_INTERVAL_UNIT, make_image_interval_spin
        self.interval_spin = make_image_interval_spin()
        self.interval_spin.setValue(int(self._canonical_default("timing.interval")))
        self.interval_spin.valueChanged.connect(self._save_settings)
        interval_row.addWidget(self.interval_spin)
        interval_row.addWidget(create_inline_label(IMAGE_INTERVAL_UNIT))
        interval_row.addStretch()

        shuffle_row, _ = add_aligned_row(
            layout,
            "",
            label_width=self._LABEL_WIDTH,
            wrap=False,
        )
        self.shuffle_check = QCheckBox("Shuffle Images (Random Order)")
        self.shuffle_check.setProperty("circleIndicator", True)
        self.shuffle_check.setChecked(bool(self._canonical_default("queue.shuffle")))
        self.shuffle_check.stateChanged.connect(self._save_settings)
        shuffle_row.addWidget(self.shuffle_check)
        shuffle_row.addStretch()

        return group

    def _build_quality_section(self) -> QWidget:
        group, layout = self._new_section_group("Image Quality")

        resample_row, _ = add_aligned_row(
            layout,
            "Resampling:",
            label_width=self._LABEL_WIDTH,
        )
        self.resample_filter_combo = StyledComboBox(size_variant="hero")
        self.resample_filter_combo.addItem("Smooth (fast)", "smooth")
        self.resample_filter_combo.addItem("Hamming (balanced)", "hamming")
        self.resample_filter_combo.addItem("Lanczos (fine detail)", "lanczos")
        self.resample_filter_combo.setCurrentIndex(
            max(
                0,
                self.resample_filter_combo.findData(
                    self._canonical_default("display.resample_filter")
                ),
            )
        )
        self.resample_filter_combo.setToolTip(
            "Smooth is the fastest option. Hamming improves downscaling detail "
            "with modest cost. Lanczos preserves the finest detail but is the "
            "most CPU-intensive."
        )
        self.resample_filter_combo.currentIndexChanged.connect(self._save_settings)
        resample_row.addWidget(self.resample_filter_combo)
        resample_row.addStretch()

        sharpen_row, _ = add_aligned_row(
            layout,
            "",
            label_width=self._LABEL_WIDTH,
            wrap=False,
        )
        self.sharpen_check = QCheckBox(
            "Apply Sharpening Filter When Downscaling"
        )
        self.sharpen_check.setProperty("circleIndicator", True)
        self.sharpen_check.setChecked(bool(self._canonical_default("display.sharpen_downscale")))
        self.sharpen_check.stateChanged.connect(self._save_settings)
        sharpen_row.addWidget(self.sharpen_check)
        sharpen_row.addStretch()

        page = QWidget()
        page_layout = QVBoxLayout(page)
        page_layout.setContentsMargins(0, 0, 0, 0)
        page_layout.setSpacing(16)
        page_layout.addWidget(group)
        page_layout.addWidget(self._build_graphics_backend_group())
        return page

    #: The Graphics Backend row's names for the admitted values (core.settings.render_backend).
    _RENDER_BACKEND_NAMES = {"vulkan": "Vulkan", "opengl": "OpenGL"}

    def _build_graphics_backend_group(self) -> QWidget:
        """Settings -> Display -> Quality: the Graphics Backend row. The bootstrap reads the setting once at the
        product start, so a change applies at the next start; when this start fell back to OpenGL, the row shows
        the backend owner's reason beside the choice."""
        from core.settings.render_backend import RENDER_BACKENDS
        from rendering.quick.bootstrap import active_quick_backend

        group, layout = self._new_section_group("Graphics")
        backend_row, _ = add_aligned_row(
            layout,
            "Graphics Backend:",
            label_width=self._LABEL_WIDTH,
        )
        self.render_backend_combo = StyledComboBox(size_variant="hero")
        for backend in RENDER_BACKENDS:
            self.render_backend_combo.addItem(self._RENDER_BACKEND_NAMES.get(backend, backend), backend)
        self.render_backend_combo.setToolTip(
            "The graphics API the screensaver draws with. Vulkan is the default; OpenGL is the fallback. "
            "If a Vulkan start fails, the next start runs on OpenGL and this row says why."
        )
        self.render_backend_combo.currentIndexChanged.connect(self._save_render_backend)
        backend_row.addWidget(self.render_backend_combo)
        from ui.settings_outside_effects import NEXT_START_NOTE

        self.render_backend_note = create_inline_label(NEXT_START_NOTE)
        backend_row.addWidget(self.render_backend_note)
        backend_row.addStretch()

        running = active_quick_backend()
        fallback_row, _ = add_aligned_row(
            layout,
            "",
            label_width=self._LABEL_WIDTH,
        )
        self.render_backend_fallback_label = create_inline_label(
            f"This Start Runs On OpenGL: {running.reason}" if running.fell_back else ""
        )
        self.render_backend_fallback_label.setWordWrap(True)
        self.render_backend_fallback_label.setVisible(running.fell_back)
        fallback_row.addWidget(self.render_backend_fallback_label, 1)
        return group

    def _save_render_backend(self, _index: int = -1) -> None:
        """The Graphics Backend choice, written alone (no other Display save writes it); the running process keeps
        its backend until the next start."""
        if getattr(self, "_loading", False):
            return
        from core.settings.render_backend import RENDER_BACKEND_KEY, RENDER_BACKENDS

        selected = self.render_backend_combo.currentData()
        if selected not in RENDER_BACKENDS:
            return
        self._settings.set(RENDER_BACKEND_KEY, selected)
        self._settings.save()
        logger.info("Saved Graphics Backend: %s (applies at the next start)", selected)

    def _build_interaction_section(self) -> QWidget:
        group, layout = self._new_section_group("Interaction")

        interaction_mode_row, _ = add_aligned_row(
            layout,
            "",
            label_width=self._LABEL_WIDTH,
            wrap=False,
        )
        self.interaction_mode_check = QCheckBox("Interaction Mode (ESC Only)")
        self.interaction_mode_check.setProperty("circleIndicator", True)
        self.interaction_mode_check.setToolTip(
            "Keeps the screensaver active during simple mouse movement or clicks "
            "so you can interact with widgets until you press Escape."
        )
        self.interaction_mode_check.setChecked(
            bool(self._canonical_default("input.interaction_mode"))
        )
        if self._is_dashboard_profile:
            self.interaction_mode_check.setEnabled(False)
            self.interaction_mode_check.setToolTip(
                "Dashboard builds keep Interaction Mode always enabled."
            )
        self.interaction_mode_check.stateChanged.connect(self._save_settings)
        interaction_mode_row.addWidget(self.interaction_mode_check)
        interaction_mode_row.addStretch()

        halo_row, _ = add_aligned_row(
            layout,
            "Cursor Halo Shape:",
            label_width=self._LABEL_WIDTH,
        )
        self.halo_shape_combo = StyledComboBox()
        self.halo_shape_combo.setFixedHeight(42)
        self.halo_shape_combo.addItems(
            [
                "Circle",
                "Ring",
                "Crosshair",
                "Diamond",
                "Dot",
                "Cursor Pointer (Light)",
                "Cursor Pointer (Dark)",
            ]
        )
        self.halo_shape_combo.setToolTip(
            "Visual shape of the cursor halo in Interaction / Ctrl-Held Mode."
        )
        self.halo_shape_combo.currentIndexChanged.connect(self._save_settings)
        halo_row.addWidget(self.halo_shape_combo)
        halo_row.addStretch()

        widget_glow_hover_row, _ = add_aligned_row(
            layout,
            "",
            label_width=self._LABEL_WIDTH,
            wrap=False,
        )
        self.widget_glow_on_hover_check = QCheckBox("Widget Glow on Hover")
        self.widget_glow_on_hover_check.setProperty("circleIndicator", True)
        self.widget_glow_on_hover_check.setToolTip(
            "Show a subtle glow while the pointer is over an ordinary widget."
        )
        self.widget_glow_on_hover_check.stateChanged.connect(
            self._update_widget_glow_detail_visibility
        )
        self.widget_glow_on_hover_check.stateChanged.connect(self._save_settings)
        widget_glow_hover_row.addWidget(self.widget_glow_on_hover_check)
        widget_glow_hover_row.addStretch()

        widget_glow_click_row, _ = add_aligned_row(
            layout,
            "",
            label_width=self._LABEL_WIDTH,
            wrap=False,
        )
        self.widget_glow_on_click_check = QCheckBox("Widget Glow on Click")
        self.widget_glow_on_click_check.setProperty("circleIndicator", True)
        self.widget_glow_on_click_check.setToolTip(
            "Pulse a subtle glow when an ordinary widget receives a click."
        )
        self.widget_glow_on_click_check.stateChanged.connect(
            self._update_widget_glow_detail_visibility
        )
        self.widget_glow_on_click_check.stateChanged.connect(self._save_settings)
        widget_glow_click_row.addWidget(self.widget_glow_on_click_check)
        widget_glow_click_row.addStretch()

        widget_glow_intensity_widget, widget_glow_intensity_row, _ = (
            add_aligned_row_widget(
                layout,
                "Glow Intensity:",
                label_width=self._LABEL_WIDTH,
                wrap=False,
            )
        )
        self.widget_glow_intensity_slider = shared_styles.NoWheelSlider(
            Qt.Orientation.Horizontal
        )
        self.widget_glow_intensity_slider.setRange(0, 100)
        widget_glow_intensity_default = int(
            self._canonical_default("input.widget_glow_intensity")
        )
        self.widget_glow_intensity_slider.setValue(widget_glow_intensity_default)
        self.widget_glow_intensity_slider.setMinimumWidth(220)
        self.widget_glow_intensity_slider.setToolTip(
            "Scale the shared hover/click glow strength. 0% keeps the feature "
            "configured but visually transparent; 100% preserves full authored strength."
        )
        self.widget_glow_intensity_label = create_inline_label(
            f"{widget_glow_intensity_default}%"
        )
        self.widget_glow_intensity_label.setMinimumWidth(48)
        self.widget_glow_intensity_slider.valueChanged.connect(
            lambda value: self.widget_glow_intensity_label.setText(f"{value}%")
        )
        self.widget_glow_intensity_slider.valueCommitted.connect(self._save_settings)
        widget_glow_intensity_row.addWidget(self.widget_glow_intensity_slider, 1)
        widget_glow_intensity_row.addWidget(self.widget_glow_intensity_label)
        widget_glow_intensity_row.addStretch()

        widget_glow_distance_widget, widget_glow_distance_row, _ = (
            add_aligned_row_widget(
                layout,
                "Glow Distance:",
                label_width=self._LABEL_WIDTH,
                wrap=False,
            )
        )
        self.widget_glow_distance_slider = shared_styles.NoWheelSlider(
            Qt.Orientation.Horizontal
        )
        self.widget_glow_distance_slider.setRange(6, 48)
        widget_glow_distance_default = int(
            self._canonical_default("input.widget_glow_distance")
        )
        self.widget_glow_distance_slider.setValue(widget_glow_distance_default)
        self.widget_glow_distance_slider.setMinimumWidth(220)
        self.widget_glow_distance_slider.setToolTip(
            "How far the hover/click halo travels outside the widget in pixels. "
            "Intensity controls opacity only; distance controls spread/softness."
        )
        self.widget_glow_distance_label = create_inline_label(
            f"{widget_glow_distance_default} px"
        )
        self.widget_glow_distance_label.setMinimumWidth(48)
        self.widget_glow_distance_slider.valueChanged.connect(
            lambda value: self.widget_glow_distance_label.setText(f"{value} px")
        )
        self.widget_glow_distance_slider.valueCommitted.connect(self._save_settings)
        widget_glow_distance_row.addWidget(self.widget_glow_distance_slider, 1)
        widget_glow_distance_row.addWidget(self.widget_glow_distance_label)
        widget_glow_distance_row.addStretch()

        widget_glow_color_widget, widget_glow_color_row, _ = (
            add_aligned_row_widget(
                layout,
                "Widget Glow Color:",
                label_width=self._LABEL_WIDTH,
                wrap=False,
            )
        )
        self.widget_glow_color_btn = ColorSwatchButton(
            title="Choose Widget Glow Color",
            show_alpha=True,
        )
        self.widget_glow_color_btn.setToolTip(
            "Shared RGBA colour used by hover and click widget glow feedback. "
            "Use Theme follows the active Widget Theme card border."
        )
        self.widget_glow_color_btn.color_changed.connect(
            self._on_widget_glow_color_changed
        )
        widget_glow_color_row.addWidget(self.widget_glow_color_btn)
        from ui.widgets.outlined_button import OutlinedButton
        self.widget_glow_use_theme_btn = OutlinedButton("Use Theme", role="secondary")
        self.widget_glow_use_theme_btn.setFixedHeight(30)
        self.widget_glow_use_theme_btn.setToolTip(
            "Clear the explicit glow colour and inherit the active Widget Theme card border."
        )
        self.widget_glow_use_theme_btn.clicked.connect(
            self._use_widget_theme_glow_color
        )
        widget_glow_color_row.addWidget(self.widget_glow_use_theme_btn)
        widget_glow_color_row.addStretch()

        widget_glow_jedi_widget, widget_glow_jedi_row, _ = add_aligned_row_widget(
            layout,
            "",
            label_width=self._LABEL_WIDTH,
            wrap=False,
        )
        self.widget_glow_jedi_mode_check = QCheckBox(
            "Jedi Mode - Please Don't Do This"
        )
        self.widget_glow_jedi_mode_check.setProperty("circleIndicator", True)
        self.widget_glow_jedi_mode_check.setToolTip(
            "Enable the deliberately obnoxious Jedi Mode easter egg. Hover Glow "
            "plays it once on pointer entry; Click Glow plays it once per admitted click."
        )
        self.widget_glow_jedi_mode_check.stateChanged.connect(self._save_settings)
        widget_glow_jedi_row.addWidget(self.widget_glow_jedi_mode_check)
        widget_glow_jedi_row.addStretch()

        self._widget_glow_detail_rows = (
            widget_glow_intensity_widget,
            widget_glow_distance_widget,
            widget_glow_color_widget,
            widget_glow_jedi_widget,
        )
        self._update_widget_glow_detail_visibility()

        # The Interaction pill's page: the Interaction group, then Window Motion below it.
        page = QWidget()
        page_layout = QVBoxLayout(page)
        page_layout.setContentsMargins(0, 0, 0, 0)
        page_layout.setSpacing(16)
        page_layout.addWidget(group)
        page_layout.addWidget(self._build_window_motion_group())
        return page

    def _build_window_motion_group(self) -> QGroupBox:
        """Display -> Interaction -> Window Motion (Spec.md "Window Motion"): how Settings and the Studio appear."""
        from core.settings.window_motion import FADE_KEY, SLIDE_EDGES, SLIDE_FROM_KEY, SLIDE_KEY

        group, layout = self._new_section_group("Window Motion")
        group.setObjectName("windowMotionGroup")

        fade_row, _ = add_aligned_row(layout, "", label_width=self._LABEL_WIDTH, wrap=False)
        self.window_motion_fade_check = QCheckBox("Fade Settings And Studio Windows")
        self.window_motion_fade_check.setProperty("circleIndicator", True)
        self.window_motion_fade_check.setToolTip(
            "Fades Settings and the Visualizer Studio in as they open and out as they close."
        )
        self.window_motion_fade_check.setChecked(bool(self._canonical_default(FADE_KEY)))
        self.window_motion_fade_check.stateChanged.connect(self._save_settings)
        fade_row.addWidget(self.window_motion_fade_check)
        fade_row.addStretch()

        slide_row_widget, slide_row, _ = add_aligned_row_widget(layout, "", label_width=self._LABEL_WIDTH, wrap=False)
        self.window_motion_slide_check = QCheckBox("Slide Settings Into Place")
        self.window_motion_slide_check.setProperty("circleIndicator", True)
        self.window_motion_slide_check.setToolTip(
            "Settings slides in from off screen. An edge shared with another monitor uses the nearest free edge."
        )
        self.window_motion_slide_check.setChecked(bool(self._canonical_default(SLIDE_KEY)))
        self.window_motion_slide_check.stateChanged.connect(self._update_window_motion_edge_enabled)
        self.window_motion_slide_check.stateChanged.connect(self._save_settings)
        slide_row.addWidget(self.window_motion_slide_check)
        slide_row.addStretch()

        edge_row_widget, edge_row, _ = add_aligned_row_widget(layout, "Slide In From:", label_width=self._LABEL_WIDTH)
        self.window_motion_edge_combo = StyledComboBox()
        self.window_motion_edge_combo.setFixedHeight(42)
        for value, label in SLIDE_EDGES:
            self.window_motion_edge_combo.addItem(label, value)
        self.window_motion_edge_combo.setToolTip("The screen edge Settings slides in from.")
        default_edge = self.window_motion_edge_combo.findData(str(self._canonical_default(SLIDE_FROM_KEY)))
        self.window_motion_edge_combo.setCurrentIndex(max(0, default_edge))
        self.window_motion_edge_combo.currentIndexChanged.connect(self._save_settings)
        edge_row.addWidget(self.window_motion_edge_combo)
        edge_row.addStretch()
        self._update_window_motion_edge_enabled()
        # The slide is Windows only (Spec.md "Window Motion": Wayland clients cannot place a window, X11 desktops
        # animate a map themselves); elsewhere its rows are not offered and their stored values stay as they are.
        from core import platform_paths
        if not platform_paths.IS_WINDOWS:
            slide_row_widget.hide()
            edge_row_widget.hide()
        return group

    def _update_window_motion_edge_enabled(self, _state=None) -> None:
        """The edge choice applies only while the slide is on."""
        self.window_motion_edge_combo.setEnabled(self.window_motion_slide_check.isChecked())

    def _update_widget_glow_detail_visibility(self, _state=None) -> None:
        """Show authored glow detail only while at least one trigger is enabled."""

        enabled = bool(
            self.widget_glow_on_hover_check.isChecked()
            or self.widget_glow_on_click_check.isChecked()
        )
        for row in getattr(self, "_widget_glow_detail_rows", ()):
            row.setVisible(enabled)

    def _refresh_widget_glow_swatch(self, theme=None) -> None:
        """Show the resolved glow colour without changing persistence."""

        color = resolve_widget_glow_color(
            self._widget_glow_color_override,
            theme if theme is not None else get_active_widget_theme(),
        )
        self.widget_glow_color_btn.set_color(QColor(*color))

    def _on_widget_glow_color_changed(self, color: QColor) -> None:
        """Capture a swatch edit as an explicit persisted RGBA override."""

        if getattr(self, "_loading", False):
            return
        self._widget_glow_color_override = list(color.getRgb())
        self._save_settings()

    def _use_widget_theme_glow_color(self) -> None:
        """Clear the explicit override and persist the Use Theme choice."""

        if getattr(self, "_loading", False):
            return
        self._widget_glow_color_override = None
        self._refresh_widget_glow_swatch()
        self._save_settings()

    def _bind_widget_glow_theme(self) -> None:
        """Refresh this Settings swatch from Widget Theme publishes."""

        if getattr(self, "_widget_glow_theme_unsubscribe", None) is not None:
            return
        tab_ref = weakref.ref(self)

        def _theme_changed(theme) -> None:
            owner = tab_ref()
            if owner is None or not shiboken6.isValid(owner):
                return
            owner._refresh_widget_glow_swatch(theme)

        unsubscribe = subscribe_widget_theme(
            _theme_changed,
            call_immediately=True,
        )
        self._widget_glow_theme_unsubscribe = unsubscribe

        # Capture only the subscription callback. The listener itself retains
        # the tab weakly, so theme lifetime cannot retain this Settings page.
        def _unsubscribe(_obj=None, callback=unsubscribe) -> None:
            callback()

        self.destroyed.connect(_unsubscribe)

    def _load_settings(self) -> None:
        """Load settings from settings manager."""
        # Block signals during load to prevent triggering saves
        # Guard against re-entrant saves while loading
        self._loading = True

        # Block signals during load to prevent triggering saves
        self.same_image_check.blockSignals(True)
        self.mode_combo.blockSignals(True)
        self.interval_spin.blockSignals(True)
        self.shuffle_check.blockSignals(True)
        self.resample_filter_combo.blockSignals(True)
        self.sharpen_check.blockSignals(True)
        self.render_backend_combo.blockSignals(True)
        # Block input toggles
        self.interaction_mode_check.blockSignals(True)
        self.widget_glow_on_hover_check.blockSignals(True)
        self.widget_glow_on_click_check.blockSignals(True)
        self.widget_glow_intensity_slider.blockSignals(True)
        self.widget_glow_distance_slider.blockSignals(True)
        self.widget_glow_jedi_mode_check.blockSignals(True)
        window_motion_controls = (self.window_motion_fade_check, self.window_motion_slide_check,
                                  self.window_motion_edge_combo)
        for control in window_motion_controls:
            control.blockSignals(True)

        try:
            self._refresh_monitor_choices()

            # Same image toggle
            same_image = self._settings.get('display.same_image_all_monitors')
            # Convert to bool (settings may return string "true"/"false")
            if isinstance(same_image, str):
                same_image = same_image.lower() == 'true'
            self.same_image_check.setChecked(same_image)
            
            # Display mode
            mode = self._settings.get('display.mode')
            if mode == 'fill':
                self.mode_combo.setCurrentIndex(0)
            elif mode == 'fit':
                self.mode_combo.setCurrentIndex(1)
            elif mode == 'shrink':
                self.mode_combo.setCurrentIndex(2)
            
            # Timing – malformed/missing persisted state repairs through canonical defaults.
            interval = self._settings.get('timing.interval')
            self.interval_spin.setValue(int(interval))
            
            shuffle = self._settings.get_bool('queue.shuffle')
            self.shuffle_check.setChecked(shuffle)
            
            # Quality: one resolved resampling enum plus optional sharpening.
            resample_filter = str(self._settings.get('display.resample_filter'))
            default_resample_filter = str(
                self._canonical_default('display.resample_filter')
            )
            resample_index = self.resample_filter_combo.findData(resample_filter)
            if resample_index < 0:
                resample_index = self.resample_filter_combo.findData(
                    default_resample_filter
                )
            self.resample_filter_combo.setCurrentIndex(max(0, resample_index))
            
            sharpen = self._settings.get_bool('display.sharpen_downscale')
            self.sharpen_check.setChecked(sharpen)

            # Graphics Backend: the stored choice (SettingsManager already admitted it at start).
            from core.settings.render_backend import RENDER_BACKEND_KEY

            backend_index = self.render_backend_combo.findData(
                str(self._settings.get(RENDER_BACKEND_KEY)).strip().lower()
            )
            if backend_index < 0:
                backend_index = self.render_backend_combo.findData(
                    self._canonical_default(RENDER_BACKEND_KEY)
                )
            self.render_backend_combo.setCurrentIndex(max(0, backend_index))

            # Interaction Mode
            interaction_mode = effective_interaction_mode(self._settings.get_bool('input.interaction_mode'))
            self.interaction_mode_check.setChecked(interaction_mode)

            # Cursor Halo Shape
            halo_shape = str(self._settings.get('input.halo_shape')).lower()
            shape_map = {
                'circle': 0,
                'ring': 1,
                'crosshair': 2,
                'diamond': 3,
                'dot': 4,
                'cursor_light': 5,
                'cursor_dark': 6,
            }
            self.halo_shape_combo.blockSignals(True)
            default_halo_shape = str(self._canonical_default('input.halo_shape')).lower()
            default_halo_index = shape_map[default_halo_shape]
            self.halo_shape_combo.setCurrentIndex(shape_map.get(halo_shape, default_halo_index))
            self.halo_shape_combo.blockSignals(False)

            # Widget interaction glow
            input_options = InputSettings.from_settings(self._settings)
            self.widget_glow_on_hover_check.setChecked(
                input_options.widget_glow_on_hover
            )
            self.widget_glow_on_click_check.setChecked(
                input_options.widget_glow_on_click
            )
            self.widget_glow_intensity_slider.setValue(
                input_options.widget_glow_intensity
            )
            self.widget_glow_intensity_label.setText(
                f"{input_options.widget_glow_intensity}%"
            )
            self.widget_glow_distance_slider.setValue(
                input_options.widget_glow_distance
            )
            self.widget_glow_distance_label.setText(
                f"{input_options.widget_glow_distance} px"
            )
            self.widget_glow_jedi_mode_check.setChecked(
                input_options.widget_glow_jedi_mode
            )
            self._widget_glow_color_override = (
                None
                if input_options.widget_glow_color is None
                else list(input_options.widget_glow_color)
            )
            self._refresh_widget_glow_swatch()
            self._update_widget_glow_detail_visibility()

            # Window Motion (repaired to the canonical default by its owner)
            from core.settings.window_motion import read_window_motion
            motion = read_window_motion(self._settings)
            self.window_motion_fade_check.setChecked(motion.fade)
            self.window_motion_slide_check.setChecked(motion.slide)
            self.window_motion_edge_combo.setCurrentIndex(
                max(0, self.window_motion_edge_combo.findData(motion.slide_from)))
            self._update_window_motion_edge_enabled()

            logger.debug(
                "Loaded display settings: resample_filter=%s, sharpen=%s",
                resample_filter,
                sharpen,
            )
        finally:
            # Re-enable signals
            self.same_image_check.blockSignals(False)
            self.mode_combo.blockSignals(False)
            self.interval_spin.blockSignals(False)
            self.shuffle_check.blockSignals(False)
            self.resample_filter_combo.blockSignals(False)
            self.sharpen_check.blockSignals(False)
            self.render_backend_combo.blockSignals(False)
            self.interaction_mode_check.blockSignals(False)
            self.widget_glow_on_hover_check.blockSignals(False)
            self.widget_glow_on_click_check.blockSignals(False)
            self.widget_glow_intensity_slider.blockSignals(False)
            self.widget_glow_distance_slider.blockSignals(False)
            self.widget_glow_jedi_mode_check.blockSignals(False)
            for control in window_motion_controls:
                control.blockSignals(False)
            self._loading = False
    
    def _refresh_monitor_choices(self, *_args) -> None:
        """Present today's screens without authoring a new physical selection."""
        from core.settings.display_selection import normalize_selection, resolve_monitor_numbers

        previous_loading, self._loading = self._loading, True
        try:
            count = get_screen_count()
            if len(self.monitor_checks) != count:
                for check in self.monitor_checks:
                    self._monitor_choices_layout.removeWidget(check)
                    check.hide()
                    check.deleteLater()
                self.monitor_checks = []
                for number in range(1, count + 1):
                    check = QCheckBox(f"Monitor {number}")
                    check.setProperty("circleIndicator", True)
                    check.setToolTip(f"Select the physical display currently numbered {number}.")
                    check.stateChanged.connect(self._on_show_on_changed)
                    self._monitor_choices_layout.addWidget(check)
                    self.monitor_checks.append(check)
            selection = normalize_selection(self._settings.get('display.show_on_monitors'))
            selected = resolve_monitor_numbers(self._settings)
            self.show_all_check.setChecked(selection == 'ALL')
            for number, check in enumerate(self.monitor_checks, 1):
                check.setChecked(number in selected)
            self._display_selection_dirty = False
            self.show_all_check.setToolTip(
                "All displays, including displays connected later."
                if not isinstance(selection, list) or len(selected) == len(selection)
                else "Some selected physical displays are unavailable. They remain selected until you change this choice."
            )
        finally:
            self._loading = previous_loading

    def _save_settings(self) -> None:
        """Save current settings to settings manager."""
        if getattr(self, "_loading", False):
            return
        # Only explicit authoring changes selection; unrelated saves preserve absent targets.
        if getattr(self, '_display_selection_dirty', False):
            selected = [idx for idx, cb in enumerate(self.monitor_checks, 1)
                        if cb.isEnabled() and cb.isChecked()]
            show_value = 'ALL' if self.show_all_check.isChecked() else selected or 'NONE'
            self._settings.set('display.show_on_monitors', show_value)
            self._display_selection_dirty = False

        # Same image toggle
        self._settings.set('display.same_image_all_monitors', self.same_image_check.isChecked())
        
        # Display mode
        mode_index = self.mode_combo.currentIndex()
        mode_map = {0: 'fill', 1: 'fit', 2: 'shrink'}
        default_mode = str(self._canonical_default('display.mode'))
        selected_mode = mode_map.get(mode_index, default_mode)
        self._settings.set('display.mode', selected_mode)
        
        # Timing
        self._settings.set('timing.interval', self.interval_spin.value())
        self._settings.set('queue.shuffle', self.shuffle_check.isChecked())
        
        # Quality: persist the enum data, never display text or retired flags.
        default_resample_filter = str(
            self._canonical_default('display.resample_filter')
        )
        selected_resample_filter = self.resample_filter_combo.currentData()
        if not isinstance(selected_resample_filter, str):
            selected_resample_filter = default_resample_filter
        self._settings.set('display.resample_filter', selected_resample_filter)
        
        sharpen = self.sharpen_check.isChecked()
        self._settings.set('display.sharpen_downscale', sharpen)

        # Interaction
        self._settings.set(
            'input.interaction_mode',
            effective_interaction_mode(self.interaction_mode_check.isChecked()),
        )

        # Cursor Halo Shape
        shape_names = [
            'circle',
            'ring',
            'crosshair',
            'diamond',
            'dot',
            'cursor_light',
            'cursor_dark',
        ]
        halo_idx = self.halo_shape_combo.currentIndex()
        default_halo_shape = str(self._canonical_default('input.halo_shape'))
        self._settings.set(
            'input.halo_shape',
            shape_names[halo_idx] if 0 <= halo_idx < len(shape_names) else default_halo_shape,
        )

        # Widget interaction glow
        self._settings.set(
            'input.widget_glow_on_hover',
            self.widget_glow_on_hover_check.isChecked(),
        )
        self._settings.set(
            'input.widget_glow_on_click',
            self.widget_glow_on_click_check.isChecked(),
        )
        self._settings.set(
            'input.widget_glow_intensity',
            self.widget_glow_intensity_slider.value(),
        )
        self._settings.set(
            'input.widget_glow_distance',
            self.widget_glow_distance_slider.value(),
        )
        self._settings.set(
            'input.widget_glow_color',
            None
            if self._widget_glow_color_override is None
            else list(self._widget_glow_color_override),
        )
        self._settings.set(
            'input.widget_glow_jedi_mode',
            self.widget_glow_jedi_mode_check.isChecked(),
        )

        # Window Motion
        from core.settings.window_motion import FADE_KEY, SLIDE_FROM_KEY, SLIDE_KEY, resolve_slide_from
        self._settings.set(FADE_KEY, self.window_motion_fade_check.isChecked())
        self._settings.set(SLIDE_KEY, self.window_motion_slide_check.isChecked())
        self._settings.set(SLIDE_FROM_KEY, resolve_slide_from(self.window_motion_edge_combo.currentData(),
                                                              self._settings.get_application_name()))

        self._settings.save()
        self.display_changed.emit()

        logger.info(
            f"Saved display settings: mode={selected_mode}, "
            f"resample_filter={selected_resample_filter}, sharpen={sharpen}, "
            f"same_image={self.same_image_check.isChecked()}"
        )

    def _on_show_on_changed(self) -> None:
        """Handle changes to the monitor "Show On" checkboxes."""

        if getattr(self, "_loading", False):
            return

        sender = self.sender()

        # Update dependent checkboxes without triggering recursive saves.
        screen_count = max(1, get_screen_count())

        if sender is self.show_all_check:
            checked = self.show_all_check.isChecked()
            for idx, cb in enumerate(self.monitor_checks, start=1):
                if idx <= screen_count and cb.isEnabled():
                    cb.blockSignals(True)
                    cb.setChecked(checked)
                    cb.blockSignals(False)
        else:
            self.show_all_check.blockSignals(True)
            self.show_all_check.setChecked(False)
            self.show_all_check.blockSignals(False)

        self._display_selection_dirty = True
        self._save_settings()
