// One row of a `StudioMenu`: something to do, or (`icon: "check"` with `dim`) something that is on or off.
import QtQuick
import QtQuick.Controls.Basic as C

Rectangle {
    id: action
    property string text: ""
    property string tip: ""
    property string icon: ""
    property color iconColour: shell.cDim
    property real iconOpacity: 1
    signal picked()
    height: visible ? 30 : 0
    radius: 6
    color: mouse.containsMouse || activeFocus ? shell.cAccentSoft : "transparent"
    activeFocusOnTab: visible
    Accessible.role: Accessible.MenuItem
    Accessible.name: text
    Row {
        x: 8; anchors.verticalCenter: parent.verticalCenter; spacing: 10
        StudioIcon { name: action.icon; width: 14; height: 14; color: action.iconColour; opacity: action.iconOpacity
                     anchors.verticalCenter: parent.verticalCenter }
        Text { text: action.text; color: shell.cText; font.pixelSize: shell.fontBase - 1
               anchors.verticalCenter: parent.verticalCenter }
    }
    MouseArea { id: mouse; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor
                onClicked: action.picked() }
    Keys.onSpacePressed: picked()
    Keys.onReturnPressed: picked()
    C.ToolTip.visible: mouse.containsMouse && tip !== ""
    C.ToolTip.text: tip
    C.ToolTip.delay: 500
}
