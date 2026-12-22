// The menu a pill of the header opens (`MenuPill.menu`): the panel's surface, closed by Esc or a click elsewhere.
import QtQuick
import QtQuick.Controls.Basic as C

C.Popup {
    y: parent.height + 6
    padding: 6
    modal: false
    focus: true
    closePolicy: C.Popup.CloseOnEscape | C.Popup.CloseOnPressOutsideParent
    background: Rectangle { radius: 8; color: shell.opaque(shell.cRaised); border.width: 1; border.color: shell.cOutline
                            SelectionGlow { spread: 2 } }
    enter: Transition { NumberAnimation { property: "opacity"; from: 0; to: 1; duration: 120 } }
    exit: Transition { NumberAnimation { property: "opacity"; from: 1; to: 0; duration: 120 } }
}
