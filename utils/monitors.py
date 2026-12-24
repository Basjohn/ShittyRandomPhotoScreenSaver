"""How many screens are connected."""
from PySide6.QtGui import QGuiApplication
from core.logging.logger import get_logger

logger = get_logger(__name__)


def get_screen_count() -> int:
    """
    Get the number of connected screens.
    
    Returns:
        Number of screens
    """
    count = len(QGuiApplication.screens())
    logger.debug(f"Screen count: {count}")
    return count
