pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Effects

// A layout slot's cards in miniature, where the slot saved them: what its preview shows while the slot has no picture
// (``sketch_layout``, rendering/quick/layout_slot_preview.py). Each card has the theme's surface, border and corners and
// its header's logo and title; one without a header is told by a drawing. Built once a preview; nothing here moves.
Item {
    id: sketch

    property var cards: []
    property var look: ({})
    readonly property color ink: look.text || "white"
    readonly property color accent: look.accent || "white"
    readonly property color outline: look.border || "white"
    readonly property real corner: Math.max(0.0, (look.cornerRadius || 0.0) * 0.5)
    readonly property var drawings: ({
        "lines": rows, "player": player, "bars": bars, "analog": dial, "digital": digits, "weather": weather
    })

    function faded(colour, strength) {
        return Qt.rgba(colour.r, colour.g, colour.b, colour.a * strength)
    }

    Repeater {
        model: sketch.cards
        delegate: Card { }
    }

    component Card: Item {
        id: card
        required property var modelData
        readonly property bool bare: modelData.bare === true
        readonly property bool headed: modelData.drawing === "lines" || modelData.drawing === "player"
        x: Math.round(modelData.x * sketch.width)
        y: Math.round(modelData.y * sketch.height)
        width: Math.round(modelData.width * sketch.width)
        height: Math.round(modelData.height * sketch.height)

        RectangularShadow {
            visible: !card.bare && sketch.look.shadowEnabled === true
            anchors.fill: parent
            anchors.topMargin: 2.0
            anchors.leftMargin: 2.0
            anchors.rightMargin: -2.0
            anchors.bottomMargin: -2.0
            radius: sketch.corner
            blur: 7.0
            color: sketch.look.shadowColor || "transparent"
        }
        Rectangle {
            anchors.fill: parent
            visible: !card.bare
            radius: sketch.corner
            color: sketch.look.sketchCard || "black"
            border.color: sketch.faded(sketch.outline, 0.8)
            border.width: 1.25
        }
        Loader {
            anchors.fill: parent
            active: card.headed
            sourceComponent: Header {
                name: card.modelData.name
                logo: card.modelData.logo
            }
        }
        Drawing {
            modelData: card.modelData
            anchors.fill: parent
            anchors.topMargin: card.headed ? 33.0 : 0.0
            sourceComponent: sketch.drawings[card.modelData.drawing] || null
        }
    }

    // What a card is told by; the drawing reads its card's row from here.
    component Drawing: Loader {
        property var modelData: ({})
    }

    // The header's own pill: logo and title, at the card's top left.
    component Header: Item {
        id: header
        property string name: ""
        property string logo: ""
        Rectangle {
            id: pill
            x: 5.0
            y: Math.min(5.0, Math.max(0.0, (header.height - height) / 2.0))
            width: Math.min(title.x + title.implicitWidth + 6.0, header.width - 10.0)
            height: 21.0
            radius: Math.min(5.0, sketch.corner + 1.0)
            color: sketch.look.keyFill || "transparent"
            border.color: sketch.look.keyBorder || "transparent"
            border.width: 1.0
            Image {
                x: 5.0
                anchors.verticalCenter: parent.verticalCenter
                width: 14.0
                height: 14.0
                visible: header.logo !== ""
                source: header.logo
                sourceSize: Qt.size(56, 56)
                fillMode: Image.PreserveAspectFit
                mipmap: true
                asynchronous: true
            }
            Text {
                id: title
                x: header.logo !== "" ? 23.0 : 6.0
                width: pill.width - x - 5.0
                height: pill.height
                verticalAlignment: Text.AlignVCenter
                text: header.name.toUpperCase()
                font.family: "Inter"
                font.pixelSize: 13
                font.weight: Font.DemiBold
                fontSizeMode: Text.HorizontalFit
                minimumPixelSize: 9
                elide: Text.ElideRight
                textFormat: Text.PlainText
                color: sketch.look.keyText || "white"
            }
        }
    }

    Component {
        id: rows
        Item {
            id: list
            Repeater {
                model: Math.max(0, Math.floor((list.height - 6.0) / 13.0))
                delegate: Rectangle {
                    required property int index
                    x: 9.0
                    y: 3.0 + index * 13.0
                    width: (list.width - 18.0) * [0.92, 0.74, 0.86, 0.62, 0.8][index % 5]
                    height: 3.0
                    radius: 1.5
                    color: sketch.faded(sketch.ink, 0.26)
                }
            }
        }
    }

    // A player: the artwork at the right, the track's progress below.
    Component {
        id: player
        Item {
            id: media
            readonly property real whole: height + 33.0
            Rectangle {
                visible: media.whole > 60.0
                readonly property real side: Math.min(media.whole * 0.5, media.width * 0.3)
                x: media.width - side - 7.0
                y: 7.0 - 33.0
                width: side
                height: side
                radius: Math.min(4.0, sketch.corner)
                color: sketch.faded(sketch.ink, 0.16)
                border.color: sketch.faded(sketch.outline, 0.6)
                border.width: 1.0
            }
            Rectangle {
                visible: media.whole > 40.0
                x: 9.0
                y: media.height - 12.0
                width: media.width - 18.0
                height: 4.0
                radius: 2.0
                color: sketch.faded(sketch.ink, 0.2)
                Rectangle {
                    width: parent.width * 0.45
                    height: parent.height
                    radius: parent.radius
                    color: sketch.faded(sketch.accent, 0.9)
                }
            }
        }
    }

    // The Visualizer, over its card's whole width.
    Component {
        id: bars
        Item {
            id: visual
            readonly property int count: Math.max(7, Math.min(36, Math.round(width * 0.86 / 9.0)))
            readonly property real step: width * 0.86 / count
            Repeater {
                model: visual.count
                delegate: Rectangle {
                    required property int index
                    readonly property real swell: Math.sin(Math.PI * (index + 0.5) / visual.count)
                    x: visual.width * 0.07 + index * visual.step + (visual.step - width) / 2.0
                    y: visual.height * 0.84 - height
                    width: Math.max(2.0, Math.min(8.0, visual.step * 0.66))
                    height: Math.max(3.0, visual.height * 0.68
                                     * (0.16 + 0.84 * swell * (0.62 + 0.38 * Math.sin(index * 1.9 + 0.6))))
                    radius: 1.5
                    color: sketch.faded(sketch.accent, 0.92)
                }
            }
        }
    }

    // A clock's face, or its digits. The ring leaves the room that the real one leaves its numerals, and the line of
    // the day below it (ClockAnalogueFace.qml).
    Component {
        id: dial
        Item {
            id: face
            readonly property bool dated: (parent as Drawing)?.modelData.dated === true
            readonly property real side: Math.min(width, height * (dated ? 0.83 : 0.95))
            Rectangle {
                visible: face.dated
                x: (face.width - width) / 2.0
                y: (face.side + face.height - height) / 2.0
                width: face.side * 0.42
                height: 3.0
                radius: 1.5
                color: sketch.faded(sketch.ink, 0.6)
            }
            Rectangle {
                id: ring
                x: (face.width - width) / 2.0
                y: (face.side - height) / 2.0
                width: face.side * 0.68
                height: width
                radius: width / 2.0
                color: "transparent"
                border.color: sketch.ink
                border.width: 2.0
                Repeater {
                    model: [[0.25, 2.6, -57.0], [0.36, 2.0, 54.0]]      // nine past ten
                    delegate: Rectangle {
                        required property var modelData
                        x: ring.width / 2.0 - width / 2.0
                        y: ring.height / 2.0 - height
                        width: modelData[1]
                        height: ring.height * modelData[0]
                        radius: width / 2.0
                        color: sketch.ink
                        transformOrigin: Item.Bottom
                        rotation: modelData[2]
                        antialiasing: true
                    }
                }
            }
        }
    }
    Component {
        id: digits
        Text {
            horizontalAlignment: Text.AlignHCenter
            verticalAlignment: Text.AlignVCenter
            text: "10:09"
            font.family: "Inter"
            font.pixelSize: Math.max(10, Math.min(height * 0.62, width * 0.3))
            font.weight: Font.DemiBold
            color: sketch.ink
        }
    }

    Component {
        id: weather
        Item {
            id: sky
            readonly property var modelData: (parent as Drawing)?.modelData ?? ({})
            Row {
                anchors.centerIn: parent
                spacing: 7.0
                Image {
                    readonly property real side: Math.max(12.0, Math.min(sky.height * 0.9, 44.0))
                    width: side
                    height: side
                    source: sky.modelData.logo || ""
                    sourceSize: Qt.size(96, 96)
                    fillMode: Image.PreserveAspectFit
                    mipmap: true
                    asynchronous: true
                }
                Text {
                    anchors.verticalCenter: parent.verticalCenter
                    visible: implicitWidth < sky.width - 60.0
                    text: sky.modelData.name || ""
                    font.family: "Inter"
                    font.pixelSize: 14
                    font.weight: Font.DemiBold
                    color: sketch.ink
                }
            }
        }
    }
}
