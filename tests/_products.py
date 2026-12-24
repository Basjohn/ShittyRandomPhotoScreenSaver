"""The one place where a test chooses which product runs (``core.product``). Everything that asks then agrees: windows,
links, pauses, the helper, Settings, and whose profile a manager without a name opens."""
from __future__ import annotations

import pytest

from core import product as products
from core.product import DASHBOARD, SCREENSAVER, Product, product_named


def run_as(monkeypatch: pytest.MonkeyPatch, product: Product) -> None:
    monkeypatch.setattr(products, "_started_by", lambda program, main_file: product)


__all__ = ["DASHBOARD", "SCREENSAVER", "product_named", "run_as"]
