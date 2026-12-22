// One row of the Theme Studio's lists: a bucket, a group's name, a part, a colour or a place a colour is used.
import QtQuick

Item {
    id: row
    objectName: "themeRow"
    property string kind: ""
    property string rowId: ""
    property string title: ""
    property string icon: ""
    property bool isOpen: false
    property var now: ({})
    signal picked()
    readonly property bool bucket: kind === "bucket"
    readonly property bool named: kind === "group"
    readonly property bool leaf: kind === "part" || kind === "use"
    readonly property bool selected: now.selected === true
    height: bucket ? 36 : named ? 26 : kind === "set" ? 34 : 28
    Accessible.role: named ? Accessible.StaticText : Accessible.Button
    Accessible.name: title

    Rectangle {
        visible: !row.named
        anchors.fill: parent
        anchors.topMargin: row.leaf ? 1 : 3; anchors.bottomMargin: row.leaf ? 1 : 3
        anchors.leftMargin: row.leaf ? 12 : 0
        radius: 6
        color: row.selected ? shell.cAccentSoft : mouse.containsMouse ? shell.cRaised
               : row.leaf ? "transparent" : shell.accentA(0.05)
        border.width: row.leaf && !row.selected ? 0 : row.leaf ? 1 : shell.cardBorder
        border.color: row.selected ? shell.cAccent : shell.cOutlineSoft
    }
    Row {
        id: before
        x: row.bucket ? 8 : row.kind === "set" ? 8 : row.named ? 14 : 22
        anchors.verticalCenter: parent.verticalCenter
        spacing: 8
        StudioIcon { visible: row.bucket || row.kind === "set"; name: row.isOpen ? "chevron-down" : "chevron-right"
                     width: 14; height: 14; color: shell.cDim; anchors.verticalCenter: parent.verticalCenter }
        StudioIcon { visible: row.icon !== ""; name: row.icon; width: 16; height: 16; color: shell.cAccent
                     anchors.verticalCenter: parent.verticalCenter }
        Rectangle {                     // whether this place changes with the colour
            objectName: "useTick"
            visible: row.kind === "use"
            width: 16; height: 16; radius: 4; anchors.verticalCenter: parent.verticalCenter
            color: row.now.used === true ? shell.cAccent : "transparent"
            border.width: row.now.used === true ? 0 : 1.5; border.color: shell.cOutline
            StudioIcon { anchors.centerIn: parent; visible: row.now.used === true; name: "check"; width: 12; height: 12
                         stroke: 2.4; color: shell.cAccentText }
        }
        Swatch { visible: row.kind === "set"; width: 26; height: 20; colours: row.now.swatches || []
                 anchors.verticalCenter: parent.verticalCenter }
    }
    Text {
        id: titleText
        anchors.verticalCenter: parent.verticalCenter
        x: before.x + before.width + (before.width > 0 ? 8 : 0)
        width: after.x - x - 8
        elide: Text.ElideRight
        text: row.now.title || row.title
        color: row.named ? shell.cDim : shell.cText
        font.pixelSize: row.named ? shell.fontBase - 2 : row.leaf ? shell.fontBase - 1 : shell.fontBase
        font.bold: !row.leaf && !row.named
    }
    Row {
        id: after
        anchors.right: parent.right; anchors.rightMargin: 10
        anchors.verticalCenter: parent.verticalCenter
        spacing: 8
        Rectangle {                     // changed since the Studio opened
            objectName: "changedMark"
            visible: row.now.changed === true
            width: 7; height: 7; radius: 3.5; color: shell.cAccent; anchors.verticalCenter: parent.verticalCenter
        }
        Text { visible: text !== ""; anchors.verticalCenter: parent.verticalCenter
               text: row.bucket ? (row.now.count || "") : (row.now.text || "")
               color: shell.cDim; font.pixelSize: shell.fontBase - 2
               font.italic: row.kind === "part" && row.now.own !== true }
        Swatch { visible: row.leaf && colours.length > 0; colours: row.leaf ? (row.now.swatches || []) : []
                 faint: row.kind === "part" && row.now.own !== true; anchors.verticalCenter: parent.verticalCenter }
    }
    MouseArea { id: mouse; anchors.fill: parent; hoverEnabled: true; enabled: !row.named
                cursorShape: Qt.PointingHandCursor; onClicked: row.picked() }
}
