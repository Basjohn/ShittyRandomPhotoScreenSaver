"""Lab tool (not imported by product code): Borderless Settings captures and the off-identity compare.

Renders the REAL ``SettingsDialog`` offscreen (never shown on a real screen), once per theme, on three pages:
Themes > Setting Themes, Themes > Widget Themes, and Widgets > Steam > Achievement Pulse > Appearance (a
control-heavy page with nested buckets and connector rails). Each theme is captured with Borderless Settings off,
then the Borderless Settings button is pressed live (the product's own path) and the same pages are captured again.
Every capture is composited over each of the operator's wallpapers (a dark and a bright one by default,
``--wallpapers`` names others; read-only), because the offscreen dialog has no desktop behind it and the native
blur/frame do not exist offscreen.

``PY tools/settings_borderless_capture.py --label NAME --dpr 1`` (and ``--dpr 1.5``).  Output defaults to
``evidence_dir("settings", "borderless_settings", label)``; files are ``<theme>__<page>__<off|on>__<dpr>x.png``.
``--off-only`` skips the press (use it on code that predates the setting: the before capture for the identity proof).
``--compare BEFORE_DIR AFTER_DIR`` lists, for every ``__off__`` file present in both, the number of differing pixels.

``--window-checks`` captures instead, per theme, what the real-window pass checks and an offscreen render can show
(``Current_Plan.md`` "Settings window: remaining checks"): Revert Changes in its three states (available, nothing
changed, blocked, through a stand-in for the session's link) with each tooltip, its confirmation popup, and the
bounded Pinned Game box (Widgets > Steam > Abandonment Issues) holding a test-owned long title, closed and with its
list open. Native popup composition (DWM shadow, material) does not exist offscreen and is not claimed.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
from pathlib import Path

# Operator, 5 Dec: a varied background is one of the operator's own wallpapers, a dark and a bright one.
WALLPAPER_SET = Path(r"C:\Users\Basjohn\Documents\[4] WALLPAPERS\PERSONALSET")
DEFAULT_WALLPAPERS = (WALLPAPER_SET / "Usu_Underwater_Lab_1440p.png", WALLPAPER_SET / "656207.jpg")
W, H = 1280, 760
#: ``--window-checks``: a test-owned game title longer than any row the page has room for.
LONG_TITLE = "Synthetic Test Title: The Exceptionally Long Definitive Remastered Collector's Edition of Everything"
STEAM_BUCKETS = ("Achievement Pulse", "Appearance")
SCROLL_ABOVE = 230


def compare(before: Path, after: Path) -> int:
    import numpy as np
    from PIL import Image

    rows, total = [], 0
    for path in sorted(before.glob("*__off__*.png")):
        other = after / path.name
        if not other.exists():
            rows.append((path.name, "missing in after"))
            continue
        a = np.asarray(Image.open(path).convert("RGBA"))
        b = np.asarray(Image.open(other).convert("RGBA"))
        if a.shape != b.shape:
            rows.append((path.name, f"shape {a.shape} vs {b.shape}"))
            continue
        diff = int((a != b).any(axis=2).sum())
        total += diff
        rows.append((path.name, diff))
    for name, value in rows:
        print(f"{value!s:>12}  {name}")
    print(json.dumps({"files": len(rows), "differing_pixels_total": total}))
    return 0


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--repo", default=".")
    parser.add_argument("--label", default="run")
    parser.add_argument("--out", default=None)
    parser.add_argument("--dpr", type=float, default=1.0)
    parser.add_argument("--count", type=int, default=4)
    parser.add_argument("--themes", nargs="+", default=None, metavar="NAME",
                        help="theme name fragments to capture instead of the default picks")
    parser.add_argument("--off-only", action="store_true")
    parser.add_argument("--compare", nargs=2, metavar=("BEFORE", "AFTER"))
    parser.add_argument("--wallpapers", type=Path, nargs="+", default=list(DEFAULT_WALLPAPERS))
    parser.add_argument("--window-checks", action="store_true",
                        help="capture the real-window pass's offscreen checks instead of the borderless pages")
    args = parser.parse_args(argv)
    if args.compare:
        return compare(Path(args.compare[0]), Path(args.compare[1]))
    missing = [str(path) for path in args.wallpapers if not path.is_file()]
    if missing:
        parser.error("wallpaper not found: " + ", ".join(missing))

    sys.path.insert(0, os.path.abspath(args.repo))
    from tools import artifact_paths, evidence_media
    root = artifact_paths.repository_root(args.repo)
    os.environ["QT_QPA_PLATFORM"] = "offscreen"
    os.environ.setdefault("QT_QPA_FONTDIR", "C:/Windows/Fonts")
    os.environ["QT_SCALE_FACTOR"] = f"{args.dpr:g}"
    os.chdir(root)

    from PySide6.QtCore import QCoreApplication
    from PySide6.QtGui import QGuiApplication, QImage, QPainter
    from PySide6.QtWidgets import QApplication, QCheckBox, QPushButton, QScrollArea, QWidget

    app = QApplication.instance() or QApplication([])
    if QGuiApplication.platformName() != "offscreen":
        raise RuntimeError("refusing to run: the Qt platform is not offscreen")
    from core.animation import AnimationManager
    from core.settings.settings_manager import SettingsManager
    from tools.settings_border_experiment import pick_themes
    from ui.settings_dialog import SettingsDialog
    from ui.settings_theme_catalog import build_settings_theme_catalog
    from ui.widgets.continuous_border import BucketToggle

    out = artifact_paths.evidence_arg(args.out) if args.out else artifact_paths.evidence_dir(
        "settings", "borderless_settings", args.label)
    out.mkdir(parents=True, exist_ok=True)
    published = out
    args.out = out
    out = evidence_media.redirect_output(args, "out", "settings_borderless_capture_out")   # published by finish()
    out.mkdir(parents=True, exist_ok=True)
    work = artifact_paths.run_scratch("settings_borderless_capture", args.label)

    def pump(seconds):
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            QCoreApplication.processEvents()

    wallpaper_images = {path.stem: QImage(str(path)) for path in args.wallpapers}
    for path in args.wallpapers:
        if wallpaper_images[path.stem].isNull():
            parser.error(f"wallpaper could not be read: {path}")

    def backdrop(size, wallpaper):
        """The operator's wallpaper, scaled to cover the capture and centre-cropped (read-only use)."""
        from PySide6.QtCore import Qt
        scaled = wallpaper.scaled(size, Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                                  Qt.TransformationMode.SmoothTransformation)
        image = QImage(size, QImage.Format.Format_ARGB32_Premultiplied)
        painter = QPainter(image)
        painter.drawImage(-(scaled.width() - size.width()) // 2, -(scaled.height() - size.height()) // 2, scaled)
        painter.end()
        return image

    def save_image(image, name, crops=()):
        """Composite ``image`` over each wallpaper and save it; ``crops`` are (label, QRect in image pixels)
        saved at full resolution (never rescaled) beside it."""
        for stem_name, wallpaper in wallpaper_images.items():
            flat = backdrop(image.size(), wallpaper)
            painter = QPainter(flat)
            painter.drawImage(0, 0, image)
            painter.end()
            flat = flat.convertToFormat(QImage.Format.Format_RGB32)
            flat.save(str(out / f"{name}__{stem_name}__{args.dpr:g}x.png"))
            for label, rect in crops:
                piece = flat.copy(rect.intersected(flat.rect()))
                piece.save(str(out / f"{name}__{label}__{stem_name}__{args.dpr:g}x.png"))
                if "corner" in label:       # judged 8x with nearest sampling: every stepped pixel is visible
                    from PySide6.QtCore import Qt
                    piece.scaled(piece.width() * 8, piece.height() * 8, Qt.AspectRatioMode.IgnoreAspectRatio,
                                 Qt.TransformationMode.FastTransformation).save(
                        str(out / f"{name}__{label}__x8__{stem_name}__{args.dpr:g}x.png"))

    def save(dialog, name, crops=()):
        """``crops``: (label, widget or None, margin) in logical px; ``None`` is the window's top-left corner."""
        from PySide6.QtCore import QPoint, QRect
        image = dialog.grab().toImage()
        scale = image.width() / max(1, dialog.width())
        rects = []
        for label, widget, margin in crops:
            if widget is None:
                rect = QRect(0, 0, margin, margin)
            else:
                top_left = widget.mapTo(dialog, QPoint(0, 0))
                rect = QRect(top_left.x() - margin, top_left.y() - margin,
                             widget.width() + 2 * margin, widget.height() + 2 * margin)
                if label.endswith("corner"):
                    rect = QRect(top_left.x() - 6, top_left.y() - 6, 60, 60)
                elif label.endswith("corner_br"):      # where a cast falls: the bottom-right corner
                    rect = QRect(top_left.x() + widget.width() - 54, top_left.y() + widget.height() - 54, 66, 66)
            rects.append((label, QRect(int(rect.x() * scale), int(rect.y() * scale),
                                       int(rect.width() * scale), int(rect.height() * scale))))
        save_image(image, name, rects)

    def save_combo(dialog, name):
        """Open the first visible combo's list and save the popup window itself (the real top-level)."""
        from PySide6.QtWidgets import QComboBox
        combo = next((c for c in dialog.findChildren(QComboBox) if c.isVisible() and c.count() > 1), None)
        if combo is None:
            report.setdefault("combo_missing", []).append(name)
            return
        combo.showPopup()
        pump(0.5)
        popup = combo.view().window()
        report.setdefault("combos", {})[name] = {"flags": int(popup.windowFlags().value),
                                                 "width": popup.width(), "height": popup.height()}
        save_image(popup.grab().toImage(), name)
        combo.hidePopup()
        pump(0.3)

    def save_tooltip(dialog, widget, name):
        """Show ``widget``'s tooltip the way Qt does and save the tip window itself (the real top-level)."""
        from PySide6.QtCore import QPoint
        from PySide6.QtWidgets import QToolTip
        QToolTip.showText(widget.mapToGlobal(QPoint(10, widget.height())), widget.toolTip(), widget)
        pump(0.5)
        tip = next((w for w in QApplication.topLevelWidgets() if w.metaObject().className() == "QTipLabel"
                    and w.isVisible()), None)
        if tip is None:
            report["tooltip_missing"] = name
            return
        report.setdefault("tooltips", {})[name] = {"width": tip.width(), "height": tip.height()}
        save_image(tip.grab().toImage(), name)
        QToolTip.hideText()
        pump(0.2)

    def window_checks(dialog, stem):
        """``--window-checks``: Revert Changes and the bounded Pinned Game box (see the module docstring)."""
        from PySide6.QtCore import QObject, Signal
        from engine.settings_session_revert import WHOLE_STORE_BLOCKER, RevertState

        class StandInRevertLink(QObject):
            """The session's link (``SessionRevertLink``) reduced to what the control reads: a state and its notice."""
            stateChanged = Signal()

            def __init__(self, state):
                super().__init__(dialog)
                self._state = state

            def state(self):
                return self._state

            def present(self, state):
                self._state = state
                self.stateChanged.emit()

        states = {"available": RevertState(count=3, open=True), "nothing_changed": RevertState(count=0, open=True),
                  "blocked": RevertState(count=3, open=True, blocker=WHOLE_STORE_BLOCKER)}
        link = StandInRevertLink(states["available"])
        dialog.attach_session_revert(link)
        button = dialog.revert_changes_btn
        for label, state in states.items():
            link.present(state)
            pump(0.4)
            report.setdefault("revert", {})[f"{stem}__{label}"] = {"enabled": button.isEnabled(),
                                                                    "tooltip": button.toolTip()}
            save(dialog, f"{stem}__revert__{label}", (("button", button, 18),))
            save_tooltip(dialog, button, f"{stem}__revert_tooltip__{label}")
        popup = dialog.build_revert_confirmation(3)
        try:
            popup.show()
            pump(0.6)
            save_image(popup.grab().toImage(), f"{stem}__revert_confirmation")
        finally:
            popup.close()
            popup.deleteLater()
            pump(0.2)
        # The bounded box: Widgets > Steam > Abandonment Issues, with a test-owned long title among its entries.
        dialog._switch_tab(dialog._tab_index_for_key("widgets"), animate=False)
        pump(0.6)
        page = dialog.content_stack.currentWidget()
        pill = next(b for b in page.findChildren(QPushButton) if b.text() == "Steam" and b.isCheckable())
        if not pill.isChecked():
            pill.click()
            pump(0.6)
        for box in page.findChildren(QCheckBox):           # the scratch profile's Steam starts off
            if box.text().startswith("Enable Steam") and not box.isChecked():
                box.click()
                pump(0.8)
        for name in ("Abandonment Issues", "Content"):    # the box's section, then its Content section
            toggle = next((t for t in page.findChildren(BucketToggle)
                           if t.text() == name and t.isVisibleTo(page)), None)
            if toggle is not None and not toggle.isChecked():
                toggle.click()
                pump(0.7)
        combo = getattr(dialog.widgets_tab, "abandonment_issues_pinned_game", None)
        if combo is None or not combo.has_bounded_width():
            report["pinned_game_missing"] = stem
            return
        combo.addItem(LONG_TITLE, 0)
        area = next((a for a in page.findChildren(QScrollArea)
                     if a.isVisibleTo(page) and a.verticalScrollBar().maximum() > 0), None)
        if area is not None:
            area.ensureWidgetVisible(combo, 50, 120)
        pump(0.6)
        report.setdefault("pinned_game", {})[stem] = {"box_width": combo.width(), "page_width": page.width()}
        save(dialog, f"{stem}__pinned_game", (("box", combo, 24),))
        combo.showPopup()
        pump(0.5)
        popup_window = combo.view().window()
        report["pinned_game"][stem].update({"list_width": popup_window.width(), "list_height": popup_window.height()})
        save_image(popup_window.grab().toImage(), f"{stem}__pinned_game_list")
        combo.hidePopup()
        pump(0.3)

    catalog = build_settings_theme_catalog(root / "themes")
    if args.themes:
        chosen = []
        for wanted in args.themes:
            entry = next((e for e in catalog.entries if wanted.lower() in e.name.lower()), None)
            if entry is None:
                parser.error(f"no theme matches {wanted!r}")
            chosen.append(entry)
    else:
        chosen = pick_themes(catalog.entries, args.count)
    report = {"dpr": args.dpr, "themes": [], "pressed": not (args.off_only or args.window_checks)}
    for entry in chosen:
        stem = "".join(c if c.isalnum() else "_" for c in entry.name).strip("_")
        profile = work / stem
        profile.mkdir(parents=True, exist_ok=True)
        settings = SettingsManager(application="settings_borderless_capture", storage_base_dir=profile)
        settings.set("sources.folders", [str(profile)])
        settings.set("ui.last_tab_key", "themes")
        settings.set("ui.settings_theme_selection", f"file:{entry.source_path.name}")
        dialog = SettingsDialog(settings, AnimationManager(owner="settings:borderless-capture"),
                                themes_directory=root / "themes")
        try:
            dialog.resize(W, H)
            dialog.show()
            pump(0.8)
            themes = dialog.themes_tab
            dialog._switch_tab(dialog._tab_index_for_key("themes"), animate=False)
            pump(0.6)

            def capture_set(state):
                dialog._switch_tab(dialog._tab_index_for_key("themes"), animate=False)
                for page, label in ((0, "themes_setting"), (1, "themes_widget")):
                    themes._select_page(page)
                    pump(0.7)
                    crops = ()
                    if page == 0:
                        tab = next((b for b in dialog.findChildren(QPushButton)
                                    if b.objectName() == "tabButton" and b.isVisible()), None)
                        crops = (("filter", themes.settings_theme_filter, 14), ("window_corner", None, 60),
                                 ("panel_corner", dialog.findChild(QWidget, "contentArea"), 0),
                                 ("sidebar_corner", dialog.findChild(QWidget, "sidebar"), 0),
                                 ("tab_corner", tab, 0), ("tab_corner_br", tab, 0))
                        crops = tuple(c for c in crops if c[1] is not None or c[0] == "window_corner")
                    save(dialog, f"{stem}__{label}__{state}", crops)
                    if page == 0 and getattr(themes, "borderless_settings_btn", None) is not None:
                        save_tooltip(dialog, themes.borderless_settings_btn, f"{stem}__tooltip__{state}")
                dialog._switch_tab(dialog._tab_index_for_key("widgets"), animate=False)
                pump(0.6)
                page = dialog.content_stack.currentWidget()
                pill = next(b for b in page.findChildren(QPushButton) if b.text() == "Steam" and b.isCheckable())
                if not pill.isChecked():
                    pill.click()
                    pump(0.6)
                for box in page.findChildren(QCheckBox):
                    if box.text().startswith("Enable Steam") and not box.isChecked():
                        box.click()
                        pump(0.8)
                for name in STEAM_BUCKETS:            # a tab switch collapses the buckets: open them again
                    toggle = next((t for t in page.findChildren(BucketToggle)
                                   if t.text() == name and t.isVisibleTo(page)), None)
                    if toggle is not None and not toggle.isChecked():
                        toggle.click()
                        pump(0.7)
                anchor = next(t for t in page.findChildren(BucketToggle) if t.text() == STEAM_BUCKETS[0])
                area = None
                for _ in range(20):
                    area = next((a for a in page.findChildren(QScrollArea)
                                 if a.isVisibleTo(page) and a.verticalScrollBar().maximum() > 0), None)
                    if area is not None:
                        break
                    pump(0.25)
                if area is None:
                    raise RuntimeError("no scrolling page area on the Steam page")
                area.verticalScrollBar().setValue(
                    max(0, anchor.mapTo(area.widget(), anchor.rect().topLeft()).y() - SCROLL_ABOVE))
                pump(1.0)
                save(dialog, f"{stem}__steam_appearance__{state}")
                # A page of combos and fields (3D Visualizers): their casts, then a combo's open list.
                index = dialog._tab_index_for_key("scene3d")
                dialog._switch_tab(index, animate=False)
                pump(0.6)
                dialog.content_stack.widget(index).show_page("visualizers")
                pump(0.8)
                save(dialog, f"{stem}__visualizers__{state}")
                save_combo(dialog, f"{stem}__combo__{state}")

            if args.window_checks:
                window_checks(dialog, stem)
                report["themes"].append({"name": entry.name, "stem": stem})
                continue
            capture_set("off")
            if not args.off_only:
                dialog._switch_tab(dialog._tab_index_for_key("themes"), animate=False)
                themes._select_page(0)
                pump(0.5)
                button = getattr(themes, "borderless_settings_btn", None)
                if button is not None:
                    button.click()                 # the product's own path, live
                else:                              # before the button exists: the runtime owner directly
                    from ui.settings_theme_runtime import apply_settings_borderless
                    apply_settings_borderless(True)
                pump(0.9)
                capture_set("on")
            report["themes"].append({"name": entry.name, "stem": stem,
                                     "stored": settings.get("ui.settings_borderless")})
        finally:
            dialog.close()
            dialog.deleteLater()
            QCoreApplication.sendPostedEvents(None, 52)
            pump(0.2)
            settings.flush(timeout=5.0)
    (out / f"report_{args.dpr:g}x.json").write_text(json.dumps(report, indent=1), encoding="utf-8")
    artifact_paths.discard_run_scratch("settings_borderless_capture")
    print(json.dumps({"out": str(published), "themes": len(report["themes"])}))
    return 0


if __name__ == "__main__":
    exit_code = main()
    sys.path.append(str(Path(__file__).resolve().parents[1]))   # fallback for --compare, which sets no path
    from tools import evidence_media
    raise SystemExit(evidence_media.finish(exit_code))
