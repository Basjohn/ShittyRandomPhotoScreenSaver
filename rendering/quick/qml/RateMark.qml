import QtQuick

// The arrow of a rate ("\u2193 2.40 MB/s"), as heavy as the figures it stands beside: many fonts have no bold arrow of their
// own and borrow a hairline. A child of the ShadowedText that draws the figures; it takes their ink, size and shadow.
ShadowedText {
    required property string figure
    // The figures start at the left and the arrow follows them, or it stands before right-aligned ones.
    property bool toTheRight: false
    readonly property real drawnSize: parent.glyphs.fontInfo.pixelSize
    objectName: "rateMark"
    visible: text.length > 0
    text: /^[\u2191\u2193] /.test(figure) ? figure[0] : ""
    x: toTheRight ? parent.glyphs.contentWidth + drawnSize * 0.25
        : parent.width - parent.glyphs.contentWidth - drawnSize * 0.25 - width
    height: parent.height
    width: Math.ceil(implicitWidth)
    verticalAlignment: parent.verticalAlignment
    font.family: "Inter"
    font.bold: true
    font.pixelSize: Math.max(1, drawnSize)
    color: parent.color
    shadowEnabled: parent.shadowEnabled
    shadowSoft: parent.shadowSoft
    shadowColor: parent.shadowColor
    shadowOffsetX: parent.shadowOffsetX
    shadowOffsetY: parent.shadowOffsetY
}
