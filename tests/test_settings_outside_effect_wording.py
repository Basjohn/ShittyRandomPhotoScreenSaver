"""Settings controls whose click acts outside the settings store say, at the control, that it takes effect at once
and is not undone by Revert Changes (the dialog's own Revert confirmation says the same in general).

Real SettingsDialog, never shown; test-owned profile; the wording is derived from the one owner sentence, no
authored value is pinned. No promise of rollback and no restart wording is allowed in the added sentence.
"""
import pytest
from PySide6.QtCore import QCoreApplication, QEvent
from PySide6.QtWidgets import QApplication

from core.animation import AnimationManager
from core.dev_gates import force_gate, is_steam_enabled
from core.settings.capability_activation import set_widget_family_activated
from core.settings.settings_manager import SettingsManager
from ui.settings_dialog import SettingsDialog
from ui.settings_outside_effects import OUTSIDE_EFFECT_NOTE, with_outside_effect_note
from tests._invisible_windows import keep_off_screen  # noqa: F401  (keeps the suite's no-visible-window guard in force)

pytestmark = pytest.mark.qt

# (owner attribute, button) on the Settings pages: each is a click with an effect outside the settings store.
_BUTTONS = (
    "clear_rss_cache_btn",
    "clear_selected_caches_btn",
    "gmail_imap_save_btn",
    "gmail_authorize_btn",
    "gmail_sign_out_btn",
    "steam_connect_id_btn",
    "steam_connect_api_key_btn",
    "steam_disconnect_btn",
    "export_visualizers_btn",
    "import_visualizers_btn",
    "export_settings_btn",
)
# A read-only action is not an outside effect and must not claim one.
_READ_ONLY = ("steam_check_connection_btn", "gmail_sound_test_btn")


@pytest.fixture
def dialog(tmp_path):
    QApplication.instance() or QApplication([])
    manager = SettingsManager(application="settings_outside_effects", storage_base_dir=tmp_path)
    widgets = manager.get("widgets", {})
    for family in ("gmail", "steam"):
        set_widget_family_activated(widgets, family, True)
    manager.set("widgets", widgets)
    prior_steam = is_steam_enabled()
    force_gate(steam=True)
    dialog = SettingsDialog(manager, AnimationManager())
    QCoreApplication.processEvents()
    yield dialog
    force_gate(steam=prior_steam)
    dialog.close()
    QCoreApplication.processEvents()
    dialog.deleteLater()
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    assert manager.flush(timeout=5.0)


def _find_everywhere(dialog, names):
    """Build each page in turn (as a user opening it) and collect the named controls found on the dialog or a page."""
    found = {}
    for index in range(dialog.content_stack.count()):
        dialog._switch_tab(index, animate=False)
        QCoreApplication.processEvents()
        page = dialog.content_stack.widget(index)
        for section in range(len(getattr(page, "_subtab_containers", ()))):
            page._build_lazy_subtab_content(section)  # the Widgets page builds a section when it is opened
            QCoreApplication.processEvents()
        for owner in (dialog, page):
            for name in names:
                control = getattr(owner, name, None) if owner is not None else None
                if control is not None:
                    found.setdefault(name, control)
    return found


def test_the_shared_sentence_is_one_plain_sentence_with_no_rollback_or_restart_promise():
    lowered = OUTSIDE_EFFECT_NOTE.lower()
    assert OUTSIDE_EFFECT_NOTE.endswith(".") and OUTSIDE_EFFECT_NOTE.count(".") == 1
    for word in ("restart", "rollback", "roll back", "revert changes will", "undo it"):
        assert word not in lowered
    assert with_outside_effect_note("Text.") == f"Text. {OUTSIDE_EFFECT_NOTE}"
    assert with_outside_effect_note(with_outside_effect_note("Text.")) == f"Text. {OUTSIDE_EFFECT_NOTE}"


def test_each_outside_effect_control_says_so_at_the_control(dialog):
    found = _find_everywhere(dialog, _BUTTONS + _READ_ONLY)
    missing = [name for name in _BUTTONS if name not in found]
    assert not missing, f"controls not found on any Settings page: {missing}"
    lacking = [name for name in _BUTTONS if OUTSIDE_EFFECT_NOTE not in found[name].toolTip()]
    assert not lacking, f"tooltips without the shared sentence: {lacking}"
    for name in _READ_ONLY:
        if name in found:
            assert OUTSIDE_EFFECT_NOTE not in found[name].toolTip()


def test_each_outside_effect_confirmation_carries_the_sentence():
    from ui.studio.settings_link import save_to_preset_message
    from ui.tabs.media.preset_slider import SAVE_PRESET_AS_TIP
    from ui.tabs.sources_tab import clear_feed_cache_message
    from ui.tabs.widgets_tab_defaults import clear_selected_caches_message
    from ui.tabs.widgets_tab_gmail import GMAIL_SIGN_OUT_MESSAGE
    from ui.tabs.widgets_tab_steam import STEAM_DISCONNECT_MESSAGE, STEAM_SAVE_TEST_TIP

    messages = {
        "Clear Feed Cache": clear_feed_cache_message(3),
        "Clear Selected Caches": clear_selected_caches_message(["First", "Second"]),
        "Sign Out of Gmail": GMAIL_SIGN_OUT_MESSAGE,
        "Disconnect Steam": STEAM_DISCONNECT_MESSAGE,
        "Save To Preset": save_to_preset_message(2, "Name", "path"),
    }
    for title, message in messages.items():
        assert OUTSIDE_EFFECT_NOTE in message, title
    # The controls that open no Settings page of their own: the preset row's button and the Steam key dialog.
    assert OUTSIDE_EFFECT_NOTE in SAVE_PRESET_AS_TIP
    assert OUTSIDE_EFFECT_NOTE in STEAM_SAVE_TEST_TIP
