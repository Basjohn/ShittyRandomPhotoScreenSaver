// The segmented bar of the Studio's tabs (`studio.workspaces`).
import QtQuick
import SRPSS.StudioChrome 1.0

Item {
    width: parent.width; height: 52
    StudioFrame {                     // the segmented bar the tabs sit in, with its cast
        objectName: "tabStripFrame"
        x: (parent.width - tabRow.width - 8) / 2; y: (parent.height - 42) / 2
        width: tabRow.width + 8 + shell.shadowX; height: 42 + shell.shadowY
        radius: 9; strokeWidth: shell.cardBorder
        surfaceColor: Qt.darker(shell.cPanel, 1.15)
        strokeColor: shell.cOutlineSoft
        shadowColor: shell.cShadow; shadowX: shell.shadowX; shadowY: shell.shadowY
    }
    Row {
        id: tabRow
        // As wide as the mock's, narrower where the window cannot hold them all (then without their icons).
        readonly property real tabWidth: Math.min(196, (parent.width - 28) / Math.max(1, studio.workspaces.length) - 2)
        anchors.centerIn: parent
        spacing: 2
        Repeater {
            model: studio.workspaces
            delegate: Rectangle {
                id: tab
                readonly property bool current: studio.workspace === modelData.id
                width: tabRow.tabWidth; height: 34; radius: 7
                color: current ? shell.cAccentSoft : (tabMouse.containsMouse ? shell.cRaised : "transparent")
                gradient: current ? currentTabFill : null
                border.width: current ? 1 : 0
                border.color: shell.cAccent
                SelectionGlow { visible: tab.current; spread: 2 }
                activeFocusOnTab: true
                Accessible.role: Accessible.PageTab
                Accessible.name: modelData.title
                Row {
                    anchors.centerIn: parent
                    spacing: 8
                    StudioIcon { name: modelData.icon || ""; width: 18; height: 18
                                 visible: modelData.icon !== "" && tab.width >= 132
                                 color: tab.current ? shell.cAccent : shell.cDim; anchors.verticalCenter: parent.verticalCenter }
                    Text { text: modelData.title; color: shell.cText; anchors.verticalCenter: parent.verticalCenter
                           font.pixelSize: shell.fontBase + 1; font.bold: tab.current }
                }
                MouseArea { id: tabMouse; anchors.fill: parent; hoverEnabled: true
                            cursorShape: Qt.PointingHandCursor; onClicked: studio.setWorkspace(modelData.id) }
                Keys.onSpacePressed: studio.setWorkspace(modelData.id)
                FocusRing { visible: tab.activeFocus }
            }
        }
    }

    Gradient {
        id: currentTabFill
        GradientStop { position: 0.0; color: Qt.lighter(shell.cAccentSoft, 1.35) }
        GradientStop { position: 1.0; color: shell.cAccentSoft }
    }
}
