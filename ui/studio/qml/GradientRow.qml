// A gradient's colours on a strip: click a node to colour it, drag it to move it, double-click the strip to add one.
// `row` is its property row; `studio.previewGradient` follows a drag and `studio.commitGradient` keeps it.
import QtQuick

Column {
    id: gr
    objectName: "gradientRow"
    property var row
    readonly property var nodes: studio.values[row.id] || []
    property int selected: -1
    property var working: null        // nodes during a drag/pick (display), else null
    readonly property var shown: working || nodes
    function payload(list) {
        var out = []
        for (var i = 0; i < list.length; ++i) out.push({"pos": list[i].pos, "hex": list[i].hex, "from": list[i].from})
        return JSON.stringify(out)
    }
    function tagged() {
        var out = []
        for (var i = 0; i < nodes.length; ++i) out.push({"pos": nodes[i].pos, "hex": nodes[i].hex, "from": i})
        return out
    }
    spacing: 6
    Row {
        spacing: 8
        RowLabel { id: gradientLabel; text: row.label; icon: row.icon || ""; tip: row.tooltip; propId: row.id
                   height: shell.rowHeight(gradientLabel, 22) }
        Text { anchors.verticalCenter: parent.verticalCenter; text: gr.shown.length + " / " + Math.round(row.max) + " nodes"
               color: shell.cDim; font.pixelSize: shell.fontBase - 2 }
    }
    Item {
        id: strip
        width: gr.width; height: 34
        Canvas {
            id: stripCanvas
            anchors.fill: parent
            anchors.topMargin: 4; anchors.bottomMargin: 8
            onPaint: {
                var ctx = getContext("2d"); ctx.reset()
                var list = gr.shown
                if (!list.length) return
                var g = ctx.createLinearGradient(0, 0, width, 0)
                for (var i = 0; i < list.length; ++i) g.addColorStop(Math.max(0, Math.min(1, list[i].pos)), list[i].hex)
                ctx.fillStyle = g
                ctx.fillRect(0, 0, width, height)
                ctx.strokeStyle = shell.cOutline; ctx.lineWidth = 1; ctx.strokeRect(0.5, 0.5, width - 1, height - 1)
            }
            Connections { target: gr; function onShownChanged() { stripCanvas.requestPaint() } }
            Component.onCompleted: requestPaint()
        }
        MouseArea {
            anchors.fill: parent
            onDoubleClicked: function(m) {
                if (gr.nodes.length >= row.max) return
                var list = gr.tagged(), pos = m.x / width, hex = list.length ? list[0].hex : "#808080"
                for (var i = 0; i < list.length; ++i) if (list[i].pos <= pos) hex = list[i].hex
                list.push({"pos": pos, "hex": hex, "from": -1})
                list.sort(function(a, b) { return a.pos - b.pos })
                studio.commitGradient(row.id, gr.payload(list))
            }
        }
        Repeater {
            // A count, not the list: a drag replaces the list every move, and an array model would rebuild every
            // node (and the MouseArea holding the drag) on each one, so a node never followed the pointer.
            model: gr.shown.length
            delegate: Rectangle {
                id: node
                readonly property var nodeData: gr.shown[index] || ({"pos": 0, "hex": "#808080"})
                x: nodeData.pos * (strip.width - 14)
                y: 0
                width: 14; height: 30; radius: 3
                color: nodeData.hex
                border.width: gr.selected === index ? 3 : 1.5
                border.color: gr.selected === index ? shell.cFocus : "white"
                activeFocusOnTab: true
                Accessible.role: Accessible.Slider
                Accessible.name: row.label + " node " + (index + 1)
                MouseArea {
                    anchors.fill: parent
                    anchors.margins: -4
                    cursorShape: Qt.SizeHorCursor
                    preventStealing: true
                    property real grab: 0         // where on the node the pointer took it
                    property bool moved: false
                    onPressed: function(m) { gr.selected = index; grab = mapToItem(node, m.x, m.y).x; moved = false
                                             gr.working = gr.tagged(); node.forceActiveFocus() }
                    onPositionChanged: function(m) {
                        if (!pressed) return
                        var list = gr.tagged()
                        // The pointer on the strip, less the grab: the node stays under the pointer either way.
                        var at = mapToItem(strip, m.x, m.y).x - grab
                        var p = Math.max(0, Math.min(1, at / (strip.width - 14)))
                        var lo = index > 0 ? list[index - 1].pos + 0.001 : 0
                        var hi = index < list.length - 1 ? list[index + 1].pos - 0.001 : 1
                        list[index].pos = Math.max(lo, Math.min(hi, p))
                        moved = true
                        gr.working = list
                        studio.previewGradient(row.id, gr.payload(list))
                    }
                    onReleased: {
                        if (moved) studio.commitGradient(row.id, gr.payload(gr.working))
                        gr.working = null
                    }
                }
                Keys.onDeletePressed: if (gr.nodes.length > row.min) {
                    var list = gr.tagged(); list.splice(index, 1); gr.selected = -1
                    gr.forceActiveFocus()           // the node stays (the list counts), so one Delete is one node
                    studio.commitGradient(row.id, gr.payload(list))
                }
                FocusRing { visible: node.activeFocus }
            }
        }
    }
    HintText {
        visible: gr.selected < 0
        text: "Click a node to colour it · drag to move · double-click the strip to add"
        width: gr.width
    }
    Column {
        visible: gr.selected >= 0 && gr.selected < gr.nodes.length
        spacing: 6
        ColourPicker {
            width: gr.width
            hex: gr.selected >= 0 && gr.selected < gr.nodes.length ? gr.nodes[gr.selected].hex : "#808080"
            onChanged: function(h) {
                var list = gr.tagged(); list[gr.selected].hex = h; gr.working = list
                studio.previewGradient(row.id, gr.payload(list))
            }
            onPicked: function(h) {
                var list = gr.tagged(); list[gr.selected].hex = h; gr.working = null
                studio.commitGradient(row.id, gr.payload(list))
            }
        }
        Row {
            spacing: 8
            StudioButton { text: "Remove Node"; icon: "minus"; iconSize: 14; enabledState: gr.nodes.length > row.min
                           tip: "Remove this node (Delete)"
                           onClicked: { var list = gr.tagged(); list.splice(gr.selected, 1); gr.selected = -1
                                        studio.commitGradient(row.id, gr.payload(list)) } }
            StudioButton { text: "Done"; onClicked: gr.selected = -1 }
        }
    }
}
