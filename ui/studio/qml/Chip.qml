import QtQuick

Rectangle {
    id: chip
    property string text: ""
    property bool selected: false
    signal picked()
    implicitWidth: chipLabel.implicitWidth + 20
    implicitHeight: 26
    radius: 13
    color: selected ? shell.cAccentSoft : (chipMouse.containsMouse ? shell.cRaised : "transparent")
    border.width: selected ? 2 : 1
    border.color: selected ? shell.cAccent : shell.cOutlineSoft
    activeFocusOnTab: true
    Accessible.role: Accessible.RadioButton
    Accessible.name: text
    Accessible.checked: selected
    Text {
        id: chipLabel
        anchors.centerIn: parent
        text: chip.text
        color: shell.cText
        font.pixelSize: shell.fontBase - 1
        font.bold: chip.selected
    }
    MouseArea { id: chipMouse; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor
                onClicked: { chip.forceActiveFocus(); chip.picked() } }
    Keys.onReturnPressed: picked()
    Keys.onSpacePressed: picked()
    SelectionGlow { visible: chip.selected; spread: 2 }
    FocusRing { visible: chip.activeFocus; radius: 15 }
}
