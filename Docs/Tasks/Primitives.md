# Verify N4 consumers and remaining shared primitives

[Return to the live plan](../../Current_Plan.md) · Temporary checklist · Repository paths start at the root.

#### N4. Shared primitives (each against its Python harness, ported just before its first consumer)

**Context**

- The unconsumed primitives run on the primitives track, ported just before their first consumer below.

- Topology rule for every N4 primitive (`Docs/Future_Work/Native_Core_QRhi_Research_N3.md` section 18): triangle lists
  or degenerate strips, never a restart
  index (OpenGL restarts every topology, Vulkan only strips); no wide lines (false on the OpenGL core profile);
  lines and points are instanced quads (D15).

**Open work**

- [ ] N4.b Ribbon and strip (the bounded history buffer, centripetal placement by continuous index, the
  camera-facing width variant, multi-ribbon): Waveform Ribbon.
- [ ] N4.c Compacted populations (sprites and streaks, bounded lifetimes and emitters, compute-driven
  arrangement). Used today by the Disintegrate and Volumetric Dissolve transitions only. **High potential.** Port 1:1
  on QRhi's own indirect draw (`QRhiCommandBuffer::drawIndirect`; D5.3's indirect service is retired), query
  `DrawIndirect` and `DrawIndirectMulti` at runtime and record each backend's answer; "draw the maximum, cull in the
  vertex shader" only where `DrawIndirect` is missing. Proof (D8 plus 7): the harness at one sprite count, indirect
  against cull, same pixels, cost recorded.
- [ ] N4.d Planar reflections and rough receivers (Waveform's floor), the scene probe (Extruded Bubble),
  wet-surface masks (high potential). Neon Lake's water reflection is analytic in its own basin shader and needs none of
  this. Ruling and cube-face traps: `Docs/Future_Work/Native_Core_QRhi_Research_N3.md`, "N4.d planar reflections and
  probes" (a cube is six passes; the harness reads every face back on both backends first).
- [ ] N4.e Heightfields and refined terrain meshes (the authored heightfield resource; Neon Lake's tile-refined
  basin; the grid a dynamic surface field will share). Ruling (vertex-stage sampling by `VertexStage` with
  `texelFetch`; R16F or R32F): `Docs/Future_Work/Native_Core_QRhi_Research_N3.md`, "N4.e heightfields" and the rulings
  section.
- [ ] N4.f1 The fog volume port: ported just before its first consumer, like every N4 item. The fog detail march
  (written and tested, runs nowhere in production: too costly at full size in the Python path) is the base of N6.3
  and stays with N4.f2's reduced path.
- [ ] N4.f2 (before Expanded Visualizer M6, see below) Reduced-resolution volumes and P4's
  mixed-resolution soft layers (D8 plus 4): bloom, reflection blur and wide glows at reduced resolution with
  depth-aware upsampling; lines, dots, rims, particles and UI stay at full resolution.
- [ ] N4.g Edge and propagation fields (the Edge Bloom and Capillary Bloom transitions only); sphere impostors,
  shared optics and underwater light (Extruded Bubble).
- [ ] N4.h Shared shadows (one fitted directional depth map, bounded soft filtering, caster and receiver admission,
  measured tiers). **High potential: built without a consumer**, proved on a harness scene; not a revival of the
  rejected Extruded cast shadows, and no mode turns it on without its own review. Ruling (compare-op sampling on a
  depth-only pass, per-backend depth bias measured, never one number): `Native_Core_QRhi_Research_N3.md` section on
  shadows.
- [ ] N4.j Backdrop environment (`BackdropEnvironment`: Extruded Spectrum and Sphere's wallpaper reflection), with N5.3;
  the photo half exists (N5.2c).
- [ ] N4.k Light shafts: the shared owner (Neon Lake today) and Extruded Bubble's own second implementation merged onto
  it, one owner (high potential). Ruling (volumes written by compute in one pass, never per-slice rendering):
  `Native_Core_QRhi_Research_N3.md`, "N4.k light shafts and N4.f fog" and the rulings section.

- [ ] N4.l Silhouette shadows (Extruded Spectrum's directional silhouette and Sphere's own pass) as one shared
  primitive, distinct from N4.h; the bendable grid (Membrane, Page Curl); Exploding Tiles' planar shadows and
  particles.
- [ ] N4.m The soft-light array (up to 96 soft lights, `rendering/gl_programs/lighting.py`; written, tested, used
  by a lab only). **High potential: built without a consumer.**
