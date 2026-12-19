"""Offscreen sheets of the 3D Quality page (Q-page): the General, 3D Transitions and 3D Visualizers pages and an
Extruded Bubble Visualizers section, wide and narrow, in a light and a low-contrast Settings theme, over the operator's
wallpapers (read-only), at 3x nearest-neighbour, plus 8x crops of the switch's and the segmented row's edges.

The REAL ``SettingsDialog`` is built on a fresh scratch profile (never the operator's) under the offscreen Qt platform:
nothing is ever shown on a display. Evidence lands in ``evidence_dir("settings", "scene3d_quality", label)``.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
from pathlib import Path

WALLPAPER_SET = Path(r"C:\Users\Basjohn\Documents\[4] WALLPAPERS\PERSONALSET")
DEFAULT_WALLPAPERS = (WALLPAPER_SET / "Usu_Underwater_Lab_1440p.png", WALLPAPER_SET / "656207.jpg")
SIZES = {"wide": (1500, 900), "narrow": (860, 900)}
SCALE = 3
CROP_SCALE = 8


def _luminance(color) -> float:
    return 0.2126 * color.r + 0.7152 * color.g + 0.0722 * color.b


def pick_themes(entries):
    """A light theme and the theme whose chosen pill / on track differs least from its resting surface (by name-blind
    measure, never a list of names)."""
    from ui.theme_semantics import settings_theme_is_light

    rows = sorted((e for e in entries if not e.is_builtin and e.source_path is not None), key=lambda e: e.name.casefold())
    light = next(e for e in rows if settings_theme_is_light(e.theme))

    def spread(entry):
        t = entry.theme
        return min(abs(_luminance(t.color("control.mode.checked_surface")) - _luminance(t.color("control.mode.surface"))),
                   abs(_luminance(t.color("control.checkbox.checked.surface"))
                       - _luminance(t.color("control.checkbox.indicator.surface"))))

    low = min((e for e in rows if e is not light), key=spread)
    return [("light", light), ("low_contrast", low)]


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--repo", default=".")
    parser.add_argument("--label", default="run")
    parser.add_argument("--wallpapers", type=Path, nargs="+", default=list(DEFAULT_WALLPAPERS))
    parser.add_argument("--run-abilities", default=None,
                        help="the run's graphics abilities the page is drawn for, comma-separated (vulkan, "
                             "mesh_shaders, dlss): an offscreen run has no device, so without it every Vulkan-only "
                             "row shows what a non-Vulkan run shows")
    args = parser.parse_args(argv)
    missing = [str(path) for path in args.wallpapers if not path.is_file()]
    if missing:
        parser.error("wallpaper not found: " + ", ".join(missing))

    sys.path.insert(0, os.path.abspath(args.repo))
    from tools import artifact_paths, evidence_media
    root = artifact_paths.repository_root(args.repo)
    os.environ["QT_QPA_PLATFORM"] = "offscreen"
    os.environ.setdefault("QT_QPA_FONTDIR", "C:/Windows/Fonts")
    os.chdir(root)

    from PySide6.QtCore import QCoreApplication, QPoint, QRect, Qt
    from PySide6.QtGui import QGuiApplication, QImage, QPainter
    from PySide6.QtWidgets import QApplication, QScrollArea

    app = QApplication.instance() or QApplication([])
    if QGuiApplication.platformName() != "offscreen":
        raise RuntimeError("refusing to run: the Qt platform is not offscreen")
    from copy import deepcopy

    if args.run_abilities is not None:
        from core.settings import graphics_abilities

        drawn_for = frozenset(a.strip() for a in args.run_abilities.split(",") if a.strip())
        graphics_abilities._run_abilities = lambda: drawn_for
    from core.animation import AnimationManager
    from core.settings.settings_manager import SettingsManager
    from core.settings.visualizer_mode_registry import build_visualizer_mode_activation
    from ui.settings_dialog import SettingsDialog
    from ui.settings_theme_catalog import build_settings_theme_catalog
    from ui.widgets.segmented_choice import SegmentedChoice
    from ui.widgets.toggle_switch import ToggleSwitch

    out = artifact_paths.evidence_dir("settings", "scene3d_quality", args.label)
    args.out = out
    work = evidence_media.redirect_output(args, "out", "scene3d_quality_sheet_out")
    work.mkdir(parents=True, exist_ok=True)
    profile_root = artifact_paths.run_scratch("scene3d_quality_sheet", args.label)

    def pump(seconds):
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            QCoreApplication.processEvents()

    wallpapers = {path.stem: QImage(str(path)) for path in args.wallpapers}
    for stem, image in wallpapers.items():
        if image.isNull():
            parser.error(f"wallpaper could not be read: {stem}")

    def backdrop(size, wallpaper):
        scaled = wallpaper.scaled(size, Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                                  Qt.TransformationMode.SmoothTransformation)
        image = QImage(size, QImage.Format.Format_ARGB32_Premultiplied)
        painter = QPainter(image)
        painter.drawImage(-(scaled.width() - size.width()) // 2, -(scaled.height() - size.height()) // 2, scaled)
        painter.end()
        return image

    def save(image, name, crops=()):
        """``image`` over each wallpaper, 3x nearest-neighbour; ``crops`` (label, QRect px) saved 8x nearest."""
        for stem, wallpaper in wallpapers.items():
            flat = backdrop(image.size(), wallpaper)
            painter = QPainter(flat)
            painter.drawImage(0, 0, image)
            painter.end()
            flat = flat.convertToFormat(QImage.Format.Format_RGB32)
            flat.scaled(flat.width() * SCALE, flat.height() * SCALE, Qt.AspectRatioMode.IgnoreAspectRatio,
                        Qt.TransformationMode.FastTransformation).save(str(work / f"{name}__{stem}__3x.png"))
            for label, rect, source in crops:
                crop_flat = backdrop(source.size(), wallpaper)
                painter = QPainter(crop_flat)
                painter.drawImage(0, 0, source)
                painter.end()
                piece = crop_flat.convertToFormat(QImage.Format.Format_RGB32).copy(rect.intersected(flat.rect()))
                piece.scaled(piece.width() * CROP_SCALE, piece.height() * CROP_SCALE,
                             Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.FastTransformation).save(
                    str(work / f"{name}__{label}__{stem}__8x.png"))

    def edge_crops(dialog, scope):
        """8x crops (label, QRect, the dialog image they are cut from) of each switch (On and Off) and of the first
        segmented row's edges inside ``scope``; each control is scrolled into view and the dialog grabbed again."""
        crops, seen = [], set()
        for kind, widgets in (("switch", scope.findChildren(ToggleSwitch)), ("segmented", scope.findChildren(SegmentedChoice))):
            for widget in [w for w in widgets if w.isVisibleTo(dialog) and w.width() > 0]:
                state = "on" if kind == "switch" and widget.is_on() else "off"
                tag = f"switch_{state}" if kind == "switch" else "segmented"
                if tag in seen:
                    continue
                seen.add(tag)
                for scroll in scope.findChildren(QScrollArea):
                    if scroll.isAncestorOf(widget):
                        scroll.ensureWidgetVisible(widget, 0, 80)
                pump(0.15)
                image = dialog.grab().toImage()
                top_left = widget.mapTo(dialog, QPoint(0, 0))
                if kind == "switch":
                    from ui.widgets.toggle_switch import TRACK_SIZE
                    track = widget._track_rect()
                    crops.append((tag, QRect(top_left.x() + int(track.left()) - 6, top_left.y() + int(track.top()) - 6,
                                             TRACK_SIZE[0] + 12, TRACK_SIZE[1] + 12), image))
                else:
                    w, h = widget.width(), widget.height()
                    crops.append(("segmented_left", QRect(top_left.x() - 6, top_left.y() - 6, 70, h + 12), image))
                    crops.append(("segmented_mid", QRect(top_left.x() + w // 4, top_left.y() - 6, w // 4 + 40, h + 12),
                                  image))
                    crops.append(("segmented_right", QRect(top_left.x() + w - 64, top_left.y() - 6, 70, h + 12), image))
        for scroll in scope.findChildren(QScrollArea):
            scroll.verticalScrollBar().setValue(0)
        pump(0.1)
        return crops

    catalog = build_settings_theme_catalog(root / "themes")
    report = {"themes": [], "sheets": [], "run_abilities": args.run_abilities}
    for tone, entry in pick_themes(catalog.entries):
        profile = profile_root / tone
        profile.mkdir(parents=True, exist_ok=True)
        settings = SettingsManager(application="scene3d_quality_sheet", storage_base_dir=profile)
        settings.set("sources.folders", [str(profile)])
        settings.set("ui.last_tab_key", "scene3d")
        settings.set("ui.settings_theme_selection", f"file:{entry.source_path.name}")
        settings.set("scene3d.waveform_ribbon_vrs", "Off")        # one switch Off, one On: both states in the crops
        config = deepcopy(settings.get("widgets.spotify_visualizer"))
        config.update(mode="extruded_bubble", enabled=True, visualizers_enabled=True,
                      mode_activation=build_visualizer_mode_activation(["extruded_bubble"]))
        settings.set("widgets.spotify_visualizer", config)
        dialog = SettingsDialog(settings, AnimationManager(owner="settings:scene3d-quality-sheet"),
                                themes_directory=root / "themes")
        report["themes"].append({"tone": tone, "name": entry.name})
        try:
            dialog.show()
            pump(0.8)
            for size_name, (width, height) in SIZES.items():
                dialog.resize(width, height)
                pump(0.5)
                tab = dialog._get_tab_instance("scene3d")
                dialog._switch_tab(dialog._tab_index_for_key("scene3d"), animate=False)
                pump(0.4)
                for page in ("general", "transitions", "visualizers"):
                    tab.show_page(page)
                    pump(0.3)
                    name = f"{tone}__{page}__{size_name}"
                    save(dialog.grab().toImage(), name, edge_crops(dialog, tab) if page == "visualizers" else ())
                    report["sheets"].append(name)
                # The Extruded Bubble Visualizers section: the same card, embedded.
                dialog._switch_tab(dialog._tab_index_for_key("visualizers"), animate=False)
                pump(0.5)
                visualizers = dialog._get_tab_instance("visualizers")
                visualizers._select_mode_page("extruded_bubble")
                pump(0.6)
                card = getattr(visualizers, "_extruded_bubble_quality_controls", None)
                if card is not None:
                    for scroll in visualizers.findChildren(QScrollArea):
                        if scroll.isAncestorOf(card):
                            scroll.ensureWidgetVisible(card, 0, 40)
                    pump(0.3)
                name = f"{tone}__extruded_bubble_section__{size_name}"
                save(dialog.grab().toImage(), name, edge_crops(dialog, visualizers))
                report["sheets"].append(name)
        finally:
            dialog.close()
            dialog.deleteLater()
            QCoreApplication.sendPostedEvents(None, 52)
            pump(0.2)
            settings.flush(timeout=5.0)
    (work / "report.json").write_text(json.dumps(report, indent=1), encoding="utf-8")
    artifact_paths.discard_run_scratch("scene3d_quality_sheet")
    print(json.dumps({"out": str(out), "sheets": len(report["sheets"])}))
    return 0


if __name__ == "__main__":
    exit_code = main()
    sys.path.append(str(Path(__file__).resolve().parents[1]))
    from tools import evidence_media
    raise SystemExit(evidence_media.finish(exit_code))
