"""Hidden capture of the Theme Studio with its real preview process, in chosen views.

No window is shown: the Studio's own shell renders in the native core's hidden host (``HiddenAppearanceSurface``) and
its stage is drawn by the production preview process (``ui.studio.appearance.preview_host``), started as the product
starts it, in its own private profile. No profile is read and nothing is saved.

Each view of ``--views`` (``view/page/backdrop``, or ``view/page:state/backdrop`` for controls under the pointer, pressed or
disabled) is written as the whole Studio, after its frame stopped changing. A fourth word opens the side panel on something:
a part's key (the controls are then shown in that part's state), ``colours`` (the theme's colours, the most used one open),
or ``<part>=#rrggbb`` (the part given that colour first); a fifth, ``show``, lights that on the stage. A fourth word
``pick@X:Y`` points at the stage there (shares of its width and height) to pick a part, ``menu`` opens the menu under the
theme's name. The Studio's chrome keeps ``--chrome``'s theme while the stage draws ``--theme``, as with a theme that is
edited but not in use. A chrome with a native material is laid over Settings' own stand-in for it
(``ui.settings_material_underlay``): a hidden surface has no desktop behind it. ``timings.json`` says how long the process,
the first frame and each view took: to its first picture, and until nothing in it moved any more; and how many of the
preview's pixels the window changed (none, when the stage is shown pixel for pixel).

    .venv\\Scripts\\python.exe tools\\theme_studio_capture.py --theme pearl-blush --dpr 1.5 ^
        --views settings/themes/dark,cards/everyday/bright
"""
from __future__ import annotations

import argparse
import json
import logging
from pathlib import Path
import sys
import tempfile
import time
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from tools import artifact_paths, evidence_media  # noqa: E402

DEFAULT_VIEWS = "settings/themes/dark,settings/widgets/bright,cards/everyday/dark,cards/news/bright"


def pump_until(surface, done, seconds: float) -> bool:
    end = time.perf_counter() + seconds
    while time.perf_counter() < end:
        surface.pump()
        if done():
            return True
        time.sleep(0.004)
    return False


def find_theme(catalog, words: str):
    """The catalogue's theme whose ID or name has ``words`` in it (Default Dark for none)."""
    from ui.appearance_catalog import BUILTIN_APPEARANCE

    if not words:
        return BUILTIN_APPEARANCE
    wanted = words.casefold()
    for entry in catalog.entries:
        if wanted in entry.theme_id.casefold() or wanted in entry.name.casefold():
            return entry.theme
    raise SystemExit(f"no theme has {words!r} in its name; there are {[entry.name for entry in catalog.entries]}")


def click_theme_name(surface) -> None:
    """The header's menu under the theme's name, opened (or closed again) by a click on it."""
    from PySide6.QtCore import QPointF, Qt
    from PySide6.QtTest import QTest

    waiting = [surface.host.root]
    while waiting:
        item = waiting.pop()
        if item.objectName() == "themePill":
            QTest.mouseClick(surface.window, Qt.MouseButton.LeftButton,
                             pos=item.mapToScene(QPointF(item.width() / 2, item.height() / 2)).toPoint())
            return
        waiting.extend(item.childItems())
    raise RuntimeError("the header has no theme name to click")


def open_panel(bridge, panel: str) -> None:
    """The side panel on ``panel``: a view's fourth word."""
    if not panel or panel.startswith("pick@"):
        return
    if panel == "colours":
        bridge.setPanel("colours")
        first = next(row for row in bridge.colourRows.rows if row["kind"] == "set")
        if not first["open"]:                               # a click on an open one closes it
            bridge.pickRow(first["rowId"])
        return
    part, _is, colour = panel.partition("=")
    bridge.selectPart(part)
    if colour:
        bridge.commitColour(f"{part}#rgb", colour)


def light(controller, surface, words: list[str]) -> None:
    """What a view's fourth and fifth word light on the stage, once it is lit; the milliseconds its search took."""
    bridge = controller.bridge
    if words[0].startswith("pick@"):
        from PySide6.QtCore import QPointF
        from PySide6.QtTest import QTest

        x, y = (float(share) for share in words[0].removeprefix("pick@").split(":"))
        bridge.setPicking(True)
        pump_until(surface, lambda: False, 0.1)
        stage = surface.host.slot
        QTest.mouseMove(surface.window, stage.mapToScene(QPointF(
            stage.property("frameX") + x * stage.property("frameWidth"),
            stage.property("frameY") + y * stage.property("frameHeight"))).toPoint())
    elif words[1:] == ["show"]:
        bridge.showPlaces()
    else:
        return
    began = time.perf_counter()
    if not pump_until(surface, lambda: bridge.property("spot")["source"], 30.0):
        raise RuntimeError(f"{words} lit nothing: {bridge.property('message')}")
    print(f"{words} lit after {(time.perf_counter() - began) * 1000.0:.0f} ms: {bridge.property('spot')['title']}")


def changed_pixels(surface, picture, frame, dpr: float) -> int:
    """How many of the preview's own pixels look different in the Studio's window (the rim over its edge and its
    rounded corners left out)."""
    import numpy as np
    from PySide6.QtCore import QPointF

    image = frame.image
    drawn = np.frombuffer(image.constBits(), np.uint8).reshape(image.height(), image.width(), 4)
    slot = surface.host.slot
    corner = slot.mapToScene(QPointF(slot.property("frameX"), slot.property("frameY")))
    x, y, away = round(corner.x() * dpr), round(corner.y() * dpr), round(12 * dpr)
    shown = np.asarray(picture)[y:y + image.height(), x:x + image.width(), :3].astype(int)
    unlike = np.abs(shown - drawn[:, :, :3]).max(axis=2) > 1
    for rows in (slice(0, away), slice(-away, None)):
        for columns in (slice(0, away), slice(-away, None)):
            unlike[rows, columns] = False
    rim = round(3 * dpr)
    return int(unlike[rim:-rim, rim:-rim].sum())


def capture(output: Path, *, theme, chrome, views: list[tuple[str, ...]], dpr: float, size: tuple[int, int],
            profile: Path, tag: str = "") -> dict:
    """The pictures of ``views``, each ``(view, page, backdrop)`` or with a fourth word (``open_panel``); needs an
    application with the Quick bootstrap."""
    from PIL import Image

    from core.settings.settings_manager import SettingsManager
    from tools.studio_shape_capture import composed, settle
    from tools.waveform_studio_capture import NoPresence
    from ui.appearance_active import activate_appearance
    from ui.settings_material_underlay import material_underlay
    from ui.settings_theme_runtime import get_active_settings_theme
    from ui.studio.appearance.controller import AppearanceController
    from ui.studio.appearance.settings_link import preview_link_for
    from ui.studio.appearance.surface import HiddenAppearanceSurface
    from ui.studio.appearance.theme_files import ThemeFiles
    from ui.studio.theme import studio_theme

    settings = SettingsManager(application="theme-studio-capture", storage_base_dir=profile)
    activate_appearance(chrome)
    active = get_active_settings_theme()
    underlay = material_underlay(active)
    began = time.perf_counter()
    since = lambda: round((time.perf_counter() - began) * 1000.0)                                      # noqa: E731
    record: dict = {"theme": theme.name, "chrome": chrome.name, "dpr": dpr, "size": list(size), "ms": {}, "images": [],
                    "changed pixels": {}}
    settled: list = [None]

    def factory(controller):
        return HiddenAppearanceSurface(controller, size=size, dpr=dpr, present_on_show=False, transparent=True)

    controller = AppearanceController(theme, NoPresence(), factory, make_link=lambda: preview_link_for(settings),
                                      files=ThemeFiles(SimpleNamespace(_settings=settings)), theme_provider=studio_theme)
    failures: list[str] = []
    controller.failed.connect(failures.append)
    if not controller.open():
        raise RuntimeError(f"the Theme Studio did not open: {failures}")
    surface, bridge = controller.surface, controller.bridge
    controller.link.ready.connect(lambda: record["ms"].setdefault("process ready", since()))

    newest: list = [None]
    first: dict[str, float] = {}                                # when each view had its first picture

    def arrived(frame) -> None:
        record["ms"].setdefault("first frame", since())
        newest[0] = frame
        shown = frame.request
        key = controller.view_key(shown.view, shown.page, shown.state)
        first.setdefault(key, time.perf_counter())
        settled[0] = key if frame.settled and shown.backdrop == bridge.backdrop_id else None

    controller.link.frame.connect(arrived)
    controller.link.refused.connect(lambda reason: failures.append(reason))
    output.mkdir(parents=True, exist_ok=True)
    try:
        for view, page, backdrop, *panel in views:
            page, _is, state = page.partition(":")
            asked = time.perf_counter()
            bridge.setWorkspace(view)
            bridge.setPage(page)
            bridge.setBackdrop(backdrop)
            bridge.setState(state or bridge.states[0]["id"] if bridge.states else "")
            key = controller.wanted_key()
            settled[0] = None if settled[0] != key else key
            first.pop(key, None)
            if not pump_until(surface, lambda: settled[0] == key or bool(failures) or controller.link is None, 60.0):
                raise RuntimeError(f"{key} never settled")
            if failures or controller.link is None:
                raise RuntimeError(f"the preview is gone at {key}: {failures or bridge.property('previewStopped')}")
            record["ms"][key] = {"first picture": round((first.get(key, asked) - asked) * 1000.0),
                                 "settled": round((time.perf_counter() - asked) * 1000.0)}
            if panel:
                settled[0] = key if "=" not in panel[0] else None
                if panel[0] == "menu":
                    click_theme_name(surface)
                else:
                    open_panel(bridge, panel[0])
                key = controller.wanted_key()                   # a part shows its own state
                if not pump_until(surface, lambda: settled[0] == key, 60.0):
                    raise RuntimeError(f"{key} never settled with {panel[0]}")
                if panel[0] != "menu":
                    light(controller, surface, panel)
            settle(surface, 0.7)                                # the shell's own fades
            opened = "_".join(panel).partition("=")[0].replace(".", "_").replace("@", "_").replace(":", "_") if panel else ""
            path = output / ("_".join(filter(None, (view, page, state, backdrop, opened, f"{round(dpr * 100)}", tag))) + ".png")
            picture = composed(surface.grab(), (underlay.r, underlay.g, underlay.b))
            Image.fromarray(picture).save(path)
            if not bridge.property("spot")["source"] and panel != ["menu"]:
                record["changed pixels"][key] = changed_pixels(surface, picture, newest[0], dpr)
            bridge.setPicking(False)
            if panel == ["menu"]:
                click_theme_name(surface)                        # the same click closes it
                settle(surface, 0.4)
            record["images"].append(str(path))
            print(f"{key}: {record['ms'][key]} ms  {path}")
    finally:
        link = controller.link
        controller.close()
        if link is not None:
            pump_end = time.perf_counter() + 8.0
            from PySide6.QtCore import QCoreApplication
            while link.running and time.perf_counter() < pump_end:
                QCoreApplication.processEvents()
                time.sleep(0.01)
            record["ms"]["process gone after close"] = "no" if link.running else round((time.perf_counter() - pump_end + 8.0) * 1000)
    (output / f"timings{'_' + tag if tag else ''}_{round(dpr * 100)}.json").write_text(json.dumps(record, indent=1), encoding="utf-8")
    return record


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--output", type=artifact_paths.evidence_arg,
                        default=artifact_paths.default_evidence("settings", "theme_studio", "views"))
    parser.add_argument("--theme", default="", help="words of the drawn theme's ID or name; Default Dark without")
    parser.add_argument("--chrome", default="", help="the same for the theme in use, which the Studio itself wears")
    parser.add_argument("--views", default=DEFAULT_VIEWS)
    parser.add_argument("--dpr", type=float, default=1.0)
    parser.add_argument("--size", default="1600x900", help="the Studio window, logical")
    parser.add_argument("--openings", type=int, default=1, help="open the Studio this often, one after the other")
    parser.add_argument("--tag", default="")
    args = parser.parse_args()
    evidence_media.redirect_output(args, "output", "theme_studio_capture")
    logging.basicConfig(level=logging.WARNING, format="%(message)s")
    logging.getLogger("ui.studio.appearance.preview_link").setLevel(logging.INFO)     # the preview's own words
    from rendering.quick.bootstrap import configure_quick_graphics
    from tools.tool_backend import start_tool_backend

    configure_quick_graphics(reason="theme-studio-capture")
    from PySide6.QtWidgets import QApplication

    app = QApplication([sys.argv[0]])
    start_tool_backend()
    from ui.appearance_catalog import AppearanceFolders, build_appearance_catalog, set_current_appearance_catalog

    with tempfile.TemporaryDirectory(prefix="theme_studio_capture_", ignore_cleanup_errors=True) as folder:
        catalog = build_appearance_catalog(AppearanceFolders(ROOT / "themes"))
        set_current_appearance_catalog(catalog)
        views = [tuple(view.strip().split("/")) for view in args.views.split(",")]
        width, height = (int(part) for part in args.size.lower().split("x"))
        for opening in range(1, args.openings + 1):         # a second one finds the first one's compiled shaders
            tag = "_".join(filter(None, (args.tag, f"opening{opening}" if args.openings > 1 else "")))
            record = capture(args.output, theme=find_theme(catalog, args.theme), chrome=find_theme(catalog, args.chrome),
                             views=views, dpr=args.dpr, size=(width, height), profile=Path(folder), tag=tag)
            print(json.dumps({key: record[key] for key in ("ms", "changed pixels")}, indent=1))
    app.processEvents()
    return 0


if __name__ == "__main__":
    raise SystemExit(evidence_media.finish(main()))
