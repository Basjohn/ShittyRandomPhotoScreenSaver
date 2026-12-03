"""GUI-thread snapshot of the physical pixels wallpaper admission requires."""
from core.logging.logger import get_logger


def wallpaper_required_size():
    """Largest connected width and height in device pixels; query on the GUI thread."""
    try:
        from PySide6.QtGui import QGuiApplication
        sizes = []
        for screen in QGuiApplication.screens():
            geometry, dpr = screen.geometry(), float(screen.devicePixelRatio() or 1.0)
            sizes.append((round(geometry.width() * dpr), round(geometry.height() * dpr)))
        if sizes:
            return max(w for w, _ in sizes), max(h for _, h in sizes)
    except Exception as exc:
        get_logger(__name__).debug("[RSS_COORD] Screen size query failed: %s", exc)
    return None
