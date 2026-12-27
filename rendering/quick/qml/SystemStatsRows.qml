import QtQuick
import "SystemStatsRowOrder.js" as RowOrder

// The rows of the System Stats card over the fullscreen Visualizer (ExpandedVisualizerOverlays.qml): the card's model and
// its order, in rows made for this place (SystemStatsCompactRow.qml), each a section of its own. The caller gives the
// width, the unit (card units to pixels) and, where the user set one, a height the rows share.
Item {
    id: rows
    objectName: "expandedOverlaySystemStatsRows"
    required property var systemStatsModel
    // The overlay they stand in (ExpandedOverlaySlot.qml). With its Card on they are the sections of that card.
    // Without it each section is a card of its own: the same fill, border, corners and shadow.
    required property Item slot
    readonly property bool onCard: slot.cardOn
    // How much of its place, and of its strength, the GPU's row has while it comes or goes.
    property real gpuPlace: 0.0
    property real gpuPresence: 0.0
    property real unit: 1.0
    property real pixelRatio: 1.0
    // The height the user gave them (0: their own).
    property real setHeight: 0.0

    readonly property var order: systemStatsModel.rowOrder
    function px(length) { return Math.round(length * unit * pixelRatio) / pixelRatio }
    readonly property real gap: px(RowOrder.compactGap)
    function ownSize(id) { return px(RowOrder.compactSizes[id]) + gap }
    readonly property real ownHeight: RowOrder.total(order, gpuPlace, ownSize) - gap
    readonly property real leastHeight: px(RowOrder.compactSizes[order.find(id => id !== "gpu" || gpuPlace > 0.0)] || 1.0)
    // A set height below their own has room for whole rows from the top, at least one; the others leave, from the end,
    // as on the card. A device pixel a row is rounding, not a lack of room.
    readonly property int fitting: {
        if (setHeight <= 0.0)
            return order.length
        const room = setHeight + gap + order.length / pixelRatio
        let bottom = 0.0
        for (let index = 0; index < order.length; ++index) {
            const taken = bottom + (order[index] === "gpu" ? gpuPlace : 1.0) * ownSize(order[index])
            if (bottom > 0.0 && taken > room)
                return index
            bottom = taken
        }
        return order.length
    }
    // How much of each row is there while it comes or goes for want of room.
    readonly property var fits: ({"cpu": cpuRow.fit, "gpu": gpuRow.fit, "memory": memoryRow.fit,
                                  "uptime": uptimeRow.fit, "network": networkRow.fit})
    // Height beyond what they need is shared evenly, so they always fill the set box.
    readonly property real given: setHeight > 0.0
        ? Math.max(0.0, setHeight + gap - RowOrder.total(order, gpuPlace, id => fits[id] * ownSize(id)))
            / Math.max(1.0, RowOrder.total(order, gpuPlace, id => fits[id])) : 0.0
    function rowHeight(id) { return Math.floor((px(RowOrder.compactSizes[id]) + given) * pixelRatio) / pixelRatio }
    implicitHeight: Math.max(1.0, ownHeight)

    readonly property color text: slot.stage.cardTextColor
    // A section is low, so its corners are held to its height, and on the card its border is finer than the card's.
    // Round with or without a border.
    readonly property real corner: Math.min(slot.stage.cornerRadius, rowHeight("uptime") * 0.36)
    readonly property real edge: slot.edgeWidth > 0.0
        ? Math.max(1.0 / pixelRatio, onCard ? Math.min(slot.edgeWidth, px(2.4)) : slot.edgeWidth) : 0.0

    component StatsRow: SystemStatsCompactRow {
        id: statsRow
        required property string rowId
        property color accentColor: "#ffffffff"
        objectName: objectPrefix
        property real fit: rows.order.indexOf(rowId) < rows.fitting ? 1.0 : 0.0
        Behavior on fit { enabled: rows.slot.visible
            NumberAnimation { duration: 420; easing.type: Easing.OutCubic } }
        visible: rows.order.indexOf(rowId) >= 0 && opacity > 0.0
        opacity: fit
        rowShare: fit
        width: rows.width
        rowHeight: rows.rowHeight(rowId)
        y: RowOrder.before(rows.order, rowId, rows.gpuPlace, id => rows.fits[id] * (rows.rowHeight(id) + rows.gap))
        flipped: rows.systemStatsModel.customChildGeometry.header !== undefined
            && rows.systemStatsModel.customChildGeometry.header.alignment === "right"
        unit: rows.unit
        pixelRatio: rows.pixelRatio
        fontFamily: rows.systemStatsModel.fontFamily
        backgroundColor: rows.onCard ? rows.systemStatsModel.tileColor : rows.slot.adjustedCardColor
        borderColor: rows.onCard ? rows.systemStatsModel.headerBorderColor : rows.slot.stage.borderColor
        borderWidth: rows.edge
        cornerRadius: rows.corner
        shadowEnabled: !rows.onCard && rows.slot.stage.cardShadowEnabled
        shadowColor: rows.slot.stage.cardShadowColor
        shadowBlur: rows.slot.cardShadowBlur
        shadowOffsetX: rows.slot.stage.cardShadowOffsetX
        shadowOffsetY: rows.slot.stage.cardShadowOffsetY
        textColor: rows.text
        smallTextColor: Qt.rgba(rows.text.r, rows.text.g, rows.text.b, rows.text.a * 0.85)
        labelColor: accentColor
        trackColor: rows.systemStatsModel.trackColor
        trackEdgeColor: rows.systemStatsModel.metricBorderColor
        trackFillColor: accentColor
        textShadowEnabled: rows.systemStatsModel.textShadowEnabled
    }
    StatsRow {
        id: cpuRow
        rowId: "cpu"
        objectPrefix: "expandedOverlayStatsCpu"
        label: "CPU LOAD"
        value: rows.systemStatsModel.cpuValue
        percent: rows.systemStatsModel.cpuPercent
        showTrack: true
        accentColor: rows.systemStatsModel.cpuAccentColor
    }
    StatsRow {
        id: gpuRow
        rowId: "gpu"
        objectPrefix: "expandedOverlayStatsGpu"
        opacity: rows.gpuPresence * fit
        rowShare: rows.gpuPlace * fit
        label: "GPU LOAD"
        value: rows.systemStatsModel.gpuValue
        percent: rows.systemStatsModel.gpuPercent
        showTrack: true
        accentColor: rows.systemStatsModel.gpuAccentColor
    }
    StatsRow {
        id: memoryRow
        rowId: "memory"
        objectPrefix: "expandedOverlayStatsMemory"
        label: "MEMORY"
        value: rows.systemStatsModel.ramValue
        detail: rows.systemStatsModel.ramDetail
        percent: rows.systemStatsModel.ramPercent
        showTrack: true
        accentColor: rows.systemStatsModel.ramAccentColor
    }
    StatsRow {
        id: uptimeRow
        rowId: "uptime"
        objectPrefix: "expandedOverlayStatsUptime"
        label: "UPTIME"
        value: rows.systemStatsModel.uptimeValue
        accentColor: rows.systemStatsModel.uptimeAccentColor
    }
    StatsRow {
        id: networkRow
        rowId: "network"
        objectPrefix: "expandedOverlayStatsNetwork"
        label: "NETWORK"
        value: rows.systemStatsModel.networkValue
        pairedValue: rows.systemStatsModel.networkUpValue
        accentColor: rows.systemStatsModel.networkAccentColor
    }
}
