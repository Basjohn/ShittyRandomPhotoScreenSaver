// Choices get their own full-width row under the label: chips wrap freely and never overlap.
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
    RowLabel { text: row.label; icon: row.icon || ""; tip: row.tooltip; propId: row.id; height: 20; width: choiceRow.width }
    Flow {
        width: choiceRow.width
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
    Text {
        visible: choiceRow.note !== ""
        width: choiceRow.width
        wrapMode: Text.Wrap
        text: choiceRow.note
        color: shell.cDim
        font.pixelSize: shell.fontBase - 2
    }
}
