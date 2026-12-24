"""What the 3D scenes' passes are made of: shader texts, block layouts, sizes and per-frame values. Nothing here draws.

The native core draws every scene (``rendering.native``); the transitions and the 3D Visualizer modes read these modules
for the texts and values they hand it. The GLSL library and its CPU mirrors live in ``rendering.gl_programs.scene3d``.

* ``frame`` -- the frame protocol, the content's quarter turn and pixel rects;
* ``resources`` -- the image underlay's program, vertex packing;
* ``post`` -- the full-screen vertex stage;
* ``motion``, ``trails`` -- motion blur along each surface's screen motion, fading outlines of where pieces just were;
* ``population``, ``edge_field``, ``propagation_field`` -- compute texts; ``native_fields`` makes the core's recipes of
  the two fields;
* ``particles``, ``environment`` -- a tier's particle budget; the size of a photograph's copy for reflections;
* ``ribbon_values``, ``waveform_values``, ``waveform_plan``, ``waveform_prefetch`` -- Waveform Ribbon's scene.

The OpenGL renderer that once drew them stands in ``tools/gl_reference``, for the labs and the native core's checks.
"""
