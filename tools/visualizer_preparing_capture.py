"""Lab tool (not imported by product code): pictures of a Visualizer's card while its pipelines are still being made.

    PY tools/visualizer_preparing_capture.py [--label NAME] [--themes NAME ...] [--wallpapers PATH ...]

The production ``DisplayScene`` in the native core's hidden host (``tools/expanded_visualizer_evidence.HiddenDisplayHost``;
no window is shown), a card with the theme's own chrome and material over a photo, and the line and bar the owner asks for
(``rendering/quick/qml/VisualizerPreparingNotice.qml``) by the owner's own call, ``show_preparation``. In a dark,
a light and a clear-glass theme; on an ordinary card, a small one, the display-wide one and where a Visualizer draws no
card of its own; at a third, half-way in and near the end. ``sheet_<theme>.png`` has the ordinary card's states beside each other, ``text_<theme>.png`` the line and bar
at 3x, nearest sampling. ``fade.json`` has the notice's opacity over a whole way in and out, a reading a frame.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WALLPAPER_SET = Path(r"C:\Users\Basjohn\Documents\[4] WALLPAPERS\PERSONALSET")
DEFAULT_WALLPAPERS = (WALLPAPER_SET / "Usu_Underwater_Lab_1440p.png", WALLPAPER_SET / "656207.jpg")
DEFAULT_THEMES = ("Matte Graphite", "Polished Chrome", "Ghost")          # dark and opaque, light, clear glass
DISPLAY = (1280, 720)
DPR = 1.5
CARDS = {"ordinary": (40.0, 396.0, 420.0, 280.0), "small": (900.0, 560.0, 240.0, 110.0), "frameless": (560.0, 120.0, 420.0, 280.0), 
         "display": (0.0, 0.0, 1280.0, 720.0)}
NAME = "Night Water"


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--label", default="run")
    parser.add_argument("--themes", nargs="+", default=list(DEFAULT_THEMES))
    parser.add_argument("--wallpapers", type=Path, nargs="+", default=list(DEFAULT_WALLPAPERS))
    args = parser.parse_args(argv)
    sys.path.insert(0, str(ROOT))
    from tools import artifact_paths, evidence_media

    evidence = artifact_paths.evidence_dir("visualizers/shared", "preparing_on_the_card", args.label)
    with evidence_media.evidence_workspace("visualizer_preparing_capture", evidence) as out:
        out.mkdir(parents=True)
        capture(parser, args, out)
    return 0


def capture(parser: argparse.ArgumentParser, args: argparse.Namespace, out: Path) -> None:
    from PIL import Image
    from PySide6.QtWidgets import QApplication

    from rendering.quick.bootstrap import configure_quick_graphics

    configure_quick_graphics()
    app = QApplication.instance() or QApplication([])
    from ui.font_registration import ensure_custom_fonts

    ensure_custom_fonts()
    from core.settings.default_contract import get_raw_default_settings
    from core.settings.visualizer_mode_registry import get_visualizer_presentation_policy
    from tools.expanded_display_styles_evidence import _wallpaper
    from tools.expanded_visualizer_evidence import HiddenDisplayHost
    from tools.surface_material_capture import activate_theme
    from widgets.spotify_visualizer.presentation_geometry import resolve_visualizer_presentation
    from widgets.spotify_visualizer.visualizer_host_binding import resolve_visualizer_card_shadow_kwargs

    widgets = get_raw_default_settings()["widgets"]
    host = HiddenDisplayHost(*DISPLAY, dpr=DPR)
    scene = host.scene

    def presence() -> float:
        return float(scene.visualizer_surface.shell.property("preparingPresence"))

    def until(reached, seconds: float = 5.0) -> list[float]:
        seen, end = [], time.perf_counter() + seconds
        while time.perf_counter() < end:
            host.render()
            seen.append(round(presence(), 4))
            if reached(seen[-1]):
                return seen
            time.sleep(0.008)
        raise RuntimeError(f"the notice's fade stands at {seen[-1]}")

    def rest(seconds: float) -> None:
        end = time.perf_counter() + seconds
        while time.perf_counter() < end:
            host.render()
            time.sleep(0.008)

    def picture(card) -> Image.Image:
        x, y, width, height = card
        box = [round(v * DPR) for v in (max(0.0, x - 24), max(0.0, y - 24), min(DISPLAY[0], x + width + 24),
                                        min(DISPLAY[1], y + height + 24))]
        return Image.fromarray(host.read()[..., :3], "RGB").crop(box)

    try:
        for theme in args.themes:
            cards = activate_theme(theme)
            tag = theme.replace(" ", "_")
            scene.visualizer_surface.set_material(cards.surface_material or "normal")
            chrome = resolve_visualizer_card_shadow_kwargs(widgets, widgets.get("shadows", {}))
            for number, path in enumerate(args.wallpapers):
                host.set_photo(_wallpaper(path, DISPLAY, DPR))
                shots, texts = [], []
                for name, card in CARDS.items():
                    record = resolve_visualizer_presentation(
                        policy=get_visualizer_presentation_policy("sphere" if name == "frameless" else "extruded_bubble"), display_size=DISPLAY,
                        outer_origin=card[:2], committed_outer_size=card[2:], viewport_extent=card[2:], dpr=DPR, **chrome)
                    scene.visualizer_surface.apply_presentation(record, active=True)
                    until(lambda value: value <= 0.0)
                    rest(0.1)
                    if name == "ordinary":
                        shots.append(("before", picture(card)))
                    scene.visualizer_surface.show_preparation(NAME, 0.0)
                    way_in = until(lambda value: value >= 0.5)
                    if name == "ordinary":
                        shots.append(("half-way in", picture(card)))
                    way_in += until(lambda value: value >= 1.0)
                    for share in (0.33, 0.9):
                        scene.visualizer_surface.show_preparation(NAME, share)
                        rest(0.7)
                        shot = picture(card)
                        shot.save(out / f"{tag}_{number}_{name}_{round(share * 100)}.png")
                        if name == "ordinary":
                            shots.append((f"{share:.0%}", shot))
                            texts.append(shot)
                    scene.visualizer_surface.show_preparation("", 0.0)
                    way_out = until(lambda value: value <= 0.0)
                    if not (out / "fade.json").exists():
                        (out / "fade.json").write_text(json.dumps({"in": way_in, "out": way_out}))
                    print(theme, path.name, name, "largest step of the fade",
                          max(abs(b - a) for way in (way_in, way_out) for a, b in zip(way, way[1:])), flush=True)
                wide = Image.new("RGB", (sum(shot.width for _n, shot in shots), shots[0][1].height))
                x = 0
                for _name, shot in shots:
                    wide.paste(shot, (x, 0))
                    x += shot.width
                wide.save(out / f"sheet_{tag}_{number}.png")
                close = texts[0]
                middle = close.crop((close.width // 2 - 220, close.height // 2 - 80, close.width // 2 + 220, close.height // 2 + 80))
                middle.resize((middle.width * 3, middle.height * 3), Image.Resampling.NEAREST).save(out / f"text_{tag}_{number}.png")
    finally:
        host.close()
    app.processEvents()


if __name__ == "__main__":
    raise SystemExit(main())
