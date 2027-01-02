// What every Studio window is made of, whatever it edits: the palette of the stored Settings theme (`studio.theme`),
// the title bar, the window surface and edges, the shared tooltip, its questions and the helpers its controls read. The
// controls of this folder (StudioButton, ColourPicker, NumberField ...) reach this root by its id, `shell`, and the edited
// session through `studio`, the bridge. A Studio's own file declares its content inside this item.
import QtQuick
import QtQuick.Controls.Basic as C
import SRPSS.StudioChrome 1.0

Rectangle {
    id: shell
    focus: true

    // The title bar's words and glyph.
    property string titleText: "SRPSS STUDIO"
    property string titleIcon: "wave"
    readonly property int titleBarHeight: 40
    // What a Studio puts in its window, over the title bar and under the window's edges: its layout starts
    // titleBarHeight down, an overlay may cover everything.
    default property alias content: body.data

    readonly property var t: studio.theme
    function tc(name, fallback) { return (t && t[name]) ? t[name] : fallback }
    readonly property color cBg: tc("bg", "#0b0d14")
    readonly property color cPanelBase: tc("panel", "#121621")
    readonly property color cPanel: withAlpha(cPanelBase, panelAlpha)
    readonly property color cRaised: tc("panelRaised", "#181d2b")
    readonly property color cOutline: tc("outline", "#7a6248")
    readonly property color cOutlineSoft: tc("outlineSoft", "#3a3128")
    readonly property color cAccent: tc("accent", "#9a7cff")
    readonly property color cAccentSoft: tc("accentSoft", "#2c2350")
    readonly property color cText: tc("text", "#f0f0f0")
    readonly property color cDim: tc("textDim", "#b8b8c0")
    readonly property color cInput: tc("input", "#1f1f1f")
    readonly property color cTrack: tc("track", "#2a2f3d")
    readonly property color cFocus: tc("focus", "#ffffffb4")
    readonly property color cDanger: tc("danger", "#e0605a")
    readonly property color cViewport: tc("viewportBg", "#05060a")
    readonly property color cHeader: tc("header", "#101010")
    readonly property color cAccentText: tc("accentText", "#ffffff")
    readonly property color cTrace1: tc("trace1", "#9a7cff")
    readonly property color cTrace2: tc("trace2", "#b8b8c0")
    readonly property color cTrace3: tc("trace3", "#6aa9d9")
    // Instrument wells (trace cards, the response curve, the transport bar) and the inks checked on them
    // (ui/studio/theme.py): the theme's input surface in every palette polarity.
    readonly property color cWell: tc("well", cViewport)
    readonly property color cWellText: tc("wellText", cText)
    readonly property color cWellDim: tc("wellDim", cDim)
    readonly property color cWellTrace1: tc("wellTrace1", cTrace1)
    readonly property color cWellTrace2: tc("wellTrace2", cTrace2)
    readonly property color cWellTrace3: tc("wellTrace3", cTrace3)
    readonly property int unit: 8
    // Room every slider row keeps after its value box for the panel's row buttons.
    property int rowActionSlots: 0
    readonly property int fontBase: 13
    // Glow semantics (mock): every highlight is the theme accent at a few strengths, never a fixed colour.
    function accentA(alpha) { return Qt.rgba(cAccent.r, cAccent.g, cAccent.b, alpha) }
    readonly property color cGlow: accentA(0.38)
    readonly property color cGlowSoft: accentA(0.16)
    readonly property color cPanelTop: Qt.lighter(cPanel, 1.18)

    // Window chrome as Settings draws it (ui/studio/theme.py): the native backdrop mode of the active theme, the
    // title bar roles, the forged edge, and Settings' panel cast scaled to the Studio's gutters.
    readonly property bool translucent: tc("backdrop", "off") !== "off"
    readonly property color cWindow: tc("windowSurface", cBg)
    readonly property color cTitlebar: tc("titlebar", cHeader)
    readonly property color cTitleText: tc("titlebarText", cText)
    readonly property real panelAlpha: Number(tc("panelAlpha", "1"))
    function withAlpha(c, a) { return Qt.rgba(c.r, c.g, c.b, c.a * a) }
    readonly property color cPanelFill: cPanel
    readonly property color cPanelFillTop: cPanelTop
    readonly property color cShadow: tc("shadow", "#5a000000")
    readonly property real shadowX: Number(tc("shadowX", "3"))
    readonly property real shadowY: Number(tc("shadowY", "4"))
    // Card and section borders: one painted path (StudioFrame) or one Quick ring, never QSS-like segments.
    readonly property real cardBorder: 1.5
    readonly property bool maximized: studio.windowMaximized === true
    // Full-window fills keep their corners inside the rounded window border (ui/settings_window_edge.py: the
    // border's path is inset 0.5 with radius 6.5, so a radius-7 corner lies under its 4 px stroke), leaving the
    // corners outside the border see-through. Maximised, the window is a plain rectangle.
    readonly property real windowFillRadius: maximized ? 0 : 7

    color: "transparent"

    // The window surface: the theme's own window role (translucent under Glass/Acrylic); Normal keeps the
    // opaque lit gradient.
    Rectangle {
        objectName: "studioWindowSurface"
        anchors.fill: parent
        radius: shell.windowFillRadius
        color: shell.cWindow
        gradient: shell.translucent ? null : windowGradient
        Gradient {
            id: windowGradient
            GradientStop { position: 0.0; color: Qt.lighter(shell.cBg, 1.35) }
            GradientStop { position: 0.45; color: shell.cBg }
            GradientStop { position: 1.0; color: Qt.darker(shell.cBg, 1.2) }
        }
    }

    // A theme colour with full alpha (backings that must hide the scene behind them).
    function opaque(c) { return Qt.rgba(c.r, c.g, c.b, 1.0) }

    function fmt(value, decimals, units) {
        if (value === undefined || value === null || isNaN(value)) return "–"
        return Number(value).toFixed(decimals) + (units || "")
    }

    // A row's unit, where its longest value and the unit fit the value box (``room`` characters).
    function unitFor(row, room) {
        var units = row.units || ""
        var ends = [row.min, row.max].map(function (v) { return fmt(v * (row.shownScale || 1), row.decimals, "").length })
        return Math.max(ends[0], ends[1]) + units.length <= room ? units : ""
    }

    function rowHeight(label, minimum) { return Math.max(minimum, Math.ceil(label.implicitHeight) + 2) }

    // The Studio's one tooltip form. Every `C.ToolTip.*` in this shell shows Qt's single shared tooltip, so styling
    // that instance once gives every row, button and handle the same tip: theme surface, outline and text; wrapped
    // to at most `tipMaxWidth` (never wider than the window less the popup's margins, which keep it inside). The
    // instance belongs to the QML engine, which outlives one Studio, so each shell restyles it with its own theme.
    readonly property real tipMaxWidth: Math.max(160, Math.min(420, width - 2 * 12))
    Component {
        id: studioTipBackground
        Rectangle {
            objectName: "studioTipBackground"
            radius: 5
            color: Qt.rgba(shell.cRaised.r, shell.cRaised.g, shell.cRaised.b, 1)   // opaque over any material
            border.width: 1
            border.color: shell.cOutline
        }
    }
    Component {
        id: studioTipText
        Text {
            objectName: "studioTipText"
            property var popup: null
            text: popup ? popup.text : ""
            wrapMode: Text.Wrap
            color: shell.cText
            font.pixelSize: shell.fontBase - 1
            lineHeight: 1.1
        }
    }
    function styleSharedToolTip() {
        var tip = C.ToolTip.toolTip
        if (!tip)
            return
        tip.objectName = "studioToolTip"
        tip.margins = 12
        tip.padding = 8
        var oldBackground = tip.background, oldContent = tip.contentItem
        // Created under the shell (an item, so Qt does not warn), then unparented: a control adopts only a piece
        // with no parent, and an adopted-elsewhere text would draw at the shell's corner instead of in the tip.
        var background = studioTipBackground.createObject(shell)
        var content = studioTipText.createObject(shell, { popup: tip })
        background.parent = null
        content.parent = null
        tip.background = background
        tip.contentItem = content
        // Only a previous Studio's created pieces are ours to free (the style's own are declared, not created).
        if (oldBackground && oldBackground.objectName === "studioTipBackground") oldBackground.destroy()
        if (oldContent && oldContent.objectName === "studioTipText") oldContent.destroy()
        tip.implicitWidth = Qt.binding(function() {
            return Math.min(shell.tipMaxWidth, tip.implicitContentWidth + tip.leftPadding + tip.rightPadding)
        })
    }
    Component.onCompleted: styleSharedToolTip()

    // ------------------------------------------------------------- colour helpers (display sRGB)
    function hexToRgb(h) {
        h = String(h).replace("#", "")
        if (h.length === 8) h = h.slice(2)
        return [parseInt(h.slice(0, 2), 16) / 255, parseInt(h.slice(2, 4), 16) / 255, parseInt(h.slice(4, 6), 16) / 255]
    }
    function rgbToHex(c) {
        function two(v) { var s = Math.round(Math.max(0, Math.min(1, v)) * 255).toString(16); return s.length < 2 ? "0" + s : s }
        return "#" + two(c[0]) + two(c[1]) + two(c[2])
    }
    function rgbToHsv(c) {
        var mx = Math.max(c[0], c[1], c[2]), mn = Math.min(c[0], c[1], c[2]), d = mx - mn, h = 0
        if (d > 1e-6) {
            if (mx === c[0]) h = ((c[1] - c[2]) / d) % 6
            else if (mx === c[1]) h = (c[2] - c[0]) / d + 2
            else h = (c[0] - c[1]) / d + 4
            h /= 6; if (h < 0) h += 1
        }
        return [h, mx > 0 ? d / mx : 0, mx]
    }
    function hsvToRgb(h, sat, v) {
        var i = Math.floor(h * 6), f = h * 6 - i, p = v * (1 - sat), q = v * (1 - f * sat), t = v * (1 - (1 - f) * sat)
        switch (((i % 6) + 6) % 6) {
        case 0: return [v, t, p]; case 1: return [q, v, p]; case 2: return [p, v, t]
        case 3: return [p, q, v]; case 4: return [t, p, v]; default: return [v, p, q]
        }
    }

    // ---------------------------------------------------------------- title bar
    // Settings' custom title bar (ui/settings_dialog.py CustomTitleBar): the window title and minimise / maximise /
    // close, on the theme's title bar roles. Dragging moves the window through the system (Windows snap and
    // Aero snap included); double-click maximises; the window edges resize it.
    Rectangle {
        id: titleBar
        objectName: "studioTitleBar"
        width: parent.width; height: shell.titleBarHeight
        topLeftRadius: shell.windowFillRadius
        topRightRadius: shell.windowFillRadius
        color: shell.cTitlebar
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
                    studio.startWindowMove()
                }
            }
            onReleased: gripped = false
            onCanceled: gripped = false
            onDoubleClicked: { gripped = false; studio.toggleMaximize() }
        }
        Row {
            anchors.left: parent.left; anchors.leftMargin: 14
            anchors.verticalCenter: parent.verticalCenter
            spacing: 10
            StudioIcon { name: shell.titleIcon; width: 24; height: 24; stroke: 2.2; color: shell.cAccent
                         anchors.verticalCenter: parent.verticalCenter }
            Text { objectName: "titleBarLabel"; text: shell.titleText; color: shell.cTitleText
                   font.family: "Jost"; font.pixelSize: 19; font.bold: true; font.letterSpacing: 0.5
                   anchors.verticalCenter: parent.verticalCenter }
        }
        Row {
            anchors.right: parent.right; anchors.rightMargin: 14
            anchors.verticalCenter: parent.verticalCenter
            spacing: 10
            Repeater {
                model: [{"id": "minimize", "tip": "Minimise"},
                        {"id": "maximize", "tip": shell.maximized ? "Restore" : "Maximise"},
                        {"id": "close", "tip": "Close the Studio and return to Settings"}]
                delegate: StudioWindowButton {
                    objectName: "titleBarButton"
                    action: modelData.id
                    width: 40; height: 30
                    hovered: buttonMouse.containsMouse; pressed: buttonMouse.pressed
                    restores: shell.maximized && action === "maximize"
                    themeColours: shell.t
                    Accessible.role: Accessible.Button
                    Accessible.name: modelData.tip
                    MouseArea {
                        id: buttonMouse
                        anchors.fill: parent
                        hoverEnabled: true
                        onClicked: {
                            if (parent.action === "minimize") studio.minimizeWindow()
                            else if (parent.action === "maximize") studio.toggleMaximize()
                            else Qt.callLater(studio.requestCloseFrom, "title bar close")
                        }
                    }
                    C.ToolTip.visible: buttonMouse.containsMouse
                    C.ToolTip.text: modelData.tip
                    C.ToolTip.delay: 600
                }
            }
        }
    }

    Item { id: body; anchors.fill: parent; enabled: !studio.waiting }

    StudioQuestion { anchors.fill: parent; z: 900 }
    // A tip that is up, or due, says something about a control the question now covers.
    Connections {
        target: studio
        function onQuestionChanged() { if (studio.waiting && C.ToolTip.toolTip) C.ToolTip.toolTip.close() }
    }

    // The rounded window edge, painted by Settings' own painter over everything: the rounded border is the
    // silhouette and the corners outside it stay see-through (the window's full-window fills are rounded to
    // shell.windowFillRadius beneath it), then the resize edges a frameless window needs.
    StudioWindowEdge {
        objectName: "studioWindowEdge"
        anchors.fill: parent
        z: 1000
        maximized: shell.maximized
        outerBorder: shell.tc("outerBorder", shell.cOutline)
    }
    Repeater {
        // Every side and corner: the Qt edges it resizes (through the system) and its cursor.
        model: shell.maximized ? [] : [
            {"edges": Qt.LeftEdge, "cursor": Qt.SizeHorCursor}, {"edges": Qt.RightEdge, "cursor": Qt.SizeHorCursor},
            {"edges": Qt.TopEdge, "cursor": Qt.SizeVerCursor}, {"edges": Qt.BottomEdge, "cursor": Qt.SizeVerCursor},
            {"edges": Qt.TopEdge | Qt.LeftEdge, "cursor": Qt.SizeFDiagCursor},
            {"edges": Qt.BottomEdge | Qt.RightEdge, "cursor": Qt.SizeFDiagCursor},
            {"edges": Qt.TopEdge | Qt.RightEdge, "cursor": Qt.SizeBDiagCursor},
            {"edges": Qt.BottomEdge | Qt.LeftEdge, "cursor": Qt.SizeBDiagCursor}]
        delegate: MouseArea {
            objectName: "resizeEdge"
            readonly property int grip: 5
            readonly property int corner: 14
            readonly property bool onLeft: (modelData.edges & Qt.LeftEdge) !== 0
            readonly property bool onRight: (modelData.edges & Qt.RightEdge) !== 0
            readonly property bool onTop: (modelData.edges & Qt.TopEdge) !== 0
            readonly property bool onBottom: (modelData.edges & Qt.BottomEdge) !== 0
            readonly property bool isCorner: (onLeft || onRight) && (onTop || onBottom)
            z: 1001
            x: onRight ? shell.width - (isCorner ? corner : grip) : (onLeft ? 0 : corner)
            y: onBottom ? shell.height - (isCorner ? corner : grip) : (onTop ? 0 : corner)
            width: isCorner ? corner : (onLeft || onRight ? grip : shell.width - 2 * corner)
            height: isCorner ? corner : (onTop || onBottom ? grip : shell.height - 2 * corner)
            cursorShape: modelData.cursor
            acceptedButtons: Qt.LeftButton
            onPressed: studio.startWindowResize(modelData.edges)
        }
    }
}
