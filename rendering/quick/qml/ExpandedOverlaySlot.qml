import QtQuick
import "SurfaceContrast.js" as SurfaceContrast

// One full-display overlay (plan 01 §G, M3b): its placement in the expanded card's safe area, its event-driven
// visibility and its optional themed card. The content (the preset toast's line, Now Playing's artwork and text) is
// the caller's, as children; the caller sets naturalWidth/naturalHeight from it and swaps it on swapContent().
//
// Visibility is one-shot from an event: reveal() runs one finite animation (fade in, hold, fade out; Always Show
// holds at full) and a newer event restarts it from where it is (latest wins). An overlay already showing swaps its
// content by fading the content out, swapping while it is invisible and fading it back in (the overlay and its card
// stay up: nothing pops). conceal() fades it out. No Timer, no polling, nothing per frame at rest: once the fade ends
// the item is invisible and nothing runs.
//
// Fullscreen Edit (M3c): while the stage is editing, a revealed overlay holds (as if Always Show) so it can be grabbed,
// its size and stacking follow at once (no easing that would lag the Edit frame), the OSD does not push it aside, and
// every geometry change is reported to the stage (Python re-reads the Edit frames from it). endEdit() returns it to
// its authored visibility with a fade.
Item {
    id: slot

    // The overlay stage (ExpandedVisualizerOverlays.qml): safe area, reserves, chrome, OSD test.
    property Item stage: null
    // This overlay's options: corner, alwaysShow, card, offsetX, offsetY, scale, textWidth, textHeight (Settings'
    // canonical values).
    property var options: ({})
    property string defaultCorner: "top_left"
    property int fadeInMs: 800
    property int holdMs: 3000
    property int fadeOutMs: 1400
    property int swapOutMs: 450
    property int swapInMs: 600
    property real naturalWidth: 0
    property real naturalHeight: 0
    default property alias content: body.data
    signal swapContent()

    readonly property var corners: ["top_left", "top_right", "bottom_left", "bottom_right"]
    // Its corner and its offset, as it stands and is placed by. While it shows, new ones wait until it has faded out
    // (``followPlacement``); in Fullscreen Edit and out of sight they count at once.
    property var placement: ({})
    readonly property string corner: String(placement.corner || defaultCorner)
    readonly property real offsetX: Number(placement.offsetX || 0.0)
    readonly property real offsetY: Number(placement.offsetY || 0.0)
    readonly property bool alwaysShow: options.alwaysShow === true
    readonly property bool editing: stage ? stage.editing === true : false
    // The pointer is on the overlay as it stands. The handler is passive; as the slot's own it leaves its controls
    // their hover, and it keeps the hover from the places of faded overlays beneath (HoverRegion of the stage).
    readonly property alias pointerOn: ground.hovered
    HoverHandler {
        id: ground
        objectName: "expandedOverlayGround"
        blocking: false
    }
    // The pointer rests where the overlay is placed (Show On Hover; the stage's regions set it through
    // hoverEnter/hoverExit).
    property bool hoverHeld: false
    // Holds at full once revealed: Always Show, Fullscreen Edit, or the pointer resting on it.
    readonly property bool holding: alwaysShow || editing || hoverHeld
    readonly property bool cardOn: options.card === true
    // Now Playing may choose honest Normal transparency independently of the fullscreen
    // Visualizer card; Preset Name and other users keep the inherited material.
    property string cardSurfaceMode: "inherit"
    property real cardShadowBlur: stage ? stage.cardShadowBlur : 0.0
    property real cardFillOpacityAdjust: 0.0
    readonly property color adjustedCardColor: stage ? Qt.rgba(
        stage.cardColor.r, stage.cardColor.g, stage.cardColor.b,
        SurfaceContrast.adjustedDensity(stage.cardColor.a, cardFillOpacityAdjust)) : "transparent"
    // An overlay with a Border option can go without it; its corners stay round.
    readonly property real edgeWidth: stage && options.border !== false ? stage.cardBorderWidth : 0.0
    readonly property real unit: {
        const value = Number(options.scale)
        return isFinite(value) && value > 0 ? Math.max(0.5, Math.min(3.0, value)) : 1.0
    }
    readonly property bool rightSide: corner === "top_right" || corner === "bottom_right"
    readonly property bool bottomSide: corner === "bottom_left" || corner === "bottom_right"
    readonly property real fontSize: stage ? stage.fontSize * unit : 30.0
    // Text on the overlay's own card reads like a widget card's (the theme's card text); on the bare Visualizer it is
    // white (operator, 8 Nov).
    readonly property color textColor: cardOn && stage ? stage.cardTextColor : "#ffffffff"
    property real contentPadding: Math.round(fontSize * 0.5)
    readonly property real padding: cardOn && stage ? contentPadding + edgeWidth : 0.0
    // The widest an overlay grows: under half the safe area, so a left and a right overlay never meet and a left one
    // never reaches the right-hand controls.
    readonly property real maxContentWidth: stage ? Math.max(48.0, stage.safeWidth * 0.45 - 2.0 * padding) : 48.0

    // The parent's box extents in ems of this overlay's font (zero = natural size), set by its Fullscreen Edit side
    // handles: the preset toast's text box; Now Playing's block (its caller reads them: its height, and its width beyond
    // the natural artwork column; plan 1C.3). The box may use the safe area.
    readonly property real setTextWidth: {
        const value = Number(options.textWidth)
        return isFinite(value) && value > 0 ? value * fontSize : 0.0
    }
    readonly property real setTextHeight: {
        const value = Number(options.textHeight)
        return isFinite(value) && value > 0 ? value * fontSize : 0.0
    }
    readonly property real maxBoxWidth: stage ? Math.max(1.0, stage.safeWidth - 2.0 * padding) : 1.0
    readonly property real maxBoxHeight: stage ? Math.max(1.0, stage.safeHeight - 2.0 * padding) : 1.0
    // The narrowest a set text width draws (a word's start and its ellipsis).
    readonly property real minimumTextWidth: Math.round(fontSize * 2.5)

    // ---------------------------------------------------------------------------------------------- placement
    // The frame follows the content's size; on a visible card it eases to a new size behind a content swap.
    readonly property real fullWidth: naturalWidth + 2.0 * padding
    readonly property real fullHeight: naturalHeight + 2.0 * padding
    // ``frameHeld``: its content is new, and it keeps the size it had until who must leave its way has faded out.
    property bool frameHeld: false
    property real heldWidth: 0.0
    property real heldHeight: 0.0
    property real frameWidth: frameHeld ? heldWidth : fullWidth
    property real frameHeight: frameHeld ? heldHeight : fullHeight
    Behavior on frameWidth { enabled: slot.cardOn && slot.presence > 0.0 && !slot.editing
        NumberAnimation { duration: slot.resizeMs; easing.type: Easing.InOutSine } }
    Behavior on frameHeight { enabled: slot.cardOn && slot.presence > 0.0 && !slot.editing
        NumberAnimation { duration: slot.resizeMs; easing.type: Easing.InOutSine } }
    property int resizeMs: 380
    width: frameWidth
    height: frameHeight
    // The room it is placed by: the size it is going to have, and with ``keepsRoom`` the greatest height it had since it
    // came: a long name, drawn smaller, is lower than a short one, and that alone does not send it to and fro.
    property bool keepsRoom: false
    property real keptHeight: 0.0
    readonly property real roomWidth: fullWidth
    readonly property real roomHeight: Math.max(fullHeight, keptHeight)
    function forgetRoom() { keptHeight = 0.0 }

    // Its place in its corner (the stage's stackPlace), as distances from the corner: ``x`` from its side (0 = the
    // corner's column, more = the column beside it; -1 = there is no room for it), ``y`` from its edge.
    readonly property point place: stage ? stage.stackPlace(slot) : Qt.point(0.0, 0.0)
    // The place it had when it last faded out: Show On Hover finds it and brings it back there. An event that makes
    // it appear, a change of the options and Fullscreen Edit forget it (the stage).
    property point keptPlace: Qt.point(0.0, 0.0)
    property bool keptOffset: true
    function forgetPlace() {
        keptPlace = Qt.point(0.0, 0.0)
        keptOffset = true
    }
    // Its offset leads from that place to a free one. Where it leads onto another overlay, it stands without it.
    readonly property bool offsetFits: stage ? stage.offsetFits(slot) : true
    // Where it stands on the way there. Within its column, and beside a column that grows wider or narrower, it glides.
    // From one to the other, and wherever the straight way meets another overlay, it fades out, they glide, and it
    // fades in where it now belongs. Without room it stays away until there is some (not in Fullscreen Edit, where it
    // stays to be grabbed).
    property real stackShift: 0.0
    property real stackAside: 0.0
    property bool offsetStands: true
    property real placeYield: 1.0
    property bool hasRoom: true
    property bool leaving: false
    // Its corner or its offset was changed while it shows: it fades out where it stands, then goes there unseen, and
    // comes back once the others have made room.
    property bool moving: false
    // It is gone and has its new place: the others wait until whoever must leave their way has faded out too.
    property bool waysHeld: false
    property int stackGlideMs: 650
    // How long it takes to its place. With the same ones around it only a size changed, and it glides as that card
    // eases.
    readonly property int fadeOutOfWayMs: Math.round(stackGlideMs * 0.3)
    property int glideMs: stackGlideMs
    function wayMs() { return stage.neighbourhood() === stage.neighbours ? resizeMs : stackGlideMs }
    onPlaceChanged: takeStand()
    onOffsetFitsChanged: takeStand()
    onEditingChanged: takeStand()
    // A drag counts its offset from its place again.
    onOffsetXChanged: if (editing) offsetStands = true
    onOffsetYChanged: if (editing) offsetStands = true
    onOptionsChanged: followPlacement()
    // The placement the options ask for; null where it has that one.
    function newPlacement() {
        const number = value => isFinite(Number(value)) ? Number(value) : 0.0
        const set = { corner: corners.indexOf(String(options.corner)) >= 0 ? String(options.corner) : defaultCorner,
                      offsetX: number(options.offsetX), offsetY: number(options.offsetY) }
        return set.corner === corner && set.offsetX === offsetX && set.offsetY === offsetY ? null : set
    }
    function followPlacement() {
        if (presence <= 0.0 || editing) {
            _adoptPlacement()
        } else if (newPlacement()) {
            moving = leaving = true
            changeBack.stop()
            changeColumn.restart()
        } else if (moving && placeYield > 0.0) {        // changed back before it was gone
            moving = false
            takeStand()
        }
    }
    function _adoptPlacement() {
        const set = newPlacement()
        if (set)
            placement = set
    }
    function _makeWay() {
        if (!moving)
            return
        waysHeld = true
        forgetPlace()
        _adoptPlacement()
        stage.giveWay()
    }
    function _releaseWays() {
        if (!waysHeld)
            return
        waysHeld = false
        stage.takeStands()
    }
    // ``leaversOnly``: who must fade out begins to; the others wait for that (the stage's giveWay).
    function takeStand(leaversOnly) {
        if (presence > 0.0 && !editing) {
            if (moving) {
                if (placeYield <= 0.0)
                    _standThere()
                return
            }
            if (stage.held && leaversOnly !== true)
                return
            const aside = Math.max(0.0, place.x), glideFor = wayMs()
            const moves = stackShift !== place.y || stackAside !== aside
            if ((aside > 0.0) !== (stackAside > 0.0) || (place.x >= 0.0) !== hasRoom || offsetFits !== offsetStands
                    || (moves && stage.wayMeets(slot))) {
                if (!leaving) {
                    leaving = true
                    changeBack.stop()
                    changeColumn.restart()
                }
                return
            }
            if (leaversOnly === true)
                return
            if (glide.running ? glide.to !== place.y : stackShift !== place.y) {
                glideMs = glideFor
                glide.to = place.y
                glide.restart()
            }
            if (glideAside.running ? glideAside.to !== aside : stackAside !== aside) {
                glideMs = glideFor
                glideAside.to = aside
                glideAside.restart()
            }
            if (leaving) {              // it belongs where it still is after all
                leaving = false
                changeColumn.stop()
                _comeBack()
            }
            return
        }
        changeColumn.stop()
        changeBack.stop()
        leaving = moving = false
        _adoptPlacement()
        _standThere()
        _releaseWays()
        if (presence > 0.0)
            _comeBack()
        else
            placeYield = hasRoom ? 1.0 : 0.0
    }
    function _comeBack() {
        if (placeYield !== changeBack.to)
            changeBack.restart()
    }
    function _standThere() {
        glide.stop()
        glideAside.stop()
        stackAside = Math.max(0.0, place.x)
        stackShift = place.y
        hasRoom = editing || place.x >= 0.0
        if (!editing)
            offsetStands = offsetFits
    }
    readonly property bool gliding: glide.running || glideAside.running
    NumberAnimation {
        id: glide
        target: slot
        property: "stackShift"
        duration: slot.glideMs
        easing.type: Easing.InOutSine
    }
    NumberAnimation {
        id: glideAside
        target: slot
        property: "stackAside"
        duration: slot.glideMs
        easing.type: Easing.InOutSine
    }
    SequentialAnimation {
        id: changeColumn
        NumberAnimation { target: slot; property: "placeYield"; to: 0.0; duration: slot.fadeOutOfWayMs
            easing.type: Easing.InOutSine }
        ScriptAction { script: slot._makeWay() }
        PauseAnimation { duration: slot.moving ? slot.fadeOutOfWayMs : 0 }
        ScriptAction { script: slot._releaseWays() }
        PauseAnimation { duration: slot.stackGlideMs - slot.fadeOutOfWayMs }
        ScriptAction { script: { slot.leaving = slot.moving = false; slot._standThere(); slot._comeBack() } }
    }
    NumberAnimation {
        id: changeBack
        target: slot
        property: "placeYield"
        to: slot.hasRoom ? 1.0 : 0.0
        duration: slot.stackGlideMs
        easing.type: Easing.InOutSine
    }

    // Right-hand corners anchor clear of the card's controls (the collapse glyph and 3D hints above, Reset Camera,
    // the preset steps and their tips below). The anchor is the corner's; the offset (Fullscreen Edit) moves the
    // overlay from it within the safe area.
    readonly property real cornerTop: stage ? (rightSide ? Math.max(stage.safeInset, stage.topRightReserve)
                                                         : stage.safeInset) : 0.0
    readonly property real cornerBottom: stage ? (rightSide ? Math.max(stage.safeInset, stage.bottomRightReserve)
                                                            : stage.safeInset) : 0.0
    readonly property real anchoredX: stage ? anchorX(stackAside, width) : 0.0
    readonly property real anchoredY: stage ? anchorY(stackShift, height) : 0.0
    function anchorX(aside, wide) {
        return rightSide ? stage.width - stage.safeInset - wide - aside : stage.safeInset + aside
    }
    function anchorY(shift, high) {
        return bottomSide ? stage.height - cornerBottom - high - shift : cornerTop + shift
    }
    function clamp(value, low, high) { return Math.max(low, Math.min(Math.max(low, high), value)) }
    // An overlay whose lines must end on whole pixels gives the display's pixels to one of ours (0: placed freely).
    property real pixelGrid: 0.0
    function onGrid(value) { return pixelGrid > 0.0 ? Math.round(value * pixelGrid) / pixelGrid : value }
    x: stage ? onGrid(insideX(anchoredX + (offsetStands ? offsetX * stage.safeWidth : 0.0), width)) : 0.0
    function insideX(left, wide) { return clamp(left, stage.safeInset, stage.width - stage.safeInset - wide) }
    // Wherever an overlay reaches into the column of the card's right-hand controls (from any corner), it keeps
    // clear of them vertically: no overlay ever sits under the collapse glyph, Reset Camera or the preset steps.
    readonly property bool reachesControls: stage ? x + width > stage.rightControlsLeft : false
    function topBound(right) {
        return right > stage.rightControlsLeft ? Math.max(stage.safeInset, stage.topRightReserve) : stage.safeInset
    }
    function bottomBound(right) {
        return right > stage.rightControlsLeft ? Math.max(stage.safeInset, stage.bottomRightReserve) : stage.safeInset
    }
    y: stage ? onGrid(insideY(anchoredY + (offsetStands ? offsetY * stage.safeHeight : 0.0), x + width, height)) : 0.0
    function insideY(top, right, high) {
        return clamp(top, topBound(right), stage.height - bottomBound(right) - high)
    }
    // For the stage's stacking: the room it takes at a place, ``moved`` with its offset, and whether that place lies
    // beyond the safe area's far end.
    function rectAt(place, moved) { return rectOf(place.x, place.y, roomWidth, roomHeight, moved) }
    function rectOf(aside, shift, wide, high, moved) {
        const left = insideX(anchorX(aside, wide) + (moved ? offsetX * stage.safeWidth : 0.0), wide)
        return Qt.rect(left, insideY(anchorY(shift, high) + (moved ? offsetY * stage.safeHeight : 0.0), left + wide,
                                     high), wide, high)
    }
    // Where it is ``ms`` from now on its straight way to ``place``, its card easing to its new size meanwhile.
    function rectOnWay(place, ms) {
        const part = (from, to, long) => from + (to - from) * (0.5 - 0.5 * Math.cos(Math.PI * Math.min(1.0, ms / long)))
        const along = wayMs(), eases = cardOn ? resizeMs : 1
        return rectOf(part(stackAside, Math.max(0.0, place.x), along), part(stackShift, place.y, along),
                      part(frameWidth, fullWidth, eases), part(frameHeight, fullHeight, eases), offsetStands)
    }
    // There is something of it to see.
    readonly property bool inSight: presence > 0.001 && hasRoom && (cardOn || contentOpacity > 0.001)
    function overflowsAt(place) {
        const wide = roomWidth, high = roomHeight
        const right = insideX(anchorX(place.x, wide) + offsetX * stage.safeWidth, wide) + wide
        const top = anchorY(place.y, high) + offsetY * stage.safeHeight
        return bottomSide ? top < topBound(right) - 1.0 : top + high > stage.height - bottomBound(right) + 1.0
    }
    // How far from its corner's side and edge ``rect`` reaches; and how far the corner itself stands off the safe
    // area's edge and side for the card's controls, which one beside them need not.
    function asideOf(rect) {
        return rightSide ? stage.width - stage.safeInset - rect.x : rect.x + rect.width - stage.safeInset
    }
    function shiftOf(rect) {
        return bottomSide ? stage.height - cornerBottom - rect.y : rect.y + rect.height - cornerTop
    }
    readonly property real edgeShift: stage ? stage.safeInset - (bottomSide ? cornerBottom : cornerTop) : 0.0
    readonly property real controlsAside: stage && rightSide
        ? Math.max(0.0, stage.width - stage.safeInset - stage.rightControlsLeft) : 0.0
    onXChanged: if (editing) stage.noteEditGeometry()
    onYChanged: if (editing) stage.noteEditGeometry()
    onWidthChanged: if (editing) stage.noteEditGeometry()
    onHeightChanged: if (editing) stage.noteEditGeometry()

    // --------------------------------------------------------------------------------------------- visibility
    property real presence: 0.0
    property real contentOpacity: 1.0
    // An actual track/preset event crossfades content; a replay/hover must never swap unchanged artwork.
    property bool swapOnCycle: true
    // Holds this overlay's place in its corner from its reveal until its fade-out ends.
    property bool shown: false
    // Appearance order (a newer overlay sits nearer the corner's edge); set when an event makes it appear, not on a
    // content swap. Show On Hover fits it in between those that stand (the stage's takePlace).
    property int order: 0
    // The OSD keeps priority: an overlay under a showing OSD steps aside (fades) until it hides (not in Fullscreen
    // Edit, where it stays to be grabbed).
    readonly property bool osdBlocked: stage && !editing ? stage.osdCovers(slot) : false
    property real osdYield: osdBlocked ? 0.0 : 1.0
    Behavior on osdYield { NumberAnimation { duration: 350; easing.type: Easing.InOutSine } }
    opacity: presence * osdYield * placeYield
    visible: opacity > 0.0
    // Its controls take input only while it is plainly there.
    readonly property bool interactive: presence > 0.6 && osdYield > 0.6 && placeYield > 0.6 && !!stage
        && stage.inputAdmitted

    function _stopCycle() {
        editPresenceFade.stop()
        editContentFade.stop()
        cycle.stop()
        wayOut.stop()
        stay.stop()
        _releaseFrame()
    }

    function reveal() {
        _stopCycle()
        hideAnimation.stop()
        swapOnCycle = true
        swapOut.to = 0.0
        // Read the stage, not the derived binding: an edit edge reveals from the stage's own handler, possibly before
        // this slot's ``editing`` binding has re-evaluated.
        const holding = alwaysShow || hoverHeld || (!!stage && stage.editing === true)
        const showing = presence > 0.001
        if (!showing) {
            order = stage ? stage.nextRevealOrder(slot) : order + 1
        }
        shown = true
        swapOut.duration = showing ? Math.round(swapOutMs * contentOpacity) : 0
        fadeIn.duration = Math.round(fadeInMs * (1.0 - Math.min(1.0, presence)))
        contentIn.duration = showing ? swapInMs : 0
        hold.duration = holding ? 0 : holdMs
        fadeOut.to = holding ? 1.0 : 0.0
        fadeOut.duration = holding ? 0 : fadeOutMs
        cycle.start()
    }

    // Fullscreen Edit is a visibility hold, NOT a new track or preset event.  Re-running reveal()
    // would fade the already-visible artwork to zero through swapOut and then fade it back in.
    // Keep its latched content and current opacity when it is already showing; complete a partial fade
    // without resetting it. A hidden or stale overlay still uses the normal reveal to latch its content.
    function holdForEdit(needsContentSwap) {
        if (presence <= 0.001 || !shown || needsContentSwap) {
            reveal()
            return
        }
        _stopCycle()
        hideAnimation.stop()
        shown = true
        if (presence < 1.0) {
            editPresenceFade.duration = Math.max(1, Math.round(fadeInMs * (1.0 - presence)))
            editPresenceFade.start()
        }
        if (contentOpacity < 1.0) {
            editContentFade.duration = Math.max(1, Math.round(swapInMs * (1.0 - contentOpacity)))
            editContentFade.start()
        }
    }

    // Playback resumed: show again like an event, without swapping the (unchanged) content. An overlay already up
    // keeps showing: Always Show is untouched, a showing one just holds its window again from now.
    function resume() {
        if (holding && presence > 0.001)
            return
        _showAgain()
    }

    // Show Again from where it is, without swapping the content: the reveal's own one finite cycle (fade in, hold,
    // fade out), holding at full instead while something holds it (Always Show, Edit, the pointer resting on it).
    // ``keepPlace``: in a shared corner it comes back at its old place, beside what stands, instead of at the edge.
    function _showAgain(keepPlace) {
        _stopCycle()
        hideAnimation.stop()
        const showing = presence > 0.001
        if (!showing) {
            if (keepPlace !== true || !stage)
                order = stage ? stage.nextRevealOrder(slot) : order + 1
            else if (!shown)
                stage.takePlace(slot)
            contentOpacity = 1.0
        }
        shown = true
        swapOnCycle = false
        swapOut.to = contentOpacity  // keep the existing latched art/text; no zero-opacity transition
        const holdsNow = alwaysShow || hoverHeld || (!!stage && stage.editing === true)
        swapOut.duration = 0
        fadeIn.duration = Math.round(fadeInMs * (1.0 - Math.min(1.0, presence)))
        contentIn.duration = showing ? Math.round(swapInMs * (1.0 - contentOpacity)) : 0
        hold.duration = holdsNow ? 0 : holdMs
        fadeOut.to = holdsNow ? 1.0 : 0.0
        fadeOut.duration = holdsNow ? 0 : fadeOutMs
        cycle.start()
    }

    // Show On Hover (operator, 8 Nov and 27 Dec): the pointer arrived where the overlay is placed (the stage's
    // HoverHandler edge; never while editing). It fades back in from wherever it is, in its place, and holds while the
    // pointer rests. Always Show is untouched.
    function hoverEnter() {
        if (hoverHeld)
            return
        hoverHeld = true
        if (alwaysShow)
            return
        _showAgain(true)
    }

    // The pointer left: from where it is, the reveal's own rest of the fade-in, hold and fade-out (the same window as
    // after a track change).
    // ``hasContent`` false (the track went): conceal() already fades it; nothing else runs.
    function hoverExit(hasContent) {
        if (!hoverHeld)
            return
        hoverHeld = false
        if (alwaysShow || !hasContent || !shown || (!!stage && stage.editing === true))
            return
        _showAgain(true)
    }

    // Always Show turned on or off while it is here: it comes to stand, or fades. A content swap under way ends first.
    property bool hasContent: false
    onAlwaysShowChanged: {
        if (!stage || !stage.entered || !hasContent || editing)
            return
        if (contentOpacity < 1.0 || (alwaysShow && presence <= 0.001))
            reveal()
        else if (alwaysShow)
            _showAgain()
        else if (!hoverHeld)
            conceal()
    }

    // Fullscreen Edit ended: back to the authored visibility. Always Show (with content) stays; anything else fades,
    // unless the pointer rests on it: then the stage's region holds it again in the same step.
    function endEdit(hasContent) {
        if (alwaysShow && hasContent)
            return
        conceal()
    }

    function conceal() {
        _stopCycle()
        if (presence <= 0.0) {
            shown = false
            return
        }
        hideAnimation.duration = Math.max(1, Math.round(fadeOutMs * presence))
        hideAnimation.start()
    }

    // The faded-out content is swapped for the new one. Where that has another size, whoever must leave the way first
    // fades out; then the card eases to its size, the others glide along, and the content fades in.
    function _swap() {
        if (presence <= 0.001) {
            contentOpacity = 1.0      // an appearing overlay fades in whole; only a showing one fades its content
            forgetRoom()
            swapContent()
            return false
        }
        if (keepsRoom)
            keptHeight = roomHeight
        heldWidth = frameWidth
        heldHeight = frameHeight
        frameHeld = true
        swapContent()
        return stage.giveWay()
    }
    function _swapped() {
        if (swapOnCycle && _swap())
            wayOut.start()
        else
            _goOn()
    }
    function _goOn() {
        const showing = presence > 0.001
        _releaseFrame()
        // A hidden overlay that comes where a showing one stands waits while that one makes room.
        settle.duration = showing ? (swapOnCycle && (cardOn || stage.anyGlides()) ? resizeMs : 0)
                                  : (stage.peerInTheWay(slot) ? stackGlideMs : 0)
        stay.start()
    }
    function _releaseFrame() {
        if (!frameHeld)
            return
        frameHeld = false
        stage.takeStands()
    }

    function _settled() {
        if (presence > 0.0 || !shown)
            return
        keptPlace = Qt.point(stackAside, stackShift)
        keptOffset = offsetStands
        shown = false
        takeStand()
    }

    NumberAnimation {
        id: editPresenceFade
        target: slot
        property: "presence"
        to: 1.0
        easing.type: Easing.InOutSine
    }
    NumberAnimation {
        id: editContentFade
        target: slot
        property: "contentOpacity"
        to: 1.0
        easing.type: Easing.InOutSine
    }

    SequentialAnimation {
        id: cycle
        NumberAnimation { id: swapOut; target: slot; property: "contentOpacity"; to: 0.0
            easing.type: Easing.InOutSine }
        ScriptAction { script: slot._swapped() }
    }
    PauseAnimation {
        id: wayOut
        duration: slot.fadeOutOfWayMs
        onFinished: slot._goOn()
    }
    SequentialAnimation {
        id: stay
        PauseAnimation { id: settle }
        ParallelAnimation {
            NumberAnimation { id: fadeIn; target: slot; property: "presence"; to: 1.0
                easing.type: Easing.InOutSine }
            NumberAnimation { id: contentIn; target: slot; property: "contentOpacity"; to: 1.0
                easing.type: Easing.InOutSine }
        }
        PauseAnimation { id: hold }
        NumberAnimation { id: fadeOut; target: slot; property: "presence"; easing.type: Easing.InOutSine }
        ScriptAction { script: slot._settled() }
    }

    NumberAnimation {
        id: hideAnimation
        target: slot
        property: "presence"
        to: 0.0
        easing.type: Easing.InOutSine
        onFinished: slot._settled()
    }

    // ------------------------------------------------------------------------------------------- the card
    // Optional (Card, default off): the widget cards' own card (OverlayCard: the themed border colour, the shared
    // border width, the card radius and the active Widget Theme's surface material), wrapping the whole overlay.
    Loader {
        id: cardLoader
        objectName: "expandedOverlayCard"
        anchors.fill: parent
        active: slot.cardOn && !!slot.stage
        z: 0
        sourceComponent: OverlayCard {
            shellEnabled: true
            padding: 0.0
            backgroundColor: slot.adjustedCardColor
            borderColor: slot.stage.borderColor
            borderWidth: slot.edgeWidth
            cornerRadius: slot.stage.cornerRadius
            surfaceMaterial: slot.cardSurfaceMode === "inherit" ? slot.stage.surfaceMaterial : slot.cardSurfaceMode
            surfaceBackdrop: slot.cardSurfaceMode === "normal" ? null : slot.stage.surfaceBackdrop
            surfaceTextColor: slot.textColor
            shadowEnabled: slot.stage.cardShadowEnabled
            shadowColor: slot.stage.cardShadowColor
            shadowBlur: slot.cardShadowBlur
            shadowOffsetX: slot.stage.cardShadowOffsetX
            shadowOffsetY: slot.stage.cardShadowOffsetY
        }
    }

    Item {
        id: body
        objectName: "expandedOverlayContent"
        // Anchored to the corner's sides, so a card easing to a new size never moves the content.
        x: slot.rightSide ? slot.width - slot.padding - slot.naturalWidth : slot.padding
        y: slot.bottomSide ? slot.height - slot.padding - slot.naturalHeight : slot.padding
        width: slot.naturalWidth
        height: slot.naturalHeight
        opacity: slot.contentOpacity
        z: 1
        // ShadowedText looks up its card's material here: on a material card the card's legibility panel carries the
        // contrast and the text drops its soft halo, as on every widget card.
        readonly property bool surfaceMaterialActive: cardLoader.item ? cardLoader.item.surfaceMaterialActive : false
    }
}
