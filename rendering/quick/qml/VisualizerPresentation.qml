import QtQuick
import QtQuick.Effects

// The Visualizer's card, wherever it stands: its shadow, ground, frame, quiet dim and preparing line, and the host its
// pixels are drawn in. ``rendering.quick.visualizer.surface`` makes it and places it by its owner's records. It takes
// the wheel and nothing else of the pointer. What a display lays over it goes into ``overLayer`` from outside
// (``VisualizerCardControls.qml``).
Item {
    id: visualizerPresentationRoot
    objectName: "visualizerPresentationRoot"

    property bool presentationActive: false
    property bool customLayoutWorkingVisible: true
    property bool volumeWheelEnabled: true
    // Where the card is drawn (``resolve_card_drawn_rect``, in its place's coordinates), published by the surface with
    // the card's own geometry so Edit's outline and handles sit on the drawn card. Empty while no record places it.
    property rect drawnCardRect: Qt.rect(0, 0, 0, 0)
    // The record makes the card as large as all it may fill, edge to edge, so it cannot be moved about there.
    property bool fillsItsPlace: false
    signal appVolumeStepRequested(int direction)
    // The display's pixels to one of ours, of the record that is drawn.
    property real pixelRatio: 1.0
    property real authoredSceneOpacity: 1.0
    property real startupRevealOpacity: 1.0
    property bool cardShellEnabled: true
    property color cardBackgroundColor: "#4c232323"
    property color cardBorderColor: "#ffffffff"
    property real cardBorderWidth: 4.0
    property real cardCornerRadius: 8.0
    property bool cardShadowEnabled: true
    // DisplayScene externalizes the live Visualizer card shadow into the shared
    // widget-shadow underlay so its blur can never paint over another widget.
    // This externalizes only card-shell chrome; freeform 3D scene/object shadows
    // are renderer-owned. Standalone/preview uses keep the local card shadow unless hosted.
    property bool externalCardShadow: false
    property color cardShadowColor: "#96000000"
    property real cardShadowBlur: 18.0
    property real cardShadowOffsetX: 0.0
    property real cardShadowOffsetY: 4.0
    property real cardShadowSpread: 0.0
    property real cardShadowExtendLeft: 0.0
    property real cardShadowExtendTop: 0.0
    property real cardShadowExtendRight: 0.0
    property real cardShadowExtendBottom: 0.0
    // What stands on the card in a card of its own (1D.2; the preparing line, and a display's overlays): the widget
    // cards' chrome. A display style may draw the expanded card with another frame (Borders To Edge: square; Hide
    // Borders: none); these keep theirs. Bound to the card's own chrome unless a record says otherwise.
    property real overlayCardBorderWidth: cardBorderWidth
    property color overlayCardBorderColor: cardBorderColor
    property real overlayCardCornerRadius: cardCornerRadius
    property bool overlayCardShadowEnabled: cardShadowEnabled
    property real overlayCardShadowBlur: cardShadowBlur
    property real overlayCardShadowOffsetX: cardShadowOffsetX
    property real overlayCardShadowOffsetY: cardShadowOffsetY
    readonly property real cardShadowBaseLeft: Math.max(0.0, -cardShadowOffsetX)
    readonly property real cardShadowBaseTop: Math.max(0.0, -cardShadowOffsetY)
    readonly property real cardShadowBaseRight: Math.max(0.0, cardShadowOffsetX)
    readonly property real cardShadowBaseBottom: Math.max(0.0, cardShadowOffsetY)
    // A display move's target while its renderer prepares (1C.2): drawn at a sub-visible opacity whatever Edit shows
    // on this display, and transparent to input, so a press there reaches what lies below.
    property bool prepareOnly: false
    enabled: !prepareOnly
    // The scene's opacity: the authored scene fade times the startup reveal gate. The card's chrome fades with it in
    // the two layers below (and its shadow in the display's shadow lane); the content host between them carries none
    // of it: both renderers fold it into their own content fade (u_fade), the Python node and the native item alike
    // (render_contract.scene_faded_snapshot; the scene hands it to the item, VisualizerRenderItem.set_scene_opacity).
    // Qt's opacity on the native item's surface rounded twice and, where a shader mixes with u_fade, drew another
    // formula than the Python node's (Docs/Historical_Bugs, "scene fade applied twice").
    readonly property real sceneOpacity: authoredSceneOpacity * startupRevealOpacity
    visible: presentationActive && (customLayoutWorkingVisible || prepareOnly) && sceneOpacity > 0.0

    // The quiet paused state (Pause_Controls_and_Hidden_Work.md decisions 14 and 22): this Visualizer stands still by
    // itself, so it dims and nothing around it does, with no word on it. Whoever holds it still sets quiet, and with it
    // how long the dim takes to come or go. quietShade is what is drawn: as strong as PAUSED's dim, less whatever
    // PAUSED draws over it now, so the two never add up.
    property bool quiet: false
    property int quietFadeMs: 0
    property real quietDim: 0.45
    property real pausedDimOver: 0.0
    property real quietLevel: quiet ? 1.0 : 0.0
    Behavior on quietLevel {
        NumberAnimation { duration: visualizerPresentationRoot.quietFadeMs; easing.type: Easing.InOutQuad }
    }
    readonly property real quietShade: Math.max(0.0, (quietLevel * quietDim - pausedDimOver) / (1.0 - pausedDimOver))

    // The chrome under the content (its shadow, surface material and fill) and over it (frame, quiet dim, preparing
    // line, and above them all what the host lays there): each item names its layer as its visual parent, and its z
    // places it within that layer.
    readonly property Item overLayer: visualizerSceneOverLayer
    Item {
        id: visualizerSceneUnderLayer
        objectName: "visualizerSceneUnderLayer"
        anchors.fill: parent
        z: 1
        opacity: visualizerPresentationRoot.sceneOpacity
    }
    Item {
        id: visualizerSceneOverLayer
        objectName: "visualizerSceneOverLayer"
        anchors.fill: parent
        z: 2.5
        opacity: visualizerPresentationRoot.sceneOpacity
    }

    WheelHandler {
        target: null
        enabled: visualizerPresentationRoot.presentationActive
            && visualizerPresentationRoot.customLayoutWorkingVisible
            && visualizerPresentationRoot.volumeWheelEnabled
        onWheel: function(wheel) {
            if (wheel.angleDelta.y === 0)
                return
            visualizerPresentationRoot.appVolumeStepRequested(
                wheel.angleDelta.y > 0 ? 1 : -1
            )
            wheel.accepted = true
        }
    }

    RectangularShadow {
        id: cardShadow
        parent: visualizerSceneUnderLayer
        x: cardBackground.x
            - visualizerPresentationRoot.cardShadowBaseLeft
            - visualizerPresentationRoot.cardShadowExtendLeft
        y: cardBackground.y
            - visualizerPresentationRoot.cardShadowBaseTop
            - visualizerPresentationRoot.cardShadowExtendTop
        width: cardBackground.width
            + visualizerPresentationRoot.cardShadowBaseLeft
            + visualizerPresentationRoot.cardShadowBaseRight
            + visualizerPresentationRoot.cardShadowExtendLeft
            + visualizerPresentationRoot.cardShadowExtendRight
        height: cardBackground.height
            + visualizerPresentationRoot.cardShadowBaseTop
            + visualizerPresentationRoot.cardShadowBaseBottom
            + visualizerPresentationRoot.cardShadowExtendTop
            + visualizerPresentationRoot.cardShadowExtendBottom
        visible: visualizerPresentationRoot.cardShellEnabled
            && visualizerPresentationRoot.cardShadowEnabled
            && !visualizerPresentationRoot.externalCardShadow
        color: visualizerPresentationRoot.cardShadowColor
        blur: visualizerPresentationRoot.cardShadowBlur
        radius: visualizerPresentationRoot.cardCornerRadius
        spread: visualizerPresentationRoot.cardShadowSpread
        // Card direction is one-sided surface extrusion, never effect
        // translation. This preserves opposite-edge coverage at large Extra
        // Offset values just like the shared ordinary-widget OverlayCard.
        offset: Qt.vector2d(0.0, 0.0)
        cached: true
        z: 0
    }

    // Card surface material (Docs/Architecture/Card_Surface_Materials.md 3.4): the Widget
    // Theme baseline, like every ordinary card. The Visualizer-authored Fill is its tint (its
    // alpha moves the tint within the material's own range), so the glass reads under the
    // mode's pixels. One static quad below the content host: it samples the shared backdrop
    // (captured below z 20, never the Visualizer's pixels) and nothing runs per Visualizer
    // frame. Normal keeps this Loader inactive: no item, no node, the authored fill as before.
    property string cardSurfaceMaterial: "normal"
    property real cardSurfaceOpacityAdjust: 0.0
    // Frame chrome is a separate layer above the live Visualizer, not OverlayCard.
    // Follow the same global border surface and density setting as ordinary widgets.
    property string cardBorderSurfaceMode: "inherit"
    property real cardBorderSurfaceOpacityAdjust: 0.0
    readonly property string resolvedCardBorderMaterial: cardBorderSurfaceMode === "inherit"
        ? cardSurfaceMaterial : cardBorderSurfaceMode
    readonly property bool cardBorderMaterialActive: cardShellEnabled && cardBorderWidth > 0.0
        && resolvedCardBorderMaterial !== "normal" && cardSurfaceBackdrop !== null
    property color cardNormalSurfaceColor: cardBackgroundColor
    property var cardSurfaceBackdrop: null
    property color cardSurfaceTextColor: "#ffffffff"
    readonly property bool cardSurfaceMaterialActive: cardShellEnabled
        && cardSurfaceMaterial !== "normal" && cardSurfaceBackdrop !== null

    Loader {
        id: cardSurfaceMaterialLoader
        objectName: "visualizerCardSurfaceMaterial"
        parent: visualizerSceneUnderLayer
        anchors.fill: parent
        active: visualizerPresentationRoot.cardSurfaceMaterialActive
        visible: active
        z: 1
        sourceComponent: MaterialSurface {
            backdrop: visualizerPresentationRoot.cardSurfaceBackdrop
            material: visualizerPresentationRoot.cardSurfaceMaterial
            opacityAdjust: visualizerPresentationRoot.cardSurfaceOpacityAdjust
            cornerRadius: visualizerPresentationRoot.cardCornerRadius
            contentInset: 0.0
            borderWidth: visualizerPresentationRoot.cardBorderWidth
            normalColor: visualizerPresentationRoot.cardBackgroundColor
            tintColor: visualizerPresentationRoot.cardBackgroundColor
            textColor: visualizerPresentationRoot.cardSurfaceTextColor
        }
    }

    Rectangle {
        id: cardBackground
        objectName: "visualizerCardBackground"
        parent: visualizerSceneUnderLayer
        anchors.fill: parent
        visible: visualizerPresentationRoot.cardShellEnabled
            && !visualizerPresentationRoot.cardSurfaceMaterialActive
        color: visualizerPresentationRoot.cardNormalSurfaceColor
        radius: visualizerPresentationRoot.cardCornerRadius
        z: 1
    }

    Item {
        id: visualizerContentHost
        objectName: "visualizerContentHost"
        anchors.fill: parent
        z: 2
    }

    // The quiet dim of a Visualizer without a card. It draws past its rectangle, and the wallpaper shows around it: a
    // dark rectangle would stand there as a box. So its own picture lies over it once more, black, as strong as the dim:
    // what is drawn darkens and nothing else does. It exists while the dim does; the picture stands still, so it is
    // drawn once.
    Loader {
        id: quietSilhouetteLoader
        objectName: "visualizerQuietSilhouette"
        z: 2.2
        active: !visualizerPresentationRoot.cardShellEnabled && visualizerPresentationRoot.quietShade > 0.0
        sourceComponent: Item {
            property rect drawn: Qt.rect(0, 0, 0, 0)
            Component.onCompleted: {
                visualizerContentHost.childrenRect          // the first reading makes it, and says so: before the binding
                drawn = Qt.binding(function() { return visualizerContentHost.childrenRect })
            }
            opacity: visualizerPresentationRoot.quietShade
            ShaderEffectSource {
                id: quietPicture
                sourceItem: visualizerContentHost
                sourceRect: parent.drawn
                x: parent.drawn.x
                y: parent.drawn.y
                width: parent.drawn.width
                height: parent.drawn.height
                visible: false
            }
            MultiEffect {
                anchors.fill: quietPicture
                source: quietPicture
                autoPaddingEnabled: false
                colorization: 1.0
                colorizationColor: "black"
            }
        }
    }

    // The Visualizer renderer paints above the card face, so its material *border*
    // must sit above that content. One dormant border-only MaterialSurface is used
    // instead of moving the face over the live pixels. No second backdrop capture.
    // This extra quad is active only for non-Normal borders: GPU cost needs
    // real 4K/90 Hz validation before the checklist can be closed.
    Loader {
        id: visualizerBorderMaterialLoader
        objectName: "visualizerCardBorderMaterial"
        parent: visualizerSceneOverLayer
        anchors.fill: parent
        active: visualizerPresentationRoot.cardBorderMaterialActive
        visible: active
        z: 3
        sourceComponent: MaterialSurface {
            backdrop: visualizerPresentationRoot.cardSurfaceBackdrop
            material: visualizerPresentationRoot.cardSurfaceMaterial
            opacityAdjust: visualizerPresentationRoot.cardSurfaceOpacityAdjust
            cornerRadius: visualizerPresentationRoot.cardCornerRadius
            borderWidth: visualizerPresentationRoot.cardBorderWidth
            fillSurfaceEnabled: 0.0
            borderSurfaceEnabled: 1.0
            borderMaterial: visualizerPresentationRoot.resolvedCardBorderMaterial
            borderOpacityAdjust: visualizerPresentationRoot.cardBorderSurfaceOpacityAdjust
            borderNormalColor: visualizerPresentationRoot.cardBorderColor
            borderTintColor: Qt.rgba(visualizerPresentationRoot.cardBorderColor.r,
                                     visualizerPresentationRoot.cardBorderColor.g,
                                     visualizerPresentationRoot.cardBorderColor.b,
                                     visualizerPresentationRoot.cardBorderColor.a * 0.65)
            normalColor: "transparent"
            tintColor: visualizerPresentationRoot.cardBorderColor
            legibilityPanel: false
        }
    }

    Rectangle {
        id: cardFrame
        objectName: "visualizerCardFrame"
        parent: visualizerSceneOverLayer
        anchors.fill: parent
        visible: visualizerPresentationRoot.cardShellEnabled
        color: "transparent"
        radius: visualizerPresentationRoot.cardCornerRadius
        border.color: visualizerPresentationRoot.cardBorderColor
        border.width: visualizerPresentationRoot.cardBorderMaterialActive
            ? 0.0 : visualizerPresentationRoot.cardBorderWidth
        z: 3
    }

    // The quiet dim lies on the card and its frame, below all that the host lays over the card.
    Rectangle {
        objectName: "visualizerQuietShade"
        parent: visualizerSceneOverLayer
        anchors.fill: parent
        visible: visualizerPresentationRoot.cardShellEnabled && opacity > 0.0
        opacity: visualizerPresentationRoot.quietShade
        color: "black"
        radius: visualizerPresentationRoot.cardCornerRadius
        z: 4
    }

    // The line and the bar while the driver still makes this Visualizer's pipelines (the owner tells it, past a second):
    // they fade in and out, also from part way, and exist only as long as something of them shows.
    property bool preparing: false
    property string preparingName: ""
    property real preparingShare: 0.0
    property color preparingTextColor: "#ffffffff"
    property real preparingPresence: preparing ? 1.0 : 0.0
    Behavior on preparingPresence { NumberAnimation { duration: 700; easing.type: Easing.InOutSine } }
    Loader {
        id: preparingLoader
        objectName: "visualizerPreparing"
        parent: visualizerSceneOverLayer
        anchors.centerIn: parent
        z: 5
        enabled: false                               // no input
        opacity: visualizerPresentationRoot.preparingPresence
        active: visualizerPresentationRoot.preparingPresence > 0.0 && visualizerPresentationRoot.presentationActive
        sourceComponent: VisualizerPreparingNotice {
            name: visualizerPresentationRoot.preparingName
            share: visualizerPresentationRoot.preparingShare
            textColor: visualizerPresentationRoot.preparingTextColor
            roomWidth: visualizerPresentationRoot.width
            roomHeight: visualizerPresentationRoot.height
            onCard: visualizerPresentationRoot.cardShellEnabled
            onCardMaterial: visualizerPresentationRoot.cardSurfaceMaterialActive
            // No shadow: it would show through the card while that fades.
            plate: OverlayCard {
                backgroundColor: visualizerPresentationRoot.cardNormalSurfaceColor
                borderColor: visualizerPresentationRoot.overlayCardBorderColor
                borderWidth: visualizerPresentationRoot.overlayCardBorderWidth
                cornerRadius: visualizerPresentationRoot.overlayCardCornerRadius
                surfaceMaterial: visualizerPresentationRoot.cardSurfaceMaterial
                surfaceBackdrop: visualizerPresentationRoot.cardSurfaceBackdrop
                surfaceOpacityAdjust: visualizerPresentationRoot.cardSurfaceOpacityAdjust
                surfaceTextColor: visualizerPresentationRoot.preparingTextColor
                shadowEnabled: false
            }
        }
    }
}
