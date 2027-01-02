// The title bar and the edges of a window of ours without Windows' own: the Studios' and the player's. It decides
// nothing and knows no window: it draws what it is told and says what the hand asks for.
//
// It is the bar. What lies over the window's rim, the painted edge and the areas that size the window, belongs to the
// item the frame stands in, over all of that item's content.
import QtQuick
import QtQuick.Controls.Basic as C
import SRPSS.StudioChrome 1.0

Rectangle {
    id: frame

    // What it is told.
    property var themeColours
    property string titleText
    property string titleIcon              // a name of StudioIcon's; none: the words alone
    property color titleColor
    property color iconColor
    property color edgeColor
    property bool maximized: false
    property bool fullScreen: false
    property bool offersFullScreen: false  // has the button for it
    property bool tips: true
    property string closeTip: "Close"
    readonly property bool sizable: !maximized && !fullScreen
    // Full-window fills keep their corners inside the rounded window border (ui/settings_window_edge.py: the border's
    // path is inset 0.5 with radius 6.5, so a radius-7 corner lies under its 4 px stroke), leaving the corners outside
    // the border see-through. Maximised and in full screen the window is a plain rectangle.
    readonly property real fillRadius: sizable ? 7 : 0
    // How far the edges and corners reach into the window. The native frame of the player's window asks for the same two.
    readonly property int grip: 5
    readonly property int corner: 14

    // What the hand asks for.
    signal moveAsked()
    signal resizeAsked(int edges)
    signal minimiseAsked()
    signal maximiseAsked()
    signal fullScreenAsked()
    signal closeAsked()

    width: parent.width; height: 40
    topLeftRadius: fillRadius
    topRightRadius: fillRadius

    function pressed(action) {
        if (action === "minimize") minimiseAsked()
        else if (action === "maximize") maximiseAsked()
        else if (action === "fullscreen") fullScreenAsked()
        else closeAsked()
    }
    function tipOf(action) {
        if (action === "minimize") return "Minimise"
        if (action === "maximize") return maximized ? "Restore" : "Maximise"
        if (action === "fullscreen") return fullScreen ? "Leave Full Screen" : "Full Screen"
        return closeTip
    }

    MouseArea {
        anchors.fill: parent
        acceptedButtons: Qt.LeftButton
        // Only once the hand moves: a click alone would bring a maximised window down to its size, and the second
        // click of two would then maximise it again.
        property point grip
        property bool gripped: false
        onPressed: mouse => { grip = Qt.point(mouse.x, mouse.y); gripped = true }
        onPositionChanged: mouse => {
            if (gripped && Math.max(Math.abs(mouse.x - grip.x), Math.abs(mouse.y - grip.y)) >= Application.styleHints.startDragDistance) {
                gripped = false
                frame.moveAsked()
            }
        }
        onReleased: gripped = false
        onCanceled: gripped = false
        onDoubleClicked: { gripped = false; frame.maximiseAsked() }
    }
    Row {
        anchors.left: parent.left; anchors.leftMargin: 14
        anchors.verticalCenter: parent.verticalCenter
        spacing: 10
        StudioIcon { name: frame.titleIcon; visible: name !== ""; width: 24; height: 24; stroke: 2.2
                     color: frame.iconColor; anchors.verticalCenter: parent.verticalCenter }
        Text { objectName: "titleBarLabel"; text: frame.titleText; color: frame.titleColor
               font.family: "Jost"; font.pixelSize: 19; font.bold: true; font.letterSpacing: 0.5
               anchors.verticalCenter: parent.verticalCenter }
    }
    Row {
        anchors.right: parent.right; anchors.rightMargin: 14
        anchors.verticalCenter: parent.verticalCenter
        spacing: 10
        Repeater {
            model: frame.offersFullScreen ? ["fullscreen", "minimize", "maximize", "close"]
                                          : ["minimize", "maximize", "close"]
            delegate: StudioWindowButton {
                id: button
                objectName: "titleBarButton"
                // Windows keeps the pointer and the press over the maximise button for itself, so the native frame tells
                // the button instead (native/core/src/window_frame.h).
                property bool over: false
                property bool held: false
                signal clicked()
                onClicked: frame.pressed(action)
                action: modelData
                width: 40; height: 30
                hovered: buttonMouse.containsMouse || over; pressed: buttonMouse.pressed || held
                restores: action === "maximize" ? frame.maximized : action === "fullscreen" && frame.fullScreen
                themeColours: frame.themeColours
                Accessible.role: Accessible.Button
                Accessible.name: frame.tipOf(action)
                MouseArea {
                    id: buttonMouse
                    anchors.fill: parent
                    hoverEnabled: true
                    onClicked: button.clicked()
                }
                C.ToolTip.visible: frame.tips && button.hovered
                C.ToolTip.text: frame.tipOf(action)
                C.ToolTip.delay: 600
            }
        }
    }

    // The rounded window edge, painted by Settings' own painter over everything: the rounded border is the silhouette
    // and the corners outside it stay see-through (the window's full-window fills are rounded to fillRadius beneath it),
    // then the resize edges a frameless window needs.
    StudioWindowEdge {
        parent: frame.parent
        objectName: "studioWindowEdge"
        anchors.fill: parent
        z: 1000
        visible: !frame.fullScreen          // no line round what fills the screen
        maximized: frame.maximized
        outerBorder: frame.edgeColor
    }
    Repeater {
        parent: frame.parent
        // Every side and corner: the Qt edges it resizes (through the system) and its cursor.
        model: !frame.sizable ? [] : [
            {"edges": Qt.LeftEdge, "cursor": Qt.SizeHorCursor}, {"edges": Qt.RightEdge, "cursor": Qt.SizeHorCursor},
            {"edges": Qt.TopEdge, "cursor": Qt.SizeVerCursor}, {"edges": Qt.BottomEdge, "cursor": Qt.SizeVerCursor},
            {"edges": Qt.TopEdge | Qt.LeftEdge, "cursor": Qt.SizeFDiagCursor},
            {"edges": Qt.BottomEdge | Qt.RightEdge, "cursor": Qt.SizeFDiagCursor},
            {"edges": Qt.TopEdge | Qt.RightEdge, "cursor": Qt.SizeBDiagCursor},
            {"edges": Qt.BottomEdge | Qt.LeftEdge, "cursor": Qt.SizeBDiagCursor}]
        delegate: MouseArea {
            objectName: "resizeEdge"
            readonly property int grip: frame.grip
            readonly property int corner: frame.corner
            readonly property bool onLeft: (modelData.edges & Qt.LeftEdge) !== 0
            readonly property bool onRight: (modelData.edges & Qt.RightEdge) !== 0
            readonly property bool onTop: (modelData.edges & Qt.TopEdge) !== 0
            readonly property bool onBottom: (modelData.edges & Qt.BottomEdge) !== 0
            readonly property bool isCorner: (onLeft || onRight) && (onTop || onBottom)
            z: 1001
            x: onRight ? parent.width - (isCorner ? corner : grip) : (onLeft ? 0 : corner)
            y: onBottom ? parent.height - (isCorner ? corner : grip) : (onTop ? 0 : corner)
            width: isCorner ? corner : (onLeft || onRight ? grip : parent.width - 2 * corner)
            height: isCorner ? corner : (onTop || onBottom ? grip : parent.height - 2 * corner)
            cursorShape: modelData.cursor
            acceptedButtons: Qt.LeftButton
            onPressed: frame.resizeAsked(modelData.edges)
        }
    }
}
