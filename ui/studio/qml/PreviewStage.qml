// The Theme Studio's stage: the newest frame of its preview process (`studio.frame`), pixel for pixel on the window's
// own pixels. A frame of the same view replaces the one before it; another view's fades in over it. Its corners follow
// the rim drawn around it (`radius`).
import QtQuick
import QtQuick.Effects

Item {
    id: stage
    objectName: "previewSlot"
    clip: true
    property real radius: 7

    // The slot on whole device pixels, and how many it has: set by the window (ui/studio/appearance/surface.py).
    property real frameX: 0
    property real frameY: 0
    property real frameWidth: width
    property real frameHeight: height
    property int pixelWidth: 0
    property int pixelHeight: 0

    readonly property bool live: front !== null
    property Item front: null
    property string shownKey: ""

    function take() {
        var frame = studio.frame
        if (frame.source === "") return
        if (front === null || frame.key !== shownKey) {
            var behind = front
            front = behind === first ? second : first
            shownKey = frame.key
            front.z = 1
            if (behind !== null) { behind.z = 0; behind.opacity = 1 }
            fade.behind = behind
            fade.target = front
            front.show(frame)
            fade.restart()
        } else {
            front.show(frame)
        }
    }
    Connections { target: studio; function onFrameChanged() { stage.take() } }
    Component.onCompleted: take()

    NumberAnimation {
        id: fade
        property Item behind: null
        property: "opacity"; from: 0; to: 1; duration: 240; easing.type: Easing.OutCubic
        onFinished: if (behind !== null) behind.clear()
    }

    component Layer: Item {
        id: layer
        property var frame: ({ "source": "", "photograph": "", "pixelWidth": 0, "pixelHeight": 0, "width": 0, "height": 0 })
        readonly property bool exact: frame.pixelWidth === stage.pixelWidth && frame.pixelHeight === stage.pixelHeight
        function show(next) { frame = next }
        function clear() { opacity = 0; frame = { "source": "", "photograph": "", "pixelWidth": 0, "pixelHeight": 0, "width": 0, "height": 0 } }
        anchors.fill: parent
        opacity: 0
        Image {                       // what a see-through frame stands on
            anchors.fill: parent
            visible: layer.frame.photograph !== ""
            source: layer.frame.photograph
            fillMode: Image.PreserveAspectCrop
            asynchronous: false
        }
        Image {
            // While the window is being resized the frame before it stays, at its own size, until the next one comes.
            x: layer.exact ? 0 : (parent.width - width) / 2
            y: layer.exact ? 0 : (parent.height - height) / 2
            width: layer.exact ? parent.width : layer.frame.width
            height: layer.exact ? parent.height : layer.frame.height
            source: layer.frame.source
            cache: false
            smooth: !layer.exact
            retainWhileLoading: true
        }
    }
    Item {
        id: pictures
        // On whole pixels: its layer is then the picture itself, never a resampled one.
        x: stage.frameX; y: stage.frameY
        width: stage.frameWidth; height: stage.frameHeight
        layer.enabled: true
        layer.effect: MultiEffect {
            autoPaddingEnabled: false
            maskEnabled: true; maskSource: corners
            maskThresholdMin: 0.5; maskSpreadAtMin: 1.0
        }
        Layer { id: first; objectName: "stageLayer" }
        Layer { id: second; objectName: "stageLayer" }
    }
    Item {
        id: corners
        width: stage.frameWidth; height: stage.frameHeight
        visible: false
        layer.enabled: true
        Rectangle { anchors.fill: parent; radius: stage.radius; antialiasing: true }
    }
}
