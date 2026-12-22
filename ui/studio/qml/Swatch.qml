// One value's colours in a small tile: side by side for a gradient, over a checked ground where one lets it through.
import QtQuick

Item {
    id: swatch
    objectName: "swatch"
    property var colours: []               // "#aarrggbb" each
    property bool faint: false             // not this part's own colour: it is shown, and drawn smaller
    implicitWidth: 18; implicitHeight: 18
    visible: colours.length > 0
    Rectangle {
        id: tile
        anchors.centerIn: parent
        width: parent.width - (swatch.faint ? 6 : 0); height: parent.height - (swatch.faint ? 6 : 0)
        radius: 4
        color: "#c8c8c8"
        clip: true
        Rectangle { x: 1; y: 1; width: parent.width / 2 - 1; height: parent.height / 2 - 1; color: "#686868"
                    topLeftRadius: 3 }
        Rectangle { x: parent.width / 2; y: parent.height / 2; width: parent.width / 2 - 1; height: parent.height / 2 - 1
                    color: "#686868"; bottomRightRadius: 3 }
        Row {
            anchors.fill: parent
            Repeater {
                model: swatch.colours
                delegate: Rectangle {
                    width: tile.width / swatch.colours.length; height: tile.height
                    color: modelData
                    topLeftRadius: index === 0 ? tile.radius : 0; bottomLeftRadius: topLeftRadius
                    topRightRadius: index === swatch.colours.length - 1 ? tile.radius : 0; bottomRightRadius: topRightRadius
                }
            }
        }
        Rectangle { anchors.fill: parent; radius: tile.radius; color: "transparent"
                    border.width: 1; border.color: shell.cOutline }
    }
}
