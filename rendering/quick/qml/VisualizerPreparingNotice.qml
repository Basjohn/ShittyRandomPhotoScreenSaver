import QtQuick

// What the Visualizer's card says while the graphics driver still makes its Visualizer's pipelines and there is nothing
// to draw yet (Docs/Tasks/Design/Shader_Preparation.md, "What is seen"): one line and a thin bar in the middle of the
// card, in the theme's card text colour. A Visualizer that draws no card of its own gets a small one behind them.
// VisualizerPresentation.qml loads it only from the moment it begins to fade in until it has faded out, so nothing of it
// exists beside a drawn Visualizer. It takes no input and nothing waits for it.
Item {
    id: notice
    objectName: "visualizerPreparingNotice"

    property string name: ""
    // How much is made, 0 to 1.
    property real share: 0.0
    property color textColor: "#ffffffff"
    // The room of the Visualizer's place: the text follows its height, and the whole shrinks where it does not fit.
    property real roomWidth: 0.0
    property real roomHeight: 0.0
    // The card behind: the Visualizer's own, whose material holds the text's contrast, or none (``plate`` then draws).
    property bool onCard: true
    property bool onCardMaterial: false
    property Component plate: null
    // What ShadowedText asks of the card it stands on.
    readonly property bool surfaceMaterialActive: onCard ? onCardMaterial
        : plateLoader.item !== null && plateLoader.item.surfaceMaterialActive === true

    readonly property real fontSize: Math.round(Math.max(14.0, Math.min(26.0, roomHeight * 0.055)))
    readonly property real margin: 12.0
    readonly property real padding: onCard ? 0.0 : Math.round(fontSize * 1.1)
    readonly property real barHeight: Math.max(3.0, Math.round(fontSize * 0.18))
    // The fill glides to each new share; the core says it a pipeline at a time.
    property real shownShare: Math.max(0.0, Math.min(1.0, share))
    Behavior on shownShare { NumberAnimation { duration: 500; easing.type: Easing.InOutSine } }

    width: Math.ceil(Math.max(line.implicitWidth, fontSize * 12.0)) + 2.0 * padding
    height: Math.ceil(line.implicitHeight + fontSize * 0.7) + barHeight + 2.0 * padding
    scale: Math.max(0.0, Math.min(1.0, (roomWidth - 2.0 * margin) / width, (roomHeight - 2.0 * margin) / height))

    Loader {
        id: plateLoader
        anchors.fill: parent
        active: !notice.onCard
        sourceComponent: notice.plate
    }
    ShadowedText {
        id: line
        objectName: "visualizerPreparingText"
        x: notice.padding
        y: notice.padding
        width: notice.width - 2.0 * notice.padding
        height: implicitHeight
        text: "Preparing " + notice.name
        font.family: "Inter"
        font.pixelSize: notice.fontSize
        font.weight: Font.DemiBold
        color: notice.textColor
        horizontalAlignment: Text.AlignHCenter
        shadowSoft: true
        shadowOffsetY: 3.0
    }
    Rectangle {
        x: notice.padding
        y: notice.height - notice.padding - height
        width: line.width
        height: notice.barHeight
        radius: height / 2.0
        color: Qt.alpha(notice.textColor, 0.25)
        Rectangle {
            objectName: "visualizerPreparingBar"
            width: Math.max(parent.height, parent.width * notice.shownShare)
            height: parent.height
            radius: height / 2.0
            color: notice.textColor
        }
    }
}
