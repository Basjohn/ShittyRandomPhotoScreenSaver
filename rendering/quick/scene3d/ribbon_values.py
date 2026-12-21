"""The ribbon primitive's values (moved from ``rendering.quick.scene3d.ribbon`` 8 Dec, step 6): its draw's uniforms,
colour grade and sweep, GL-free, so Waveform's native record never loads PyOpenGL (that module's
``RibbonPrimitive`` imports them back)."""
from __future__ import annotations

from core.ribbon_frames import MAX_STRIP_STATIONS
from core.ribbon_geometry import MAX_PATH_SAMPLES
from core.ribbon_packet import KNOT_ROWS
from core.ribbon_strand_cohorts import COHORT_BYTES
from core.ribbon_strand_cohorts import COHORT_ROWS
from core.ribbon_style import RibbonMaterial
from rendering.gl_programs.mist import FOG_OFF
from rendering.gl_programs.ribbon import CLOTH_STATIONS
from rendering.gl_programs.ribbon import CLOTH_STRIPS
from rendering.gl_programs.ribbon import RIBBON_BODY_FRAGMENT
from rendering.gl_programs.ribbon import RIBBON_FRAGMENT
from rendering.gl_programs.ribbon import RIBBON_LIGHT_FRAGMENT
import math
import numpy as np


_FRAGMENTS = {'diagnostic': RIBBON_FRAGMENT, 'body': RIBBON_BODY_FRAGMENT, 'light': RIBBON_LIGHT_FRAGMENT}

GRADE_STOPS = 6

STRAY_SEGMENTS = 24  # matches RIBBON_STRAY_VERTEX

GRADE_OFF = dict(uGradeStops=(0.,)*(4*GRADE_STOPS), uGrade=(0., 1., 0., 1.))

def ribbon_grade(stops, x_range, share):
    """World colour grade uniforms: 1..GRADE_STOPS ``(position, (r, g, b))`` nodes at strictly ascending positions
    in 0..1 across a world-x range, taking ``share`` of each ribbon's own colour."""
    nodes = [(float(position), tuple(float(v) for v in colour)) for position, colour in stops]
    x0, x1 = (float(v) for v in x_range)
    positions = [position for position, _ in nodes]
    if (not 1 <= len(nodes) <= GRADE_STOPS
            or any(len(c) != 3 or not all(math.isfinite(v) and 0 <= v <= 1 for v in c) for _, c in nodes)
            or not all(math.isfinite(p) and 0 <= p <= 1 for p in positions)
            or any(b <= a for a, b in zip(positions, positions[1:]))
            or not (math.isfinite(x0) and math.isfinite(x1) and x0 < x1) or not 0 <= float(share) <= 1):
        raise ValueError('A ribbon grade needs 1-6 normalized colour nodes at ascending 0..1 positions, '
                         'an ordered finite range and a 0..1 share')
    flat = [v for position, colour in nodes for v in (*colour, position)]
    flat += flat[-4:]*(GRADE_STOPS - len(nodes))
    return dict(uGradeStops=tuple(flat), uGrade=(x0, x1, float(share), float(len(nodes))))

def _floor_contact(floor, frame):
    """``floor`` = (world floor height, gap, softness) as packet-local uniform values; None is off."""
    if floor is None:
        return (0., 0., 0.)
    height, gap, softness = (float(v) for v in floor)
    if not all(math.isfinite(v) for v in (height, gap, softness)) or gap < 0 or softness <= 0:
        raise ValueError('Floor contact needs a finite floor height, a non-negative gap and a positive softness')
    return (height - float(frame[1]), gap, softness)

def _floor_give_values(values, floor_give, frame):
    """``floor_give`` = (``uFloorGive`` vec4[, history side]) of the scene's yielding floor, or None (off: the contact
    eases onto the rigid plane, exactly as without the option). The side (-1: the packet's x axis is mirrored into the
    world, Travel Direction) defaults to +1."""
    if floor_give is None:
        values['uFloorGive'] = (0., 0., 1., 1.)
        return
    give, *side = floor_give
    values['uFloorGive'] = tuple(give)
    values['uFloorGiveFrame'] = (float(frame[0]), float(frame[2]), float(side[0]) if side else 1.)

def _pulse_rim_values(values, pulse_rim):
    """``pulse_rim`` = (``uPulseRim`` vec4, ``uPulseRimShape`` vec2) of the scene's Pulse Rim field, or None (off: the
    rims exactly as without the option)."""
    if pulse_rim is None:
        values['uPulseRim'] = (0., 0., 0., 0.)
        return
    rim, shape = pulse_rim
    values['uPulseRim'] = tuple(rim)
    values['uPulseRimShape'] = tuple(shape)

def _sweep_axis(value):
    if value is None:
        return (0.,0.,0.)
    if len(value) != 3 or not all(math.isfinite(v) for v in value):
        raise ValueError('A supplied sweep axis must be a finite non-zero world vector')
    scale = max(abs(v) for v in value)
    if scale < 1e-8:
        raise ValueError('A supplied sweep axis must be a finite non-zero world vector')
    scaled = tuple(v/scale for v in value)
    length = math.hypot(*scaled)
    return tuple(v/length for v in scaled)

def _continuation_draw_ranges(packet, continuation, frame_x, cross_divisions, stations=8):
    """Cull draw intervals only; retain original gl_VertexIDs and tessellation.

    The monotone B-spline's exact axial station boundaries can be searched from
    a few ring controls. Neither the packet nor any world-space field changes.
    Endpoint strips keep their original endpoint-anchored quadratic lattice;
    inverse lattice coordinates skip only intervals wholly outside the view.
    ``stations``: the most the draw takes from knot to knot (``CLOTH_STATIONS`` for a curled sheet).
    """
    x0,x1,budget=continuation
    if (not all(math.isfinite(v) for v in (x0,x1,frame_x)) or x1<x0
            or not isinstance(budget,int) or not 1<=budget<=2048):
        raise ValueError('Continuation needs an ordered finite span and bounded subdivisions')
    x0,x1=x0-frame_x,x1-frame_x
    rows=np.frombuffer(packet.payload,np.float32).reshape(packet.instances,-1,4)
    first_interval,last_interval=math.inf,0
    edges=[]
    for path in rows:
        count,start,capacity,subdivisions=int(path[0,0]),int(path[1,1]),int(path[1,2]),int(path[0,1])
        if not 3<=count<=capacity or not 1<=subdivisions<=8:
            raise ValueError('Continuation needs at least three monotone cloth controls')
        subdivisions=min(subdivisions,stations)
        def axial(index):
            return float(path[4+((start+index)%capacity)*KNOT_ROWS,0])
        first,last=axial(0),axial(count-1)
        edges.append((first,last))
        if x0>last or x1<first:continue
        def boundary(index):
            if index==0:return first
            if index==count-1:return last
            return (axial(index-1)+4.*axial(index)+axial(index+1))/6.
        def lower_bound(value):
            low,high=0,count
            while low<high:
                middle=(low+high)//2
                if boundary(middle)<value:low=middle+1
                else:high=middle
            return low
        # A one-station halo covers clip-plane rounding and closed-interval boundaries.
        begin=max(0,lower_bound(x0)-2)
        end=min(count-1,lower_bound(x1)+1)
        first_interval=min(first_interval,begin*subdivisions)
        last_interval=max(last_interval,end*subdivisions)
    stride=6*cross_divisions
    body=((int(first_interval)*stride,(last_interval-int(first_interval))*stride)
          if first_interval<last_interval else (0,0))
    extensions=[]
    for side in (-1.,1.):
        extents=[(first-x0 if side<0 else x1-last) for first,last in edges]
        if max(extents)<=0.:continue
        divisions=min(budget,max(16,math.ceil(2.*max(extents)/.15)))
        starts=[]
        for (first,last),extent in zip(edges,extents):
            if extent<=0.:continue
            invisible=(first-x1 if side<0 else x0-last)
            t=math.sqrt(max(0.,invisible)/extent)
            starts.append(max(0,min(divisions-1,math.floor(t*divisions)-1)))
        begin=min(starts)
        extensions.append((side,divisions,begin*stride,(divisions-begin)*stride))
    return body,(x0,x1),extensions

class RibbonValues:
    """The ribbon's draw values, GL-free (N5.4: one owner for the Python draw and the native record): each draw's
    pass-block members by name and its vertex range, from the packet and the draw's inputs. It holds the per-packet
    caches: the culled draw intervals (every pass of a frame asks for the same ones), the material's view values (a
    frame's body and light passes share them) and the strand cohorts' bounds."""

    def __init__(self):
        self._ranges_payload=None
        self._ranges={}
        self._material_cache=None
        self._strand_bounds_payload=None
        self._strand_bounds=(0.,0.)

    def draw_ranges(self,packet,continuation,frame_x,cross_divisions,stations=8):
        """``_continuation_draw_ranges`` of this packet, computed once per payload and query."""
        if packet.payload is not self._ranges_payload:
            self._ranges_payload,self._ranges=packet.payload,{}
        key=(tuple(continuation),frame_x,cross_divisions,stations)
        ranges=self._ranges.get(key)
        if ranges is None:
            ranges=self._ranges[key]=_continuation_draw_ranges(packet,continuation,frame_x,cross_divisions,stations)
        return ranges

    def ribbon(self, packet, mvp, *, shading, viewport=None, diagnostic=0, view=None, material=None, age_fade=None,
               mist=None, mist_frame=(0., 0., 0.), sweep_axis=None, grade=None, floor=None, continuation=None,
               floor_give=None, pulse_rim=None):
        """(values, vertices) of one ribbon draw (``RibbonPrimitive.draw``'s inputs; ``floor_give`` = (``uFloorGive``[,
        side]) and ``pulse_rim`` = (``uPulseRim``, ``uPulseRimShape``) without their GL objects; ``viewport`` the bound
        target's (width, height), needed by a shaded draw), or None when the packet is empty. The body and both
        continuation extensions are one draw of consecutive vertex ranges."""
        if shading not in _FRAGMENTS:
            raise ValueError(f'Unknown ribbon shading: {shading}')
        if packet.instances == 0:
            if packet.vertices != 0:
                raise ValueError('Empty packet cannot draw vertices')
            return None
        if packet.vertices % 6 or not 0 < packet.vertices <= (MAX_STRIP_STATIONS-1)*6:
            raise ValueError('Ribbon draw exceeds vertex capacity')
        if len(mvp) != 16 or not all(math.isfinite(v) for v in mvp) or diagnostic not in (0, 1, 2):
            raise ValueError('Finite MVP and admitted diagnostic required')
        origin = np.asarray(packet.world_origin, dtype=float)
        if origin.shape != (3,) or not np.isfinite(origin).all():
            raise ValueError('Finite packet world origin required')
        translate = np.array((*origin, 1.))
        matrix = np.asarray(mvp, dtype=float).reshape(4, 4, order='F').copy()
        matrix[:, 3] = matrix @ translate
        matrix = matrix.astype(np.float32)
        if not np.isfinite(matrix).all():
            raise ValueError('Rebased MVP exceeds float32 range')
        shaded = None
        material = material or RibbonMaterial()
        curls = material.strand_body > 0 and material.cross_curve > 1e-3        # the vertex stage's clothCurls
        cross_divisions,stations = (CLOTH_STRIPS,CLOTH_STATIONS) if curls else (1 if material.cross_curve <= 0 else 8,8)
        axis = _sweep_axis(sweep_axis)
        if continuation is not None and axis!=(1.,0.,0.):
            raise ValueError('Continuation requires the monotone world-x cloth sweep')
        ranges=None
        if continuation is not None:
            frame=origin+np.asarray(mist_frame,float)
            ranges=self.draw_ranges(packet,continuation,float(frame[0]),cross_divisions,stations)
        if shading != 'diagnostic':
            shaded = self.material(view, translate, material)
            shaded['uAge'] = (0., 0., 0., 0.)
            shaded.update({'uMist': (0., 0., 1., 1.), 'uMistShape': (0., 0., 0., 0.), **FOG_OFF, **GRADE_OFF, **(grade or {})})
            if mist is not None:
                shaded.update(mist)
            frame = np.asarray(packet.world_origin, float) + np.asarray(mist_frame, float)
            if frame.shape != (3,) or not np.isfinite(frame).all():
                raise ValueError('Finite mist frame required')
            shaded['uMistOrigin'] = tuple(frame.tolist())
            shaded['uFloorContact'] = _floor_contact(floor, frame)
            if age_fade is not None:
                now, fade_in, max_age, fade_out = (float(v) for v in age_fade)
                if not all(math.isfinite(v) for v in (now, fade_in, max_age, fade_out)) or min(fade_in, max_age, fade_out) < 0:
                    raise ValueError('Ribbon age fade needs finite non-negative times')
                shaded['uAge'] = (now - float(packet.coordinate_origin), fade_in, max_age, fade_out)
            # Edge-on widening works in pixels: the bound target's viewport.
            shaded['uViewport'] = tuple(float(v) for v in viewport)
        values = {}
        values['uMvp'] = tuple(matrix.flatten(order='F'))
        values['uSurface'] = (material.cross_curve, float(cross_divisions), material.strand_body)
        values['uSweepAxis'] = axis
        _floor_give_values(values, floor_give, origin+np.asarray(mist_frame, float))
        if shading == 'light':_pulse_rim_values(values, pulse_rim)
        body,span,extensions=(ranges if ranges is not None else
            ((0,self._strip_vertices(packet,stations)*cross_divisions),None,()))
        drawn=body[1]
        if continuation is not None:
            # One draw (N5.4): the culled body, then each extension, as consecutive vertex ranges.
            counts,bases,parts=[body[1],0,0],[body[0],0,0],{-1.:(0.,0.,0.,0.),1.:(0.,0.,0.,0.)}
            for side,divisions,first,count in extensions:
                part=1 if side<0 else 2
                counts[part],bases[part]=count,first
                parts[side]=(*span,float(divisions),side)
            values['uDrawCounts']=(*(int(v) for v in counts),0)
            values['uDrawBases']=(*(int(v) for v in bases),0)
            values['uContinuationBefore'],values['uContinuationAfter']=parts[-1.],parts[1.]
            drawn=sum(counts)
        if shaded is None:
            values['uDiagnostic'] = diagnostic
            values['uFloorContact'] = _floor_contact(floor,origin+np.asarray(mist_frame,float))
        else:
            values.update(shaded)
        return values, drawn

    @staticmethod
    def _strip_vertices(packet, stations):
        """The packet's vertices, one strip across, with at most ``stations`` from knot to knot."""
        held=int(np.frombuffer(packet.payload,np.float32,2)[1])
        return packet.vertices//held*min(held,stations)

    def strand_bounds(self, strand_births):
        """The strand cohorts' (length, reach) bounds of these births, found once per payload."""
        if strand_births is not self._strand_bounds_payload:
            held=np.frombuffer(strand_births,np.float32).reshape(-1,COHORT_ROWS,4)
            self._strand_bounds=(float(held[:,1,0].max()),float(held[:,1,1].max()))
            self._strand_bounds_payload=strand_births
        return self._strand_bounds

    def sparks(self, packet, mvp, sparks, now, mist, mist_frame, grade, material, sweep_axis, floor=None,
               strays=None, strand_births=None, strand_origin=0., continuation=None, floor_give=None, viewport=None):
        """(values, first knot, knots) of a sparks or (with ``strays``) strays draw (``RibbonPrimitive.draw``'s
        inputs, ``floor_give`` without its texture, ``viewport`` the bound target's for the strays), or None when
        nothing draws (an empty packet, or cohorts with no births)."""
        if packet.instances == 0:
            return None
        cohorts=strays is not None and strand_births is not None
        if cohorts:
            if not isinstance(strand_births,bytes) or len(strand_births) not in (0,packet.instances*COHORT_BYTES):
                raise ValueError('Strand cohorts must match the packet physical knot slots')
            if not strand_births:return None
            self.strand_bounds(strand_births)
        if now is None or not math.isfinite(float(now)):
            raise ValueError('Sparks need the absolute now of the ribbon clock')
        origin = np.asarray(packet.world_origin, dtype=float)
        matrix = np.asarray(mvp, dtype=float).reshape(4, 4, order='F').copy()
        matrix[:, 3] = matrix @ np.array((*origin, 1.))
        frame = origin + np.asarray(mist_frame, float)
        u = {}
        u['uMvp'] = tuple(matrix.astype(np.float32).flatten(order='F'))
        u['uSweepAxis'] = sweep_axis
        u['uSurface'] = (material.cross_curve,1.,material.strand_body)
        clock = (float(now) - float(packet.coordinate_origin), float(packet.coordinate_origin) % 1000.)
        if strays is None:
            u['uSpark'] = (float(sparks.per_knot), sparks.lifetime, sparks.drift, sparks.rise)
            u['uSparkLook'] = (sparks.smallest, sparks.largest, sparks.light, sparks.twinkle)
            u['uSparkClock'] = clock
            u['uSparkWhite'] = sparks.white
        else:
            u['uStray'] = (float(strays.per_knot), strays.length, strays.reach, strays.chance)
            u['uStrayLook'] = (strays.width, strays.light, strays.beads, strays.peel_time)
            u['uStrayClock'] = clock
            u['uStrayGlow'] = (strays.halo, strays.glow)
            u['uStrayAdmission'] = strays.admission_softness
            if cohorts:
                u['uStrayBirthNow'] = float(now)-float(strand_origin)
                u['uStrayPulse'] = (strays.pulse_growth,strays.pulse_glow)
            u['uViewport'] = tuple(float(v) for v in viewport)
        mist_values = {'uMist': (0., 0., 1., 1.), 'uMistShape': (0., 0., 0., 0.), **FOG_OFF, **(mist or {})}
        u['uMist'] = mist_values['uMist']
        u['uMistShape'] = mist_values['uMistShape']
        u['uFogRange'] = mist_values['uFogRange']
        if 'uFogView' in mist_values:
            u['uFogView'] = mist_values['uFogView']
            u['uFogLens'] = mist_values['uFogLens']
        u['uMistOrigin'] = tuple(frame)
        u['uFloorContact'] = _floor_contact(floor, frame)
        _floor_give_values(u, floor_give, frame)
        u.update({**GRADE_OFF, **(grade or {})})
        first,count=0,MAX_PATH_SAMPLES*(sparks.per_knot if strays is None else 1)
        if strays is not None:
            first,count=self._stray_range(packet,strays,cohorts,continuation,frame)
            u['uVertexBase']=first*strays.per_knot*STRAY_SEGMENTS*6   # every draw counts from vertex 0 (N5.4)
        return u, first, count

    def _stray_range(self,packet,strays,cohorts,continuation,frame):
        """(first knot, knot count) the strays' draw covers: every knot, or with cohorts under continuation the culled
        knots of the visible span widened by the strands' reach."""
        first,count=0,MAX_PATH_SAMPLES
        if cohorts and continuation is not None:
            rows=np.frombuffer(packet.payload,np.float32).reshape(packet.instances,-1,4)
            step=0.
            for path in rows:
                n,start,cap=int(path[0,0]),int(path[1,1]),int(path[1,2])
                a=path[4+start*KNOT_ROWS,0];b=path[4+((start+n-1)%cap)*KNOT_ROWS,0]
                step=max(step,float(b-a)/max(n-1,1))
            length,reach=self._strand_bounds
            length*=1.+strays.pulse_growth
            span=(continuation[0]-length*step-1.25*reach,
                  continuation[1]+1.25*reach,continuation[2])
            body,_,_=self.draw_ranges(packet,span,float(frame[0]),1)
            subdivisions=int(rows[0,0,1])
            first=body[0]//(6*subdivisions)
            count=min(MAX_PATH_SAMPLES-first,body[1]//(6*subdivisions)+1) if body[1] else 0
        return first,count

    def material(self, view, translate, material):
        """``material_uniforms``, once per (view, origin, material): a frame's body and light passes share them."""
        key = (tuple(view) if view is not None else None, tuple(translate), material)
        cached = self._material_cache
        if cached is None or cached[0] != key:
            cached = self._material_cache = (key, self.material_uniforms(view, translate, material))
        return dict(cached[1])

    @staticmethod
    def material_uniforms(view, translate, material):
        if view is None or len(view) != 16 or not all(math.isfinite(v) for v in view):
            raise ValueError('Material shading needs the finite world view matrix')
        rebased = np.asarray(view, dtype=float).reshape(4, 4, order='F').copy()
        rebased[:, 3] = rebased @ translate
        forward = -rebased[2, :3]
        length = float(np.linalg.norm(forward))
        if not length > 0:
            raise ValueError('View matrix has no forward axis')
        eye = np.linalg.inv(rebased) @ np.array((0., 0., 0., 1.))
        values = dict(uViewZ=tuple(rebased[2]), uEye=tuple(eye[:3]/eye[3]), **material.uniforms())
        if not all(np.isfinite(v).all() for v in values.values()):
            raise ValueError('Rebased view exceeds finite range')
        return values


def burst_values(*,mvp,now,viewport,mist,grade):
    """The event sparks' pass-block members (GL-free, N5.4: the Python draw's and the native record's one owner)."""
    return {'uMist':(0.,0.,1.,1.),'uMistShape':(0.,0.,0.,0.),**FOG_OFF,**mist,**GRADE_OFF,**grade,
            'uMvp':tuple(mvp),'uNow':now,'uViewport':tuple(viewport)}
