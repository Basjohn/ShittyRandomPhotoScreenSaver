// A soft accent halo around a selected / active element (mock's glowing selection).
import QtQuick

Rectangle {
    property real spread: 3
    anchors.fill: parent
    anchors.margins: -spread
    radius: (parent.radius || 0) + spread
    color: "transparent"
    border.width: spread
    border.color: shell.cGlowSoft
    z: -1
    Rectangle { anchors.fill: parent; anchors.margins: parent.spread - 1; radius: parent.radius - parent.spread + 1
                color: "transparent"; border.width: 1; border.color: shell.cGlow }
}
