import QtQuick

// The rows of the System Stats card over the fullscreen Visualizer (ExpandedVisualizerOverlays.qml): the card's own row
// (SystemStatsRow.qml), its model and its order, one under the other. The caller gives the box and the scale.
Item {
    id: rows
    objectName: "expandedOverlaySystemStatsRows"
    required property var systemStatsModel
    // They stand on the card's own fill; otherwise on the bare Visualizer.
    property bool onCard: true
    // How much of its place, and of its strength, the GPU's row has while it comes or goes.
    property real gpuPlace: 0.0
    property real gpuPresence: 0.0
    property real rowGap: 9.0
    readonly property int before: systemStatsModel.enabledMetricCount
    readonly property real shares: Math.max(1.0, before + gpuPlace)
    readonly property real rowHeight: (height - rowGap * (shares - 1.0)) / shares
    readonly property real step: rowHeight + rowGap
    transformOrigin: Item.TopLeft

    // On the card the rows are the card's. Without it they are white on a dark wash, tracks included, as the other
    // overlays' text is white: a light theme's dark accents could not be read there.
    component StatsRow: SystemStatsRow {
        systemStatsModel: rows.systemStatsModel
        width: rows.width
        rowHeight: rows.rowHeight
        flipped: rows.systemStatsModel.customChildGeometry.header !== undefined
            && rows.systemStatsModel.customChildGeometry.header.alignment === "right"
        strokeWidth: 1.8 / rows.scale
        textColor: rows.onCard ? rows.systemStatsModel.textColor : "#ffffffff"
        mutedTextColor: rows.onCard ? rows.systemStatsModel.mutedTextColor : "#d9ffffff"
        labelColor: rows.onCard ? accentColor : "#ffffffff"
        fillColor: rows.onCard ? rows.systemStatsModel.tileColor : "#8c000000"
        edgeColor: rows.onCard ? rows.systemStatsModel.headerBorderColor : "transparent"
        trackColor: rows.onCard ? rows.systemStatsModel.trackColor : "#40ffffff"
        trackEdgeColor: rows.onCard ? rows.systemStatsModel.metricBorderColor : "transparent"
        trackFillColor: rows.onCard ? accentColor : "#ffffffff"
        textShadowEnabled: !rows.onCard || rows.systemStatsModel.textShadowEnabled
        textShadowSoft: rows.onCard && rows.systemStatsModel.textShadowSoft
        textShadowColor: rows.onCard ? rows.systemStatsModel.textShadowColor : "#a6000000"
        textShadowOffsetX: rows.onCard ? rows.systemStatsModel.textShadowOffsetX : 0.0
        textShadowOffsetY: rows.onCard ? rows.systemStatsModel.textShadowOffsetY : 1.5
    }
    StatsRow {
        objectName: "expandedOverlayStatsCpu"
        objectPrefix: "expandedOverlayStatsCpu"
        visible: rows.systemStatsModel.showCpu
        metricLabel: "CPU LOAD"
        metricValue: rows.systemStatsModel.cpuValue
        metricDetail: rows.systemStatsModel.cpuDetail
        metricPercent: rows.systemStatsModel.cpuPercent
        accentColor: rows.systemStatsModel.cpuAccentColor
    }
    StatsRow {
        objectName: "expandedOverlayStatsMemory"
        objectPrefix: "expandedOverlayStatsMemory"
        visible: rows.systemStatsModel.showMemory
        y: (rows.systemStatsModel.showCpu ? 1 : 0) * rows.step
        metricLabel: "MEMORY"
        metricValue: rows.systemStatsModel.ramValue
        metricDetail: rows.systemStatsModel.ramDetail
        metricPercent: rows.systemStatsModel.ramPercent
        accentColor: rows.systemStatsModel.ramAccentColor
    }
    StatsRow {
        objectName: "expandedOverlayStatsUptime"
        objectPrefix: "expandedOverlayStatsUptime"
        visible: rows.systemStatsModel.showUptime
        y: (rows.before - (rows.systemStatsModel.showNetwork ? 1 : 0) - 1) * rows.step
        metricLabel: "UPTIME"
        metricValue: rows.systemStatsModel.uptimeValue
        metricDetail: rows.systemStatsModel.uptimeDetail
        metricPercent: 0.0
        accentColor: rows.systemStatsModel.uptimeAccentColor
        showTrack: false
    }
    StatsRow {
        objectName: "expandedOverlayStatsNetwork"
        objectPrefix: "expandedOverlayStatsNetwork"
        visible: rows.systemStatsModel.showNetwork
        y: (rows.before - 1) * rows.step
        metricLabel: "NETWORK"
        metricValue: rows.systemStatsModel.networkValue
        metricDetail: rows.systemStatsModel.networkDetail
        metricPercent: 0.0
        accentColor: rows.systemStatsModel.networkAccentColor
        showTrack: false
    }
    StatsRow {
        objectName: "expandedOverlayStatsGpu"
        objectPrefix: "expandedOverlayStatsGpu"
        visible: opacity > 0.0
        opacity: rows.gpuPresence
        rowShare: rows.gpuPlace
        y: rows.before * rows.step
        metricLabel: "GPU LOAD"
        metricValue: rows.systemStatsModel.gpuValue
        metricDetail: rows.systemStatsModel.gpuDetail
        metricPercent: rows.systemStatsModel.gpuPercent
        accentColor: rows.systemStatsModel.gpuAccentColor
    }
}
