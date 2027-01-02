import QtQuick

// What a display lays over the Visualizer's card: the interaction glow, the glyphs and their tips, the 3D control hint,
// the full-display overlays and the performance text. The card itself (``VisualizerPresentation.qml``) knows nothing of
// it, so that it can stand in a window that wants none of this. DisplayScene makes one when its card is made and ends
// it with the card; the scene controller tells it what the display knows (``QuickSceneController``).
//
// It fills the card inside the card's own upper layer: it has the card's coordinates, fades with the scene's opacity,
// and lies over the frame, the quiet dim and the preparing line. Only the glow names that layer itself, because it
// belongs under the frame.
Item {
    id: controls
    objectName: "visualizerCardControls"

    required property Item shell
    parent: shell.overLayer
    anchors.fill: parent
    z: 6

    // Read-only, item-local projected scene reach for CUSTOM Edit chrome.
    // The retained renderer/CPU reach authority supplies it; it never changes
    // this stage's saved rectangle, snapping or input ownership.
    property var editContentEnvelope: ({ admitted: false })
    property bool cameraResetAvailable: false
    property bool studioGlyphAvailable: false
    // Edit and direct gestures are refused (paused, or the displays off): the hover Edit glyphs and Rotate fade out.
    property bool hoverEditHeld: false
    property bool contentRotateGlyphAvailable: false
    signal cameraResetRequested()
    // Expanded Visualizer (plan 01 §B1): offered for a capable mode outside Edit; the takeover coordinator
    // publishes both values at its event edges. expandedDisplay turns the glyph into the collapse.
    property bool expandGlyphAvailable: false
    property bool expandedDisplay: false
    signal expandGlyphRequested(bool expand)
    // Full display relative to the Visualizer's display (plan 1B.12, operator 11 Nov): the Up arrow is full display
    // on this display (the Down arrow, its collapse, while expanded); the up-left and up-right arrows are full display
    // on the display to the left and to the right (while expanded they move the view there). The display manager
    // publishes whether a display lies on each side (from the displays' arrangement, never their index) and resolves
    // a side press to a display; only the applicable arrows show.
    property bool expandLeftAvailable: false
    property bool expandRightAvailable: false
    signal expandToSideRequested(int side)
    // This display's arrow, in degrees clockwise from Up (the one place its look is chosen): 0 is the Up arrow; 45
    // would be the up-right arrow (a single-display-only variant: "expandLeftAvailable || expandRightAvailable ? 0 : 45").
    readonly property real expandHereArrowDegrees: 0
    // Each side glyph's place fades in and out (its slot grows and shrinks with it), so the row never jumps.
    property real expandLeftPresence: expandLeftAvailable ? 1.0 : 0.0
    Behavior on expandLeftPresence { NumberAnimation { duration: 600; easing.type: Easing.InOutSine } }
    property real expandRightPresence: expandRightAvailable ? 1.0 : 0.0
    Behavior on expandRightPresence { NumberAnimation { duration: 600; easing.type: Easing.InOutSine } }
    // Which glyph the full-display tip names (-1: up-left, 0: this display, 1: up-right).
    property int expandTipGlyph: 0
    function expandTipText(side) {
        if (side < 0) return "FULL DISPLAY ON THE DISPLAY TO THE LEFT"
        if (side > 0) return "FULL DISPLAY ON THE DISPLAY TO THE RIGHT"
        if (expandedDisplay) return "EXIT FULL DISPLAY"
        return (expandLeftAvailable || expandRightAvailable) ? "FULL DISPLAY ON THIS DISPLAY" : "FULL DISPLAY"
    }
    // The full-display arrows' one painter: a 2.0 px round-capped arrow, its shaft the diagonal of a 9 px square,
    // its two 6 px head strokes at 45 degrees, centred and turned ``degrees`` clockwise from Up. The diagonals are
    // exactly this arrow turned by 45 degrees, so the Up and Down arrows are the same family.
    function paintFullDisplayArrow(ctx, size, degrees) {
        const half = 4.5 * Math.SQRT2
        const arm = 3.0 * Math.SQRT2
        ctx.clearRect(0, 0, size, size)
        ctx.save()
        ctx.translate(size / 2, size / 2)
        ctx.rotate(degrees * Math.PI / 180)
        ctx.strokeStyle = "#f2f4f7"
        ctx.lineWidth = 2.0
        ctx.lineCap = "round"
        ctx.lineJoin = "round"
        ctx.beginPath()
        ctx.moveTo(0, half)
        ctx.lineTo(0, -half)
        ctx.moveTo(-arm, -half + arm)
        ctx.lineTo(0, -half)
        ctx.lineTo(arm, -half + arm)
        ctx.stroke()
        ctx.restore()
    }
    // Full-display overlays (plan 01 §G, M3b): the preset toast, Now Playing and System Stats. The owner sets
    // expandedOverlaysDrawn exactly while the display-wide card is drawn (and the displays are on); otherwise the
    // overlay Loader below is inactive and nothing of them exists. The rest are retained inputs the display manager
    // publishes at its edges (options per generation, the preset's name at activations, the Media model the
    // Visualizer already binds); DisplayScene hands over the OSD lane once.
    property bool expandedOverlaysDrawn: false
    property var expandedOverlayConfig: ({})
    property string expandedOverlayPresetName: ""
    property int expandedOverlayPresetSerial: 0
    property var expandedOverlayMediaModel: null
    property var expandedOverlayStatsModel: null
    property Item expandedOverlayOsdHost: null
    signal expandedOverlayTransportRequested(string key)
    signal expandedOverlaySeekRequested(real fraction)
    // Fullscreen Edit (M3c): the Edit session is open on the overlays; they show to be grabbed and report geometry.
    property bool expandedOverlayEditing: false
    signal expandedOverlayEditGeometryChanged()
    // The pixel shift this card holds back while it is the display (DisplayScene's visualizerCardIsTheDisplay, 1D.13):
    // the card stays on the display's edges and its full-display overlays take the shift again (burn-in). Zero for
    // every other card, which moves with the shift as a whole.
    property real heldPixelShiftX: 0.0
    property real heldPixelShiftY: 0.0
    // The bottom-right glyph row (operator, 8 Nov: "the rotate glyph should be on the same line as the bottom right
    // glyphs, heck let's put expansion there too"). One Row (glyphRow below) places every card control of that
    // corner, on the ordinary and the display-wide card alike. Left to right: the preset steps,
    // Studio, Rotate Content, Reset Camera and expand / collapse at the far corner. Edit owns a separate
    // rotation control on its draft card and suppresses these two normal-mode actions.
    // A member takes its place while it is offered (its own availability) and the row skips the rest, so there is
    // never a gap; the shared input admission is the row's, so admission never moves a member and hover only fades.
    // These values are the row's one geometry source: Edit's controls on this card read them too.
    readonly property real glyphSize: 26
    readonly property real glyphSpacing: 5
    readonly property real glyphRowInset: Math.max(12, shell.cardBorderWidth + 6)
    // Worst case: preset steps + Studio + Rotate + camera reset + expand (+ each side glyph offered, counted as its
    // place fades, so the fit eases with it; one display keeps its row exactly). The same one-row fit rule scales it
    // uniformly on narrow cards, rather than clipping or overlapping its glyph hitboxes.
    readonly property real glyphRowSlots: 6 + expandLeftPresence + expandRightPresence
    readonly property real glyphRowFullWidth: glyphRowSlots * glyphSize + (glyphRowSlots - 1) * glyphSpacing
    readonly property real glyphRowScale: Math.max(0.0, Math.min(1.0,
        (width - 2 * glyphRowInset) / glyphRowFullWidth, (height - 2 * glyphRowInset) / glyphSize))
    readonly property real glyphRowRight: width - glyphRowInset
    readonly property real glyphRowBottom: height - glyphRowInset
    readonly property real glyphRowTop: glyphRowBottom - glyphSize * glyphRowScale
    // How far left of glyphRowRight the card's own offered members reach (Edit continues the row left of it).
    readonly property real glyphRowCardWidth: glyphRow.width * glyphRowScale
    // A point of a member (the row's own x) in this card's coordinates.
    function glyphRowPointX(rowX) {
        return glyphRow.x + glyphRow.width + (rowX - glyphRow.width) * glyphRow.scale
    }
    // The left edge of the right-hand controls' column (stable: from the card's size and the tips' text, never from
    // hover or admission), so an overlay moved into it keeps clear of the controls vertically: the widest row (its
    // leftmost step's tip included) and the expand tip below, the 3D hint above.
    TextMetrics {
        id: presetTipMetrics
        font.pixelSize: 11
        font.weight: Font.Medium
        text: "PREVIOUS PRESET"
    }
    // The full-display tip's widest text among the offered glyphs (never the hovered one, so nothing moves on hover).
    TextMetrics {
        id: expandHereTipMetrics
        font: expandTooltipText.font
        text: controls.expandTipText(0)
    }
    TextMetrics {
        id: expandSideTipMetrics
        font: expandTooltipText.font
        text: controls.expandTipText(controls.expandRightAvailable ? 1 : -1)
    }
    readonly property real expandTipWidestWidth: Math.max(expandHereTipMetrics.advanceWidth,
        (expandLeftAvailable || expandRightAvailable) ? expandSideTipMetrics.advanceWidth : 0) + 16
    readonly property real expandedOverlayControlsLeft: Math.min(
        glyphRowRight - expandTipWidestWidth,
        controlHintsAvailable && show3DControlHints
            ? width - controlHintImage.inset - controlHintImage.width : width,
        glyphRowRight - glyphRowFullWidth * glyphRowScale,
        glyphRowRight - (glyphRowFullWidth - glyphSize) * glyphRowScale - (presetTipMetrics.advanceWidth + 18)
    ) - 10.0
    signal presetStepRequested(int direction)
    property bool widgetGlowAdmitted: false
    property bool alwaysShowGlyphs: true
    property bool show3DControlHints: true
    property bool controlHintsAvailable: false
    readonly property bool controlHintEligible: show3DControlHints && controlHintsAvailable
        && shell.cardShellEnabled && widgetGlowAdmitted && shell.visible && shell.volumeWheelEnabled
    // Keep the same passive observer alive through menu/Ctrl suppression so a
    // visit ends only when the pointer leaves, not when action admission changes.
    readonly property bool controlHintVisitTracking: show3DControlHints && controlHintsAvailable
        && shell.cardShellEnabled && shell.visible && !shell.prepareOnly
    readonly property bool controlHintHovered: controlHintEligible
        && controlHintVisitObserver.item !== null && controlHintVisitObserver.item.insideCard
    property bool controlHintVisitStarted: false
    property real controlHintOpacity: 0.0
    // Plan 1D.12 C: the hint plays once per saver session per Visualizer mode. The scene projects whether this mode's
    // hint has already played (a Python set that outlives this lazy root); a visit plays it only while it has not.
    property bool controlHintShown: false
    // The hint began to play: the scene records the mode (a plain Python method, never a result slot).
    signal controlHintRevealed()
    onControlHintVisitTrackingChanged: {
        if (!controlHintVisitTracking) {
            controlHintVisitStarted = false
            controlHintReveal.stop()
            controlHintLeave.stop()
            controlHintOpacity = 0.0
        }
    }
    onControlHintHoveredChanged: {
        if (controlHintHovered && !controlHintVisitStarted) {
            controlHintVisitStarted = true
            if (controlHintShown)
                return
            controlHintLeave.stop()
            controlHintReveal.restart()
            controlHintRevealed()
        }
    }
    signal hoverEditGlyphRequested(string action)
    signal displayTransferHoverChanged(string action, bool hovered)
    property bool displayTransferLeftAvailable: false
    property bool displayTransferRightAvailable: false
    property bool widgetGlowOnHover: false
    property bool widgetGlowOnClick: false
    property bool widgetGlowClicked: false
    property real widgetGlowIntensity: 1.0
    property real widgetGlowDistance: 14.0
    property color widgetGlowColor: "transparent"
    property bool widgetGlowJediMode: false
    readonly property bool interactionGlowEligible: shell.cardShellEnabled
    signal jediModeRequested(string trigger)
    Connections {
        target: controls.shell
        function onCardShellEnabledChanged() {
            if (!controls.shell.cardShellEnabled)
                controls.widgetGlowClicked = false
        }
    }
    property bool perfHudEnabled: false
    property string perfHudText: ""

    Loader {
        id: visualizerInteractionGlowLoader
        objectName: "visualizerInteractionGlowLoader"
        parent: controls.shell.overLayer          // the card's frame lies over it
        anchors.fill: parent
        z: 2.8
        active: controls.interactionGlowEligible
            && controls.widgetGlowAdmitted
            && controls.shell.visible
            && controls.widgetGlowIntensity > 0.0
            && (controls.widgetGlowOnHover || controls.widgetGlowOnClick)
        sourceComponent: WidgetInteractionGlow {
            hoverEnabled: controls.widgetGlowOnHover
            clickEnabled: controls.widgetGlowOnClick
            hovered: visualizerInteractionHover.hovered
            clicked: controls.widgetGlowClicked
            intensityScale: controls.widgetGlowIntensity
            distancePx: controls.widgetGlowDistance
            glowColor: controls.widgetGlowColor
            cornerRadius: controls.shell.cardCornerRadius
        }
    }

    HoverHandler {
        id: visualizerInteractionHover
        enabled: (controls.interactionGlowEligible
            && controls.widgetGlowOnHover
            && (visualizerInteractionGlowLoader.active
                || (controls.widgetGlowJediMode
                    && controls.widgetGlowAdmitted
                    && controls.shell.visible)))
            || (controls.alwaysShowGlyphs
                && controls.widgetGlowAdmitted
                && controls.shell.visible)
        blocking: false
        onHoveredChanged: {
            if (hovered && controls.widgetGlowOnHover
                    && controls.interactionGlowEligible
                    && controls.widgetGlowJediMode
                    && controls.widgetGlowAdmitted)
                controls.jediModeRequested("hover")
        }
    }

    // Full-display overlays (plan 01 §G, M3b): above the content and frame, below every control of the card (z 10+),
    // the OSD lane and the context menu. Only text and artwork plus the optional Media Controls: nothing else takes
    // input, so double-click, middle-click, wheel and orbit drags reach the card as before.
    Loader {
        id: expandedOverlayLoader
        objectName: "visualizerExpandedOverlays"
        anchors.fill: parent
        z: 6
        transform: Translate {
            x: controls.heldPixelShiftX
            y: controls.heldPixelShiftY
        }
        active: controls.expandedOverlaysDrawn && controls.shell.presentationActive
        sourceComponent: ExpandedVisualizerOverlays {
            config: controls.expandedOverlayConfig
            presetName: controls.expandedOverlayPresetName
            presetSerial: controls.expandedOverlayPresetSerial
            mediaModel: controls.expandedOverlayMediaModel
            statsModel: controls.expandedOverlayStatsModel
            pixelRatio: controls.shell.pixelRatio
            osdHost: controls.expandedOverlayOsdHost
            revealOpen: controls.shell.startupRevealOpacity > 0.0
            inputAdmitted: controls.widgetGlowAdmitted
                && controls.shell.volumeWheelEnabled
            borderColor: controls.shell.overlayCardBorderColor
            // The safe area is inset by the frame the card draws; the overlays' own cards draw the widget chrome.
            borderWidth: controls.shell.cardBorderWidth
            cardBorderWidth: controls.shell.overlayCardBorderWidth
            cornerRadius: controls.shell.overlayCardCornerRadius
            cardColor: controls.shell.cardBackgroundColor
            surfaceMaterial: controls.shell.cardSurfaceMaterial
            surfaceBackdrop: controls.shell.cardSurfaceBackdrop
            surfaceOpacityAdjust: controls.shell.cardSurfaceOpacityAdjust
            surfaceTextColor: controls.shell.cardSurfaceTextColor
            cardShadowEnabled: controls.shell.overlayCardShadowEnabled
            cardShadowColor: controls.shell.cardShadowColor
            cardShadowBlur: controls.shell.overlayCardShadowBlur
            cardShadowOffsetX: controls.shell.overlayCardShadowOffsetX
            cardShadowOffsetY: controls.shell.overlayCardShadowOffsetY
            // The card's own controls: the 3D control hint (top right); the glyph row (the preset steps, Edit's
            // Rotate Widget Content, Reset Camera, the collapse glyph) and their tips (bottom right).
            controlHintReach: controlHintImage.y + controlHintImage.height + 10.0
            bottomRightReserve: controls.height
                - Math.min(cameraResetTooltip.y, expandTooltip.y) + 10.0
            rightControlsLeft: controls.expandedOverlayControlsLeft
            editing: controls.expandedOverlayEditing
            onSeekRequested: function(fraction) {
                controls.expandedOverlaySeekRequested(fraction)
            }
            onTransportRequested: function(key) {
                controls.expandedOverlayTransportRequested(key)
            }
            onEditGeometryChanged: controls.expandedOverlayEditGeometryChanged()
        }
    }

    HoverHandler {
        id: cameraResetHover
        enabled: controls.alwaysShowGlyphs
            && controls.widgetGlowAdmitted
        blocking: false
    }

    // The card's one dwell fade for its hover glyphs: the row's and the Edit glyphs' (plan 1D.12 B). It multiplies
    // their drawing only (glyphRow's opacity, the Edit glyphs' dwellLevel), never a glyph's own opacity or enabled.
    HoverGlyphReveal {
        id: visualizerGlyphReveal
        objectName: "visualizerHoverGlyphReveal"
        cardHovered: controls.alwaysShowGlyphs
            && controls.widgetGlowAdmitted
            && (cameraResetHover.hovered || visualizerInteractionHover.hovered)
        glyphHovered: glyphRowHover.hovered
            || (visualizerHoverGlyphLoader.item !== null && visualizerHoverGlyphLoader.item.glyphHovered)
    }

    // One-shot hover animation for the camera reset glyph. No Timer/polling;
    // the first 1008ms are entirely invisible, independent of card hover glow.
    property real cameraResetTipProgress: 0.0
    property string cameraActionTip: "RESET CAMERA"
    property real cameraActionTipX: 0
    onWidgetGlowAdmittedChanged: {
        if (!widgetGlowAdmitted) {
            cameraResetTipReveal.stop()
            cameraResetTipProgress = 0.0
        }
    }
    NumberAnimation {
        id: cameraResetTipReveal
        target: controls
        property: "cameraResetTipProgress"
        from: 0.0
        to: 1.0
        duration: 1800
        easing.type: Easing.Linear
    }

    // Expand / collapse: a vector diagonal arrow at the glyph row's far corner, a distinct semantic action (not an
    // Edit glyph). Same admission and hover fade as Reset Camera; it consumes all of its own presses.
    property real expandTipProgress: 0.0
    NumberAnimation {
        id: expandTipReveal
        target: controls
        property: "expandTipProgress"
        from: 0.0
        to: 1.0
        duration: 1800
        easing.type: Easing.Linear
    }
    Row {
        id: glyphRow
        objectName: "visualizerGlyphRow"
        // Anchored at the card's bottom-right inset; it grows leftwards over its offered members only.
        x: controls.glyphRowRight - width
        y: controls.glyphRowBottom - controls.glyphSize
        spacing: controls.glyphSpacing
        scale: controls.glyphRowScale
        transformOrigin: Item.BottomRight
        z: 12
        opacity: visualizerGlyphReveal.level

        // Any member under the pointer holds the whole set in (its own hit area is never faded out).
        HoverHandler {
            id: glyphRowHover
            objectName: "visualizerGlyphRowHover"
            enabled: controls.alwaysShowGlyphs && controls.widgetGlowAdmitted
            blocking: false
        }

        // In the row outside Edit (Edit draws its own steps in its continuation of the row).
        Item {
            id: presetSlot
            objectName: "visualizerPresetSlot"
            visible: controls.shell.volumeWheelEnabled
            width: presetControls.width
            height: controls.glyphSize
            Row {
                id: presetControls
                objectName: "visualizerPresetControls"
                spacing: controls.glyphSpacing
                // The shared input admission (widgetGlowAdmitted, the card shown); its slot is its place in the row.
                visible: controls.widgetGlowAdmitted && controls.shell.visible
                opacity: (controls.alwaysShowGlyphs && cameraResetHover.hovered) ? 0.92 : 0.0
                enabled: visible && controls.alwaysShowGlyphs
                    && cameraResetHover.hovered && opacity > 0.05
                Behavior on opacity {
                    NumberAnimation { duration: cameraResetHover.hovered ? 700 : 1200; easing.type: Easing.InOutSine }
                }
                Repeater {
                    model: [-1, 1]
                    delegate: Rectangle {
                        required property int modelData
                        objectName: modelData < 0 ? "visualizerPreviousPresetGlyph" : "visualizerNextPresetGlyph"
                        width: cameraResetGlyph.width
                        height: cameraResetGlyph.height
                        radius: width / 2
                        color: cameraResetGlyph.color
                        border.width: cameraResetGlyph.border.width
                        border.color: cameraResetGlyph.border.color
                        Canvas {
                            anchors.centerIn: parent
                            width: 20
                            height: 20
                            onPaint: {
                                const ctx = getContext("2d")
                                ctx.clearRect(0, 0, width, height)
                                ctx.save()
                                if (modelData < 0) { ctx.translate(20, 0); ctx.scale(-1, 1) }
                                ctx.strokeStyle = "white"
                                ctx.lineWidth = 1.8
                                ctx.lineCap = "round"
                                ctx.lineJoin = "round"
                                ctx.beginPath()
                                ctx.moveTo(4, 10)
                                ctx.lineTo(16, 10)
                                ctx.moveTo(11, 5)
                                ctx.lineTo(16, 10)
                                ctx.lineTo(11, 15)
                                ctx.stroke()
                                ctx.restore()
                            }
                        }
                        MouseArea {
                            anchors.fill: parent
                            hoverEnabled: true
                            cursorShape: Qt.PointingHandCursor
                            propagateComposedEvents: false
                            onEntered: {
                                controls.cameraActionTip = modelData < 0 ? "PREVIOUS PRESET" : "NEXT PRESET"
                                controls.cameraActionTipX = controls.glyphRowPointX(
                                    presetSlot.x + parent.x + parent.width)
                                cameraResetTipReveal.restart()
                            }
                            onExited: {
                                if (controls.cameraActionTip !== (modelData < 0 ? "PREVIOUS PRESET" : "NEXT PRESET")) return
                                cameraResetTipReveal.stop()
                                controls.cameraResetTipProgress = 0.0
                            }
                            onPressed: function(mouse) { mouse.accepted = true }
                            readonly property bool consumesDoubleClick: true   // QuickDisplayWindow._double_click_owned_by_control
                            onDoubleClicked: function(mouse) { mouse.accepted = true }
                            onClicked: function(mouse) {
                                mouse.accepted = true
                                controls.presetStepRequested(modelData)
                            }
                        }
                    }
                }
            }
        }

        // Normal and expanded modes share the same controls. Studio and Rotate are NOT
        // ordinary-card hover Edit glyphs: those are intentionally absent when expanded.
        Item {
            id: studioActionsSlot
            objectName: "visualizerStudioActionsSlot"
            visible: controls.shell.volumeWheelEnabled
                && controls.widgetGlowAdmitted
                && controls.shell.visible
                && (controls.studioGlyphAvailable
                    || controls.contentRotateGlyphAvailable)
            width: studioActions.width
            height: controls.glyphSize
            Row {
                id: studioActions
                objectName: "visualizerStudioActions"
                spacing: controls.glyphSpacing
                Repeater {
                    model: ["studio", "rotate"]
                    delegate: Rectangle {
                        id: studioAction
                        required property string modelData
                        readonly property string actionKind: modelData
                        readonly property string tipText: actionKind === "studio"
                            ? "OPEN VISUALIZER STUDIO" : "ROTATE WIDGET CONTENT"
                        objectName: actionKind === "studio"
                            ? "visualizerStudioGlyph" : "visualizerRotateGlyph"
                        visible: actionKind === "studio"
                            ? controls.studioGlyphAvailable
                            : controls.contentRotateGlyphAvailable
                        width: visible ? controls.glyphSize : 0
                        height: controls.glyphSize
                        radius: width / 2
                        color: cameraResetGlyph.color
                        border.width: cameraResetGlyph.border.width
                        border.color: cameraResetGlyph.border.color
                        // Rotate commits through a direct gesture, which is refused with Edit (paused, or the
                        // displays off: LayoutEdit.begin_gesture): it takes no click there and
                        // fades out over the glyphs' own fade-out. Studio is neither and stays.
                        readonly property bool held: actionKind === "rotate" && controls.hoverEditHeld
                        opacity: (controls.alwaysShowGlyphs && cameraResetHover.hovered && !held)
                            ? 0.92 : 0.0
                        enabled: visible && controls.shell.volumeWheelEnabled
                            && controls.widgetGlowAdmitted
                            && controls.alwaysShowGlyphs
                            && cameraResetHover.hovered && !held && opacity > 0.05
                        Behavior on opacity {
                            NumberAnimation { duration: cameraResetHover.hovered && !studioAction.held ? 700 : 1200;
                                              easing.type: Easing.InOutSine }
                        }
                        Canvas {
                            anchors.centerIn: parent
                            width: 20
                            height: 20
                            readonly property color ink: "#f2f4f7"
                            onInkChanged: requestPaint()
                            onPaint: {
                                const ctx = getContext("2d")
                                ctx.reset()
                                ctx.strokeStyle = ink
                                ctx.lineCap = "square"
                                ctx.lineJoin = "miter"
                                if (modelData === "studio") {
                                    // Smaller, blocky S, five strictly straight strokes. Centre stays (10,10).
                                    ctx.lineWidth = 2.6
                                    ctx.beginPath()
                                    ctx.moveTo(14.3, 5.4)
                                    ctx.lineTo(5.9, 5.4)
                                    ctx.lineTo(5.9, 9.8)
                                    ctx.lineTo(14.1, 9.8)
                                    ctx.lineTo(14.1, 14.6)
                                    ctx.lineTo(5.8, 14.6)
                                    ctx.stroke()
                                } else {
                                    // Reuse Edit's stylized quarter-turn pictogram, centred at 20px.
                                    ctx.lineWidth = 1.65
                                    ctx.strokeRect(4, 9, 7, 8)
                                    ctx.beginPath()
                                    ctx.moveTo(4, 6)
                                    ctx.bezierCurveTo(10, 0, 18, 4, 17, 11)
                                    ctx.moveTo(14, 8)
                                    ctx.lineTo(17, 11)
                                    ctx.lineTo(19, 7)
                                    ctx.stroke()
                                }
                            }
                        }
                        MouseArea {
                            anchors.fill: parent
                            enabled: parent.enabled
                            hoverEnabled: true
                            cursorShape: Qt.PointingHandCursor
                            propagateComposedEvents: false
                            readonly property bool consumesDoubleClick: true
                            onEntered: {
                                controls.cameraActionTip = tipText
                                controls.cameraActionTipX = controls.glyphRowPointX(
                                    studioActionsSlot.x + parent.x + parent.width)
                                cameraResetTipReveal.restart()
                            }
                            onExited: {
                                if (controls.cameraActionTip !== tipText) return
                                cameraResetTipReveal.stop()
                                controls.cameraResetTipProgress = 0.0
                            }
                            onPressed: function(mouse) { mouse.accepted = true }
                            onDoubleClicked: function(mouse) { mouse.accepted = true }
                            onClicked: function(mouse) {
                                mouse.accepted = true
                                controls.hoverEditGlyphRequested(actionKind)
                            }
                        }
                    }
                }
            }
        }

        // In the row while offered.
        Item {
            id: cameraResetSlot
            objectName: "visualizerCameraResetSlot"
            visible: controls.cameraResetAvailable
            width: controls.glyphSize
            height: controls.glyphSize
            Rectangle {
                id: cameraResetGlyph
                objectName: "visualizerCameraResetGlyph"
                anchors.fill: parent
                radius: width / 2
                color: "#bb20262c"
                border.width: 1
                border.color: "#c2ffffff"
                // The shared input admission (widgetGlowAdmitted, the card shown); its slot is its place in the row.
                visible: controls.widgetGlowAdmitted && controls.shell.visible
                opacity: (controls.alwaysShowGlyphs
                          && cameraResetHover.hovered) ? 0.92 : 0.0
                enabled: visible && controls.alwaysShowGlyphs
                    && cameraResetHover.hovered && opacity > 0.05
                Behavior on opacity {
                    NumberAnimation {
                        duration: cameraResetHover.hovered ? 700 : 1200
                        easing.type: Easing.InOutSine
                    }
                }
                Text {
                    anchors.centerIn: parent
                    text: "↺"
                    color: "white"
                    font.pixelSize: 19
                    font.bold: true
                }
                MouseArea {
                    anchors.fill: parent
                    hoverEnabled: true
                    cursorShape: Qt.PointingHandCursor
                    propagateComposedEvents: false
                    onEntered: {
                        controls.cameraActionTip = "RESET CAMERA"
                        controls.cameraActionTipX = controls.glyphRowPointX(
                            cameraResetSlot.x + cameraResetSlot.width)
                        cameraResetTipReveal.restart()
                    }
                    onExited: {
                        if (controls.cameraActionTip !== "RESET CAMERA") return
                        cameraResetTipReveal.stop()
                        controls.cameraResetTipProgress = 0.0
                    }
                    onPressed: function(mouse) { mouse.accepted = true }
                    // An in-card control consumes every press of its own, the second press of a double-click
                    // included: it never reaches the card's double-click mode cycle.
                    readonly property bool consumesDoubleClick: true   // QuickDisplayWindow._double_click_owned_by_control
                    onDoubleClicked: function(mouse) { mouse.accepted = true }
                    onClicked: function(mouse) {
                        mouse.accepted = true
                        controls.cameraResetRequested()
                    }
                }
            }
        }

        // In the row while offered: the up-left glyph, this display's glyph, the up-right glyph at the far corner.
        Item {
            id: expandSlot
            objectName: "visualizerExpandSlot"
            visible: controls.expandGlyphAvailable
            // Each side glyph takes its place inside this slot as it fades in, and gives it up as it fades out
            // (plan 1B.12), so the row never jumps by a whole member.
            width: controls.glyphSize
                + (controls.expandLeftPresence + controls.expandRightPresence)
                * (controls.glyphSize + controls.glyphSpacing)
            height: controls.glyphSize
            // This display: the Up arrow (full display here); the Down arrow while expanded (the collapse).
            Rectangle {
                id: expandGlyph
                objectName: "visualizerExpandGlyph"
                x: controls.expandLeftPresence
                    * (controls.glyphSize + controls.glyphSpacing)
                width: controls.glyphSize
                height: controls.glyphSize
                radius: width / 2
                color: "#bb20262c"
                border.width: 1
                border.color: "#c2ffffff"
                // The shared input admission (widgetGlowAdmitted, the card shown); its slot is its place in the row.
                visible: controls.widgetGlowAdmitted && controls.shell.visible
                opacity: (controls.alwaysShowGlyphs
                          && cameraResetHover.hovered) ? 0.92 : 0.0
                enabled: visible && controls.alwaysShowGlyphs
                    && cameraResetHover.hovered && opacity > 0.05
                Behavior on opacity {
                    NumberAnimation {
                        duration: cameraResetHover.hovered ? 700 : 1200
                        easing.type: Easing.InOutSine
                    }
                }
                onEnabledChanged: if (!enabled && controls.expandTipGlyph === 0) {
                    expandTipReveal.stop()
                    controls.expandTipProgress = 0.0
                }
                Canvas {
                    id: expandArrow
                    objectName: "visualizerExpandGlyphArrow"
                    anchors.centerIn: parent
                    width: 18
                    height: 18
                    readonly property bool collapse: controls.expandedDisplay
                    // Collapse is the same arrow turned to point the other way (Up becomes Down).
                    readonly property real degrees: controls.expandHereArrowDegrees + (collapse ? 180 : 0)
                    onDegreesChanged: requestPaint()
                    onPaint: controls.paintFullDisplayArrow(getContext("2d"), width, degrees)
                }
                MouseArea {
                    anchors.fill: parent
                    hoverEnabled: true
                    cursorShape: Qt.PointingHandCursor
                    propagateComposedEvents: false
                    onEntered: {
                        controls.expandTipGlyph = 0
                        expandTipReveal.restart()
                    }
                    onExited: {
                        if (controls.expandTipGlyph !== 0) return
                        expandTipReveal.stop()
                        controls.expandTipProgress = 0.0
                    }
                    onPressed: function(mouse) { mouse.accepted = true }
                    readonly property bool consumesDoubleClick: true   // QuickDisplayWindow._double_click_owned_by_control
                    onDoubleClicked: function(mouse) { mouse.accepted = true }
                    onClicked: function(mouse) {
                        mouse.accepted = true
                        controls.expandGlyphRequested(!controls.expandedDisplay)
                    }
                }
            }
            // The display to the left (-1) and to the right (+1): the same arrow turned 45 degrees each way, offered
            // only while a display lies on that side. While expanded they move the view there (it stays expanded).
            Repeater {
                model: [-1, 1]
                delegate: Rectangle {
                    id: sideGlyph
                    required property int modelData
                    readonly property int side: modelData
                    readonly property bool offered: side < 0 ? controls.expandLeftAvailable
                                                             : controls.expandRightAvailable
                    readonly property real presence: side < 0 ? controls.expandLeftPresence
                                                              : controls.expandRightPresence
                    objectName: side < 0 ? "visualizerExpandLeftGlyph" : "visualizerExpandRightGlyph"
                    x: side < 0 ? 0 : expandGlyph.x + controls.glyphSize
                        + controls.glyphSpacing
                    width: controls.glyphSize
                    height: controls.glyphSize
                    radius: width / 2
                    color: expandGlyph.color
                    border.width: expandGlyph.border.width
                    border.color: expandGlyph.border.color
                    visible: expandGlyph.visible && presence > 0.0
                    opacity: expandGlyph.opacity * presence
                    enabled: visible && expandGlyph.enabled && offered
                    onEnabledChanged: if (!enabled && controls.expandTipGlyph === side) {
                        expandTipReveal.stop()
                        controls.expandTipProgress = 0.0
                    }
                    Canvas {
                        objectName: sideGlyph.side < 0 ? "visualizerExpandLeftGlyphArrow" : "visualizerExpandRightGlyphArrow"
                        anchors.centerIn: parent
                        width: 18
                        height: 18
                        readonly property real degrees: 45 * sideGlyph.side
                        onPaint: controls.paintFullDisplayArrow(getContext("2d"), width, degrees)
                    }
                    MouseArea {
                        anchors.fill: parent
                        enabled: sideGlyph.enabled
                        hoverEnabled: true
                        cursorShape: Qt.PointingHandCursor
                        propagateComposedEvents: false
                        onEntered: {
                            controls.expandTipGlyph = sideGlyph.side
                            expandTipReveal.restart()
                        }
                        onExited: {
                            if (controls.expandTipGlyph !== sideGlyph.side) return
                            expandTipReveal.stop()
                            controls.expandTipProgress = 0.0
                        }
                        onPressed: function(mouse) { mouse.accepted = true }
                        readonly property bool consumesDoubleClick: true   // QuickDisplayWindow._double_click_owned_by_control
                        onDoubleClicked: function(mouse) { mouse.accepted = true }
                        onClicked: function(mouse) {
                            mouse.accepted = true
                            controls.expandToSideRequested(sideGlyph.side)
                        }
                    }
                }
            }
        }
    }

    Rectangle {
        id: expandTooltip
        objectName: "visualizerExpandTooltip"
        visible: expandGlyph.visible && opacity > 0.0
        opacity: Math.max(0.0, Math.min(1.0,
            (controls.expandTipProgress - 0.56) / 0.44))
        width: expandTooltipText.implicitWidth + 16
        height: expandTooltipText.implicitHeight + 8
        // Above the row like the other tips, its right edge on the hovered glyph's (up-left at the slot's start,
        // this display's glyph after it, up-right after that).
        readonly property real namedGlyphRight: controls.glyphSize
            + (controls.expandTipGlyph < 0 ? 0.0 : expandGlyph.x)
            + (controls.expandTipGlyph > 0
               ? controls.glyphSize + controls.glyphSpacing : 0.0)
        x: Math.max(3, controls.glyphRowPointX(expandSlot.x + namedGlyphRight) - width)
        y: Math.max(3, controls.glyphRowTop - height - 7)
        radius: 4
        z: 13
        enabled: false
        color: "#e61b1e23"
        border.width: 1
        border.color: "#bdc38e88"
        Text {
            id: expandTooltipText
            anchors.centerIn: parent
            // What the glyph does relative to the Visualizer's display (never a display number).
            text: controls.expandTipText(controls.expandTipGlyph)
            color: "#f6f6f8"
            font.pixelSize: 11
            font.weight: Font.Medium
        }
    }

    Rectangle {
        id: cameraResetTooltip
        objectName: "visualizerPresetTooltip"
        z: 14
        enabled: false
        visible: controls.widgetGlowAdmitted && opacity > 0.0
            && (presetControls.enabled || studioActionsSlot.visible || cameraResetGlyph.enabled)
        opacity: Math.max(0.0, Math.min(1.0,
            (controls.cameraResetTipProgress - 0.56) / 0.44))
        width: resetTooltipText.implicitWidth + 18
        height: resetTooltipText.implicitHeight + 12
        x: Math.max(6, controls.cameraActionTipX - width)
        y: Math.max(3, controls.glyphRowTop - height - 7)
        radius: 7
        color: "#e51d2634"
        border.width: 1
        border.color: "#bdc38e88"
        Text {
            id: resetTooltipText
            anchors.centerIn: parent
            text: controls.cameraActionTip
            color: "#f6f6f8"
            font.pixelSize: 11
            font.weight: Font.Medium
        }
    }

    Loader {
        id: visualizerHoverGlyphLoader
        objectName: "visualizerHoverGlyphLoader"
        anchors.fill: parent
        z: 11
        // Edit glyphs edit the ordinary card; a display-wide view offers none of them.
        active: controls.alwaysShowGlyphs
            && controls.widgetGlowAdmitted
            && controls.shell.presentationActive
            && !controls.expandedDisplay
            && !controls.shell.prepareOnly
        sourceComponent: WidgetHoverEditGlyphs {
            objectName: "visualizerHoverEditGlyphs"
            anchors.fill: parent
            admitted: true
            held: controls.hoverEditHeld
            hovered: visualizerInteractionHover.hovered
            dwellLevel: visualizerGlyphReveal.level
            // The card's own glyph row is the owner of that corner: the common set keeps clear of what it occupies.
            avoidLeft: controls.glyphRowRight - controls.glyphRowCardWidth
            avoidRight: controls.glyphRowRight
            avoidTop: controls.glyphRowTop
            canRestore: true
            canRotate: false
            canTransferLeft: controls.displayTransferLeftAvailable
            canTransferRight: controls.displayTransferRightAvailable
            canLock: false
            onActionRequested: function(action) {
                controls.hoverEditGlyphRequested(action)
            }
            onTransferHoverChanged: function(action, hovered) {
                controls.displayTransferHoverChanged(action, hovered)
            }
        }
    }

    // Observe at the common scene ancestor: a menu layered over the card must
    // not manufacture a leave/re-entry. Loader owns and retires this passive
    // handler even though its event parent is the window content item.
    Loader {
        id: controlHintVisitObserver
        objectName: "visualizerControlHintVisitObserver"
        active: controls.controlHintVisitTracking
            && controls.shell.Window.window !== null
        sourceComponent: HoverHandler {
            objectName: "visualizerControlHintWindowHover"
            parent: controls.shell.Window.window ? controls.shell.Window.window.contentItem : null
            enabled: controls.controlHintVisitTracking
                && controls.shell.Window.window !== null
            blocking: false
            readonly property point cardPosition: controls.shell.mapFromItem(parent, point.position)
            readonly property bool insideCard: hovered
                && cardPosition.x >= 0 && cardPosition.y >= 0
                && cardPosition.x < controls.width
                && cardPosition.y < controls.height
            onInsideCardChanged: {
                if (!insideCard && controls.controlHintVisitTracking) {
                    controls.controlHintVisitStarted = false
                    controlHintReveal.stop()
                    controlHintLeave.restart()
                }
            }
        }
    }

    // One animation per entry. Pointer movement never restarts the five-second
    // visit, and the artwork has no pointer handler or action hitbox.
    SequentialAnimation {
        id: controlHintReveal
        NumberAnimation {
            target: controls
            property: "controlHintOpacity"
            to: 0.90
            duration: 700
            easing.type: Easing.InOutSine
        }
        PauseAnimation { duration: 4300 }
        NumberAnimation {
            target: controls
            property: "controlHintOpacity"
            to: 0.0
            duration: 900
            easing.type: Easing.InOutSine
        }
    }
    NumberAnimation {
        id: controlHintLeave
        target: controls
        property: "controlHintOpacity"
        to: 0.0
        duration: 350
        easing.type: Easing.InOutSine
    }
    Image {
        id: controlHintImage
        objectName: "visualizerControlHint"
        anchors.top: parent.top
        anchors.right: parent.right
        readonly property real inset: Math.max(12, controls.shell.cardBorderWidth + 6)
        anchors.margins: inset
        // The upper-right corner is the hint's: the expand glyph sits at the bottom-right glyph row's corner. Only an
        // overlay over the expanded display can stand there; the hint then comes beside it.
        anchors.rightMargin: Math.max(inset, expandedOverlayLoader.item
            ? expandedOverlayLoader.item.topRightTaken + 10.0 : 0.0)
        width: Math.min(Math.max(0, parent.width - 2 * inset),
                        Math.max(0, parent.height - 2 * inset) * artworkAspect,
                        Math.round(Math.max(48, Math.min(84, Math.min(parent.width, parent.height) * 0.085))))
        readonly property real artworkAspect: implicitHeight > 0 ? implicitWidth / implicitHeight : 0
        height: artworkAspect > 0 ? width / artworkAspect : 0
        source: controls.controlHintsAvailable && controls.show3DControlHints
                ? "qrc:/srpss/widgets/visualizer/control_hint.png" : ""
        fillMode: Image.PreserveAspectFit
        smooth: true
        mipmap: true
        enabled: false
        visible: controls.controlHintEligible && opacity > 0.0
        opacity: controls.controlHintOpacity
        z: 10
    }

    Rectangle {
        id: visualizerPerfHud
        objectName: "visualizerPerfHud"
        visible: controls.perfHudEnabled
            && controls.perfHudText.length > 0
        // Place the visualizer counter BELOW its original 6px top inset.
        // Its independent 12px inset is not inherited from the screen HUD.
        // Retain the added 1px of internal vertical padding per side.
        // Expanded (the card fills the display): drop below the screen HUD (DisplayScene perfHud, 8px inset, one
        // 11px line plus 8px padding) so the two never overlap (operator, 21 Nov).
        anchors.horizontalCenter: parent.horizontalCenter
        anchors.top: parent.top
        anchors.topMargin: controls.expandedDisplay ? 40 : 12
        width: visualizerPerfHudLabel.implicitWidth + 10
        height: visualizerPerfHudLabel.implicitHeight + 8
        radius: 3
        color: "#80000000"
        border.color: "#80ffffff"
        border.width: 1
        z: 20
        enabled: false

        Text {
            id: visualizerPerfHudLabel
            anchors.centerIn: parent
            text: controls.perfHudText
            color: "white"
            font.family: "Consolas"
            font.pixelSize: 10
            renderType: Text.NativeRendering
        }
    }
}
