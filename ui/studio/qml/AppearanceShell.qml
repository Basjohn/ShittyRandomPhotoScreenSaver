// The Theme Studio's shell: the theme being edited, the surface it is seen on and (`studio`, AppearanceBridge) what
// the user does to it. The stage's pixels come from the preview process; nothing here imitates a product surface.
import QtQuick
import SRPSS.StudioChrome 1.0

EditorShell {
    id: shell
    objectName: "appearanceShell"
    titleText: "SRPSS THEME STUDIO"
    titleIcon: "palette"

    // A value being typed is entered first. A question may follow, so never from inside a handler.
    function save(asNew) {
        shell.forceActiveFocus()
        Qt.callLater(asNew ? studio.saveAsNew : studio.save)
    }

    Keys.onPressed: function(event) {
        if ((event.modifiers & Qt.ControlModifier) && event.key === Qt.Key_Z) {
            if (event.modifiers & Qt.ShiftModifier) studio.redo(); else studio.undo()
            event.accepted = true
        } else if ((event.modifiers & Qt.ControlModifier) && event.key === Qt.Key_Y) {
            studio.redo(); event.accepted = true
        } else if ((event.modifiers & Qt.ControlModifier) && event.key === Qt.Key_S) {
            shell.save((event.modifiers & Qt.ShiftModifier) !== 0); event.accepted = true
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
            MenuPill {
                id: themePill
                objectName: "themePill"
                anchors.verticalCenter: parent.verticalCenter
                text: studio.themeName; textSize: 17
                widest: parent.width - origin.width - 12
                menu: themeMenu
                tip: "Rename this theme, save it as a new one, or bring one in from a file"
                Accessible.name: "Theme: " + studio.themeName
                StudioMenu {
                    id: themeMenu
                    objectName: "themeMenu"
                    width: Math.max(themePill.width, 300)
                    onOpened: { nameInput.text = studio.themeName; nameInput.forceActiveFocus(); nameInput.selectAll() }
                    onAboutToHide: nameInput.keep()
                    contentItem: Column {
                        spacing: 4
                        Row {
                            leftPadding: 8; bottomPadding: 2; spacing: 10
                            Text { text: "Name"; color: shell.cDim; font.pixelSize: shell.fontBase - 1
                                   height: 28; verticalAlignment: Text.AlignVCenter }
                            Rectangle {
                                width: themeMenu.availableWidth - x - 4; height: 28; radius: 4
                                color: shell.cInput; border.width: 1
                                border.color: nameInput.activeFocus ? shell.cAccent : shell.cOutlineSoft
                                clip: true
                                TextInput {
                                    id: nameInput
                                    objectName: "themeNameInput"
                                    anchors.fill: parent; anchors.leftMargin: 8; anchors.rightMargin: 8
                                    verticalAlignment: TextInput.AlignVCenter
                                    color: shell.cText; font.pixelSize: shell.fontBase
                                    maximumLength: 60; selectByMouse: true; clip: true
                                    selectionColor: shell.cAccentSoft; selectedTextColor: shell.cText
                                    Accessible.name: "Theme Name"
                                    function keep() {
                                        var said = text.trim()
                                        if (said !== "" && said !== studio.themeName) studio.renameTheme(said)
                                        text = studio.themeName
                                    }
                                    onAccepted: themeMenu.close()
                                    Keys.onEscapePressed: { text = studio.themeName; themeMenu.close() }
                                }
                            }
                        }
                        Rectangle { width: themeMenu.availableWidth; height: 1; color: shell.cOutline }
                        Repeater {
                            model: [
                                { key: "new", label: "Save As New Theme…", icon: "copy",
                                  tip: "Save what you see as another theme of your own and use it (Ctrl+Shift+S). This one stays as it is." },
                                { key: "export", label: "Export to a File…", icon: "upload",
                                  tip: "Write the theme as you see it to a file, to keep or to share." },
                                { key: "import", label: "Import From a File…", icon: "download",
                                  tip: "Edit a theme somebody gave you. Nothing is saved or used until you save it; Undo takes it back." }
                            ]
                            delegate: MenuAction {
                                objectName: "themeAction"
                                property string actionKey: modelData.key
                                width: themeMenu.availableWidth
                                text: modelData.label; icon: modelData.icon; tip: modelData.tip
                                onPicked: {
                                    themeMenu.close()
                                    if (modelData.key === "new") shell.save(true)
                                    else if (modelData.key === "export") Qt.callLater(studio.exportTheme)
                                    else Qt.callLater(studio.importTheme)
                                }
                            }
                        }
                    }
                }
            }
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
            StudioButton { objectName: "saveButton"; text: "Save"; icon: "save"; enabledState: studio.canSave; filled: studio.canSave
                           tip: studio.saveText; onClicked: shell.save(false) }
            StudioButton { objectName: "closeButton"; text: "Close"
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
            Rectangle {                 // what is edited is not on this page
                id: offer
                objectName: "stageOffer"
                readonly property bool on: studio.offerText !== "" && studio.previewStopped === ""
                property string words: ""
                property string action: ""
                function take() { if (studio.offerText !== "") { words = studio.offerText; action = studio.offerAction } }
                Connections { target: studio; function onOutlineChanged() { offer.take() } }
                anchors.horizontalCenter: parent.horizontalCenter
                anchors.bottom: parent.bottom; anchors.bottomMargin: 14; z: 2
                opacity: on ? 1 : 0
                visible: opacity > 0
                Behavior on opacity { NumberAnimation { duration: 180 } }
                width: offerRow.width + 26; height: 42
                radius: 8; color: shell.opaque(shell.cRaised)
                border.width: shell.cardBorder; border.color: shell.cAccent
                Row {
                    id: offerRow
                    x: 14; anchors.verticalCenter: parent.verticalCenter
                    spacing: 12
                    Text { objectName: "offerText"; text: offer.words; color: shell.cText; font.pixelSize: shell.fontBase
                           anchors.verticalCenter: parent.verticalCenter
                           width: Math.min(implicitWidth, well.width - 90 - (offerButton.visible ? offerButton.width + 12 : 0))
                           elide: Text.ElideRight }
                    StudioButton { id: offerButton; objectName: "offerButton"; visible: offer.action !== ""; text: offer.action
                                   height: 28; filled: true; onClicked: studio.takeOffer() }
                    StudioButton { objectName: "offerClose"; icon: "close"; iconSize: 13; width: 26; height: 26; plain: true
                                   anchors.verticalCenter: parent.verticalCenter
                                   tip: "Put this away"; onClicked: studio.dismissOffer() }
                }
            }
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
                   ["undo", "Ctrl+Z / Ctrl+Y", "Undo and redo"],
                   ["save", "Ctrl+S", "Save as a theme of your own and use it; its name opens the menu to rename, export and import"]]
    }
}
