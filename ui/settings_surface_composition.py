"""Cached Settings surface composition and real semantic ink locations.

No Qt objects, palette files, paint callbacks or persistence owners live here.
Neutral fills solve a combined density target once; ink never adds panel density.
"""
from __future__ import annotations

from collections import defaultdict
from core.settings.surface_borders import is_decorative_border_role
from core.settings.surface_opacity import is_surface_role, settings_surface_density
from ui.settings_theme_spec import Rgba
from ui.theme_semantics import composite_over, contrast_ratio, relative_luminance

# Shell layers every Settings text sits on, bottom to top, above the material.
_SHELL = ("window.dialog_glass",)
_CONTENT = (*_SHELL, "content.surface")
_GROUP = (*_CONTENT, "panel.group.surface")
_SUBSECTION = (*_CONTENT, "panel.subsection.surface")
_SIDEBAR = (*_SHELL, "navigation.sidebar.surface")

# (text role, surfaces it sits on, large text). Each role may sit on several stacks; the worst counts.
SETTINGS_TEXT_STACKS: tuple[tuple[str, tuple[str, ...], bool], ...] = (
    ("window.titlebar.text", (*_SHELL, "window.titlebar.surface"), True),
    ("navigation.tab.text", (*_SIDEBAR, "navigation.tab.surface"), False),
    ("navigation.tab.hover_text", (*_SIDEBAR, "navigation.tab.hover_surface"), False),
    ("navigation.tab.selected_text", (*_SIDEBAR, "navigation.tab.selected_surface"), False),
    ("navigation.subtab.text", (*_CONTENT, "navigation.subtab.surface"), False),
    ("navigation.subtab.text", (*_CONTENT, "navigation.subtab.selected_surface"), False),
    ("text.primary", _CONTENT, False),
    ("text.primary", _GROUP, False),
    ("text.primary", _SUBSECTION, False),
    ("text.secondary", _CONTENT, False),
    ("text.secondary", _GROUP, False),
    ("text.secondary", _SUBSECTION, False),
    ("text.tertiary", _SUBSECTION, False),
    ("text.helper", _SUBSECTION, False),
    ("text.tertiary", _GROUP, False),
    ("text.helper", _GROUP, False),
    ("panel.group.text", _GROUP, False),
    ("panel.group.title_text", _GROUP, False),
    ("bucket.closed.text", (*_GROUP, "bucket.closed.surface"), False),
    ("bucket.open.text", (*_GROUP, "bucket.open.surface"), False),
    ("control.input.text", (*_GROUP, "control.input.surface"), False),
    ("control.input.text", (*_SUBSECTION, "control.input.surface"), False),
    ("control.button.text", (*_GROUP, "control.button.surface"), False),
    ("control.list.text", (*_SUBSECTION, "control.list.surface"), False),
    ("control.list.text", (*_SUBSECTION, "control.list.surface", "control.list.selected_surface"), False),
    ("control.checkbox.text", _GROUP, False),
    ("control.mode.text", (*_GROUP, "control.mode.surface"), False),
    ("control.mode.text", (*_SUBSECTION, "control.mode.surface"), False),
    ("control.setup_action.text", (*_GROUP, "control.setup_action.surface"), False),
    ("control.ghost_action.text", (*_GROUP, "control.ghost_action.surface"), False),
    ("about.blurb.text", (*_CONTENT, "about.card.surface"), False),
    ("about.hotkeys.text", (*_CONTENT, "about.card.surface"), False),
    ("about.hotkeys.text", (*_CONTENT, "about.card.surface", "about.link.surface"), False),
    ("about.link.text", (*_CONTENT, "about.card.surface", "about.link.surface"), False),
    ("about.notice.text", (*_CONTENT, "about.card.surface", "about.notice.surface"), False),
)

# (shadow token, the surfaces its shadow falls on). A shadow falls on every stack named for it. The scrollbar casts none.
SETTINGS_SHADOW_STACKS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("button.pill", _CONTENT), ("button.pill", _GROUP), ("button.pill", _SUBSECTION),
    ("input.spin_combo", _GROUP), ("input.spin_combo", _SUBSECTION),
    ("navigation.tab", _SIDEBAR), ("bucket.closed", _GROUP), ("bucket.open", _GROUP),
    ("panel.group", _CONTENT), ("shell.panel", _SHELL), ("popup.dialog", _CONTENT),
    ("text.title", (*_SHELL, "window.titlebar.surface")), ("text.page", _CONTENT),
    ("text.section", _CONTENT), ("text.section", _GROUP),
)


# Neutral fill parents follow the existing QSS/component owners. Shared controls
# keep their independent state recipe where they occur under different parents.
NEUTRAL_SURFACE_PARENTS = {
    "window.dialog_glass": (),
    "window.titlebar.surface": _SHELL,
    "content.surface": _SHELL,
    "navigation.sidebar.surface": _SHELL,
    "navigation.tab.surface": _SIDEBAR,
    "navigation.subtab.surface": _CONTENT,
    "panel.group.surface": _CONTENT,
    "panel.subsection.surface": _CONTENT,
    "control.list.surface": _SUBSECTION,
    "control.input.surface": _SUBSECTION,
    "about.card.surface": _CONTENT,
}


CONTROL_STATE_SURFACES = {"checked": "control.mode.checked_surface", "hover": "control.mode.hover_surface"}
CONTROL_STATE_TEXT_STACKS = tuple(
    (state, (*parent, surface))
    for state, surface in CONTROL_STATE_SURFACES.items() for parent in (_GROUP, _SUBSECTION)
)

# A disabled action button's label (``OutlinedButton``: secondary, source and the sidebar's Revert Changes) over the
# button fill under every parent it occurs in. Disabled text is exempt from the 4.5:1 text bar (an inactive control),
# but it must still read as a present, inactive label: the authored role is a dim ink at low alpha, which over light
# or translucent fills fell to 1.3-1.75:1 in about 70 of the 100 shipped themes (survey of 7 Dec). Where the other
# inks are corrected (every material; an Off theme without an adjustment is authoring identity, like its text) it
# holds WCAG's 3:1 non-text floor, polarity kept (alpha first, then the least move toward its own pole), well below
# every enabled ink's 4.5:1, so it never reads as clickable.
DISABLED_ACTION_TEXT_ROLE = "control.ghost_action.disabled_text"
DISABLED_ACTION_TEXT_STACKS = tuple((*parent, "control.button.surface") for parent in (_GROUP, _SUBSECTION, _SIDEBAR))
DISABLED_TEXT_FLOOR = 3.0

# A switched-off field (spin box, drop-down, text field): its words hold the same floor, and its frame steps back. A theme
# draws that frame in any colour it likes; left at full strength it was the brightest thing in its row, brighter in many
# themes than the frame of a field that can be used. It is mixed into the field it surrounds until it stands no more than
# this far from it: opaque, because a style sheet draws a rounded border in pieces, whose joints show in a translucent
# one. Its dots likewise.
SWITCHED_OFF_TEXT_ROLE = "control.input.disabled_text"
SWITCHED_OFF_FRAMES = (("control.input.disabled_border", 1.8), ("control.stepper.disabled_surface", 2.4))
FIELD_STACKS = tuple((*parent, "control.input.surface") for parent in (_GROUP, _SUBSECTION))

# The words of a switched-off row (a tick or a label, a tab, a segment) stand at that floor on their panel, neither above
# it nor below: one step down that reads in every theme. As authored they were hardly dimmer than a live row in some
# themes and nearly gone in others.
SWITCHED_OFF_WORDS = ("text.disabled", "control.mode.disabled_text")

# Words that say how something stands (free, connected, "Will stack with ..."; "Conflicts with ..."; failed): the
# theme's own success, warning and error colours, which it chose for icons, as text at the text bar.
STATUS_TEXT_ROLES = {"success": "popup.icon.success", "warning": "popup.icon.warning", "error": "popup.icon.error"}
STATUS_TEXT_STACKS = (_CONTENT, _GROUP, _SUBSECTION)
STATUS_TEXT_FLOOR = 4.5


def readable_disabled_ink(ink: Rgba, surface: Rgba) -> Rgba:
    """What a disabled menu row's text is drawn in, in Settings' menus, the tray's and the saver's: ``ink`` where it holds
    the floor above on the menu's ``surface``, else the faintest of its colour that does. The surface counts as solid:
    against a picture shining through, the floor would ask for the ink of a row that can be used."""
    return _correct_ink(ink, [(Rgba(surface.r, surface.g, surface.b), DISABLED_TEXT_FLOOR)])


def _switched_off_words(raw, colors, native):
    # Over the desktops a switched-off field's words are judged over (``_switched_off_fields``), for its reason.
    own = 0 if _is_light_ink(raw["text.primary"]) else 255      # the side of the live words: a dim grey has none
    panels = [_surface(native, colors, stack, desktop) for stack in (_GROUP, _SUBSECTION) for desktop in (own, 128)]

    def stands(ink):
        return min(contrast_ratio(composite_over(ink, panel), panel) for panel in panels)

    for role in SWITCHED_OFF_WORDS:
        ink = _correct_ink(raw[role], [(panel, DISABLED_TEXT_FLOOR) for panel in panels])
        if stands(ink) < DISABLED_TEXT_FLOOR:       # a panel this colour cannot be reached from: as far as it goes
            colors[role] = ink
            continue
        low, high = 0, ink.a
        while low < high:
            middle = (low + high) // 2
            low, high = ((low, middle) if stands(Rgba(ink.r, ink.g, ink.b, middle)) >= DISABLED_TEXT_FLOOR
                         else (middle + 1, high))
        colors[role] = Rgba(ink.r, ink.g, ink.b, low)


#: A popup's main button is filled as the chosen pill is (a shade further from its words where even those at their pole
#: would not be read on it); these are the two popup bodies it stands on.
MAIN_BUTTON_FILL = "@popup.main.fill"
_CHOSEN_PILL_FILL = "navigation.subtab.selected_surface"
_POPUP_BODIES = ("popup.container.surface", "color_picker.window")
# The material on that fill takes up to .19 from the words' 4.5:1 and .45 from the keyboard marker's 3:1 in the shipped
# themes: both are held that much higher on the flat fill, so that they stand at the bar as drawn.
MAIN_BUTTON_TEXT_FLOOR, MAIN_BUTTON_EDGE_FLOOR = 4.75, 3.55


def _main_button_ink(raw, colors):
    def grounds(fill):
        """What the words have to be read on, and how well. With room for the material on the bodies as they are painted:
        solid (``PopupSurface``)."""
        for body in _POPUP_BODIES:
            for desktop in (0, 255):
                yield composite_over(fill, composite_over(colors[body], Rgba(desktop, desktop, desktop))), 4.5
            yield composite_over(fill, Rgba(*colors[body].as_tuple()[:3])), MAIN_BUTTON_TEXT_FLOOR

    fill = colors[_CHOSEN_PILL_FILL]
    ink = _correct_ink(raw["navigation.subtab.text"], list(grounds(fill)), state_ink=True)
    away = Rgba(0, 0, 0) if _is_light_ink(ink) else Rgba(255, 255, 255)
    for _step in range(40):
        if all(contrast_ratio(composite_over(ink, under), under) >= bar for under, bar in grounds(fill)):
            break
        fill = Rgba(*_mixed(fill, away, .01).as_tuple()[:3], fill.a)
    colors["@popup.main.text"], colors[MAIN_BUTTON_FILL] = ink, fill


#: The outline of a value field (spin box, drop-down) in faint relief: how much lighter its top side is than the other
#: two, and darker its foot. Not a gradient fill: with one, Qt measures a spin box 32 px narrower than it draws it.
FIELD_EDGE_LIT = FIELD_EDGE_SHADE = .3


def _field_edges(raw, colors, native):
    # Opaque: a style sheet draws a rounded border in pieces, whose joints show in a translucent one. A theme that draws
    # no edge (Borderless) keeps none.
    border = colors["control.input.border"]
    own = 0 if _is_light_ink(raw["control.input.text"]) else 255
    edge = (composite_over(border, _surface(native, colors, FIELD_STACKS[0], own)) if border.a else border)
    for name, toward, share in (("edge", edge, 0.0), ("lit", Rgba(255, 255, 255), FIELD_EDGE_LIT),
                                ("shade", Rgba(0, 0, 0), FIELD_EDGE_SHADE)):
        colors[f"@field.{name}"] = Rgba(*_mixed(edge, toward, share).as_tuple()[:3], edge.a)


def _state_inks(raw, colors, native):
    _switched_off_words(raw, colors, native)
    _field_edges(raw, colors, native)
    _main_button_ink(raw, colors)
    locations = defaultdict(list)
    for state, stack in CONTROL_STATE_TEXT_STACKS:
        locations[state].extend((_surface(native, colors, stack, pole), 5.1) for pole in (0, 255))
    for state, surfaces in locations.items():
        # A state fill may sit on the other side of the authored ink (a dark checked pill
        # under dark mode text): its derived ink may flip polarity when nothing else reads.
        colors[f"@control.mode.{state}"] = _correct_ink(raw["control.mode.text"], surfaces,
                                                        state_ink=True)
    colors["@window.composed"] = combine_surface_tint(colors["window.dialog_glass"], native)
    return colors, native


def combine_surface_tint(surface, tint):
    """Source-over to transparent; preserve alpha rather than baking a desktop."""
    if tint is None:
        return surface
    top, bottom = surface.a / 255.0, tint.a / 255.0
    alpha = top + bottom * (1.0 - top)
    if alpha <= 0.0:
        return Rgba(0, 0, 0, 0)
    channels = [round((a * top + b * bottom * (1.0 - top)) / alpha)
                for a, b in zip(surface.as_tuple()[:3], tint.as_tuple()[:3])]
    return Rgba(*channels, round(alpha * 255))


def native_backdrop_request(mode):
    """Shared native mechanism: Qt owns tint; every enabled material uses blur."""
    return ("off" if mode == "off" else "glass", None)


def _density(tint, colors, stack):
    transmission = 1.0 if tint is None else 1.0 - tint.a / 255.0
    for role in stack:
        transmission *= 1.0 - colors[role].a / 255.0
    return 1.0 - transmission


def _surface(tint, colors, stack, pole):
    base = Rgba(pole, pole, pole)
    if tint is not None:
        base = composite_over(tint, base)
    for role in stack:
        base = composite_over(colors[role], base)
    return base


def _correct_ink(ink, locations, *, state_ink=False):
    """Raise alpha, then correct contrast without reversing authored ink polarity.

    ``state_ink``: a derived checked/hover ink for its own state fill. Only it may cross to
    the opposite pole, and only when neither alpha nor its own pole reaches the bar; ordinary
    semantic inks always keep their polarity."""
    def quality(candidate):
        return min(contrast_ratio(composite_over(candidate, surface), surface) / bar
                   for surface, bar in locations)

    if quality(ink) >= 1.0:
        return ink
    opaque = Rgba(ink.r, ink.g, ink.b)
    if quality(opaque) >= 1.0:
        low, high = ink.a, 255
        while low < high:
            middle = (low + high) // 2
            if quality(Rgba(ink.r, ink.g, ink.b, middle)) >= 1.0:
                high = middle
            else:
                low = middle + 1
        return Rgba(ink.r, ink.g, ink.b, low)

    # The same text can sit above both black and white desktops. An unconstrained
    # worst-case solver can turn authored white-on-dark ink into a mid-grey (or
    # dark ink into light grey) just to balance those extreme samples. Preserve
    # whichever polarity the authored ink already supports most strongly.
    luminances = [(relative_luminance(surface), bar) for surface, bar in locations]
    ink_luminance = relative_luminance(opaque)
    reference_luminance = max(
        luminances,
        key=lambda entry: (max(ink_luminance, entry[0]) + .05)
                          / (min(ink_luminance, entry[0]) + .05),
    )[0]
    pole = 255 if ink_luminance >= reference_luminance else 0
    def opaque_quality(candidate):
        light = relative_luminance(candidate)
        return min(((max(light, background) + .05) / (min(light, background) + .05)) / bar
                   for background, bar in luminances)

    # Retain useful corrections for truly light/dark surfaces, without ever
    # crossing to the opposite foreground polarity (a state ink alone may, after its own pole
    # fails). No surface fills are edited.
    def beyond_every_location(candidate, target):
        # A flipped ink must sit on its new side of every location (never a grey between them).
        light = relative_luminance(candidate)
        return all(light > background if target == 255 else light < background
                   for background, _bar in luminances)

    for target in ((pole, 255 - pole) if state_ink else (pole,)):
        for amount in range(1, 256):
            candidate = Rgba(*(round(channel + (target - channel) * amount / 255)
                               for channel in (ink.r, ink.g, ink.b)))
            if opaque_quality(candidate) >= 1.0 and (target == pole
                                                     or beyond_every_location(candidate, target)):
                return candidate
    # If the requested contrast cannot coexist with the theme's ink polarity,
    # return its authored RGB at full alpha. The background owner, not an
    # unintended text recolouring, must resolve any remaining contrast failure.
    return opaque


def _is_light_ink(ink):
    return relative_luminance(Rgba(ink.r, ink.g, ink.b)) >= .18


def _switched_off_fields(raw, colors, native):
    # Judged over a desktop as dark (or as light) as the theme, up to a mid grey: asked to hold over the opposite
    # extreme as well, the words in clear Glass came out as strong as those of a field that can be used.
    own = 0 if _is_light_ink(raw["control.input.text"]) else 255
    fields = [_surface(native, colors, stack, desktop) for stack in FIELD_STACKS for desktop in (own, 128)]
    colors[SWITCHED_OFF_TEXT_ROLE] = _correct_ink(raw[SWITCHED_OFF_TEXT_ROLE],
                                                  [(field, DISABLED_TEXT_FLOOR) for field in fields])
    field = fields[0]
    for role, most in SWITCHED_OFF_FRAMES:
        frame = raw[role]
        if frame.a == 0:
            continue

        def mixed(strength):
            return composite_over(Rgba(frame.r, frame.g, frame.b, strength), field)

        low, high = 0, frame.a
        while low < high:
            middle = (low + high + 1) // 2
            low, high = (middle, high) if contrast_ratio(mixed(middle), field) <= most else (low, middle - 1)
        colors[role] = mixed(low)


def status_ink(raw, colors, native, kind):
    """The colour of status words (``STATUS_TEXT_ROLES``) on the composed ``colors``. Asked for when words are shown: most
    projections (a list of themes) never need it."""
    pole = 255 if _is_light_ink(raw["text.primary"]) else 0
    ink = raw[STATUS_TEXT_ROLES[kind]]
    if _is_light_ink(ink) != (pole == 255):         # icons for pale popups in a dark window, or the reverse
        ink = next(tint for tint in (Rgba(*(round(c + (pole - c) * step / 100) for c in ink.as_tuple()[:3]))
                                     for step in range(1, 101)) if _is_light_ink(tint) == (pole == 255))
    # At least over a desktop like the theme's own; over the opposite one too where the colour can do both.
    for desktops in ((255 - pole,), (0, 255)):
        ink = _correct_ink(ink, [(_surface(native, colors, stack, desktop), STATUS_TEXT_FLOOR)
                                 for stack in STATUS_TEXT_STACKS for desktop in desktops])
    covered = colors[PANEL_RELIEF_ROLE].a / 255         # as far as the panels under them cover for their own words
    if not covered:
        return ink
    most = max(ink.r, ink.g, ink.b, 1)                  # as bright as its colour goes, before it turns pale
    vivid = Rgba(*(round(channel * 255 / most) for channel in (ink.r, ink.g, ink.b)))
    raised = _raised(ink, (vivid, _pole(True)) if pole else (_pole(False),),
                     [_surface(native, colors, stack, desktop) for stack in (_GROUP, _SUBSECTION) for desktop in (0, 255)])
    return _mixed(ink, raised, covered)


BUCKET_RAIL_ROLE = "@bucket.rail"

# The window's buttons (minimise, maximise, close) are strokes on the window's glass, with nothing under them. Where the
# glass lets so much of the desktop through that they fall under this contrast (WCAG's for things that are not text) over
# a white or a black one, a tight shadow of the opposite pole lies around them (``ui/widgets/window_button.py``). They
# never get a box to rest in: one was tried for a day and looked foreign on the glass (operator, 28 Dec).
TITLEBAR_STROKE_FLOOR = 3.0


def _worst_contrast(native, colors, one, other):
    """The least contrast of two fills on the window's glass, or of an ink on a fill (``one`` drawn over ``other``)."""
    return min(contrast_ratio(composite_over(one, surface), surface)
               for surface in (composite_over(other, _surface(native, colors, _SHELL, pole)) for pole in (0, 255)))


# The title, the headings and the sidebar's words stand on the glass itself. A theme's cast shadow (a hard copy, a few
# pixels away) belongs to them; over something bright behind clear glass it reads as a smear. In a theme where any of them
# can fall under this contrast they all get a tight shadow around them instead, of the opposite pole.
WORDS_ON_GLASS = (("window.titlebar.text", (*_SHELL, "window.titlebar.surface")), ("text.primary", _CONTENT),
                  ("navigation.tab.text", (*_SIDEBAR, "navigation.tab.surface")))
WORDS_ON_GLASS_FLOOR = 3.0


def _words_on_glass(colors, native, ring):
    ink = colors["window.titlebar.text"]
    lost = any(contrast_ratio(composite_over(colors[role], surface), surface) < WORDS_ON_GLASS_FLOOR
               for role, stack in WORDS_ON_GLASS
               for surface in (_surface(native, colors, stack, desktop) for desktop in (0, 255)))
    pole = 0 if _is_light_ink(ink) else 255
    colors["@text.halo"] = Rgba(pole, pole, pole, round(255 * ring) if lost else 0)


def _carried_by_a_shadow(edge, ink):
    """The focus edge where a tight shadow of the pole opposite to ``ink`` carries it: ``edge`` if that shadow can."""
    return edge if edge.a and _is_light_ink(edge) == _is_light_ink(ink) else ink


# What a push button of Settings can be filled with where the keyboard stands on it, and the ink on it: the sidebar's
# pages, the heads that fold, a popup's main button, and every other one; at rest and chosen (open).
_PILL = (*_CONTENT, "navigation.subtab.surface")
FOCUS_GROUNDS = {
    ("page", False): ("navigation.tab.text", ((*_SIDEBAR, "navigation.tab.surface"),)),
    ("page", True): ("navigation.tab.selected_text", ((*_SIDEBAR, "navigation.tab.selected_surface"),)),
    ("button", False): ("control.button.text", (
        *((*parent, "control.button.surface") for parent in (_CONTENT, _GROUP, _SUBSECTION, _SIDEBAR)), _PILL,
        (*_GROUP, "control.mode.surface"), (*_SUBSECTION, "control.mode.surface"),
        (*_GROUP, "control.setup_action.surface"), (*_CONTENT, "about.card.surface", "about.link.surface"))),
    ("button", True): ("navigation.subtab.text", (
        (*_CONTENT, "navigation.subtab.selected_surface"), (*_GROUP, "control.mode.checked_surface"),
        (*_SUBSECTION, "control.mode.checked_surface"))),
    ("main", True): ("@popup.main.text", tuple((body, MAIN_BUTTON_FILL) for body in _POPUP_BODIES)),
    ("fold", False): ("bucket.closed.text", tuple((*under, "bucket.closed.surface") for under in (_CONTENT, _GROUP, _SUBSECTION))),
    ("fold", True): ("bucket.open.text", tuple((*under, "bucket.open.surface") for under in (_CONTENT, _GROUP, _SUBSECTION))),
}


def focus_edge(colors, native, kind, chosen):
    """(the edge of keyboard focus on a push button, the tight shadow around it) on the composed ``colors``: the look the
    window's buttons have. Asked for when the keyboard first comes to such a button. A ``swatch`` is filled with any colour
    the user likes: it has the edge of the buttons beside it, and always a shadow of the other pole that carries it."""
    if kind == "swatch":
        edge, shade = focus_edge(colors, native, "button", False)
        pole = 0 if _is_light_ink(edge) else 255
        return edge, shade if shade.a else Rgba(pole, pole, pole)
    ink, stacks = FOCUS_GROUNDS[kind, chosen]
    floor = MAIN_BUTTON_EDGE_FLOOR if kind == "main" else TITLEBAR_STROKE_FLOOR
    # A popup's body is painted solid (``PopupSurface``).
    painted = {**colors, **{body: Rgba(*colors[body].as_tuple()[:3]) for body in _POPUP_BODIES}}
    fills = [(_surface(native, painted, stack, desktop), floor) for stack in stacks for desktop in (0, 255)]
    edge, clear = colors["control.mode.checked_border"], Rgba(0, 0, 0, 0)
    seen = _correct_ink(edge, fills, state_ink=True)
    if min(contrast_ratio(composite_over(seen, fill), fill) for fill, _floor in fills) >= floor:
        return seen, clear
    pole = 0 if _is_light_ink(colors[ink]) else 255
    return _carried_by_a_shadow(edge, colors[ink]), Rgba(pole, pole, pole)


def _titlebar_buttons(colors, native):
    ink = colors["window.titlebar.text"]
    bare = _worst_contrast(native, colors, ink, colors["window.titlebar.button.surface"])
    edge = colors["control.mode.checked_border"]
    pole = 0 if _is_light_ink(ink) else 255
    colors["@titlebar.button.text"] = ink
    colors["@titlebar.button.halo"] = Rgba(pole, pole, pole, 255 if bare < TITLEBAR_STROKE_FLOOR else 0)
    # Keyboard focus: the edge the theme's choices and switches draw. Where the shadow has to carry it, it is one the
    # shadow can carry; elsewhere it is held to the strokes' floor on the glass itself.
    if bare < TITLEBAR_STROKE_FLOOR:
        colors["@titlebar.button.focus"] = _carried_by_a_shadow(edge, ink)
    else:
        fills = [(composite_over(colors["window.titlebar.button.surface"], _surface(native, colors, _SHELL, desktop)),
                  TITLEBAR_STROKE_FLOOR) for desktop in (0, 255)]
        colors["@titlebar.button.focus"] = _correct_ink(edge, fills, state_ink=True)


# Usage Ratio on the Sources page is a panel like the group boxes and stays one while it is off: only what stands in it
# goes quiet. Its figures are the panel's own words, dimmed as far as switched-off words may be over any desktop, and always
# by a fifth; its slider and notches are the panels' edge, brought as near to the panel's fill as a switched-off field's is.
QUIET_WORDS_SHARE = .8


def _switched_off_on_a_panel(raw, colors, native):
    fill, words = colors[_SUBSECTION[-1]].as_tuple()[:3], colors["text.primary"]
    surfaces = [_surface(native, colors, _SUBSECTION, desktop) for desktop in (0, 255)]

    def read(ink):
        return min(contrast_ratio(composite_over(ink, surface), surface) for surface in surfaces)

    def nearer(color, holds):
        """``color`` moved toward the fill, as far as it holds."""
        best = Rgba(*color.as_tuple()[:3])
        for step in range(1, 101):
            moved = Rgba(*(round(c + (t - c) * step / 100) for c, t in zip(color.as_tuple()[:3], fill)))
            if not holds(moved):
                break
            best = moved
        return best

    least = min(DISABLED_TEXT_FLOOR, read(words) * QUIET_WORDS_SHARE)
    colors["@panel.off_text"] = nearer(words, lambda ink: read(ink) >= least)
    colors["@panel.off_line"] = nearer(raw["panel.border"], lambda line: contrast_ratio(line, Rgba(*fill)) >= SWITCHED_OFF_FRAMES[0][1])


# A slider's filled part and the edge of its handle, on the panel they lie on: many themes drew them in a colour close to
# their panels', fainter than a slider that is switched off. They are moved toward the panels' own edge, and past it toward
# the panel's words, by the least that brings them this far from the panel over any desktop. Where controls have no edge
# (Borderless Settings) the handle's own fill is moved in the edge's place.
SLIDER_FILL_FLOOR, SLIDER_HANDLE_FLOOR = 2.4, 3.0
SLIDER_HANDLE_EDGES = ("slider.handle.border", "slider.handle.hover_border", "slider.handle.pressed_border",
                       "slider.handle.active_border")


def _sliders_in_sight(theme, colors, native, borderless):
    surfaces = [_surface(native, colors, _SUBSECTION, desktop) for desktop in (0, 255)]

    def stands(color):
        return min(contrast_ratio(composite_over(color, surface), surface) for surface in surfaces)

    def moved(color, step):
        """100 steps to the panels' edge, 100 more to the panel's words."""
        for aim in (theme.colors["panel.border"], colors["text.primary"]):
            share = min(step, 100) / 100
            color = Rgba(*(round(c + (a - c) * share) for c, a in zip(color.as_tuple()[:3], aim.as_tuple()[:3])),
                         round(color.a + (255 - color.a) * share))
            if (step := step - 100) <= 0:
                break
        return color

    steps = range(0, 200, 5)

    def fill_in_sight(name, floor):
        stops = theme.gradients[name].stops
        step = next((n for n in steps if max(stands(moved(stop.color, n)) for stop in stops) >= floor), 200)
        if step:
            colors[f"@{name}"] = tuple(moved(stop.color, step) for stop in stops)

    fill_in_sight("slider.fill.surface", SLIDER_FILL_FLOOR)
    for role in SLIDER_HANDLE_EDGES:
        if borderless:
            fill_in_sight(role.replace("border", "surface"), SLIDER_HANDLE_FLOOR)
            continue
        edges = (moved(theme.colors[role], n) for n in steps)
        colors[role] = next((edge for edge in edges if stands(edge) >= SLIDER_HANDLE_FLOOR), moved(theme.colors[role], 200))


def project_settings_composition(theme, adjustment, *, borderless=False):
    """One finite derived colour/native map per immutable theme and override.

    Adds the derived connector-rail colour: structure, not decoration, so it is its own role (the theme's open
    bucket border colour today) and no border treatment of the header ever reaches it. Borderless Settings
    projects every decorative border role to transparent (same colour, alpha 0: widths and layout are kept) and
    gives the input fields their own readable fill, since the edge no longer shapes them."""
    colors, native = _project_composition(theme, adjustment)
    colors[BUCKET_RAIL_ROLE] = theme.colors["bucket.open.border"]
    if borderless:
        _readable_fields(theme.colors, colors, native)
    _switched_off_fields(theme.colors, colors, native)
    if borderless:
        for role, color in list(colors.items()):
            if is_decorative_border_role(role):
                colors[role] = Rgba(color.r, color.g, color.b, 0)
    _readable_steppers(colors, native)
    _titlebar_buttons(colors, native)
    _words_on_glass(colors, native, theme.values["text.ring"])
    _switched_off_on_a_panel(theme.colors, colors, native)
    _sliders_in_sight(theme, colors, native, borderless)
    return colors, native


# Input fields that the (removed) edge used to shape, and the least contrast between a field's fill and the panel
# it sits on (WCAG ratio of the composited colours, best over a black and a white desktop).
BORDERLESS_FIELD_ROLES = ("control.input.surface", "control.input.hover_surface", "control.input.focus_surface",
                          "sources.rss_input.surface")
BORDERLESS_FIELD_CONTRAST = 1.25


def _readable_fields(raw, colors, native):
    """Keep every input field a readable shape without its edge: a fill that is too close to its panel is moved
    toward the theme's own input edge colour, by the least amount that reaches the contrast floor; fills that
    already stand apart are untouched. (Legibility is checked against the theme's own ink, never re-inked.)"""
    edge = raw["control.input.border"]
    ink = colors["control.input.text"]
    ink_is_light = _is_light_ink(ink)
    opposite = Rgba(0, 0, 0) if ink_is_light else Rgba(255, 255, 255)   # away from the ink: always legible
    text_roles = ("control.input.surface", "control.input.hover_surface", "control.input.focus_surface")

    def legibility(trial, role):
        if role not in text_roles:
            return 99.0
        return min(contrast_ratio(composite_over(ink, surface), surface)
                   for parent in (_GROUP, _SUBSECTION) for pole in (0, 255)
                   for surface in (_surface(native, trial, (*parent, role), pole),))

    for role in BORDERLESS_FIELD_ROLES:
        fill = colors.get(role)
        if fill is None or fill.a == 0:
            continue

        def separation(candidate):
            trial = {**colors, role: candidate}
            # Best of a black and a white desktop: through a translucent (Glass) panel no single fill can stand
            # apart from both extremes, and it must be visible over at least the desktop it is meant for.
            return max(contrast_ratio(_surface(native, trial, _SUBSECTION, pole),
                                      _surface(native, trial, (*_SUBSECTION, role), pole)) for pole in (0, 255))

        if separation(fill) >= BORDERLESS_FIELD_CONTRAST:
            continue
        need = min(4.5, legibility(colors, role))       # the value text stays as legible as the theme made it
        chosen = None
        # Paths: the colour toward the theme's own input edge colour, then toward the pole away from the ink (dark ink
        # the other way round: a pale field dulled toward its edge colour melts into its own shadow, a white one lifts);
        # each first moves the colour and then (material themes solve their fields to a faint overlay) the
        # fill's alpha toward opaque. The first point that reaches the floor and keeps the text is the least change.
        for target in ((edge, opposite) if ink_is_light else (opposite, edge)):
            for step in range(1, 201):
                weight = min(step, 100) / 100.0
                alpha = round(fill.a + (255 - fill.a) * max(0, step - 100) / 100.0)
                candidate = Rgba(*(round(f + (t - f) * weight) for f, t in ((fill.r, target.r), (fill.g, target.g),
                                                                             (fill.b, target.b))), alpha)
                trial = {**colors, role: candidate}
                if separation(candidate) >= BORDERLESS_FIELD_CONTRAST and legibility(trial, role) >= need:
                    chosen = candidate
                    break
            if chosen is not None:
                break
        colors[role] = chosen or Rgba(opposite.r, opposite.g, opposite.b, 255)


# The spin-box dots and the combo knob, each on the fills it is drawn on: the resting one on a resting field, the one
# pointed at and the pressed one on a field that may be pointed at or have the focus. Each keeps this contrast (WCAG's
# for what is no text) in every theme, also a user's own; one that has it keeps the theme's colour. Where a window made very clear leaves it out of reach, the
# resting dot goes as far as it can and the other two keep the theme's colour, which says more there than a third white.
STEPPER_CONTRAST = 3.0
PRESSED_STEP = 1.6
STEPPER_FIELDS = {
    "control.stepper.surface": ("control.input.surface",),
    **{f"control.stepper.{state}": ("control.input.surface", "control.input.hover_surface", "control.input.focus_surface")
       for state in ("hover_surface", "pressed_surface")}}


def _readable_steppers(colors, native):
    for role, fields in STEPPER_FIELDS.items():
        stepper = colors.get(role)
        if stepper is None:
            continue
        surfaces = [_surface(native, colors, (*_SUBSECTION, field), pole)
                    for field in fields if colors.get(field) is not None for pole in (0, 255)]

        def worst(candidate):
            return min((contrast_ratio(composite_over(candidate, surface), surface) for surface in surfaces), default=99.0)

        if worst(stepper) >= STEPPER_CONTRAST:
            continue
        best = (worst(stepper), stepper)
        for pole in (0, 255):
            for step in range(1, 101):
                candidate = Rgba(*(round(c + (pole - c) * step / 100.0) for c in (stepper.r, stepper.g, stepper.b)),
                                 stepper.a)
                ratio = worst(candidate)
                if ratio > best[0]:
                    best = (ratio, candidate)
                if ratio >= STEPPER_CONTRAST:
                    break
            if best[0] >= STEPPER_CONTRAST:
                break
        if best[0] >= STEPPER_CONTRAST or role == "control.stepper.surface":
            colors[role] = best[1]
    _pressed_dot(colors, native)


def looks_the_same(first, second):
    """Two dots nobody tells apart."""
    return max(abs(a - b) for a, b in zip(first.as_tuple()[:3], second.as_tuple()[:3])) < 40


def _pressed_dot(colors, native):
    """The pressed dot answers the click: where it looks like the one pointed at, or like the resting one, it becomes the
    one pointed at, lighter or darker by ``PRESSED_STEP``, and stays as clear of the field as the dots are held to, or as
    that one is where a very clear window holds none to it."""
    rest, over, pressed = (colors.get(f"control.stepper.{state}surface") for state in ("", "hover_", "pressed_"))
    if None in (rest, over, pressed) or not (looks_the_same(pressed, over) or looks_the_same(pressed, rest)):
        return
    fields = [_surface(native, colors, (*_SUBSECTION, field), pole)
              for field in STEPPER_FIELDS["control.stepper.pressed_surface"] if colors.get(field) is not None for pole in (0, 255)]

    def clear(dot):
        return min((contrast_ratio(composite_over(dot, field), field) for field in fields), default=99.0)

    floor, found = min(STEPPER_CONTRAST, clear(over)) * .9, []
    for pole in (0, 255):
        for step in range(1, 101):
            dot = Rgba(*(round(c + (pole - c) * step / 100.0) for c in over.as_tuple()[:3]), pressed.a)
            if clear(dot) >= floor and not (looks_the_same(dot, rest) or looks_the_same(dot, over)):
                found.append((max(0.0, PRESSED_STEP - contrast_ratio(dot, over)), step, dot))
    if found:
        colors["control.stepper.pressed_surface"] = min(found, key=lambda one: one[:2])[2]


def _semantic_inks(raw, colors, native):
    locations = defaultdict(list)
    for role, stack, large in SETTINGS_TEXT_STACKS:
        if role not in raw or any(layer not in raw for layer in stack):
            continue
        # These actual shared styles render faint 10–11px runs; reserve only
        # the ink headroom needed by native core-glyph antialiasing evidence.
        minimum = 4.8 if role in ("text.tertiary", "text.helper") else 3.0 if large else 4.5
        for pole in (0, 255):
            locations[role].append((_surface(native, colors, stack, pole), minimum))
    for role, surfaces in locations.items():
        colors[role] = _correct_ink(raw[role], surfaces)


# The small, quiet words of Settings stand on its panels (group boxes, the pages' sections). Clear glass lets a bright
# desktop through them until the words are gone. There the panels cover more, by the least that keeps the words at this
# contrast (WCAG's for large text and shapes) over any desktop, and the page around them stays clear (operator, 28 Dec).
# A panel stays see-through: past this density of everything under the words it gets darker instead of denser.
# The words come first by getting brighter themselves: what they gain, the panels need not cover.
# One panel cannot serve light and dark words at once. Its main words lead: it covers for their side, and small words of
# the other side go over to it. A theme says how much of all this it takes (``panel.backing``).
PANEL_WORDS_FLOOR = 3.0
PANEL_MOST_DENSITY = .70
QUIET_WORDS_LIFT = .60
PANEL_BACKING = "panel.backing"
#: A panel, what lies under its words, and the words that lead on it.
PANEL_ROLES = (("panel.group.surface", _GROUP, "text.primary"), ("panel.subsection.surface", _SUBSECTION, "text.primary"),
               ("about.card.surface", (*_CONTENT, "about.card.surface"), "text.primary"),
               ("bucket.closed.surface", (*_CONTENT, "bucket.closed.surface"), "bucket.closed.text"),
               ("bucket.open.surface", (*_CONTENT, "bucket.open.surface"), "bucket.open.text"))
#: Every small word on them. Each gets at least as bright as the floor asks on the panel as it is then.
PANEL_WORDS = ("text.primary", "text.secondary", "text.tertiary", "text.helper", "panel.group.text", "about.blurb.text",
               "about.hotkeys.text", "bucket.closed.text", "bucket.open.text", "control.checkbox.text")
#: How much of the material's relief a panel wears (alpha), and what Guided Setup lays under the words on its page.
PANEL_RELIEF_ROLE, CONTENT_VEIL_ROLE = "@panel.relief", "@content.veil"


def _leading_side(colors, word):
    """Whether ``word`` is a light one on its panel: as its panel's main words are."""
    return _is_light_ink(colors[word if word.startswith("bucket.") else "text.primary"])


def _least_cover(native, colors, stack, fill, ink, light):
    """``fill`` as the top of ``stack``, with the least alpha at which ``ink`` holds the floor over any desktop;
    ``light``: the panel covers for light words."""
    trial = dict(colors)

    def held(candidate):
        trial[stack[-1]] = candidate
        return min(contrast_ratio(composite_over(ink, surface), surface)
                   for surface in (_surface(native, trial, stack, desktop) for desktop in (0, 255))) >= PANEL_WORDS_FLOOR

    under = _density(native, colors, stack[:-1])
    most = max(fill.a, round(255 * (1 - (1 - PANEL_MOST_DENSITY) / (1 - under)))) if under < PANEL_MOST_DENSITY else fill.a
    away = 0 if light else 255
    for step in range(0, 101, 4):
        tone = [round(channel + (away - channel) * step / 100) for channel in fill.as_tuple()[:3]]
        if held(Rgba(*tone, most)):
            break
    low, high = fill.a, most
    while low < high:
        middle = (low + high) // 2
        low, high = (low, middle) if held(Rgba(*tone, middle)) else (middle + 1, high)
    return Rgba(*tone, low)


def _uncovered(colors) -> dict[str, Rgba]:
    """Panels as their theme has them: no material laid on, and Guided Setup's fifth of black or white."""
    pole = 0 if _is_light_ink(colors["panel.group.text"]) else 255
    return {PANEL_RELIEF_ROLE: Rgba(255, 255, 255, 0), CONTENT_VEIL_ROLE: Rgba(pole, pole, pole, 51)}


def _mixed(ink, other, share):
    return Rgba(*(round(a + (b - a) * share) for a, b in zip(ink.as_tuple(), other.as_tuple())))


def _raised(ink, targets, surfaces):
    """``ink`` with the least of each colour in turn at which it holds the floor on every surface."""
    for target in targets:
        for step in range(0, 101, 5):
            raised = Rgba(*_mixed(ink, target, step / 100).as_tuple()[:3], ink.a if step == 0 else 255)
            if min((contrast_ratio(composite_over(raised, surface), surface) for surface in surfaces),
                   default=PANEL_WORDS_FLOOR) >= PANEL_WORDS_FLOOR:
                return raised
        ink = raised
    return ink


def _pole(light):
    """What light words are raised to, or dark ones."""
    return Rgba(255, 255, 255) if light else Rgba(0, 0, 0)


def _raise_words(colors, native):
    surfaces = {True: [], False: []}
    for role, stack, lead in PANEL_ROLES:
        if role in colors:
            surfaces[_is_light_ink(colors[lead])] += [_surface(native, colors, stack, desktop) for desktop in (0, 255)]
    for role in PANEL_WORDS:
        if role in colors:
            light = _leading_side(colors, role)
            colors[role] = _raised(colors[role], (_pole(light),), surfaces[light])


def _covered(raw, bare, native) -> dict[str, Rgba]:
    """``bare`` with panels that cover for their words, and the words that lie on them, as far as they can need it."""
    colors, covers = dict(bare), False
    main = _leading_side(colors, "text.secondary")
    quiet = colors["text.secondary"]
    ink = _mixed(quiet, Rgba(*_pole(main).as_tuple()[:3], quiet.a), QUIET_WORDS_LIFT)
    for role, stack, lead in PANEL_ROLES:
        if role not in raw or colors[role].a == 0:
            continue
        before, light = colors[role], _is_light_ink(colors[lead])
        # A bucket whose title is of the other side than the page's words covers for its title alone.
        now, then = (quiet, ink) if light == main else (colors[lead], colors[lead])
        if _least_cover(native, colors, stack, before, now, light) != before:
            covers = True
            colors[role] = _least_cover(native, colors, stack, before, then, light)
    if not covers:
        return bare
    colors[PANEL_RELIEF_ROLE] = Rgba(255, 255, 255, 255)
    panel = colors["panel.group.surface"]
    colors[CONTENT_VEIL_ROLE] = _least_cover(native, {**colors, CONTENT_VEIL_ROLE: panel}, (*_CONTENT, CONTENT_VEIL_ROLE),
                                             Rgba(panel.r, panel.g, panel.b, 51), ink, main)
    _semantic_inks({**raw, "text.secondary": ink}, colors, native)
    _raise_words(colors, native)
    return colors


_last_cover: list = [None, {}]           # a theme and what its cover changes: the Opacity slider asks at every step


def _what_the_cover_changes(theme) -> dict[str, tuple[int, ...]]:
    """Of each colour, how far the whole cover moves it at the theme's own Opacity."""
    if _last_cover[0] is not theme:
        bare, native = _project_glass(theme, 0.0)
        bare.update(_uncovered(bare))
        _last_cover[:] = theme, {role: tuple(b - a for a, b in zip(bare[role].as_tuple(), color.as_tuple()))
                                 for role, color in _covered(theme.colors, bare, native).items() if color != bare[role]}
    return _last_cover[1]


def _cover(theme, colors, native, adjustment) -> None:
    """As much of the cover as the theme takes. Somebody who asks for clearer glass (Opacity below zero) gets it: what the
    cover does at zero gives way in step, and a theme that has none there gets none."""
    colors.update(_uncovered(colors))
    share = theme.values[PANEL_BACKING] * (1.0 + min(0.0, adjustment))
    if share <= 0.0:
        return
    if adjustment >= 0:
        for role, color in _covered(theme.colors, colors, native).items():
            colors[role] = _mixed(colors[role], color, share)
        return
    for role, moved in _what_the_cover_changes(theme).items():
        colors[role] = Rgba(*(max(0, min(255, round(channel + by * share)))
                              for channel, by in zip(colors[role].as_tuple(), moved)))


def _project_glass(theme, adjustment):
    """Every fill as dense as the material and Opacity have it, and the words' inks on them; no panel covers yet."""
    raw = theme.colors
    native_raw = theme.backdrop.native_tint()
    mode = theme.backdrop.mode
    native = native_raw
    light = native_raw is not None and (.2126 * native_raw.r + .7152 * native_raw.g + .0722 * native_raw.b) >= 128
    if native_raw is not None:
        dark = (.2126 * native_raw.r + .7152 * native_raw.g + .0722 * native_raw.b) < 128
        alpha = max(1, round(255 * settings_surface_density(mode, native_raw.a / 255,
                                                           dark_surface=dark, light_material=light,
                                                           adjustment=adjustment)))
        native = Rgba(native_raw.r, native_raw.g, native_raw.b, alpha)
    colors = dict(raw)
    for role, color in raw.items():
        if not is_surface_role(role) or color.a == 0:
            continue
        dark = (.2126 * color.r + .7152 * color.g + .0722 * color.b) < 128
        parents = NEUTRAL_SURFACE_PARENTS.get(role)
        if parents is None:
            alpha = settings_surface_density(mode, color.a / 255, dark_surface=dark, light_material=light,
                                             adjustment=adjustment)
        else:
            # Resolve parent overlays first, regardless of authored map order.
            continue
        colors[role] = Rgba(color.r, color.g, color.b, round(255 * alpha))
    for role, parents in NEUTRAL_SURFACE_PARENTS.items():
        if role not in raw or any(parent not in raw for parent in parents):
            continue
        color = raw[role]
        if color.a == 0:
            continue
        dark = (.2126 * color.r + .7152 * color.g + .0722 * color.b) < 128
        target = settings_surface_density(mode, _density(native_raw, raw, (*parents, role)),
                                          dark_surface=dark, light_material=light, adjustment=adjustment)
        parent_density = _density(native, colors, parents)
        alpha = 0.0 if parent_density >= 1.0 else (target - parent_density) / (1.0 - parent_density)
        colors[role] = Rgba(color.r, color.g, color.b, round(255 * max(0.0, min(1.0, alpha))))
    _semantic_inks(raw, colors, native)
    return colors, native


def _project_composition(theme, adjustment):
    raw = theme.colors
    if theme.backdrop.mode == "off" and adjustment == 0:
        return _state_inks(raw, {**raw, **_uncovered(raw)}, theme.backdrop.native_tint())
    colors, native = _project_glass(theme, adjustment)
    _cover(theme, colors, native, adjustment)
    if DISABLED_ACTION_TEXT_ROLE in raw and all(layer in raw for stack in DISABLED_ACTION_TEXT_STACKS
                                                 for layer in stack):
        colors[DISABLED_ACTION_TEXT_ROLE] = _correct_ink(
            raw[DISABLED_ACTION_TEXT_ROLE],
            [(_surface(native, colors, stack, pole), DISABLED_TEXT_FLOOR)
             for stack in DISABLED_ACTION_TEXT_STACKS for pole in (0, 255)])
    return _state_inks(raw, colors, native)
