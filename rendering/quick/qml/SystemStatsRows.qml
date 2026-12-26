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

    // The card's own colours, on a ground they read on at 4.5:1 or better over any picture (Docs/Reference/
    // System_Stats_Widget.md 9.1). On the card that is its opaque fill. Bare, each row is a dark section of its own in
    // every theme, dark enough over pure white; an ink that still falls short there (a light theme's) gives way to white.
    readonly property color fill: onCard ? systemStatsModel.tileColor : "#d9000000"
    readonly property color plain: onCard ? systemStatsModel.textColor : "#ffffffff"
    readonly property color text: readable(systemStatsModel.textColor)
    readonly property color smallText: {
        const paler = Qt.rgba(text.r, text.g, text.b, 0.88)
        return contrast(paler) >= 4.5 ? paler : text
    }
    // The brightest the row can come out as: over white, or on the card's fill.
    readonly property var ground: {
        const base = onCard ? systemStatsModel.cardFillColor : Qt.rgba(1.0, 1.0, 1.0, 1.0)
        return [base.r + (fill.r - base.r) * fill.a, base.g + (fill.g - base.g) * fill.a,
                base.b + (fill.b - base.b) * fill.a]
    }
    function contrast(ink) {
        const a = SurfaceContrast.luminance(ground[0] + (ink.r - ground[0]) * ink.a, ground[1] + (ink.g - ground[1]) * ink.a,
                                            ground[2] + (ink.b - ground[2]) * ink.a)
        const b = SurfaceContrast.luminance(ground[0], ground[1], ground[2])
        return (Math.max(a, b) + 0.05) / (Math.min(a, b) + 0.05)
    }
    function readable(ink) {
        const full = Qt.rgba(ink.r, ink.g, ink.b, 1.0)
        return contrast(full) >= 4.5 ? full : plain
    }
    // The outline is what shows a bare row on a black picture: the theme's, or where that is too dark to be seen a pale
    // one. A theme without outlines has none here either.
    readonly property color outline: {
        const own = systemStatsModel.headerBorderColor
        return onCard || own.a <= 0.0 || contrast(own) >= 3.0 ? own : Qt.rgba(1.0, 1.0, 1.0, 0.5)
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
        border.color: rows.outline
        border.width: rows.outline.a > 0.0 ? Math.max(1.0 / rows.pixelRatio, rows.px(1.8)) : 0.0
        textColor: rows.text
        smallTextColor: rows.smallText
        labelColor: rows.readable(accentColor)
        trackColor: rows.onCard ? rows.systemStatsModel.trackColor : "#40ffffff"
        trackEdgeColor: rows.onCard ? rows.systemStatsModel.metricBorderColor : "transparent"
        trackFillColor: rows.onCard ? accentColor : rows.readable(accentColor)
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
