"""Seam-free painted borders for buckets, lists and the content area (offscreen, never shown)."""
from __future__ import annotations

from PySide6.QtWidgets import QVBoxLayout, QWidget

from ui.onboarding.common import title_case
from ui.settings_theme import _build_settings_root_stylesheet
from ui.settings_theme_runtime import get_active_settings_theme
from ui.widgets.continuous_border import BucketToggle, OutlinedListWidget, paint_content_frame


def _host():
    host = QWidget()
    host.setStyleSheet(_build_settings_root_stylesheet(get_active_settings_theme()))
    return host, QVBoxLayout(host)


def _edge_alphas(widget, y: int, start: int, stop: int) -> list[int]:
    image = widget.grab().toImage()
    return [image.pixelColor(x, y).alpha() for x in range(start, stop)]


def test_bucket_toggles_are_painted_and_the_large_variant_keeps_its_box(qapp) -> None:
    from ui.tabs.shared_styles import build_bucket_toggle

    host, layout = _host()
    try:
        normal, _, _ = build_bucket_toggle(layout, "Folders")
        large, _, _ = build_bucket_toggle(layout, "Folders", large=True)
        assert isinstance(normal, BucketToggle) and isinstance(large, BucketToggle)
        host.ensurePolished(); large.ensurePolished(); normal.ensurePolished()
        assert large.font().pixelSize() == 15 and normal.font().pixelSize() == 13
        assert large.iconSize().width() < normal.iconSize().width()  # smaller arrow
        previous, _, _ = build_bucket_toggle(layout, "Folders", large=True)
        previous.setStyleSheet("QToolButton { padding: 5px 12px; font-size: 14px; }")  # the old large metrics
        previous.setIconSize(previous.iconSize().__class__(15, 15))
        previous.ensurePolished()
        assert large.sizeHint().height() <= previous.sizeHint().height()  # same box as before
        large.resize(large.sizeHint())
        alphas = _edge_alphas(large, 0, 10, large.width() - 10)
        assert min(alphas) > 0 and max(alphas) - min(alphas) <= 12  # continuous top edge
    finally:
        host.deleteLater()


def test_outlined_list_frame_is_one_continuous_stroke(qapp) -> None:
    host, layout = _host()
    try:
        listing = OutlinedListWidget()
        layout.addWidget(listing)
        host.resize(300, 160)
        host.ensurePolished()
        listing.resize(280, 140)
        alphas = _edge_alphas(listing, 0, 14, 266)
        assert min(alphas) > 0 and max(alphas) - min(alphas) <= 12
    finally:
        host.deleteLater()


def test_veil_darkens_inside_the_border_only(qapp) -> None:
    from PySide6.QtGui import QImage

    class Veiled(QWidget):
        def paintEvent(self, _event):
            paint_content_frame(self, veil=True)

    widget = Veiled()
    widget.resize(200, 120)
    try:
        image = QImage(widget.size(), QImage.Format.Format_ARGB32_Premultiplied)
        image.fill(0)
        from PySide6.QtCore import QPoint
        from PySide6.QtGui import QRegion
        widget.render(image, QPoint(), QRegion(), QWidget.RenderFlag.DrawChildren)  # no window background
        light_text = get_active_settings_theme().color("panel.group.text").as_tuple()[0] > 127
        centre = image.pixelColor(100, 60)
        assert centre.alpha() > 0  # the veil is painted
        assert (centre.red() < 128) is light_text
        assert image.pixelColor(0, 0).alpha() == 0  # rounded corner: nothing outside the border
    finally:
        widget.deleteLater()


def test_title_case_rule_leaves_data_and_units_alone() -> None:
    assert title_case("click a display to switch it on or off.") == "Click a Display to Switch It on or Off."
    assert title_case("Added https://example.org/feed.rss") == "Added https://example.org/feed.rss"
    assert title_case("C:/Pictures and you@gmail.com") == "C:/Pictures and you@gmail.com"
    assert title_case("RSS feeds, 10 px") == "RSS Feeds, 10 px"
    assert title_case("right-click, play/pause, e.g. r/cats") == "Right-Click, Play/Pause, e.g. r/cats"
    assert title_case("(shift for more)") == "(Shift for More)"


def test_popups_carry_settings_theme_semantics(qapp) -> None:
    """A popup is its own window: it must bring the Settings theme with it."""
    from PySide6.QtWidgets import QCheckBox
    from ui.styled_popup import StyledPopup
    from ui.widgets.continuous_border import PopupSurface
    from ui.widgets.outlined_button import OutlinedButton

    check = QCheckBox("Display Settings")
    popup = StyledPopup(None, "Import Settings", "Choose.", buttons=[("Import", "import"), ("Cancel", "cancel")],
                        content=check)
    try:
        assert popup.styleSheet() == _build_settings_root_stylesheet(get_active_settings_theme())
        assert isinstance(popup.findChild(PopupSurface), PopupSurface)  # seam-free panel body
        buttons = popup.findChildren(OutlinedButton)
        assert [b.text() for b in buttons] == ["Import", "Cancel"]
        # Ordinary Settings button semantics throughout; the default answers Enter
        # but is never painted as a permanently emphasized (stuck-hover) pill.
        assert {b._role for b in buttons} == {"secondary"}
        assert buttons[0].isDefault() and not buttons[1].isDefault()
        assert check.isVisibleTo(popup) or check.parent() is not None
    finally:
        popup.deleteLater()


def test_a_popups_shadow_falls_inside_its_window_at_every_scale(qapp) -> None:
    """The window ends where the shadow does, on every side; and drawn smaller (the Theme Studio's stage) the shadow is
    still the shadow's colour, not the panel's."""
    from dataclasses import replace

    import numpy as np
    from PySide6.QtGui import QImage

    from ui.settings_theme_runtime import set_active_settings_theme
    from ui.settings_theme_spec import Rgba, ShadowStyle
    from ui.styled_popup import StyledPopup
    from ui.widgets.control_shadow import render_window

    worn = get_active_settings_theme()
    shadow = ShadowStyle(color=Rgba(0, 0, 0, 255), blur_radius=12.0, offset_x=3.0, offset_y=5.0)
    set_active_settings_theme(replace(worn, shadows={**worn.shadows, "popup.dialog": shadow}, colors={
        **worn.colors, "popup.container.surface": Rgba(240, 240, 240, 255), "panel.border": Rgba(255, 255, 255, 255)}))
    popup = StyledPopup(None, "Import Settings", "Choose.")
    try:
        popup.ensurePolished()
        popup.adjustSize()
        popup.grab()                                        # lays it out
        body = popup.body.geometry()
        room = popup.rect()
        assert (body.left(), body.top(), room.right() - body.right(), room.bottom() - body.bottom()) == (9, 7, 15, 17)
        for scale in (1.5, 1.0, 0.8629, 0.41):
            image = QImage(round(popup.width() * scale), round(popup.height() * scale),
                           QImage.Format.Format_RGBA8888_Premultiplied)
            image.fill(0)
            image.setDevicePixelRatio(scale)
            render_window(popup, image)
            pixels = np.frombuffer(image.constBits(), np.uint8).reshape(image.height(), image.width(), 4).astype(int)
            below = pixels[int((body.bottom() + 3) * scale):, :, :]
            assert below[:, :, 3].max() > 60 and below[:, :, :3].max() < 12, scale
    finally:
        popup.deleteLater()
        set_active_settings_theme(worn)


def test_the_colour_dialog_is_drawn_in_its_theme_at_every_scale(qapp) -> None:
    """A solid outlined body under the title too, whole frames round the empty swatches, and beside the brightness slider
    the body's colour with an arrow in the text's: Qt drew a black bar there and frames in loose dashes."""
    from dataclasses import replace

    import numpy as np
    from PySide6.QtCore import QPoint
    from PySide6.QtGui import QColor, QImage

    from ui.settings_theme_runtime import set_active_settings_theme
    from ui.settings_theme_spec import Rgba
    from ui.styled_popup import StyledColorPicker
    from ui.widgets.control_shadow import render_window

    worn = get_active_settings_theme()
    set_active_settings_theme(replace(worn, colors={
        **worn.colors, "color_picker.window": Rgba(240, 240, 230, 120), "color_picker.window_text": Rgba(20, 30, 10, 255),
        "panel.border": Rgba(200, 0, 0, 255)}))
    dialog = StyledColorPicker.make_dialog(QColor(120, 40, 140), None, "Choose")
    try:
        dialog.ensurePolished()
        dialog.adjustSize()
        dialog.grab()                                       # lays it out
        inside = {}
        for child in dialog._color_dialog.children():
            if child.isWidgetType():
                inside.setdefault(child.metaObject().className(), []).append(child)
        slider, wells = inside["QtPrivate::QColorLuminancePicker"][0], max(inside["QColorWell"], key=QWidget.y)
        for scale in (1.0, 1.25, 1.5):
            image = QImage(round(dialog.width() * scale), round(dialog.height() * scale),
                           QImage.Format.Format_RGBA8888_Premultiplied)
            image.fill(0)
            image.setDevicePixelRatio(scale)
            render_window(dialog, image)
            pixels = np.frombuffer(image.constBits(), np.uint8).reshape(image.height(), image.width(), 4).astype(int)

            def part(x0, y0, x1, y1):
                return pixels[round(y0 * scale):round(y1 * scale), round(x0 * scale):round(x1 * scale)]

            body = dialog.body.geometry()
            title = part(body.left() + 20, body.top() + 4, body.right() - 20, body.top() + 7)
            # Solid, in the body's colour: the popup's material shades it by a level or two at most.
            assert (title[:, :, 3] == 255).all() and np.abs(title[:, :, :3] - (240, 240, 230)).max() <= 2, scale
            outline = part(body.left() + 20, body.top(), body.right() - 20, body.top() + 3)
            assert (outline[:, :, 1].min(axis=0) < 40).all() and (outline[:, :, 0].min() > 150), scale
            at = slider.mapTo(dialog, QPoint(0, 0))
            strip = part(at.x() + slider.width() - 3, at.y(), at.x() + slider.width() + 1, at.y() + slider.height())
            ground = (np.abs(strip[:, :, :3] - (240, 240, 230)).max(axis=2) < 4).mean()
            assert 0.8 < ground < 1.0 and (strip[:, :, :3] <= (240, 240, 230)).all(), scale
            at = wells.mapTo(dialog, QPoint(0, 0))
            cell_w, cell_h = wells.width() // 8, wells.height() // 2
            for index in range(16):
                x, y = at.x() + index % 8 * cell_w, at.y() + index // 8 * cell_h
                shades = part(x, y, x + cell_w, y + cell_h)[:, :, 1]
                rows, columns = shades.shape
                across, down = slice(round(5 * scale), columns - round(6 * scale)), slice(round(5 * scale), rows - round(6 * scale))
                for side in (shades[:rows // 2, across].min(axis=0), shades[rows // 2:, across].min(axis=0),
                             shades[down, :columns // 2].min(axis=1), shades[down, columns // 2:].min(axis=1)):
                    assert side.max() < 200, (scale, index)
    finally:
        dialog.deleteLater()
        set_active_settings_theme(worn)


def test_the_colour_dialog_ends_in_one_line_and_marks_its_main_button(qapp) -> None:
    from PySide6.QtCore import QPoint
    from PySide6.QtGui import QColor
    from PySide6.QtWidgets import QDialogButtonBox, QLabel, QLineEdit, QPushButton, QSpinBox

    from ui.styled_popup import StyledColorPicker

    dialog = StyledColorPicker.make_dialog(QColor(120, 40, 140), None, "Choose")
    try:
        dialog.adjustSize()
        dialog.grab()                                       # lays it out
        inside = dialog._color_dialog
        buttons = inside.findChild(QDialogButtonBox)
        ok, cancel = (buttons.button(getattr(QDialogButtonBox.StandardButton, name)) for name in ("Ok", "Cancel"))

        def right(widget) -> int:
            return widget.mapTo(dialog, QPoint(widget.width(), 0)).x()

        fields = max(right(field) for field in inside.findChildren(QSpinBox))
        assert right(ok) == fields
        body = dialog.body
        first = min(label.mapTo(dialog, QPoint(0, 0)).x() for label in body.findChildren(QLabel))
        assert right(body) - fields == first - body.x()
        # Bold in a stronger line: its row of pixels through the frame's left edge has more of the ink than Cancel's.
        def ink(button) -> int:
            picture = button.grab().toImage()
            ground = QColor(picture.pixel(picture.width() // 2, 6)).lightness()
            return sum(abs(QColor(picture.pixel(x, picture.height() // 2)).lightness() - ground) for x in range(6))
        assert ink(ok) > ink(cancel) > 0
        words = [thing.text() for kind in (QLabel, QPushButton) for thing in inside.findChildren(kind)]
        assert any("olour" in word for word in words) and not any("olor" in word for word in words)
        for field in inside.findChildren(QSpinBox):
            assert field.findChild(QLineEdit).width() > field.fontMetrics().horizontalAdvance("000"), "room for the number"
    finally:
        dialog.deleteLater()


def test_circle_indicators_contrast_with_the_themes_checkbox_text(qapp, tmp_path, monkeypatch) -> None:
    """Light themes (dark text) get dark rings; light-text themes keep the shipped white SVGs."""
    import core.settings.storage_paths as paths
    from tools.shipped_themes import shipped_themes
    from ui.settings_theme_runtime import set_active_settings_theme
    from ui.settings_theme_spec import DEFAULT_DARK_SETTINGS_THEME
    from ui.tabs import shared_styles
    monkeypatch.setattr(paths, "get_cache_dir", lambda profile=None: tmp_path)
    before = get_active_settings_theme()
    try:
        set_active_settings_theme(next(e.theme for e in shipped_themes("themes")
                                       if e.name.startswith("Polished Chrome")))
        style = shared_styles.CIRCLE_CHECKBOX_STYLE
        assert ":/srpss/ui/icons/circle_checkbox_" not in style
        text = get_active_settings_theme().color("control.checkbox.text")
        colour = f"#{text.r:02x}{text.g:02x}{text.b:02x}"
        written = sorted(tmp_path.glob("settings_indicators/*.svg"))
        assert len(written) == 6 and all(colour in path.read_text(encoding="utf-8") for path in written)
        set_active_settings_theme(DEFAULT_DARK_SETTINGS_THEME)
        assert shared_styles.CIRCLE_CHECKBOX_STYLE.count(":/srpss/ui/icons/circle_checkbox_") == 6
    finally:
        set_active_settings_theme(before)
