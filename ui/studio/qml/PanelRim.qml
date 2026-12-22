// Panel finish: a faint accent rim, a 1 px ring just outside a main panel's border (the lit top edge fading
// down is its frame's surfaceTopColor). A panel that clips gets its rim beside it (panel: the panel), as it gets
// its frame: inside the clip only the rim's corner arcs survived, bright corners on dark edges (operator, 7 Dec).
import QtQuick

Rectangle {
    property Item panel: parent
    readonly property bool beside: panel !== parent
    objectName: "panelRim"
    visible: panel ? panel.visible : false
    x: (beside && panel ? panel.x : 0) - 1
    y: (beside && panel ? panel.y : 0) - 1
    width: (panel ? panel.width : 0) + 2
    height: (panel ? panel.height : 0) + 2
    radius: (panel && panel.radius || 0) + 1
    color: "transparent"
    border.width: 1
    border.color: shell.accentA(0.22)
    z: -1
}
