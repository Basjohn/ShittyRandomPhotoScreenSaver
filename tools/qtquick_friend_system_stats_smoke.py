"""Render deterministic Friend Pulse and System Stats retained-Quick cards.

The smoke uses the production scene, ordinary host, models, QML, theme
projection, and uniform-resize path.  Its inert services perform no source,
credential, cache, network, timer, or system-sampler work.
"""

from __future__ import annotations

import argparse
from dataclasses import replace
import json
from pathlib import Path
import sys
from types import SimpleNamespace
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from rendering.quick.bootstrap import (  # noqa: E402
    configure_quick_environment,
    configure_quick_graphics,
)
from tools.tool_backend import start_tool_backend


configure_quick_environment()
configure_quick_graphics(reason="qtquick-friend-system-stats-smoke")

from PySide6.QtCore import (  # noqa: E402
    QEventLoop,
    Qt,
    QTimer,
    qInstallMessageHandler,
)
from PySide6.QtGui import (  # noqa: E402
    QColor,
    QFont,
    QGuiApplication,
    QImage,
    QLinearGradient,
    QPainter,
)
from PySide6.QtQuick import QQuickItem  # noqa: E402

from core.settings.default_contract import require_canonical_default  # noqa: E402
from core.steam.friend_pulse import (  # noqa: E402
    FriendPulseEntry,
    FriendPulseSnapshot,
    project_friend_pulse,
)
from core.steam.models import SteamResultStatus  # noqa: E402
from core.system_stats.source import CpuRamSample  # noqa: E402
from PIL.ImageQt import toqimage  # noqa: E402
from tools.onboarding_preview_foundry import crop_item  # noqa: E402
from tools.surface_material_capture import NativeHiddenScene  # noqa: E402
from rendering.quick.widgets.friend_pulse import (  # noqa: E402
    FriendPulsePresentationConfig,
    FriendPulsePresentationModel,
    FriendPulsePresentationStyle,
    RetainedFriendPulsePresentation,
)
from rendering.quick.widgets.host import (  # noqa: E402
    OverlayWidgetGeometry,
)
from rendering.quick.widgets.system_stats import (  # noqa: E402
    RetainedSystemStatsPresentation,
    SystemStatsPresentationConfig,
    SystemStatsPresentationModel,
    SystemStatsPresentationStyle,
)
import sys as _sys  # noqa: E402
from pathlib import Path as _Path  # noqa: E402
if str(_Path(__file__).resolve().parents[1]) not in _sys.path:
    _sys.path.insert(0, str(_Path(__file__).resolve().parents[1]))
from tools import artifact_paths  # noqa: E402
from tools import evidence_media  # noqa: E402


class _InertService:
    """Activation-compatible service with deliberately zero source ownership."""

    def configure(self, _config: Any) -> None:
        return None

    def set_thread_manager(self, _manager: Any) -> None:
        return None

    def attach_consumer(self, consumer: Any) -> None:
        self.consumer = consumer

    def detach_consumer(self, consumer: Any) -> None:
        if getattr(self, "consumer", None) is consumer:
            self.consumer = None

    def start(self) -> bool:
        return True

    def stop(self) -> None:
        return None

    def refresh(self) -> bool:
        return False

    def update_visible_range(self, _first_index: int, _last_index: int) -> bool:
        return True


def _settle(milliseconds: int) -> None:
    loop = QEventLoop()
    QTimer.singleShot(milliseconds, loop.quit)
    loop.exec()


def _find_visual_item(root: QQuickItem, object_name: str) -> QQuickItem | None:
    pending = [root]
    while pending:
        item = pending.pop()
        if item.objectName() == object_name:
            return item
        pending.extend(item.childItems())
    return None


def _save_on_busy_background(image: QImage, path: Path) -> None:
    canvas = QImage(image.size(), QImage.Format.Format_ARGB32_Premultiplied)
    painter = QPainter(canvas)
    try:
        tile = max(16, image.width() // 12)
        colors = (QColor(14, 48, 72), QColor(91, 42, 58))
        for y in range(0, image.height(), tile):
            for x in range(0, image.width(), tile):
                painter.fillRect(
                    x,
                    y,
                    tile,
                    tile,
                    colors[(x // tile + y // tile) % 2],
                )
        painter.drawImage(0, 0, image)
    finally:
        painter.end()
    if not canvas.save(str(path), "PNG"):
        raise RuntimeError(f"could not save {path}")


def _avatar(path: Path, start: QColor, end: QColor, initial: str) -> None:
    image = QImage(96, 96, QImage.Format.Format_ARGB32_Premultiplied)
    gradient = QLinearGradient(0.0, 0.0, 96.0, 96.0)
    gradient.setColorAt(0.0, start)
    gradient.setColorAt(1.0, end)
    painter = QPainter(image)
    try:
        painter.fillRect(image.rect(), gradient)
        painter.setPen(QColor(255, 255, 255, 235))
        font = QFont("Arial", 34)
        font.setBold(True)
        painter.setFont(font)
        painter.drawText(image.rect(), Qt.AlignmentFlag.AlignCenter, initial)
    finally:
        painter.end()
    if not image.save(str(path), "PNG"):
        raise RuntimeError(f"could not save {path}")


def _capture_case(
    scene: NativeHiddenScene,
    *,
    name: str,
    presentation: Any,
    output_dir: Path,
) -> dict[str, object]:
    image = toqimage(crop_item(scene, scene.read(), presentation.item))
    image_path = output_dir / f"{name}.png"
    busy_path = output_dir / f"{name}_busy.png"
    if not image.save(str(image_path), "PNG"):
        raise RuntimeError(f"could not save {image_path}")
    _save_on_busy_background(image, busy_path)
    return {
        "name": name,
        "size": [image.width(), image.height()],
        "path": str(image_path.resolve()),
        "busy_background_path": str(busy_path.resolve()),
    }


def run(output_dir: Path) -> dict[str, object]:
    _app = QGuiApplication.instance() or QGuiApplication(sys.argv[:1])
    backend = start_tool_backend()
    output_dir.mkdir(parents=True, exist_ok=False)
    avatar_paths = (output_dir / "avatar_ada.png", output_dir / "avatar_lee.png")
    _avatar(avatar_paths[0], QColor("#5bd6ff"), QColor("#3152a4"), "A")
    _avatar(avatar_paths[1], QColor("#c995ff"), QColor("#6c3ca5"), "L")

    messages: list[str] = []

    def record_qt_message(_kind: Any, _context: Any, message: str) -> None:
        rendered = str(message)
        messages.append(rendered)
        print(f"Qt: {rendered}", file=sys.stderr, flush=True)

    # Let the core announce its device before monitoring the scene for Qt messages.
    from rendering.quick.visualizer.native_capture import reserve_hidden_host

    size = (1240, 460)
    reserve_hidden_host(*size)
    prior_handler = qInstallMessageHandler(record_qt_message)
    scene = NativeHiddenScene(*size)
    owner, host = scene.owner, scene.host

    shadows = dict(require_canonical_default("widgets.shadows"))
    friend_config = FriendPulsePresentationConfig.from_widgets_mapping({})
    friend_model = FriendPulsePresentationModel(
        friend_config,
        FriendPulsePresentationStyle.project(friend_config, shadows),
        runtime_generation=501,
        parent=owner,
    )
    friend_model.set_runtime_service(_InertService())
    friend = RetainedFriendPulsePresentation(
        host=host,
        model=friend_model,
        geometry=OverlayWidgetGeometry(
            28,
            28,
            friend_config.authored_width,
            friend_config.authored_height,
        ),
    )
    friend.activate(object())
    friend_snapshot = FriendPulseSnapshot(
        status=SteamResultStatus.SUCCESS,
        authoritative=True,
        playing_count=4,
        online_count=7,
        entries=(
            FriendPulseEntry(
                "ada",
                "Ada Lovelace",
                70,
                "Half-Life",
                persona_state=1,
            ),
            FriendPulseEntry("lee", "Lee", 1245620, "ELDEN RING", persona_state=3),
            FriendPulseEntry("sam", "Sam", 220, "Half-Life 2", persona_state=2),
            FriendPulseEntry("zoe", "Zoë", 753640, "Outer Wilds", persona_state=1),
            FriendPulseEntry(
                "grace",
                "Grace Hopper",
                persona_state=1,
            ),
            FriendPulseEntry(
                "dennis",
                "Dennis Ritchie",
                persona_state=3,
            ),
            FriendPulseEntry(
                "linus",
                "Linus Torvalds",
                persona_state=2,
            ),
            FriendPulseEntry(
                "margaret",
                "Margaret Hamilton",
                persona_state=0,
            ),
            FriendPulseEntry("ken", "Ken Thompson", persona_state=0),
            FriendPulseEntry("barbara", "Barbara Liskov", persona_state=0),
            FriendPulseEntry("edsger", "Edsger Dijkstra", persona_state=0),
            FriendPulseEntry("radia", "Radia Perlman", persona_state=0),
        ),
    )
    rich = project_friend_pulse(
        friend_snapshot,
        privacy_mode="Rich",
        capacity=friend_config.capacity,
        avatar_sources={
            "ada": avatar_paths[0].resolve().as_uri(),
            "lee": avatar_paths[1].resolve().as_uri(),
        },
        friend_action_identities={
            entry.identity_fingerprint for entry in friend_snapshot.entries
        },
    )
    friend_model.on_friend_pulse_runtime_snapshot(friend_snapshot, rich)
    changed_snapshot = replace(
        friend_snapshot,
        entries=(
            replace(
                friend_snapshot.entries[0],
                game_appid=20,
                game_name="Team Fortress 2",
                changed=True,
            ),
            *friend_snapshot.entries[1:],
        ),
    )
    changed_rich = project_friend_pulse(
        changed_snapshot,
        privacy_mode="Rich",
        capacity=friend_config.capacity,
        avatar_sources={
            "ada": avatar_paths[0].resolve().as_uri(),
            "lee": avatar_paths[1].resolve().as_uri(),
        },
        friend_action_identities={
            entry.identity_fingerprint for entry in changed_snapshot.entries
        },
    )

    roster_config = FriendPulsePresentationConfig.from_widgets_mapping(
        {"friend_pulse": {"visible_row_capacity": 12}}
    )
    roster_projection = project_friend_pulse(
        friend_snapshot,
        privacy_mode="Rich",
        capacity=12,
        avatar_sources={
            "ada": avatar_paths[0].resolve().as_uri(),
            "lee": avatar_paths[1].resolve().as_uri(),
        },
        friend_action_identities={
            entry.identity_fingerprint for entry in friend_snapshot.entries
        },
    )

    stats_config = SystemStatsPresentationConfig.from_widgets_mapping({})
    stats_model = SystemStatsPresentationModel(
        stats_config,
        SystemStatsPresentationStyle.project(stats_config, shadows),
        runtime_generation=501,
        parent=owner,
    )
    stats_model.set_runtime_service(_InertService())
    stats = RetainedSystemStatsPresentation(
        host=host,
        model=stats_model,
        geometry=OverlayWidgetGeometry(650, 28, 520, 270),
    )
    stats.activate(object())
    stats_model.on_system_stats_runtime_snapshot(
        SimpleNamespace(
            revision=1,
            sample=CpuRamSample(
                "ok",
                37.6,
                "ok",
                round(10.7 * 1024**3),
                round(31.9 * 1024**3),
            ),
        )
    )

    cases: list[dict[str, object]] = []
    observed_event_glow_level = 0.0
    try:
        scene.render()
        _settle(120)
        friend_model.on_friend_pulse_runtime_snapshot(changed_snapshot, changed_rich)
        _settle(1900)
        event_tile = _find_visual_item(friend.item, "friendPulseGridTile_0")
        if event_tile is None:
            raise RuntimeError("changed Friend Pulse tile was not retained")
        observed_event_glow_level = float(event_tile.property("eventGlowLevel"))
        if observed_event_glow_level <= 0.75:
            raise RuntimeError("changed Friend Pulse tile did not begin its event glow")
        cases.append(
            _capture_case(
                scene,
                name="friend_pulse_rich",
                presentation=friend,
                output_dir=output_dir,
            )
        )
        friend.item.setProperty("menuRowIndex", 0)
        friend.item.setProperty("menuFriendActionAvailable", True)
        friend.item.setProperty("menuGameActionAvailable", True)
        friend.item.setProperty("actionPopupX", 360.0)
        friend.item.setProperty("actionPopupY", 88.0)
        friend.item.setProperty("activeActionIdentity", "friend-row-0")
        _settle(80)
        cases.append(
            _capture_case(
                scene,
                name="friend_pulse_action_menu",
                presentation=friend,
                output_dir=output_dir,
            )
        )
        friend.item.setProperty("activeActionIdentity", "")
        cases.append(
            _capture_case(
                scene,
                name="system_stats_ready",
                presentation=stats,
                output_dir=output_dir,
            )
        )

        friend_model.on_friend_pulse_runtime_snapshot(
            friend_snapshot,
            project_friend_pulse(
                friend_snapshot,
                privacy_mode="Strict",
                capacity=3,
            ),
        )
        _settle(80)
        cases.append(
            _capture_case(
                scene,
                name="friend_pulse_strict",
                presentation=friend,
                output_dir=output_dir,
            )
        )

        friend_model.on_friend_pulse_runtime_snapshot(friend_snapshot, rich)
        friend.set_geometry(
            OverlayWidgetGeometry(
                28,
                28,
                friend_config.authored_width * 0.4,
                friend_config.authored_height * 0.4,
            )
        )
        stats.set_geometry(OverlayWidgetGeometry(650, 28, 208, 108))
        _settle(120)
        cases.append(
            _capture_case(
                scene,
                name="friend_pulse_floor_40pct",
                presentation=friend,
                output_dir=output_dir,
            )
        )
        cases.append(
            _capture_case(
                scene,
                name="system_stats_floor_40pct",
                presentation=stats,
                output_dir=output_dir,
            )
        )

        friend.retire()
        roster_model = FriendPulsePresentationModel(
            roster_config,
            FriendPulsePresentationStyle.project(roster_config, shadows),
            runtime_generation=501,
            parent=owner,
        )
        roster_model.set_runtime_service(_InertService())
        roster_friend = RetainedFriendPulsePresentation(
            host=host,
            model=roster_model,
            geometry=OverlayWidgetGeometry(
                28,
                28,
                roster_config.authored_width,
                roster_config.authored_height,
            ),
        )
        roster_friend.activate(object())
        roster_model.on_friend_pulse_runtime_snapshot(
            friend_snapshot,
            roster_projection,
        )
        _settle(120)
        cases.append(
            _capture_case(
                scene,
                name="friend_pulse_twelve_grid",
                presentation=roster_friend,
                output_dir=output_dir,
            )
        )
        roster_friend.retire()

        rows_config = FriendPulsePresentationConfig.from_widgets_mapping(
            {"friend_pulse": {"view_mode": "rows"}}
        )
        rows_model = FriendPulsePresentationModel(
            rows_config,
            FriendPulsePresentationStyle.project(rows_config, shadows),
            runtime_generation=501,
            parent=owner,
        )
        rows_model.set_runtime_service(_InertService())
        rows_friend = RetainedFriendPulsePresentation(
            host=host,
            model=rows_model,
            geometry=OverlayWidgetGeometry(
                28,
                28,
                rows_config.authored_width,
                rows_config.authored_height,
            ),
        )
        rows_friend.activate(object())
        rows_model.on_friend_pulse_runtime_snapshot(friend_snapshot, rich)
        _settle(120)
        cases.append(
            _capture_case(
                scene,
                name="friend_pulse_activity_rows",
                presentation=rows_friend,
                output_dir=output_dir,
            )
        )
    finally:
        scene.close()
        qInstallMessageHandler(prior_handler)

    payload = {
        "graphics_api": backend.qt_graphics_api,
        "render_loop": "threaded",
        "device_pixel_ratio": scene.dpr,
        "friend_event_glow_level": observed_event_glow_level,
        "cases": cases,
        "qml_messages": messages,
    }
    manifest_path = output_dir / "manifest.json"
    manifest_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    payload["manifest"] = str(manifest_path.resolve())
    if messages:
        raise RuntimeError(f"Qt emitted messages; inspect {manifest_path}")
    return payload



def _run_published(output_dir: Path) -> dict[str, object]:
    """``run`` in an owner scratch folder; its output is published to ``output_dir`` unchanged."""
    with evidence_media.evidence_workspace('qtquick_friend_system_stats_smoke', output_dir) as work:
        return run(work)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output-dir", type=artifact_paths.evidence_arg,
                        default=artifact_paths.default_evidence("widgets", "friend_system_stats_smoke"))
    args = parser.parse_args()
    print(json.dumps(_run_published(args.output_dir), indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
