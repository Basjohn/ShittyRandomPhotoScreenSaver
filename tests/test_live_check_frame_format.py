"""A swap-chain read-back is saved in its own channel order (OpenGL RGBA8, the Vulkan swap chain BGRA8)."""
import pytest


@pytest.mark.parametrize("name,pixel", [("RGBA8", bytes([255, 0, 0, 255])), ("BGRA8", bytes([0, 0, 255, 255]))])
def test_frame_image_reads_each_read_back_format_in_its_own_channel_order(qt_app, name, pixel):
    from PySide6.QtCore import QByteArray
    from PySide6.QtGui import QRhiTexture

    from tools.d1_run import RawFrame, frame_image

    frame = RawFrame(QByteArray(pixel * 4), getattr(QRhiTexture.Format, name), 2, 2, False)
    assert frame_image(frame).pixelColor(1, 1).name() == "#ff0000"
