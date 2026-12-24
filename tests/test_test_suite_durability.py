"""Repository-level guard against accidental test-suite authority duplication."""
from __future__ import annotations

from pathlib import Path

from tools.test_durability_audit import (
    _TRANSITION_CATALOG_TOKENS, audit_test_file, audit_tests,
)


def _rules(tmp_path: Path, source: str) -> set[str]:
    path = tmp_path / "test_probe.py"
    path.write_text(source, encoding="utf-8")
    return {finding.rule for finding in audit_test_file(path)}


def test_test_suite_has_no_blocking_authority_copy_smells() -> None:
    findings = audit_tests()
    assert not findings, "\n" + "\n".join(item.render() for item in findings)


def test_audit_detects_copied_canonical_default_literal(tmp_path: Path) -> None:
    rules = _rules(
        tmp_path,
        '''\nfrom core.settings.default_contract import require_canonical_default\n\ndef test_bad():\n    assert require_canonical_default("widgets.clock.position") == "Top Right"\n''',
    )
    assert "canonical-default-literal" in rules


def test_audit_detects_large_extensible_catalog_copies(tmp_path: Path) -> None:
    # Eight current transition names copied into a literal, as a hand-copied catalog would be.
    copied = ", ".join(repr(name) for name in sorted(_TRANSITION_CATALOG_TOKENS)[:8])
    rules = _rules(
        tmp_path,
        '''\ndef test_bad_catalogs():\n    modes = {\n        "spectrum": 1, "oscilloscope": 2, "sphere": 3,\n        "bubble": 4, "devcurve": 5,\n    }\n'''
        f"    transitions = [{copied}]\n    assert modes and transitions\n",
    )
    assert "visualizer-catalog-literal" in rules
    assert "transition-catalog-literal" in rules


def test_audit_allows_semantic_subsets_and_fixture_literals(tmp_path: Path) -> None:
    rules = _rules(
        tmp_path,
        '''\ndef test_fixture():\n    payload = {"position": "Top Right", "monitor": "2"}\n    assert payload["position"] == "Top Right"\n    modes_under_test = ("bubble", "spectrum")\n    assert "bubble" in modes_under_test\n''',
    )
    assert not rules


def test_exact_value_marker_documents_intentional_catalog_pin(tmp_path: Path) -> None:
    rules = _rules(
        tmp_path,
        '''\ndef test_protocol_catalog():\n    # EXACT-VALUE INVARIANT: frozen compatibility protocol enumerates these legacy ids.\n    legacy = ("spectrum", "oscilloscope", "sphere", "bubble", "devcurve")\n    assert legacy\n''',
    )
    assert "visualizer-catalog-literal" not in rules


def test_audit_rejects_documentation_prose_as_runtime_oracle(tmp_path: Path) -> None:
    rules = _rules(
        tmp_path,
        '''\nfrom pathlib import Path\nROOT = Path(__file__).parent\n\ndef test_bad_doc_oracle():\n    text = (ROOT / "Docs" / "Guardrails" / "Policy.md").read_text(encoding="utf-8")\n    assert "runtime must do the thing" in text\n''',
    )
    assert "documentation-prose-oracle" in rules


def test_audit_does_not_confuse_markdown_path_inputs_with_prose_oracles(tmp_path: Path) -> None:
    rules = _rules(
        tmp_path,
        '''\ndef test_path_semantics():\n    assert workflow_default_selected("Docs/Current_Plan.md") is True\n''',
    )
    assert "documentation-prose-oracle" not in rules


def test_generated_document_content_can_be_an_explicit_product_invariant(tmp_path: Path) -> None:
    rules = _rules(
        tmp_path,
        '''\nfrom pathlib import Path\nROOT = Path(__file__).parent\n\ndef test_generated_doc():\n    text = (ROOT / "Docs" / "Generated.md").read_text(encoding="utf-8")\n    # DOCUMENT-CONTENT INVARIANT: generated API table is itself a shipped artifact.\n    assert "Generated API" in text\n''',
    )
    assert "documentation-prose-oracle" not in rules


def test_audit_follows_transitive_canonical_snapshot_aliases(tmp_path: Path) -> None:
    rules = _rules(
        tmp_path,
        '''\nfrom core.settings.defaults_snapshot_builder import build_defaults_snapshot\n\ndef test_bad_alias():\n    payload = build_defaults_snapshot()\n    widgets = payload["widgets"]\n    media = widgets["media"]\n    assert media["spotify_volume_track_color"] == [35, 35, 35, 255]\n''',
    )
    assert "canonical-snapshot-literal" in rules


def test_audit_rejects_raw_canonical_defaults_pinned_to_artistic_literal(tmp_path: Path) -> None:
    rules = _rules(tmp_path, '''
from core.settings.default_contract import get_raw_default_settings

def test_bad():
    defaults = get_raw_default_settings()
    visualizer = defaults['widgets']['spotify_visualizer']
    assert visualizer['sphere_spin_direction'] == 'Default'
''')
    assert 'canonical-snapshot-literal' in rules


def test_audit_rejects_named_curated_theme_artistic_value_golden(tmp_path: Path) -> None:
    rules = _rules(tmp_path, '''
from pathlib import Path
import json
ROOT = Path(__file__).resolve().parent

def test_bad_theme():
    theme = json.loads((ROOT / 'themes' / 'named-art.srappearance').read_text())
    assert theme['widgets']['colors']['card.border'] == [15, 20, 30, 255]
''')
    assert 'named-shipped-theme-art-oracle' in rules


def test_audit_allows_test_owned_theme_round_trip(tmp_path: Path) -> None:
    rules = _rules(tmp_path, '''
def test_theme(tmp_path):
    spec = {'colors': {'card.border': [15, 20, 30, 255]}}
    theme = tmp_path / 'synthetic.srappearance'
    theme.write_text(serialize(spec))
    assert deserialize(theme.read_text()) == spec
''')
    assert not rules


def test_audit_rejects_finite_canonical_monitor_catalog(tmp_path):
    rules = _rules(tmp_path, """
def test_default_route():
    widgets = get_default_settings()["widgets"]
    card = widgets["clock"]
    assert str(card["monitor"]) in {"ALL", "1", "2", "3"}
""")
    assert "canonical-monitor-catalog" in rules


def test_audit_keeps_fixture_routes_and_semantic_schema_checks(tmp_path):
    rules = _rules(tmp_path, """
def test_schema():
    widgets = get_default_settings()["widgets"]
    card = widgets["clock"]
    route = str(card["monitor"]).strip()
    assert route.upper() == "ALL" or (route.isdecimal() and int(route) > 0)
    assert card["display_mode"] in {"digital", "analog"}
    fixture = {"monitor": "2"}
    assert str(fixture["monitor"]) in {"1", "2"}
""")
    assert not rules


def test_monitor_guard_tracks_scalar_alias(tmp_path):
    rules = _rules(tmp_path, """
def test_bad_alias():
    widgets = get_default_settings()["widgets"]
    card = widgets["clock"]
    route = str(card["monitor"]).strip()
    assert route in {"ALL", "1", "2", "3"}
""")
    assert "canonical-monitor-catalog" in rules


def test_monitor_guard_retires_fixture_reassignment(tmp_path):
    rules = _rules(tmp_path, """
def test_fixture():
    widgets = get_default_settings()["widgets"]
    card = widgets["clock"]
    card = {"monitor": "2"}
    route = str(card["monitor"]).strip()
    assert route in {"1", "2"}
""")
    assert not rules


def test_monitor_guard_ignores_nonoracle_membership(tmp_path):
    rules = _rules(tmp_path, """
def test_conditional():
    widgets = get_default_settings()["widgets"]
    card = widgets["clock"]
    if str(card["monitor"]) in {"1", "2"}:
        exercise_selected_display(card)
""")
    assert not rules


def test_monitor_guard_retires_authored_mapping_field(tmp_path):
    rules = _rules(tmp_path, """
def test_fixture_field():
    card = get_default_settings()["widgets"]["clock"]
    alias = card
    alias["monitor"] = "2"
    assert str(card["monitor"]) in {"1", "2"}
""")
    assert not rules


def test_audit_rejects_nested_direct_canonical_accessor_default_pin(tmp_path: Path) -> None:
    rules = _rules(tmp_path, '''
from core.settings.defaults import get_default_settings

def test_bad():
    assert get_default_settings()["widgets"]["media"]["bg_opacity"] == 0.3
''')
    assert "canonical-snapshot-literal" in rules


def test_audit_rejects_parsed_shipped_defaults_pin(tmp_path: Path) -> None:
    rules = _rules(tmp_path, '''
import ast

def test_bad():
    tree = ast.parse(read("core/settings/default_settings.py"))
    default = next(n.value for n in tree.body if n.targets[0].id == "DEFAULT_SETTINGS")
    defaults = ast.literal_eval(default)
    assert defaults["widgets"]["media"]["width"] == 120
''')
    assert "canonical-snapshot-literal" in rules


def test_audit_rejects_pins_through_parsed_default_helper(tmp_path: Path) -> None:
    rules = _rules(tmp_path, '''
import ast

def default_widgets():
    tree = ast.parse(read("core/settings/default_settings.py"))
    default = next(n.value for n in tree.body if n.targets[0].id == "DEFAULT_SETTINGS")
    return ast.literal_eval(default)["widgets"]

def test_bad():
    assert default_widgets()["achievement_pulse"]["progress_circle_material"] is False
''')
    assert "canonical-snapshot-literal" in rules


def test_audit_allows_fixture_authored_exact_presentation_setting(tmp_path: Path) -> None:
    rules = _rules(tmp_path, '''
def test_fixture():
    sample = {"progress_circle_material": False}
    assert save_and_reload(sample)["progress_circle_material"] is False
''')
    assert "canonical-snapshot-literal" not in rules


def test_audit_rejects_copied_current_default_from_source_text(tmp_path: Path) -> None:
    rules = _rules(tmp_path, '''
def test_bad():
    defaults = read("core/settings/default_settings.py")
    assert "'bg_opacity': 0.3" in defaults
''')
    assert "authored-default-source-string" in rules


def test_audit_rejects_copied_current_default_in_canonical_json(tmp_path: Path) -> None:
    rules = _rules(tmp_path, '''
import json

def test_bad():
    defaults = json.dumps(build_defaults_snapshot())
    assert '"show_online_count": true' in defaults.lower()
''')
    assert "authored-default-source-string" in rules


def test_audit_allows_default_schema_presence_check(tmp_path: Path) -> None:
    rules = _rules(tmp_path, '''
def test_schema():
    defaults = read("core/settings/default_settings.py")
    assert "'show_online_count':" in defaults
''')
    assert "authored-default-source-string" not in rules


def test_audit_blocks_current_qml_material_recipe_oracle(tmp_path: Path) -> None:
    rules = _rules(tmp_path, '''
def test_bad():
    qml = source("rendering/quick/qml/AchievementPulsePresentation.qml")
    assert "legibilityPanel: true" in qml
    assert "tintAlphaScale: 0.65" in qml
''')
    assert "mutable-presentation-recipe-pin" in rules


def test_audit_blocks_live_uncontrolled_recipe_property_value(tmp_path: Path) -> None:
    rules = _rules(tmp_path, '''
def test_bad(material):
    assert material.property("legibilityPanel") is False
''')
    assert "mutable-presentation-recipe-pin" in rules


def test_audit_allows_explicit_test_owned_recipe_property(tmp_path: Path) -> None:
    rules = _rules(tmp_path, '''
def test_good(material):
    material.setProperty("legibilityPanel", False)
    assert material.property("legibilityPanel") is False
    authored_fixture = "tintAlphaScale: 0.65"
    assert "tintAlphaScale: 0.65" in authored_fixture
''')
    assert "mutable-presentation-recipe-pin" not in rules
