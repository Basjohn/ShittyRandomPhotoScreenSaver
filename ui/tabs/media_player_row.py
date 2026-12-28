"""The Media page's own row (``Own`` in ``core/settings/widget_settings.py``): the player, and what follows from it.

A page of any other widget has nothing like it: the list and some words differ by system, a stored player this system
does not have is kept and named, MusicBee needs a plugin, and which player it is says whether a volume slider can do
anything."""
from __future__ import annotations

from typing import TYPE_CHECKING

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QLabel, QVBoxLayout

from core import platform_paths
from core.media.provider_registry import iter_media_providers, normalize_provider_id, provider_supports_app_volume
from core.windows.secure_url_launcher import LINK_OPENS_AFTER_SAVER, on_secure_desktop, open_url
from ui.tabs.shared_styles import add_aligned_row, apply_shared_label_style
from ui.widgets import StyledComboBox
from ui.widgets.outlined_button import OutlinedButton

if TYPE_CHECKING:
    from core.settings.widget_settings import Kept
    from ui.tabs.spec_page import Field, SpecPage

_PLUGIN_PAGE = "https://www.getmusicbee.com/addons/plugins/98/windows-10-media-control-overlay/"
_BROWSER = "spotify_browser"


def _words(linux: str, windows: str) -> str:
    return linux if platform_paths.IS_LINUX else windows


def _note(rows: QVBoxLayout, text: str = "") -> QLabel:
    note = QLabel(text)
    note.setWordWrap(True)
    apply_shared_label_style(note, "INFO_LABEL_STYLE")
    note.setVisible(False)
    rows.addWidget(note)
    return note


def _volume_words(provider: str | None) -> str:
    if provider_supports_app_volume(provider):
        return _words(
            "Show a slim vertical volume slider next to the media card when PulseAudio or PipeWire volume control is "
            "available. It affects the selected desktop application's audio session.",
            "Show a slim vertical volume slider next to the media card when Core Audio/pycaw is available. It affects "
            "only the selected desktop application's audio session.")
    if provider == _BROWSER:
        return _words(
            "Show the volume slider when MPRIS identifies a browser host. Desktop Spotify is preferred when available; "
            "otherwise this adjusts the selected browser's whole audio session, not only its Spotify tab.",
            "Show the volume slider when Browser GSMTC identifies an exact browser host. Desktop Spotify is preferred "
            "when available; otherwise this adjusts the selected browser's whole audio session, not only its Spotify tab.")
    return ("This provider has no registered application-volume contract. "
            "Your saved preference is preserved when you choose a supported provider.")


def add_player_row(page: "SpecPage", rows: QVBoxLayout, control: "Kept") -> "Field":
    from ui.tabs.spec_page import Field

    line, _label = add_aligned_row(rows, control.label)
    players = StyledComboBox()
    for provider in iter_media_providers():
        browser = platform_paths.IS_LINUX and provider.provider_id == _BROWSER
        players.addItem("Browser Media (MPRIS)" if browser else provider.display_name, provider.provider_id)
    players.setToolTip(_words(
        "Select which media player to monitor via MPRIS. Browser Media identifies the browser session, not a specific "
        "website or tab.",
        "Select which media player to monitor via Windows GSMTC.\n"
        "Browser Media uses the active session exposed by a supported browser; Windows does not reveal the website or tab "
        "origin. YouTube Music requires a separately identified PWA session."))
    plugin = OutlinedButton("Get GSMTC Plugin", role="secondary")
    plugin.setToolTip("Opens the MusicBee Windows 10 Media Control Overlay plugin page.\n"
                      "This plugin lets MusicBee register with Windows GSMTC for\n"
                      "track info, artwork, and playback controls.")
    plugin.setCursor(Qt.CursorShape.PointingHandCursor)
    plugin.clicked.connect(lambda: later_note.setVisible(
        open_url(_PLUGIN_PAGE, prefer_direct=True, source="media_settings") and on_secure_desktop()))
    plugin.setVisible(False)
    line.addWidget(players)
    line.addWidget(plugin)
    line.addStretch()
    later_note = _note(rows, LINK_OPENS_AFTER_SAVER)
    browser_note = _note(rows, _words(
        "Browser MPRIS identifies a browser, not a specific website. The browser's active media session is used; browser "
        "volume affects its whole audio session.",
        "Browser GSMTC identifies Chrome, Edge, Firefox, Brave, Opera, or Vivaldi—not a specific website. The browser's "
        "active media session is used. A browser-wide fallback would affect that browser's whole audio session, not only "
        "one website or tab."))
    unknown_note = _note(rows)

    def follow() -> None:
        """What the page says and offers for the player it shows."""
        shown = players.currentData()
        provider = normalize_provider_id(shown)
        plugin.setVisible(provider == "musicbee" and not platform_paths.IS_LINUX)
        later_note.setVisible(False)
        browser_note.setVisible(provider == _BROWSER)
        unknown_note.setVisible(provider is None)
        if provider is None:
            unknown_note.setText(f"Unsupported saved media provider: {shown}. "
                                 "Media monitoring stays disabled until a supported provider is selected.")
        volume = page.field("spotify_volume_enabled").widget
        volume.setEnabled(provider_supports_app_volume(provider) or provider == _BROWSER)
        volume.setToolTip(_volume_words(provider))

    def show(provider: str) -> None:
        for index in range(players.count() - 1, -1, -1):
            if normalize_provider_id(players.itemData(index)) is None:
                players.removeItem(index)
        if players.findData(provider) < 0:
            players.addItem(f"Unsupported ({provider})", provider)
        players.setCurrentIndex(players.findData(provider))
        page.field("enabled").widget.setToolTip(_words(
            "Shows current media playback using Linux MPRIS media controls.",
            "Shows current media playback using Windows media controls (GSMTC)."))
        page.field("mute_button_enabled").widget.setToolTip(_words(
            "Show a small mute toggle button near the media card. "
            "Single-click toggles system-wide mute on/off through PulseAudio or PipeWire.",
            "Show a small mute toggle button near the media card. "
            "Single-click toggles system-wide mute on/off (requires pycaw/Core Audio)."))
        follow()

    players.currentIndexChanged.connect(lambda _index: follow())
    return Field(players, players.currentIndexChanged, show, players.currentData)


__all__ = ["add_player_row"]
