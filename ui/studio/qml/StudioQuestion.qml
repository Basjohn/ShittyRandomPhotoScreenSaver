// A Studio's own question or message (`studio.question`), over the whole Studio: everything behind it is dimmed and takes
// nothing while the Studio waits (`studio.waiting`), for this or for a file dialog of the system's.
import QtQuick
import SRPSS.StudioChrome 1.0

Item {
    id: asking
    objectName: "studioQuestionLayer"
    readonly property var asked: studio.question
    readonly property bool up: studio.waiting && asked.title !== undefined
    property var shown: ({ "title": "", "text": "", "kind": "", "hasEntry": false, "buttons": [] })     // also while it fades
    onAskedChanged: {
        if (asked.title === undefined) return
        shown = asked
        entry.text = asked.entry
        if (asked.hasEntry) { entry.forceActiveFocus(); entry.selectAll() } else resting.forceActiveFocus()
    }
    onUpChanged: if (!up) shell.forceActiveFocus()

    function answer(value) { studio.answer(value, entry.text) }
    function answerMain() {
        for (var at = 0; at < shown.buttons.length; at++)
            if (shown.buttons[at].look === "main") { answer(shown.buttons[at].value); return }
    }

    Rectangle {                         // the Studio is not to be used now: neither clicked nor hovered
        objectName: "studioDimmed"
        anchors.fill: parent
        radius: shell.windowFillRadius
        color: "#000000"
        opacity: studio.waiting ? 0.6 : 0
        visible: opacity > 0
        Behavior on opacity { NumberAnimation { duration: 160; easing.type: Easing.OutCubic } }
        MouseArea { anchors.fill: parent; enabled: studio.waiting; hoverEnabled: true; acceptedButtons: Qt.AllButtons
                    onWheel: function(wheel) { wheel.accepted = true } }
    }
    FocusScope {
        id: card
        objectName: "studioQuestion"
        enabled: asking.up              // a click while it fades is for what is under it
        anchors.centerIn: parent
        width: Math.min(parent.width - 48, 460)
        height: content.implicitHeight + 40
        opacity: asking.up ? 1 : 0
        visible: opacity > 0
        Behavior on opacity { NumberAnimation { duration: 160; easing.type: Easing.OutCubic } }
        Accessible.role: Accessible.Dialog
        Accessible.name: asking.shown.title
        Keys.onPressed: function(event) {
            if (event.key === Qt.Key_Escape) asking.answer("")
            else if (event.key === Qt.Key_Return || event.key === Qt.Key_Enter) asking.answerMain()
            if (event.key !== Qt.Key_Tab && event.key !== Qt.Key_Backtab) event.accepted = true    // none reaches the Studio
        }
        Item { id: resting }            // no button looks chosen before the user goes to one
        StudioFrame {
            width: parent.width + 2 * shell.shadowX; height: parent.height + 2 * shell.shadowY
            radius: 10; strokeWidth: shell.cardBorder
            surfaceColor: shell.opaque(shell.cPanelBase); strokeColor: shell.cOutline
            shadowColor: shell.cShadow; shadowX: 2 * shell.shadowX; shadowY: 2 * shell.shadowY
        }
        Column {
            id: content
            x: 22; y: 20
            width: parent.width - 44
            spacing: 14
            Row {
                spacing: 10
                StudioIcon { visible: asking.shown.kind === "error"; name: "warning"; width: 22; height: 22; color: shell.cDanger
                             anchors.verticalCenter: parent.verticalCenter }
                Text { objectName: "questionTitle"; text: asking.shown.title; color: shell.cText
                       font.pixelSize: shell.fontBase + 4; font.bold: true; anchors.verticalCenter: parent.verticalCenter }
            }
            Text { objectName: "questionText"; width: parent.width; wrapMode: Text.Wrap; textFormat: Text.StyledText
                   text: asking.shown.text; color: shell.cText; font.pixelSize: shell.fontBase + 1; lineHeight: 1.15 }
            Rectangle {
                visible: asking.shown.hasEntry
                width: parent.width; height: 34; radius: 5
                color: shell.cInput; border.width: 1
                border.color: entry.activeFocus ? shell.cAccent : shell.cOutlineSoft
                TextInput {
                    id: entry
                    objectName: "questionEntry"
                    anchors.fill: parent; anchors.leftMargin: 10; anchors.rightMargin: 10
                    verticalAlignment: TextInput.AlignVCenter
                    color: shell.cText; font.pixelSize: shell.fontBase + 1
                    maximumLength: asking.shown.longest || 60; selectByMouse: true; clip: true
                    selectionColor: shell.cAccentSoft; selectedTextColor: shell.cText
                    activeFocusOnTab: true
                    Accessible.name: asking.shown.title
                }
            }
            Item {                      // what loses work stands apart, on the other side
                width: parent.width; height: 40
                Row {
                    x: -11                                  // its words start where the text above does
                    anchors.bottom: parent.bottom
                    spacing: 8
                    Buttons { model: asking.shown.buttons.filter(function(button) { return button.look === "apart" }) }
                }
                Row {
                    anchors.bottom: parent.bottom; anchors.right: parent.right
                    spacing: 10
                    Buttons { model: asking.shown.buttons.filter(function(button) { return button.look !== "apart" }) }
                }
            }
        }
    }
    component Buttons: Repeater {
        delegate: StudioButton {
            objectName: "questionButton"
            property string answers: modelData.value
            text: modelData.label
            height: 34; width: plain ? implicitWidth : Math.max(96, implicitWidth + 12)
            filled: modelData.look === "main"; plain: modelData.look === "apart"
            onClicked: asking.answer(modelData.value)
        }
    }
}
