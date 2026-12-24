"""The compacted population's three compute texts by one call, for the native core's compute check."""
from __future__ import annotations

from rendering.quick.scene3d.population import (POPULATION_SCAN_SOURCE, population_count_source,
                                                population_scatter_source)


def population_programs(key: str, hooks: str) -> tuple[tuple[str, str], ...]:
    """(key, compute source) of the three programs a population with these hooks uses."""
    return ((f"{key}_count", population_count_source(hooks)),
            ("population_scan", POPULATION_SCAN_SOURCE),
            (f"{key}_scatter", population_scatter_source(hooks)))
