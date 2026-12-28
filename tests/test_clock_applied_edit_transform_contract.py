"""Import-free Clock Edit paint dependency contract.

The actual retained-scene mapping and performance-warning gate live in
``test_qtquick_clock_presentation.py``. These checks guard every Clock role
against falling back to early-notifying model inputs or non-bindable lists.
"""
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
QML = ROOT / "rendering" / "quick" / "qml"


def test_clock_mode_roles_keep_existing_variant_and_centered_face_contract():
    source = (QML / "ClockPresentation.qml").read_text(encoding="utf-8")
    assert 'if (_isDigital) {' in source
    assert '"roleId": "time_text", "target": digitalFace.customTimeTarget' in source
    assert '"roleId": "clock_face"' in source
    assert '"centeredResize": true' in source
    analog = (QML / "ClockAnalogueFace.qml").read_text(encoding="utf-8")
    assert 'id: faceCoreEditTarget' in analog
    assert 'opacity: 0.0' in analog
    assert 'origin.x: faceCoreEditTarget.width / 2.0' in analog
    assert 'origin.x: staticFace.centerX' in analog
    assert '"clock_face"' in analog
