import QtQuick
import "SurfaceContrast.js" as SurfaceContrast
import "SystemStatsRowOrder.js" as RowOrder

// The rows of the System Stats card over the fullscreen Visualizer (ExpandedVisualizerOverlays.qml): the card's model and
// its order, in rows made for this place (SystemStatsCompactRow.qml), each a section of its own. The caller gives the
// width, the unit (card units to pixels) and, where the user set one, a height the rows share.
Item {
    id: rows
    objectName: "expandedOverlaySystemStatsRows"
    required property var systemStatsModel
    // They stand on the card's own fill; otherwise on the bare Visualizer.
    property bool onCard: false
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
    readonly property real places: RowOrder.total(order, gpuPlace)
    readonly property real ownHeight: RowOrder.total(order, gpuPlace, id => px(RowOrder.compactSizes[id]) + gap) - gap
    // Height given beyond their own is shared evenly.
    readonly property real given: setHeight > 0.0 ? Math.max(0.0, setHeight - ownHeight) / Math.max(1.0, places) : 0.0
    function rowHeight(id) { return Math.floor((px(RowOrder.compactSizes[id]) + given) * pixelRatio) / pixelRatio }
    implicitHeight: Math.max(1.0, ownHeight)

    // Text reads at 4.5:1 or better on any ground (Docs/Reference/System_Stats_Widget.md 9.1): bare, white on a wash
    // that is dark enough over white; on the card, whose fill is opaque there, the theme's inks, and the body ink where
    // an accent would fall short on the row's own fill.
    readonly property color fill: onCard ? systemStatsModel.tileColor : "#b3000000"
    readonly property color text: onCard ? systemStatsModel.textColor : "#ffffffff"
    readonly property color smallText: Qt.rgba(text.r, text.g, text.b, 0.88)
    readonly property var ground: {
        const base = systemStatsModel.cardFillColor, tile = systemStatsModel.tileColor
        return [base.r + (tile.r - base.r) * tile.a, base.g + (tile.g - base.g) * tile.a,
                base.b + (tile.b - base.b) * tile.a]
    }
    function readable(ink) {
        const a = SurfaceContrast.luminance(ink.r, ink.g, ink.b)
        const b = SurfaceContrast.luminance(ground[0], ground[1], ground[2])
        return (Math.max(a, b) + 0.05) / (Math.min(a, b) + 0.05) >= 4.5 ? Qt.rgba(ink.r, ink.g, ink.b, 1.0)
                                                                        : systemStatsModel.textColor
    }

    component StatsRow: SystemStatsCompactRow {
        id: statsRow
        required property string rowId
        property color accentColor: "#ffffffff"
        objectName: objectPrefix
        visible: rows.order.indexOf(rowId) >= 0
        width: rows.width
        rowHeight: rows.rowHeight(rowId)
        y: RowOrder.before(rows.order, rowId, rows.gpuPlace, id => rows.rowHeight(id) + rows.gap)
        flipped: rows.systemStatsModel.customChildGeometry.header !== undefined
            && rows.systemStatsModel.customChildGeometry.header.alignment === "right"
        unit: rows.unit
        pixelRatio: rows.pixelRatio
        fontFamily: rows.systemStatsModel.fontFamily
        color: rows.fill
        border.color: rows.onCard ? rows.systemStatsModel.headerBorderColor : "transparent"
        border.width: rows.onCard ? 1.8 : 0.0
        textColor: rows.text
        smallTextColor: rows.smallText
        labelColor: rows.onCard ? rows.readable(accentColor) : "#ffffffff"
        trackColor: rows.onCard ? rows.systemStatsModel.trackColor : "#40ffffff"
        trackEdgeColor: rows.onCard ? rows.systemStatsModel.metricBorderColor : "transparent"
        trackFillColor: rows.onCard ? accentColor : "#ffffffff"
        // A dark shadow helps light text only; dark text is read without one.
        shadowEnabled: SurfaceContrast.luminance(rows.text.r, rows.text.g, rows.text.b) > 0.3
    }
    StatsRow {
        rowId: "cpu"
        objectPrefix: "expandedOverlayStatsCpu"
        label: "CPU LOAD"
        value: rows.systemStatsModel.cpuValue
        percent: rows.systemStatsModel.cpuPercent
        showTrack: true
        accentColor: rows.systemStatsModel.cpuAccentColor
    }
    StatsRow {
        rowId: "gpu"
        objectPrefix: "expandedOverlayStatsGpu"
        visible: rows.order.indexOf(rowId) >= 0 && opacity > 0.0
        opacity: rows.gpuPresence
        rowShare: rows.gpuPlace
        label: "GPU LOAD"
        value: rows.systemStatsModel.gpuValue
        percent: rows.systemStatsModel.gpuPercent
        showTrack: true
        accentColor: rows.systemStatsModel.gpuAccentColor
    }
    StatsRow {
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
        rowId: "uptime"
        objectPrefix: "expandedOverlayStatsUptime"
        label: "UPTIME"
        value: rows.systemStatsModel.uptimeValue
        accentColor: rows.systemStatsModel.uptimeAccentColor
    }
    StatsRow {
        rowId: "network"
        objectPrefix: "expandedOverlayStatsNetwork"
        label: "NETWORK"
        value: rows.systemStatsModel.networkValue
        pairedValue: rows.systemStatsModel.networkUpValue
        accentColor: rows.systemStatsModel.networkAccentColor
    }
}
