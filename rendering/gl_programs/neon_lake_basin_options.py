"""Neon Basin's canonical surface/body choices. Retired values migrate at input only."""
from types import MappingProxyType

# The most analysis bands Neon Lake's renderer reads (the size of the basin shader's ``uBars``): the one maximum
# its Analysis Bands control admits, the renderer clamps to and the shader array holds.
NEON_LAKE_MAX_BANDS = 64

BASIN_SURFACE_STYLES = MappingProxyType({
    "Vertices": 2, "Glass": 4, "Glass + Vertices": 6,
})
BASIN_BODY_MODES = MappingProxyType({"Sun": 0, "Moon": 1})
#: How the Moon shows its phase: the whole disc with its shaded sliver, or the light alone.
BASIN_MOON_STYLES = MappingProxyType({"Disc": 0, "Crescent": 1, "Eclipse": 2})
# Where Terrain Reaction's Growth may rise (the shader's uGrowthRegion): 0 is the neutral, no weighting at all.
BASIN_GROWTH_REGIONS = MappingProxyType({"Everywhere": 0, "Far Land": 1, "By Elevation": 2})
# Vertex Trace's start: the order its fronts take the land's points in (``neon_vertex_trace``).
BASIN_TRACE_STARTS = MappingProxyType(
    {"Random": 0, "Left To Right": 1, "Back To Front": 2, "Front To Back": 3, "Center Out": 4})
