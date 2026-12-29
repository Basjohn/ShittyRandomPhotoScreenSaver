"""Lab tool (not imported by product code): pictures of what Settings says while Visualizers are prepared ahead.

    PY tools/settings_preparation_capture.py --label NAME [--themes FRAGMENT ...] [--sizes smallest wide] [--fell-back]

The real ``SettingsDialog`` rendered offscreen (never on a screen), with its strip (``ui/widgets/shader_strip.py``) fed by
a stand-in for whoever compiles: preparing, paused, on battery, waiting for a playing Visualizer, and faded half-way in.
In a dark, a light and a clear-glass theme, at the smallest Settings window and a wide one, on the Visualizers' Setup page
(with the one setting) and in Guided Setup. Offscreen there is no desktop behind the window, so each picture lies over one
of the operator's wallpapers with the theme's own tint, one opaque picture. ``bars_<theme>.png`` has every state's title bar
under each other at 3x, nearest sampling. ``--fell-back``: in a run that fell back to OpenGL, which
says so beside the strip (``ui/settings_opengl_note.py``); no OpenGL is started. Nothing is compiled, and nothing of the user's is read or written.
"""
from __future__ import annotations

import argparse
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WALLPAPER_SET = Path(r"C:\Users\Basjohn\Documents\[4] WALLPAPERS\PERSONALSET")
DEFAULT_WALLPAPERS = (WALLPAPER_SET / "Usu_Underwater_Lab_1440p.png", WALLPAPER_SET / "656207.jpg")
DEFAULT_THEMES = ("Matte Graphite", "Polished Chrome", "Ghost")          # dark and opaque, light, clear glass
SIZES = {"smallest": (1280, 760), "wide": (2100, 1100)}
BAR_HEIGHT = 68                                                         # with the edge of the panel below


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--label", default="run")
    parser.add_argument("--themes", nargs="+", default=list(DEFAULT_THEMES))
    parser.add_argument("--wallpapers", type=Path, nargs="+", default=list(DEFAULT_WALLPAPERS))
    parser.add_argument("--sizes", nargs="+", choices=tuple(SIZES), default=list(SIZES))
    parser.add_argument("--fell-back", action="store_true")
    args = parser.parse_args(argv)
    sys.path.insert(0, str(ROOT))
    from tools import artifact_paths, evidence_media

    evidence = artifact_paths.evidence_dir("settings", "shader_strip", args.label)
    with evidence_media.evidence_workspace("settings_preparation_pictures", evidence) as out:
        out.mkdir(parents=True)
        capture(parser, args, out)
    return 0


def capture(parser: argparse.ArgumentParser, args: argparse.Namespace, out: Path) -> None:
    os.environ["QT_QPA_PLATFORM"] = "offscreen"
    os.environ.setdefault("QT_QPA_FONTDIR", "C:/Windows/Fonts")
    os.chdir(ROOT)
    from PySide6.QtCore import QCoreApplication, QObject, QRect, Qt, Signal
    from PySide6.QtGui import QColor, QGuiApplication, QImage, QPainter
    from PySide6.QtWidgets import QApplication

    app = QApplication.instance() or QApplication([])
    if QGuiApplication.platformName() != "offscreen":
        raise RuntimeError("refusing to run: the Qt platform is not offscreen")
    from core.settings.settings_manager import SettingsManager
    from core.shader_preparation.preparer import Progress
    from rendering.quick import bootstrap, shaders_ahead
    from rendering.quick.shaders_ahead import A_VISUALIZER_RUNS, ON_BATTERY, PAUSE
    from tools import artifact_paths
    from tools.shipped_themes import shipped_themes
    from ui import settings_preparation
    from ui.settings_dialog import SettingsDialog

    class StandIn(QObject):
        """``ShadersAhead`` as the strip sees it."""
        changed = Signal()
        at_work, held_back, progress = True, frozenset(), Progress(0, 100, 0.0, 100.0)

        def prepare(self, _order) -> None: ...
        rest = lambda self: None                                                # noqa: E731
        hold_back = go_on = lambda self, _reason: None                          # noqa: E731

        def say(self, share: float, held_back: frozenset) -> None:
            self.progress, self.held_back = Progress(0, 1, 100.0 * share, 100.0 * (1.0 - share)), held_back
            self.changed.emit()

    class Mains(QObject):
        changed, on_battery = Signal(bool), False

        def close(self) -> None: ...

    settings_preparation._power_source = lambda parent: Mains(parent)
    if args.fell_back:
        bootstrap._owner.backend = bootstrap.QuickBackend("opengl", "vulkan", "a picture for the lab", "setting")
    work = artifact_paths.run_scratch("settings_preparation_capture", args.label)
    states = {"preparing": (0.35, frozenset()), "paused": (0.35, frozenset({PAUSE})),
              "battery": (0.35, frozenset({ON_BATTERY})), "playing": (0.8, frozenset({A_VISUALIZER_RUNS}))}

    def pump(seconds: float) -> None:
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            QCoreApplication.processEvents()

    def half_way(strip) -> None:
        """By the fade itself: a time would miss it where the first turn of the loop takes long (a strip's first show)."""
        end = time.monotonic() + 5.0
        while strip.graphicsEffect().opacity() < 0.5:
            if time.monotonic() > end:
                raise RuntimeError("the strip does not fade in")
            QCoreApplication.processEvents()

    def over(image: QImage, wallpaper: QImage, theme) -> QImage:
        size = image.size()
        scaled = wallpaper.scaled(size, Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                                  Qt.TransformationMode.SmoothTransformation)
        flat = QImage(size, QImage.Format.Format_RGB32)
        painter = QPainter(flat)
        painter.drawImage(-(scaled.width() - size.width()) // 2, -(scaled.height() - size.height()) // 2, scaled)
        painter.fillRect(flat.rect(), QColor(*theme.backdrop.tint.as_tuple()))
        painter.drawImage(0, 0, image)
        painter.end()
        return flat

    wallpapers = {path.stem: QImage(str(path)) for path in args.wallpapers}
    if any(image.isNull() for image in wallpapers.values()):
        parser.error("a wallpaper cannot be read")
    shipped = shipped_themes(ROOT / "themes", builtin=True)
    for wanted in args.themes:
        entry = next((each for each in shipped if wanted.lower() in each.name.lower()), None)
        if entry is None:
            parser.error(f"no theme matches {wanted!r}")
        stem = "".join(c if c.isalnum() else "_" for c in wanted)
        profile = work / stem
        profile.mkdir(parents=True, exist_ok=True)
        settings = SettingsManager(application="settings_preparation_capture", storage_base_dir=profile)
        settings.set("sources.folders", [str(profile)])
        settings.set("widgets.family_activation.media", True)
        settings.set("widgets.family_activation.visualizers", True)
        settings.set("ui.window_motion.fade", False)
        settings.set("ui.window_motion.slide", False)
        settings.set("appearance.selected_id", entry.theme_id)
        ahead = StandIn()
        shaders_ahead.shaders_ahead = lambda ahead=ahead: ahead
        dialog = SettingsDialog(settings, themes_directory=ROOT / "themes")
        settings_preparation.attach(dialog)
        bars: list[QImage] = []

        def save(name: str) -> None:
            image = dialog.grab().toImage()
            for wallpaper_name, wallpaper in wallpapers.items():
                flat = over(image, wallpaper, entry.theme)
                flat.save(str(out / f"{stem}__{name}__{wallpaper_name}.png"))
                if image.width() == SIZES["smallest"][0]:
                    bars.append(flat.copy(QRect(0, 0, flat.width(), BAR_HEIGHT)))

        try:
            for size_name in args.sizes:
                dialog.resize(*SIZES[size_name])
                dialog.show()
                pump(0.8)
                dialog._switch_tab(dialog._tab_index_for_key("visualizers"))
                pump(0.6)
                dialog.visualizers_tab._select_setup_page()
                for state, (share, held_back) in states.items():
                    ahead.progress = Progress(0, 1, 0.0, 100.0)
                    ahead.at_work = False
                    ahead.changed.emit()
                    pump(0.6)
                    if state == "preparing" and size_name == "smallest":
                        save("nothing_left__smallest")
                    ahead.at_work = True
                    ahead.say(0.0, held_back)
                    if state == "preparing" and size_name == "smallest":
                        half_way(dialog._preparation.strip)
                        save("half_way_in__smallest")
                    pump(0.6)
                    ahead.say(share, held_back)
                    pump(0.2)
                    save(f"{state}__{size_name}")
                area = dialog.visualizers_tab._scroll_area
                area.ensureWidgetVisible(dialog.visualizers_tab.prepare_ahead_checkbox, 50, 160)
                pump(0.4)
                save(f"the_setting__{size_name}")
            dialog.resize(*SIZES["smallest"])
            ahead.say(0.35, frozenset())
            dialog.run_guided_setup()
            pump(1.0)
            save("guided_setup__smallest")
            sheet = QImage(SIZES["smallest"][0], BAR_HEIGHT * len(bars), QImage.Format.Format_RGB32)
            painter = QPainter(sheet)
            for number, bar in enumerate(bars):
                painter.drawImage(0, number * BAR_HEIGHT, bar)
            painter.end()
            # The part right of the title, at 3x.
            sheet = sheet.copy(QRect(400, 0, 880, sheet.height()))
            sheet.scaled(sheet.width() * 3, sheet.height() * 3, Qt.AspectRatioMode.IgnoreAspectRatio,
                         Qt.TransformationMode.FastTransformation).save(str(out / f"bars_{stem}.png"))
        finally:
            dialog.close()
            dialog.deleteLater()
            QCoreApplication.sendPostedEvents(None, 52)
            pump(0.2)
            settings.flush(timeout=5.0)
    artifact_paths.discard_run_scratch("settings_preparation_capture")


if __name__ == "__main__":
    raise SystemExit(main())
