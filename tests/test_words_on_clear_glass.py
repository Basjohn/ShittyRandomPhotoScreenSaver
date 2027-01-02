"""Settings' words are read over any desktop in the themes of clear glass, and the glass stays glass (operator, 28 Dec:
"keep it with material").

No colour is named: every expectation derives from the theme."""
from __future__ import annotations

from dataclasses import replace
from pathlib import Path

import pytest
from PySide6.QtCore import QPoint, QRectF
from PySide6.QtGui import QColor, QImage, QPainter, QRegion
from PySide6.QtWidgets import QCheckBox, QGroupBox, QLabel, QVBoxLayout, QWidget

from ui import settings_surface_composition as composition
from ui.settings_surface_composition import (
    PANEL_MOST_DENSITY, PANEL_ROLES, PANEL_WORDS, PANEL_WORDS_FLOOR, WORDS_ON_GLASS, WORDS_ON_GLASS_FLOOR,
)
from ui.settings_theme_spec import DEFAULT_DARK_SETTINGS_THEME, Rgba
from ui.theme_semantics import composite_over, contrast_ratio, relative_luminance

ROOT = Path(__file__).resolve().parents[1]
ROUNDING = .05                                  # of 8-bit channels


def _themes():
    from tools.shipped_themes import shipped_themes
    return [DEFAULT_DARK_SETTINGS_THEME, *(entry.theme for entry in shipped_themes(ROOT / "themes"))]


def _colors(theme, stack):
    return {name: theme.color(name) for name in stack}


def _worst(theme, stack, ink) -> float:
    surfaces = [composition._surface(theme.material_tint(), _colors(theme, stack), stack, desktop) for desktop in (0, 255)]
    return min(contrast_ratio(composite_over(ink, surface), surface) for surface in surfaces)


def _covers(theme) -> bool:
    return bool(theme.derived_color("panel.relief").a)


@pytest.fixture(scope="module")
def clear():
    return [theme for theme in _themes() if _covers(theme)]


@pytest.fixture
def in_theme():
    from ui.settings_theme_runtime import set_active_settings_theme, get_active_settings_theme
    before = get_active_settings_theme()
    yield set_active_settings_theme
    set_active_settings_theme(before)


@pytest.mark.parametrize("theme", _themes(), ids=lambda theme: theme.name)
def test_every_small_word_on_a_panel_is_read_over_any_desktop(theme):
    if not _covers(theme):
        assert _worst(theme, composition._GROUP, theme.color("text.secondary")) >= PANEL_WORDS_FLOOR - ROUNDING
        return
    for word in PANEL_WORDS:
        for _role, stack, _lead in PANEL_ROLES:
            assert _worst(theme, stack, theme.color(word)) >= PANEL_WORDS_FLOOR - ROUNDING, (word, stack[-1])


def test_a_covering_panel_still_lets_the_desktop_through(clear):
    assert clear
    for theme in clear:
        under = composition._density(theme.material_tint(), _colors(theme, composition._CONTENT), composition._CONTENT)
        whole = composition._density(theme.material_tint(), _colors(theme, composition._GROUP), composition._GROUP)
        own = under + (1 - under) * theme.colors["panel.group.surface"].a / 255
        assert whole <= max(PANEL_MOST_DENSITY, own) + .01, theme.name


def test_a_panel_that_would_have_to_be_solid_gets_darker_instead(clear):
    """A fill as bright as the words it covers for: no share of it under the most a panel may have would do."""
    for theme in clear:
        light = composition._is_light_ink(theme.colors["text.primary"])
        grey = _with(theme, panel__group__surface=Rgba(*((150,) * 3 if light else (105,) * 3), 60))
        assert _worst(grey, composition._GROUP, grey.color("text.secondary")) >= PANEL_WORDS_FLOOR - ROUNDING, theme.name
        assert composition._density(grey.material_tint(), _colors(grey, composition._GROUP),
                                    composition._GROUP) <= PANEL_MOST_DENSITY + .01, theme.name


def _at(theme, opacity):
    return composition._project_composition(theme, opacity)[0]


def test_clearer_glass_takes_the_cover_away_in_step(clear):
    """Opacity below zero: all that the cover does fades with it, to nothing at the end, and never grows on the way."""
    for theme in clear:
        steps, plain = [_at(theme, opacity) for opacity in (0.0, -.25, -.5, -.75, -1.0)], _with(theme, {composition.PANEL_BACKING: 0.0})
        for name in ("panel.group.surface", "panel.subsection.surface", "@panel.relief", "@content.veil"):
            dense = [step[name].a for step in steps]
            assert dense == sorted(dense, reverse=True), (theme.name, name)
        assert steps[2]["@panel.relief"].a == pytest.approx(steps[0]["@panel.relief"].a / 2, abs=1)
        assert steps[-1] == _at(plain, -1.0), theme.name
        assert steps[2] != _at(plain, -.5), theme.name              # half of it is still there half way


def test_a_theme_without_a_cover_gets_none_at_any_opacity():
    for theme in _themes():
        if not _covers(theme):
            plain = _with(theme, {composition.PANEL_BACKING: 0.0})
            assert _at(theme, -.5) == _at(plain, -.5), theme.name


def test_status_words_are_read_on_a_covering_panel_and_keep_their_colour(clear):
    """The panel is as dark or bright as they were: "Connected" was gone over a bright desktop."""
    for theme in clear:
        said = {kind: theme.status_text(kind) for kind in composition.STATUS_TEXT_ROLES}
        for kind, ink in said.items():
            assert min(_worst(theme, stack, ink) for stack in (composition._GROUP, composition._SUBSECTION)) >= (
                PANEL_WORDS_FLOOR - ROUNDING), (theme.name, kind)
        own = {theme.colors[role] for role in composition.STATUS_TEXT_ROLES.values()}
        assert len(set(said.values())) == len(own), theme.name


def test_the_quiet_words_get_brighter_before_the_panels_get_denser(clear):
    for theme in clear:
        said, own = (relative_luminance(colors["text.secondary"]) for colors in (_at(theme, 0.0), theme.colors))
        assert said > own if composition._is_light_ink(theme.colors["text.primary"]) else said < own, theme.name


def test_guided_setup_lays_as_much_under_its_words_as_they_need(clear):
    stack = (*composition._CONTENT, "@content.veil")
    veiled = [theme for theme in clear if theme.derived_color("content.veil").a > 51]
    assert veiled
    for theme in clear:
        colors = {**_colors(theme, composition._CONTENT), "@content.veil": theme.derived_color("content.veil")}
        ink = theme.color("text.secondary")
        for desktop in (0, 255):
            surface = composition._surface(theme.material_tint(), colors, stack, desktop)
            assert contrast_ratio(composite_over(ink, surface), surface) >= PANEL_WORDS_FLOOR - ROUNDING, theme.name


def _with(theme, values=None, **colors):
    colors = {name.replace("__", "."): tone for name, tone in colors.items()}
    return replace(theme, colors={**theme.colors, **colors}, values={**theme.values, **(values or {})})


def _luminance(theme, stack):
    surfaces = [composition._surface(theme.material_tint(), _colors(theme, stack), stack, desktop) for desktop in (0, 255)]
    return [relative_luminance(surface) for surface in surfaces]


PALE, INKY = Rgba(214, 216, 220, 255), Rgba(38, 40, 44, 255)


def test_where_main_and_small_words_pull_apart_the_panel_follows_the_main_ones(clear):
    """Dark main words with pale small ones, and the other way round: one panel cannot serve both, so it covers for the
    main ones and the small ones come over to their side (operator, 28 Dec: "Ideally I want that though")."""
    for theme in clear:
        for main, small, panel in ((INKY, PALE, Rgba(236, 238, 240, 90)), (PALE, INKY, Rgba(30, 32, 36, 90))):
            split = _with(theme, text__primary=main, text__secondary=small, panel__group__text=main,
                          **{role.replace(".", "__"): panel for role, _stack, _lead in PANEL_ROLES},
                          bucket__closed__text=main, bucket__open__text=main)
            assert _covers(split), theme.name
            for word in PANEL_WORDS:
                assert composition._is_light_ink(split.color(word)) is (main is PALE), (theme.name, word)
                for _role, stack, _lead in PANEL_ROLES:
                    assert _worst(split, stack, split.color(word)) >= PANEL_WORDS_FLOOR - ROUNDING, (theme.name, word, stack[-1])
            ink = relative_luminance(split.color("text.primary"))
            assert all(level < ink if main is PALE else level > ink for level in _luminance(split, composition._GROUP))


def test_a_bucket_of_the_other_tone_covers_for_its_own_title(clear):
    for theme in clear:
        bucket = Rgba(24, 26, 30, 90)
        split = _with(theme, text__primary=INKY, text__secondary=INKY, panel__group__text=INKY,
                      **{role.replace(".", "__"): bucket if role.startswith("bucket") else Rgba(236, 238, 240, 90)
                         for role, _stack, _lead in PANEL_ROLES},
                      bucket__closed__text=PALE, bucket__open__text=PALE)
        for role, stack, lead in PANEL_ROLES:
            assert _worst(split, stack, split.color(lead)) >= PANEL_WORDS_FLOOR - ROUNDING, (theme.name, role)
            assert composition._is_light_ink(split.color(lead)) is role.startswith("bucket"), (theme.name, role)


def test_a_theme_says_how_much_backing_it_takes(clear):
    """Its own control in the Theme Studio: none is the theme as it was drawn before there was any."""
    for theme in clear:
        steps = [_with(theme, {composition.PANEL_BACKING: share}) for share in (0.0, .5, 1.0)]
        assert [_covers(step) for step in steps] == [False, True, True]
        read = [min(_worst(step, stack, step.color("text.secondary")) for _role, stack, _lead in PANEL_ROLES)
                for step in steps]
        assert read[0] < min(read[1:]) and read[0] < PANEL_WORDS_FLOOR <= read[2] + ROUNDING, theme.name
        for role, _stack, _lead in PANEL_ROLES:
            none, half, whole = (step.color(role).a for step in steps)
            assert half == pytest.approx((none + whole) / 2, abs=1), (theme.name, role)
        relief = [step.derived_color("panel.relief").a for step in steps]
        assert relief[0] == 0 < relief[1] < relief[2], theme.name


@pytest.mark.parametrize("theme", _themes(), ids=lambda theme: theme.name)
def test_words_on_the_glass_itself_have_a_tight_shadow_only_where_they_need_it(theme):
    lost = any(_worst(theme, stack, theme.color(role)) < WORDS_ON_GLASS_FLOOR for role, stack in WORDS_ON_GLASS)
    halo = theme.derived_color("text.halo")
    assert bool(halo.a) is lost
    if lost:
        ink = theme.color("window.titlebar.text")
        assert contrast_ratio(Rgba(ink.r, ink.g, ink.b), Rgba(halo.r, halo.g, halo.b)) >= WORDS_ON_GLASS_FLOOR


def test_a_theme_says_how_strong_the_ring_is_and_without_one_its_own_shadow_is_cast(in_theme, qt_app):
    lost = next(theme for theme in _themes() if theme.derived_color("text.halo").a == 255)
    strengths = [_with(lost, {"text.ring": share}) for share in (0.0, .5, 1.0)]
    assert [theme.derived_color("text.halo").a for theme in strengths] == [0, 128, 255]
    drawn = []
    for theme in strengths:
        in_theme(theme)
        page, words = _page(qt_app)[:2]
        drawn.append(page.grab().toImage())
        page.deleteLater()
    assert drawn[0] != drawn[1] != drawn[2] != drawn[0]


# How it is drawn -----------------------------------------------------------------------------------------------------
def _page(qt_app):
    """A page of Settings with one of each: a small line and a tick on the glass, and both again inside a panel."""
    from ui.settings_theme import _build_custom_styles
    from ui.settings_theme_runtime import get_active_settings_theme
    from ui.widgets.control_shadow import apply_shadows_to_existing

    page = QWidget()
    page.setStyleSheet(_build_custom_styles(get_active_settings_theme()))
    page.resize(500, 320)
    layout = QVBoxLayout(page)
    line, tick, panel = QLabel("A small line"), QCheckBox("A tick"), QGroupBox("Its Title")
    line.setStyleSheet("font-size: 11px;")
    inside = QVBoxLayout(panel)
    line_inside, tick_inside = QLabel("A small line"), QCheckBox("A tick")
    line_inside.setStyleSheet("font-size: 11px;")
    for widget in (line_inside, tick_inside):
        inside.addWidget(widget)
    for widget in (line, tick, panel):
        layout.addWidget(widget)
    page.show()
    apply_shadows_to_existing(page)
    qt_app.processEvents()
    return page, line, tick, panel, line_inside, tick_inside


def _blank(widget) -> QImage:
    """Its size at the scaling of its screen: a shadow is kept in the screen's own pixels."""
    dots = widget.devicePixelRatioF()
    image = QImage((widget.size().toSizeF() * dots).toSize(), QImage.Format.Format_ARGB32_Premultiplied)
    image.setDevicePixelRatio(dots)
    image.fill(0)
    return image


def _drawn(widget) -> QImage | None:
    helper = getattr(widget, "_settings_text_shadow_helper", None)
    if helper is None or helper.overlay is None:
        return None
    image = _blank(helper.overlay)
    helper.overlay.render(image, QPoint(), QRegion(), QWidget.RenderFlag(0))
    return image


def _is_empty(image) -> bool:
    return image is None or not any(image.pixelColor(x, y).alpha() for y in range(image.height()) for x in range(image.width()))


def test_small_lines_get_a_strip_and_ticks_a_ring_only_where_no_panel_carries_them(qt_app, in_theme, clear):
    in_theme(clear[0])
    page, line, tick, panel, line_inside, tick_inside = _page(qt_app)
    try:
        fill = clear[0].color("panel.group.surface")
        image = _drawn(line)
        middle = image.pixelColor(20, image.height() // 2)
        assert (middle.alpha(), middle.red()) == (pytest.approx(fill.a, abs=1), pytest.approx(fill.r, abs=2))
        assert not _is_empty(_drawn(tick))
        assert not _is_empty(_drawn(panel))                                             # its title stands above it
        assert _is_empty(_drawn(line_inside)) and _is_empty(_drawn(tick_inside))
        solid = next(theme for theme in _themes() if not theme.derived_color("text.halo").a)
        in_theme(solid)
        qt_app.processEvents()
        assert all(_is_empty(_drawn(widget)) for widget in (line, tick, panel))         # nothing of it stays behind
    finally:
        page.close()
        page.deleteLater()


def _centre(image, rows) -> tuple[float, float]:
    total = across = down = 0.0
    for y in range(min(rows, image.height())):
        for x in range(image.width()):
            weight = image.pixelColor(x, y).alpha()
            total, across, down = total + weight, across + weight * x, down + weight * y
    assert total
    return across / total, down / total


@pytest.mark.parametrize("title", ["Monitor Configuration", "Timing", "Input"])
def test_the_tight_shadow_lies_all_around_the_words_as_qt_draws_them(qt_app, in_theme, clear, monkeypatch, title):
    """One ring of no width is the words themselves: it must cover them, or the shadow leans to one side."""
    from ui.widgets import control_shadow

    in_theme(clear[0])
    monkeypatch.setattr(control_shadow, "_TEXT_HALO", ((0.0, 1.0),))
    monkeypatch.setattr(control_shadow, "_ALL_AROUND", ((0, 0),))
    page, _line, _tick, panel, *_inside = _page(qt_app)
    try:
        panel.setTitle(title)
        font = panel.font()
        font.setPixelSize(15)
        panel.setFont(font)
        qt_app.processEvents()
        ring, overlay = _drawn(panel), panel._settings_text_shadow_helper.overlay
        words = _blank(overlay)
        above = 19                                                                      # the frame begins below it
        panel.render(words, panel.pos() - overlay.pos(), QRegion(0, 0, panel.width(), above), QWidget.RenderFlag(0))
        rows = round((panel.y() - overlay.y() + above) * overlay.devicePixelRatioF())
        ours, qts = _centre(ring, rows), _centre(words, rows)
        assert abs(ours[0] - qts[0]) <= .1 and abs(ours[1] - qts[1]) <= .1
    finally:
        page.close()
        page.deleteLater()


def test_the_ring_around_a_tick_is_centred_on_it(qt_app, in_theme, clear):
    """Qt tells the room the style sheet keeps around the tick, not where the tick is."""
    from ui.tabs import shared_styles

    in_theme(clear[0])
    page, _line, tick, *_rest = _page(qt_app)
    try:
        tick.setStyleSheet(shared_styles.CIRCLE_CHECKBOX_STYLE)
        tick.setText("")
        qt_app.processEvents()

        def bounds(image, floor):
            hits = [(x, y) for y in range(image.height()) for x in range(image.width()) if image.pixelColor(x, y).alpha() > floor]
            return min(x for x, _ in hits), min(y for _, y in hits), max(x for x, _ in hits), max(y for _, y in hits)

        overlay = tick._settings_text_shadow_helper.overlay
        ring = _blank(overlay)
        tick.setText("x")                                   # without words nothing is drawn at all
        qt_app.processEvents()
        overlay.render(ring, QPoint(), QRegion(0, 0, 9 + 26, overlay.height()), QWidget.RenderFlag(0))
        box = _blank(overlay)
        tick.render(box, tick.pos() - overlay.pos(), QRegion(0, 0, 26, tick.height()), QWidget.RenderFlag(0))
        ours, qts = bounds(ring, 20), bounds(box, 100)
        for low, high in ((0, 2), (1, 3)):
            assert abs((ours[low] + ours[high]) - (qts[low] + qts[high])) <= 2
            assert ours[low] < qts[low] and ours[high] > qts[high]
    finally:
        page.close()
        page.deleteLater()


def test_what_a_panel_says_of_itself_counts_before_its_name(qt_app, in_theme, clear):
    """Guided Setup has a cover of its own and wears the page's name."""
    from ui.widgets.control_shadow import _stands_on_glass

    panel = QWidget()
    panel.setObjectName("contentArea")
    words = QLabel("Step 1", panel)
    assert _stands_on_glass(words)
    panel.setProperty("settingsPanel", True)
    assert not _stands_on_glass(words)
    panel.deleteLater()


def test_a_covering_panel_wears_light_and_shade_and_every_other_only_what_lies_in_its_material(qt_app, in_theme, clear):
    from ui.widgets.material_relief import lay_panel_relief

    def panel(desktop):
        image = QImage(300, 200, QImage.Format.Format_ARGB32_Premultiplied)
        image.fill(desktop)
        painter = QPainter(image)
        lay_panel_relief(painter, QRectF(0, 0, 300, 200), 10.0)
        painter.end()
        return image

    seen = set()
    for theme in clear:
        if theme.backdrop.mode in seen:
            continue
        seen.add(theme.backdrop.mode)
        in_theme(theme)
        bright, dark = panel(QColor(255, 255, 255)), panel(QColor(0, 0, 0))
        # Under the fill: shade over a bright desktop, light over a dark one, so that no word loses by it.
        assert bright.pixelColor(260, 170).lightness() < 245 and dark.pixelColor(20, 20).lightness() > 10
    solid = {theme.backdrop.mode: theme for theme in _themes() if not _covers(theme)}
    assert {"off", "mica", "smoked", "frosted"} <= set(solid)
    for mode, theme in solid.items():
        in_theme(theme)
        grey = panel(QColor(128, 128, 128))
        plain = all(grey.pixelColor(x, y) == QColor(128, 128, 128) for x in range(0, 300, 7) for y in range(0, 200, 7))
        assert plain == (mode not in ("acrylic", "mica", "smoked", "frosted")), mode


def test_on_a_fill_that_is_there_already_the_material_is_as_faint_as_it_would_show_through(qt_app, in_theme, clear):
    from ui.widgets.material_relief import lay_panel_relief

    in_theme(clear[0])
    left = []
    for over in (False, True):
        image = QImage(300, 200, QImage.Format.Format_ARGB32_Premultiplied)
        image.fill(QColor(255, 255, 255))
        painter = QPainter(image)
        lay_panel_relief(painter, QRectF(0, 0, 300, 200), 10.0, over=over)
        painter.end()
        left.append(255 - image.pixelColor(260, 170).lightness())
    assert 0 < left[1] < .6 * left[0]


def test_panels_say_that_they_are_panels_and_wear_the_material(qt_app, in_theme, clear, monkeypatch):
    """A group box is one by its kind; what else carries words says so itself, or they get a strip of their own."""
    from PySide6.QtWidgets import QPushButton

    from ui import settings_about_tab
    from ui.widgets import continuous_border, control_shadow

    in_theme(clear[0])
    laid = []
    for module in (settings_about_tab, continuous_border, control_shadow):
        monkeypatch.setattr(module, "lay_panel_relief", lambda *_a, _on=module.__name__, **_k: laid.append(_on))
    holder = QWidget()
    card, box, button = settings_about_tab._ContentCard(holder), QGroupBox("Its Title", holder), QPushButton(holder)
    veiled = QWidget(holder)                                            # Guided Setup's whole page
    veiled.setGeometry(230, 20, 60, 60)
    veiled.paintEvent = lambda _event: continuous_border.paint_content_frame(veiled, veil=True)
    for panel in (card, box, button):
        panel.setGeometry(20, 20, 200, 120)
        assert not control_shadow._stands_on_glass(QLabel("A small line", panel)), type(panel)
    assert control_shadow._stands_on_glass(QLabel("A small line", holder))
    holder.resize(300, 200)
    holder.show()
    control_shadow.apply_shadows_to_existing(holder)
    qt_app.processEvents()
    holder.grab()
    assert set(laid) == {settings_about_tab.__name__, control_shadow.__name__, continuous_border.__name__}
    holder.close()
    holder.deleteLater()


def _popup(_settings):
    from ui.widgets.continuous_border import PopupSurface

    return PopupSurface()


def _guided_setup(settings):
    from ui.onboarding.wizard import GuidedSetupPanel

    return GuidedSetupPanel(settings)


def _quality_card(settings):
    from ui.tabs.scene3d_quality_card import general_card

    return general_card(settings)


def _usage_ratio(settings):
    from ui.tabs.sources_tab import SourcesTab

    return SourcesTab(settings).ratio_frame


@pytest.mark.parametrize("build", [_popup, _guided_setup, _quality_card, _usage_ratio])
def test_words_on_the_apps_own_panels_get_no_strip(qt_app, settings_manager, build):
    from ui.widgets.control_shadow import _stands_on_glass

    panel = build(settings_manager)
    try:
        assert not _stands_on_glass(QLabel("A small line", panel))
    finally:
        panel.window().deleteLater()


def test_the_ring_follows_its_words_their_state_and_the_theme(qt_app, in_theme, clear):
    light = next(theme for theme in clear if composition._is_light_ink(theme.colors["text.primary"]))
    in_theme(light)
    page, _line, tick, *_rest = _page(qt_app)
    try:
        def strongest(image):
            return max(image.pixelColor(x, y).alpha() for y in range(image.height()) for x in range(image.width()))

        first = _drawn(tick)
        tick.setText("A TICK")                          # as wide a widget, other words
        other = _drawn(tick)
        assert other != first
        tick.setEnabled(False)
        assert 0 < strongest(_drawn(tick)) < strongest(other)
        tick.setEnabled(True)
        in_theme(_with(light, {"text.ring": .5}))
        qt_app.processEvents()
        assert 0 < strongest(_drawn(tick)) < strongest(other)
    finally:
        page.close()
        page.deleteLater()


def test_the_sidebars_icons_are_ringed_as_strongly_as_its_words(qt_app, in_theme, clear):
    from ui.widgets import control_shadow

    seen = []
    for share in (0.0, .1, 1.0):
        in_theme(_with(clear[0], {"text.ring": share}))
        holder = QWidget()
        icon = QLabel("i", holder)
        icon.setProperty("settingsNavIcon", True)
        control_shadow.apply_shadows_to_existing(holder)
        seen.append(icon.graphicsEffect().color())
        holder.deleteLater()
    halo = clear[0].derived_color("text.halo")
    assert seen[0] != seen[1]                                                       # without a ring: the cast shadow
    assert (seen[2].red(), seen[2].green(), seen[2].blue()) == (halo.r, halo.g, halo.b)
    assert seen[1].alpha() == pytest.approx(seen[2].alpha() * .1, abs=2)


def test_a_line_filled_in_later_has_its_strip_and_a_widget_takes_its_shadow_with_it(qt_app, in_theme, clear):
    from PySide6.QtCore import QCoreApplication, QEvent

    from ui.widgets import control_shadow

    in_theme(clear[0])
    page = _page(qt_app)[0]
    try:
        late = QLabel("", page)
        late.setStyleSheet("font-size: 11px;")
        page.layout().addWidget(late)
        control_shadow.apply_shadows_to_existing(late)
        qt_app.processEvents()
        assert _is_empty(_drawn(late))
        late.setText("Signed in")
        qt_app.processEvents()
        assert not _is_empty(_drawn(late))

        def shadows():
            return len(page.findChildren(control_shadow._TextShadowOverlay))

        there = shadows()
        late.deleteLater()                              # while Python still knows it
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        page.grab()
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        assert shadows() == there - 1
    finally:
        page.close()
        page.deleteLater()


def test_the_theme_studio_says_where_backing_and_ring_show():
    from ui.studio.appearance.parts import ONLY_WHEN

    for value in (composition.PANEL_BACKING, "text.ring"):
        assert any(f"settings.{value}".endswith(end) and when for end, when in ONLY_WHEN.items()), value
