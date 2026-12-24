pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Effects

// A layout slot's preview (engine/layout_slot_previews.py): slides in from the top of the display with the slot's
// picture and the line that says what the next press does. The widget cards' own card; the words are set as the context
// menu's are. The model says what shows and for how long; this owns the slide and the change from one slot to the next.
// Nothing runs at rest, and hidden it holds no picture.
Item {
    id: preview
    objectName: "layoutSlotPreview"

    property var previewModel: null
    property var surfaceBackdrop: null

    readonly property var look: previewModel ? previewModel.look : ({})
    readonly property bool shown: previewModel ? previewModel.shown : false
    readonly property color ink: look.text || "white"
    readonly property color quietInk: Qt.rgba(ink.r, ink.g, ink.b, ink.a * 0.82)
    readonly property color warning: look.warning || ink
    readonly property color accent: look.accent || ink
    readonly property bool lightInk: ink.hslLightness > 0.5
    readonly property real pixel: 1.0 / Screen.devicePixelRatio

    // The picture's place, a quarter of the display (one picture pixel to one of the display's).
    readonly property real pictureWidth: previewModel ? previewModel.pictureWidth : 0.0
    readonly property real pictureHeight: previewModel ? previewModel.pictureHeight : 0.0

    // The slide's first frame shows nothing yet: the scene's top rows are read from it, for the slot's picture.
    property real presence: shown ? 1.0 : 0.0
    Behavior on presence {
        NumberAnimation {
            duration: preview.shown ? 260 : 220
            easing.type: preview.shown ? Easing.OutCubic : Easing.InOutSine
        }
    }
    onPresenceChanged: {
        if (presence === 0.0 && !shown) {
            faceA.card = faceB.card = ({})
            for (const each of [faceA, faceB]) {
                each.picture = ""
                each.card = ({})
            }
            previewModel.slidOut()
        }
    }

    // Two faces: the one on show, and the one it changes into while the card stands.
    property bool secondFace: false
    readonly property Face face: secondFace ? faceB : faceA
    property real change: 0.0              // 0: the first face, 1: the second
    Behavior on change {
        enabled: preview.presence > 0.0
        NumberAnimation { duration: 170; easing.type: Easing.InOutSine }
    }

    function snapped(value) {
        return Math.round(value / pixel) * pixel
    }

    Connections {
        target: preview.previewModel
        function onCardChanged() {
            if (preview.presence > 0.0)
                preview.secondFace = !preview.secondFace
            preview.face.picture = ""
            preview.face.card = ({})           // its last sketch goes: a new one is built, not the old one changed
            preview.face.card = preview.previewModel.content
            preview.change = preview.secondFace ? 1.0 : 0.0
        }
        function onPictureChanged() { preview.face.picture = preview.previewModel.picture }
    }

    // A low card stood on a widget's card like that widget's own header: a wide soft shadow of its own lifts it off. It
    // slides with the card, above the rows of the scene that are still to be read for the slot's picture.
    RectangularShadow {
        objectName: "layoutSlotPreviewLift"
        property real strength: preview.face.pictured ? 0.0 : 1.0
        Behavior on strength {
            enabled: preview.presence > 0.0
            NumberAnimation { duration: 170; easing.type: Easing.InOutSine }
        }
        anchors.fill: shell
        visible: shell.visible && opacity > 0.0
        opacity: strength * preview.presence
        radius: shell.cornerRadius
        blur: 64.0
        spread: 8.0
        offset: Qt.vector2d(0.0, 10.0)
        color: Qt.rgba(0.0, 0.0, 0.0, preview.lightInk ? 0.7 : 0.38)
    }

    OverlayCard {
        id: shell
        objectName: "layoutSlotPreviewCard"
        readonly property real restingY: 30.0          // the widgets' own margin
        visible: preview.presence > 0.0
        opacity: preview.presence
        width: preview.snapped(preview.face.implicitWidth + 2.0 * padding)
        height: preview.snapped(preview.face.implicitHeight + 2.0 * padding)
        x: preview.snapped((preview.width - width) / 2.0)
        y: preview.snapped(restingY - (1.0 - preview.presence) * (height + restingY + shadowBlur))
        Behavior on width {
            enabled: preview.presence > 0.0
            NumberAnimation { duration: 170; easing.type: Easing.InOutSine }
        }
        Behavior on height {
            enabled: preview.presence > 0.0
            NumberAnimation { duration: 170; easing.type: Easing.InOutSine }
        }

        padding: 14.0 + borderWidth
        backgroundColor: preview.look.background || "black"
        borderColor: preview.look.border || "white"
        borderWidth: preview.look.borderWidth || 0.0
        cornerRadius: preview.look.cornerRadius || 0.0
        cornerRadii: preview.look.cornerRadii
            ? Qt.vector4d(preview.look.cornerRadii[0], preview.look.cornerRadii[1],
                          preview.look.cornerRadii[2], preview.look.cornerRadii[3])
            : Qt.vector4d(0, 0, 0, 0)
        surfaceMaterial: preview.look.material || "normal"
        surfaceOpacityAdjust: preview.look.opacityAdjust || 0.0
        surfaceBackdrop: preview.surfaceBackdrop
        surfaceTextColor: preview.look.surfaceText || "white"
        guard: preview.look.guard !== false
        borderSurfaceMode: preview.look.borderMode || "inherit"
        borderSurfaceOpacityAdjust: preview.look.borderOpacityAdjust || 0.0
        shadowEnabled: preview.look.shadowEnabled === true
        shadowColor: preview.look.shadowColor || "transparent"
        shadowBlur: preview.look.shadowBlur || 0.0
        shadowOffsetX: preview.look.shadowOffsetX || 0.0
        shadowOffsetY: preview.look.shadowOffsetY || 0.0
        shadowExtendLeft: preview.look.shadowExtend ? preview.look.shadowExtend[0] : 0.0
        shadowExtendTop: preview.look.shadowExtend ? preview.look.shadowExtend[1] : 0.0
        shadowExtendRight: preview.look.shadowExtend ? preview.look.shadowExtend[2] : 0.0
        shadowExtendBottom: preview.look.shadowExtend ? preview.look.shadowExtend[3] : 0.0

        Face {
            id: faceA
            objectName: "layoutSlotPreviewFaceA"
            opacity: 1.0 - preview.change
        }
        Face {
            id: faceB
            objectName: "layoutSlotPreviewFaceB"
            opacity: preview.change
        }
    }

    component Words: ShadowedText {
        property real size: 14.0
        property int weight: Font.Normal
        shadowEnabled: false
        font: Qt.font({ "family": "Jost", "pixelSize": size, "weight": weight })
        elide: Text.ElideRight
        inkOpacity: 1.0
    }

    // A key as it is on the keyboard: the slot's number, and the keys the next press is.
    component KeyCap: Rectangle {
        id: cap
        property string key: ""
        property real size: 17.0
        property bool warns: false
        readonly property color warnInk: preview.warning.hslLightness > 0.5 ? "#ff141414" : "#ffffffff"
        width: Math.max(height, letter.implicitWidth + size)
        radius: Math.min(height * 0.2, Math.max(0.0, shell.cornerRadius))
        color: warns ? preview.warning : preview.look.keyFill || "transparent"
        border.color: warns ? preview.warning : preview.look.keyBorder || "transparent"
        border.width: height > 40.0 ? 1.5 : 1.25
        // Its letter is judged on its own fill, not on the card's (rendering/quick/qml/LegibilityRow.qml).
        readonly property Item textLegibilityRow: fill
        LegibilityRow {
            id: fill
            readonly property real inset: cap.border.width + 2.0
            anchors.fill: parent
            anchors.margins: inset
            z: 0
            radius: Math.max(0.0, cap.radius - inset)
            underlayColor: cap.color
            primaryColor: letter.color
            pixelSize: cap.size
        }
        Words {
            id: letter
            anchors.centerIn: parent
            anchors.verticalCenterOffset: 1.0          // capitals and digits in the middle, not the line
            text: cap.key
            size: cap.size
            weight: Font.DemiBold
            color: cap.warns ? cap.warnInk : preview.look.keyText || "white"
        }
    }

    component Face: Item {
        id: view
        property var card: ({})
        property string picture: ""
        readonly property bool pictured: card.pictured === true
        readonly property bool replaces: card.replaces === true
        readonly property bool loses: card.loses === true          // and no other slot holds what it replaces
        readonly property bool footed: (card.keys || []).length > 0
        readonly property real wordsX: badge.width + 12.0
        // The words beside the badge end before the "Same as" note.
        readonly property real wordsWidth: width - wordsX - (sameAs.visible ? sameAs.width + 18.0 : 0.0)
        visible: opacity > 0.0
        implicitWidth: preview.pictureWidth
        implicitHeight: badge.height + (pictured ? 13.0 + preview.pictureHeight : 0.0)
            + (footed ? 13.0 + action.height : 0.0)
        width: implicitWidth
        height: implicitHeight

        KeyCap {
            id: badge
            objectName: "layoutSlotPreviewKey"
            height: 44.0
            key: view.card.slot || ""
            size: 24.0
            warns: view.replaces
        }
        // Capitals of the first line and feet of the second as far from the badge's edges: 4 px.
        FontMetrics { id: headingMetrics; font: heading.font }
        FontMetrics { id: namesMetrics; font: names.font }
        Words {
            id: heading
            objectName: "layoutSlotPreviewHeading"
            x: view.wordsX
            y: 4.0 - (headingMetrics.ascent - 0.7 * size)
            width: view.wordsWidth
            text: view.card.heading || ""
            size: 20.0
            weight: Font.Bold
            color: preview.ink
        }
        Words {
            id: names
            objectName: "layoutSlotPreviewNames"
            x: view.wordsX
            y: 40.0 - namesMetrics.ascent
            width: view.wordsWidth
            text: view.card.names || ""
            size: 16.5
            weight: Font.DemiBold
            color: preview.quietInk
        }
        // Another slot holds the same layout: said beside, and quieter than the slot's own number.
        Rectangle {
            id: sameAs
            objectName: "layoutSlotPreviewSameAs"
            x: view.width - width
            width: sameAsWords.implicitWidth + 20.0
            height: 26.0
            radius: badge.radius * 0.7
            visible: (view.card.sameAs || "") !== ""
            color: "transparent"
            border.color: Qt.rgba(preview.ink.r, preview.ink.g, preview.ink.b, 0.38)
            border.width: 1.0
            Words {
                id: sameAsWords
                anchors.centerIn: parent
                text: view.card.sameAs || ""
                size: 15.0
                weight: Font.Medium
                color: preview.quietInk
            }
        }

        Item {
            id: place
            y: badge.height + 13.0
            width: preview.pictureWidth
            height: preview.pictureHeight
            visible: view.pictured
            readonly property real radius: Math.min(8.0, Math.max(0.0, shell.cornerRadius))

            Item {
                id: shownPicture
                anchors.fill: parent
                layer.enabled: place.visible && place.radius > 0.0
                layer.effect: MultiEffect {
                    maskEnabled: true
                    maskSource: pictureMask
                    maskThresholdMin: 0.5
                    maskSpreadAtMin: 1.0
                }

                Rectangle {
                    anchors.fill: parent
                    color: preview.look.sketchGround || "black"
                    visible: photograph.opacity < 1.0
                    // Built over the next frames, not in the key press's own.
                    Loader {
                        anchors.fill: parent
                        active: (view.card.sketch || []).length > 0
                        asynchronous: true
                        opacity: status === Loader.Ready ? 1.0 : 0.0
                        Behavior on opacity { NumberAnimation { duration: 90; easing.type: Easing.InOutSine } }
                        sourceComponent: LayoutSlotSketch {
                            objectName: "layoutSlotPreviewSketch"
                            cards: view.card.sketch || []
                            look: preview.look
                        }
                    }
                }
                Image {
                    id: photograph
                    objectName: "layoutSlotPreviewPicture"
                    anchors.fill: parent
                    source: view.picture
                    asynchronous: true
                    cache: false
                    fillMode: Image.PreserveAspectFit
                    opacity: status === Image.Ready ? 1.0 : 0.0
                    Behavior on opacity { NumberAnimation { duration: 140; easing.type: Easing.InOutSine } }
                }
                // Set into the card: the edges fall into shade, so a dark scene ends somewhere on a dark card.
                Shade { width: parent.width; height: reach; to: Qt.point(0, 1) }
                Shade { width: parent.width; height: reach; y: parent.height - height; to: Qt.point(0, -1) }
                Shade { width: reach; height: parent.height; to: Qt.point(1, 0) }
                Shade { width: reach; height: parent.height; x: parent.width - width; to: Qt.point(-1, 0) }
            }
            Rectangle {
                id: pictureMask
                anchors.fill: parent
                radius: place.radius
                visible: false
                layer.enabled: shownPicture.layer.enabled
            }
            Rectangle {
                objectName: "layoutSlotPreviewEdge"
                anchors.fill: parent
                radius: place.radius
                color: "transparent"
                readonly property color edge: view.replaces ? preview.warning : preview.accent
                border.color: Qt.rgba(edge.r, edge.g, edge.b, view.replaces ? 0.9 : 0.7)
                border.width: 1.5
            }
        }

        Row {
            id: action
            objectName: "layoutSlotPreviewAction"
            readonly property color colour: view.replaces ? preview.warning : preview.ink
            y: view.height - height
            height: view.footed ? 30.0 : 0.0
            visible: view.footed
            spacing: 7.0
            Words {
                anchors.verticalCenter: parent.verticalCenter
                text: "Press"
                size: 20.0
                weight: Font.DemiBold
                color: action.colour
            }
            Repeater {
                model: view.card.keys || []
                delegate: Row {
                    id: press
                    required property string modelData
                    required property int index
                    spacing: action.spacing
                    Words {
                        anchors.verticalCenter: parent.verticalCenter
                        visible: press.index > 0
                        text: "+"
                        size: 20.0
                        weight: Font.DemiBold
                        color: action.colour
                    }
                    KeyCap {
                        height: 30.0
                        key: press.modelData
                        warns: view.replaces
                    }
                }
            }
            Words {
                anchors.verticalCenter: parent.verticalCenter
                text: view.card.then || ""
                size: 20.0
                weight: Font.DemiBold
                color: action.colour
            }
        }
        Words {
            objectName: "layoutSlotPreviewAside"
            anchors.verticalCenter: action.verticalCenter
            x: action.width + 20.0
            width: view.width - x
            horizontalAlignment: Text.AlignRight
            visible: view.footed
            text: view.card.aside || ""
            size: 16.5
            weight: view.loses ? Font.DemiBold : Font.Medium
            color: view.loses ? preview.warning : preview.quietInk
        }
    }

    component Shade: Rectangle {
        id: shade
        property point to
        readonly property real reach: 14.0
        readonly property color dark: Qt.rgba(0.0, 0.0, 0.0, preview.lightInk ? 0.5 : 0.2)
        gradient: Gradient {
            orientation: shade.to.x !== 0 ? Gradient.Horizontal : Gradient.Vertical
            GradientStop { position: 0.0; color: shade.to.x + shade.to.y > 0 ? shade.dark : "transparent" }
            GradientStop { position: 1.0; color: shade.to.x + shade.to.y > 0 ? "transparent" : shade.dark }
        }
    }
}
