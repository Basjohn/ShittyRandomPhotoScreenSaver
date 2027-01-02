import QtQuick
import QtQuick.Effects

Item {
    id: displayScene
    objectName: "displaySceneRoot"
    property string runtimeRole: "display-scene"
    property int screenIndex: -1
    property var runtimeGeneration: null
    property bool dimmingEnabled: false
    property real dimmingOpacity: 0.0
    property real pixelShiftX: 0.0
    property real pixelShiftY: 0.0
    // A Visualizer card that is the display (a Fullscreen style whose card meets every display edge, 1D.13): pixel
    // shift could only move it off one edge and bare a strip of the wallpaper on the other, so the card holds its
    // ground (``visualizerPlace`` takes the shift back) and only its full-display overlays keep moving. The card says
    // so itself, before what draws in it takes the record (R-221): whether it is shown already is not asked here.
    readonly property bool visualizerCardIsTheDisplay: visualizerShell !== null && visualizerShell.fillsItsPlace
    readonly property real visualizerHeldShiftX: visualizerCardIsTheDisplay ? pixelShiftPaintTranslation.x : 0.0
    readonly property real visualizerHeldShiftY: visualizerCardIsTheDisplay ? pixelShiftPaintTranslation.y : 0.0
    // The Visualizer's card while this display has one (``VisualizerPresentation.qml``, made and placed by its surface,
    // ``rendering.quick.visualizer.surface``). What this display adds to it is laid on here and in the scene controller.
    property Item visualizerShell: null
    // What this display lays over that card (glyphs, tips, hint, glow, overlays, performance text): one for each card,
    // made and ended with it.
    readonly property Item visualizerControls: visualizerControlsLoader.item
    onVisualizerShellChanged: {
        const shell = visualizerShell
        if (!shell) {
            visualizerControlsLoader.source = ""
            return
        }
        shell.externalCardShadow = true
        // Its quiet dim is PAUSED's, and never adds to it.
        shell.quietDim = Qt.binding(function() { return displayScene.pausedDimOpacity })
        shell.pausedDimOver = Qt.binding(function() {
            return displayScene.settingsPausedOpacity * displayScene.pausedDimOpacity
        })
        // The full-display overlays (M3b) step aside for a showing OSD: its lane is handed over once.
        visualizerControlsLoader.setSource("VisualizerCardControls.qml",
                                           { shell: shell, expandedOverlayOsdHost: systemAudioOSDForegroundHost })
        // The shift a card that is the display holds back goes on to those overlays, which keep moving (burn-in).
        const controls = visualizerControlsLoader.item
        controls.heldPixelShiftX = Qt.binding(function() { return displayScene.visualizerHeldShiftX })
        controls.heldPixelShiftY = Qt.binding(function() { return displayScene.visualizerHeldShiftY })
    }
    Loader { id: visualizerControlsLoader }
    property var contextMenuModel: null
    property bool contextMenuShadowEnabled: true
    property color contextMenuShadowColor: "#c4000000"
    property real contextMenuShadowBlur: 18.0
    property real contextMenuShadowOffsetX: 4.0
    property real contextMenuShadowOffsetY: 4.0
    property real contextMenuShadowExtendLeft: 0.0
    property real contextMenuShadowExtendTop: 0.0
    property real contextMenuShadowExtendRight: 0.0
    property real contextMenuShadowExtendBottom: 0.0
    property color contextMenuSurfaceColor: "#f21b1d24"
    property color contextMenuBorderColor: "#d8f3ff"
    property color contextMenuTextColor: "#f6f8ff"
    property color contextMenuSelectedSurfaceColor: "#4f77b9e8"
    property color contextMenuSeparatorColor: "#59778a"
    property color contextMenuIndicatorBorderColor: "#b9eaff"
    property color contextMenuIndicatorFillColor: "#82cdff"
    property color contextSubmenuSurfaceColor: "#f21b1d24"
    property color contextSubmenuBorderColor: "#d8f3ff"
    property color contextSubmenuTextColor: "#f6f8ff"
    property color contextSubmenuSelectedSurfaceColor: "#4f77b9e8"
    property color contextSubmenuCheckedTextColor: "#b9eaff"
    property color contextSubmenuIndicatorBorderColor: "#b9eaff"
    property color contextSubmenuIndicatorFillColor: "#82cdff"
    property real contextMenuDisabledOpacity: 0.45
    property real contextSubmenuDisabledOpacity: 0.45
    // Card surface materials: the Context Menu's material (Widget Theme baseline) and
    // the display's shared backdrop, bound by the scene controller only while some
    // surface is not Normal. The backdrop item itself is parented here by Python at z 2.
    property string contextMenuSurfaceMaterial: "normal"
    property real contextMenuSurfaceOpacityAdjust: 0.0
    property bool contextMenuGuard: true
    property color contextMenuNormalSurfaceColor: contextMenuSurfaceColor
    property color contextSubmenuNormalSurfaceColor: contextSubmenuSurfaceColor
    property var contextMenuSurfaceBackdrop: null
    property var layoutSlotPreviewModel: null
    property string pictureNotice: ""               // what is said while no wallpaper is there (engine/picture_notice.py)
    property bool perfHudEnabled: false
    property string perfHudText: ""

    // Expanded Visualizer (plan 01 M3, §F): one display-local transient visual policy over the ordinary widget
    // lanes (their cards and their card shadows) while this display's Visualizer is display-wide. Python sets it at
    // the takeover's event edges only (the coordinator, through the scene controller); QML owns only the fade. It
    // multiplies (as an ancestor's opacity) with every family fade and the startup gate and never writes them, so a
    // root created while covered joins already covered. The Visualizer card, its shadow and the OSD foreground lane
    // are outside it. Fully covered, the lanes are invisible (no paint, no hit, no hover); input stops at the cover
    // edge (enabled), not at the end of the fade. Nothing here runs at rest: the Behavior animates only on a change.
    property bool ordinaryWidgetsCovered: false
    // 0 snaps (a restore before reveal, Edit's immediate collapse); otherwise the Visualizer's own fade half.
    property int ordinaryWidgetsCoverFadeMs: 0
    property real ordinaryWidgetsCoverOpacity: ordinaryWidgetsCovered ? 0.0 : 1.0
    Behavior on ordinaryWidgetsCoverOpacity {
        enabled: displayScene.ordinaryWidgetsCoverFadeMs > 0
        NumberAnimation {
            duration: displayScene.ordinaryWidgetsCoverFadeMs
            easing.type: Easing.InOutSine
        }
    }

    // An open Settings session (operator, 6 Dec): the whole display dims behind a bold centred PAUSED. Written only by
    // QuickSceneController.set_settings_paused_opacity, frame by frame from the display manager's coordinated fades
    // (the start-up reveal's coordinator: a hold, then one eased scalar). Never animated here (no QML animation, no
    // render-thread animator: R-110); nothing is drawn at rest.
    property real settingsPausedOpacity: 0.0
    // The PAUSED indicator's look (13.6, rendering/quick/paused_look.py), written only by
    // QuickSceneController.set_paused_look from the store (Accessibility, PAUSE) and the active Widget Theme.
    property color pausedTextColor: "white"
    property real pausedTextOpacity: 0.8
    property string pausedFontFamily: "Jost"
    property int pausedFontSize: 76              // device pixels at 1080 high, scaled with the display's height
    property bool pausedBorderEnabled: true
    property bool pausedBorderScale: true
    property int pausedBorderFixedPx: 6          // device pixels, used when the scaling is off
    property color pausedBorderColor: "white"
    property real pausedBorderOpacity: 0.8
    property real pausedBorderRadiusPercent: 25  // of the label box's shorter side
    property real pausedDimOpacity: 0.45        // the Paused Dim (Accessibility, Pause)
    // The pause glow (decision 13): its strength from the look (0 when off) and its pulse 0..1, written frame by frame
    // by the display manager's pulse (QuickSceneController.set_paused_glow_factor) after the dim's fade in and before
    // its fade out. Nothing animates here; at rest the factor is 0 and the effects are not visible.
    property real pausedGlowStrength: 0.5
    property real pausedGlowFactor: 0.0
    // PAUSED Float (decision 15): the switch, speed and Motion Trail come with the look (set_paused_look), the power
    // from QuickRuntime.set_display_power. The one native tick (pausedFloatAnimation) runs only while Float is on (or
    // gliding home after it) and PAUSED shows, paused while the window is hidden or the displays are off. It works on
    // every Nth frame only (about 30 a second, evenly spaced: Float's own rate) and writes a position only once PAUSED
    // has travelled a quarter of a grid step. Off, PAUSED stays centred.
    property bool pausedFloatEnabled: false
    property int pausedFloatSpeed: 3
    property int pausedFloatTrail: 3
    property bool pausedFloatPowerOn: true
    readonly property bool pausedFloatWindowVisible: Window.window ? Window.window.visible : false
    property bool pausedFloatActive: false       // from the first tick until the pause ends or PAUSED is home
    property var pausedFloatState: null          // the step's own state; nothing binds to it
    // Float measures in a grid of one 1080p pixel (pausedFloatGrid): the room and the step's positions are in grid
    // steps (fractional: PAUSED is drawn between pixels), so a display draws the same frames a second whatever its
    // resolution. Written only on a move: the device-pixel position in the free room, the room (grid steps) and the
    // phases the trail reads.
    readonly property int pausedFloatGridPx: pausedFloatGrid(pausedIndicator.deviceHeight)
    property real pausedFloatXPx: 0.0
    property real pausedFloatYPx: 0.0
    property real pausedFloatRoomX: 0.0
    property real pausedFloatRoomY: 0.0
    property real pausedFloatPhaseX: 0.0
    property real pausedFloatPhaseY: 0.0
    property real pausedFloatTrailLevel: 0.0     // the drawn Motion Trail count, eased; written only while it eases
    // PAUSED's burn-in move (decision 16 of the pause doc): its spot (0 the centre, 1-4 the quadrant centres) and its
    // own opacity during a move's dip, both written by the display manager's move; the dim keeps the overlay's.
    property int pausedSpot: 0
    property real pausedIndicatorOpacity: 1.0
    // Clicking PAUSED resumes: the manager says whether a click would
    // resume (a user or AUTO-PAUSE reason holds, Settings' does not), the input state whether clicks reach the scene
    // at all (interaction mode or Ctrl, the widgets' own gate). Both are written on their edges; nothing per frame.
    property bool pausedResumable: false
    property bool pausedInputAdmitted: false
    property bool pausedShielded: false              // the saver is paused: nothing passes through PAUSED
    readonly property bool pausedShieldUp: pausedShielded && pausedInputAdmitted
    readonly property bool pausedClickResumes: pausedResumable && pausedInputAdmitted
    signal pausedResumeClicked()
    property bool inputTaken: false                  // the press or wheel about to arrive is spent (takenInputShield)
    // The overlay control glyphs (Pause_Controls_and_Hidden_Work decisions 6, 7, 11; rendering/quick/overlay_controls):
    // the product's set, each glyph's tooltip and the role's colour and resting opacity, written by the display manager
    // with the PAUSED look. Nothing per frame.
    property var overlayControlIds: []
    property var overlayControlTips: ({})
    property color overlayControlColor: "white"
    property real overlayControlOpacity: 0.6
    // Held back while the Settings session's pause holds (its window owns the session); Edit holds them back itself.
    property bool overlayControlsHeld: false
    signal overlayControlClicked(string controlId)

    // A spot's offset from the centre in logical pixels, on whole device pixels: the centre, then the quadrant centres
    // top left, top right, bottom right and bottom left (axis 0 is x, 1 is y). PAUSED (``box`` long on that axis) stays
    // ``margin`` inside the display: a large one moves only as far as it fits.
    function pausedSpotOffset(spot, axis, size, box, margin, scale) {
        const spots = [[0.0, 0.0], [-0.25, -0.25], [0.25, -0.25], [0.25, 0.25], [-0.25, 0.25]]
        const room = Math.max(0.0, (size - box) / 2 - margin)
        const want = spots[Math.max(0, Math.min(4, spot))][axis] * size
        return Math.round(Math.max(-room, Math.min(room, want)) * scale) / scale
    }

    // One 1080p pixel in device pixels, at least 1: 1 at 1080 and 1440, 2 at 2160.
    function pausedFloatGrid(deviceHeight) {
        return Math.max(1, Math.round(deviceHeight / 1080.0))
    }

    // Float's own rate (decision 15; operator, 14 Dec: "You can limit the fps for it (and only it)"): its tick works
    // on every Nth frame of its own animation, evenly spaced and never more than 30 a second (60 Hz: 2, 144: 5,
    // 165: 6). The rate is the animation's measured one, not the display's: Qt's animation driver can run at another
    // display's rate (the 60 Hz TV ticks at the 165 Hz monitor's). N changes only at 37.5, 67.5, 97.5, 127.5 and
    // 157.5 Hz, away from every common rate, so frame-time jitter never flips it.
    function pausedFloatTickDivisor(tickHz) {
        return Math.max(1, Math.ceil(tickHz / 30.0 - 0.25))
    }

    // Float's motion (decision 15), pure so tests run it in a JS engine: each axis eases edge to edge on its own,
    // x = room * (1 + sin phase) / 2 in grid steps, fractional; it starts at the centre, where PAUSED faded in.
    function pausedFloatOffset(phase, room) {
        return room * (1.0 + Math.sin(phase)) / 2.0
    }

    function pausedFloatStart(roomX, roomY) {
        return { px: 0.0, py: 0.0, x: pausedFloatOffset(0.0, roomX), y: pausedFloatOffset(0.0, roomY), move: false }
    }

    // One working tick of frameS seconds (a stalled frame counts at most 0.1 s). The phases advance with elapsed time
    // at the average speed, speed * 0.3 % of the display's height (in the room's units) a second on each axis, so a
    // speed change alters the pace and never the position. PAUSED moves only once it has travelled minStep on either
    // axis, and then on both together to its exact place: whole-pixel moves on each axis at its own time drew a
    // staircase, the wobble (operator, 14 Dec).
    function pausedFloatStep(state, frameS, speed, roomX, roomY, height, minStep) {
        const dt = Math.max(0.0, Math.min(0.1, frameS))
        const speedPx = Math.max(1, Math.min(10, speed)) * 0.003 * height
        const px = state.px + (roomX > 0 ? Math.PI * speedPx * dt / roomX : 0.0)
        const py = state.py + (roomY > 0 ? Math.PI * speedPx * dt / roomY : 0.0)
        const x = pausedFloatOffset(px, roomX)
        const y = pausedFloatOffset(py, roomY)
        const move = Math.max(Math.abs(x - state.x), Math.abs(y - state.y)) >= minStep - 1e-9
        return { px: px, py: py, x: move ? x : state.x, y: move ? y : state.y, move: move }
    }

    // The trail's spacing in label heights (decision 15; operator, 14 Dec, twice: "packed tighter at higher numbers",
    // "must still be tighter"): 20 % up to 3 copies, then 0.2 * (3 / n)^0.8, so 10 copies sit 7.6 % apart and the
    // trail grows to under 1.3 times its length at 3.
    function pausedFloatTrailSpacing(count) {
        return 0.2 * Math.pow(3.0 / Math.max(3, count), 0.8)
    }

    // A Motion Trail copy, step copies behind PAUSED by spacingPx (room units) of average travel each, as phase: the
    // spacing holds at any speed and the copies bunch where PAUSED slows at an edge; before the start they wait at the
    // centre.
    function pausedFloatTrailOffset(phase, room, step, spacingPx) {
        const lag = room > 0 ? Math.PI * spacingPx / room : 0.0
        return pausedFloatOffset(Math.max(0.0, phase - step * lag), room)
    }

    // Fade, never vanish: the drawn Motion Trail count eases toward its target at 2 copies a second.
    function pausedFloatEaseTrail(level, target, frameS) {
        const change = 2.0 * Math.max(0.0, Math.min(0.1, frameS))
        return level < target ? Math.min(target, level + change) : Math.max(target, level - change)
    }

    // A copy's opacity: fainter further back, faded with the eased count (level), and invisible while it still waits
    // at the start, fading in over the first spacing it follows. Travel is the same on both axes (phase * room / pi).
    function pausedFloatTrailOpacity(step, level, phaseX, roomX, phaseY, roomY, spacingPx) {
        const present = Math.max(0.0, Math.min(1.0, level - step + 1.0))
        const travelPx = roomX > 0 ? phaseX * roomX / Math.PI : phaseY * roomY / Math.PI
        const following = spacingPx > 0.0
                ? Math.max(0.0, Math.min(1.0, (travelPx - step * spacingPx) / spacingPx)) : 1.0
        return 0.55 * Math.max(0.0, 1.0 - step / (level + 1.0)) * present * following
    }

    // Float switched off while PAUSED shows: PAUSED glides from where it is to the centre over 1.5 s (a smoothstep),
    // on the same minStep gate and exactly to the centre at the end; the phases hold, so the copies stay put while they
    // fade. Home once it is at the centre.
    function pausedFloatHomeStep(state, frameS, roomX, roomY, minStep) {
        const dt = Math.max(0.0, Math.min(0.1, frameS))
        const homing = state.homing === true
        const fromX = homing ? state.fromX : state.x
        const fromY = homing ? state.fromY : state.y
        const homeS = (homing ? state.homeS : 0.0) + dt
        const t = Math.min(1.0, homeS / 1.5)
        const ease = t * t * (3.0 - 2.0 * t)
        const homeX = pausedFloatOffset(0.0, roomX)
        const homeY = pausedFloatOffset(0.0, roomY)
        const arrived = t >= 1.0
        const x = arrived ? homeX : fromX + (homeX - fromX) * ease
        const y = arrived ? homeY : fromY + (homeY - fromY) * ease
        const move = arrived ? (x !== state.x || y !== state.y)
                             : Math.max(Math.abs(x - state.x), Math.abs(y - state.y)) >= minStep - 1e-9
        const nextX = move ? x : state.x
        const nextY = move ? y : state.y
        return { px: state.px, py: state.py, x: nextX, y: nextY, move: move,
                 homing: true, fromX: fromX, fromY: fromY, homeS: homeS,
                 home: arrived && nextX === homeX && nextY === homeY }
    }

    // A working tick (pausedFloatAnimation; tests call it directly): advance Float by frameS seconds, or glide PAUSED
    // home once Float is off, and write the position only when it moved (a quarter of a grid step) or the room changed
    // (the label's size or the display), the trail's count only while it eases. Home with no copies left, Float ends (pausedFloatActive false,
    // which stops the tick) or, switched back on meanwhile, floats on from the centre.
    function advancePausedFloat(frameS) {
        if (!settingsPausedOverlay.visible || (!pausedFloatEnabled && !pausedFloatActive))
            return
        const scale = pausedIndicator.devicePixelScale
        const grid = pausedFloatGridPx
        const roomX = Math.max(0, Math.floor((settingsPausedOverlay.width - pausedIndicator.width) * scale / grid))
        const roomY = Math.max(0, Math.floor((settingsPausedOverlay.height - pausedIndicator.height) * scale / grid))
        const fresh = pausedFloatState === null
        const state = fresh ? pausedFloatStart(roomX, roomY) : pausedFloatState
        const minStep = 0.25
        let next
        let reroom = false
        if (!pausedFloatEnabled || state.homing === true) {
            next = pausedFloatHomeStep(state, frameS, roomX, roomY, minStep)
        } else {
            reroom = fresh || roomX !== pausedFloatRoomX || roomY !== pausedFloatRoomY
            next = pausedFloatStep(state, frameS, pausedFloatSpeed, roomX, roomY, pausedIndicator.deviceHeight / grid,
                                   minStep)
            if (reroom) {
                next.x = pausedFloatOffset(next.px, roomX)
                next.y = pausedFloatOffset(next.py, roomY)
            }
        }
        const target = pausedFloatEnabled && next.homing !== true ? pausedFloatTrail : 0
        next.level = pausedFloatEaseTrail(fresh ? 0.0 : state.level, target, frameS)
        if (next.home === true && next.level <= 0.0) {
            if (!pausedFloatEnabled) {
                pausedFloatState = null
                pausedFloatActive = false          // home with no copies: the tick stops
                return
            }
            next = pausedFloatStart(roomX, roomY)  // switched back on during the glide: float on from the centre
            next.level = 0.0
            reroom = true
        }
        pausedFloatState = next
        if (next.level !== pausedFloatTrailLevel)
            pausedFloatTrailLevel = next.level
        if (!next.move && !reroom)
            return
        pausedFloatRoomX = roomX
        pausedFloatRoomY = roomY
        pausedFloatPhaseX = next.px
        pausedFloatPhaseY = next.py
        pausedFloatXPx = next.x * grid
        pausedFloatYPx = next.y * grid
        pausedFloatActive = true
    }

    // Wall-time wallpaper transitions are rendered by BackgroundRenderItem,
    // not by an animating QML property. FrameAnimation supplies Qt Quick's
    // native animation-driver tick; this per-display gate requests the custom
    // render item only when this display's own refresh interval is due.
    // No Python timer/callback and no frameSwapped feedback loop participates.
    //
    // The transition samples wall time on every frame this window renders, so
    // a Visualizer presenting on this display carries it: while Visualizer
    // frames keep arriving, the transition requests none of its own. Its own
    // ticks (a ~115 Hz system timer, unaligned with the Visualizer's 90 Hz)
    // used to add ~120 frames a second that redrew an unchanged Visualizer state
    // and showed its motion unevenly (Bubble micro-flicker, 2026-10-03). Within
    // transitionVisualizerFillS of the last Visualizer frame the gate waits;
    // once Visualizer frames stop (pause, mode change) it fills in at the
    // display's rate, so a transition never stalls on the Visualizer.
    property bool transitionFrameDriverActive: false
    property real transitionFrameTargetHz: 60.0
    property var transitionRenderItem: null
    property real transitionFrameNextDueS: 0.0
    property real transitionFrameAnimationTicks: 0
    property real transitionFrameUpdateRequests: 0
    // Bumped by the scene controller per Visualizer frame request, only while
    // this display's transition driver runs.
    property real transitionVisualizerFrames: 0
    property real transitionVisualizerFramesSeen: 0
    property real transitionVisualizerLastS: -1.0
    property real transitionFrameRiddenTicks: 0
    readonly property real transitionVisualizerFillS: 0.025

    // One native tick's decision, pure so it is testable: returns the gate's
    // next state and whether this tick requests a transition frame.
    function transitionFrameGate(gate, elapsedS, targetHz, visualizerFrames, fillS) {
        var lastVisualizerS = gate.lastVisualizerS
        var seen = gate.seenVisualizerFrames
        if (visualizerFrames !== seen) {
            seen = visualizerFrames
            lastVisualizerS = elapsedS
        }
        if (lastVisualizerS >= 0.0 && elapsedS - lastVisualizerS < fillS) {
            // A Visualizer frame carries the transition; the own deadline
            // restarts when the Visualizer stops.
            return { request: false, ridden: true, nextDueS: 0.0,
                     lastVisualizerS: lastVisualizerS, seenVisualizerFrames: seen }
        }
        const intervalS = 1.0 / Math.max(1.0, targetHz)
        var nextDueS = gate.nextDueS
        if (nextDueS <= 0.0)
            nextDueS = elapsedS
        if (elapsedS + 0.0000005 < nextDueS)
            return { request: false, ridden: false, nextDueS: nextDueS,
                     lastVisualizerS: lastVisualizerS, seenVisualizerFrames: seen }
        // Never repay missed intervals as a burst. One native animation tick
        // may request at most one scene update; wall-time progress is sampled
        // by TransitionRun, so skipping late opportunities is safe.
        const behindS = Math.max(0.0, elapsedS - nextDueS)
        const intervalsPassed = Math.floor(behindS / intervalS) + 1
        return { request: true, ridden: false, nextDueS: nextDueS + intervalsPassed * intervalS,
                 lastVisualizerS: lastVisualizerS, seenVisualizerFrames: seen }
    }

    onTransitionFrameTargetHzChanged: {
        // A display retarget changes the cadence contract immediately. Discard
        // any deadline derived from the previous screen instead of carrying one
        // stale 60/165 Hz interval across the hop.
        transitionFrameNextDueS = 0.0
    }

    FrameAnimation {
        id: transitionFrameAnimation
        running: displayScene.transitionFrameDriverActive
            && displayScene.transitionRenderItem !== null

        onRunningChanged: {
            displayScene.transitionFrameNextDueS = 0.0
            displayScene.transitionVisualizerLastS = -1.0
            displayScene.transitionVisualizerFramesSeen =
                displayScene.transitionVisualizerFrames
            if (running)
                reset()
        }

        onTriggered: {
            displayScene.transitionFrameAnimationTicks += 1
            const gate = displayScene.transitionFrameGate({
                    nextDueS: displayScene.transitionFrameNextDueS,
                    lastVisualizerS: displayScene.transitionVisualizerLastS,
                    seenVisualizerFrames: displayScene.transitionVisualizerFramesSeen
                }, elapsedTime, displayScene.transitionFrameTargetHz,
                displayScene.transitionVisualizerFrames,
                displayScene.transitionVisualizerFillS)
            displayScene.transitionFrameNextDueS = gate.nextDueS
            displayScene.transitionVisualizerLastS = gate.lastVisualizerS
            displayScene.transitionVisualizerFramesSeen = gate.seenVisualizerFrames
            if (gate.ridden)
                displayScene.transitionFrameRiddenTicks += 1
            if (!gate.request)
                return
            displayScene.transitionFrameUpdateRequests += 1
            displayScene.transitionRenderItem.update()
        }
    }

    // PAUSED Float's one tick (decision 15): Qt Quick's native animation driver, the transition's own pattern. It runs
    // only while Float is on, or until PAUSED is home after it, and PAUSED shows, and is paused while the window is
    // hidden or the displays are off. A start or an end puts PAUSED back at the centre with no copies. Only every
    // Nth frame works (pausedFloatTickDivisor of its smoothed frame rate: Float's own rate); the frames between return
    // at once.
    FrameAnimation {
        id: pausedFloatAnimation
        objectName: "pausedFloatAnimation"
        property real workedS: 0.0                   // elapsedTime at the last working frame
        // Float starts at the centre only: switched on away from it, the manager's move brings PAUSED home first.
        running: (displayScene.pausedFloatEnabled || displayScene.pausedFloatActive) && settingsPausedOverlay.visible
                 && displayScene.pausedSpot === 0
        paused: !displayScene.pausedFloatPowerOn || !displayScene.pausedFloatWindowVisible

        onRunningChanged: {
            displayScene.pausedFloatActive = false
            displayScene.pausedFloatState = null
            displayScene.pausedFloatTrailLevel = 0.0
            workedS = 0.0
        }

        onTriggered: {
            if (currentFrame % displayScene.pausedFloatTickDivisor(smoothFrameTime > 0.0 ? 1.0 / smoothFrameTime
                                                                                       : 60.0) !== 0)
                return
            displayScene.advancePausedFloat(elapsedTime - workedS)
            workedS = elapsedTime
        }
    }

    // Restored healthy background topology: BackgroundRenderItem is parented
    // directly to this scene root by Python at z 0. No texture layer or capture
    // sits between the transition renderer and the window. A card surface
    // backdrop, when one exists, only reads the already-drawn frame from z 2.
    Rectangle {
        id: backgroundDimming
        objectName: "backgroundDimming"
        anchors.fill: parent
        color: "black"
        opacity: displayScene.dimmingEnabled
            ? Math.max(0.0, Math.min(1.0, displayScene.dimmingOpacity))
            : 0.0
        visible: opacity > 0.0
        enabled: false
        z: 1
    }

    CustomLayoutGuideUnderlay {
        id: customLayoutGuideUnderlay
        anchors.fill: parent
        z: 4
    }

    Item {
        id: pixelShiftLayer
        objectName: "pixelShiftLayer"
        anchors.fill: parent
        z: 5
        transform: Translate {
            id: pixelShiftPaintTranslation
            x: displayScene.pixelShiftX
            y: displayScene.pixelShiftY
        }
        // Subscribe to the applied transform, not to pixelShiftX/Y inputs
        // which may notify before this Translate has updated its paint matrix.
        readonly property string customEditMappingDependency: [
            pixelShiftPaintTranslation.x, pixelShiftPaintTranslation.y
        ].join("|")

        Item {
            id: ordinaryWidgetShadowHost
            objectName: "ordinaryWidgetShadowHost"
            anchors.fill: parent
            clip: false
            enabled: false
            z: 0

            // The Visualizer card is painted later in the foreground lane, but
            // its shadow belongs with every other card shadow beneath all widget
            // surfaces. Keeping the blur here prevents it from landing over Media
            // (or any other ordinary widget) when their rectangles overlap. This
            // is card-shell chrome only: frameless/freeform 3D renderer/object
            // shadows remain inside their renderer and never enter this lane.
            RectangularShadow {
                id: visualizerCardShadowUnderlay
                objectName: "visualizerCardShadowUnderlay"
                readonly property var sourceRoot: displayScene.visualizerShell
                readonly property real baseLeft: sourceRoot
                    ? Math.max(0.0, -Number(sourceRoot.cardShadowOffsetX)) : 0.0
                readonly property real baseTop: sourceRoot
                    ? Math.max(0.0, -Number(sourceRoot.cardShadowOffsetY)) : 0.0
                readonly property real baseRight: sourceRoot
                    ? Math.max(0.0, Number(sourceRoot.cardShadowOffsetX)) : 0.0
                readonly property real baseBottom: sourceRoot
                    ? Math.max(0.0, Number(sourceRoot.cardShadowOffsetY)) : 0.0
                readonly property real extendLeft: sourceRoot
                    ? Math.max(0.0, Number(sourceRoot.cardShadowExtendLeft)) : 0.0
                readonly property real extendTop: sourceRoot
                    ? Math.max(0.0, Number(sourceRoot.cardShadowExtendTop)) : 0.0
                readonly property real extendRight: sourceRoot
                    ? Math.max(0.0, Number(sourceRoot.cardShadowExtendRight)) : 0.0
                readonly property real extendBottom: sourceRoot
                    ? Math.max(0.0, Number(sourceRoot.cardShadowExtendBottom)) : 0.0
                x: (sourceRoot ? sourceRoot.x : 0.0) - baseLeft - extendLeft
                y: (sourceRoot ? sourceRoot.y : 0.0) - baseTop - extendTop
                width: (sourceRoot ? sourceRoot.width : 0.0)
                    + baseLeft + baseRight + extendLeft + extendRight
                height: (sourceRoot ? sourceRoot.height : 0.0)
                    + baseTop + baseBottom + extendTop + extendBottom
                visible: !!sourceRoot
                    && sourceRoot.visible
                    && sourceRoot.cardShellEnabled
                    && sourceRoot.cardShadowEnabled
                    && width > 0.0 && height > 0.0
                // The card's scene opacity, as the chrome in its layers (the root itself is never faded: its content
                // host carries no scene opacity, VisualizerPresentation.qml).
                opacity: sourceRoot ? Number(sourceRoot.sceneOpacity) : 0.0
                color: sourceRoot ? sourceRoot.cardShadowColor : "transparent"
                blur: sourceRoot ? Number(sourceRoot.cardShadowBlur) : 0.0
                radius: sourceRoot ? Number(sourceRoot.cardCornerRadius) : 0.0
                spread: sourceRoot ? Number(sourceRoot.cardShadowSpread) : 0.0
                offset: Qt.vector2d(0.0, 0.0)
                cached: true
                // With its card (a card that is the display holds its place; it casts no shadow today).
                transform: Translate {
                    x: -displayScene.visualizerHeldShiftX
                    y: -displayScene.visualizerHeldShiftY
                }
            }

            // Every ordinary card shadow is parented here (after the Visualizer's, so the paint order is
            // unchanged), so the Expanded Visualizer cover fades the ordinary shadows with their cards while the
            // Visualizer card keeps its own shadow.
            Item {
                id: ordinaryWidgetShadowLane
                objectName: "ordinaryWidgetShadowLane"
                anchors.fill: parent
                clip: false
                enabled: false
                opacity: displayScene.ordinaryWidgetsCoverOpacity
                visible: opacity > 0.0
            }
        }

        Item {
            id: ordinaryWidgetHost
            objectName: "ordinaryWidgetHost"
            anchors.fill: parent
            clip: false
            z: 10
            opacity: displayScene.ordinaryWidgetsCoverOpacity
            visible: opacity > 0.0
            enabled: !displayScene.ordinaryWidgetsCovered
        }

        // Where the Visualizer's surface stands its card, by each record's own place on the display. Empty while this
        // display shows none.
        Item {
            id: visualizerPlace
            objectName: "visualizerPlace"
            anchors.fill: parent
            z: 20
            // A card that is the display holds its place under pixel shift (visualizerCardIsTheDisplay).
            transform: Translate {
                x: -displayScene.visualizerHeldShiftX
                y: -displayScene.visualizerHeldShiftY
            }
        }

        // In this layer, so that it moves with the pixel shift: it may stand for hours on a dark display.
        PictureNotice {
            anchors.fill: parent
            z: 28
            // Nothing stands over a card that is the display, while that card is shown: an empty one stays here for its
            // Visualizer's return from another display.
            text: displayScene.visualizerCardIsTheDisplay && displayScene.visualizerShell.presentationActive
                  ? "" : displayScene.pictureNotice
            look: displayScene.layoutSlotPreviewModel ? displayScene.layoutSlotPreviewModel.look : ({})
            surfaceBackdrop: displayScene.contextMenuSurfaceBackdrop
        }

        // One existing-host foreground admission lane for the optional OSD.
        // These are inert Item containers when the OSD is disabled. Keeping
        // them in pixelShiftLayer preserves identical display coordinates and
        // CUSTOM editing while painting above all visualizer families. The
        // context menu remains a scene-root sibling above this entire layer.
        Item {
            id: systemAudioOSDShadowHost
            objectName: "systemAudioOSDShadowHost"
            anchors.fill: parent
            enabled: false
            clip: false
            z: 29
        }
        Item {
            id: systemAudioOSDForegroundHost
            objectName: "systemAudioOSDForegroundHost"
            anchors.fill: parent
            clip: false
            z: 30
        }
    }

    CustomLayoutOverlay {
        id: customLayoutOverlay
        anchors.fill: parent
        // Edit chrome owns a neutral graphite palette. Do not inherit the
        // context-menu accent palette here: that made Edit controls turn cyan/
        // blue whenever the active Widget Theme used those accents.
        z: 100
    }

    // A layout slot shows itself here before it loads or is replaced: over the cards, Edit and the corner glyphs.
    LayoutSlotPreview {
        anchors.fill: parent
        previewModel: displayScene.layoutSlotPreviewModel
        surfaceBackdrop: displayScene.contextMenuSurfaceBackdrop
        z: 280
    }

    ContextMenu {
        id: retainedContextMenu
        contextMenuModel: displayScene.contextMenuModel
        shadowEnabled: displayScene.contextMenuShadowEnabled
        shadowColor: displayScene.contextMenuShadowColor
        shadowBlur: displayScene.contextMenuShadowBlur
        shadowOffsetX: displayScene.contextMenuShadowOffsetX
        shadowOffsetY: displayScene.contextMenuShadowOffsetY
        shadowExtendLeft: displayScene.contextMenuShadowExtendLeft
        shadowExtendTop: displayScene.contextMenuShadowExtendTop
        shadowExtendRight: displayScene.contextMenuShadowExtendRight
        shadowExtendBottom: displayScene.contextMenuShadowExtendBottom
        surfaceColor: displayScene.contextMenuSurfaceColor
        borderColor: displayScene.contextMenuBorderColor
        textColor: displayScene.contextMenuTextColor
        selectedSurfaceColor: displayScene.contextMenuSelectedSurfaceColor
        separatorColor: displayScene.contextMenuSeparatorColor
        indicatorBorderColor: displayScene.contextMenuIndicatorBorderColor
        indicatorFillColor: displayScene.contextMenuIndicatorFillColor
        submenuSurfaceColor: displayScene.contextSubmenuSurfaceColor
        submenuBorderColor: displayScene.contextSubmenuBorderColor
        submenuTextColor: displayScene.contextSubmenuTextColor
        submenuSelectedSurfaceColor: displayScene.contextSubmenuSelectedSurfaceColor
        submenuCheckedTextColor: displayScene.contextSubmenuCheckedTextColor
        submenuIndicatorBorderColor: displayScene.contextSubmenuIndicatorBorderColor
        submenuIndicatorFillColor: displayScene.contextSubmenuIndicatorFillColor
        disabledOpacity: displayScene.contextMenuDisabledOpacity
        submenuDisabledOpacity: displayScene.contextSubmenuDisabledOpacity
        surfaceMaterial: displayScene.contextMenuSurfaceMaterial
        surfaceOpacityAdjust: displayScene.contextMenuSurfaceOpacityAdjust
        guard: displayScene.contextMenuGuard
        normalSurfaceColor: displayScene.contextMenuNormalSurfaceColor
        normalSubmenuSurfaceColor: displayScene.contextSubmenuNormalSurfaceColor
        surfaceBackdrop: displayScene.contextMenuSurfaceBackdrop
        z: 300
    }

    Item {
        id: settingsPausedOverlay
        objectName: "settingsPausedOverlay"
        anchors.fill: parent
        opacity: displayScene.settingsPausedOpacity
        visible: opacity > 0.0
        enabled: displayScene.pausedClickResumes || displayScene.pausedShieldUp
        z: 250

        Rectangle {
            anchors.fill: parent
            color: "black"
            opacity: displayScene.pausedDimOpacity   // capped at 0.9: live edits stay judgeable behind it (L2-c)
        }

        // Nothing passes through PAUSED (decision 17): while paused the dim takes every press, double click and wheel
        // meant for what lies beneath. PAUSED above it, the corner glyphs (z 260) and the context menu (z 300) come
        // first. Where a click exits the saver it never arrives here. A MouseArea holds an arrow from birth, disabled or
        // not, so its cursor is unset and the Halo's stays (R-304).
        MouseArea {
            objectName: "pausedShield"
            property bool consumesDoubleClick: true
            anchors.fill: parent
            enabled: displayScene.pausedShieldUp
            acceptedButtons: Qt.AllButtons
            cursorShape: undefined
            onWheel: wheel => { wheel.accepted = true }
            // Nor does hover: a card beneath would glow and offer glyphs that take no click. Nothing reads it.
            HoverHandler {
                objectName: "pausedShieldHover"
                enabled: displayScene.pausedShieldUp
                blocking: true
            }
        }

        // The Motion Trail (decision 15): fading, blurred copies of the label and border, each a fixed path distance
        // further behind a floating PAUSED, beneath it, packed tighter above 3 copies (pausedFloatTrailSpacing). One
        // image serves every copy: the label and border drawn out of sight and blurred once by a MultiEffect into one
        // texture (pausedTrailImage), made again only when the look or the label's size changes. Each copy is a plain
        // textured quad, moved only when PAUSED moves. Built only while copies show; the glow is not copied.
        Loader {
            objectName: "pausedFloatTrail"
            anchors.fill: parent
            active: displayScene.pausedFloatActive && displayScene.pausedFloatTrailLevel > 0.0

            sourceComponent: Item {
                id: pausedTrail
                // The blur, about 20 px at 1080 scaled with the height (logical px; operator, 14 Dec: "more
                // blurred"), and the margin that holds it.
                readonly property real blurPx: 20.0 * pausedIndicator.deviceHeight / 1080.0
                                               / pausedIndicator.devicePixelScale
                readonly property real margin: Math.ceil(2.0 * blurPx)
                // The spacing in grid steps (the room's units).
                readonly property real spacing: pausedIndicator.height * pausedIndicator.devicePixelScale
                                                * displayScene.pausedFloatTrailSpacing(displayScene.pausedFloatTrail)
                                                / displayScene.pausedFloatGridPx
                readonly property real gridToLogical: displayScene.pausedFloatGridPx / pausedIndicator.devicePixelScale

                Item {
                    id: pausedTrailArt
                    visible: false
                    width: pausedIndicator.width + 2 * pausedTrail.margin
                    height: pausedIndicator.height + 2 * pausedTrail.margin

                    Rectangle {
                        x: pausedTrail.margin
                        y: pausedTrail.margin
                        width: pausedIndicator.width
                        height: pausedIndicator.height
                        visible: displayScene.pausedBorderEnabled
                        color: "transparent"
                        radius: pausedBorderRect.radius
                        border.width: pausedIndicator.borderWidthLogical
                        border.color: displayScene.pausedBorderColor
                        opacity: displayScene.pausedBorderOpacity
                        antialiasing: true
                    }

                    Text {
                        anchors.centerIn: parent
                        text: pausedLabel.text
                        color: displayScene.pausedTextColor
                        opacity: displayScene.pausedTextOpacity
                        font: pausedLabel.font
                        style: Text.Raised
                        styleColor: "#66000000"
                    }
                }

                MultiEffect {
                    id: pausedTrailBlur
                    visible: false
                    source: pausedTrailArt
                    width: pausedTrailArt.width
                    height: pausedTrailArt.height
                    blurEnabled: true
                    blurMax: 64
                    blur: Math.min(1.0, pausedTrail.blurPx / 64.0)
                }

                ShaderEffectSource {
                    id: pausedTrailImage
                    objectName: "pausedTrailImage"
                    visible: false
                    sourceItem: pausedTrailBlur
                }

                Repeater {
                    model: Math.ceil(displayScene.pausedFloatTrailLevel)

                    delegate: ShaderEffect {
                        required property int index
                        readonly property int step: index + 1
                        readonly property var source: pausedTrailImage
                        objectName: "pausedFloatTrailCopy"
                        width: pausedTrailArt.width
                        height: pausedTrailArt.height
                        x: displayScene.pausedFloatTrailOffset(displayScene.pausedFloatPhaseX,
                                                               displayScene.pausedFloatRoomX, step, pausedTrail.spacing)
                           * pausedTrail.gridToLogical - pausedTrail.margin
                        y: displayScene.pausedFloatTrailOffset(displayScene.pausedFloatPhaseY,
                                                               displayScene.pausedFloatRoomY, step, pausedTrail.spacing)
                           * pausedTrail.gridToLogical - pausedTrail.margin
                        opacity: displayScene.pausedFloatTrailOpacity(step, displayScene.pausedFloatTrailLevel,
                                                                      displayScene.pausedFloatPhaseX,
                                                                      displayScene.pausedFloatRoomX,
                                                                      displayScene.pausedFloatPhaseY,
                                                                      displayScene.pausedFloatRoomY, pausedTrail.spacing)
                    }
                }
            }
        }

        Item {
            id: pausedIndicator
            objectName: "pausedIndicator"
            // One device pixel row per 180 device pixels of display height, 6 to 12 (6 at 1080, 8 at 1440, 12 at 2160):
            // one binding on the display's height, evaluated only when the size changes.
            readonly property real devicePixelScale: Window.window
                ? Window.window.devicePixelRatio : 1.0
            readonly property real deviceHeight: settingsPausedOverlay.height * devicePixelScale
            readonly property real borderWidthPx: !displayScene.pausedBorderEnabled ? 0
                : (displayScene.pausedBorderScale
                   ? Math.max(6, Math.min(12, Math.round(deviceHeight / 180)))
                   : displayScene.pausedBorderFixedPx)
            readonly property real borderWidthLogical: borderWidthPx / devicePixelScale
            readonly property int labelPixelSize: Math.max(
                24, Math.round(displayScene.pausedFontSize * deviceHeight / 1080 / devicePixelScale))
            readonly property real padding: labelPixelSize * 0.45
            anchors.centerIn: parent
            anchors.horizontalCenterOffset: displayScene.pausedSpotOffset(
                displayScene.pausedSpot, 0, settingsPausedOverlay.width, width, padding, devicePixelScale)
            anchors.verticalCenterOffset: displayScene.pausedSpotOffset(
                displayScene.pausedSpot, 1, settingsPausedOverlay.height, height, padding, devicePixelScale)
            opacity: displayScene.pausedIndicatorOpacity
            width: pausedLabel.implicitWidth + 2 * padding + 2 * borderWidthLogical
            height: pausedLabel.implicitHeight + 1.2 * padding + 2 * borderWidthLogical
            // Float (decision 15) moves the drawn PAUSED, between pixels; off, nothing is translated.
            transform: Translate {
                x: displayScene.pausedFloatActive
                   ? displayScene.pausedFloatXPx / pausedIndicator.devicePixelScale - pausedIndicator.x : 0.0
                y: displayScene.pausedFloatActive
                   ? displayScene.pausedFloatYPx / pausedIndicator.devicePixelScale - pausedIndicator.y : 0.0
            }

            // The pause glow: a soft blurred copy of the border and of the label in their own colours behind them,
            // sized in device pixels like the border (scaled with the display's height). Visible only during the pulse
            // (decision 13).
            readonly property real glowAmount: displayScene.pausedGlowStrength * displayScene.pausedGlowFactor
            readonly property real glowBlur: Math.min(1.0, (28 * deviceHeight / 1080) / 64.0)
            MultiEffect {
                objectName: "pausedBorderGlow"
                source: pausedBorderRect
                anchors.fill: pausedBorderRect
                visible: displayScene.pausedBorderEnabled && pausedIndicator.glowAmount > 0.0
                autoPaddingEnabled: true
                blurEnabled: true
                blurMax: 64
                blur: pausedIndicator.glowBlur
                colorization: 1.0
                colorizationColor: displayScene.pausedBorderColor
                opacity: Math.min(1.0, pausedIndicator.glowAmount * 1.2)
            }
            MultiEffect {
                objectName: "pausedLabelGlow"
                source: pausedLabel
                anchors.fill: pausedLabel
                visible: pausedIndicator.glowAmount > 0.0
                autoPaddingEnabled: true
                blurEnabled: true
                blurMax: 64
                blur: pausedIndicator.glowBlur
                colorization: 1.0
                colorizationColor: displayScene.pausedTextColor
                opacity: Math.min(1.0, pausedIndicator.glowAmount * 1.2)
            }

            // One Rectangle border is one continuous rounded path: no corner seams.
            Rectangle {
                id: pausedBorderRect
                objectName: "pausedBorder"
                anchors.fill: parent
                visible: displayScene.pausedBorderEnabled
                color: "transparent"
                radius: Math.min(width, height) * displayScene.pausedBorderRadiusPercent / 100
                border.width: pausedIndicator.borderWidthLogical
                border.color: displayScene.pausedBorderColor
                opacity: displayScene.pausedBorderOpacity
                antialiasing: true
            }

            Text {
                id: pausedLabel
                objectName: "settingsPausedLabel"
                // Outside the font group: letterSpacing bound to font.pixelSize is a binding loop on the group.
                readonly property int labelPixelSize: pausedIndicator.labelPixelSize
                anchors.centerIn: parent
                text: "PAUSED"
                color: displayScene.pausedTextColor
                opacity: displayScene.pausedTextOpacity    // under the overlay's fade (operator, 7 Dec)
                font.family: displayScene.pausedFontFamily
                font.bold: true
                font.pixelSize: labelPixelSize
                font.letterSpacing: labelPixelSize * 0.12
                style: Text.Raised
                styleColor: "#66000000"
            }

            // The widgets' click pattern on the PAUSED box: the pointing hand while a click resumes, and a tap that
            // takes the press for itself (an exclusive grab), so nothing beneath also acts on it.
            HoverHandler {
                objectName: "pausedResumeHover"
                enabled: displayScene.pausedClickResumes
                cursorShape: Qt.PointingHandCursor
            }
            TapHandler {
                objectName: "pausedResumeTap"
                enabled: displayScene.pausedClickResumes
                acceptedButtons: Qt.LeftButton
                gesturePolicy: TapHandler.WithinBounds
                onTapped: displayScene.pausedResumeClicked()
            }
        }
    }

    // The overlay control glyphs (decision 7): a root sibling above PAUSED (z 250) and below ContextMenu (z 300), outside
    // the Expanded cover and not pixel-shifted. A passive HoverHandler over the corner reveals them through the cards'
    // own dwell fade (HoverGlyphReveal) and fade; it reads only its hover edge, never a position. Clicks take the
    // widgets' gate (interaction mode or Ctrl). Edge-started finite animations only: no Timer, nothing per frame.
    Item {
        id: overlayControls
        objectName: "overlayControls"
        readonly property real devicePixelScale: Window.window
            ? Window.window.devicePixelRatio : 1.0
        // 30 device pixels on a 2160-pixel-high display, in proportion elsewhere (overlay_controls.glyph_px_for_height).
        readonly property real glyphPx: Math.max(1, Math.round(30 * displayScene.height * devicePixelScale / 2160))
        readonly property real glyphSize: glyphPx / devicePixelScale
        // Edit's own close and Save own the corner and its input (a Pause there would cancel the draft).
        readonly property bool admitted: displayScene.pausedInputAdmitted && displayScene.overlayControlIds.length > 0
            && !displayScene.overlayControlsHeld && !customLayoutOverlay.editActive
        property int hoveredGlyphCount: 0
        readonly property bool cornerHovered: admitted && overlayControlsHover.hovered
        // The corner's own hover fade (the hover edit glyphs' 700 ms in, 1200 ms out), times the dwell.
        property real presence: cornerHovered ? 1.0 : 0.0
        Behavior on presence {
            NumberAnimation { duration: overlayControls.cornerHovered ? 700 : 1200; easing.type: Easing.InOutSine }
        }
        property string activeTip: ""
        property real tipX: 0
        property real tipY: 0
        property real delayedTipProgress: 0.0
        function hideTip(text) {
            if (activeTip !== text) return
            overlayControlsTipReveal.stop()
            activeTip = ""
            delayedTipProgress = 0
        }
        onCornerHoveredChanged: if (!cornerHovered) {
            overlayControlsTipReveal.stop()
            activeTip = ""
            delayedTipProgress = 0.0
        }
        anchors.top: parent.top
        anchors.right: parent.right
        width: overlayControlRow.width + glyphSize * 3
        height: glyphSize * 4
        z: 260
        visible: admitted || presence > 0.0
        enabled: admitted

        HoverHandler {
            id: overlayControlsHover
            objectName: "overlayControlsHover"
            enabled: overlayControls.admitted
        }

        HoverGlyphReveal {
            id: overlayControlsReveal
            objectName: "overlayControlsReveal"
            cardHovered: overlayControls.cornerHovered
            glyphHovered: overlayControls.hoveredGlyphCount > 0
        }

        // The glyph tooltip's delayed clock (the hover edit glyphs' and Reset Camera's: invisible for the first 1000+
        // ms), restarted per glyph. Event-driven animation, no Timer.
        NumberAnimation {
            id: overlayControlsTipReveal
            target: overlayControls
            property: "delayedTipProgress"
            from: 0.0
            to: 1.0
            duration: 1800
            easing.type: Easing.Linear
        }

        Row {
            id: overlayControlRow
            objectName: "overlayControlRow"
            anchors.top: parent.top
            anchors.right: parent.right
            anchors.topMargin: overlayControls.glyphSize
            anchors.rightMargin: overlayControls.glyphSize
            spacing: overlayControls.glyphSize * 0.8
            opacity: overlayControls.presence * overlayControlsReveal.level
            visible: opacity > 0.0

            Repeater {
                model: displayScene.overlayControlIds
                delegate: Item {
                    id: overlayGlyph
                    required property string modelData
                    objectName: "overlayControl_" + modelData
                    // Pause shows Resume while a click would resume (PAUSED's own answer, decision 11).
                    readonly property bool resumes: modelData === "pause" && displayScene.pausedResumable
                    readonly property string tipText: resumes ? "RESUME"
                        : (displayScene.overlayControlTips[modelData] || "")
                    width: overlayControls.glyphSize
                    height: overlayControls.glyphSize

                    Canvas {
                        id: overlayGlyphInk
                        anchors.fill: parent
                        readonly property color ink: displayScene.overlayControlColor
                        opacity: overlayGlyphArea.containsMouse
                            ? Math.min(1.0, displayScene.overlayControlOpacity + 0.35)
                            : displayScene.overlayControlOpacity
                        Behavior on opacity { NumberAnimation { duration: 160; easing.type: Easing.InOutSine } }
                        onInkChanged: requestPaint()
                        onWidthChanged: requestPaint()
                        onHeightChanged: requestPaint()
                        Connections {
                            target: overlayGlyph
                            function onResumesChanged() { overlayGlyphInk.requestPaint() }
                        }
                        // Vectors, not Jost text: Jost has no pause, play or cog glyph (decision 6). Painted on a size,
                        // colour or Pause/Resume change only. A thin dark outline under each glyph, with PAUSED's soft
                        // raised shadow, keeps the role's colour legible on a bright image (no button surface).
                        function glyphPath(ctx, id, s) {
                            ctx.beginPath()
                            if (id === "minimize") {
                                ctx.moveTo(s * 0.2, s * 0.62)
                                ctx.lineTo(s * 0.8, s * 0.62)
                                return false
                            }
                            if (id === "exit") {
                                ctx.moveTo(s * 0.24, s * 0.24)
                                ctx.lineTo(s * 0.76, s * 0.76)
                                ctx.moveTo(s * 0.76, s * 0.24)
                                ctx.lineTo(s * 0.24, s * 0.76)
                                return false
                            }
                            if (id === "pause" && overlayGlyph.resumes) {
                                ctx.moveTo(s * 0.3, s * 0.2)
                                ctx.lineTo(s * 0.82, s * 0.5)
                                ctx.lineTo(s * 0.3, s * 0.8)
                                ctx.closePath()
                            } else if (id === "pause") {
                                ctx.rect(s * 0.26, s * 0.2, s * 0.16, s * 0.6)
                                ctx.rect(s * 0.58, s * 0.2, s * 0.16, s * 0.6)
                            } else if (id === "settings") {
                                // One traced gear outline (eight tapered teeth on a root circle) and its hole, filled
                                // odd-even: no overlapping parts, so no winding direction matters.
                                const c = s * 0.5, outer = s * 0.44, root = s * 0.32, step = Math.PI / 4
                                for (let k = 0; k < 8; ++k) {
                                    const a = k * step - Math.PI / 2
                                    const rootAt = function(angle) { return [c + root * Math.cos(angle), c + root * Math.sin(angle)] }
                                    const p0 = rootAt(a - 0.22)
                                    if (k === 0) ctx.moveTo(p0[0], p0[1])
                                    else ctx.lineTo(p0[0], p0[1])
                                    ctx.lineTo(c + outer * Math.cos(a - 0.15), c + outer * Math.sin(a - 0.15))
                                    ctx.lineTo(c + outer * Math.cos(a + 0.15), c + outer * Math.sin(a + 0.15))
                                    const p3 = rootAt(a + 0.22)
                                    ctx.lineTo(p3[0], p3[1])
                                    ctx.arc(c, c, root, a + 0.22, a + step - 0.22, false)
                                }
                                ctx.closePath()
                                ctx.moveTo(c + s * 0.13, c)
                                ctx.arc(c, c, s * 0.13, 0, Math.PI * 2, false)
                            }
                            return true
                        }
                        onPaint: {
                            const ctx = getContext("2d")
                            const s = Math.min(width, height)
                            const line = Math.max(1.0, s * 0.1)
                            const outline = Math.max(1.0, s * 0.04)
                            ctx.reset()
                            ctx.clearRect(0, 0, width, height)
                            ctx.lineCap = "round"
                            ctx.lineJoin = "round"
                            ctx.fillRule = Qt.OddEvenFill
                            ctx.shadowColor = "#66000000"
                            ctx.shadowBlur = s * 0.12
                            ctx.shadowOffsetY = s * 0.03
                            ctx.strokeStyle = "#99000000"
                            const filled = glyphPath(ctx, overlayGlyph.modelData, s)
                            ctx.lineWidth = filled ? outline * 2 : line + outline * 2
                            ctx.stroke()
                            ctx.shadowColor = "transparent"
                            glyphPath(ctx, overlayGlyph.modelData, s)
                            if (filled) {
                                ctx.fillStyle = ink
                                ctx.fill()
                            } else {
                                ctx.strokeStyle = ink
                                ctx.lineWidth = line
                                ctx.stroke()
                            }
                        }
                    }

                    MouseArea {
                        id: overlayGlyphArea
                        objectName: "overlayControlArea"
                        anchors.fill: parent
                        enabled: overlayControls.admitted && overlayControls.presence > 0.05
                        hoverEnabled: true
                        cursorShape: Qt.PointingHandCursor
                        propagateComposedEvents: false
                        readonly property bool consumesDoubleClick: true   // QuickDisplayWindow._double_click_owned_by_control
                        onContainsMouseChanged: overlayControls.hoveredGlyphCount += containsMouse ? 1 : -1
                        Component.onDestruction: if (containsMouse) overlayControls.hoveredGlyphCount -= 1
                        onEntered: {
                            overlayControls.activeTip = overlayGlyph.tipText
                            overlayControls.tipX = overlayControlRow.x + overlayGlyph.x + overlayGlyph.width / 2
                            overlayControls.tipY = overlayControlRow.y + overlayGlyph.y + overlayGlyph.height
                            overlayControlsTipReveal.restart()
                        }
                        onExited: overlayControls.hideTip(overlayGlyph.tipText)
                        onPressed: function(mouse) { mouse.accepted = true }
                        onDoubleClicked: function(mouse) { mouse.accepted = true }
                        onClicked: function(mouse) {
                            mouse.accepted = true
                            overlayControls.hideTip(overlayGlyph.tipText)
                            displayScene.overlayControlClicked(overlayGlyph.modelData)
                        }
                    }
                }
            }
        }

        // The hover edit glyphs' compact tooltip, placed below the glyph (the row is at the display's top edge).
        Rectangle {
            id: overlayControlsTip
            objectName: "overlayControlsTip"
            enabled: false
            visible: opacity > 0.0 && overlayControls.activeTip.length > 0
            opacity: Math.max(0.0, Math.min(1.0, (overlayControls.delayedTipProgress - 0.56) / 0.44))
            // The row sits at the display's right edge, so only that side clamps; a wide tip opens leftward.
            x: Math.min(overlayControls.width - width - 4, overlayControls.tipX - width / 2)
            y: overlayControls.tipY + 7
            width: Math.min(190, overlayControlsCaption.implicitWidth + 18)
            height: overlayControlsCaption.implicitHeight + 12
            radius: 7
            color: "#e51d2634"
            border.width: 1
            border.color: "#bdc38e88"
            Text {
                id: overlayControlsCaption
                anchors.centerIn: parent
                text: overlayControls.activeTip
                color: "#f6f6f8"
                font.pixelSize: 11
                font.weight: Font.Medium
            }
        }
    }

    // The click or wheel that only woke the displays, or only ended a pause (decisions 17 and 20): the window raises
    // this just before Qt delivers that event here, above everything, the corner glyphs and the menu too. It takes the
    // one press and its release, or the one wheel, and stands down. It must hold no cursor: a MouseArea has an arrow from
    // birth, and a disabled one keeps it, so standing on top it hid every control's shape and the Halo (R-304).
    MouseArea {
        objectName: "takenInputShield"
        anchors.fill: parent
        z: 1100
        enabled: displayScene.inputTaken
        acceptedButtons: Qt.AllButtons
        cursorShape: undefined
        onReleased: displayScene.inputTaken = false
        onCanceled: displayScene.inputTaken = false
        onWheel: wheel => { wheel.accepted = true; displayScene.inputTaken = false }
    }

    Rectangle {
        id: perfHud
        objectName: "perfHud"
        visible: displayScene.perfHudEnabled && displayScene.perfHudText.length > 0
        // Centre the read-only diagnostic HUD so it does not cover the upper
        // left of screenshots; keep its original 8px top breathing space.
        anchors.horizontalCenter: parent.horizontalCenter
        anchors.top: parent.top
        anchors.topMargin: 8
        width: perfHudLabel.implicitWidth + 12
        height: perfHudLabel.implicitHeight + 8
        radius: 3
        color: "#99000000"
        border.color: "#80ffffff"
        border.width: 1
        z: 1000
        enabled: false

        Text {
            id: perfHudLabel
            anchors.centerIn: parent
            text: displayScene.perfHudText
            color: "white"
            font.family: "Consolas"
            font.pixelSize: 11
            renderType: Text.NativeRendering
        }
    }
}
