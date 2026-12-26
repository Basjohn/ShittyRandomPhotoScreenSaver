import QtQuick

// One System Stats row: its name, its detail, its number and (where it has one) its track, in the widget's font and
// theme. The card (SystemStatsPresentation.qml) places it, sizes it and hands it the model's readings.
Rectangle {
    id: panel
    required property var systemStatsModel
    required property string objectPrefix
    required property string metricLabel
    required property string metricValue
    required property string metricDetail
    required property real metricPercent
    required property color accentColor
    property bool showTrack: true
    // How much of a whole row's place the row holds while it goes or comes.
    property real rowShare: 1.0
    property real rowHeight: 74.0
    // The number stands at the left and the names at the right.
    property bool flipped: false
    // The width of one line at the row's drawn size.
    property real strokeWidth: 1.0
    // The number's lane widens with a row wider than the authored card's.
    readonly property real valueLaneWidth: Math.min(
        190.0,
        118.0 + Math.max(0.0, width + 32.0 - 520.0) * 0.20
    )
    // One family-authored left/right rail projection for the painted metric
    // internals. No mirror transforms, scene lookup, polling or second layout authority.
    function metricRoleX(roleId, panelWidth, roleWidth) {
        if (roleId === "metric_labels" || roleId === "metric_details")
            return flipped ? panelWidth - 18.0 - roleWidth : 18.0
        if (roleId === "metric_values")
            return flipped ? 16.0 : panelWidth - 16.0 - valueLaneWidth
        // Tracks remain a full-width authored rail in either orientation.
        return 18.0
    }

    height: rowHeight * rowShare
    clip: rowShare < 1.0
    radius: 10.0
    color: systemStatsModel.tileColor
    // The runs below sit on this fill: their ink is judged on it with its row (ShadowedText).
    readonly property Item textLegibilityRow: panelLegibilityRow
    // The Feed tile's hairline (invisible under Borderless), not an accent-tinted stroke.
    border.color: systemStatsModel.headerBorderColor
    border.width: strokeWidth

    // On a surface material: one rounded row filling the panel (its fill is the
    // underlay), drawn over the panel fill and under the
    // text, concentric with the panel's corners. Inactive on Normal.
    LegibilityRow {
        id: panelLegibilityRow
        objectName: panel.objectPrefix + "LegibilityRow"
        readonly property real inset: panel.border.width + 2.0
        x: inset
        y: inset
        z: 0
        width: Math.max(0.0, panel.width - 2.0 * inset)
        height: Math.max(0.0, panel.height - 2.0 * inset)
        radius: Math.max(0.0, panel.radius - inset)
        primaryColor: panel.systemStatsModel.textColor
        secondaryColor: panel.systemStatsModel.mutedTextColor
        tertiaryColor: panel.accentColor
        underlayColor: panel.color
    }

    ShadowedText {
        id: nameText
        objectName: panel.objectPrefix + "Label"
        readonly property real baseY: Math.min(
            18.0, 9.0 + Math.max(0.0, panel.height - 72.0) * 0.10
        )
        readonly property real baseWidth: Math.max(
            180.0, parent.width - panel.valueLaneWidth - 54.0
        )
        x: panel.metricRoleX("metric_labels", panel.width, width)
        y: baseY + panel.nameShift
        width: Math.max(1.0, baseWidth)
        height: Math.max(1.0, 22.0)
        text: panel.metricLabel
        color: panel.accentColor
        font.family: panel.systemStatsModel.fontFamily
        font.pointSize: panel.systemStatsModel.fontSize * 0.80
        font.bold: true
        horizontalAlignment: panel.flipped
            ? Text.AlignRight : Text.AlignLeft
        verticalAlignment: Text.AlignVCenter
        elide: Text.ElideRight
        shadowEnabled: panel.systemStatsModel.textShadowEnabled
        shadowSoft: panel.systemStatsModel.textShadowSoft
        shadowColor: panel.systemStatsModel.textShadowColor
        shadowOffsetX: panel.systemStatsModel.textShadowOffsetX
        shadowOffsetY: panel.systemStatsModel.textShadowOffsetY
    }

    // A row without a bar has its text in the middle of its height.
    readonly property real nameShift: showTrack ? 0.0 : Math.max(0.0, (rowHeight - nameText.baseY - 22.0
        - detailText.baseY) / 2.0)
    // Where the name, the detail and the value end.
    readonly property real textBottom: detailText.y + detailText.height

    ShadowedText {
        id: detailText
        objectName: panel.objectPrefix + "Detail"
        readonly property real baseY: Math.min(
            parent.height - 31.0,
            31.0 + Math.max(0.0, panel.height - 72.0) * 0.30
        )
        readonly property real baseWidth: Math.max(
            100.0, parent.width - panel.valueLaneWidth - 54.0
        )
        x: panel.metricRoleX("metric_details", panel.width, width)
        y: baseY + panel.nameShift
        width: Math.max(1.0, baseWidth)
        height: Math.max(1.0, 22.0)
        text: panel.metricDetail
        color: panel.systemStatsModel.mutedTextColor
        font.family: panel.systemStatsModel.fontFamily
        font.pointSize: panel.systemStatsModel.fontSize * 0.70
        horizontalAlignment: panel.flipped
            ? Text.AlignRight : Text.AlignLeft
        verticalAlignment: Text.AlignVCenter
        elide: Text.ElideRight
        shadowEnabled: panel.systemStatsModel.textShadowEnabled
        shadowSoft: panel.systemStatsModel.textShadowSoft
        shadowColor: panel.systemStatsModel.textShadowColor
        shadowOffsetX: panel.systemStatsModel.textShadowOffsetX
        shadowOffsetY: panel.systemStatsModel.textShadowOffsetY
    }

    ShadowedText {
        objectName: panel.objectPrefix + "Value"
        readonly property real baseY: Math.min(
            17.0, 8.0 + Math.max(0.0, panel.height - 72.0) * 0.10
        )
        x: panel.metricRoleX("metric_values", panel.width, width)
        y: panel.showTrack ? baseY : (panel.rowHeight - height) / 2.0
        width: Math.max(1.0, panel.valueLaneWidth)
        height: Math.max(1.0, 37.0)
        text: panel.metricValue.replace(/^[\u2191\u2193] /, "")
        RateMark { figure: panel.metricValue; toTheRight: panel.flipped }
        color: panel.systemStatsModel.textColor
        font.family: panel.systemStatsModel.fontFamily
        font.pointSize: panel.systemStatsModel.fontSize * 1.58
        font.bold: true
        horizontalAlignment: !panel.flipped
            ? Text.AlignRight : Text.AlignLeft
        verticalAlignment: Text.AlignVCenter
        fontSizeMode: Text.HorizontalFit
        minimumPointSize: 9.0
        shadowEnabled: panel.systemStatsModel.textShadowEnabled
        shadowSoft: panel.systemStatsModel.textShadowSoft
        shadowColor: panel.systemStatsModel.textShadowColor
        shadowOffsetX: panel.systemStatsModel.textShadowOffsetX
        shadowOffsetY: panel.systemStatsModel.textShadowOffsetY
    }

    Rectangle {
        id: metricTrack
        objectName: panel.objectPrefix + "Track"
        readonly property real baseBottomMargin: Math.min(
            14.0, 8.0 + Math.max(0.0, panel.height - 72.0) * 0.08
        )
        readonly property real baseY: panel.height - baseBottomMargin - 6.0
        visible: panel.showTrack
        x: panel.metricRoleX("metric_tracks", panel.width, width)
        y: baseY
        width: Math.max(1.0, parent.width - 34.0)
        height: Math.max(1.0, 6.0)
        radius: height / 2.0
        color: panel.systemStatsModel.trackColor
        border.color: panel.systemStatsModel.metricBorderColor
        border.width: panel.strokeWidth

        Rectangle {
            width: Math.max(
                0.0,
                Math.min(parent.width, parent.width * panel.metricPercent / 100.0)
            )
            height: parent.height
            radius: parent.radius
            color: panel.accentColor

            Behavior on width {
                NumberAnimation {
                    duration: 420
                    easing.type: Easing.OutCubic
                }
            }
        }
    }
}
