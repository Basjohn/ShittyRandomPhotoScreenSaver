// The width of the widest of `texts` at the given font, following the list as it changes (the same rule as
// Settings' follow_model_width): a picker is as wide as its longest item plus its own padding, never a fixed
// number. Measured by invisible Text items, so no timer and no poll.
import QtQuick

Item {
    id: wt
    property var texts: []
    property real pixelSize: shell.fontBase
    property real widest: 0
    visible: false
    function measure() {
        var w = 0
        for (var i = 0; i < wtRepeater.count; ++i) {
            var it = wtRepeater.itemAt(i)
            if (it) w = Math.max(w, it.implicitWidth)
        }
        widest = Math.ceil(w)
    }
    Repeater {
        id: wtRepeater
        model: wt.texts
        delegate: Text {
            text: modelData
            font.pixelSize: wt.pixelSize
            onImplicitWidthChanged: wt.measure()
        }
        onItemAdded: wt.measure()
        onItemRemoved: wt.measure()
    }
    onPixelSizeChanged: measure()
}
