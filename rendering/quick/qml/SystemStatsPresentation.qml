import QtQuick
import "SystemStatsRowOrder.js" as RowOrder

OverlayWidget {
    id: statsRoot
    objectName: "systemStatsPresentation"


    required property var systemStatsModel
    // Use the *existing shared* authored-root uniform transform continuously.
    // The CUSTOM owner supplies a logical content_extent for side-axis reflow;
    // it matches the painted root when the gesture is an axis-only resize.
    // Only corner/wheel changes the ratio of outer to logical dimensions.
    // Guessing gesture type from two changing dimensions made an ordinary
    // vertical resize intermittently switch the entire scene scale on/off.
    uniformScaleTransform: true
    preferredContentWidth: systemStatsModel.authoredWidth
    preferredContentHeight: cardHeight

    // The GPU row is there only while the GPU is read. Its place is kept while the first reading is awaited. When it goes
    // for good it fades and the rows after it close up; the card gives the height back when that is over. Where it
    // shares a height that stays (a box the user made, or fewer other rows than the authored card holds) the rows share
    // it anew. A box too low for every row drops them from the end (``paintedMetricCount``).
    property real gpuPresence: systemStatsModel.gpuShown ? 1.0 : 0.0
    Behavior on gpuPresence {
        enabled: statsRoot.visible                  // a card nobody sees yet is as it will be shown
        NumberAnimation {
            duration: 420
            easing.type: Easing.OutCubic
        }
    }
    property real gpuPlace: systemStatsModel.gpuPlaceKept ? 1.0 : 0.0
    Behavior on gpuPlace {
        enabled: statsRoot.visible
        NumberAnimation {
            duration: 420
            easing.type: Easing.OutCubic
        }
    }
    readonly property bool gpuRowHeld: gpuPlace > 0.0
    readonly property bool gpuSharesHeight: systemStatsModel.contentExtentHeld
        || systemStatsModel.enabledMetricCount < systemStatsModel.metricCapacity
    // How much of its place the GPU row has given to the others' height.
    readonly property real gpuPlaceGiven: gpuRowHeld && gpuSharesHeight && systemStatsModel.enabledMetricCount > 0
        ? 1.0 - gpuPlace : 0.0
    // Nothing to show: no row is chosen, or the GPU's alone and no card can be read. The card is then as low as the one
    // line that says so. While the GPU's first reading is awaited its place is kept, so the line never flashes past; if
    // none comes the card gets low as that place goes. A box the user made stays theirs: the card stands low at its top,
    // fills it in Edit, and has it again when a row is chosen.
    readonly property bool noOtherRow: systemStatsModel.enabledMetricCount === 0
    property real boxInEdit: systemStatsModel.contentExtentHeld && customLayoutInputBlocked ? 1.0 : 0.0
    Behavior on boxInEdit {
        enabled: statsRoot.visible && statsRoot.noOtherRow
        NumberAnimation {
            duration: 420
            easing.type: Easing.OutCubic
        }
    }
    readonly property real lowness: noOtherRow ? (1.0 - gpuPlace) * (1.0 - boxInEdit) : 0.0
    heldAtTop: noOtherRow
    readonly property real lowHeight: {
        const line = metricAreaTop + emptyLine.height
        const header = headerFrame.height * headerFrame.scale
        if (headerFrame.customAnchor.startsWith("bottom"))
            return line + 13.0 + header + 14.0
        return Math.max(line, headerFrame.y + header, headerSeparator.y + headerSeparator.height)
            + 16.0 + 2.0 * cardPadding
    }
    function lowered(height) { return height + (lowHeight - height) * lowness }
    // The height for the rows shown: the authored one holds ``metricCapacity``.
    readonly property real rowsHeight: lowered(systemStatsModel.baseAuthoredHeight + systemStatsModel.extraRowHeight
        * Math.max(0.0, metricShares - systemStatsModel.metricCapacity))
    readonly property real cardHeight: systemStatsModel.contentExtentHeld
        ? lowered(systemStatsModel.authoredHeight) : rowsHeight

    // Three CUSTOM edit roles: header, separator and one metric stack. The
    // repeated metric internals remain authored QML, not separately movable
    // ghost targets: moving the stack moves every enabled panel together.
    readonly property real childNormalizationWidth: systemStatsModel.baseAuthoredWidth
    readonly property real childNormalizationHeight: systemStatsModel.baseAuthoredHeight
    readonly property var childGeometry: systemStatsModel.customChildGeometry
    function childRecord(roleId) {
        return childGeometry ? childGeometry[roleId] : null
    }
    function childWidthScale(roleId) {
        const value = childRecord(roleId)
        return value && value.width_scale !== undefined ? Number(value.width_scale) : 1.0
    }
    function childHeightScale(roleId) {
        const value = childRecord(roleId)
        return value && value.height_scale !== undefined ? Number(value.height_scale) : 1.0
    }
    function childOffsetX(roleId) {
        const value = childRecord(roleId)
        return (value && value.x_offset !== undefined ? Number(value.x_offset) : 0.0)
            * childNormalizationWidth
    }
    function childOffsetY(roleId) {
        const value = childRecord(roleId)
        return (value && value.y_offset !== undefined ? Number(value.y_offset) : 0.0)
            * childNormalizationHeight
    }
    function childAlignment(roleId, fallback) {
        const value = childRecord(roleId)
        return value && value.alignment !== undefined
            ? String(value.alignment) : String(fallback || "left")
    }
    readonly property bool headerFlipped: childAlignment("header", "left") === "right"
    function childAnchor(roleId) {
        const value = childRecord(roleId)
        return value && value.anchor !== undefined ? String(value.anchor) : ""
    }

    readonly property int visibleMetricCount: systemStatsModel.enabledMetricCount + (gpuRowHeld ? 1 : 0)
    // The same count while the GPU row gives its place away or takes it: a part of a row.
    readonly property real metricShares: visibleMetricCount - gpuPlaceGiven
    readonly property real metricAreaTop: 88.0
    readonly property real metricAreaBottomMargin: 18.0
    readonly property real canonicalMetricGap: visibleMetricCount > 1
        ? Math.min(16.0, 9.0 + Math.max(0.0, statsRoot.cardHeight - statsRoot.rowsHeight) * 0.018)
        : 0.0
    // The single metric-stack resize scales panel height AND inter-panel gaps.
    // Its painted bottom now follows the handle exactly instead of lagging
    // whenever the source owner changes height_scale.
    readonly property real metricGap: canonicalMetricGap * childHeightScale("metric_panels")
    readonly property real canonicalMetricPanelWidth: Math.max(
        1.0, statsRoot.systemStatsModel.authoredWidth - 32.0
    )
    // Y-only contraction never changes an admitted panel's authored height.
    // Preserve a stable panel step through hide/reveal, but retain the normal
    // expansion behaviour when the whole logical card is made taller. A card with few rows has tall ones: where not
    // even the first has room it takes the room there is, so a card with a row chosen always shows one.
    readonly property real canonicalMetricPanelHeight: visibleMetricCount > 0
        ? Math.max(58.0, Math.min((metricContentPaintBottom - representativePanelY) / childHeightScale("metric_panels"),
            (Math.max(statsRoot.rowsHeight, statsRoot.cardHeight) - metricAreaTop - metricAreaBottomMargin
            - statsRoot.cardPadding - canonicalMetricGap * (metricShares - 1.0))
            / metricShares))
        : 0.0
    readonly property real metricPanelWidth: canonicalMetricPanelWidth
        * childWidthScale("metric_panels")
    readonly property real metricPanelHeight: canonicalMetricPanelHeight
        * childHeightScale("metric_panels")
    readonly property real metricPanelX: 16.0 + childOffsetX("metric_panels")
    readonly property real metricPanelYOffset: childOffsetY("metric_panels")
    readonly property real metricStep: metricPanelHeight + metricGap
    readonly property real representativePanelY: metricAreaTop + metricPanelYOffset
    // The parent/custom owner may shorten the authored content extent without
    // changing which metrics the user chose to monitor. Admit complete painted
    // cards, in their existing order, only while they fit the card's Y rail.
    // Never use this painted subset to recompute panel height/step: that would
    // turn a visibility edge into a resize feedback loop and jump the handles.
    // The shared OverlayCard owns the content padding: metric panel/role y
    // positions are local to its inset content area, while the root-boundary
    // comparison uses outer-card coordinates. Do not compare those spaces
    // without projecting through the card inset (8px at the authored theme).
    // At authored size, all four panels must still fit inside the real lower
    // boundary; Y-only contraction then sheds whole panels without scaling.
    readonly property real metricPaintBottom:
        statsRoot.cardHeight - statsRoot.metricAreaBottomMargin
    readonly property real metricContentPaintBottom:
        metricPaintBottom - statsRoot.cardPadding
    readonly property real authoredMetricStackHeight: visibleMetricCount > 0
        ? visibleMetricCount * metricPanelHeight
            + Math.max(0, visibleMetricCount - 1) * metricGap - gpuPlaceGiven * metricStep
        : 0.0
    // The rows that are there, top to bottom, and how many of them fit from the top.
    readonly property var heldRows: systemStatsModel.rowOrder.filter(id => id !== "gpu" || gpuRowHeld)
    readonly property int paintedMetricCount: {
        if (visibleMetricCount === 0 || metricPanelHeight < 50.0
                || representativePanelY < -0.01)
            return 0
        let count = 0
        for (const id of heldRows) {
            const bottom = rowY(id) + metricPanelHeight * rowShare(id)
            if (bottom > metricContentPaintBottom + 0.01)
                break
            ++count
        }
        return count
    }
    function rowY(id) {
        return representativePanelY + RowOrder.before(systemStatsModel.rowOrder, id, gpuPlace) * metricStep
    }
    // The GPU's row gives its place away as the others close up; with no other row there is nothing to close up.
    function rowShare(id) { return id === "gpu" && systemStatsModel.enabledMetricCount > 0 ? gpuPlace : 1.0 }
    // A row there was no room for beside the GPU's comes out from under the card's lower edge as that one leaves, and
    // goes back there: how much of it is in view, and how strongly. 0 for a row that has its room, or never gets it.
    function emergingShare(id) {
        if (gpuPlace <= 0.0 || gpuPlace >= 1.0 || id === "gpu" || paintedRow(id) || paintedMetricCount === 0)
            return 0.0
        const over = rowY(id) + metricPanelHeight - metricContentPaintBottom
        return over - gpuPlace * metricStep > 0.01 ? 0.0 : Math.max(0.0, 1.0 - over / metricPanelHeight)
    }
    function paintedRow(id) {
        const place = heldRows.indexOf(id)
        return place >= 0 && place < paintedMetricCount
    }
    // The edit surface is a continuously bounded portion of the requested
    // full stack. Its height does not jump when an entire trailing panel is
    // hidden, so the same drag can expand the stack to reveal it again.
    readonly property real visibleMetricStackHeight: Math.max(0.0, Math.min(
        authoredMetricStackHeight, metricContentPaintBottom - representativePanelY
    ))

    // Keep only useful, physically meaningful Edit surfaces. The metric role
    // covers the ENTIRE stack of enabled cards, including their shared gaps.
    // Neither sample changes nor edit motion instantiate per-row proxy roles.
    customEditableChildRoles: [
        {
            "roleId": "header",
            "normalizationTarget": statsRoot,
            "target": headerFrame,
            "semanticCornerInsetX": 16.0,
            "semanticCornerInsetY": 14.0,
            "semanticInsetUsesUniformCard": true
        },
        {
            "roleId": "header_separator",
            "normalizationTarget": statsRoot,
            "target": headerSeparatorEditTarget,
            "occupiedTarget": headerSeparator
        },
        {
            "roleId": "metric_panels",
            "normalizationTarget": statsRoot,
            "target": customMetricPanelRoleTarget
        }
    ]

    BrandedHeader {

        materialCard: statsRoot

        materialMode: statsRoot.cardHeaderSurfaceMode

        materialOpacityAdjust: statsRoot.cardHeaderSurfaceOpacityAdjust
        id: headerFrame
        frameObjectName: "systemStatsHeaderFrame"
        logoObjectName: "systemStatsToolsIcon"
        textObjectName: "systemStatsHeaderText"
        transformOrigin: Item.TopLeft
        scale: statsRoot.childWidthScale("header")
        readonly property string customAnchor: statsRoot.childAnchor("header")
        property real customEditPlacementCompensationX: customAnchor.length > 0
                || statsRoot.headerFlipped
            ? x - (16.0 + statsRoot.childOffsetX("header")) : 0.0
        property real customEditPlacementCompensationY: customAnchor.length > 0
            ? y - (14.0 + statsRoot.childOffsetY("header")) : 0.0
        x: customAnchor.endsWith("right")
            ? statsRoot.systemStatsModel.authoredWidth - 16.0 - width * scale
            : (customAnchor.endsWith("left")
                ? 16.0
                : (statsRoot.headerFlipped
                    ? statsRoot.systemStatsModel.authoredWidth - 16.0 - width * scale
                    : 16.0) + statsRoot.childOffsetX("header"))
        y: customAnchor.startsWith("bottom")
            ? statsRoot.cardHeight - 14.0 - height * scale
            : (customAnchor.startsWith("top")
                ? 14.0 : 14.0 + statsRoot.childOffsetY("header"))
        contentReversed: statsRoot.childAlignment("header", "left") === "right"
        label: statsRoot.systemStatsModel.headerText
        logoSource: statsRoot.systemStatsModel.iconSource
        logoTintEnabled: true
        logoTintColor: statsRoot.systemStatsModel.cpuAccentColor
        fillColor: statsRoot.systemStatsModel.headerFillColor
        borderColor: statsRoot.systemStatsModel.headerBorderColor
        borderWidth: statsRoot.scaleAwareHeaderStrokeWidth(
            statsRoot.systemStatsModel.headerBorderWidth
        )
        textColor: statsRoot.systemStatsModel.headerTextColor
        fontFamily: statsRoot.systemStatsModel.fontFamily
        textShadowEnabled: statsRoot.systemStatsModel.textShadowEnabled
        textShadowSoft: statsRoot.systemStatsModel.textShadowSoft
        textShadowColor: statsRoot.systemStatsModel.textShadowColor
        textShadowOffsetX: statsRoot.systemStatsModel.textShadowOffsetX
        textShadowOffsetY: statsRoot.systemStatsModel.textShadowOffsetY
        shadowEnabled: statsRoot.cardShadowEnabled
        shadowColor: Qt.rgba(
            statsRoot.cardShadowColor.r,
            statsRoot.cardShadowColor.g,
            statsRoot.cardShadowColor.b,
            statsRoot.cardShadowColor.a * 0.42
        )
        shadowBlur: Math.max(2.0, Math.min(6.0, statsRoot.cardShadowBlur * 0.25))
        shadowOffsetX: statsRoot.cardShadowOffsetX * 1.15
        shadowOffsetY: statsRoot.cardShadowOffsetY * 1.15
    }

    Rectangle {
        id: headerSeparator
        objectName: "systemStatsHeaderSeparator"
        x: 16.0 + statsRoot.childOffsetX("header_separator")
        y: 75.0 + statsRoot.childOffsetY("header_separator")
        width: Math.max(1.0, (statsRoot.systemStatsModel.authoredWidth - 32.0)
            * statsRoot.childWidthScale("header_separator"))
        height: Math.max(0.5, statsRoot.scaleAwareStrokeWidth(1.0)
            * statsRoot.childHeightScale("header_separator"))
        color: statsRoot.systemStatsModel.metricBorderColor
    }

    Item {
        id: headerSeparatorEditTarget
        objectName: "systemStatsHeaderSeparatorEditTarget"
        visible: headerSeparator.visible
        enabled: false
        x: headerSeparator.x
        y: headerSeparator.y - (height - headerSeparator.height) / 2.0
        width: headerSeparator.width
        height: Math.max(6.0, headerSeparator.height)
    }

    component MetricPanel: SystemStatsRow {
        required property string rowId
        readonly property real emerging: statsRoot.emergingShare(rowId)
        systemStatsModel: statsRoot.systemStatsModel
        x: statsRoot.metricPanelX
        y: statsRoot.rowY(rowId)
        width: statsRoot.metricPanelWidth
        rowHeight: statsRoot.metricPanelHeight
        rowShare: emerging > 0.0 ? emerging : statsRoot.rowShare(rowId)
        opacity: emerging > 0.0 ? Math.min(emerging, 1.0 - statsRoot.gpuPlace) : 1.0
        visible: statsRoot.paintedRow(rowId) || emerging > 0.0
        flipped: statsRoot.headerFlipped
        strokeWidth: statsRoot.scaleAwareStrokeWidth(1.0)
    }

    MetricPanel {
        id: cpuPanel
        objectName: "systemStatsCpuPanel"
        objectPrefix: "systemStatsCpu"
        rowId: "cpu"
        metricLabel: "CPU LOAD"
        metricValue: statsRoot.systemStatsModel.cpuValue
        metricDetail: statsRoot.systemStatsModel.cpuDetail
        metricPercent: statsRoot.systemStatsModel.cpuPercent
        accentColor: statsRoot.systemStatsModel.cpuAccentColor
    }

    MetricPanel {
        id: gpuPanel
        objectName: "systemStatsGpuPanel"
        objectPrefix: "systemStatsGpu"
        rowId: "gpu"
        // Alone it is gone before the card is too low for it, and the line comes after it.
        opacity: statsRoot.noOtherRow
            ? Math.min(statsRoot.gpuPresence, Math.max(0.0, statsRoot.gpuPlace - 0.2) / 0.8) : statsRoot.gpuPresence
        visible: statsRoot.gpuRowHeld && statsRoot.paintedRow(rowId)
        metricLabel: "GPU LOAD"
        metricValue: statsRoot.systemStatsModel.gpuValue
        metricDetail: statsRoot.systemStatsModel.gpuDetail
        metricPercent: statsRoot.systemStatsModel.gpuPercent
        accentColor: statsRoot.systemStatsModel.gpuAccentColor

        // Passive, and live only while the pointer is the card's to use (Interaction Mode, Ctrl), as its glow is.
        HoverHandler {
            id: gpuHover
            enabled: statsRoot.widgetGlowAdmitted && !statsRoot.customLayoutInputBlocked
            blocking: false
        }
    }

    MetricPanel {
        id: ramPanel
        objectName: "systemStatsRamPanel"
        objectPrefix: "systemStatsRam"
        rowId: "memory"
        metricLabel: "MEMORY"
        metricValue: statsRoot.systemStatsModel.ramValue
        metricDetail: statsRoot.systemStatsModel.ramDetail
        metricPercent: statsRoot.systemStatsModel.ramPercent
        accentColor: statsRoot.systemStatsModel.ramAccentColor
    }

    MetricPanel {
        id: uptimePanel
        objectName: "systemStatsUptimePanel"
        objectPrefix: "systemStatsUptime"
        rowId: "uptime"
        metricLabel: "UPTIME"
        metricValue: statsRoot.systemStatsModel.uptimeValue
        metricDetail: statsRoot.systemStatsModel.uptimeDetail
        metricPercent: 0.0
        accentColor: statsRoot.systemStatsModel.uptimeAccentColor
        showTrack: false
    }

    MetricPanel {
        id: networkPanel
        objectName: "systemStatsNetworkPanel"
        objectPrefix: "systemStatsNetwork"
        rowId: "network"
        metricLabel: "NETWORK"
        metricValue: statsRoot.systemStatsModel.networkValue
        metricDetail: statsRoot.systemStatsModel.networkDetail
        metricPercent: 0.0
        accentColor: statsRoot.systemStatsModel.networkAccentColor
        showTrack: false
    }

    // Nothing to show, in the words and the ink of a row's small print.
    ShadowedText {
        id: emptyLine
        objectName: "systemStatsEmptyLine"
        x: 18.0
        y: statsRoot.metricAreaTop
        width: Math.max(1.0, statsRoot.systemStatsModel.authoredWidth - 36.0 - 2.0 * statsRoot.cardPadding)
        height: Math.ceil(implicitHeight)
        visible: opacity > 0.0
        opacity: statsRoot.noOtherRow ? Math.max(0.0, 1.0 - statsRoot.gpuPlace / 0.2) : 0.0
        text: statsRoot.systemStatsModel.emptyText
        color: statsRoot.systemStatsModel.mutedTextColor
        font.family: statsRoot.systemStatsModel.fontFamily
        font.pointSize: statsRoot.systemStatsModel.fontSize * 0.70
        horizontalAlignment: statsRoot.headerFlipped ? Text.AlignRight : Text.AlignLeft
        elide: Text.ElideRight
        shadowEnabled: statsRoot.systemStatsModel.textShadowEnabled
        shadowSoft: statsRoot.systemStatsModel.textShadowSoft
        shadowColor: statsRoot.systemStatsModel.textShadowColor
        shadowOffsetX: statsRoot.systemStatsModel.textShadowOffsetX
        shadowOffsetY: statsRoot.systemStatsModel.textShadowOffsetY
        inkOpacity: 1.0
    }

    // What the GPU row's number means, with the clock and the watts of the moment: inside the card, over the rows after
    // its own, over those before it where there is no room below, and under the number where it is the only row.
    Rectangle {
        id: gpuTip
        objectName: "systemStatsGpuTip"
        z: 10
        enabled: false
        visible: gpuPanel.visible && statsRoot.systemStatsModel.gpuShown && opacity > 0.0
        opacity: gpuHover.hovered ? 1.0 : 0.0
        Behavior on opacity {
            SequentialAnimation {
                PauseAnimation { duration: gpuHover.hovered ? 450 : 0 }
                NumberAnimation { duration: 180 }
            }
        }
        x: statsRoot.metricPanelX + 10.0
        readonly property real underRow: gpuPanel.y + gpuPanel.height + 6.0
        readonly property real overRow: gpuPanel.y - height - 6.0
        readonly property real lowest: statsRoot.metricContentPaintBottom - height
        y: underRow <= lowest ? underRow : overRow >= 14.0 ? overRow
            : Math.max(0.0, Math.min(gpuPanel.y + gpuPanel.textBottom + 6.0, lowest))
        width: Math.max(1.0, statsRoot.metricPanelWidth - 20.0)
        height: gpuTipText.implicitHeight + 20.0
        radius: 8.0
        color: Qt.rgba(statsRoot.systemStatsModel.tipSurfaceColor.r, statsRoot.systemStatsModel.tipSurfaceColor.g,
                       statsRoot.systemStatsModel.tipSurfaceColor.b, 1.0)
        border.color: statsRoot.systemStatsModel.tipBorderColor
        border.width: statsRoot.scaleAwareStrokeWidth(1.0)

        ThemedText {
            id: gpuTipText
            x: 12.0
            y: 10.0
            width: Math.max(1.0, parent.width - 24.0)
            text: statsRoot.systemStatsModel.gpuTip
            color: statsRoot.systemStatsModel.tipTextColor
            sourceFont.family: statsRoot.systemStatsModel.fontFamily
            sourceFont.pointSize: statsRoot.systemStatsModel.fontSize * 0.70
            wrapMode: Text.WordWrap
        }
    }

    // Exactly ONE Edit target for the stack. It follows the authored stack
    // continuously up to the card's Y paint boundary; complete trailing panels
    // shed when the remaining area cannot contain them. The reserved edit area
    // stays continuous so a resize can reveal those panels without handle jumps.
    Item {
        id: customMetricPanelRoleTarget
        objectName: "systemStatsCustomMetricPanelRoleTarget"
        visible: statsRoot.paintedMetricCount > 0
        enabled: false
        x: statsRoot.metricPanelX
        y: statsRoot.representativePanelY
        width: statsRoot.metricPanelWidth
        height: statsRoot.visibleMetricStackHeight
    }
}
