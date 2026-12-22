// Transient notices (`studio.message`: clamps, rejected values, what a save did), with one optional action.
import QtQuick

Rectangle {
    visible: studio.message !== ""
    width: Math.min(parent.width - 40, noticeText.implicitWidth + 60
                    + (noticeAction.visible ? noticeAction.implicitWidth + 10 : 0)); height: 32; radius: 6
    color: shell.cRaised; border.width: 1; border.color: shell.cOutline
    Text { id: noticeText; anchors.verticalCenter: parent.verticalCenter; x: 12
           width: Math.min(implicitWidth, parent.width - 60
                           - (noticeAction.visible ? noticeAction.implicitWidth + 10 : 0))
           elide: Text.ElideRight
           text: studio.message; color: shell.cText; font.pixelSize: shell.fontBase - 1 }
    // A notice may offer one action (e.g. Retry a failed analysis).
    StudioButton { id: noticeAction; objectName: "noticeAction"; visible: studio.messageAction !== ""
                   text: studio.messageAction; height: 24; textSize: shell.fontBase - 1
                   anchors.verticalCenter: parent.verticalCenter
                   anchors.left: noticeText.right; anchors.leftMargin: 10
                   onClicked: studio.runMessageAction() }
    Text { anchors.right: parent.right; anchors.rightMargin: 10; anchors.verticalCenter: parent.verticalCenter
           text: "✕"; color: shell.cDim
           MouseArea { anchors.fill: parent; anchors.margins: -6; onClicked: studio.dismissMessage() } }
}
