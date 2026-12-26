import QtQuick

// One System Stats row over the fullscreen Visualizer (SystemStatsRows.qml): the card's readings in a row of its own
// for that place. Narrower than the card's row at the same type size, without the small print that never changes, and
// lower where it has no bar. Every length is given in the card's units and drawn on whole pixels (``px``), so a bar
// starts and ends on one.
OverlayCard {
    id: row
    padding: 0.0
    required property string objectPrefix
    required property string label
    required property string value
    // Small print under the name ("" for none), and a second number that pairs with the first ("" for none).
    property string detail: ""
    property string pairedValue: ""
    property real percent: 0.0
    property bool showTrack: false
    property real rowHeight: 0.0
    // How much of its place it holds while it comes or goes.
    property real rowShare: 1.0
    property bool flipped: false
    // Card units to pixels, and the pixels of one of ours.
    property real unit: 1.0
    property real pixelRatio: 1.0
    property string fontFamily: ""
    property color textColor: "#ffffffff"
    property color smallTextColor: textColor
    property color labelColor: textColor
    property color trackColor: "#40ffffff"
    property color trackEdgeColor: "transparent"
    property color trackFillColor: textColor
    property color textShadowColor: "#99000000"
    property bool textShadowEnabled: true

    function px(length) { return Math.round(length * unit * pixelRatio) / pixelRatio }
    readonly property real sidePadding: px(16.0)
    readonly property real trackHeight: Math.max(2.0 / pixelRatio, px(5.0))
    // The text stands in the middle of what the bar leaves.
    readonly property real textHeight: height / Math.max(0.01, rowShare)
        - (showTrack ? trackHeight + px(9.0) - px(3.0) : 0.0)

    height: Math.round(rowHeight * rowShare * pixelRatio) / pixelRatio
    clip: rowShare < 1.0

    component Run: ShadowedText {
        height: Math.ceil(implicitHeight)
        font.family: row.fontFamily
        font.bold: true
        color: row.textColor
        textFormat: Text.PlainText
        horizontalAlignment: row.flipped ? Text.AlignRight : Text.AlignLeft
        shadowEnabled: row.textShadowEnabled
        // Soft, one pixel down (a soft shadow stands at half its offset).
        shadowSoft: true
        shadowColor: row.textShadowColor
        shadowOffsetX: 0.0
        shadowOffsetY: 2.0
    }
    component Figure: Run {
        x: row.flipped ? row.sidePadding : row.width - row.sidePadding - width
        horizontalAlignment: row.flipped ? Text.AlignLeft : Text.AlignRight
        fontSizeMode: Text.HorizontalFit
        // An arrow before the figure is a mark of its own (RateMark).
        property string figure: ""
        text: figure.replace(/^[\u2191\u2193] /, "")
        RateMark { figure: parent.figure; toTheRight: row.flipped }
    }

    Run {
        id: nameText
        objectName: row.objectPrefix + "Label"
        x: row.flipped ? row.width - row.sidePadding - width : row.sidePadding
        y: Math.round((row.textHeight - height - (detailText.visible ? detailText.height : 0.0)) / 2.0)
        width: Math.ceil(implicitWidth)
        text: row.label
        color: row.labelColor
        font.pixelSize: Math.max(1, Math.round(15.0 * row.unit))
    }
    Run {
        id: detailText
        objectName: row.objectPrefix + "Detail"
        visible: row.detail.length > 0
        x: row.flipped ? row.width - row.sidePadding - width : row.sidePadding
        y: nameText.y + nameText.height
        width: Math.min(Math.ceil(implicitWidth), row.width - 2.0 * row.sidePadding - valueText.width)
        text: row.detail
        color: row.smallTextColor
        elide: Text.ElideRight
        font.bold: false
        font.pixelSize: Math.max(9, Math.round(14.0 * row.unit))
    }
    Figure {
        id: valueText
        objectName: row.objectPrefix + "Value"
        readonly property bool paired: row.pairedValue.length > 0
        y: Math.round((row.textHeight - height - (paired ? pairText.height : 0.0)) / 2.0)
        width: Math.min(Math.ceil(implicitWidth), row.width - 3.0 * row.sidePadding - nameText.width)
        figure: row.value
        font.pixelSize: Math.max(1, Math.round((paired ? 18.0 : 29.0) * row.unit))
    }
    Figure {
        id: pairText
        objectName: row.objectPrefix + "PairedValue"
        visible: valueText.paired
        y: valueText.y + valueText.height
        width: Math.min(Math.ceil(implicitWidth), row.width - 3.0 * row.sidePadding - nameText.width)
        figure: row.pairedValue
        font.pixelSize: valueText.font.pixelSize
    }
    Rectangle {
        id: track
        objectName: row.objectPrefix + "Track"
        visible: row.showTrack
        x: row.sidePadding
        y: row.height / Math.max(0.01, row.rowShare) - row.px(9.0) - height
        width: row.width - 2.0 * row.sidePadding
        height: row.trackHeight
        radius: height / 2.0
        color: row.trackColor
        border.color: row.trackEdgeColor
        border.width: 1.0
        Rectangle {
            objectName: row.objectPrefix + "TrackFill"
            readonly property real length: parent.width * Math.max(0.0, Math.min(100.0, row.percent)) / 100.0
            width: Math.round(length * row.pixelRatio) / row.pixelRatio
            height: parent.height
            radius: parent.radius
            color: row.trackFillColor
            Behavior on width { NumberAnimation { duration: 420; easing.type: Easing.OutCubic } }
        }
    }
}
