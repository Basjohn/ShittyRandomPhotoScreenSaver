import QtQuick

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

    // The GPU row is there only while the GPU is read, so it comes last. Its place is kept while the first reading is
    // awaited. Where it makes the card taller no other row moves: it fades, and the card gives the height back when the
    // fade is over. Where it shares a height that stays (a box the user made, or fewer other rows than the authored
    // card holds) the others take its place as it fades. A box too low for one row more never counts it.
    readonly property bool gpuFits: !systemStatsModel.contentExtentHeld
        || systemStatsModel.authoredHeight >= systemStatsModel.baseAuthoredHeight + systemStatsModel.extraRowHeight
            * Math.max(0, systemStatsModel.enabledMetricCount + 1 - systemStatsModel.metricCapacity) - 0.5
    property real gpuPresence: systemStatsModel.gpuShown && gpuFits ? 1.0 : 0.0
    Behavior on gpuPresence {
        enabled: statsRoot.visible                  // a card nobody sees yet is as it will be shown
        NumberAnimation {
            duration: 420
            easing.type: Easing.OutCubic
        }
    }
    property real gpuPlace: systemStatsModel.gpuPlaceKept && gpuFits ? 1.0 : 0.0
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
    // How much of its place the GPU row has given to the others.
    readonly property real gpuPlaceGiven: gpuRowHeld && gpuSharesHeight && systemStatsModel.enabledMetricCount > 0
        ? 1.0 - gpuPlace : 0.0
    // The height for the rows shown: the authored one holds ``metricCapacity``.
    readonly property real rowsHeight: systemStatsModel.baseAuthoredHeight + systemStatsModel.extraRowHeight
        * Math.max(0.0, (gpuFits ? metricShares : systemStatsModel.enabledMetricCount) - systemStatsModel.metricCapacity)
    readonly property real cardHeight: systemStatsModel.contentExtentHeld
        ? systemStatsModel.authoredHeight : rowsHeight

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
    // One family-authored left/right rail projection for the painted metric
    // internals. The only editable metric role is their common outer stack.
    // No mirror transforms, scene lookup, polling or second layout authority.
    function metricRoleX(roleId, panelWidth, roleWidth) {
        if (roleId === "metric_labels" || roleId === "metric_details")
            return headerFlipped ? panelWidth - 18.0 - roleWidth : 18.0
        if (roleId === "metric_values")
            return headerFlipped ? 16.0 : panelWidth - 16.0 - valueLaneWidth
        // Tracks remain a full-width authored rail in either orientation.
        return 18.0
    }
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
    // expansion behaviour when the whole logical card is made taller.
    readonly property real canonicalMetricPanelHeight: visibleMetricCount > 0
        ? Math.max(58.0, (Math.max(statsRoot.rowsHeight, statsRoot.cardHeight) - metricAreaTop - metricAreaBottomMargin
            - statsRoot.cardPadding - canonicalMetricGap * (metricShares - 1.0))
            / metricShares)
        : 0.0
    readonly property real metricPanelWidth: canonicalMetricPanelWidth
        * childWidthScale("metric_panels")
    readonly property real metricPanelHeight: canonicalMetricPanelHeight
        * childHeightScale("metric_panels")
    readonly property real metricPanelX: 16.0 + childOffsetX("metric_panels")
    readonly property real metricPanelYOffset: childOffsetY("metric_panels")
    readonly property real metricStep: metricPanelHeight + metricGap
    readonly property real valueLaneWidth: Math.min(
        190.0,
        118.0 + Math.max(0.0, metricPanelWidth + 32.0 - 520.0) * 0.20
    )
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
    readonly property int paintedMetricCount: {
        if (visibleMetricCount === 0 || metricPanelHeight < 50.0
                || representativePanelY < -0.01)
            return 0
        let count = 0
        for (let index = 0; index < visibleMetricCount; ++index) {
            // The GPU's row is the last one, and may hold less than a whole row's place.
            const bottom = index < systemStatsModel.enabledMetricCount
                ? representativePanelY + index * metricStep + metricPanelHeight
                : representativePanelY + authoredMetricStackHeight
            if (bottom > metricContentPaintBottom + 0.01)
                break
            ++count
        }
        return count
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

    component MetricPanel: Rectangle {
        id: panel
        required property string objectPrefix
        required property string metricLabel
        required property string metricValue
        required property string metricDetail
        required property real metricPercent
        required property color accentColor
        property bool showTrack: true
        property real rowShare: 1.0

        width: statsRoot.metricPanelWidth
        height: statsRoot.metricPanelHeight * rowShare
        clip: rowShare < 1.0
        radius: 10.0
        color: statsRoot.systemStatsModel.tileColor
        // The runs below sit on this fill: their ink is judged on it with its row (ShadowedText).
        readonly property Item textLegibilityRow: panelLegibilityRow
        // The Feed tile's hairline (invisible under Borderless), not an accent-tinted stroke.
        border.color: statsRoot.systemStatsModel.headerBorderColor
        border.width: statsRoot.scaleAwareStrokeWidth(1.0)

        // On a surface material: one rounded row filling the panel (its fill is the
        // underlay), drawn over the panel fill and under the
        // text, concentric with the panel's corners. Inactive on Normal.
        LegibilityRow {
            id: panelLegibilityRow
            objectName: panel.objectPrefix + "LegibilityRow"
            readonly property real inset: panel.border.width + 2.0
            x: inset
            y: inset
            z: 0
            width: Math.max(0.0, panel.width - 2.0 * inset)
            height: Math.max(0.0, panel.height - 2.0 * inset)
            radius: Math.max(0.0, panel.radius - inset)
            primaryColor: statsRoot.systemStatsModel.textColor
            secondaryColor: statsRoot.systemStatsModel.mutedTextColor
            tertiaryColor: panel.accentColor
            underlayColor: panel.color
        }

        ShadowedText {
            objectName: panel.objectPrefix + "Label"
            readonly property real baseY: Math.min(
                18.0, 9.0 + Math.max(0.0, panel.height - 72.0) * 0.10
            )
            readonly property real baseWidth: Math.max(
                180.0, parent.width - statsRoot.valueLaneWidth - 54.0
            )
            x: statsRoot.metricRoleX("metric_labels", panel.width, width)
            y: baseY
            width: Math.max(1.0, baseWidth)
            height: Math.max(1.0, 22.0)
            text: panel.metricLabel
            color: panel.accentColor
            font.family: statsRoot.systemStatsModel.fontFamily
            font.pointSize: statsRoot.systemStatsModel.fontSize * 0.80
            font.bold: true
            horizontalAlignment: statsRoot.headerFlipped
                ? Text.AlignRight : Text.AlignLeft
            verticalAlignment: Text.AlignVCenter
            elide: Text.ElideRight
            shadowEnabled: statsRoot.systemStatsModel.textShadowEnabled
            shadowSoft: statsRoot.systemStatsModel.textShadowSoft
            shadowColor: statsRoot.systemStatsModel.textShadowColor
            shadowOffsetX: statsRoot.systemStatsModel.textShadowOffsetX
            shadowOffsetY: statsRoot.systemStatsModel.textShadowOffsetY
        }

        // Where the name, the detail and the value end.
        readonly property real textBottom: detailText.y + detailText.height

        ShadowedText {
            id: detailText
            objectName: panel.objectPrefix + "Detail"
            readonly property real baseY: Math.min(
                parent.height - 31.0,
                31.0 + Math.max(0.0, panel.height - 72.0) * 0.30
            )
            readonly property real baseWidth: Math.max(
                100.0, parent.width - statsRoot.valueLaneWidth - 54.0
            )
            x: statsRoot.metricRoleX("metric_details", panel.width, width)
            y: baseY
            width: Math.max(1.0, baseWidth)
            height: Math.max(1.0, 22.0)
            text: panel.metricDetail
            color: statsRoot.systemStatsModel.mutedTextColor
            font.family: statsRoot.systemStatsModel.fontFamily
            font.pointSize: statsRoot.systemStatsModel.fontSize * 0.70
            horizontalAlignment: statsRoot.headerFlipped
                ? Text.AlignRight : Text.AlignLeft
            verticalAlignment: Text.AlignVCenter
            elide: Text.ElideRight
            shadowEnabled: statsRoot.systemStatsModel.textShadowEnabled
            shadowSoft: statsRoot.systemStatsModel.textShadowSoft
            shadowColor: statsRoot.systemStatsModel.textShadowColor
            shadowOffsetX: statsRoot.systemStatsModel.textShadowOffsetX
            shadowOffsetY: statsRoot.systemStatsModel.textShadowOffsetY
        }

        ShadowedText {
            objectName: panel.objectPrefix + "Value"
            readonly property real baseY: Math.min(
                17.0, 8.0 + Math.max(0.0, panel.height - 72.0) * 0.10
            )
            x: statsRoot.metricRoleX("metric_values", panel.width, width)
            y: baseY
            width: Math.max(1.0, statsRoot.valueLaneWidth)
            height: Math.max(1.0, 37.0)
            text: panel.metricValue
            color: statsRoot.systemStatsModel.textColor
            font.family: statsRoot.systemStatsModel.fontFamily
            font.pointSize: statsRoot.systemStatsModel.fontSize * 1.58
            font.bold: true
            horizontalAlignment: !statsRoot.headerFlipped
                ? Text.AlignRight : Text.AlignLeft
            verticalAlignment: Text.AlignVCenter
            fontSizeMode: Text.HorizontalFit
            minimumPointSize: 9.0
            shadowEnabled: statsRoot.systemStatsModel.textShadowEnabled
            shadowSoft: statsRoot.systemStatsModel.textShadowSoft
            shadowColor: statsRoot.systemStatsModel.textShadowColor
            shadowOffsetX: statsRoot.systemStatsModel.textShadowOffsetX
            shadowOffsetY: statsRoot.systemStatsModel.textShadowOffsetY
        }

        Rectangle {
            id: metricTrack
            objectName: panel.objectPrefix + "Track"
            readonly property real baseBottomMargin: Math.min(
                14.0, 8.0 + Math.max(0.0, panel.height - 72.0) * 0.08
            )
            readonly property real baseY: panel.height - baseBottomMargin - 6.0
            visible: panel.showTrack
            x: statsRoot.metricRoleX("metric_tracks", panel.width, width)
            y: baseY
            width: Math.max(1.0, parent.width - 34.0)
            height: Math.max(1.0, 6.0)
            radius: height / 2.0
            color: statsRoot.systemStatsModel.trackColor
            border.color: statsRoot.systemStatsModel.metricBorderColor
            border.width: statsRoot.scaleAwareStrokeWidth(1.0)

            Rectangle {
                width: Math.max(
                    0.0,
                    Math.min(parent.width, parent.width * panel.metricPercent / 100.0)
                )
                height: parent.height
                radius: parent.radius
                color: panel.accentColor

                Behavior on width {
                    NumberAnimation {
                        duration: 420
                        easing.type: Easing.OutCubic
                    }
                }
            }
        }
    }

    MetricPanel {
        id: cpuPanel
        objectName: "systemStatsCpuPanel"
        objectPrefix: "systemStatsCpu"
        x: statsRoot.metricPanelX
        y: statsRoot.metricAreaTop + statsRoot.metricPanelYOffset
        visible: statsRoot.systemStatsModel.showCpu && statsRoot.paintedMetricCount > 0
        metricLabel: "CPU LOAD"
        metricValue: statsRoot.systemStatsModel.cpuValue
        metricDetail: statsRoot.systemStatsModel.cpuDetail
        metricPercent: statsRoot.systemStatsModel.cpuPercent
        accentColor: statsRoot.systemStatsModel.cpuAccentColor
    }

    MetricPanel {
        id: ramPanel
        objectName: "systemStatsRamPanel"
        objectPrefix: "systemStatsRam"
        x: statsRoot.metricPanelX
        y: statsRoot.metricAreaTop + statsRoot.metricPanelYOffset
            + (statsRoot.systemStatsModel.showCpu ? statsRoot.metricStep : 0.0)
        visible: statsRoot.systemStatsModel.showMemory && statsRoot.paintedMetricCount > (
            statsRoot.systemStatsModel.showCpu ? 1 : 0)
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
        x: statsRoot.metricPanelX
        y: statsRoot.metricAreaTop + statsRoot.metricPanelYOffset + (
            (statsRoot.systemStatsModel.showCpu ? 1 : 0)
            + (statsRoot.systemStatsModel.showMemory ? 1 : 0)
        ) * statsRoot.metricStep
        visible: statsRoot.systemStatsModel.showUptime && statsRoot.paintedMetricCount > (
            (statsRoot.systemStatsModel.showCpu ? 1 : 0)
            + (statsRoot.systemStatsModel.showMemory ? 1 : 0)
        )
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
        x: statsRoot.metricPanelX
        y: statsRoot.metricAreaTop + statsRoot.metricPanelYOffset + (
            (statsRoot.systemStatsModel.showCpu ? 1 : 0)
            + (statsRoot.systemStatsModel.showMemory ? 1 : 0)
            + (statsRoot.systemStatsModel.showUptime ? 1 : 0)
        ) * statsRoot.metricStep
        visible: statsRoot.systemStatsModel.showNetwork && statsRoot.paintedMetricCount > (
            (statsRoot.systemStatsModel.showCpu ? 1 : 0)
            + (statsRoot.systemStatsModel.showMemory ? 1 : 0)
            + (statsRoot.systemStatsModel.showUptime ? 1 : 0)
        )
        metricLabel: "NETWORK"
        metricValue: statsRoot.systemStatsModel.networkValue
        metricDetail: statsRoot.systemStatsModel.networkDetail
        metricPercent: 0.0
        accentColor: statsRoot.systemStatsModel.networkAccentColor
        showTrack: false
    }

    MetricPanel {
        id: gpuPanel
        objectName: "systemStatsGpuPanel"
        objectPrefix: "systemStatsGpu"
        x: statsRoot.metricPanelX
        y: statsRoot.representativePanelY + statsRoot.authoredMetricStackHeight - height
        rowShare: 1.0 - statsRoot.gpuPlaceGiven
        opacity: statsRoot.gpuPresence
        visible: statsRoot.gpuRowHeld
            && statsRoot.paintedMetricCount > statsRoot.systemStatsModel.enabledMetricCount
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

    // What the GPU row's number means, with the clock and the watts of the moment: inside the card, over the rows above
    // its own, and under the number where it is the only row.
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
        readonly property real overRow: gpuPanel.y - height - 6.0
        y: overRow >= 14.0 ? overRow
            : Math.max(0.0, Math.min(gpuPanel.y + gpuPanel.textBottom + 6.0, statsRoot.metricContentPaintBottom - height))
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
