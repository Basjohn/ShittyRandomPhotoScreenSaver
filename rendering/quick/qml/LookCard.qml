import QtQuick

// A card that belongs to the display and not to a widget, in the widget cards' own look: ``look`` is what
// rendering/quick/layout_slot_preview.py::resolve_layout_slot_look makes of the theme and the Style Overrides.
OverlayCard {
    id: card

    property var look: ({})

    padding: 14.0 + borderWidth
    backgroundColor: look.background || "black"
    borderColor: look.border || "white"
    borderWidth: look.borderWidth || 0.0
    cornerRadius: look.cornerRadius || 0.0
    cornerRadii: look.cornerRadii
        ? Qt.vector4d(look.cornerRadii[0], look.cornerRadii[1], look.cornerRadii[2], look.cornerRadii[3])
        : Qt.vector4d(0, 0, 0, 0)
    surfaceMaterial: look.material || "normal"
    surfaceOpacityAdjust: look.opacityAdjust || 0.0
    surfaceTextColor: look.surfaceText || "white"
    guard: look.guard !== false
    borderSurfaceMode: look.borderMode || "inherit"
    borderSurfaceOpacityAdjust: look.borderOpacityAdjust || 0.0
    shadowEnabled: look.shadowEnabled === true
    shadowColor: look.shadowColor || "transparent"
    shadowBlur: look.shadowBlur || 0.0
    shadowOffsetX: look.shadowOffsetX || 0.0
    shadowOffsetY: look.shadowOffsetY || 0.0
    shadowExtendLeft: look.shadowExtend ? look.shadowExtend[0] : 0.0
    shadowExtendTop: look.shadowExtend ? look.shadowExtend[1] : 0.0
    shadowExtendRight: look.shadowExtend ? look.shadowExtend[2] : 0.0
    shadowExtendBottom: look.shadowExtend ? look.shadowExtend[3] : 0.0
}
