import QtQuick

Row {
    id: scalarRow
    property var row
    readonly property var rowActions: row.actions || []
    spacing: 8
    readonly property real naturalHeight: shell.rowHeight(scalarLabel, 28)     // its label follows the height given
    height: naturalHeight
    RowLabel { id: scalarLabel; text: row.label; icon: row.icon || ""; tip: row.tooltip; propId: row.id
               height: parent.height }
    ValueSlider {
        id: scalarSlider
        width: parent.width - 118 - 72 - 16 - shell.rowActionSlots * 30
        anchors.verticalCenter: parent.verticalCenter
        propId: row.id; label: row.label; from: row.min; to: row.max; integer: row.integer
        counts: row.integer && row.shownScale === 1
        releaseOnly: row.releaseOnly === true
        recommended: row.recommended
        value: studio.values[row.id] !== undefined ? studio.values[row.id] : row.min
    }
    // While dragged the readout follows the slider at once (the scene follows at the next frame).
    NumberField { objectName: "sliderValueField"; propId: row.id; anchors.verticalCenter: parent.verticalCenter
                  display: shell.fmt((scalarSlider.dragging ? scalarSlider.dragValue : studio.values[row.id])
                                     * row.shownScale, row.decimals, shell.unitFor(row, 9)) }
    Repeater {          // structural edits of this element (remove a node, reorder a lane)
        model: scalarRow.rowActions
        delegate: StudioButton { objectName: "rowAction"; icon: modelData.icon; iconSize: 14; width: 22
                                 height: 22; anchors.verticalCenter: parent.verticalCenter
                                 enabledState: modelData.enabled; tip: modelData.label
                                 + (modelData.tooltip !== "" ? "\n" + modelData.tooltip : "")
                                 onClicked: studio.runAction(modelData.id) }
    }
}
