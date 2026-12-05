"""``visualizer_live_check --setting`` reaches a Visualizer mode's spec'd settings through the Custom authority."""
import json

from core.settings.visualizer_mode_settings import require_mode_settings
from core.settings.visualizer_presets import resolve_visualizer_activation_payload
from tools.visualizer_live_check import VISUALIZER_SECTION, _prepare_profile, split_mode_settings


def test_setting_of_a_mode_spec_key_is_routed_to_the_custom_overrides_not_the_preset_slot():
    """A key written beside a curated slot was replaced at activation while the log said applied. Derived from the
    spec; no preset value is read. Other keys stay plain persisted settings; mode ``none`` routes nothing."""
    key = next(control.key for control in require_mode_settings("shockwave_grid").controls)
    other = ("widgets.spotify_visualizer.enabled", False)
    rest, merged = split_mode_settings("shockwave_grid", [(key, 1), (VISUALIZER_SECTION + key, 2), other], {"x": 0})
    assert merged == {"x": 0, key: 2} and rest == [other]
    rest, merged = split_mode_settings("none", [(key, 1)], {})
    assert merged == {} and rest == [(key, 1)]


def test_a_routed_setting_survives_activation_in_the_prepared_profile(tmp_path):
    key = next(control.key for control in require_mode_settings("shockwave_grid").controls
               if type(control).__name__ == "Toggle")
    appdata = tmp_path / "source"
    (appdata / "SRPSS").mkdir(parents=True)
    (appdata / "SRPSS_MC").mkdir()
    (appdata / "SRPSS_MC/settings_v2.json").write_text(json.dumps(
        {"snapshot": {"widgets": {"spotify_visualizer": {"mode": "shockwave_grid"}}}}))
    # The value the slot would draw (whatever it is), and its opposite as the requested one.
    drawn = resolve_visualizer_activation_payload({"mode": "shockwave_grid"}, mode="shockwave_grid").resolved_config
    wanted = not drawn.get(key)
    _, overrides = split_mode_settings("shockwave_grid", [(key, wanted)], {})
    root = _prepare_profile(tmp_path / "run", "shockwave_grid", 1, overrides, appdata_root=appdata)
    raw = json.loads((root / "SRPSS_Dashboard/settings_v3.visualizer.json").read_text())["snapshot"]["widgets"]["spotify_visualizer"]
    assert resolve_visualizer_activation_payload(raw, mode="shockwave_grid").resolved_config[key] == wanted
