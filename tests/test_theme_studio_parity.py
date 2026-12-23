"""What the stage shows after edits is what SRPSS draws when it starts with that theme, on every page. Test-owned themes,
one dark and one light, each at another display ratio."""
from __future__ import annotations

import copy
from itertools import product
from pathlib import Path
import sys

from PySide6.QtWidgets import QApplication
import pytest

from tests.test_theme_studio_preview import GREEN, PINK, Preview, a_theme, apart
from ui.studio.appearance.preview_views import VIEWS

ROOT = Path(__file__).resolve().parents[1]
PAGES = [(view.view_id, page.page_id) for view in VIEWS for page in view.pages]


def inverted(value):
    """The same theme with every colour's lightness turned round: dark text on light surfaces."""
    if isinstance(value, dict):
        return {key: inverted(each) for key, each in value.items()}
    if isinstance(value, (list, tuple)):
        if len(value) == 4 and all(isinstance(each, int) for each in value):
            return [*(255 - each for each in value[:3]), value[3]]
        return [inverted(each) for each in value]
    return value


def a_light_theme() -> dict:
    payload = copy.deepcopy(a_theme((90, 40, 60), (40, 60, 50)))
    for half in ("settings", "widgets"):
        payload[half]["colors"] = inverted(payload[half]["colors"])
    payload["widgets"]["roles"] = {"card.material": "smoked", "card.corners": [4.0, 14.0, 4.0, 14.0]}
    return payload


@pytest.fixture(scope="module")
def cache(tmp_path_factory):
    _app = QApplication.instance() or QApplication([sys.argv[0]])
    return tmp_path_factory.mktemp("pipelines")


def a_dark_theme() -> dict:
    return a_theme((60, 40, 90), (30, 50, 40))


LOOKS = {"dark": (a_dark_theme, 1.0, "bright"), "light": (a_light_theme, 1.5, "dark")}


def stage(preview: Preview, look: str, view: str, page: str):
    _theme, ratio, backdrop = LOOKS[look]
    return preview.stage(view, page, size=(round(1100 * ratio), round(620 * ratio)), dpr=ratio, backdrop=backdrop).image


@pytest.fixture(scope="module")
def started(cache):
    """Every page as a process draws it that started with the theme. Each is gone when the next one starts, and all are
    before ``edited``: a preview needs gigabytes, so there is one at a time."""
    pictures = {}
    for look, (theme, _ratio, _backdrop) in LOOKS.items():
        fresh = Preview(cache)
        try:
            fresh.link.set_theme(theme)
            pictures.update({(look, *where): stage(fresh, look, *where) for where in PAGES})
        finally:
            fresh.end()
    return pictures


@pytest.fixture(scope="module")
def edited(cache, started):
    """A preview that has shown every page in other themes before."""
    made = Preview(cache)
    made.link.set_theme(lambda: a_theme(PINK, GREEN))
    for view, page in PAGES:
        made.stage(view, page)
    yield made
    made.end()


@pytest.mark.parametrize("look", LOOKS)
def test_an_edited_stage_is_what_a_start_with_that_theme_draws(edited, started, look):
    theme = LOOKS[look][0]
    edited.restyle(theme())
    differ = {where: apart(started[look, *where], stage(edited, look, *where)) for where in PAGES}
    assert not {where: share for where, share in differ.items() if share > 0.0}
    # And a half that was left behind is seen: each view is drawn with its own.
    for (view, page), half in product((("settings", "general"), ("cards", "everyday")), ("settings", "widgets")):
        edited.restyle({**theme(), half: a_theme(PINK, GREEN)[half]})
        share = apart(stage(edited, look, view, page), started[look, view, page])
        assert (share > 0.02) == (half == ("settings" if view == "settings" else "widgets")), (view, half)


def test_the_settings_window_is_what_the_product_opens_with_that_theme_chosen(edited, tmp_path):
    """Its profile names the theme and the window is built with it, as SRPSS opens it; the preview's was dressed later."""
    from core.settings.settings_manager import SettingsManager
    from ui.appearance_active import activate_appearance, get_active_appearance
    from ui.appearance_catalog import appearance_folders, open_appearance_catalog
    from ui.appearance_user_files import save_user_document, user_document
    from ui.appearance_selection import select_appearance
    from ui.appearance_theme import appearance_from_payload
    from ui.studio.appearance.preview_host import sample_settings
    from ui.studio.appearance.preview_protocol import ViewRequest
    from ui.studio.appearance.preview_settings import SettingsPreview

    theme, worn = user_document(appearance_from_payload(a_light_theme())), get_active_appearance()
    settings = SettingsManager(application="theme-parity", storage_base_dir=tmp_path)
    settings.set_many(sample_settings(str(edited.folder / "profile")))
    folders = appearance_folders(settings, ROOT / "themes")
    folders.user.mkdir(parents=True, exist_ok=True)
    save_user_document(theme, folders.user)
    open_appearance_catalog(folders, theme.theme_id)
    select_appearance(settings, theme.theme_id)
    window = SettingsPreview(settings, ROOT / "themes")
    try:
        window.apply_theme(get_active_appearance())             # the theme it was built with: only the camera is told
        edited.restyle(a_light_theme())
        differ = {}
        for page in (page for view, page in PAGES if view == "settings" and page != "themes"):   # it names the chosen one
            asked = ViewRequest(1, "settings", page, 1100, 620, 1.0, "dark")
            window.show_page(asked)
            QApplication.processEvents()
            differ[page] = apart(window.frame(asked), edited.stage("settings", page).image)
        assert not {page: share for page, share in differ.items() if share > 0.0}
    finally:
        window.close()
        activate_appearance(worn)
