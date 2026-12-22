// One line that never overflows: elided to its width, the full text on hover when it is cut.
import QtQuick
import QtQuick.Controls.Basic as C

Text {
    id: hint
    objectName: "hintText"
    property string full: text
    elide: Text.ElideRight
    maximumLineCount: 1
    color: shell.cDim
    font.pixelSize: shell.fontBase - 3
    MouseArea { id: hintArea; anchors.fill: parent; hoverEnabled: true; acceptedButtons: Qt.NoButton }
    C.ToolTip.visible: hintArea.containsMouse && hint.truncated
    C.ToolTip.text: hint.full
    C.ToolTip.delay: 300
}
