"""Settings-theme bridge for the standalone SRPSS Foundry tools.

Foundries are tools, not SettingsDialog children. They therefore never read or
write product Settings state merely to look like Settings. This module reuses
the validated Settings theme reader + ThemeSpec semantics while each tool
keeps its own appearance preference.

Theme files are a deliberate frozen snapshot under ``tools/godzip_themes``.
They do not follow the application's live ``themes`` directory automatically:
repair tools must stay visually usable while the product tree is being changed.
The requested default is Default Dark Glass. If that snapshot is unavailable,
a Glass-backed fallback is derived from compiled Default Dark rather than from a
second hand-written palette.
"""
from __future__ import annotations

from dataclasses import dataclass, replace
from pathlib import Path
from ui.appearance_older_themes import OLDER_BUILTIN_SETTINGS_ID, OlderTheme, OlderThemes
from ui.settings_theme_qss import render_qss_color, render_qss_rgba255
from ui.settings_theme_spec import (
    DEFAULT_DARK_SETTINGS_THEME,
    NativeBackdropStyle,
    Rgba,
    SettingsThemeSpec,
)


FOUNDRY_DEFAULT_THEME_ID = "file:Default Dark [Single] [Glass].srtheme"
FOUNDRY_THEME_DIRECTORY = Path(__file__).resolve().parent / "godzip_themes"


@dataclass(frozen=True, slots=True)
class FoundryThemeResolution:
    """One resolved Foundry theme selection plus discovery diagnostics."""

    theme_id: str
    theme: SettingsThemeSpec
    catalog: tuple[OlderTheme, ...]
    used_fallback: bool
    warning: str | None = None


def _glass_fallback_theme() -> SettingsThemeSpec:
    """Return compiled Default Dark visuals with the requested Glass material."""

    return replace(
        DEFAULT_DARK_SETTINGS_THEME,
        name="Default Dark [Foundry Glass Fallback]",
        backdrop=NativeBackdropStyle(
            mode="glass",
            tint=Rgba(24, 24, 24, 0),
        ),
    )


def resolve_foundry_theme(
    requested_theme_id: str | None,
) -> FoundryThemeResolution:
    """Resolve Foundry's bundled theme without touching product Settings."""

    themes = OlderThemes(FOUNDRY_THEME_DIRECTORY)
    catalog = tuple(filter(None, (themes.settings_by_id(OLDER_BUILTIN_SETTINGS_ID),
                                  *map(themes.settings_theme, themes.settings_paths))))
    by_id = {entry.theme_id: entry for entry in catalog}
    requested = str(requested_theme_id or FOUNDRY_DEFAULT_THEME_ID).strip()
    if not requested:
        requested = FOUNDRY_DEFAULT_THEME_ID

    direct = by_id.get(requested)
    if direct is not None:
        return FoundryThemeResolution(
            theme_id=direct.theme_id,
            theme=direct.theme,
            catalog=catalog,
            used_fallback=False,
        )

    # A missing user-selected theme falls back to the explicit Foundry default
    # before considering the compiled catalogue fallback.  This keeps the tool
    # visually stable even if a user removes a custom theme file.
    preferred = by_id.get(FOUNDRY_DEFAULT_THEME_ID)
    if preferred is not None:
        warning = f"Theme {requested!r} is unavailable; using {preferred.theme.name}."
        return FoundryThemeResolution(
            theme_id=preferred.theme_id,
            theme=preferred.theme,
            catalog=catalog,
            used_fallback=True,
            warning=warning,
        )

    warning = "Default Dark Glass theme file is unavailable; using the compiled Default Dark palette with Glass backdrop."
    return FoundryThemeResolution(
        theme_id=FOUNDRY_DEFAULT_THEME_ID,
        theme=_glass_fallback_theme(),
        catalog=catalog,
        used_fallback=True,
        warning=warning,
    )


def theme_choices(catalog: tuple[OlderTheme, ...]) -> tuple[tuple[str, str], ...]:
    """Return selectable ``(theme_id, name)`` pairs in catalogue order."""

    return tuple((entry.theme_id, entry.theme.name) for entry in catalog)


def _rgba(theme: SettingsThemeSpec, token: str) -> str:
    return render_qss_rgba255(theme.color(token))


def _color(theme: SettingsThemeSpec, token: str) -> str:
    return render_qss_color(theme.color(token))


def _opaque(value: Rgba) -> Rgba:
    """Small interactive marks must not inherit the glass backdrop's alpha."""
    return replace(value, a=255)


def _mix_color(start: Rgba, end: Rgba, amount: float) -> Rgba:
    return Rgba(
        round(start.r + (end.r - start.r) * amount),
        round(start.g + (end.g - start.g) * amount),
        round(start.b + (end.b - start.b) * amount),
    )


def _contrast_ratio(first: Rgba, second: Rgba) -> float:
    def luminance(value: Rgba) -> float:
        def linear(channel: int) -> float:
            fraction = channel / 255.0
            return fraction / 12.92 if fraction <= 0.04045 else ((fraction + 0.055) / 1.055) ** 2.4

        return 0.2126 * linear(value.r) + 0.7152 * linear(value.g) + 0.0722 * linear(value.b)

    a, b = sorted((luminance(first), luminance(second)))
    return (b + 0.05) / (a + 0.05)


def _visible_indicator_color(preferred: Rgba, surface: Rgba, theme_ink: Rgba) -> Rgba:
    """Preserve authored hue where possible; give small marks 3:1 local contrast."""
    preferred = _opaque(preferred)
    surface = _opaque(surface)
    if _contrast_ratio(preferred, surface) >= 3.0:
        return preferred
    theme_ink = _opaque(theme_ink)
    target = theme_ink
    if _contrast_ratio(target, surface) < 3.0:
        target = max((Rgba(0, 0, 0), Rgba(255, 255, 255)), key=lambda c: _contrast_ratio(c, surface))
    # Walk toward a readable theme colour only as far as necessary.
    for step in range(1, 17):
        candidate = _mix_color(preferred, target, step / 16)
        if _contrast_ratio(candidate, surface) >= 3.0:
            return candidate
    return target


def _checkbox_palette(theme: SettingsThemeSpec) -> dict[str, Rgba]:
    """Foundry-local projection of checkbox roles; never rewrite theme files."""
    ink = _opaque(theme.color("control.checkbox.text"))
    empty = _opaque(theme.color("control.checkbox.indicator.surface"))
    filled = _visible_indicator_color(theme.color("control.checkbox.checked.surface"), empty, ink)
    ring = _visible_indicator_color(theme.color("control.checkbox.indicator.highlight_border"), empty, ink)
    filled_ring = _visible_indicator_color(theme.color("control.checkbox.checked.highlight_border"), filled, ink)
    panel = _opaque(theme.color("panel.subsection.surface"))
    return {
        "empty": empty,
        "filled": filled,
        "ring": ring,
        "filled_ring": filled_ring,
        "focus_ring": _visible_indicator_color(ink, empty, ring),
        "filled_focus_ring": _visible_indicator_color(ink, filled, filled_ring),
        "disabled_empty": _mix_color(empty, panel, 0.45),
        "disabled_filled": _mix_color(filled, panel, 0.45),
        "disabled_ring": _mix_color(ring, panel, 0.45),
        "disabled_filled_ring": _mix_color(filled_ring, panel, 0.45),
    }


def render_foundry_stylesheet(theme: SettingsThemeSpec, *, use_settings_controls: bool = False) -> str:
    """Render Foundry chrome entirely from Settings ``ThemeSpec`` semantics.

    Foundry deliberately owns its QSS structure while consuming the same semantic
    colour/backdrop roles as Settings.  It does not import the legacy Settings base stylesheet or
    mutate the product Settings theme selection.
    """

    # Foundry owns its structural QSS.  It consumes Settings ThemeSpec colour
    # semantics but deliberately does not consume the legacy Settings base stylesheet; that monolith is
    # retired from the product Settings architecture.
    base = ""
    primary = _color(theme, "text.primary")
    secondary = _color(theme, "text.secondary")
    tertiary = _color(theme, "text.tertiary")
    helper = _rgba(theme, "text.helper")
    panel = _rgba(theme, "panel.group.surface")
    subsection = _rgba(theme, "panel.subsection.surface")
    border = _rgba(theme, "panel.border")
    dialog = render_qss_rgba255(theme.window_surface())
    titlebar = _rgba(theme, "window.titlebar.surface")
    title_text = _color(theme, "window.titlebar.text")
    tab_surface = _rgba(theme, "navigation.subtab.surface")
    tab_hover = _rgba(theme, "navigation.subtab.hover_surface")
    tab_selected = _rgba(theme, "navigation.subtab.selected_surface")
    tab_text = _color(theme, "navigation.subtab.text")
    button_surface = _rgba(theme, "control.button.surface")
    button_hover = _rgba(theme, "control.button.hover_surface")
    button_pressed = _rgba(theme, "control.button.pressed_surface")
    button_border = _rgba(theme, "control.button.border")
    button_text = _color(theme, "control.button.text")
    action_surface = _rgba(theme, "control.setup_action.surface")
    action_hover = _rgba(theme, "control.setup_action.hover_surface")
    action_pressed = _rgba(theme, "control.setup_action.pressed_surface")
    action_border = _rgba(theme, "control.setup_action.border")
    action_text = _color(theme, "control.setup_action.text")
    input_surface = _rgba(theme, "control.input.surface")
    input_focus = _rgba(theme, "control.input.focus_surface")
    input_border = _rgba(theme, "control.input.border")
    input_text = _color(theme, "control.input.text")
    list_surface = _rgba(theme, "control.list.surface")
    list_border = _rgba(theme, "control.list.border")
    list_selected = _rgba(theme, "control.list.selected_surface")
    list_hover = _rgba(theme, "control.list.hover_surface")
    list_text = _color(theme, "control.list.text")
    checkbox_text = _color(theme, "control.checkbox.text")
    checkbox = {name: render_qss_color(value) for name, value in _checkbox_palette(theme).items()}
    tooltip_surface = _rgba(theme, "tooltip.surface")
    tooltip_text = _color(theme, "tooltip.text")
    tooltip_border = _rgba(theme, "tooltip.border")
    popup_surface = _rgba(theme, "popup.container.surface")
    popup_border = _rgba(theme, "popup.container.border")
    popup_title = _rgba(theme, "popup.title.text")
    popup_message = _rgba(theme, "popup.message.text")
    success = _color(theme, "popup.icon.success")
    warning = _color(theme, "popup.icon.warning")
    error = _color(theme, "popup.icon.error")

    # A drop-down's and a number field's arrows stand on the tab surface: the pale or the dark one, whichever shows there.
    glyphs = (FOUNDRY_THEME_DIRECTORY / "glyphs").as_posix()
    arrow_ground = _opaque(theme.color("navigation.subtab.surface"))
    glyph_tone = max(("light", Rgba(242, 244, 248)), ("dark", Rgba(26, 29, 36)),
                     key=lambda tone: _contrast_ratio(tone[1], arrow_ground))[0]

    # Legacy Foundry tools use their own generic control rules. The Theme
    # Sorter deliberately opts out and appends the real shared Settings skins.
    # Do not apply competing QComboBox/SpinBox/Slider geometry to that preview.
    generic_slider = "" if use_settings_controls else f"""
        QSlider::groove:horizontal {{ height: 5px; background: {input_surface}; border: 1.5px solid {border}; border-radius: 2px; }}
        QSlider::handle:horizontal {{ width: 14px; margin: -5px 0; border-radius: 7px; background: {action_surface}; }}
    """
    generic_controls = "" if use_settings_controls else f"""
        QCheckBox {{ color: {checkbox_text}; spacing: 8px; min-height: 22px; }}
        /* Solid local paint on Glass/Acrylic: no mottled backdrop in either
           state. The 14px content plus two 2px edges is an 18px circle;
           a 9px radius and whole logical-pixel stroke keep its ring intact. */
        QCheckBox::indicator {{ width: 14px; height: 14px; border-radius: 9px; margin: 2px 1px; background-color: {checkbox["empty"]}; border: 2px solid {checkbox["ring"]}; }}
        QCheckBox::indicator:checked {{ background-color: {checkbox["filled"]}; border-color: {checkbox["filled_ring"]}; }}
        QCheckBox::indicator:hover, QCheckBox::indicator:focus {{ border-color: {checkbox["focus_ring"]}; }}
        QCheckBox::indicator:checked:hover, QCheckBox::indicator:checked:focus {{ border-color: {checkbox["filled_focus_ring"]}; }}
        QCheckBox:disabled {{ color: {helper}; }}
        QCheckBox::indicator:disabled {{ background-color: {checkbox["disabled_empty"]}; border-color: {checkbox["disabled_ring"]}; }}
        QCheckBox::indicator:disabled:checked {{ background-color: {checkbox["disabled_filled"]}; border-color: {checkbox["disabled_filled_ring"]}; }}

        QLineEdit, QComboBox, QPlainTextEdit, QSpinBox, QDoubleSpinBox {{ background: {input_surface}; color: {input_text}; border: 1.75px solid {input_border}; border-radius: 7px; padding: 7px 9px; min-height: 20px; selection-background-color: {list_selected}; selection-color: {list_text}; }}
        QLineEdit:focus, QComboBox:focus, QPlainTextEdit:focus, QSpinBox:focus, QDoubleSpinBox:focus {{ background: {input_focus}; border-color: {input_border}; }}
        /* The CMD editor and transcript retain the same dark surface on focus. */
        QPlainTextEdit#cmdScriptInput, QPlainTextEdit#cmdScriptInput:focus, QPlainTextEdit#cmdScriptOutput, QPlainTextEdit#cmdScriptOutput:focus {{ background: {input_surface}; color: {input_text}; border-color: {input_border}; }}
        QComboBox {{ padding-right: 30px; }}
        QComboBox::drop-down {{ subcontrol-origin: border; subcontrol-position: top right; width: 26px; background: {tab_surface}; border: none; border-left: 1.5px solid {input_border}; border-top-right-radius: 6px; border-bottom-right-radius: 6px; }}
        QComboBox::down-arrow {{ image: url("{glyphs}/down_{glyph_tone}.svg"); width: 12px; height: 8px; }}
        QComboBox QAbstractItemView {{ background: {list_surface}; color: {list_text}; border: 1.75px solid {list_border}; border-radius: 6px; padding: 3px; selection-background-color: {list_selected}; outline: none; }}
        QSpinBox, QDoubleSpinBox {{ padding-right: 28px; }}
        QSpinBox::up-button, QDoubleSpinBox::up-button {{ subcontrol-origin: border; subcontrol-position: top right; width: 23px; background: {tab_surface}; border: none; border-left: 1.5px solid {input_border}; border-bottom: 1.5px solid {input_border}; border-top-right-radius: 6px; }}
        QSpinBox::down-button, QDoubleSpinBox::down-button {{ subcontrol-origin: border; subcontrol-position: bottom right; width: 23px; background: {tab_surface}; border: none; border-left: 1.5px solid {input_border}; border-bottom-right-radius: 6px; }}
        QSpinBox::up-arrow, QDoubleSpinBox::up-arrow {{ image: url("{glyphs}/up_{glyph_tone}.svg"); width: 10px; height: 7px; }}
        QSpinBox::down-arrow, QDoubleSpinBox::down-arrow {{ image: url("{glyphs}/down_{glyph_tone}.svg"); width: 10px; height: 7px; }}
        QSpinBox::up-button:hover, QSpinBox::down-button:hover, QDoubleSpinBox::up-button:hover, QDoubleSpinBox::down-button:hover {{ background: {tab_hover}; }}
    """
    return base + f"""
        QMainWindow {{ background: transparent; }}
        QWidget#root, QWidget#defaultsFoundryRoot, QWidget#themeFoundryRoot, QWidget#widgetThemeFoundryRoot {{ background: {dialog}; color: {primary}; border: 2px solid {border}; border-radius: 8px; }}
        QWidget {{ color: {primary}; font-family: 'Jost', 'Segoe UI', 'Arial', 'Sans Serif'; font-size: 10pt; }}

        QFrame#shell {{ background: {subsection}; border: 2px solid {border}; border-radius: 9px; }}
        QFrame#foundryHeader {{ background: {titlebar}; border: none; border-bottom: 2px solid {border}; border-top-left-radius: 7px; border-top-right-radius: 7px; }}
        QLabel#appTitle, QLabel#defaultsFoundryTitle, QLabel#themeFoundryTitle {{ color: {title_text}; font-size: 19pt; font-weight: 800; letter-spacing: 1px; }}
        QLabel#subtitle, QLabel#muted, QLabel#defaultsFoundrySubtitle, QLabel#themeFoundrySubtitle, QLabel#widgetThemeFoundrySubtitle {{ color: {secondary}; }}
        QLabel#faint {{ color: {tertiary}; }}
        QPushButton#pathLink {{ background: transparent; color: {secondary}; border: none; border-radius: 4px; padding: 1px 2px; min-height: 18px; font-weight: 500; text-align: left; }}
        QPushButton#pathLink:hover, QPushButton#pathLink:focus {{ background: transparent; color: {title_text}; text-decoration: underline; }}
        QLabel#sectionTitle {{ color: {primary}; font-size: 12pt; font-weight: 750; }}
        QLabel#archiveName {{ color: {primary}; font-size: 11pt; font-weight: 650; }}
        QLabel#status {{ color: {secondary}; padding: 2px 4px; }}
        QLabel#warningText {{ color: {popup_title}; background: {popup_surface}; border: 1.5px solid {popup_border}; border-radius: 6px; padding: 7px; }}
        QLabel#chip {{ background: {tab_surface}; border: 1.5px solid {border}; border-radius: 9px; padding: 4px 9px; color: {secondary}; font-weight: 600; }}
        QPushButton#chip {{ background: {tab_surface}; border: 1.5px solid {border}; border-radius: 9px; padding: 0px 13px; min-height: 31px; max-height: 31px; color: {secondary}; font-weight: 700; }}
        QPushButton#chip:hover {{ background: {tab_hover}; }}
        QPushButton#chip[dirty="true"] {{ color: {warning}; border-color: {warning}; }}
        QPushButton#chip[dirty="false"] {{ color: {success}; }}

        QFrame#panel {{ background: {panel}; border: 1.75px solid {border}; border-radius: 8px; }}
        QFrame#dropPanel {{ background: {tab_surface}; border: 1.5px dashed {border}; border-radius: 8px; }}
        QFrame#dropPanel[dragActive="true"] {{ background: {tab_selected}; border-style: solid; }}
        QLabel#dropTitle {{ color: {title_text}; font-size: 16pt; font-weight: 850; letter-spacing: 1px; }}
        QLabel#dropHint {{ color: {secondary}; font-size: 9pt; }}

        /* The first full-width panel in every tab now owns the top rule.  The
           pane keeps only side/bottom borders, eliminating the old doubled line. */
        QTabWidget::pane {{ border: 1.75px solid {border}; border-top: none; background: transparent; top: 0px; border-radius: 8px; }}
        QTabBar::tab {{ background: {tab_surface}; color: {secondary}; border: 1.5px solid {border}; padding: 9px 15px; margin-right: 3px; border-radius: 8px; font-weight: 650; }}
        QTabBar::tab:selected {{ background: {tab_selected}; color: {tab_text}; }}
        QTabBar::tab:hover {{ background: {tab_hover}; color: {tab_text}; }}
        /* Godzip's pages: each page's own panels are its frame, on the window's glass. */
        QTabWidget#foundryPages::pane {{ border: none; }}
        QScrollArea#foundryPage, QWidget#foundryPageContent {{ background: transparent; border: none; }}


        QFrame#toolTitleBar {{ background: {titlebar}; border: 2px solid {border}; border-radius: 9px; }}
        QLabel#toolTitleLabel {{ color: {title_text}; font-size: 15pt; font-weight: 800; letter-spacing: 1px; padding-left: 2px; }}
        QPushButton#toolTitleButton, QPushButton#toolTitleSettingsButton, QPushButton#toolTitleCloseButton {{ background: transparent; color: {title_text}; border: none; border-radius: 5px; padding: 0px; font-size: 15px; font-weight: 700; }}
        QPushButton#toolTitleButton:hover, QPushButton#toolTitleSettingsButton:hover {{ background: {tab_hover}; }}
        QPushButton#toolTitleCloseButton:hover {{ background: {error}; }}
        QPushButton#toolTitlePlanButton {{ background: {tab_surface}; color: {tab_text}; border: 1.5px solid {border}; border-radius: 7px; padding: 0px 11px; font-size: 11px; font-weight: 800; }}
        QPushButton#toolTitlePlanButton:hover {{ background: {tab_hover}; border-color: {action_border}; }}
        QPushButton#cmdTabButton {{ background: {tab_surface}; color: {secondary}; border: 2px solid {border}; border-radius: 8px; padding: 9px 15px; min-height: 20px; font-weight: 650; }}
        QPushButton#cmdTabButton:hover {{ background: {tab_hover}; color: {tab_text}; }}
        QPushButton#cmdTabButton:checked {{ background: {tab_selected}; color: {tab_text}; }}
        QPushButton#pageButton {{ background: {tab_surface}; color: {tab_text}; border: 2px solid {border}; border-radius: 8px; padding: 0px 20px; min-height: 34px; max-height: 34px; font-weight: 750; }}
        QPushButton#quietPageButton {{ background: {tab_surface}; color: {secondary}; border: 2px solid {border}; border-radius: 8px; padding: 0px 10px; min-height: 34px; max-height: 34px; font-size: 9pt; font-weight: 600; }}
        QPushButton#pageButton:hover, QPushButton#quietPageButton:hover {{ background: {tab_hover}; color: {tab_text}; }}
        QPushButton#pageButton:checked, QPushButton#quietPageButton:checked {{ background: {tab_selected}; color: {tab_text}; border-color: {action_border}; }}
        QPushButton#launcherCard {{ background: {button_surface}; border: 1.5px solid {button_border}; border-radius: 9px; padding: 0px; min-height: 59px; max-height: 59px; }}
        QPushButton#launcherCard:hover, QPushButton#launcherCard:focus {{ background: {button_hover}; border-color: {action_border}; }}
        QPushButton#launcherCard:pressed {{ background: {button_pressed}; }}
        QLabel#launcherTitle {{ color: {button_text}; font-size: 11pt; font-weight: 750; }}
        QLabel#launcherAbout {{ color: {button_text}; font-size: 9pt; font-weight: 400; }}
        QPushButton#launcherCopy {{ background: transparent; color: {button_text}; border: 1.25px solid transparent; border-radius: 6px; padding: 2px 8px; min-height: 18px; font-size: 8.5pt; font-weight: 600; }}
        QPushButton#launcherCopy:hover {{ background: {button_pressed}; border-color: {action_border}; }}
        /* A command line in a face where "--" stays two strokes: Jost joins them into one. */
        QCheckBox#runFlag, QLineEdit#commandLine, QPlainTextEdit#cmdScriptInput, QPlainTextEdit#cmdScriptOutput {{ font-family: 'Cascadia Mono', 'Consolas', 'DejaVu Sans Mono', monospace; }}
        QLabel#runFlagAbout {{ color: {secondary}; font-size: 9pt; }}
        /* The one button of a page that starts what the page is about: the colour of an open page. */
        QPushButton#runButton {{ background: {tab_selected}; color: {tab_text}; border: 1.75px solid {action_border}; border-radius: 8px; padding: 9px 16px; font-weight: 800; }}
        QPushButton#runButton:hover {{ background: {tab_hover}; }}
        QPushButton#runButton:disabled {{ color: {helper}; border-color: {helper}; background: {subsection}; }}
        QPushButton#cleanModeButton {{ background: {tab_surface}; color: {popup_title}; border: 1.5px solid {action_border}; border-radius: 8px; padding: 7px 13px; min-height: 20px; font-weight: 800; }}
        QPushButton#cleanModeButton:hover {{ background: {tab_hover}; }}

        QWidget#themeFoundryPane, QFrame#widgetThemeFoundryPane, QFrame#widgetThemeFoundryMetaBox, QWidget#backdropBox {{ background: {panel}; border: 1.75px solid {border}; border-radius: 9px; }}
        QScrollArea#themeFoundryEditorPane, QScrollArea#widgetThemeFoundryEditorPane {{ background: {panel}; border: 1.75px solid {border}; border-radius: 9px; padding: 1px; }}
        QWidget#themeFoundryEditorViewport, QWidget#themeFoundryEditorContent, QWidget#widgetThemeFoundryEditorViewport, QWidget#widgetThemeFoundryEditorContent {{ background: transparent; border: none; }}
        QLabel#scopePill {{ background: {tab_surface}; color: {popup_title}; border: 1.5px solid {border}; border-radius: 8px; padding: 5px 9px; font-weight: 700; }}
        QToolButton#collapsibleHeader {{ background: {tab_surface}; color: {primary}; border: 1.5px solid {border}; border-radius: 7px; padding: 6px 9px; font-weight: 700; text-align: left; }}
        QToolButton#collapsibleHeader:hover {{ background: {tab_hover}; }}
        QToolButton#cmdSectionHeader {{ background: {tab_surface}; color: {primary}; border: 1.5px solid {border}; border-radius: 6px; padding: 6px 9px; font-size: 12pt; font-weight: 750; text-align: left; }}
        QToolButton#cmdSectionHeader:hover {{ background: {tab_hover}; }}
        QLabel#cmdRunOutcome {{ background: {tab_surface}; border: 1.5px solid {border}; border-radius: 6px; padding: 6px 9px; font-weight: 750; }}
        QLabel#cmdRunOutcome[outcome="passed"] {{ color: {success}; border-color: {success}; }}
        QLabel#cmdRunOutcome[outcome="failed"] {{ color: {error}; border-color: {error}; }}
        QLabel#cmdRunOutcome[outcome="stopped"], QLabel#cmdRunOutcome[outcome="external"] {{ color: {warning}; border-color: {warning}; }}
        QLabel#scopeBanner, QLabel#descriptionBox, QLabel#stateBanner, QLabel#infoBox {{ background: {subsection}; border: 1.5px solid {border}; border-radius: 8px; padding: 8px; color: {primary}; }}
        QLabel#stateBanner, QLabel#previewLabel, QLabel#sectionHeading {{ color: {popup_title}; font-weight: 700; }}
        QLabel#defaultsFoundryStatus {{ color: {success}; }}
        QPushButton#defaultsFoundryPrimary, QPushButton#themeFoundryPrimary, QPushButton#widgetThemeFoundryPrimary {{ background: {action_surface}; color: {action_text}; border: 1.75px solid {action_border}; font-weight: 800; }}
        QPushButton#defaultsFoundryPrimary:hover, QPushButton#themeFoundryPrimary:hover, QPushButton#widgetThemeFoundryPrimary:hover {{ background: {action_hover}; }}
        {generic_slider}
        QStatusBar {{ background: {titlebar}; color: {secondary}; border-top: 1.5px solid {border}; }}

        QPushButton {{ background: {button_surface}; color: {button_text}; border: 1.5px solid {button_border}; border-radius: 8px; padding: 7px 13px; min-height: 20px; font-weight: 600; }}
        QPushButton:hover {{ background: {button_hover}; }}
        QPushButton:pressed {{ background: {button_pressed}; }}
        QPushButton:checked {{ background: {button_pressed}; border-color: {action_border}; }}
        QPushButton:disabled {{ color: {helper}; border-color: {helper}; background: {subsection}; }}
        QPushButton#primaryButton {{ background: {action_surface}; color: {action_text}; border: 1.75px solid {action_border}; font-weight: 800; padding: 9px 16px; }}
        QPushButton#primaryButton:hover {{ background: {action_hover}; }}
        QPushButton#primaryButton:pressed {{ background: {action_pressed}; }}
        QPushButton#dangerButton {{ color: {error}; border-color: {error}; font-weight: 750; }}
        QPushButton#dangerButton:hover {{ background: {popup_surface}; }}
        QPushButton#iconButton {{ padding: 4px; min-width: 31px; min-height: 31px; font-size: 16px; }}
        QPushButton#expandButton {{ background: {tab_surface}; color: {primary}; border: 1.5px solid {border}; border-radius: 6px; padding: 4px 9px; min-height: 20px; }}
        QPushButton#expandButton:hover {{ background: {tab_hover}; }}

        {generic_controls}
        QMenu {{ background: {list_surface}; color: {list_text}; border: 1.75px solid {popup_border}; border-radius: 7px; padding: 4px; }}
        QMenu::item {{ padding: 6px 18px 6px 10px; border-radius: 4px; }}
        QMenu::item:selected {{ background: {list_selected}; }}
        QMenu::separator {{ height: 1.5px; background: {border}; margin: 4px 6px; }}

        QTreeWidget {{ background: {list_surface}; alternate-background-color: {subsection}; color: {list_text}; border: 1.75px solid {list_border}; outline: none; border-radius: 6px; padding: 1px; }}
        QTreeWidget::item {{ padding: 4px 3px; }}
        QTreeWidget::item:selected {{ background: {list_selected}; color: {list_text}; }}
        QTreeWidget::item:hover {{ background: {list_hover}; }}
        QHeaderView::section {{ background: {titlebar}; color: {title_text}; border: none; border-top: 1.5px solid {list_border}; border-right: 1.5px solid {list_border}; border-bottom: 1.5px solid {border}; padding: 6px; font-weight: 700; }}
        QHeaderView::section:first {{ border-top-left-radius: 5px; }}
        QHeaderView::section:last {{ border-top-right-radius: 5px; border-right: none; }}

        QToolTip {{ color: {tooltip_text}; background: {tooltip_surface}; border: 1.5px solid {tooltip_border}; padding: 5px; }}
        QScrollBar:vertical {{ background: {input_surface}; width: 11px; margin: 0; }}
        QScrollBar::handle:vertical {{ background: {list_border}; min-height: 28px; border-radius: 5px; }}
        QScrollArea#foundryPage QScrollBar:vertical {{ background: transparent; width: 15px; margin: 0 0 0 5px; }}
        QScrollArea#foundryPage QScrollBar::handle:vertical {{ background: {border}; }}
        QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}
        QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0; }}
        QScrollBar:horizontal {{ background: {input_surface}; height: 11px; margin: 0; }}
        QScrollBar::handle:horizontal {{ background: {list_border}; min-width: 28px; border-radius: 5px; }}
        QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {{ width: 0; }}
        QAbstractScrollArea::corner {{ background: {input_surface}; border: none; border-bottom-right-radius: 5px; }}

        QProgressBar {{ background: {input_surface}; border: 1.5px solid {border}; border-radius: 4px; text-align: center; }}
        QProgressBar::chunk {{ background: {action_surface}; }}
        QSplitter#applySplitter::handle, QSplitter#themeFoundrySplitter::handle, QSplitter#widgetThemeFoundrySplitter::handle {{ background: {list_border}; width: 3px; margin: 2px 3px; border-radius: 1px; }}
        QSplitter#applySplitter::handle:hover, QSplitter#themeFoundrySplitter::handle:hover, QSplitter#widgetThemeFoundrySplitter::handle:hover {{ background: {border}; }}

        QLabel[relation="same"], QLabel[relation="compatible"] {{ color: {success}; background: {popup_surface}; border: 1.5px solid {success}; border-radius: 5px; padding: 6px; font-weight: 650; }}
        QLabel[relation="conflict"], QLabel[relation="diverged"] {{ color: {error}; background: {popup_surface}; border: 1.5px solid {error}; border-radius: 5px; padding: 6px; font-weight: 800; }}
        QLabel[relation="future"], QLabel[relation="unknown"], QLabel[relation="stale"] {{ color: {warning}; background: {popup_surface}; border: 1.5px solid {warning}; border-radius: 5px; padding: 6px; font-weight: 750; }}
        QLabel[relation="dirty"] {{ color: {warning}; background: {popup_surface}; border: 1.5px solid {warning}; border-radius: 5px; padding: 6px; font-weight: 700; }}

        QDialog#foundryPopup {{ background: transparent; color: {primary}; border: none; }}
        QFrame#foundryPopupShell {{ background: {popup_surface}; border: 2px solid {popup_border}; border-radius: 10px; }}
        QFrame#foundryPopupPanel {{ background: {popup_surface}; border: 1.75px solid {popup_border}; border-radius: 8px; }}
        QColorDialog#foundryColorPicker {{ background: {popup_surface}; color: {primary}; border: none; }}
        QLabel#popupTitle {{ color: {popup_title}; font-size: 12pt; font-weight: 750; }}
        QLabel#popupTitle[danger="true"] {{ color: {error}; }}
        QLabel#popupMessage {{ color: {popup_message}; }}
    """


__all__ = [
    "FOUNDRY_DEFAULT_THEME_ID",
    "FOUNDRY_THEME_DIRECTORY",
    "FoundryThemeResolution",
    "render_foundry_stylesheet",
    "resolve_foundry_theme",
    "theme_choices",
]
