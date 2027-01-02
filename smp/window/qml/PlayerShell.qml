// What the player's window shows: the title bar and edges every window of ours has, and a plain surface for what is to
// stand in it. `player` is the window's bridge (smp/window/player_window.py).
import QtQuick
import "../../../ui/studio/qml"

Rectangle {
    id: shell
    objectName: "playerShell"
    focus: true

    readonly property var t: player.theme
    readonly property bool maximised: player.state === "maximised"
    readonly property bool fullScreen: player.state === "full screen"

    color: t.bg

    WindowFrame {
        id: windowFrame
        objectName: "playerTitleBar"
        color: shell.t.header
        themeColours: shell.t
        titleText: player.title
        titleColor: shell.t.titlebarText
        iconColor: shell.t.accent
        edgeColor: shell.t.outerBorder
        maximized: shell.maximised
        fullScreen: shell.fullScreen
        offersFullScreen: true
        tips: false
        onMoveAsked: player.moveAsked()
        onResizeAsked: edges => player.resizeAsked(edges)
        onMinimiseAsked: player.minimiseAsked()
        onMaximiseAsked: player.maximiseAsked()
        onFullScreenAsked: player.fullScreenAsked()
        onCloseAsked: player.closeAsked()
    }
    Item {
        objectName: "playerContent"
        anchors { left: parent.left; right: parent.right; top: windowFrame.bottom; bottom: parent.bottom }
    }

    Shortcut { sequence: "F11"; onActivated: player.fullScreenAsked() }
    Shortcut { sequence: "Escape"; enabled: shell.fullScreen; onActivated: player.fullScreenAsked() }
}
