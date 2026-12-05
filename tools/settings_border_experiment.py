"""Lab tool (not imported by product code): the Settings border decision experiment.

Renders the REAL ``SettingsDialog`` (offscreen, never shown on a real screen) on one populated page, for several
catalogue themes, in three variants that differ only in border colour:

* ``baseline``  the theme file exactly as shipped;
* ``no_borders``  every decorative border colour token has alpha 0;
* ``subtle``  the same tokens with alpha multiplied by ``--subtle-factor``.

The variants are made through the theme/style owner's real input: a modified ``.srtheme`` file written with the
production writer into a private themes directory, which the dialog's own constructor resolves, validates and
activates (``themes_directory=``, the tool/test injection seam). No product file is edited, no pixel is edited, and
there is no second renderer. Widths, radii and layout are untouched (a transparent stroke keeps its width), which a
per-widget geometry comparison proves.

Two in-process observers/patches live only in this process:

* ``SettingsThemeSpec.color`` is wrapped to RECORD which border tokens the page consumes (no value change);
* ``ui.widgets.continuous_border.theme_color`` is wrapped so the open-bucket HEADER border follows the variant while
  the connector rails keep ``bucket.open.border`` unchanged: the product uses ONE token for both (finding).

A fourth hidden render forces every treated token to opaque magenta; the pixels that differ from the baseline are
the "border footprint". Each variant's pixel diff against the baseline must lie inside that footprint (kept as a
PNG mask per theme), which is the guard against accidental layout shifts or untouched/over-touched regions.

Usage: ``PY tools/settings_border_experiment.py [--repo DIR] [--label NAME] [--out DIR] [--count 4]
[--subtle-factor 0.30] [--themes-dir DIR]``. Output defaults to ``artifact_paths.evidence_dir("settings",
"border_experiment", label)``.

Control-alignment mode (the before/after for any change to the shared combo/spin controls):
``PY tools/settings_border_experiment.py --controls --label NAME --dpr 1`` (and ``--dpr 1.5``) captures every
Settings tab and every pill page with all buckets open, full resolution, plus ``controls_<dpr>x.md/json`` measured from
the live combo and spin widgets (left edge, width, hint, longest item, spin value alignment). Output defaults to
``evidence_dir("settings", "control_alignment", label)``.
"""
from __future__ import annotations

import argparse
import dataclasses
import json
import os
import shutil
import sys
import tempfile
import time
from pathlib import Path

W, H = 1280, 760                       # the dialog's own designed minimum size, fixed for every capture
PAGE_TAB = "widgets"
PAGE_PILL = "Steam"
PAGE_ENABLE = "Enable Steam"           # the checkbox that reveals the family's buckets (written to a temp profile)
PAGE_BUCKETS = ("Achievement Pulse", "Appearance")   # opened in order: a bucket, then a nested bucket in it
SCROLL_ABOVE = 230                     # logical px of page kept above the first opened bucket
KEPT_TOKENS = {
    "bucket.open.border": "connector rails (structure); the open header border is redirected instead",
    "popup.input.focus_border": "focus indication (state feedback, not decoration)",
    "sources.rss_input.focus_border": "focus indication (state feedback, not decoration)",
    "swatch.border": "colour-swatch frame around user colour content",
}
BACKDROPS = {"dark": (18, 18, 18), "light": (244, 244, 244)}   # the flat tones the native-corner tool uses
VARIANTS = ("baseline", "no_borders", "subtle")
LABELS = {"baseline": "Baseline (today)", "no_borders": "Decorative borders removed", "subtle": "Subtle borders"}


def is_border_token(token: str) -> bool:
    return "border" in token or "outline" in token


def treated_tokens(colors) -> list[str]:
    return sorted(t for t in colors if is_border_token(t) and t not in KEPT_TOKENS)


def treat(rgba, mode: str, factor: float):
    from ui.settings_theme_spec import Rgba
    if mode == "baseline":
        return rgba
    if mode == "no_borders":
        return Rgba(rgba.r, rgba.g, rgba.b, 0)
    if mode == "subtle":
        return Rgba(rgba.r, rgba.g, rgba.b, max(0, min(255, round(rgba.a * factor))))
    if mode == "probe":
        return Rgba(255, 0, 255, 255)
    raise ValueError(mode)


def write_variant(source: Path, target_dir: Path, mode: str, factor: float) -> dict:
    """Write ``source`` (a shipped .srtheme) into ``target_dir`` with the border treatment of ``mode``."""
    from ui.settings_theme_io import load_settings_theme_file, save_settings_theme_file
    target_dir.mkdir(parents=True, exist_ok=True)
    target = target_dir / source.name
    if mode == "baseline":
        shutil.copyfile(source, target)
        return {}
    theme = load_settings_theme_file(source)
    colors = dict(theme.colors)
    changed = {}
    for token in treated_tokens(colors):
        new = treat(colors[token], mode, factor)
        if new != colors[token]:
            changed[token] = [list(colors[token].as_tuple()), list(new.as_tuple())]
            colors[token] = new
    save_settings_theme_file(dataclasses.replace(theme, colors=colors), target)
    return changed


def pick_themes(entries, count: int):
    """Choose from the live catalogue by appearance, never by name: a dark opaque, a light, then dark Glass/Mica/
    Acrylic/Smoked materials, first alphabetically within each slot; leftovers fill by new (tone, material) pairs."""
    from ui.theme_semantics import settings_theme_is_light
    rows = sorted((e for e in entries if not e.is_builtin and e.source_path is not None),
                  key=lambda e: e.name.casefold())
    info = [(e, bool(settings_theme_is_light(e.theme)), e.theme.backdrop.mode) for e in rows]
    slots = [(False, "off"), (True, None), (False, "glass"), (False, "mica"), (True, "off"), (False, "acrylic"),
             (False, "smoked"), (True, "frosted")]
    chosen = []
    for light, mode in slots:
        if len(chosen) >= count:
            break
        for entry, is_light, backdrop in info:
            if entry not in chosen and is_light == light and (mode is None or backdrop == mode):
                chosen.append(entry)
                break
    return chosen[:count]


class Observer:
    """Records the border tokens (with their effective alpha) a render consumed. Changes no value."""

    def __init__(self):
        from ui.settings_theme_spec import SettingsThemeSpec
        self.seen: dict[str, int] = {}
        self._cls = SettingsThemeSpec
        self._orig = SettingsThemeSpec.color
        observer = self

        def traced(spec, token):
            colour = observer._orig(spec, token)
            if is_border_token(token):
                observer.seen[token] = colour.a
            return colour
        SettingsThemeSpec.color = traced

    def restore(self):
        self._cls.color = self._orig


def patch_bucket_header(state: dict):
    """Route the open-bucket header border through the variant while the rails keep ``bucket.open.border``."""
    from ui.widgets import continuous_border
    original = continuous_border.theme_color

    def wrapped(token):
        colour = original(token)
        if token == "bucket.open.border":
            from PySide6.QtGui import QColor
            from ui.settings_theme_spec import Rgba
            treated = treat(Rgba(*colour.getRgb()), state["mode"], state["factor"])
            return QColor(*treated.as_tuple())
        return colour
    continuous_border.theme_color = wrapped
    return lambda: setattr(continuous_border, "theme_color", original)


def run_controls(args, root) -> int:
    """``--controls``: every Settings tab (and every Widgets pill) with all buckets opened, one full-resolution
    capture per page at the scale given by ``--dpr``, plus a measurement table taken from the LIVE widgets
    (every visible combo box and spin box: left edge, width, longest item, value alignment). Same real
    ``SettingsDialog``, same offscreen platform; run once before and once after a control change."""
    from tools import artifact_paths, evidence_media
    os.environ["QT_SCALE_FACTOR"] = f"{args.dpr:g}"      # this lab process only; set before QApplication exists
    import numpy  # noqa: F401  (kept importable like the rest of the tool)
    from PySide6.QtCore import QCoreApplication, Qt
    from PySide6.QtWidgets import (QAbstractSpinBox, QApplication, QCheckBox, QComboBox, QPushButton,
                                   QScrollArea, QWidget)

    app = QApplication.instance() or QApplication([])
    from PySide6.QtGui import QGuiApplication
    if QGuiApplication.platformName() != "offscreen":
        raise RuntimeError("refusing to run: the Qt platform is not offscreen")
    from core.animation import AnimationManager
    from core.settings.settings_manager import SettingsManager
    from ui.settings_dialog import SettingsDialog
    from ui.widgets.continuous_border import BucketToggle

    out = artifact_paths.evidence_arg(args.out) if args.out else artifact_paths.evidence_dir(
        "settings", "control_alignment", args.label)
    out.mkdir(parents=True, exist_ok=True)
    published = out
    args.out = out
    out = evidence_media.redirect_output(args, "out", "settings_control_alignment_out")   # published by finish()
    out.mkdir(parents=True, exist_ok=True)
    work = artifact_paths.run_scratch("settings_control_alignment", args.label)

    def pump(seconds):
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            QCoreApplication.processEvents()

    profile = work / "profile"
    profile.mkdir(parents=True, exist_ok=True)
    settings = SettingsManager(application="settings_control_alignment", storage_base_dir=profile)
    settings.set("sources.folders", [str(profile)])
    settings.set("ui.last_tab_key", "sources")
    from PySide6.QtGui import QColor, QImage, QPainter
    from ui.settings_theme_catalog import build_settings_theme_catalog
    entry = pick_themes(build_settings_theme_catalog(root / "themes").entries, 1)[0]   # a dark opaque one, by look
    settings.set("ui.settings_theme_selection", f"file:{entry.source_path.name}")
    dialog = SettingsDialog(settings, AnimationManager(owner="settings:control-alignment"), themes_directory=root / "themes")
    dialog.resize(W, H)
    dialog.show()
    pump(0.8)

    def open_everything(page):
        for _ in range(4):
            changed = False
            for box in page.findChildren(QCheckBox):
                if box.isVisibleTo(page) and box.text().startswith("Enable") and not box.isChecked():
                    box.click()
                    pump(0.4)
                    changed = True
            for toggle in page.findChildren(BucketToggle):
                if toggle.isVisibleTo(page) and not toggle.isChecked():
                    toggle.click()
                    pump(0.35)
                    changed = True
            if not changed:
                break
        pump(0.5)

    def controls_of(page):
        return [w for w in page.findChildren(QWidget)
                if isinstance(w, (QComboBox, QAbstractSpinBox)) and w.isVisibleTo(page)
                and w.parent() is not None and w.objectName() != "qt_spinbox_lineedit"]

    def measure(widget):
        point = widget.mapTo(dialog, widget.rect().topLeft())
        row = {"kind": type(widget).__name__, "name": widget.objectName(), "left": point.x(), "top": point.y(),
               "width": widget.width(), "hint_width": widget.sizeHint().width()}
        if isinstance(widget, QComboBox):
            metrics = widget.fontMetrics()
            texts = [widget.itemText(i) for i in range(widget.count())]
            longest = max((metrics.horizontalAdvance(t) for t in texts), default=0)
            row.update({"items": len(texts), "longest_text": longest,
                        "slack": widget.width() - longest})      # slack = width minus longest item (style padding)
        else:
            row.update({"value_alignment": "center" if widget.alignment() & Qt.AlignmentFlag.AlignHCenter
                        else "left" if widget.alignment() & Qt.AlignmentFlag.AlignLeft else "other"})
        return row

    def snapshot(label, page):
        controls = controls_of(page)
        rows = [measure(c) for c in controls]
        area = next((a for a in page.findChildren(QScrollArea)
                     if a.isVisibleTo(page) and a.verticalScrollBar().maximum() > 0), None)
        if area is not None and controls:
            first = controls[0]
            area.verticalScrollBar().setValue(max(0, first.mapTo(area.widget(), first.rect().topLeft()).y() - 150))
            pump(0.6)
        image = dialog.grab().toImage()
        flat = QImage(image.size(), QImage.Format.Format_ARGB32_Premultiplied)
        flat.setDevicePixelRatio(image.devicePixelRatio())      # draw in logical units: the grab fills the canvas
        flat.fill(QColor(*BACKDROPS["dark"]))
        painter = QPainter(flat)
        painter.drawImage(0, 0, image)
        painter.end()
        flat.setDevicePixelRatio(1.0)
        flat.convertToFormat(QImage.Format.Format_RGB32).save(str(out / f"{label}__{args.dpr:g}x.png"))
        return {"label": label, "controls": rows, "dpr": float(dialog.devicePixelRatioF())}

    results = []
    try:
        for key in dialog._tab_keys:
            dialog._switch_tab(dialog._tab_index_for_key(key), animate=False)
            pump(0.7)
            page = dialog.content_stack.currentWidget()
            if page is None:
                continue
            pills = [b for b in page.findChildren(QPushButton) if b.isCheckable() and b.isVisibleTo(page)
                     and not isinstance(b, BucketToggle) and b.text() and b.parent() is not None]
            if not pills:
                open_everything(page)
                results.append({"tab": key, **snapshot(key, page)})
                continue
            for pill in pills:
                if not pill.isChecked():
                    pill.click()
                pump(0.6)
                open_everything(page)
                stem = f"{key}__{''.join(c if c.isalnum() else '_' for c in pill.text())}"
                results.append({"tab": key, "pill": pill.text(), **snapshot(stem, page)})
    finally:
        dialog.close()
        dialog.deleteLater()
        QCoreApplication.sendPostedEvents(None, 52)
        pump(0.2)
        settings.flush(timeout=5.0)
    (out / f"controls_{args.dpr:g}x.json").write_text(json.dumps(results, indent=1), encoding="utf-8")
    lines = [f"# Control measurements, dpr {args.dpr:g} (live widgets; px are logical)", "",
             "| page | kind | name | left | width | hint | longest | slack | spin value |",
             "|---|---|---|---|---|---|---|---|---|"]
    for entry in results:
        for c in entry["controls"]:
            lines.append(f"| {entry['label']} | {c['kind']} | {c['name']} | {c['left']} | {c['width']} | {c['hint_width']} | "
                         f"{c.get('longest_text', '')} | {c.get('slack', '')} | {c.get('value_alignment', '')} |")
    (out / f"controls_{args.dpr:g}x.md").write_text("\n".join(lines), encoding="utf-8")
    shutil.rmtree(work, ignore_errors=True)
    print(json.dumps({"out": str(published), "pages": len(results),
                      "controls": sum(len(e["controls"]) for e in results)}))
    return 0


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--repo", default=".")
    parser.add_argument("--label", default="run")
    parser.add_argument("--out", default=None)
    parser.add_argument("--count", type=int, default=4)
    parser.add_argument("--subtle-factor", type=float, default=0.30)
    parser.add_argument("--themes-dir", default=None)
    parser.add_argument("--controls", action="store_true",
                        help="control-alignment mode: every tab/pill page, measurements + full-resolution captures")
    parser.add_argument("--dpr", type=float, default=1.0, help="with --controls: Qt scale factor (1 or 1.5)")
    args = parser.parse_args(argv)

    sys.path.insert(0, os.path.abspath(args.repo))
    from tools import artifact_paths, evidence_media
    root = artifact_paths.repository_root(args.repo)
    os.environ["QT_QPA_PLATFORM"] = "offscreen"          # never a real screen
    os.environ.setdefault("QT_QPA_FONTDIR", "C:/Windows/Fonts")
    os.chdir(root)
    if args.controls:
        return run_controls(args, root)

    import numpy as np
    from PySide6.QtCore import QCoreApplication, QPointF, QRect, QRectF, Qt
    from PySide6.QtGui import QColor, QFont, QGuiApplication, QImage, QPainter
    from PySide6.QtWidgets import QApplication, QCheckBox, QPushButton, QScrollArea, QWidget

    app = QApplication.instance() or QApplication([])
    if QGuiApplication.platformName() != "offscreen":
        raise RuntimeError("refusing to run: the Qt platform is not offscreen")

    from core.animation import AnimationManager
    from core.settings.settings_manager import SettingsManager
    from ui.settings_dialog import SettingsDialog
    from ui.settings_theme_catalog import build_settings_theme_catalog
    from ui.theme_semantics import settings_theme_is_light
    from ui.widgets.bucket_tree import BucketTreeBody
    from ui.widgets.continuous_border import BucketToggle

    themes_dir = Path(args.themes_dir) if args.themes_dir else root / "themes"
    out = artifact_paths.evidence_arg(args.out) if args.out else artifact_paths.evidence_dir(
        "settings", "border_experiment", args.label)
    out.mkdir(parents=True, exist_ok=True)
    published = out
    args.out = out
    out = evidence_media.redirect_output(args, "out", "settings_border_experiment_out")   # published by finish()
    out.mkdir(parents=True, exist_ok=True)
    work = artifact_paths.run_scratch("settings_border_experiment", args.label)

    def pump(seconds):
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            QCoreApplication.processEvents()

    observer = Observer()
    header_state = {"mode": "baseline", "factor": args.subtle_factor}
    restore_header = patch_bucket_header(header_state)

    def to_array(image: QImage):
        image = image.convertToFormat(QImage.Format.Format_ARGB32)
        width, height = image.width(), image.height()
        raw = np.frombuffer(image.constBits(), np.uint8).reshape(height, image.bytesPerLine() // 4, 4)
        return raw[:, :width, :].copy()                  # BGRA

    def to_image(array):
        array = np.ascontiguousarray(array)
        image = QImage(array.data, array.shape[1], array.shape[0], array.shape[1] * 4,
                       QImage.Format.Format_ARGB32).copy()
        return image

    def flatten(image: QImage, tone: str) -> QImage:
        flat = QImage(image.size(), QImage.Format.Format_ARGB32_Premultiplied)
        flat.fill(QColor(*BACKDROPS[tone]))
        painter = QPainter(flat)
        painter.drawImage(0, 0, image)
        painter.end()
        return flat.convertToFormat(QImage.Format.Format_RGB32)

    def capture(entry, mode: str) -> dict:
        """One fresh dialog on the fixed page, its theme file built for ``mode``."""
        header_state["mode"] = mode
        variant_dir = work / "themes" / entry.name.replace(" ", "_") / mode
        changed = write_variant(entry.source_path, variant_dir, mode, args.subtle_factor)
        profile = work / "profiles" / f"{entry.name.replace(' ', '_')}_{mode}"
        profile.mkdir(parents=True, exist_ok=True)
        settings = SettingsManager(application="settings_border_experiment", storage_base_dir=profile)
        settings.set("sources.folders", [str(profile)])        # a configured source: no Guided Setup takeover
        settings.set("ui.last_tab_key", PAGE_TAB)
        settings.set("ui.settings_theme_selection", f"file:{entry.source_path.name}")
        observer.seen.clear()
        dialog = SettingsDialog(settings, AnimationManager(owner="settings:border-experiment"),
                                themes_directory=variant_dir)
        try:
            from ui.settings_theme_runtime import get_active_settings_theme
            active = get_active_settings_theme()
            dialog.resize(W, H)
            dialog.show()                                       # offscreen platform only
            pump(0.6)
            dialog._switch_tab(dialog._tab_index_for_key(PAGE_TAB), animate=False)
            pump(0.5)
            page = dialog.content_stack.currentWidget()
            pill = next((b for b in page.findChildren(QPushButton) if b.text() == PAGE_PILL and b.isCheckable()), None)
            if pill is None:
                raise RuntimeError(f"page pill {PAGE_PILL!r} not found")
            pill.click()
            pump(0.6)
            for box in page.findChildren(QCheckBox):
                if box.text().startswith(PAGE_ENABLE) and not box.isChecked():
                    box.click()
                    pump(0.8)
            for name in PAGE_BUCKETS:
                toggle = next((t for t in page.findChildren(BucketToggle)
                               if t.text() == name and t.isVisibleTo(page) and not t.isChecked()), None)
                if toggle is None:
                    raise RuntimeError(f"bucket {name!r} not found or already open")
                toggle.click()
                pump(0.7)
            anchor = next(t for t in page.findChildren(BucketToggle) if t.text() == PAGE_BUCKETS[0])
            area = next(a for a in page.findChildren(QScrollArea)
                        if a.isVisibleTo(page) and a.verticalScrollBar().maximum() > 0)
            area.verticalScrollBar().setValue(
                max(0, anchor.mapTo(area.widget(), anchor.rect().topLeft()).y() - SCROLL_ABOVE))
            pump(1.0)
            first = dialog.grab().toImage()
            pump(0.3)
            second = dialog.grab().toImage()
            geometry = []
            for widget in dialog.findChildren(QWidget):
                if widget.isVisibleTo(dialog):
                    top_left = widget.mapTo(dialog, widget.rect().topLeft())
                    geometry.append([type(widget).__name__, widget.objectName(), top_left.x(), top_left.y(),
                                     widget.width(), widget.height()])
            geometry.sort()
            toggles = [t for t in page.findChildren(BucketToggle) if t.isVisibleTo(page)]
            bodies = [b for b in page.findChildren(BucketTreeBody) if b.isVisibleTo(page) and b.branch_anchors()]
            def rect_of(widget):
                point = widget.mapTo(dialog, widget.rect().topLeft())
                return [point.x(), point.y(), widget.width(), widget.height()]
            pills = [b for b in page.findChildren(QPushButton) if b.isCheckable() and b.isVisibleTo(page)
                     and not isinstance(b, BucketToggle) and b.text()]
            first_pill = min(pills, key=lambda b: (b.mapTo(dialog, b.rect().topLeft()).y(),
                                                   b.mapTo(dialog, b.rect().topLeft()).x()))
            return {
                "image": first, "image_again": second, "geometry": geometry, "changed": changed,
                "consumed": dict(observer.seen), "dpr": float(dialog.devicePixelRatioF()),
                "size": [dialog.width(), dialog.height()], "backdrop_mode": active.backdrop.mode,
                "scroll": area.verticalScrollBar().value(),
                "open_toggles": sum(1 for t in toggles if t.isChecked()), "visible_toggles": len(toggles),
                "rail_bodies": len(bodies), "nested_toggles": [t.text() for t in toggles if t is not anchor
                                                              and t.parentWidget() is not anchor.parentWidget()],
                "anchor": rect_of(anchor), "pill": rect_of(first_pill),
            }
        finally:
            dialog.close()
            dialog.deleteLater()
            QCoreApplication.sendPostedEvents(None, 52)       # QEvent.DeferredDelete
            pump(0.2)
            assert settings.flush(timeout=5.0)

    catalog = build_settings_theme_catalog(themes_dir)
    chosen = pick_themes(catalog.entries, args.count)
    if len(chosen) < 4:
        raise RuntimeError(f"catalogue offers only {len(chosen)} suitable themes")

    report = {"page": {"tab": PAGE_TAB, "pill": PAGE_PILL, "opened_buckets": list(PAGE_BUCKETS), "size": [W, H]},
              "subtle_factor": args.subtle_factor, "kept_tokens": KEPT_TOKENS, "themes": []}
    label_font = QFont("Segoe UI", 15)
    label_font.setBold(True)
    small_font = QFont("Segoe UI", 11)

    for entry in chosen:
        tone = "light" if settings_theme_is_light(entry.theme) else "dark"
        stem = "".join(c if c.isalnum() else "_" for c in entry.name).strip("_")
        runs = {mode: capture(entry, mode) for mode in (*VARIANTS, "probe")}
        base = runs["baseline"]
        flat = {mode: flatten(run["image"], tone) for mode, run in runs.items()}
        arrays = {mode: to_array(img) for mode, img in flat.items()}
        for mode in VARIANTS:
            flat[mode].save(str(out / f"{stem}__{mode}.png"))

        noise = int((to_array(flatten(base["image"], tone)) != to_array(flatten(base["image_again"], tone))).any(axis=2).sum())
        # Everything border opacity can reach: the forced-magenta render against the baseline AND against the
        # removed render (the control block shadows are cast from the painted silhouette, border included).
        footprint = ((arrays["probe"] != arrays["baseline"]) | (arrays["probe"] != arrays["no_borders"])).any(axis=2)
        halo = footprint.copy()
        for dy in (-1, 0, 1):
            for dx in (-1, 0, 1):
                halo |= np.roll(np.roll(footprint, dy, axis=0), dx, axis=1)
        theme_report = {
            "name": entry.name, "theme_id": entry.theme_id, "tone": tone, "material": entry.theme.backdrop.mode,
            "window_surface_alpha": entry.theme.colors["window.dialog_glass"].a, "backdrop_rgb": BACKDROPS[tone],
            "dpr": base["dpr"], "dialog_size": base["size"], "scroll": base["scroll"],
            "open_toggles": base["open_toggles"], "visible_toggles": base["visible_toggles"],
            "rail_bodies": base["rail_bodies"], "baseline_noise_px": noise, "footprint_px": int(footprint.sum()),
            "variants": {},
        }
        masks = []
        for mode in ("no_borders", "subtle"):
            run = runs[mode]
            diff = (arrays[mode] != arrays["baseline"]).any(axis=2)
            outside_exact = int((diff & ~footprint).sum())
            outside_halo = int((diff & ~halo).sum())
            theme_report["variants"][mode] = {
                "changed_tokens": run["changed"], "changed_px": int(diff.sum()),
                "changed_px_outside_footprint": outside_exact, "changed_px_outside_footprint_halo1": outside_halo,
                "geometry_identical_to_baseline": run["geometry"] == base["geometry"],
                "geometry_widgets": len(run["geometry"]),
                "border_tokens_consumed_with_alpha": {t: a for t, a in sorted(run["consumed"].items()) if a > 0},
                "border_tokens_consumed_total": len(run["consumed"]),
            }
            context = (arrays["baseline"][..., :3].astype(np.float32).mean(axis=2, keepdims=True) * 0.35).astype(np.uint8)
            panel = np.repeat(context, 3, axis=2)
            panel = np.concatenate([panel, np.full(panel.shape[:2] + (1,), 255, np.uint8)], axis=2)
            panel[diff & footprint] = (255, 255, 255, 255)
            panel[diff & ~footprint] = (60, 60, 255, 255)           # BGRA: red = outside the border footprint
            masks.append((mode, panel))
        theme_report["variants"]["baseline"] = {
            "border_tokens_consumed_with_alpha": {t: a for t, a in sorted(base["consumed"].items()) if a > 0},
            "border_tokens_consumed_total": len(base["consumed"]),
        }
        theme_report["treated_token_count"] = len(treated_tokens(entry.theme.colors))
        theme_report["probe_consumed_magenta"] = sorted(t for t, a in runs["probe"]["consumed"].items() if a == 255)

        # Mask PNG: [no_borders | subtle], white = changed inside the border footprint, red = changed outside.
        mask_image = QImage(W * 2 + 30, H + 50, QImage.Format.Format_RGB32)
        mask_image.fill(QColor(24, 24, 24))
        painter = QPainter(mask_image)
        painter.setPen(QColor(235, 235, 235))
        painter.setFont(small_font)
        for index, (mode, panel) in enumerate(masks):
            x = index * (W + 30)
            painter.drawImage(x, 50, to_image(panel))
            info = theme_report["variants"][mode]
            painter.drawText(x + 6, 32, f"{entry.name}: {LABELS[mode]} vs baseline | changed {info['changed_px']} px, "
                                        f"outside footprint {info['changed_px_outside_footprint']} (red)")
        painter.end()
        mask_image.save(str(out / f"{stem}__diff_mask.png"))

        # Crops (same regions in every variant), 3x nearest-neighbour, one strip per region.
        anchor = base["anchor"]
        pill = base["pill"]
        regions = {
            "A_window_corner_and_sidebar": QRect(0, 0, 230, 200),
            "B_pill_row_and_panel_corner": QRect(max(0, pill[0] - 8), max(0, pill[1] - 8), 400, 150),
            "C_nested_bucket_rails_and_controls": QRect(max(0, anchor[0] - 26), max(0, anchor[1] - 16), 420, 300),
        }
        strips = {}
        for region_name, rect in regions.items():
            tiles = [flat[mode].copy(rect).scaled(rect.width() * 3, rect.height() * 3,
                                                  Qt.AspectRatioMode.IgnoreAspectRatio,
                                                  Qt.TransformationMode.FastTransformation) for mode in VARIANTS]
            gap, header = 16, 44
            strip = QImage(sum(t.width() for t in tiles) + gap * 4, tiles[0].height() + header + gap,
                           QImage.Format.Format_RGB32)
            strip.fill(QColor(24, 24, 24))
            painter = QPainter(strip)
            painter.setFont(label_font)
            painter.setPen(QColor(240, 240, 240))
            x = gap
            for mode, tile in zip(VARIANTS, tiles):
                painter.drawText(x, 30, LABELS[mode])
                painter.drawImage(x, header, tile)
                x += tile.width() + gap
            painter.end()
            strip.save(str(out / f"{stem}__crop_{region_name}_3x.png"))
            strips[region_name] = strip

        # Labelled comparison sheet: full dialogs on top, the three crop strips below (scaled to the column width).
        col = 640
        thumb_h = round(H * col / W)
        scaled_strips = {k: v.scaledToWidth(col * 3 + 40, Qt.TransformationMode.SmoothTransformation)
                         for k, v in strips.items()}
        sheet_h = 120 + thumb_h + 30 + sum(s.height() + 20 for s in scaled_strips.values()) + 20  # slack at the end
        sheet = QImage(col * 3 + 40, sheet_h, QImage.Format.Format_RGB32)
        sheet.fill(QColor(24, 24, 24))
        painter = QPainter(sheet)
        painter.setPen(QColor(245, 245, 245))
        painter.setFont(label_font)
        painter.drawText(10, 30, f"{entry.name}   |   {entry.theme_id}")
        painter.setFont(small_font)
        painter.setPen(QColor(200, 200, 200))
        painter.drawText(10, 56, f"{tone} tone, material {entry.theme.backdrop.mode}; page Widgets > {PAGE_PILL} > "
                                 f"{' > '.join(PAGE_BUCKETS)}; {W}x{H} logical px, device pixel ratio "
                                 f"{base['dpr']:g}; composited on flat {BACKDROPS[tone]} (same for all variants)")
        painter.drawText(10, 78, f"Connector rails identical in all three. Subtle = border alpha x {args.subtle_factor:g}. "
                                 f"Stroke widths and layout unchanged. Crops are 3x pixel-exact (see crop PNGs).")
        for index, mode in enumerate(VARIANTS):
            x = 10 + index * (col + 10)
            painter.setFont(label_font)
            painter.setPen(QColor(245, 245, 245))
            painter.drawText(x, 108, LABELS[mode])
            painter.drawImage(QRectF(x, 118, col, thumb_h), flat[mode])
        y = 118 + thumb_h + 30
        for region_name, scaled in scaled_strips.items():
            top = round(44 * scaled.width() / strips[region_name].width())
            body = scaled.copy(0, top, scaled.width(), scaled.height() - top)
            painter.drawImage(10, y, body)
            y += body.height() + 20
        painter.end()
        sheet.save(str(out / f"{stem}__sheet.png"))
        theme_report["files_stem"] = stem
        report["themes"].append(theme_report)

    restore_header()
    observer.restore()
    report["border_token_inventory"] = {
        "treated": treated_tokens(chosen[0].theme.colors),
        "kept": KEPT_TOKENS,
    }
    (out / "report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    lines = [
        "# Settings border experiment (operator decision reference, not a golden)", "",
        f"Page: Settings > {PAGE_TAB} > {PAGE_PILL} (family enabled in a temp profile) > "
        f"{' > '.join(PAGE_BUCKETS)} (bucket, then a nested bucket with connector rails), scrolled so the first bucket "
        f"sits {SCROLL_ABOVE} px from the top. Real `SettingsDialog`, offscreen, {W}x{H} logical px, "
        f"device pixel ratio {report['themes'][0]['dpr']:g}. Renders are composited on a flat backdrop (dark 18 or light 244) "
        "because the native blur does not exist offscreen; identical for all variants.", "",
        "Variants differ only in border COLOUR, supplied as a modified `.srtheme` through the production writer and the "
        "dialog's own theme resolution (`themes_directory=`). Widths, radii, layout: untouched (geometry compared per widget).",
        f"- `baseline`: the shipped theme file, byte for byte.",
        f"- `no_borders`: every treated token alpha = 0.",
        f"- `subtle`: every treated token alpha x {args.subtle_factor:g}.",
        "- Connector rails (`bucket.open.border`, painted at 0.42 of its alpha by `ui/widgets/bucket_tree.py`) are identical in "
        "all variants. The product uses that SAME token for the open bucket header border, so the header is redirected "
        "in-process by wrapping `continuous_border.theme_color` (finding: rails and header share one token).", "",
        "## Kept (not treated)",
        *[f"- `{t}`: {why}" for t, why in KEPT_TOKENS.items()], "",
        f"## Treated tokens ({len(report['border_token_inventory']['treated'])})",
        "Every colour token whose name contains `border` or `outline`, except the kept ones:",
        ", ".join(f"`{t}`" for t in report["border_token_inventory"]["treated"]), "",
        "## Border-source inventory",
        "- QSS (`ui/settings_theme.py`): `#sidebar`, `#tabButton` (panel.border), `QPushButton` (control.button.border / pressed), "
        "`QGroupBox` (panel.border), square `QCheckBox::indicator` bevels (6 tokens; the circle indicators on this page are SVG "
        "artwork from the text colour), `QToolTip`. Reached: all, through tokens.",
        "- Painted seam-free, transparent QSS border keeps the width (`ui/widgets/continuous_border.py`, `outlined_button.py`, "
        "`theme_filter.py`, `visual_controls.py` slider/handle/groove, combos and spin boxes through shared styles): all token-driven. Reached.",
        "- Window edge: `ForgedWindowEdgeOverlay` strokes `chrome.outer_border`. Reached (colour); the rounded silhouette "
        "and the see-through corner clearing are geometry, not border, and stay.",
        "- Connector rails: `bucket.open.border`. Deliberately kept.",
        "- NOT reached by this override: (1) the control and panel block drop shadows (theme `shadows`, not borders; they read as "
        "thick edges under buttons, combos, tabs and panels in every variant); (2) the circle checkbox ring artwork and "
        "scrollbar handle (text-colour/shadow driven); (3) the native Windows frame/DWM edge, which does not exist offscreen "
        "and cannot be judged from these renders; (4) hard-coded stroke WIDTHS (a thinner subtle border would need a "
        "production change to widths; here only alpha changes); (5) popup, tooltip, context-menu borders are treated in the "
        "theme but are not on screen in these captures.", "",
        "The experiment needed no stylesheet regex: every border it removed is a theme colour token.", "",
        "## Themes",
    ]
    for t in report["themes"]:
        lines += [f"### {t['name']}", f"- id `{t['theme_id']}`, {t['tone']}, material `{t['material']}`, window surface alpha "
                  f"{t['window_surface_alpha']}, backdrop {t['backdrop_rgb']}, dpr {t['dpr']:g}, size {t['dialog_size']}, "
                  f"scroll {t['scroll']}, open buckets {t['open_toggles']}, rail bodies {t['rail_bodies']}",
                  f"- footprint {t['footprint_px']} px; baseline re-grab noise {t['baseline_noise_px']} px"]
        for mode in ("no_borders", "subtle"):
            v = t["variants"][mode]
            lines.append(f"- {mode}: {len(v['changed_tokens'])} tokens changed, {v['changed_px']} px differ, "
                         f"{v['changed_px_outside_footprint']} outside footprint ({v['changed_px_outside_footprint_halo1']} outside "
                         f"footprint+1px), geometry identical: {v['geometry_identical_to_baseline']}; border tokens consumed "
                         f"with alpha>0: {', '.join(v['border_tokens_consumed_with_alpha']) or 'none'}")
        lines.append("")
    (out / "README.md").write_text("\n".join(lines), encoding="utf-8")
    shutil.rmtree(work, ignore_errors=True)
    print(json.dumps({
        "out": str(published),
        "themes": [(t["name"], t["theme_id"], t["tone"], t["material"]) for t in report["themes"]],
        "outside_footprint": {t["name"]: {m: t["variants"][m]["changed_px_outside_footprint"]
                                          for m in ("no_borders", "subtle")} for t in report["themes"]},
        "geometry_identical": {t["name"]: {m: t["variants"][m]["geometry_identical_to_baseline"]
                                           for m in ("no_borders", "subtle")} for t in report["themes"]},
        "noise_px": {t["name"]: t["baseline_noise_px"] for t in report["themes"]},
    }, indent=1))
    return 0


if __name__ == "__main__":
    exit_code = main()
    from tools import evidence_media            # importable: main() put the checkout on sys.path
    raise SystemExit(evidence_media.finish(exit_code))
