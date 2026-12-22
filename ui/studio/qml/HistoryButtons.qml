// The header's edit history: the modified mark, undo, redo and revert.
import QtQuick

Row {
    spacing: 8
    Text {
        // Always takes its room: appearing with the first edit, it pushed the buttons aside and could
        // wrap the header, which resized the preview and replayed its history.
        objectName: "modifiedLabel"
        anchors.verticalCenter: parent.verticalCenter
        opacity: studio.dirty ? 1 : 0
        text: "● Modified"
        color: shell.cAccent; font.pixelSize: shell.fontBase - 1; font.bold: true
        Accessible.ignored: !studio.dirty
        Accessible.name: "Modified since the Studio opened"
    }
    StudioButton { icon: "undo"; iconSize: 18; width: 36; enabledState: studio.canUndo
                   tip: studio.canUndo ? "Undo " + studio.undoText + " (Ctrl+Z)" : "Nothing to undo"
                   onClicked: studio.undo() }
    StudioButton { icon: "redo"; iconSize: 18; width: 36; enabledState: studio.canRedo
                   tip: studio.canRedo ? "Redo " + studio.redoText + " (Ctrl+Y)" : "Nothing to redo"
                   onClicked: studio.redo() }
    StudioButton { icon: "reset"; iconSize: 18; width: 36; enabledState: studio.dirty
                   tip: "Revert: restore everything to the state the Studio opened with (undoable)"
                   onClicked: studio.revertAll() }
}
