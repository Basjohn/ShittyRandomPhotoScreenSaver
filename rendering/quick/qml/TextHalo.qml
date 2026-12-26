import QtQuick
import QtQuick.Effects

// A soft dark halo close round white text that stands on the bare Visualizer (the fullscreen overlays' preset name and
// Now Playing's lines): it holds the letters on a white ground and vanishes on a dark one. A child of the ShadowedText
// it belongs to, so it moves, scales and fades with it. One blur of the letters a line, laid over itself and kept as one
// picture that is made again only when the letters change: a frame draws that picture and nothing else.
Loader {
    id: halo
    required property Item glyphs
    property real pixelSize: 30.0
    // How often the picture is laid down: thin or paler letters need more of it.
    property int density: 3
    // How far the dark reaches beyond the letters.
    readonly property real reach: Math.max(3.0, Math.min(16.0, pixelSize * 0.13))

    z: -1
    x: -Math.ceil(reach * 2.0)
    y: x
    sourceComponent: Item {
        id: laid
        layer.enabled: true
        layer.smooth: true
        width: blurred.width
        height: blurred.height
        Item {
            id: blurred
            width: Math.ceil(halo.glyphs.width) - 2.0 * halo.x
            height: Math.ceil(halo.glyphs.height) - 2.0 * halo.y
            layer.enabled: true
            layer.smooth: true
            MultiEffect {
                objectName: "textHaloEffect"
                x: -halo.x
                y: -halo.y
                width: halo.glyphs.width
                height: halo.glyphs.height
                source: halo.glyphs
                colorization: 1.0
                colorizationColor: "#000000"
                blurEnabled: true
                blurMax: 16
                blur: halo.reach / 16.0
                shadowEnabled: true
                shadowColor: "#000000"
                shadowBlur: halo.reach / 16.0
                autoPaddingEnabled: true
            }
        }
        // The same picture again (Qt's own plain texture shader).
        Repeater {
            model: halo.density - 1
            ShaderEffect {
                readonly property var source: blurred
                width: laid.width
                height: laid.height
            }
        }
    }
}
