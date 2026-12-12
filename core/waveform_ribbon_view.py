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
from core.settings.waveform_ribbon_camera import NEAR, FAR
from core.waveform_ribbon_scene import SPEC
from core.waveform_ribbon_reach import CONTENT_ABOVE, CONTENT_BELOW, CONTENT_DEPTH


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
    front of it. The far plane cuts it only at the widest authorable frames (yaw at the 35 degree cap, the widest
    lens, a wide card, the eye flown out: corners to 1.0014 of the far depth), where the edge rays run nearly along
    the axis; there the bound is a little tighter than the drawn frame needs. Yaw past the cap would let an edge ray
    run parallel to the axis, and the corners (and the bound) would run away."""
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
    wider, no content in view, or the eye inside the volume (no authorable camera puts it there: the grounded orbit
    holds the eye 64-104 world units from the pivot within 35 degrees of yaw, so at least 52 units nearer the camera
    than the axis, 37 past the volume's depth; the guard keeps the corner search honest should that change). The truck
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


def physical_view(parameters,aspect,aperture_scale=1.,*,zoom=1.,truck=0.):
    """``zoom`` scales the visible extent (Auto-Zoom); ``truck`` (Auto-Zoom's Follow Pulse) moves the eye and its
    look-at point together along world x by that many world units, so the framed window slides along the scene axis
    by exactly that much (any camera turn); the pose, the lens and the world never change. The truck is first
    bounded (``bounded_truck``, the dynamics' own bound, from the authored camera): everything the zoomed frame
    shows of the content's volume stays inside the authored frame.

    Perspective is the only projection (Orthographic retired 5 Nov 2026); ``lens`` is the tangent pair."""
    fov=float(parameters['waveform_ribbon_camera_fov'])
    axes,eye,_=fc.resolve_camera_frame(SPEC,parameters)
    right,up,back=(np.asarray(axes[i:i+3]) for i in (0,3,6))
    view=np.identity(4);view[0,:3],view[1,:3],view[2,:3]=right,up,back
    view[:3,3]=-view[:3,:3]@np.asarray(eye)
    tangents=fc.viewport_tangents(fov,aspect,aperture_scale,SPEC.fov_range)
    lens=(tangents[0]*zoom,tangents[1]*zoom);projection=fc.perspective_matrix(lens,NEAR,FAR)
    projection=np.asarray(projection).reshape(4,4,order='F')
    if truck:
        authored=np.asarray(fc.perspective_matrix(tangents,NEAR,FAR)).reshape(4,4,order='F')
        truck=bounded_truck(float(truck),float(zoom),tuple(map(tuple,(authored@view).tolist())))
        if truck:
            eye=(eye[0]+truck,eye[1],eye[2])
            view[:3,3]=-view[:3,:3]@np.asarray(eye)
    return view,projection,np.asarray(eye),lens


def visible_span(parameters:Mapping,aspect:float,aperture_scale:float=1.):
    """(low, high) world x of the scene axis (the rest line through the camera pivot) inside the frustum, zoom 1."""
    from core.ribbon_continuation import frustum_axial_span
    view,projection,_,_=physical_view(parameters,aspect,aperture_scale)
    y,z=SPEC.pivot[1],SPEC.pivot[2]
    low,high=frustum_axial_span(projection@view,((y,y),(z,z)))
    if not high>low:
        raise ValueError('Waveform camera sees no part of the scene axis')
    return float(low),float(high)


def visible_mvp(parameters:Mapping,aspect:float,aperture_scale:float=1.):
    """The authored camera's projection x view (zoom 1, no truck), as four row tuples: with it the dynamics place
    Auto-Zoom's zoomed window (``axis_line``) and bound its truck (``truck_room``) exactly as ``physical_view``
    does, at any turn and tilt."""
    view,projection,_,_=physical_view(parameters,aspect,aperture_scale)
    return tuple(map(tuple,(projection@view).tolist()))


def visible_top(parameters:Mapping,aspect:float,aperture_scale:float=1.):
    """World y where the frustum's top plane crosses the vertical line through the camera pivot, zoom 1 (the card's
    top edge above the scene axis); None when that plane holds the line (a camera looking straight up or down)."""
    view,projection,_,_=physical_view(parameters,aspect,aperture_scale)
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
