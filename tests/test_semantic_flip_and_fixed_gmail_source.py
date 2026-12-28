"""Low-cost source ownership gates for the Sept 19 editor recovery.

These are not substitutes for actual Qt geometry/interaction gates in the family
suites. They protect the stated causal design without introducing mock state.
"""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
QML = ROOT / 'rendering' / 'quick' / 'qml'


def source(name: str) -> str:
    return (QML / name).read_text(encoding='utf-8')


def test_media_positioner_only_owns_flow_slots_and_never_child_edit_offsets():
    media = source('MediaPresentation.qml')
    column = media.split('Item {\n                id: metadata', 1)[1].split(
        '            Rectangle {\n                id: artworkFrame', 1
    )[0]
    assert 'objectName: "mediaMetadataFlowSlot"' in column
    assert 'objectName: "mediaPlaybackStateFlowSlot"' in column
    assert 'height: trackMetadata.implicitHeight' in column
    assert 'playbackState.implicitHeight : 0.0' in column
    assert 'y: trackMetadataSlot.height + (height > 0.0 ? mediaRoot.metadataSpacing : 0.0)' in column
    assert 'height: implicitHeight' in column
    assert 'MediaMetadataColumn {\n                        id: trackMetadata' in column
    assert 'ShadowedText {\n                        id: playbackState' in column
    assert 'x: mediaRoot.childOffsetX("metadata")' in column
    assert 'y: mediaRoot.childOffsetY("metadata")' in column
    assert 'y: mediaRoot.childOffsetY("playback_state")' in column
    # The movable children have flow-slot parents. The slots are a single
    # explicit authored flow, independent of the editable child offsets.
    assert column.index('id: trackMetadataSlot') < column.index('id: trackMetadata\n')
    assert column.index('id: playbackStateSlot') < column.index('id: playbackState\n')


def test_lock_is_edit_only_and_separator_grip_uses_existing_move_gesture():
    qml = source('CustomLayoutOverlay.qml')
    assert 'id: thinChildMoveGrip' in qml
    assert 'childRoleFrame.height < 28.0' in qml
    assert 'childRoleFrame.width < 44.0' in qml
    assert 'z: childRoleFrame.thinMoveTarget ? 5 : 2' in qml
    assert 'customLayoutOverlay.sessionModel.beginChildMove(' in qml
    assert 'customLayoutOverlay.sessionModel.moveChild(' in qml
    assert 'id: childEditLockMark' in qml
    assert 'scale: 0.9' in qml
    assert 'childEditingLocked = !childEditingLocked' in qml
    assert 'editFrame.toggleChildEditLock()' in qml
    assert 'Timer {' not in qml
