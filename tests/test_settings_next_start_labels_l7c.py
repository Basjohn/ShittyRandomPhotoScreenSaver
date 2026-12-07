"""L7-c: what Settings does not apply live says so, from the one set of keys read only at the start.

``core.settings.session_changes.NEXT_START_KEYS`` names the keys read once at the process's or the engine's start (the
graphics backend and surface format, the worker processes, the image cache, the prefetch depth, the queue's history);
the Settings exit keeps the generation for them (L7-a) and they apply at the next start. The dialog reaches them two
ways, and each says so with the shared wording (``ui.settings_outside_effects``):

* the one control that writes such a key, the Graphics Backend row, carries ``NEXT_START_NOTE`` beside it;
* Import Settings, which can change any of them, adds ``NEXT_START_IMPORT_NOTE`` to its result when it did.

Real ``DisplayTab`` and the real import flow over a real store; the popup's modal loop is stubbed. Controls: an import
that changes none of them says nothing about the next start; a key added to the set is reached by the import's check.
"""
from __future__ import annotations

import pytest

from core.settings.session_changes import NEXT_START_KEYS
from ui.settings_outside_effects import NEXT_START_IMPORT_NOTE, NEXT_START_NOTE


def test_the_graphics_backend_row_says_it_applies_at_the_next_start(qt_app, settings_manager):
    from core.settings.render_backend import RENDER_BACKEND_KEY
    from ui.tabs.display_tab import DisplayTab

    assert RENDER_BACKEND_KEY in NEXT_START_KEYS
    tab = DisplayTab(settings_manager)
    try:
        assert tab.render_backend_note.text() == NEXT_START_NOTE
    finally:
        tab.deleteLater()


def _snapshot_with(tmp_path, settings_manager, values: dict) -> str:
    """A snapshot of the store with ``values`` written, then the store put back as it was."""
    before = {key: settings_manager.get(key) for key in values}
    for key, value in values.items():
        settings_manager.set(key, value)
    path = tmp_path / "snapshot.sst"
    assert settings_manager.export_to_sst(str(path))
    for key, value in before.items():
        settings_manager.set(key, value)
    return str(path)


def _import(settings_manager, path, monkeypatch) -> list[str]:
    """Run the real import flow, choosing everything; the success popup's messages."""
    import ui.settings_import as importing
    from ui.styled_popup import StyledPopup

    shown: list[str] = []
    monkeypatch.setattr(StyledPopup, "exec", lambda popup: setattr(popup, "_result_value", "import"))
    monkeypatch.setattr(StyledPopup, "show_success", staticmethod(lambda _parent, _title, text, **_k: shown.append(text)))
    monkeypatch.setattr(importing, "_activate_imported_theme", lambda settings: None)
    assert importing.run_settings_import(None, settings_manager, path)
    return shown


def test_an_import_that_changes_a_start_key_says_it_applies_at_the_next_start(
        qt_app, tmp_path, settings_manager, monkeypatch):
    items = int(settings_manager.get("cache.max_items"))
    path = _snapshot_with(tmp_path, settings_manager, {"cache.max_items": items + 1})
    shown = _import(settings_manager, path, monkeypatch)
    assert int(settings_manager.get("cache.max_items")) == items + 1
    assert len(shown) == 1 and NEXT_START_IMPORT_NOTE in shown[0]


def test_control_an_import_that_changes_no_start_key_says_nothing_about_the_next_start(
        qt_app, tmp_path, settings_manager, monkeypatch):
    path = _snapshot_with(tmp_path, settings_manager,
                          {"queue.shuffle": not settings_manager.get_bool("queue.shuffle")})
    shown = _import(settings_manager, path, monkeypatch)
    assert len(shown) == 1 and NEXT_START_IMPORT_NOTE not in shown[0]


def test_the_import_checks_the_set_not_a_list_of_its_own(qt_app, tmp_path, settings_manager, monkeypatch):
    """Control: with ``cache.max_items`` taken out of the set, the same import says nothing about the next start."""
    import core.settings.session_changes as changes

    items = int(settings_manager.get("cache.max_items"))
    path = _snapshot_with(tmp_path, settings_manager, {"cache.max_items": items + 1})
    monkeypatch.setattr(changes, "NEXT_START_KEYS", NEXT_START_KEYS - {"cache.max_items"})
    shown = _import(settings_manager, path, monkeypatch)
    assert len(shown) == 1 and NEXT_START_IMPORT_NOTE not in shown[0]


@pytest.mark.parametrize("key", sorted(NEXT_START_KEYS))
def test_every_start_key_is_classified_as_next_start_by_the_exit(key):
    from engine import settings_live_apply as live

    assert live.FLAT_APPEARANCE_KEYS[key] == live.NEXT_START
