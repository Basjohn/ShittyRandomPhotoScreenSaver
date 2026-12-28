"""What tools and tests still need of OpenGL: one shader text of the product, run on a hidden context and read back.

No renderer stands here. The native core draws every scene, on Vulkan; the old Python drawing stage is gone. The texts
come from ``rendering/gl_programs`` and ``rendering/quick/scene3d``.

* ``gl_resources`` -- the one place a program is compiled, linked and deleted;
* ``offscreen_target`` -- a context, a target and a quad without a window;
* ``heightfield`` -- a land's heights as the texture a probe of Neon Lake's surface reads
  (``tools/visualizer_replay/neon_lake_music_response.py``).

Tests draw through ``tests/_gl_draw_rig.py`` and ``tests/_gl_compute_rig.py``.
"""
