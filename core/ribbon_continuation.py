"""Qt-free mirror of the swept cloth's C2 endpoint continuation and view-only culling."""
from __future__ import annotations
import math
import numpy as np

#: The wave number (radians a world unit) a cloth goes on with past its history, where the packet names none. Each
#: ribbon's header names its own (``colourB.a``): a wave carried on at its own number is that same wave. At one number
#: for all, every ribbon ended in the same small locked zigzag (operator, 22 Dec).
CONTINUATION_WAVE = 1.
#: A wave carried on is never a row of copies: seen from a turned camera those stood as one arch over and over, each
#: pinched where the ribbon swings toward the eye (operator, 22 Dec: "there's still a weird patterning"). Along the
#: carried wave's own phase: its crests come lower by up to CARRIED_LOW, one in every 1/CARRIED_CRESTS waves, and lie
#: up to CARRIED_LONG further apart, one swell in every 1/CARRIED_SPACING waves; its swing in depth goes down to
#: CARRIED_DEPTH within about CARRIED_SETTLE radians, and its whole height to CARRIED_HEIGHT within about CARRIED_FAR, so
#: a long way off the ribbon thins to a band of light and never to a comb. Each starts level at the join to the second derivative.
CARRIED_LOW,CARRIED_CRESTS = .5,.39
CARRIED_LONG,CARRIED_SPACING = .28,.29
CARRIED_DEPTH,CARRIED_SETTLE = .3,7.
CARRIED_HEIGHT,CARRIED_FAR = .3,20.


def endpoint_jet(knots, before):
    """Centre y/z, width, twist and their first/second axial derivatives."""
    indices = (0, 0, 1, 2) if before else (-3, -2, -1, -1)
    controls = np.asarray(knots, float)[list(indices)].copy()
    values = np.column_stack((controls[:, 0, 1:4], controls[:, 1, 1]))
    if before:
        controls[0, 0, :3] = 2*controls[1, 0, :3]-controls[2, 0, :3]
        values[0, :2] = controls[0, 0, 1:3]
        weights, first, second = np.array((1,4,1,0))/6, np.array((-1,0,1,0))/2, np.array((1,-2,1,0))
        origin = controls[1, 0, 0]
    else:
        controls[3, 0, :3] = 2*controls[2, 0, :3]-controls[1, 0, :3]
        values[3, :2] = controls[3, 0, 1:3]
        weights, first, second = np.array((0,1,4,1))/6, np.array((0,-1,0,1))/2, np.array((0,1,-2,1))
        origin = controls[2, 0, 0]
    dx, ddx = first @ controls[:,0,0], second @ controls[:,0,0]
    du, ddu = first @ values, second @ values
    return origin, weights @ values, du/dx, (ddu*dx-du*ddx)/dx**3, abs(controls[2,0,0]-controls[1,0,0])


def _carried_shares(phase):
    """At each phase past the join: the shares (height and depth, last axis) of the join's slope and of its bend."""
    turn = phase+.5*CARRIED_LONG*(np.sin(CARRIED_SPACING*phase)/CARRIED_SPACING-phase)
    def settled(share, within):return share+(1.-share)/(1.+(phase/within)**4)
    share = np.stack(((1.-CARRIED_LOW*(.5-.5*np.cos(CARRIED_CRESTS*phase))**2)*settled(CARRIED_HEIGHT,CARRIED_FAR),
                      settled(CARRIED_DEPTH,CARRIED_SETTLE)),-1)
    return share*np.sin(turn)[...,None],1.-share*np.cos(turn)[...,None]


def _carried_on(delta, first, second, wave):
    """How far the centre has moved ``delta`` past the join: the wave of this number with the join's slope and bend,
    about its own middle, never larger than it starts."""
    along,bent = _carried_shares(wave*np.asarray(delta,float))
    return along*first[:2]/wave+bent*second[:2]/wave**2


#: The heights of a carried wave's first wave and a half, where its lowest point is: the shares of slope and bend.
_CARRIED_FIRST = tuple(share[:,0] for share in _carried_shares(np.linspace(0.,3.*np.pi,72)))


def carried_sinks(slope, bend, before):
    """How far below its join a carried wave goes at the most, for joins of this slope over the wave number and bend
    over its square (arrays), past the tail (``before``) or the head."""
    along,bent = _CARRIED_FIRST
    return -(np.multiply.outer(slope,-along if before else along)+np.multiply.outer(bend,bent)).min(axis=-1)


def continued_values(knots, xs, before, wave=CONTINUATION_WAVE):
    origin, value, first, second, reach = endpoint_jet(knots, before)
    delta = np.asarray(xs, float)-origin
    result = np.broadcast_to(value, delta.shape+(4,)).copy()
    result[...,:2] += _carried_on(delta, first, second, wave)
    g1, g2 = first[2:].copy()*(-1 if before else 1), second[2:].copy()
    g2[0] = g2[0]/value[2]-(g1[0]/value[2])**2
    g1[0] /= value[2]
    s = np.minimum(np.abs(delta)/reach,80.)
    correction = (s[...,None]*g1*reach+s[...,None]**2*(.5*g2*reach**2+g1*reach))*np.exp(-s)[...,None]
    result[...,2] *= np.exp(correction[...,0]); result[...,3] += correction[...,1]
    return result


# Anchored ends (5 Nov: seen from the framed camera's extreme turn, the far end of the history "staggers"). Continuing
# from the oldest/newest KNOT moved the whole continuation, and the last spline segments, at every knot admission (the
# endpoint jet jumps to the next knot). With an admission ``phase`` in [0, 1) the visible history instead ends at anchors
# ANCHOR_INSET knots inside each end that advance with the phase, so they are fixed in the scene and reach the next knot
# exactly when the ring admits/evicts: the anchors' segments never involve an admitted or evicted knot, and the jets
# are evaluated on the C2 spline itself, so the continuation is continuous in time. Beyond them the same C2 extension.
ANCHOR_INSET = 2
#: The most knots ``reaching`` adds at one end: a view far wider than any card, at the closest knots there are.
MAX_REACH = 512


def anchors(knots, phase):
    """Tail and head anchor x of the visible history for admission ``phase`` (needs 2*ANCHOR_INSET+2 knots)."""
    x=np.asarray(knots,float)[:,0,0];phase=min(max(float(phase),0.),1.)
    i,j=ANCHOR_INSET,len(x)-1-ANCHOR_INSET
    return x[i]+phase*(x[i+1]-x[i]),x[j-1]+phase*(x[j]-x[j-1])


def _prepare_jet(knots, xs):
    """Gather each query's four axial/field controls from one chronological history."""
    knots=np.asarray(knots,float);xs=np.atleast_1d(np.asarray(xs,float))
    lo=np.clip(np.searchsorted(knots[:,0,0],xs,side='right')-1,0,len(knots)-2)
    controls=knots[np.clip(lo[:,None]+np.arange(-1,3),0,len(knots)-1)].copy()
    values=np.concatenate((controls[:,:,0,1:4],controls[:,:,1,1,None]),axis=2)
    first,last=lo==0,lo==len(knots)-2
    controls[first,0,0,:3]=2*controls[first,1,0,:3]-controls[first,2,0,:3]
    values[first,0,:2]=controls[first,0,0,1:3]
    controls[last,3,0,:3]=2*controls[last,2,0,:3]-controls[last,1,0,:3]
    values[last,3,:2]=controls[last,3,0,1:3]
    return controls[:,:,0,0], values, xs


def _jet_arithmetic(axial, values, xs):
    """Evaluate independent prepared rows as value, d/dx and d2/dx2 cloth fields."""
    u=np.clip((xs-axial[:,1])/(axial[:,2]-axial[:,1]),0,1)
    def weights(u):
        cube=u**3
        return np.stack(((1-u)**3,3*cube-6*u*u+4,-3*cube+3*u*u+3*u+1,cube),1)/6
    def slope(u):return np.stack((-3*(1-u)**2,9*u*u-12*u,-9*u*u+6*u+3,3*u*u),1)/6
    def bend(u):return np.stack((6*(1-u),18*u-12,-18*u+6,6*u),1)/6
    for _ in range(5):
        u=np.clip(u-((weights(u)*axial).sum(1)-xs)/(slope(u)*axial).sum(1),0,1)
    w,dw,ddw=weights(u),slope(u),bend(u)
    dx,ddx=(dw*axial).sum(1),(ddw*axial).sum(1)
    du,ddu=(dw[:,:,None]*values).sum(1),(ddw[:,:,None]*values).sum(1)
    return (w[:,:,None]*values).sum(1),du/dx[:,None],(ddu*dx[:,None]-du*ddx[:,None])/dx[:,None]**3


# The cubic B-spline's weights as powers of u (rows: 1, u, u^2, u^3; columns: the four controls).
_POWER_FORM=np.array(((1.,4.,1.,0.),(-3.,0.,3.,0.),(3.,-6.,3.,0.),(-1.,3.,-3.,1.)))/6.


def cloth_points(axial, values, xs):
    """The value ``_jet_arithmetic`` returns, alone and for a few prepared points: each row's cubic is built once, so the
    inversion is a handful of scalar steps a point (Waveform's Bead asks for one to a few dozen every tick)."""
    d,c,b,a=_POWER_FORM@axial.T
    within=lambda u:np.minimum(np.maximum(u,0.),1.)      # np.clip's own cost is several of these on so few points
    u=within((xs-axial[:,1])/(axial[:,2]-axial[:,1]));d=d-xs;a3,b2=3.*a,2.*b
    for _ in range(5):
        u=within(u-(((a*u+b)*u+c)*u+d)/((a3*u+b2)*u+c))
    square=u*u
    weights=np.array((np.ones_like(u),u,square,square*u)).T@_POWER_FORM
    return (weights[:,None]@values)[:,0]


def reaching(knots, phase, low, high, wave=CONTINUATION_WAVE):
    """The history with knots of its drawn continuation added at either end, as far as [low, high] asks: what is placed
    along the knots (Waveform's Bead) then stays on the ribbon where it is drawn past its own history."""
    if len(knots) < 2*ANCHOR_INSET+2:
        return knots
    parts=[knots]
    for before in (True,False):
        i=ANCHOR_INSET if before else len(knots)-1-ANCHOR_INSET
        edge,step=float(knots[i,0,0]),float(knots[i+1,0,0]-knots[i,0,0] if before else knots[i,0,0]-knots[i-1,0,0])
        gap=edge-low if before else high-edge
        if not (gap > 0. and step > 0.):
            continue
        count=min(int(np.ceil(gap/step))+ANCHOR_INSET+1,MAX_REACH)
        xs=edge+(-1. if before else 1.)*step*np.arange(count+1)
        values=anchored_values(knots,xs,phase,before,wave)
        # A B-spline passes its controls by a sixth of their second difference: take that off, so it meets the curve.
        values[1:-1,:2]-=(values[2:,:2]-2.*values[1:-1,:2]+values[:-2,:2])/6.
        added=np.repeat(knots[i:i+1],count,axis=0)
        added[:,0,0],added[:,0,1:4],added[:,1,1]=xs[1:],values[1:,:3],values[1:,3]
        parts=[added[::-1],parts[0][i:]] if before else [*parts[:-1],parts[-1][:len(parts[-1])-ANCHOR_INSET],added]
    return np.concatenate(parts) if len(parts) > 1 else knots


def _spline_jet(knots, xs):
    """Value, d/dx and d2/dx2 of the exact cloth fields at axial x (inside the history)."""
    return _jet_arithmetic(*_prepare_jet(knots, xs))


def anchored_values(knots, xs, phase, before, wave=CONTINUATION_WAVE):
    """C2 continuation beyond the tail (``before``) or head anchor; the same form as ``continued_values``."""
    knots=np.asarray(knots,float);tail,head=anchors(knots,phase)
    origin=tail if before else head
    value,first,second=(v[0] for v in _spline_jet(knots,[origin]))
    i=ANCHOR_INSET if before else len(knots)-2-ANCHOR_INSET
    reach=abs(knots[i+1,0,0]-knots[i,0,0])
    delta=np.asarray(xs,float)-origin
    result=np.broadcast_to(value,delta.shape+(4,)).copy()
    result[...,:2]+=_carried_on(delta,first,second,wave)
    g1,g2=first[2:].copy()*(-1 if before else 1),second[2:].copy()
    g2[0]=g2[0]/value[2]-(g1[0]/value[2])**2
    g1[0]/=value[2]
    scaled=np.minimum(np.abs(delta)/reach,80.)
    correction=(scaled[...,None]*g1*reach+scaled[...,None]**2*(.5*g2*reach**2+g1*reach))*np.exp(-scaled)[...,None]
    result[...,2]*=np.exp(correction[...,0]);result[...,3]+=correction[...,1]
    return result


def cloth_values(knots, xs, phase=None, wave=CONTINUATION_WAVE):
    """Invert the monotone axial B-spline; evaluate its exact transverse fields. With an admission ``phase`` (the
    packet header's extra.w) the history is drawn between its anchors and continued beyond them (see ``anchors``) with the header's ``wave``."""
    knots=np.asarray(knots,float);xs=np.asarray(xs,float)
    if phase is not None and len(knots)>=2*ANCHOR_INSET+2:
        tail,head=anchors(knots,phase)
        result=np.empty(xs.shape+(4,))
        inside=(xs>=tail)&(xs<=head)
        if inside.any():result[inside]=cloth_values(knots,xs[inside])
        for before,mask in ((True,xs<tail),(False,xs>head)):
            if mask.any():result[mask]=anchored_values(knots,xs[mask],phase,before,wave)
        return result
    lo=np.clip(np.searchsorted(knots[:,0,0],xs,side='right')-1,0,len(knots)-2)
    controls=knots[np.clip(lo[:,None]+np.arange(-1,3),0,len(knots)-1)].copy()
    values=np.concatenate((controls[:,:,0,1:4],controls[:,:,1,1,None]),axis=2)
    first,last=lo==0,lo==len(knots)-2
    controls[first,0,0,:3]=2*controls[first,1,0,:3]-controls[first,2,0,:3]
    values[first,0,:2]=controls[first,0,0,1:3]
    controls[last,3,0,:3]=2*controls[last,2,0,:3]-controls[last,1,0,:3]
    values[last,3,:2]=controls[last,3,0,1:3]
    axial=controls[:,:,0,0]
    u=np.clip((xs-axial[:,1])/(axial[:,2]-axial[:,1]),0,1)
    def weights(u):
        cube=u**3   # u**3 once (it was evaluated three times; the same values)
        return np.stack(((1-u)**3,3*cube-6*u*u+4,-3*cube+3*u*u+3*u+1,cube),1)/6
    for _ in range(5):
        dw=np.stack((-3*(1-u)**2,9*u*u-12*u,-9*u*u+6*u+3,3*u*u),1)/6
        u=np.clip(u-((weights(u)*axial).sum(1)-xs)/(dw*axial).sum(1),0,1)
    result=(weights(u)[:,:,None]*values).sum(1)
    for before,mask in ((True,xs<knots[0,0,0]),(False,xs>knots[-1,0,0])):
        # Only a side with points beyond the history is continued (an empty side used to evaluate the whole
        # endpoint jet for nothing: always so inside the anchors, the anchored call's common case).
        if mask.any():result[mask]=continued_values(knots,xs[mask],before,wave)
    return result


def _jet_at(axial, controls, x):
    """``_jet_arithmetic``'s (value, d/dx, d2/dx2) of one prepared point, in plain numbers: a picture asks for two a
    ribbon, and on so few an array's own cost is most of the work. ``controls``: each field's four."""
    a0,a1,a2,a3=axial
    u=min(max((x-a1)/(a2-a1),0.),1.)
    def weights(u):
        v,cube=1-u,u**3
        return v**3/6,(3*cube-6*u*u+4)/6,(-3*cube+3*u*u+3*u+1)/6,cube/6
    def slope(u):
        v=1-u
        return -3*(v*v)/6,(9*u*u-12*u)/6,(-9*u*u+6*u+3)/6,3*u*u/6
    def along(w,c):return w[0]*c[0]+w[1]*c[1]+w[2]*c[2]+w[3]*c[3]
    for _ in range(5):
        u=min(max(u-(along(weights(u),axial)-x)/along(slope(u),axial),0.),1.)
    w,dw,ddw=weights(u),slope(u),(6*(1-u)/6,(18*u-12)/6,(-18*u+6)/6,6*u/6)
    dx,ddx=along(dw,axial),along(ddw,axial)
    du,ddu=[along(dw,c) for c in controls],[along(ddw,c) for c in controls]
    return ([along(w,c) for c in controls],[d/dx for d in du],
            [(dd*dx-d*ddx)/dx**3 for d,dd in zip(du,ddu)])


def _anchored_end(ring, start, capacity, count, phase, before):
    """(value, first, second, reach) of the drawn spline at a history's anchor (``anchors``): centre y and z, width."""
    i=ANCHOR_INSET if before else count-2-ANCHOR_INSET
    near=ring[[(start+k)%capacity for k in range(i-1,i+4)],0]
    reach=abs(float(near[2,0]-near[1,0]))
    near=near.tolist();low,high=near[1][0],near[2][0]
    x=low+phase*(high-low)
    if x>=high:near=near[1:]                                     # it has reached the next knot
    axial,*controls=zip(*near[:4])
    return *_jet_at(axial,controls,x),reach


def continuation_bounds(packet, translation, camber):
    """Conservative current-cloth and C2-extension bounds, independent of a mode's amplitude policy.

    Interior cubic controls form a convex hull. Reduce their current published extrema; a hardcoded old
    amplitude domain cannot admit larger rolled crests. Endpoint jets bound the unbounded continuation.
    """
    # An empty packet (no ribbon yet: a Waveform record is encoded for every frame, N5.4) bounds nothing.
    rows = (np.frombuffer(packet.payload, np.float32).reshape(packet.instances,-1,4) if packet.instances
            else np.zeros((0,1,4),np.float32))
    origin = (np.asarray(packet.world_origin)+translation).tolist()[1:]
    low, high = [0.,0.], [0.,0.]
    bowed, bowed_end = math.sqrt(1.+camber*camber), math.sqrt(1+camber**2)
    for path in rows:
        count,start,capacity = int(path[0,0]),int(path[1,1]),int(path[1,2])
        if count<3 or path[2,3]<=0.0:continue
        ring=path[4:].reshape(-1,5,4)
        begin=start%capacity
        held=(ring[begin:begin+count,0] if begin+count<=capacity
              else np.concatenate((ring[begin:capacity,0],ring[:begin+count-capacity,0])))
        least,most=held.min(axis=0).tolist(),held.max(axis=0).tolist()
        radius=most[3]*bowed
        for k in (0,1):
            low[k]=min(low[k],least[1+k]+origin[k]-radius);high[k]=max(high[k],most[1+k]+origin[k]+radius)
        phase,wave=min(max(float(path[1,3]),0.),1.),float(path[3,3])
        for before in (True,False):
            if count>=2*ANCHOR_INSET+2:
                v,d,dd,reach=_anchored_end(ring,start,capacity,count,phase,before)
            else:
                ends=ring[[(start+k)%capacity for k in ((0,1,2) if before else (count-3,count-2,count-1))]]
                v,d,dd,reach=(np.asarray(part,float).tolist() for part in endpoint_jet(ends,before)[1:])
            # s*exp(-s/L)<=L/e; s²*exp(-s/L)<=4L²/e².
            g1=d[2]/v[2];g2=dd[2]/v[2]-g1*g1
            log_bound=abs(g1)*reach/np.e+abs(.5*g2+(-1 if before else 1)*g1/reach)*4*reach**2/np.e**2
            radius=v[2]*float(np.exp(log_bound))*bowed_end
            amplitude=np.hypot([d[0]/wave,d[1]/wave],[dd[0]/wave**2,dd[1]/wave**2]).tolist()
            for k in (0,1):
                centre=v[k]+dd[k]/wave**2+origin[k]
                low[k]=min(low[k],centre-amplitude[k]-radius);high[k]=max(high[k],centre+amplitude[k]+radius)
    # The 1-Lipschitz soft floor map never raises a point by more than .5 here.
    return (0.,float(high[0]+.5)),(float(low[1]),float(high[1]))


def frustum_axial_span(mvp, transverse, side_w=None):
    """Conservative x interval of a clipped view intersecting a fixed y/z slab.

    Only culling/tessellation depends on the view. Surface values never do.
    Each frustum half-space is bounded over the slab's four corners; this can
    overdraw, but cannot clip an admitted surface or miss an end-on view.
    ``side_w``: the w row the side planes use when x is drawn with another w (Waveform's axial projection,
    ``core.waveform_ribbon_view.axial_w_row``); None for the true perspective.
    """
    matrix=np.asarray(mvp,float).reshape(4,4)
    corners=np.array([(y,z,1.) for y in transverse[0] for z in transverse[1]])
    low,high=-np.inf,np.inf
    for axis in range(3):
        for sign in (-1,1):
            plane=(matrix[3] if axis or side_w is None else np.asarray(side_w,float))+sign*matrix[axis]
            if abs(plane[0])<1e-12:continue
            limits=-(corners@plane[1:])/plane[0]
            if plane[0]>0:low=max(low,float(limits.min()))
            else:high=min(high,float(limits.max()))
    if not np.isfinite((low,high)).all():raise ValueError('Continuation needs a bounded physical frustum')
    return (low,high) if low<=high else (0.,0.)
