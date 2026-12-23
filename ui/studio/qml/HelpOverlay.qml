// Help overlay: what each workspace is for and the gestures this mode supports (from its capabilities).
import QtQuick
import QtQuick.Controls.Basic as C

Rectangle {
    id: helpOverlay
    objectName: "helpOverlay"
    property bool open: false
    anchors.fill: parent
    visible: open
    z: 100
    color: "#b3000000"
    MouseArea { anchors.fill: parent; onClicked: helpOverlay.open = false; onWheel: function(w) { w.accepted = true } }
    property var gestures: []        // [icon, what, how] each
    property string intro: ""
    property string tabsTitle: "Workspaces"
    Rectangle {
        anchors.centerIn: parent
        width: Math.min(parent.width - 48, 680)
        height: Math.min(parent.height - 48, helpColumn.implicitHeight + 48)
        radius: 10
        color: shell.cPanel
        border.width: shell.cardBorder; border.color: shell.cOutline
        MouseArea { anchors.fill: parent }       // clicks inside do not close
        C.ScrollView {
            id: helpScroll
            anchors.fill: parent; anchors.margins: 24
            clip: true
            contentWidth: availableWidth
            C.ScrollBar.horizontal.policy: C.ScrollBar.AlwaysOff     // unseen, it took the clicks of the last row
            Column {
                id: helpColumn
                width: helpScroll.availableWidth
                spacing: 10
                Row {
                    spacing: 10
                    StudioIcon { name: "help"; width: 22; height: 22; color: shell.cAccent }
                    Text { text: "How the " + studio.title + " Works"; color: shell.cText
                           font.pixelSize: shell.fontBase + 4; font.bold: true }
                }
                Text { width: parent.width; wrapMode: Text.Wrap; color: shell.cDim; font.pixelSize: shell.fontBase
                       text: helpOverlay.intro }
                Text { text: helpOverlay.tabsTitle; color: shell.cText; font.bold: true; font.pixelSize: shell.fontBase + 1
                       topPadding: 6 }
                Repeater {
                    model: studio.workspaces
                    delegate: Row {
                        spacing: 12
                        width: helpColumn.width
                        StudioIcon { name: modelData.icon || ""; width: 18; height: 18; color: shell.cAccent }
                        Text { text: modelData.title; width: 110; color: shell.cText; font.bold: true
                               font.pixelSize: shell.fontBase }
                        Text { width: parent.width - 150; wrapMode: Text.Wrap; color: shell.cDim
                               font.pixelSize: shell.fontBase; text: modelData.help || "" }
                    }
                }
                Text { text: "Gestures"; color: shell.cText; font.bold: true; font.pixelSize: shell.fontBase + 1
                       topPadding: 6 }
                Repeater {
                    model: helpOverlay.gestures
                    delegate: Row {
                        objectName: "helpGesture"
                        spacing: 12
                        width: helpColumn.width
                        StudioIcon { name: modelData[0]; width: 18; height: 18; color: shell.cAccent }
                        Text { text: modelData[1]; width: 160; color: shell.cText; font.pixelSize: shell.fontBase
                               wrapMode: Text.Wrap }
                        Text { width: parent.width - 200; wrapMode: Text.Wrap; color: shell.cDim
                               font.pixelSize: shell.fontBase; text: modelData[2] }
                    }
                }
                Text { text: "Hover any control for its explanation. Esc or F1 closes this help."
                       color: shell.cDim; font.pixelSize: shell.fontBase - 1; topPadding: 6 }
            }
        }
        StudioButton { anchors.right: parent.right; anchors.top: parent.top; anchors.margins: 10
                       icon: "close"; iconSize: 16; width: 30; height: 28; tip: "Close help (Esc)"
                       onClicked: helpOverlay.open = false }
    }
}
