"""Lazy WR-02 strip primitive; caller owns target/depth/blend and context scope.

``shading='diagnostic'`` draws the WR-02a diagnostics. ``'body'`` and ``'light'`` are the filament material's two
passes (``rendering/gl_programs/ribbon.py``): the caller draws ``body`` inside ``SceneTarget.transparent_writes`` and
``light`` afterwards inside ``emission_writes`` with additive blending on colour. Both need the world view matrix,
which is rebased with the packet origin exactly as the MVP is, so no shader mixes local and absolute space.
"""
import math
import weakref
from contextlib import contextmanager

import numpy as np
from OpenGL import GL as gl
from rendering.quick.scene3d.ribbon_values import (
    GRADE_OFF,
    GRADE_STOPS,
    RibbonValues,
    STRAY_SEGMENTS,
    _FRAGMENTS,
    _continuation_draw_ranges,
    _floor_contact,
    _floor_give_values,
    _pulse_rim_values,
    _sweep_axis,
    ribbon_grade,
)
from PySide6.QtGui import QOpenGLContext

from core.ribbon_style import RibbonMaterial, RibbonSparks, RibbonStrays
from core.ribbon_packet import MAX_PACKET_BYTES, MAX_RIBBONS, RIBBON_BYTES, KNOT_ROWS, RibbonPacket
from core.ribbon_frames import MAX_STRIP_STATIONS
from rendering.gl_programs.ribbon import (RIBBON_BODY_FRAGMENT, RIBBON_FRAGMENT, RIBBON_LIGHT_FRAGMENT,
                                          RIBBON_SPARK_FRAGMENT, RIBBON_SPARK_VERTEX, RIBBON_STRAY_FRAGMENT,
                                          RIBBON_STRAY_VERTEX, RIBBON_VERTEX, RIBBON_CONTINUOUS_VERTEX)
from rendering.gl_programs.ribbon import RIBBON_COHORT_STRAY_VERTEX,RIBBON_COHORT_STRAY_FRAGMENT
from rendering.gl_programs.ribbon import (RIBBON_BLOCK, RIBBON_COHORT_STRAY_BLOCK, RIBBON_FLOOR_GIVE_UNIT,
                                          RIBBON_SPARK_BLOCK, RIBBON_STRAY_BLOCK)
from rendering.gl_programs.portable import pack_block
from core.ribbon_strand_cohorts import COHORT_BYTES,COHORT_ROWS
from core.ribbon_geometry import MAX_PATH_SAMPLES
from rendering.gl_programs.mist import FOG_OFF
from rendering.quick import gl_query
from rendering.quick.scene3d.resources import MeshResources, warm_programs
from rendering.quick.scene3d.stream import StreamRing

_MATERIAL_UNIFORMS = ('uViewZ', 'uEye', 'uStrands', 'uRim', 'uBody', 'uFill', 'uGlint', 'uAge',
                      'uMist', 'uMistShape', 'uMistOrigin', 'uTone',
                      'uViewport', 'uFogVolume', 'uFogView', 'uFogLens', 'uFogRange', 'uGradeStops', 'uGrade', 'uFloorContact', 'uGlow',
                      'uLattice', 'uLatticeTone', 'uWeave')


# Texture unit of the yielding floor's field (``rendering.quick.scene3d.floor_give``), the programs' sampler binding
# (``rendering.gl_programs.ribbon``); a plain constant there so the primitive stays free of any scene owner.
FLOOR_GIVE_UNIT = RIBBON_FLOOR_GIVE_UNIT


def _bind_floor_give(floor_give):
    """The yielding floor's field at its unit (``floor_give`` = (field texture, ...) or None)."""
    if floor_give is not None:
        gl.glBindTextureUnit(FLOOR_GIVE_UNIT, int(floor_give[0]))


# Storage binding of the Pulse Rim field (``rendering.quick.scene3d.pulse_rim``): clear of the packet's 0 and the
# strand cohorts' 1. Bound for the light pass only and unbound after it.
from rendering.gl_programs.ribbon import PULSE_RIM_BINDING  # noqa: E402


class RibbonPrimitive:
    def __init__(self):
        # Every program's values are one pass block (N1.6); a continuation draw gives its body and two extensions
        # their own copies.
        self.resources = MeshResources('ribbon primitive', copies=3,
                                       block_bytes=max(RIBBON_BLOCK.size, RIBBON_SPARK_BLOCK.size, RIBBON_STRAY_BLOCK.size))
        self.stream = None
        self._context_ref = None
        self._held_packet = self._lease = None
        self.strand_resources = self.strand_stream = None
        # The draws' values (GL-free, shared with the native record) and their per-packet caches.
        self.values = RibbonValues()

    @property
    def has_resources(self):
        return (self.resources.has_resources or (self.stream is not None and self.stream.has_resources)
                or (self.strand_resources is not None and self.strand_resources.has_resources)
                or (self.strand_stream is not None and self.strand_stream.has_resources))

    @property
    def stream_bytes(self):
        return self.stream.capacity if self.stream is not None and self.stream.has_resources else 0

    def prepare_programs(self, *, sparks=False, strays=False, continuation=False, strand_cohorts=False):
        """One hidden-frame compile, admitted under this primitive's owning context before allocation."""
        self._check_context(admit=True)
        vertex=RIBBON_CONTINUOUS_VERTEX if continuation else RIBBON_VERTEX
        suffix='_continuous' if continuation else ''
        programs=[(self.resources,'body'+suffix,vertex,RIBBON_BODY_FRAGMENT),
                  (self.resources,'light'+suffix,vertex,RIBBON_LIGHT_FRAGMENT)]
        if sparks:programs.append((self.resources,'sparks',RIBBON_SPARK_VERTEX,RIBBON_SPARK_FRAGMENT))
        if strays:
            resources=self._strand_resources() if strand_cohorts else self.resources
            vertex=RIBBON_COHORT_STRAY_VERTEX if strand_cohorts else RIBBON_STRAY_VERTEX
            programs.append((resources,'strays',vertex,RIBBON_COHORT_STRAY_FRAGMENT if strand_cohorts else RIBBON_STRAY_FRAGMENT))
        if not warm_programs(programs):return False
        # Then the pass blocks' rings, one allocation a step.
        if strays and strand_cohorts and not self._strand_resources().pass_blocks.warm():return False
        return self.resources.pass_blocks.warm()

    def _strand_resources(self):
        if self.strand_resources is None:
            self.strand_resources=MeshResources('ribbon strand cohorts',block_bytes=RIBBON_COHORT_STRAY_BLOCK.size)
        return self.strand_resources

    def _stream(self):
        if self.stream is None:
            alignment=gl_query.get_int(gl.GL_SHADER_STORAGE_BUFFER_OFFSET_ALIGNMENT)
            hold=MAX_PACKET_BYTES+alignment
            # Four frames' packets per slot: a fence (and its later wait) every fourth frame, not every frame.
            self.stream=StreamRing('ribbon knots',slots=3,slot_bytes=4*hold,hold_bytes=hold)
        return self.stream

    @contextmanager
    def packet_scope(self,packet,*,restore=True):
        """Upload once for a whole scene; every pass rebinds this fenced range after intervening consumers.
        ``restore=False``: the scene owns storage binding 0 for its frame (nothing read back; left unbound)."""
        if self._held_packet is not None:raise RuntimeError('Ribbon packet scope cannot nest')
        self._check_context(admit=True)
        if not packet.payload:
            yield
            return
        with self._stream().bound(gl.GL_SHADER_STORAGE_BUFFER,0,packet.payload,reuse=True,restore=restore) as lease:
            self._held_packet,self._lease=packet,lease
            try:yield
            finally:self._held_packet=self._lease=None

    @contextmanager
    def packet_bound_at(self,binding):
        """Inside ``packet_scope``: the scene's packet also at storage ``binding`` for the scope (a program reading it
        there: the floor, whose samplers hold binding 0 on the native core's one binding space); unbound after."""
        if self._lease is None:
            yield
            return
        self._lease.rebind(binding)
        try:yield
        finally:gl.glBindBufferBase(gl.GL_SHADER_STORAGE_BUFFER,int(binding),0)

    @contextmanager
    def _packet_bound(self,packet):
        if self._held_packet is not None:
            if packet is not self._held_packet:raise RuntimeError('Different packet inside the active ribbon scene scope')
            self._lease.rebind()
            yield
        else:
            with self._stream().bound(gl.GL_SHADER_STORAGE_BUFFER,0,packet.payload):yield

    def draw(self, packet: RibbonPacket, mvp, *, diagnostic=0, timing_query=None, shading='diagnostic',
             view=None, material: RibbonMaterial | None = None, age_fade=None,
             mist=None, mist_frame=(0., 0., 0.), sparks: RibbonSparks | None = None, now=None, sweep_axis=None,
             grade=None, floor=None, strays: RibbonStrays | None = None, continuation=None,
             strand_births=None,strand_origin=0.,floor_give=None,pulse_rim=None,viewport=None,restore=True):
        """``age_fade`` = (absolute now, fade-in s, maximum age s, fade-out s) fades the head and tail by age.

        ``viewport`` (width, height) is the bound target's viewport when the caller knows it; otherwise it is read
        back. ``restore=False`` is for a caller that owns the GL state of its whole frame (a scene): the program, vertex
        array and storage binding are neither read back nor restored (each read is a driver round trip).

        ``pulse_rim`` = (field buffer, ``uPulseRim``) brightens the light pass's rims where the pulse is; other
        shadings ignore it.

        ``mist`` (``rendering.gl_programs.mist.mist_uniforms``) dims light and coverage by the scene's world mist;
        ``mist_frame`` translates the packet's frame into the mist's world (a flowing consumer's scroll).
        ``sweep_axis`` admits a monotonic world axis: cross sections remain perpendicular to it, and history knots
        become cubic B-spline controls for position/side/width/twist, with continuous slope and curvature. General
        paths without a monotonic axis retain transported strips. ``cross_curve`` adds transverse camber.
        """
        if not 0 <= packet.instances <= MAX_RIBBONS or len(packet.payload) != packet.instances*RIBBON_BYTES:
            raise ValueError('Invalid ribbon packet shape')
        if shading in ('sparks', 'strays'):
            return self._draw_sparks(packet, mvp, sparks or RibbonSparks(), now, mist, mist_frame, grade,
                                     material or RibbonMaterial(), _sweep_axis(sweep_axis), floor,
                                     (strays or RibbonStrays()) if shading == 'strays' else None,
                                     strand_births,strand_origin,continuation,floor_give,viewport,restore)
        if shading != 'diagnostic' and viewport is None and packet.instances:
            self._check_context(admit=True)
            viewport = tuple(float(v) for v in gl_query.get_ints(gl.GL_VIEWPORT, 4)[2:4])
        found = self.values.ribbon(packet, mvp, shading=shading, viewport=viewport, diagnostic=diagnostic, view=view,
                                   material=material, age_fade=age_fade, mist=mist, mist_frame=mist_frame,
                                   sweep_axis=sweep_axis, grade=grade, floor=floor, continuation=continuation,
                                   floor_give=None if floor_give is None else tuple(floor_give[1:]),
                                   pulse_rim=None if pulse_rim is None else tuple(pulse_rim[1:]))
        if found is None:
            return
        values, drawn = found
        self._check_context(admit=True)
        program_before = gl_query.get_int(gl.GL_CURRENT_PROGRAM) if restore else None
        vao_before = gl_query.get_int(gl.GL_VERTEX_ARRAY_BINDING) if restore else None
        rim_bound = shading == 'light' and pulse_rim is not None
        try:
            key=shading+('_continuous' if continuation is not None else '')
            vertex=RIBBON_CONTINUOUS_VERTEX if continuation is not None else RIBBON_VERTEX
            program = self.resources.program(key, vertex, _FRAGMENTS[shading])
            vao, _ = self.resources.mesh('empty', (0., 0.), (2,))
            self._stream()
            gl.glUseProgram(program)
            gl.glBindVertexArray(vao)
            _bind_floor_give(floor_give)
            if rim_bound:
                gl.glBindBufferBase(gl.GL_SHADER_STORAGE_BUFFER, PULSE_RIM_BINDING, int(pulse_rim[0]))
            # The program's values, one pass block (N1.6); the samplers carry their units.
            with self._packet_bound(packet), self.resources.pass_blocks.bound(pack_block(RIBBON_BLOCK, values)):
                if timing_query is not None:
                    gl.glBeginQuery(gl.GL_TIME_ELAPSED, timing_query)
                try:
                    if drawn:gl.glDrawArraysInstanced(gl.GL_TRIANGLES,0,drawn,packet.instances)
                finally:
                    if timing_query is not None:
                        gl.glEndQuery(gl.GL_TIME_ELAPSED)
        finally:
            if rim_bound:gl.glBindBufferBase(gl.GL_SHADER_STORAGE_BUFFER, PULSE_RIM_BINDING, 0)
            if restore:
                gl.glBindVertexArray(vao_before)
                gl.glUseProgram(program_before)

    def _draw_sparks(self, packet, mvp, sparks, now, mist, mist_frame, grade, material, sweep_axis, floor=None,
                     strays=None,strand_births=None,strand_origin=0.,continuation=None,floor_give=None,viewport=None,
                     restore=True):
        """Additive point sprites, or with ``strays`` free strands, on the bound target (the caller sets blending,
        as for the light pass). Strands are triangles: program point size is left alone for them."""
        if strays is not None and viewport is None and packet.instances:
            self._check_context(admit=True)
            viewport = tuple(float(v) for v in gl_query.get_ints(gl.GL_VIEWPORT, 4)[2:4])
        found = self.values.sparks(packet, mvp, sparks, now, mist, mist_frame, grade, material, sweep_axis, floor,
                                   strays, strand_births, strand_origin, continuation,
                                   None if floor_give is None else tuple(floor_give[1:]), viewport)
        if found is None:
            return
        u, _first, count = found
        self._check_context(admit=True)
        cohorts = strays is not None and strand_births is not None
        program_before = gl_query.get_int(gl.GL_CURRENT_PROGRAM) if restore else None
        vao_before = gl_query.get_int(gl.GL_VERTEX_ARRAY_BINDING) if restore else None
        points = strays is None
        point_size_before = gl_query.is_enabled(gl.GL_PROGRAM_POINT_SIZE) if points else None
        try:
            resources=self._strand_resources() if cohorts else self.resources
            program = (resources.program('sparks', RIBBON_SPARK_VERTEX, RIBBON_SPARK_FRAGMENT) if strays is None
                       else resources.program('strays',RIBBON_COHORT_STRAY_VERTEX if cohorts else RIBBON_STRAY_VERTEX,RIBBON_COHORT_STRAY_FRAGMENT if cohorts else RIBBON_STRAY_FRAGMENT))
            vao, _ = self.resources.mesh('empty', (0., 0.), (2,))
            block = (RIBBON_SPARK_BLOCK if strays is None else RIBBON_COHORT_STRAY_BLOCK if cohorts
                     else RIBBON_STRAY_BLOCK)
            self._stream()
            gl.glUseProgram(program)
            gl.glBindVertexArray(vao)
            if points:gl.glEnable(gl.GL_PROGRAM_POINT_SIZE)
            _bind_floor_give(floor_give)
            with self._packet_bound(packet), resources.pass_blocks.bound(pack_block(block, u)):
                if strays is None:
                    gl.glDrawArraysInstanced(gl.GL_POINTS, 0, count, packet.instances)
                else:
                    stride=strays.per_knot*STRAY_SEGMENTS*6
                    if cohorts:
                        if self.strand_stream is None:
                            alignment=gl_query.get_int(gl.GL_SHADER_STORAGE_BUFFER_OFFSET_ALIGNMENT)
                            size=MAX_RIBBONS*COHORT_BYTES+alignment
                            # Two binds a frame (direct and reflected), four per slot: a fence every second frame,
                            # and a reused slot was last read four frames ago, so no wait ties a frame to the last.
                            self.strand_stream=StreamRing('ribbon strand cohorts',slots=3,slot_bytes=4*size,hold_bytes=size)
                        with self.strand_stream.bound(gl.GL_SHADER_STORAGE_BUFFER,1,strand_births,restore=restore):
                            gl.glDrawArraysInstanced(gl.GL_TRIANGLES,0,count*stride,packet.instances)
                    else:gl.glDrawArraysInstanced(gl.GL_TRIANGLES,0,count*stride,packet.instances)
        finally:
            if points:(gl.glEnable if point_size_before else gl.glDisable)(gl.GL_PROGRAM_POINT_SIZE)
            if restore:
                gl.glBindVertexArray(vao_before)
                gl.glUseProgram(program_before)

    def _check_context(self, *, admit=False):
        current = QOpenGLContext.currentContext()
        if current is None:
            raise RuntimeError('Ribbon GL work requires its owning current context')
        if self._context_ref is None and admit:
            self._context_ref = weakref.ref(current)
        if self._context_ref is None or self._context_ref() != current:
            raise RuntimeError('Ribbon primitive used in a foreign context')

    def release(self):
        if self.has_resources:
            self._check_context()
        errors=[]
        for release in (self.release_strands,self.resources.release_resources,
                        *((self.stream.release,) if self.stream is not None else ())):
            try:release()
            except Exception as error:errors.append(error)
        if errors:raise ExceptionGroup('Ribbon resources remain for retry',errors)
        self.stream=None;self._context_ref=None

    def release_strands(self):
        if self.strand_resources is None and self.strand_stream is None:return
        self._check_context()
        errors=[]
        for release in ((*((self.strand_stream.release,) if self.strand_stream is not None else ()),
                         *((self.strand_resources.release_resources,) if self.strand_resources is not None else ()))):
            try:release()
            except Exception as error:errors.append(error)
        if errors:raise ExceptionGroup('Strand resources remain for retry',errors)
        self.strand_resources=self.strand_stream=None
        self.values._strand_bounds_payload=None
        self.values._strand_bounds=(0.,0.)
