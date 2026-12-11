"""The Studio's schematic card caption formats each role by its control type (13.2): a switch role reads on/off
and never reaches ``toFixed`` (the evidence log's ``Property 'toFixed' of object false`` TypeError).

Builds the real shell through the alignment tests' harness; nothing is rendered or shown."""
import pytest
from PySide6.QtCore import QCoreApplication
from PySide6.QtQml import QQmlEngine, QQmlExpression

from tests.test_studio_control_alignment import _items, studio_root  # noqa: F401  (fixture)
from ui.studio.registry import create_adapter, studio_modes
from ui.studio.schema import SWITCH


def _modes_with_switch_card():
    found = []
    for mode in studio_modes():
        schema = create_adapter(mode.mode_id).schema()
        if any(schema.find(pid).instrument == SWITCH for card in schema.cards for _role, pid in card.roles):
            found.append(mode.mode_id)
    return found


@pytest.mark.parametrize("mode", _modes_with_switch_card())
def test_card_caption_formats_switch_roles_without_a_type_error(studio_root, mode):
    root = studio_root(mode)
    checked = 0
    for workspace in studio_root.bridge.workspaces:      # each workspace builds its own groups' cards
        studio_root.bridge.setWorkspace(workspace["id"])
        for _ in range(40):
            QCoreApplication.processEvents()
        for card in _items(root, "studioSchematicCard"):
            spec = card.property("spec")
            kinds = spec.get("kinds") or {}
            if SWITCH not in kinds.values():
                continue
            assert set(kinds) == set(spec["roles"]) == set(spec["labels"])
            roles = "[" + ",".join(f'"{r}"' for r in kinds) + "]"
            expression = QQmlExpression(QQmlEngine.contextForObject(card), card, f"caption({roles})")
            text, failed = expression.evaluate()
            assert not failed, expression.error().description()
            assert isinstance(text, str) and (" on" in text or " off" in text), text
            checked += 1
    assert checked
