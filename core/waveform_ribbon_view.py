"""Waveform's physical camera view and the part of the scene axis it shows. Pure: no Qt/GL/clock.

The renderer draws with ``physical_view``; the logical capture sizes the travelling pulse from ``visible_span`` of that
very frustum (``core.waveform_ribbon_dynamics.VIEW_MARGIN``), built from the same numbers the renderer reads from the
card it draws (``card_span`` of the controller's ``framed_view``). The aperture is the CUSTOM edge-resize sensor scale
(``presentation_geometry.framed_aperture_scale``): a larger card reveals more world, so a 1282x1005 card shows about
x in [-16, 16] where the canonical 420x280 card shows about [-5, 5].
"""
from __future__ import annotations
from collections.abc import Mapping
import functools
import math
import numpy as np
from core.settings import framed_camera as fc
from core.settings.waveform_ribbon_camera import (NEAR, FAR, YAW_SPAN, RAISE_KEY, RAISE_RANGE, SHIFT_KEY, SHIFT_RANGE,
                                                  SHIFT_EYE_FLOOR, SHIFT_MOST, DEPTH_KEY, DEPTH_RANGE, DEPTH_NEAREST)
from core.waveform_ribbon_scene import SPEC
from core.waveform_ribbon_reach import CONTENT_ABOVE, CONTENT_BELOW, CONTENT_DEPTH

PAN_KEY = SPEC.key('scene_pan_y')
#: The wet floor's mirror plane: the floor's planar reflection mirrors the scene across y = MIRROR_PLANE_Y. The
#: floor's own shader draws its plane at y = 0 (``rendering.gl_programs.waveform_ribbon``): the two move together.
MIRROR_PLANE_Y = 0.
#: The published packet's origin y and z (``WaveformDynamics``): the scene's rest axis, the line along world x
#: through the camera pivot.
PACKET_REST = (float(SPEC.pivot[1]), float(SPEC.pivot[2]))
#: The axial projection's reference line, world y and z: the rest axis's foot on the mirror plane. The mirror leaves it
#: where it is, so a ribbon and its reflection take one reference depth and meet at the floor; its depth differs from
#: the axis's own by under 1 % at the authored distance. ``AXIAL_REST_PACKET``: the same line in a packet-rebased frame.
AXIAL_REST = (MIRROR_PLANE_Y, PACKET_REST[1])
AXIAL_REST_PACKET = (AXIAL_REST[0] - PACKET_REST[0], AXIAL_REST[1] - PACKET_REST[1])
#: The depth ratios the axial projection admits (a point's depth over its axis point's). The scene's cross-sections
#: stay near 1 (about 1 +- 0.05 at the authored distance); the bound only keeps a point finite whose axis point is at
#: the eye's plane.
AXIAL_RATIO = (.5, 2.)
#: The axial projection holds while the ribbons run across the picture, and has eased into the true perspective before
#: they run into it (there is no sideways parallax to take out there, and a shadow moved along them to stay under the
#: drawn ribbon would run off). By the share of the camera's sideways direction lying along them, |cos turn|: all of it
#: to 35 degrees and a little past, none from 65.
AXIAL_ACROSS = (.42, .81)
#: The widest card a turned view is drawn on as authored (width over height); see ``wide_card_pose``.
WIDE_ASPECT = 16./9.


def axial_w_row(matrix, rest=AXIAL_REST):
    """The clip w the axial projection divides a point's x by, as a row over (x, y, z, 1): the reference line's w at
    the point's own x. A frustum's side planes under the axial projection are this row +- the x row (still planes),
    so culling follows the drawn frame exactly."""
    row = np.asarray(matrix, float)[3]
    return np.array((row[0], 0., 0., row[1] * rest[0] + row[2] * rest[1] + row[3]))


def axial_share(matrix):
    """How much of the axial projection a clip matrix's camera draws with (``AXIAL_ACROSS``), 0 to 1."""
    row = np.asarray(matrix, float)[0, :3]
    across = abs(float(row[0]))/max(float(np.linalg.norm(row)), 1e-12)
    part = min(max((across-AXIAL_ACROSS[0])/(AXIAL_ACROSS[1]-AXIAL_ACROSS[0]), 0.), 1.)
    return part*part*(3.-2.*part)


def axial_clip(matrix, points, rest=AXIAL_REST):
    """Clip positions of ribbon-attached world ``points`` (N x 3+) under the axial projection (operator, 18 Dec: "the
    side edges looked warped ... on both sides"). Each point's screen x is taken at the depth of the scene's rest axis
    beside it (the rest line at the point's own x), so a cross-section's depth (twist, depth weave, the bundle's
    separation) never turns into sideways parallax toward the frame's sides, where the 7.7:1 card looks 18.6 degrees
    off axis and the true perspective leaned and cusped the ripples. Height and depth stay the true perspective's; a
    point on the reference line (``AXIAL_REST``) projects as it always did. The shaders' ``axialClip``
    (``rendering.gl_programs.ribbon.axial_clip_glsl``) is this arithmetic. ``rest``: the reference line's y and z in
    the points' frame (world: ``AXIAL_REST``; a packet-rebased one: ``AXIAL_REST_PACKET``). The logical bounds
    (``visible_span``, ``truck_room``) stay on the true perspective: they feed the dynamics, which this never moves."""
    matrix = np.asarray(matrix, float)
    points = np.atleast_2d(np.asarray(points, float))[:, :3]
    ones = np.ones(len(points))
    clip = np.c_[points, ones] @ matrix.T
    rest = np.c_[points[:, 0], ones] @ axial_w_row(matrix, rest)[[0, 3]]
    admitted = (rest > 0.) & (clip[:, 3] > 0.)
    ratio = np.clip(clip[:, 3] / np.where(admitted, rest, 1.), *AXIAL_RATIO)
    share = axial_share(matrix)
    clip[:, 0] *= np.where(admitted, 1.-share+ratio*share, 1.)
    return clip


# All the way round (operator, 21 Dec). Up to FRONT_YAW either side of the front, the whole orbit there was, nothing below
# changes anything; the back is the front mirrored. In between the camera comes to look along the ribbons.
FRONT_YAW = YAW_SPAN
#: How square to the ribbons the camera still looks (1 square, 0 straight along them) where their ends begin to close
#: in, and where they have closed in all the way. Above the first: every view up to FRONT_YAW, and one looking down.
END_ON = (.78, .15)
#: Straight along the ribbons, how far from the middle they begin to fade and are gone, in shares of the camera's own
#: distance along them (the near end stops short of the camera, the far one before it is a cut tube); no nearer than
#: END_LEAST units. And the share of their light left: every fold lies on one line then, and all of it added to white.
END_FADE, END_LEAST, END_LIGHT = (.06,.32), 12., .1
#: Where Follow Pulse's slide along the ribbons has eased away: along them it only comes closer, and has no bound.
TRUCK_YAW = math.radians(65.)


def _eased(low, high, value):
    share = min(max((value-low)/(high-low),0.),1.)
    return share*share*(3.-2.*share)


def folded_yaw(yaw):
    """How far from square to the ribbons a camera at ``yaw`` about them stands, the back as the front: 0 to 90 degrees."""
    turned = abs(math.remainder(yaw,math.tau))
    return min(turned,math.pi-turned)


#: How far a unit of depth may shift a ribbon sideways in the picture, in units along it, before the ribbon's swing in
#: depth narrows there (``depth_drawn``).
DEPTH_LEAN = .28


def depth_drawn(matrix, x):
    """The share of a ribbon's swing in depth drawn at each world ``x``, 1 for an unturned camera. A ribbon swings as far
    in depth as in height. Seen from a turned camera that depth becomes a shift along the ribbon, more so toward the far
    side: past one unit a unit every crest folds over itself, so the waves stood as a row of pinched arches (operator,
    22 Dec). The shift a unit of depth makes never passes ``DEPTH_LEAN`` with this. The heights, and so all the music
    moves, stay as they are. Along the ribbons (``END_ON``) the whole swing is back: there the depth is their shape."""
    matrix = np.asarray(matrix,float)
    across,_,deep = matrix[0,:3]
    if not deep:
        return 1.
    turned = _eased(END_ON[1],END_ON[0],abs(across)/math.hypot(across,deep))
    if not turned:
        return 1.
    y,z = AXIAL_REST
    w = np.maximum(matrix[3,0]*x+matrix[3,1]*y+matrix[3,2]*z+matrix[3,3],NEAR)
    # How far a step along the ribbon moves the picture's x there, for the depth ``w`` a step in depth moves it by ``deep``.
    along = np.abs(across-(across*x+matrix[0,1]*y+deep*z+matrix[0,3])*matrix[3,0]/w)
    lean = abs(deep)/np.maximum(along,1e-3*abs(deep))
    return 1.-turned*(1.-1./np.sqrt(1.+(lean/DEPTH_LEAN)**2))


def ribbon_ends(back, eye):
    """(where the ribbons begin to fade, where they are gone, both in world x to either side of the middle; the share of
    their light left) for a camera looking along -``back`` from ``eye``. Out of reach, and all of it, from the front."""
    along = 1.-_eased(END_ON[1],END_ON[0],math.sqrt(max(1.-float(back[0])**2,0.)))
    if along <= 0.:
        return 1e6,2e6,1.
    away = max(abs(float(eye[0])-SPEC.pivot[0]),END_LEAST)
    return away*END_FADE[0]/along,away*END_FADE[1]/along,1.-along*(1.-END_LIGHT)


def mist_away(back):
    """The level direction (x, z) the mist thickens toward: behind the ribbons from the front as it always was, and from
    the back behind them again. It turns the half circle while the camera passes their end."""
    yaw = math.atan2(float(back[0]),float(back[2]))
    share = min(max((abs(yaw)-FRONT_YAW)/(math.pi-2.*FRONT_YAW),0.),1.)
    turned = math.copysign(share*math.pi,yaw)
    return -math.sin(turned),-math.cos(turned)


def axis_window(line, scale=1.):
    """World x interval (low, high) of the scene axis inside the frame zoomed to ``scale`` (1 the authored frame;
    Auto-Zoom's zoom scales the lens tangents, so the frame's side and top/bottom planes become scale*w +- clip = 0),
    or None when that frame shows none of it. ``line`` is the camera's clip rows on the axis: four (slope, offset)
    pairs, clip_r(x) = slope*x + offset (``axis_line``). The axis leaves a turned and tilted frame through
    whichever plane it meets first, a side or the top/bottom, as the renderer clips it."""
    w = line[3]
    low,high = -math.inf,math.inf
    for (slope,offset),s in ((line[0],scale),(line[1],scale),(line[2],1.)):
        for sign in (-1.,1.):
            k,c = s*w[0]+sign*slope,s*w[1]+sign*offset
            if abs(k) < 1e-12:
                if c < 0.:
                    return None
                continue
            if k > 0.:
                low = max(low,-c/k)
            else:
                high = min(high,-c/k)
    return (low,high) if math.isfinite(low) and math.isfinite(high) and low < high else None


def axis_reach(line, x):
    """The zoom (``axis_window`` scale) at which the untrucked frame's edge reaches world x on the scene axis."""
    w = line[3][0]*x+line[3][1]
    return max(abs(line[0][0]*x+line[0][1]),abs(line[1][0]*x+line[1][1]))/w


def span_line(low, high):
    """``axis_line`` of an unturned frame showing exactly (low, high) of the axis: a view span without a camera."""
    half,middle = .5*(high-low),.5*(low+high)
    return ((1./half,-middle/half),(0.,0.),(0.,0.),(0.,1.))


def axis_line(mvp):
    """The clip rows of ``mvp`` (4x4, rows) on the scene axis, the rest line through the camera pivot: four (slope,
    offset) pairs, clip_r(x) = slope*x + offset (``axis_window``)."""
    _,y,z = SPEC.pivot
    return tuple((float(row[0]),float(row[1]*y+row[2]*z+row[3])) for row in mvp)


def content_volume():
    """The ribbons' volume about the scene axis, ((low, high) world y, (low, high) world z), all x: how far they reach
    above, below and either side in depth (``core.waveform_ribbon_reach``, the one owner of those terms)."""
    _,y0,z0 = SPEC.pivot
    return (y0-CONTENT_BELOW,y0+CONTENT_ABOVE),(z0-CONTENT_DEPTH,z0+CONTENT_DEPTH)


def content_corners(zoom, mvp):
    """The corners of the content's volume (``content_volume``) inside the frame zoomed to ``zoom``: a convex solid
    cut by the frame's four side and top/bottom planes, so its corners are where the volume's four edge lines cross
    those planes and where the frame's four edge rays cross the volume's faces. The eye is never inside the volume
    (``truck_room`` holds that), so it is never a corner. The near and far planes are left out, and leaving a
    bounding plane out only enlarges the solid, so the bound stays safe (it never admits a truck the whole solid
    would refuse). The near plane never cuts the volume: the grounded orbit keeps the eye at least 37 world units in
    front of it. The far plane cuts it only at the widest frames (yaw at FRONT_YAW, the widest lens, a wide card, the
    eye flown out: corners to 1.0014 of the far depth), where the edge rays run nearly along the axis; there the bound
    is a little tighter than the drawn frame needs. Further round an edge ray may run along the axis and the corners
    away with it, so the dynamics hold their view at FRONT_YAW (``heard_view``) and the truck eases away."""
    r0,r1,_,r3 = mvp
    planes = [tuple(zoom*r3[i]+sign*row[i] for i in range(4)) for row in (r0,r1) for sign in (-1.,1.)]
    (y_low,y_high),(z_low,z_high) = content_volume()
    corners = []
    for y in (y_low,y_high):
        for z in (z_low,z_high):
            low,high = -math.inf,math.inf
            for p in planes:
                k,c = p[0],p[1]*y+p[2]*z+p[3]
                if abs(k) < 1e-12:
                    if c < 0.:
                        low,high = 1.,0.
                    continue
                if k > 0.:
                    low = max(low,-c/k)
                else:
                    high = min(high,-c/k)
            if math.isfinite(low) and math.isfinite(high) and low <= high:
                corners += [(low,y,z),(high,y,z)]
    eye = camera_eye(mvp)
    faces = ((1,y_low,(2,z_low,z_high)),(1,y_high,(2,z_low,z_high)),(2,z_low,(1,y_low,y_high)),
             (2,z_high,(1,y_low,y_high)))
    for a in planes[:2]:
        for b in planes[2:]:
            ray = (a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0])   # the frame's edge through the eye
            if r3[0]*ray[0]+r3[1]*ray[1]+r3[2]*ray[2] < 0.:
                ray = (-ray[0],-ray[1],-ray[2])
            for axis,face,(other,low,high) in faces:
                if abs(ray[axis]) < 1e-12:
                    continue
                t = (face-eye[axis])/ray[axis]
                point = (eye[0]+t*ray[0],eye[1]+t*ray[1],eye[2]+t*ray[2])
                slack = 1e-9*(high-low)
                if t > 0. and low-slack <= point[other] <= high+slack:
                    corners.append(point)
    return corners


@functools.lru_cache(maxsize=8)
def camera_eye(mvp):
    """The camera's eye in world space: where clip x, y and w all vanish."""
    r0,r1,_,r3 = mvp
    return tuple(float(v) for v in np.linalg.solve(np.array((r0[:3],r1[:3],r3[:3])),-np.array((r0[3],r1[3],r3[3]))))


@functools.lru_cache(maxsize=64)
def truck_room(zoom, mvp):
    """(low, high): the trucks that keep everything the frame zoomed to ``zoom`` shows of the content's volume
    (``content_volume``) inside the authored frame of ``mvp`` (4x4, row tuples), or None for none: a zoom of 1 or
    wider, no content in view, or the eye inside the volume (a low camera looking along the ribbons; from the front the
    grounded orbit holds it 64-104 world units from the pivot, at least 37 past the volume's depth). The truck
    slides the zoomed frame along world x; each authored side/top/bottom plane, linear in the truck, holds over the
    volume's corners in view (``content_corners``), so the nearest content depth binds and the bound is exact over the
    whole volume, at any turn and tilt. Cached on its inputs: the renderer's ``physical_view`` asks for the zoom and
    camera the dynamics just bounded."""
    if zoom >= 1.:
        return None
    (y_low,y_high),(z_low,z_high) = content_volume()
    _,y,z = camera_eye(mvp)
    if y_low <= y <= y_high and z_low <= z <= z_high:
        return None
    corners = content_corners(zoom,mvp)
    if not corners:
        return None
    r0,r1,_,r3 = mvp
    low,high = -math.inf,math.inf
    for row in (r0,r1):
        for sign in (-1.,1.):
            plane = tuple(r3[i]+sign*row[i] for i in range(4))
            if abs(plane[0]) < 1e-12:
                continue
            limit = -min(plane[0]*x+plane[1]*y+plane[2]*z+plane[3] for x,y,z in corners)/plane[0]
            if plane[0] > 0.:
                low = max(low,limit)
            else:
                high = min(high,limit)
    return (min(low,0.),max(high,0.)) if math.isfinite(low) and math.isfinite(high) else None


def bounded_truck(truck, zoom, mvp):
    """``truck`` limited to ``truck_room``: the one bound, applied by the dynamics and by the renderer
    (``physical_view``) alike; 0 while there is no room."""
    room = truck_room(zoom,mvp)
    return 0. if room is None else min(max(truck,room[0]),room[1])


def raised_pose(axes,eye,degrees):
    """The pose (right, up, back axes and eye) turned ``degrees`` up and over the pivot, about the level axis through it
    square to the view: every distance and what the view centres on stay. 0 returns the pose itself."""
    angle=math.radians(min(max(float(degrees),RAISE_RANGE[0]),RAISE_RANGE[1]))
    if not angle:
        return axes,eye
    back=np.asarray(axes[6:9],float)
    level=np.array((back[2],0.,-back[0]));level/=np.linalg.norm(level)
    c,s=math.cos(angle),math.sin(angle)
    def turned(v):
        v=np.asarray(v,float)          # Rodrigues, the sign that lifts the eye
        return v*c-np.cross(level,v)*s+level*float(level@v)*(1.-c)
    pivot=np.asarray(SPEC.pivot,float)
    return (tuple(float(v) for i in (0,3,6) for v in turned(axes[i:i+3])),
            tuple(float(v) for v in pivot+turned(np.asarray(eye,float)-pivot)))


def wide_card_pose(axes,eye,aspect):
    """The pose turned back towards the ribbons on a card wider than ``WIDE_ASPECT``, so they climb about
    as much of its height as on that one: seen at a slant they rise a fixed share of the width, and on a wide card left
    through the top. Zooming out cannot help, the slant stays. Nearly all of it to 30 degrees, less from there (at 45 a
    very wide card's still climb most of twice as far) and gone looking along the ribbons, so an orbit never turns twice
    as fast as it is asked to; the back as the front. A view square to them, and any narrower card, keep the pose itself.
    The music's own view (``heard_view``) turns with it: it is sized to what the card shows."""
    back=axes[6:9]
    if aspect<=WIDE_ASPECT or not back[0]:
        return axes,eye
    yaw=math.atan2(back[0],back[2]);aside=math.atan2(abs(back[0]),abs(back[2]))
    eased=math.atan(math.tan(aside)*WIDE_ASPECT/aspect) if aside<math.pi/2.-1e-9 else aside
    turn=(eased-aside)*(1.-math.sin(yaw)**4)*math.copysign(1.,yaw)*math.copysign(1.,back[2])
    c,s=math.cos(turn),math.sin(turn)
    def turned(v):
        return v[0]*c+v[2]*s,v[1],v[2]*c-v[0]*s
    pivot=SPEC.pivot
    return (tuple(v for i in (0,3,6) for v in turned(axes[i:i+3])),
            tuple(p+v for p,v in zip(pivot,turned([e-p for e,p in zip(eye,pivot)]))))


def _shift_up(axes):
    """The up Frame Shift moves along: the camera's own to FRONT_YAW either side; further round it stays with the scene.
    The view then turns about the middle of the ribbons and what they throw on the floor before them, not about the
    ribbons alone, which left the picture's lower half empty from behind (21 Dec)."""
    up,back=axes[3:6],axes[6:9]
    yaw=math.atan2(back[0],back[2])
    past=(abs(yaw)-FRONT_YAW)/(math.pi-FRONT_YAW)
    if past<=0.:
        return up
    # On from FRONT_YAW as the camera itself turns there, then back to the front's own by the time it is behind.
    rest,width=1.-past,math.pi-FRONT_YAW
    held=rest*rest*(1.+2.*past)*FRONT_YAW+past*rest*rest*width+.5*past*past*rest*width
    turn=math.copysign(held,yaw)-yaw
    c,s=math.cos(turn),math.sin(turn)
    return up[0]*c+up[2]*s,up[1],up[2]*c-up[0]*s


def shifted_eye(axes,eye,share,tangent,up=None):
    """The eye slid along the pose's up (or ``up``) so that what stands at the pivot rises by ``share`` of the frame's
    height (``tangent``: the frame's half height a unit away). 0 returns the eye itself."""
    share=min(max(float(share),-SHIFT_MOST),SHIFT_MOST)
    if not share:
        return eye
    up,back=up or axes[3:6],axes[6:9]
    distance=sum((e-p)*b for e,p,b in zip(eye,SPEC.pivot,back))
    move=-2.*share*tangent*distance
    if move*up[1]<0.:
        move=math.copysign(min(abs(move),max(eye[1]-SHIFT_EYE_FLOOR,0.)/abs(up[1])),move)
    return tuple(float(e+move*u) for e,u in zip(eye,up))


def closer_view(axes,eye,tangents,depth):
    """(eye, lens tangents) with the camera brought in along its own view and the lens widened to match (``DEPTH_KEY``).
    The framed view's widest lens still holds. 0 returns both as they are."""
    depth=min(max(float(depth),DEPTH_RANGE[0]),DEPTH_RANGE[1])
    if not depth:
        return eye,tangents
    share=max(1.-depth*(1.-DEPTH_NEAREST),tangents[0]/fc.MAX_TAN_X)
    back=axes[6:9]
    move=(share-1.)*sum((e-p)*b for e,p,b in zip(eye,SPEC.pivot,back))
    return tuple(float(e+move*b) for e,b in zip(eye,back)),(tangents[0]/share,tangents[1]/share)


def physical_view(parameters,aspect,aperture_scale=1.,*,zoom=1.,truck=0.,heard=False):
    """``zoom`` scales the visible extent (Auto-Zoom); ``truck`` (Auto-Zoom's Follow Pulse) moves the eye and its
    look-at point together along world x by that many world units, so the framed window slides along the scene axis
    by exactly that much (any camera turn); the pose, the lens and the world never change. The truck is first
    bounded (``bounded_truck``, the dynamics' own bound, from the authored camera): everything the zoomed frame
    shows of the content's volume stays inside the authored frame. ``heard`` (``heard_view``'s): Frame Shift as from
    the front, wherever the camera stands.

    Perspective is the only projection (Orthographic retired 5 Nov 2026); ``lens`` is the tangent pair."""
    fov=float(parameters['waveform_ribbon_camera_fov'])
    axes,eye,_=fc.resolve_camera_frame(SPEC,parameters)
    axes,eye=wide_card_pose(*raised_pose(axes,eye,parameters[RAISE_KEY]),aspect)
    tangents=fc.viewport_tangents(fov,aspect,aperture_scale,SPEC.fov_range)
    shift=min(max(float(parameters[SHIFT_KEY]),SHIFT_RANGE[0]),SHIFT_RANGE[1])
    pan=float(parameters[PAN_KEY]);held=axes[3:6] if heard or not shift else _shift_up(axes)
    if held==axes[3:6]:
        eye=shifted_eye(axes,eye,shift-pan,tangents[1])
    else:
        panned=min(max(shift-pan,-SHIFT_MOST),SHIFT_MOST)-shift
        eye=shifted_eye(axes,shifted_eye(axes,eye,shift,tangents[1],held),panned,tangents[1])
    eye,tangents=closer_view(axes,eye,tangents,parameters[DEPTH_KEY])
    right,up,back=(np.asarray(axes[i:i+3]) for i in (0,3,6))
    view=np.identity(4);view[0,:3],view[1,:3],view[2,:3]=right,up,back
    view[:3,3]=-view[:3,:3]@np.asarray(eye)
    lens=(tangents[0]*zoom,tangents[1]*zoom);projection=fc.perspective_matrix(lens,NEAR,FAR)
    projection=np.asarray(projection).reshape(4,4,order='F')
    if truck:
        aside=folded_yaw(math.atan2(back[0],back[2]))
        truck=float(truck)*(1.-_eased(FRONT_YAW,TRUCK_YAW,aside)) if aside>FRONT_YAW else truck
        authored=np.asarray(fc.perspective_matrix(tangents,NEAR,FAR)).reshape(4,4,order='F')
        truck=bounded_truck(float(truck),float(zoom),tuple(map(tuple,(authored@view).tolist())))
        if truck:
            eye=(eye[0]+truck,eye[1],eye[2])
            view[:3,3]=-view[:3,:3]@np.asarray(eye)
    return view,projection,np.asarray(eye),lens


def heard_view(parameters:Mapping,aspect:float,aperture_scale:float=1.):
    """(view, projection) the music's reaction is sized from: ``physical_view``'s own from the front; further round, the
    same camera held at FRONT_YAW on its side, and from the back the front's mirror. So the reaction is the same from
    every side, and what the frame shows of the ribbons, which has no end when looking along them, stays bounded."""
    view,projection,eye,_=physical_view(parameters,aspect,aperture_scale,heard=True)
    yaw=math.atan2(eye[0]-SPEC.pivot[0],eye[2]-SPEC.pivot[2])
    if abs(yaw)>FRONT_YAW:
        turn=yaw-math.copysign(min(folded_yaw(yaw),FRONT_YAW),yaw)
        c,s=math.cos(turn),math.sin(turn)
        about=np.identity(4);about[0,0],about[0,2],about[2,0],about[2,2]=c,s,-s,c
        pivot=np.asarray(SPEC.pivot,float);about[:3,3]=pivot-about[:3,:3]@pivot
        view=view@about
    return view,projection


def visible_span(parameters:Mapping,aspect:float,aperture_scale:float=1.):
    """(low, high) world x of the scene axis (the rest line through the camera pivot) inside the frustum, zoom 1
    (``heard_view``)."""
    from core.ribbon_continuation import frustum_axial_span
    view,projection=heard_view(parameters,aspect,aperture_scale)
    y,z=SPEC.pivot[1],SPEC.pivot[2]
    low,high=frustum_axial_span(projection@view,((y,y),(z,z)))
    if not high>low:
        raise ValueError('Waveform camera sees no part of the scene axis')
    return float(low),float(high)


def visible_mvp(parameters:Mapping,aspect:float,aperture_scale:float=1.):
    """The authored camera's projection x view (zoom 1, no truck), as four row tuples: with it the dynamics place
    Auto-Zoom's zoomed window (``axis_line``) and bound its truck (``truck_room``) exactly as ``physical_view``
    does, at any turn and tilt (``heard_view``)."""
    view,projection=heard_view(parameters,aspect,aperture_scale)
    return tuple(map(tuple,(projection@view).tolist()))


def visible_top(parameters:Mapping,aspect:float,aperture_scale:float=1.):
    """World y where the frustum's top plane crosses the vertical line through the camera pivot, zoom 1 (the card's
    top edge above the scene axis); None when that plane holds the line (a camera looking straight up or down)
    (``heard_view``)."""
    view,projection=heard_view(parameters,aspect,aperture_scale)
    mvp=projection@view
    plane=mvp[3]-mvp[1]          # clip y = w
    if abs(plane[1])<1e-12:
        return None
    x,_,z=SPEC.pivot
    return float(-(plane[0]*x+plane[2]*z+plane[3])/plane[1])


_SPAN_CACHE = [None, None]


def card_span(camera:Mapping, view):
    """``visible_span`` for the drawn card's framed ``view`` (``core.framed_view.FramedView``: the card's pixel aspect
    and its content aperture, ``framed_aperture_scale(..., content=True)``, exactly the numbers the renderer draws
    with, N0.4), followed by its ``visible_top`` (None when the camera has none) and its ``visible_mvp``: (low, high,
    top, mvp). One cached solve per camera/view change; None for no view (no card drawn yet)."""
    if view is None:
        return None
    aspect, aperture = float(view[0]), float(view[1])
    key = (tuple(sorted((k, tuple(v) if isinstance(v, (list, tuple)) else v) for k, v in camera.items())),
           aspect, aperture)
    if _SPAN_CACHE[0] != key:
        _SPAN_CACHE[0], _SPAN_CACHE[1] = key, visible_span(camera, aspect, aperture)+(
            visible_top(camera, aspect, aperture), visible_mvp(camera, aspect, aperture))
    return _SPAN_CACHE[1]
