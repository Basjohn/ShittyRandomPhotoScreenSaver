"""The ribbon's numbers: how many knots and pieces it has, and how large a knot's values may be."""
MAX_PATH_SAMPLES = 256
MAX_SUBDIVISIONS = 8
MAX_STRIP_STATIONS = (MAX_PATH_SAMPLES - 1)*MAX_SUBDIVISIONS + 1
CUSP_COSINE = -1 + 1e-6  # two chords nearer to a reversal than this end the strip
MAX_WORLD_MAGNITUDE = 1e6
MAX_TWIST_MAGNITUDE = 1e6
MAX_COORDINATE_MAGNITUDE = 1e12
# How many flat pieces stand for the curve, across the sheet and from knot to knot (a quarter of a unit). A piece lies off
# the curve by its length squared over eight times the curve's radius. A curled sheet of cloth rolls over tightly: with 24
# across its outline on a pale floor went in bumps of 2 to 4 pixels at 4K; along it, a crest half a unit round is 1.2 pixels
# off with two stations and half a pixel with three. A bowed sheet of light bends far less across: 16 lie within a third of a
# pixel where 8 were nearly four off, and four stations are enough along it: as many pieces as the eight by eight of before.
CLOTH_STRIPS, CLOTH_STATIONS = 48, 3
BOW_STRIPS, BOW_STATIONS = 16, 4
