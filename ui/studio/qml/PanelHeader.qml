// A dashboard panel's title bar (mock): accent icon, title, a dim subtitle after a dash.
import QtQuick

Item {
    property string icon: ""
    property string title: ""
    property string subtitle: ""
    width: parent ? parent.width : 0
    height: 40
    Row {
        x: 14; anchors.verticalCenter: parent.verticalCenter
        spacing: 10
        StudioIcon { name: parent.parent.icon; visible: parent.parent.icon !== ""; width: 20; height: 20
                     color: shell.cAccent; anchors.verticalCenter: parent.verticalCenter }
        Text { id: headerTitle; text: parent.parent.title; color: shell.cText; font.pixelSize: shell.fontBase + 2
               font.bold: true; anchors.verticalCenter: parent.verticalCenter
               width: Math.min(implicitWidth, parent.parent.width - 60); elide: Text.ElideRight }
        Text { visible: parent.parent.subtitle !== ""; text: "–  " + parent.parent.subtitle; color: shell.cDim
               font.pixelSize: shell.fontBase + 1; anchors.verticalCenter: parent.verticalCenter
               width: Math.max(0, Math.min(implicitWidth, parent.parent.width - headerTitle.width - 70))
               elide: Text.ElideRight }
    }
    Rectangle { anchors.bottom: parent.bottom; x: 1; width: parent.width - 2; height: 1; color: shell.cOutlineSoft }
}
