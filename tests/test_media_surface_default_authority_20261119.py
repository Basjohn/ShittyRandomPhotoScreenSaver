"""Media transport surface must never introduce a second product-default authority.

This catches the runtime fallback regression detected by the
repository-wide defaults-authority audit. The choice is owned by widgets.global;
what an older profile said in Media's section is moved there at its load
(test_retired_widget_leaves.py).
"""
from __future__ import annotations

from pathlib import Path

from core.settings.default_contract import require_canonical_default
from core.settings.defaults_authority_audit import audit_defaults_authority


ROOT = Path(__file__).resolve().parents[1]


def test_media_transport_material_has_canonical_default() -> None:
    value = require_canonical_default("widgets.global.media_controls_surface_mode")
    assert isinstance(value, str)
    assert value.strip()


def test_media_transport_projection_uses_canonical_defaults() -> None:
    # The source check is intentionally global: a later settings refactor must
    # not relocate a second fallback into another presentation or save module.
    issues = audit_defaults_authority(ROOT)
    assert not issues, "\n".join(issue.render() for issue in issues)
