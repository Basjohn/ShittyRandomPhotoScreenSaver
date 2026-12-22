// An Item, not a Row: a Row positions every visible child in sequence and ignores their x, which pushed the click
// area past the end of the text (the 6 Nov "Tilt Shift is unclickable": no switch row could be clicked).
import QtQuick
import QtQuick.Controls.Basic as C

Item {
    id: switchRow
    property var row
    readonly property bool on: studio.values[row.id] === true
    implicitHeight: 20
    height: 20
    Rectangle {
        id: track
        objectName: "checkBox"
        anchors.verticalCenter: parent.verticalCenter
        width: 20; height: 20; radius: 5
        color: on ? shell.cAccent : "transparent"
        border.width: on ? 0 : 1.5; border.color: shell.cOutline
        activeFocusOnTab: true
        Accessible.role: Accessible.CheckBox
        Accessible.name: row.label
        Accessible.checked: on
        StudioIcon { anchors.centerIn: parent; visible: switchRow.on; name: "check"; width: 14; height: 14
                     stroke: 2.4; color: shell.cAccentText }
        Keys.onSpacePressed: studio.commitValue(row.id, 0, !on)
        FocusRing { visible: track.activeFocus; radius: 7 }
    }
    Text { x: 30; anchors.verticalCenter: parent.verticalCenter; text: row.label; color: shell.cText
           font.pixelSize: shell.fontBase - 1; width: switchRow.width - 30; elide: Text.ElideRight }
    MouseArea { objectName: "switchHit"; anchors.fill: parent; cursorShape: Qt.PointingHandCursor
                hoverEnabled: true
                onClicked: studio.commitValue(row.id, 0, !switchRow.on)
                C.ToolTip.visible: containsMouse && row.tooltip !== ""
                C.ToolTip.text: row.tooltip
                C.ToolTip.delay: 600 }
}
