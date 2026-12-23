// The Theme Studio's side panel: what the theme is made of, listed by part or by colour, and the editor of what is
// selected. `studio.partRows` and `studio.colourRows` are the two lists (ui/studio/appearance/row_list.py).
import QtQuick
import QtQuick.Controls.Basic as C
import SRPSS.StudioChrome 1.0

Item {
    id: panel
    objectName: "themePanel"
    readonly property bool parts: studio.panel === "parts"

    StudioFrame {
        z: -1
        width: parent.width + shell.shadowX; height: parent.height + shell.shadowY
        radius: 8; strokeWidth: shell.cardBorder
        surfaceColor: shell.cPanelFill; strokeColor: shell.cOutline; surfaceTopColor: shell.cPanelFillTop
        shadowColor: shell.cShadow; shadowX: shell.shadowX; shadowY: shell.shadowY
    }

    // What is listed --------------------------------------------------------------
    Row {
        id: lists
        x: 12; y: 10
        width: parent.width - 24
        spacing: 8
        Repeater {
            model: [{"id": "parts", "title": "Parts", "icon": "menu", "tip": "Every part of the theme, by where it is"},
                    {"id": "colours", "title": "Colours", "icon": "palette",
                     "tip": "Every colour of the theme: change one everywhere it is used"}]
            delegate: StudioButton {
                objectName: "panelTab"
                property string panelId: modelData.id
                width: (lists.width - lists.spacing) / 2
                text: modelData.title; icon: modelData.icon; iconSize: 16; tip: modelData.tip
                checked: studio.panel === modelData.id
                onClicked: studio.setPanel(modelData.id)
            }
        }
    }
    Rectangle {
        id: searchBox
        x: 12; y: lists.y + lists.height + 8
        width: parent.width - 24; height: 28; radius: 5
        color: shell.cInput
        border.width: 1; border.color: searchInput.activeFocus ? shell.cAccent : shell.cOutlineSoft
        TextInput {
            id: searchInput
            objectName: "partSearch"
            x: 10; width: parent.width - 40; anchors.verticalCenter: parent.verticalCenter
            color: shell.cText; font.pixelSize: shell.fontBase - 1; selectByMouse: true; clip: true
            selectionColor: shell.cAccentSoft; selectedTextColor: shell.cText
            activeFocusOnTab: true
            Accessible.name: "Search"
            text: studio.search
            onTextEdited: studio.setSearch(text)
            Keys.onEscapePressed: function(event) {
                if (text === "") { event.accepted = false; return }
                studio.setSearch("")
            }
            Binding { target: searchInput; property: "text"; value: studio.search }
            Text { visible: searchInput.text === ""; color: shell.cDim; font.pixelSize: shell.fontBase - 1
                   text: panel.parts ? "Search Parts or Colours" : "Search Colours or Where They Are" }
        }
        Text {
            objectName: "clearSearch"
            visible: searchInput.text !== ""
            anchors.right: parent.right; anchors.rightMargin: 10; anchors.verticalCenter: parent.verticalCenter
            text: "✕"; color: shell.cDim; font.pixelSize: shell.fontBase - 1
            MouseArea { anchors.fill: parent; anchors.margins: -8; cursorShape: Qt.PointingHandCursor
                        onClicked: studio.setSearch("") }
        }
    }
    Row {
        id: filters
        x: 12; y: searchBox.y + searchBox.height + 8
        spacing: 6
        Repeater {
            model: studio.filters
            delegate: Chip { objectName: "filterChip"; text: modelData.title; selected: studio.filter === modelData.id
                             onPicked: studio.setFilter(modelData.id) }
        }
    }

    // The list --------------------------------------------------------------------
    component RowsView: ListView {
        id: view
        property bool shown: true
        property bool following: false      // keeping the selected row in view while the editor below takes its room
        onMovementStarted: following = false
        onHeightChanged: if (following && studio.selectedRow >= 0) positionViewAtIndex(studio.selectedRow, ListView.Contain)
        // The rows have the edges of the search above them; the scroll bar stands beside them in the panel's margin.
        x: searchBox.x
        y: filters.y + filters.height + 8
        width: panel.width - x - 3
        height: editorArea.y - y - 8
        clip: true
        boundsBehavior: Flickable.StopAtBounds
        cacheBuffer: 200
        visible: opacity > 0
        enabled: shown
        opacity: shown ? 1 : 0
        Behavior on opacity { NumberAnimation { duration: 160 } }
        delegate: ThemeRow {
            id: line
            width: searchBox.width
            // Its own fade, not the view's: a view that is scrolled while its rows come leaves them half there.
            NumberAnimation { id: arrival; target: line; property: "opacity"; from: 0; to: 1; duration: 180 }
            ListView.onAdd: arrival.start()
            kind: model.kind; rowId: model.rowId; title: model.title; icon: model.icon; isOpen: model.open
            now: model.now
            onPicked: { view.forceActiveFocus(); studio.pickRow(rowId) }
        }
        remove: Transition { NumberAnimation { property: "opacity"; to: 0; duration: 120 } }
        displaced: Transition { NumberAnimation { property: "y"; duration: 160; easing.type: Easing.OutCubic } }
        C.ScrollBar.vertical: C.ScrollBar {
            policy: view.contentHeight > view.height ? C.ScrollBar.AlwaysOn : C.ScrollBar.AlwaysOff
            contentItem: Rectangle { implicitWidth: 6; radius: 3; color: shell.cOutline }
        }
    }
    RowsView { id: partList; objectName: "partList"; model: studio.partRows; shown: panel.parts }
    RowsView { id: colourList; objectName: "colourList"; model: studio.colourRows; shown: !panel.parts }
    Text {
        objectName: "nothingFound"
        readonly property var list: panel.parts ? partList : colourList
        visible: list.count === 0
        x: 20; y: list.y + 16; width: parent.width - 40; wrapMode: Text.Wrap
        color: shell.cDim; font.pixelSize: shell.fontBase
        text: studio.search !== "" ? "Nothing in this theme matches." : "Nothing has been changed yet."
    }

    // The editor of what is selected ------------------------------------------------
    ThemeEditor {
        id: editorArea
        x: 1
        width: parent.width - 2
        // The list keeps room for three rows; what the editor then lacks is scrolled to.
        height: Math.min(wanted, panel.height * 0.62, panel.height - partList.y - 104)
        y: parent.height - height
        Behavior on height { NumberAnimation { duration: 180; easing.type: Easing.OutCubic } }
    }

    // Selecting a part brings its row into view.
    Connections {
        target: studio
        function onEditorChanged() {
            if (!panel.parts || !studio.editor.key) return
            if (studio.selectedRow < 0) return
            partList.following = true
            Qt.callLater(partList.positionViewAtIndex, studio.selectedRow, ListView.Contain)
        }
    }
}
