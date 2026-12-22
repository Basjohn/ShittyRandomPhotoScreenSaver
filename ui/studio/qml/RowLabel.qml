// A row's label in the 118 px label column. A label longer than the column wraps onto a second line (at a word
// boundary where it can) rather than eliding: no label is cut while two lines hold it. A row sizes itself to
// its label with rowHeight(label, minimum), so the column and every slider stay aligned.
import QtQuick
import QtQuick.Controls.Basic as C

Text {
    id: rowLabel
    property string tip: ""
    property string icon: ""          // a canonical glyph before the label (mock), when the row has one
    objectName: "rowLabel"
    leftPadding: icon !== "" ? 22 : 0
    color: shell.cDim
    font.pixelSize: shell.fontBase - 1
    wrapMode: Text.Wrap
    maximumLineCount: 2
    elide: Text.ElideRight
    width: 118
    verticalAlignment: Text.AlignVCenter
    StudioIcon { visible: rowLabel.icon !== ""; name: rowLabel.icon; width: 15; height: 15; stroke: 1.6
                 color: shell.cDim; anchors.verticalCenter: parent.verticalCenter }
    MouseArea { id: tipArea; anchors.fill: parent; hoverEnabled: true; acceptedButtons: Qt.RightButton
                onClicked: studio.resetProperty(parent.propId) }
    property string propId: ""
    C.ToolTip.visible: tipArea.containsMouse && (tip !== "" || truncated)
    C.ToolTip.text: (truncated ? text + (tip !== "" ? "\n" : "") : "") + tip
                    + (tip !== "" ? "\nRight-click: reset to the value the Studio opened with." : "")
    C.ToolTip.delay: 600
}
