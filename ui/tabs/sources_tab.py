"""Sources configuration tab for settings dialog.

Allows users to configure image sources:
- Folder sources (browse and add)
- RSS/JSON feed sources (add/edit/remove)
"""
from typing import Optional
from pathlib import Path
from urllib.parse import urlparse, urlunparse
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QListWidget,
    QLineEdit, QFileDialog, QCheckBox,
    QScrollArea, QFrame, QSizePolicy,
)
from PySide6.QtGui import QColor, QPainter, QPen, QPalette
from ui.widgets.continuous_border import OutlinedListWidget
from ui.tabs import shared_styles
from ui.tabs.online_source_rows import (
    LIST_HEADING, LIST_TOOLTIP, bind_to_choice, build_online_source_list, refresh_online_source_list, remove_source, selected_source,
)
from ui.tabs.shared_styles import (
    NoWheelSlider,
    add_aligned_row,
    create_inline_label,  # Added missing import
)
from PySide6.QtCore import Signal, Qt

from core.settings.settings_manager import SettingsManager
from core.logging.logger import get_logger
from core.sources.folder_paths import contains_folder, display_folder_path, without_folder
from ui.settings_outside_effects import with_outside_effect_note
from ui.settings_theme_runtime import get_active_settings_theme
from ui.styled_popup import StyledPopup
from ui.widgets.outlined_button import OutlinedButton

logger = get_logger(__name__)

CLEAR_WALLPAPER_CACHE_TIP = with_outside_effect_note("Delete the downloaded wallpaper feed images.")


def clear_wallpaper_cache_message(file_count: int) -> str:
    """The Clear Cache button's question (the shared outside-effect sentence closes it). The feed cards' own cache is
    cleared on the Widgets' Defaults page."""
    return with_outside_effect_note(
        f"This will delete {file_count} cached wallpaper feed images.<br><br>"
        "New images are downloaded on the next refresh.",
        separator="<br><br>",
    ) + "<br><br>Continue?"


def autocorrect_feed_url(url: str) -> str:
    """Best-effort autocorrect for common RSS/JSON URL mistakes.

    - Adds missing ``http://`` / ``https://``
    - Normalizes obviously broken hosts such as ``.reddit.com``
      to ``www.reddit.com``
    - Leaves the rest of the URL intact; the wallpaper-feed coordinator
      (``sources.rss.coordinator``) resolves site addresses to their feeds.
    """
    text = (url or "").strip()
    if not text:
        return text

    if not text.startswith(("http://", "https://")):
        # Default to https for safety; backend can still decide
        # whether to switch to JSON endpoints, etc.
        text = "https://" + text.lstrip("/")

    try:
        parsed = urlparse(text)
        scheme = parsed.scheme or "https"
        netloc = parsed.netloc
        path = parsed.path or "/"
        query = parsed.query

        # Handle inputs like "reddit.com/..." where host ended up
        # in the path instead of netloc.
        if not netloc and path:
            parts = path.lstrip("/").split("/", 1)
            candidate_host = parts[0]
            rest = "/" + parts[1] if len(parts) > 1 else "/"
            if "." in candidate_host:
                netloc = candidate_host
                path = rest or "/"

        host = (netloc or "").lower()
        # Fix obviously broken reddit hosts like ".reddit.com".
        if host in (".reddit.com", "reddit.com") or host.endswith(".reddit.com") and host.startswith("."):
            netloc = "www.reddit.com"

        rebuilt = urlunparse((scheme, netloc, path, "", query, ""))
        return rebuilt
    except Exception as e:
        logger.debug("[MISC] Exception suppressed: %s", e)
        return text


class _RatioNotchBar(QWidget):
    _H_MARGIN = 14

    def __init__(self, notch_count: int = 5, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._notch_count = max(0, notch_count)
        self.setFixedHeight(10)
        policy = QSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setSizePolicy(policy)

    def set_notch_count(self, count: int) -> None:
        count = max(0, count)
        if count == self._notch_count:
            return
        self._notch_count = count
        self.update()

    def paintEvent(self, event) -> None:  # type: ignore[override]
        if self._notch_count <= 1:
            return
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, False)
        if self.isEnabled():
            color = self.palette().color(QPalette.ColorGroup.Disabled, QPalette.ColorRole.Text)
        else:
            color = QColor(*get_active_settings_theme().derived_color("sources.ratio.off_border").as_tuple())
        pen = QPen(color)
        pen.setWidth(2)
        painter.setPen(pen)
        total_width = max(1, self.width() - 1)
        span = self._notch_count - 1
        usable = max(0, total_width - 2 * self._H_MARGIN)
        height = self.height()
        for i in range(self._notch_count):
            if span <= 0:
                x = self._H_MARGIN
            else:
                x = self._H_MARGIN + round((i / span) * usable)
            painter.drawLine(x, 0, x, height)
        painter.end()


class SourcesTab(QWidget):
    """Sources configuration tab."""
    # Signals
    sources_changed = Signal()

    def __init__(self, settings: SettingsManager, parent: Optional[QWidget] = None):
        """
        Initialize sources tab.

        Args:
            settings: Settings manager
            parent: Parent widget
        """
        super().__init__(parent)

        self._settings = settings
        self._suppress_source_change_signals = False
        self._setup_ui()
        self._load_sources()

        logger.debug("SourcesTab created")

    def load_from_settings(self) -> None:
        """Reload all UI controls from settings manager (called after preset change)."""
        self._load_sources()
        logger.debug("[SOURCES_TAB] Reloaded from settings")

    def _set_source_bucket(self, bucket: str, checked: bool) -> None:
        key = "sources:" + bucket
        previous = self._settings.get("ui.basic_bucket_path")
        if checked or previous == key:
            self._settings.set("ui.basic_bucket_path", key if checked else "", emit_change=False)

    def retire_bucket_context(self) -> None:
        shared_styles.collapse_settings_bucket_tree(self)
        if str(self._settings.get("ui.basic_bucket_path") or "").startswith("sources:"):
            self._settings.set("ui.basic_bucket_path", "", emit_change=False)

    def _setup_ui(self) -> None:
        """Setup tab UI."""
        # Use a scroll area so this tab behaves consistently with the other
        # tabs when the settings dialog is resized to smaller heights.
        scroll = QScrollArea(self)
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        scroll.setFrameShape(QScrollArea.NoFrame)
        shared_styles.apply_scroll_area_style(scroll, "SLIDER_STYLE")

        content = QWidget()
        layout = QVBoxLayout(content)
        layout.setContentsMargins(24, 24, 24, 24)
        layout.setSpacing(12)

        # Title
        title = QLabel("Image Sources")
        shared_styles.apply_shared_label_style(title, "PAGE_TITLE_STYLE")
        layout.addWidget(title)

        # Folders and Online Wallpaper Feeds: one accordion of buckets, closed by
        # default like every Settings bucket; titles carry the counts.
        self.folders_toggle, _folder_body, folder_layout = shared_styles.build_bucket_toggle(
            layout, "Folders",
            expanded=self._settings.get("ui.basic_bucket_path") == "sources:folders",
            on_toggle=lambda checked: self._set_source_bucket("folders", checked),
        )
        folder_layout.setSpacing(12)

        # Folder list
        self.folder_list = OutlinedListWidget()
        self.folder_list.setMinimumHeight(150)
        shared_styles.apply_settings_list_style(self.folder_list)
        folder_layout.addWidget(self.folder_list)

        # Folder buttons
        folder_buttons = QHBoxLayout()
        self.add_folder_btn = OutlinedButton("Add Folder...", role="source")
        self.add_folder_btn.clicked.connect(self._add_folder)
        self.remove_folder_btn = OutlinedButton("Remove Selected", role="source")
        self.remove_folder_btn.clicked.connect(self._remove_folder)
        folder_buttons.addWidget(self.add_folder_btn)
        folder_buttons.addWidget(self.remove_folder_btn)
        folder_buttons.addStretch()
        folder_layout.addLayout(folder_buttons)

        self.feeds_toggle, _feeds_body, rss_layout = shared_styles.build_bucket_toggle(
            layout, "Online Wallpaper Feeds",
            expanded=self._settings.get("ui.basic_bucket_path") == "sources:feeds",
            on_toggle=lambda checked: self._set_source_bucket("feeds", checked),
        )
        rss_layout.setSpacing(12)

        custom_feed_hint = (
            "RSS, Atom and JSON feeds, or JSON image listings. Only images at "
            "least as large as your displays are kept; smaller ones are skipped "
            "automatically."
        )
        self.custom_feeds_label = QLabel(LIST_HEADING)
        self.custom_feeds_label.setToolTip(LIST_TOOLTIP)
        shared_styles.bind_shared_styles(
            self.custom_feeds_label,
            "INFO_LABEL_STYLE",
            base_style="padding: 5px 0px;",
        )
        self.just_make_it_work_btn = OutlinedButton("Just Make It Work", role="source")
        self.just_make_it_work_btn.setToolTip(
            "Tick the wallpaper pools you like: nature, gaming, anime, space and more. Your own feeds, your folders and "
            "the images already downloaded are kept."
        )
        self.just_make_it_work_btn.clicked.connect(self._on_just_make_it_work_clicked)
        heading = QHBoxLayout()
        heading.setContentsMargins(0, 0, shared_styles.FIELD_SHADOW_ROOM, 0)
        heading.addWidget(self.custom_feeds_label)
        heading.addStretch()
        heading.addWidget(self.just_make_it_work_btn)
        rss_layout.addLayout(heading)

        # Online sources in one order: pools and custom feeds, each with its share and its status mark.
        # Built and filled by the owner Guided Setup shares; eight rows without a scrollbar, addresses elide in the row.
        self.rss_list = build_online_source_list(276, self._settings)
        self.rss_list.orderChanged.connect(lambda _keys: self._emit_sources_changed())
        rss_layout.addWidget(self.rss_list)

        list_buttons = QHBoxLayout()
        self.source_up_btn = OutlinedButton("Move Up", role="source")
        self.source_up_btn.setToolTip("Use the chosen source more.")
        self.source_up_btn.clicked.connect(lambda: self.rss_list.move_selected(-1))
        self.source_down_btn = OutlinedButton("Move Down", role="source")
        self.source_down_btn.setToolTip("Use the chosen source less.")
        self.source_down_btn.clicked.connect(lambda: self.rss_list.move_selected(1))
        self.remove_rss_btn = OutlinedButton("Remove Selected", role="source")
        self.remove_rss_btn.setToolTip("Take the chosen pool or feed off the list. A pool can be ticked again under Just Make It Work.")
        self.remove_rss_btn.clicked.connect(self._remove_rss)
        self.remove_all_rss_btn = OutlinedButton("Remove All Feeds", role="source")
        self.remove_all_rss_btn.setToolTip("Remove every feed you added yourself. The pools stay.")
        self.remove_all_rss_btn.clicked.connect(self._remove_all_rss)
        self.clear_rss_cache_btn = OutlinedButton("Clear Cache", role="source")
        self.clear_rss_cache_btn.setToolTip(CLEAR_WALLPAPER_CACHE_TIP)
        self.clear_rss_cache_btn.clicked.connect(self._on_clear_rss_cache_clicked)
        bind_to_choice(self.rss_list, self.source_up_btn, self.source_down_btn, self.remove_rss_btn)
        for button in (self.source_up_btn, self.source_down_btn, self.remove_rss_btn, self.remove_all_rss_btn):
            list_buttons.addWidget(button)
        list_buttons.addStretch()
        list_buttons.addWidget(self.clear_rss_cache_btn)
        list_buttons.setContentsMargins(0, 0, shared_styles.FIELD_SHADOW_ROOM, 0)
        rss_layout.addLayout(list_buttons)

        # RSS input
        rss_input = QHBoxLayout()
        rss_input.setContentsMargins(0, 8, 0, 0)
        self.rss_input = QLineEdit()
        self.rss_input.setObjectName("rssFeedInput")
        self.rss_input.setPlaceholderText("Feed or image-listing URL…")
        self.rss_input.setAccessibleName("Feed or Image-Listing Address")
        self.rss_input.setToolTip(custom_feed_hint)
        shared_styles.bind_shared_styles(
            self.rss_input, "RSS_INPUT_STYLE", base_style=""
        )
        self.add_rss_btn = OutlinedButton("Add Feed", role="source")
        self.add_rss_btn.clicked.connect(self._add_rss)
        rss_input.addWidget(self.rss_input)
        rss_input.addWidget(self.add_rss_btn)
        rss_input.setContentsMargins(0, 0, shared_styles.FIELD_SHADOW_ROOM, 0)
        rss_layout.addLayout(rss_input)

        # RSS save to disk option
        self.rss_save_to_disk = QCheckBox("Save All RSS Images To Disk")
        self.rss_save_to_disk.setProperty("circleIndicator", True)
        shared_styles.bind_shared_styles(
            self.rss_save_to_disk,
            "CIRCLE_CHECKBOX_STYLE",
            base_style="",
        )
        self.rss_save_to_disk.setToolTip(
            "Hope you have space! Every wallpaper feed image that is kept is also copied "
            "to a folder of your choosing, and nothing is ever deleted from it."
        )
        self.rss_save_to_disk.stateChanged.connect(self._on_rss_save_toggled)
        rss_layout.addWidget(self.rss_save_to_disk)

        # RSS save directory (hidden by default)
        save_dir_row, self.rss_save_dir_label = add_aligned_row(
            rss_layout,
            "Save Directory:",
        )
        self.rss_save_dir_input = QLineEdit()
        self.rss_save_dir_input.setReadOnly(True)
        self.rss_save_dir_input.setPlaceholderText("No directory selected...")
        self.rss_save_dir_btn = OutlinedButton("Browse...", role="standard")
        self.rss_save_dir_btn.clicked.connect(self._browse_rss_save_dir)
        save_dir_row.addWidget(self.rss_save_dir_input)
        save_dir_row.addWidget(self.rss_save_dir_btn)

        # Hide save directory controls initially
        self.rss_save_dir_label.setVisible(False)
        self.rss_save_dir_input.setVisible(False)
        self.rss_save_dir_btn.setVisible(False)

        # Usage ratio, below both sources: interactable only when both exist.
        ratio_row, self.ratio_label = add_aligned_row(
            layout,
            "Usage Ratio:",
        )
        self.ratio_label.setContentsMargins(0, 16, 0, 0)

        self.ratio_frame = QFrame()
        self.ratio_frame.setObjectName("ratioFrame")
        self.ratio_frame.setProperty("settingsPanel", True)
        shared_styles.bind_shared_styles(
            self.ratio_frame,
            "SOURCE_RATIO_ACTIVE_STYLE",
            base_style="",
        )
        frame_layout = QHBoxLayout(self.ratio_frame)
        frame_layout.setContentsMargins(0, 0, 0, 0)
        frame_layout.setSpacing(12)

        self.local_ratio_label = create_inline_label("70% Local")
        self.local_ratio_label.setMinimumWidth(100)
        self.local_ratio_label.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        frame_layout.addWidget(self.local_ratio_label)

        slider_column = QVBoxLayout()
        slider_column.setContentsMargins(0, 3, 0, 0)
        slider_column.setSpacing(2)

        self.ratio_slider = NoWheelSlider(Qt.Orientation.Horizontal)
        self.ratio_slider.setRange(0, 100)
        self.ratio_slider.setObjectName("presetModeSlider")
        self.ratio_slider.setToolTip("Drag to adjust the balance between local folders and wallpaper feeds")
        self.ratio_slider.valueChanged.connect(self._on_ratio_slider_changed)
        self.ratio_slider.valueCommitted.connect(self._save_ratio)
        slider_column.addWidget(self.ratio_slider)

        self._ratio_notch_bar = _RatioNotchBar(5)
        slider_column.addWidget(self._ratio_notch_bar)
        frame_layout.addLayout(slider_column, 1)

        self.rss_ratio_label = create_inline_label("40% Feeds")
        self.rss_ratio_label.setMinimumWidth(100)
        self.rss_ratio_label.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        frame_layout.addWidget(self.rss_ratio_label)

        ratio_row.addWidget(self.ratio_frame, 1)
        self.ratio_reason = QLabel("Needs both folders and online feeds.")
        shared_styles.apply_shared_label_style(self.ratio_reason, "INFO_LABEL_STYLE")
        shared_styles.add_row_note(layout, self.ratio_reason)

        layout.addStretch()

        scroll.setWidget(content)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(scroll)

    def _load_sources(self) -> None:
        """Load sources from settings."""
        # Load folders using dot notation
        folders = self._settings.get('sources.folders')
        self.folder_list.clear()
        for folder in folders:
            self.folder_list.addItem(display_folder_path(folder))

        # The online rows (pools and custom feeds) are rebuilt by _update_ratio_control_state below.
        rss_feeds = self._settings.get('sources.rss_feeds')

        # Load and display usage ratio
        local_ratio = self._settings.get('sources.local_ratio')
        try:
            local_ratio = int(local_ratio)
        except (ValueError, TypeError):
            local_ratio = 70
        local_ratio = max(0, min(100, local_ratio))

        # Block signals to prevent save loops during load
        self.ratio_slider.blockSignals(True)
        self.ratio_slider.setValue(local_ratio)
        self.ratio_slider.blockSignals(False)

        # Update display labels
        self.local_ratio_label.setText(f"{local_ratio}% Local")
        self.rss_ratio_label.setText(f"{100 - local_ratio}% Feeds")

        # Update ratio control visibility/enabled state
        self._update_ratio_control_state()

        # Load RSS save-to-disk settings with boolean normalization
        rss_save_enabled = self._settings.get_bool('sources.rss_save_to_disk')

        block = self.rss_save_to_disk.blockSignals(True)
        self.rss_save_to_disk.setChecked(rss_save_enabled)
        self.rss_save_to_disk.blockSignals(block)

        rss_save_dir = self._settings.get('sources.rss_save_directory')
        if rss_save_dir:
            self.rss_save_dir_input.setText(rss_save_dir)

        # Show/hide save directory controls based on checkbox
        self.rss_save_dir_label.setVisible(rss_save_enabled)
        self.rss_save_dir_input.setVisible(rss_save_enabled)
        self.rss_save_dir_btn.setVisible(rss_save_enabled)

        logger.debug(f"Loaded {len(folders)} folders and {len(rss_feeds)} RSS feeds")

    def _emit_sources_changed(self) -> None:
        if self._suppress_source_change_signals:
            return
        self.sources_changed.emit()

    def _load_settings(self) -> None:
        self._load_sources()

    def _add_folder(self) -> None:
        """Add folder source."""
        folder = QFileDialog.getExistingDirectory(
            self,
            "Select Image Folder",
            str(Path.home())
        )

        if folder:
            # Get current folders using dot notation
            folders = list(self._settings.get('sources.folders') or [])

            if not contains_folder(folders, folder):
                folder = display_folder_path(folder)
                folders.append(folder)
                self._settings.set('sources.folders', folders)
                self._settings.save()
                self.folder_list.addItem(folder)
                self._update_ratio_control_state()
                self._emit_sources_changed()
                logger.info(f"Added folder source: {folder}")
            else:
                StyledPopup.show_info(self, "Duplicate", "This folder is already added.")

    def _remove_folder(self) -> None:
        """Remove selected folder source.

        Robust against settings returning None, non-list types, or the
        folder text being desynchronised from the persisted list.
        """
        current_item = self.folder_list.currentItem()
        if not current_item:
            return

        folder = current_item.text()
        row = self.folder_list.currentRow()

        try:
            folders = self._settings.get('sources.folders')
            if not isinstance(folders, list):
                folders = list(folders) if folders else []

            folders = without_folder(folders, folder)
            self._settings.set('sources.folders', folders)
            self._settings.save()
        except Exception as e:
            logger.warning(f"Failed to update settings while removing folder: {e}")

        # Always remove from UI regardless of settings state
        self.folder_list.takeItem(row)
        self._update_ratio_control_state()
        self._emit_sources_changed()
        logger.info(f"Removed folder source: {folder}")

    def _add_rss(self) -> None:
        """Add RSS feed source."""
        raw_url = self.rss_input.text().strip()

        if not raw_url:
            return

        url = raw_url

        if not url.startswith(("http://", "https://")):
            # Use the same themed confirmation surface as the rest of Settings.
            if not StyledPopup.question(
                self,
                "Invalid Feed URL",
                "That doesn't look like a feed URL - Try Autocorrect?",
                yes_text="Try Autocorrect",
                no_text="Fuck This (No)",
                default_to_yes=True,
            ):
                return

            url = self._autocorrect_feed_url(raw_url).strip()
            if not url or not url.startswith(("http://", "https://")):
                StyledPopup.show_warning(
                    self,
                    "Invalid URL",
                    "Could not autocorrect feed URL. Please enter a full "
                    "http:// or https:// address.",
                )
                return

        # Get current RSS feeds using dot notation
        rss_feeds = list(self._settings.get('sources.rss_feeds') or [])

        if url not in rss_feeds:
            rss_feeds.append(url)
            self._settings.set('sources.rss_feeds', rss_feeds)
            self._settings.save()
            self.rss_input.clear()
            self._update_ratio_control_state()
            self._emit_sources_changed()
            logger.info(f"Added RSS feed: {url}")
        else:
            StyledPopup.show_info(self, "Duplicate", "This feed is already added.")

    def _remove_rss(self) -> None:
        """Take the chosen pool or custom feed off the list; the rows are then rebuilt from what is stored."""
        chosen = selected_source(self.rss_list)
        if chosen is None:
            return
        remove_source(self._settings, *chosen)
        self._update_ratio_control_state()
        self._emit_sources_changed()
        logger.info("Removed online wallpaper source (%s)", chosen[0])

    def _remove_all_rss(self) -> None:
        """Remove all custom RSS feed sources (Just Make It Work pools stay with the pool chooser)."""
        count = len(self._settings.get('sources.rss_feeds') or ())
        if count == 0:
            return

        # Confirm with user using styled popup
        confirmed = StyledPopup.question(
            self,
            "Remove All Feeds",
            f"Remove all {count} wallpaper feeds?",
            yes_text="Yes",
            no_text="No",
            default_to_yes=False
        )

        if confirmed:
            self._settings.set('sources.rss_feeds', [])
            self._settings.save()
            self._update_ratio_control_state()
            self._emit_sources_changed()
            logger.info("Removed all RSS feeds")

    def _on_rss_save_toggled(self, state: int) -> None:
        """Handle RSS save-to-disk checkbox toggle."""
        enabled = state == 2  # Qt.CheckState.Checked

        # Show/hide directory controls
        self.rss_save_dir_label.setVisible(enabled)
        self.rss_save_dir_input.setVisible(enabled)
        self.rss_save_dir_btn.setVisible(enabled)

        # If enabling and no directory set, prompt for one
        if enabled and not self.rss_save_dir_input.text():
            self._browse_rss_save_dir()

        # Save setting
        self._settings.set('sources.rss_save_to_disk', enabled)
        self._settings.save()
        self._emit_sources_changed()
        logger.info(f"RSS save-to-disk {'enabled' if enabled else 'disabled'}")

    def _browse_rss_save_dir(self) -> None:
        """Browse for RSS save directory."""
        directory = QFileDialog.getExistingDirectory(
            self,
            "Select Feed Image Save Directory",
            self.rss_save_dir_input.text() or str(Path.home())
        )

        if directory:
            self.rss_save_dir_input.setText(directory)
            self._settings.set('sources.rss_save_directory', directory)
            self._settings.save()
            self._emit_sources_changed()
            logger.info(f"RSS save directory set to: {directory}")

    def _autocorrect_feed_url(self, url: str) -> str:
        return autocorrect_feed_url(url)

    def _on_clear_rss_cache_clicked(self) -> None:
        """Clear downloaded RSS/JSON images from the shared cache.

        Shows a confirmation dialog before deleting to prevent accidental data loss.
        """
        # Count files before asking
        from core.settings.storage_paths import get_rss_cache_dir
        cache_dir = get_rss_cache_dir()
        file_count = 0
        try:
            if cache_dir.exists() and cache_dir.is_dir():
                file_count = sum(1 for f in cache_dir.glob('*') if f.is_file())
        except Exception as e:
            logger.debug("[MISC] Exception suppressed: %s", e)

        if file_count == 0:
            StyledPopup.show_info(
                self,
                "Cache Empty",
                "The wallpaper feed image cache is already empty.",
            )
            return

        # Confirm before deleting using the central themed popup.
        if not StyledPopup.question(
            self,
            "Clear Wallpaper Cache",
            clear_wallpaper_cache_message(file_count),
            yes_text="Yes",
            no_text="No",
            default_to_yes=False,
        ):
            return

        removed = self._clear_rss_cache()
        logger.info(f"RSS cache cleared via SourcesTab button: {removed} files removed")

        StyledPopup.show_success(
            self,
            "Cache Cleared",
            f"Successfully removed {removed} cached images.",
        )

    def _on_just_make_it_work_clicked(self) -> None:
        """The shared staged selector preserves separately authored feed URLs."""
        from ui.wallpaper_pool_popup import choose_wallpaper_pools
        if not choose_wallpaper_pools(self, self._settings):
            return
        self._update_ratio_control_state()
        self._emit_sources_changed()
        logger.info("[WALLPAPER_POOLS] Updated pool selection; custom feeds and cache preserved")

    def _clear_rss_cache(self) -> int:
        """Delete all files from the shared RSS cache directory.

        Uses the wallpaper pool's cache location so cached images can be
        cleared instantly from the settings UI; the pool index prunes the
        missing files on its next load.
        Skips files locked by other processes (e.g. active RSS downloads).
        """
        from core.settings.storage_paths import get_rss_cache_dir
        cache_dir = get_rss_cache_dir()
        removed = 0
        skipped = 0
        try:
            if not cache_dir.exists() or not cache_dir.is_dir():
                return 0
            for f in cache_dir.glob('*'):
                try:
                    if f.is_file():
                        f.unlink()
                        removed += 1
                except PermissionError:
                    skipped += 1
                except Exception as e:
                    logger.debug(f"Failed to remove RSS cache file {f}: {e}")
                    skipped += 1
            if skipped:
                logger.debug(f"RSS cache clear: removed {removed}, skipped {skipped} locked files")
        except Exception as e:
            logger.error(f"RSS cache clear failed: {e}")
        return removed

    def _update_ratio_control_state(self) -> None:
        """Update ratio control enabled state based on source availability."""
        folders = self._settings.get('sources.folders')
        from sources.rss.pools import online_source_count
        count = online_source_count(self._settings)
        # The tab's one refresh edge (load and every source change): rows and their stored status, no fetch.
        refresh_online_source_list(self.rss_list, self._settings)
        has_folders = len(folders) > 0
        has_rss = count > 0
        both_available = has_folders and has_rss

        self.ratio_slider.setEnabled(both_available)
        self._ratio_notch_bar.setEnabled(both_available)
        self.ratio_reason.setVisible(not both_available)

        # Update styling to indicate disabled state
        if both_available:
            shared_styles.bind_shared_styles(
                self.ratio_frame, "SOURCE_RATIO_ACTIVE_STYLE", base_style=""
            )
            shared_styles.apply_shared_label_style(
                self.ratio_label, "SECTION_HEADING_STYLE"
            )
        else:
            shared_styles.bind_shared_styles(
                self.ratio_frame, "SOURCE_RATIO_DISABLED_STYLE", base_style=""
            )
            shared_styles.apply_shared_label_style(
                self.ratio_label, "SECTION_HEADING_STYLE_DISABLED"
            )
        for figure in (self.local_ratio_label, self.rss_ratio_label):
            figure.setEnabled(both_available)
            shared_styles.apply_shared_label_style(
                figure, "SOURCE_RATIO_FIGURE_STYLE" if both_available else "SOURCE_RATIO_OFF_FIGURE_STYLE")
        # Closed buckets still say what is configured (same wording as Guided Setup).
        self.folders_toggle.setText(f"Folders  ·  {len(folders)}" if has_folders else "Folders")
        self.feeds_toggle.setText(
            f"Online Wallpaper Feeds  ·  {count} ON" if has_rss else "Online Wallpaper Feeds"
        )

    def _on_ratio_slider_changed(self, value: int) -> None:
        """Update ratio labels live; persistence commits on slider release."""
        self.local_ratio_label.setText(f"{value}% Local")
        self.rss_ratio_label.setText(f"{100 - value}% Feeds")

    def _save_ratio(self, local_ratio: int) -> None:
        """Save the local ratio setting."""
        current = self._settings.get('sources.local_ratio')
        try:
            current = int(current)
        except (TypeError, ValueError):
            current = None
        if current == int(local_ratio):
            return
        self._settings.set('sources.local_ratio', local_ratio)
        self._settings.save()
        logger.info(f"Usage ratio saved: {local_ratio}% local, {100 - local_ratio}% RSS")
        self._emit_sources_changed()

