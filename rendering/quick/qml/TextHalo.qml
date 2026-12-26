import QtQuick
import QtQuick.Effects

// A soft, dense, dark halo behind white text that stands on the bare Visualizer (the fullscreen overlays' preset name and
// Now Playing's lines): it holds the letters on a white ground and vanishes on a dark one. A child of the ShadowedText
// it belongs to, so it moves, scales and fades with it. One blur of the letters laid over itself, drawn once into a
// layer when the text changes: a frame costs one quad.
Item {
    id: halo
    required property Item glyphs
    property real pixelSize: 30.0
    property bool active: true
    // How often the blur is laid over itself: thin or paler letters need more of it.
    property int density: 7
    readonly property real reach: Math.max(6.0, Math.min(28.0, pixelSize * 0.32))

    visible: active
    z: -1
    x: -reach
    y: -reach
    width: (parent ? parent.width : 0.0) + 2.0 * reach
    height: (parent ? parent.height : 0.0) + 2.0 * reach
    layer.enabled: active
    layer.smooth: true

    component Blur: MultiEffect {
        property real spread: 1.0
        x: halo.reach
        y: halo.reach
        width: halo.glyphs.width
        height: halo.glyphs.height
        source: halo.active ? halo.glyphs : null
        colorization: 1.0
        colorizationColor: "#000000"
        blurEnabled: true
        blurMax: 32
        blur: Math.min(1.0, halo.reach * spread / 32.0)
        autoPaddingEnabled: true
    }
    Repeater {
        model: halo.density
        Blur { spread: 0.45 }
    }
    Repeater {
        model: Math.round(halo.density * 0.4)
        Blur { spread: 1.0 }
    }
}
