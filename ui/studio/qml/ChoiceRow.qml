// Choices stand behind their label where they fit on one line there; otherwise they get a full-width row of their own
// under it, where chips wrap freely and never overlap.
import QtQuick
import QtQuick.Controls.Basic as C

Column {
    id: choiceRow
    property var row
    readonly property int current: row.choices.indexOf(studio.values[row.id])
    readonly property string note: row.notes && current >= 0 && current < row.notes.length ? row.notes[current] : ""
    spacing: 4
    topPadding: 2
    bottomPadding: 4
    Item {
        id: line
        // Measured as if every chip were the chosen one (bold): picking another never moves the row.
        readonly property bool beside: {
            var all = -chips.spacing
            for (var i in row.choices) all += Math.ceil(chosenFont.advanceWidth(row.choices[i])) + 20 + chips.spacing
            return all <= choiceRow.width - 126
        }
        FontMetrics { id: chosenFont; font.pixelSize: shell.fontBase - 1; font.bold: true }
        width: choiceRow.width
        height: beside ? Math.max(choiceLabel.implicitHeight, chips.height) : 24 + chips.height
        RowLabel { id: choiceLabel; text: row.label; icon: row.icon || ""; tip: row.tooltip; propId: row.id
                   height: line.beside ? line.height : 20; width: line.beside ? 118 : line.width }
        Flow {
            id: chips
            x: line.beside ? 126 : 0; y: line.beside ? (line.height - height) / 2 : 24
            width: line.width - x
            spacing: 6
            Repeater {
                model: row.choices
                delegate: Chip {
                    text: modelData; selected: studio.values[row.id] === modelData
                    onPicked: studio.commitValue(row.id, 0, modelData)
                    HoverHandler { id: chipHover }
                    C.ToolTip.visible: chipHover.hovered && row.notes && index < row.notes.length
                    C.ToolTip.text: row.notes && index < row.notes.length ? row.notes[index] : ""
                    C.ToolTip.delay: 400
                }
            }
        }
    }
    Text {
        visible: choiceRow.note !== ""
        width: choiceRow.width
        wrapMode: Text.Wrap
        text: choiceRow.note
        color: shell.cDim
        font.pixelSize: shell.fontBase - 2
    }
}
