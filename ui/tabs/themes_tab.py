"""Settings GUI theme selection surface.

The tab consumes an already-resolved process catalogue. It deliberately owns no
frozen-build/install-path policy: startup/build authority supplies a themes
directory before Settings construction.

Internal navigation:
- Setting Themes: landing page and live .srtheme selection.
- Widget Themes: linked or independent runtime Widget Theme selection.
"""
from __future__ import annotations
from typing import Optional
from dataclasses import replace
from time import perf_counter_ns
from PySide6.QtCore import QEvent, QLineF, QSignalBlocker, QRectF, QSize, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import (QButtonGroup, QGroupBox, QHBoxLayout, QLabel, QListWidget,
    QListWidgetItem, QPushButton, QScrollArea, QStackedWidget, QVBoxLayout, QWidget)
from ui.widgets.theme_filter import ThemeFilterField
from ui.widgets.theme_list import ThemeListWidget, FAVOURITES_KEY, read_theme_favourites
from core.logging.logger import get_logger
from rendering.quick.widgets.surface_material import SURFACE_MATERIAL_LABELS
from core.settings.settings_manager import SettingsManager
from ui.flow_layout import FlowContainer
from ui.settings_theme_catalog import (SettingsThemeCatalog, activate_catalog_theme,
    get_current_settings_theme_catalog, persist_settings_theme_selection,
    read_persisted_theme_id, resolve_persisted_settings_theme)
from ui.settings_theme_runtime import (apply_settings_borderless, get_active_settings_theme,
    set_active_settings_theme)
from ui.widgets.two_line_button import TwoLineButton
from core.settings.surface_borders import SETTINGS_BORDERLESS_KEY, resolve_settings_borderless
from ui.settings_theme_selection import apply_settings_theme_selection
from ui.settings_undo import store_step
from ui.widget_theme_catalog import get_current_widget_theme_catalog
from ui.widget_theme_runtime import CUSTOM_WIDGET_THEME_ID, WidgetThemeState, resolve_widget_theme
from ui.widget_theme_selection import (
    activate_widget_theme_state,
    persist_widget_theme_state,
    read_widget_theme_state,
    resolve_widget_theme_state,
    synced_settings_theme_id_for_widget,
    synced_widget_theme_id_for_settings,
)
from core.settings.default_contract import WIDGETS_BORDERLESS_KEY, resolve_widgets_borderless
from core.settings.notice_keys import notice_touches
from ui.tabs import shared_styles
from ui.tabs.shared_styles import style_group_box

logger = get_logger(__name__)
_SETTING_THEMES_PAGE = 0
_WIDGET_THEMES_PAGE = 1


class _ThemePillButton(QPushButton):
    """Pill whose layout hint always includes the full authored label."""

    _MIN_WIDTH = 280
    _TEXT_PADDING = 112

    def sizeHint(self) -> QSize:  # noqa: N802
        hint = super().sizeHint()
        text_width = self.fontMetrics().horizontalAdvance(self.text())
        return QSize(
            max(self._MIN_WIDTH, text_width + self._TEXT_PADDING),
            hint.height(),
        )

    def minimumSizeHint(self) -> QSize:  # noqa: N802
        return self.sizeHint()


def _theme_link_icon(locked: bool, *, hovered: bool = False) -> QIcon:
    """Create a small antialiased vector-style lock/unlock icon.

    The icon is drawn from geometry at a few target resolutions rather than
    depending on a platform icon theme or another resource file. Its colour
    follows the active Settings semantic mode-button text role.
    """

    theme = get_active_settings_theme()
    state = "checked" if locked else "hover" if hovered else None
    rgba = theme.mode_state_ink(state) if state else theme.color("control.mode.text")
    color = QColor(rgba.r, rgba.g, rgba.b, rgba.a)
    icon = QIcon()
    for size in (16, 20, 24, 32):
        scale = float(size) / 18.0
        pixmap = QPixmap(size, size)
        pixmap.fill(Qt.GlobalColor.transparent)
        painter = QPainter(pixmap)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        pen = QPen(color, max(1.2, 1.55 * scale))
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        painter.setPen(pen)

        fill = QColor(color)
        fill.setAlpha(max(24, min(92, int(color.alpha() * 0.28))))
        painter.setBrush(fill)
        body = QRectF(4.2 * scale, 8.0 * scale, 9.6 * scale, 7.0 * scale)
        painter.drawRoundedRect(body, 1.7 * scale, 1.7 * scale)

        painter.setBrush(Qt.BrushStyle.NoBrush)
        shackle = QPainterPath()
        if locked:
            shackle.moveTo(6.2 * scale, 8.0 * scale)
            shackle.lineTo(6.2 * scale, 6.5 * scale)
            shackle.cubicTo(
                6.2 * scale, 2.9 * scale,
                11.8 * scale, 2.9 * scale,
                11.8 * scale, 6.5 * scale,
            )
            shackle.lineTo(11.8 * scale, 8.0 * scale)
        else:
            shackle.moveTo(6.6 * scale, 8.0 * scale)
            shackle.lineTo(6.6 * scale, 6.6 * scale)
            shackle.cubicTo(
                6.6 * scale, 3.2 * scale,
                11.8 * scale, 3.2 * scale,
                11.8 * scale, 6.3 * scale,
            )
            shackle.lineTo(13.4 * scale, 6.3 * scale)
        painter.drawPath(shackle)

        painter.drawEllipse(QRectF(8.15 * scale, 10.1 * scale, 1.7 * scale, 1.7 * scale))
        painter.drawLine(QLineF(9.0 * scale, 11.8 * scale, 9.0 * scale, 13.0 * scale))
        painter.end()
        icon.addPixmap(pixmap)
    return icon


class _ThemeLinkButton(QPushButton):
    """Recolour the existing icon at normal local style and pointer edges."""

    _height_buddy=None

    def set_height_buddy(self,widget) -> None:
        """Never shorter than ``widget`` (the two-line button beside it), so the row reads as one band."""
        self._height_buddy=widget
        self.updateGeometry()

    def _with_buddy_height(self,hint:QSize) -> QSize:
        if self._height_buddy is not None:
            hint.setHeight(max(hint.height(),self._height_buddy.sizeHint().height()))
        return hint

    def sizeHint(self) -> QSize:  # noqa: N802
        return self._with_buddy_height(super().sizeHint())

    def minimumSizeHint(self) -> QSize:  # noqa: N802
        return self._with_buddy_height(super().minimumSizeHint())

    def _refresh_link_icon(self, *, hovered: bool | None = None):
        locked = self.isChecked()
        hovered = self.underMouse() if hovered is None else hovered
        state = "checked" if locked else "hover" if hovered else None
        theme = get_active_settings_theme()
        ink = theme.mode_state_ink(state) if state else theme.color("control.mode.text")
        key = (locked, state, ink.as_tuple())
        if key == getattr(self, "_link_icon_key", None):
            return
        self._link_icon_key = key
        self.setIcon(_theme_link_icon(locked, hovered=hovered))

    def changeEvent(self, event):  # noqa: N802
        super().changeEvent(event)
        if event.type() in (QEvent.Type.PaletteChange, QEvent.Type.StyleChange):
            self._refresh_link_icon()

    def enterEvent(self, event):  # noqa: N802
        super().enterEvent(event)
        self._refresh_link_icon(hovered=True)

    def leaveEvent(self, event):  # noqa: N802
        super().leaveEvent(event)
        self._refresh_link_icon(hovered=False)


class ThemesTab(QWidget):
    """Settings and runtime Widget theme catalogues with explicit linking."""
    def __init__(self, settings: SettingsManager, parent: Optional[QWidget]=None, *,
                 catalog: SettingsThemeCatalog|None=None):
        super().__init__(parent)
        self._settings=settings
        self._catalog=catalog or get_current_settings_theme_catalog()
        self._loading_selection=False
        self._setup_ui()
        self._populate_settings_themes()
        self._populate_widget_themes()

    def _setup_ui(self):
        scroll=QScrollArea(self); scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        shared_styles.apply_scroll_area_style(scroll)
        self._scroll_area=scroll
        content=QWidget(); layout=QVBoxLayout(content)
        layout.setContentsMargins(24,24,24,24); layout.setSpacing(16)
        title=QLabel("Themes")
        shared_styles.apply_shared_label_style(title,"PAGE_TITLE_STYLE")
        layout.addWidget(title)
        nav=FlowContainer(h_spacing=8,v_spacing=8)
        self._nav_group=QButtonGroup(self); self._nav_group.setExclusive(True)
        self.setting_themes_pill=self._make_nav_pill("Setting Themes",_SETTING_THEMES_PAGE)
        self.widget_themes_pill=self._make_nav_pill("Widget Themes",_WIDGET_THEMES_PAGE)
        nav.addWidget(self.setting_themes_pill); nav.addWidget(self.widget_themes_pill)
        layout.addWidget(nav)
        self._page_stack=QStackedWidget()
        self._page_stack.addWidget(self._build_setting_themes_page())
        self._page_stack.addWidget(self._build_widget_themes_page())
        layout.addWidget(self._page_stack,1)
        self.setting_themes_pill.setChecked(True)
        self._page_stack.setCurrentIndex(_SETTING_THEMES_PAGE)
        scroll.setWidget(content)
        root=QVBoxLayout(self); root.setContentsMargins(0,0,0,0); root.addWidget(scroll)

    def _make_nav_pill(self,text,page_index):
        button=_ThemePillButton(text); button.setCheckable(True)
        shared_styles.bind_shared_styles(button,"NAV_PILL_STYLE",base_style="")
        self._nav_group.addButton(button,page_index)
        button.clicked.connect(lambda _checked=False,index=page_index:self._select_page(index))
        return button

    def _make_link_button(self) -> QPushButton:
        button=_ThemeLinkButton()
        button.setCheckable(True)
        # Relationship affordance: deliberately ~20% smaller than the former
        # 300px general mode toggle while remaining comfortably clickable.
        button.setMinimumWidth(240)
        button.setIconSize(QSize(16,16))
        shared_styles.bind_shared_styles(
            button,"THEME_LINK_BUTTON_STYLE",base_style=""
        )
        return button

    @staticmethod
    def _link_row(link_button,theme_filter,*,after_link=None) -> QHBoxLayout:
        """The Linked / Independent button, an optional matched button, then the type-in filter across the free space."""
        row=QHBoxLayout(); row.setContentsMargins(0,0,0,0); row.setSpacing(12)
        # One band: the Linked button and the filter follow the two-line button's height (their height buddy), so
        # the row is one even band with no fixed pixels.
        if after_link is not None and hasattr(link_button,"set_height_buddy"):
            link_button.set_height_buddy(after_link)
        row.addWidget(link_button,0,Qt.AlignmentFlag.AlignVCenter)
        if after_link is not None:
            row.addWidget(after_link,0,Qt.AlignmentFlag.AlignVCenter)
        row.addWidget(theme_filter,1,Qt.AlignmentFlag.AlignVCenter)
        return row

    def _reset_view_scroll(self) -> None:
        scroll=getattr(self,"_scroll_area",None)
        if scroll is None:
            return
        # 0 survives the page switch's later layout pass (a range change only
        # clamps values above the new maximum), so no deferred second reset.
        scroll.verticalScrollBar().setValue(0)

    def get_view_state(self) -> dict[str,str]:
        page=self._page_stack.currentIndex()
        return {"page":"widgets" if page == _WIDGET_THEMES_PAGE else "settings"}

    def restore_view_state(self,state:dict) -> None:
        page_name=state.get("page") if isinstance(state,dict) else None
        page_index=_WIDGET_THEMES_PAGE if page_name == "widgets" else _SETTING_THEMES_PAGE
        button=self._nav_group.button(page_index)
        if button is not None:
            button.setChecked(True)
        self._select_page(page_index)

    def _select_page(self,page_index):
        if page_index in (_SETTING_THEMES_PAGE,_WIDGET_THEMES_PAGE):
            self._page_stack.setCurrentIndex(page_index)
            button=self._nav_group.button(page_index)
            if button is not None and not button.isChecked():
                button.setChecked(True)
            if page_index == _WIDGET_THEMES_PAGE:
                self._refresh_widget_theme_page_from_state()
            self._reset_view_scroll()

    def _build_setting_themes_page(self):
        page=QWidget(); page_layout=QVBoxLayout(page)
        page_layout.setContentsMargins(0,0,0,0); page_layout.setSpacing(16)
        group=QGroupBox("Available Settings Themes"); style_group_box(group)
        group_layout=QVBoxLayout(group); group_layout.setContentsMargins(18,16,18,18); group_layout.setSpacing(10)
        intro=QLabel("Choose the appearance used by the Settings window. A valid selection applies immediately.")
        intro.setWordWrap(True); shared_styles.apply_shared_label_style(intro,"INFO_LABEL_STYLE"); group_layout.addWidget(intro)
        self.settings_keep_synced=self._make_link_button()
        self.theme_list=ThemeListWidget(); self.theme_list.setSelectionMode(QListWidget.SelectionMode.SingleSelection)
        # Borderless Settings: the one control for ui.settings_borderless (applied live through the Settings theme
        # owner; the store's change signal keeps it in step after a reset or import).
        self.borderless_settings_btn=TwoLineButton("Borderless","Settings")
        self.borderless_settings_btn.setMinimumWidth(240)
        self.borderless_settings_btn.setToolTip(shared_styles.wrapped_tooltip(
            "Removes the Settings window's decorative borders: window, panels, sidebar, bucket headers, buttons "
            "and controls. Input fields keep a readable fill and the connector rails stay. Applies at once."
        ))
        self.borderless_settings_btn.setChecked(resolve_settings_borderless(self._settings.get("ui")))
        self.borderless_settings_btn.toggled.connect(self._on_borderless_settings_toggled)
        self.settings_theme_filter=ThemeFilterField(self.theme_list,height_buddy=self.settings_keep_synced)
        group_layout.addLayout(self._link_row(self.settings_keep_synced,self.settings_theme_filter,after_link=self.borderless_settings_btn))
        self.theme_list.favouriteToggled.connect(lambda theme_id: self._toggle_theme_favourite("settings", theme_id))
        # Root Settings QSS owns the list colours; typography and row geometry are the shared list style.
        shared_styles.apply_settings_list_style(self.theme_list)
        self.theme_list.setMinimumHeight(240); group_layout.addWidget(self.theme_list)
        self.theme_status=QLabel(""); self.theme_status.setWordWrap(True)
        shared_styles.apply_shared_label_style(self.theme_status,"INFO_LABEL_STYLE"); group_layout.addWidget(self.theme_status)
        page_layout.addWidget(group); page_layout.addStretch(); return page

    def _build_widget_themes_page(self):
        page=QWidget(); page_layout=QVBoxLayout(page)
        page_layout.setContentsMargins(0,0,0,0); page_layout.setSpacing(16)
        group=QGroupBox("Available Widget Themes"); style_group_box(group)
        group_layout=QVBoxLayout(group); group_layout.setContentsMargins(18,16,18,18); group_layout.setSpacing(10)
        intro=QLabel(
            "Choose the shared runtime widget palette. Card Surface, Card Border and Header Fill "
            "are edited once under Widgets → General → Style Overrides."
        )
        intro.setWordWrap(True); shared_styles.apply_shared_label_style(intro,"INFO_LABEL_STYLE"); group_layout.addWidget(intro)
        self.widget_keep_synced=self._make_link_button()
        self.widget_theme_list=ThemeListWidget(); self.widget_theme_list.setSelectionMode(QListWidget.SelectionMode.SingleSelection)
        # Borderless: the one control for widgets.global.borderless (Widgets' release paths clear the key and
        # the store's change signal brings this button back in step). It matches Linked: same class, style,
        # width and height; its checked look is Linked's checked look.
        self.borderless_btn=TwoLineButton("Borderless","Widgets")
        self.borderless_btn.setMinimumWidth(240)
        self.borderless_btn.setToolTip(shared_styles.wrapped_tooltip(
            "Hides every widget border: card, header, Media and Steam outlines. The Card "
            "Border Width and colours are kept. Reset All Colours to Theme, editing the "
            "border width or changing a surface choice under Widgets > General > Style Overrides releases it."
        ))
        self.borderless_btn.setChecked(resolve_widgets_borderless({"global":{"borderless":self._settings.get(WIDGETS_BORDERLESS_KEY)}}))
        self.borderless_btn.toggled.connect(self._on_borderless_toggled)
        self.widget_theme_filter=ThemeFilterField(self.widget_theme_list,height_buddy=self.widget_keep_synced)
        group_layout.addLayout(self._link_row(self.widget_keep_synced,self.widget_theme_filter,after_link=self.borderless_btn))
        self._settings.settings_changed.connect(self._on_store_changed)
        self.widget_theme_list.favouriteToggled.connect(lambda theme_id: self._toggle_theme_favourite("widgets", theme_id))
        shared_styles.apply_settings_list_style(self.widget_theme_list)
        self.widget_theme_list.setMinimumHeight(240); group_layout.addWidget(self.widget_theme_list)
        self.widget_theme_status=QLabel(""); self.widget_theme_status.setWordWrap(True)
        shared_styles.apply_shared_label_style(self.widget_theme_status,"INFO_LABEL_STYLE"); group_layout.addWidget(self.widget_theme_status)
        page_layout.addWidget(group); page_layout.addStretch(); return page

    def _on_borderless_toggled(self, checked: bool) -> None:
        self._settings.set(WIDGETS_BORDERLESS_KEY, bool(checked))

    def _on_borderless_settings_toggled(self, checked: bool) -> None:
        self._settings.set(SETTINGS_BORDERLESS_KEY, bool(checked))
        apply_settings_borderless(bool(checked))      # live: re-projects the active theme, every renderer refreshes

    def _sync_borderless_settings_button(self) -> None:
        button=getattr(self,"borderless_settings_btn",None)
        if button is None:
            return
        latched=resolve_settings_borderless(self._settings.get("ui"))
        if button.isChecked()!=latched:
            blocker=QSignalBlocker(button)
            button.setChecked(latched)
            del blocker

    def _on_store_changed(self, key, _value) -> None:
        if notice_touches(key, WIDGETS_BORDERLESS_KEY):
            self._sync_borderless_button()
        if key == "*" or key == "ui" or key == SETTINGS_BORDERLESS_KEY:
            self._sync_borderless_settings_button()

    def _sync_borderless_button(self) -> None:
        button=getattr(self,"borderless_btn",None)
        if button is None:
            return
        latched=resolve_widgets_borderless({"global":{"borderless":self._settings.get(WIDGETS_BORDERLESS_KEY)}})
        if button.isChecked()!=latched:
            blocker=QSignalBlocker(button)
            button.setChecked(latched)
            del blocker

    def _sync_link_buttons(self, checked: bool) -> None:
        """Publish one shared link state to both theme pages without recursion."""

        linked=bool(checked)
        text="Linked" if linked else "Independent"
        tooltip=(
            "Linked: choosing either a Settings Theme or a Widget Theme changes "
            "the other selector to its explicit matching pair."
            if linked
            else
            "Independent: Settings Themes and Widget Themes can be selected separately."
        )
        for name in ("settings_keep_synced","widget_keep_synced"):
            button=getattr(self,name,None)
            if button is None:
                continue
            blocker=QSignalBlocker(button)
            button.setChecked(linked)
            button.setText(text)
            button._refresh_link_icon()
            button.setToolTip(tooltip)
            del blocker

    def _toggle_theme_favourite(self, kind: str, theme_id: str) -> None:
        favourites = read_theme_favourites(self._settings, kind)
        if theme_id in favourites:
            favourites.remove(theme_id)
        else:
            favourites.add(theme_id)
        state = {category: sorted(favourites if category == kind else read_theme_favourites(self._settings, category))
                 for category in ("settings", "widgets")}
        self._settings.set(FAVOURITES_KEY, state)
        target = self.theme_list if kind == "settings" else self.widget_theme_list
        target.set_favourites(favourites)

    def _as_undo_step(self, handler):
        """A theme click (or link toggle) is one Undo step: every store key it writes, put back as one write on Undo
        (``ui/settings_undo.store_step``). Previews that persist nothing write no key, so they are no step."""
        def run(*args):
            with store_step(self, self._settings):
                handler(*args)
        return run

    def _populate_settings_themes(self):
        self._loading_selection=True
        try:
            self.theme_list.clear()
            for entry in self._catalog.entries:
                item=QListWidgetItem(entry.name); item.setData(Qt.ItemDataRole.UserRole,entry.theme_id)
                if entry.is_builtin:
                    item.setToolTip("Built-in fallback. This appearance does not depend on any theme file.")
                elif entry.source_path is not None:
                    item.setToolTip(entry.source_path.name)
                self.theme_list.add_theme_item(item, entry.theme)
            self.theme_list.set_favourites(read_theme_favourites(self._settings, "settings"))
            resolution=resolve_persisted_settings_theme(self._settings,self._catalog)
            self._select_theme_id(resolution.entry.theme_id)
            messages=[]
            if resolution.error: messages.append(resolution.error)
            if self._catalog.issues:
                count=len(self._catalog.issues)
                messages.append(f"{count} invalid theme file{' was' if count==1 else 's were'} ignored.")
                self.theme_status.setToolTip("\n".join(f"{i.source_path.name}: {i.error}" for i in self._catalog.issues))
            else: self.theme_status.setToolTip("")
            if not messages: messages.append("Default Dark Is Always Available as a Built-In Fallback.")
            self.theme_status.setText(" ".join(messages))
        finally:
            self._loading_selection=False
        self.theme_list.currentItemChanged.connect(self._as_undo_step(self._on_theme_selection_changed))

    def load_from_settings(self) -> None:
        """Reset/Import edge: show the persisted selections again (the dialog has already re-derived the active
        themes). Both lists keep their items and connections; only the selection, link state and status follow."""
        resolution=resolve_persisted_settings_theme(self._settings,self._catalog)
        self._sync_borderless_button()
        self._sync_borderless_settings_button()
        self._loading_selection=True
        try:
            self._select_theme_id(resolution.entry.theme_id)
        finally:
            self._loading_selection=False
        self.theme_list.set_favourites(read_theme_favourites(self._settings, "settings"))
        if resolution.error:
            self.theme_status.setText(resolution.error)
        self._refresh_widget_theme_page_from_state()

    def _select_theme_id(self,theme_id):
        for row in range(self.theme_list.count()):
            item=self.theme_list.item(row)
            if item.data(Qt.ItemDataRole.UserRole)==theme_id:
                self.theme_list.setCurrentRow(row); return
        if self.theme_list.count(): self.theme_list.setCurrentRow(0)

    def _on_theme_selection_changed(self,current,previous):
        if self._loading_selection or current is None: return
        selection_started_ns=perf_counter_ns()
        theme_id=current.data(Qt.ItemDataRole.UserRole)
        entry=self._catalog.entry_by_id(str(theme_id))
        if entry is None:
            self._restore_previous_item(previous); return

        state=read_widget_theme_state(self._settings)
        linked_widget_id=None
        if state.keep_synced:
            linked_widget_id=synced_widget_theme_id_for_settings(
                get_current_widget_theme_catalog(),entry.theme_id
            )
            if linked_widget_id is None:
                self._restore_previous_item(previous)
                self.theme_status.setText(
                    "This Settings Theme has no matching Widget Theme. "
                    "Switch to Independent before selecting it."
                )
                return

        try:
            apply_settings_theme_selection(self._settings, self._catalog, entry.theme_id)
            if state.keep_synced:
                self._resync_widget_theme_for_settings(entry.theme_id)
        except Exception as exc:
            logger.warning("Settings theme selection failed for %s: %s",entry.theme_id,exc,exc_info=True)
            self._restore_previous_item(previous)
            self.theme_status.setText(f"Could not apply {entry.name!r}; the previous theme remains active.")
            return

        # Rebuild the compact vector icon in the newly active Settings palette.
        self._sync_link_buttons(state.keep_synced)
        if state.keep_synced:
            widget_entry=get_current_widget_theme_catalog().entry_by_id(str(linked_widget_id))
            widget_name=widget_entry.name if widget_entry is not None else "matching Widget Theme"
            self.theme_status.setText(f"Using {entry.name}, linked to {widget_name}.")
        else:
            self.theme_status.setText(
                f"Using {entry.name} independently of the Widget Theme. "
                "Default Dark remains the built-in fallback."
            )
        logger.info(
            "[PERF][THEME_SELECT] source=settings theme=%s linked=%s total=%.2fms",
            entry.name,
            state.keep_synced,
            (perf_counter_ns()-selection_started_ns)/1_000_000.0,
        )

    def _populate_widget_themes(self):
        self._loading_widget_selection=True
        try:
            state=read_widget_theme_state(self._settings)
            catalog=get_current_widget_theme_catalog()
            self.widget_theme_list.clear()
            for entry in catalog.entries:
                # The theme's card material, as a tag the way Settings names carry "[Glass]".
                item=QListWidgetItem(entry.name+(f" [{SURFACE_MATERIAL_LABELS[entry.theme.surface_material]}]" if entry.theme.surface_material else "")); item.setData(Qt.ItemDataRole.UserRole,entry.theme_id)
                if entry.is_builtin:
                    item.setToolTip("Built-in runtime fallback. No theme file is required.")
                elif entry.source_path is not None:
                    item.setToolTip(entry.source_path.name)
                self.widget_theme_list.add_theme_item(item, entry.theme)
            if state.custom_payload is not None:
                custom=QListWidgetItem("Custom"); custom.setData(Qt.ItemDataRole.UserRole,CUSTOM_WIDGET_THEME_ID)
                custom.setToolTip("Settings-persisted user Widget Theme snapshot.")
                self.widget_theme_list.add_theme_item(custom, resolve_widget_theme(
                    replace(state, selected_id=CUSTOM_WIDGET_THEME_ID, keep_synced=False), catalog).theme)
            self.widget_theme_list.set_favourites(read_theme_favourites(self._settings, "widgets"))
            self._sync_link_buttons(state.keep_synced)
            effective=activate_widget_theme_state(
                self._settings,
                state,
                settings_theme_id=read_persisted_theme_id(self._settings),
                persist=False,
            )
            self._select_widget_theme_id(effective.theme.theme_id if effective.is_custom else effective.theme.theme_id)
            issues=len(catalog.issues)
            suffix=f" {issues} invalid Widget theme file{' was' if issues==1 else 's were'} ignored." if issues else ""
            self.widget_theme_status.setText(f"Using {effective.theme.name}.{suffix}")
            if catalog.issues:
                self.widget_theme_status.setToolTip("\n".join(f"{issue.source_path.name}: {issue.error}" for issue in catalog.issues))
            else:
                self.widget_theme_status.setToolTip("")
        finally:
            self._loading_widget_selection=False
        self.widget_theme_list.currentItemChanged.connect(self._as_undo_step(self._on_widget_theme_selection_changed))
        self.settings_keep_synced.toggled.connect(self._as_undo_step(self._on_widget_keep_synced_changed))
        self.widget_keep_synced.toggled.connect(self._as_undo_step(self._on_widget_keep_synced_changed))

    def _select_widget_theme_id(self,theme_id):
        for row in range(self.widget_theme_list.count()):
            item=self.widget_theme_list.item(row)
            if item.data(Qt.ItemDataRole.UserRole)==theme_id:
                self.widget_theme_list.setCurrentRow(row); return
        if self.widget_theme_list.count(): self.widget_theme_list.setCurrentRow(0)

    def _refresh_widget_theme_page_from_state(self):
        """Refresh linked/Custom UI when this lazy page becomes visible.

        Card Surface edits live under Widgets -> General and can create Custom while
        this Themes tab already exists. Refreshing on page entry keeps both surfaces
        coherent without a polling owner or cross-tab mutation service.
        """

        if not hasattr(self, "widget_theme_list"):
            return
        state=read_widget_theme_state(self._settings)
        catalog=get_current_widget_theme_catalog()

        custom_row=-1
        for row in range(self.widget_theme_list.count()):
            item=self.widget_theme_list.item(row)
            if item.data(Qt.ItemDataRole.UserRole)==CUSTOM_WIDGET_THEME_ID:
                custom_row=row
                break
        if state.custom_payload is not None and custom_row < 0:
            custom=QListWidgetItem("Custom")
            custom.setData(Qt.ItemDataRole.UserRole,CUSTOM_WIDGET_THEME_ID)
            custom.setToolTip("Settings-persisted user Widget Theme snapshot.")
            self.widget_theme_list.add_theme_item(custom, resolve_widget_theme(
                replace(state, selected_id=CUSTOM_WIDGET_THEME_ID, keep_synced=False), catalog).theme)
        elif state.custom_payload is None and custom_row >= 0:
            self.widget_theme_list.remove_theme_item(custom_row)
        elif state.custom_payload is not None and custom_row >= 0:
            self.widget_theme_list.update_theme_item(self.widget_theme_list.item(custom_row), resolve_widget_theme(
                replace(state, selected_id=CUSTOM_WIDGET_THEME_ID, keep_synced=False), catalog).theme)
        self.widget_theme_list.set_favourites(read_theme_favourites(self._settings, "widgets"))

        resolved=resolve_widget_theme_state(
            state,
            catalog=catalog,
            settings_theme_id=read_persisted_theme_id(self._settings),
        )
        self._loading_widget_selection=True
        try:
            self._sync_link_buttons(state.keep_synced)
            self._select_widget_theme_id(resolved.theme.theme_id)
        finally:
            self._loading_widget_selection=False

        issues=len(catalog.issues)
        suffix=f" {issues} invalid Widget theme file{' was' if issues==1 else 's were'} ignored." if issues else ""
        if state.keep_synced:
            self.widget_theme_status.setText(f"Linked to {resolved.theme.name}.{suffix}")
        else:
            self.widget_theme_status.setText(f"Using {resolved.theme.name} independently.{suffix}")

    def _restore_widget_selection(self, previous, fallback_id: str) -> None:
        blocker=QSignalBlocker(self.widget_theme_list)
        try:
            if previous is not None:
                self.widget_theme_list.setCurrentItem(previous)
            else:
                self._select_widget_theme_id(fallback_id)
        finally:
            del blocker

    def _on_widget_theme_selection_changed(self,current,previous):
        if getattr(self,"_loading_widget_selection",False) or current is None: return
        selection_started_ns=perf_counter_ns()
        theme_id=str(current.data(Qt.ItemDataRole.UserRole) or "")
        catalog=get_current_widget_theme_catalog()
        state=read_widget_theme_state(self._settings)
        if theme_id != CUSTOM_WIDGET_THEME_ID and catalog.entry_by_id(theme_id) is None:
            self._restore_widget_selection(previous,state.selected_id); return
        if theme_id == CUSTOM_WIDGET_THEME_ID and state.custom_payload is None:
            self._restore_widget_selection(previous,state.selected_id); return

        if state.keep_synced:
            # Locked means bidirectional identity, not "Settings wins". A Widget
            # selection selects its explicitly linked Settings counterpart too.
            # Custom has no Settings identity, so it requires unlocking first.
            settings_theme_id=synced_settings_theme_id_for_widget(catalog,theme_id)
            settings_entry=(
                self._catalog.entry_by_id(settings_theme_id)
                if settings_theme_id is not None else None
            )
            if settings_entry is None:
                self._restore_widget_selection(previous,state.selected_id)
                self.widget_theme_status.setText(
                    "This Widget Theme has no available matching Settings Theme. "
                    "Switch to Independent before selecting it."
                )
                return

            previous_settings_id=read_persisted_theme_id(self._settings)
            previous_settings_theme=get_active_settings_theme()
            try:
                activate_catalog_theme(settings_entry)
                persist_settings_theme_selection(
                    self._settings,self._catalog,settings_entry.theme_id
                )
                next_state=WidgetThemeState(
                    selected_id=theme_id,
                    keep_synced=True,
                    custom_payload=state.custom_payload,
                )
                resolved=activate_widget_theme_state(
                    self._settings,next_state,settings_theme_id=settings_entry.theme_id,persist=True
                )
            except Exception as exc:
                logger.warning(
                    "Linked Widget theme selection failed for %s: %s",
                    theme_id,exc,exc_info=True,
                )
                try:
                    set_active_settings_theme(previous_settings_theme)
                    previous_entry=self._catalog.entry_by_id(previous_settings_id)
                    if previous_entry is not None:
                        persist_settings_theme_selection(
                            self._settings,self._catalog,previous_entry.theme_id
                        )
                    activate_widget_theme_state(
                        self._settings,state,settings_theme_id=previous_settings_id,persist=True
                    )
                except Exception:
                    logger.debug("Failed to roll back linked theme pair",exc_info=True)
                self._restore_widget_selection(previous,state.selected_id)
                self.widget_theme_status.setText(
                    "Could not apply the linked theme pair; the previous pair remains active."
                )
                return

            self._loading_selection=True
            try:
                blocker=QSignalBlocker(self.theme_list)
                self._select_theme_id(settings_entry.theme_id)
                del blocker
            finally:
                self._loading_selection=False
            self._sync_link_buttons(True)
            self.theme_status.setText(
                f"Using {settings_entry.name}, linked to {resolved.theme.name}."
            )
            self.widget_theme_status.setText(
                f"Using {resolved.theme.name}, linked to {settings_entry.name}."
            )
            logger.info(
                "[PERF][THEME_SELECT] source=widget theme=%s linked=True total=%.2fms",
                resolved.theme.name,
                (perf_counter_ns()-selection_started_ns)/1_000_000.0,
            )
            return

        # Independent mode changes only the Widget Theme and preserves the link
        # state as explicitly unlocked.
        next_state=WidgetThemeState(
            selected_id=theme_id,
            keep_synced=False,
            custom_payload=state.custom_payload,
        )
        resolved=activate_widget_theme_state(
            self._settings,next_state,settings_theme_id=read_persisted_theme_id(self._settings)
        )
        self._sync_link_buttons(False)
        self.widget_theme_status.setText(
            f"Using {resolved.theme.name} independently of the Settings Theme."
        )
        logger.info(
            "[PERF][THEME_SELECT] source=widget theme=%s linked=False total=%.2fms",
            resolved.theme.name,
            (perf_counter_ns()-selection_started_ns)/1_000_000.0,
        )

    def _on_widget_keep_synced_changed(self,checked):
        if getattr(self,"_loading_widget_selection",False): return
        checked=bool(checked)
        state=read_widget_theme_state(self._settings)
        settings_theme_id=read_persisted_theme_id(self._settings)
        selected_id=state.selected_id
        catalog=get_current_widget_theme_catalog()
        linked=None
        if checked:
            linked=synced_widget_theme_id_for_settings(catalog,settings_theme_id)
            if linked is None:
                # A locked relationship must always describe a real pair. Keep the
                # current independent state rather than publishing a fake link.
                self._sync_link_buttons(False)
                self.widget_theme_status.setText(
                    "This Settings Theme has no matching Widget Theme. "
                    "The themes remain Independent."
                )
                self.theme_status.setText(
                    "No matching Widget Theme is available; linking was not enabled."
                )
                return
            selected_id=linked
        next_state=WidgetThemeState(
            selected_id=selected_id,
            keep_synced=checked,
            custom_payload=state.custom_payload,
        )
        resolved=activate_widget_theme_state(
            self._settings,next_state,settings_theme_id=settings_theme_id
        )
        self._loading_widget_selection=True
        try:
            self._select_widget_theme_id(resolved.theme.theme_id)
        finally:
            self._loading_widget_selection=False
        self._sync_link_buttons(checked)
        settings_entry=self._catalog.entry_by_id(settings_theme_id)
        settings_name=settings_entry.name if settings_entry is not None else "Settings Theme"
        if checked:
            self.widget_theme_status.setText(
                f"Using {resolved.theme.name}, linked to {settings_name}."
            )
            self.theme_status.setText(
                f"Using {settings_name}, linked to {resolved.theme.name}."
            )
        else:
            self.widget_theme_status.setText(
                f"Using {resolved.theme.name} independently of the Settings Theme."
            )
            self.theme_status.setText(
                f"Using {settings_name} independently of the Widget Theme."
            )

    def _resync_widget_theme_for_settings(self,settings_theme_id):
        if not hasattr(self,"widget_theme_list"): return
        state=read_widget_theme_state(self._settings)
        if not state.keep_synced: return
        catalog=get_current_widget_theme_catalog()
        linked_id=synced_widget_theme_id_for_settings(catalog,str(settings_theme_id))
        if linked_id is None:
            self.widget_theme_status.setText(
                "Linked mode is on, but this Settings Theme has no paired Widget Theme; "
                "the current Widget Theme remains in use."
            )
            return
        # Persist the effective linked identity as well as publishing it. This makes
        # unlinking a freeze operation: the currently visible Widget Theme remains
        # selected instead of snapping back to whichever independent id happened to
        # be stored before linking.
        next_state=WidgetThemeState(
            selected_id=linked_id,
            keep_synced=True,
            custom_payload=state.custom_payload,
        )
        resolved=activate_widget_theme_state(
            self._settings,next_state,settings_theme_id=str(settings_theme_id),persist=True
        )
        self._loading_widget_selection=True
        try:
            self._select_widget_theme_id(resolved.theme.theme_id)
        finally:
            self._loading_widget_selection=False
        self._sync_link_buttons(True)
        settings_entry=self._catalog.entry_by_id(str(settings_theme_id))
        settings_name=settings_entry.name if settings_entry is not None else "Settings Theme"
        self.widget_theme_status.setText(
            f"Using {resolved.theme.name}, linked to {settings_name}."
        )

    def _restore_previous_item(self,previous):
        blocker=QSignalBlocker(self.theme_list)
        try:
            if previous is not None: self.theme_list.setCurrentItem(previous)
            else:
                resolution=resolve_persisted_settings_theme(self._settings,self._catalog)
                self._select_theme_id(resolution.entry.theme_id)
        finally: del blocker
