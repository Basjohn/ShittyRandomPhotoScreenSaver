import QtQuick
import QtQuick.Effects
import "SurfaceContrast.js" as SurfaceContrast

// Shared branded header pill used by ordinary and Steam-authored widgets.
// Geometry is intentionally fixed in authored pixels and therefore follows the
// owning widget's single retained scale transform.  The pill expands to its full
// logo + label width; header labels are never elided or clipped.
Item {
    id: header
    objectName: "brandedHeader"

    property string frameObjectName: "brandedHeaderFrame"
    property string logoObjectName: "brandedHeaderLogo"
    property string textObjectName: "brandedHeaderText"
    property string secondaryTextObjectName: "brandedHeaderSecondaryText"

    property string label: ""
    property string secondaryLabel: ""
    property url logoSource: ""
    property bool logoDesaturated: false
    property bool logoTintEnabled: false
    property color logoTintColor: "white"
    property bool interactionEnabled: false
    // CUSTOM child alignment may mirror the logo/label order without forking
    // this shared presentation primitive. The authored/default order remains
    // logo-left, label-right for every existing consumer.
    property bool contentReversed: false

    property color fillColor: "transparent"
    // The host ordinary widget owns the already-shared material backdrop.
    // This header only reuses it, independently of the card's own fill and
    // legibility panel. The global Normal override leaves old pixels untouched.
    property Item materialCard: null
    property string materialMode: "inherit"
    property real materialOpacityAdjust: 0.0
    readonly property color adjustedFlatFillColor: Qt.rgba(fillColor.r, fillColor.g, fillColor.b,
        SurfaceContrast.adjustedDensity(fillColor.a, materialOpacityAdjust))
    property color borderColor: "white"
    property real borderWidth: 1.0
    property color textColor: "white"
    property color secondaryTextColor: Qt.rgba(textColor.r, textColor.g, textColor.b, textColor.a * 0.72)
    property string fontFamily: "Inter"
    // Media established the accepted baseline: 20 pt family text * 0.82.
    // Keep the branded header itself family-invariant; whole-widget scaling owns
    // enlargement/shrinkage rather than per-widget font-size quirks.
    property real fontPointSize: 16.4
    property real secondaryFontPointSize: 10.5
    // Optional metadata only. Primary branded labels remain unelided.
    property real secondaryMaximumWidth: 0.0

    property bool textShadowEnabled: true
    property bool textShadowSoft: false
    // The light-theme soft shadow sits at half the authored offset (Contracts: Shadow authority); its blur
    // still sizes from the authored offset. Dark/hard shadows keep the full offset.
    readonly property real textShadowOffsetScale: textShadowSoft ? 0.5 : 1.0
    property color textShadowColor: "#54000000"
    property real textShadowOffsetX: 2.0
    property real textShadowOffsetY: 2.0

    property bool shadowEnabled: true
    property color shadowColor: "#55000000"
    property real shadowBlur: 4.5
    property real shadowOffsetX: 4.6
    property real shadowOffsetY: 4.6

    signal activated()

    readonly property real horizontalPadding: 10.0
    readonly property real verticalPadding: 5.0
    readonly property real logoSize: 25.0
    readonly property real contentGap: 8.0
    readonly property real cornerRadius: 9.0

    readonly property real shadowExtendLeft: Math.max(0.0, -shadowOffsetX)
    readonly property real shadowExtendTop: Math.max(0.0, -shadowOffsetY)
    readonly property real shadowExtendRight: Math.max(0.0, shadowOffsetX)
    readonly property real shadowExtendBottom: Math.max(0.0, shadowOffsetY)

    implicitWidth: headerRow.implicitWidth + horizontalPadding * 2.0
    implicitHeight: Math.max(36.0, headerRow.implicitHeight + verticalPadding * 2.0)
    width: implicitWidth
    height: implicitHeight
    clip: false

    // Extension shadow: preserve shadow coverage at the opposite/top-left edge
    // instead of translating the entire shadow surface.  This mirrors the outer
    // card shadow contract while using the modest Media transport-bar profile.
    RectangularShadow {
        objectName: "brandedHeaderShadow"
        x: -header.shadowExtendLeft
        y: -header.shadowExtendTop
        width: header.width + header.shadowExtendLeft + header.shadowExtendRight
        height: header.height + header.shadowExtendTop + header.shadowExtendBottom
        visible: header.shadowEnabled
        color: header.shadowColor
        blur: header.shadowBlur
        radius: header.cornerRadius
        spread: 0.0
        offset: Qt.vector2d(0.0, 0.0)
        cached: true
        z: -1
    }

    Rectangle {
        id: frame
        objectName: header.frameObjectName
        anchors.fill: parent
        radius: header.cornerRadius
        color: headerMaterial.active ? "transparent" : header.adjustedFlatFillColor
        ChildMaterialSurface {
            id: headerMaterial
            objectName: "brandedHeaderMaterial"
            card: header.materialCard
            materialOverride: header.materialMode
            additionalOpacityAdjust: header.materialOpacityAdjust
            forceFlat: header.materialMode === "normal"
            fillColor: header.fillColor
            cornerRadius: frame.radius
            tintAlphaScale: 0.4
            // This is the header's own text-legibility panel, independent of
            // the parent card guard. Enabled for the material surface only;
            // Normal continues to render the original flat colour instead.
            legibilityPanel: !header.materialCard || header.materialCard.cardHeaderGuard !== false
        }
        border.color: headerHover.hovered && header.interactionEnabled
            ? (header.materialCard ? header.materialCard.hoverColor : "white") : header.borderColor
        border.width: header.borderWidth + (headerHover.hovered && header.interactionEnabled ? 0.5 : 0.0)
        clip: false
    }

    Row {
        id: headerRow
        anchors.centerIn: parent
        spacing: header.contentGap
        layoutDirection: header.contentReversed ? Qt.RightToLeft : Qt.LeftToRight

        Item {
            id: logoBox
            objectName: header.logoObjectName
            // Centre on the row like the text column; a Row otherwise top-aligns
            // the 25 px logo above a taller label (monograms sat ~3 px high).
            anchors.verticalCenter: parent.verticalCenter
            visible: header.logoSource.toString().length > 0
            width: visible ? header.logoSize : 0.0
            height: visible ? header.logoSize : 0.0

            // One retained layer effect owns both optional Gmail desaturation and
            // the logo's small directional shadow.  This avoids the old Gmail-only
            // effect path and avoids stacking a second effect just for the shadow.
            // When neither treatment is needed the image renders directly.
            Image {
                id: logoImage
                objectName: "brandedHeaderLogoImage"
                anchors.fill: parent
                source: header.logoSource
                sourceSize.width: Math.round(header.logoSize * 2.0)
                sourceSize.height: Math.round(header.logoSize * 2.0)
                fillMode: Image.PreserveAspectFit
                asynchronous: false
                cache: true
                layer.enabled: header.logoDesaturated || header.logoTintEnabled
                    || header.textShadowEnabled
                layer.effect: SoftShadowEffect {
                    softOffsetX: header.textShadowOffsetX
                    softOffsetY: header.textShadowOffsetY
                    blurEnabled: false
                    blur: 0.0
                    saturation: header.logoDesaturated ? -1.0 : 0.0
                    colorization: header.logoTintEnabled ? 1.0 : 0.0
                    colorizationColor: header.logoTintColor
                    shadowEnabled: header.textShadowEnabled
                    shadowColor: header.textShadowColor
                    shadowOpacity: 1.0
                    blurMax: header.textShadowSoft ? softBlurMax : 32
                    blurMultiplier: header.textShadowSoft ? softBlurMultiplier : 0.0
                    shadowBlur: header.textShadowSoft ? softBlur : 0.0
                    shadowHorizontalOffset: header.textShadowOffsetX * header.textShadowOffsetScale
                    shadowVerticalOffset: header.textShadowOffsetY * header.textShadowOffsetScale
                    autoPaddingEnabled: true
                }
            }
        }

        Column {
            id: textColumn
            anchors.verticalCenter: parent.verticalCenter
            spacing: 0.0

            ShadowedText {
                id: labelText
                objectName: header.textObjectName
                // Header labels are presentation chrome, not content metadata: one
                // shared all-caps language regardless of provider/source casing.
                text: header.label.toUpperCase()
                color: header.textColor
                font.family: header.fontFamily
                font.pointSize: header.fontPointSize
                font.bold: true
                verticalAlignment: Text.AlignVCenter
                elide: Text.ElideNone
                shadowEnabled: header.textShadowEnabled
                shadowSoft: header.textShadowSoft
                shadowColor: header.textShadowColor
                shadowOffsetX: header.textShadowOffsetX
                shadowOffsetY: header.textShadowOffsetY
            }

            ShadowedText {
                id: secondaryText
                objectName: header.secondaryTextObjectName
                visible: text.length > 0
                text: header.secondaryLabel
                color: header.secondaryTextColor
                font.family: header.fontFamily
                font.pointSize: header.secondaryFontPointSize
                width: header.secondaryMaximumWidth > 0.0
                    ? Math.min(implicitWidth, header.secondaryMaximumWidth) : implicitWidth
                verticalAlignment: Text.AlignVCenter
                elide: header.secondaryMaximumWidth > 0.0 ? Text.ElideRight : Text.ElideNone
                shadowEnabled: header.textShadowEnabled
                shadowSoft: header.textShadowSoft
                shadowColor: header.textShadowColor
                shadowOffsetX: header.textShadowOffsetX
                shadowOffsetY: header.textShadowOffsetY
            }
        }
    }

    HoverHandler {
        id: headerHover
        enabled: header.interactionEnabled
        blocking: false
        cursorShape: Qt.PointingHandCursor
    }

    TapHandler {
        enabled: header.interactionEnabled
        acceptedButtons: Qt.LeftButton
        onTapped: header.activated()
    }
}
