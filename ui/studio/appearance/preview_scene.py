"""The photographs a preview stands on: the two shipped Guided Setup scenes, one dark and one bright."""
from __future__ import annotations

from PySide6.QtCore import QRect, Qt
from PySide6.QtGui import QImage

_FILES = {"dark": "transition_destination.png", "bright": "transition_source.png"}


def backdrop_path(backdrop: str) -> str:
    """The Qt resource path of a backdrop's picture (an ``Image`` source is ``"qrc" + `` it)."""
    from ui.resources.onboarding_assets import onboarding_resource_path

    return onboarding_resource_path(_FILES[backdrop])


def backdrop_image(backdrop: str, width: int, height: int) -> QImage:
    """The picture filling ``width`` x ``height`` pixels, cropped to that shape."""
    picture = QImage(backdrop_path(backdrop))
    if picture.isNull():
        raise RuntimeError(f"the {backdrop} preview backdrop did not load")
    filled = picture.scaled(width, height, Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                            Qt.TransformationMode.SmoothTransformation)
    crop = QRect((filled.width() - width) // 2, (filled.height() - height) // 2, width, height)
    return filled.copy(crop).convertToFormat(QImage.Format.Format_RGBA8888)


__all__ = ["backdrop_image", "backdrop_path"]
