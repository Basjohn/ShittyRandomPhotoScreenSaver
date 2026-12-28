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


def _state_inks(raw, colors, native):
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
    return ink


BUCKET_RAIL_ROLE = "@bucket.rail"

# The window's buttons (minimise, maximise, close) lie on the window's glass with nothing under them. Where the glass lets
# so much of the desktop through that their strokes fall under this contrast (WCAG's for things that are not text) over a
# white or a black one, they take what the mode buttons on the same glass have: that surface, its edge and its ink. In
# every other theme they are drawn from their own roles.
TITLEBAR_STROKE_FLOOR = 3.0
# What a state's fill keeps from the plate it replaces: there the pointer has to change something one sees.
PLATE_STATE_STEP = 1.35


def _worst_contrast(native, colors, one, other):
    """The least contrast of two fills on the window's glass, or of an ink on a fill (``one`` drawn over ``other``)."""
    return min(contrast_ratio(composite_over(one, surface), surface)
               for surface in (composite_over(other, _surface(native, colors, _SHELL, pole)) for pole in (0, 255)))


def _titlebar_buttons(colors, native):
    ink, bare = colors["window.titlebar.text"], colors["window.titlebar.button.surface"]
    states = {"hover": "window.titlebar.button.hover", "pressed": "window.titlebar.button.pressed",
              "close_hover": "window.titlebar.close.hover"}
    on_plate = _worst_contrast(native, colors, ink, bare) < TITLEBAR_STROKE_FLOOR
    look = {"surface": bare, "border": Rgba(0, 0, 0, 0), "text": ink}
    for state, role in states.items():
        look[state], look[f"{state}_text"] = colors[role], ink
    if on_plate:
        plate, ink = colors["control.mode.surface"], colors["control.mode.text"]
        look.update(surface=plate, border=colors["control.mode.border"], text=ink)
        states.update(hover=CONTROL_STATE_SURFACES["hover"], pressed=CONTROL_STATE_SURFACES["checked"])
        for state in states:
            authored = colors[states[state]]
            authored = fill = Rgba(authored.r, authored.g, authored.b, max(authored.a, plate.a))
            for step in range(1, 101):              # the theme's own colour, or the least move toward the ink that shows
                if _worst_contrast(native, colors, Rgba(fill.r, fill.g, fill.b), plate) >= PLATE_STATE_STEP:
                    break
                fill = Rgba(*(round(c + (i - c) * step / 100) for c, i in zip(authored.as_tuple()[:3], ink.as_tuple()[:3])),
                            authored.a)
            under = [(composite_over(fill, _surface(native, colors, _SHELL, pole)), TITLEBAR_STROKE_FLOOR) for pole in (0, 255)]
            look[state], look[f"{state}_text"] = fill, _correct_ink(ink, under, state_ink=True)
    # The edge of keyboard focus: the one the theme's choices and switches draw, held to the strokes' floor on this glass.
    # Where the plate rests in an edge of that colour already, the strokes' own ink: a wider edge alone is not seen.
    fills = [(composite_over(look["surface"], _surface(native, colors, _SHELL, pole)), TITLEBAR_STROKE_FLOOR)
             for pole in (0, 255)]
    look["focus"] = _correct_ink(colors["control.mode.checked_border"], fills, state_ink=True)
    if look["border"].a and _worst_contrast(native, colors, look["focus"], look["border"]) < PLATE_STATE_STEP:
        look["focus"] = _correct_ink(look["text"], fills, state_ink=True)
    colors.update((f"@titlebar.button.{part}", color) for part, color in look.items())


# Usage Ratio on the Sources page: a frame with a slider and two figures, straight on the page. The figures hold the text
# bar on the frame's own fill, on and off. A theme may give the frame any fill for "off", and many give it their accent,
# which made it the loudest thing on the page: it is drawn no further than this from the fill it has while it is on, and its
# edge no further from that fill than a switched-off field's.
RATIO_ON, RATIO_OFF = "sources.ratio.surface", "sources.ratio.disabled_surface"
RATIO_OFF_STEP = 1.5


def _toward(color, target, most):
    """``color``, or the least move toward ``target`` that brings it within ``most`` of it; its own alpha."""
    for step in range(101):
        moved = Rgba(*(round(c + (t - c) * step / 100) for c, t in zip(color.as_tuple()[:3], target.as_tuple()[:3])), color.a)
        if contrast_ratio(Rgba(moved.r, moved.g, moved.b), Rgba(target.r, target.g, target.b)) <= most:
            break
    return moved


def _ratio_frame(raw, colors, native):
    off = _toward(colors[RATIO_OFF], colors[RATIO_ON], RATIO_OFF_STEP)
    look = {"off_surface": off, "off_border": _toward(colors["sources.ratio.disabled_border"], off, SWITCHED_OFF_FRAMES[0][1])}
    for part, ink, fill in (("text", colors["text.primary"], colors[RATIO_ON]), ("off_text", raw["text.disabled"], off)):
        look[part] = _correct_ink(ink, [(composite_over(fill, _surface(native, colors, _CONTENT, pole)), 4.5)
                                        for pole in (0, 255)])
    colors.update((f"@sources.ratio.{part}", color) for part, color in look.items())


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
    # With or without edges, the resting dots and combo knob stay visible on the resting field fill (the hover and
    # pressed colours are the theme's own unless Borderless moved a fill).
    _readable_steppers(colors, native, [role for role in STEPPER_FIELD_ROLES if colors.get(role) is not None],
                       roles=RESTING_STEPPER_ROLES)
    _titlebar_buttons(colors, native)
    _ratio_frame(theme.colors, colors, native)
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
    before = {role: colors.get(role) for role in BORDERLESS_FIELD_ROLES}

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
    moved = [role for role in BORDERLESS_FIELD_ROLES if role in colors and colors[role] != before[role]]
    if moved:
        _readable_steppers(colors, native, moved)


# The spin-box dots and the combo knob (one owner: the control.stepper roles) sit on the field fill; where the
# borderless projection moved a fill they keep this least contrast (WCAG non-text) against every moved fill.
BORDERLESS_STEPPER_ROLES = ("control.stepper.surface", "control.stepper.hover_surface",
                            "control.stepper.pressed_surface")
BORDERLESS_STEPPER_CONTRAST = 3.0
STEPPER_FIELD_ROLES = ("control.input.surface",)
RESTING_STEPPER_ROLES = ("control.stepper.surface",)


def _readable_steppers(colors, native, moved, roles=None):
    def worst(candidate, trial):
        return min(contrast_ratio(composite_over(candidate, surface), surface)
                   for role in moved for pole in (0, 255)
                   for surface in (_surface(native, trial, (*_SUBSECTION, role), pole),))

    for role in roles or BORDERLESS_STEPPER_ROLES:
        stepper = colors.get(role)
        if stepper is None or worst(stepper, colors) >= BORDERLESS_STEPPER_CONTRAST:
            continue
        best = (worst(stepper, colors), stepper)
        for pole in (0, 255):
            for step in range(1, 101):
                candidate = Rgba(*(round(c + (pole - c) * step / 100.0) for c in (stepper.r, stepper.g, stepper.b)),
                                 stepper.a)
                ratio = worst(candidate, colors)
                if ratio > best[0]:
                    best = (ratio, candidate)
                if ratio >= BORDERLESS_STEPPER_CONTRAST:
                    break
            if best[0] >= BORDERLESS_STEPPER_CONTRAST:
                break
        colors[role] = best[1]


def _project_composition(theme, adjustment):
    raw = theme.colors
    native_raw = theme.backdrop.native_tint()
    mode = theme.backdrop.mode
    if mode == "off" and adjustment == 0:
        return _state_inks(raw, dict(raw), native_raw)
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
    if DISABLED_ACTION_TEXT_ROLE in raw and all(layer in raw for stack in DISABLED_ACTION_TEXT_STACKS
                                                 for layer in stack):
        colors[DISABLED_ACTION_TEXT_ROLE] = _correct_ink(
            raw[DISABLED_ACTION_TEXT_ROLE],
            [(_surface(native, colors, stack, pole), DISABLED_TEXT_FLOOR)
             for stack in DISABLED_ACTION_TEXT_STACKS for pole in (0, 255)])
    return _state_inks(raw, colors, native)
