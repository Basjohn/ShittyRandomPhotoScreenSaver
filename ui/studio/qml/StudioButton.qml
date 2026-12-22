import QtQuick
import QtQuick.Controls.Basic as C

Rectangle {
    id: btn
    property string text: ""
    property string tip: ""
    property bool primary: false
    property bool checked: false
    property bool enabledState: true
    property int textSize: shell.fontBase
    property string icon: ""
    property int iconSize: 18
    signal clicked()
    implicitWidth: Math.max(34, (icon !== "" ? iconSize + (text !== "" ? 8 : 0) : 0) + label.implicitWidth + 22)
    implicitHeight: 30
    radius: 5
    opacity: enabledState ? 1.0 : 0.45
    color: checked ? shell.cAccentSoft : (mouse.containsMouse && enabledState ? shell.cRaised : shell.cPanel)
    border.width: 1
    border.color: checked || primary ? shell.cAccent : shell.cOutlineSoft
    activeFocusOnTab: true
    Accessible.role: Accessible.Button
    Accessible.name: text || tip
    Row {
        anchors.centerIn: parent
        spacing: 8
        StudioIcon { visible: btn.icon !== ""; name: btn.icon; width: btn.iconSize; height: btn.iconSize
                     anchors.verticalCenter: parent.verticalCenter
                     color: btn.primary ? shell.cAccent : shell.cText; filled: btn.icon === "play" }
        Text {
            id: label
            visible: text !== ""
            anchors.verticalCenter: parent.verticalCenter
            text: btn.text
            color: btn.checked ? shell.cText : (btn.primary ? shell.cAccent : shell.cText)
            font.pixelSize: btn.textSize
            font.bold: btn.checked
        }
    }
    MouseArea {
        id: mouse
        anchors.fill: parent
        hoverEnabled: true
        cursorShape: Qt.PointingHandCursor
        onClicked: if (btn.enabledState) { btn.forceActiveFocus(); btn.clicked() }
    }
    Keys.onReturnPressed: if (enabledState) clicked()
    Keys.onSpacePressed: if (enabledState) clicked()
    SelectionGlow { visible: btn.checked || (btn.primary && mouse.containsMouse && btn.enabledState); spread: 2 }
    FocusRing { visible: btn.activeFocus }
    C.ToolTip.visible: mouse.containsMouse && btn.tip !== ""
    C.ToolTip.text: btn.tip
    C.ToolTip.delay: 500
}
