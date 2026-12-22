// The Theme Studio's shell: the theme being edited, the surface it is seen on and (`studio`, AppearanceBridge) what
// the user does to it. The stage's pixels come from the preview process; nothing here imitates a product surface.
import QtQuick
import SRPSS.StudioChrome 1.0

EditorShell {
    id: shell
    objectName: "appearanceShell"
    titleText: "SRPSS THEME STUDIO"
    titleIcon: "palette"

    Keys.onPressed: function(event) {
        if ((event.modifiers & Qt.ControlModifier) && event.key === Qt.Key_Z) {
            if (event.modifiers & Qt.ShiftModifier) studio.redo(); else studio.undo()
            event.accepted = true
        } else if ((event.modifiers & Qt.ControlModifier) && event.key === Qt.Key_Y) {
            studio.redo(); event.accepted = true
        } else if (event.key === Qt.Key_F1 || event.key === Qt.Key_Question) {
            help.open = !help.open; event.accepted = true
        } else if (event.key === Qt.Key_Escape && help.open) {
            help.open = false; event.accepted = true
        } else if (event.key === Qt.Key_Escape && studio.picking) {
            studio.setPicking(false); event.accepted = true
        } else if (event.key === Qt.Key_Escape) {
            Qt.callLater(studio.requestCloseFrom, "escape"); event.accepted = true   // never tear down inside the handler
        }
    }

    component StageLabel: Text {
        color: shell.cDim; font.pixelSize: shell.fontBase - 1
        height: 26; verticalAlignment: Text.AlignVCenter; rightPadding: 2
    }

    // Header -------------------------------------------------------------------------
    Rectangle {
        id: header
        y: shell.titleBarHeight
        width: parent.width; height: 56
        color: shell.cHeader
        gradient: shell.translucent ? null : headerGradient
        Gradient {
            id: headerGradient
            GradientStop { position: 0.0; color: Qt.lighter(shell.cHeader, 1.3) }
            GradientStop { position: 1.0; color: shell.cHeader }
        }
        Rectangle { anchors.top: parent.top; width: parent.width; height: 1; color: shell.cOutlineSoft }
        Rectangle { anchors.bottom: parent.bottom; width: parent.width; height: 1; color: shell.cOutlineSoft }
        Row {
            anchors.left: parent.left; anchors.leftMargin: 18
            anchors.right: actions.left; anchors.rightMargin: 18
            anchors.verticalCenter: parent.verticalCenter
            spacing: 12
            Text { id: themeName; objectName: "themeName"; text: studio.themeName; color: shell.cText; font.pixelSize: 19
                   width: Math.min(implicitWidth, parent.width - origin.width - 12); elide: Text.ElideRight
                   anchors.verticalCenter: parent.verticalCenter }
            Text { id: origin; objectName: "themeOrigin"; text: studio.themeOrigin; color: shell.cDim
                   font.pixelSize: shell.fontBase; anchors.verticalCenter: parent.verticalCenter }
        }
        Row {
            id: actions
            anchors.right: parent.right; anchors.rightMargin: 14
            anchors.verticalCenter: parent.verticalCenter
            spacing: 8
            HistoryButtons {}
            StudioButton { objectName: "helpButton"; icon: "help"; iconSize: 18; width: 34; checked: help.open
                           tip: "How the Theme Studio works (F1)"; onClicked: help.open = !help.open }
            StudioButton { objectName: "closeButton"; text: "Close"; primary: true
                           tip: "Close the Studio and return to Settings"
                           onClicked: Qt.callLater(studio.requestCloseFrom, "close button") }
        }
    }

    WorkspaceTabs { id: tabs; y: header.y + header.height }

    // Stage --------------------------------------------------------------------------
    Item {
        id: stagePanel
        objectName: "stagePanel"
        x: 10; y: tabs.y + tabs.height
        width: sidePanel.x - x - 12; height: parent.height - y - 12
        StudioFrame {
            z: -1
            width: parent.width + shell.shadowX; height: parent.height + shell.shadowY
            radius: 8; strokeWidth: shell.cardBorder
            surfaceColor: shell.cPanelFill; strokeColor: shell.cOutline; surfaceTopColor: shell.cPanelFillTop
            shadowColor: shell.cShadow; shadowX: shell.shadowX; shadowY: shell.shadowY
        }
        Flow {                          // what the stage shows of this view
            id: pageRow
            objectName: "stagePages"
            anchors.left: parent.left; anchors.leftMargin: 14
            anchors.right: pick.left; anchors.rightMargin: 14
            y: 9
            spacing: 8
            Repeater {
                model: studio.pages
                delegate: Chip { objectName: "pageChip"; text: modelData.title; selected: studio.page === modelData.id
                                 onPicked: studio.setPage(modelData.id) }
            }
        }
        StudioButton {
            id: pick
            objectName: "pickButton"
            anchors.right: parent.right; anchors.rightMargin: 14
            y: 9; height: 26
            icon: "target"; iconSize: 15; text: "Pick a Part"; textSize: shell.fontBase - 1
            checked: studio.picking; enabledState: stage.live && studio.previewStopped === ""
            tip: "Point at the stage to see which part of the theme is there, and click to edit it"
            onClicked: studio.setPicking(!studio.picking)
        }
        Item {
            id: well
            x: 10; y: pageRow.y + pageRow.height + 9
            width: parent.width - 20; height: looks.y - y - 9
            StudioFrame { z: -2; anchors.fill: parent; radius: 8; strokeWidth: shell.cardBorder
                          surfaceColor: shell.cViewport; strokeColor: shell.cOutlineSoft }
            PreviewStage {
                id: stage
                anchors.fill: parent; anchors.margins: 1
                opacity: studio.previewStopped !== "" ? 0.35 : 1
                Behavior on opacity { NumberAnimation { duration: 180 } }
            }
            StudioFrame { z: 1; anchors.fill: parent; radius: 8; strokeWidth: shell.cardBorder
                          strokeColor: shell.cOutlineSoft; strokeOnly: true }
            BusyChip { busy: studio.previewBusy !== "" ? studio.previewBusy : studio.searching; patience: stage.live ? 250 : 0; anchors.centerIn: parent; z: 2 }
            Rectangle {
                objectName: "previewStopped"
                anchors.centerIn: parent; z: 3
                visible: opacity > 0
                opacity: studio.previewStopped !== "" ? 1 : 0
                Behavior on opacity { NumberAnimation { duration: 180 } }
                width: stoppedRow.width + 32; height: stoppedRow.height + 24
                radius: 8; color: shell.opaque(shell.cRaised)
                border.width: shell.cardBorder; border.color: shell.cOutline
                Row {
                    id: stoppedRow
                    anchors.centerIn: parent
                    spacing: 16
                    Text { text: studio.previewStopped; color: shell.cText; font.pixelSize: shell.fontBase
                           anchors.verticalCenter: parent.verticalCenter }
                    StudioButton { objectName: "restartPreview"; text: "Start It Again"; primary: true
                                   onClicked: studio.restartPreview() }
                }
            }
        }
        Item {                          // how it shows it
            id: looks
            anchors.left: parent.left; anchors.leftMargin: 14
            anchors.right: parent.right; anchors.rightMargin: 14
            anchors.bottom: parent.bottom; anchors.bottomMargin: 9
            height: 26
            Row {
                objectName: "stageStates"
                spacing: 8
                visible: opacity > 0
                opacity: studio.states.length > 0 ? 1 : 0
                Behavior on opacity { NumberAnimation { duration: 180 } }
                StageLabel { text: "Controls" }
                Repeater {
                    model: studio.states
                    delegate: Chip { objectName: "stateChip"; text: modelData.title; selected: studio.state === modelData.id
                                     onPicked: studio.setState(modelData.id) }
                }
            }
            Row {
                anchors.right: parent.right
                spacing: 8
                StageLabel { text: "Behind It" }
                Repeater {
                    model: studio.backdrops
                    delegate: Chip { objectName: "backdropChip"; text: modelData.title
                                     selected: studio.backdrop === modelData.id
                                     onPicked: studio.setBackdrop(modelData.id) }
                }
            }
        }
    }

    ThemePanel {
        id: sidePanel
        x: parent.width - width - 10; y: stagePanel.y
        width: 400; height: stagePanel.height
    }

    NoticeBar { anchors.horizontalCenter: parent.horizontalCenter; y: parent.height - height - 24; z: 50 }

    HelpOverlay {
        id: help
        tabsTitle: "Views"
        intro: "The Theme Studio shows a whole theme on SRPSS's own surfaces: the real Settings window and the real widget "
               + "cards, drawn with the theme while your own Settings window keeps the look it has."
        gestures: [["palette", "Colours", "Change a colour everywhere the theme uses it, in one go"],
                   ["grid", "Parts", "Change one part of the theme, or let it inherit from another"],
                   ["target", "Pick a Part", "Point at the stage to see which part is there; click to edit it"],
                   ["eye", "Show", "Light the selected part, or every place of the selected colour, on the stage"],
                   ["view", "Page chips", "Show another page or set of cards of this view"],
                   ["button", "Controls", "Show every control as it is under the pointer, pressed or disabled"],
                   ["sun", "Behind It", "Put a dark or a bright photograph behind the surfaces"],
                   ["undo", "Ctrl+Z / Ctrl+Y", "Undo and redo"]]
    }
}
