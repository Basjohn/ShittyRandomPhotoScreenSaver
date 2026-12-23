"""
Accessibility configuration tab for settings dialog.

Three sections, each behind its pill (``ui.tabs.section_pills``):
- Background Dimming: Adds a semi-transparent black overlay behind widgets
- Pause: Auto-Pause with its Auto-Resume, and the PAUSED indicator's look (``Docs/Future_Work/
  Pause_Controls_and_Hidden_Work.md`` decisions 10 and 20)
- Pixel Shift: Subtle periodic movement to prevent burn-in on older displays
"""
from typing import Optional
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel,
    QGroupBox, QCheckBox, QScrollArea, QSpinBox,
)
from PySide6.QtCore import Signal, Qt
from PySide6.QtGui import QColor, QFont

from core.settings.settings_manager import SettingsManager
from core.settings.default_contract import require_canonical_default
from core.logging.logger import get_logger
from ui.tabs import shared_styles
from ui.tabs.section_pills import SectionPills
from ui.styled_popup import ColorSwatchButton
from ui.widgets import StyledFontComboBox
from ui.tabs.shared_styles import (
    NoWheelSlider,
    style_group_box,
    add_aligned_row_widget as shared_add_aligned_row_widget,
    add_aligned_row as shared_add_aligned_row,
)

logger = get_logger(__name__)


class AccessibilityTab(SectionPills, QWidget):
    """Accessibility configuration tab."""
    
    # Signals
    accessibility_changed = Signal()
    
    _VALUE_LABEL_WIDTH = 72
    
    def __init__(self, settings: SettingsManager, parent: Optional[QWidget] = None):
        """
        Initialize accessibility tab.
        
        Args:
            settings: Settings manager
            parent: Parent widget
        """
        super().__init__(parent)
        
        self._settings = settings
        self._loading = True
        self._setup_ui()
        self._load_settings()
        self._loading = False
        
        logger.debug("AccessibilityTab created")
    
    def load_from_settings(self) -> None:
        """Reload all UI controls from settings manager (called after preset change)."""
        self._loading = True
        try:
            self._load_settings()
        finally:
            self._loading = False
        logger.debug("[ACCESSIBILITY_TAB] Reloaded from settings")
    
    def _canonical_default(self, key: str):
        return require_canonical_default(key, self._settings.get_application_name())

    def _setup_ui(self) -> None:
        """Setup tab UI with scroll area."""
        # Create scroll area
        scroll = QScrollArea(self)
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        shared_styles.apply_scroll_area_style(scroll, "SLIDER_STYLE")
        
        # Create content widget
        content = QWidget()
        layout = QVBoxLayout(content)
        layout.setContentsMargins(24, 24, 24, 24)
        layout.setSpacing(12)
        
        # Title
        title = QLabel("Accessibility")
        shared_styles.apply_shared_label_style(
            title, "ACCESSIBILITY_TITLE_STYLE"
        )
        layout.addWidget(title)
        
        # Description
        desc = QLabel(
            "Reduce eye strain, choose when the saver pauses itself, and protect older displays from burn-in."
        )
        desc.setWordWrap(True)
        shared_styles.apply_shared_label_style(
            desc, "ACCESSIBILITY_DESC_STYLE"
        )
        layout.addWidget(desc)
        
        self._build_section_pills(layout, scroll, (
            ("dimming", "Background Dimming", self._create_dimming_group),
            ("pause", "Pause", self._create_pause_group),
            ("pixel_shift", "Pixel Shift", self._create_pixel_shift_group),
        ))
        layout.addStretch()
        
        scroll.setWidget(content)
        
        # Main layout
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.addWidget(scroll)

        # The Paused Font box and the Float spinboxes wear the shared skins.
        shared_styles.bind_shared_styles(self, "CIRCLE_CHECKBOX_STYLE", "COMBOBOX_STYLE", "SPINBOX_STYLE")
    
    @staticmethod
    def _section_layout(group: QGroupBox, *, spacing: int = shared_styles.BUCKET_ROW_SPACING) -> QVBoxLayout:
        """One layout for every Accessibility section so their rows line up."""
        style_group_box(group)
        return shared_styles.fit_group_layout(QVBoxLayout(group), spacing=spacing)

    def _create_dimming_group(self) -> QGroupBox:
        """Create the Background Dimming settings group."""
        group = QGroupBox("Background Dimming")
        layout = self._section_layout(group)
        
        # Enable checkbox
        self.dimming_enabled = QCheckBox("Enable Background Dimming")
        self.dimming_enabled.setProperty("circleIndicator", True)
        self.dimming_enabled.setToolTip(
            "Adds a semi-transparent black overlay behind all widgets to reduce "
            "brightness and improve widget readability on bright images.\n\n"
            "⚠️ Medium Performance Penalty"
        )
        self.dimming_enabled.stateChanged.connect(self._on_dimming_enabled_changed)
        layout.addWidget(self.dimming_enabled)
        
        # Opacity slider row
        opacity_row = self._aligned_row(layout, "Dimming Opacity:")

        self.dimming_opacity_slider = NoWheelSlider(Qt.Orientation.Horizontal)
        self.dimming_opacity_slider.setRange(10, 90)  # 10% to 90%
        dimming_opacity_default = int(
            self._canonical_default("accessibility.dimming.opacity")
        )
        self.dimming_opacity_slider.setValue(dimming_opacity_default)
        self.dimming_opacity_slider.setTickPosition(NoWheelSlider.TickPosition.TicksBelow)
        self.dimming_opacity_slider.setTickInterval(10)
        self.dimming_opacity_slider.valueChanged.connect(self._on_dimming_opacity_changed)
        self.dimming_opacity_slider.valueCommitted.connect(self._commit_dimming_opacity)
        opacity_row.addWidget(self.dimming_opacity_slider, 1)

        self.dimming_opacity_value = self._add_value_label(
            opacity_row, f"{dimming_opacity_default}%"
        )
        
        # Description
        dim_desc = QLabel(
            "The dimming overlay appears above the wallpaper/transitions but below all widgets, "
            "reducing overall screen brightness without affecting widget visibility."
        )
        dim_desc.setWordWrap(True)
        shared_styles.apply_shared_label_style(
            dim_desc, "ACCESSIBILITY_SECTION_DESC_STYLE"
        )
        layout.addWidget(dim_desc)
        
        return group
    
    def _create_pixel_shift_group(self) -> QGroupBox:
        """Create the Widget Pixel Shift settings group."""
        group = QGroupBox("Widget Pixel Shift (Burn-In Prevention)")
        layout = self._section_layout(group)
        
        # Enable checkbox
        self.pixel_shift_enabled = QCheckBox("Enable Widget Pixel Shift")
        self.pixel_shift_enabled.setProperty("circleIndicator", True)
        self.pixel_shift_enabled.setToolTip(
            "Periodically shifts all overlay widgets by 1 pixel in a random direction "
            "to prevent static elements from causing burn-in on older LCD displays."
        )
        self.pixel_shift_enabled.stateChanged.connect(self._on_pixel_shift_enabled_changed)
        layout.addWidget(self.pixel_shift_enabled)
        
        # Shifts per minute slider row
        shift_row = self._aligned_row(layout, "Shifts per Minute:")

        self.pixel_shift_rate_slider = NoWheelSlider(Qt.Orientation.Horizontal)
        self.pixel_shift_rate_slider.setRange(1, 5)
        pixel_shift_rate_default = int(
            self._canonical_default("accessibility.pixel_shift.rate")
        )
        self.pixel_shift_rate_slider.setValue(pixel_shift_rate_default)
        self.pixel_shift_rate_slider.setTickPosition(NoWheelSlider.TickPosition.TicksBelow)
        self.pixel_shift_rate_slider.setTickInterval(1)
        self.pixel_shift_rate_slider.valueChanged.connect(self._on_pixel_shift_rate_changed)
        self.pixel_shift_rate_slider.valueCommitted.connect(self._commit_pixel_shift_rate)
        shift_row.addWidget(self.pixel_shift_rate_slider, 1)

        self.pixel_shift_rate_value = self._add_value_label(
            shift_row, str(pixel_shift_rate_default)
        )
        
        # Description
        shift_desc = QLabel(
            "Widgets will drift up to 4 pixels in any direction, then drift back. "
            "This subtle movement is designed to be imperceptible while preventing "
            "static burn-in on susceptible displays. Not effective for OLED burn-in."
        )
        shift_desc.setWordWrap(True)
        shared_styles.apply_shared_label_style(
            shift_desc, "ACCESSIBILITY_SECTION_DESC_STYLE"
        )
        layout.addWidget(shift_desc)
        
        return group
    
    # ------------------------------------------------------------------------------------------------- PAUSE
    # One row table a bucket: (key leaf, kind, label, options, shown-when). Rows are hidden by their condition, never
    # merely disabled; the defaults are the spec owner's (``accessibility.pause.*``), the live apply is the store's.
    # The public tables are also Guided Setup's Pause step (``ui/onboarding/pause_page.py``).
    AUTO_PAUSE_ROWS = (
        ("auto_enabled", "check", "Enable Auto-Pause", {}, None),
        ("auto_idle_enabled", "check", "Pause When Idle", {}, "auto_enabled"),
        ("auto_idle_minutes", "slider", "Idle Minutes:", {"range": (1, 120), "suffix": " min"}, "auto_idle"),
        ("auto_time_enabled", "check", "Pause After A Time", {}, "auto_enabled"),
        ("auto_time_minutes", "slider", "Minutes Until Pause:", {"range": (1, 240), "suffix": " min"}, "auto_time"),
        ("auto_display_enabled", "check", "Pause When A Display Disconnects", {}, "auto_enabled"),
    )
    # Its own bucket at the foot of Auto-Pause's, there only while Auto-Pause is on.
    AUTO_RESUME_ROWS = (
        ("auto_resume_enabled", "check", "Enable Auto-Resume", {}, None),
        ("auto_resume_activity_enabled", "check", "Resume On Activity", {}, "auto_resume"),
        ("auto_resume_display_enabled", "check", "Resume On Display Wake", {}, "auto_resume"),
    )
    # The label, its border, the picture behind it, the glow, then how it moves.
    _INDICATOR_ROWS = (
        ("font_family", "font", "Paused Font:", {}, None),
        ("font_size", "slider", "Paused Font Size:", {"range": (24, 240), "suffix": " px"}, None),
        ("text_color", "color", "Paused Text Colour:", {}, None),            # one row with its opacity
        ("text_opacity", "slider", "Paused Text Opacity:", {"range": (10, 100), "suffix": "%"}, None),
        ("border_enabled", "check", "Show Paused Border", {}, None),
        ("border_scale_with_resolution", "check", "Scale Border With Resolution", {}, "border_enabled"),
        ("border_thickness", "slider", "Border Thickness:", {"range": (1, 24), "suffix": " px"}, "border_fixed"),
        ("border_color", "color", "Border Colour:", {}, "border_enabled"),
        ("border_opacity", "slider", "Border Opacity:", {"range": (0, 100), "suffix": "%"}, "border_enabled"),
        ("border_radius", "slider", "Border Roundness:", {"range": (0, 50), "suffix": "%"}, "border_enabled"),
        ("dim_opacity", "slider", "Paused Dim:", {"range": (0, 90), "suffix": "%"}, None),
        ("resume_glow_enabled", "check", "Pause Glow", {}, None),
        ("resume_glow_strength", "slider", "Glow Strength:", {"range": (5, 100), "suffix": "%"}, "glow"),
        ("float_enabled", "check", "Float", {}, None),
        ("move_enabled", "check", "Move Every 10 Minutes", {}, "no_float"),
        ("float_speed", "spin", "Float Speed:", {"range": (1, 10)}, "float"),
        ("float_trail", "spin", "Motion Trail:", {"range": (0, 10), "special": "Off"}, "float"),
    )
    _PAUSE_ROWS = AUTO_PAUSE_ROWS + AUTO_RESUME_ROWS + _INDICATOR_ROWS

    def _pause_key(self, leaf: str) -> str:
        return f"accessibility.pause.{leaf}"

    PAUSE_TIPS = {
        "auto_enabled": "Lets the saver pause itself on the triggers below. Off by default; nothing is checked while off.",
        "auto_time_enabled": "Pauses once, this long after the saver started. Space or P resumes it, and it stays resumed for the run.",
        "auto_time_minutes": "Minutes after the saver starts.",
        "auto_idle_enabled": "Pauses after a period with no keyboard or mouse use anywhere on the PC (a game or video keeping the display on counts as use), and stays paused until you resume it or Auto-Resume does. Time spent in Settings does not count.",
        "auto_idle_minutes": "Minutes without keyboard or mouse use on the PC.",
        "auto_display_enabled": "Pauses when a monitor the saver is shown on disconnects, so nothing runs on a changed "
                                "layout. It resumes a few seconds after that monitor comes back, or with Space or P.",
        "auto_resume_enabled": "Lets the saver end its own pauses, just as a click on Pause would. It never ends a pause "
                               "you made yourself or the one Settings holds.",
        "auto_resume_activity_enabled": "Resumes at the next mouse or keyboard use anywhere on the PC, whichever trigger "
                                        "paused it. It costs nothing while you are away: Windows tells the saver, which "
                                        "never has to check.",
        "auto_resume_display_enabled": "Resumes when the displays wake, or when a monitor that disconnected comes back, "
                                       "whichever trigger paused it. PAUSED stays for about 5 seconds first, while "
                                       "Windows settles the displays.",
        "border_enabled": "Draws a rounded border around the PAUSED label.",
        "border_scale_with_resolution": "Keeps the border the same apparent thickness on every display: 6 px at 1080, 8 at 1440, 12 at 2160.",
        "border_thickness": "Border thickness in pixels when it does not scale with the resolution.",
        "border_color": "Colour of the PAUSED border. A Widget Theme may set it until you change it here.",
        "border_opacity": "How solid the PAUSED border is.",
        "border_radius": "How round the border corners are; 50% is a pill.",
        "font_family": "Font of the PAUSED label.",
        "font_size": "Size of the PAUSED label at 1080 high; it grows with the display.",
        "text_color": "Colour of the PAUSED label. A Widget Theme may set it until you change it here.",
        "text_opacity": "How solid the PAUSED label is.",
        "dim_opacity": "How dark the picture goes behind PAUSED while paused. 0% leaves it undimmed; at most 90%, so "
                       "your edits in Settings still show through.",
        "resume_glow_enabled": "One gentle glow on the PAUSED label and border once the pause has faded in, and again "
                               "just before it fades out.",
        "resume_glow_strength": "How strong the pause glow is. 50% is gentle; 100% is the strongest.",
        "move_enabled": "Against burn-in: every 10 minutes PAUSED fades out and back in at the next spot, the centre "
                        "and then each quarter of the screen. Hidden while Float is on, which moves it already.",
        "float_enabled": "PAUSED and its border drift slowly to the screen's edges and back while paused.",
        "float_speed": "How fast PAUSED floats: at 1 it crosses the screen in about eight minutes, at 10 in about "
                       "forty-five seconds.",
        "float_trail": "How many soft, fading copies of PAUSED follow it as it floats; more copies sit closer together. "
                       "Off draws none.",
    }
    def _create_pause_group(self) -> QGroupBox:
        """Create the Pause group: one sentence, then two closed buckets, Auto-Pause (with Auto-Resume's own inside it)
        and Indicator (the Steam page's bucket UX; the two are one accordion and open closed every time Settings
        opens)."""
        from ui.tabs.shared_styles import build_bucket_toggle

        group = QGroupBox("Pause")
        layout = self._section_layout(group, spacing=12)
        intro = QLabel("Choose when the saver pauses itself and how the PAUSED indicator looks.")
        intro.setWordWrap(True)
        shared_styles.apply_shared_label_style(intro, "ACCESSIBILITY_SECTION_DESC_STYLE")
        layout.addWidget(intro)
        self._pause_controls: dict[str, QWidget] = {}
        self._pause_rows: dict[str, QWidget] = {}
        self._pause_value_labels: dict[str, QLabel] = {}
        auto_toggle, _auto_body, auto_layout = build_bucket_toggle(
            layout, "Auto-Pause", expanded=False, accordion_owner=self, accordion_scope="accessibility_pause")
        look_toggle, _look_body, look_layout = build_bucket_toggle(
            layout, "Indicator", expanded=False, accordion_owner=self, accordion_scope="accessibility_pause")
        self._add_pause_rows(auto_layout, self.AUTO_PAUSE_ROWS)
        resume_toggle, _resume_body, resume_layout = build_bucket_toggle(
            auto_layout, "Auto-Resume", expanded=False, accordion_owner=self, accordion_scope="accessibility_auto_resume")
        self._add_pause_rows(resume_layout, self.AUTO_RESUME_ROWS)
        self._add_pause_rows(look_layout, self._INDICATOR_ROWS)
        self._pause_buckets = {"auto": auto_toggle, "resume": resume_toggle, "indicator": look_toggle}
        return group

    # What stands beside the row before it, and how: a colour's strength, a switch's amount, two check boxes, two boxes.
    _BESIDE = {"text_opacity": "strength", "border_opacity": "strength", "resume_glow_strength": "switch",
               "border_scale_with_resolution": "checks", "move_enabled": "checks", "float_trail": "pair"}

    def _add_pause_rows(self, layout: QVBoxLayout, rows) -> None:
        rows = tuple(rows)
        for index, (leaf, kind, label, options, _shown_when) in enumerate(rows):
            control = self._pause_control(leaf, kind, label, options)
            following = self._BESIDE.get(rows[index + 1][0]) if index + 1 < len(rows) else None
            beside = self._BESIDE.get(leaf)
            if following == "checks":
                checks = shared_styles.add_check_columns(layout)
            elif following == "pair":
                first_half, second_half = shared_styles.add_pair_row(layout)
            if following == "strength":
                row = control                                  # stands in its strength's row, which places it
            elif beside == "strength":
                colour = self._pause_controls[rows[index - 1][0]]
                row = shared_styles.add_colour_strength_row(
                    layout, label.removesuffix(" Opacity:"), colour, control, self._pause_value_labels[leaf])
            elif following == "switch":
                amount = shared_styles.add_switch_row(layout, control)
                row = control
            elif beside == "switch":
                row = QWidget()                               # hidden with its switch off, which stays where it is
                content = QHBoxLayout(row)
                content.setContentsMargins(0, 0, 0, 0)
                content.setSpacing(12)
                content.addWidget(control, 1)
                content.addWidget(self._pause_value_labels[leaf])
                control.setAccessibleName(label.rstrip(":"))
                amount.addWidget(row)
            elif kind == "check":
                (checks if "checks" in (following, beside) else layout).addWidget(control)
                row = control
            else:
                target = first_half if following == "pair" else second_half if beside == "pair" else layout
                row, content = self._aligned_row_widget(target, label)
                content.addWidget(control, 1 if kind == "slider" else 0)
                if kind == "slider":
                    content.addWidget(self._pause_value_labels[leaf])
                else:
                    content.addStretch()
            tip = self.PAUSE_TIPS[leaf]
            row.setToolTip(tip)
            control.setToolTip(tip)
            self._pause_controls[leaf] = control
            self._pause_rows[leaf] = row

    def _pause_control(self, leaf: str, kind: str, label: str, options) -> QWidget:
        """One row's control, with its signal; a slider's value label goes to ``_pause_value_labels``."""
        key = self._pause_key(leaf)
        if kind == "check":
            control = QCheckBox(label)
            control.setProperty("circleIndicator", True)
            control.toggled.connect(lambda checked, k=key: self._on_pause_changed(k, bool(checked)))
        elif kind == "slider":
            low, high = options["range"]
            suffix = options["suffix"]
            control = NoWheelSlider(Qt.Orientation.Horizontal)
            control.setRange(low, high)
            control.setValue(int(self._canonical_default(key)))
            control.valueChanged.connect(lambda v, k=leaf, sfx=suffix: self._pause_value_labels[k].setText(f"{v}{sfx}"))
            control.valueCommitted.connect(lambda v, k=key: self._on_pause_changed(k, int(v)))
            self._pause_value_labels[leaf] = self._value_label(f"{control.value()}{suffix}")
        elif kind == "spin":
            low, high = options["range"]
            control = QSpinBox()
            control.setRange(low, high)
            if options.get("special"):
                control.setSpecialValueText(options["special"])     # shown at the minimum (0: Off)
            control.setValue(int(self._canonical_default(key)))
            control.valueChanged.connect(lambda v, k=key: self._on_pause_changed(k, int(v)))
        elif kind == "color":
            control = ColorSwatchButton(QColor(*self._canonical_default(key)), title=label.rstrip(":"))
            control.color_changed.connect(lambda c, k=key: self._on_pause_changed(k, list(c.getRgb())))
        else:
            control = StyledFontComboBox(size_variant="hero")
            control.setCurrentFont(QFont(str(self._canonical_default(key))))
            control.currentFontChanged.connect(lambda f, k=key: self._on_pause_changed(k, f.family()))
        return control

    def _pause_flag(self, leaf: str) -> bool:
        control = self._pause_controls.get(leaf)
        return bool(control.isChecked()) if isinstance(control, QCheckBox) else False

    def _on_pause_changed(self, key: str, value) -> None:
        self._update_pause_row_visibility()
        self._commit_setting(key, value)

    def _update_pause_row_visibility(self) -> None:
        """Rows are hidden by their condition: a trigger's minutes only under its switch, the triggers and the
        Auto-Resume bucket only under the master, its two edges only under its own switch, the border rows only with the
        border, the fixed thickness only when the scaling is off, Float's spinboxes only with Float, Move Every 10
        Minutes only without it."""
        if not getattr(self, "_pause_rows", None):
            return
        master = self._pause_flag("auto_enabled")
        border = self._pause_flag("border_enabled")
        resume = master and self._pause_flag("auto_resume_enabled")
        bucket = self._pause_buckets["resume"]
        if not master and bucket.isChecked():
            bucket.setChecked(False)
        bucket.setVisible(master)
        visible = {
            None: True,
            "auto_enabled": master,
            "auto_time": master and self._pause_flag("auto_time_enabled"),
            "auto_idle": master and self._pause_flag("auto_idle_enabled"),
            "auto_resume": resume,
            "border_enabled": border,
            "border_fixed": border and not self._pause_flag("border_scale_with_resolution"),
            "glow": self._pause_flag("resume_glow_enabled"),
            "float": self._pause_flag("float_enabled"),
            "no_float": not self._pause_flag("float_enabled"),
        }
        for leaf, _kind, _label, _options, shown_when in self._PAUSE_ROWS:
            self._pause_rows[leaf].setVisible(bool(visible[shown_when]))

    def _load_pause_settings(self) -> None:
        for leaf, kind, _label, options, _shown in self._PAUSE_ROWS:
            key, control = self._pause_key(leaf), self._pause_controls[leaf]
            value = self._settings.get(key)
            if value is None:
                value = self._canonical_default(key)
            if kind == "check":
                control.setChecked(bool(value))
            elif kind == "slider":
                low, high = options["range"]
                try:
                    number = max(low, min(high, int(value)))
                except (TypeError, ValueError):
                    number = int(self._canonical_default(key))
                control.setValue(number)
                self._pause_value_labels[leaf].setText(f"{number}{options['suffix']}")
            elif kind == "spin":
                low, high = options["range"]
                try:
                    number = max(low, min(high, int(value)))
                except (TypeError, ValueError):
                    number = int(self._canonical_default(key))
                control.setValue(number)
            elif kind == "color":
                try:
                    control.set_color(QColor(*[int(part) for part in value]))
                except (TypeError, ValueError):
                    control.set_color(QColor(*self._canonical_default(key)))
            else:
                control.setCurrentFont(QFont(str(value)))
        self._update_pause_row_visibility()

    def _load_settings(self) -> None:
        """Load settings from settings manager."""
        try:
            # Background Dimming
            self.dimming_enabled.setChecked(self._settings.get_bool("accessibility.dimming.enabled"))
            
            dimming_opacity = self._settings.get("accessibility.dimming.opacity")
            try:
                opacity_val = int(dimming_opacity)
                opacity_val = max(10, min(90, opacity_val))
            except (ValueError, TypeError):
                opacity_val = int(require_canonical_default("accessibility.dimming.opacity"))
            self.dimming_opacity_slider.setValue(opacity_val)
            self.dimming_opacity_value.setText(f"{opacity_val}%")
            
            # Widget Pixel Shift
            self.pixel_shift_enabled.setChecked(self._settings.get_bool("accessibility.pixel_shift.enabled"))
            
            shift_rate = self._settings.get("accessibility.pixel_shift.rate")
            try:
                rate_val = int(shift_rate)
                rate_val = max(1, min(5, rate_val))
            except (ValueError, TypeError):
                rate_val = int(require_canonical_default("accessibility.pixel_shift.rate"))
            self.pixel_shift_rate_slider.setValue(rate_val)
            self.pixel_shift_rate_value.setText(str(rate_val))
            
            # Update enabled states
            self._update_dimming_controls_state()
            self._update_pixel_shift_controls_state()
            self._load_pause_settings()
            
            logger.debug("Accessibility settings loaded")
        except Exception as e:
            logger.warning("Failed to load accessibility settings: %s", e, exc_info=True)
    
    def _commit_setting(self, key: str, value) -> None:
        """Persist one accessibility setting mutation at its UI commit boundary."""
        if self._loading:
            return
        try:
            self._settings.set(key, value)
            self.accessibility_changed.emit()
            logger.debug("Accessibility setting committed: %s", key)
        except Exception as e:
            logger.warning("Failed to save accessibility setting %s: %s", key, e, exc_info=True)

    def _on_dimming_enabled_changed(self, state: int) -> None:
        """Handle dimming enabled checkbox change."""
        self._update_dimming_controls_state()
        self._commit_setting(
            "accessibility.dimming.enabled",
            self.dimming_enabled.isChecked(),
        )

    def _on_dimming_opacity_changed(self, value: int) -> None:
        """Update the live opacity label; persistence commits on slider release."""
        self.dimming_opacity_value.setText(f"{value}%")

    def _commit_dimming_opacity(self, value: int) -> None:
        self._commit_setting("accessibility.dimming.opacity", int(value))

    def _on_pixel_shift_enabled_changed(self, state: int) -> None:
        """Handle pixel shift enabled checkbox change."""
        self._update_pixel_shift_controls_state()
        self._commit_setting(
            "accessibility.pixel_shift.enabled",
            self.pixel_shift_enabled.isChecked(),
        )

    def _on_pixel_shift_rate_changed(self, value: int) -> None:
        """Update the live rate label; persistence commits on slider release."""
        self.pixel_shift_rate_value.setText(str(value))

    def _commit_pixel_shift_rate(self, value: int) -> None:
        self._commit_setting("accessibility.pixel_shift.rate", int(value))

    def _update_dimming_controls_state(self) -> None:
        """Update enabled state of dimming controls based on checkbox."""
        enabled = self.dimming_enabled.isChecked()
        self.dimming_opacity_slider.setEnabled(enabled)
    
    def _update_pixel_shift_controls_state(self) -> None:
        """Update enabled state of pixel shift controls based on checkbox."""
        enabled = self.pixel_shift_enabled.isChecked()
        self.pixel_shift_rate_slider.setEnabled(enabled)

    def _aligned_row_widget(
        self,
        parent_layout: QVBoxLayout,
        label_text: str,
        *,
        wrap: bool = True,
    ) -> tuple[QWidget, QHBoxLayout]:
        row_widget, content_layout, _ = shared_add_aligned_row_widget(
            parent_layout,
            label_text,
            wrap=wrap,
        )
        return row_widget, content_layout

    def _aligned_row(
        self,
        parent_layout: QVBoxLayout,
        label_text: str,
        *,
        wrap: bool = True,
    ) -> QHBoxLayout:
        content_layout, _ = shared_add_aligned_row(
            parent_layout,
            label_text,
            wrap=wrap,
        )
        return content_layout

    def _add_value_label(
        self,
        row_layout: QHBoxLayout,
        text: str,
        *,
        width: int | None = None,
    ) -> QLabel:
        label = self._value_label(text, width=width)
        row_layout.addWidget(label)
        return label

    def _value_label(self, text: str, *, width: int | None = None) -> QLabel:
        label = QLabel(text)
        label.setMinimumWidth(self._VALUE_LABEL_WIDTH if width is None else width)
        label.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        return label
