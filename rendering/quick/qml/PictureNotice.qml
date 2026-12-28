import QtQuick

// One quiet line, low on the display, while no wallpaper is there: what the display waits for (engine/picture_notice.py
// says it). It comes after a moment, so that a picture that is only a second away brings no words, and goes with the
// first picture, or while a Visualizer is the whole display. It takes no input, and at rest nothing of it exists.
Item {
    id: notice
    objectName: "pictureNotice"

    property string text: ""
    property var look: ({})
    property var surfaceBackdrop: null
    property int waitMs: 2500

    property string said: ""                // stays while the line fades out
    onTextChanged: if (text !== "") said = text

    readonly property bool wanted: text !== ""
    property real presence: 0.0
    onWantedChanged: {
        (wanted ? leaving : coming).stop();
        (wanted ? coming : leaving).start();
    }
    SequentialAnimation {
        id: coming
        PauseAnimation { duration: notice.waitMs }
        NumberAnimation { target: notice; property: "presence"; to: 1.0; duration: 700; easing.type: Easing.InOutSine }
    }
    NumberAnimation { id: leaving; target: notice; property: "presence"; to: 0.0; duration: 500; easing.type: Easing.InOutSine }

    enabled: false

    Loader {
        id: shown
        readonly property real pixel: 1.0 / Screen.devicePixelRatio
        active: notice.presence > 0.0
        opacity: notice.presence
        x: Math.round((notice.width - width) / 2.0 / pixel) * pixel
        y: Math.round((notice.height * 0.86 - height / 2.0) / pixel) * pixel
        sourceComponent: LookCard {
            objectName: "pictureNoticeCard"
            look: notice.look
            surfaceBackdrop: notice.surfaceBackdrop
            padding: 16.0 + borderWidth
            width: Math.ceil(line.width) + 2.0 * padding + 12.0
            height: Math.ceil(line.implicitHeight) + 2.0 * padding - 8.0
            ShadowedText {
                id: line
                objectName: "pictureNoticeText"
                anchors.centerIn: parent
                width: Math.min(implicitWidth, notice.width * 0.8)
                text: notice.said
                shadowEnabled: false
                font: Qt.font({ "family": "Jost", "pixelSize": Math.round(Math.max(17.0, notice.height * 0.021)) })
                color: notice.look.text || "white"
                inkOpacity: 1.0
                elide: Text.ElideRight
                horizontalAlignment: Text.AlignHCenter
            }
        }
    }
}
