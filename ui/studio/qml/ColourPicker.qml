// A display-space HSV picker. `changed` previews while dragging, `picked` commits on release / Enter.
import QtQuick

Column {
    id: picker
    property string hex: "#808080"
    signal changed(string hex)
    signal picked(string hex)
    property var hsv: shell.rgbToHsv(shell.hexToRgb(hex))
    // The colour it already shows is no change: a grey keeps the hue it was reached from.
    onHexChanged: if (!svArea.pressed && !hueArea.pressed && hex.toLowerCase() !== current())
                      hsv = shell.rgbToHsv(shell.hexToRgb(hex))
    function current() { return shell.rgbToHex(shell.hsvToRgb(hsv[0], hsv[1], hsv[2])) }
    spacing: 6
    Row {
        spacing: 8
        Rectangle {
            id: sv
            width: Math.max(120, picker.width - 116); height: 108; radius: 4
            border.width: 1; border.color: shell.cOutlineSoft
            color: shell.rgbToHex(shell.hsvToRgb(picker.hsv[0], 1, 1))
            Rectangle { anchors.fill: parent; radius: 4
                        gradient: Gradient { orientation: Gradient.Horizontal
                                             GradientStop { position: 0; color: "#ffffffff" }
                                             GradientStop { position: 1; color: "#00ffffff" } } }
            Rectangle { anchors.fill: parent; radius: 4
                        gradient: Gradient { GradientStop { position: 0; color: "#00000000" }
                                             GradientStop { position: 1; color: "#ff000000" } } }
            Rectangle { x: picker.hsv[1] * sv.width - 6; y: (1 - picker.hsv[2]) * sv.height - 6
                        width: 12; height: 12; radius: 6; color: "transparent"; border.width: 2; border.color: "white" }
            MouseArea {
                id: svArea
                anchors.fill: parent
                preventStealing: true                  // a drag holds until release, even in a scrolling panel
                function pick(m) {
                    picker.hsv = [picker.hsv[0], Math.max(0, Math.min(1, m.x / width)), Math.max(0, Math.min(1, 1 - m.y / height))]
                    picker.changed(picker.current())
                }
                onPressed: function(m) { pick(m) }
                onPositionChanged: function(m) { if (pressed) pick(m) }
                onReleased: picker.picked(picker.current())
            }
        }
        Rectangle {
            id: hueBar
            width: 16; height: 108; radius: 3
            gradient: Gradient {
                GradientStop { position: 0.0; color: "#ff0000" } GradientStop { position: 0.17; color: "#ffff00" }
                GradientStop { position: 0.33; color: "#00ff00" } GradientStop { position: 0.5; color: "#00ffff" }
                GradientStop { position: 0.67; color: "#0000ff" } GradientStop { position: 0.83; color: "#ff00ff" }
                GradientStop { position: 1.0; color: "#ff0000" }
            }
            Rectangle { y: picker.hsv[0] * hueBar.height - 2; width: hueBar.width; height: 4; color: "white" }
            MouseArea {
                id: hueArea
                anchors.fill: parent
                preventStealing: true
                function pick(m) {
                    picker.hsv = [Math.max(0, Math.min(0.999, m.y / height)), picker.hsv[1], picker.hsv[2]]
                    picker.changed(picker.current())
                }
                onPressed: function(m) { pick(m) }
                onPositionChanged: function(m) { if (pressed) pick(m) }
                onReleased: picker.picked(picker.current())
            }
        }
        Column {
            spacing: 6
            Rectangle { width: 46; height: 30; radius: 4; color: picker.current(); border.width: 1; border.color: shell.cOutline }
            Rectangle {
                width: 76; height: 24; radius: 4; color: shell.cInput; border.width: 1
                border.color: hexInput.activeFocus ? shell.cAccent : shell.cOutlineSoft
                TextInput { id: hexInput; anchors.fill: parent; anchors.margins: 4; color: shell.cText
                            font.pixelSize: shell.fontBase - 1; selectByMouse: true; text: picker.current()
                            selectionColor: shell.cAccentSoft; selectedTextColor: shell.cText
                            Accessible.name: "Hex colour"
                            onAccepted: if (/^#?[0-9a-fA-F]{6}$/.test(text)) picker.picked(text.charAt(0) === "#" ? text : "#" + text) }
            }
        }
    }
}
