"""The edge field's compute stages (``rendering/quick/scene3d/edge_field.py``) run on an OpenGL context."""
from __future__ import annotations

import ctypes

from OpenGL import GL as gl

from tools.gl_reference.compute import DispatchBlocks, bound_image, dispatch
from rendering.quick.scene3d.edge_field import (_BLUR_COMPUTE, _DISPATCH_BLOCK, _EDGES_COMPUTE, _FLOOD_COMPUTE, _GROUP,
                                                _LUMA_COMPUTE, _RESOLVE_COMPUTE, edge_field_jumps, edge_field_size)


class EdgeField:
    """One photograph's edge field, rebuilt when the run, photograph or thresholds change."""

    # The two-channel images (seed positions, the field) use .rg of a four-channel format: QRhi has no RG16F or
    # RG32F (N1.7). Formats by GL name.
    _ROLES = (("luma", "GL_R16F", False), ("blur", "GL_R16F", False), ("edge", "GL_R16F", False),
              ("ping", "GL_RGBA32F", False), ("pong", "GL_RGBA32F", False), ("field", "GL_RGBA16F", True))

    def __init__(self, label: str) -> None:
        self.label = label
        self._textures: dict[str, int] = {}
        self._size: tuple[int, int] | None = None
        self._key: tuple | None = None
        self._blocks = DispatchBlocks(f"{label} edge field")
        self.builds = 0     # fields built (once per run; for tests and traces)

    @property
    def has_resources(self) -> bool:
        return bool(self._textures) or self._blocks.has_resources

    def warm(self, pixel_size: tuple[int, int]) -> bool:
        """Allocate for a render of ``pixel_size`` if not yet, one unit per call (the textures, then the dispatch
        blocks); True if all of it already was."""
        size = edge_field_size(pixel_size)
        if self._size == size and len(self._textures) == len(self._ROLES):
            return self._blocks.warm()
        self.release()
        try:
            for role, internal, linear in self._ROLES:
                self._allocate(size, getattr(gl, internal), linear, role)
        except Exception:
            self.release()
            raise
        self._size = size
        return False

    def texture(self, resources, photo: int, pixel_size: tuple[int, int], key: tuple, low: float,
                high: float) -> int:
        """The field of ``photo`` (sampler-readable, linear), built on the first call for ``key``."""
        self.warm(pixel_size)
        full_key = (key, float(low), float(high))
        if self._key == full_key:
            return self._textures["field"]
        self._key = None
        self._build(resources, photo, low, high)
        self._key = full_key
        self.builds += 1
        return self._textures["field"]

    def _build(self, resources, photo: int, low: float, high: float) -> None:
        width, height = self._size
        groups = (-(-width // _GROUP), -(-height // _GROUP), 1)
        t = self._textures
        image_barrier = gl.GL_SHADER_IMAGE_ACCESS_BARRIER_BIT
        values = {"uSize": (width, height), "uStep": (0.25 / width, 0.25 / height), "uLow": float(low),
                  "uHigh": float(high), "uJump": 0}

        def use(key: str, source: str) -> None:
            gl.glUseProgram(resources.compute_program(key, source))

        with self._blocks.bound(_DISPATCH_BLOCK.pack(values)) as rebind:
            use("edge_field_luma", _LUMA_COMPUTE)
            gl.glBindTextureUnit(0, photo)
            with bound_image(1, t["luma"], gl.GL_WRITE_ONLY, gl.GL_R16F):
                dispatch(groups, image_barrier)

            use("edge_field_blur", _BLUR_COMPUTE)
            for read, write in (("luma", "blur"), ("blur", "luma")):
                with bound_image(0, t[read], gl.GL_READ_ONLY, gl.GL_R16F), \
                        bound_image(1, t[write], gl.GL_WRITE_ONLY, gl.GL_R16F):
                    dispatch(groups, image_barrier)

            use("edge_field_edges", _EDGES_COMPUTE)
            with bound_image(0, t["luma"], gl.GL_READ_ONLY, gl.GL_R16F), \
                    bound_image(1, t["edge"], gl.GL_WRITE_ONLY, gl.GL_R16F), \
                    bound_image(2, t["ping"], gl.GL_WRITE_ONLY, gl.GL_RGBA32F):
                dispatch(groups, image_barrier)

            use("edge_field_flood", _FLOOD_COMPUTE)
            source, target = t["ping"], t["pong"]
            for jump in edge_field_jumps(self._size):
                rebind(_DISPATCH_BLOCK.pack({**values, "uJump": jump}))
                with bound_image(0, source, gl.GL_READ_ONLY, gl.GL_RGBA32F), \
                        bound_image(1, target, gl.GL_WRITE_ONLY, gl.GL_RGBA32F):
                    dispatch(groups, image_barrier)
                source, target = target, source

            use("edge_field_resolve", _RESOLVE_COMPUTE)
            with bound_image(0, source, gl.GL_READ_ONLY, gl.GL_RGBA32F), \
                    bound_image(1, t["edge"], gl.GL_READ_ONLY, gl.GL_R16F), \
                    bound_image(2, t["field"], gl.GL_WRITE_ONLY, gl.GL_RGBA16F):
                dispatch(groups, gl.GL_TEXTURE_FETCH_BARRIER_BIT)

    def _allocate(self, size: tuple[int, int], internal: int, linear: bool, role: str) -> None:
        name = (ctypes.c_uint * 1)()
        gl.glCreateTextures(gl.GL_TEXTURE_2D, 1, name)
        texture = int(name[0])
        if not texture:
            raise RuntimeError(f"{self.label} edge field {role} texture allocation failed")
        self._textures[role] = texture      # registered before storage can fail, so release() owns it
        mode = gl.GL_LINEAR if linear else gl.GL_NEAREST
        for parameter in (gl.GL_TEXTURE_MIN_FILTER, gl.GL_TEXTURE_MAG_FILTER):
            gl.glTextureParameteri(texture, parameter, mode)
        for wrap in (gl.GL_TEXTURE_WRAP_S, gl.GL_TEXTURE_WRAP_T):
            gl.glTextureParameteri(texture, wrap, gl.GL_CLAMP_TO_EDGE)
        gl.glTextureStorage2D(texture, 1, internal, *size)

    def release(self) -> None:
        errors: list[str] = []
        kept: dict[str, int] = {}
        for role, texture in self._textures.items():
            try:
                gl.glDeleteTextures([texture])
            except Exception as exc:
                errors.append(str(exc))
                kept[role] = texture
        self._textures = kept
        self._size = None
        self._key = None
        try:
            self._blocks.release()
        except Exception as exc:
            errors.append(str(exc))
        if errors:
            raise RuntimeError(f"{self.label} edge field cleanup incomplete: {' | '.join(errors)}")
