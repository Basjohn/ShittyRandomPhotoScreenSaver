"""Every stored Settings key has exactly one declaration (Settings_Architecture, proposal 6).

Built from the canonical defaults only: never presets (authored, mutable) and never the operator's Custom. Behaviour,
not values: nothing here counts keys or reads a value.

- ``widgets.spotify_visualizer``: each key is declared once, by a mode's Settings spec control, one of its mode
  model's own rules or stamps, or the shared model; the declaring slice is the key's own (``visualizer_setting_slice``),
  and every declaration names a canonical key.
- The technical and shared bar members' stored types are declared once (the contract's): each member is stored as
  its canonical default's type.
- A Custom row (a record the Studio edits as one) names keys its mode's model declares as own rules: the row is UI
  membership and never declares a key itself.
- ``widgets.<widget>`` of a widget with a spec: each key is one control of the spec, or its place. The widgets without
  one are named here, and no new one joins them.
- ``scene3d``: each key is one tier key (General, a family, a mode's own entry) or one admitted quality feature's
  ``<mode>_<feature>``, never both.

The model's own construction refuses an own rule or stamp that doubles a control (``mode_model``); this adds the
overlaps it does not see: an own rule against a stamp, a mode against the shared slice, a Custom row against the model.
"""
from __future__ import annotations

from collections import defaultdict
from collections.abc import Mapping

from core.settings.default_contract import require_canonical_default
from core.settings.models.visualizer import VisualizerSharedModel, visualizer_slice_model
from core.settings.scene3d_quality import SCENE3D_FAMILIES, SCENE3D_SECTION, scene3d_entry_key
from core.settings.scene3d_quality_features import mode_quality_features, scene3d_feature_key
from core.settings.visualizer_mode_registry import (
    VISUALIZER_MODE_IDS,
    get_owned_mode_setting_keys,
    visualizer_setting_slice,
)
from core.settings.visualizer_mode_settings import Custom, require_mode_settings
from core.settings.widget_settings import WIDGET_SETTINGS


def _visualizer_declarations() -> dict[str, list[tuple[str | None, str]]]:
    """Each declared key and where it is declared: (the declaring slice, None for shared; what declares it)."""
    found: dict[str, list[tuple[str | None, str]]] = defaultdict(list)
    for mode in VISUALIZER_MODE_IDS:
        model = visualizer_slice_model(mode)
        for control in require_mode_settings(mode).controls:
            found[control.key].append((mode, "spec control"))
        for key in model.own_rules:
            found[key].append((mode, "own rule"))
        for key in model.stamps:
            found[key].append((mode, "stamp"))
    for key in VisualizerSharedModel.store_rules():
        found[key].append((None, "shared field"))
    return found


def test_every_stored_visualizer_key_has_exactly_one_declaration_in_its_own_slice():
    canonical = require_canonical_default("widgets.spotify_visualizer")
    found = _visualizer_declarations()
    assert not {key: places for key, places in found.items() if len(places) != 1}, "declared more than once"
    assert not sorted(set(canonical) - set(found)), "stored but declared nowhere"
    assert not sorted(set(found) - set(canonical)), "declared but no canonical key"
    misplaced = {key: places[0] for key, places in found.items() if places[0][0] != visualizer_setting_slice(key)}
    assert not misplaced, "declared by a slice that does not hold the key"


def test_each_technical_and_shared_bar_member_is_stored_as_its_canonical_defaults_type():
    """The members' stored types are declared once (the contract's ``PER_MODE_BASELINE_KEYS``, which the models'
    ``TECHNICAL_STORED_TYPES`` derive from): a type that drifts from what the canonical defaults hold fails here."""
    canonical = require_canonical_default("widgets.spotify_visualizer")
    drifted = {}
    for mode in VISUALIZER_MODE_IDS:
        stored = visualizer_slice_model(mode)().to_slice()
        for family in ("technical", "shared_bar"):
            for key in get_owned_mode_setting_keys(mode, family).values():
                if type(stored[key]) is not type(canonical[key]):
                    drifted[key] = (type(stored[key]).__name__, type(canonical[key]).__name__)
    assert not drifted, "stored as another type than the canonical default"


def test_every_custom_row_key_is_one_of_its_models_own_rules():
    strays = {}
    for mode in VISUALIZER_MODE_IDS:
        own = set(visualizer_slice_model(mode).own_rules)
        for row in require_mode_settings(mode).entries:
            if isinstance(row, Custom) and set(row.keys) - own:
                strays[(mode, row.name)] = sorted(set(row.keys) - own)
    assert not strays, "a Custom row names keys its model does not declare as its own"


def test_every_scene3d_key_is_exactly_one_tier_or_feature_key():
    canonical = require_canonical_default(SCENE3D_SECTION)
    tiers = {"detail", *SCENE3D_FAMILIES.values(), *(scene3d_entry_key(mode) for mode in VISUALIZER_MODE_IDS)}
    features = {scene3d_feature_key(mode, feature)
                for mode in VISUALIZER_MODE_IDS for feature, _recipe in mode_quality_features(mode)}
    assert not tiers & features, "a key would be both a tier and a feature"
    assert not [key for key in canonical if (key in tiers) + (key in features) != 1], "neither a tier nor a feature"


def test_every_key_of_a_widget_with_a_spec_is_declared_once_by_it():
    assert WIDGET_SETTINGS
    for widget_id, spec in WIDGET_SETTINGS.items():
        assert len(spec.keys) == len(set(spec.keys)), f"{widget_id}: declared more than once"
        assert set(spec.keys) == set(require_canonical_default(f"widgets.{widget_id}")), widget_id
        assert set(spec.sizes) <= {control.key for control in spec.page_controls}, widget_id


#: The widgets whose settings are still written by hand in five places. The list only gets shorter: whoever gives one its
#: spec takes it out, and a new widget begins with a spec (Docs/Guides/10_WIDGET_GUIDELINES.md, "Its settings").
BY_HAND = {"abandonment_issues", "achievement_pulse", "clock", "feeds", "friend_pulse", "gmail", "media", "reddit", "steam",
           "steam_progress", "weather"}
#: What all widgets share, and the Visualizer, whose modes have their own specs.
NO_WIDGET = {"custom_layout", "custom_layout_restore", "family_activation", "global", "layout_slots", "monitor_bindings",
             "shadows", "spotify_visualizer"}


def test_a_new_widget_declares_its_settings_once():
    """Asked of the names of the sections alone: ``clock2`` is one of the clocks, ``feeds_news_world`` one of the feeds."""
    sections = {name for name, value in require_canonical_default("widgets").items() if isinstance(value, Mapping)}
    families = {"feeds" if name.startswith("feeds_") else name.rstrip("0123456789") for name in sections}
    assert families - NO_WIDGET - set(WIDGET_SETTINGS) == BY_HAND
