import QtQuick

// One retained ordinary-widget presentation root, assigned an explicit display
// rectangle by the per-display presentation host. `fadeOpacity` is the
// family-authored lifecycle fade; `startupRevealOpacity` is an independent
// generation gate. Multiplying them prevents a family-local fade request (Steam
// in particular) from punching through before the coordinated startup reveal.
// Callers compose shell primitives
// (ShadowedText, Separator, rows) into `content`. This is a thin presentation
// shell that composes shared E3 primitives; it holds no model, service, settings
// or QWidget reference.
Item {
    id: overlayWidget
    objectName: "overlayWidget"

    property real fadeOpacity: 1.0
    property real startupRevealOpacity: 1.0
    property bool workingVisible: true
    property bool semanticDoubleClickEnabled: false
    // CUSTOM Edit owns pointer semantics while active. Families must never fire
    // their ordinary click/double-click/action behavior underneath the edit
    // chrome. The presentation host toggles this once at Edit enter/exit; the
    // blocker itself is loader-gated so normal runtime has no live input item.
    property bool customLayoutInputBlocked: false
    // One display-scoped bounded clock shared by every refresh accessory.
    // Families publish only BUSY/IDLE state; no widget owns a refresh animator.
    property var refreshTransitionClock: null
    // Every ordinary card and accessory has an always-on paint boundary.
    // The independently selectable child EDIT lock is only edit chrome; it
    // cannot affect visibility, authored reflow, paint or saved geometry.
    // Optional edit-only observation surface for the shared CUSTOM child-role
    // overlay. Families expose only descriptor-admitted major visual targets.
    // The list is retained presentation data only; Python/session remains the
    // geometry and persistence owner.
    property var customEditableChildRoles: []
    // Edit-only semantic list columns; each entry references an existing retained target.
    property var customColumnRailSpecs: []
    // Optional candidate geometry, evaluated only at an Edit reorder release by the shared child layer.
    property var customColumnRailSwapRects: null
    // Optional selected-parent-only collision surfaces that are not themselves
    // editable roles (for example Media metadata or its separate mute control).
    // The edit overlay reads these only while this parent is selected. Normal
    // runtime pays no timer/poller/scene-scan cost merely because they exist.
    property var customEditableChildObstacles: []
    // Optional edit-only family-wide logical minimum implied by the currently
    // resolved customized children.  This is a retained observation surface,
    // not a second geometry owner: only the selected CUSTOM edit overlay reads
    // it, and Python/session remains authoritative for parent geometry.
    property var customEditableChildRequirementTarget: null
    // Resolved once at admission/Settings/input edges; no pointer-time reads.
    property bool widgetGlowAdmitted: false
    property bool alwaysShowGlyphs: true
    property bool hoverEditEligible: false
    // Edit is refused (paused, or the displays off): the hover Edit glyphs fade out (host.set_hover_edit_held).
    property bool hoverEditHeld: false
    property bool hoverRestoreEligible: false
    property bool hoverRotateEligible: false
    signal hoverEditGlyphRequested(string action)
    property bool widgetGlowOnHover: false
    property bool widgetGlowOnClick: false
    property bool widgetGlowClicked: false
    property real widgetGlowIntensity: 1.0
    property real widgetGlowDistance: 14.0
    property color widgetGlowColor: "transparent"
    property bool widgetGlowJediMode: false
    signal jediModeRequested(string trigger)
    opacity: fadeOpacity * startupRevealOpacity
    // Never clip the composed card/text shadows or their negative offsets.
    clip: false
    visible: workingVisible && opacity > 0.0

    default property alias content: card.content

    // Optional scene-local accessory lane beside the ordinary card. Families that
    // need a deliberately external control (Media app-volume is the canonical
    // first consumer) reserve authored width here; the card then occupies the
    // remaining authored width while the accessory stays inside the same retained
    // widget root/lifecycle/scale. Zero is the inert default for every existing
    // family. The accessory never becomes a second geometry or lifecycle owner.
    property real accessoryExtent: 0.0
    property string accessorySide: "right"
    property alias accessoryContent: accessoryLayer.data
    // How far the accessory's own paint (its control's drop shadow) reaches past the lane. The
    // lane's paint boundary takes it in, so that shadow fades out instead of ending at the lane
    // edge (Current_Plan.md 1C.5); the family keeps its controls themselves inside the lane, and
    // the lane's geometry (accessoryExtent) is unchanged. 0 for every family without one.
    property real accessoryPaintOutset: 0.0

    // Content-driven outer geometry (H option A): each family binds its stable
    // *preferred* content size here from its intrinsic QML content (text implicit
    // sizes, fixed dimensions), NOT from this item's assigned width/height. The
    // display owner reads these as size only and remains the sole outer-rect /
    // anchor / clamp authority; QML never anchors itself. Deriving preferred size
    // from the assigned width would create a width<->preferredWidth feedback
    // loop, so families must derive it from intrinsic content plus card.shellInset.
    // A value of 0 means the family has not yet declared a real preferred size.
    property real preferredContentWidth: 0.0
    property real preferredContentHeight: 0.0

    // Emitted (size only) whenever the declared preferred content size changes,
    // so the owner can re-anchor without polling or per-frame callbacks.
    signal preferredContentSizeChanged(real width, real height)
    onPreferredContentWidthChanged: overlayWidget.preferredContentSizeChanged(
        overlayWidget.preferredContentWidth, overlayWidget.preferredContentHeight
    )
    onPreferredContentHeightChanged: overlayWidget.preferredContentSizeChanged(
        overlayWidget.preferredContentWidth, overlayWidget.preferredContentHeight
    )

    // H9 uniform CUSTOM resize (opt-in). When a family enables this, the whole
    // authored presentation - card shell plus every composed primitive - is laid
    // out ONCE at its content-driven baseline size and scaled as a single
    // coordinate relationship, so text, spacing, row heights, artwork, chrome,
    // borders/shadows and pointer/hit geometry enlarge/shrink together. This is
    // the one real retained-presentation scale: the factor is DERIVED from the
    // ratio of the Python-assigned outer rect to the family's own baseline
    // preferred content size, so there is no QML->Python size feedback, no second
    // geometry owner, and Python/session remains the sole outer-rect authority.
    // `Math.min` keeps the scale uniform (never distorts a single axis); if an
    // axis clamp changes the outer aspect the presentation letterboxes centred
    // rather than stretching. Families that do not opt in keep the historical
    // fill behaviour at scale 1, so this shared change is inert for them.
    property bool uniformScaleTransform: false
    // A card lower than the box it was given stands at the box's top instead of its middle.
    property bool heldAtTop: false

    readonly property real presentationScale: (
        overlayWidget.uniformScaleTransform
            && overlayWidget.preferredContentWidth > 0.0
            && overlayWidget.preferredContentHeight > 0.0
            && overlayWidget.width > 0.0
            && overlayWidget.height > 0.0
    )
        ? Math.min(
            overlayWidget.width / overlayWidget.preferredContentWidth,
            overlayWidget.height / overlayWidget.preferredContentHeight
        )
        : 1.0

    // Shared inner-stroke scaling contract. Authored lines under 2 px read too
    // faint, so each gains a fixed boost that rises with its own weight: +0.5 px
    // for the finest (0.5 px and below), linearly up to +1.5 px just under 2 px;
    // 2 px and heavier lines are already emphatic and keep their weight. Small
    // borders/lines should not balloon with a whole-card CUSTOM transform, but
    // they do earn a further boost as the card enlarges: visible thickness rises
    // by at most +2.5 px above that baseline at large sizes. Shrinking never
    // thins a stroke below its baseline (the downward delta is floored at 0);
    // nothing ever renders below 1 px. The outer card/shell border is different:
    // Card Border Width is a visible global stroke, so the authored root divides
    // it by the whole-card transform and the finished card stays at the requested
    // width. Families with their own
    // authored-canvas transform (Steam cards) pass that explicit scale; ordinary
    // uniform-transform families use presentationScale; children that CUSTOM
    // enlarges by geometry (not a transform) use scaleAwareChildStrokeWidth.
    function _strokeVisibleWidth(baseWidth, scaleValue, growthGain) {
        const thinBoost = baseWidth < 2.0
            ? 0.5 + (Math.max(0.5, baseWidth) - 0.5) / 1.5
            : 0.0
        const growth = Math.max(0.0, Math.min(2.5, (scaleValue - 1.0) * 2.0)) * growthGain
        return Math.max(1.0, baseWidth + thinBoost + growth)
    }

    function scaleAwareStrokeWidthForScale(baseWidth, scaleValue) {
        if (baseWidth <= 0.0)
            return 0.0
        const scale = Math.max(0.05, scaleValue)
        return overlayWidget._strokeVisibleWidth(baseWidth, scale, 1.0) / scale
    }

    function scaleAwareStrokeWidth(baseWidth) {
        return overlayWidget.scaleAwareStrokeWidthForScale(
            baseWidth, overlayWidget.presentationScale
        )
    }

    // A child CUSTOM enlarges by geometry (its width/height multiplied by a
    // child scale) is magnified only by presentationScale, yet reads at the
    // child's own size: it earns the growth boost for presentationScale times
    // its uniform child scale (callers pass min(width scale, height scale), so
    // stretching one axis never balloons the line).
    function scaleAwareChildStrokeWidth(baseWidth, childScale) {
        if (baseWidth <= 0.0)
            return 0.0
        const scale = Math.max(0.05, overlayWidget.presentationScale)
        return overlayWidget._strokeVisibleWidth(
            baseWidth, scale * Math.max(0.05, childScale), 1.0
        ) / scale
    }

    // Branded headers already participate in the shared scale-aware stroke
    // envelope.  Give only the *scale-up delta* a further 25% so base-size
    // headers stay authored while enlarged cards read less faintly.
    function scaleAwareHeaderStrokeWidthForScale(baseWidth, scaleValue) {
        if (baseWidth <= 0.0)
            return 0.0
        const scale = Math.max(0.05, scaleValue)
        return overlayWidget._strokeVisibleWidth(baseWidth, scale, 1.25) / scale
    }

    function scaleAwareHeaderStrokeWidth(baseWidth) {
        return overlayWidget.scaleAwareHeaderStrokeWidthForScale(
            baseWidth, overlayWidget.presentationScale
        )
    }

    // Expose the shell inset so families compute preferred size consistently.
    readonly property real shellInset: card.shellInset

    // The common card shell is forwarded so the whole ordinary-widget shell
    // stays a single retained component with explicit presentation properties.
    property alias cardShellEnabled: card.shellEnabled
    readonly property bool interactionGlowEligible: cardShellEnabled
    onCardShellEnabledChanged: {
        if (!cardShellEnabled)
            widgetGlowClicked = false
    }
    property alias cardBackgroundColor: card.backgroundColor
    property alias cardSurfaceMaterial: card.surfaceMaterial
    property alias cardBorderSurfaceMode: card.borderSurfaceMode
    property alias cardBorderSurfaceOpacityAdjust: card.borderSurfaceOpacityAdjust
    // Shared branded headers inherit the card material unless Widgets > General
    // chooses Normal for header fills. The card and its legibility remain unchanged.
    property string cardHeaderSurfaceMode: "inherit"
    property real cardHeaderSurfaceOpacityAdjust: 0.0
    property alias cardSurfaceOpacityAdjust: card.surfaceOpacityAdjust
    property alias cardSurfaceLegibilityInk: card.surfaceLegibilityInk
    property alias cardSurfaceBackdrop: card.surfaceBackdrop
    property alias cardSurfaceTextColor: card.surfaceTextColor
    property alias cardGuard: card.guard
    // What a click target under the pointer brightens to, the same on every card: neutral, on the card's text's side.
    readonly property color hoverColor: typeof widgetThemeTypography !== "undefined" && widgetThemeTypography.light
        ? "black" : "white"
    property bool cardHeaderGuard: true
    // Child controls with their own surface (Media's volume track and mute button) follow it.
    readonly property alias cardSurfaceMaterialActive: card.surfaceMaterialActive
    readonly property alias cardBorderMaterialActive: card.borderSurfaceMaterialActive
    property alias cardBorderColor: card.borderColor
    // Global Card Border Width is specified in finished logical pixels. Uniform
    // CUSTOM families scale their authored root, so feed the card the inverse
    // authored width rather than magnifying the global stroke with the content.
    // Keep the factory/smoke fallback aligned with the canonical global default.
    // Production families still project the live global value explicitly.
    property real cardBorderWidth: 4.0
    readonly property real authoredCardBorderWidth: uniformScaleTransform
        ? cardBorderWidth / Math.max(0.05, presentationScale)
        : cardBorderWidth
    property alias cardCornerRadius: card.cornerRadius
    property alias cardCornerRadii: card.cornerRadii
    readonly property alias cardMixedCorners: card.mixedCorners
    property alias cardPadding: card.padding
    // Production ordinary cards project their shadow into the display-level
    // underlay so no widget shadow can overpaint another widget's content.
    // Direct primitive/smoke hosts may leave this false and keep the local
    // fallback shadow; production host adoption flips it true atomically.
    property bool externalCardShadow: false
    property bool cardShadowEnabled: true
    property color cardShadowColor: "#96000000"
    property real cardShadowBlur: 18.0
    property real cardShadowOffsetX: 0.0
    property real cardShadowOffsetY: 4.0
    property real cardShadowSpread: 0.0
    property real cardShadowExtendLeft: 0.0
    property real cardShadowExtendTop: 0.0
    property real cardShadowExtendRight: 0.0
    property real cardShadowExtendBottom: 0.0

    // Visual card bounds in this root's coordinate system after the optional
    // whole-card uniform transform. The external underlay binds these values so
    // letterboxed CUSTOM geometry still shadows the actual rendered card, not
    // the larger assigned outer rectangle.
    readonly property bool accessoryOnLeft:
        String(accessorySide).toLowerCase() === "left"
    readonly property real authoredCardX:
        accessoryOnLeft ? Math.max(0.0, accessoryExtent) : 0.0
    readonly property real authoredCardWidth: Math.max(
        0.0, authoredRoot.width - Math.max(0.0, accessoryExtent)
    )
    readonly property real cardShadowVisualWidth: authoredCardWidth * presentationScale
    readonly property real cardShadowVisualHeight: authoredRoot.height * presentationScale
    readonly property real cardShadowVisualX:
        (width - authoredRoot.width * presentationScale) / 2.0
            + authoredCardX * presentationScale
    readonly property real cardShadowVisualY: heldAtTop ? 0.0 : (height - cardShadowVisualHeight) / 2.0

    // Interaction feedback exists only for a real rendered card shell. Values
    // are in authoredRoot coordinates and inherit the whole-card CUSTOM transform.
    readonly property real authoredLayoutWidth: authoredRoot.width
    readonly property real authoredLayoutHeight: authoredRoot.height
    property real interactionGlowX: authoredCardX
    property real interactionGlowY: 0.0
    property real interactionGlowWidth: authoredCardWidth
    property real interactionGlowHeight: authoredRoot.height
    property real interactionGlowCornerRadius: cardCornerRadius
    // A family whose glow follows another shape sets the radius; the card's own shape follows its four corners.
    readonly property vector4d interactionGlowCornerRadii: interactionGlowCornerRadius === cardCornerRadius
        ? cardCornerRadii : Qt.vector4d(interactionGlowCornerRadius, interactionGlowCornerRadius,
                                        interactionGlowCornerRadius, interactionGlowCornerRadius)

    Loader {
        id: customLayoutInputBlockerLoader
        objectName: "customLayoutInputBlockerLoader"
        anchors.fill: parent
        z: 100000
        active: overlayWidget.customLayoutInputBlocked && overlayWidget.visible
        sourceComponent: Component {
            MouseArea {
                objectName: "customLayoutInputBlocker"
                anchors.fill: parent
                acceptedButtons: Qt.AllButtons
                hoverEnabled: false
                preventStealing: true
                propagateComposedEvents: false
                onPressed: function(mouse) { mouse.accepted = true }
                onReleased: function(mouse) { mouse.accepted = true }
                onClicked: function(mouse) { mouse.accepted = true }
                onDoubleClicked: function(mouse) { mouse.accepted = true }
                onWheel: function(wheel) { wheel.accepted = true }
            }
        }
    }

    Item {
        id: authoredRoot
        objectName: "overlayAuthoredRoot"
        // Uniform-scale families lay out at their fixed baseline content size and
        // scale as a whole; every other family fills the assigned rect exactly
        // (historical behaviour). `anchors.centerIn` only sets position, so the
        // non-transform case is identical to the former `card` fill.
        width: (overlayWidget.uniformScaleTransform
            && overlayWidget.preferredContentWidth > 0.0)
            ? overlayWidget.preferredContentWidth
            : overlayWidget.width
        height: (overlayWidget.uniformScaleTransform
            && overlayWidget.preferredContentHeight > 0.0)
            ? overlayWidget.preferredContentHeight
            : overlayWidget.height
        anchors.centerIn: parent
        anchors.alignWhenCentered: !overlayWidget.heldAtTop
        anchors.verticalCenterOffset: overlayWidget.heldAtTop
            ? (height * scale - overlayWidget.height) / 2.0 : 0.0
        transformOrigin: Item.Center
        scale: overlayWidget.presentationScale
        clip: false

        Loader {
            id: interactionGlowLoader
            objectName: "widgetInteractionGlowLoader"
            x: overlayWidget.interactionGlowX
            y: overlayWidget.interactionGlowY
            width: Math.max(0.0, overlayWidget.interactionGlowWidth)
            height: Math.max(0.0, overlayWidget.interactionGlowHeight)
            z: 3
            active: overlayWidget.interactionGlowEligible
                && overlayWidget.widgetGlowAdmitted && overlayWidget.visible
                && overlayWidget.widgetGlowIntensity > 0.0
                && (overlayWidget.widgetGlowOnHover || overlayWidget.widgetGlowOnClick)
            sourceComponent: WidgetInteractionGlow {
                hoverEnabled: overlayWidget.widgetGlowOnHover
                clickEnabled: overlayWidget.widgetGlowOnClick
                hovered: interactionHover.hovered
                clicked: overlayWidget.widgetGlowClicked
                intensityScale: overlayWidget.widgetGlowIntensity
                distancePx: overlayWidget.widgetGlowDistance
                glowColor: overlayWidget.widgetGlowColor
                cornerRadius: overlayWidget.interactionGlowCornerRadius
                cornerRadii: overlayWidget.interactionGlowCornerRadii
            }
        }

        // Hover is passive. Discrete clicks arrive from the existing window
        // input owner, so feedback never competes with family MouseAreas.
        HoverHandler {
            id: interactionHover
            enabled: (overlayWidget.interactionGlowEligible
                && overlayWidget.widgetGlowOnHover
                && (interactionGlowLoader.active
                    || (overlayWidget.widgetGlowJediMode
                        && overlayWidget.widgetGlowAdmitted
                        && overlayWidget.visible)))
                || (overlayWidget.alwaysShowGlyphs
                    && overlayWidget.widgetGlowAdmitted
                    && overlayWidget.visible)
            blocking: false
            onHoveredChanged: {
                if (hovered && overlayWidget.widgetGlowOnHover
                        && overlayWidget.interactionGlowEligible
                        && overlayWidget.widgetGlowJediMode
                        && overlayWidget.widgetGlowAdmitted)
                    overlayWidget.jediModeRequested("hover")
            }
        }

        // The card's one dwell fade for its hover glyphs (plan 1D.12 B).
        HoverGlyphReveal {
            id: ordinaryGlyphReveal
            objectName: "ordinaryHoverGlyphReveal"
            cardHovered: ordinaryHoverGlyphLoader.item !== null && interactionHover.hovered
            glyphHovered: ordinaryHoverGlyphLoader.item !== null && ordinaryHoverGlyphLoader.item.glyphHovered
        }

        Loader {
            id: ordinaryHoverGlyphLoader
            objectName: "ordinaryHoverGlyphLoader"
            // Media and other accessory-bearing widgets have a smaller *real*
            // card than the retained outer widget. Chrome follows card geometry.
            anchors.fill: card
            z: 190
            active: overlayWidget.alwaysShowGlyphs
                && overlayWidget.widgetGlowAdmitted
                && overlayWidget.hoverEditEligible
                && !overlayWidget.customLayoutInputBlocked
            sourceComponent: WidgetHoverEditGlyphs {
                objectName: "ordinaryHoverEditGlyphs"
                anchors.fill: parent
                admitted: true
                held: overlayWidget.hoverEditHeld
                hovered: interactionHover.hovered
                dwellLevel: ordinaryGlyphReveal.level
                canRestore: overlayWidget.hoverRestoreEligible
                canRotate: overlayWidget.hoverRotateEligible
                canLock: overlayWidget.customEditableChildRoles.length > 0
                onActionRequested: function(action) {
                    overlayWidget.hoverEditGlyphRequested(action)
                }
            }
        }

        OverlayCard {
            id: card
            objectName: "overlayWidgetCard"
            anchors.left: parent.left
            anchors.leftMargin: overlayWidget.authoredCardX
            anchors.top: parent.top
            anchors.bottom: parent.bottom
            width: overlayWidget.authoredCardWidth
            borderWidth: overlayWidget.authoredCardBorderWidth
            shadowEnabled: overlayWidget.cardShadowEnabled && !overlayWidget.externalCardShadow
            shadowColor: overlayWidget.cardShadowColor
            shadowBlur: overlayWidget.cardShadowBlur
            shadowOffsetX: overlayWidget.cardShadowOffsetX
            shadowOffsetY: overlayWidget.cardShadowOffsetY
            shadowSpread: overlayWidget.cardShadowSpread
            shadowExtendLeft: overlayWidget.cardShadowExtendLeft
            shadowExtendTop: overlayWidget.cardShadowExtendTop
            shadowExtendRight: overlayWidget.cardShadowExtendRight
            shadowExtendBottom: overlayWidget.cardShadowExtendBottom
        }

        Item {
            id: accessoryLayer
            objectName: "overlayAccessoryLayer"
            // The lane, grown on every side by the accessory's paint outset (its control's
            // shadow); the family places its content back on the lane with that margin.
            readonly property real laneWidth: Math.max(0.0, overlayWidget.accessoryExtent)
            readonly property real paintOutset: Math.max(0.0, overlayWidget.accessoryPaintOutset)
            y: -paintOutset
            height: parent.height + 2.0 * paintOutset
            width: laneWidth + 2.0 * paintOutset
            x: (overlayWidget.accessoryOnLeft ? 0.0 : parent.width - laneWidth) - paintOutset
            // External volume owns this independent lane. Its paint never
            // escapes that lane (and its shadow's reach), even outside Edit or
            // in authored mode.
            clip: true
            z: 2
        }
    }
}
