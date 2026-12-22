// A header's pill: what is being edited, and the menu of what can be done with it (`menu`, a `StudioMenu` inside it).
import QtQuick
import QtQuick.Controls.Basic as C

Rectangle {
    id: pill
    property string text: ""
    property string tip: ""
    property int textSize: shell.fontBase + 1
    property real widest: 400
    property bool interactive: true
    property var menu: null
    readonly property bool menuOpen: menu !== null && menu.opened
    function toggleMenu() { if (interactive) { if (menuOpen) menu.close(); else menu.open() } }
    height: 34
    width: Math.min(shown.implicitWidth + 52, widest)
    radius: 6
    color: mouse.containsMouse && interactive ? Qt.lighter(shell.cRaised, 1.15) : shell.cRaised
    border.width: menuOpen ? 2 : 1
    border.color: menuOpen ? shell.cAccent : shell.cOutline
    activeFocusOnTab: interactive
    Accessible.role: Accessible.ComboBox
    Row {
        anchors.centerIn: parent; spacing: 10
        Text { id: shown; text: pill.text; color: shell.cText; font.pixelSize: pill.textSize
               width: Math.min(implicitWidth, pill.width - 52); elide: Text.ElideRight
               anchors.verticalCenter: parent.verticalCenter }
        StudioIcon { name: "chevron-down"; width: 14; height: 14; color: shell.cDim; visible: pill.interactive
                     anchors.verticalCenter: parent.verticalCenter }
    }
    MouseArea { id: mouse; anchors.fill: parent; hoverEnabled: true
                cursorShape: pill.interactive ? Qt.PointingHandCursor : Qt.ArrowCursor
                onClicked: pill.toggleMenu() }
    Keys.onSpacePressed: toggleMenu()
    Keys.onReturnPressed: toggleMenu()
    Keys.onDownPressed: if (interactive) menu.open()
    FocusRing { visible: pill.activeFocus }
    C.ToolTip.visible: mouse.containsMouse && !menuOpen && tip !== ""
    C.ToolTip.text: tip
    C.ToolTip.delay: 600
}
