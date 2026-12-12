"""The overall Paused Opacity is retired (Current_Plan 13.7; operator, 12 Dec: "The overall is a silly
overcomplication"): the text and border opacities are the two controls, and a stored overall value is folded into both
at load and at SST import, so no profile's PAUSED look jumps."""
from __future__ import annotations

from core.settings.default_contract import require_canonical_default
from core.settings.legacy_setting_aliases import (
    RETIRED_PAUSED_OPACITY_KEY,
    RETIRED_SETTING_KEYS,
    fold_paused_opacity,
)
from core.settings.sst_io import normalize_sst_snapshot

TEXT = "accessibility.pause.text_opacity"
BORDER = "accessibility.pause.border_opacity"


def test_the_fold_multiplies_and_keeps_the_texts_floor():
    assert fold_paused_opacity(50, 80, 60) == (40, 30)
    assert fold_paused_opacity("50", 80.0, "60") == (40, 30)                 # stored strings and floats read too
    assert fold_paused_opacity(10, 80, 80) == (10, 8)                        # PAUSED stays readable
    assert fold_paused_opacity(100, 80, 80) is None                         # nothing to fold
    assert fold_paused_opacity(None, 80, 80) is None and fold_paused_opacity("x", 80, 80) is None


def test_the_key_is_retired_and_has_no_default():
    assert RETIRED_PAUSED_OPACITY_KEY in RETIRED_SETTING_KEYS
    from core.settings.default_settings import DEFAULT_SETTINGS
    assert "opacity" not in DEFAULT_SETTINGS["accessibility"]["pause"]


def test_load_folds_a_stored_overall_into_both_and_drops_it(settings_manager):
    settings_manager._settings.setValue(RETIRED_PAUSED_OPACITY_KEY, 50)
    settings_manager._settings.setValue(BORDER, 60)
    settings_manager.validate_and_repair()
    assert not settings_manager._settings.contains(RETIRED_PAUSED_OPACITY_KEY)
    assert int(settings_manager.get(TEXT)) == round(require_canonical_default(TEXT) * 0.5)   # an unstored text: its default
    assert int(settings_manager.get(BORDER)) == 30


def test_negative_control_an_overall_at_100_changes_nothing_but_is_dropped(settings_manager):
    settings_manager._settings.setValue(RETIRED_PAUSED_OPACITY_KEY, 100)
    settings_manager._settings.setValue(TEXT, 70)
    settings_manager.validate_and_repair()
    assert not settings_manager._settings.contains(RETIRED_PAUSED_OPACITY_KEY)
    assert int(settings_manager.get(TEXT)) == 70


def test_an_imported_snapshot_folds_in_both_shapes():
    dotted = normalize_sst_snapshot({"accessibility": {"pause.opacity": 50, "pause.text_opacity": 60}})["accessibility"]
    assert "pause.opacity" not in dotted and dotted["pause.text_opacity"] == 30
    assert dotted["pause.border_opacity"] == round(require_canonical_default(BORDER) * 0.5)
    flat = normalize_sst_snapshot({"accessibility.pause.opacity": 40, "accessibility.pause.border_opacity": 50})
    assert flat["accessibility"]["pause.border_opacity"] == 20 and "pause.opacity" not in flat["accessibility"]
    nested = normalize_sst_snapshot({"accessibility": {"pause": {"opacity": 50, "text_opacity": 80}}})["accessibility"]
    assert "opacity" not in nested["pause"] and nested["pause"]["text_opacity"] == 40
