import QtQuick

// The legibility plate under one glyph on a child control's own material (Docs/Architecture/Card_Surface_Materials.md
// 3.3). A child material may run without the card's legibility panel, so its wallpaper reads through (Media's transport
// bar); text runs take a TextLegibilityPlate where their surface misses its floor, and this gives a drawn glyph the
// same one, at the 3:1 a graphic needs. Where the glyph already reads it draws nothing. Placed beside the glyph, under
// it, by the control; loaded only while the material is drawn and has no panel of its own.
Loader {
    id: host
    objectName: "materialGlyphPlate"

    // The ChildMaterialSurface the glyph sits on, and the glyph's centre in that surface.
    property var childMaterial: null
    property point glyphCentre: Qt.point(0, 0)
    property color glyphColor: "#ffffffff"
    // The glyph's own steady opacity: its contrast is judged at it, and the plate does not take it.
    property real glyphOpacity: 1.0
    // The glyph's square box. A set of glyphs shares one, so their plates are one disc, whatever each one's ink.
    property real glyphSize: 16.0
    readonly property var surface: childMaterial ? childMaterial.item : null

    // The plate fades in from its edge, so it reaches that far beyond the glyph, which sits on its full strength.
    readonly property real soft: Math.max(3.0, glyphSize * 0.35)
    width: glyphSize + 2.0 * soft
    height: width
    active: surface !== null && !childMaterial.legibilityPanel && glyphColor.a > 0.0 && glyphOpacity > 0.0
    visible: active
    sourceComponent: TextLegibilityPlate {
        objectName: "glyphLegibilityPlate"
        // The surface as it is drawn, in the names a card has for it.
        card: QtObject {
            readonly property var surfaceBackdrop: host.surface.backdrop
            readonly property color backgroundColor: host.surface.tintColor
            readonly property color surfaceTextColor: host.surface.textColor
            readonly property real width: host.surface.width
            readonly property real height: host.surface.height
            readonly property real cornerRadius: host.surface.cornerRadius
            readonly property vector4d cornerRadii: host.surface.cornerRadii
            readonly property real padding: host.surface.contentInset
            readonly property real borderWidth: host.surface.borderWidth
            readonly property var surfaceMaterialParameters: [host.surface.blurTint, host.surface.lightNoise,
                                                              host.surface.glassLegibility]
            readonly property real surfaceOpacityAdjust: host.surface.opacityAdjust
            readonly property vector4d surfaceMaterialLimits: host.surface.panelLimits
            readonly property real surfaceMaterialCeiling: host.surface.panelCeiling
        }
        cardOrigin: Qt.point(host.glyphCentre.x - host.width / 2.0, host.glyphCentre.y - host.height / 2.0)
        runColor: Qt.rgba(host.glyphColor.r, host.glyphColor.g, host.glyphColor.b,
                          host.glyphColor.a * host.glyphOpacity)
        ownOpacity: host.glyphOpacity
        runPixelSize: smallTextPx                 // a graphic: 3:1, the large-text floor
        radiusOverride: host.height / 2.0
        edgeSoftness: host.soft
    }
}
