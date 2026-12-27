import QtQuick
import QtQuick.Effects

Item {
    id: menuRoot
    objectName: "retainedContextMenu"

    required property var contextMenuModel
    property bool shadowEnabled: true
    property color shadowColor: "#c4000000"
    property real shadowBlur: 18.0
    property real shadowOffsetX: 4.0
    property real shadowOffsetY: 4.0
    property real shadowExtendLeft: 0.0
    property real shadowExtendTop: 0.0
    property real shadowExtendRight: 0.0
    property real shadowExtendBottom: 0.0
    property color surfaceColor: "#f21b1d24"
    property color borderColor: "#d8f3ff"
    property color textColor: "#f6f8ff"
    property color selectedSurfaceColor: "#4f77b9e8"
    property color separatorColor: "#59778a"
    property color indicatorBorderColor: "#b9eaff"
    property color indicatorFillColor: "#82cdff"
    property color submenuSurfaceColor: "#f21b1d24"
    property color submenuBorderColor: "#d8f3ff"
    property color submenuTextColor: "#f6f8ff"
    property color submenuSelectedSurfaceColor: "#4f77b9e8"
    property color submenuCheckedTextColor: "#b9eaff"
    property color submenuIndicatorBorderColor: "#b9eaff"
    property color submenuIndicatorFillColor: "#82cdff"
    // What a row that cannot be used keeps of its ink: the least that reads on the theme's surface
    // (rendering/quick/context_menu.py).
    property real disabledOpacity: 0.45
    property real submenuDisabledOpacity: 0.45
    // Surface material (Docs/Architecture/Card_Surface_Materials.md): the Widget Theme
    // baseline; Normal keeps both Loaders below inactive.
    property string surfaceMaterial: "normal"
    property real surfaceOpacityAdjust: 0.0
    property bool guard: true
    property color normalSurfaceColor: surfaceColor
    property color normalSubmenuSurfaceColor: submenuSurfaceColor
    property var surfaceBackdrop: null
    readonly property bool surfaceMaterialActive: surfaceMaterial !== "normal" && surfaceBackdrop !== null
    readonly property real shadowBaseLeft: Math.max(0.0, -shadowOffsetX)
    readonly property real shadowBaseTop: Math.max(0.0, -shadowOffsetY)
    readonly property real shadowBaseRight: Math.max(0.0, shadowOffsetX)
    readonly property real shadowBaseBottom: Math.max(0.0, shadowOffsetY)
    property int activeSubmenuIndex: -1
    readonly property var submenuArrowIcon: contextMenuModel ? contextMenuModel.submenuArrowIcon : null
    // The card the menu was opened over; empty away from every card, where the rows that need one take no place.
    readonly property string cardLabel: contextMenuModel && contextMenuModel.cardLabel ? contextMenuModel.cardLabel : ""
    readonly property real menuWidth: 292.0
    readonly property real menuHeight: menuColumn.implicitHeight + 16.0

    // A row's icon, drawn from its path data (rendering/quick/menu_icons.py) in the ink of the row's label. Every one
    // has the same box and stands about its middle, so the icons share one column and the labels one edge.
    component MenuGlyph: Item {
        id: glyphBox
        property var icon: null
        property color ink: "white"
        width: 18.0
        height: 18.0
        visible: icon !== null && icon !== undefined

        // Drawn at twice its size: a separator's height puts the rows below it between two of the display's pixels,
        // where a picture of the shown size turns soft and pale.
        Canvas {
            id: glyphCanvas
            width: glyphBox.width * 2.0
            height: glyphBox.height * 2.0
            scale: 0.5
            transformOrigin: Item.TopLeft
            antialiasing: true
            onPaint: {
                const context = getContext("2d"), icon = glyphBox.icon
                context.reset()
                if (!glyphBox.visible)
                    return
                context.scale(width / icon.grid, height / icon.grid)
                context.lineWidth = icon.weight
                context.lineCap = "round"
                context.lineJoin = "round"
                context.fillStyle = glyphBox.ink
                context.strokeStyle = glyphBox.ink
                if (icon.fill !== "") {
                    context.path = icon.fill
                    context.fill()
                }
                context.path = icon.line
                context.stroke()
            }
        }
        onIconChanged: glyphCanvas.requestPaint()
        onInkChanged: glyphCanvas.requestPaint()
        // A canvas does not draw while its menu is closed, and loses its picture when the scene changes its window or
        // the display its scale: every opening draws anew.
        onVisibleChanged: if (visible) glyphCanvas.requestPaint()
    }

    anchors.fill: parent
    visible: contextMenuModel !== null && contextMenuModel.menuVisible
    enabled: visible

    // Click-outside-to-dismiss scrim. It must NOT dismiss on the very press that
    // opened the menu: that opening press flips menuVisible true (from the Python
    // input owner), which makes this scrim visible, and the same event is then
    // delivered here - self-dismissing the menu before it is ever seen. Arm the
    // scrim only AFTER the opening event completes (deferred via Qt.callLater, not
    // a polling timer), so only a genuinely subsequent press dismisses.
    MouseArea {
        id: dismissScrim
        anchors.fill: parent
        acceptedButtons: Qt.AllButtons
        // Stays enabled for the whole life of the visible menu (menuRoot.enabled
        // gates it to the visible state), so an enabled full-scene MouseArea always
        // consumes presses outside the menu surface -- nothing clicks through to the
        // widgets behind. Only the DISMISS action is deferred: `armed` is set one
        // event-loop cycle after open (Qt.callLater below), so the opening press is
        // swallowed here without immediately self-dismissing the menu.
        property bool armed: false
        // Hover too: without it the cursor over (or beside) the open menu still
        // lit the widget behind it. Menu rows sit above and keep their hover.
        hoverEnabled: true
        onPressed: {
            if (dismissScrim.armed)
                menuRoot.contextMenuModel.dismiss()
        }
    }

    // Context-menu shadow is intentionally inside the menu's z=300 scene plane:
    // it therefore paints above widgets/Visualizer/edit chrome, but below the
    // menu surface itself. Direction/Extra Offset use one-sided geometry exactly
    // like ordinary Card shadows; RectangularShadow.offset remains zero.
    // It also shows through the translucent surface it is cast by: a submenu without
    // one of its own was far more see-through than the menu beside it.
    component SurfaceShadow: RectangularShadow {
        required property Item surface
        x: surface.x - menuRoot.shadowBaseLeft - menuRoot.shadowExtendLeft
        y: surface.y - menuRoot.shadowBaseTop - menuRoot.shadowExtendTop
        width: surface.width
            + menuRoot.shadowBaseLeft + menuRoot.shadowBaseRight
            + menuRoot.shadowExtendLeft + menuRoot.shadowExtendRight
        height: surface.height
            + menuRoot.shadowBaseTop + menuRoot.shadowBaseBottom
            + menuRoot.shadowExtendTop + menuRoot.shadowExtendBottom
        color: menuRoot.shadowColor
        blur: menuRoot.shadowBlur
        radius: surface.radius
        offset: Qt.vector2d(0.0, 0.0)
        cached: true
        enabled: false
    }
    SurfaceShadow {
        id: menuShadow
        objectName: "retainedContextMenuShadow"
        surface: menuSurface
        visible: menuRoot.visible && menuRoot.shadowEnabled
        z: 1
    }

    // Palette values are generation-scoped Widget Theme projections. The QML
    // defaults below are only fail-safe mirrors of accepted Default Dark pixels.
    Rectangle {
        id: menuSurface
        objectName: "retainedContextMenuSurface"
        z: 2
        width: menuRoot.menuWidth
        height: menuRoot.menuHeight
        x: Math.max(
            4.0,
            Math.min(
                menuRoot.contextMenuModel ? menuRoot.contextMenuModel.anchorX : 0.0,
                menuRoot.width - width - 4.0
            )
        )
        y: Math.max(
            4.0,
            Math.min(
                menuRoot.contextMenuModel ? menuRoot.contextMenuModel.anchorY : 0.0,
                menuRoot.height - height - 4.0
            )
        )
        color: menuRoot.surfaceMaterialActive ? "transparent" : menuRoot.normalSurfaceColor
        radius: 10.0
        border.color: menuRoot.borderColor
        border.width: 3.0

        Loader {
            objectName: "retainedContextMenuSurfaceMaterial"
            anchors.fill: parent
            z: -1
            active: menuRoot.surfaceMaterialActive && menuSurface.visible
            visible: active
            sourceComponent: MaterialSurface {
                backdrop: menuRoot.surfaceBackdrop
                material: menuRoot.surfaceMaterial
                opacityAdjust: menuRoot.surfaceOpacityAdjust
                cornerRadius: menuSurface.radius
                legibilityPanel: menuRoot.guard
                contentInset: 6.0
                normalColor: menuRoot.surfaceColor
                tintColor: menuRoot.surfaceColor
                textColor: menuRoot.textColor
            }
        }

        Column {
            id: menuColumn
            x: 6.0
            y: 8.0
            width: parent.width - 12.0

            Repeater {
                id: menuRepeater
                model: menuRoot.contextMenuModel
                    ? menuRoot.contextMenuModel.entries
                    : []

                delegate: Item {
                    id: menuRow
                    objectName: "retainedContextMenuRow"
                    required property var modelData
                    required property int index
                    width: menuColumn.width
                    height: modelData.kind === "separator" ? 7.0 : 38.0
                    visible: !modelData.needsCard || menuRoot.cardLabel !== ""

                    function dismissSubmenuIfPointerLeftPath() {
                        if (menuRoot.activeSubmenuIndex !== menuRow.index)
                            return
                        // One event-turn defer lets a single pointer move transfer hover
                        // ownership between the parent row and its overlapping submenu.
                        // This is event-driven grace, not a timer/polling lifetime owner.
                        Qt.callLater(function() {
                            if (menuRoot.activeSubmenuIndex === menuRow.index
                                    && !rowHover.hovered
                                    && !submenuCorridorHover.hovered
                                    && !submenuSurfaceHover.hovered)
                                menuRoot.activeSubmenuIndex = -1
                        })
                    }

                    Rectangle {
                        anchors.centerIn: parent
                        width: parent.width - 24.0
                        height: 1.0
                        color: menuRoot.separatorColor
                        visible: menuRow.modelData.kind === "separator"
                    }

                    Rectangle {
                        id: rowSurface
                        anchors.fill: parent
                        anchors.leftMargin: 5.0
                        anchors.rightMargin: 5.0
                        anchors.topMargin: 3.0
                        anchors.bottomMargin: 3.0
                        radius: 6.0
                        // The row whose submenu is open stays lit while the pointer is in that submenu.
                        color: rowHover.hovered || menuRoot.activeSubmenuIndex === menuRow.index
                            ? menuRoot.selectedSurfaceColor : "transparent"
                        opacity: menuRow.modelData.enabled ? 1.0 : menuRoot.disabledOpacity
                        visible: menuRow.modelData.kind !== "separator"

                        // A row's state stands at its end, over the submenu arrows, so that the icons keep one column.
                        Rectangle {
                            id: indicator
                            width: 20.0
                            height: 20.0
                            radius: 10.0
                            anchors.horizontalCenter: rowEnd.horizontalCenter
                            anchors.verticalCenter: parent.verticalCenter
                            color: "transparent"
                            border.width: 2.0
                            border.color: menuRoot.indicatorBorderColor
                            visible: menuRow.modelData.kind === "toggle"
                                || menuRow.modelData.kind === "choice"

                            Rectangle {
                                anchors.centerIn: parent
                                width: 10.0
                                height: 10.0
                                radius: 5.0
                                color: menuRoot.indicatorFillColor
                                visible: menuRow.modelData.checked
                            }
                        }

                        MenuGlyph {
                            id: rowGlyph
                            icon: menuRow.modelData.icon
                            ink: menuRoot.textColor
                            x: 10.0
                            anchors.verticalCenter: parent.verticalCenter
                        }

                        ThemedText {
                            anchors.left: rowGlyph.right
                            anchors.leftMargin: 9.0
                            anchors.right: rowEnd.left
                            anchors.rightMargin: 6.0
                            anchors.verticalCenter: parent.verticalCenter
                            text: menuRow.modelData.needsCard ? menuRoot.cardLabel : menuRow.modelData.label
                            color: menuRoot.textColor
                            elide: Text.ElideRight
                            sourceFont.family: "Jost"
                            sourceFont.pixelSize: 14
                            sourceFont.weight: Font.DemiBold
                        }

                        // The submenu arrow is part of the label: it takes the label's ink
                        // (the theme's border tone read 1.7-3.6:1 on light themes).
                        Item {
                            id: rowEnd
                            width: 20.0
                            height: parent.height
                            anchors.right: parent.right
                            anchors.rightMargin: 8.0

                            MenuGlyph {
                                objectName: "retainedContextMenuSubmenuArrow"
                                anchors.centerIn: parent
                                icon: menuRow.modelData.kind === "submenu" ? menuRoot.submenuArrowIcon : null
                                ink: menuRoot.textColor
                            }
                        }

                        HoverHandler {
                            id: rowHover
                            enabled: menuRow.modelData.enabled
                            onHoveredChanged: {
                                if (hovered) {
                                    if (menuRow.modelData.kind === "submenu")
                                        menuRoot.activeSubmenuIndex = menuRow.index
                                    else if (menuRoot.activeSubmenuIndex !== -1)
                                        menuRoot.activeSubmenuIndex = -1
                                    return
                                }
                                if (menuRow.modelData.kind === "submenu")
                                    menuRow.dismissSubmenuIfPointerLeftPath()
                            }
                        }

                        TapHandler {
                            enabled: menuRow.modelData.enabled
                            acceptedButtons: Qt.LeftButton
                            onTapped: {
                                if (menuRow.modelData.kind === "submenu") {
                                    menuRoot.activeSubmenuIndex = menuRow.index
                                    return
                                }
                                menuRoot.contextMenuModel.requestAction(
                                    menuRow.modelData.actionId,
                                    menuRow.modelData.payload,
                                    menuRow.modelData.kind === "toggle"
                                        ? !menuRow.modelData.checked
                                        : true
                                )
                            }
                        }
                    }

                    // Narrow transparent ownership bridge between the parent row
                    // and its submenu. It is event-driven pointer geometry, not a
                    // timer: the submenu stays open only while the cursor is on the
                    // parent, this short crossing corridor, or the submenu itself.
                    Item {
                        id: submenuPointerCorridor
                        readonly property real overlap: 5.0
                        visible: menuRow.modelData.kind === "submenu"
                            && menuRoot.activeSubmenuIndex === menuRow.index
                        x: submenuSurface.x >= 0.0
                            ? rowSurface.x + rowSurface.width - overlap
                            : submenuSurface.x + submenuSurface.width - overlap
                        width: submenuSurface.x >= 0.0
                            ? Math.max(0.0, submenuSurface.x - x + overlap)
                            : Math.max(0.0, rowSurface.x - x + overlap)
                        y: Math.min(rowSurface.y, submenuSurface.y)
                        height: Math.max(
                            rowSurface.y + rowSurface.height,
                            submenuSurface.y + submenuSurface.height
                        ) - y
                        z: 19

                        HoverHandler {
                            id: submenuCorridorHover
                            enabled: submenuPointerCorridor.visible
                            onHoveredChanged: {
                                if (!hovered)
                                    menuRow.dismissSubmenuIfPointerLeftPath()
                            }
                        }
                    }

                    SurfaceShadow {
                        objectName: "retainedContextSubmenuShadow"
                        surface: submenuSurface
                        visible: submenuSurface.visible && menuRoot.shadowEnabled
                        z: 19
                    }

                    Rectangle {
                        id: submenuSurface
                        objectName: "retainedContextSubmenu"
                        x: menuSurface.x + menuSurface.width + width <= menuRoot.width
                            ? menuRow.width - 2.0
                            : -width + 2.0
                        y: Math.max(
                            4.0 - menuSurface.y - menuColumn.y - menuRow.y,
                            Math.min(
                                0.0,
                                menuRoot.height - 4.0
                                    - menuSurface.y - menuColumn.y - menuRow.y
                                    - height
                            )
                        )
                        width: 244.0
                        height: submenuColumn.implicitHeight + 12.0
                        color: menuRoot.surfaceMaterialActive
                            ? "transparent" : menuRoot.normalSubmenuSurfaceColor
                        radius: 8.0
                        border.color: menuRoot.submenuBorderColor
                        border.width: 3.0
                        visible: menuRow.modelData.kind === "submenu"
                            && menuRoot.activeSubmenuIndex === menuRow.index
                        z: 20

                        Loader {
                            objectName: "retainedContextSubmenuSurfaceMaterial"
                            anchors.fill: parent
                            z: -1
                            active: menuRoot.surfaceMaterialActive && submenuSurface.visible
                            visible: active
                            sourceComponent: MaterialSurface {
                                backdrop: menuRoot.surfaceBackdrop
                                material: menuRoot.surfaceMaterial
                                opacityAdjust: menuRoot.surfaceOpacityAdjust
                                cornerRadius: submenuSurface.radius
                                legibilityPanel: menuRoot.guard
                                contentInset: 4.0
                                normalColor: menuRoot.submenuSurfaceColor
                                tintColor: menuRoot.submenuSurfaceColor
                                textColor: menuRoot.submenuTextColor
                            }
                        }

                        HoverHandler {
                            id: submenuSurfaceHover
                            enabled: submenuSurface.visible
                            onHoveredChanged: {
                                if (!hovered)
                                    menuRow.dismissSubmenuIfPointerLeftPath()
                            }
                        }

                        Column {
                            id: submenuColumn
                            x: 6.0
                            y: 6.0
                            width: parent.width - 12.0

                            Repeater {
                                model: menuRow.modelData.children

                                delegate: Item {
                                    id: submenuRow
                                    required property var modelData
                                    width: submenuColumn.width
                                    height: 34.0
                                    opacity: modelData.enabled ? 1.0 : menuRoot.submenuDisabledOpacity

                                    // The bar is the pointer's, as far from the frame on both sides as in the menu. What
                                    // is chosen has its ring filled and its name in bold.
                                    Rectangle {
                                        objectName: "retainedContextSubmenuBar"
                                        anchors.fill: parent
                                        anchors.leftMargin: 5.0
                                        anchors.rightMargin: 5.0
                                        anchors.topMargin: 2.0
                                        anchors.bottomMargin: 2.0
                                        radius: 6.0
                                        color: menuRoot.submenuSelectedSurfaceColor
                                        visible: submenuHover.hovered
                                    }

                                    Rectangle {
                                        id: submenuIndicator
                                        width: 18.0
                                        height: 18.0
                                        radius: 9.0
                                        x: 11.0
                                        anchors.verticalCenter: parent.verticalCenter
                                        // Plain actions (Images) have no state to show.
                                        visible: submenuRow.modelData.kind !== "action"
                                        color: "transparent"
                                        border.width: 2.0
                                        border.color: menuRoot.submenuIndicatorBorderColor

                                        Rectangle {
                                            anchors.centerIn: parent
                                            width: 9.0
                                            height: 9.0
                                            radius: 4.5
                                            color: menuRoot.submenuIndicatorFillColor
                                            visible: submenuRow.modelData.checked
                                        }
                                    }

                                    // Where a choice has its ring, a plain action has its glyph.
                                    MenuGlyph {
                                        icon: submenuRow.modelData.icon
                                        ink: menuRoot.submenuTextColor
                                        anchors.centerIn: submenuIndicator
                                    }

                                    ThemedText {
                                        anchors.left: submenuIndicator.right
                                        anchors.leftMargin: 9.0
                                        anchors.right: parent.right
                                        anchors.rightMargin: 9.0
                                        anchors.verticalCenter: parent.verticalCenter
                                        text: submenuRow.modelData.label
                                        color: submenuRow.modelData.checked
                                            ? menuRoot.submenuCheckedTextColor
                                            : menuRoot.submenuTextColor
                                        elide: Text.ElideRight
                                        sourceFont.family: "Jost"
                                        sourceFont.pixelSize: 13
                                        sourceFont.weight: submenuRow.modelData.checked
                                            ? Font.Bold
                                            : Font.DemiBold
                                    }

                                    HoverHandler {
                                        id: submenuHover
                                        enabled: submenuRow.modelData.enabled
                                    }

                                    TapHandler {
                                        enabled: submenuRow.modelData.enabled
                                        acceptedButtons: Qt.LeftButton
                                        onTapped: menuRoot.contextMenuModel.requestAction(
                                            submenuRow.modelData.actionId,
                                            submenuRow.modelData.payload,
                                            true
                                        )
                                    }
                                }
                            }
                        }
                    }
                }
            }
        }
    }

    Connections {
        target: menuRoot.contextMenuModel

        function onVisibilityChanged(visible) {
            if (!visible) {
                menuRoot.activeSubmenuIndex = -1
                dismissScrim.armed = false
            } else {
                // Defer arming past the opening event's delivery so the press
                // that opened the menu cannot immediately dismiss it. The scrim
                // still CONSUMES that press (no clickthrough) while disarmed.
                dismissScrim.armed = false
                Qt.callLater(function() {
                    if (menuRoot.contextMenuModel && menuRoot.contextMenuModel.menuVisible)
                        dismissScrim.armed = true
                })
            }
        }
    }
}
