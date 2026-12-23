// The Theme Studio's stage: the newest frame of its preview process (`studio.frame`), pixel for pixel on the window's
// own pixels. A frame of the same view replaces the one before it; another view's fades in over it. Its corners follow
// the rim drawn around it (`radius`). What is edited is outlined (`studio.outline`): clearly when it is chosen, faintly
// from then on. While parts are being picked the pointer asks for the part under it; what is lit (`studio.spot`) dims
// the rest of the frame, one light fading into the next.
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
        property var frame: ({ "source": "", "pixelWidth": 0, "pixelHeight": 0, "width": 0, "height": 0 })
        readonly property bool exact: frame.pixelWidth === stage.pixelWidth && frame.pixelHeight === stage.pixelHeight
        function show(next) { frame = next }
        function clear() { opacity = 0; frame = { "source": "", "pixelWidth": 0, "pixelHeight": 0, "width": 0, "height": 0 } }
        anchors.fill: parent
        opacity: 0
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
        Light { id: lightA; objectName: "stageLight" }
        Light { id: lightB; objectName: "stageLight" }
    }
    component Light: Image {
        z: 2
        anchors.fill: parent
        cache: false; retainWhileLoading: true
        opacity: 0; visible: opacity > 0
        Behavior on opacity { NumberAnimation { duration: 160; easing.type: Easing.OutCubic } }
    }
    property Light lit: null
    function light() {
        var spot = studio.spot
        passing.stop()
        if (lit !== null) lit.opacity = 0
        if (spot.source === "") { lit = null; return }
        lit = lit === lightA ? lightB : lightA
        lit.source = spot.source
        lit.opacity = 1
        if (spot.passing) passing.start()
    }
    Connections { target: studio; function onSpotChanged() { stage.light() } }
    Timer { id: passing; interval: 2200; onTriggered: if (stage.lit !== null) { stage.lit.opacity = 0; stage.lit = null } }

    // Boxes around what is edited: a line in the Studio's own mark colour, which no control and no theme's border has,
    // between two dark ones, to be seen on any picture.
    component Outline: Item {
        id: outline
        property var boxes: []
        property bool fresh: false
        property bool on: false
        function show(next) { boxes = next; on = true; fresh = true; settles.restart() }
        x: stage.frameX; y: stage.frameY; width: stage.frameWidth; height: stage.frameHeight
        z: 2
        opacity: !on || stage.lit !== null ? 0 : fresh ? 1 : 0.55
        visible: opacity > 0
        Behavior on opacity { NumberAnimation { duration: 240; easing.type: Easing.OutCubic } }
        Timer { id: settles; interval: 2600; onTriggered: outline.fresh = false }
        Repeater {
            model: outline.boxes
            delegate: Item {
                readonly property real room: 4
                x: Math.max(1, modelData[0] - room); y: Math.max(1, modelData[1] - room)
                width: Math.min(outline.width - 1, modelData[0] + modelData[2] + room) - x
                height: Math.min(outline.height - 1, modelData[1] + modelData[3] + room) - y
                Rectangle { anchors.fill: parent; anchors.margins: -1; radius: 6; color: "transparent"
                            border.width: 4; border.color: "#8c000000" }
                Rectangle { objectName: "stageOutline"; anchors.fill: parent; radius: 5; color: "transparent"
                            border.width: 2; border.color: shell.tc("stageMark", "#5cb8ff") }
            }
        }
    }
    Outline { id: outlineA }
    Outline { id: outlineB }
    property Outline outlined: null
    readonly property var edited: studio.outline
    onEditedChanged: {
        if (outlined !== null) outlined.on = false
        outlined = edited.length === 0 ? null : outlined === outlineA ? outlineB : outlineA
        if (outlined !== null) outlined.show(edited)
    }

    MouseArea {
        id: pointer
        objectName: "stagePointer"
        x: stage.frameX; y: stage.frameY; width: stage.frameWidth; height: stage.frameHeight
        enabled: studio.picking && stage.live
        hoverEnabled: enabled
        cursorShape: enabled ? Qt.CrossCursor : Qt.ArrowCursor
        function at(call, mouse) { call(mouse.x * stage.pixelWidth / width, mouse.y * stage.pixelHeight / height) }
        onPositionChanged: function(mouse) { at(studio.hoverStage, mouse) }
        onClicked: function(mouse) { at(studio.pickStage, mouse) }
        onExited: studio.leaveStage()
    }
    Rectangle {                         // what is under the pointer
        id: tag
        objectName: "stageTag"
        property string shownName: ""
        readonly property string name: studio.spot.title
        onNameChanged: if (name !== "") shownName = name
        z: 3
        x: Math.max(6, Math.min(stage.width - width - 6, pointer.x + pointer.mouseX + 16))
        y: pointer.y + pointer.mouseY + 22 + height < stage.height ? pointer.y + pointer.mouseY + 22 : pointer.y + pointer.mouseY - height - 10
        width: tagText.implicitWidth + 20; height: tagText.implicitHeight + 10
        radius: 6; color: shell.opaque(shell.cPanel)
        border.width: 1; border.color: shell.cAccent
        opacity: name !== "" ? 1 : 0; visible: opacity > 0
        Behavior on opacity { NumberAnimation { duration: 120 } }
        Text { id: tagText; anchors.centerIn: parent; text: tag.shownName; color: shell.cText; font.pixelSize: shell.fontBase }
    }
    Item {
        id: corners
        width: stage.frameWidth; height: stage.frameHeight
        visible: false
        layer.enabled: true
        Rectangle { anchors.fill: parent; radius: stage.radius; antialiasing: true }
    }
}
