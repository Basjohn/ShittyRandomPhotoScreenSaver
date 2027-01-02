"""Studio control alignment: the same rule as Settings (tests/test_control_alignment.py), in QML terms.

A picker is as wide as its longest item plus its own padding and follows its model; the slider value boxes of every
row share one right edge; a value starts at the left of its box. Never renders or shows a window; no width is pinned.
"""
from types import SimpleNamespace

import pytest
from PySide6.QtCore import QCoreApplication, QEvent, QPointF
from PySide6.QtGui import QFont, QFontMetricsF
from PySide6.QtQuick import QQuickItem, QQuickWindow

from tests.test_studio_header_layout import Store
from ui.studio.registry import create_adapter, studio_modes

LONG_TITLE = "An extraordinarily long visualizer mode title that no fixed picker width could ever hold"


@pytest.fixture
def studio_root(qt_app):
    from ui.studio.controller import StudioBridge, StudioController
    from ui.studio.session import StudioEditSession
    from PySide6.QtCore import QUrl
    from PySide6.QtQml import QQmlComponent, QQmlEngine
    from ui.studio.chrome import register_chrome_types
    from ui.quick_shell import CHROME_QML_DIR
    built = []

    def build(mode, titles=None, values=None):
        adapter = create_adapter(mode)
        store = Store(mode)
        store.values.update(values or {})
        modes = (lambda: tuple((m.mode_id, m.title) for m in studio_modes())) if titles is None \
            else (lambda: tuple((m.mode_id, t) for m, t in zip(studio_modes(), titles)))
        controller = StudioController(adapter, store, SimpleNamespace(), lambda c: None, modes=modes)
        controller.session = StudioEditSession(adapter.schema(), store)
        controller.evaluator = adapter.create_evaluator()
        controller.bridge = StudioBridge(controller)
        window = QQuickWindow()
        window.resize(1280, 760)
        # The shell as the host loads it, without the native viewport (a worktree has no native core).
        register_chrome_types()
        engine = QQmlEngine()
        engine.addImportPath(str(CHROME_QML_DIR))
        engine.rootContext().setContextProperty("studio", controller.bridge)
        component = QQmlComponent(engine, QUrl.fromLocalFile(str(CHROME_QML_DIR / "StudioShell.qml")))
        root = component.create(engine.rootContext())
        assert isinstance(root, QQuickItem), [e.toString() for e in component.errors()]
        root.setParentItem(window.contentItem())
        root.setWidth(window.width())
        root.setHeight(window.height())
        host = SimpleNamespace(root=root, engine=engine, component=component)

        def polish(item):
            for child in item.childItems():
                polish(child)
            item.ensurePolished()
        # Rows are made lazily by the shell's views: polish and run the event loop until nothing more appears.
        seen, steady = -1, 0
        for _ in range(80):
            polish(host.root)
            QCoreApplication.processEvents()
            count = sum(1 for _ in _walk(host.root))
            steady = steady + 1 if count == seen else 0
            if steady >= 4:
                break
            seen = count
        built.append((controller, window, host))
        build.bridge = controller.bridge
        return host.root

    yield build
    for controller, window, host in built:
        window.deleteLater()
        host.engine.deleteLater()
        controller.evaluator.release()
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    qt_app.processEvents()


def _walk(item):
    yield item
    for child in item.childItems():       # visual children: a Loader's content is not a QObject child
        yield from _walk(child)


def _items(root, name):
    return [item for item in _walk(root) if item.objectName() == name]


def _shown(item):
    while item is not None:
        if not item.isVisible():
            return False
        item = item.parentItem()
    return True


def _item(root, name):
    found = _items(root, name)
    return found[0] if found else None


def _right_edge(item):
    return item.mapToScene(QPointF(0., 0.)).x() + item.width()


def test_mode_picker_follows_its_model(studio_root):
    modes = studio_modes()
    if len(modes) < 2:
        pytest.skip("one Studio mode: no picker")
    root = studio_root(modes[0].mode_id)
    picker = _item(root, "studioModePicker")
    titles = [m.title for m in modes]
    font = QFont(picker.property("font"))
    font.setPixelSize(14)
    widest = max(QFontMetricsF(font).horizontalAdvance(t) for t in titles)
    assert picker.width() >= widest + picker.property("leftPadding") + picker.property("rightPadding")
    longer = list(titles)
    longer[0] = LONG_TITLE
    wide = studio_root(modes[0].mode_id, longer)
    wide_picker = _item(wide, "studioModePicker")
    grown = QFontMetricsF(font).horizontalAdvance(LONG_TITLE) - widest
    # A longer item makes the picker wider by about that much (the rule follows the model, it is not a constant).
    assert wide_picker.width() - picker.width() > grown * 0.8


def test_fixture_picker_is_as_wide_as_its_longest_input_and_no_wider(studio_root):
    root = studio_root(studio_modes()[0].mode_id)
    box = _item(root, "fixtureBox")
    fixtures = list(studio_root.bridge.fixtures)
    assert fixtures
    shown_font, listed_font = QFont(box.property("font")), QFont(box.property("font"))
    shown_font.setPixelSize(13)
    listed_font.setPixelSize(12)
    kinds = {"recorded": "  · analysing…", "synthetic": "  · synthetic"}
    shown = max(QFontMetricsF(shown_font).horizontalAdvance(str(f["label"])) for f in fixtures)
    listed = max(QFontMetricsF(listed_font).horizontalAdvance(str(f["label"]) + kinds.get(f["kind"], "  · reference"))
                 for f in fixtures)
    padding = box.property("leftPadding") + box.property("rightPadding")
    half_viewport = 0.5 * _item(root, "viewportFrame").width()
    assert box.width() >= min(half_viewport, padding + shown)          # the display text is never cut
    assert box.width() >= min(half_viewport, padding + listed)         # nor is the longest listed item
    # Not a constant left over from before: no wider than the longest item, its padding and a little slack.
    assert box.width() <= padding + max(shown, listed + 24) + 40, (box.width(), padding, shown, listed)


@pytest.mark.parametrize("mode", [entry.mode_id for entry in studio_modes()])
def test_slider_value_boxes_share_one_right_edge_and_start_left(studio_root, mode):
    root = studio_root(mode)
    boxes = [box for box in _items(root, "sliderValueField") if _shown(box)]      # a hidden row is not laid out
    assert boxes, "no slider value box was instantiated"
    rows = {}
    for box in boxes:                    # a panel's rows share an edge; two columns are two panels
        row = box
        while row is not None and row.objectName() != "inspectorRow":
            row = row.parentItem()
        rows.setdefault(row, []).append(round(_right_edge(box), 1))
    columns, quiet_columns = {}, {}
    for row, edges in rows.items():
        key = round(row.mapToScene(QPointF(0., 0.)).x(), 1)                    # the row's own left edge
        columns.setdefault(key, set()).add(max(edges))                         # the row's value column
        if (row.property("rowData") or {}).get("instrument") == "range":
            # A range row: its quiet box shares one edge with every other range row's quiet box.
            assert len(edges) == 2, edges
            quiet_columns.setdefault(key, set()).add(min(edges))
    assert all(len(edges) == 1 for edges in columns.values()), columns
    assert all(len(edges) == 1 for edges in quiet_columns.values()), quiet_columns
    fields = [item for item in _walk(root) if item.property("startsAtLeft") is not None]
    assert fields
    assert all(field.property("startsAtLeft") is True for field in fields)


def _settle(root):
    def polish(item):
        for child in item.childItems():
            polish(child)
        item.ensurePolished()
    seen, steady = -1, 0
    for _ in range(80):
        polish(root)
        QCoreApplication.processEvents()
        count = sum(1 for _ in _walk(root))
        steady = steady + 1 if count == seen else 0
        if steady >= 4:
            break
        seen = count


@pytest.mark.parametrize("mode", [entry.mode_id for entry in studio_modes()])
def test_no_row_label_in_any_section_is_cut(studio_root, mode):
    """Every workspace of every Studio with all its groups open: no row label elides; a label longer than the label
    column wraps onto a second line inside it (the shared RowLabel). With RowLabel held to one line (elided), long
    labels (Extruded Bubble's Microbubble Reactivity, Free Microbubble Drift...) are cut: the negative control."""
    import dataclasses
    root = studio_root(mode)
    bridge = studio_root.bridge
    schema = bridge._schema
    # Every group of every workspace open (the bridge's own schema copy; evidence-only, as the capture tool does).
    bridge._schema = dataclasses.replace(schema, workspaces=tuple(
        dataclasses.replace(w, open_groups=tuple(w.groups)) for w in schema.workspaces))
    seen, cut = set(), set()
    for workspace in schema.workspaces:
        bridge.setWorkspace(workspace.id)
        bridge._rebuild_inspector()
        _settle(root)
        for label in _items(root, "rowLabel"):
            if _shown(label) and label.property("text"):
                seen.add(label.property("text"))
                if label.property("truncated"):
                    cut.add(label.property("text"))
    assert seen
    assert not cut, sorted(cut)


def _centre_y(item):
    return item.mapToScene(QPointF(0., item.height() / 2.)).y()


@pytest.mark.parametrize("mode", [entry.mode_id for entry in studio_modes()])
def test_range_rows_leave_room_to_drag_and_take_one_line_in_a_panel(studio_root, mode):
    """Every two-handle row of every workspace: its track is at least as wide as its two value boxes together (in the
    Response Editor's narrow column it had 36 px), and in a 1080p window's panels it takes one line, as a slider row
    does."""
    import dataclasses
    root = studio_root(mode)
    root.setWidth(1920)
    root.setHeight(1080)
    bridge = studio_root.bridge
    schema = bridge._schema
    bridge._schema = dataclasses.replace(schema, workspaces=tuple(
        dataclasses.replace(w, open_groups=tuple(w.groups)) for w in schema.workspaces))
    ranges = {p.id for p in schema.properties if p.instrument == "range"}
    seen = 0
    for workspace in schema.workspaces:
        bridge.setWorkspace(workspace.id)
        bridge._rebuild_inspector()
        _settle(root)
        for slider in _items(root, "rangeSlider"):
            if not _shown(slider):
                continue
            seen += 1
            boxes = [b for b in slider.parentItem().childItems() if b.objectName() == "sliderValueField"]
            assert len(boxes) == 2
            assert slider.width() >= sum(box.width() for box in boxes), (slider.property("label"), slider.width())
            row = slider
            while row is not None and row.objectName() != "inspectorRow":
                row = row.parentItem()
            if row is not None:
                (label,) = [i for i in _walk(row) if i.objectName() == "rowLabel"]
                assert _centre_y(label) == pytest.approx(_centre_y(slider), abs=2.0), label.property("text")
    assert seen or not ranges


@pytest.mark.parametrize("mode", [entry.mode_id for entry in studio_modes()])
def test_a_panel_with_more_below_shows_its_scroll_bar_beside_the_fields(studio_root, mode):
    root = studio_root(mode)
    bridge = studio_root.bridge

    def cut_off():
        found = 0
        for workspace in bridge._schema.workspaces:
            bridge.setWorkspace(workspace.id)
            _settle(root)
            for panel in _items(root, "dashboardPanel"):
                if not _shown(panel):
                    continue
                (scroll,) = _items(panel, "inspectorScroll")
                (bar,) = _items(panel, "inspectorScrollBar")
                more = scroll.property("contentHeight") > scroll.height() + 0.5
                found += more
                assert bar.isVisible() is more, workspace.id
                assert bar.mapToScene(QPointF(0., 0.)).x() >= _right_edge(scroll)
                assert _right_edge(bar) <= _right_edge(panel)
        return found
    found = cut_off()
    if not found:                                                            # a mode of few controls: a lower window
        root.setHeight(root.height() * 0.6)
        found = cut_off()
    assert found, "precondition: some panel holds more than it shows at this window size"


@pytest.mark.parametrize("mode", [entry.mode_id for entry in studio_modes()])
def test_a_colours_opacity_reads_in_percent(studio_root, mode):
    """A colour's own opacity is stored 0..255 and shows, and takes a typed number, in percent like every other opacity
    (one panel had both: "Border Opacity 1.00" beside "Bar Fill Opacity 255")."""
    studio_root(mode)
    bridge = studio_root.bridge
    session = bridge._c.session
    notices = []
    bridge.notify = lambda message, *a: notices.append(message)
    opacities = [p for p in bridge._schema.properties if p.label.endswith("Opacity") and len(p.path) == 2]
    assert all(p.maximum * p.shown_scale == pytest.approx(100.0) and p.units == "%" for p in opacities), opacities
    for prop in opacities[:1]:
        key, channel = prop.path
        bridge.commitText(prop.id, 0, "50%")
        assert session.values[key][channel] == pytest.approx(127.5, abs=0.5) and not notices
        bridge.commitText(prop.id, 0, "300")
        assert session.values[key][channel] == 255 and "limited to 0..100%" in notices[-1]


def _open_everything(bridge):
    import dataclasses
    bridge._schema = dataclasses.replace(bridge._schema, workspaces=tuple(
        dataclasses.replace(w, open_groups=tuple(w.groups)) for w in bridge._schema.workspaces))


def _rows(root, instrument):
    return [row for row in _items(root, "inspectorRow")
            if _shown(row) and row.height() > 0 and (row.property("rowData") or {}).get("instrument") == instrument]


@pytest.mark.parametrize("width", [1280, 1920])
@pytest.mark.parametrize("mode", [entry.mode_id for entry in studio_modes()])
def test_a_colour_and_its_opacity_share_a_row_that_leaves_room_to_drag(studio_root, mode, width):
    """The colour's own opacity stands in the colour's row, or right under it where a narrow panel leaves its slider too
    little; it is there exactly once either way, and the hex entry gives way before the slider does."""
    root = studio_root(mode)
    root.setWidth(width)
    bridge = studio_root.bridge
    _open_everything(bridge)
    schema = bridge._schema
    ids = {p.id for p in schema.properties}
    opacities = {p.id for p in schema.properties if p.id.endswith(".3") and p.id[:-2] in ids}
    beside = 0
    for workspace in schema.workspaces:
        bridge.setWorkspace(workspace.id)
        bridge._rebuild_inspector()
        _settle(root)
        for row in _rows(root, "colour"):
            own = f"{row.property('rowData')['id']}.3"
            sliders = [i for i in _walk(row) if i.property("propId") == own and i.property("from") is not None and _shown(i)]
            fields = [i for i in _items(row, "sliderValueField") if i.property("propId") == own and _shown(i)]
            assert len(sliders) == len(fields) == (own in opacities), own
            (hex_field,) = _items(row, "colourHexField")
            if not sliders:
                assert _shown(hex_field)
                continue
            (slider,), (field,) = sliders, fields
            assert _centre_y(slider) == pytest.approx(_centre_y(field), abs=1.5)
            on_the_colours_line = abs(_centre_y(slider) - _centre_y(hex_field)) < 2
            beside += on_the_colours_line
            assert slider.width() >= 80 or not on_the_colours_line, (own, slider.width())
            assert _shown(hex_field) or on_the_colours_line, own       # what hides the hex entry is only the slider
            if _shown(hex_field) and on_the_colours_line:
                assert _right_edge(hex_field) <= slider.mapToScene(QPointF(0., 0.)).x()
        assert not [r for r in _items(root, "inspectorRow") if (r.property("rowData") or {}).get("id") in opacities]
    if width == 1920:
        assert beside or not opacities, "in a wide window the opacity stands beside its colour"


@pytest.mark.parametrize("mode", [entry.mode_id for entry in studio_modes()])
def test_choices_stand_beside_their_label_where_they_fit_and_picking_never_wraps_them(studio_root, mode):
    root = studio_root(mode)
    bridge = studio_root.bridge
    _open_everything(bridge)
    for workspace in bridge._schema.workspaces:
        bridge.setWorkspace(workspace.id)
        bridge._rebuild_inspector()
        _settle(root)
        for row in _rows(root, "choice"):
            data = row.property("rowData")
            chips = [i for i in _walk(row) if i.property("selected") is not None and i.property("text") in data["choices"]]
            (label,) = [i for i in _walk(row) if i.objectName() == "rowLabel"]
            assert len(chips) == len(data["choices"])
            lines = {round(_centre_y(chip)) for chip in chips}
            on_label_line = abs(_centre_y(label) - _centre_y(chips[0])) < 2
            if on_label_line:
                assert len(lines) == 1, data["label"]
                assert chips[0].mapToScene(QPointF(0., 0.)).x() >= _right_edge(label)
            assert all(_right_edge(chip) <= _right_edge(row) + 0.5 for chip in chips), data["label"]
            for choice in data["choices"] if on_label_line else ():            # each in turn the chosen, bold one
                bridge.values.setProperty(data["id"], choice)
                _settle(root)
                assert {round(_centre_y(chip)) for chip in chips} == lines, (data["label"], choice)


def _panels(root):
    return {panel.property("column")["title"]: panel for panel in _items(root, "dashboardPanel")
            if _shown(panel)}


def _place(panel):
    return panel.x(), panel.y(), panel.width()


@pytest.mark.parametrize("width", [960, 1280, 1920])
@pytest.mark.parametrize("mode, page, title, switch", [
    ("extruded_spectrum", "effects", "Cast Shadow", "extruded_spectrum_shadow_enabled"),
    ("spectrum", "bars", "Peak Caps", "spectrum_peak_caps"),
])
def test_a_panel_of_a_feature_that_is_off_ends_under_its_switch_and_grows_in_place(
        studio_root, mode, page, title, switch, width):
    import time

    root = studio_root(mode, values={switch: False})
    root.setWidth(width)
    bridge = studio_root.bridge
    bridge.setWorkspace(page)
    _settle(root)
    panels = _panels(root)
    panel, others = panels[title], [other for name, other in panels.items() if name != title]
    full = others[0].height()
    places = [_place(other) for other in panels.values()]
    (scroll,) = _items(panel, "inspectorScroll")
    low = panel.height()
    assert low < full * 0.6
    assert scroll.property("contentHeight") <= scroll.height() + 0.5        # all of it shows
    assert scroll.height() - scroll.property("contentHeight") < 2           # and nothing is left over
    # On: it grows step by step to the others' height; its place, its width and every other panel stay as they are.
    bridge.commitValue(switch, 0, True)
    bridge._rebuild_values()                     # what the controller does on an edit (it is not started here)
    heights = []
    end = time.monotonic() + 2.0
    while time.monotonic() < end and (not heights or heights[-1] < full - 0.5):
        _settle(root)
        heights.append(panel.height())
        assert [_place(other) for other in panels.values()] == places
        assert all(other.height() == full for other in others)
    assert heights[-1] == pytest.approx(full, abs=0.5)
    assert heights == sorted(heights) and heights[0] < full * 0.9, heights
    bridge.commitValue(switch, 0, False)
    bridge._rebuild_values()
    end = time.monotonic() + 2.0
    while time.monotonic() < end and panel.height() > low + 0.5:
        _settle(root)
    assert panel.height() == pytest.approx(low, abs=0.5) and [_place(other) for other in panels.values()] == places


def _row_places(root):
    return {row.property("rowData")["id"]: row.mapToScene(QPointF(0., 0.)) for row in _items(root, "inspectorRow")
            if _shown(row) and row.height() > 0}


def _row_heights(root):
    return {row.property("rowData")["id"]: row.height() for row in _items(root, "inspectorRow") if _shown(row)}


def test_a_wide_panel_reads_its_rows_in_two_columns_and_a_switch_moves_none_across(studio_root):
    smoothing = "spectrum_visual_smoothing_enabled"
    left = ["spectrum_render_mode", "spectrum_border_radius", "spectrum_bar_gap"]
    right = [smoothing, "spectrum_visual_smoothing", "spectrum_extra_calm"]
    root = studio_root("spectrum", values={smoothing: True})
    bridge = studio_root.bridge
    bridge.setWorkspace("bars")
    _settle(root)
    places, wide = _row_places(root), _row_heights(root)
    assert len({places[key].x() for key in left}) == len({places[key].x() for key in right}) == 1
    assert places[left[0]].x() < places[right[0]].x()
    for one, other in zip(left, right):                                     # line by line
        assert places[one].y() == pytest.approx(places[other].y(), abs=0.5), (one, other)
    (scroll,) = _items(_panels(root)["Render"], "inspectorScroll")
    assert scroll.property("contentHeight") <= scroll.height()
    bridge.commitValue(smoothing, 0, False)
    bridge._rebuild_values()
    _settle(root)
    now = _row_places(root)
    assert set(right[1:]).isdisjoint(now) and all(now[key] == places[key] for key in (*left, smoothing))
    # In a small window the same rows are one list, in the same order.
    bridge.commitValue(smoothing, 0, True)
    bridge._rebuild_values()
    root.setWidth(800)
    _settle(root)
    narrow = _row_places(root)
    assert len({narrow[key].x() for key in (*left, *right)}) == 1
    heights = [narrow[key].y() for key in (*left, *right)]
    assert heights == sorted(heights) and len(set(heights)) == len(heights)
    assert _row_heights(root)["spectrum_bar_gap"] < wide["spectrum_bar_gap"]     # and each as low as it was made


@pytest.mark.parametrize("mode", [entry.mode_id for entry in studio_modes()])
def test_two_columns_keep_a_row_with_the_one_it_works_under_wherever_a_split_can(mode):
    from ui.studio.pages import second_column

    schema = create_adapter(mode).schema()
    lists = {}
    for prop in sorted(schema.properties, key=lambda p: p.priority):
        if not prop.instrument_only and not prop.object_scope:
            lists.setdefault((prop.workspace, prop.group), []).append(prop)

    def clean(rows, second):
        above = {row.id for row in rows[:second]}
        return all(above.isdisjoint(key for key, _accepted in (*row.when, *row.when_any, *row.enabled_when))
                   for row in rows[second:])
    split = 0
    for place, rows in lists.items():
        second, least = second_column(rows), max(2, len(rows) // 3)
        assert second == 0 or least <= second <= len(rows) - least, place
        split += second > 0
        if second and any(clean(rows, other) for other in range(least, len(rows) - least + 1)):
            assert clean(rows, second), (place, rows[second].label)
    assert split


def test_two_columns_keep_a_switch_with_the_row_below_it_and_names_that_go_together():
    from ui.studio.pages import second_column

    def rows(*labels):
        return [SimpleNamespace(id=label, label=label.strip("*"), when=(), when_any=(), enabled_when=(),
                                instrument="switch" if label.startswith("*") else "scalar") for label in labels]
    assert second_column(rows("Mode", "Gain", "Decay", "Calm")) == 2                         # nothing binds: the middle
    assert second_column(rows("Mode", "*Auto", "Gain", "Calm", "Decay")) == 3
    assert second_column(rows("Bands", "Gain", "Clamp Bass", "Clamp Vocal", "Floor", "Mix", "Calm")) == 4
    assert second_column(rows("Mode", "Gain", "Decay")) == 0
    curve = rows("Mode", "Gain", "Decay", "Calm")
    curve[1].instrument = "shape"
    assert second_column(curve) == 0
