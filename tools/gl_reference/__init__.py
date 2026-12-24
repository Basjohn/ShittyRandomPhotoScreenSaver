"""The old OpenGL drawing stage of the 3D scenes, in Python: a reference for tools, never part of the product.

The native core draws every scene the product shows. What stands here still draws for two labs
(``tools/labs/waveform_ribbon_lab.py``, ``extruded_bubble_lab.py``), for the native core's checks that compare it with an
OpenGL picture (``native/core/python``) and for tests that run a shader text on a real context. It reads the product's
texts and values (``rendering/gl_programs``, ``rendering/quick/scene3d``) and holds none of them itself, except what
nothing in the product uses any more. Nothing new is built on it: what loses its last user here is deleted.

* ``gl_resources`` -- the one place a program is compiled and linked; ``gl_query`` -- cheap state reads;
  ``offscreen_target`` -- a context and a target without a window;
* ``stream``, ``uniforms``, ``compute``, ``passes``, ``mip_chain`` -- buffers, blocks, dispatches, blending, mip levels;
* ``resources``, ``target`` (with ``post``, ``motion``, ``shafts``) -- meshes and the multisampled scene target;
* the rest -- one pass or one mode's scene each.
"""
