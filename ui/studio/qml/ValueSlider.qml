// A compact slider whose shown value follows the bridge except while it is being dragged.
import QtQuick

Item {
    id: vs
    objectName: "valueSlider"
    property string propId: ""
    property string label: ""
    property real from: 0
    property real to: 1
    property real value: 0
    property bool integer: false
    // An arrow key moves a count by one; a whole number shown as a share (an opacity) by a hundredth of it.
    property bool counts: integer
    property int decimals: 2
    property real dragValue: 0
    // An edit the preview follows only on release (the engine re-analyses it once, when the drag ends).
    property bool releaseOnly: false
    // The value a small mark on the track points at (a mode's recommended start); none: no mark.
    property var recommended: undefined
    // A tool setting (the brush's radius, strength...): set on the bridge directly, never a saved edit.
    property string toolName: ""
    property bool dropped: false            // Esc ended the drag; the held pointer moves nothing more
    readonly property bool dragging: area.pressed && !dropped
    readonly property real shown: dragging ? dragValue : value
    function frac(v) { return to > from ? Math.max(0, Math.min(1, (v - from) / (to - from))) : 0 }
    function valueAt(x) {
        var v = from + Math.max(0, Math.min(1, (x - 7) / Math.max(1, width - 14))) * (to - from)
        return integer ? Math.round(v) : v
    }
    function step(sign, coarse) {
        var s = counts ? 1 : (to - from) / (coarse ? 10 : 100)
        var next = Math.max(from, Math.min(to, value + sign * s))
        if (toolName !== "") studio.setBrushValue(toolName, next)
        else studio.commitValue(propId, 0, next)
    }
    implicitHeight: 22
    activeFocusOnTab: true
    Accessible.role: Accessible.Slider
    Accessible.name: label
    Rectangle {                        // track, filled with the accent up to the value
        anchors.verticalCenter: parent.verticalCenter
        x: 7; width: parent.width - 14; height: 6; radius: 3
        color: shell.cTrack
        Rectangle {
            width: Math.max(parent.height, parent.width * vs.frac(vs.shown)); height: parent.height; radius: 3
            gradient: Gradient {
                orientation: Gradient.Horizontal
                GradientStop { position: 0.0; color: Qt.darker(shell.cAccent, 1.7) }
                GradientStop { position: 1.0; color: shell.cAccent }
            }
        }
    }
    Rectangle {                        // the recommended value: a tick through the track, under the handle
        objectName: "recommendedMark"
        visible: typeof vs.recommended === "number"
        x: 7 + (vs.width - 14) * vs.frac(visible ? vs.recommended : vs.from) - width / 2
        anchors.verticalCenter: parent.verticalCenter
        width: 2; height: 14; radius: 1
        color: shell.cText
    }
    Rectangle {                        // knob halo while hovered / dragged
        x: 7 + (vs.width - 14) * vs.frac(vs.shown) - width / 2
        anchors.verticalCenter: parent.verticalCenter
        width: 26; height: 26; radius: 13
        color: shell.cGlowSoft
        visible: vs.dragging || area.containsMouse
    }
    Rectangle {                        // handle
        x: 7 + (vs.width - 14) * vs.frac(vs.shown) - width / 2
        anchors.verticalCenter: parent.verticalCenter
        width: 16; height: 16; radius: 8
        color: vs.dragging ? shell.cText : Qt.lighter(shell.cRaised, 1.4)
        border.width: 2
        border.color: vs.activeFocus ? shell.cFocus : shell.cAccent
    }
    Text {                             // a held edit says so while it is dragged
        objectName: "releaseHint"
        visible: vs.dragging && vs.releaseOnly
        anchors.right: parent.right; anchors.rightMargin: 7
        anchors.bottom: parent.top; anchors.bottomMargin: -4
        text: "Updates On Release"
        color: shell.cDim; font.pixelSize: shell.fontBase - 3
    }
    MouseArea {
        id: area
        anchors.fill: parent
        hoverEnabled: true
        cursorShape: Qt.PointingHandCursor
        // The panel scrolls (a Flickable): without this, any vertical wobble past the drag threshold hands the
        // press to the scroll view mid-drag and the slider lets go (operator, 6 Nov: "snap out of being dragged").
        preventStealing: true
        onPressed: function(mouse) {
            vs.forceActiveFocus(); vs.dropped = false
            vs.dragValue = vs.valueAt(mouse.x)
            if (vs.toolName !== "") { studio.setBrushValue(vs.toolName, vs.dragValue); return }
            studio.beginEdit(vs.propId, vs.label)
            studio.previewValue(vs.propId, 0, vs.dragValue)
        }
        onPositionChanged: function(mouse) {
            if (!vs.dragging) return
            vs.dragValue = vs.valueAt(mouse.x)
            if (vs.toolName !== "") { studio.setBrushValue(vs.toolName, vs.dragValue); return }
            studio.previewValue(vs.propId, 0, vs.dragValue)
        }
        onReleased: if (vs.toolName === "" && !vs.dropped) studio.endEdit()
        onCanceled: if (vs.toolName === "" && !vs.dropped) studio.cancelEdit()
    }
    Keys.onLeftPressed: function(e) { step(-1, e.modifiers & Qt.ShiftModifier); e.accepted = true }
    Keys.onRightPressed: function(e) { step(1, e.modifiers & Qt.ShiftModifier); e.accepted = true }
    Keys.onEscapePressed: if (dragging && toolName === "") { dropped = true; studio.cancelEdit() }
}
