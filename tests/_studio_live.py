"""Pump a hidden Studio until its viewport has drawn its first frame."""
from __future__ import annotations

import time

#: Time, not a frame count: how many pumps the first frame needs depends on the graphics backend's start-up (400
#: pumps sufficed on Windows; Linux's driver warms Neon Lake's pipelines more slowly, 20 Dec).
LIVE_WITHIN_SECONDS = 60.0


def pump_until_live(controller, surface, seconds: float = LIVE_WITHIN_SECONDS) -> None:
    deadline = time.monotonic() + seconds
    while controller.bridge.viewportStatus == "preparing" and time.monotonic() < deadline:
        surface.pump()
