"""Put a framed mode's scene somewhere for a test, through the one way every setting reaches the picture's state."""
from __future__ import annotations

from typing import Any


def put_scene(host: Any, mode_id: str, values: dict[str, float]) -> dict[str, float]:
    from widgets.spotify_visualizer.config_applier import apply_presentation_vis_mode_kwargs
    from widgets.spotify_visualizer.view_orbit import view_pose_values

    apply_presentation_vis_mode_kwargs(host, dict(values))
    return view_pose_values(host, mode_id)
