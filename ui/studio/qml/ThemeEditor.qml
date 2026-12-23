// The Theme Studio's editor: the selected part (`studio.editor`, its controls and where its value comes from), or the
// selected colour and everywhere it goes. The controls are the Studios' shared ones.
import QtQuick
import QtQuick.Controls.Basic as C

Item {
    id: area
    objectName: "themeEditor"
    readonly property var editor: studio.editor
    readonly property var origin: studio.origin
    readonly property bool part: editor.key !== undefined
    readonly property bool set: !part && editor.colour !== undefined
    readonly property real wanted: part || set ? content.implicitHeight + 26 : 62
    Rectangle { x: 0; width: parent.width; height: 1; color: shell.cOutlineSoft }
    Text {
        visible: !area.part && !area.set
        anchors.centerIn: parent
        width: parent.width - 40; wrapMode: Text.Wrap; horizontalAlignment: Text.AlignHCenter
        color: shell.cDim; font.pixelSize: shell.fontBase
        text: studio.panel === "parts" ? "Choose a part to edit it." : "Choose a colour to change it everywhere it is used."
    }
    C.ScrollView {
        id: scroll
        objectName: "inspectorScroll"
        anchors.fill: parent; anchors.topMargin: 12; anchors.bottomMargin: 12
        contentWidth: width
        clip: true
        C.ScrollBar.horizontal.policy: C.ScrollBar.AlwaysOff     // unseen, it took the clicks of the last row
        C.ScrollBar.vertical: C.ScrollBar {
            anchors.right: parent.right; anchors.rightMargin: 4
            height: parent.height
            policy: content.implicitHeight > scroll.height ? C.ScrollBar.AlwaysOn : C.ScrollBar.AlwaysOff
            contentItem: Rectangle { implicitWidth: 6; radius: 3; color: shell.cOutline }
        }
        Column {
            id: content
            x: 16
            width: area.width - 32
            spacing: 8

            Item {                      // what it is, and the two ways back
                visible: area.part
                width: parent.width; height: 36
                Column {
                    width: ways.x - 8
                    spacing: 1
                    Text { objectName: "partTitle"; width: parent.width; elide: Text.ElideRight; text: area.editor.title || ""
                           color: shell.cText; font.pixelSize: shell.fontBase + 2; font.bold: true }
                    Text { width: parent.width; elide: Text.ElideRight; text: area.editor.where || ""
                           color: shell.cDim; font.pixelSize: shell.fontBase - 2 }
                }
                Row {
                    id: ways
                    anchors.right: parent.right; y: 4
                    spacing: 6
                    ShowButton { objectName: "showPart"; tip: "Show where this is on the stage" }
                    StudioButton {
                        objectName: "inheritButton"
                        visible: area.editor.canInherit === true
                        text: "Inherit"; textSize: shell.fontBase - 1; height: 26
                        enabledState: area.origin.own === true
                        tip: "Say nothing here and follow " + ((area.origin.above || {}).from || "")
                        onClicked: studio.inheritPart(area.editor.key)
                    }
                    StudioButton {
                        objectName: "originalButton"
                        text: "Original"; textSize: shell.fontBase - 1; height: 26
                        enabledState: area.origin.changed === true
                        tip: "As the Studio opened with it: " + ((area.origin.original || {}).text || "")
                        onClicked: studio.revertPart(area.editor.key)
                    }
                }
            }
            Row {                       // whose value this is
                objectName: "originLine"
                visible: area.part && area.editor.canInherit === true
                width: parent.width
                spacing: 8
                Text { objectName: "originWord"; text: area.origin.own === true ? "Set Here" : "Inherited"
                       color: area.origin.own === true ? shell.cAccent : shell.cText; font.bold: true
                       font.pixelSize: shell.fontBase - 1; anchors.verticalCenter: parent.verticalCenter }
                Text { text: area.origin.own === true ? "over" : "from"; color: shell.cDim
                       font.pixelSize: shell.fontBase - 1; anchors.verticalCenter: parent.verticalCenter }
                Swatch { id: aboveSwatch; colours: (area.origin.above || {}).swatches || []
                         anchors.verticalCenter: parent.verticalCenter }
                Text {
                    id: aboveText
                    objectName: "inheritsFrom"
                    readonly property string key: (area.origin.above || {}).key || ""
                    readonly property string value: (area.origin.above || {}).text || ""
                    width: parent.width - x; elide: Text.ElideRight
                    text: ((area.origin.above || {}).from || "") + (value !== "" ? "  " + value : "")
                    color: key !== "" ? shell.cText : shell.cDim
                    font.pixelSize: shell.fontBase - 1; font.underline: key !== "" && aboveMouse.containsMouse
                    anchors.verticalCenter: parent.verticalCenter
                    MouseArea { id: aboveMouse; anchors.fill: parent; hoverEnabled: true; enabled: aboveText.key !== ""
                                cursorShape: Qt.PointingHandCursor; onClicked: studio.selectPart(aboveText.key) }
                }
            }
            Row {                       // where this user does not see the theme's value
                id: personalLine
                objectName: "personalLine"
                readonly property var style: area.part ? (area.origin.personal || {}) : ({})
                visible: style.text !== undefined
                width: parent.width
                spacing: 8
                Text { text: "Your Style Override"; color: shell.cText; font.pixelSize: shell.fontBase - 1; font.bold: true
                       anchors.verticalCenter: parent.verticalCenter }
                Swatch { colours: personalLine.style.swatches || []; anchors.verticalCenter: parent.verticalCenter }
                Text { objectName: "personalText"; width: parent.width - x; elide: Text.ElideRight
                       text: personalLine.style.text || ""; color: shell.cText; font.pixelSize: shell.fontBase - 1
                       anchors.verticalCenter: parent.verticalCenter }
                HoverHandler { id: personalHover }
                C.ToolTip.visible: personalHover.hovered
                C.ToolTip.text: "What you see there instead. It is yours, not the theme's: the preview shows the theme alone."
                C.ToolTip.delay: 500
            }
            Item {
                visible: area.set
                width: parent.width; height: 26
                Text { objectName: "setPlaces"; width: showColour.x - 8; elide: Text.ElideRight; text: area.editor.places || ""
                       color: shell.cText; font.pixelSize: shell.fontBase; anchors.verticalCenter: parent.verticalCenter }
                ShowButton { id: showColour; objectName: "showColour"; anchors.right: parent.right
                             tip: "Show these places on the stage" }
            }

            Controls { rows: area.editor.lead || [] }
            ColourPicker {
                id: picker
                objectName: "colourPicker"
                visible: area.editor.colour !== undefined && area.editor.colour !== ""
                width: parent.width
                hex: visible && studio.values[area.editor.colour] !== undefined ? studio.values[area.editor.colour] : "#808080"
                onChanged: function(colour) { studio.previewColour(area.editor.colour, colour) }
                onPicked: function(colour) { studio.previewColour(area.editor.colour, colour); studio.endEdit() }
            }
            Row {                       // the theme's own colours
                id: paletteRow
                objectName: "palette"
                visible: picker.visible
                width: parent.width
                spacing: 4
                Repeater {
                    model: studio.palette
                    delegate: Rectangle {
                        objectName: "paletteColour"
                        width: (paletteRow.width - 13 * paletteRow.spacing) / 14; height: 20; radius: 4
                        color: modelData
                        border.width: paletteMouse.containsMouse ? 2 : 1
                        border.color: paletteMouse.containsMouse ? shell.cAccent : shell.cOutline
                        MouseArea { id: paletteMouse; anchors.fill: parent; hoverEnabled: true
                                    cursorShape: Qt.PointingHandCursor
                                    onClicked: studio.commitColour(area.editor.colour, modelData) }
                        C.ToolTip.visible: paletteMouse.containsMouse
                        C.ToolTip.text: String(modelData).toUpperCase() + ", already in this theme"
                        C.ToolTip.delay: 500
                    }
                }
            }
            Loader {
                active: (area.editor.gradient || {}).id !== undefined
                visible: active
                width: parent.width
                sourceComponent: GradientRow { width: content.width; row: area.editor.gradient }
            }
            Controls { rows: area.editor.rows || [] }
            Item {
                readonly property bool coloured: area.part && area.editor.colour !== ""
                readonly property string followers: area.part ? (area.origin.followers || "") : ""
                visible: coloured || followers !== ""
                width: parent.width; height: 26
                Text { objectName: "followers"; text: parent.followers
                       width: parent.coloured ? colourLink.x - 8 : parent.width; elide: Text.ElideRight
                       color: shell.cDim; font.pixelSize: shell.fontBase - 1; anchors.verticalCenter: parent.verticalCenter }
                StudioButton { id: colourLink; objectName: "everywhereButton"
                               visible: parent.coloured
                               anchors.right: parent.right
                               text: "Change Everywhere"; icon: "palette"; iconSize: 14; textSize: shell.fontBase - 1; height: 26
                               tip: "Open this colour in Colours: every place that uses it, changed together"
                               onClicked: studio.openColour() }
            }
        }
    }
    component ShowButton: StudioButton {
        icon: "eye"; iconSize: 15; width: 34; height: 26
        enabledState: studio.previewStopped === ""
        onClicked: studio.showPlaces()
    }
    component Controls: Column {
        property var rows: []
        visible: rows.length > 0
        width: content.width
        spacing: 2
        Repeater {
            model: parent.rows
            delegate: Loader {
                width: content.width
                property var rowData: modelData
                sourceComponent: modelData.control === "choice" ? choice : scalar
            }
        }
    }
    Component { id: scalar; ScalarRow { row: parent.rowData } }
    Component { id: choice; ChoiceRow { row: parent.rowData } }
}
