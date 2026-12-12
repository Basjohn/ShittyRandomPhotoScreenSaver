"""How far Waveform's drawn ribbons can reach from the scene axis: the one owner of every term (a leaf: no imports
from the mode). The dynamics bound the packet with these terms, the spec's sliders take their maxima from here, and
Auto-Zoom's truck bound (``core.waveform_ribbon_view.truck_room``) holds the volume they make inside the authored
frame.

Counted: everything drawn as the ribbons, the sheets and their Free Strands. Not counted, because the frame is not
meant to hold them: the sparks (particles thrown clear of the sheets that fly out of any frame), and the floor, its
pool light and its reflection (the environment, an image on the floor plane that runs past every frame edge).
"""
import math

# The packet's soft bounds (``WaveformDynamics.snapshot``): a sheet's centre in height and depth about the axis, before
# the vertical offsets (bound * tanh(value / bound)), and a sheet's half width (likewise). The head wave, the swells,
# Ribbon Separation, the depth sway and the idle motion all act inside these.
SHEET_CENTRE_SOFT = 5.
SHEET_HALF_WIDTH_SOFT = 3.5
# The vertical offsets added after them: Vertical Lift (the spec's range), the floor lift (the largest of its three
# caps: the trough lift, with Floor Give, and Static Height; it only ever raises), and Tilt Shift's lead (each side).
LIFT_RANGE = (-.8, 2.)
TROUGH_LIFT_MAX, FLOOR_GIVE_LIFT_MAX, STATIC_HEIGHT_LIFT = 3., 1.5, 1.5
TILT_MAX = .6
# The drawn sheet (``rendering/gl_programs/ribbon.py``): Sheet Camber bows it across by up to the camber in half widths
# (``surfacePoint``, perpendicular to the width), and a Free Strand leaves it along a curl by up to Reach with a
# sideways sway of STRAND_SWAY of Reach along the side, which the curl may share (``strayPoint``; its peel and leave are
# at most 1, so a strand ends within (1 + STRAND_SWAY) Reach of the rim it grows from). The cloth path's weights are
# convex (a uniform B-spline), so the drawn path never passes its knots' bounds.
SHEET_CAMBER_RANGE = (0., 1.)
STRAND_REACH_RANGE = (0., 4.)
STRAND_SWAY = .25

FLOOR_LIFT_MAX = max(TROUGH_LIFT_MAX, FLOOR_GIVE_LIFT_MAX, STATIC_HEIGHT_LIFT)
BODY_REACH = (SHEET_CENTRE_SOFT + SHEET_HALF_WIDTH_SOFT * math.hypot(1., SHEET_CAMBER_RANGE[1])
              + STRAND_REACH_RANGE[1] * (1. + STRAND_SWAY))
# The content's volume about the scene axis: above, below and either side in depth (world units).
CONTENT_ABOVE = BODY_REACH + LIFT_RANGE[1] + FLOOR_LIFT_MAX + TILT_MAX
CONTENT_BELOW = BODY_REACH - LIFT_RANGE[0] + TILT_MAX
CONTENT_DEPTH = BODY_REACH
