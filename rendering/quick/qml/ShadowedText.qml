import QtQuick

// Presentation-only text with the surviving SRPSS text-shadow semantic: a
// retained duplicate glyph drawn behind the main text at a signed offset, with
// its own color/alpha. The explicit global light-palette modifier filters only
// that retained shadow glyph. The foreground, signed displacement and alpha
// stay authored. Dark/hard shadows create no layer/effect instance.
// The signed offset is resolved from the global shadow direction in Python
// before it reaches this component. This is a shared E4 primitive and exposes
// only explicit presentation properties.
Item {
    id: shadowedText
    objectName: "shadowedText"

    property string text: ""
    property int textFormat: Text.AutoText
    property font font
    // A standalone primitive keeps its supplied font; production factories
    // supply one generation-scoped semantic typography adapter.
    readonly property font effectiveFont: typeof widgetThemeTypography !== "undefined" && widgetThemeTypography.light
        ? widgetThemeTypography.adjustedFont(shadowedText.font) : shadowedText.font
    // No larger than this is it drawn (0: no bound); ``effectiveFont`` stays the font it was given, for its caller's
    // measures.
    property real largestPixelSize: 0.0
    readonly property font drawnFont: {
        if (largestPixelSize <= 0.0 || effectiveFont.pixelSize <= largestPixelSize)
            return effectiveFont
        return Qt.font({"family": effectiveFont.family, "weight": effectiveFont.weight, "italic": effectiveFont.italic,
                        "letterSpacing": effectiveFont.letterSpacing,
                        "pixelSize": Math.max(1, Math.floor(largestPixelSize))})
    }
    // The letters alone: their shape, and in ``fontInfo`` the size they are drawn at once fitted.
    property alias glyphs: mainText
    property color color: "#ffffffff"
    property int horizontalAlignment: Text.AlignLeft
    property int verticalAlignment: Text.AlignTop
    property bool wrap: false
    // Also break inside a word when one word is wider than the line, so a long
    // name shrinks and wraps instead of spilling past its box.
    property bool breakLongWords: false
    property int elide: Text.ElideNone
    property int fontSizeMode: Text.FixedSize
    // The smallest it is fitted to, for a font given in points or in pixels.
    property real minimumPointSize: 6.0
    property int minimumPixelSize: 12
    property int maximumLineCount: 2147483647
    // Room kept free inside the box at either side, for a neighbour that stands in the text's lane (the game's cover
    // over an achievement's title). The box itself, its alignment and what Edit maps stay the caller's.
    property real laneInsetLeft: 0.0
    property real laneInsetRight: 0.0
    readonly property real laneWidth: Math.max(0.0, width - laneInsetLeft - laneInsetRight)

    property bool shadowEnabled: true
    property bool shadowSoft: false
    property color shadowColor: "#96000000"
    // Signed offsets: negative values move the shadow up/left and must not clip.
    property real shadowOffsetX: 0.0
    property real shadowOffsetY: 2.0
    // The light-theme soft shadow sits at half the authored offset (Contracts: Shadow authority); its blur
    // still sizes from the authored offset. Dark/hard shadows keep the full offset.
    readonly property real shadowOffsetScale: shadowSoft ? 0.5 : 1.0

    // Card surface materials (Docs/Architecture/Card_Surface_Materials.md, 3.3). On a card
    // whose material is active the card's own legibility panel (its whole face, up to the
    // border) holds the contrast floor, so a run adds no plate of its own;
    // it only drops the light-theme soft halo, which goes muddy over a colourful blur.
    // Normal cards: nothing changes.
    function _findSurfaceCard(item) {
        for (var candidate = item; candidate; candidate = candidate.parent) {
            if (candidate.surfaceMaterialActive !== undefined)
                return candidate
        }
        return null
    }
    readonly property Item surfaceCard: _findSurfaceCard(shadowedText.parent)
    readonly property bool onSurfaceMaterial: surfaceCard !== null && surfaceCard.surfaceMaterialActive
    // On a material card (every theme, 1B.8 M2b) a run that misses its ratio has its own ink
    // corrected at its real alpha (the card's surfaceInkSolution); a run that reads keeps
    // exactly the authored colour, as on Normal. A run whose own opacity keeps even the ink's
    // pole from reading takes a text-local plate.
    // The opacity the ink is solved at: the run's steady opacity. A run that crossfades its own
    // opacity (RefreshStateGlyph's twins) passes its resting value, so a fade neither re-solves
    // the ink every frame nor loads and drops a plate part-way through.
    property real inkOpacity: opacity
    // The further fill this run sits on inside its card (a System Stats metric panel, a Feed or
    // Friend Pulse tile, a Games You Follow story, an Achievement capsule): the ink is judged
    // where the run actually sits, so a run that reads there keeps its authored colour. Each
    // such fill names its LegibilityRow on the run's ancestor chain as `textLegibilityRow`; the
    // row carries the fill (`underlayColor`) and the run colours it holds to their floor, and
    // the ink is judged on that fill with the row's lift (SurfaceContrast.underlaidPoles).
    function _findLegibilityRow(item, card) {
        for (var candidate = item; candidate && candidate !== card; candidate = candidate.parent) {
            if (candidate.textLegibilityRow !== undefined)
                return candidate.textLegibilityRow
        }
        return null
    }
    readonly property Item legibilityRow: _findLegibilityRow(shadowedText.parent, surfaceCard)
    readonly property color underlayColor: legibilityRow ? legibilityRow.underlayColor : "transparent"
    readonly property var _underlay: legibilityRow === null ? null : {
        "color": legibilityRow.underlayColor,
        "rowColors": legibilityRow.active
            ? [legibilityRow.primaryColor, legibilityRow.secondaryColor, legibilityRow.tertiaryColor] : [],
        "rowFloor": legibilityRow.pixelSize < 18.0 ? 4.5 : 3.0
    }
    readonly property real _pixelSize: effectiveFont.pixelSize > 0 ? effectiveFont.pixelSize
        : effectiveFont.pointSize * 96.0 / 72.0
    readonly property var _inkSolution: onSurfaceMaterial
        && typeof surfaceCard.surfaceInkSolution === "function"
        ? surfaceCard.surfaceInkSolution(shadowedText.color, shadowedText.inkOpacity, _pixelSize < 18.0,
                                         shadowedText._underlay) : null
    readonly property color inkColor: _inkSolution === null ? shadowedText.color
        : Qt.rgba(_inkSolution[0], _inkSolution[1], _inkSolution[2], _inkSolution[3])
    readonly property bool inkNeedsPlate: _inkSolution !== null && !_inkSolution[4]

    function _offsetInCard(card) {
        var x = 0.0
        var y = 0.0
        for (var item = shadowedText; item && item !== card; item = item.parent) {
            x += item.x
            y += item.y
        }
        return Qt.point(x, y)
    }

    clip: false
    implicitWidth: mainText.implicitWidth
    implicitHeight: mainText.implicitHeight

    Component {
        id: softShadowEffect
        SoftShadowEffect {
            objectName: "shadowedTextSoftEffect"
            softOffsetX: shadowedText.shadowOffsetX
            softOffsetY: shadowedText.shadowOffsetY
        }
    }

    Text {
        id: shadowGlyph
        objectName: "shadowedTextShadow"
        width: shadowedText.laneWidth
        height: shadowedText.height
        x: shadowedText.laneInsetLeft + shadowedText.shadowOffsetX * shadowedText.shadowOffsetScale
        y: shadowedText.shadowOffsetY * shadowedText.shadowOffsetScale
        visible: shadowedText.shadowEnabled
            && !(shadowedText.shadowSoft && shadowedText.onSurfaceMaterial)
        layer.enabled: shadowedText.shadowEnabled && shadowedText.shadowSoft
            && !shadowedText.onSurfaceMaterial
        layer.effect: shadowedText.shadowSoft ? softShadowEffect : null
        // Only the diffuse shadow capture is downsampled. Main glyphs retain
        // their native full-resolution text renderer and all logical geometry.
        layer.textureSize: shadowedText.shadowSoft
            ? Qt.size(Math.max(1, Math.ceil(width * Screen.devicePixelRatio * 0.5)),
                      Math.max(1, Math.ceil(height * Screen.devicePixelRatio * 0.5)))
            : Qt.size(0, 0)
        layer.smooth: true
        text: shadowedText.text
        textFormat: shadowedText.textFormat
        font: shadowedText.drawnFont
        color: shadowedText.shadowColor
        horizontalAlignment: shadowedText.horizontalAlignment
        verticalAlignment: shadowedText.verticalAlignment
        wrapMode: !shadowedText.wrap ? Text.NoWrap
            : shadowedText.breakLongWords ? Text.WrapAtWordBoundaryOrAnywhere : Text.WordWrap
        elide: shadowedText.elide
        fontSizeMode: shadowedText.fontSizeMode
        minimumPointSize: shadowedText.minimumPointSize
        minimumPixelSize: shadowedText.minimumPixelSize
        maximumLineCount: shadowedText.maximumLineCount
        z: 0
    }

    // Text-local plate (Card_Surface_Materials.md 3.3), only for a run whose ink correction
    // cannot reach the floor (inkNeedsPlate: a run faded by its own opacity so far that even
    // its ink's pole cannot read). It hugs the painted text and draws only where the surface
    // under it misses the floor; never on Normal, on a run that reads, or on a run at opacity 0
    // (nothing to read: a crossfade's resting twin).
    Loader {
        id: inkPlate
        objectName: "shadowedTextInkPlate"
        // The plate fades in over `soft` px from its edge, so it extends that far beyond the
        // painted text: the glyphs sit on its full strength, its edge dissolves into the face.
        readonly property real soft: 5.0
        readonly property real pad: 2.0 + soft
        readonly property real paintedWidth: Math.min(mainText.contentWidth,
            shadowedText.laneWidth > 0 ? shadowedText.laneWidth : mainText.contentWidth)
        active: shadowedText.inkNeedsPlate && shadowedText.visible && shadowedText.inkOpacity > 0.0
            && paintedWidth > 0
        visible: active
        x: shadowedText.laneInsetLeft
            + (shadowedText.horizontalAlignment === Text.AlignRight ? shadowedText.laneWidth - paintedWidth
            : shadowedText.horizontalAlignment === Text.AlignHCenter ? (shadowedText.laneWidth - paintedWidth) / 2.0
            : 0.0) - pad
        y: -soft + 1.0
        width: paintedWidth + 2.0 * pad
        height: Math.min(mainText.contentHeight, shadowedText.height > 0 ? shadowedText.height
                                                                         : mainText.contentHeight) + 2.0 * soft - 2.0
        z: -1
        sourceComponent: TextLegibilityPlate {
            card: shadowedText.surfaceCard
            cardOrigin: {
                var origin = shadowedText._offsetInCard(shadowedText.surfaceCard)
                return Qt.point(origin.x + inkPlate.x, origin.y + inkPlate.y)
            }
            runColor: Qt.rgba(shadowedText.inkColor.r, shadowedText.inkColor.g, shadowedText.inkColor.b,
                              shadowedText.inkColor.a * shadowedText.inkOpacity)
            runPixelSize: shadowedText._pixelSize
            underlayColor: shadowedText.underlayColor
            radiusOverride: inkPlate.height / 2.0
            edgeSoftness: inkPlate.soft
            ownOpacity: shadowedText.inkOpacity
        }
    }

    Text {
        id: mainText
        objectName: "shadowedTextMain"
        x: shadowedText.laneInsetLeft
        width: shadowedText.laneWidth
        height: shadowedText.height
        text: shadowedText.text
        textFormat: shadowedText.textFormat
        font: shadowedText.drawnFont
        color: shadowedText.inkColor
        horizontalAlignment: shadowedText.horizontalAlignment
        verticalAlignment: shadowedText.verticalAlignment
        wrapMode: !shadowedText.wrap ? Text.NoWrap
            : shadowedText.breakLongWords ? Text.WrapAtWordBoundaryOrAnywhere : Text.WordWrap
        elide: shadowedText.elide
        fontSizeMode: shadowedText.fontSizeMode
        minimumPointSize: shadowedText.minimumPointSize
        minimumPixelSize: shadowedText.minimumPixelSize
        maximumLineCount: shadowedText.maximumLineCount
        z: 1
    }
}
