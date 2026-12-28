"""Render retained Achievement Pulse states on the native core's hidden host.

The production ``DisplayScene`` is drawn by the core's render control on its render thread
(``tools/surface_material_capture.NativeHiddenScene``, the host ``tools/surface_material_capture.py`` uses) on the
process's graphics API (Vulkan by default); no window is shown. Offscreen QPA is not used: it draws blank artwork.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys


ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtGui import (  # noqa: E402
    QColor,
    QImage,
    QLinearGradient,
    QPainter,
)

from rendering.quick.widgets.achievement_pulse import (  # noqa: E402
    AchievementPulsePresentationConfig,
    AchievementPulsePresentationModel,
    AchievementPulsePresentationStyle,
    RetainedAchievementPulsePresentation,
)
from rendering.quick.widgets.host import OverlayWidgetGeometry  # noqa: E402
from widgets.steam_achievement_preparation import (  # noqa: E402
    AchievementPulsePreparedPresentation,
)
from widgets.steam_card_models import (  # noqa: E402
    SteamCardViewModel,
    build_mock_steam_view_model,
    with_stale_connection_info,
)
import sys as _sys  # noqa: E402
from pathlib import Path as _Path  # noqa: E402
if str(_Path(__file__).resolve().parents[1]) not in _sys.path:
    _sys.path.insert(0, str(_Path(__file__).resolve().parents[1]))
from tools import artifact_paths  # noqa: E402
from tools import evidence_media  # noqa: E402


def with_long_title(model: SteamCardViewModel) -> SteamCardViewModel:
    """Return a long-title variant for deterministic layout bars."""

    return SteamCardViewModel(
        card_id=model.card_id,
        appid=model.appid,
        header=model.header,
        title=(
            f"{model.title}: A Very Long Localized Title That Must Scale "
            "Without Reauthoring Content"
        ),
        subtitle=f"{model.subtitle} with extra localized context that remains authored content.",
        metric_label=model.metric_label,
        metric_value=model.metric_value,
        status=model.status,
        accent=model.accent,
        fields=model.fields,
        latest_unlocks=model.latest_unlocks,
        latest_unlock_icon_url=model.latest_unlock_icon_url,
        state=model.state,
        action_text=model.action_text,
        action_label=model.action_label,
        settings_target=model.settings_target,
        show_connection_info=model.show_connection_info,
        connection_info_target=model.connection_info_target,
        connection_info_tooltip=model.connection_info_tooltip,
        cache_age_seconds=model.cache_age_seconds,
    )


def with_unavailable_state(model: SteamCardViewModel) -> SteamCardViewModel:
    """Return an unavailable/private fixture without changing authored fields."""

    return SteamCardViewModel(
        card_id=model.card_id,
        appid=model.appid,
        header=model.header,
        title=model.title,
        subtitle="Private or unavailable source; showing cache-safe fixture state.",
        metric_label="State",
        metric_value="Private",
        status="Unavailable fixture",
        accent=model.accent,
        fields=model.fields,
        latest_unlocks=model.latest_unlocks,
        latest_unlock_icon_url=model.latest_unlock_icon_url,
        state="unavailable",
        action_text=model.action_text,
        action_label=model.action_label,
        settings_target=model.settings_target,
        show_connection_info=model.show_connection_info,
        connection_info_target=model.connection_info_target,
        connection_info_tooltip=model.connection_info_tooltip,
        cache_age_seconds=model.cache_age_seconds,
    )


def _config(**overrides) -> AchievementPulsePresentationConfig:
    values = {
        "font_family": "Inter",
        "font_size": 14,
        "color": [248, 249, 252, 242],
        "show_background": True,
        "bg_color": [24, 29, 36, 255],
        "bg_opacity": 0.88,
        "border_color": [235, 238, 244, 255],
        "border_opacity": 0.9,
        "show_artwork": True,
        "artwork_shape": "portrait",
        "square_artwork_size": 140,
        "show_latest_achievement_artwork": True,
        "latest_unlock_count": 5,
        "double_capsules": True,
        "capsule_font_size": 12,
    }
    values.update(overrides)
    return AchievementPulsePresentationConfig.from_widgets_mapping(
        {"achievement_pulse": values}
    )


def _shadows(direction: str) -> dict[str, object]:
    return {
        "enabled": True,
        "direction": direction,
        "color": [0, 0, 0, 255],
        "blur_radius": 18,
        "frame_opacity": 0.76,
        "frame_extra_offset": 1,
        "text_enabled": True,
        "soft_text_on_light_themes": False,
        "header_enabled": True,
        "text_opacity": 0.48,
        "text_extra_offset": 1,
    }


def _synthetic_art(path: Path, *, accent: QColor, portrait: bool) -> QImage:
    width, height = (360, 504) if portrait else (720, 344)
    image = QImage(width, height, QImage.Format.Format_ARGB32_Premultiplied)
    image.fill(Qt.GlobalColor.transparent)
    painter = QPainter(image)
    try:
        gradient = QLinearGradient(0.0, 0.0, float(width), float(height))
        gradient.setColorAt(0.0, accent.lighter(150))
        gradient.setColorAt(0.55, accent)
        gradient.setColorAt(1.0, QColor(14, 18, 24))
        painter.fillRect(image.rect(), gradient)
        painter.setPen(QColor(255, 255, 255, 210))
        font = painter.font()
        font.setBold(True)
        font.setPixelSize(max(24, width // 10))
        painter.setFont(font)
        painter.drawText(
            image.rect().adjusted(20, 20, -20, -20),
            Qt.AlignmentFlag.AlignCenter,
            "ACHIEVEMENT\nPULSE",
        )
    finally:
        painter.end()
    if not image.save(str(path), "PNG"):
        raise RuntimeError(f"failed to save synthetic art {path}")
    return image


def _busy(image, path: Path) -> None:
    """``image`` (PIL RGBA) over a checker of dark tiles, saved as PNG."""

    from PIL import Image, ImageDraw

    canvas = Image.new("RGBA", image.size, (0, 0, 0, 255))
    draw = ImageDraw.Draw(canvas)
    tile = max(24, image.width // 12)
    colors = ((22, 62, 88, 255), (105, 48, 54, 255))
    for y in range(0, image.height, tile):
        for x in range(0, image.width, tile):
            draw.rectangle((x, y, x + tile - 1, y + tile - 1), fill=colors[(x // tile + y // tile) % 2])
    canvas.alpha_composite(image)
    canvas.convert("RGB").save(path)


def _prepared(
    model: SteamCardViewModel,
    *,
    artwork: QImage,
    artwork_path: Path,
    latest_artwork: QImage,
    latest_path: Path,
) -> AchievementPulsePreparedPresentation:
    return AchievementPulsePreparedPresentation(
        model=model,
        artwork=artwork,
        artwork_identity=str(artwork_path),
        artwork_key=f"{model.appid or 0}:smoke",
        latest_artwork=latest_artwork,
        latest_artwork_identity=str(latest_path),
        latest_artwork_key="smoke-unlock",
    )


def run(output_dir: Path) -> dict[str, object]:
    from tools import onboarding_preview_foundry as foundry
    from rendering.quick.widgets.sample_content import unsettled_images
    from widgets.steam_achievement_preparation import AchievementPulsePreparedPresentation
    from widgets.steam_card_models import (
        build_mock_steam_view_model,
        with_stale_connection_info,
    )

    from tools.tool_backend import start_tool_backend
    from tools.native_transition_capture import ensure_application
    from tools.surface_material_capture import NativeHiddenScene

    app = ensure_application()
    backend = start_tool_backend()
    output_dir.mkdir(parents=True, exist_ok=True)
    portrait_path = output_dir / "synthetic_portrait.png"
    wide_path = output_dir / "synthetic_wide.png"
    latest_path = output_dir / "synthetic_latest.png"
    portrait = _synthetic_art(
        portrait_path,
        accent=QColor(53, 126, 167),
        portrait=True,
    )
    wide = _synthetic_art(
        wide_path,
        accent=QColor(123, 73, 166),
        portrait=False,
    )
    latest = _synthetic_art(
        latest_path,
        accent=QColor(190, 128, 45),
        portrait=False,
    )

    scene = NativeHiddenScene(1540, 1180, dpr=1.0)
    owner = scene.owner
    host = scene.host

    base = build_mock_steam_view_model("achievement_pulse")
    stale = with_stale_connection_info(
        base,
        cache_age_seconds=26 * 60 * 60,
        enabled=True,
        connection_needs_attention=True,
    )
    cases = (
        (
            "achievement_portrait_card",
            _config(),
            "SE",
            base,
            portrait,
            portrait_path,
            OverlayWidgetGeometry(30, 25, 600, 334),
        ),
        (
            "achievement_square_long_card",
            _config(artwork_shape="square", square_artwork_size=170),
            "NW",
            with_long_title(base),
            portrait,
            portrait_path,
            OverlayWidgetGeometry(700, 25, 600, 318),
        ),
        (
            "achievement_wide_no_card",
            _config(show_background=False, artwork_shape="wide"),
            "W",
            stale,
            wide,
            wide_path,
            OverlayWidgetGeometry(30, 410, 600, 290),
        ),
        (
            "achievement_unavailable_no_art",
            _config(show_artwork=False, show_latest_achievement_artwork=False),
            "S",
            with_unavailable_state(base),
            QImage(),
            portrait_path,
            OverlayWidgetGeometry(700, 410, 600, 290),
        ),
    )
    connect_case = (
        "achievement_connect_card",
        _config(artwork_shape="wide"),
        "E",
        None,
        QImage(),
        wide_path,
        OverlayWidgetGeometry(30, 790, 600, 290),
    )

    manifest = []
    sheet_cases = []
    try:
        # The retained identity is one per widget kind, so each case is built,
        # settled, grabbed and retired before the next one takes the slot.
        for name, config, direction, card, art, art_path, geometry in (
            *cases,
            connect_case,
        ):
            style = AchievementPulsePresentationStyle.project(
                config,
                _shadows(direction),
            )
            model = AchievementPulsePresentationModel(
                config,
                style,
                parent=owner,
            )
            presentation = RetainedAchievementPulsePresentation(
                host=host,
                model=model,
                geometry=geometry,
                fade_opacity=1.0,
            )
            presentation.activate()
            model.set_interaction_enabled(True)
            if card is not None:
                model.on_achievement_presentation(
                    _prepared(
                        card,
                        artwork=art,
                        artwork_path=art_path,
                        latest_artwork=latest,
                        latest_path=latest_path,
                    ),
                    animate=False,
                )
            scene.settle(
                minimum_ms=1200,
                until=lambda item=presentation.item: not unsettled_images(item),
            )
            image = foundry.crop_item(scene, scene.read(), presentation.item)
            sheet_cases.append((name, image))
            path = output_dir / f"{name}.png"
            busy_path = output_dir / f"{name}_busy.png"
            image.save(path)
            _busy(image, busy_path)
            manifest.append(
                {
                    "name": name,
                    "direction": direction,
                    "card": config.show_background,
                    "artwork_shape": config.artwork_shape,
                    "image_size": [image.width, image.height],
                    "path": str(path.resolve()),
                    "busy_background_path": str(busy_path.resolve()),
                }
            )
            presentation.retire()
            app.processEvents()
        foundry.write_review_sheet(sheet_cases, output_dir / "review_sheet.png")
    finally:
        scene.close()

    payload = {
        "graphics_api": backend.qt_graphics_api,
        "render_loop": "threaded",
        "device_pixel_ratio": scene.dpr,
        "cases": manifest,
    }
    manifest_path = output_dir / "manifest.json"
    manifest_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    payload["manifest"] = str(manifest_path.resolve())
    return payload


def _run_published(output_dir: Path) -> dict[str, object]:
    """``run`` in an owner scratch folder; its output is published to ``output_dir`` unchanged."""
    with evidence_media.evidence_workspace('qtquick_achievement_pulse_smoke', output_dir) as work:
        return run(work)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output-dir", type=artifact_paths.evidence_arg,
                        default=artifact_paths.default_evidence("widgets", "achievement_pulse_smoke"))
    args = parser.parse_args()
    print(json.dumps(_run_published(args.output_dir), indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
