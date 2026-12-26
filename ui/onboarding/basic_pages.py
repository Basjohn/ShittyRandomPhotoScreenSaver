"""Welcome, sources, display selection and interaction: cheap Settings-only UI."""
from PySide6.QtCore import QRectF, QSignalBlocker, QSize, Signal, Qt
from PySide6.QtGui import QColor, QGuiApplication, QPainter, QPen
from PySide6.QtWidgets import (
    QButtonGroup, QCheckBox, QFileDialog, QHBoxLayout, QListWidget, QPushButton,
    QSizePolicy, QVBoxLayout, QWidget,
)

from ui.widgets.continuous_border import OutlinedListWidget
from core.product import current_product, effective_interaction_mode
from core.screen_labels import screen_labels
from core.settings.surface_borders import (
    BORDERED, BORDERLESS, THEME_BORDERS, WIDGETS_BORDERS_KEY, widgets_border_choice,
)
from core.sources.folder_paths import contains_folder, display_folder_path, without_folder
from core.sources.readiness import has_image_sources
from sources.rss.pools import read_pool_selection, write_pool_selection, WallpaperPoolSelection, online_source_count
from ui.onboarding.common import Page, ImagePanel, action, asset_path, checkbox, text_label, font_with_point_delta
from ui.tabs.online_source_rows import (
    LIST_HEADING, LIST_TOOLTIP, NAME_ROLE, bind_to_choice, build_online_source_list, refresh_online_source_list, remove_source,
    selected_source,
)
from core.settings.settings_manager import SettingsManager
from ui.settings_theme_runtime import get_active_settings_theme
from ui.styled_popup import StyledPopup
from ui.tabs.display_tab import PICTURE_FITS
from ui.widgets.segmented_choice import SegmentedChoice


MC_INTERACTION_TOOLTIP = "Dashboard builds keep Interaction Mode always enabled."


class WelcomePage(Page):
    importCompleted = Signal()

    def __init__(self, settings, parent=None):
        super().__init__(settings, parent)
        row = QHBoxLayout()
        self.art = ImagePanel(asset_path("SRPSSWitch.png"))
        row.addWidget(self.art, 2)
        copy = QVBoxLayout()
        title = text_label("You're Inside A Wizard Harry!", heading=True)
        font = title.font(); font.setBold(True); font.setUnderline(True); title.setFont(font)
        copy.addStretch()
        copy.addWidget(title)
        copy.addWidget(text_label(
            "Your first time inside someone is special and confusing.\n"
            "The Wizard can help pick the right settings for you while you squirm inside without consent."
        ))
        importing = QHBoxLayout()
        self.import_button = action("Import Settings?", self.import_settings)
        self.import_button.setToolTip("Bring your settings from an SRPSS settings file. A successful import finishes Guided Setup.")
        importing.addWidget(self.import_button); importing.addStretch()
        copy.addSpacing(8)
        copy.addLayout(importing)
        copy.addStretch()
        row.addLayout(copy, 3)
        self.body.addLayout(row, 1)

    def import_settings(self):
        """Import is an explicit save; success finishes Guided Setup."""
        from ui.settings_import import run_settings_import
        if run_settings_import(self, _real_settings(self.settings)):
            self.importCompleted.emit()


def _real_settings(settings):
    """Import is an explicit save: it writes the store itself, never the draft."""
    return getattr(settings, "real", settings)


class SourcesPage(Page):
    readinessChanged = Signal()
    finishRequested = Signal()

    def __init__(self, settings, parent=None):
        super().__init__(settings, parent)
        from PySide6.QtWidgets import QLineEdit
        from ui.tabs import shared_styles
        from ui.tabs.shared_styles import build_bucket_toggle
        self.body.addWidget(text_label(
            "You put on your robe and wizard hat.\n"
            "Sources matter the most. Where do you want your wallpapers from?", heading=True
        ))
        folders = list(settings.get("sources.folders") or [])
        feeds_open = bool(online_source_count(settings)) and not folders
        shortcuts = QHBoxLayout()
        shortcuts.addWidget(action("Just Make It Work", self.make_it_work))
        shortcuts.addStretch()
        self.body.addLayout(shortcuts)
        self.folders_toggle, _, folder_layout = build_bucket_toggle(self.body, "Folders", expanded=not feeds_open, large=True)
        folder_layout.addWidget(text_label("Picture folders on this computer or your network."))
        self.folders = OutlinedListWidget()
        self.folders.setMinimumHeight(110)
        folder_layout.addWidget(self.folders)
        row = QHBoxLayout()
        row.addWidget(action("Add folder…", self.add_folder))
        row.addWidget(action("Remove selected", self.remove_folder))
        row.addStretch()
        folder_layout.addLayout(row)
        self.feeds_toggle, _, feed_layout = build_bucket_toggle(self.body, "Online Wallpaper Feeds", expanded=feeds_open, large=True)
        feed_layout.addWidget(text_label("Wallpapers downloaded from the internet. They need a working connection."))
        self.feeds_enabled = checkbox("Just Make It Work pools enabled")
        self.feeds_enabled.setToolTip("Enable the selected pools. Custom feeds below are independent and are never replaced by this switch.")
        self.feeds_enabled.toggled.connect(self.toggle_feeds)
        feed_layout.addWidget(self.feeds_enabled)
        heading = text_label(LIST_HEADING)
        heading.setToolTip(LIST_TOOLTIP)
        feed_layout.addWidget(heading)
        # The list Settings' Sources tab shows (one owner): pools and custom feeds in one order.
        self.feeds = build_online_source_list(212, self.settings)
        feed_layout.addWidget(self.feeds)
        moves = QHBoxLayout()
        moves.setContentsMargins(0, 4, 0, 8)
        moves.setSpacing(12)
        buttons = (action("Move Up", lambda: self.feeds.move_selected(-1)),
                   action("Move Down", lambda: self.feeds.move_selected(1)),
                   action("Remove Selected", self.remove_custom_feed))
        for button in buttons:
            moves.addWidget(button)
        bind_to_choice(self.feeds, *buttons)
        moves.addStretch()
        feed_layout.addLayout(moves)
        custom = QHBoxLayout()
        custom.setContentsMargins(0, 0, shared_styles.FIELD_SHADOW_ROOM, 0)
        custom.setSpacing(12)
        self.custom_feed = QLineEdit()
        self.custom_feed.setObjectName("rssFeedInput")
        self.custom_feed.setPlaceholderText("Add your own: paste a feed or site address…")
        self.custom_feed.setToolTip("An RSS/Atom feed, a Reddit subreddit address, or a site that publishes one.")
        shared_styles.bind_shared_styles(self.custom_feed, "RSS_INPUT_STYLE", base_style="")
        self.custom_feed.returnPressed.connect(self.add_custom_feed)
        custom.addWidget(self.custom_feed, 1)
        custom.addWidget(action("Add Feed", self.add_custom_feed))
        feed_layout.addLayout(custom)
        self.custom_message = text_label("")
        feed_layout.addWidget(self.custom_message)
        self.reason = text_label("")
        self.body.addWidget(self.reason)
        self.body.addStretch()
        self.refresh()

    def refresh(self):
        self.folders.clear()
        self.folders.addItems([display_folder_path(folder) for folder in self.settings.get("sources.folders") or []])
        with QSignalBlocker(self.feeds_enabled):
            self.feeds_enabled.setChecked(read_pool_selection(self.settings).enabled)
        # The draft's pools and custom feeds, read exactly as Settings' Sources tab reads the store.
        refresh_online_source_list(self.feeds, self.settings)
        folders = self.folders.count()
        self.folders_toggle.setText(f"Folders  ·  {folders}" if folders else "Folders")
        count = online_source_count(self.settings)
        self.feeds_toggle.setText(f"Online Wallpaper Feeds  ·  {count} ON" if count else "Online Wallpaper Feeds")
        ready = self.can_continue()
        self.reason.setText("Ready to continue." if ready else "Add a folder or turn on an online wallpaper feed to continue.")
        self.readinessChanged.emit()

    def can_continue(self):
        return has_image_sources(self.settings)

    def add_folder(self):
        folder = QFileDialog.getExistingDirectory(self, "Choose wallpaper folder")
        if folder:
            folders = list(self.settings.get("sources.folders") or [])
            if not contains_folder(folders, folder):
                self.settings.set("sources.folders", [*folders, display_folder_path(folder)])
            self.refresh()

    def remove_folder(self):
        selected = self.folders.currentItem()
        if selected:
            self.settings.set("sources.folders", without_folder(self.settings.get("sources.folders") or [], selected.text()))
            self.refresh()

    def toggle_feeds(self, enabled):
        current = read_pool_selection(self.settings)
        write_pool_selection(self.settings, WallpaperPoolSelection(bool(enabled), current.selected, current.discovery_order))
        self.refresh()

    def remove_custom_feed(self):
        """Take the chosen pool or custom feed off the list, as in Settings."""
        chosen = selected_source(self.feeds)
        if chosen is None:
            return
        name = self.feeds.currentItem().data(NAME_ROLE)
        remove_source(self.settings, *chosen)
        self.custom_message.setText(f"Removed {name}")
        self.refresh()

    def add_custom_feed(self):
        raw = self.custom_feed.text().strip()
        if not raw:
            return
        from ui.tabs.sources_tab import autocorrect_feed_url
        url = raw if raw.startswith(("http://", "https://")) else autocorrect_feed_url(raw).strip()
        if not url.startswith(("http://", "https://")) or "." not in url.split("//", 1)[-1]:
            self.custom_message.setText("That doesn't look like a web address. Paste a full feed or site address.")
            return
        feeds = list(self.settings.get("sources.rss_feeds") or [])
        if url not in feeds:
            self.settings.set("sources.rss_feeds", [*feeds, url])
        self.custom_feed.clear()
        self.custom_message.setText(f"Added {url}" + ("" if url == raw else " (corrected from what you typed)."))
        self.refresh()

    def make_it_work(self):
        from ui.wallpaper_pool_popup import choose_wallpaper_pools
        if not choose_wallpaper_pools(self, self.settings):
            return
        self.refresh()
        if not self.can_continue():
            return
        popup = StyledPopup(self, "Guided Setup", "You're Lazy And So Am I! Skip The Rest?",
                            buttons=[("No, I Can Do It!", "continue"), ("Skip", "skip")], default_button_index=0)
        popup.exec()
        if popup.result_value == "skip":
            self.finishRequested.emit()


class DisplayDiagram(QWidget):
    """The Windows display arrangement; click a display to switch it on or off."""

    displayClicked = Signal(int)  # 1-based display number

    def __init__(self, screens, parent=None):
        super().__init__(parent)
        self.screens = screens
        self.active = set()
        self._hover = 0
        self.setMinimumHeight(170)
        self.setMouseTracking(True)

    def set_active(self, numbers):
        self.active = set(numbers)
        self.update()

    def _rects(self):
        if not self.screens:
            return []
        bounds = QRectF(self.screens[0].geometry())
        for screen in self.screens[1:]:
            bounds = bounds.united(QRectF(screen.geometry()))
        scale = min((self.width()-24) / bounds.width(), (self.height()-24) / bounds.height())
        left = (self.width() - bounds.width() * scale) / 2
        top = (self.height() - bounds.height() * scale) / 2
        rects = []
        for screen in self.screens:
            g = screen.geometry()
            rects.append(QRectF(left+(g.x()-bounds.x())*scale, top+(g.y()-bounds.y())*scale,
                                g.width()*scale, g.height()*scale).adjusted(3, 3, -3, -3))
        return rects

    def _hit(self, point):
        for number, rect in enumerate(self._rects(), 1):
            if rect.contains(point):
                return number
        return 0

    def paintEvent(self, event):
        if not self.screens:
            return
        theme = get_active_settings_theme()
        def color(token, alpha=None):
            value = QColor(*theme.color(token).as_tuple())
            if alpha is not None:
                value.setAlpha(alpha)
            return value
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        font = font_with_point_delta(self, 4); font.setBold(True)
        painter.setFont(font)
        for number, rect in enumerate(self._rects(), 1):
            on = number in self.active
            hovered = number == self._hover
            fill = color("control.list.selected_accent", 150 if hovered else 120) if on else color("control.button.hover_surface" if hovered else "control.button.surface", 110)
            border = color("control.list.selected_accent") if on else color("control.button.border", 225 if hovered else 165)
            painter.setBrush(fill)
            painter.setPen(QPen(border, 3.0 if on else 2.0))
            painter.drawRoundedRect(rect, 6, 6)
            painter.setPen(color("panel.group.text"))
            painter.drawText(rect, Qt.AlignmentFlag.AlignCenter, str(number) + ("" if on else "\nOFF"))

    def mouseMoveEvent(self, event):
        hover = self._hit(event.position())
        if hover != self._hover:
            self._hover = hover
            self.setCursor(Qt.CursorShape.PointingHandCursor if hover else Qt.CursorShape.ArrowCursor)
            self.setToolTip(f"Display {hover}: click to switch it on or off" if hover else "")
            self.update()
        super().mouseMoveEvent(event)

    def leaveEvent(self, event):
        self._hover = 0
        self.update()
        super().leaveEvent(event)

    def mousePressEvent(self, event):
        number = self._hit(event.position()) if event.button() == Qt.MouseButton.LeftButton else 0
        if number:
            self.displayClicked.emit(number)
            event.accept()
            return
        super().mousePressEvent(event)


class DisplaysPage(Page):
    """Which displays the saver uses, and how pictures look on them."""

    readinessChanged = Signal()

    def __init__(self, settings, parent=None):
        super().__init__(settings, parent)
        self.body.addWidget(text_label("Where should the screensaver appear?", heading=True))
        self.body.addWidget(text_label("Click a display to switch it on or off. The diagram follows their arrangement in Windows."))
        self.screens = QGuiApplication.screens()
        self.diagram = DisplayDiagram(self.screens)
        self.diagram.displayClicked.connect(self.toggle_display)
        self.body.addWidget(self.diagram)
        self.all = checkbox("All displays, including displays connected later")
        columns = QHBoxLayout(); columns.setSpacing(40)          # which displays, and beside it what they show
        which, pictures = QVBoxLayout(), QVBoxLayout()
        for column in (which, pictures):
            column.setSpacing(12)                # both columns fit the window's smallest size
            columns.addLayout(column, 1)
        self.body.addLayout(columns)
        which.addWidget(self.all)
        self.checks = []
        from core.windows.monitor_resolution import describe_screen_resolution

        for index, screen in enumerate(self.screens, 1):
            # The resolution Windows shows (device pixels) and its scale.
            check = checkbox(f"{index} · {screen_labels(screen).name} · {describe_screen_resolution(screen)}")
            check.toggled.connect(self.save_selection)
            which.addWidget(check)
            self.checks.append(check)
        self.all.toggled.connect(self.save_selection)
        self.reason = text_label("")
        which.addWidget(self.reason)
        which.addStretch()
        self._add_picture_choices(pictures)
        pictures.addStretch()
        self.body.addStretch()
        self.refresh()

    def _add_picture_choices(self, column):
        """How a picture fits, the same picture everywhere, and care for an OLED screen: the Display and Accessibility
        pages' own settings, one row each."""
        column.addWidget(text_label("How should your pictures look?", heading=True))
        self.fit = SegmentedChoice([(value, name) for value, name, _short, _sentence in PICTURE_FITS])
        self.fit.setAccessibleName("Picture Fit")
        self.fit.value_changed.connect(self._set_fit)
        self.fit_note = text_label("")
        column.addWidget(self.fit)
        column.addWidget(self.fit_note)
        self.same_picture = checkbox("Show the same picture on every display")
        self.same_picture.setToolTip("Off, each display shows a picture of its own.")
        self.same_picture.toggled.connect(self._set_same_picture)
        self.same_picture.setVisible(len(self.screens) > 1)
        column.addWidget(self.same_picture)
        self.oled = checkbox("Protect an OLED screen")
        self.oled.setToolTip("An OLED screen can keep a faint mark of what stands still on it for good.")
        self.oled.toggled.connect(self._set_oled)
        column.addWidget(self.oled)
        column.addWidget(text_label("Moves your widgets by a pixel now and then, so that nothing burns into the screen."))

    def _set_fit(self, value):
        self.settings.set("display.mode", value)
        self._show_picture_choices()

    def _set_same_picture(self, on):
        self.settings.set("display.same_image_all_monitors", on)

    def _set_oled(self, on):
        self.settings.set("accessibility.pixel_shift.enabled", on)

    def _show_picture_choices(self):
        self.fit.set_value(str(self.settings.get("display.mode")))
        self.fit_note.setText(next(sentence for value, _name, _short, sentence in PICTURE_FITS if value == self.fit.value()))
        for check, key in ((self.same_picture, "display.same_image_all_monitors"),
                           (self.oled, "accessibility.pixel_shift.enabled")):
            with QSignalBlocker(check):
                check.setChecked(SettingsManager.to_bool(self.settings.get(key)))
        self.same_picture.setEnabled(sum(check.isChecked() for check in self.checks) > 1)

    def refresh(self):
        from core.settings.display_selection import normalize_selection, resolve_monitor_numbers
        selected = normalize_selection(self.settings.get("display.show_on_monitors"))
        active = resolve_monitor_numbers(self.settings)
        with QSignalBlocker(self.all):
            self.all.setChecked(selected == "ALL")
        for index, check in enumerate(self.checks, 1):
            with QSignalBlocker(check):
                check.setChecked(index in active)
                check.setEnabled(selected != "ALL")
        self.diagram.set_active(i for i, check in enumerate(self.checks, 1) if check.isChecked())
        self._show_picture_choices()
        self.reason.setText("" if self.can_continue() else "Select at least one connected display to continue.")
        self.readinessChanged.emit()

    def toggle_display(self, number):
        """Diagram click: flip one display, leaving "All displays" when needed."""
        active = {i for i, check in enumerate(self.checks, 1) if check.isChecked()}
        active ^= {number}
        if not active:
            self.reason.setText("At least one display has to stay on.")
            return
        self.settings.set("display.show_on_monitors", sorted(active))
        self.refresh()

    def can_continue(self):
        return self.all.isChecked() or any(check.isChecked() for check in self.checks)

    def leave(self):
        # One selected display: every widget goes there (routing is only
        # committed when the selection is, never while it is being toggled).
        from ui.onboarding.state import route_widgets_to_single_display

        route_widgets_to_single_display(self.settings)
        return True

    def save_selection(self):
        selected = [i for i, check in enumerate(self.checks, 1) if check.isChecked()]
        if not self.all.isChecked() and not selected:
            self.refresh()
            return
        self.settings.set("display.show_on_monitors", "ALL" if self.all.isChecked() else selected)
        self.refresh()


class BorderlessStill(QWidget):
    """One real Media-card still (Guided Setup's border choice): the picture, painted with a continuous
    rounded outline that is the theme's accent when it is the selected one. Clicking it selects it."""

    clicked = Signal()
    RADIUS = 10.0

    def __init__(self, resource: str, parent=None):
        super().__init__(parent)
        from PySide6.QtGui import QPixmap
        self._source = QPixmap(str(asset_path(resource)))
        if self._source.isNull():
            raise FileNotFoundError(f"Guided Setup image missing or unreadable: {resource}")
        self._scaled = QPixmap()
        self._scaled_key = None
        self._selected = False
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        policy = QSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        policy.setHeightForWidth(True)
        self.setSizePolicy(policy)

    def set_selected(self, selected: bool) -> None:
        if selected != self._selected:
            self._selected = selected
            self.update()

    def enterEvent(self, event):
        super().enterEvent(event); self.update()

    def leaveEvent(self, event):
        super().leaveEvent(event); self.update()

    def hasHeightForWidth(self):
        return True

    def heightForWidth(self, width):
        return round(max(1, width) * self._source.height() / self._source.width())

    def sizeHint(self):
        return QSize(360, self.heightForWidth(360))

    def minimumSizeHint(self):
        return QSize(160, self.heightForWidth(160))

    def paintEvent(self, _event):
        from PySide6.QtGui import QPainterPath
        from ui.widgets.dpr_pixmap import scale_pixmap_for_dpr

        theme = get_active_settings_theme()
        pen_width = 3.0 if self._selected else 1.5
        rect = QRectF(self.rect()).adjusted(pen_width, pen_width, -pen_width, -pen_width)
        key = (round(rect.width()), round(rect.height()), self.devicePixelRatioF())
        if key != self._scaled_key:
            # Smooth, DPR-aware scale once per size change (never per paint).
            self._scaled_key = key
            self._scaled = scale_pixmap_for_dpr(self._source, rect.width(), rect.height(), key[2])
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        clip = QPainterPath()
        clip.addRoundedRect(rect, self.RADIUS, self.RADIUS)
        painter.save()
        painter.setClipPath(clip)
        painter.setOpacity(1.0 if self._selected or self.underMouse() else 0.62)
        painter.drawPixmap(rect.toRect(), self._scaled)
        painter.restore()
        token = "control.list.selected_accent" if self._selected else "panel.border"
        painter.setPen(QPen(QColor(*theme.color(token).as_tuple()), pen_width))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawRoundedRect(rect, self.RADIUS, self.RADIUS)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit()
            event.accept()
            return
        super().mousePressEvent(event)


BORDERLESS_STILLS = (
    # (border choice, still resource, choice label, tooltip)
    (BORDERED, "onboarding/borderless_off.png", "Keep Borders",
     "Widget cards show their outlines, whatever the theme says. The Themes page has the same choice."),
    (BORDERLESS, "onboarding/borderless_on.png", "Go Borderless",
     "Hides every widget border: card, header, Media and Steam outlines, whatever the theme says. The Themes page has "
     "the same choice, and your Card Border Width and colours are kept."),
)
THEME_DECIDES = (THEME_BORDERS, "Let My Theme Decide",
                 "Widget cards show or hide their outlines as each theme was made. The Themes page has the same choice.")


class InteractionPage(Page):
    def __init__(self, settings, parent=None):
        super().__init__(settings, parent)
        self.body.addWidget(text_label("Interaction", heading=True))
        self.group = QButtonGroup(self)
        self.group.setExclusive(True)
        ways = QHBoxLayout()          # in the two columns of the border choices below
        ways.setSpacing(20)
        self.body.addLayout(ways)
        for enabled, title, detail in (
            (False, "Typical Screensaver", "Hold Ctrl when you want to interact."),
            (True, "Keep interaction on", "Use widgets without holding Ctrl."),
        ):
            choice = checkbox(f"{title}\n{detail}")
            choice.setMinimumHeight(64)
            choice.toggled.connect(lambda checked, value=enabled: checked and self.settings.set("input.interaction_mode", value))
            self.group.addButton(choice, int(enabled))
            ways.addWidget(choice, 1)
        if current_product().interaction_mode_forced:       # the Display tab and the runtime ask the same
            screensaver = self.group.button(0)
            screensaver.setEnabled(False)
            screensaver.setToolTip(MC_INTERACTION_TOOLTIP)
            self.group.button(1).setToolTip(MC_INTERACTION_TOOLTIP)
        self.border_group = QButtonGroup(self)
        self.border_group.setExclusive(True)
        self.border_choices = {}
        self.stills = {}
        # The theme's own choice has no picture of its own: it sits with the question, the two stills below it.
        question = QHBoxLayout()
        question.setSpacing(28)
        question.addWidget(text_label("Borders Or None?", heading=True))
        question.addWidget(self._border_choice(*THEME_DECIDES))
        question.addStretch(1)
        self.body.addLayout(question)
        row = QHBoxLayout()
        row.setSpacing(20)
        for value, resource, title, tip in BORDERLESS_STILLS:
            column = QVBoxLayout()
            column.setSpacing(10)
            still = BorderlessStill(resource)
            # Fit both proportional previews in the default Settings viewport.
            still.setFixedSize(460, still.heightForWidth(460))
            still.setToolTip(tip)
            choice = self._border_choice(value, title, tip)
            still.clicked.connect(choice.click)
            self.stills[value] = still
            column.addWidget(still, 0, Qt.AlignmentFlag.AlignLeft)          # its choice starts where it does
            column.addWidget(choice)
            row.addLayout(column, 1)
        self.body.addLayout(row)
        self.body.addStretch()
        self.refresh()

    def _interaction_on(self):
        return effective_interaction_mode(self.settings.get("input.interaction_mode"))

    def _border_choice(self, value: str, title: str, tip: str):
        choice = checkbox(title)
        choice.setToolTip(tip)
        choice.toggled.connect(lambda checked: checked and self._choose_borders(value))
        self.border_group.addButton(choice)
        self.border_choices[value] = choice
        return choice

    def _choose_borders(self, choice: str) -> None:
        # The setting the Themes page's Widgets border button writes: one key, staged in the wizard's draft.
        self.settings.set(WIDGETS_BORDERS_KEY, choice)
        self._mark_borders(choice)

    def _mark_borders(self, choice: str) -> None:
        for value, still in self.stills.items():
            still.set_selected(value == choice)

    def refresh(self):
        button = self.group.button(int(self._interaction_on()))
        with QSignalBlocker(button):
            button.setChecked(True)
        choice = widgets_border_choice(self.settings.get("widgets"))
        with QSignalBlocker(self.border_choices[choice]):
            self.border_choices[choice].setChecked(True)
        self._mark_borders(choice)
