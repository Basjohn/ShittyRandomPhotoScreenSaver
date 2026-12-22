// What a Studio's preview waits for, in a few words (`busy`; "" for nothing); fades in and out.
import QtQuick

Rectangle {
    id: chip
    objectName: "previewBusy"
    property string busy: ""
    // A wait shorter than this never shows.
    property int patience: 0
    property string shownText: ""
    width: words.implicitWidth + 20; height: words.implicitHeight + 10
    radius: 6; color: shell.opaque(shell.cPanel)
    border.width: shell.cardBorder; border.color: shell.cOutlineSoft
    opacity: busy !== "" ? 1 : 0     // at 0 it is not drawn
    Behavior on opacity {
        SequentialAnimation {
            PauseAnimation { duration: chip.busy !== "" ? chip.patience : 0 }
            NumberAnimation { duration: 180 }
        }
    }
    onBusyChanged: if (busy !== "") shownText = busy
    Component.onCompleted: if (busy !== "") shownText = busy
    Text { id: words; anchors.centerIn: parent; text: chip.shownText
           color: shell.cText; font.pixelSize: shell.fontBase - 1 }
}
