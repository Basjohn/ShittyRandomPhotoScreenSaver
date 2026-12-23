import QtQuick

// Mandatory retained artwork primitive for dynamic artwork surfaces.
//
// Source replacement is a two-buffer, readiness-gated fade-in. The currently
// displayed texture stays untouched until the incoming Image reports Ready, so a
// provider/source change can never expose an empty frame while the next texture
// decodes. Rapid source churn is coalesced by replacing only the inactive buffer;
// the visible buffer remains stable. No Timer, polling loop or steady-state
// animation exists: work begins only from source/status events and stops after the
// short transition. The inactive Image has an empty source at idle, so it retains
// no second artwork texture between transitions.
Item {
    id: fadeImage

    property string source: ""
    property int fillMode: Image.PreserveAspectCrop
    property bool asynchronous: true
    property bool cache: true
    property int fadeOutDuration: 280
    // Which part of a picture that is taller than its place stays in view: 0.0 its top, 0.5 its middle (a cover, an
    // album, an icon), 1.0 its foot. Faces stand in the upper third of a press picture, so feeds hold it higher.
    property real cropHold: 0.5
    property int fadeInDuration: 520

    property string _displayedSource: ""
    property string _pendingSource: ""
    property string _sourceA: ""
    property string _sourceB: ""
    property int _activeIndex: 0
    property bool _componentReady: false

    // Dynamic artwork may be rounded by a caller-owned mask, but neither buffer
    // may ever sample outside the caller-assigned artwork rectangle while scaled.
    // This is rectangular containment only; rounded clipping remains with the
    // presentation-owned mask so no shared radius/style authority is invented.
    clip: true

    readonly property int status: _pendingSource.length > 0
        ? _inactiveImage().status
        : (_displayedSource.length > 0 ? _activeImage().status : Image.Null)
    readonly property bool transitionVisible:
        _displayedSource.length > 0
        || _pendingSource.length > 0
        || fadeIn.running
        || fadeOut.running

    // How far the picture stands over its place, top and foot together, once it fills the width. At the middle the
    // Image's own centred crop does the work, exactly as before.
    function _overhang(image) {
        return fillMode === Image.PreserveAspectCrop && cropHold !== 0.5 && image.implicitWidth > 0
            ? Math.max(0.0, width * image.implicitHeight / image.implicitWidth - height) : 0.0
    }

    function _activeImage() {
        return _activeIndex === 0 ? imageA : imageB
    }

    function _inactiveImage() {
        return _activeIndex === 0 ? imageB : imageA
    }

    function _inactiveIndex() {
        return _activeIndex === 0 ? 1 : 0
    }

    function _sourceFor(index) {
        return index === 0 ? _sourceA : _sourceB
    }

    function _setSource(index, value) {
        if (index === 0)
            _sourceA = value
        else
            _sourceB = value
    }

    function _cancelIncoming() {
        fadeIn.stop()
        const index = _inactiveIndex()
        const incoming = _inactiveImage()
        incoming.opacity = 0.0
        _setSource(index, "")
        _pendingSource = ""
    }

    function _beginFadeInIfReady() {
        if (!_componentReady || _pendingSource.length === 0 || fadeOut.running)
            return

        const index = _inactiveIndex()
        const incoming = _inactiveImage()
        if (_sourceFor(index) !== _pendingSource || incoming.status !== Image.Ready)
            return
        if (fadeIn.running && fadeIn.target === incoming)
            return
        if (fadeImage.fadeInDuration <= 0) {
            incoming.opacity = 1.0
            _commitIncoming()
            return
        }

        fadeIn.stop()
        fadeIn.target = incoming
        fadeIn.from = incoming.opacity
        fadeIn.to = 1.0
        fadeIn.restart()
    }

    function _commitIncoming() {
        if (_pendingSource.length === 0)
            return

        const oldIndex = _activeIndex
        const newIndex = _inactiveIndex()
        const oldImage = _activeImage()
        const incoming = _inactiveImage()
        if (_sourceFor(newIndex) !== _pendingSource || incoming.status !== Image.Ready)
            return

        // Incoming is fully opaque here. Retire the old texture only after the
        // replacement has covered it, then make the incoming buffer authoritative.
        incoming.opacity = 1.0
        oldImage.opacity = 0.0
        _setSource(oldIndex, "")
        _displayedSource = _pendingSource
        _pendingSource = ""
        _activeIndex = newIndex
    }

    function _clearDisplayed() {
        const oldIndex = _activeIndex
        const active = _activeImage()
        active.opacity = 0.0
        _setSource(oldIndex, "")
        _displayedSource = ""
    }

    function _requestSource(value) {
        const requested = String(value || "")
        if (!_componentReady) {
            _pendingSource = requested
            return
        }

        if (requested === _displayedSource) {
            if (_pendingSource.length > 0)
                _cancelIncoming()
            if (fadeOut.running) {
                // A transient empty-source publication was withdrawn before the
                // visible texture retired. Recover opacity smoothly instead of
                // flashing the same artwork back to fully opaque.
                fadeOut.stop()
                const active = _activeImage()
                fadeIn.stop()
                fadeIn.target = active
                fadeIn.from = active.opacity
                fadeIn.to = 1.0
                fadeIn.restart()
            }
            return
        }

        // A newer non-empty source supersedes any in-flight incoming texture.
        // The active texture is never modified while the replacement decodes.
        if (requested.length > 0) {
            fadeOut.stop()
            fadeIn.stop()
            const index = _inactiveIndex()
            const incoming = _inactiveImage()
            incoming.opacity = 0.0
            _pendingSource = requested
            _setSource(index, requested)
            // Image.status is the sole readiness event. Do not sample status
            // synchronously here: a binding can still report Ready for the old
            // inactive source in the same turn that its URL is replaced.
            return
        }

        _cancelIncoming()
        if (_displayedSource.length === 0)
            return

        const active = _activeImage()
        fadeOut.stop()
        fadeOut.target = active
        fadeOut.from = active.opacity
        fadeOut.to = 0.0
        if (fadeImage.fadeOutDuration <= 0) {
            _clearDisplayed()
        } else {
            fadeOut.restart()
        }
    }

    onSourceChanged: _requestSource(source)
    Component.onCompleted: {
        _componentReady = true
        _requestSource(source)
    }

    Image {
        id: imageA
        readonly property real overhang: fadeImage._overhang(imageA)
        y: -overhang * fadeImage.cropHold
        width: fadeImage.width
        height: fadeImage.height + overhang
        source: fadeImage._sourceA
        fillMode: fadeImage.fillMode
        asynchronous: fadeImage.asynchronous
        cache: fadeImage.cache
        // The inactive buffer is always the incoming texture. Keep it above the
        // active texture so A->B and B->A both visibly fade instead of every
        // other replacement animating underneath an opaque sibling.
        z: fadeImage._activeIndex === 0 ? 0 : 1
        opacity: 0.0

        onStatusChanged: {
            if (status === Image.Ready)
                fadeImage._beginFadeInIfReady()
        }
    }

    Image {
        id: imageB
        readonly property real overhang: fadeImage._overhang(imageB)
        y: -overhang * fadeImage.cropHold
        width: fadeImage.width
        height: fadeImage.height + overhang
        source: fadeImage._sourceB
        fillMode: fadeImage.fillMode
        asynchronous: fadeImage.asynchronous
        cache: fadeImage.cache
        // Inverse of imageA: whichever sibling is inactive/incoming is the top
        // layer for the readiness-gated fade-in.
        z: fadeImage._activeIndex === 0 ? 1 : 0
        opacity: 0.0

        onStatusChanged: {
            if (status === Image.Ready)
                fadeImage._beginFadeInIfReady()
        }
    }

    NumberAnimation {
        id: fadeIn
        property: "opacity"
        duration: fadeImage.fadeInDuration
        easing.type: Easing.InOutSine
        onFinished: fadeImage._commitIncoming()
    }

    NumberAnimation {
        id: fadeOut
        property: "opacity"
        duration: fadeImage.fadeOutDuration
        easing.type: Easing.InOutSine
        onFinished: fadeImage._clearDisplayed()
    }
}
