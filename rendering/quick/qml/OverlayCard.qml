import QtQuick
import QtQuick.Effects

// Presentation-only card shell: background, border, corner radius, padding and
// a signed-offset-safe rectangular drop shadow. This is a shared E3 primitive:
// it exposes only explicit presentation properties and holds no model, service,
// settings or QWidget reference. Content/background alpha, border alpha and
// shadow alpha are deliberately independent of one another and of the
// whole-widget root fade opacity applied by OverlayWidget.
Item {
    id: card
    objectName: "overlayCard"

    property bool shellEnabled: true
    property color backgroundColor: "#b3101010"
    property color borderColor: "#e6ffffff"
    property real borderWidth: 2.0
    property real cornerRadius: 8.0
    // Top left, top right, bottom right, bottom left (cornerRadius is the largest). Corners that are all equal keep
    // the plain radius below, so Qt draws them exactly as before.
    property vector4d cornerRadii: Qt.vector4d(cornerRadius, cornerRadius, cornerRadius, cornerRadius)
    readonly property bool mixedCorners: cornerRadii.x !== cornerRadii.y || cornerRadii.y !== cornerRadii.z
        || cornerRadii.z !== cornerRadii.w
    property real padding: 8.0
    // Surface material (Docs/Architecture/Card_Surface_Materials.md). Normal is today's
    // fill and keeps the Loader below inactive; any other material samples the display's
    // shared backdrop (set by the host only while some surface uses one).
    property string surfaceMaterial: "normal"
    // Border material is independent of the card fill and its legibility guard.
    // "inherit" follows this card's resolved material, including family overrides.
    property string borderSurfaceMode: "inherit"
    property real borderSurfaceOpacityAdjust: 0.0
    property real surfaceOpacityAdjust: 0.0
    property var surfaceBackdrop: null
    // The material face holds a contrast floor under the card's text (the legibility panel).
    property bool guard: true
    property color surfaceTextColor: "#ffffffff"
    property color surfaceLegibilityInk: Qt.rgba(surfaceTextColor.r, surfaceTextColor.g,
                                                surfaceTextColor.b, surfaceTextColor.a * 0.55)
    readonly property string resolvedBorderSurfaceMaterial: borderSurfaceMode === "inherit"
        ? surfaceMaterial : borderSurfaceMode
    readonly property bool borderSurfaceMaterialActive: shellEnabled && borderWidth > 0.0
        && resolvedBorderSurfaceMaterial !== "normal" && surfaceBackdrop !== null
    readonly property bool surfaceMaterialActive: shellEnabled
        && surfaceMaterial !== "normal" && surfaceBackdrop !== null
    // Read by text runs inside the card (ShadowedText's legibility plate): the same
    // per-material uniforms the surface uses.
    readonly property var surfaceMaterialParameters: surfaceMaterialLoader.item
        ? [surfaceMaterialLoader.item.blurTint, surfaceMaterialLoader.item.lightNoise,
           surfaceMaterialLoader.item.glassLegibility] : null
    readonly property var surfaceMaterialLimits: surfaceMaterialLoader.item
        ? surfaceMaterialLoader.item.panelLimits : Qt.vector4d(0, 1, 1, 1)
    readonly property real surfaceMaterialCeiling: surfaceMaterialLoader.item
        ? surfaceMaterialLoader.item.panelCeiling : 1.0
    // A text run's ink on this card (ShadowedText): null (the authored colour stands, byte for
    // byte) when the material is inactive or the run already reads; otherwise the run's own
    // ink corrected against the composed panel over black and white backdrops, on every theme,
    // seen through `underlay` (the further fill the run sits on: a metric panel, a tile, a
    // capsule; transparent on the card itself): [r, g, b, a, reachable]
    // (SurfaceContrast.legibleInk). Style edges only.
    function surfaceInkSolution(color, opacity, small, underlay) {
        var surface = surfaceMaterialLoader.item
        if (!card.surfaceMaterialActive || !surface || surface.glassLegibility.w <= 1.0)
            return null
        var ink = surface.legibleInk(color, opacity, small, underlay)
        return ink[4] && ink[0] === color.r && ink[1] === color.g && ink[2] === color.b
            && ink[3] === color.a ? null : ink
    }
    // Card CONTENT paints only within the card at every point in its lifecycle.
    // Background, border and the external shadow remain separate/unclipped.

    property bool shadowEnabled: true
    property color shadowColor: "#96000000"
    property real shadowBlur: 18.0
    // Signed card-direction magnitudes. These are deliberately NOT forwarded to
    // RectangularShadow.offset: Qt offset translates the complete blurred
    // surface and can expose the opposite card edge. Card direction is instead
    // represented as one-sided shadow-surface extrusion below. Text shadows keep
    // genuine displacement semantics in ShadowedText.qml.
    property real shadowOffsetX: 0.0
    property real shadowOffsetY: 4.0
    property real shadowSpread: 0.0
    // Frame Extra Offset extends only the selected far edge(s); it never
    // translates the complete shadow away from the opposite corner.
    property real shadowExtendLeft: 0.0
    property real shadowExtendTop: 0.0
    property real shadowExtendRight: 0.0
    property real shadowExtendBottom: 0.0

    // The authored base direction (normally 4 px) is also geometry, not Qt
    // effect translation. Folding it into the same extrusion contract makes the
    // opposite edge invariant structural rather than dependent on effect bounds.
    readonly property real shadowBaseLeft: Math.max(0.0, -shadowOffsetX)
    readonly property real shadowBaseTop: Math.max(0.0, -shadowOffsetY)
    readonly property real shadowBaseRight: Math.max(0.0, shadowOffsetX)
    readonly property real shadowBaseBottom: Math.max(0.0, shadowOffsetY)

    // The card must never clip its own shadow blur or negative offsets.
    clip: false

    // Callers compose shell primitives (text, separators, rows) into the padded
    // content area rather than subclassing a god-object base.
    default property alias content: contentArea.data

    // Shell inset each family adds around its intrinsic content when declaring a
    // preferred content size. Exposed so a family can compute preferred size as
    // (intrinsic content + shell inset) without reading its own assigned width
    // (which would create a width<->preferredWidth feedback loop).
    readonly property real shellInset: 2 * padding

    RectangularShadow {
        id: cardShadow
        objectName: "overlayCardShadow"
        x: background.x - card.shadowBaseLeft - card.shadowExtendLeft
        y: background.y - card.shadowBaseTop - card.shadowExtendTop
        width: background.width
            + card.shadowBaseLeft + card.shadowBaseRight
            + card.shadowExtendLeft + card.shadowExtendRight
        height: background.height
            + card.shadowBaseTop + card.shadowBaseBottom
            + card.shadowExtendTop + card.shadowExtendBottom
        visible: card.shellEnabled && card.shadowEnabled
        color: card.shadowColor
        blur: card.shadowBlur
        radius: card.cornerRadius
        topLeftRadius: card.mixedCorners ? card.cornerRadii.x : undefined
        topRightRadius: card.mixedCorners ? card.cornerRadii.y : undefined
        bottomRightRadius: card.mixedCorners ? card.cornerRadii.z : undefined
        bottomLeftRadius: card.mixedCorners ? card.cornerRadii.w : undefined
        spread: card.shadowSpread
        // Never translate a card shadow surface: direction/Extra Offset are
        // represented entirely by asymmetric geometry above.
        offset: Qt.vector2d(0.0, 0.0)
        // SRPSS card shadows are overwhelmingly static: cache by default so a
        // whole-widget fade (root opacity) never rebuilds blur/spread, while a
        // style/geometry/direction change still invalidates the cache naturally.
        cached: true
        z: -1
    }

    Loader {
        id: surfaceMaterialLoader
        objectName: "overlayCardSurfaceMaterial"
        anchors.fill: parent
        active: card.surfaceMaterialActive || card.borderSurfaceMaterialActive
        visible: active
        // The legacy flat outline remains above a material face until the
        // border itself explicitly becomes material. Content remains at z=1.
        z: card.borderSurfaceMaterialActive ? 0.5 : -0.5
        sourceComponent: MaterialSurface {
            backdrop: card.surfaceBackdrop
            material: card.surfaceMaterial
            opacityAdjust: card.surfaceOpacityAdjust
            cornerRadius: card.cornerRadius
            cornerRadii: card.cornerRadii
            legibilityPanel: card.guard
            contentInset: card.padding
            borderWidth: card.borderWidth
            fillSurfaceEnabled: card.surfaceMaterialActive ? 1.0 : 0.0
            borderSurfaceEnabled: card.borderSurfaceMaterialActive ? 1.0 : 0.0
            borderMaterial: card.resolvedBorderSurfaceMaterial
            borderOpacityAdjust: card.borderSurfaceOpacityAdjust
            borderNormalColor: card.borderColor
            borderTintColor: Qt.rgba(card.borderColor.r, card.borderColor.g,
                                     card.borderColor.b, card.borderColor.a * 0.65)
            normalColor: card.backgroundColor
            tintColor: card.backgroundColor
            textColor: card.surfaceTextColor
            legibilityInk: card.surfaceLegibilityInk
        }
    }

    Rectangle {
        id: background
        objectName: "overlayCardBackground"
        anchors.fill: parent
        visible: card.shellEnabled
        // The material paints the fill; the border stays this Rectangle's.
        color: card.surfaceMaterialActive ? "transparent" : card.backgroundColor
        radius: card.cornerRadius
        topLeftRadius: card.mixedCorners ? card.cornerRadii.x : undefined
        topRightRadius: card.mixedCorners ? card.cornerRadii.y : undefined
        bottomRightRadius: card.mixedCorners ? card.cornerRadii.z : undefined
        bottomLeftRadius: card.mixedCorners ? card.cornerRadii.w : undefined
        border.color: card.borderColor
        // Never paint a flat border over a material ring. The fragment shader
        // paints the same continuous rounded SDF ring with no extra pass.
        border.width: card.borderSurfaceMaterialActive ? 0.0 : card.borderWidth
        z: 0
    }

    Item {
        id: contentPaintBoundary
        objectName: "overlayCardChildPaintBoundary"
        anchors.fill: parent
        clip: true
        z: 1

        Item {
            id: contentArea
            objectName: "overlayCardContent"
            anchors.fill: parent
            anchors.margins: card.padding
            clip: false
        }
    }
}
