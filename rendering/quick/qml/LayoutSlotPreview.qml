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
    readonly property color quietInk: Qt.rgba(ink.r, ink.g, ink.b, ink.a * 0.78)
    readonly property real pixel: 1.0 / Screen.devicePixelRatio

    // The picture's place, a quarter of the display (one picture pixel to one of the display's).
    readonly property real pictureWidth: previewModel ? previewModel.pictureWidth : 0.0
    readonly property real pictureHeight: previewModel ? previewModel.pictureHeight : 0.0

    // In from the first frame after the press: an animation's own first frame would show nothing yet.
    property real presence: 0.0
    onShownChanged: {
        slide.stop()
        slide.from = shown ? Math.max(presence, 0.15) : presence
        slide.to = shown ? 1.0 : 0.0
        slide.duration = shown ? 260 : 220
        slide.easing.type = shown ? Easing.OutCubic : Easing.InOutSine
        slide.start()
    }
    NumberAnimation {
        id: slide
        target: preview
        property: "presence"
    }
    onPresenceChanged: {
        if (presence === 0.0 && !shown) {
            faceA.card = faceB.card = ({})
            faceA.picture = faceB.picture = ""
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
            preview.face.card = preview.previewModel.content
            preview.face.picture = ""
            preview.change = preview.secondFace ? 1.0 : 0.0
        }
        function onPictureChanged() { preview.face.picture = preview.previewModel.picture }
    }

    OverlayCard {
        id: shell
        objectName: "layoutSlotPreviewCard"
        readonly property real restingY: 24.0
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

    component Face: Item {
        id: view
        property var card: ({})
        property string picture: ""
        readonly property bool pictured: card.pictured === true
        readonly property bool footed: (card.action || "") !== ""
        readonly property real wordsX: keyCap.width + 12.0
        visible: opacity > 0.0
        implicitWidth: pictured ? preview.pictureWidth
            : Math.max(wordsX + heading.implicitWidth + (sameAs.visible ? sameAs.width + 24.0 : 0.0),
                       wordsX + names.implicitWidth, footed ? action.implicitWidth : 0.0) + 6.0
        implicitHeight: keyCap.height + (pictured ? 12.0 + preview.pictureHeight : 0.0)
            + (footed ? 12.0 + action.height : 0.0)
        width: implicitWidth
        height: implicitHeight

        Rectangle {
            id: keyCap
            objectName: "layoutSlotPreviewKey"
            width: 44.0
            height: 44.0
            radius: Math.min(9.0, Math.max(0.0, shell.cornerRadius))
            color: preview.look.keyFill || "transparent"
            border.color: preview.look.keyBorder || "transparent"
            border.width: 1.5
            Words {
                anchors.centerIn: parent
                text: view.card.slot || ""
                size: 24.0
                weight: Font.DemiBold
                color: preview.look.keyText || "white"
            }
        }
        Words {
            id: heading
            objectName: "layoutSlotPreviewHeading"
            x: view.wordsX
            y: -1.0
            width: view.width - x - (sameAs.visible ? sameAs.width + 12.0 : 0.0)
            text: view.card.heading || ""
            size: 20.0
            weight: Font.DemiBold
            color: preview.ink
        }
        Words {
            id: names
            objectName: "layoutSlotPreviewNames"
            x: view.wordsX
            y: 26.0
            width: view.width - x
            text: view.card.names || ""
            size: 14.0
            color: preview.quietInk
        }

        Item {
            id: place
            y: keyCap.height + 12.0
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
                }

                // The slot's saved places, while it has no picture.
                Rectangle {
                    anchors.fill: parent
                    color: Qt.rgba(preview.ink.r, preview.ink.g, preview.ink.b, 0.07)
                    visible: photograph.status !== Image.Ready || photograph.opacity < 1.0
                    Repeater {
                        model: view.card.sketch || []
                        delegate: Rectangle {
                            required property var modelData
                            x: modelData.x * place.width
                            y: modelData.y * place.height
                            width: modelData.width * place.width
                            height: modelData.height * place.height
                            radius: 3.0
                            color: Qt.rgba(preview.ink.r, preview.ink.g, preview.ink.b, 0.12)
                            border.color: Qt.rgba(preview.ink.r, preview.ink.g, preview.ink.b, 0.5)
                            border.width: 1.0
                            Words {
                                anchors.fill: parent
                                anchors.margins: 3.0
                                horizontalAlignment: Text.AlignHCenter
                                verticalAlignment: Text.AlignVCenter
                                text: parent.modelData.name
                                size: 12.0
                                weight: Font.Medium
                                color: preview.ink
                            }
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
            }
            Rectangle {
                id: pictureMask
                anchors.fill: parent
                radius: place.radius
                visible: false
                layer.enabled: shownPicture.layer.enabled
            }
            Rectangle {
                anchors.fill: parent
                radius: place.radius
                color: "transparent"
                border.color: Qt.rgba(preview.ink.r, preview.ink.g, preview.ink.b, 0.28)
                border.width: 1.0
            }
        }

        Words {
            id: action
            objectName: "layoutSlotPreviewAction"
            y: view.height - height
            width: Math.min(implicitWidth, view.width)
            height: view.footed ? implicitHeight : 0.0
            visible: view.footed
            text: view.card.action || " "
            size: 17.0
            weight: Font.DemiBold
            color: preview.ink
        }
        // Another slot holds the same layout: a key cap of its own, so it is seen before the words are read.
        Rectangle {
            id: sameAs
            objectName: "layoutSlotPreviewSameAs"
            x: view.width - width
            y: -3.0
            width: sameAsWords.implicitWidth + 20.0
            height: 27.0
            radius: keyCap.radius
            visible: (view.card.sameAs || "") !== ""
            color: keyCap.color
            border.color: keyCap.border.color
            border.width: keyCap.border.width
            Words {
                id: sameAsWords
                anchors.centerIn: parent
                text: view.card.sameAs || ""
                size: 15.0
                weight: Font.DemiBold
                color: preview.look.keyText || "white"
            }
        }
    }
}
