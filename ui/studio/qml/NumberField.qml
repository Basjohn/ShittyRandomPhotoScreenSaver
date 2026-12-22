// Exact entry: shows the value; editing commits on Enter / focus loss. Values start at the left edge.
import QtQuick

Rectangle {
    id: nf
    property string propId: ""
    property int endpoint: 0
    property string display: ""
    // The value starts at the left of its box (the Settings spin rule).
    readonly property bool startsAtLeft: input.horizontalAlignment === TextInput.AlignLeft
    implicitWidth: 64
    implicitHeight: 24
    radius: 4
    color: shell.cInput
    border.width: 1
    border.color: input.activeFocus ? shell.cAccent : shell.cOutlineSoft
    TextInput {
        id: input
        objectName: "valueInput"
        anchors.fill: parent
        anchors.margins: 4
        horizontalAlignment: TextInput.AlignLeft
        verticalAlignment: TextInput.AlignVCenter
        color: shell.cText
        font.pixelSize: shell.fontBase - 1
        selectByMouse: true
        selectionColor: shell.cAccentSoft; selectedTextColor: shell.cText
        text: nf.display
        activeFocusOnTab: true
        Accessible.name: "Exact value"
        onEditingFinished: if (text !== nf.display) studio.commitText(nf.propId, nf.endpoint, text)
        Keys.onEscapePressed: { text = nf.display; focus = false }
    }
    Binding { target: input; property: "text"; value: nf.display; when: !input.activeFocus }
    Connections {
        target: studio
        function onRevealed(id, endpoint) {
            if (id !== nf.propId || endpoint !== nf.endpoint) return
            input.forceActiveFocus(); input.selectAll()
            Qt.callLater(function() {
                var scroll = nf.parent
                while (scroll && scroll.objectName !== "inspectorScroll") scroll = scroll.parent
                if (!scroll) return
                var flick = scroll.contentItem
                var p = nf.mapToItem(flick.contentItem, 0, 0)
                flick.contentY = Math.max(0, Math.min(flick.contentHeight - flick.height, p.y - 80))
            })
        }
    }
}
